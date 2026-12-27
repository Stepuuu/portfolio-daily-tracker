"""Events only a company's notice tells, bars that only repeat another day, and facts asked for late (offline)."""
import json
import re
from dataclasses import replace
from datetime import date

import pandas as pd
import pytest

from backtesting.contracts import CorporateAction, InstrumentFacts, MarketData
from backtesting.data import actions as events
from backtesting.data import checks, instruments, notices, sources
from backtesting.data.actions import COMPANY, EASTMONEY, SINA, TENCENT, Note, Text
from backtesting.data.loader import DataLoader, _without_repeats
from backtesting.data.sources import UsDividend
from backtesting.data.symbols import resolve
from tests.backtesting.test_events_mainland import reorganise, two_bars, world           # noqa: F401
from tests.fake_market import END, EX_DATE, START, SYMBOL, TICKER, World, rows_of


# -- the tables ---------------------------------------------------------------------------------------------------

def test_every_reorganisation_has_its_notice_and_what_an_ordinary_holder_got():
    content = json.loads((notices.HERE / "reorganisations.json").read_text(encoding="utf-8"))
    rows = content["rows"]
    assert notices.count() == len(rows) == len({(row["code"], row["ex_date"]) for row in rows}) >= 100 and notices.read_on() == content["read"]
    for row in rows:
        assert len(row["code"]) == 6 and row["url"].startswith("https://static.cninfo.com.cn/finalpage/") and row["notice"] in row["url"], row
        assert date.fromisoformat(row["ex_date"]).weekday() < 5 and date.fromisoformat(row["notice"]) <= date.fromisoformat(content["read"]), row
        assert row["shares"] is None or 0 <= row["shares"] < 5, row
        assert row.get("reference", 1.0) > 0 and set(row) <= {"code", "ex_date", "shares", "cash", "reference", "worked_out", "notice", "url", "plan", "states"}, row
        if "worked_out" in row:
            assert row["shares"] == pytest.approx(eval(row["worked_out"].replace(",", "")), abs=2e-6), row           # noqa: S307 (our own file)
        # The linked paper states the day (ev-5: four did not): the ex-day itself, or the record day, which is the session before.
        stated, = (date(*map(int, found)) for found in re.findall(r"(\d{4})年(\d{1,2})月(\d{1,2})日", row["states"]))
        assert (date.fromisoformat(row["ex_date"]) - stated).days in ((1, 2, 3) if "登记日" in row["states"] else (0,)), row
    named = {"600423", "600734", "002713", "002647", "300010", "300091", "300159", "300370", "600515", "000564", "600518", "600179", "600654"}
    assert named <= {row["code"] for row in rows} and notices.reorganisations("600519") == {}
    assert {row["code"] for row in rows if row["shares"]} == {"000033", "000525", "000564", "000615", "000981", "002021", "002323", "300116", "600179", "600515", "603007"}


def test_the_rows_of_other_markets_have_a_source_and_go_to_their_stock_only():
    rows = json.loads((notices.HERE / "other_events.json").read_text(encoding="utf-8"))["rows"]
    assert all(row["source"].startswith("https://") and row["basis"] and date.fromisoformat(row["ex_date"]) for row in rows)
    assert notices.others("US", "NVO")["2014-01-09"].shares == 4 and notices.others("HK", "NVO") == {} == notices.others("CN", "NVO")


def test_a_reorganisation_that_changed_nothing_for_the_holder_and_the_price_is_no_event():
    """000711 on 2023-12-18: all new shares went to creditors and investors and the exchange left the reference price as it was. An event would
    say that it was lowered."""
    day, bars = EX_DATE, two_bars(EX_DATE, 10.0, 9.0)
    told = {day: notices.Reorganisation(day, 0.0, 0.0, None)}
    assert list(events.a_stock(bars, {}, {}, told=told)) == [] == events.a_stock(bars, {}, {}, told=told).notes
    lowered, = events.a_stock(bars, {}, {day: 0.9}, told=told)
    assert lowered.kinds == ("unpaid",) and lowered.checked and lowered.cash == lowered.share_ratio == 0


def test_the_reference_price_of_a_notice_counts_before_that_of_sina():
    """000564 on 2021-12-31 (ev-1): the notice says 1.80, and the day was locked 5 % below it, at 1.71. Sina's file says 1.336: a sale was filled at 1.71."""
    day, bars, told = "2021-12-31", two_bars("2021-12-31", 4.28, 1.71), notices.reorganisations("000564")
    found = events.a_stock(bars, {}, {day: 1.336 / 4.28}, {}, {}, told=told)
    action, = found
    assert action.reference_factor * 4.28 == pytest.approx(1.80) and action.share_ratio == 2.1898786 and action.sources == (COMPANY,) and action.checked
    market = MarketData.build("SHE:000564", bars, found)
    assert market.reference[day] == pytest.approx(1.80) and abs(1.71 / market.reference[day] - 1) <= 0.0501
    assert checks.moves(resolve("SHE:000564"), InstrumentFacts(), market.raw, market.reference, found).status == "ok"
    agreed, = events.a_stock(bars, {}, {day: 1.80 / 4.28}, {}, {}, told=told)
    assert agreed.sources == (COMPANY, SINA)
    without, = events.a_stock(bars, {}, {day: 0.4}, {}, {}, told={day: notices.Reorganisation(day, 2.0)})
    assert without.reference_factor == 0.4 and without.sources == (COMPANY, SINA), "a notice without a price"


# -- stored events, and nobody answers ----------------------------------------------------------------------------

def test_a_lowered_reference_price_names_the_notice_only_when_there_was_one():
    """ev-4: a store of older rules said 按公司公告 of 600515, whose notice says 0.75 new shares for one."""
    guessed = CorporateAction("2021-12-22", reference_factor=0.4, kinds=("unpaid",), sources=(SINA,), checked=True)
    assert "按公司公告" not in events.describe(guessed) and "没有查到持有人收到了什么" in events.describe(guessed)
    assert "按公司公告" in events.describe(replace(guessed, sources=(COMPANY, SINA)))


def test_stored_events_are_corrected_by_our_own_tables_when_nobody_answers():
    paid = CorporateAction("2021-12-20", cash=0.1, kinds=("cash",), sources=(TENCENT, SINA), checked=True)
    day, bars = "2021-12-22", two_bars("2021-12-22", 10.0, 5.87)
    guessed = CorporateAction(day, reference_factor=0.587, kinds=("unpaid",), sources=(SINA,), checked=True)
    found = events.with_the_tables("CN", "600515", bars, [guessed], [Note("unpaid", "guessed", day), Note("info", "stays")])
    assert [(action.share_ratio, action.sources) for action in found] == [(0.750318, (COMPANY, SINA))] and [note.kind for note in found.notes] == ["info", "known"]
    assert events.with_the_tables("CN", "600515", bars, found, found.notes) == found, "once is enough"
    unknown = events.with_the_tables("CN", "600518", two_bars("2021-12-15", 5.0, 4.3), [replace(guessed, ex_date="2021-12-15")])
    assert [note.kind for note in unknown.notes] == ["no_amount"] and checks.events(unknown, unknown.notes).status == "bad"
    assert events.with_the_tables("CN", "600519", bars, [paid]) == [paid] and events.with_the_tables("CN", "600515", two_bars("2020-12-22", 9.0, 9.0), []) == []
    missing = events.with_the_tables("CN", "600515", bars, [])
    assert [action.share_ratio for action in missing] == [0.750318], "older rules knew nothing of the day"


def test_the_tables_of_the_other_markets_correct_stored_events_too():
    day, bars = "2024-04-02", us_bars(175.0, "2024-04-02", 142.0, 139.0)
    old = CorporateAction(day, cash=0.28, kinds=("cash",), sources=(EASTMONEY, TENCENT), checked=True, pay_date="2024-04-25")
    spun, = events.with_the_tables("US", "GE", bars, [old], [Note("blind", "no spin-offs")])
    assert spun.spun > 30 and spun.cash == pytest.approx(spun.spun + 0.28) and spun.kinds == ("cash", "spin_off") and spun.pay_date == "2024-04-25"
    assert spun.sources == (EASTMONEY, TENCENT, COMPANY) and spun.checked and events.with_the_tables("US", "GE", bars, [spun]) == [spun]
    split, = events.with_the_tables("US", "NVO", us_bars(189.35, "2014-01-09", 38.1, 38.29), [])
    assert split.share_ratio == 4
    condition = CorporateAction("2015-12-29", cash=7.5, kinds=("cash",), sources=(TENCENT,))
    unpaid = events.with_the_tables("HK", "01038", us_bars(72.0, "2015-12-29", 72.0, 72.0), [condition])
    assert unpaid == [] and [note.kind for note in unpaid.notes] == ["known"]
    handed, = events.with_the_tables("HK", "02378", us_bars(147.0, "2019-10-17", 128.0, 127.0), [])
    assert handed.spun == 22.23 and COMPANY in handed.sources


# -- the days and events of a run ---------------------------------------------------------------------------------

def test_a_halt_that_was_over_before_the_run_is_no_doubt_about_it():
    """st-6 (1): 000651 from the end of its halt on: "151 doubtful places in the prices", all of them before the start."""
    days = pd.bdate_range("2024-01-01", periods=60, name="date")
    bars = pd.DataFrame(10.0, index=days[:5].append(days[40:]), columns=["open", "high", "low", "close"]).assign(volume=1e6)
    assert checks.sessions(bars, days).count == 35 and checks.sessions(bars, days).status == "warn"
    run = checks.sessions(bars, days, since=str(days[39].date()))
    assert run.count == 1 and "20" not in run.text[:3]
    whole = checks.sessions(bars, days, since=str(days[40].date()))
    assert whole.status == "ok" and whole.detail["expected"] == 20 and "20 个交易日都有行情" in whole.text and "之前不知道" not in whole.text


def test_the_check_counts_the_events_of_the_run():
    """pg-12 (3): US:GE, 22 in the check and 21 in the table: one fell into the days that are only read before the run."""
    several = [CorporateAction(day, cash=0.08, checked=True, sources=(EASTMONEY, TENCENT)) for day in ("2024-01-05", "2024-04-05", "2024-07-05")]
    note = Note("left_out", "seen by the method", "2024-01-05", 0.1, "USD")
    assert checks.events(several, [], (EASTMONEY,)).text.startswith("3 次") and checks.events(several, [], (EASTMONEY,), since="2024-01-05").text.startswith("2 次")
    assert checks.events(several, [note], since="2024-02-01").status == "warn", "what the method saw stays"
    assert "没有分红" in checks.events(several, [], since="2024-07-05").text


# -- United States ------------------------------------------------------------------------------------------------

def us_bars(before, day, opened, closed):
    index = pd.DatetimeIndex([pd.Timestamp(day) - pd.offsets.BDay(1), pd.Timestamp(day), pd.Timestamp(day) + pd.offsets.BDay(1)], name="date")
    frame = pd.DataFrame({"open": [before, opened, closed], "close": [before, closed, closed]}, index=index, dtype=float)
    return frame.assign(high=frame.max(axis=1), low=frame.min(axis=1), volume=1e6)


def test_a_repayment_of_capital_with_a_merger_of_the_shares_is_booked():
    """US:ASML on 2012-11-29 (n2-7): 11.86 dollars for each share and 77 new ones for 100. Tencent has 15.40 for a new share and no merger."""
    day, bars = "2012-11-29", us_bars(59.25, "2012-11-29", 62.62, 62.46)
    table = {"2012-05-02": UsDividend(0.61, 0.0, None), "2013-05-01": UsDividend(0.69, 0.0, None)}
    found = events.us(bars, None, {}, table, {day: Text(cash=15.4)}, {}, notices.others("US", "ASML"))
    action, = found
    assert (action.cash, action.share_ratio, action.sources, action.checked) == (11.858, -0.23, (COMPANY,), True)
    market = MarketData.build("US:ASML", bars, found)
    assert market.reference.iloc[1] == pytest.approx(61.55, abs=0.01) and "公司公告" in found.notes[0].text and found.notes[0].kind == "known"
    without = events.us(bars, None, {}, {**table, "2012-11-01": UsDividend(0.1, 0.0, None)}, {day: Text(cash=15.4)}, {})
    assert list(without) == [] and without.notes[0].kind == "no_amount", "a quarter of the price is no side note"


def test_a_split_no_list_has_is_booked_from_the_notice():
    """US:NVO on 2014-01-09 (f1-9): five receipts for one; Sina's list begins with the split of 2023."""
    bars = us_bars(189.35, "2014-01-09", 38.1, 38.29)
    found = events.us(bars, None, {"2023-09-20": 1.0}, {}, {}, {}, notices.others("US", "NVO"))
    action, = found
    assert (action.share_ratio, action.kinds, action.checked) == (4, ("split",), True) and bars["close"].iloc[1] * 5 / 189.35 - 1 == pytest.approx(0.011, abs=0.001)
    restated = events.us(us_bars(37.87, "2014-01-09", 38.1, 38.29), None, {}, {}, {}, {}, notices.others("US", "NVO"))
    assert list(restated) == [] and restated.notes[0].kind == "no_amount", "prices that a source has put on the new scale"


# -- bars that repeat another day ---------------------------------------------------------------------------------

DAYS = pd.bdate_range("2012-02-01", periods=12, name="date")


def daily(closes):
    close = pd.Series(closes, index=DAYS, dtype=float)
    return pd.DataFrame({"open": close - 1, "high": close + 2, "low": close - 2, "close": close, "volume": close * 1e4, "amount": close * close * 1e4})


def test_of_two_equal_bars_one_is_taken_from_the_second_source_or_both_are_left_out():
    """AAPL on 2012-02-22 and 23 (n2-8, ev-2): the same numbers, volume and all. Which of the two days they belong to only another source tells:
    the earlier bar was kept, and it was the next day's."""
    right = daily(range(100, 112))
    copied, copies = right.copy(), []
    copied.iloc[5] = copied.iloc[4]
    taken = _without_repeats(copied, right, copies)
    assert taken.equals(right) and copies == [("2012-02-08", True)]
    copies.clear()
    left = _without_repeats(copied, copied, copies)
    assert list(left.index) == [day for day in DAYS if day not in DAYS[4:6]], "the other source has the same mistake"
    assert copies == [("2012-02-07", False), ("2012-02-08", False)]
    copies.clear()
    early = right.copy()
    early.iloc[4] = early.iloc[5]                # the day before was overwritten, and the second source shows which of the two it is
    assert _without_repeats(early, right, copies).equals(right) and copies == [("2012-02-07", True)]
    copies.clear()
    far = right.copy()
    far.iloc[9] = far.iloc[4]
    assert len(_without_repeats(far, None, copies)) == 10 and copies == [("2012-02-07", False), ("2012-02-14", False)]
    copies.clear()
    thrice = right.copy()
    thrice.iloc[5] = thrice.iloc[6] = thrice.iloc[4]
    assert _without_repeats(thrice, right, copies).equals(right) and copies == [("2012-02-08", True), ("2012-02-09", True)]
    copies.clear()
    assert len(_without_repeats(thrice, right.iloc[:6], copies)) == 10 and copies == [("2012-02-08", True), ("2012-02-07", False), ("2012-02-09", False)]


def test_a_day_a_document_proves_keeps_its_bar():
    """Apple closed at 513.04 on 2012-02-22; Sina has 516.39 on both days, the close of the 23rd."""
    days = pd.DatetimeIndex(["2012-02-21", "2012-02-22", "2012-02-23", "2012-02-24"], name="date")
    close = pd.Series([514.85, 516.39, 516.39, 522.41], index=days)
    bars = pd.DataFrame({"open": [506.88, 515.08, 515.08, 519.67], "high": [514.85, 517.83, 517.83, 522.90], "low": [504.12, 509.50, 509.50, 518.64], "close": close,
                         "volume": [1e6, 2e6, 2e6, 1e6], "amount": close * 1e6})
    copies = []
    assert list(_without_repeats(bars, None, copies).index) == [days[0], days[2], days[3]] and copies == [("2012-02-22", False)]


def test_a_bar_copied_onto_a_holiday_belongs_to_the_session():
    """KO: Sina has the bar of Friday, 2009-09-04, also on Labor Day."""
    days = pd.DatetimeIndex(["2009-09-03", "2009-09-04", "2009-09-07", "2009-09-08"], name="date")
    close = pd.Series([49.0, 50.0, 50.0, 51.0], index=days)
    bars = pd.DataFrame({"open": close - 1, "high": close + 1, "low": close - 2, "close": close, "volume": close * 1e4, "amount": close * close * 1e4})
    copies = []
    assert list(_without_repeats(bars, None, copies).index) == [days[0], days[1], days[3]] and copies == [("2009-09-07", False)]


def test_one_price_a_day_and_a_clean_series_are_no_copies():
    thin, copies = daily([100.0] * 12), []
    for name in ("open", "high", "low"):
        thin[name] = thin["close"]
    assert _without_repeats(thin, None, copies) is thin and _without_repeats(daily(range(100, 112)), None, copies) is not None and copies == []


def test_the_loader_names_the_days_of_the_request_and_the_checks_say_them(monkeypatch, tmp_path):
    world = World(monkeypatch, tmp_path)             # noqa: F811
    monkeypatch.setattr(sources, "YAHOO_ASKED", False)
    whole = daily(range(100, 112))
    whole.iloc[2], whole.iloc[8] = whole.iloc[1], whole.iloc[7]
    monkeypatch.setattr(sources, "sina_us_bars", lambda code: whole)
    world.market.exchanges["TEST"] = "OQ"
    texts = [str(day.date()) for day in DAYS]
    world.market.tencent["usTEST.OQ"] = rows_of(texts[:8], volume=1e6, **{name: daily(range(100, 112))[name].tolist() for name in ("open", "high", "low", "close")})
    raw = DataLoader(now=lambda: world.moment).get_daily("US:TEST", texts[4], texts[-1], adjust="")
    assert raw.attrs["repeated"] == {"taken": [], "left_out": texts[7:9], "source": "tencent"} and raw.index.intersection(DAYS[7:9]).empty
    everything = DataLoader(now=lambda: world.moment).get_daily("US:TEST", texts[0], texts[-1], adjust="")
    assert everything.attrs["repeated"]["taken"] == [texts[2]] and everything.loc[texts[2], "close"] == 102.0
    said = checks.half_days([], [], repeated=everything.attrs["repeated"])
    assert said.status == "warn" and texts[8] in said.text and "腾讯财经" in said.text and said.dates == (texts[2], *texts[7:9])
    assert checks.sessions(everything, DAYS, left_out=texts[7:9]).status == "ok"
    assert checks.sessions(everything, DAYS).status == "warn"
    assert checks.half_days([], [], repeated={"taken": [], "left_out": [], "source": "tencent"}).status == "ok"


# -- mainland: a day nobody lists, the income of a money fund, the lot ---------------------------------------------

def test_a_day_that_opened_outside_its_limits_asks_for_the_capital(world):              # noqa: F811
    """600518 on 2021-12-15 (n1-2): no source lists the ex-day, and the page said nothing but 可能是复牌."""
    reorganise(world)
    world.market.sina[SYMBOL] = {}
    world.closes = {day: 10.0 if day < EX_DATE else 7.0 for day in world.closes}
    texts = world.market.tencent[SYMBOL]
    world.market.tencent[SYMBOL] = [[row[0], *(("7.0",) * 4 if row[0] >= EX_DATE else row[1:5]), *row[5:]] for row in texts]
    found = DataLoader(now=lambda: world.moment).get_actions(TICKER, START, END)
    assert list(found) == [] and [(note.kind, note.day) for note in found.notes] == [("no_amount", EX_DATE)] and "127%" in found.notes[0].text
    world.market.silent.add(("eastmoney", "RPT_F10_EH_EQUITY"))
    DataLoader.events_memory.clear()
    quiet = DataLoader(now=lambda: world.moment).get_actions(TICKER, START, END)
    assert list(quiet) == [] and EASTMONEY in quiet.silent, "nobody lists the day, so nothing is refused; but it is asked for again"


def test_a_lot_nobody_was_told_is_missing_until_it_is_kept(tmp_path, monkeypatch):
    assert instruments.lot_missing("HKG:01038", tmp_path) and not any(instruments.lot_missing(ticker, tmp_path) for ticker in ("SHA:600519", "US:AAPL", "IDX:HSI", "nothing"))
    monkeypatch.setattr(sources, "hk_lot", lambda code: sources.HkLot(500, "长江基建集团", "2026-12-24"))
    assert instruments.refresh_hk_lot("01038", tmp_path) and not instruments.lot_missing("HKG:01038", tmp_path)
