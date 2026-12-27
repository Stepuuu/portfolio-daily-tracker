"""An event that one source has and two others deny, and a page or table that belongs to another instrument (offline).

On 2026-12-27 Eastmoney's pages of 512890 and 510300 had dividends nobody paid, for some minutes and under the right title. The days and amounts
here are those of the two pages; the prices are invented, and fall on the wrong days by as much as the page says: that is what chance does."""
import json

import pandas as pd
import pytest

from backtesting.contracts import CorporateAction, growth_factors
from backtesting.data import actions as events
from backtesting.data import checks, sources
from backtesting.data.actions import EASTMONEY, SINA, TENCENT, Note, Text
from backtesting.data.loader import EVENTS_MEMORY, DataLoader
from backtesting.data.repository import BarRepository
from backtesting.data.sessions import expected_sessions
from backtesting.data.sources import FundPage, HkDividend, UsDividend
from backtesting.data.store import DataStore
from tests.backtesting.test_events_elsewhere import bars_of, calm, day_of
from tests.fake_market import ANSWERS, FakeMarket, fund_page, rows_of

RIGHT = {"2024-01-18": 0.069, "2025-06-18": 0.088, "2026-01-19": 0.123}
WRONG = {"2025-04-17": 0.053, "2026-04-16": 0.019, "2026-07-15": 0.031, "2026-10-22": 0.029}
DAYS = [str(day.date()) for day in expected_sessions("CN", "2023-12-01", "2026-12-25")]


class Fund:
    """SHA:510300 at Tencent, Sina and Eastmoney: a calm price that falls on the days of both lists."""

    def __init__(self, monkeypatch, tmp_path, code="510300", days=DAYS, right=RIGHT, falls=None, level=4.0):
        self.market, self.code, self.right = FakeMarket(monkeypatch), code, right
        self.moment = pd.Timestamp("2026-12-26 20:00", tz="Asia/Shanghai").to_pydatetime()
        self.store = DataStore(str(tmp_path / "bars.db"))
        falls, raw = falls if falls is not None else {**right, **WRONG}, []
        for at, day in enumerate(days):
            level -= falls.get(day, 0.0)
            raw.append(round(level * (1 + 0.002 * (at % 3)), 3))
        later = [sum(cash for ex, cash in right.items() if ex > day) for day in days]
        self.market.tencent[f"sh{code}"] = rows_of(days, close=raw, volume=1e6, amount=[price * 1e4 for price in raw])
        self.market.tencent[(f"sh{code}", "qfq")] = rows_of(days, close=[round(price - cash, 3) for price, cash in zip(raw, later)], volume=1e6)
        self.market.sina[f"sh{code}"] = {day: {"u": round(sum(cash for ex, cash in right.items() if ex <= day), 6)} for day in right}
        self.page(right)

    def page(self, dividends):
        self.market.pages[self.code] = fund_page(self.code, [(day, day, cash, day) for day, cash in dividends.items()])

    def load(self, start="2023-12-25", end="2026-12-25"):
        EVENTS_MEMORY.clear()
        now = lambda: self.moment        # noqa: E731
        return BarRepository(store=self.store, loader=DataLoader(now=now), now=now).load_market(f"SHA:{self.code}", start, end)


def booked(market):
    return {action.ex_date: action.cash for action in market.actions}


@pytest.mark.parametrize("page", [WRONG, {**RIGHT, **WRONG}, {"2024-01-18": 0.069, **WRONG}, {"2024-01-18": 0.069}, {}], ids=["another table", "more", "mixed", "too few", "empty"])
def test_a_page_the_two_others_contradict_is_no_answer(monkeypatch, tmp_path, page):
    """510300: 29.55 % in three years instead of 25.56 %, and 更新 left it so."""
    fund = Fund(monkeypatch, tmp_path)
    fund.page(page)
    market = fund.load()
    assert booked(market) == RIGHT and all(action.checked and action.sources == (SINA, TENCENT) for action in market.actions)
    stored = fund.store.load_actions("SHA:510300")
    assert stored["silent"] == (EASTMONEY,) or list(stored["silent"]) == [EASTMONEY]
    said = next(check for check in market.checks if check.id == "events")
    assert any("东方财富的分红页" in text and "没有用它" in text for text in said.detail["notes"]) and "没有给出能用的回答" in said.text
    fund.page(RIGHT)
    fund.moment += pd.Timedelta(hours=2)
    again = fund.load()
    assert booked(again) == RIGHT and all(EASTMONEY in action.sources for action in again.actions), "asked again after an hour"
    assert fund.store.load_actions("SHA:510300")["notes"] == [] and not fund.store.load_actions("SHA:510300")["silent"]


def test_the_wrong_page_of_512890(monkeypatch, tmp_path):
    """0.185 and 0.1 of a unit at 1.1: ten years came to +226.7 % instead of +149.2 %. Sina has no event of it at all."""
    days = [str(day.date()) for day in pd.bdate_range("2019-06-03", "2020-06-30")]
    page = {"2019-10-08": 0.185, "2019-12-10": 0.1}
    for falls in ({}, page):                     # also when the price fell by as much
        fund = Fund(monkeypatch, tmp_path, "512890", days, {}, falls, 1.1)
        fund.page(page)
        market = fund.load(days[1], days[-1])
        assert booked(market) == {} and next(check for check in market.checks if check.id == "events").status == "ok"


def test_the_right_page_alone_is_believed_when_sina_and_tencent_are_not_so_far_yet(monkeypatch, tmp_path):
    """On its ex-day a dividend can be on Eastmoney's page before Sina and Tencent have it: it is paid, and said not to be checked."""
    new = {**RIGHT, "2026-12-25": 0.08}
    fund = Fund(monkeypatch, tmp_path, falls=new)
    fund.page(new)
    market = fund.load()
    assert booked(market) == new and [action.checked for action in market.actions] == [True, True, True, False]
    assert market.actions[-1].sources == (EASTMONEY,) and next(check for check in market.checks if check.id == "events").status == "warn"
    stored = fund.store.load_actions("SHA:510300")
    assert not stored["silent"] and events.in_doubt(stored["actions"], stored["notes"], stored["silent"])


def test_a_dividend_nobody_else_lists_after_ten_days_was_none():
    bars = bars_of(calm(4.0, 60, {50: 0.08}))
    day, page = day_of(bars, 50), FundPage({day_of(bars, 50): (0.08, None, None)}, {})
    young = events.fund(bars, {}, page, {}, today=day_of(bars, 52))
    assert [action.cash for action in young] == [0.08] and young.silent == ()
    old = events.fund(bars, {}, page, {}, today="2026-12-26")
    assert list(old) == [] and old.silent == (EASTMONEY,)
    assert [action.cash for action in events.fund(bars, {}, page, {day: (0.08, 0.0)}, today="2026-12-26")] == [0.08], "Tencent's adjusted prices have it"


def test_a_page_that_is_early_by_a_day_waits_for_the_price():
    """511880: the page dates its yearly dividend a session before it is paid. On that evening nobody else has it, and the price did not move."""
    level = lambda paid=0.0: bars_of([100 + 0.003 * at for at in range(39)] + [100.12 - paid])        # noqa: E731
    bars = level()
    page = FundPage({day_of(bars, 39): (1.05, None, None)}, {})
    found = events.fund(bars, {}, page, {})
    assert list(found) == [] and [note.kind for note in found.notes] == ["left_out"]
    assert [action.cash for action in events.fund(level(1.05), {}, page, {})] == [1.05]


def test_an_event_only_sina_has_is_denied_by_the_two_others_too():
    bars = bars_of(calm(4.0, 90, {30: 0.05, 60: 0.06}))
    day = lambda at: day_of(bars, at)            # noqa: E731
    page, derived = FundPage({day(30): (0.05, None, None)}, {}), {day(30): (0.05, 0.0)}
    found = events.fund(bars, {day(30): (0.05, 0.0), day(60): (0.06, 0.0)}, page, derived, today="2026-12-26")
    assert [action.cash for action in found] == [0.05] and [note.kind for note in found.notes] == ["left_out"] and found.silent == ()
    assert "东方财富、腾讯财经都没有这一次" in found.notes[0].text
    split = events.fund(bars, {day(30): (0.05, 0.0), day(60): (0.0, 1.0)}, page, derived, today="2026-12-26")
    assert [action.share_ratio for action in split] == [0.0] and "拆分：1 股变 2 股" in split.notes[0].text
    small = events.fund(bars, {day(30): (0.05, 0.0), day(60): (0.0015, 0.0)}, page, derived, today="2026-12-26")
    assert "腾讯财经" not in small.notes[0].text, "rounded prices cannot show so little"


def test_a_page_against_tencent_alone_gives_way_to_the_prices():
    """Sina is silent: the events are read out of Tencent's adjusted prices."""
    bars = bars_of(calm(4.0, 90, {30: 0.05, 60: 0.06}))
    derived = {day_of(bars, 30): (0.05, 0.0)}
    wrong = events.fund(bars, None, FundPage({day_of(bars, 60): (0.06, None, None)}, {}), derived, today="2026-12-26")
    assert [(action.ex_date, action.cash, action.sources) for action in wrong] == [(day_of(bars, 30), 0.05, (TENCENT,))] and wrong.silent == (EASTMONEY,)
    right = events.fund(bars, None, FundPage({day_of(bars, 30): (0.05, None, None)}, {}), derived, today="2026-12-26")
    assert [(action.cash, action.checked, action.sources) for action in right] == [(0.05, True, (EASTMONEY, TENCENT))]


# -- the table of another stock ----------------------------------------------------------------------------

@pytest.mark.parametrize("name, other, apart", [("SHA_600519", "SHA_600030", 0.0), ("SHA_600030", "SHA_600519", 0.0), ("HKG_00700", "HKG_00293", 0.0),
                                                ("HKG_00293", "HKG_00700", 0.0), ("US_AAPL", "US_T", 6.0), ("US_T", "US_AAPL", 0.2), ("US_GE", "US_T", 0.2)])
def test_the_table_of_another_stock_changes_no_return(monkeypatch, name, other, apart):
    """What Eastmoney did to two funds, done to the table of a stock. US:T came to -21 % in ten years instead of +34 %: the wrong table had dividends
    around every right one, and so denied it; Sina's file knows the days. The rest of AAPL is one dividend older than what the others have here."""
    def grown(tables):
        market = FakeMarket(monkeypatch)
        monkeypatch.setattr(sources, "YAHOO_ASKED", False)
        EVENTS_MEMORY.clear()
        saved = market.replay(name)
        for key in [key for key in market.tables if "DIV" in key[0] or "BONUS" in key[0]]:
            market.tables[key] = tables or market.tables[key]
        loader = DataLoader(now=lambda: pd.Timestamp("2026-12-26 12:00", tz="Asia/Shanghai").to_pydatetime())
        raw = loader.get_daily(saved["ticker"], "2016-12-01", saved["end"], "")
        found = loader.get_actions(saved["ticker"], "2016-12-01", saved["end"])
        return 100 * float((raw["close"] * growth_factors(raw, found)[0]).pipe(lambda line: line.iloc[-1] / line.iloc[0])), found
    theirs = next(rows for key, rows in json.loads((ANSWERS / f"{other}.json").read_text(encoding="utf-8"))["tables"].items() if "DIV" in key or "BONUS" in key)
    assert abs(grown(theirs)[0] - grown(None)[0]) <= apart
    if not name.startswith("SHA"):               # mainland: such a table is a third opinion only, and nothing hangs on it
        found = grown(theirs)[1]
        assert events.in_doubt(found, found.notes, found.silent)


def test_a_mainland_dividend_only_one_source_has_and_two_deny():
    bars = bars_of(calm(20.0, 100, {30: 1.0, 60: 1.0, 80: 1.0}))
    day = lambda at: day_of(bars, at)            # noqa: E731
    texts = {day(at): Text(cash=1.0) for at in (30, 60, 80)}
    factors, table = {day(30): 0.95, day(80): 0.945}, {day(30): (1.0, 0.0), day(80): (1.0, 0.0)}
    found = events.a_stock(bars, texts, factors, {}, table)
    assert [action.ex_date for action in found] == [day(30), day(80)] and [note.kind for note in found.notes] == ["left_out"], "although the price fell by it"
    assert len(events.a_stock(bars, texts, factors, {}, None)) == 3, "with one of them silent the price decides"
    assert len(events.a_stock(bars, texts, {}, {}, table)) == 3, "a file of Sina without any event says nothing (688036, 688111)"


def test_what_follows_from_sinas_factor_alone_needs_the_price_when_the_others_know_the_dividends_around_it():
    from backtesting.data.sources import CapitalChange
    bars = bars_of(calm(20.0, 100, {30: 1.0, 80: 1.0}))
    day = lambda at: day_of(bars, at)            # noqa: E731
    texts, quiet = {day(at): Text(cash=1.0) for at in (30, 80)}, [CapitalChange("2010-01-04", None, "首发A股上市", "A股上市", None), CapitalChange("2025-01-01", None, "定期报告", "", 0.0)]
    found = events.a_stock(bars, texts, {day(30): 0.95, day(60): 0.95, day(80): 0.947}, {}, {}, quiet)
    assert [action.ex_date for action in found] == [day(30), day(80)] and "只有新浪财经有一笔分红" in found.notes[0].text


def test_a_large_payment_two_deny_and_the_price_shows_is_refused():
    bars = bars_of(calm(70.0, 200, {50: 0.6, 100: 7.5, 150: 1.55}))
    day = lambda at: day_of(bars, at)            # noqa: E731
    table, texts = ({day(at): HkDividend(cash, 0.0, (), None, "") for at, cash in ((50, 0.6), (150, 1.55))}, {day(at): Text(cash=cash) for at, cash in ((50, 0.6), (150, 1.55))})
    found = events.hk(bars, texts, {day(50): (0.6, 0.0), day(100): (7.5, 0.0), day(150): (1.55, 0.0)}, table)
    assert [action.cash for action in found] == [0.6, 1.55] and [note.kind for note in found.notes] == ["no_amount"]
    assert "却跌了差不多这么多" in found.notes[0].text and checks.events(found, found.notes).status == "bad"


def test_a_us_dividend_whose_day_sina_has_is_paid_though_the_third_lacks_it():
    bars = bars_of([100.0] * 60)
    day = lambda at: day_of(bars, at)            # noqa: E731
    table, texts = {day(at): UsDividend(0.5, 0.0, None) for at in (10, 50)}, {day(at): Text(cash=0.5) for at in (10, 30, 50)}
    paid = events.us(bars, None, dict.fromkeys(texts, 0.0), table, texts)
    assert [(action.ex_date, action.checked) for action in paid] == [(day(10), True), (day(30), False), (day(50), True)]
    assert paid[1].sources == (TENCENT, SINA) and "新浪财经也有这一天" in paid.notes[0].text
    assert [action.ex_date for action in events.us(bars, None, dict.fromkeys(table, 0.0), table, texts)] == [day(10), day(50)]


def test_what_can_be_settled_by_asking_again():
    sure, unsure = CorporateAction("2024-06-05", 0.5, checked=True), CorporateAction("2024-06-05", 0.5)
    assert not events.in_doubt([], []) and not events.in_doubt([sure], [Note("known", "x"), Note("info", "x"), Note("table", "x"), Note("blind", "x")])
    assert events.in_doubt([unsure], []) and events.in_doubt([sure], [], (EASTMONEY,))
    for kind in ("left_out", "no_amount", "unchecked"):
        assert events.in_doubt([sure], [Note(kind, "x")]) and events.in_doubt([sure], [Note(kind, "x").to_dict()])


# -- one or two sources silent -------------------------------------------------------------------------------

def events_check(market):
    return next(check for check in market.checks if check.id == "events")


@pytest.mark.parametrize("page", [{}, {"2024-01-18": 0.069}], ids=["empty", "too few"])
def test_a_page_that_lacks_dividends_while_sina_is_silent(monkeypatch, tmp_path, page):
    """510880 without a row, and Sina silent: "没有分红", with a tick, and 29.3 % in ten years instead of 75.1 %. Tencent's adjusted prices were not asked for."""
    fund = Fund(monkeypatch, tmp_path)
    fund.page(page)
    fund.market.silent.add("sina")
    market = fund.load()
    assert booked(market) == pytest.approx(RIGHT, abs=0.0011) and events_check(market).status == "warn"
    fund.market.silent.clear()
    fund.page(RIGHT)
    fund.moment += pd.Timedelta(hours=2)
    again = fund.load()
    assert booked(again) == RIGHT and events_check(again).status == "ok"


def test_one_source_that_lists_nothing_is_no_proof(monkeypatch, tmp_path):
    """Nor are Tencent's bars, when its adjusted prices are not there: they say nothing about a fund's dividends."""
    fund = Fund(monkeypatch, tmp_path, right={}, falls={})
    fund.market.silent.add("sina")
    said = events_check(fund.load())
    assert said.status == "ok" and "腾讯财经、东方财富" in said.text and "新浪财经这次没有给出能用的回答" in said.text, "two sources know of none"
    del fund.market.tencent[("sh510300", "qfq")]
    fund.store = DataStore(str(tmp_path / "other.db"))
    said = events_check(fund.load())
    assert said.status == "warn" and "只有东方财富回答了" in said.text and "新浪财经" in said.text and "腾讯财经" in said.text


def test_sinas_list_that_lacks_a_dividend_while_eastmoney_is_silent(monkeypatch, tmp_path):
    fund = Fund(monkeypatch, tmp_path)
    fund.market.silent.add("eastmoney")
    assert booked(fund.load()) == RIGHT and all(action.checked for action in fund.load().actions)
    fund.market.sina["sh510300"] = {day: {"u": cash} for day, cash in list(RIGHT.items())[:1]}
    fund.store = DataStore(str(tmp_path / "other.db"))
    market = fund.load()
    assert booked(market) == pytest.approx(RIGHT, abs=0.0011) and events_check(market).status == "warn"


@pytest.mark.parametrize("page", [WRONG, {"2024-01-18": 0.069, **WRONG}], ids=["another table", "mixed"])
def test_a_page_and_a_list_that_contradict_each_other_are_not_added_up(monkeypatch, tmp_path, page):
    """510300 with the wrong page while Tencent's adjusted prices were silent: 14 events and 30.5 % instead of 26.4 %."""
    fund = Fund(monkeypatch, tmp_path)
    fund.page(page)
    qfq = fund.market.tencent.pop(("sh510300", "qfq"))
    market = fund.load()
    assert booked(market) == RIGHT and events_check(market).status == "warn" and list(fund.store.load_actions("SHA:510300")["silent"]) == [EASTMONEY, TENCENT]
    assert any("先按新浪财经的算" in text for text in events_check(market).detail["notes"])
    fund.market.tencent[("sh510300", "qfq")] = qfq
    fund.moment += pd.Timedelta(hours=2)
    assert booked(fund.load()) == RIGHT and events_check(fund.load()).status == "ok"


def test_a_list_and_a_page_of_which_only_one_lacks_something_both_count():
    """A new dividend can be on one of them first, and one of them can lack an old one: nothing contradicts nothing."""
    bars = bars_of(calm(4.0, 90, {30: 0.05, 60: 0.06}))
    day = lambda at: day_of(bars, at)            # noqa: E731
    listed, page = {day(30): (0.05, 0.0), day(60): (0.06, 0.0)}, FundPage({day(30): (0.05, None, None)}, {})
    assert [action.checked for action in events.fund(bars, listed, page, today="2026-12-26")] == [True, False]
    late = FundPage({day(30): (0.05, None, None), day(60): (0.06, None, None)}, {})
    assert [action.checked for action in events.fund(bars, {day(30): (0.05, 0.0)}, late, today="2026-12-26")] == [True, False]


def test_a_split_sina_dates_on_the_day_of_conversion_counts_from_the_session_after_it():
    """510500: 2022-08-26 in Sina's list, a Friday; the first session with the new units is Monday. With Eastmoney silent, 15.0 % instead of 0.4 %."""
    closes = [7.22] * 40 + [round(7.22 / 1.14539, 3)] * 40
    bars = bars_of(closes)
    friday, monday = day_of(bars, 39), day_of(bars, 40)
    found = events.fund(bars, {friday: (0.0, 0.14539)}, None, {monday: (0.0, 0.1454)}, today="2026-12-26")
    assert [(action.ex_date, action.share_ratio, action.checked) for action in found] == [(monday, pytest.approx(0.14539), True)]
    assert [action.ex_date for action in events.fund(bars, {monday: (0.0, 0.14539)}, None, {monday: (0.0, 0.1454)}, today="2026-12-26")] == [monday]
    assert [action.ex_date for action in events.fund(bars, {friday: (0.0, 0.14539)}, None, None, today="2026-12-26")] == [monday], "the price says so"
    for derived in ({}, None):                   # the period ends on that Friday: 15.0 % instead of 0.4 %
        found = events.fund(bars[:40], {friday: (0.0, 0.14539)}, None, derived, today="2026-12-26")
        assert not list(found) and [note.kind for note in found.notes] == ["info"], "it does not count yet"
    assert [action.ex_date for action in events.fund(bars[:41], {monday: (0.0, 0.14539)}, None, {}, today="2026-12-26")] == [monday]
    both = events.fund(bars, {friday: (0.02, 0.14539)}, None, None, today="2026-12-26")
    assert [(action.ex_date, action.cash, action.share_ratio) for action in both] == [(friday, 0.02, 0.0), (monday, 0.0, pytest.approx(0.14539))]


def test_bonus_and_capitalisation_shares_of_one_day_are_added_up():
    """01211 on 2025-06-10: 8 and 12 new shares for 10. Sina silent: -38.6 % instead of -11.0 %."""
    text = "末期息39.74元人民币；红股：每10股送8股；转增：每10股转增12股"
    row = {"cqr": "2024-04-08", "FHcontent": text}
    from core.market.tencent_bars import Row
    assert events.hk_texts([Row("2024-04-08", 1.0, 1.0, 1.0, 1.0, 1.0, None, None, row)])["2024-04-08"].shares == 2.0
    bars = bars_of([390.0] * 70 + [130.0] * 20)
    day = day_of(bars, 70)
    table = {day: HkDividend(0.0, 2.0, (), None, "", ())}
    for shares in (2.0, 0.8, 1.2):               # also when a text is read wrongly: the price tells which is right
        found = events.hk(bars, {day: Text(shares=shares)}, None, table, today="2026-12-26")
        assert [action.share_ratio for action in found] == [2.0] and found[0].checked == (shares == 2.0)
        other = events.hk(bars, {day: Text(shares=2.0)}, None, {day: HkDividend(0.0, shares, (), None, "", ())}, today="2026-12-26")
        assert [action.share_ratio for action in other] == [2.0]


def test_a_false_us_dividend_before_the_first_real_one_of_the_span():
    """KO with a row of AAPL's table on 2017-02-09: Tencent's events begin with the bars, so its silence about that day was not counted."""
    bars = bars_of([60.0 + 0.01 * (at % 2) for at in range(120)])
    day = lambda at: day_of(bars, at)            # noqa: E731
    real = {day(at): UsDividend(0.37, 0.0, None) for at in (40, 100)}
    texts, sina = {when: Text(cash=0.37) for when in real}, {"2023-09-14": 0.0, **dict.fromkeys(real, 0.0)}
    found = events.us(bars, None, sina, {day(20): UsDividend(0.57, 0.0, None), **real}, texts, today="2026-12-26")
    assert [action.ex_date for action in found] == [day(40), day(100)] and "left_out" in [note.kind for note in found.notes]
    alone = events.us(bars, None, {}, {day(20): UsDividend(0.57, 0.0, None), **real}, texts, today="2026-12-26")
    assert len(alone) == 3 and not alone[0].checked, "one that lacks it is not enough"


def test_a_dividend_the_page_dates_on_its_eve_counts_from_the_day_the_price_fell():
    """511880 with Sina silent: every yearly dividend a day early, and a run that begins or ends between the two days wrong by the whole of it."""
    bars = bars_of([102.0 + 0.003 * at for at in range(60)] + [100.18 - 0.5 + 0.003 * at for at in range(30)])
    eve, day = day_of(bars, 59), day_of(bars, 60)
    paid = round(float(bars["close"].iloc[59] - bars["close"].iloc[60]), 3)
    found = events.fund(bars, None, FundPage({eve: (paid, "2024-03-21", "2024-03-29")}, {}), {day: (paid, 0.0)}, today="2026-12-26")
    assert [(action.ex_date, action.cash, action.checked, action.pay_date) for action in found] == [(day, paid, True, "2024-03-29")]
    alone = events.fund(bars, None, FundPage({eve: (paid, None, None)}, {}), None, today="2026-12-26")
    assert [(action.ex_date, action.checked) for action in alone] == [(eve, False)], "nobody else to say so"
    right = events.fund(bars, None, FundPage({day: (paid, None, None)}, {}), {day: (paid, 0.0)}, today="2026-12-26")
    assert [action.ex_date for action in right] == [day]


# -- Tencent's adjusted prices with a slip, a gap, or more than the lists have ------------------------ #

def adjusted(bars, paid=None, splits=None):
    """Tencent's 前复权 of these bars: a line between two events, rounded to 0.001."""
    out, slope, level = bars.copy(), 1.0, 0.0
    names, paid, splits = ["open", "high", "low", "close"], paid or {}, splits or {}
    for at in range(len(bars) - 1, -1, -1):
        out.loc[bars.index[at], names] = (bars.loc[bars.index[at], names] * slope + level).round(3)
        day = day_of(bars, at)
        if day in paid or day in splits:
            level, slope = level - slope * paid.get(day, 0.0) / (1 + splits.get(day, 0.0)), slope / (1 + splits.get(day, 0.0))
    return out


FALLS = {30: 0.05, 60: 0.06}


def two_dividends(count=90):
    bars = bars_of(calm(4.0, count, FALLS))
    return bars, {day_of(bars, at): cash for at, cash in FALLS.items()}


@pytest.mark.parametrize("names, by", [(["close"], 0.005), (["open", "high", "low", "close"], 0.01), (["low"], -0.3)], ids=["close", "bar", "low"])
@pytest.mark.parametrize("at", [45, 31, 59, 70, 5])
def test_one_wrong_price_in_the_adjusted_series_is_no_pair_of_events(names, by, at):
    """510300 with one close half a cent too high and Eastmoney silent: 60.3 % instead of 39.8 %, by a split that the next day undid."""
    bars, right = two_dividends()
    qfq = adjusted(bars, right)
    assert set(events.events_in_qfq(bars, qfq)) == set(right)
    qfq.loc[bars.index[at], names] += by
    derived = events.events_in_qfq(bars, qfq)
    assert {day: round(cash, 2) for day, (cash, ratio) in derived.items()} == right and all(abs(ratio) < 2e-3 for _, ratio in derived.values())
    found = events.fund(bars, {day: (cash, 0.0) for day, cash in right.items()}, None, derived, today="2026-12-26")
    assert {action.ex_date: action.cash for action in found} == right and all(action.checked for action in found) and not found.notes


def test_a_list_that_gives_way_to_the_adjusted_prices_is_named():
    bars, right = two_dividends()
    lacks = {day_of(bars, 30): (0.05, 0.0)}
    found = events.fund(bars, lacks, None, events.events_in_qfq(bars, adjusted(bars, right)), today="2026-12-26")
    assert {action.ex_date: round(action.cash, 2) for action in found} == right and found.silent == (SINA,)
    assert "新浪财经列出的和它对不上，东方财富没有回答" in found.notes[0].text
    zero = events.fund(bars, {day: (0.0, 0.0) for day in right}, None, events.events_in_qfq(bars, adjusted(bars, right)), today="2026-12-26")
    assert {action.ex_date: round(action.cash, 2) for action in zero} == right and not any(action.checked for action in zero), "rows without a figure"


def test_an_event_on_a_day_the_adjusted_series_lacks_keeps_its_listed_day():
    """512890 without the adjusted bar of 2021-10-25: the split of that day was counted one session later, a fall of 55 % that never was."""
    bars = bars_of([round((2.0 if at < 40 else 1.0) * (1 + 0.01 * (at % 7)), 3) for at in range(80)])
    eve, day, later = (day_of(bars, at) for at in (39, 40, 41))
    qfq = adjusted(bars, splits={day: 1.0}).drop(bars.index[40])
    derived = events.events_in_qfq(bars, qfq)
    assert dict(derived) == {later: (pytest.approx(0.0, abs=2e-3), pytest.approx(1.0, abs=2e-3))} and derived.since == {later: day}
    for listed in (day, eve):                    # Sina may write the day of conversion
        assert [(action.ex_date, action.checked) for action in events.fund(bars, {listed: (0.0, 1.0)}, None, derived, today="2026-12-26")] == [(day, True)]


@pytest.mark.parametrize("bars_after, sina", [(4, False), (2, False), (4, True)])
def test_the_newest_dividend_only_the_adjusted_prices_show(bars_after, sina):
    """515080 on 2026-12-21, Sina silent and the page without its newest row: 'no dividends (Tencent, Eastmoney)' with a tick."""
    count = 60 + bars_after
    bars, right = two_dividends(count)
    newest, last = day_of(bars, 60), day_of(bars, count - 1)
    page = FundPage({day_of(bars, 30): (0.05, None, None)}, {})
    lists = ({day_of(bars, 30): (0.05, 0.0)}, None) if sina else (None, page)
    derived = events.events_in_qfq(bars, adjusted(bars, right))
    assert newest in derived
    found = events.fund(bars, *lists, derived, today=last)
    assert {action.ex_date: round(action.cash, 2) for action in found} == right and [action.checked for action in found] == [True, False]
    assert any(note.day == newest and note.kind == "unchecked" and "只有腾讯财经有" in note.text for note in found.notes)
    # A last bar that changed without a fall of the price: said, and not counted.
    slip = {day_of(bars, 30): derived[day_of(bars, 30)], last: (0.03, 0.0)}
    found = events.fund(bars, *lists, slip, today=last)
    assert last not in {action.ex_date for action in found} and any(note.day == last and "先没有计入" in note.text for note in found.notes)


def test_a_dividend_of_the_first_days_is_not_taken_for_one_of_the_year_before():
    """511880 from 2016-12-27: the payment of 2016-12-30 was missing in Sina's list, and the one of a year before was taken for it."""
    bars = bars_of(calm(100.0, 60, {3: 2.54}))
    day, before = day_of(bars, 3), str((bars.index[0] - pd.Timedelta(days=360)).date())
    derived = events.events_in_qfq(bars, adjusted(bars, {day: 2.54}))
    found = events.fund(bars, {before: (2.4, 0.0)}, None, derived, today="2026-12-26")
    assert [(action.ex_date, round(action.cash, 2)) for action in found] == [(day, 2.54)]


def test_us_dividends_whose_amounts_nobody_gives_refuse_the_run():
    """KO with Eastmoney's table empty and Tencent silent: 126 % instead of 169 %, and 'no dividends' with a tick."""
    bars = bars_of(calm(60.0, 90, {}))
    splits = {day_of(bars, 30): 0.0, day_of(bars, 60): 0.0}
    found = events.us(bars, None, splits, {}, None, today="2026-12-26")
    lacking = lambda answer: [note.day for note in answer.notes if note.kind == "no_amount"]           # noqa: E731
    assert not list(found) and lacking(found) == [day_of(bars, 30), day_of(bars, 60)]
    assert lacking(found.within(day_of(bars, 0), day_of(bars, 45))) == [day_of(bars, 30)], "a later run over a part of the time is refused too"
    paid = {day_of(bars, 30): UsDividend(0.5, 0.0, None)}
    assert not any(note.kind == "no_amount" for note in events.us(bars, None, splits, paid, None, today="2026-12-26").notes), "the table answered"
