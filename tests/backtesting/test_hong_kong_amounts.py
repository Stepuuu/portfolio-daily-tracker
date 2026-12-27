"""Hong Kong dividends in other currencies, distributions of shares of other companies, and tables with a field nobody can read (offline).

The texts are Eastmoney's and Tencent's own, the amounts of Sina's file beside them those of the same day."""
import json

import pandas as pd
import pytest

from backtesting.data import actions as events
from backtesting.data import checks, rates, sources, spin_offs
from backtesting.data.actions import COMPANY, EASTMONEY, SINA, TENCENT
from backtesting.data.sources import HkDividend
from core.market.tencent_bars import Row
from tests.backtesting.test_events_elsewhere import bars_of, calm, day_of


def table_of(monkeypatch, *rows):
    """em_hk's reading of (text, ex-date, pay date)."""
    data = [{"PLAN_EXPLAIN": text, "EX_DIVIDEND_DATE": day, "DIVIDEND_DATE": pay} for text, day, pay in rows]
    monkeypatch.setattr(sources, "read", lambda *args, **kw: (200, json.dumps({"result": {"pages": 1, "data": data}, "success": True, "code": 0}).encode()))
    return sources.em_hk("00005")


def words(day, text):
    return events.hk_texts([Row(day, 1.0, 1.0, 1.0, 1.0, 1.0, None, None, {"cqr": day, "FHcontent": text})])


TEXTS = [
    ("每股派港币0.94元", 0.94, ()), ("每股派人民币0.105元(相当于港币0.1223元)", 0.1223, ()), ("每股派人民币0.16元(相当于港币0.192114元(计算值))", 0.192114, ()),
    ("每股派美元0.08元(可选择以股代息)", 0.0, (("USD", 0.08),)), ("每股派英镑0.145元", 0.0, (("GBP", 0.145),)), ("每股派0.13美元(相当于港币1.0076元)(可选择以股代息)", 1.0076, ()),
    ("每股派美元0.1元,每股派港元0.783194元", 0.783194, ()), ("每股派美元0.19元(可选择以股代息)相当于港币1.483018(计算值))", 1.483018, ()),
    ("每股派人民币0.27元(按人民币0.847386元兑1.00港元)(相当于0.318627(计算值))", 0.318627, ()), ("每股派人民币0.25元(相等於每股0.3149港元)", 0.3149, ()),
    ("每股派人民币0.62元(相当于港币0.707157港元)", 0.707157, ()), ("每股派人民币0.15元(相当于港币股0.1834元)", 0.1834, ()),
    ("每股派人民币0.16元(相当于计算值港币0.182794元)", 0.182794, ()), ("每股派港币1.582元(相当于人民币1.322元)", 1.582, ()),
    ("每股派美元0.1元(相当于港币0.7754元)(可选择以股代息、汇率美元1.00元:港币7.75485元及英镑1.00元:美元1.519725元)", 0.7754, ())]


@pytest.mark.parametrize("text, hkd, foreign", TEXTS)
def test_every_way_eastmoney_writes_an_amount_is_read(monkeypatch, text, hkd, foreign):
    row = table_of(monkeypatch, (text, "2016/08/25", "2016/09/29"))["2016-08-25"]
    assert (row.cash, row.foreign, row.unread, row.pay) == (hkd, foreign, (), "2016-09-29")


def test_shares_of_two_kinds_and_two_pay_days_in_one_field(monkeypatch):
    """01211 on 2025-06-10: 8 and 12 for 10, and "现金：…, 送股：…" as the pay day, which made the whole table unreadable (f1-4)."""
    table = table_of(monkeypatch, ("每股派人民币3.974元(相当于港币4.33596元),每10股派送8股,每10股转12股", "2025/06/10", "现金：2025/07/29\n送股：2025/07/29"),
                     ("每10股转1股", "2013/06/10", None), ("未派发或宣派股息", None, None), ("每股派港币0.5元", "soon", "2015/08/13"), ("每股派港币0.6元", "2016/09/06", "unknown"))
    assert (table["2025-06-10"].cash, table["2025-06-10"].shares, table["2025-06-10"].pay) == (4.33596, 2.0, "2025-07-29")
    assert table["2013-06-10"].shares == 0.1 and table["2016-09-06"].cash == 0.6 and table["2016-09-06"].pay is None and len(table) == 3


def test_one_row_that_cannot_be_read_costs_no_mainland_table(monkeypatch):
    data = [{"EX_DIVIDEND_DATE": "2024-06-05 00:00:00", "PRETAX_BONUS_RMB": 10, "BONUS_IT_RATIO": None}, {"EX_DIVIDEND_DATE": "待定", "PRETAX_BONUS_RMB": 5},
            {"EX_DIVIDEND_DATE": "2023-06-05 00:00:00", "PRETAX_BONUS_RMB": "-", "PLACING_RATIO": 3, "ISSUE_PRICE": 5.0, "EQUITY_RECORD_DATE": "现金：2023-06-02"}]
    monkeypatch.setattr(sources, "read", lambda *args, **kw: (200, json.dumps({"result": {"pages": 1, "data": data}, "success": True, "code": 0}).encode()))
    assert sources.em_a_dividends("600000") == {"2024-06-05": (1.0, 0.0)}
    assert sources.em_rights("600000")["2023-06-05"].record == "2023-06-02"


def test_a_dividend_in_dollars_is_confirmed_by_sinas_hong_kong_dollars(monkeypatch):
    """00005 (f1-2): eleven dividends from 2005 to 2010 were left out as unknown to Eastmoney, which has every one of them in dollars."""
    bars = bars_of([140.0] * 60)                 # no fall that could be seen
    days = [day_of(bars, at) for at in (5, 25, 45)]
    table = {day: HkDividend(0.0, 0.0, (), None, "每股派美元0.18元", (("USD", 0.18),)) for day in days}
    found = events.hk(bars, words(days[1], "2008年第三次股息每股0.18美元,可以股代息"), {day: (1.404677, 0.0) for day in days}, table)
    assert [(action.cash, action.checked, action.sources[:2]) for action in found] == [(1.404677, True, (EASTMONEY, SINA))] * 3 and found.notes == []
    assert found[1].sources == (EASTMONEY, SINA, TENCENT)


@pytest.mark.parametrize("currency, day, amount, hkd, same", [
    ("GBP", "2016-08-25", 0.1293, 1.306763, True), ("GBP", "2017-08-24", 0.145, 1.473827, True), ("GBP", "2016-08-25", 0.1293, 1.6, False), ("CNY", "2005-05-26", 0.08, 0.0754, True),
    ("USD", "2009-08-19", 0.08, 0.620006, True), ("USD", "2009-08-19", 0.08, 0.66, False), ("XXX", "2009-08-19", 0.08, 0.62, False)])
def test_what_an_amount_can_be_in_hong_kong_dollars(currency, day, amount, hkd, same):
    paid = events._hk_cash(day, {SINA: hkd}, {EASTMONEY: ((currency, amount),)})
    assert paid.cash == hkd and paid.backers == ((EASTMONEY, SINA) if same else (SINA,))


def test_a_source_that_lists_a_day_knows_it_also_when_its_amount_cannot_be_read():
    bars = bars_of([140.0] * 60)
    days = [day_of(bars, at) for at in (5, 25, 45)]
    table = {day: HkDividend(1.4, 0.0, (), None, "") for day in days}
    table[days[1]] = HkDividend(0.0, 0.0, ("每股派息待定",), None, "每股派息待定")
    found = events.hk(bars, {}, {day: (1.4, 0.0) for day in days}, table)
    assert [action.checked for action in found] == [True, False, True] and [note.kind for note in found.notes] == ["unchecked"]


def test_of_one_amount_in_two_currencies_the_larger_is_right_and_else_sinas_counts():
    day = "2007-08-15"
    dollars = events._hk_cash(day, {SINA: 1.330094, EASTMONEY: 0.17}, {})
    assert (dollars.cash, dollars.backers) == (1.330094, (EASTMONEY, SINA))
    turned = events._hk_cash(day, {SINA: 0.17, EASTMONEY: 1.33}, {})
    assert (turned.cash, len(turned.backers)) == (1.33, 2), "whoever wrote the dollars"
    pounds = events._hk_cash("2016-08-25", {SINA: 0.1293}, {EASTMONEY: (("GBP", 0.1293),)})
    assert 1.25 < pounds.cash < 1.40 and pounds.foreign == (("GBP", 0.1293),), "Sina has the pounds as they are"
    apart = events._hk_cash(day, {SINA: 1.476, EASTMONEY: 1.601}, {})
    assert (apart.cash, apart.backers) == (1.476, (SINA,)), "02888: Sina's file is in Hong Kong dollars throughout"
    bars = bars_of([140.0] * 20)
    found = events.hk(bars, {}, {day_of(bars, 5): (1.476, 0.0)}, {day_of(bars, 5): HkDividend(1.601, 0.0, (), None, "")})
    assert found[0].cash == 1.476 and not found[0].checked and "1.601" in found.notes[0].text


def test_the_rates_are_of_the_month():
    assert rates.hkd("USD", "2020-01-01") == 7.8 and rates.hkd("HKD", "2020-01-01") == 1 and rates.hkd("XXX", "2020-01-01") is None
    assert rates.hkd("GBP", "2007-11-15") > 15 > 9.5 > rates.hkd("GBP", "2022-09-15") and rates.hkd("GBP", "2031-01-01") == rates.hkd("GBP", "2026-11-30")
    assert 0.93 < rates.hkd("CNY", "1999-05-05") < 0.96, "a fixed rate then"


# -- shares of other companies ------------------------------------------------------------------------------------

def test_the_two_demergers_of_prudential_are_booked_from_its_notices():
    """02378 (f1-3): one M&G share for each on 2019-10-17, 13.8 % of the value, and one of Jackson for forty on 2021-09-01."""
    given = spin_offs.of("02378", "HK")
    assert list(given) == ["2019-10-17", "2021-09-01"] and spin_offs.of("02378") == {} and spin_offs.of("PUK", "HK") == {}
    for (day, row), before, first in zip(given.items(), (146.9, 160.3), (137.3, 160.6)):
        index = pd.DatetimeIndex([pd.Timestamp(day) - pd.offsets.BDay(1), pd.Timestamp(day)], name="date")
        bars = pd.DataFrame({name: [before, first] for name in ("open", "high", "low", "close")}, index=index).assign(volume=1e6)
        text = words(day, "实物分派:每持有1股股份分派1股M&G PLC 股份")
        found = events.hk(bars, text, {day: (0.0, 0.0)}, {}, given=given)
        action, = found
        assert (action.cash, action.kinds, action.sources, action.checked) == (row.value, ("spin_off",), (COMPANY,), True)
        assert [note.kind for note in found.notes] == ["spin_off"] and "港元" in found.notes[0].text and "取自公司公告" in found.notes[0].text
        made = first / (before * action.price_factor(before)) - 1
        assert 0 < made < 0.09, "the price of the day lost 6.5 % and gained 0.2 %: with what was handed out the holder won"
        lacking = events.hk(bars, text, {day: (0.0, 0.0)}, {})
        assert list(lacking) == [] and lacking.notes[0].kind == "left_out"


def test_a_distribution_without_a_value_is_named_before_the_remarks_and_in_eastmoneys_words_too():
    bars = bars_of(calm(100.0, 60, {5: 1.0, 20: 1.2}))
    one, two, three = (day_of(bars, at) for at in (5, 20, 40))
    table = {one: HkDividend(1.0, 0.0, (), None, ""), three: HkDividend(0.0, 0.0, ("每40股普通股股份分派1股某公司股份",), None, "每40股普通股股份分派1股某公司股份")}
    found = events.hk(bars, {}, {one: (1.0, 0.0), two: (1.2, 0.0)}, table)
    assert [note.kind for note in found.notes] == ["unchecked", "left_out"]
    check = checks.events(found, found.notes, (SINA,))
    assert check.detail["remarks"][0] == {"date": three, "text": found.notes[1].text, "kind": "missing"} and check.text.index("没有计入") < check.text.index(two)
