"""Dividends nobody was asked for are unknown, not none (s1-3). A stock that version 4.2.0 downloaded has its bars in the store and no word about
its dividends: the page called its returns "with dividends", and said that it had never paid any."""
import pytest

from backtesting import storage
from backtesting.data import holding
from backtesting.data.catalogue import catalogue
from backtesting.data.store import DataStore
from tests.backtesting.test_data_routes import client, finished, ok, refused, world  # noqa: F401  (fixtures)
from tests.fake_market import EX_DATE, TICKER, rows_of

BASE = "/api/backtest/data"
START, END = "2023-06-01", "2024-06-28"


def forget(world, first=None, last=None):  # noqa: F811
    """The store as 4.2.0 leaves it: bars, and nobody asked; or asked for some of the days only."""
    with world.store.connect() as conn:
        if first is None:
            conn.execute("DELETE FROM action_coverage")
            conn.execute("DELETE FROM corporate_actions")
            conn.execute("DELETE FROM data_checks")
        else:
            conn.execute("UPDATE action_coverage SET start_date=?, end_date=?", (first, last))
            conn.execute("DELETE FROM corporate_actions WHERE ex_date NOT BETWEEN ? AND ?", (first, last))


@pytest.fixture
def before(world):  # noqa: F811
    world.load(START, END)
    forget(world)
    return world


def test_no_figure_is_called_with_dividends(client, before):  # noqa: F811
    stats = ok(client.get(f"{BASE}/stats/{TICKER}"))
    assert stats["dividends"] is False and "还没有问过分红和拆股" in stats["dividends_note"]
    assert (stats["dividends_12m"], stats["dividend_yield"]) == (None, None) and not any(row["dividends"] for row in stats["spans"] + stats["yearly"])
    answer = ok(client.get(f"{BASE}/series/{TICKER}"))
    assert (answer["events"], answer["events_known"]) == ([], False)
    check = next(check for check in ok(client.get(f"{BASE}/quality/{TICKER}"))["checks"] if check["id"] == "events")
    assert check["status"] == "unknown" and "还没有问过" in check["text"]


def test_the_list_says_so_and_has_a_button_for_all_of_them(client, before):  # noqa: F811
    listed = ok(client.get(f"{BASE}/catalog"))
    item = listed["items"][0]
    assert (item["events"], item["word"], item["unasked"], item["status"]) == (None, "还没有问过分红", True, "unknown")
    assert listed["unasked_note"]["count"] == 1 and "1 只股票还没有问过" in listed["unasked_note"]["text"]
    before.moment = before.moment.replace(day=2)
    job = finished(client, client.post(f"{BASE}/update", json={"tickers": "unasked"}).json())
    assert [item["status"] for item in job["items"]] == ["done"]
    listed = ok(client.get(f"{BASE}/catalog"))
    assert listed["unasked_note"] is None and (listed["items"][0]["events"], listed["items"][0]["unasked"]) == (1, False)
    stats = ok(client.get(f"{BASE}/stats/{TICKER}"))
    assert stats["dividends"] and stats["dividends_note"] is None and stats["dividends_12m"] == 2.0 and all(row["dividends"] for row in stats["spans"])
    assert "已经问过" in refused(client.post(f"{BASE}/update", json={"tickers": "unasked"}), 422)


def test_a_part_that_was_not_asked_for_is_named(client, world):  # noqa: F811
    """The older days were imported or stored by an earlier version; the last year is known."""
    world.load(START, END)
    forget(world, "2024-01-02", END)
    stats = ok(client.get(f"{BASE}/stats/{TICKER}"))
    assert stats["dividends"] is False and "只问过 2024-01-02 到 2024-06-28 的分红" in stats["dividends_note"]
    assert {row["year"]: row["dividends"] for row in stats["yearly"]} == {2023: False, 2024: False}            # 2024 is counted from the last close of 2023
    assert ok(client.get(f"{BASE}/catalog"))["items"][0]["word"] == "有些日子没有问过分红"
    assert ok(client.get(f"{BASE}/series/{TICKER}?start=2024-02-01"))["events_known"] is True
    assert ok(client.get(f"{BASE}/series/{TICKER}"))["events_known"] is False


def test_beside_another_stock_its_line_is_told_to_be_too_low(client, world):  # noqa: F811
    world.market.tencent["sh600519"] = rows_of(list(world.closes), close=30.0, volume=1e5)
    world.load(START, END)
    world.repo.load_market("SHA:600519", START, END)
    pair = f"{BASE}/compare?tickers={TICKER},SHA:600519"
    assert ok(client.get(pair))["warnings"] == [] and all(line["dividends"] for line in ok(client.get(pair))["lines"])
    with world.store.connect() as conn:
        conn.execute("DELETE FROM action_coverage WHERE symbol=?", (TICKER,))
    answer = ok(client.get(pair))
    assert [line["dividends"] for line in answer["lines"]] == [False, True] and "先更新再比" in answer["warnings"][0]


def test_a_total_return_index_has_its_dividends_and_a_price_index_has_none():
    total, plain = (holding.Held(None, None, "CNY", kind) for kind in ("total_return", "index"))
    held = type("M", (), {"coverage": None})()
    assert total._replace(market=held).dividends_known("2024-01-02", "2024-06-28") and not plain._replace(market=held).dividends_known("2024-01-02", "2024-06-28")


def test_a_run_asks_for_them_by_itself(before):
    market = before.load(START, END)
    assert [action.ex_date for action in market.actions] == [EX_DATE] and before.store.load_actions(TICKER) is not None
    assert catalogue(before.store, now=before.moment)[0]["events"] == 1


def test_his_own_prices_are_no_failure_of_an_update(client, world):  # noqa: F811
    """He chose his own prices: "all" leaves the stock out, and by name it is asked for its dividends only (s1-5)."""
    world.load(START, END)
    world.store.save_check(TICKER, "import_choice", "ok", {"keep": "import"}, "2024-07-01T12:00:00+08:00")
    world.later(days=3)
    before = world.store.load_daily(TICKER, START, "2024-12-31", "")
    job = finished(client, client.post(f"{BASE}/update", json={"tickers": [TICKER]}).json())
    assert job["items"][0]["status"] == "done" and "只用自己导入的价格" in job["items"][0]["message"] and job["items"][0]["last"] == END
    assert world.store.load_daily(TICKER, START, "2024-12-31", "").equals(before) and world.store.load_actions(TICKER)["fetched_at"] > "2024-07-03"
    assert "用自己导入的价格" in refused(client.post(f"{BASE}/update", json={"tickers": "all"}), 422)
    assert ok(client.get(f"{BASE}/catalog"))["items"][0]["keep"] == "import"


def test_the_overview_of_an_old_file_knows_that_nobody_was_asked(tmp_path, monkeypatch):
    """The file of version 4.2.0, only read: nothing is written, and the list says it."""
    monkeypatch.setenv("TRACKER_BACKTEST_DIR", str(tmp_path))
    store = DataStore(storage.bars_db_path())
    store.save_daily(TICKER, rows_frame(), "")
    store.record_coverage(TICKER, "", "2024-01-02", "2024-01-31", source="tencent.newfqkline")
    with storage.for_reading():
        item = catalogue(DataStore(storage.bars_db_path()))[0]
    assert (item["events"], item["word"]) == (None, "还没有问过分红")


def rows_frame():
    import pandas as pd
    return pd.DataFrame(10.0, index=pd.bdate_range("2024-01-02", "2024-01-31", name="date"), columns=["open", "high", "low", "close", "volume"])
