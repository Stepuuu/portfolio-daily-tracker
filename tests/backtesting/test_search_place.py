"""The search of a field inside the backtest (f3-9): stored stocks and the examples are found by the names the program shows, also those of Hong Kong and
the US, and nobody is asked on which US exchange a stock is listed. And what stands in the list of stored prices (f3-13)."""
import pandas as pd
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.api import instruments
from backtesting.data.store import DataStore
from core.market import search as application
from tests.backtesting.test_data_routes import client, finished, ok, world  # noqa: F401  (fixtures)

BASE = "/api/backtest/data"


@pytest.fixture
def search(world, monkeypatch, tmp_path):  # noqa: F811
    """Stored: GE under the Chinese name that came with its prices, 00941, and 600519 without a name. The list of the mainland exchange has two names."""
    monkeypatch.setenv("PORTFOLIO_DIR", str(tmp_path / "portfolio"))
    frame = pd.DataFrame(10.0, index=pd.bdate_range("2024-01-02", periods=5, name="date"), columns=["open", "high", "low", "close", "volume"])
    for ticker, name in (("US:GE", "GE航天"), ("HKG:00941", "中国移动"), ("SHA:600519", None), ("IDX:000300", None)):
        world.store.save_daily(ticker, frame, "")
        world.store.record_coverage(ticker, "", "2024-01-02", "2024-01-08", source="tencent.newfqkline")
        if name:
            world.store.save_facts(ticker, {"name": name})
    lists = {"a_stock": lambda: [("600941", "中国移动"), ("000001", "平安银行")], "etf": lambda: []}
    index = application.SymbolIndex(lists, min_rows={"a_stock": 1, "etf": 0})
    index.refresh()
    monkeypatch.setattr(application, "_index", index)
    app = FastAPI()
    app.include_router(instruments.router, prefix="/api/instruments")
    asked = TestClient(app)

    def answer(q, place="backtest", **more):
        found = asked.get("/api/instruments/search", params={"q": q, **({"place": place} if place else {}), **more})
        assert found.status_code == 200, found.text
        return found.json()["results"]
    return answer


@pytest.mark.parametrize("text, first", [
    ("GE航天", ("US:GE", "GE航天", "stored")), ("ge", ("US:GE", "GE航天", "stored")), ("航天", ("US:GE", "GE航天", "stored")), ("中国移动", ("HKG:00941", "中国移动", "stored")),
    ("941", ("HKG:00941", "中国移动", "stored")), ("苹果", ("US:AAPL", "苹果", "known")), ("腾讯", ("HKG:00700", "腾讯控股", "known")), ("茅台", ("SHA:600519", "贵州茅台", "stored")),
    ("沪深300ETF", ("SHA:510300", "沪深300ETF", "known")), ("AAPL", ("US:AAPL", "苹果", "known")), ("nasdaq:aapl", ("US:AAPL", "苹果", "known")), ("MU", ("US:MU", None, "input")),
    ("BRK-B", ("US:BRK.B", "伯克希尔", "known"))])
def test_the_names_the_program_shows_are_found(search, text, first):
    row = search(text)[0]
    assert (row["ticker"], row["name"], row["matched_by"]) == first and row["supported"] and not row["needs_confirmation"], row


def test_no_exchange_is_asked_for(search):
    rows = search("MU")
    assert [row["ticker"] for row in rows] == ["US:MU"] and rows[0]["exchange"] == "US", "one row, not one for each exchange"
    outside = search("MU", place=None)
    assert {row["ticker"] for row in outside} == {"NASDAQ:MU", "NYSE:MU"} and all(row["needs_confirmation"] for row in outside), "the ledger still has to know"


def test_the_list_of_the_exchange_comes_after(search):
    assert [row["ticker"] for row in search("中国移动")] == ["HKG:00941", "SHA:600941"]
    assert search("平安")[0]["ticker"] == "SHE:000001" and search("000001")[0]["ticker"] == "SHE:000001"


def test_what_cannot_be_tested_says_why(search):
    row = next(row for row in search("430047"))
    assert not row["supported"] and row["reason"]


def test_an_empty_field_lists_what_is_stored(search):
    assert {row["ticker"] for row in search("")} == {"US:GE", "HKG:00941", "SHA:600519"}
    assert len(search("", limit=2)) == 2


def test_a_file_that_cannot_be_read_is_no_error(search, monkeypatch):
    from backtesting.data import catalogue
    monkeypatch.setattr(catalogue, "chosen_series", lambda *given: 1 / 0)
    assert search("苹果")[0]["ticker"] == "US:AAPL"


def test_the_program_s_own_indices_are_not_listed(search, client, world):  # noqa: F811
    """Nobody asked for 沪深300: a run was compared with it, three years ago, and it stood in the list as "old"."""
    listed = lambda: [item["ticker"] for item in ok(client.get(f"{BASE}/catalog"))["items"]]                    # noqa: E731
    assert "IDX:000300" not in listed() and "US:GE" in listed()
    world.market.tencent["sh000300"] = [["2024-06-27", "3500", "3500", "3500", "3500", "1000"], ["2024-06-28", "3510", "3510", "3510", "3510", "1000"]]
    finished(client, client.post(f"{BASE}/update", json={"tickers": ["IDX:000300"]}).json())
    assert "IDX:000300" in listed(), "he asked for it by its code"


def test_an_index_he_imported_or_tested_is_listed(search, client, world, monkeypatch):  # noqa: F811
    from backend.api import backtest_data
    listed = lambda: [item["ticker"] for item in ok(client.get(f"{BASE}/catalog"))["items"]]                    # noqa: E731
    monkeypatch.setattr(backtest_data, "_run_counts", lambda: {"IDX:000300": 2})
    assert "IDX:000300" in listed()
    monkeypatch.setattr(backtest_data, "_run_counts", lambda: {})
    assert "IDX:000300" not in listed()
    frame = pd.DataFrame(10.0, index=pd.bdate_range("2024-02-05", periods=3, name="date"), columns=["open", "high", "low", "close", "volume"])
    store = DataStore(world.store.db_path)
    store.save_daily("IDX:000300", frame, "")
    store.record_coverage("IDX:000300", "", "2024-02-05", "2024-02-07")
    assert "IDX:000300" in listed()


def test_all_does_not_ask_for_them(search, client, world):  # noqa: F811
    job = finished(client, client.post(f"{BASE}/update", json={"tickers": "all"}).json())
    assert {item["ticker"] for item in job["items"]} == {"US:GE", "HKG:00941", "SHA:600519"}
