"""Ex-days of mainland stocks that the words of one source do not explain, with the answers the sources gave for real stocks (offline).

The figures are the sources' own. Who got the shares follows from the companies' notices: the rows of data/reorganisations.json name theirs;
000010 is AN201307160003589504 (30 for every 10)."""
import pandas as pd
import pytest

from backtesting import page_result
from backtesting.contracts import MarketData, growth_factors
from backtesting.data import actions as events
from backtesting.data import checks, notices
from backtesting.data.actions import COMPANY, EASTMONEY, SINA, TENCENT, Text
from backtesting.data.loader import ActionsUnavailable, DataLoader
from backtesting.data.sources import CapitalChange, Rights
from backtesting.simulation import Simulation
from tests.backtesting.real_runs import play, totals
from tests.fake_market import END, EX_DATE, START, SYMBOL, TICKER, World


def two_bars(day, before, first, close=None):
    """The last bar before an ex-date and the first two from it on."""
    index = pd.DatetimeIndex([pd.Timestamp(day) - pd.Timedelta(days=5), pd.Timestamp(day) - pd.Timedelta(days=4), day, pd.Timestamp(day) + pd.Timedelta(days=1)], name="date")
    closes = [before, before, close or first, close or first]
    frame = pd.DataFrame({"open": [before, before, first, close or first], "close": closes, "volume": 1000.0}, index=index, dtype=float)
    return frame.assign(high=frame[["open", "close"]].max(axis=1), low=frame[["open", "close"]].min(axis=1), amount=frame["close"] * 1000)


def new_shares(day, growth, detail="转增股上市", reason="转增股上市", listed=None):
    return [CapitalChange("2010-01-04", None, "首发A股上市", "A股上市", None), CapitalChange(day, listed or day, reason, detail, growth)]


def only(found):
    assert len(found) == 1, list(found)
    return found[0]


#: ex-date, close before, first open, Sina's factor, growth of the capital; the holder got nothing.
REORGANISED = {
    "600734": ("2022-02-15", 2.86, 1.29, 0.4300699, 2.5), "002713": ("2025-12-30", 11.0, 8.55, 0.74, 1.26775),
    "002647": ("2025-03-13", 5.96, 5.51, 0.8808725, 1.01861), "300010": ("2023-12-27", 2.68, 2.70, 0.9402985, 1.38),
    "300091": ("2026-02-12", 3.16, 3.12, 0.8829114, 0.90848), "300159": ("2025-12-24", 3.39, 3.30, 0.8495575, 1.2),
    "300370": ("2022-12-20", 2.66, 2.61, 0.9924812, 0.64816)}


@pytest.mark.parametrize("code", REORGANISED)
def test_the_new_shares_of_a_reorganisation_are_not_the_holders(code):
    """The table made of the companies' notices says who got them."""
    day, before, first, factor, growth = REORGANISED[code]
    bars = two_bars(day, before, first)
    found = events.a_stock(bars, {}, {day: factor}, {}, {}, new_shares(day, growth), told=notices.reorganisations(code))
    action = only(found)
    assert (action.cash, action.share_ratio, action.kinds, action.checked) == (0, 0, ("unpaid",), True) and action.sources == (COMPANY, SINA)
    assert found.unsettled == () and [note.kind for note in found.notes] == ["known"] and "公司公告" in found.notes[0].text
    market = MarketData.build(f"SHE:{code}", bars, found)
    assert market.factors.iloc[-1] == 1.0, "the fall is the holder's loss: nothing makes it good"
    assert market.reference.iloc[2] == round(before * factor + 1e-9, 2), "the limits of the day count from the exchange's price"


@pytest.mark.parametrize("code", REORGANISED)
def test_a_reorganisation_the_table_lacks_is_refused(code):
    """Some plans give small holders a part of the new shares (600515: 7.5 for 10; 600179: 3.6 for 10 with a price lowered by only 6 %): nobody can
    tell which it was."""
    day, before, first, factor, growth = REORGANISED[code]
    found = events.a_stock(two_bars(day, before, first), {}, {day: factor}, {}, {}, new_shares(day, growth))
    note, = found.notes
    assert only(found).share_ratio == 0 and not only(found).checked and found.unsettled == ()
    assert growth > 0.1 and note.kind == "no_amount" and "破产重整" in note.text and "小股东" in note.text
    check = checks.events(found, found.notes, (SINA,))
    assert check.status == "bad" and f"从 {day} 之后开始回测" in check.text and str(notices.count()) in check.text


def test_few_new_shares_nobody_explains_are_booked_as_nothing():
    """Whoever got them, the holder's return is at most this much higher."""
    day = "2024-06-05"
    found = events.a_stock(two_bars(day, 10.0, 9.6), {}, {day: 0.96}, {}, {}, new_shares(day, 0.05))
    assert [note.kind for note in found.notes] == ["unpaid"] and "没有核对" in found.notes[0].text and only(found).kinds == ("unpaid",)


@pytest.mark.parametrize("code, before, first, shares, reference, growth", [
    ("600515", 8.67, 6.16, 0.750318, 5.87, 1.924), ("600179", 5.42, 4.90, 0.3585165, 5.09, 1.935), ("000564", 5.77, 1.89, 2.1898786, 1.80, 2.19)])
def test_the_new_shares_an_ordinary_holder_got_are_booked(code, before, first, shares, reference, growth):
    """The price of 600515 fell from 8.67 to 6.16 and each share became 1.75: the holder won 24 %, he did not lose 29 %."""
    day = next(iter(notices.reorganisations(code)))
    bars = two_bars(day, before, first)
    found = events.a_stock(bars, {}, {day: reference / before}, {}, {}, new_shares(day, growth), told=notices.reorganisations(code))
    assert (only(found).share_ratio, only(found).cash, only(found).kinds, only(found).checked) == (shares, 0, ("bonus",), True)
    market = MarketData.build(f"SHA:{code}", bars, found)
    assert market.reference.iloc[2] == reference and market.factors.iloc[-1] == pytest.approx(1 + shares)
    assert checks.events(found, found.notes, (SINA,)).status == "ok" and "每 10 股分到" in found.notes[0].text
    silent = events.a_stock(bars, {}, None, {}, {}, told=notices.reorganisations(code))
    assert only(silent).share_ratio == shares and only(silent).limit_factor(before) == pytest.approx(reference / before), "the notice states the price too"


def test_a_notice_that_does_not_say_how_many_shares_is_no_answer():
    """600518: 1.1 billion shares went to all holders outside the largest fifty, and no notice says how many for one share."""
    day = "2021-12-15"
    found = events.a_stock(two_bars(day, 4.58, 4.3), {}, {day: 0.9389}, {}, {}, told=notices.reorganisations("600518"))
    assert [note.kind for note in found.notes] == ["no_amount"] and only(found).share_ratio == 0


def test_the_gift_of_a_reorganisation_without_an_ex_day_is_booked():
    """300116: 0.5 for 10, and the exchange kept the price. The first trade after it can be some days later."""
    bars = two_bars("2020-04-03", 1.2, 1.3)
    found = events.a_stock(bars, {}, {}, {}, {}, told=notices.reorganisations("300116"))
    assert (only(found).share_ratio, only(found).limit_factor(1.2)) == (0.05, 1.0)
    after = {"2020-04-03": Text(shares=0.85, special=0.85, text="增加特别转增10转8.5股")}
    assert only(events.a_stock(bars, after, {}, {}, {}, told=notices.reorganisations("300116"))).share_ratio == 0.05, "the words are of the same event"


def test_a_day_that_opened_outside_its_limits_after_new_shares_is_an_ex_day_nobody_lists():
    """Down or up (600179 and 600518 opened higher): the shares doubled and nobody says who got them."""
    day, rows = "2024-06-05", new_shares("2024-06-03", 1.0)
    for first, kind in ((6.0, "no_amount"), (13.0, "no_amount")):
        found = events.a_stock(two_bars(day, 10.0, first), {}, {}, {}, {}, rows, leapt=(day,))
        assert list(found) == [] and [(note.kind, note.day) for note in found.notes] == [(kind, day)] and "停牌" in found.notes[0].text
    assert events.a_stock(two_bars(day, 10.0, 6.0), {}, {}, {}, {}, new_shares("2020-06-03", 1.0), leapt=(day,)).notes == [], "no new shares then: news, or a wrong price"
    listed = events.a_stock(two_bars(day, 10.0, 6.0), {day: Text(shares=0.6)}, {day: 1 / 1.6}, {}, {}, rows, leapt=(day,))
    assert listed.notes == [] and only(listed).share_ratio == 0.6


def test_full_dilution_without_a_list_is_no_gift():
    """The factor is 1 / (1 + growth): so it is when every holder got the shares, and also when all went to creditors for nothing."""
    day, detail = "2015-06-05", "10转10"
    found = events.a_stock(two_bars(day, 10.0, 5.0), {}, {day: 0.5}, {}, {}, new_shares(day, 1.0, detail))
    assert only(found).share_ratio == 0 and [note.kind for note in found.notes] == ["no_amount"]
    before = events.a_stock(two_bars("2005-06-06", 10.0, 5.0), {}, {"2005-06-06": 0.5}, {}, {}, new_shares("2005-06-06", 1.0, detail))
    assert only(before).share_ratio == 1.0, "before the end of the share reform there were no such plans"


def test_an_ex_day_after_the_last_bar_waits_for_its_day():
    """600036 on 2026-01-16, asked for up to 2025-12-31: it belongs to a day that is not in the bars, and cannot refuse them."""
    bars = two_bars("2025-12-30", 42.0, 42.1)
    found = events.a_stock(bars, {}, {"2026-01-16": 0.976}, {}, {"2026-01-16": (1.013, 0.0)})
    assert list(found) == [] and found.notes == [] and found.unsettled == ()


def test_bonus_shares_the_exchange_did_not_confirm_went_to_creditors():
    """600423: Tencent has words (增加特别转增10转10股), and the reference price of 4.45 shows that no holder got them all."""
    day, bars = "2018-12-18", two_bars("2018-12-18", 4.83, 4.23)
    text = Text(shares=1.0, special=1.0, text="增加特别转增10转10股")
    told = events.a_stock(bars, {day: text}, {day: 0.9217016}, {}, {}, told=notices.reorganisations("600423"))
    assert (only(told).share_ratio, only(told).kinds, only(told).checked) == (0, ("unpaid",), True) and [note.kind for note in told.notes] == ["known"]
    assert MarketData.build("SHA:600423", bars, told).reference.iloc[2] == 4.45
    found = events.a_stock(bars, {day: text}, {day: 0.9217016}, {}, {})
    assert (only(found).share_ratio, only(found).checked) == (0, False) and "4.452" in found.notes[0].text and "2.415" in found.notes[0].text
    assert found.notes[0].kind == "no_amount" and "分不清" in found.notes[0].text, "the table lacks it, and a price lowered by 8 % proves nothing"
    far = events.a_stock(two_bars(day, 4.83, 3.9), {day: text}, {day: 0.82}, {}, {})
    assert far.notes[0].kind == "no_amount" and "分不清" in far.notes[0].text
    silent = events.a_stock(bars, {day: text}, None, {}, {})
    assert list(silent) == [] and silent.notes[0].kind == "no_amount" and "当天的价格" in silent.notes[0].text, "without Sina nobody knows how far it was lowered"
    beside = events.a_stock(two_bars(day, 10.0, 9.4), {day: Text(cash=0.5, shares=1.0, special=1.0, text="10派5元，增加特别转增10转10股")}, {day: 0.95}, {}, {})
    assert (only(beside).cash, only(beside).share_ratio) == (0.5, 0) and beside.notes[0].kind == "no_amount", "the dividend beside it was paid"


def test_bonus_shares_most_holders_got_are_theirs_and_the_limits_follow_the_exchange():
    """002326 on 2019-09-30: all but the main owner got 1.2062 for 10, so the exchange lowered the price by less (8.98, not 8.62)."""
    day, bars = "2019-09-30", two_bars("2019-09-30", 9.66, 9.10)
    text = events.a_texts([events_row(day, "增加特别转增10转1.2062股")])[day]
    assert (text.shares, text.special, text.unread) == (0.12062, 0.12062, "")
    found = events.a_stock(bars, {day: text}, {day: 0.8923641}, {}, {}, new_shares(day, 878996469 / 817463027 - 1))
    market = MarketData.build("SHE:002326", bars, found)
    assert only(found).share_ratio == 0.12062 and only(found).checked and found.notes == []
    assert market.reference.iloc[2] == 8.98 and market.factors.iloc[-1] == pytest.approx(1.12062)


def events_row(day, text):
    from core.market.tencent_bars import Row
    return Row(day, 10.0, 10.0, 10.0, 10.0, 1.0, None, None, {"cqr": day, "FHcontent": text})


@pytest.mark.parametrize("day, before, first, cash, shares, growth, official", [
    ("2020-04-21", 13.49, 7.45, 0.06297, 0.81254, 511424086 / 289534588 - 1, 7.60), ("2020-06-04", 33.48, 19.21, 0.8, 0.7, 137008376 / 81600000 - 1, 19.48),
    ("2019-07-11", 19.24, 13.2, 0.32852, 0.45, 504500508 / 348806268 - 1, 13.08)])
def test_the_limits_count_from_the_exchanges_price_when_the_company_holds_own_shares(day, before, first, cash, shares, growth, official):
    bars, factor = two_bars(day, before, first), (before - cash) / (1 + shares) / before
    without = events.a_stock(bars, {day: Text(cash=cash, shares=shares)}, {day: factor})
    found = events.a_stock(bars, {day: Text(cash=cash, shares=shares)}, {day: factor}, capital=new_shares(day, growth))
    market, before_it = (MarketData.build("SHE:300234", bars, items) for items in (found, without))
    assert market.reference.iloc[2] == official and before_it.reference.iloc[2] != official
    assert market.factors.iloc[-1] == before_it.factors.iloc[-1] == pytest.approx(1 / factor), "the holder's return is what he was paid"


def test_the_exchange_can_be_right_where_the_factor_and_the_amounts_differ():
    """603377 on 2021-06-16: Sina has the exchange's 9.74, the amounts give 9.67; with the capital both are right."""
    day, bars, text = "2021-06-16", two_bars("2021-06-16", 11.69, 9.74), {"2021-06-16": Text(cash=0.085, shares=0.2)}
    unsure = events.a_stock(bars, text, {day: 9.739406 / 11.69})
    assert not only(unsure).checked and only(unsure).price_factor(11.69) == pytest.approx((11.69 - 0.085) / 1.2 / 11.69)
    found = events.a_stock(bars, text, {day: 9.739406 / 11.69}, capital=new_shares(day, 0.2 * 0.9592))
    assert only(found).checked and found.notes == []


@pytest.mark.parametrize("exchange, official", [("SHE", 24.45), ("SHA", 24.37)])
def test_shenzhen_counts_the_rights_that_were_taken_and_shanghai_those_offered(exchange, official):
    """002466 on 2019-12-26, 3 for 10 at 8.75, 2.9345 of them taken; Shanghai as with 600030 on 2022-01-27."""
    day, bars = "2019-12-26", two_bars("2019-12-26", 29.06, 25.0)
    rows = new_shares("2020-01-03", 0.29345, "10配2.9345", "配售A股上市")
    found = events.a_stock(bars, {day: Text(empty=True)}, {day: (29.06 + 0.3 * 8.75) / 1.3 / 29.06}, {day: Rights(0.3, 8.75, None)}, {}, rows, exchange)
    assert MarketData.build("SHE:002466", bars, found).reference.iloc[2] == official and only(found).rights_ratio == 0.3


REFORMS = [("2013-07-19", 23.87, 8.0, 0.25, 3.0, "股权分置:每10股获得30股", 3.0), ("2006-03-08", 12.81, 9.68, 0.7874016, 0.0, "股权分置10送2.7", 0.27),
           ("2005-08-15", 6.25, 5.4, 0.7407407, 0.0, "股权分置10送3.5", 0.35), ("2008-12-26", 4.0, 3.26, 0.7904293, 0.0, "股权分置：10送2.6514,重大资产置换", 0.26514),
           ("2006-02-27", 7.68, 6.8, 0.8519759, 0.08589, "股改10送1.73742转增0.8589认沽6份", 0.173742)]


@pytest.mark.parametrize("day, before, first, factor, growth, detail, ratio", REFORMS)
def test_the_shares_of_a_share_reform_are_the_holders(day, before, first, factor, growth, detail, ratio):
    """000010, 000651, 600030, 600734 and 600036: only the table of capital changes says what the holders got."""
    row = [CapitalChange("2000-01-04", None, "A股上市", "", None), CapitalChange(day if ratio != 3 else "2013-07-18", day, "送股上市", detail, growth)]
    found = events.a_stock(two_bars(day, before, first), {}, {day: factor}, {}, {}, row)
    assert only(found).share_ratio == pytest.approx(ratio) and only(found).cash == 0 and only(found).checked
    assert [note.kind for note in found.notes] == ["info"] and detail in found.notes[0].text


def test_a_share_reform_that_gave_more_than_shares_is_booked_at_its_value():
    """600519 on 2006-05-25: shares, cash and warrants, a few days after the row of the table."""
    row = [CapitalChange("2005-01-04", None, "A股上市", "", None), CapitalChange("2006-05-19", None, "转增股上市", "股权分置:10转增10", 1.0)]
    found = events.a_stock(two_bars("2006-05-25", 44.96, 45.0), {}, {"2006-05-25": 0.86357}, {}, {}, row)
    assert only(found).cash == pytest.approx(44.96 * 0.13643) and only(found).kinds == ("in_kind",) and found.notes[0].kind == "unchecked"


def test_a_step_nobody_explains():
    """Up to a tenth: the holder got nothing, and that is said. Above it both readings are named and the data is not used."""
    small = events.a_stock(two_bars("2024-06-05", 10.0, 9.0), {}, {"2024-06-05": 0.9})
    assert small.unsettled == ("2024-06-05",) and only(small).kinds == ("unpaid",) and small.notes[0].kind == "unpaid"
    large = events.a_stock(two_bars("2024-06-05", 10.0, 5.0), {}, {"2024-06-05": 0.5}, {}, {}, new_shares("2024-06-05", 1.0))
    assert large.notes[0].kind == "no_amount" and "破产重整" in large.notes[0].text and "小股东" in large.notes[0].text and large.unsettled == ()
    alone = events.a_stock(two_bars("2024-06-05", 10.0, 8.0), {}, {"2024-06-05": 0.8})
    assert alone.notes[0].kind == "no_amount" and "送股" in alone.notes[0].text and alone.unsettled == ("2024-06-05",)
    assert checks.events(large, large.notes, (SINA,)).status == "bad" and checks.events(small, small.notes, (SINA,)).status == "warn"


# -- real distributions that one source lacks ----------------------------------------------------------

DAY, BARS = "2024-06-05", two_bars("2024-06-05", 20.0, 18.0)


def test_eastmoneys_table_stands_in_for_a_text_tencent_lacks():
    found = events.a_stock(BARS, {}, {DAY: 0.9}, {}, {DAY: (2.0, 0.0)})
    assert (only(found).cash, only(found).checked, only(found).sources) == (2.0, True, (EASTMONEY, SINA)) and found.notes == [] and found.unsettled == ()
    assert list(events.a_stock(BARS, {}, {}, {}, {DAY: (2.0, 0.0)})) == [], "a row nobody else has: the table also lists plans"


def test_a_special_dividend_the_table_lacks_is_read_from_the_price():
    found = events.a_stock(BARS, None, {DAY: 0.9}, {}, {DAY: (0.5, 0.0)})
    assert only(found).cash == pytest.approx(2.0) and not only(found).checked and "特别分红" in found.notes[0].text


def test_a_step_without_new_shares_is_a_dividend():
    quiet = [CapitalChange("2010-01-04", None, "首发A股上市", "A股上市", None), CapitalChange("2024-06-30", None, "定期报告", "定期报告", 0.0)]
    found = events.a_stock(BARS, {}, {DAY: 0.9}, {}, {}, quiet)
    assert only(found).cash == pytest.approx(2.0) and only(found).kinds == ("cash",) and found.notes[0].kind == "unchecked"
    late = events.a_stock(BARS, {}, {DAY: 0.9}, {}, {}, quiet[:1])
    assert only(late).kinds == ("unpaid",), "the row of last week's change may still be missing"


def test_new_shares_and_a_dividend_nobody_lists_follow_from_price_and_capital_only_before_the_plans_of_courts():
    factor = (20 - 1.0) / 1.5 / 20
    found = events.a_stock(two_bars("2003-06-05", 20.0, 12.3), {}, {"2003-06-05": factor}, {}, {}, new_shares("2003-06-05", 0.5))
    assert (only(found).cash, only(found).share_ratio) == (pytest.approx(1.0), 0.5) and found.notes[0].kind == "unchecked"
    late = events.a_stock(two_bars(DAY, 20.0, 12.3), {}, {DAY: factor}, {}, {}, new_shares(DAY, 0.5))
    assert (only(late).cash, only(late).share_ratio, late.notes[0].kind) == (0, 0, "no_amount")


# -- one event on two days ------------------------------------------------------------------------------

def test_one_event_two_sources_date_a_few_sessions_apart_is_booked_once_on_the_day_of_the_fall():
    days = ["2024-06-03", "2024-06-04", "2024-06-05", "2024-06-06", "2024-06-07"]
    bars = pd.DataFrame({"open": [20, 20, 20, 18, 18], "close": [20, 20, 20, 18, 18], "volume": 1000.0}, index=pd.DatetimeIndex(days, name="date"), dtype=float)
    bars = bars.assign(high=bars["close"], low=bars["close"])
    for text, factor in (("2024-06-05", "2024-06-06"), ("2024-06-06", "2024-06-05")):
        found = events.a_stock(bars, {text: Text(cash=2.0)}, {factor: 0.9})
        assert only(found).ex_date == "2024-06-06" and only(found).checked and growth_factors(bars, found)[0].iloc[-1] == pytest.approx(1 / 0.9)
        assert [note.kind for note in found.notes] == ["info"]


def test_rights_and_a_dividend_with_one_reference_price_are_one_event():
    """000001 in 1994: rights on Saturday the 9th, the dividend on Monday, one price of 8.63 for both."""
    bars = two_bars("1994-07-11", 13.8, 8.7)
    found = events.a_stock(bars, {"1994-07-09": Text(empty=True)}, {"1994-07-11": 0.625}, {"1994-07-09": Rights(0.1, 5.0, None)}, {"1994-07-11": (0.5, 0.5)})
    action = only(found)
    assert (action.ex_date, action.cash, action.share_ratio, action.rights_ratio, action.checked) == ("1994-07-11", 0.5, 0.5, 0.1, True)


def test_a_dividend_only_tencent_has_is_not_booked_when_the_price_did_not_fall():
    days = [str(day.date()) for day in pd.bdate_range("2024-01-02", periods=130)]
    around = {days[10]: 0.98, days[120]: 0.98}
    flat = pd.DataFrame({name: 20.0 for name in ("open", "high", "low", "close")} | {"volume": 1000.0}, index=pd.DatetimeIndex(days, name="date"))
    texts = {**{day: Text(cash=0.4) for day in around}, days[60]: Text(cash=2.0)}
    found = events.a_stock(flat, texts, around)
    assert [item.ex_date for item in found] == list(around) and [note.kind for note in found.notes] == ["left_out"]
    fell = flat.copy()
    fell.iloc[60:, :4] = 18.0
    assert days[60] in [item.ex_date for item in events.a_stock(fell, texts, around)], "the price fell by it"
    assert days[60] in [item.ex_date for item in events.a_stock(flat, texts, around, table={days[60]: (2.0, 0.0)})], "a second source has it"
    small = {**texts, days[60]: Text(cash=0.6)}
    assert days[60] in [item.ex_date for item in events.a_stock(flat, small, {days[10]: 0.98})], "Sina's file may not reach so far yet"
    assert days[60] not in [item.ex_date for item in events.a_stock(flat, texts, {days[10]: 0.98})], "a tenth of the price would have been seen"
    assert TENCENT in events.a_stock(flat, texts, around)[0].sources


# -- the whole way: sources, loader, engine, page --------------------------------------------------------

@pytest.fixture
def world(monkeypatch, tmp_path):
    return World(monkeypatch, tmp_path)


def reorganise(world, factor=0.92, growth=1.27):
    """600000 has an ex-day on 2024-04-10 that Tencent has no words for; the price falls by 5 % that day, less than the reference price does."""
    world.closes = {day: 10.0 if day < EX_DATE else 9.5 for day in world.closes}
    world.fill()
    world.market.tencent[SYMBOL] = [[*row[:6], {}, *row[7:]] for row in world.market.tencent[SYMBOL]]
    world.market.sina[SYMBOL] = {EX_DATE: 1 / factor}
    world.market.tables[("RPT_F10_EH_EQUITY", SYMBOL[2:])] = [
        {"END_DATE": "2024-04-09 00:00:00", "LISTING_DATE": f"{EX_DATE} 00:00:00", "CHANGE_REASON": "转增股上市", "CHANGE_REASON_EXPLAIN": "转增股上市",
         "TOTAL_SHARES": 1000 * (1 + growth), "TOTAL_A_SHARES": 1000 * (1 + growth)},
        {"END_DATE": "2020-01-02 00:00:00", "LISTING_DATE": None, "CHANGE_REASON": "首发A股上市", "CHANGE_REASON_EXPLAIN": "", "TOTAL_SHARES": 1000, "TOTAL_A_SHARES": 1000}]


def test_a_holder_of_a_reorganised_company_has_the_loss_and_the_limits_follow_the_exchange(world):
    """As long as so few new shares were made that he lost next to nothing if he did get some."""
    reorganise(world, growth=0.08)
    market = world.load()
    assert market.reference[EX_DATE] == 9.2 and set(market.factors) == {1.0}
    result = play(market, {START: lambda strategy: strategy.buy(quantity=1000)}, symbol=TICKER)
    row = next(item for item in result.record()["events"] if item["ex_date"] == EX_DATE)
    assert (row["dividend"], row["shares_before"], row["shares_after"]) == (0, 1000, 1000)
    assert totals(result)[-1] == pytest.approx(100_000 - 1000 * 0.5), "10.00 to 9.50, and nothing was paid"
    shown, = page_result.run_events(Simulation(result.record(), market, "CNY"), page_result.event_steps(market, result.record()["dates"]))
    assert (shown["kind"], shown["received"], shown["shares_added"], shown["price_factor"], shown["reference_factor"]) == ("unpaid", 0, 0, 1, 0.92)
    assert shown["text"] == "价格参考下调，没有查到持有人收到了什么，按没有收到计算（多见于破产重整）"
    check = next(item for item in market.checks if item.id == "events")
    assert check.status == "warn" and "破产重整" in check.text and "没有核对" in check.text


def test_a_run_over_a_reorganisation_nobody_can_explain_is_refused_with_the_day_to_begin_after(world):
    reorganise(world, factor=0.74)
    check = next(item for item in world.load().checks if item.id == "events")
    assert check.status == "bad" and f"从 {EX_DATE} 之后开始回测" in check.text and "分不清" in check.text
    assert check.detail["remarks"][0]["kind"] == "missing" and check.detail["remarks"][0]["date"] == EX_DATE


@pytest.mark.parametrize("change, times", [(None, 0), (reorganise, 1)])
def test_the_capital_table_is_asked_for_only_when_it_can_tell_something(world, change, times):
    """Not for a dividend that both sources have."""
    if change:
        change(world)
    DataLoader(now=lambda: world.moment).get_actions(TICKER, START, END)
    assert world.market.asked.count(("eastmoney", "RPT_F10_EH_EQUITY")) == times


def test_a_silent_capital_table_is_no_answer(world):
    """What the holder got is not guessed because a source is down: try again later."""
    reorganise(world)
    world.market.silent.add(("eastmoney", "RPT_F10_EH_EQUITY"))
    with pytest.raises(ActionsUnavailable, match="没有回答"):
        world.load()
