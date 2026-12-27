"""The price store of version 3: what becomes of a file of an earlier version, and its new tables (offline)."""
import sqlite3
import subprocess
import sys
from pathlib import Path

import pandas as pd
import pytest

from backtesting.contracts import CorporateAction
from backtesting.data.store import DataStore
from backtesting.storage import for_reading

DASHBOARD = Path(__file__).resolve().parents[2] / "dashboard"
OLD = """
CREATE TABLE daily_bars (symbol TEXT NOT NULL, date TEXT NOT NULL, open REAL, high REAL, low REAL, close REAL, volume REAL, amount REAL,
    pct_change REAL, turnover REAL, adjust TEXT DEFAULT 'qfq', created_at TEXT DEFAULT (datetime('now','localtime')), PRIMARY KEY (symbol, date, adjust));
CREATE TABLE bar_coverage (symbol TEXT NOT NULL, adjust TEXT NOT NULL, start_date TEXT NOT NULL, end_date TEXT NOT NULL, fetched_at TEXT NOT NULL,
    PRIMARY KEY (symbol, adjust, start_date));
CREATE TABLE bar_downloads (symbol TEXT NOT NULL, adjust TEXT NOT NULL, start_date TEXT NOT NULL, end_date TEXT NOT NULL, source TEXT NOT NULL, fetched_at TEXT NOT NULL);
"""


def old_file(path, series):
    """``series``: (symbol, adjust, first, last, source or None, price); a day per weekday. None: rows without a record."""
    with sqlite3.connect(path) as conn:
        conn.executescript(OLD)
        for symbol, adjust, first, last, source, price in series:
            for day in pd.bdate_range(first, last):
                conn.execute("INSERT OR REPLACE INTO daily_bars (symbol, date, open, high, low, close, volume, amount, pct_change, turnover, adjust, created_at) "
                             "VALUES (?, ?, ?, ?, ?, ?, 1000, 0, 0, 0, ?, '2024-12-31 20:00:00')", (symbol, str(day.date()), *[price] * 4, adjust))
            if source is not None:
                stamp = "2024-12-31T20:00:00"
                conn.execute("INSERT OR REPLACE INTO bar_coverage VALUES (?, ?, ?, ?, ?)", (symbol, adjust, first, last, stamp))
                conn.execute("INSERT INTO bar_downloads VALUES (?, ?, ?, ?, ?, ?)", (symbol, adjust, first, last, source, stamp))
    return str(path)


SERIES = [("SHA:600519", "qfq", "2024-01-02", "2024-01-31", "akshare.stock_zh_a_hist", 10.0), ("SHA:600519", "", "2024-01-02", "2024-01-31", "akshare.stock_zh_a_hist", 20.0),
          ("US:AAPL", "qfq", "2024-01-02", "2024-01-31", "yfinance", 30.0), ("US:AAPL", "", "2024-01-02", "2024-01-31", "yfinance", 40.0),
          ("SHA:510300", "hfq", "2024-01-02", "2024-01-31", "import", 50.0), ("0700.HK", "qfq", "2024-01-02", "2024-01-31", None, 60.0),
          ("SHE:000001", "", "2024-01-02", "2024-01-31", "import", 70.0), ("SHE:000002", "", "2024-01-02", "2024-01-31", "download", 80.0)]


def rows(path):
    with sqlite3.connect(path) as conn:
        return {(symbol, adjust): count for symbol, adjust, count in conn.execute("SELECT symbol, adjust, COUNT(*) FROM daily_bars GROUP BY symbol, adjust")}


@pytest.fixture
def path(tmp_path):
    return old_file(tmp_path / "bars.db", SERIES)


STAY = {("SHA:510300", "hfq"), ("SHE:000001", ""), ("SHA:600519", ""), ("SHE:000002", "")}


def test_what_was_downloaded_is_set_aside_and_what_was_imported_stays(path):
    """Adjusted downloads mean something else now, and Yahoo's "raw" US prices were divided by later splits. The mainland's and Hong
    Kong's 不复权 downloads were traded prices all along."""
    before = sum(rows(path).values())
    store = DataStore(path)
    after = rows(path)
    assert sum(after.values()) == before, "nothing is deleted"
    assert {key: count for key, count in after.items() if not key[1].startswith("old_")} == dict.fromkeys(STAY, 22)
    assert store.load_daily("SHA:600519", "2024-01-01", "2024-12-31", "qfq").empty and store.load_daily("US:AAPL", "2024-01-01", "2024-12-31", "").empty
    assert store.get_coverage("SHA:600519", "qfq") == [] and store.is_data_available("SHA:510300", "2024-01-02", "2024-01-31", "hfq")
    assert {item["symbol"] for item in store.list_available()} == {symbol for symbol, _ in STAY}


def test_an_import_inside_a_download_keeps_its_days(tmp_path):
    path = old_file(tmp_path / "bars.db", [("SHA:600519", "qfq", "2024-01-02", "2024-03-29", "akshare.stock_zh_a_hist", 10.0),
                                           ("SHA:600519", "qfq", "2024-02-01", "2024-02-29", "import", 11.0)])
    store = DataStore(path)
    kept = store.load_daily("SHA:600519", "2024-01-01", "2024-12-31", "qfq")
    assert (str(kept.index[0].date()), str(kept.index[-1].date())) == ("2024-02-01", "2024-02-29") and set(kept["close"]) == {11.0}
    assert [(first, last) for first, last, _ in store.get_coverage("SHA:600519", "qfq")] == [("2024-02-01", "2024-02-29")]
    assert store.get_sources("SHA:600519", "qfq", "2024-02-01", "2024-02-29") == ["import"]


def test_opening_it_again_changes_nothing(path):
    DataStore(path)
    once = rows(path)
    DataStore(path).save_daily("US:AAPL", frame("2024-01-02", 3), "")
    DataStore(path)
    assert rows(path) == {**once, ("US:AAPL", ""): 3}, "new rows are not renamed"
    with sqlite3.connect(path) as conn:
        assert conn.execute("PRAGMA user_version").fetchone() == (3,)


def test_two_processes_that_open_an_old_file_at_once(path):
    script = "import sys; sys.path.insert(0, sys.argv[1]); from backtesting.data.store import DataStore; print(len(DataStore(sys.argv[2]).old_series()))"
    running = [subprocess.Popen([sys.executable, "-c", script, str(DASHBOARD), path], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True) for _ in range(4)]
    done = [(process.communicate(timeout=60), process.returncode) for process in running]
    assert [out.strip() for (out, _), _ in done] == ["4"] * 4, done
    assert sum(rows(path).values()) == 22 * len(SERIES)


def test_a_file_opened_for_reading_is_shown_as_migrated_and_not_touched(path):
    content = Path(path).read_bytes()
    with for_reading():
        store = DataStore(path)
    assert store.read_only and store.load_daily("SHA:600519", "2024-01-01", "2024-12-31", "qfq").empty
    assert len(store.load_daily("SHA:510300", "2024-01-01", "2024-12-31", "hfq")) == 22 and len(store.old_series()) == 4
    assert store.is_data_available("SHA:510300", "2024-01-02", "2024-01-31", "hfq") and store.get_coverage("US:AAPL", "qfq") == []
    assert store.load_actions("SHA:600519") is None and store.load_checks() == {} and store.load_facts("SHA:600519") == {}
    assert Path(path).read_bytes() == content
    with pytest.raises(sqlite3.OperationalError):
        store.save_actions("SHA:600519", "2024-01-01", "2024-01-31", [], fetched_at="2024-02-01T00:00:00+08:00")
    writing = DataStore(path)
    assert store.old_series() == writing.old_series(), "the same view as after the migration"


def test_old_series_are_deleted_only_when_asked(path):
    store = DataStore(path)
    assert {"symbol": "US:AAPL", "adjust": "old_raw", "rows": 22, "first": "2024-01-02", "last": "2024-01-31"} in store.old_series()
    assert store.delete_old_series("US:AAPL") == 44 and store.delete_old_series() == 44 and store.old_series() == []
    assert rows(path) == dict.fromkeys(STAY, 22)


def frame(first, days, close=10.0):
    index = pd.bdate_range(first, periods=days, name="date")
    return pd.DataFrame({"open": close, "high": close, "low": close, "close": close, "volume": 1000.0}, index=index)


def test_events_are_kept_whole_for_the_days_they_were_asked_for(tmp_path):
    store = DataStore(str(tmp_path / "bars.db"))
    assert store.load_actions("SHA:600519") is None, "never asked, which is not the same as none"
    actions = [CorporateAction("2024-06-19", cash=30.876, reference_factor=0.98, checked=True, kinds=("cash",), sources=("tencent", "sina"), pay_date="2024-06-19")]
    store.save_actions("SHA:600519", "2024-01-01", "2024-12-31", actions, fetched_at="2025-01-01T00:00:00+08:00", answered=("tencent", "sina"), silent=("eastmoney",),
                       notes=[{"kind": "info", "day": None, "text": "x"}])
    found = store.load_actions("SHA:600519")
    assert found["actions"] == actions and (found["start"], found["end"], found["silent"]) == ("2024-01-01", "2024-12-31", ["eastmoney"])
    store.save_actions("SHA:600519", "2024-01-01", "2025-01-31", [], fetched_at="2025-02-01T00:00:00+08:00")
    assert store.load_actions("SHA:600519")["actions"] == [], "a later answer replaces the whole list"


def test_what_is_known_about_an_instrument_is_added_to(tmp_path):
    store = DataStore(str(tmp_path / "bars.db"))
    store.save_facts("SHA:600519", {"listed": "2001-08-27", "name": None})
    store.save_facts("SHA:600519", {"name": "贵州茅台", "listed": None})
    assert store.load_facts("SHA:600519") == {"listed": "2001-08-27", "name": "贵州茅台"}


def test_a_value_that_is_not_known_is_not_zero(tmp_path):
    store = DataStore(str(tmp_path / "bars.db"))
    store.save_daily("SHA:600519", frame("2024-01-02", 2), "")
    assert store.load_daily("SHA:600519", "2024-01-01", "2024-01-31", "")[["amount", "turnover", "pct_change"]].isna().all().all()
    assert store.load_dates("SHA:600519") == ["2024-01-02", "2024-01-03"]


def test_a_block_that_fails_writes_nothing(tmp_path):
    store = DataStore(str(tmp_path / "bars.db"))
    with pytest.raises(RuntimeError):
        with store.connect() as conn:
            conn.execute("INSERT INTO data_checks VALUES ('X', 'moves', 'ok', '{}', '2024-01-01')")
            raise RuntimeError
    assert store.load_checks() == {}


# -- an earlier version is started once more, and then this one again -----------------------------------------

def written_by_the_old_one(path, series):
    """What 4.2.0 does to a file of version 3: it writes its rows and records, and leaves the number of the file."""
    with sqlite3.connect(path) as conn:
        for symbol, adjust, first, last, source, price in series:
            for day in pd.bdate_range(first, last):
                conn.execute("INSERT OR REPLACE INTO daily_bars (symbol, date, open, high, low, close, volume, adjust) VALUES (?, ?, ?, ?, ?, ?, 1000, ?)",
                             (symbol, str(day.date()), *[price] * 4, adjust))
            conn.execute("INSERT OR REPLACE INTO bar_coverage VALUES (?, ?, ?, ?, '2025-02-01T20:00:00')", (symbol, adjust, first, last))
            conn.execute("INSERT INTO bar_downloads VALUES (?, ?, ?, ?, ?, '2025-02-01T20:00:00')", (symbol, adjust, first, last, source))


def looks(path):
    """The same for a reader, who changes nothing, and for a writer, who renames."""
    out = []
    for reading in (True, False):
        if reading:
            with for_reading():
                store = DataStore(path)
        else:
            store = DataStore(path)
        out.append({(row["symbol"], row["adjust"]): (row["rows"], row["first"], row["last"]) for row in store.old_series()})
        out[-1].update({(item["symbol"], held["adjust"]): (held["rows"], held["first"], held["last"], held["sources"])
                        for item in store.list_available() for held in item["adjustments"]})
        out[-1]["coverage"] = {symbol: [row[:2] for row in store.get_coverage(symbol, adjust)] for symbol, adjust in (("US:LRCX", ""), ("SHA:600519", "qfq"))}
    assert out[0] == out[1], "a page shows before the first write what the write makes of it"
    return out[1]


@pytest.mark.parametrize("name", ["yfinance", "download", "akshare.stock_us_daily"])
def test_rows_of_an_earlier_version_are_known_by_their_source_whenever_they_come(tmp_path, name):
    """New, back to 4.2.0, new again: the number of the file stays 3, and its rows were taken for traded prices and for an import. Its
    list writes "download" when it is brought up to date (S3): 138 shares of LRCX at 721.50 were 1,386 at 72.15."""
    path = str(tmp_path / "bars.db")
    store = DataStore(path)
    store.save_daily("US:LRCX", frame("2024-01-02", 23, close=700.0), "")
    store.record_download("US:LRCX", "", "2024-01-02", "2024-02-01", fetched_at="2025-01-01T20:00:00", source="tencent.newfqkline")
    written_by_the_old_one(path, [("US:LRCX", "", "2024-01-16", "2024-01-31", name, 70.0), ("SHA:600519", "qfq", "2024-01-02", "2024-01-31", "akshare.stock_zh_a_hist", 10.0),
                                  ("SHA:600519", "", "2024-01-02", "2024-01-31", "akshare.stock_zh_a_hist", 20.0)])
    found = looks(path)
    assert found[("US:LRCX", "old_raw")] == (12, "2024-01-16", "2024-01-31") and found[("US:LRCX", "")] == (11, "2024-01-02", "2024-02-01", ["tencent.newfqkline"])
    assert found[("SHA:600519", "old_qfq")][0] == 22 and ("SHA:600519", "qfq") not in found and found[("SHA:600519", "")][0] == 22
    assert found["coverage"] == {"US:LRCX": [("2024-01-02", "2024-01-15"), ("2024-02-01", "2024-02-01")], "SHA:600519": []}
    assert set(DataStore(path).load_daily("US:LRCX", "2024-01-01", "2024-12-31", "")["close"]) == {700.0}


@pytest.mark.parametrize("name", ["yfinance", "download"])
def test_what_this_version_downloads_afterwards_is_not_renamed(tmp_path, name):
    path = str(tmp_path / "bars.db")
    DataStore(path)
    written_by_the_old_one(path, [("US:LRCX", "", "2024-01-02", "2024-01-31", name, 70.0), ("IDX:SPX", "", "2024-01-02", "2024-01-31", name, 4700.0)])
    store = DataStore(path)
    assert rows(path) == {("US:LRCX", "old_raw"): 22, ("IDX:SPX", ""): 22}, "an index is not divided by anything"
    store.save_daily("US:LRCX", frame("2024-01-02", 22, close=700.0), "")
    store.record_download("US:LRCX", "", "2024-01-02", "2024-01-31", fetched_at="2025-03-01T20:00:00", source="yfinance.unsplit")
    for _ in range(2):
        assert set(DataStore(path).load_daily("US:LRCX", "2024-01-01", "2024-12-31", "")["close"]) == {700.0}
    written_by_the_old_one(path, [("US:LRCX", "", "2024-01-30", "2024-01-31", name, 70.0)])
    assert looks(path)[("US:LRCX", "")][:3] == (20, "2024-01-02", "2024-01-29"), "nor are the days around it"


def test_a_file_in_which_nothing_is_old_is_not_written_to(tmp_path):
    path = tmp_path / "bars.db"
    DataStore(str(path)).save_daily("US:LRCX", frame("2024-01-02", 22), "")
    before = path.read_bytes()
    DataStore(str(path))
    assert path.read_bytes() == before


def test_every_name_of_this_version_s_us_bars_is_known(tmp_path):
    """A source that is not in the list would have its bars set aside the next time the store is opened."""
    from backtesting.data import loader, store as stores, symbols
    names = {symbols.PROVIDER_SINA_US, symbols.PROVIDER_TENCENT, loader.PROVIDER_YAHOO_RAW, stores.UNNAMED, stores.IMPORT}
    assert names == set(stores.OURS) and symbols.PROVIDER_YAHOO not in names
    path = str(tmp_path / "bars.db")
    for number, name in enumerate(stores.OURS):
        store = DataStore(path)
        store.save_daily(f"US:T{number}", frame("2024-01-02", 22, close=700.0), "")
        store.record_download(f"US:T{number}", "", "2024-01-02", "2024-01-31", fetched_at="2025-03-01T20:00:00", source=name)
    assert set(rows(path)) == {(f"US:T{number}", "") for number in range(len(stores.OURS))} and DataStore(path).old_series() == []


def test_the_short_spelling_of_the_earlier_version_is_set_aside_too(tmp_path):
    """It stored what was typed: LRCX beside US:LRCX."""
    path = str(tmp_path / "bars.db")
    DataStore(path)
    written_by_the_old_one(path, [("LRCX", "", "2024-01-02", "2024-01-31", "download", 70.0), ("600519", "", "2024-01-02", "2024-01-31", "download", 20.0)])
    DataStore(path)
    assert rows(path) == {("LRCX", "old_raw"): 22, ("600519", ""): 22}
