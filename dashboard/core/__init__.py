"""Shared core of the dashboard."""
from core import js_engine_guard as _js_engine_guard
from core import sqlite_guard as _sqlite_guard

_js_engine_guard.install()    # before akshare is imported: V8 in worker threads ended the whole process
_sqlite_guard.install()    # before the first connection; does nothing except on SQLite 3.51.0 and 3.51.1
