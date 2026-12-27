"""Stored dividends and splits belong to the rules by which the answers of the sources were read: other rules, or a new row in the table of spin-offs,
and they are read anew, however old the days are. "Download again" asks the sources whatever is kept in memory (offline)."""
import sqlite3

import pandas as pd
import pytest

from backtesting.data import actions, sources, spin_offs
from backtesting.data.catalogue import catalogue, quality
from backtesting.data.spin_offs import SpinOff
from backtesting.data.store import DataStore
from backtesting.storage import for_reading
from core.lab_data import cached_records
from tests.backtesting.test_data_routes import client, finished, world  # noqa: F401  (fixtures)
from tests.fake_market import END, EX_DATE, START, TICKER, rows_of

BASE = "/api/backtest/data"
OLD = "按以前的规则整理的"


def booked(world):  # noqa: F811
    return {action.ex_date: action.cash for action in world.store.load_actions(TICKER)["actions"]}


def as_before(world, cash=1.63):  # noqa: F811
    """The store as an earlier build of version 3 left it: another booking, and no word about the rules."""
    with sqlite3.connect(world.store.db_path) as conn:
        text = conn.execute("SELECT action FROM corporate_actions WHERE symbol=?", (TICKER,)).fetchone()[0].replace('"cash": 2.0', f'"cash": {cash}')
        conn.execute("UPDATE corporate_actions SET action=? WHERE symbol=?", (text, TICKER))
        conn.execute("ALTER TABLE action_coverage DROP COLUMN rules")
    world.store = DataStore(world.store.db_path)
    assert booked(world) == {EX_DATE: cash} and world.store.load_actions(TICKER)["rules"] is None


def test_what_was_read_by_other_rules_is_read_anew_however_old_it_is(world):  # noqa: F811
    first = world.load()
    as_before(world)
    world.later(days=400)
    said = quality(world.store, TICKER, world.moment)
    check = next(check for check in said["checks"] if check["id"] == "events")
    assert check["status"] == "warn" and OLD in check["text"] and "更新这只股票" in check["text"]
    assert catalogue(world.store, now=world.moment)[0]["status"] == "warn", "the list says it too"
    market = world.load()
    assert booked(world) == {EX_DATE: 2.0} and market.actions[0].cash == 2.0 and market.coverage.sha256 == first.coverage.sha256
    assert world.check("events", market).status == "ok" and catalogue(world.store, now=world.moment)[0]["status"] == "ok"
    world.market.asked.clear()
    world.later(days=30)
    world.load()
    assert world.market.asked == [], "once is enough"


def test_a_file_without_the_column_is_only_read_and_then_filled(world):  # noqa: F811
    world.load()
    as_before(world)
    with sqlite3.connect(world.store.db_path) as conn:
        conn.execute("ALTER TABLE action_coverage DROP COLUMN rules")
    with for_reading():
        store = DataStore(world.store.db_path)
        assert store.load_actions(TICKER)["rules"] is None and quality(store, TICKER, world.moment)["status"] == "warn"
        assert catalogue(store, now=world.moment)[0]["status"] == "warn"


def test_without_a_network_they_are_used_and_that_is_said(world):  # noqa: F811
    world.load()
    as_before(world)
    world.later(days=400)
    for options in ({"allow_download": False}, {}):
        world.market.silent |= {"tencent", "sina", "eastmoney"}
        market = world.load(**options)
        said = world.check("events", market)
        assert market.actions[0].cash == 1.63 and said.status == "warn" and OLD in said.text
    assert any("分红和拆合股没有更新成功" in text for text in market.coverage.warnings)
    world.market.silent.clear()
    assert world.load().actions[0].cash == 2.0, "and it is tried again"


def test_the_workbench_does_not_adjust_by_them(world):  # noqa: F811
    world.load()
    assert len(cached_records([TICKER], START, END, "qfq", world.store.db_path))
    as_before(world)
    with pytest.raises(ValueError, match="600000 的分红和拆合股是按以前的规则整理的，不能复权"):
        cached_records([TICKER], START, END, "qfq", world.store.db_path)
    assert len(cached_records([TICKER], START, END, "", world.store.db_path))


def test_an_answer_without_all_sources_replaces_what_other_rules_made(world):  # noqa: F811
    """Of the same rules a whole answer stays (test_load_market); this one is not worth keeping."""
    world.load()
    as_before(world)
    world.market.silent.add("sina")
    world.later(days=1)
    market = world.load()
    assert market.actions[0].cash == 2.0 and world.store.load_actions(TICKER)["rules"] == actions.read_by("CN", "600000")


def test_the_number_is_kept_and_a_higher_one_reads_everything_anew(world, monkeypatch):  # noqa: F811
    world.load()
    assert world.store.load_actions(TICKER)["rules"] == str(actions.RULES)
    monkeypatch.setattr(actions, "RULES", actions.RULES + 1)
    world.later(days=100)
    world.market.asked.clear()
    world.load()
    assert ("sina", "hfq.js") in world.market.asked and world.store.load_actions(TICKER)["rules"] == str(actions.RULES)


def test_a_new_row_in_the_table_of_spin_offs_reaches_the_stored_events(world, monkeypatch):  # noqa: F811
    """A store filled before the table was there keeps no US stock without its spin-offs, nor one filled before a row was added."""
    monkeypatch.setattr(sources, "YAHOO_ASKED", False)
    days = [str(day.date()) for day in pd.bdate_range("2024-02-01", "2024-03-28")]
    closes = [100.0 + (at % 3) / 10 if day < "2024-03-04" else 80.0 + (at % 3) / 10 for at, day in enumerate(days)]
    world.market.us["TEST"], world.market.exchanges["TEST"] = list(zip(days, closes)), "OQ"
    world.market.tencent["usTEST.OQ"] = rows_of(days, close=closes, volume=1e6)
    assert world.load(days[0], days[-1], ticker="US:TEST").actions == []
    plain = spin_offs.of
    monkeypatch.setattr(spin_offs, "of", lambda code, market="US": {"2024-03-04": SpinOff("2024-03-04", ("NEWCO",), 20.0)} if code == "TEST" else plain(code, market))
    world.later(days=300)
    assert [(action.ex_date, action.cash) for action in world.load(days[0], days[-1], ticker="US:TEST").actions] == [("2024-03-04", 20.0)]
    assert actions.read_by("US", "TEST") != actions.read_by("US", "NOBODY") == str(actions.RULES)


def test_an_update_of_a_stock_with_an_unexplained_jump_asks_for_its_split(client, world, monkeypatch):  # noqa: F811
    """The split was not in the sources' lists yet on its day; an hour later it is, and the stored events are young."""
    monkeypatch.setattr(sources, "YAHOO_ASKED", False)
    days = [str(day.date()) for day in pd.bdate_range("2024-03-01", "2024-06-28") if str(day.date()) not in ("2024-03-29", "2024-05-27", "2024-06-19")]
    closes = [100.0 + at % 3 if day < "2024-06-10" else 50.0 + at % 3 / 2 for at, day in enumerate(days)]
    world.market.us["TEST"], world.market.exchanges["TEST"] = list(zip(days, closes)), "OQ"
    before = [day for day in days if day < "2024-06-10"]                      # the second source has no price of that day yet
    world.market.tencent["usTEST.OQ"] = rows_of(before, close=closes[:len(before)], volume=1e6)
    asked = {"tickers": ["US:TEST"], "start": days[0]}
    said = finished(client, client.post(f"{BASE}/update", json=asked).json())["items"][0]["message"]
    assert "2024-06-10，一天涨跌超过 40%，而且没有拆合股的记录" in said
    world.market.sina["usTEST"] = {"2024-06-10": 2.0}
    world.later(hours=1)
    said = finished(client, client.post(f"{BASE}/update", json=asked).json())["items"][0]["message"]
    assert [(action.ex_date, action.share_ratio) for action in world.store.load_actions("US:TEST")["actions"]] == [("2024-06-10", 1.0)]
    assert "没有拆合股的记录" not in (said or "")


def test_download_again_asks_for_the_events_too(client, world):  # noqa: F811
    """What was asked for a minute ago is kept in memory for a day."""
    def update(**asked):
        job = finished(client, client.post(f"{BASE}/update", json={"tickers": [TICKER], **asked}).json())
        assert job["items"][0]["status"] == "done", job
        return booked(world)
    assert update() == {EX_DATE: 2.0}
    world.market.tencent["sh600000"] = [row[:6] + [{**row[6], "FHcontent": "10派21元"} if row[0] == EX_DATE else row[6]] + row[7:]
                                        for row in world.market.tencent["sh600000"]]
    world.market.sina["sh600000"] = {}
    world.market.tables[("RPT_SHAREBONUS_DET", "600000")] = [{"EX_DIVIDEND_DATE": EX_DATE, "PRETAX_BONUS_RMB": 21}]
    assert update() == {EX_DATE: 2.0} and update(again=True) == {EX_DATE: 2.1}
