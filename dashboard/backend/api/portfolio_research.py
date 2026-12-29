"""Portfolio research runs and the optional schedule. Host, origin and demo guards also apply here."""
from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager, suppress
import os
import re
import sys
from typing import Literal, Optional

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from starlette.concurrency import run_in_threadpool

from backend.api.desk_errors import desk_call
from core.portfolio_research import jobs
from core.texts import current


router = APIRouter()


class Scope(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)
    account: Optional[str] = Field(None, max_length=200)
    tickers: list[str] = Field(default_factory=list, max_length=jobs.MAX_STOCKS)
    mode: Literal['manual', 'agent'] = 'manual'
    question: str = Field('', max_length=500)
    language: Literal['zh', 'en'] = 'zh'


class Run(Scope):
    client_request_id: Optional[str] = Field(None, pattern=r'^[a-zA-Z0-9_:.\-]{1,128}$')


class Schedule(Scope):
    enabled: bool
    time: str = Field('18:00', pattern=r'^(?:[01][0-9]|2[0-3]):[0-5][0-9]$')
    weekdays: list[int] = Field(default_factory=lambda: [1, 2, 3, 4, 5], max_length=7)


def _read_only():
    return os.environ.get('TRACKER_DEMO_MODE') == '1' or os.environ.get('TRACKER_LAB_ONLY') == '1'


def _provider():
    main = sys.modules.get('backend.main')
    provider = getattr(getattr(main, 'agent_service', None), 'llm_provider', None)
    config = getattr(provider, 'config', None)
    if config is not None and not getattr(config, 'api_key', None):
        return None
    return provider


def _check(callback, *args):
    try:
        return desk_call(lambda: callback(*args))
    except jobs.Refused as exc:
        raise HTTPException(exc.status, exc.en if current.get() == 'en' else exc.zh) from None


def _writable():
    if _read_only():
        raise HTTPException(403, 'Read-only mode' if current.get() == 'en' else '当前为只读模式。')


@asynccontextmanager
async def background(app):
    if app is None or _read_only():
        yield
        return
    wake = asyncio.Event()
    app.state.portfolio_research_wake = wake
    task = asyncio.create_task(jobs.worker(wake, _provider), name='portfolio-research')
    try:
        yield
    finally:
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task
        del app.state.portfolio_research_wake


async def _input(request, model):
    _writable()
    try:
        body = bytearray()
        async for chunk in request.stream():
            if len(body) + len(chunk) > 16384:
                raise ValueError
            body.extend(chunk)
        value = model.model_validate_json(bytes(body)).model_dump()
        value['tickers'] = list(dict.fromkeys(_check(jobs.canonical, ticker) for ticker in value['tickers']))
        if 'weekdays' in value:
            days = sorted(set(value['weekdays']))
            if (not days and value['enabled']) or not set(days) <= set(range(1, 8)):
                raise ValueError
            value['weekdays'] = days
        value['question'] = value['question'].strip()
        if re.search(r'(?i)\b(?:sk|ghp|github_pat|ou|oc)[_-]\w{8,}|(?:password|token|api[ _-]?key|密钥|密码)\s*[:=：]|bearer\s+\S+', value['question']):
            raise ValueError
    except ValueError:
        raise HTTPException(422, 'Invalid research request.' if current.get() == 'en' else '请检查研究范围、时间和问题长度。') from None
    if value.get('enabled', True) and value['mode'] == 'agent' and _provider() is None:
        raise HTTPException(422, 'Configure a model first.' if current.get() == 'en' else '请先配置模型，或选择手动模式。')
    return value


def _wake(request):
    event = getattr(request.app.state, 'portfolio_research_wake', None)
    if event:
        event.set()


@router.get('/portfolio')
def portfolio():
    return {**_check(jobs.portfolio), 'read_only': _read_only(), 'agent_available': not _read_only() and _provider() is not None}


@router.get('/runs')
def runs():
    return _check(jobs.history)


@router.get('/runs/{identifier}')
def detail(identifier: str):
    return _check(jobs.get, identifier)


@router.post('/runs', status_code=202)
async def submit(request: Request):
    value = await _input(request, Run)
    key = value.pop('client_request_id')
    result = await run_in_threadpool(_check, jobs.submit, value, key)
    _wake(request)
    return result


@router.post('/runs/{identifier}/cancel')
def cancel(identifier: str):
    _writable()
    return _check(jobs.cancel, identifier)


@router.get('/schedule')
def schedule():
    return _check(jobs.schedule)


@router.put('/schedule')
async def update_schedule(request: Request):
    value = await _input(request, Schedule)
    result = await run_in_threadpool(_check, jobs.configure, value)
    _wake(request)
    return result
