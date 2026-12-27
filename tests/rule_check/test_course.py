"""我的规则 on the arithmetic of the rule check: the versions of a standing rule, what they take over, and how they end. The examples L1 to L18
have the figures of the loop design, section 10; ``evenings`` asks the same program on every evening, cut at its last close."""
import random
from collections import Counter
from dataclasses import replace
from decimal import Decimal

import pytest

from core.rule_check import judge, path
from core.rule_check.course import before_purchase, taken_over
from core.rule_check.follow import NoPurchase, RuleOnStock, _Followed
from core.rule_check.judge import check_stock
from core.rule_check.model import STATUSES, Asked, Buy, Problem, Step, Stretch
from tests.backtesting.random_records import KINDS
from tests.rule_check.conftest import (
    A_LONG, ACCOUNT, BEFORE_A, C, CLOSE, LIMIT_DOWN, ONE_FOR_ONE, PROFILE, R1, R2, bought, compare, market_of, paper_of, rule, sma, sold)
from tests.rule_check.owners import EXITS_ONLY, HABITS, Owner, a_market, a_rule, an_owner, cases, market_word, profiles
from tests.rule_check.owners import paper_of as booked

D = Decimal
BRIEF, LONG = market_of(BEFORE_A), market_of(A_LONG)
STOP_5, STOP_8, STOP_12 = rule(stop_pct=5), rule(stop_pct=8), rule(stop_pct=12)


def over(level, sells_below=8.0):
    return rule(compare(CLOSE, ">", level), compare(CLOSE, "<", sells_below))


def course(*versions, until=None):
    """("2026-03-02", R1), ("2026-03-11", ...): the versions with their first sessions."""
    return Stretch(tuple(Step(first, spec) for first, spec in versions), until)


def under(market, stretch, trades, splits=()):
    """The answer about these trades under a standing rule: what he held before it began is taken over."""
    paper = taken_over(paper_of(trades, market.ticker, splits), [ACCOUNT], stretch.steps[0].first, market)
    result = check_stock(market, stretch, paper, {ACCOUNT: PROFILE})
    assert result.problem is None, result.problem
    return result


def requests(result):
    """What the rule asks for and he has not done: {(purchase, day of the decision): (shares, reason, day, price, sessions)}."""
    held = {row.buy.id: sum((part.side.shares for part in row.parts if part.kind == "held"), D(0)) for row in result.bought}
    out = {}
    for row in result.rows:
        if row.status in ("missed", "due") and row.again is None:
            shares = row.actual.shares if row.counted else held[row.buy.id]
            out[row.buy.id, row.asked.decided] = (shares, row.asked.reason, row.asked.day, row.asked.price, row.sessions)
    return out


def evenings(market, stretch, trades):
    """{evening: its requests}, from the first session on; an evening knows nothing from after its close."""
    out = {}
    for day in market.raw.index.strftime("%Y-%m-%d"):
        known = [trade for trade in trades if trade.day <= day]
        if day >= stretch.steps[0].first and known:
            out[day] = requests(under(market.cut(day), stretch, known))
    return out


def said(market, stretch, trades):
    """The evenings with a request: {day: (day of the decision, price, sessions)}, of one purchase."""
    return {day: (key[1], *(None if value is None else str(value) for value in (request[3], request[4])))
            for day, found in evenings(market, stretch, trades).items() for key, request in found.items()}


# -- the versions ----------------------------------------------------------------------------------------------------------------

EARLIER = bought("a", "2026-02-24", 1000, "9.9")               # held long before the rule: its price plays no part
HELD = bought("a", "2026-03-03", 1000, "10.10")


def test_l1_taken_over_and_sold_late():
    """Taken over at 10.2, the close of 03-03: the line is 9.69."""
    trades, stretch = [EARLIER, sold("s", "2026-03-12", 1000, "9.00")], course(("2026-03-04", STOP_5))
    row, = under(BRIEF, stretch, trades).rows
    assert (row.status, row.asked.price, row.actual.net, row.rule.net, row.difference) == ("late", D("9.69"), D("8990.41"), D("9680.05"), D("-689.64"))
    assert (row.buy.taken, row.buy.bought, row.buy.day, row.buy.price) == (True, "2026-02-24", "2026-03-03", None)
    assert said(BRIEF, stretch, trades) == {day: ("2026-03-06", "9.69", str(at)) for at, day in enumerate(("2026-03-06", "2026-03-09", "2026-03-10", "2026-03-11"))}


@pytest.mark.parametrize("price, difference", [("9.40", "-289.84"), ("9.35", "-339.82")])
def test_l1b_l1c_sold_on_the_next_day(price, difference):
    trades, stretch = [EARLIER, sold("s", "2026-03-09", 1000, price)], course(("2026-03-04", STOP_5))
    row, = under(BRIEF, stretch, trades).rows
    assert (row.status, row.difference) == ("on_time", D(difference))
    assert list(said(BRIEF, stretch, trades)) == ["2026-03-06"]


def test_l1d_a_condition_obeyed_at_the_next_open_is_nothing():
    row, = under(BRIEF, course(("2026-03-02", R1)), [HELD, sold("s", "2026-03-09", 1000, "9.35")]).rows
    assert (row.status, row.difference) == ("on_time", D("0.00"))


@pytest.mark.parametrize("change, decided, price, status, difference", [
    (("2026-03-06", STOP_5), "2026-03-06", "9.59", "missed", "-489.74"),               # 5 % under 10.10, not under the price of the change
    (None, "2026-03-09", "9.29", "missed", "-189.90"), (("2026-03-06", STOP_12), "2026-03-11", "8.88", "due", "219.89")], ids=["L2", "L2b", "L2c"])
def test_l2_a_change_counts_from_the_same_purchase(change, decided, price, status, difference):
    stretch = course(("2026-03-02", STOP_8), *([change] if change else []))
    row, = under(BRIEF, stretch, [HELD]).rows
    assert (row.asked.decided, row.asked.day, str(row.asked.price), row.status, str(row.difference)) == (decided, decided, price, status, difference)
    assert min(said(BRIEF, stretch, [HELD])) == decided


def test_l3_a_trailing_line_keeps_the_highest_price():
    """10.40 since the purchase; 8 % under it is 9.568, already passed when the change begins: sold at the open."""
    row, = under(BRIEF, course(("2026-03-02", rule(trailing_pct=12)), ("2026-03-09", rule(trailing_pct=8))), [HELD]).rows
    assert (row.asked.decided, row.asked.day, row.asked.price, row.asked.reason, row.status, row.difference) == (
        "2026-03-09", "2026-03-09", D("9.35"), "trailing", "missed", D("-249.87"))


ASKED_ON_0306 = {day: ("2026-03-06", "9.35", str(at)) for at, day in enumerate(day for day, *_ in A_LONG if day >= "2026-03-09")}


@pytest.mark.parametrize("change", [("2026-03-11", over(8.5)), ("2026-03-09", STOP_8)], ids=["L4", "L4c"])
def test_l4_a_request_stays_when_the_rule_is_changed(change):
    """The new rule would be in at once, or never sells again: what was asked for is still asked for."""
    stretch = course(("2026-03-02", R1), change)
    result = under(LONG, stretch, [HELD])
    row, = result.rows
    assert (row.status, row.again, row.difference, result.holding) == ("missed", None, D("1949.01"), ())
    assert said(LONG, stretch, [HELD]) == {"2026-03-06": ("2026-03-06", None, None), **ASKED_ON_0306}


def test_l4b_the_new_rule_was_out_once():
    """Its entry condition is false on 03-11 and 03-12, so on 03-13 it buys like any other rule."""
    stretch = course(("2026-03-02", R1), ("2026-03-11", over(9.05)))
    result = under(LONG, stretch, [HELD])
    row, = result.rows
    assert (row.status, row.again.by, row.again.day, row.again.price, row.difference, result.holding) == ("missed", "rule", "2026-03-16", D("9.3"), D("-35.14"), ("a",))
    assert max(said(LONG, stretch, [HELD])) == "2026-03-13"


def test_l4d_a_second_change_begins_to_count_anew():
    """The second version was out at 03-11, before the third took over. The third has never been out, so the request of the first stands."""
    stretch = course(("2026-03-02", R1), ("2026-03-11", over(9.05)), ("2026-03-12", over(8.5)))
    result = under(LONG, stretch, [HELD])
    assert [(row.status, row.again) for row in result.rows] == [("missed", None)] and result.holding == ()
    assert max(said(LONG, stretch, [HELD])) == "2026-03-25"


@pytest.mark.parametrize("entry, verdict", [(over(20), "not_asked"), (over(9.4), "asked")])
def test_a_purchase_just_after_a_change_goes_by_the_new_entry_condition(entry, verdict):
    """The version before says nothing about purchases: the closes before the change (9.5 on 03-09) are read with the condition of the new one."""
    result = under(LONG, course(("2026-03-02", R1), ("2026-03-12", entry)), [bought("a", "2026-03-12", 1000, "9.00")])
    assert result.verdicts == {"a": verdict} and [(row.why, row.last_signal) for row in result.bought] == [("no_signal", None)] * (verdict == "not_asked")


def test_l5_a_part_is_sold():
    trades, stretch = [HELD, sold("s", "2026-03-10", 400, "9.10")], course(("2026-03-02", R1))
    assert [(row.status, row.actual.shares, row.difference) for row in under(BRIEF, stretch, trades).rows] == [("on_time", 400, D("-102.95")), ("missed", 600, D("-151.92"))]
    assert [request[0] for found in evenings(BRIEF, stretch, trades).values() for request in found.values()] == [1000, 1000, 600, 600, 600, 600]


def test_l6_the_rule_buys_again():
    stretch = course(("2026-03-02", R2))
    row, = under(LONG, stretch, [HELD]).rows
    assert (row.status, row.again.day, row.again.price, row.difference) == ("missed", "2026-03-18", D("10.35"), D("1014.87"))
    assert max(said(LONG, stretch, [HELD])) == "2026-03-17"


def test_l7_nobody_can_sell_at_limit_down():
    market = market_of([("2026-03-03", 10.1, 10.4, 10.0, 10.2), *LIMIT_DOWN])
    trades, stretch = [bought("a", "2026-03-04", 1000, "10.00")], course(("2026-03-04", STOP_8))
    row, = under(market, stretch, trades).rows
    assert (row.status, row.difference) == ("due", D("199.90"))
    assert said(market, stretch, trades) == {
        "2026-03-06": ("2026-03-06", None, None), "2026-03-09": ("2026-03-06", None, None), "2026-03-10": ("2026-03-06", "7.6", "0")}


def test_l8_a_halt_after_the_decision():
    halted = [row for row in BEFORE_A if row[0] not in ("2026-03-09", "2026-03-10")]
    market, stretch = market_of(halted, sessions=[row[0] for row in BEFORE_A]), course(("2026-03-02", R1))
    row, = under(market, stretch, [HELD]).rows
    assert (row.status, row.difference) == ("due", D("0.00"))
    assert list(said(market, stretch, [HELD]).items())[:2] == [("2026-03-06", ("2026-03-06", None, None)), ("2026-03-11", ("2026-03-06", "9.1", "0"))]


def test_l9_the_exit_of_a_purchase_the_rule_had_not_asked_for():
    """Bought on 03-10 without a signal, and the exit condition is true at that close. (The design has 03-06, but the signal of 03-04 is still
    in time then: such a purchase was asked for.)"""
    trades, stretch = [bought("a", "2026-03-10", 1000, "9.10")], course(("2026-03-02", R2))
    first = under(LONG.cut("2026-03-13"), stretch, trades)
    assert [(row.status, row.counted, row.asked.day) for row in first.rows] == [("due", False, "2026-03-11")] and first.verdicts == {"a": "not_asked"}
    asked = said(LONG, stretch, trades)
    assert (min(asked), max(asked)) == ("2026-03-10", "2026-03-17")
    in_time = under(LONG, stretch, [bought("a", "2026-03-06", 1000, "9.40")])
    assert in_time.verdicts == {"a": "asked"} and [(row.counted, row.difference, row.again.day) for row in in_time.rows] == [(True, D("1014.87"), "2026-03-18")]


@pytest.mark.parametrize("first, asked", [("2026-03-10", "2026-03-10"), ("2026-03-09", "2026-03-10")], ids=["L10", "L10b"])
def test_l10_a_condition_that_is_true_already_is_asked_for_at_the_first_close(first, asked):
    """L10b: 9.4 at the taking over, but 9.5 at the first close; so it is asked for a day later."""
    row, = under(BRIEF, course((first, R1)), [EARLIER]).rows
    assert (row.asked.decided, row.asked.day, row.status, row.difference) == (asked, "2026-03-11", "due", D("0.00"))
    assert min(said(BRIEF, course((first, R1)), [EARLIER])) == asked


def test_l11_the_allowed_pair():
    """Out on 03-09, back on 03-10, and he sells on the third day: in time, although the evening before said that the rule was back."""
    spec, trades = rule(compare(CLOSE, ">", 9.05), compare(CLOSE, "<", 9.5)), [HELD, sold("s", "2026-03-11", 1000, "9.00")]
    row, = under(LONG, course(("2026-03-02", spec)), trades).rows
    assert (row.status, row.difference) == ("on_time", D("-349.82"))
    back = under(LONG.cut("2026-03-10"), course(("2026-03-02", spec)), trades[:1])
    assert [(row.status, row.again and row.again.price, row.asked.decided) for row in back.rows] == [("brief", D("9.5"), "2026-03-06"), ("due", None, "2026-03-10")]


@pytest.mark.parametrize("day, parts, statuses", [("2026-03-13", [("sold", "2026-03-13")], []), ("2026-03-16", [("rule", "2026-03-12")], ["early"])])
def test_sold_as_asked_although_the_rule_buys_the_same_in_between(day, parts, statuses):
    """Bought on 03-10 without a signal; the rule asks for the sale on 03-11 and at the close of that day would buy. Whoever sells within the
    three sessions has done what it asked, also with shares it had not asked him to buy."""
    market = market_of(BEFORE_A[:12] + [("2026-03-11", 9.2, 10.4, 9.1, 10.3), ("2026-03-12", 10.3, 10.5, 10.1, 10.2), ("2026-03-13", 10.2, 10.4, 10.1, 10.3),
                                        ("2026-03-16", 10.2, 10.4, 10.1, 10.3)])
    result = under(market, course(("2026-03-02", R2)), [bought("a", "2026-03-10", 1000, "9.10"), sold("s", day, 1000, "10.2")])
    assert [(part.kind, part.day) for row in result.bought for part in row.parts] == parts
    assert [row.status for row in result.rows if row.counted] == statuses


def test_a_sale_takes_the_part_that_was_asked_for_first_when_two_are_due_on_one_day():
    """Bought on 03-10 without a signal, asked for on 03-11, and nobody can sell before 03-13. He sells 600 in time: at the open of 03-12 the
    rule buys only the other 400, asks for them that evening, and they are due on 03-13 as well."""
    locked = [(day, *[price] * 4) for day, price in (("2026-03-11", 9.0), ("2026-03-12", 8.1))]
    after = [(day, 8.2, 8.3, 8.1, 8.2) for day in ("2026-03-13", "2026-03-16", "2026-03-17", "2026-03-18")]
    market = market_of([(day, 9.9, 10, 9.8, 9.9) for day, *_ in BEFORE_A[:11]] + [("2026-03-10", 9.9, 10.1, 9.8, 10.0)] + locked + after)
    spec = rule({"all": [compare(CLOSE, "<", 9.5), compare(CLOSE, ">", 8.5)]}, compare(CLOSE, "<", 9.4))
    result = under(market, course(("2026-03-02", spec)), [bought("a", "2026-03-10", 1000, "10.00"), sold("s", "2026-03-17", 600, "8.20")])
    row, = result.bought
    assert [(part.kind, part.day, str(part.side.shares), part.asked.decided) for part in row.parts] == [
        ("rule", "2026-03-12", "400", "2026-03-11"), ("sold", "2026-03-17", "600", "2026-03-11")]
    kept, = result.rows
    assert (kept.status, str(kept.actual.shares), kept.asked.decided, kept.asked.day) == ("missed", "400", "2026-03-12", "2026-03-13")


# -- what is asked for: from which price, and is it still true? ------------------------------------------------------------------

FALLING = [("2026-03-16", 9.0, 9.1, 8.6, 8.7), ("2026-03-17", 8.7, 8.7, 8.2, 8.3)]
#: 21 is 10 on the ex-date of 04-08: one new share for each and 1.00 in cash.
AFTER_THE_EX_DATE = [*C[:4], ("2026-04-08", 10.0, 10.1, 9.6, 9.7), ("2026-04-09", 9.7, 9.9, 9.6, 9.8), ("2026-04-10", 9.6, 9.7, 9.2, 9.3),
                     ("2026-04-13", 9.3, 9.5, 9.2, 9.4)]


def still(result):
    """(price it counts from, the days on which it is still asked for, those on which it is not) of the one open request."""
    row, = [row for row in result.rows if row.again is None and row.actual.day is None]
    closes = row.asked.closes
    assert (closes[0][0], closes[-1][0], closes[-1][1]) == (row.asked.decided, result.last_day, result.last_close)
    return row.asked.anchor and str(row.asked.anchor), [day[5:] for day, _, true in closes if true], [day[5:] for day, _, true in closes if not true]


@pytest.mark.parametrize("spec, trade, expected", [
    # below 9.5: 9.4 | 9.5 | 9.1 8.9 9.0 9.1
    (R1, HELD, (None, ["03-06", "03-10", "03-11", "03-12", "03-13", "03-16", "03-17"], ["03-09"])),
    # 8 % under 10.10 is 9.29; reached inside 03-09, which closes at 9.5
    (STOP_8, HELD, ("10.1", ["03-10", "03-11", "03-12", "03-13", "03-16", "03-17"], ["03-09"])),
    # 6 % under the high of 10.40 is 9.77; 03-05 closes at 9.8. Not the 9.3 of the high of a later day
    (rule(trailing_pct=6), HELD, ("10.4", ["03-06", "03-09", "03-10", "03-11", "03-12", "03-13", "03-16", "03-17"], ["03-05"])),
    # 1 % over 10.00 is 10.10: 10.2 and 10.3 are over it, then never again
    (rule(target_pct=1), bought("a", "2026-03-02", 1000, "10.00"),
     ("10", ["03-03", "03-04"], ["03-05", "03-06", "03-09", "03-10", "03-11", "03-12", "03-13", "03-16", "03-17"])),
    (rule(max_hold_days=8), HELD, (None, ["03-13", "03-16", "03-17"], []))], ids=["condition", "stop", "trailing", "target", "holding time"])
def test_a_reason_is_read_at_every_close(spec, trade, expected):
    assert still(under(market_of(BEFORE_A + FALLING), course(("2026-03-02", spec)), [trade])) == expected


def test_a_line_moves_with_the_ex_dates():
    """Decided before it: 2 % under 20.90 is 20.48, on 04-08 that is 9.7523. Decided after it: 20.60 is 9.8095 then, 5 % less is 9.31."""
    market, splits = market_of(AFTER_THE_EX_DATE, ONE_FOR_ONE), [("2026-04-08", 2)]
    before = under(market, course(("2026-04-01", rule(trailing_pct=2))), [bought("a", "2026-04-01", 1000, "20.4")], splits)
    assert still(before) == ("20.9", ["04-08", "04-10", "04-13"], ["04-07", "04-09"])
    assert before.rows[0].asked.closes[0] == ("2026-04-07", D(10), False) and before.rows[0].asked.price == D("20.48")
    after = under(market, course(("2026-04-01", rule(stop_pct=5))), [bought("a", "2026-04-07", 1000, "20.6")], splits)
    assert still(after) == ("9.80952381", ["04-10"], ["04-13"]) and after.rows[0].asked.price == D("9.31")


def test_the_version_that_decided_goes_on_being_read():
    """Asked for below 9.5; the rule of 03-11 sells below 8.0 only, and nothing changes for the request."""
    result = under(LONG, course(("2026-03-02", R1), ("2026-03-11", over(8.5))), [HELD])
    assert result.rows[0].step == 0
    assert still(result)[1] == ["03-06", "03-10", "03-11", "03-12", "03-13"] and "03-16" in still(result)[2]
    later = under(LONG, course(("2026-03-02", over(8.5)), ("2026-03-05", R1)), [HELD])
    assert [row.step for row in later.rows] == [1]


def test_the_exit_of_a_purchase_he_was_not_asked_for_is_in_its_parts():
    """L13: bought on 03-13 without a signal, asked for at that close, sold on the next session as asked."""
    result = under(LONG, course(("2026-03-02", R2)), [bought("d", "2026-03-13", 500, "9.10"), sold("s", "2026-03-16", 500, "9.30")])
    part, = result.bought[0].parts
    assert (part.kind, part.asked.decided, part.asked.day, part.asked.price) == ("sold", "2026-03-13", "2026-03-16", D("9.3")) and result.rows == ()
    held = under(LONG, course(("2026-03-02", R2)), [bought("d", "2026-03-13", 500, "9.10")])
    assert [(part.kind, part.asked.decided) for part in held.bought[0].parts] == [("rule", "2026-03-13")] and held.holding == ("d",)


def test_a_purchase_later_than_the_rule_has_its_number_of_shares():
    trades = [HELD, sold("s", "2026-03-09", 1000, "9.35"), bought("b", "2026-03-24", 700, "11.00")]
    assert [(row.why, row.rule.quantity, row.rule.price) for row in under(LONG, course(("2026-03-02", R2)), trades).bought] == [("late", D(700), D("10.35"))]


# -- how a stretch ends ----------------------------------------------------------------------------------------------------------

def open_at_the_end(market, stretch, trades, splits=()):
    """[(status, his shares, difference, day of the rule's sale, sessions)], and nothing of what comes after the end is ``later``."""
    result = under(market, stretch, trades, splits)
    assert result.later == () and result.last_day == stretch.until
    return [(row.status, str(row.actual.shares), str(row.difference), row.asked.day, row.sessions) for row in result.rows]


@pytest.mark.parametrize("sale, status", [(None, "missed"), ("2026-03-11", "due"), ("2026-03-12", "missed")])
def test_l18_stopped_while_a_sale_is_asked_for(sale, status):
    """The stop of 9.29 was passed on 03-09. The rule ends with 03-10; the third session for the sale is 03-11."""
    trades = [HELD, *([sold("s", sale, 1000, "9.00")] if sale else [])]
    assert open_at_the_end(BRIEF, course(("2026-03-02", STOP_8), until="2026-03-10"), trades) == [(status, "1000", "-189.90", "2026-03-09", 1)]


def test_l18_the_same_rule_again_counts_from_the_new_close():
    """Taken over at 8.9 on 03-11: the line is 8.18, and nothing is asked for."""
    result = under(BRIEF, course(("2026-03-12", STOP_8)), [HELD])
    assert (result.rows, result.holding, result.paper.buys[0].day) == ((), ("a",), "2026-03-11")


def test_his_time_still_runs_when_the_bars_end():
    """On the evening he stops the rule nobody can say yet that he has missed it."""
    for last, status in (("2026-03-10", "due"), ("2026-03-11", "missed")):
        assert open_at_the_end(BRIEF.cut(last), course(("2026-03-02", STOP_8), until="2026-03-10"), [HELD])[0][0] == status


def test_an_open_the_rule_never_had():
    """Decided at the last close: the next open is not the rule's any more. Nothing was lost by then, but he had to sell all the same."""
    stretch = course(("2026-03-02", R1), until="2026-03-06")
    assert open_at_the_end(BRIEF, stretch, [HELD]) == [("missed", "1000", "0.00", None, None)]
    assert open_at_the_end(BRIEF, stretch, [HELD, sold("s", "2026-03-09", 1000, "9.35")]) == [("due", "1000", "0.00", None, None)]
    assert open_at_the_end(BRIEF, stretch, [HELD, sold("s", "2026-03-10", 400, "9.1"), sold("t", "2026-03-12", 600, "9.0")]) == [
        ("due", "400", "0.00", None, None), ("missed", "600", "0.00", None, None)]


def test_an_end_at_limit_down():
    """The stop was passed on 03-06 and nobody could sell. Three sessions from the next one on are in time."""
    market = market_of([("2026-03-03", 10.1, 10.4, 10.0, 10.2), *LIMIT_DOWN, ("2026-03-11", 7.8, 8.0, 7.7, 7.9), ("2026-03-12", 7.9, 8.1, 7.8, 8.0)])
    stretch = course(("2026-03-04", STOP_8), until="2026-03-06")
    held = bought("a", "2026-03-04", 1000, "10.00")
    for trades, status in (([held], "missed"), ([held, sold("s", "2026-03-11", 1000, "7.9")], "due"), ([held, sold("s", "2026-03-12", 1000, "7.9")], "missed")):
        assert open_at_the_end(market, stretch, trades) == [(status, "1000", "0.00", None, None)]


def test_shares_sold_after_a_split_and_after_the_end():
    """Held for two sessions, sold by the rule on 04-07, the last one of the stretch. 1,000 of the 2,000 shares after the split are 500 before."""
    market, stretch = market_of(C, ONE_FOR_ONE), course(("2026-04-01", rule(max_hold_days=2)), until="2026-04-07")
    trades = [bought("a", "2026-04-01", 1000, "20.00"), sold("s", "2026-04-09", 1000, "10.2")]
    for booked_on in ("2026-04-08", "2026-04-07", "2026-04-10"):                        # also a day early, or late
        assert [entry[:2] for entry in open_at_the_end(market, stretch, trades, [(booked_on, 2)])] == [("due", "500"), ("missed", "500")]


def test_a_purchase_he_was_not_asked_for_ends_too():
    stretch = course(("2026-03-02", R2), until="2026-03-10")
    result = under(BRIEF, stretch, [bought("a", "2026-03-10", 1000, "9.10")])
    assert [(row.status, row.counted, row.asked.decided) for row in result.rows] == [("missed", False, "2026-03-10")]
    assert [part.kind for part in result.bought[0].parts] == ["held"]


# -- taken over ------------------------------------------------------------------------------------------------------------------

def parcels(trades, first, market=None, splits=(), accounts=(ACCOUNT,), ticker="SHA:600000"):
    paper = taken_over(paper_of(trades, ticker, splits), accounts, first, market or BRIEF)
    assert all(buy.price is None and buy.fee is None for buy in paper.buys if buy.taken)
    return [(buy.id, buy.day, str(buy.quantity), buy.bought) for buy in paper.buys if buy.taken], paper


def test_first_in_first_out():
    trades = [bought("a", "2025-12-01", 1000, "8"), bought("b", "2026-01-15", 500, "9"), sold("s", "2026-02-02", 1200, "9.5"), bought("c", "2026-02-24", 100, "9.9"),
              sold("t", "2026-03-04", 50, "10.2"), bought("d", "2026-03-05", 10, "9.8")]
    found, paper = parcels(trades, "2026-03-04")
    assert found == [("b", "2026-03-03", "300", "2026-01-15"), ("c", "2026-03-03", "100", "2026-02-24")]
    assert [trade.id for trade in (*paper.buys, *paper.sales)] == ["b", "c", "d", "t"]


@pytest.mark.parametrize("quantity, sale, left", [(1000, 1000, []), ("3.33333333", "3.33333332", []), ("10.8", 10, ["0.8"])])
def test_what_is_left_after_a_sale_of_everything(quantity, sale, left):
    found, _ = parcels([bought("a", "2026-02-24", quantity, "9.9"), sold("s", "2026-02-25", sale, "9.9")], "2026-03-04")
    assert [entry[2] for entry in found] == left


@pytest.mark.parametrize("booked_on, first, expected, splits", [
    ("2026-04-08", "2026-04-09", ("2026-04-08", "2000"), ()), ("2026-04-08", "2026-04-08", ("2026-04-07", "1000"), (("2026-04-08", D(2)),)),
    # Booked two sessions late: at the close of 04-08 the shares are there all the same. Booked early: at the close of 04-07 they are not.
    ("2026-04-10", "2026-04-09", ("2026-04-08", "2000"), ()), ("2026-04-07", "2026-04-08", ("2026-04-07", "1000"), (("2026-04-08", D(2)),)),
    ("2026-04-10", "2026-04-08", ("2026-04-07", "1000"), (("2026-04-10", D(2)),))],
    ids=["before", "after", "booked late", "booked early", "both after"])
def test_a_split_around_the_first_session(booked_on, first, expected, splits):
    """One new share for each on 04-08, wherever the ledger has it: shares and price fit, and the stock is judged."""
    market, trades = market_of(C, ONE_FOR_ONE), [bought("a", "2026-04-02", 1000, "20.2")]
    found, paper = parcels(trades, first, market, [(booked_on, 2)])
    assert [entry[1:3] for entry in found] == [expected] and paper.splits == splits == paper.splits_of[ACCOUNT]
    result = check_stock(market, course((first, rule(max_hold_days=2))), paper, {ACCOUNT: PROFILE})
    assert result.problem is None and [row.actual.shares for row in result.rows] == [2000]


def test_bonus_shares_of_long_ago():
    """Three for ten on 1,005 shares gives 1,306 and not 1,306.5; the bars go back only a week."""
    splits = [("2025-06-02", D(1306) / 1005)]
    found, _ = parcels([bought("a", "2025-01-10", 1005, "12"), bought("b", "2025-07-01", 100, "9.5"), sold("s", "2025-08-01", 1306, "9")], "2026-03-04", splits=splits)
    assert found == [("b", "2026-03-03", "100", "2025-07-01")]
    found, _ = parcels([bought("a", "2025-01-10", 1005, "12")], "2026-03-04", splits=splits)
    assert found == [("a", "2026-03-03", "1306", "2025-01-10")]


def test_a_mistake_of_years_ago_does_not_silence_the_rule():
    """A price outside its day, a trade on a Sunday, a split nobody booked: plain rules are withheld, the standing one is not."""
    wrong = [bought("a", "2026-02-24", 1000, "99"), bought("b", "2026-03-01", 100, "9.9")]
    assert check_stock(BRIEF, STOP_5, paper_of(wrong), {}).problem.code in ("outside", "no_bar")
    result = under(BRIEF, course(("2026-03-04", STOP_5)), wrong)
    assert sorted(request[0] for request in requests(result).values()) == [100, 1000]
    after = taken_over(paper_of([*wrong, bought("c", "2026-03-10", 100, "99")]), [ACCOUNT], "2026-03-04", BRIEF)
    assert check_stock(BRIEF, course(("2026-03-04", STOP_5)), after, {}).problem.code == "outside"


OTHER = "研究账户"
CARRIED = [bought("a", "2026-02-23", 1000, "9.9"), sold("s", "2026-02-25", 1000, "9.9", "0"), bought("b", "2026-02-25", 1000, "9.9", "0", account=OTHER)]


def test_shares_carried_between_accounts_before_it_began():
    """They are where the ledger has them; since when he owns them nobody knows any more."""
    carried = replace(paper_of(CARRIED), problem=Problem("moved", {"day": "2026-02-25"}))
    own = taken_over(carried, [ACCOUNT, OTHER], "2026-03-04", BRIEF)
    assert own.problem is None and [(buy.id, buy.account, buy.bought) for buy in own.buys] == [("b", OTHER, None)]
    again = replace(carried, buys=(*carried.buys, bought("c", "2026-03-05", 100, "9.8", "0")),
                    sales=(*carried.sales, sold("t", "2026-03-05", 100, "9.8", "0", account=OTHER)))
    assert taken_over(again, [ACCOUNT, OTHER], "2026-03-04", BRIEF).problem == Problem("moved", {"day": "2026-03-05"})
    assert taken_over(again, [ACCOUNT], "2026-03-04", BRIEF).problem == Problem("moved", {"day": "2026-03-05"})
    assert taken_over(again, ["三"], "2026-03-04", BRIEF).problem is None
    records = replace(carried, problem=Problem("records", {"text": "x"}))
    assert taken_over(records, [ACCOUNT], "2026-03-04", BRIEF).problem.code == "records"


def test_a_left_out_account_is_not_there():
    trades = [bought("a", "2026-02-24", 1000, "9.9"), bought("b", "2026-02-24", 500, "9.9", account=OTHER), sold("s", "2026-03-09", 500, "9.35", account=OTHER)]
    found, paper = parcels(trades, "2026-03-04")
    assert [entry[0] for entry in found] == ["a"] and paper.sales == ()


@pytest.mark.parametrize("day, tax", [("2025-03-01", "0.00"), ("2025-12-01", "100.00"), ("2026-03-20", "200.00")])
def test_the_dividend_tax_goes_by_the_real_purchase(day, tax):
    """1.00 a share on 04-08, sold on 04-13: held for more than a year, for some months, for less than one."""
    market, stretch = market_of(C, ONE_FOR_ONE), course(("2026-04-03", rule(max_hold_days=5)))
    row, = under(market, stretch, [bought("a", day, 1000, "19"), sold("s", "2026-04-13", 2000, "10.5")], [("2026-04-08", 2)]).rows
    assert (row.status, str(row.actual.tax), str(row.rule.tax), row.actual.dividends) == ("on_time", tax, tax, D(1000))


def test_the_tax_of_shares_from_before_the_records_is_unknown():
    market, held = market_of(C, ONE_FOR_ONE), Buy(f"beginning:{ACCOUNT}", ACCOUNT, "2026-04-01", D(1000), None, None)
    for spec, known in ((rule(max_hold_days=5), False), (rule(max_hold_days=1), False)):
        row, = under(market, course(("2026-04-03", spec)), [held], [("2026-04-08", 2)]).rows
        assert (row.buy.taken, row.buy.bought, row.actual.tax is None, row.rule.tax is None) == (True, None, not known, not known)
    row, = under(BRIEF, course(("2026-03-04", STOP_5)), [replace(held, day="2026-03-02")]).rows
    assert row.actual.tax == row.rule.tax == 0


def test_an_account_that_is_opened_later():
    """Its shares are there from the first record on, after the rule began: judged from that close."""
    late = Buy(f"beginning:{OTHER}", OTHER, "2026-03-05", D(300), None, None)
    paper = taken_over(paper_of([HELD, late]), [ACCOUNT, OTHER], "2026-03-04", BRIEF)
    result = check_stock(BRIEF, course(("2026-03-04", STOP_5)), paper, {})
    assert {row.buy.account: str(row.asked.price) for row in result.rows} == {ACCOUNT: "9.69", OTHER: "9.31"} and not result.refused


def test_the_rule_begins_tomorrow():
    """The preview: everything is there at the last close, a purchase of today too, and nothing is asked for yet."""
    trades = [EARLIER, bought("b", "2026-03-16", 100, "9")]
    found, paper = parcels(trades, "2026-03-17")
    assert found == [("a", "2026-03-13", "1000", "2026-02-24"), ("b", "2026-03-13", "100", "2026-03-16")]
    result = check_stock(BRIEF, course(("2026-03-17", STOP_5)), paper, {})
    assert (result.problem, result.rows, set(result.holding)) == (None, (), {"a", "b"})


def test_bars_that_do_not_go_back_to_the_beginning():
    """No close to take over at; or too few before the first session of a version for what it reads."""
    average = rule(None, compare(CLOSE, "<", sma(5)))
    paper = taken_over(paper_of([EARLIER]), [ACCOUNT], "2026-02-23", BRIEF)
    assert paper.buys == (EARLIER,)
    early = taken_over(paper_of([bought("a", "2026-01-05", 1000, "9")]), [ACCOUNT], "2026-02-23", BRIEF)
    assert check_stock(BRIEF, course(("2026-02-23", STOP_5)), early, {}).problem == Problem("no_bar", {"day": "2026-01-05"})
    for first, code in (("2026-03-06", "short_history"), ("2026-03-13", None)):
        own = taken_over(paper_of([EARLIER]), [ACCOUNT], "2026-03-04", BRIEF)
        problem = check_stock(BRIEF, course(("2026-03-04", STOP_5), (first, average)), own, {}).problem
        assert (problem and problem.code) == code
    not_yet = course(("2026-03-04", STOP_5), ("2026-03-16", rule(None, compare(CLOSE, "<", sma(200)))))
    assert check_stock(BRIEF, not_yet, own, {}).problem is None                          # a version that has not begun asks for no bars


# -- how a sale in time went on --------------------------------------------------------------------------------------------------

LATER = ("2026-03-26", "2026-03-27", "2026-03-30", "2026-03-31", "2026-04-01", "2026-04-02", "2026-04-03", "2026-04-07", "2026-04-08")


def twenty_later(*closes):
    """Session 20 after 03-10 is 04-08."""
    return market_of(A_LONG + [(day, close, round(close + 0.1, 2), round(close - 0.1, 2), close) for day, close in zip(LATER, closes)])


LOWER, HIGHER = twenty_later(9.0, 8.9, 8.8, 8.8, 8.7, 8.7, 8.6, 8.6, 8.6), twenty_later(11.2, 11.1, 11.0, 10.9, 11.0, 11.0, 10.9, 10.8, 10.8)
OBEYED = [HELD, sold("s", "2026-03-10", 1000, "9.10")]
BACK = bought("b", "2026-03-17", 600, "9.90")


def went_on(result):
    """{day of the end: his money less that of the same shares held on} of the sales in time."""
    return {row.held_until: row.held_on and str(row.actual.net - row.held_on) for row in result.rows if row.status == "on_time"}


@pytest.mark.parametrize("until", [None, "2026-03-10", "2026-03-20"])
@pytest.mark.parametrize("market, trades, expected", [
    (LOWER, OBEYED, {"2026-04-08": "499.75"}), (HIGHER, OBEYED, {"2026-04-08": "-1699.13"}),
    # 600 x 9.90 and the fee of 5.06 against 9.10; the other 400 to the close of 10.8
    (HIGHER, [*OBEYED, BACK], {"2026-03-17": "-490.84", "2026-04-08": "-676.66"})], ids=["L12", "L12b", "L12c"])
def test_l12_a_sale_in_time_against_holding_on(market, trades, expected, until):
    """Whether the stretch goes on, ends with the sale or before he bought again: the shares went on in the same way."""
    stretch = course(("2026-03-02", R1), until=until)
    assert went_on(under(market, stretch, trades)) == expected
    if until is None:
        open_ = {day: money for day, money in expected.items() if day < "2026-04-08"}
        assert went_on(under(market.cut("2026-04-07"), stretch, [trade for trade in trades])) == {**open_, None: None}


def test_l13_a_sale_in_time_of_shares_the_rule_had_not_asked_for():
    trades = [bought("d", "2026-03-13", 500, "9.10"), sold("s", "2026-03-16", 500, "9.30")]
    part, = under(LOWER, course(("2026-03-02", R2)), trades).bought[0].parts
    assert (part.held_on, part.held_until) == (None, None)
    part, = under(LOWER, course(("2026-03-02", R2)), [*trades, bought("e", "2026-03-31", 500, "8.80")]).bought[0].parts
    assert (part.held_until, part.held_on) == ("2026-03-31", D("4405.04")) and part.side.net == D("4642.62")     # 500 x 8.80 and the fee of 5.04
    late = under(LOWER, course(("2026-03-02", R2)), [trades[0], sold("s", "2026-03-19", 500, "10.60"), bought("e", "2026-03-31", 500, "8.80")])
    assert [(part.kind, part.held_until) for part in late.bought[0].parts] == [("rule", None)]


def test_a_dividend_and_a_split_while_he_was_out():
    """1,000 shares sold on 04-07 are 2,000 since 04-08, with 1.00 each before. Nothing is sold on that side: no tax."""
    market, splits = market_of(C, ONE_FOR_ONE), [("2026-04-08", 2)]
    trades = [bought("a", "2026-04-01", 1000, "20.00"), sold("s", "2026-04-07", 1000, "20.8"), bought("b", "2026-04-10", 2000, "10.2", "5.20")]
    for until in (None, "2026-04-07"):
        row, *_ = under(market, course(("2026-04-01", rule(max_hold_days=2)), until=until), trades, splits).rows
        assert (row.status, row.held_until, row.held_on) == ("on_time", "2026-04-10", D("21405.20"))


def test_a_purchase_after_the_end_that_cannot_be_right():
    """Nobody can say then how the sale went on."""
    wrong = replace(BACK, price=D(99))
    result = under(HIGHER, course(("2026-03-02", R1), until="2026-03-10"), [*OBEYED, wrong])
    assert went_on(result) == {None: None}


@pytest.mark.parametrize("seed", range(4))
def test_how_a_sale_went_on_does_not_depend_on_the_end_of_the_stretch(seed):
    """As long as no purchase after the end would bring back something the rule still held if it went on: it would do that first."""
    seen, dice = Counter(), random.Random(f"ended {seed}")

    def money(result, last):
        out = {}
        sales = [(row.sale_id, row.actual.day, row.actual, row) for row in result.rows if row.status == "on_time" and row.counted]
        sales += [(part.event_id, part.day, part.side, part) for row in result.bought for part in row.parts
                  if part.kind == "sold" and part.asked and part.asked.decided <= part.day]
        for sale, day, side, one in sales:
            if day <= last:
                out.setdefault(sale, []).append((one.held_until or "", side.net - one.held_on if one.held_on is not None else D(0)))
        return {sale: (sorted({day for day, _ in ends}), sum(money for _, money in ends)) for sale, ends in out.items()}
    for stock, paper, stretch in under_versions(f"ended {seed}", markets=6, courses=4, owners=8):
        if stretch.until is not None:                    # this owner books no split after it
            continue
        end = dice.choice(stock.days[stock.place[stretch.steps[-1].first]:])
        own = taken_over(paper, ["A"], stretch.steps[0].first, stock.market)
        ended, went = (check_stock(stock.market, one, own, profiles()) for one in (replace(stretch, until=end), stretch))
        assert ended.problem is None and went.problem is None
        if any(row.again and row.again.by == "own" and row.again.day > end for row in went.rows):
            continue
        one, other = money(ended, end), money(went, end)
        assert one.keys() == other.keys()
        for sale in one:
            seen["closed" if one[sale][0][0] else "open"] += 1
            assert one[sale][0] == other[sale][0] and abs(one[sale][1] - other[sale][1]) <= D("0.05"), (stretch, end, paper, sale, one[sale], other[sale])
    assert seen["closed"] > 40, seen


# -- before a purchase -----------------------------------------------------------------------------------------------------------

def to_a_purchase(day, stretch, trades=(), shares=100, market=LONG, splits=()):
    """What the rule says on the evening before ``day`` to a purchase on it."""
    days = market.raw.index.strftime("%Y-%m-%d").tolist()
    eve = market.cut(max(known for known in days if known < day))
    known = [trade for trade in trades if trade.day < day]
    told = before_purchase(under(eve, stretch, known, splits) if known else None, RuleOnStock(eve, stretch, "a_share"), ACCOUNT, D(shares), day)
    return told and (told.code, told.day, told.sessions, told.places)


OUT_EARLY, OUT_IN_TIME = [HELD, sold("s", "2026-03-04", 1000, "10.3")], [HELD, sold("s", "2026-03-09", 1000, "9.35")]
WAITS = {**R2, "cooldown_days": 6}


@pytest.mark.parametrize("day, spec, trades, shares, expected", [
    ("2026-03-05", R2, [], 100, None), ("2026-03-03", R2, [], 100, ("no_signal", None, None, ())), ("2026-03-10", R2, [], 100, ("no_signal", "2026-03-04", 4, ())),
    ("2026-03-05", R2, [HELD], 100, ("adding", None, None, ())), ("2026-03-09", R2, [HELD], 100, ("asks_sale", "2026-03-06", None, ())),
    ("2026-03-16", R1, [HELD], 100, ("asks_sale", "2026-03-06", None, ())),
    # The rule bought on 03-18 without him, after the close of 03-17. Three sessions are in time.
    ("2026-03-20", R2, OUT_IN_TIME, 100, None), ("2026-03-23", R2, OUT_IN_TIME, 100, ("late", "2026-03-18", 3, ())),
    # He sold early what the rule still holds: 1,000 come back, one more does not.
    ("2026-03-05", R2, OUT_EARLY, 1000, None), ("2026-03-05", R2, OUT_EARLY, 1001, ("adding", None, None, ())),
    # The rule sells at the open of 03-09, before he can buy. On 03-04 it was not free, and nothing keeps it from buying since.
    ("2026-03-09", R2, OUT_EARLY, 1000, ("sold_since", "2026-03-04", 3, ())), ("2026-03-09", WAITS, OUT_EARLY, 1000, ("cooldown", "2026-03-09", 0, ())),
    ("2026-03-18", WAITS, OUT_IN_TIME, 100, None),
    ("2026-03-18", {**R2, "cooldown_days": 8}, OUT_IN_TIME, 100, ("cooldown", "2026-03-09", 7, ())),
    # Without an entry condition the rule asks for nothing; it says when it would sell at once.
    ("2026-03-09", R1, [], 100, ("exit_true", "2026-03-06", None, (0,))), ("2026-03-10", R1, [], 100, None),
    # Before it begins it says nothing.
    ("2026-02-27", R2, [], 100, None)])
def test_what_the_rule_says_to_a_purchase(day, spec, trades, shares, expected):
    assert to_a_purchase(day, course(("2026-03-02", spec)), trades, shares) == expected


def test_a_purchase_after_a_split_and_after_the_end():
    """He sold 1,000 before the split, which are 2,000 for the rule since."""
    market, stretch = market_of(C, ONE_FOR_ONE), course(("2026-04-02", rule(compare(CLOSE, ">", 100), compare(CLOSE, "<", 1))))
    trades, splits = [bought("a", "2026-04-01", 1000, "20.00"), sold("s", "2026-04-02", 1000, "20.2")], [("2026-04-08", 2)]
    assert to_a_purchase("2026-04-10", stretch, trades, 2000, market, splits) is None
    assert to_a_purchase("2026-04-10", stretch, trades, 2100, market, splits)[0] == "no_signal"
    ended = course(("2026-03-02", R2), until="2026-03-10")
    assert to_a_purchase("2026-03-10", ended)[0] == "no_signal" and to_a_purchase("2026-03-11", ended) is None


# -- both ways -------------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("seed", range(4))
def test_one_version_from_the_first_day_is_the_plain_rule(seed, monkeypatch):
    """But for how the sales in time went on, which a plain rule does not say and which can divide a row."""
    stocks = [(stock.market, stock.rule, paper) for stock, paper in cases(f"one version {seed}", markets=3, rules=3, owners=6)]
    said_more = [check_stock(market, course(("", spec)), paper, profiles()) for market, spec, paper in stocks]
    monkeypatch.setattr(judge, "_after_the_end", lambda paper, account, stock: ([], None))
    for (market, spec, paper), more in zip(stocks, said_more):
        plain = check_stock(market, spec, paper, profiles())
        assert plain.problem is None and check_stock(market, course(("", spec)), paper, profiles()) == plain
        assert all(row.held_on is None for row in plain.rows)
        for status in STATUSES:
            one, other = ([row for row in result.rows if row.status == status] for result in (plain, more))
            sums = [sum(row.difference or 0 for row in rows) for rows in (one, other)]
            assert len(one) <= len(other) and abs(sums[0] - sums[1]) <= D("0.02") * len(other)
        assert (plain.verdicts, plain.holding, plain.not_bought) == (more.verdicts, more.holding, more.not_bought)


@pytest.mark.parametrize("seed", range(4))
def test_the_same_rule_again_changes_nothing(seed):
    """A version with the same text takes the shares over like any other: from the same price and the same highest price, through dividends,
    splits and halts, every sale stays the same."""
    dice, sales = random.Random(f"the same again {seed}"), 0
    for number in range(4):
        kind = dice.choice(tuple(KINDS))
        market = a_market(dice, kind, 150, off_ticks=number == 0)
        spec = {**a_rule(dice, market), "trailing_pct": 9, "stop_pct": 7}
        plain = RuleOnStock(market, spec, market_word(kind))
        middle = dice.randint(20, 130)
        twice = RuleOnStock(market, course(("", spec), (plain.days[middle], spec)), market_word(kind))
        for at in range(max(middle - 40, 0), middle + 2):
            for more in ({}, {"at_open": True}):
                one, other = (stock.follow(at, plain.closes[at], **more) for stock in (plain, twice))
                assert one == other or isinstance(one, NoPurchase) and isinstance(other, NoPurchase)
                sales += isinstance(one, Asked) and one.decided > plain.days[min(middle, plain.last)]
    assert sales > 5


def obeys(dice, stock, first, rounds):
    """What each evening asks for, done at the next open. ``rounds``: the rule buys too, and he buys and sells with it. Otherwise he holds some
    before it begins and buys more when he likes."""
    owner, asked, at, rested = Owner(dice, stock), [], first, 0

    def buys(bar, price=None):
        shares = D(dice.choice([200, 700, 1300]))
        owner.buy(bar, shares, price)
        sale = stock.follow(max(bar, first - 1), stock.closes[first - 1] if bar < first else owner.buys[-1].price)
        if sale is not None and sale.day is not None:
            open_ = max(stock.place[sale.day], stock.place[sale.decided] + 1)
            if open_ <= stock.last:
                asked.append((open_, stock.place[sale.day], sale.price if sale.day == stock.days[open_] else stock.opens[open_], shares * stock.shares_now(bar)))
                return open_
        return stock.last + 1
    if rounds:
        while at < stock.last:
            if stock.entry[at] and at >= rested + stock.rests_at(at) and not isinstance(stock.follow(at + 1, stock.opens[at + 1], at_open=True), NoPurchase):
                rested = buys(at + 1, stock.pays(at + 1))
                at = rested
            else:
                at += 1
    else:
        for bar in sorted([first - dice.randint(1, 9) for _ in range(dice.randint(0, 3))] + dice.sample(range(first, stock.last), 5)):
            buys(bar)
    # Shares the rule sells in one order are one sale of his; what it sold the day before, at a level, is another one and comes first.
    for open_, day, price in sorted({entry[:3] for entry in asked}):
        owner.sell(open_, sum(entry[3] for entry in asked if entry[:3] == (open_, day, price)), price)
    return owner


@pytest.mark.parametrize("seed", range(6))
@pytest.mark.parametrize("rounds", [False, True])
def test_whoever_sells_at_the_next_open_departs_from_nothing(seed, rounds):
    dice, seen = random.Random(f"obeys {seed} {rounds}"), Counter()
    both = [{**rule(compare(CLOSE, ">", sma(n)), compare(CLOSE, "<=", sma(n))), "cooldown_days": wait} for n, wait in ((10, 0), (20, 0), (20, 3), (5, 1))]
    alone = [*EXITS_ONLY.values(), rule(stop_pct=5, trailing_pct=7), rule(None, compare(CLOSE, "<", sma(10)), max_hold_days=15)]
    for _ in range(8):
        kind = dice.choice(tuple(KINDS))
        market = a_market(dice, kind, 160)
        days = market.raw.index.strftime("%Y-%m-%d").tolist()
        first = dice.randint(40, 80)
        begins = sorted({first, *(dice.randint(first + 5, len(days) - 5) for _ in range(dice.randint(0, 3)))})
        stock = RuleOnStock(market, course(*((days[at], dice.choice(both if rounds else alone)) for at in begins)), market_word(kind))
        for _ in range(4):
            owner = obeys(dice, stock, first, rounds)
            if not owner.buys:
                continue
            result = check_stock(market, stock.course, taken_over(booked(stock, owner), ["A"], days[first], market), profiles())
            assert result.problem is None and result.bought == result.not_bought == (), (result.problem, result.bought, result.not_bought)
            for row in result.rows:
                assert row.status in ("on_time", "due"), (row, stock.course)
                assert row.asked.reason in ("stop", "target", "trailing") or row.difference == 0, (row, stock.course)
                seen[row.status, row.asked.reason in ("stop", "target", "trailing")] += 1
    assert seen["on_time", False] > 20 and (rounds or seen["on_time", True] > 20), seen


def under_versions(seed, markets, courses, owners, count=160):
    """(stock, paper, stretch) of random owners. Some held shares when the rule began, and he changes it up to three times."""
    dice = random.Random(seed)
    for _ in range(markets):
        kind = dice.choice(tuple(KINDS))
        market = a_market(dice, kind, count, off_ticks=dice.random() < 0.2)
        for _ in range(courses):
            days = market.raw.index.strftime("%Y-%m-%d").tolist()
            first = dice.randint(30, len(days) - 60)
            begins = sorted({first, *(dice.randint(first + 1, len(days) - 2) for _ in range(dice.choice([0, 1, 1, 2, 3])))})
            until = days[dice.randint(begins[-1], len(days) - 1)] if dice.random() < 0.4 else None
            stretch = Stretch(tuple(Step(days[at], a_rule(dice, market)) for at in begins), until)
            stock = RuleOnStock(market, stretch, market_word(kind))
            for number in range(owners):
                owner = an_owner(dice, stock, HABITS[number % len(HABITS)], first=max(first - dice.choice([0, 1, 1, 8, 25]), 0))
                yield stock, booked(stock, owner), stretch


@pytest.mark.parametrize("seed", range(16))
def test_both_ways_agree_under_any_versions(seed):
    """2,400 owners: money, words, dividends and tax, as for a plain rule."""
    seen, owners = Counter(), 0
    for stock, paper, stretch in under_versions(f"versions {seed}", markets=5, courses=3, owners=10):
        first = stretch.steps[0].first
        own = taken_over(paper, ["A"], first, stock.market)
        result = check_stock(stock.market, stretch, own, profiles())
        assert result.problem is None, (result.problem, stock.market.ticker, stretch, paper)
        assert not result.refused and all(row.asked is None or row.asked.decided >= first for row in result.rows)
        assert result.last_day <= (stretch.until or "9999")
        assert all(trade.day <= result.last_day for trade in (*own.buys, *own.sales) if trade.id in result.verdicts)
        assert all(row.step == max(at for at, step in enumerate(stretch.steps) if step.first <= row.asked.decided) for row in result.rows if row.asked)
        owners += 1
        seen["ended"] += result.last_day < stock.beyond.raw.index[-1].strftime("%Y-%m-%d")
        seen.update(row.status for row in result.rows)
        seen.update("went on" if one.held_until else "open" for one in result.rows if one.status == "on_time" and one.counted)
        seen["bought again"] += any(row.held_until in {buy.day for buy in paper.buys} for row in result.rows)
        seen["parts"] += any(part.held_until for row in result.bought for part in row.parts)
        seen["taken"] += any(buy.taken for buy in own.buys)
        seen["changed"] += len(stretch.steps) > 1
    assert owners == 150 and {"early", "late", "missed", "on_time"} <= set(seen) and min(seen["taken"], seen["changed"], seen["ended"]) >= 20
    assert min(seen[name] for name in ("went on", "open", "bought again", "parts")) >= 5, seen


MISTAKES = {
    "every version starts anew": lambda patch: patch.setattr(_Followed, "_counted_from", _from_the_change),
    "the old levels stay": lambda patch: patch.setattr(_Followed, "_hand_over", lambda self, at: None),
    "a change wipes a request out": lambda patch: patch.setattr(path._Walker, "_stays_asked", lambda self, lot, at: False),
    "a sale in time is valued a session too early": lambda patch: patch.setattr(path, "HOLD_ON", 19),
    "the fee of buying again is forgotten": lambda patch: patch.setattr(path, "_HeldOn", _WithoutTheFee),
    "the cool-down of another version": lambda patch: patch.setattr(RuleOnStock, "rests_at", lambda self, at: self.rules[0].get("cooldown_days") or 0),
    "what he held is judged from its old price": lambda patch: patch.setattr(path, "_Walker", _WithTheOldPrice)}


def _from_the_change(self, reason, until, prices_of=None):
    return self.stock.closes[until if prices_of is None else prices_of]


class _WithoutTheFee(path._HeldOn):
    def __init__(self, at, half, fee=D(0)):
        super().__init__(at, half)


class _WithTheOldPrice(path._Walker):
    def _begin(self, at, buy, units):
        super()._begin(at, buy, units)
        lot = self.lots[-1]
        if buy.taken:
            self._ask(lot, self.stock.follow(at, self.stock.closes[at] * D("1.2")))


@pytest.mark.parametrize("mistake", MISTAKES)
def test_a_wrong_first_way_is_noticed_under_versions_too(mistake, monkeypatch):
    stocks = [(stock, taken_over(paper, ["A"], stretch.steps[0].first, stock.market), stretch)
              for stock, paper, stretch in under_versions("mistakes", markets=3, courses=3, owners=8)]

    def answers():
        for stock, paper, stretch in stocks:
            try:
                result = check_stock(stock.market, stretch, paper, profiles())
            except TypeError:                            # a level of a version that has none
                yield "noticed"
                continue
            # The reason of a purchase that was not asked for is worked out by the first way alone.
            bought_ = tuple(replace(row, why="", last_signal=None, sessions=None) for row in result.bought)
            yield "noticed" if result.problem else replace(result, bought=bought_)
    right = list(answers())
    MISTAKES[mistake](monkeypatch)
    now = list(answers())
    assert "noticed" not in right and all(one == other or other == "noticed" for one, other in zip(right, now)) and now.count("noticed") >= 3
