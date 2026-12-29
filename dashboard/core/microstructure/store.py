"""Local, data-only models and order events; a single training queue per portfolio.

Nothing here can change the ledger. Reading an empty workspace creates no files.
Uploaded events stay on this machine; inference can use only a completed run's
own JSON parameters, never executable objects from a request.
"""
from __future__ import annotations

import asyncio
from contextlib import closing, contextmanager
from datetime import datetime, timezone
import hashlib
import json
import logging
import os
from pathlib import Path
import sqlite3
import threading
import time
import uuid

from core.ledger import portfolio_directory

logger = logging.getLogger(__name__)
MAX_DATASETS = 25
MAX_STORED = 256 * 1024 * 1024
MAX_RUNS = 100
MAX_ACTIVE = 5
LEASE = 60
TRAIN_SECONDS = 300
WORKER_POLL = 5
# Separate limits for parsing and inference. Ready requests remain responsive during training.
_readers = threading.BoundedSemaphore(2)
_SCHEMA = (
    """CREATE TABLE IF NOT EXISTS datasets (
        id TEXT PRIMARY KEY, meta TEXT NOT NULL, csv BLOB NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS runs (
        id TEXT PRIMARY KEY, dataset_id TEXT NOT NULL REFERENCES datasets(id),
        request_id TEXT UNIQUE, params TEXT NOT NULL, status TEXT NOT NULL,
        epoch INTEGER NOT NULL, total INTEGER NOT NULL, created_at TEXT NOT NULL,
        finished_at TEXT, lease REAL, report TEXT, artifact TEXT, error TEXT, error_en TEXT)""",
)
_COLUMNS = "id,dataset_id,params,status,epoch,total,created_at,finished_at,error,error_en"


class Refused(ValueError):
    def __init__(self, zh, en, status=422):
        super().__init__(zh)
        self.zh, self.en, self.status = zh, en, status


def _now():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


def _encode(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(',', ':'), sort_keys=True)


def _path():
    return Path(portfolio_directory()).absolute() / 'microstructure.sqlite3'


@contextmanager
def _db(write=False):
    path = _path()
    if path.is_symlink():
        raise Refused('逐笔数据文件不可用。', 'The event store is unavailable.', 503)
    if write:
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        fd = os.open(path, os.O_CREAT | os.O_RDWR | getattr(os, 'O_NOFOLLOW', 0), 0o600)
        os.close(fd)
        path.chmod(0o600)
    elif not path.exists():
        yield None
        return
    mode = 'rw' if write else 'ro'
    with closing(sqlite3.connect(path.as_uri() + '?mode=' + mode, uri=True, timeout=5)) as db:
        db.row_factory = sqlite3.Row
        with db:
            if write:
                db.execute("PRAGMA foreign_keys=ON")
                db.execute("PRAGMA secure_delete=ON")
                db.execute("BEGIN IMMEDIATE")
                if db.execute('PRAGMA user_version').fetchone()[0] == 0:
                    for instruction in _SCHEMA:
                        db.execute(instruction)
                    db.execute("PRAGMA user_version=1")
            elif not db.execute("PRAGMA user_version").fetchone()[0]:
                yield None
                return
            if db.execute("PRAGMA user_version").fetchone()[0] != 1:
                raise Refused('逐笔数据库版本不支持。', 'Unsupported event store version.', 503)
            yield db


@contextmanager
def _slot():
    if not _readers.acquire(blocking=False):
        raise Refused('正忙，请稍后再试。', 'Busy. Please try again shortly.', 429)
    try:
        yield
    finally:
        _readers.release()


def _require(row):
    if row is None:
        raise Refused('找不到数据或实验记录。', 'Dataset or run not found.', 404)
    return row


def datasets():
    with _db() as db:
        return [] if db is None else [json.loads(r[0]) for r in db.execute("SELECT meta FROM datasets ORDER BY rowid DESC")]


def add_dataset(data, mapping, synthetic=False):
    from . import events
    with _slot():
        data = events.canonical_csv(data, mapping).encode('utf-8')
        description = events.summary(events.parse_csv(data))
    # Preserve the demo label when the downloaded example is imported again.
    synthetic = synthetic or description['ticker'] == 'DEMO'
    key = hashlib.sha256(bytes([synthetic]) + data).hexdigest()
    with _db(True) as db:
        old = db.execute("SELECT meta FROM datasets WHERE id=?", (key,)).fetchone()
        if old:
            return json.loads(old[0])
        count, total = db.execute("SELECT count(*), coalesce(sum(length(csv)),0) FROM datasets").fetchone()
        if count >= MAX_DATASETS or total + len(data) > MAX_STORED:
            raise Refused('数据已达本地容量上限，请先移除不用的数据。', 'Storage is full. Remove an unused dataset first.', 409)
        meta = dict(description, id=key, synthetic=synthetic, created_at=_now())
        db.execute("INSERT INTO datasets VALUES(?,?,?)", (key, _encode(meta), data))
        return meta


def remove_dataset(identifier):
    with _db(True) as db:
        if db.execute("SELECT 1 FROM runs WHERE dataset_id=?", (identifier,)).fetchone():
            raise Refused('请先删除使用这份数据的实验。', 'Delete runs using this dataset first.', 409)
        _require(db.execute("DELETE FROM datasets WHERE id=?", (identifier,)).rowcount or None)
    return {'deleted': True}


def _dataset(db, identifier, full=False):
    fields = "csv" if full else "meta"
    row = _require(db.execute(f"SELECT {fields} FROM datasets WHERE id=?", (identifier,)).fetchone() if db else None)
    return row['csv'] if full else json.loads(row['meta'])


def _describe(db, row, english=False):
    item = dict(row)
    message = item.pop('error_en')
    if english:
        item['error'] = message or item['error']
    item['params'] = json.loads(item['params'])
    if item.get('report'):
        item['report'] = json.loads(item['report'])
    source = _dataset(db, item['dataset_id'])
    item.update(ticker=source['ticker'], synthetic=source['synthetic'])
    return item


def _run(db, identifier, fields=_COLUMNS + ',report'):
    return _require(db.execute(f"SELECT {fields} FROM runs WHERE id=?", (identifier,)).fetchone() if db else None)


def runs(english=False):
    with _db() as db:
        if db is None:
            return []
        return [_describe(db, row, english) for row in db.execute(f"SELECT {_COLUMNS} FROM runs ORDER BY rowid DESC")]


def get(identifier, english=False):
    with _db() as db:
        return _describe(db, _run(db, identifier), english)


def submit(dataset_id, params, request_id=None, english=False):
    encoded = _encode(params)
    with _db(True) as db:
        if request_id:
            prior = db.execute("SELECT id,dataset_id,params FROM runs WHERE request_id=?", (request_id,)).fetchone()
            if prior:
                if prior['dataset_id'] != dataset_id or prior['params'] != encoded:
                    raise Refused('该请求已用于另一项实验。', 'Request ID already used with different inputs.', 409)
                return _describe(db, _run(db, prior['id']), english)
        dataset = _dataset(db, dataset_id)
        # The two smaller splits must each contain at least 30 complete windows.
        n = dataset['rows']
        if min(4 * n // 5 - 3 * n // 5, n - 4 * n // 5) < params['window'] + params['horizon'] - 1 + 30:
            raise Refused('事件太少。请增加数据或缩短窗口和预测间隔。', 'Too few events. Add data or shorten the window and horizon.')
        if db.execute('SELECT count(*) FROM runs').fetchone()[0] >= MAX_RUNS:
            raise Refused('记录已满，请先导出并删除旧实验。', 'Export and remove an old run first.', 409)
        if db.execute("SELECT count(*) FROM runs WHERE status IN ('queued','running')").fetchone()[0] >= MAX_ACTIVE:
            raise Refused('训练队列已满。', 'The training queue is full.', 429)
        total = params['epochs'] * (2 if params['model'] == 'sequence' else 1)
        identifier = uuid.uuid4().hex
        db.execute("""INSERT INTO runs (id,dataset_id,request_id,params,status,epoch,total,created_at)
                      VALUES(?,?,?,?,'queued',0,?,?)""",
                   (identifier, dataset_id, request_id, encoded, total, _now()))
        return _describe(db, _run(db, identifier), english)


def cancel(identifier, english=False):
    with _db(True) as db:
        db.execute("""UPDATE runs SET status='cancelled',finished_at=?,lease=NULL
                      WHERE id=? AND status IN ('queued','running')""", (_now(), identifier))
        return _describe(db, _run(db, identifier), english)


def remove_run(identifier):
    with _db(True) as db:
        if _run(db, identifier, 'status')['status'] in ('queued', 'running'):
            raise Refused('先取消训练再删除。', 'Cancel this run before removing it.', 409)
        db.execute('DELETE FROM runs WHERE id=?', (identifier,))
    return {'deleted': True}


def _artifact(db, identifier):
    row = _run(db, identifier, 'status,artifact')
    if row['status'] != 'completed' or not row['artifact']:
        raise Refused('这项实验还没有可用模型。', 'The model is not available for this run.', 409)
    return json.loads(row['artifact'])


def export(identifier):
    with _db() as db:
        return _artifact(db, identifier)


def predict(identifier, dataset_id):
    from . import events, train
    with _slot():
        with _db() as db:
            artifact = _artifact(db, identifier)
            csv = _dataset(db, dataset_id, full=True)
        return train.predict(events.parse_csv(csv), artifact)


def _claim():
    # Avoid writes on idle ticks (especially an untouched portfolio).
    with _db() as db:
        if db is None or not db.execute(
            "SELECT 1 FROM runs WHERE status='queued' OR (status='running' AND lease<?) LIMIT 1",
            (time.time(),)
        ).fetchone():
            return None
    with _db(True) as db:
        db.execute("""UPDATE runs SET status='failed',finished_at=?,lease=NULL,error=?,error_en=?
                      WHERE status='running' AND lease<?""",
                   (_now(), '上次训练已中断，请重新运行。', 'Training was interrupted. Start another run.', time.time()))
        if db.execute("SELECT 1 FROM runs WHERE status='running'").fetchone():
            return None
        row = db.execute("SELECT id FROM runs WHERE status='queued' ORDER BY rowid LIMIT 1").fetchone()
        if row:
            db.execute("UPDATE runs SET status='running',lease=? WHERE id=?", (time.time() + LEASE, row[0]))
            return row[0]
        return None


def _finish(identifier, outcome, *, report=None, artifact=None, zh=None, en=None):
    # A cancelled run can never be revived, even if training returned just before the cancellation.
    report, artifact = (_encode(report), _encode(artifact)) if outcome == 'completed' else (None, None)
    with _db(True) as db:
        db.execute("""UPDATE runs SET status=?,report=?,artifact=?,lease=NULL,finished_at=?,error=?,error_en=?,
                      epoch=CASE WHEN ?='completed' THEN total ELSE epoch END WHERE id=? AND status='running'""",
                   (outcome, report, artifact, _now(), zh, en, outcome, identifier))


def _train(identifier, stopping):
    from . import events, train
    end = time.monotonic() + TRAIN_SECONDS
    next_poll = 0.0

    def cancelled():
        nonlocal next_poll
        if stopping.is_set() or time.monotonic() >= end:
            return True
        if time.monotonic() >= next_poll:
            next_poll = time.monotonic() + 0.25
            with _db() as db:
                return not db.execute("SELECT 1 FROM runs WHERE id=? AND status='running'", (identifier,)).fetchone()
        return False

    def progress(epoch, total):
        with _db(True) as db:
            updated = db.execute("UPDATE runs SET epoch=?,total=?,lease=? WHERE id=? AND status='running'",
                                 (epoch, total, time.time() + LEASE, identifier))
            if not updated.rowcount:
                raise InterruptedError

    try:
        with _db() as db:
            job = _run(db, identifier)
            if job['status'] != 'running':
                return
            csv = _dataset(db, job['dataset_id'], full=True)
            synthetic = _dataset(db, job['dataset_id'])['synthetic']
        tape = events.parse_csv(csv)
        if cancelled():
            raise InterruptedError
        report, artifact = train.fit(tape, **json.loads(job['params']), progress=progress, cancelled=cancelled)
        if cancelled():
            raise InterruptedError
        _finish(identifier, 'completed', report=report, artifact=dict(artifact, synthetic=synthetic))
    except InterruptedError:
        _finish(identifier, 'failed', zh='训练中断或超时，请减少轮数后重试。', en='Interrupted or timed out. Try fewer epochs.')
    except (events.EventError, train.TrainingError) as exc:
        _finish(identifier, 'failed', zh=exc.zh, en=exc.en)
    except Exception as exc:
        logger.warning("Event training failed: %s", type(exc).__name__)
        _finish(identifier, 'failed', zh='训练失败，请检查输入后重试。', en='Training failed. Check the inputs and retry.')


async def worker(wake):
    stopping = threading.Event()
    try:
        while True:
            wake.clear()
            try:
                identifier = await asyncio.to_thread(_claim)
                if identifier:
                    await asyncio.to_thread(_train, identifier, stopping)
                    continue
            except (OSError, sqlite3.Error, Refused) as exc:
                logger.warning("Event queue unavailable: %s", type(exc).__name__)
            try:
                await asyncio.wait_for(wake.wait(), WORKER_POLL)
            except asyncio.TimeoutError:
                pass
    finally:
        stopping.set()
