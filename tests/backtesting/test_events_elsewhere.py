"""Dividends of funds, Hong Kong and US shares that the sources date or count differently, money market funds, and jumps of 40 % (offline).

The figures are those the sources gave for real instruments: 511880, 01038, TSM, ASML, UVXY and 511990."""
import json

import pandas as pd
import pytest

from backtesting.contracts import InstrumentFacts
from backtesting.data import actions as events
from backtesting.data import checks, notices, sources
from backtesting.data.actions import EASTMONEY, SINA, TENCENT, Text
from backtesting.data.loader import DataLoader
from backtesting.data.sources import FundPage, HkDividend, UsDividend
from backtesting.data.symbols import resolve
from tests.fake_market import FakeMarket, clock, rows_of


def bars_of(closes, days=None, amount=None):
    index = pd.DatetimeIndex(days, name="date") if days else pd.bdate_range("2024-01-02", periods=len(closes), name="date")
    frame = pd.DataFrame({name: closes for name in ("open", "high", "low", "close")}, index=index, dtype=float)
    return frame.assign(volume=1000.0, amount=amount or [price * 1000 for price in closes])


def day_of(bars, at):
    return str(bars.index[at].date())


def calm(level, days, falls=()):
    """A price that moves by 0.1 % a day, and by what ``falls`` {place: amount} says."""
    out, falls = [], dict(falls)
    for at in range(days):
        level -= falls.get(at, 0.0)
        out.append(round(level * (1 + 0.001 * (at % 2)), 3))
    return out


# -- one dividend on two days ---------------------------------------------------------------------------

@pytest.mark.parametrize("fell, booked", [(10, 10), (12, 12)])
def test_a_dividend_of_a_fund_two_sources_date_two_sessions_apart_is_paid_once(fell, booked):
    """511880 (N4): Sina and Eastmoney had the dividend of every year on two days, and both were paid out: +19.0 % instead of +9.7 %."""
    bars = bars_of(calm(102.0, 30, {fell: 2.0}))
    listed, page = {day_of(bars, 12): (2.015, 0.0)}, FundPage({day_of(bars, 10): (2.015, None, None)}, {})
    found = events.fund(bars, listed, page)
    assert [(action.ex_date, action.cash) for action in found] == [(day_of(bars, booked), 2.015)] and [note.kind for note in found.notes] == ["info"]
    assert found[0].checked and found[0].sources == (SINA, EASTMONEY)


def test_two_dividends_of_a_fund_are_two():
    bars = bars_of(calm(102.0, 40, {10: 2.0, 30: 2.0}))
    found = events.fund(bars, {day_of(bars, 10): (2.0, 0.0), day_of(bars, 30): (2.0, 0.0)}, FundPage({day_of(bars, 10): (2.0, None, None), day_of(bars, 30): (2.0, None, None)}, {}))
    assert len(found) == 2 and found.notes == []


@pytest.mark.parametrize("fell, count", [(False, 3), (True, 4)])
def test_a_dividend_of_a_fund_the_other_source_does_not_have_needs_a_fall(fell, count):
    bars = bars_of(calm(100.0, 60, {10: 1.0, 25: 1.0, 40: 1.0, **({32: 1.5} if fell else {})}))
    both = {day_of(bars, at): 1.0 for at in (10, 25, 40)}
    listed = {**{day: (cash, 0.0) for day, cash in both.items()}, day_of(bars, 32): (1.5, 0.0)}
    found = events.fund(bars, listed, FundPage({day: (cash, None, None) for day, cash in both.items()}, {}))
    assert len(found) == count and ([note.kind for note in found.notes] == ["left_out"]) is not fell


def test_a_payment_the_price_denies_is_not_counted_though_the_other_source_has_none_at_all():
    """512890 on 2026-12-27: for some minutes Eastmoney's page listed 0.185 and 0.1 a unit of 1.12, which nobody was paid; Sina has no dividend of the fund,
    so it has none around it either. Ten years then came to +226.7 % instead of +149.2 %."""
    bars = bars_of(calm(1.12, 200))
    page = FundPage({day_of(bars, 60): (0.185, None, None), day_of(bars, 90): (0.1, None, None), day_of(bars, 120): (0.01, None, None)}, {})
    found = events.fund(bars, {}, page)
    assert [(action.cash, action.checked) for action in found] == [(0.01, False)], "a hundredth can hide in the price: counted, and said"
    assert [note.kind for note in found.notes if note.day != day_of(bars, 120)] == ["no_amount", "left_out"]
    fell = bars_of(calm(1.12, 200, {60: 0.185}))
    assert [action.cash for action in events.fund(fell, {}, FundPage({day_of(fell, 60): (0.185, None, None)}, {}))] == [0.185]


# -- a dividend only one source has -----------------------------------------------------------------------

def hong_kong(fell, paid=3.0):
    """A dividend in the middle that only Sina's file has, between two that everybody has."""
    bars = bars_of(calm(70.0, 200, {50: 0.6, 150: 1.55, **({100: paid} if fell else {})}))
    around = {day_of(bars, 50): 0.6, day_of(bars, 150): 1.55}
    sina = {**{day: (cash, 0.0) for day, cash in around.items()}, day_of(bars, 100): (paid, 0.0)}
    table = {day: HkDividend(cash, 0.0, (), None, "") for day, cash in around.items()}
    return bars, sina, table, {day: Text(cash=cash) for day, cash in around.items()}


def test_a_hong_kong_dividend_only_one_source_has_is_not_paid_when_the_price_did_not_fall():
    bars, sina, table, texts = hong_kong(fell=False)
    found = events.hk(bars, texts, sina, table, None)
    assert [action.cash for action in found] == [0.6, 1.55] and [note.kind for note in found.notes] == ["left_out"]
    said = found.notes[0].text
    assert "3 港元" in said and "新浪财经" in said and "没有计入" in said
    check = checks.events(found, found.notes, (SINA,))
    assert check.status == "warn" and check.detail["not_counted"] == {"count": 1, "sum": 3.0, "currency": "HKD"}


def test_a_payment_of_more_than_a_tenth_of_the_price_is_no_remark():
    """7.50 of 70 dollars: whether the holder got it decides the result, so the run is refused, whichever market it is. Two sources that deny it settle it."""
    bars, sina, table, texts = hong_kong(fell=False, paid=7.5)
    assert [note.kind for note in events.hk(bars, texts, sina, table).notes] == ["left_out"]
    found = events.hk(bars, {}, sina, table)
    assert [note.kind for note in found.notes] == ["no_amount"] and "11%" in found.notes[0].text
    check = checks.events(found, found.notes, (SINA,))
    assert check.status == "bad" and "之后开始回测" in check.text
    day = lambda at: day_of(bars, at)        # noqa: E731
    dollars = events.us(bars, None, {}, {day(50): UsDividend(0.6, 0.0, None), day(100): UsDividend(15.4, 0.0, None), day(150): UsDividend(1.55, 0.0, None)},
                        {day(50): Text(cash=0.6), day(150): Text(cash=1.55)})
    assert [note.kind for note in dollars.notes if note.kind != "blind"] == ["no_amount"]


def test_a_dividend_the_company_did_not_pay_after_all():
    """01038 (N3): 7.50 a share for 2015-12-29 is in Tencent's list, under a condition the holders voted down."""
    bars = bars_of(calm(70.0, 60, {10: 0.6, 50: 1.55}))
    day, around = day_of(bars, 30), {day_of(bars, 10): 0.6, day_of(bars, 50): 1.55}
    texts = {**{at: Text(cash=cash) for at, cash in around.items()}, day: Text(cash=7.5)}
    sina = {at: (cash, 0.0) for at, cash in around.items()}
    found = events.hk(bars, texts, sina, {}, told={day: notices.Event(day, not_paid=7.5)})
    assert [action.cash for action in found] == [0.6, 1.55] and [note.kind for note in found.notes] == ["known"]
    assert checks.events(found, found.notes, (SINA,)).status == "ok"
    assert notices.others("HK", "01038")["2015-12-29"].not_paid == 7.5


def test_it_is_paid_when_the_price_fell_by_it_or_when_nobody_else_answers():
    bars, sina, table, texts = hong_kong(fell=True, paid=7.5)
    assert [action.cash for action in events.hk(bars, texts, sina, {}, None)] == [0.6, 7.5, 1.55]
    bars, sina, table, texts = hong_kong(fell=False, paid=7.5)
    alone = events.hk(bars, {}, sina, {}, None)
    assert [action.cash for action in alone] == [0.6, 7.5, 1.55] and not any(action.checked for action in alone), "nobody knows the dividends around it"


def test_a_us_dividend_only_one_source_has_says_why_the_others_lack_it():
    bars, day = bars_of([100.0] * 40), lambda at: day_of(bars, at)        # noqa: E731
    table = {day(10): UsDividend(0.5, 0.0, None)}
    silent = events.us(bars, None, {}, table, None)
    assert "腾讯财经这次没有回答" in silent.notes[0].text and "没有这么早" not in silent.notes[0].text
    early = events.us(bars, None, {}, table, {day(20): Text(cash=0.5), day(30): Text(cash=0.5)})
    assert "其他来源没有这么早的记录" in early.notes[0].text
    late = events.us(bars, None, {}, {day(30): UsDividend(0.5, 0.0, None)}, {day(10): Text(cash=0.5)})
    assert any("其他来源还没有这一次" in note.text for note in late.notes)
    nothing = events.us(bars, None, {}, table, {})
    assert "其他来源没有这只股票的分红记录" in nothing.notes[0].text


# -- other amounts for one day ------------------------------------------------------------------------------

@pytest.mark.parametrize("figures, booked", [((0.578, 0.723), 0.723), ((1.027, 1.209), 1.209), ((0.40, 0.90), 0.40)])
def test_two_amounts_for_one_day_are_booked_and_called_unsure(figures, booked):
    """TSM and ASML (N9): one source has the dividend after the tax a foreign country keeps, and the holder got nothing at all."""
    bars = bars_of([100.0] * 10)
    found = events.us(bars, None, {}, {day_of(bars, 5): UsDividend(figures[0], 0.0, None)}, {day_of(bars, 5): Text(cash=figures[1])})
    assert [action.cash for action in found] == [booked] and not found[0].checked and set(found[0].sources) == {EASTMONEY, TENCENT}
    note = found.notes[0]
    assert note.kind == "unchecked" and str(figures[0]) in note.text and str(figures[1]) in note.text and "没有把握" in note.text


def test_the_middle_one_of_three_amounts_is_booked():
    from backtesting.data.sources import YahooChart
    bars = bars_of([100.0] * 10)
    day = day_of(bars, 5)
    found = events.us(bars, YahooChart(pd.DataFrame(), {day: 0.7}, {}), {}, {day: UsDividend(0.5, 0.0, None)}, {day: Text(cash=0.9)})
    assert found[0].cash == 0.7 and not found[0].checked
    found = events.hk(bars, {day: Text(cash=0.9)}, {day: (0.7, 0.0)}, {day: HkDividend(0.5, 0.0, (), None, "")}, None)
    assert found[0].cash == 0.7 and not found[0].checked


def test_the_price_decides_between_two_amounts_when_it_can():
    bars = bars_of(calm(100.0, 60, {30: 6.0}))
    day = day_of(bars, 30)
    found = events.us(bars, None, {}, {day: UsDividend(6.0, 0.0, None)}, {day: Text(cash=7.6)})
    assert found[0].cash == 6.0


def test_the_same_dividend_a_few_days_later_at_the_other_source_is_no_second_one():
    """VZ on 2017-10-06: both sources have it, and Eastmoney lists it once more three days later."""
    bars = bars_of([50.0] * 40)
    first, again = day_of(bars, 10), day_of(bars, 11)
    table = {first: UsDividend(0.59, 0.0, None), again: UsDividend(0.59, 0.0, None)}
    found = events.us(bars, None, {}, table, {first: Text(cash=0.59)})
    assert [action.ex_date for action in found] == [first] and [note.kind for note in found.notes] == ["blind"]


# -- jumps -------------------------------------------------------------------------------------------------

def moves(ratio, times=1.0, gap=None, blind=False, found=None):
    """The check of a US stock whose price is ``ratio`` times the close before on day 30, with ``times`` the usual money."""
    closes = [100.0] * 30 + [100.0 * ratio] * 30
    bars = bars_of(closes, amount=[1e6] * 30 + [1e6 * times] + [1e6] * 29)
    if gap:
        bars.iloc[45:, :4] *= gap
    return checks.moves(resolve("US:UVXY"), InstrumentFacts(), bars, bars["close"].shift(1), [], found, blind)


@pytest.mark.parametrize("ratio", [1.437, 1.575, 1.583, 0.59])
def test_a_real_jump_is_used_and_said(ratio):
    """UVXY rose by 43.7, 57.5 and 58.3 % in a day (N16). None of it is a split, and there is no second source of US prices."""
    found = moves(ratio)
    assert found.status == "warn" and "按真实的涨跌计算" in found.text and found.dates == ("2024-02-13",)


@pytest.mark.parametrize("ratio", [2.0, 5.1, 9.8, 0.5, 0.41, 0.33, 0.1])
def test_a_jump_near_a_simple_ratio_can_be_a_split_and_is_refused(ratio):
    found = moves(ratio)
    assert found.status == "bad" and "可能漏了一次拆合股" in found.text


def test_far_more_money_than_usual_is_news_and_not_a_split():
    assert moves(0.5, times=12.0).status == "warn" and moves(0.5, times=3.0).status == "bad"


def test_a_jump_the_second_source_denies_is_refused_and_one_it_has_is_real_unless_it_looks_like_a_split():
    """1.5 is no ratio near a whole number, 2.0 is one. Both sources state prices as traded, so they have the jump of a split as well."""
    def compared(differences):
        return checks.Comparison(TENCENT, "level", "2024-01-02", "2024-03-25", 60, 60, differences, len(differences), [], [])
    assert moves(1.5, found=compared([("2024-02-13", 150.0, 100.0)])).status == "bad" and moves(1.5).status == "warn"
    beside = compared([("2024-02-13", 150.0, 149.0)])
    for real in (moves(1.5, found=compared([])), moves(1.5, found=beside), moves(0.5, times=12.0, found=compared([]))):
        assert real.status == "warn" and "两处来源" not in real.text, "two sources of traded prices both have the jump of a split"
    split = moves(2.0, found=compared([]))
    assert split.status == "bad" and "可能漏了一次拆合股" in split.text


def test_a_jump_and_a_gap_that_may_be_a_spin_off_are_both_said():
    found = moves(1.5, gap=0.85, blind=True)
    assert found.status == "warn" and "按真实的涨跌计算" in found.text and "表里没有的公司分拆" in found.text and len(found.dates) == 2


def test_the_first_day_two_sources_share_confirms_no_jump():
    """The close before it is of one source only, so a price that differs there denies nothing it could know."""
    days = pd.bdate_range("2024-01-02", periods=40, name="date")
    close = pd.Series([10.0] * 20 + [16.0] * 20, index=days)
    frame = pd.DataFrame({name: close for name in ("open", "high", "low", "close")}).assign(volume=1e6, amount=close * 1e6)
    for since in (20, 19):
        other = frame.iloc[since:].copy()
        other.attrs.update(source="tencent", compare="level")
        found = checks.compare(frame, other.assign(close=other["close"] * 0.62), 0.005)._replace(differences=[("2024-01-30", 16.0, 9.9)])
        said = checks.moves(resolve("US:TEST"), InstrumentFacts(), frame, close.shift(1), [], found)
        assert said.status == "bad" and "也不一样" in said.text, since


# -- money market funds ---------------------------------------------------------------------------------------

DAYS = [str(day.date()) for day in pd.bdate_range("2024-01-02", "2024-06-28")]


@pytest.fixture
def market(monkeypatch):
    return FakeMarket(monkeypatch)


def fund_events(market, ticker, price, name, income=None):
    market.tencent[ticker] = rows_of(DAYS, close=price, volume=100_000)
    market.names[ticker] = name
    if income is not None:
        market.incomes[ticker[2:]] = income
    loader = DataLoader(now=clock("2024-07-01 20:00"))
    code = ("SHA:" if ticker.startswith("sh") else "SHE:") + ticker[2:]
    return loader.get_actions(code, DAYS[0], DAYS[-1])


@pytest.mark.parametrize("ticker, name, price", [
    ("sh511990", "华宝添益", [100.0, 100.01]), ("sh511850", "财富宝E", [100.0, 100.002]), ("sz159003", "招商快线ETF", [100.0, 99.99]),
    ("sz159001", "易方达货币", [100.0, 100.4]), ("sz159099", "某某货币ETF", [100.0, 100.01])])
def test_a_money_fund_is_known_by_code_or_name_and_not_by_how_quiet_its_price_is(market, ticker, name, price):
    """N7: a price range of 0.2 % let 511990, 511850 and 159001 through as an ordinary fund that earned 0.0 %."""
    found = fund_events(market, ticker, [price[at % 2] for at in range(len(DAYS))], name)
    assert list(found) == [] and found.notes[0].kind == "blind" and found.notes[0].text.startswith("这是货币基金") and "不是它真实的收益" in found.notes[0].text
    assert checks.events(found, found.notes, (SINA,)).status == "warn"


def test_what_a_money_fund_published_is_said_with_its_days(market):
    days = [str(day.date()) for day in pd.date_range("2023-12-20", "2024-06-30")]
    found = fund_events(market, "sh511990", 100.0, "华宝添益", {day: 0.5 for day in days})
    count = (pd.Timestamp(DAYS[-1]) - pd.Timestamp(DAYS[0])).days
    said = events.money_fund_text(found.notes, DAYS[0], DAYS[-1])
    assert f"2024-01-02 到 2024-06-28 合计约 {count * 0.5 / 100:.2f}%" in said and "合计" not in found.notes[0].text
    kept = [events.Note.from_dict(note.to_dict()) for note in found.notes]
    month = events.for_days(kept, "2024-03-01", "2024-03-29")
    assert "2024-03-01 到 2024-03-29 合计约 0.14%" in month[0].text and month[0].kind == "blind", "the days of the run, not those of the store"
    assert [note.text for note in month[1:]] == [note.text for note in found.notes[1:]]
    assert events.money_fund_text(kept, "2023-01-03", "2024-03-29") == kept[0].text, "a part of the period is not its income"
    short = fund_events(market, "sh511850", 100.0, "财富宝E", {day: 0.5 for day in days if day > "2024-03-01"})
    assert "合计" not in events.money_fund_text(short.notes, DAYS[0], DAYS[-1])
    assert events.money_fund_text(fund_events(market, "sh511010", 100.0, "国债ETF").notes, DAYS[0], DAYS[-1]) is None


def test_a_bond_fund_at_par_and_a_fund_that_pays_are_ordinary(market):
    assert not any("货币基金" in note.text for note in fund_events(market, "sh511010", 100.0, "国债ETF").notes)
    grown = [100 + 0.01 * at for at in range(len(DAYS))]
    assert not any("货币基金" in note.text for note in fund_events(market, "sh511880", grown, "银华日利").notes), "its income is in the price"


def test_the_published_income_is_read_and_a_page_without_it_is_no_answer(monkeypatch):
    stamp = int(pd.Timestamp("2024-01-02", tz="Asia/Shanghai").timestamp() * 1000)
    page = f'var fS_code = "511990";var Data_millionCopiesIncome = [[{stamp},0.5021],[{stamp + 86_400_000},0.4987]];/*x*/var Data_other = [];'
    monkeypatch.setattr(sources, "read", lambda *args, **kw: (200, page.encode()))
    income = sources.em_fund_income("511990")
    assert income.tolist() == [0.5021, 0.4987] and str(income.index[0].date()) == "2024-01-02"
    monkeypatch.setattr(sources, "read", lambda *args, **kw: (200, b"var x = 1;"))
    with pytest.raises(Exception):
        sources.em_fund_income("511990")


# -- the table of capital changes ---------------------------------------------------------------------------------

def test_the_capital_table_has_the_reason_and_the_growth(monkeypatch):
    rows = [{"END_DATE": "2021-12-31 00:00:00", "LISTING_DATE": None, "CHANGE_REASON": "定期报告", "CHANGE_REASON_EXPLAIN": "定期报告", "TOTAL_SHARES": 1000, "TOTAL_A_SHARES": 800},
            {"END_DATE": "2022-02-14 00:00:00", "LISTING_DATE": "2022-02-15 00:00:00", "CHANGE_REASON": "转增股上市", "CHANGE_REASON_EXPLAIN": "转增股上市", "TOTAL_SHARES": 3000, "TOTAL_A_SHARES": 2800}]
    monkeypatch.setattr(sources, "read", lambda *args, **kw: (200, json.dumps({"result": {"pages": 1, "data": rows[::-1]}, "success": True, "code": 0}).encode()))
    first, second = sources.em_capital("600734")
    assert (first.day, first.growth, second.day, second.listed, second.reason) == ("2021-12-31", None, "2022-02-14", "2022-02-15", "转增股上市")
    assert second.growth == pytest.approx(2.5), "of the A shares"
