"""Sessions, facts of an instrument, and the checks of the data, one by one (offline)."""
import json
import os
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

import pandas as pd
import pytest

from backtesting.contracts import CorporateAction, InstrumentFacts
from backtesting.data import checks, instruments, sources
from backtesting.data.actions import Note
from backtesting.data.checks import Comparison
from backtesting.data.sessions import expected_sessions, session_days, table_begins
from backtesting.data.symbols import resolve


# -- sessions ------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("market, day, open_", [
    ("HK", "2023-07-17", False), ("HK", "2023-09-01", False), ("HK", "2023-09-08", False), ("HK", "2024-12-24", True), ("CN", "2024-10-01", False),
    ("CN", "2024-10-08", True), ("US", "2024-07-03", True), ("US", "2024-07-04", False), ("US", "2025-01-09", False)])
def test_the_days_of_the_shipped_table(market, day, open_):
    days = expected_sessions(market, "2023-01-01", "2025-12-31")
    assert (pd.Timestamp(day) in days) is open_


def test_before_the_table_the_index_says_which_days_were_sessions():
    index = pd.DataFrame({"volume": [1.0, 0.0, 1.0]}, index=pd.DatetimeIndex(["2016-08-01", "2016-08-02", "2016-08-03"]))
    days = session_days(index)
    assert list(expected_sessions("HK", "2016-08-01", "2016-08-05", days)) == [pd.Timestamp("2016-08-01"), pd.Timestamp("2016-08-03")], "a storm"
    assert expected_sessions("HK", "2016-08-01", "2016-08-05") is None, "not known, which is not every weekday"
    begins = table_begins("HK")
    assert expected_sessions("HK", "2016-08-01", begins + pd.Timedelta(days=10))[0] >= begins, "only the days that are known"
    levels = index.assign(volume=[0.0, 1.0, 0.0], high=[2.0, 2.0, 2.0], low=1.0)
    assert list(session_days(levels)) == list(index.index[1:]), "a level that moved without a volume, once the source has volumes at all"
    assert list(session_days(levels.assign(low=2.0))) == [index.index[1]], "a level that stood still"
    assert session_days(None) is None and session_days(index.iloc[1:2]) is None and expected_sessions("XX", "2024-01-01", "2024-02-01") is None


def test_after_the_table_nothing_is_known():
    assert expected_sessions("CN", "2090-01-01", "2090-02-01") is None and expected_sessions("CN", "2024-02-02", "2024-02-01") is None


# -- facts ----------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("ticker, lot, resale, limit", [
    ("SHA:600519", 100, None, None), ("SHE:300750", 100, None, None), ("SHA:688981", None, None, None), ("SHA:510300", 100, None, None),
    ("SHA:588000", 100, None, "fund20"), ("SHA:588300", 100, None, None), ("SHA:513100", 100, True, None), ("SHA:518880", 100, True, None),
    ("SHA:511010", 100, True, None), ("SHA:510900", 100, None, None), ("SHE:159915", 100, None, None), ("US:AAPL", 1, True, "none"),
    ("HKG:00700", 100, True, "none"), ("SHA:DEMO", 100, None, None), ("NASDAQ:DEMO", 1, True, "none")])
def test_only_what_is_certain_is_a_fact(ticker, lot, resale, limit, tmp_path):
    """A fact wins over the lists of broker/market_rules.py: "fund" for SHE:159915 would give it 10 % a day, and False for SHA:510900
    would take its same-day resale away; "main" would hide that a stock may be ST."""
    found = instruments.facts(ticker, directory=tmp_path)
    assert (found.lot, found.same_day_resale, found.limit_class) == (lot, resale, limit)


def test_what_the_data_taught_goes_before_the_general_rule(tmp_path):
    found = instruments.facts("SHE:159915", known={"listed": "2011-12-09", "limit_class": "fund20", "name": "x"}, directory=tmp_path)
    assert found.listed == "2011-12-09" and found.limit_class == "fund20"


@pytest.fixture
def quotes(monkeypatch):
    """The board lots Tencent states; ``answer["error"]`` makes it fail. The codes asked for in ``answer["asked"]``."""
    instruments.forget()
    answer = {"asked": [], "error": None, "lots": {"00005": 400, "02800": 500}}

    def ask(code):
        answer["asked"].append(code)
        if answer["error"]:
            raise answer["error"]
        return sources.HkLot(answer["lots"][code], "NAME " + code, "2026-12-24") if code in answer["lots"] else None
    monkeypatch.setattr(sources, "hk_lot", ask)
    yield answer
    instruments.forget()


NOW = datetime(2026, 12, 25, 12, tzinfo=timezone.utc)


def test_the_lot_of_a_hong_kong_stock_is_the_exchanges(quotes, tmp_path):
    before = instruments.facts("HKG:00005", directory=tmp_path)
    assert (before.lot, before.lot_source, quotes["asked"]) == (100, "assumed", []), "reading the facts asks nobody"
    assert instruments.refresh_hk_lot("00005", tmp_path, NOW) and instruments.refresh_hk_lot("02800", tmp_path, NOW)
    after = instruments.facts("HKG:00005", directory=tmp_path)
    assert (after.lot, after.lot_source, after.lot_as_of, after.stamp_exempt) == (400, "exchange", "2026-12-24", None)
    assert instruments.facts("HKG:02800", directory=tmp_path).lot == 500, "the second one does not push the first one out"
    assert not instruments.refresh_hk_lot("09999", tmp_path, NOW)
    assert instruments.facts("HKG:09999", directory=tmp_path).lot_source == "assumed", "Tencent does not know it"


def test_a_lot_is_asked_for_once_a_month_and_the_old_one_stays_when_that_fails(quotes, tmp_path):
    instruments.refresh_hk_lot("00005", tmp_path, NOW)
    assert instruments.refresh_hk_lot("00005", tmp_path, NOW + timedelta(days=29)) and quotes["asked"] == ["00005"]
    quotes["error"] = ConnectionError("no")
    later = NOW + timedelta(days=31)
    assert not instruments.refresh_hk_lot("00005", tmp_path, later) and not instruments.refresh_hk_lot("00005", tmp_path, later)
    assert quotes["asked"] == ["00005"] * 2, "a silent source is not asked with every run"
    assert not instruments.refresh_hk_lot("02800", tmp_path, later) and quotes["asked"][-1] == "02800", "another stock has its own turn"
    assert instruments.facts("HKG:00005", directory=tmp_path).lot == 400 and len(list(tmp_path.iterdir())) == 1


def test_a_broken_file_is_as_none(quotes, tmp_path):
    good = {"lot": 400, "name": "x", "as_of": "2026-12-24", "fetched_at": "2026-12-24T12:00:00+08:00"}
    for content in ("", "[]", "7", *(json.dumps({"00005": {**good, **wrong}}) for wrong in ({"lot": 0}, {"lot": None}, {"fetched_at": "x"})),
                    json.dumps({"00005": 1})):
        (tmp_path / instruments.HK_LOTS_FILE).write_text(content)
        instruments.forget()
        assert instruments.facts("HKG:00005", directory=tmp_path).lot_source == "assumed", content
    assert instruments.refresh_hk_lot("00005", tmp_path, NOW) and instruments.facts("HKG:00005", directory=tmp_path).lot == 400


def test_lots_that_arrive_at_the_same_time_are_all_kept(quotes, tmp_path):
    codes = [f"{number:05d}" for number in range(1, 41)]
    quotes["lots"] = {code: 100 + int(code) for code in codes}
    with ThreadPoolExecutor(8) as pool:
        assert all(pool.map(lambda code: instruments.refresh_hk_lot(code, tmp_path, NOW), codes))
    assert {code: row["lot"] for code, row in instruments.hk_lots(tmp_path).items()} == quotes["lots"]


def test_a_file_written_twice_within_one_tick_of_the_clock_is_read_again(quotes, tmp_path, monkeypatch):
    quotes["lots"] = {"00001": 100, "00002": 200}
    path = tmp_path / instruments.HK_LOTS_FILE
    for code in quotes["lots"]:
        assert instruments.refresh_hk_lot(code, tmp_path, NOW)
        os.utime(path, ns=(10 ** 18, 10 ** 18))
        assert code in instruments.hk_lots(tmp_path)


# -- checks ---------------------------------------------------------------------------------------------------

def bars(closes, first="2024-01-02", volume=1000.0, **columns):
    index = pd.bdate_range(first, periods=len(closes), name="date")
    frame = pd.DataFrame({name: closes for name in ("open", "high", "low", "close")}, index=index, dtype=float).assign(volume=volume)
    return frame.assign(amount=frame["close"] * frame["volume"], **columns)


def reference(frame):
    return frame["close"].shift(1).fillna(frame["close"])


def found_by(frame, other, compare="level", source="sina"):
    other = other.copy()
    other.attrs.update(source=source, compare=compare)
    return checks.compare(frame, other, 0.0051)


def days_of(frame):
    return [str(day.date()) for day in frame.index]


CN, HK, US = resolve("SHA:600000"), resolve("HKG:00700"), resolve("US:GME")
MAIN = InstrumentFacts(lot=100)


def test_a_comparison_counts_what_is_the_same_and_names_the_rest():
    ours, theirs = bars([10.0] * 30), bars([10.0] * 30)
    theirs.iloc[5, theirs.columns.get_loc("close")] = 10.004
    theirs.iloc[6, theirs.columns.get_loc("close")] = 10.05
    theirs.iloc[7, theirs.columns.get_loc("close")] = 11.0
    found = found_by(ours, theirs.drop(theirs.index[9]))
    assert (found.compared, found.same, found.far, len(found.differences), len(found.only_here)) == (29, 27, 1, 2, 1)
    assert Comparison.from_dict(json.loads(json.dumps(found.to_dict()))) == found
    assert found_by(ours, bars([10.0] * 3, "2020-01-02")) is None


def test_steps_are_compared_where_the_level_means_nothing():
    ours, theirs = bars([10.0, 11.0, 12.1] * 10), bars([5.0, 5.5, 6.05] * 10)
    assert found_by(ours, theirs, "steps").differences == [] and checks.not_the_same(found_by(ours, theirs))


@pytest.mark.parametrize("other, status, words", [([10.0] * 30, "ok", "都和新浪财经一致"), ([10.0] * 29 + [10.05], "warn", "有 1 天和新浪财经不同"),
                                                  ([10.0] * 27 + [10.5] * 3, "bad", "多半不是同一只")])
def test_the_second_source_in_words(other, status, words):
    found = found_by(bars([10.0] * 30), bars(other))
    check = checks.second_source(found, days_of(bars([10.0] * 30)))
    assert check.status == status and words in check.text


def test_the_second_source_says_which_days_it_covers():
    whole = days_of(bars([10.0] * 30))
    found = found_by(bars([10.0] * 30), bars([10.0] * 10, "2024-01-15"))._replace(asked=(whole[0], whole[-1]))
    check = checks.second_source(found, whole)
    assert check.status == "unknown" and check.detail["partly"]
    assert check.text == "只核对了一部分：30 天里比了 10 天。2024-01-15 到 2024-01-26 的收盘价都和新浪财经一致，共比了 10 天。另外 20 天新浪财经没有，没有核对。"
    assert checks.second_source(found, days_of(bars([10.0] * 5, "2023-01-02"))).status == checks.second_source(None, whole).status == "unknown"


@pytest.mark.parametrize("lacks, status", [(0, "ok"), (3, "ok"), (7, "ok"), (8, "unknown"), (20, "unknown")])
def test_a_tick_stands_from_three_quarters_on_and_says_what_is_lacking(lacks, status):
    ours = bars([10.0] * 30)
    found = found_by(ours, bars([10.0] * 30).drop(ours.index[5:5 + lacks]))._replace(asked=("2020-01-01", "2024-12-31"))
    check = checks.second_source(found, days_of(ours))
    assert (check.status, check.detail["compared"], check.detail["lacking"]) == (status, 30 - lacks, lacks)
    assert f"共比了 {30 - lacks} 天" in check.text and (f"另外 {lacks} 天新浪财经没有" in check.text) == (lacks > 0)


def test_a_day_nobody_was_asked_about_takes_the_tick_away():
    """The comparison is that of an earlier download, and the bars go on: the source could have them (f2-5)."""
    ours, whole = bars([10.0] * 31), bars([10.0] * 30)
    found = found_by(whole, whole)
    check = checks.second_source(found, days_of(ours))
    assert check.status == "unknown" and check.detail["unasked"] == 1 and "另外 1 天还没有核对" in check.text
    assert checks.second_source(found._replace(asked=("2024-01-02", "2024-12-31")), days_of(ours)).status == "ok"


def test_bars_that_are_the_second_source_s_own_are_not_called_compared():
    ours = bars([10.0] * 30)
    days = days_of(ours)
    found = found_by(ours, ours)._replace(asked=(days[0], days[-1]), own=[(days[0], days[19])])
    check = checks.second_source(found, days)
    assert (check.status, check.detail["compared"]) == ("unknown", 10) and "另外 20 天的价格就是新浪财经的" in check.text


def test_a_bar_on_a_holiday_is_named():
    frame = bars([10.0] * 10)
    expected = frame.index[1:]
    check = checks.sessions(frame, expected)
    assert check.status == "ok" and "2024-01-03 之前不知道" in check.text, "before the first known session nothing is claimed"
    check = checks.sessions(frame, frame.index.delete(4))
    assert check.status == "warn" and check.dates == (str(frame.index[4].date()),) and "休市却有行情" in check.text


def test_missing_days_nobody_can_explain():
    frame = bars([10.0] * 30)
    few, many = checks.sessions(frame.drop(frame.index[3:5]), frame.index), checks.sessions(frame.drop(frame.index[3:12]), frame.index)
    assert (few.status, many.status, few.count, many.count) == ("warn", "warn", 2, 9) and "没有第二处来源可以确认" in few.text
    assert checks.sessions(frame, None).status == "unknown"


def test_a_halt_is_no_doubt_when_two_sources_have_no_trade_and_is_one_where_the_second_does_not_reach():
    whole = bars([10.0] * 60)
    halted = whole.drop(whole.index[[5, 6, 40, 41, 42]])
    both = checks.sessions(halted, whole.index, found_by(halted, halted))
    assert (both.status, both.detail["halted"]) == ("ok", 5) and both.text == "60 个交易日里 5 天停牌，两处来源那些天都没有成交；其余的都有行情。"
    later = halted[halted.index >= whole.index[20]]                    # the second source begins on the 21st day
    check = checks.sessions(halted, whole.index, found_by(halted, later))
    assert (check.status, check.count, check.dates) == ("warn", 2, tuple(str(day.date()) for day in whole.index[5:7]))
    assert f"新浪财经的价格只有 {whole.index[20].date()} 到 {whole.index[-1].date()}，这些天不在里面" in check.text and "另有 3 天停牌" in check.text
    assert checks.sessions(halted, whole.index, found_by(halted, whole)).status == "bad", "the second source traded on them"


@pytest.mark.parametrize("close, status", [(11.0, "ok"), (9.0, "ok"), (11.03, "warn"), (8.0, "warn")])
def test_a_move_beyond_the_limit(close, status):
    frame = bars([10.0] * 10 + [close])
    assert checks.moves(CN, MAIN, frame, reference(frame), []).status == status


def test_the_first_days_of_a_new_stock_and_a_day_after_a_long_halt_have_no_limit():
    frame = bars([10.0, 14.4, 20.0, 26.0])
    assert checks.moves(CN, InstrumentFacts(listed="2024-01-02"), frame, reference(frame), []).status == "ok"
    frame = bars([10.0] * 5 + [30.0])
    frame.index = [*frame.index[:5], frame.index[4] + pd.Timedelta(days=90)]
    assert checks.moves(CN, MAIN, frame, reference(frame), []).status == "ok"


def test_a_fund_that_moves_more_than_a_tenth_has_the_wide_limit():
    fund, frame = resolve("SHE:159999"), bars([1.0] * 5 + [1.15] * 5)             # a code no list has
    facts = InstrumentFacts()
    assert checks.is_wide_fund(fund, facts, frame, reference(frame), [])
    assert not checks.is_wide_fund(fund, facts, frame, reference(frame), [CorporateAction(str(frame.index[5].date()), cash=0.1)]), "an event may explain it"
    assert checks.moves(fund, InstrumentFacts(limit_class="fund20"), frame, reference(frame), []).status == "ok"


def test_a_jump_of_a_market_without_limits():
    frame = bars([10.0] * 15 + [20.0] * 15)
    assert checks.moves(HK, InstrumentFacts(), frame, reference(frame), []).status == "bad"
    twice = found_by(frame, frame)
    assert checks.moves(HK, InstrumentFacts(), frame, reference(frame), [], twice).status == "bad", "both state the price as traded: a split nobody lists"
    news = frame.assign(**{name: frame[name].where(frame.index != frame.index[15], frame[name] * 20) for name in ("volume", "amount")})
    assert checks.moves(HK, InstrumentFacts(), news, reference(news), [], twice).status == "warn", "so much trading comes with news, not with a split"
    # US:GME on 2021-02-02: 225.00, then 140.76 at the open and 90.00 at the close, with the money of the wild days before it. 2.5 to 1 at the close only.
    wild = bars([225.0] * 15 + [90.0] * 5)
    wild.loc[wild.index[15], ["open", "high", "low"]] = [140.76, 158.0, 74.22]
    for found in (None, found_by(wild, wild)):
        said = checks.moves(US, InstrumentFacts(), wild, reference(wild), [], found)
        assert said.status == "warn" and "按真实的涨跌计算" in said.text, "no split of less than 3 to 1 opens at 1.6 to 1"
    gap = bars([10.0] * 5 + [8.5] * 5)
    assert checks.moves(HK, InstrumentFacts(), gap, reference(gap), []).status == "ok"
    assert checks.moves(HK, InstrumentFacts(), gap, reference(gap), [], blind=True).status == "warn"


def test_the_unit_of_the_volume():
    good = bars([10.0] * 10, volume=1e6)
    assert checks.scale(good).status == "ok" and checks.scale(good.assign(volume=1e4)).status == "bad"
    assert checks.scale(good.drop(columns="amount")).status == checks.scale(good.assign(amount=float("nan"))).status == "unknown"
    assert checks.scale(bars([10.0] * 10, volume=50.0)).status == "unknown", "too small to tell"


@pytest.mark.parametrize("notes, checked, status", [
    ([], True, "ok"), ([Note("info", "说明")], True, "ok"), ([], False, "warn"), ([Note("unchecked", "对不上", "2024-05-06")], True, "warn"),
    ([Note("no_amount", "没有金额", "2024-05-06")], True, "bad")])
def test_the_events_in_words(notes, checked, status):
    check = checks.events([CorporateAction("2024-05-06", cash=1.0, checked=checked)], notes, ("tencent", "sina"))
    assert check.status == status and (not notes or status == "ok" or notes[0].text in check.text)


def test_no_events_and_a_source_that_has_none_are_told_apart():
    assert checks.events([], (), ("tencent", "sina")).status == "ok" and "没有分红" in checks.events([], (), ("tencent",)).text
    assert checks.events([], asked=False).status == "unknown"


def test_rows_without_a_trade_and_the_end_of_the_data():
    assert [checks.half_days(*case).status for case in (((), ()), ((), ("2024-05-06",)), (("2024-05-06",), (), "sina"))] == ["ok", "ok", "warn"]
    assert [checks.fresh(*case[:2], early=case[2]).status for case in ((None, None, False), ("2024-05-06", "2024-05-06", False),
                                                                       ("2024-05-06", "2024-05-07", True))] == ["bad", "ok", "warn"]


def test_the_whole_is_in_order_only_when_the_essential_checks_are():
    fine = dict.fromkeys(checks.ESSENTIAL, "ok")
    assert checks.overall({**fine, "scale": "unknown"}) == "ok" and checks.overall({**fine, "second_source": "unknown"}) == "unknown"
    assert checks.overall({**fine, "second_source": "unknown", "fresh": "warn"}) == "warn" and checks.overall({**fine, "moves": "bad", "fresh": "warn"}) == "bad"
    assert checks.overall({}) == checks.overall({"demo": "unknown"}) == "unknown"


def test_a_lot_is_not_lost_when_two_files_look_the_same(quotes, tmp_path, monkeypatch):
    """Two writes within one tick of the file system's clock: what a reader kept of the first one stood for the second."""
    quotes["lots"] = {"00001": 101, "00002": 102, "00003": 103}
    assert instruments.refresh_hk_lot("00001", tmp_path, NOW)
    first = dict(instruments.hk_lots(tmp_path))
    path = tmp_path / instruments.HK_LOTS_FILE
    assert instruments.refresh_hk_lot("00002", tmp_path, NOW)
    instruments.hk_lots(tmp_path)
    monkeypatch.setitem(instruments._read, str(path), (instruments._read[str(path)][0], first))          # a slow reader comes last
    assert instruments.refresh_hk_lot("00003", tmp_path, NOW)
    assert {code: row["lot"] for code, row in instruments.hk_lots(tmp_path).items()} == quotes["lots"]
