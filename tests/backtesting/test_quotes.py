"""The figures beside each row of the list, in one answer (s1-8). The page asked for the bars of every stock: 200 stocks were 200 requests, and the
last figures came after 12 seconds, on every visit."""
import json

import pandas as pd
import pytest

from backtesting.data import quotes as module
from backtesting.data.catalogue import series
from backtesting.data.quotes import quotes
from backtesting.data.store import DataStore
from backtesting.storage import for_reading
from tests.backtesting.test_catalogue import many
from tests.backtesting.test_data_routes import client, ok, refused, world  # noqa: F401  (fixtures)
from tests.fake_market import EX_DATE, TICKER, rows_of

BASE = "/api/backtest/data"
START, END = "2023-02-01", "2024-06-28"


def as_the_page_did(store, ticker, now):
    """What bars3.quoteOf makes of the whole series: close times factor, the year from the last day on or before the same day a year ago."""
    found = series(store, ticker, now=now)
    grown = pd.Series([None if close is None else close * factor for close, factor in zip(found["close"], found["factor"])], index=found["dates"], dtype=float).ffill()
    begin = str((pd.Timestamp(found["dates"][-1]) - pd.DateOffset(years=1)).date())
    from_day = [day for day in found["dates"] if day <= begin]
    return {"last": found["dates"][-1], "close": found["close"][-1], "change": grown.iloc[-1] / grown.iloc[-2] - 1,
            "year": grown.iloc[-1] / grown[from_day[-1]] - 1 if from_day else None}


def test_the_figures_are_those_the_page_worked_out_from_all_bars(world):  # noqa: F811
    world.load(START, END)
    found = quotes(world.store)[TICKER]
    before = as_the_page_did(world.store, TICKER, world.moment)
    assert (found["last"], found["close"]) == (before["last"], before["close"]) == (END, world.closes[END])
    assert found["change"] == pytest.approx(before["change"], abs=1e-7) and found["year"] == pytest.approx(before["year"], abs=1e-7)
    day = max(day for day in world.closes if day <= "2023-06-28")
    base = world.closes[max(day for day in world.closes if day < EX_DATE)]
    assert found["year"] == pytest.approx(world.closes[END] / world.closes[day] * base / (base - 2) - 1, abs=1e-6), "with the dividend of 2.00"
    assert len(found["spark"]) == 40 and found["spark"][0] == 1 and found["spark"][-1] == pytest.approx(1 + found["year"], abs=1e-6) and found["dividends"]


def test_the_year_is_that_of_the_stock_s_page(client, world):  # noqa: F811
    world.load(START, END)
    year = next(row for row in ok(client.get(f"{BASE}/stats/{TICKER}"))["spans"] if row["key"] == "1y")
    assert ok(client.get(f"{BASE}/quotes"))["quotes"][TICKER]["year"] == pytest.approx(year["total_return"], abs=1e-6)


def test_a_stock_with_less_than_a_year_has_no_year(world):  # noqa: F811
    world.load("2024-01-02", END)
    found = quotes(world.store)[TICKER]
    assert found["year"] is None and found["change"] is not None and 1 < len(found["spark"]) <= 40


def test_a_day_of_a_halt_has_no_price(world):  # noqa: F811
    world.load(START, END)
    bars = world.store.load_daily(TICKER, "2024-06-27", END, "")
    bars.loc[bars.index[-1], ["open", "high", "low", "close", "volume"]] = [*[bars["close"].iloc[0]] * 4, 0]
    world.store.save_daily(TICKER, bars, "")
    found = quotes(world.store)[TICKER]
    assert (found["close"], found["change"], found["last"]) == (None, None, END) and found["year"] is not None


def test_dividends_nobody_asked_for(world):  # noqa: F811
    world.load(START, END)
    assert quotes(world.store)[TICKER]["dividends"]
    with world.store.connect() as conn:
        conn.execute("DELETE FROM action_coverage")
        conn.execute("DELETE FROM corporate_actions")
    found = quotes(world.store)[TICKER]
    assert not found["dividends"] and found["year"] == pytest.approx(world.closes[END] / world.closes[max(day for day in world.closes if day <= "2023-06-28")] - 1, abs=1e-6)


def test_each_is_worked_out_once_until_its_bars_or_events_change(world, monkeypatch):  # noqa: F811
    many(world.store, 30)
    world.load(START, END)
    made, real = [], module._quote
    monkeypatch.setattr(module, "_quote", lambda conn, ticker, *rest: made.append(ticker) or real(conn, ticker, *rest))
    with for_reading():
        store = DataStore(str(world.path)) if hasattr(world, "path") else world.store
        assert len(quotes(store)) == 31 and len(made) == 31
        made.clear()
        first = quotes(store)
        assert made == []
    stored = world.store.load_actions(TICKER)
    world.store.save_actions(TICKER, stored["start"], stored["end"], [], fetched_at="2024-07-02T20:00:00+08:00", rules=stored["rules"])
    assert quotes(world.store)[TICKER]["year"] < first[TICKER]["year"] and made == [TICKER], "the dividend is gone, so another year"
    made.clear()
    world.later(days=1)
    world.load(START, "2024-07-01")
    assert quotes(world.store)[TICKER]["last"] == "2024-07-01" and set(made) == {TICKER}


def test_one_connection_and_a_year_of_bars_for_each(world, monkeypatch):  # noqa: F811
    """By the work, not by the clock."""
    import sqlite3
    many(world.store)
    opened, real, asked = [], sqlite3.connect, []

    def connect(*args, **kwargs):
        opened.append(args[0])
        conn = real(*args, **kwargs)
        conn.set_trace_callback(asked.append)
        return conn
    monkeypatch.setattr(sqlite3, "connect", connect)
    quotes(world.store)
    assert len(opened) == 1 and len([sql for sql in asked if "daily_bars" in sql]) <= 40 * 3 + 6


def test_the_route(client, world):  # noqa: F811
    assert ok(client.get(f"{BASE}/quotes")) == {"quotes": {}}
    world.load(START, END)
    answer = client.get(f"{BASE}/quotes?tickers=600000,SHA:600519")
    assert set(ok(answer)["quotes"]) == {TICKER, "SHA:600519"} and answer.json()["quotes"]["SHA:600519"] is None
    assert json.loads(json.dumps(answer.json(), allow_nan=False))
    refused(client.get(f"{BASE}/quotes?tickers=???"), 422)


def test_a_money_market_fund_has_no_year(client, world):  # noqa: F811
    """What it earned is in no price: 0.0 % would be wrong (n1-4)."""
    world.load(START, END)
    earned = " ".join(f"{day.date()} 0.5" for day in pd.date_range("2023-01-01", END))
    stored = world.store.load_actions(TICKER)
    note = {"kind": "blind", "day": None, "text": "这是货币基金", "income": earned}
    world.store.save_actions(TICKER, stored["start"], stored["end"], [], fetched_at="2024-07-02T20:00:00+08:00", rules=stored["rules"], notes=[note])
    assert ok(client.get(f"{BASE}/quotes"))["quotes"][TICKER]["year"] is None
    stats = ok(client.get(f"{BASE}/stats/{TICKER}"))
    assert "2023-06-28 到 2024-06-28 合计约 1.83%" in stats["notes"][0] and stats["dividends"] is False and stats["dividends_note"] is None
    assert {row["sharpe"] for row in stats["spans"]} == {None}
    world.market.tencent["sh600519"] = rows_of(list(world.closes), close=30.0, volume=1e5)
    world.repo.load_market("SHA:600519", START, END)
    beside = ok(client.get(f"{BASE}/compare?tickers={TICKER},SHA:600519&start=2024-01-02&end={END}"))
    assert any("2024-01-02 到 2024-06-28 合计约 0.89%" in text for text in beside["warnings"]) and not any("还没有问过" in text for text in beside["warnings"])
    assert [line["dividends"] for line in beside["lines"]] == [False, True]


def test_less_than_a_year_is_not_made_a_year(client, world):  # noqa: F811
    """Ruling of c: a yearly figure from 360 days on (n2-2)."""
    world.market.tencent["sh600519"] = rows_of(list(world.closes), close=30.0, volume=1e5)
    world.load("2024-01-02", END), world.repo.load_market("SHA:600519", "2024-01-02", END)
    beside = ok(client.get(f"{BASE}/compare?tickers={TICKER},SHA:600519"))
    assert [line["annualized_return"] for line in beside["lines"]] == [None, None] and beside["lines"][0]["total_return"] is not None
    assert all(row["annualized_return"] is None for row in ok(client.get(f"{BASE}/stats/{TICKER}"))["spans"])
