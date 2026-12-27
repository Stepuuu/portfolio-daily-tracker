"""A program that is killed in the middle of a write leaves a journal beside the file. The next start undoes it, and so does the first read
of whoever comes earlier: nothing answers an error until something is written (offline, with real kills)."""
import json
import os
import signal
import sqlite3
import subprocess
import sys
from pathlib import Path

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from backtesting import storage
from backtesting.data.store import DataStore
from backtesting.history import BacktestHistoryStore
from backtesting.storage import for_reading
from backtesting.strategies.library import Library
from tests.backtesting.test_store_v3 import DASHBOARD, STAY, old_file, rows

STOCKS = [f"SHA:6000{number:02d}" for number in range(40)]
SERIES = [(ticker, adjust, "2020-01-02", "2023-12-29", "akshare.stock_zh_a_hist", 10.0) for ticker in STOCKS for adjust in ("qfq", "")]
TOTAL = len(pd.bdate_range("2020-01-02", "2023-12-29")) * len(SERIES)

# Opens the file for writing, as the first run after an update does, says where the renaming is and waits there to be killed. A small cache
# makes SQLite write into the file before the end, as it does with many stocks.
RENAMING = """
import sqlite3, sys, time
sys.path.insert(0, sys.argv[1])
from backtesting.data.store import DataStore
path, stop = sys.argv[2], int(sys.argv[3])
real, seen = sqlite3.connect, [0]

class Slow(sqlite3.Connection):
    def execute(self, sql, *rest):
        found = super().execute(sql, *rest)
        if sql.startswith(("UPDATE OR REPLACE daily_bars", "CREATE INDEX", "PRAGMA user_version = ")):
            seen[0] += 1
            if seen[0] == stop:
                print("here", sql[:30], flush=True)
                time.sleep(60)
        return found

def connect(*args, **kwargs):
    conn = real(*args, **{**kwargs, "factory": Slow})
    conn.execute("PRAGMA cache_size = 5")
    return conn

sqlite3.connect = connect
DataStore(path)
print("done", flush=True)
"""


def killed(script, *arguments, how=signal.SIGKILL):
    """Run ``script`` until it says "here", then end it as the system does when the machine is switched off."""
    process = subprocess.Popen([sys.executable, "-c", script, str(DASHBOARD), *map(str, arguments)], stdout=subprocess.PIPE, text=True)
    said = process.stdout.readline()
    assert said.startswith("here"), said
    process.send_signal(how)
    process.wait(30)


def journal(path):
    return storage.left_behind(path)


@pytest.fixture(scope="module")
def cache(tmp_path_factory):
    """The file of an earlier version with 40 stocks; copied for each test."""
    return Path(old_file(tmp_path_factory.mktemp("old") / "bars.db", SERIES)).read_bytes()


# The 1st series renamed, the 7th, all 40, the new index half made, the last statement before the end.
@pytest.mark.parametrize("stop", [1, 7, 40, 41, 43])
def test_a_kill_while_the_old_bars_are_renamed(tmp_path, cache, stop):
    path = tmp_path / "bars.db"
    path.write_bytes(cache)
    killed(RENAMING, path, stop)
    assert journal(path), "the file holds half of the change"
    with pytest.raises(sqlite3.OperationalError):
        sqlite3.connect(f"file:{path}?mode=ro", uri=True).execute("SELECT COUNT(*) FROM daily_bars").fetchone()
    with for_reading():
        store = DataStore(str(path))                       # what every page of the data does first
        assert len(store.list_available()) == 40 and len(store.old_series()) == 40
        assert len(store.load_daily(STOCKS[0], "2020-01-01", "2023-12-31", "")) == TOTAL // len(SERIES)
    assert not journal(path) and rows(str(path)) == {(ticker, adjust): TOTAL // len(SERIES) for ticker in STOCKS for adjust in ("qfq", "")}, "the old state, whole"
    DataStore(str(path))
    assert rows(str(path)) == {(ticker, adjust): TOTAL // len(SERIES) for ticker in STOCKS for adjust in ("old_qfq", "")}, "and the next write finishes it"


WRITING = """
import sqlite3, sys, time
conn = sqlite3.connect(sys.argv[2], isolation_level=None)
conn.execute("PRAGMA cache_size = 5")
conn.execute("BEGIN IMMEDIATE")
conn.execute("CREATE TABLE IF NOT EXISTS filler (text TEXT)")
conn.executemany("INSERT INTO filler VALUES (?)", [("x" * 900,)] * 2000)
print("here", flush=True)
time.sleep(60)
"""


@pytest.fixture
def folder(tmp_path, monkeypatch):
    monkeypatch.setenv("TRACKER_BACKTEST_DIR", str(tmp_path / "bt"))
    monkeypatch.setenv("TRACKER_STRATEGY_DIR", str(tmp_path / "own"))
    monkeypatch.setenv("PORTFOLIO_DIR", str(tmp_path / "portfolio"))
    monkeypatch.setenv("TRACKER_LAB_DIR", str(tmp_path / "lab"))
    monkeypatch.delenv("TRACKER_DEMO_MODE", raising=False)
    (tmp_path / "bt").mkdir()
    return tmp_path / "bt"


RULE = {"kind": "rule", "rule": {"version": 2, "entry": {"rule": "always"}, "exits": [], "position_pct": 100}}


def filled():
    """Every database of the backtester with something in it: what each file has to say afterwards."""
    old_file(storage.bars_db_path(), [("SHA:600519", "", "2024-01-02", "2024-01-31", "akshare.stock_zh_a_hist", 20.0)])
    DataStore()
    BacktestHistoryStore().save_run({"run_id": "r1", "strategy_name": "x", "primary_symbol": "600519"})
    from backtesting.strategies.library import open_library
    open_library().create("我的规则", RULE)


def read_all():
    from backtesting.strategies.library import open_library
    with for_reading():
        return (len(DataStore().load_dates("SHA:600519")), len(BacktestHistoryStore().list_runs()),
                [item["versions"] for item in open_library().items()])


@pytest.mark.parametrize("linked", [False, True], ids=["a file", "a link"])
@pytest.mark.parametrize("name", [storage.BARS_FILE, storage.HISTORY_FILE, storage.LIBRARY_FILE])
def test_every_database_is_put_right_by_its_first_reader(folder, name, linked, tmp_path):
    """``linked``: the file lies on another disk. SQLite writes the journal beside the file, not beside the link (s1-6): every page was "507"."""
    filled()
    if linked:
        (tmp_path / "disk").mkdir()
        (folder / name).rename(tmp_path / "disk" / "other name.db")
        (folder / name).symlink_to(tmp_path / "disk" / "other name.db")
    killed(WRITING, folder / name)
    assert journal(folder / name)
    assert read_all() == (22, 1, [1]) and not journal(folder / name)
    assert (folder / name).is_symlink() is linked
    with sqlite3.connect(folder / name) as conn:
        assert conn.execute("SELECT COUNT(*) FROM sqlite_master WHERE name = 'filler'").fetchone() == (0,)


def test_the_start_of_the_service_undoes_it_through_a_link_too(folder, tmp_path):
    filled()
    (tmp_path / "disk").mkdir()
    (folder / storage.BARS_FILE).rename(tmp_path / "disk" / "bars.db")
    (folder / storage.BARS_FILE).symlink_to(tmp_path / "disk" / "bars.db")
    killed(WRITING, folder / storage.BARS_FILE)
    assert storage.undo_unfinished_writes() == [storage.BARS_FILE] and not journal(folder / storage.BARS_FILE)


@pytest.mark.parametrize("alone", ["1", "0"])
def test_the_next_start_puts_all_of_them_right(folder, monkeypatch, alone):
    """Also when the research part runs alone."""
    from backend import features
    from backend.main import app
    monkeypatch.setenv("TRACKER_LAB_ONLY", "1")            # the rest of the application is not what is tested here
    monkeypatch.setattr(features, "background_tasks", features.research_tasks)
    monkeypatch.setenv("TRACKER_DEMO_MODE", "0")
    filled()
    for name in (storage.BARS_FILE, storage.HISTORY_FILE, storage.LIBRARY_FILE):
        killed(WRITING, folder / name, how=signal.SIGTERM if alone == "0" else signal.SIGKILL)
    with TestClient(app, base_url="http://localhost"):
        assert not any(journal(folder / name) for name in os.listdir(folder)), "before the first request"
    assert read_all() == (22, 1, [1])


def test_the_pages_answer_with_a_journal_beside_the_bars(folder, monkeypatch):
    """The service was already running (another program was killed): the first request is answered, not only the ones after a run."""
    from backend.main import app
    monkeypatch.setenv("TRACKER_LAB_ONLY", "1")
    filled()
    with TestClient(app, base_url="http://localhost") as client:
        for path in ("/data/catalog", "/data/series/SHA:600519", "/data/cache", "/data/symbols", "/data/quality/SHA:600519", "/data/stats/SHA:600519"):
            killed(WRITING, folder / storage.BARS_FILE)
            answer = client.get("/api/backtest" + path)
            assert answer.status_code == 200, (path, answer.text)
        killed(WRITING, folder / storage.BARS_FILE)
        body = {"ticker": "600519", "preset": "ma_trend", "period": "3y"}
        assert client.post("/api/backtest/runs/preflight", json=body).status_code == 200


def test_a_reader_waits_for_a_writer_that_is_alive(folder):
    """A journal is there during every write: it is not taken for one that was left behind."""
    filled()
    process = subprocess.Popen([sys.executable, "-c", WRITING.replace("time.sleep(60)", 'time.sleep(0.5); conn.execute("COMMIT"); print("done", flush=True)'),
                                str(DASHBOARD), str(folder / storage.HISTORY_FILE)], stdout=subprocess.PIPE, text=True)
    assert process.stdout.readline().startswith("here") and journal(folder / storage.HISTORY_FILE)
    storage.undo_unfinished_writes()
    assert process.stdout.readline().startswith("done")
    process.wait(30)
    with sqlite3.connect(folder / storage.HISTORY_FILE) as conn:
        assert conn.execute("SELECT COUNT(*) FROM filler").fetchone() == (2000,), "what it wrote is there"


def test_nothing_is_done_to_a_file_without_a_journal(folder):
    filled()
    before = {path.name: path.read_bytes() for path in folder.iterdir()}
    assert storage.undo_unfinished_writes() == [] and read_all() == (22, 1, [1])
    assert {path.name: path.read_bytes() for path in folder.iterdir()} == before


def test_a_file_that_cannot_be_put_right_is_said(folder):
    """The folder can be read but not written: the reader gets SQLite's own error, not an endless loop."""
    if os.geteuid() == 0:
        pytest.skip("root may write everywhere")
    filled()
    killed(WRITING, folder / storage.BARS_FILE)
    folder.chmod(0o500)
    try:
        with pytest.raises(sqlite3.OperationalError):
            storage.open_for_reading(folder / storage.BARS_FILE)
        assert storage.undo_unfinished_writes() == []
    finally:
        folder.chmod(0o700)
