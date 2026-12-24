"""How the backend was started, for the web app's shell. Mounted at ``/api/app``. Read-only.

``GET /status``::

    mode     'full' | 'lab' | 'demo'
             lab:  TRACKER_LAB_ONLY=1, research only (the shell shows 研究 and 设置)
             demo: TRACKER_DEMO_MODE=1, fictional data, every write is refused (403)
    ledger   {active, revision}: whether a confirmed ledger exists and its revision
             (0 and False when there is none; both null when it cannot be read)
    version  the application version
    features  only when an optional part of the web app has its routes: ``["research_reports"]`` when
             ``GET /api/research/reports`` exists (no built-in route; an extension adds it, docs/EXTENSIONS.md).
             The shell shows 公司研报 only then
    extensions  only when TRACKER_EXTENSIONS names a module (backend/extensions.py,
             docs/EXTENSIONS.md): one item per named module, in order:
             {name, status: 'loaded', provides: [...], started (when it has background
             tasks or on_close_report), errors: [{stage, error, at, ...}]}, or
             {name, status: 'failed', stage, error} (the exception type), or
             {name, status: 'skipped', reason: 'demo'}

It never writes: the ledger is opened read-only (``core.ledger.read_only_connection``: no
``-wal`` / ``-shm`` file is left beside a WAL ledger), and a missing file (or one without a
ledger in it yet) is reported as inactive.
"""
import logging
import os
import sqlite3

from fastapi import APIRouter, Request
from starlette.routing import Match

from backend import extensions
from core.ledger import LedgerBusy, portfolio_directory, read_only_connection

logger = logging.getLogger(__name__)
router = APIRouter()

# Pages that need a route the application itself does not have: feature name -> the GET route that shows it is there.
OPTIONAL_FEATURES = {'research_reports': '/api/research/reports'}


def mode() -> str:
    if os.environ.get('TRACKER_LAB_ONLY') == '1':
        return 'lab'
    return 'demo' if os.environ.get('TRACKER_DEMO_MODE') == '1' else 'full'


def ledger_status() -> dict:
    path = portfolio_directory() / 'ledger.sqlite3'
    if not path.is_file():
        return {'active': False, 'revision': 0}
    try:
        with read_only_connection(path.resolve(), timeout=5) as db:
            if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='ledger_meta'").fetchone() is None:
                row = None
            else:
                row = db.execute('SELECT revision FROM ledger_meta WHERE id=1').fetchone()
    except (sqlite3.Error, OSError, LedgerBusy) as exc:
        logger.warning('app status could not read the ledger: %s', type(exc).__name__)
        return {'active': None, 'revision': None}
    revision = int(row[0]) if row else 0
    return {'active': revision > 0, 'revision': revision}


def present_features(app) -> list:
    """The optional features whose route ``app`` would answer: asked as a request would find it, without calling it
    (a list of ``app.routes`` does not show the routes of an included router)."""
    def answered(path):
        scope = {'type': 'http', 'method': 'GET', 'path': path, 'root_path': '', 'headers': []}
        return any(route.matches(scope)[0] is Match.FULL for route in app.router.routes)
    return [name for name, path in OPTIONAL_FEATURES.items() if answered(path)]


@router.get('/status')
def status(request: Request):
    # A plain ``def``: the SQLite read runs in a worker thread.
    body = {'mode': mode(), 'ledger': ledger_status(), 'version': request.app.version}
    features = present_features(request.app)
    if features:
        body['features'] = features
    named = extensions.status()
    if named is not None:
        body['extensions'] = named
    return body
