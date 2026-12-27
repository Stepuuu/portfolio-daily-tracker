"""backtesting.data.actions: one list of events from what several sources say, by hand-made cases (offline)."""
from fractions import Fraction

import pandas as pd
import pytest

from backtesting.contracts import CorporateAction, growth_factors
from backtesting.data import actions as events
from backtesting.data.actions import EASTMONEY, SINA, TENCENT, YAHOO, Actions, Note, Text
from backtesting.data.sources import FundPage, HkDividend, Rights, UsDividend, YahooChart
from core.market.tencent_bars import Row


def raw(closes, start="2024-01-02", opens=None, days=None):
    index = pd.DatetimeIndex(days, name="date") if days else pd.bdate_range(start, periods=len(closes), name="date")
    opens = opens or closes
    frame = pd.DataFrame({"open": opens, "close": closes, "volume": 1000.0}, index=index, dtype=float)
    return frame.assign(high=frame[["open", "close"]].max(axis=1), low=frame[["open", "close"]].min(axis=1), amount=frame["close"] * 1000)


def event_row(day, **event):
    return Row(day, 10.0, 10.0, 10.0, 10.0, 1.0, None, None, {"cqr": day, **event})


def one(found):
    assert len(found) == 1, found
    return found[0]


# -- Tencent's words ----------------------------------------------------------------------------------

@pytest.mark.parametrize("text, cash, shares, unread", [
    ("10派308.76元", 30.876, 0, ""), ("10送3股", 0, 0.3, ""), ("10转5股10派1.2元", 0.12, 0.5, ""), ("10送1股10转2股", 0, 0.3, ""),
    ("10派219.10元，增加特别派息10派100元", 31.91, 0, ""), ("10派1元，回购注销", 0.1, 0, "回购注销")])
def test_a_mainland_text_is_read_whole(text, cash, shares, unread):
    found = events.a_texts([event_row("2024-06-19", FHcontent=text, djr="2024-06-18")])["2024-06-19"]
    assert (found.cash, found.shares, found.unread, found.record) == (pytest.approx(cash), pytest.approx(shares), unread, "2024-06-18")


def test_a_date_without_a_text_is_a_rights_issue_and_no_date_is_nothing():
    found = events.a_texts([event_row("2022-01-27"), Row("2022-01-28", 1, 1, 1, 1, 1, None, None, {}), event_row("", FHcontent="10派1元")])
    assert list(found) == ["2022-01-27"] and found["2022-01-27"].empty


@pytest.mark.parametrize("event, cash, shares, rights", [
    ({"FHcontent": "末期息0.23港元"}, 0.23, 0, (0, 0)), ({"FHcontent": "中期股息港币0.26元，特别息0.1港元"}, 0.36, 0, (0, 0)),
    ({"FHcontent": "每10股送1股"}, 0, 0.1, (0, 0)), ({"hgcgContent": "每1股拆分为5股"}, 0, 4, (0, 0)), ({"hgcgContent": "每10股合并为1股"}, 0, -0.9, (0, 0)),
    ({"ggContent": "供股 11股供7股,每股4.68元"}, 0, 0, (7 / 11, 4.68))])
def test_a_hong_kong_text_is_read(event, cash, shares, rights):
    found = events.hk_texts([event_row("2024-05-09", paixiri="2024-06-21", **event)])["2024-05-09"]
    assert (found.cash, found.shares) == (pytest.approx(cash), pytest.approx(shares)) and found.rights == pytest.approx(rights)
    assert found.pay == "2024-06-21"


def test_dollars_and_an_amount_without_a_currency_are_not_taken_for_hong_kong_dollars():
    found = events.hk_texts([event_row("2024-05-09", FHcontent="末期息美元0.1元"), event_row("2024-08-15", FHcontent="中期息每股0.5元"),
                             event_row("2024-09-02", HGcontent="回购1000股"), event_row("2024-10-02", FHcontent="实物分派:每持有21股获发1股某公司")])
    assert (found["2024-05-09"].cash, found["2024-05-09"].dollars) == (0, 0.1) and (found["2024-08-15"].cash, found["2024-08-15"].bare) == (0, 0.5)
    assert "2024-09-02" not in found and found["2024-10-02"].in_kind and found["2024-10-02"].cash == 0


# -- mainland stocks ----------------------------------------------------------------------------------

BARS = raw([20.0, 20.0, 18.0, 18.0])                # 2024-01-04 opens 2.00 lower
DAY = "2024-01-04"


def test_a_dividend_two_sources_agree_on():
    action = one(events.a_stock(BARS, {DAY: Text(cash=2.0)}, {DAY: 0.9}))
    assert (action.cash, action.reference_factor, action.checked, action.kinds) == (2.0, 0.9, True, ("cash",)) and action.sources == (TENCENT, SINA)


def test_a_company_with_its_own_shares_pays_a_little_more_than_the_price_falls():
    action = one(events.a_stock(BARS, {DAY: Text(cash=2.0)}, {DAY: (20 - 1.8) / 20}))
    assert action.checked and action.cash == 2.0 and action.price_factor(20.0) == 0.9, "what the holder was paid"
    assert action.limit_factor(20.0) == pytest.approx(0.91) and action.reference_price(20.0, 0.01) == 18.2, "the exchange's own reference price"


def test_a_misprint_of_one_source_is_settled_by_the_third():
    found = events.a_stock(BARS, {DAY: Text(cash=0.2)}, {DAY: 0.9}, table={DAY: (2.0, 0.0)})
    assert one(found).cash == 2.0 and one(found).checked and one(found).sources == (EASTMONEY, SINA) and found.notes == []


def test_a_table_without_the_special_dividend_raises_no_doubt():
    found = events.a_stock(BARS, {DAY: Text(cash=2.0)}, {DAY: 0.9}, table={DAY: (0.5, 0.0)})
    assert one(found).cash == 2.0 and one(found).checked


def test_two_sources_that_do_not_agree_are_said_and_the_exchanges_price_is_used_for_the_limits():
    found = events.a_stock(BARS, {DAY: Text(cash=1.0)}, {DAY: 0.9})
    assert one(found).checked is False and [note.kind for note in found.notes] == ["unchecked"] and "持有人收到的按公布的金额算" in found.notes[0].text
    assert (one(found).price_factor(20.0), one(found).limit_factor(20.0)) == (0.95, 0.9)


def test_a_factor_the_bars_contradict_is_not_used():
    found = events.a_stock(BARS, {DAY: Text(cash=2.0)}, {DAY: 0.45})
    assert one(found).reference_factor is None and one(found).cash == 2.0 and not one(found).checked and "用前者" in found.notes[0].text


def test_sina_without_the_event_and_a_silent_sina_are_told_apart():
    missing = events.a_stock(BARS, {DAY: Text(cash=2.0)}, {}).notes[0].text
    silent = events.a_stock(BARS, {DAY: Text(cash=2.0)}, None).notes[0].text
    assert "没有这一次" in missing and "没有回答" in silent


def test_two_sources_of_the_amount_are_enough_when_sina_is_silent():
    found = events.a_stock(BARS, {DAY: Text(cash=2.0)}, None, table={DAY: (2.0, 0.0)})
    assert one(found).checked and one(found).sources == (TENCENT, EASTMONEY) and found.notes[0].kind == "info"
    for table, factors in (({DAY: (0.5, 0.0)}, None), ({DAY: (2.0, 0.0)}, {})):
        found = events.a_stock(BARS, {DAY: Text(cash=2.0)}, factors, table=table)
        assert not one(found).checked and found.notes[0].kind == "unchecked", "another amount, or Sina says that there was nothing"


def test_a_dividend_higher_than_the_price_is_never_booked():
    found = events.a_stock(BARS, {DAY: Text(cash=200.0)}, {DAY: 0.9})
    assert not any(action.cash > 20 for action in found) and found.notes[0].kind == "no_amount"


def test_a_rights_issue_takes_its_price_from_the_table_and_without_it_the_data_cannot_be_used():
    reference = (20 + 0.2 * 10) / 1.2 / 20
    found = events.a_stock(BARS, {DAY: Text(empty=True)}, {DAY: reference}, {DAY: Rights(0.2, 10.0, None)})
    assert (one(found).rights_ratio, one(found).rights_price, one(found).checked, one(found).kinds) == (0.2, 10.0, True, ("rights",))
    without = events.a_stock(BARS, {DAY: Text(empty=True)}, {DAY: reference}, {})
    assert "no_amount" in [note.kind for note in without.notes]


def test_an_event_only_sina_has_keeps_its_price_and_pays_nothing():
    found = events.a_stock(BARS, {}, {DAY: 0.9})
    assert (one(found).cash, one(found).share_ratio, one(found).kinds, one(found).checked) == (0, 0, ("unpaid",), False)
    assert one(found).reference_price(20.0, 0.01) == 18.0 and one(found).price_factor(20.0) == 1 and found.notes[0].kind == "unpaid"


def test_an_event_in_a_halt_is_one_event_although_two_sources_date_it_differently():
    bars = raw([20.0, 20.0, 13.4, 13.4], days=["2024-01-02", "2024-01-03", "2024-03-01", "2024-03-04"])
    found = events.a_stock(bars, {"2024-02-05": Text(shares=0.5)}, {"2024-03-01": 2 / 3})
    action = one(found)
    assert action.ex_date == "2024-02-05" and action.share_ratio == 0.5 and action.checked
    assert growth_factors(bars, found)[0].iloc[-1] == pytest.approx(1.5)


def test_two_events_after_one_close_are_applied_one_after_the_other():
    bars = raw([20.0, 9.0], days=["2024-01-02", "2024-03-01"])
    found = events.a_stock(bars, {"2024-01-10": Text(cash=2.0), "2024-02-10": Text(shares=1.0)}, {"2024-01-10": 0.9, "2024-02-10": 0.5})
    assert [action.checked for action in found] == [True, True] and growth_factors(bars, found)[0].iloc[-1] == pytest.approx(1 / 0.45)


def test_when_the_bars_are_another_sources_the_table_says_what_was_paid():
    found = events.a_stock(BARS, None, {DAY: 0.9}, {}, {DAY: (2.0, 0.0)})
    assert one(found).cash == 2.0 and one(found).sources == (EASTMONEY, SINA) and one(found).checked


# -- mainland funds -----------------------------------------------------------------------------------

def test_a_fund_split_is_an_event_of_the_next_session():
    bars = raw([6.0, 6.0, 5.0, 5.0])                          # converted on the evening of 01-03, 1.2 units from 01-04
    found = events.fund(bars, {"2024-01-03": (0.0, 0.2)}, FundPage({}, {"2024-01-03": 0.2}))
    assert one(found).ex_date == "2024-01-04" and one(found).share_ratio == 0.2 and one(found).checked and one(found).reference_factor is None


def test_a_dividend_and_a_split_of_a_fund_on_one_day():
    bars = raw([6.0, 6.0, 4.9, 4.9])
    found = events.fund(bars, {"2024-01-04": (0.12, 0.2)}, FundPage({"2024-01-04": (0.12, None, "2024-01-12")}, {"2024-01-03": 0.2}))
    assert (one(found).cash, one(found).share_ratio, one(found).pay_date, one(found).checked) == (0.12, 0.2, "2024-01-12", True)


@pytest.mark.parametrize("sina, page, checked", [
    ({"2024-01-04": (0.5, 0.0)}, None, False), (None, FundPage({"2024-01-04": (0.5, None, None)}, {}), False),
    ({"2024-01-04": (0.5, 0.0)}, FundPage({}, {}), False)])
def test_a_fund_event_of_one_source_is_checked_against_tencents_own_adjustment(sina, page, checked):
    bars = raw([6.0, 6.0, 5.5, 5.5])
    plain = events.fund(bars, sina, page)
    assert one(plain).checked is checked and [note.kind for note in plain.notes] == ["unchecked"]
    again = events.fund(bars, sina, page, {"2024-01-04": (0.5, 0.0)})
    assert one(again).checked and TENCENT in one(again).sources and again.notes == []


def rounded(frame, slope, level):
    out = frame.copy()
    for name in ("open", "high", "low", "close"):
        out[name] = (frame[name] * slope + level).round(3)
    return out


def test_events_are_read_out_of_tencents_adjusted_prices():
    """Between two events its 前复权 is a line of the traded price: another level after a dividend, another slope after a split."""
    days = pd.bdate_range("2024-01-02", periods=30)
    path = [1.0 + 0.01 * ((n * 7) % 11) for n in range(30)]
    closes = [price if n < 10 else price - 0.05 if n < 20 else (price - 0.05) / 1.25 for n, price in enumerate(path)]
    bars = raw([round(price, 3) for price in closes], days=[str(day.date()) for day in days])
    qfq = pd.concat([rounded(bars.iloc[:10], 0.8, -0.04), rounded(bars.iloc[10:20], 0.8, 0.0), bars.iloc[20:]])
    found = events.events_in_qfq(bars, qfq)
    assert set(found) == {str(days[10].date()), str(days[20].date())}
    assert found[str(days[10].date())] == (pytest.approx(0.05, abs=1.5e-3), pytest.approx(0, abs=2e-3))
    assert found[str(days[20].date())] == (pytest.approx(0, abs=2e-3), pytest.approx(0.25, abs=3e-3))
    listed = events.from_qfq(bars, qfq)
    assert [action.share_ratio for action in listed] == [0.0, 0.25] and not any(action.checked for action in listed) and listed.notes


# -- Hong Kong ----------------------------------------------------------------------------------------

def hk_chart(bars, factor=1.0, dividends=None, splits=None):
    return YahooChart(bars[["open", "high", "low", "close"]].mul(factor, axis=0).assign(volume=1000.0), dividends or {}, splits or {})


def test_a_dividend_stated_in_dollars_has_its_hong_kong_dollars_from_the_others():
    bars = raw([60.0, 60.0, 59.2, 59.2])
    found = events.hk(bars, {DAY: Text(dollars=0.1, text="末期息美元0.1元")}, {DAY: (0.7812, 0.0)}, {DAY: HkDividend(0.78, 0.0, (), "2024-02-01", "")}, None)
    assert one(found).cash == 0.78 and one(found).checked and one(found).pay_date == "2024-02-01"


def test_a_dividend_nobody_states_in_hong_kong_dollars_is_converted_and_said():
    found = events.hk(BARS, {DAY: Text(dollars=0.1, text="末期息美元0.1元")}, {}, {}, None)
    assert one(found).cash == pytest.approx(0.778) and not one(found).checked and "0.1 美元" in found.notes[0].text and "汇率" in found.notes[0].text
    strange = events.hk(BARS, {}, {}, {DAY: HkDividend(0.0, 0.0, ("每股派马元1元",), None, "每股派马元1元")}, None)
    assert strange == [] and strange.notes[0].kind == "no_amount" and "每股派马元1元" in strange.notes[0].text


def test_a_hong_kong_rights_issue_is_confirmed_by_yahoos_quiet_step():
    reference = (6.0 + 0.5 * 3.0) / 1.5 / 6.0
    bars = raw([6.0] * 6 + [5.0] * 6)
    day = str(bars.index[6].date())
    yahoo = hk_chart(bars, pd.Series([reference] * 6 + [1.0] * 6, index=bars.index))
    found = events.hk(bars, {day: Text(rights=(0.5, 3.0), text="供股")}, {day: (-1.5, 0.5)}, {}, yahoo)
    assert (one(found).rights_ratio, one(found).rights_price, one(found).cash, one(found).checked) == (0.5, 3.0, 0.0, True)


def test_a_hong_kong_split_has_its_exact_ratio():
    bars = raw([30.0] * 6 + [10.0] * 6)
    day = str(bars.index[6].date())
    found = events.hk(bars, {day: Text(shares=2.0)}, {day: (0.0, 1.99998)}, {}, hk_chart(bars, pd.Series([1 / 3] * 6 + [1.0] * 6, index=bars.index), splits={day: (3, 1)}))
    assert one(found).share_ratio == 2.0 and one(found).checked and one(found).kinds == ("split",)


def test_a_company_offer_to_subscribe_elsewhere_is_named_and_not_counted():
    found = events.hk(BARS, {DAY: Text(in_kind=True, text="优先发售：每持有1256股可认购1股")}, None, {}, None)
    assert found == [] and found.notes[0].kind == "info"


def test_one_dividend_dated_twice_is_counted_once():
    bars = raw([20.0, 20.0, 19.0, 19.0, 19.0])
    found = events.hk(bars, {}, {"2024-01-04": (1.0, 0.0)}, {"2024-01-05": HkDividend(1.0, 0.0, (), None, "")}, None)
    assert len(found) == 1 and found[0].checked and [note.kind for note in found.notes if note.kind != "unchecked"] == ["info"]


# -- United States ------------------------------------------------------------------------------------

def us_chart(dividends=None, splits=None):
    return YahooChart(pd.DataFrame(), dividends or {}, splits or {})


def test_dollars_of_the_day_are_found_in_yahoos_divided_ones():
    bars = raw([100.0, 100.0, 99.2, 99.2])
    found = events.us(bars, us_chart({DAY: 0.2}, {"2025-08-31": (4, 1)}), {}, {DAY: UsDividend(0.8, 0.0, "2024-01-20")}, {})
    assert one(found).cash == 0.8 and one(found).checked and set(one(found).sources) == {EASTMONEY, YAHOO} and one(found).pay_date == "2024-01-20"


@pytest.mark.parametrize("ratio, sina, spin_off", [((4, 1), {DAY: 3.0}, False), ((3, 2), {DAY: 0.5}, False), ((1253, 1000), {}, True),
                                                   ((104, 100), {"2020-01-01": 1.0}, True), ((1281, 1000), {}, True)])
def test_a_split_and_a_spin_off_are_told_apart(ratio, sina, spin_off):
    new, old = ratio
    bars = raw([100.0, 100.0, 100.0 * old / new, 100.0 * old / new])
    found = events.us(bars, us_chart(splits={DAY: ratio}), sina, {}, {DAY: Text(shares=new / old - 1)} if not spin_off else {})
    action = one(found)
    if spin_off:
        assert action.kinds == ("spin_off",) and action.cash == pytest.approx(100 * (1 - old / new)) and action.share_ratio == 0 and not action.checked
        assert found.notes[0].kind == "spin_off"
    else:
        assert action.kinds == ("split",) and action.share_ratio == pytest.approx(new / old - 1) and action.checked
    assert growth_factors(bars, found)[0].iloc[-1] == pytest.approx(new / old), "either way the holder lost nothing"


def test_a_reverse_split():
    bars = raw([10.0, 10.0, 80.0, 80.0])
    found = events.us(bars, us_chart(splits={DAY: (1, 8)}), {DAY: 1 / 8 - 1}, {}, {})
    assert one(found).share_ratio == -0.875 and one(found).checked and events.describe(one(found), "USD") == "合并：8 股变 1 股"


def test_a_dividend_only_one_source_has_is_left_out_when_the_others_would_have_it():
    table = {"2024-01-03": UsDividend(0.5, 0.0, None), "2024-01-05": UsDividend(0.5, 0.0, None)}
    texts = {"2024-01-03": Text(cash=0.5), "2024-01-05": Text(cash=0.5)}
    found = events.us(raw([100.0] * 5), us_chart({"2024-01-03": 0.5, "2024-01-04": 7.0, "2024-01-05": 0.5}), {}, table, texts)
    assert [action.ex_date for action in found] == ["2024-01-03", "2024-01-05"] and [note.kind for note in found.notes] == ["left_out"]


def test_a_dividend_dated_a_day_apart_counts_once_on_the_later_day():
    table = {"2024-01-03": UsDividend(0.5, 0.0, None)}
    found = events.us(raw([100.0] * 5), us_chart({"2024-01-04": 0.5}), {}, table, {})
    assert one(found).ex_date == "2024-01-04" and one(found).cash == 0.5


def test_a_special_dividend_is_part_of_what_was_paid():
    found = events.us(raw([500.0] * 4), us_chart({DAY: 15.0}), {}, {DAY: UsDividend(0.0, 15.0, None)}, {})
    assert one(found).cash == 15.0 and one(found).checked


def test_without_yahoo_a_special_payment_the_price_fell_by_is_a_spin_off_and_the_rest_is_blind():
    bars = raw([100.0, 100.0, 80.0, 80.0])
    found = events.us(bars, None, {}, {DAY: UsDividend(0.0, 20.0, None)}, {})
    assert one(found).cash == 20.0 and "spin_off" in one(found).kinds and [note.kind for note in found.notes] == ["spin_off", "blind"]


def test_yahoos_prices_are_put_back_as_they_were_traded():
    days = ["2020-08-28", "2020-08-31", "2020-09-01"]
    index = pd.DatetimeIndex(days, name="date")
    bars = pd.DataFrame({name: [124.807503, 129.039993, None] for name in ("open", "high", "low", "close")}, index=index).assign(volume=[187629600.0, 2.25e8, 1.0])
    out = events.unsplit(YahooChart(bars.astype(float), {}, {"2020-08-31": (4, 1)}))
    assert out["close"].tolist() == [499.23, 129.04] and out["volume"].tolist() == [46907400.0, 2.25e8], "a day without prices stays out"


# -- the list -----------------------------------------------------------------------------------------

def test_a_list_says_who_answered_and_a_part_of_it_too():
    found = Actions([CorporateAction("2024-01-02", cash=1.0), CorporateAction("2024-02-02", cash=1.0)], answered=(SINA,), silent=(YAHOO,),
                    notes=[Note("info", "a", "2024-01-02"), Note("blind", "b")], fetched_at="2024-03-01T00:00:00+08:00")
    part = found.within("2024-01-02", "2024-12-31")
    assert [action.ex_date for action in part] == ["2024-02-02"] and [note.text for note in part.notes] == ["b"], "nothing before the first bar is held"
    assert (part.answered, part.silent, part.fetched_at) == ((SINA,), (YAHOO,), "2024-03-01T00:00:00+08:00")


def test_a_note_comes_back_from_the_store_with_its_english():
    from core.texts import english
    note = events.a_stock(BARS, {DAY: Text(cash=2.0)}, None).notes[0]
    again = Note.from_dict(note.to_dict())
    assert again == note and "did not answer" in english(again.text)


@pytest.mark.parametrize("action, currency, text", [
    (CorporateAction(DAY, cash=28.0), "CNY", "每股分红 28 元"), (CorporateAction(DAY, share_ratio=0.4, kinds=("bonus",)), "CNY", "每 10 股多得 4 股"),
    (CorporateAction(DAY, cash=0.1, rights_ratio=0.15, rights_price=14.43), "CNY", "每股分红 0.1 元；配股：每 10 股可买 1.5 股，每股 14.43 元（新股晚几天才上市，这里从除权日起就能卖）"),
    (CorporateAction(DAY, share_ratio=9.0, kinds=("split",)), "USD", "拆分：1 股变 10 股"), (CorporateAction(DAY, cash=13.4, kinds=("in_kind",)), "HKD", "派发实物：每股约值 13.4 港元"),
    (CorporateAction(DAY, cash=35.41, kinds=("spin_off",)), "USD", "分拆：每股约值 35.41 美元")])
def test_an_event_in_words(action, currency, text):
    assert events.describe(action, currency) == text


def test_a_ratio_is_the_fraction_it_was_rounded_from():
    assert events.exact_ratio(0.333333, 1e-5) == float(Fraction(1, 3)) and events.exact_ratio(0.1454) == 0.1454


def test_a_halted_day_keeps_the_factor_of_the_day_before():
    bars = raw([20.0, 20.0, 20.0, 18.0])
    bars.iloc[2, bars.columns.get_loc("volume")] = 0.0
    out = events.adjusted(bars, [CorporateAction("2024-01-05", cash=2.0)], "qfq")
    assert out["close"].tolist() == pytest.approx([18.0, 18.0, 18.0, 18.0]) and len(out) == 4
