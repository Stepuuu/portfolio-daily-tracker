"""Locally trained order-event models. Only raw CSV and bounded numeric settings enter."""
from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager, suppress
import json
import os
import sqlite3
import threading
from typing import Literal, Optional

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field
from starlette.concurrency import run_in_threadpool

from core.microstructure import store
from core.texts import current

router = APIRouter()
# Cover time spent receiving a potentially large request, before CSV parsing begins.
_uploads = threading.BoundedSemaphore(2)


def _english():
    return current.get() == 'en'


def _reject(status, zh, en):
    raise HTTPException(status, en if _english() else zh) from None


def _read_only():
    return os.environ.get('TRACKER_DEMO_MODE') == '1' or os.environ.get('TRACKER_LAB_ONLY') == '1'


def _writable():
    if _read_only():
        _reject(403, '只读模式无法执行此操作。', 'Unavailable in read-only mode.')


@asynccontextmanager
async def background(app):
    if app is None or _read_only():
        yield
        return
    wake = asyncio.Event()
    app.state.microstructure_wake = wake
    task = asyncio.create_task(store.worker(wake), name='event-training')
    try:
        yield
    finally:
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task
        del app.state.microstructure_wake


class Options(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True, allow_inf_nan=False)


class Example(Options):
    seed: int = Field(42, ge=0, le=2**31 - 1)


class Dataset(Options):
    dataset_id: str = Field(min_length=1, max_length=128)


class Training(Dataset):
    model: Literal['linear', 'sequence'] = 'sequence'
    window: int = Field(24, ge=4, le=128)
    horizon: int = Field(10, ge=2, le=1000)
    threshold_bps: float = Field(.5, ge=0, le=1000)
    epochs: int = Field(8, ge=1, le=30)
    fee_bps: float = Field(1, ge=0, le=100)
    slippage_bps: float = Field(1, ge=0, le=100)
    seed: int = Field(42, ge=0, le=2**31 - 1)
    confidence: float = Field(.5, ge=.34, le=.99)
    client_request_id: Optional[str] = Field(None, pattern=r'^[a-zA-Z0-9_:.-]{1,128}$')


def _call(fn, *args):
    from core.microstructure import events, train
    try:
        return fn(*args)
    except (store.Refused, events.EventError, train.TrainingError) as exc:
        _reject(getattr(exc, 'status', 422), exc.zh, exc.en)
    except (OSError, sqlite3.Error):
        _reject(503, '逐笔数据暂时无法读写，请稍后重试。', 'Cannot access event data. Try again later.')


async def _body(request, limit):
    _writable()
    data = bytearray()
    async for chunk in request.stream():
        if len(data) + len(chunk) > limit:
            _reject(413, '提交的内容过大。', 'Request is too large.')
        data.extend(chunk)
    return bytes(data)


async def _options(request, model):
    raw = await _body(request, 8192)
    try:
        return model.model_validate_json(raw or b'{}').model_dump()
    except ValueError:
        _reject(422, '请检查实验参数。', 'Check the experiment parameters.')


@router.get('/template')
def template():
    from core.microstructure.events import example_csv
    return Response(example_csv(), media_type='text/csv',
                    headers={'Content-Disposition': 'attachment; filename="events.csv"'})


@router.get('/datasets')
def datasets():
    return [] if _read_only() else _call(store.datasets)


@router.post('/datasets/example')
async def example(request: Request):
    from core.microstructure.events import demo_csv
    options = await _options(request, Example)
    data = await run_in_threadpool(demo_csv, options['seed'])
    return await run_in_threadpool(_call, store.add_dataset, data.encode(), None, True)


@router.post('/datasets')
async def upload(request: Request, mapping: Optional[str] = None):
    from core.microstructure.events import MAX_BYTES
    _writable()
    if request.headers.get('content-type', '').split(';')[0].strip().lower() not in ('text/csv', 'application/octet-stream'):
        _reject(415, '请上传 CSV 文件。', 'Upload a CSV file.')
    try:
        if mapping is not None and len(mapping) > 2048:
            raise ValueError
        columns = json.loads(mapping) if mapping is not None else None
        if columns is not None and (not isinstance(columns, dict) or not all(
                isinstance(value, str) and len(value) <= 128 for value in columns.values())):
            raise ValueError
    except (ValueError, RecursionError):
        _reject(422, '请检查列名映射。', 'Check the column mapping.')
    if not _uploads.acquire(blocking=False):
        _reject(429, '正在导入其他文件，请稍后再试。', 'Uploads are busy. Try again shortly.')
    try:
        data = await _body(request, MAX_BYTES)
        return await run_in_threadpool(_call, store.add_dataset, data, columns)
    finally:
        _uploads.release()


@router.delete('/datasets/{identifier}')
def remove_dataset(identifier: str):
    _writable()
    return _call(store.remove_dataset, identifier)


@router.get('/runs')
def runs():
    return [] if _read_only() else _call(store.runs, _english())


@router.post('/runs', status_code=202)
async def submit(request: Request):
    spec = await _options(request, Training)
    dataset = spec.pop('dataset_id')
    request_id = spec.pop('client_request_id')
    run = await run_in_threadpool(_call, store.submit, dataset, spec, request_id, _english())
    wake = getattr(request.app.state, 'microstructure_wake', None)
    if wake:
        wake.set()
    return run


@router.get('/runs/{identifier}')
def detail(identifier: str):
    if _read_only():
        _reject(404, '找不到实验。', 'Run not found.')
    return _call(store.get, identifier, _english())


@router.post('/runs/{identifier}/cancel')
def cancel(identifier: str):
    _writable()
    return _call(store.cancel, identifier, _english())


@router.delete('/runs/{identifier}')
def remove_run(identifier: str):
    _writable()
    return _call(store.remove_run, identifier)


@router.post('/runs/{identifier}/predict')
async def predict(identifier: str, request: Request):
    options = await _options(request, Dataset)
    return await run_in_threadpool(_call, store.predict, identifier, options['dataset_id'])


@router.get('/runs/{identifier}/export')
def export(identifier: str):
    if _read_only():
        _reject(404, '找不到实验。', 'Run not found.')
    model = _call(store.export, identifier)
    return Response(json.dumps(model, ensure_ascii=False, allow_nan=False), media_type='application/json',
                    headers={'Content-Disposition': 'attachment; filename="model.json"', 'Cache-Control': 'no-store'})
