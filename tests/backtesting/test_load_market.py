"""BarRepository.load_market and .load over the real loader, with stand-ins for the addresses (offline)."""
import threading
import time

import numpy as np
import pandas as pd
import pytest

from backtesting.contracts import ActionsUnavailable, BarsUnavailableError
from backtesting.data import loader as loader_module
from backtesting.data.loader import DataLoader
from backtesting.data.repository import BarRepository
from backtesting.data.sessions import expected_sessions
from backtesting.data.store import DataStore
from backtesting.data.symbols import resolve
from core.market.polite import pause_of
from tests.fake_market import DAYS, END, EX_DATE, START, SYMBOL, TICKER, World, clock, rows_of, wave, yahoo_answer


@pytest.fixture
def world(monkeypatch, tmp_path):
    return World(monkeypatch, tmp_path)


# -- everything a run needs -----------------------------------------------------------------------------

def test_a_market_has_traded_bars_events_sessions_facts_and_checks(world):
    market = world.load(warmup_bars=20)
    assert market.raw["close"].iloc[-1] == world.closes[END] and market.raw.index[20] == pd.Timestamp(START), "20 bars before the start"
    (action,) = market.actions
    assert (action.ex_date, action.cash, action.checked, action.sources) == (EX_DATE, 2.0, True, ("tencent", "sina"))
    assert list(market.sessions) == list(expected_sessions("CN", market.raw.index[0], END))
    assert market.facts.lot == 100 and market.coverage.adjust == "real" and market.coverage.source == "tencent.newfqkline"
    assert market.coverage.actions == {"count": 1, "sources": ["腾讯财经", "新浪财经", "东方财富"], "checked": True}
    assert {check.id: check.status for check in market.checks} == dict.fromkeys(
        ("sessions", "moves", "events", "second_source", "half_days", "scale", "fresh"), "ok"), [check.text for check in market.checks]
    before = wave("2024-04-09")
    assert market.reference[EX_DATE] == pytest.approx(before - 2) and market.factors.iloc[-1] == pytest.approx(before / (before - 2))


def test_the_second_load_asks_nobody_and_has_the_same_hash(world):
    first = world.load()
    world.market.asked.clear()
    world.later(minutes=30)
    second = world.load()
    assert world.market.asked == [] and second.coverage.cached and second.coverage.sha256 == first.coverage.sha256
    pd.testing.assert_frame_equal(first.raw, second.raw)
    assert first.actions == second.actions and list(first.sessions) == list(second.sessions)


def test_a_table_of_one_adjustment_is_the_same_prices(world):
    market = world.load()
    for mode in ("qfq", "hfq", ""):
        frame, coverage = world.repo.load(TICKER, START, END, adjust=mode)
        np.testing.assert_allclose(frame["close"], market.frame(mode)["close"])
        assert coverage.adjust == mode and coverage.complete
        assert frame["pct_change"].iloc[5] == pytest.approx((frame["close"].iloc[5] / frame["close"].iloc[4] - 1) * 100)
    qfq = world.repo.load(TICKER, START, END)[0]
    assert qfq["close"].iloc[-1] == world.closes[END] and qfq["close"].iloc[0] < world.closes[START] and qfq.attrs["factor_sources"]


def test_another_dividend_or_another_price_is_another_hash(world):
    first = world.load().coverage.sha256
    world.closes["2024-05-06"] += 0.01
    world.fill()
    world.later(days=2)
    assert world.load(end="2024-07-02").coverage.sha256 != first


# -- sources that do not answer, or answer nonsense -------------------------------------------------------

def test_without_the_events_there_is_no_market_and_no_adjusted_table_but_the_traded_prices(world):
    world.market.silent |= {"sina", "eastmoney"}
    world.market.tencent[SYMBOL] = [row[:6] + [{}] + row[7:] for row in world.market.tencent[SYMBOL]]
    assert world.load().actions == [], "Tencent's bars say themselves that there was no ex-date"
    world.market.silent.add("tencent")
    with pytest.raises(BarsUnavailableError):
        world.load(ticker="SHA:600004")
    fund = "SHA:510300"
    world.market.silent -= {"tencent"}
    world.market.tencent["sh510300"] = rows_of(DAYS, close=4.0)
    for adjusted in ([["nonsense"]], [], rows_of(DAYS[-20:], close=4.0)):        # nor are too few adjusted prices "no events"
        world.market.tencent[("sh510300", "qfq")] = adjusted
        with pytest.raises(ActionsUnavailable, match="没有取到 SHA:510300 的分红和拆合股"):
            world.load(ticker=fund)
        world.later(minutes=5)
    with pytest.raises(ActionsUnavailable):
        world.repo.load(fund, START, END, adjust="qfq")
    assert len(world.repo.load(fund, START, END, adjust="")[0])


def test_events_that_could_not_be_updated_are_those_of_before_and_that_is_said(world):
    world.load()
    world.market.silent |= {"sina", "eastmoney", "tencent"}
    world.later(hours=30)
    market = world.load()
    assert len(market.actions) == 1 and any("分红和拆合股没有更新成功" in warning for warning in market.coverage.warnings)


def test_an_answer_without_all_sources_does_not_replace_a_whole_one(world):
    world.load()
    world.market.silent.add("sina")
    world.later(hours=30)
    market = world.load()
    assert market.actions[0].checked and market.actions[0].sources == ("tencent", "sina")
    assert world.check("events", market).status == "ok"


def test_the_bars_come_from_eastmoney_when_tencent_sends_nonsense(world, monkeypatch):
    world.market.tencent[SYMBOL] = [["2024-01-02", "1", "2", "0.5", "3", "100"]]            # its high lies below its close
    chinese = {"日期": DAYS, "开盘": None, "最高": None, "最低": None, "收盘": [world.closes[day] for day in DAYS], "成交量": 100_000.0}
    frame = pd.DataFrame(chinese).assign(**{name: chinese["收盘"] for name in ("开盘", "最高", "最低")})
    frame["成交额"] = frame["收盘"] * 1e7
    import sys
    monkeypatch.setattr(sys.modules["akshare"], "stock_zh_a_hist", lambda **asked: frame[frame["日期"].between(
        *(f"{asked[name][:4]}-{asked[name][4:6]}-{asked[name][6:]}" for name in ("start_date", "end_date")))], raising=False)
    world.market.tables[("RPT_SHAREBONUS_DET", "600000")] = [{"EX_DIVIDEND_DATE": EX_DATE, "PRETAX_BONUS_RMB": 20}]
    market = world.load()
    assert market.coverage.source == "akshare.stock_zh_a_hist" and market.actions[0].cash == 2.0 and market.actions[0].checked


def test_a_world_that_hangs_ends_in_time_with_a_sentence(world, monkeypatch):
    release = threading.Event()
    for name, seconds in (("TENCENT_LIMIT", 0.2), ("EASTMONEY_LIMIT", 0.2), ("EVENTS_LIMIT", 0.3), ("SECOND_LIMIT", 0.2), ("YAHOO_LIMIT", 0.3)):
        monkeypatch.setattr(loader_module, name, seconds)
    hang = lambda *_, **__: release.wait(30)        # noqa: E731
    monkeypatch.setattr(loader_module.tencent_bars, "daily_rows", hang)
    monkeypatch.setattr(loader_module.sources, "read", hang)
    began = time.monotonic()
    try:
        for ticker in (TICKER, "HKG:00700", "US:AAPL"):
            with pytest.raises(BarsUnavailableError, match="请联网重试"):
                world.load(ticker=ticker)
        assert time.monotonic() - began < 8
    finally:
        release.set()


def test_nothing_is_asked_when_downloading_is_not_allowed(world):
    with pytest.raises(BarsUnavailableError, match="未允许下载"):
        world.load(allow_download=False)
    assert world.market.asked == []
    world.repo.load(TICKER, START, END, adjust="")                       # traded prices only: no events are stored
    world.market.asked.clear()
    with pytest.raises(ActionsUnavailable, match="未允许下载"):
        world.load(allow_download=False)
    assert world.market.asked == []


# -- what a download has to pass ---------------------------------------------------------------------------

def stored(world, ticker=TICKER):
    return world.store.load_daily(ticker, "2000-01-01", "2030-01-01", "")


def test_prices_that_are_another_instruments_are_not_stored(world):
    world.fill(tencent={day: close * 1.05 for day, close in world.closes.items()})
    with pytest.raises(BarsUnavailableError, match="和新浪财经有 .* 天相差超过 1%，没有保存"):
        world.load()
    assert stored(world).empty


def test_a_volume_in_another_unit_is_not_stored(world):
    world.market.tencent[SYMBOL] = [row[:8] + [str(float(row[8]) / 100)] + row[9:] for row in world.market.tencent[SYMBOL]]
    with pytest.raises(BarsUnavailableError, match="单位不对"):
        world.load()
    assert stored(world).empty


def test_a_day_only_the_other_source_has_is_taken_from_it_and_named(world):
    world.fill(tencent={"2024-03-05": None})
    market = world.load()
    assert market.raw["close"][pd.Timestamp("2024-03-05")] == world.closes["2024-03-05"]
    check = world.check("half_days", market)
    assert check.status == "warn" and check.dates == ("2024-03-05",) and "新浪财经" in check.text
    assert world.check("sessions", market).status == "ok"
    world.later(minutes=30)
    assert world.check("half_days").dates == ("2024-03-05",), "it is remembered with the stored bars"


def test_many_days_only_the_other_source_has_are_a_hole(world):
    lost = [day for day in DAYS if "2024-02-19" <= day <= "2024-03-15"]
    world.fill(tencent=dict.fromkeys(lost))
    check = world.check("sessions")
    assert check.status == "bad" and check.count == len(lost) and "新浪财经在这些天有成交" in check.text


def test_days_nobody_has_a_trade_on_are_a_halt(world):
    halt = [day for day in DAYS if "2024-02-19" <= day <= "2024-03-15"]
    world.fill(tencent=dict.fromkeys(halt), sina=dict.fromkeys(halt))
    market = world.load()
    check = world.check("sessions", market)
    assert check.status == "ok" and "停牌" in check.text and pd.Timestamp(halt[0]) in market.sessions and pd.Timestamp(halt[0]) not in market.raw.index


def test_a_price_that_differs_on_one_day_is_named_with_both_values(world):
    world.fill(sina={"2024-05-06": world.closes["2024-05-06"] + 0.3})
    check = world.check("second_source")
    assert check.status == "warn" and check.dates == ("2024-05-06",)
    assert check.detail["differences"] == [{"date": "2024-05-06", "ours": world.closes["2024-05-06"], "theirs": pytest.approx(world.closes["2024-05-06"] + 0.3)}]


def test_a_missing_split_is_bad(world):
    """The price halves on a day nobody has an event for, and the second source has the other price."""
    halved = {day: round(close / 2, 2) for day, close in world.closes.items() if day >= "2024-06-26"}
    world.fill(tencent=halved)
    check = world.check("moves")
    assert check.status == "bad" and check.dates == ("2024-06-26",)


def test_a_day_beyond_the_second_sources_reach_is_no_contradiction(world):
    """Many a day of the share reform, and after a long halt, had no limit. Sina reaches back 1,970 sessions only."""
    jump = {day: round(close * 1.3, 2) for day, close in world.closes.items() if day < "2024-01-10"}
    world.fill(tencent=jump, sina=dict.fromkeys([day for day in DAYS if day < "2024-01-15"]))
    check = world.check("moves")
    assert check.status == "warn" and check.dates == ("2024-01-10",)


def test_a_second_source_that_is_silent_is_asked_again_later(world):
    world.market.silent.add("sina")
    world.market.tables[("RPT_SHAREBONUS_DET", "600000")] = [{"EX_DIVIDEND_DATE": EX_DATE, "PRETAX_BONUS_RMB": 20}]
    check = world.check("second_source")
    assert check.status == "unknown" and "新浪财经没有给出价格" in check.text
    world.market.silent.clear()
    world.market.asked.clear()
    pause_of("DataLoader second source CN").reset()
    world.later(minutes=5)
    assert world.check("second_source").status == "unknown", "not yet"
    world.later(minutes=6)
    assert world.check("second_source").status == "ok" and ("sina", "CN_MarketDataService.getKLineData") in world.market.asked
    assert not any(source == "tencent" for source, *_ in world.market.asked), "the bars were not downloaded for it"


# -- the end of the data ------------------------------------------------------------------------------------

def test_todays_bar_is_left_out_until_it_is_final(world):
    world.moment = pd.Timestamp("2024-06-28 11:00", tz="Asia/Shanghai").to_pydatetime()
    world.fill(tencent=dict.fromkeys([day for day in DAYS if day > "2024-06-28"]))
    market = world.load()
    assert str(market.raw.index[-1].date()) == "2024-06-27" and market.coverage.provisional_last_bar and stored(world).index[-1] == pd.Timestamp("2024-06-27")
    world.later(hours=9)
    assert str(world.load().raw.index[-1].date()) == "2024-06-28"


def test_a_day_the_exchange_is_closed_has_no_bar_to_wait_for(world):
    world.moment = pd.Timestamp("2024-05-02 11:00", tz="Asia/Shanghai").to_pydatetime()             # a holiday
    world.fill(tencent=dict.fromkeys([day for day in DAYS if day > "2024-05-02"]))
    market = world.load(end="2024-05-02")
    assert not market.coverage.provisional_last_bar and market.coverage.warnings == [] and str(market.raw.index[-1].date()) == "2024-04-30"
    assert world.check("fresh", market).status == "ok"


def test_a_session_the_source_does_not_have_yet_is_said(world):
    world.moment = pd.Timestamp("2024-06-28 17:00", tz="Asia/Shanghai").to_pydatetime()
    world.fill(tencent=dict.fromkeys([day for day in DAYS if day >= "2024-06-28"]), sina=dict.fromkeys([day for day in DAYS if day >= "2024-06-28"]))
    market = world.load()
    check = world.check("fresh", market)
    assert check.status == "warn" and "2024-06-27" in check.text and "2024-06-28" in check.text and market.coverage.ends_early
    assert market.sessions[-1] == pd.Timestamp("2024-06-27"), "a day that is only not published yet is no halt"


# -- sessions before the holiday table -----------------------------------------------------------------------

def test_the_days_before_2021_are_those_of_the_index(world):
    days = [str(day.date()) for day in pd.bdate_range("2020-11-02", "2021-02-26") if str(day.date()) not in ("2020-12-09", "2021-01-01")]
    table = expected_sessions("CN", "2021-01-01", "2021-02-26")
    days = [day for day in days if day < "2021-01-01" or pd.Timestamp(day) in table]
    world.market.tencent["sh000300"] = rows_of([day for day in days if day < "2021-01-01"], close=5000.0)
    world.market.tencent["sh600004"] = rows_of([day for day in days if day != "2020-12-15"], close=10.0)
    market = world.load("2020-11-02", "2021-02-26", ticker="SHA:600004")
    assert pd.Timestamp("2020-12-09") not in market.sessions and pd.Timestamp("2020-12-15") in market.sessions, "a halt"
    assert world.check("sessions", market).count == 1


def test_without_the_index_the_unknown_days_are_said_and_the_next_run_does_not_wait(world):
    days = [str(day.date()) for day in pd.bdate_range("2020-11-02", "2020-12-31")] + [str(day.date()) for day in expected_sessions("CN", "2021-01-01", "2021-02-26")]
    world.market.tencent["sh600004"] = rows_of(days, close=10.0)
    market = world.load("2020-11-02", "2021-02-26", ticker="SHA:600004")
    check = world.check("sessions", market)
    assert "2021-01-04 之前不知道交易所哪些天开市" in check.text and check.detail["known_from"] == "2021-01-04"
    assert ("tencent", "sh000300", "") in world.market.asked
    world.market.asked.clear()
    world.load("2020-11-02", "2021-02-26", ticker="SHA:600004")
    assert world.market.asked == []


# -- other instruments ----------------------------------------------------------------------------------------

US_DAYS = [str(day.date()) for day in expected_sessions("US", "2024-01-02", "2024-06-28")]


def us(world, yahoo, splits=None, tencent=None):
    world.market.exchanges["TEST"] = "OQ"
    world.market.yahoo["TEST"] = yahoo_answer("TEST", [(day, close, close, close, close, 1e6) for day, close in yahoo.items()], splits=splits)
    world.market.tencent.pop("usTEST.OQ", None)
    if tencent is not None:
        volume = [1e6 * yahoo[day] / close for day, close in tencent.items()]        # as many shares as the day had, for the same money
        world.market.tencent["usTEST.OQ"] = rows_of(list(tencent), close=list(tencent.values()), volume=volume, amount=[1e6 * yahoo[day] for day in tencent])


def test_yahoo_that_divides_its_prices_before_its_list_of_splits_does_not_overwrite_good_ones(world):
    good = {day: 100.0 + n % 7 for n, day in enumerate(US_DAYS)}
    us(world, good, tencent=good)
    assert world.load(ticker="US:TEST", end="2024-06-14").raw["close"].iloc[0] == 100.0
    us(world, {day: close / 4 for day, close in good.items()})          # Tencent has nothing: nobody notices but the store
    world.later(days=1)
    market = world.load(ticker="US:TEST")
    assert market.coverage.offline and str(market.raw.index[-1].date()) == "2024-06-14" and "0.25 倍，多半是刚拆合股" in " ".join(market.coverage.warnings)
    assert stored(world, "US:TEST")["close"].iloc[0] == 100.0
    us(world, {day: close / 4 for day, close in good.items()}, tencent=good)
    market = world.load(ticker="US:TEST")
    assert market.coverage.source == "tencent.newfqkline" and market.raw["close"].iloc[0] == 100.0, "Tencent's are used when Yahoo's do not fit"


def test_a_us_split_is_one_event_and_the_old_prices_stay_as_traded(world):
    traded = {day: 100.0 if day < "2024-05-01" else 25.0 for day in US_DAYS}
    us(world, dict.fromkeys(US_DAYS, 25.0), splits={"2024-05-01": (4, 1)}, tencent=traded)
    world.market.sina["usTEST"] = {"2024-05-01": 4.0}
    market = world.load(ticker="US:TEST")
    assert market.raw["close"].iloc[0] == 100.0 and market.raw["close"].iloc[-1] == 25.0 and market.raw["volume"].iloc[0] == 250_000
    assert market.actions[0].share_ratio == 3.0 and market.actions[0].checked and market.factors.iloc[-1] == 4.0 and market.share_factors.iloc[-1] == 4.0
    assert {check.status for check in market.checks} == {"ok"}


def test_hong_kong_is_compared_by_its_steps_and_a_storm_is_no_session(world):
    days = [str(day.date()) for day in expected_sessions("HK", "2023-07-03", "2023-07-31")]
    closes = {day: 300.0 + n % 5 for n, day in enumerate(days)}
    storm = rows_of(["2023-07-17"], close=closes["2023-07-14"], volume=0)
    world.market.tencent["hk00700"] = sorted(rows_of(days, close=list(closes.values()), volume=2e7) + storm)
    world.market.sina["hk00700"] = {}
    world.market.yahoo["0700.HK"] = yahoo_answer("0700.HK", [(day, close / 5, close / 5, close / 5, close / 5, 2e7) for day, close in closes.items()],
                                                 zone="Asia/Hong_Kong")                    # divided by a split it does not mention
    market = world.load("2023-07-03", "2023-07-31", ticker="HKG:00700")
    assert pd.Timestamp("2023-07-17") not in market.raw.index and pd.Timestamp("2023-07-17") not in market.sessions
    check = world.check("second_source", market)
    assert check.status == "ok" and "每日涨跌" in check.text and market.facts.lot == 100 and market.facts.lot_source == "assumed"


def test_a_total_return_index_has_closes_only_and_no_events(world):
    world.market.csi = {day: 5000.0 + n for n, day in enumerate(DAYS)}
    market = world.load(ticker="IDX:H00300")
    assert market.actions == [] and market.raw["close"].iloc[-1] == world.market.csi[END] and market.coverage.source == "csindex.perf"
    assert (market.raw["open"] == market.raw["close"]).all() and world.check("sessions", market).status == "ok" and market.facts.name


def test_the_row_that_csi_sends_for_a_closed_first_day_is_no_bar(world):
    """Asked from the Sunday of 2024-01-07 on, it answers with a row on that day that holds Monday's close; so it does on a holiday."""
    world.market.csi = {day: 5000.0 + n for n, day in enumerate(DAYS)}
    world.market.csi["2024-01-07"] = world.market.csi["2024-01-08"]
    market = world.load("2024-01-07", "2024-02-02", ticker="IDX:H00300")
    assert str(market.raw.index[0].date()) == "2024-01-08" and world.check("sessions", market).status == "ok"
    days = pd.DatetimeIndex(["2018-10-01", "2018-10-08", "2018-10-09"])             # a holiday in a year the table does not know
    echo, plain = pd.Series([4000.5, 4000.5, 3990.0], index=days), pd.Series([4010.0, 4000.5, 3990.0], index=days)
    assert loader_module._begun_on_a_session(echo, "CN").index[0] == days[1] and len(loader_module._begun_on_a_session(plain, "CN")) == 3
    assert loader_module._begun_on_a_session(echo[:0], "CN").empty and len(loader_module._begun_on_a_session(echo[:1], "CN")) == 1


def test_imported_traded_prices_are_used_and_imported_adjusted_ones_never(world):
    days = [day for day in DAYS if START <= day <= END]
    frame = pd.DataFrame({name: [world.closes[day] for day in days] for name in ("open", "high", "low", "close")}, index=pd.DatetimeIndex(days, name="date")).assign(volume=1e7)
    world.store.save_daily(TICKER, frame / 2, "qfq")
    world.store.record_coverage(TICKER, "qfq", START, END)
    assert world.load().raw["close"].iloc[0] == world.closes[START]
    assert world.repo.load(TICKER, START, END, adjust="qfq")[0]["close"].iloc[0] == world.closes[START] / 2, "it is served where it was asked for"
    world.store.delete_symbol(TICKER)
    world.store.save_daily("600000", frame, "")
    world.store.record_coverage("600000", "", START, END)
    market = world.load()
    assert market.coverage.source == "import" and len(market.actions) == 1 and world.check("second_source", market).status == "unknown"


def test_a_hole_in_an_imported_file_is_seen(world):
    from backtesting import simulation
    from backtesting.service import UserError, refuse_wrong_data
    days = [day for day in DAYS if START <= day <= END]
    hole = days[5:9]
    kept = [day for day in days if day not in hole]
    frame = pd.DataFrame({name: [world.closes[day] / 2 for day in kept] for name in ("open", "high", "low", "close")},
                         index=pd.DatetimeIndex(kept, name="date")).assign(volume=1e7)
    world.store.save_daily(TICKER, frame, "qfq")
    world.store.record_coverage(TICKER, "qfq", START, END)
    read = lambda: simulation.read(world.repo, resolve(TICKER), "qfq", hole[0], END, 2)                                   # noqa: E731
    market = read()
    found = world.check("sessions", market)
    assert found.status == "warn" and found.count == 4 and list(found.dates) == hole and "导入的文件里缺了这些天" in found.text
    assert market.coverage.adjust == "qfq" and set(pd.to_datetime(hole)) <= set(market.sessions) and world.check("second_source", market).status == "unknown"
    refuse_wrong_data(market)                                                    # a doubt is told, not refused
    world.load()                                                                 # now the traded prices are there, and they have these days
    market = read()
    found = world.check("sessions", market)
    assert found.status == "bad" and found.count == 4 and "另外存着的真实价格在这些天有成交" in found.text
    with pytest.raises(UserError) as refused:
        refuse_wrong_data(market)
    assert "重新导入" in refused.value.message and refused.value.fix["set"] == {"adjust": "real"} and refused.value.code == "data"
    world.store.save_daily(TICKER, frame.reindex(pd.DatetimeIndex(days, name="date")).ffill(), "qfq")
    assert world.check("sessions", read()).status == "ok"


# -- reading only ------------------------------------------------------------------------------------------------

def test_what_is_stored_is_shown_without_a_request_or_a_write(world, tmp_path):
    from backtesting.storage import for_reading
    assert world.repo.stored_market(TICKER) is None
    world.load()
    world.market.asked.clear()
    before = (tmp_path / "bars.db").read_bytes()
    with for_reading():
        store = DataStore(str(tmp_path / "bars.db"))
    market = BarRepository(store=store, loader=object(), now=lambda: world.moment).stored_market(TICKER)
    assert len(market.actions) == 1 and {check.status for check in market.checks} == {"ok"} and market.raw.index[-1] == pd.Timestamp(END)
    assert world.market.asked == [] and (tmp_path / "bars.db").read_bytes() == before


def test_the_checks_of_the_whole_series_are_kept_for_the_list(world):
    world.load()
    kept = world.store.load_checks(TICKER)[TICKER]
    assert {name: row["status"] for name, row in kept.items() if name in ("moves", "events", "sessions", "scale")} == dict.fromkeys(("moves", "events", "sessions", "scale"), "ok")
    assert kept["comparison"]["data"]["compared"] == len([day for day in DAYS if START <= day <= END])


def test_a_loader_of_another_kind_needs_only_get_daily(world):
    class Plain:
        def get_daily(self, symbol, start, end, adjust="qfq"):
            days = [day for day in DAYS if start <= day <= end]
            return pd.DataFrame({name: 10.0 for name in ("open", "high", "low", "close")}, index=pd.DatetimeIndex(days, name="date")).assign(volume=1e6)
    market = BarRepository(store=world.store, loader=Plain(), now=clock("2024-07-01 20:00")).load_market(TICKER, START, END)
    assert market.actions == [] and world.check("events", market).status == "unknown" and market.coverage.actions["checked"] is None
