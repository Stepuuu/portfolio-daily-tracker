"""Dividends in the store when one source is silent: what all of them said about some days stays, and the other days are asked about again.

A stored period that was extended backwards while one source was silent lost the dividends before it, for good (f2-1)."""
import json
import sqlite3
import sys
from types import SimpleNamespace

import pandas as pd
import pytest

from backtesting.data import actions as events
from backtesting.data import sources
from backtesting.data.store import DataStore
from backtesting.storage import for_reading
from tests.fake_market import SYMBOL, TICKER, World, a_event, rows_of

EARLY, LATE = "2019-06-20", "2023-06-20"
DAYS = [str(day.date()) for day in pd.bdate_range("2016-01-04", "2024-12-31")]
SHORT, LONG = ("2021-01-04", "2024-12-31"), ("2018-01-04", "2024-12-31")
HK, HK_SYMBOL = "HKG:00005", "hk00005"


@pytest.fixture
def world(monkeypatch, tmp_path):
    """A mainland stock that pays 2 in 2019 and 2 in 2023 and falls by as much; nothing else moves it."""
    w = World(monkeypatch, tmp_path)
    w.moment = pd.Timestamp("2025-06-02 20:00", tz="Asia/Shanghai").to_pydatetime()
    w.closes = {day: 20.0 - 2 * (day >= EARLY) - 2 * (day >= LATE) for day in DAYS}
    paid = {**a_event(EARLY, "10派20元"), **a_event(LATE, "10派20元")}
    w.market.tencent[SYMBOL] = rows_of(DAYS, close=list(w.closes.values()), volume=100_000, events=paid,
                                       amount=[close * 1000 for close in w.closes.values()])
    w.market.sina[SYMBOL] = {EARLY: 20 / 18, LATE: 20 / 18 * 18 / 16}
    w.market.bars[SYMBOL] = [{"day": day, "open": close, "high": close, "low": close, "close": close, "volume": 10_000_000} for day, close in w.closes.items()]
    return w


def bars_of_eastmoney(world, monkeypatch, symbol, lots):
    """When Tencent is silent the bars come from Eastmoney, and nobody has Tencent's words."""
    def fetch(symbol=None, start_date=None, end_date=None, **_):
        rows = [row for row in kept if start_date <= row[0].replace("-", "") <= end_date]
        table = pd.DataFrame({name: [row[at] for row in rows] for name, at in (("日期", 0), ("开盘", 1), ("收盘", 2), ("最高", 3), ("最低", 4), ("成交量", 5))})
        return table.assign(**{name: table[name].astype(float) for name in table if name != "日期"}, 成交额=lambda t: t["收盘"].astype(float) * t["成交量"].astype(float) * lots)
    kept = world.market.tencent[symbol]
    monkeypatch.setitem(sys.modules, "akshare", SimpleNamespace(stock_zh_a_hist=fetch, stock_hk_hist=fetch))
    world.market.silent.add("tencent")


def grown(market):
    """What the stock itself earned over the bars, dividends in."""
    return round(float(market.raw["close"].iloc[-1] * market.factors.iloc[-1] / market.raw["close"].iloc[0] / market.factors.iloc[0] - 1), 6)


def paid(market):
    return [(action.ex_date, action.cash) for action in market.actions]


@pytest.mark.parametrize("silent", ["sina", "eastmoney", None])
def test_a_period_extended_backwards_has_the_dividends_before_it(world, silent):
    assert paid(world.load(*SHORT)) == [(LATE, 2.0)]
    world.market.silent |= {silent} - {None}
    longer = world.load(*LONG)
    assert paid(longer) == [(EARLY, 2.0), (LATE, 2.0)] and grown(longer) == 0.0          # two dividends of 2, and the price fell by 4
    assert paid(world.load(*LONG)) == paid(longer)


def test_a_payment_left_out_is_asked_about_again_the_next_day(world):
    """The source that listed it alone may have been wrong for an hour; the period ended long ago, so its events were never read again."""
    real, asked = world.market.tencent[SYMBOL], lambda: len(world.market.asked)
    world.market.tencent[SYMBOL] = rows_of(DAYS, close=list(world.closes.values()), volume=100_000, amount=[close * 1000 for close in world.closes.values()],
                                           events={**a_event(EARLY, "10派20元"), **a_event("2021-06-21", "10派30元"), **a_event(LATE, "10派20元")})
    old = ("2018-01-04", "2023-12-29")
    assert paid(world.load(*old)) == [(EARLY, 2.0), (LATE, 2.0)]
    assert "no_amount" in [note["kind"] for note in world.store.load_actions(TICKER)["notes"]]
    before = asked()
    world.load(*old)
    assert asked() == before, "not twice on one day"
    world.market.tencent[SYMBOL] = real
    world.moment += pd.Timedelta(days=2)
    assert paid(world.load(*old)) == [(EARLY, 2.0), (LATE, 2.0)] and world.store.load_actions(TICKER)["notes"] == []
    before, world.moment = asked(), world.moment + pd.Timedelta(days=30)
    world.load(*old)
    assert asked() == before, "nothing is in doubt any more"


def test_without_the_words_of_the_first_source(world, monkeypatch):
    assert paid(world.load(*SHORT)) == [(LATE, 2.0)]
    bars_of_eastmoney(world, monkeypatch, SYMBOL, 100)
    world.market.tables[("RPT_SHAREBONUS_DET", "600000")] = [{"EX_DIVIDEND_DATE": f"{day} 00:00:00", "PRETAX_BONUS_RMB": 20.0} for day in (EARLY, LATE)]
    longer = world.load(*LONG)
    assert longer.coverage.source == "akshare.stock_zh_a_hist" and paid(longer) == [(EARLY, 2.0), (LATE, 2.0)] and grown(longer) == 0.0
    assert world.store.load_actions(TICKER)["silent"] == ["tencent"]


@pytest.mark.parametrize("silent", ["sina", "eastmoney"])
def test_a_period_extended_forwards_keeps_both(world, silent):
    assert paid(world.load("2018-01-04", "2021-12-31")) == [(EARLY, 2.0)]
    world.market.silent.add(silent)
    assert paid(world.load(*LONG)) == [(EARLY, 2.0), (LATE, 2.0)]


def test_the_days_a_source_was_silent_about_are_asked_again_until_it_answers(world):
    """The window ended long ago, so its events were never looked at again."""
    world.load(*SHORT)
    world.market.silent.add("sina")
    first = world.load(*LONG)
    assert world.check("events", first).status == "warn"                                # one source for the older one
    assert (world.store.load_actions(TICKER)["silent"], world.store.load_actions(TICKER)["whole"]) == (["sina"], SHORT)
    world.market.silent.clear()
    before = len(world.market.asked)
    world.later(minutes=20)
    world.load(*LONG)
    assert len(world.market.asked) == before                                            # not at every run
    world.later(hours=2)
    again = world.load(*LONG)
    assert world.check("events", again).status == "ok" and world.store.load_actions(TICKER)["silent"] == []
    before = len(world.market.asked)
    world.later(days=30)
    world.load(*LONG)
    assert len(world.market.asked) == before                                            # and then it is settled


def test_the_days_all_sources_answered_for_stay_whatever_comes_after(world):
    """A second answer with a silent source replaces neither the whole one nor what the first partial one added to it."""
    world.load(*SHORT)
    world.market.silent.add("sina")
    world.load(*LONG)
    world.later(hours=2)
    world.market.silent.clear()
    world.market.silent.add("eastmoney")
    assert paid(world.load(*LONG)) == [(EARLY, 2.0), (LATE, 2.0)]
    assert world.store.load_actions(TICKER)["whole"] == SHORT
    before = len(world.market.asked)
    world.later(days=30)
    world.load(*SHORT)
    assert len(world.market.asked) == before                                            # those days need nobody


def hole(world, silent):
    """The store as the earlier version left it: the long period, and only the dividend of the short one."""
    world.load(*LONG)
    with sqlite3.connect(world.store.db_path) as conn:
        conn.execute("DELETE FROM corporate_actions WHERE ex_date=?", (EARLY,))
        conn.execute("UPDATE action_coverage SET silent=?, whole=NULL, rules='3'", (json.dumps([silent]),))


@pytest.mark.parametrize("silent", ["sina", "eastmoney"])
def test_a_store_that_has_the_hole_is_read_anew(world, monkeypatch, silent):
    monkeypatch.setattr(events, "RULES", 4)
    hole(world, silent)
    world.later(hours=2)
    offline = world.load(*LONG, allow_download=False)
    assert paid(offline) == [(LATE, 2.0)] and world.check("events", offline).status == "warn"            # it says that it may be wrong
    assert paid(world.load(*LONG)) == [(EARLY, 2.0), (LATE, 2.0)]


@pytest.fixture
def abroad(world, monkeypatch):
    """A Hong Kong stock with four dividends of 1, as the application asks today: Sina's file, Eastmoney's table, Tencent's words."""
    monkeypatch.setattr(sources, "YAHOO_ASKED", False)
    ex_dates = ["2019-05-20", "2020-05-20", "2022-05-20", "2024-05-20"]
    closes = {day: 50.0 - sum(day >= ex for ex in ex_dates) for day in DAYS}
    words = {day: {"cqr": day, "FHcontent": "末期息每股1港元", "paixiri": day} for day in ex_dates}
    world.market.tencent[HK_SYMBOL] = rows_of(DAYS, close=list(closes.values()), volume=1e6, events=words)
    world.market.sina[HK_SYMBOL] = {day: {"c": float(at + 1)} for at, day in enumerate(ex_dates)}
    world.market.tables[("RPT_HKF10_MAIN_DIVBASIC", "00005")] = [
        {"EX_DIVIDEND_DATE": f"{day} 00:00:00", "PLAN_EXPLAIN": "每股派港币1元", "DIVIDEND_DATE": f"{day} 00:00:00"} for day in ex_dates]
    world.market.lots["00005"] = 400
    return world


@pytest.mark.parametrize("silent", ["sina", "eastmoney", None])
@pytest.mark.parametrize("first, second", [(SHORT, LONG), (("2018-01-04", "2021-12-31"), LONG), (("2020-01-02", "2022-12-30"), LONG)])
def test_hong_kong_loses_none_on_either_side(abroad, silent, first, second):
    abroad.load(*first, ticker=HK)
    abroad.market.silent |= {silent} - {None}
    longer = abroad.load(*second, ticker=HK)
    assert paid(longer) == [("2019-05-20", 1.0), ("2020-05-20", 1.0), ("2022-05-20", 1.0), ("2024-05-20", 1.0)] and abs(grown(longer)) < 1e-6
    assert paid(abroad.load(*second, ticker=HK, allow_download=False)) == paid(longer)


def test_hong_kong_without_the_words_of_the_first_source(abroad, monkeypatch):
    abroad.load("2020-01-02", "2022-12-30", ticker=HK)
    bars_of_eastmoney(abroad, monkeypatch, HK_SYMBOL, 1)
    longer = abroad.load(*LONG, ticker=HK)
    assert len(paid(longer)) == 4 and abs(grown(longer)) < 1e-6 and abroad.store.load_actions(HK)["silent"] == ["tencent"]


def test_a_file_of_the_first_days_of_version_3_gets_the_column(world):
    world.load(*LONG)
    start = world.store.load_actions(TICKER)["start"]
    with sqlite3.connect(world.store.db_path) as conn:
        conn.execute("ALTER TABLE action_coverage DROP COLUMN whole")
    with for_reading():
        assert DataStore(world.store.db_path).load_actions(TICKER)["whole"] == (start, LONG[1])            # read as it is
    assert DataStore(world.store.db_path).load_actions(TICKER)["whole"] == (start, LONG[1])
    with sqlite3.connect(world.store.db_path) as conn:
        assert "whole" in {row[1] for row in conn.execute("PRAGMA table_info(action_coverage)")}


# -- an update asks again when there is a doubt (ruling 51, pg-1) ---------------------------------------------------

def wrong_for_a_while(world):
    """Tencent lists a dividend nobody else knows, as Eastmoney's page of 510300 did for some minutes."""
    real = world.market.tencent[SYMBOL]
    world.market.tencent[SYMBOL] = rows_of(DAYS, close=list(world.closes.values()), volume=100_000, amount=[close * 1000 for close in world.closes.values()],
                                           events={**a_event(EARLY, "10派20元"), **a_event("2021-06-21", "10派5元"), **a_event(LATE, "10派20元")})
    return real


def updated(world):
    from backtesting.data.updates import UpdateService
    from backtesting.data.loader import EVENTS_MEMORY
    service = UpdateService(repository=lambda: world.repo, now=lambda: world.moment)
    EVENTS_MEMORY.clear()
    return service.wait(service.start([TICKER])["id"], 60)["items"][0]


def test_an_update_asks_again_minutes_later_and_is_not_up_to_date_while_there_is_a_doubt(world):
    world.moment = pd.Timestamp("2024-12-31 20:00", tz="Asia/Shanghai").to_pydatetime()
    real = wrong_for_a_while(world)
    world.load(*LONG)
    assert world.store.load_actions(TICKER)["notes"]
    said = updated(world)
    assert said["status"] == "done" and said["message"] != "已经是最新的。", said["message"]
    world.market.tencent[SYMBOL] = real
    world.moment += pd.Timedelta(minutes=5)
    said = updated(world)
    assert said["message"] == "已经是最新的。" and world.store.load_actions(TICKER)["notes"] == [], said["message"]
    asked = len(world.market.asked)
    assert updated(world)["message"] == "已经是最新的。" and len(world.market.asked) == asked, "without a doubt nobody is asked again"


def test_an_update_that_got_no_answer_about_the_events_says_so(world, monkeypatch):
    from backtesting.contracts import ActionsUnavailable
    from backtesting.data.loader import DataLoader
    world.moment = pd.Timestamp("2024-12-31 20:00", tz="Asia/Shanghai").to_pydatetime()
    wrong_for_a_while(world)
    world.load(*LONG)
    monkeypatch.setattr(DataLoader, "get_actions", lambda *_: (_ for _ in ()).throw(ActionsUnavailable("nobody")))
    said = updated(world)
    assert said["status"] == "done" and "分红和拆股这次没有问到" in said["message"], said["message"]


def test_bars_stored_while_nobody_answered_are_asked_about_by_the_next_run(world, monkeypatch):
    """st-6 (2): a longer warm-up was stored without its events; a later run read the days from its own first bar on, and the page said for good that the
    days before had not been asked for."""
    from backtesting.contracts import ActionsUnavailable
    from backtesting.data.catalogue import quality
    from backtesting.data.loader import EVENTS_MEMORY, DataLoader
    world.load("2022-01-04", "2024-12-31")
    with monkeypatch.context() as patch:
        patch.setattr(DataLoader, "get_actions", lambda *_: (_ for _ in ()).throw(ActionsUnavailable("nobody")))
        with pytest.raises(ActionsUnavailable):
            world.load(*SHORT)
    first = world.store.get_date_range(TICKER, "")[0]
    EVENTS_MEMORY.clear()
    world.moment += pd.Timedelta(hours=30)
    world.load("2021-06-01", "2024-12-31")
    assert world.store.load_actions(TICKER)["start"] <= first
    assert "只问过" not in next(check["text"] for check in quality(world.store, TICKER, world.moment)["checks"] if check["id"] == "events")


def test_a_store_read_by_older_rules_and_nobody_to_ask(world, monkeypatch):
    """ev-4: offline the older events stay, but the day that our own table knows is put right, or refused."""
    from backtesting.data import notices
    row = notices.Reorganisation("2022-06-21", 0.5)
    world.load(*LONG)
    world.store.save_actions(TICKER, DAYS[0], DAYS[-1], [], fetched_at=world.moment.isoformat(), answered=("tencent",), rules="3")
    monkeypatch.setattr(notices, "reorganisations", lambda code: {row.day: row} if code == "600000" else {})
    market = world.load(*LONG, allow_download=False)
    assert [(action.ex_date, action.share_ratio) for action in market.actions] == [(row.day, 0.5)]
    unknown = notices.Reorganisation(row.day, None)
    monkeypatch.setattr(notices, "reorganisations", lambda code: {row.day: unknown} if code == "600000" else {})
    check = next(check for check in world.load(*LONG, allow_download=False).checks if check.id == "events")
    assert check.status == "bad" and row.day in check.text
