"""The worked examples G1 to G33 of the design with the figures printed there. ``checked`` asks both ways: when they do not agree there is no
answer at all. G16 is in test_papers.py."""
from decimal import Decimal

import pytest

from tests.rule_check.conftest import (
    A, A_LONG, A_PLUS, ABOVE, BEFORE_A, BELOW, C, CLOSE, HONG_KONG, LIMIT_DOWN, ONE_FOR_ONE, ONE_IN_CASH, OVER_THE_AVERAGE, R1, R2, TWO_STOPS, UPWARDS,
    VALLEY, VALLEY_AND_BACK, Y, beginning, bought, checked, compare, departed, market_of, rule, shown, sold, statuses, whole)

D = Decimal
SPLIT_IN_TWO = [("2026-04-08", 2)]
G1_BUY = bought("a", "2026-03-03", 1000, "10.10")
G1 = [G1_BUY, sold("s", "2026-03-12", 1000, "9.00", "9.50")]


def test_g1_a_late_sale():
    result = checked(market_of(A), R1, G1)
    row, = result.rows
    assert (row.status, row.sessions, row.day, row.sale_id, row.number, row.counted) == ("late", 3, "2026-03-09", "s", 1, True)
    assert shown(row.actual) == ("9000.00", "9.50", "0.00", "0.00", "8990.50")
    assert shown(row.rule) == ("9350.00", "9.77", "0.00", "0.00", "9340.23")
    assert row.difference == D("-349.73") == whole(result) == departed(result)
    asked = row.asked
    assert (asked.decided, asked.day, asked.price, asked.reason, asked.close, asked.conditions, asked.seen) == (
        "2026-03-06", "2026-03-09", D("9.35"), "signal", D("9.4"), (0,), ())
    assert (row.rule.day, row.actual.day, row.again) == ("2026-03-09", "2026-03-12", None)
    assert (result.verdicts, result.holding, result.last_day, result.last_close, result.checked) == ({"a": "none"}, (), "2026-03-13", D("9.1"), 1)


@pytest.mark.parametrize("bars, spec", [(A, R1), (BEFORE_A, R2)])
def test_g2_partial_sales_and_some_shares_bought_back(bars, spec):
    result = checked(market_of(bars), spec, [
        G1_BUY, bought("b", "2026-03-05", 500, "9.80"), sold("s1", "2026-03-05", 600, "9.75", "7.98"), sold("s2", "2026-03-10", 700, "9.10", "8.25")])
    in_time, missed = (next(row for row in result.rows if row.status == status) for status in ("on_time", "missed"))
    back = next(row for row in result.rows if row.again is not None)
    early = next(row for row in result.rows if row.status == "early" and row.again is None)
    assert shown(back.actual) == ("4875.00", "11.70", "0.00", "0.00", "4863.30") and shown(back.rule) == ("4900.00", "0.00", "0.00", "0.00", "4900.00")
    assert (back.again.by, back.again.event_id, back.again.day, back.again.price, back.again.fee) == ("own", "b", "2026-03-05", D("9.80"), D("5.05"))
    assert (back.asked, back.sessions, back.difference) == (None, None, D("-36.70"))       # he was back before the rule asked
    assert shown(early.actual)[-1] == "973.67" and shown(early.rule) == ("935.00", "0.98", "0.00", "0.00", "934.02") and early.difference == D("39.65")
    assert early.sessions == -2
    assert shown(in_time.actual)[-1] == "6361.75" and shown(in_time.rule)[-1] == "6538.16" and in_time.difference == D("-176.41")
    assert shown(missed.actual) == ("1820.00", "5.93", "0.00", "0.00", "1814.07") and shown(missed.rule)[-1] == "1868.05"
    assert missed.difference == D("-53.98") and missed.actual.day is None and missed.sessions == 4
    assert departed(result) == D("-51.03") and whole(result) == D("-227.44")
    assert result.verdicts == {"a": "none" if spec is R1 else "asked", "b": "back"}


def test_g3_bought_while_the_exit_condition_is_already_true():
    row, = checked(market_of(A), R1, [bought("a", "2026-03-10", 500, "9.20")]).rows
    assert (row.status, row.asked.decided, row.asked.day, row.asked.price, row.difference) == ("due", "2026-03-10", "2026-03-11", D("9.1"), D("0.00"))
    assert row.actual.net == row.rule.net == D("4542.67")


@pytest.mark.parametrize("levels, purchase, sale, expected", [
    # G4: 5 % under 10.00, reached on 03-06
    ({"stop_pct": 5}, ("2026-03-04", "10.00"), ("2026-03-13", "9.10"), ("late", "stop", "2026-03-06", "9.5", "9490.15", "9090.36", "-399.79")),
    # G5: 4 % over 10.00, reached on 03-04; he was a day earlier
    ({"target_pct": 4, "stop_pct": 20}, ("2026-03-02", "10.00"), ("2026-03-03", "10.10"),
     ("early", "target", "2026-03-04", "10.4", "10389.70", "10089.85", "-299.85")),
    # G6: 6 % under the high of 10.40 is 9.776, on the tick 9.77
    ({"trailing_pct": 6}, ("2026-03-03", "10.10"), None, ("missed", "trailing", "2026-03-05", "9.77", "9760.01", "9090.36", "-669.65"))])
def test_g4_g5_g6_a_stop_a_target_and_a_trailing_line(levels, purchase, sale, expected):
    trades = [bought("a", purchase[0], 1000, purchase[1])] + ([sold("s", sale[0], 1000, sale[1])] if sale else [])
    row, = checked(market_of(A), rule(**levels), trades).rows
    assert (row.status, row.asked.reason, row.asked.day, str(row.asked.price), str(row.rule.net), str(row.actual.net), str(row.difference)) == expected
    assert row.asked.decided == row.asked.day and row.asked.conditions == ()


def test_g7_decided_at_the_last_close():
    row, = checked(market_of(A), rule(max_hold_days=3), [bought("a", "2026-03-10", 1000, "9.20")]).rows
    assert (row.status, row.asked.decided, row.asked.day, row.asked.price, row.asked.reason) == ("due", "2026-03-13", None, None, "max_hold")
    assert (row.day, row.sessions, row.difference, row.rule) == ("2026-03-13", None, D("0.00"), row.actual)


def test_g8_limit_down_nobody_could_sell():
    bars = A[:5] + [("2026-03-09", *[8.46] * 4), ("2026-03-10", 8.2, 8.5, 8.0, 8.3), ("2026-03-11", 8.3, 8.6, 8.2, 8.5)]
    row, = checked(market_of(bars), R1, [G1_BUY, sold("s", "2026-03-10", 1000, "8.10")]).rows
    assert (row.status, row.asked.decided, row.asked.day, row.rule.net, row.actual.net) == ("on_time", "2026-03-06", "2026-03-10", D("8190.82"), D("8090.87"))
    assert row.difference == D("-99.95")


def test_g9_a_halt_is_no_session():
    market = market_of([row for row in A if row[0] != "2026-03-09"], sessions=[row[0] for row in A])
    row, = checked(market, R1, G1).rows
    assert (row.status, row.sessions, row.asked.day, row.rule.net, row.difference) == ("on_time", 2, "2026-03-10", D("9490.15"), D("-499.65"))


@pytest.mark.parametrize("most, decided, rule_side, difference", [
    (5, "2026-04-09", ("20400.00", "15.50", "1000.00", "200.00", "21184.50"), "1199.08"),       # G10: after the ex-date
    (2, "2026-04-03", ("20600.00", "15.66", "0.00", "0.00", "20584.34"), "1799.24")])           # G11: before it
def test_g10_g11_bonus_shares_and_a_dividend(most, decided, rule_side, difference):
    result = checked(market_of(C, ONE_FOR_ONE), rule(max_hold_days=most),
                     [bought("a", "2026-04-01", 1000, "20.00"), sold("s", "2026-04-16", 2000, "10.80")], SPLIT_IN_TWO)
    row, = result.rows
    assert (row.status, row.asked.decided, shown(row.rule), str(row.difference)) == ("late", decided, rule_side, difference)
    assert shown(row.actual) == ("21600.00", "16.42", "1000.00", "200.00", "22383.58")
    assert (row.rule.shares, row.actual.shares) == (2000 if most == 5 else 1000, 2000)


def test_g12_hong_kong():
    market = market_of(HONG_KONG, ticker="HKG:00700")
    row, = checked(market, rule(stop_pct=10), [bought("a", "2026-03-02", 100, 300, ticker="HKG:00700")]).rows
    assert (row.status, shown(row.rule)[-1], shown(row.actual)[-1], row.difference) == ("due", "26963.95", "27962.62", D("998.67"))


def test_g13_no_fee_recorded():
    result = checked(market_of(A), R1, [G1_BUY, sold("s", "2026-03-12", 1000, "9.00", "unknown")])
    row, = result.rows
    assert (row.difference, row.rule.fee, row.actual.fee, result.without_fees) == (D("-350.00"), None, None, (G1_BUY.account,))


# -- G14: re-entry, cool-down, not bought ----------------------------------------------------------------------------------------------

def test_g14_bought_again_at_the_signal():
    result = checked(market_of(A_PLUS), R2, [*G1, bought("b", "2026-03-18", 1000, "10.40")])
    assert (result.verdicts, whole(result), result.not_bought) == ({"a": "asked", "b": "asked"}, D("-349.73"), ())


def test_g14_during_the_cool_down():
    result = checked(market_of(A_PLUS), {**R2, "cooldown_days": 10}, [*G1, bought("b", "2026-03-18", 1000, "10.40")])
    row, = result.bought
    assert (row.why, result.verdicts["b"], row.cost, row.result, whole(result)) == ("cooldown", "not_asked", D("10405.10"), D("484.34"), D("134.61"))
    part, = row.parts
    assert (part.kind, part.event_id, part.day, shown(part.side)) == ("held", None, "2026-03-23", ("10900.00", "10.56", "0.00", "0.00", "10889.44"))
    assert (row.last_signal, row.sessions, row.rule) == (None, None, None)


def test_g14_not_bought():
    result = checked(market_of(A_PLUS), R2, G1)
    one, = result.not_bought
    assert (one.account, one.signal, one.day, one.price, one.sold, one.sold_price) == (G1_BUY.account, "2026-03-17", "2026-03-18", D("10.35"), None, None)
    assert round(one.change * 100, 2) == D("5.31") and one.conditions == (0,)
    assert whole(result) == D("-349.73")


def test_g14_without_a_signal():
    result = checked(market_of(A_PLUS), R2, [*G1, bought("b", "2026-03-13", 1000, "9.10")])
    row, = result.bought
    assert (row.why, row.last_signal, row.sessions, row.result, whole(result)) == ("no_signal", "2026-03-04", 7, D("1250.01"), D("900.28"))
    part, = row.parts
    assert (part.kind, part.day, shown(part.side)) == ("rule", "2026-03-18", ("10350.00", "5.10", "0.00", "0.00", "10355.10"))
    assert result.holding == ("b",)


def test_a_purchase_after_the_rule_has_sold_is_not_called_adding():
    """The condition was true while the rule held some; by the day of the purchase it had none, so holding some cannot be the reason."""
    result = checked(market_of(BEFORE_A), R2, [G1_BUY, bought("b", "2026-03-09", 500, "9.40")])
    row, = result.bought
    assert (row.why, row.last_signal, row.sessions) == ("sold_since", "2026-03-04", 3)
    assert result.rows[0].asked.day == "2026-03-09"
    before, = checked(market_of(BEFORE_A), R2, [G1_BUY, bought("b", "2026-03-06", 500, "9.40")]).bought
    assert (before.why, before.last_signal) == ("adding", None)


def test_g15_adding():
    result = checked(market_of(BEFORE_A), R2, [G1_BUY, bought("b", "2026-03-05", 500, "9.80"), sold("s", "2026-03-10", 1500, "9.10")])
    (row,), (extra,) = result.rows, result.bought
    assert (row.status, row.actual.net, row.difference) == ("on_time", D("9092.02"), D("-248.21"))
    assert (extra.why, extra.result, extra.parts[0].kind, extra.parts[0].event_id, extra.parts[0].side.net) == ("adding", D("-359.04"), "sold", "s", D("4546.01"))
    assert whole(result) == D("-607.25")


# -- beginnings ------------------------------------------------------------------------------------------------------------------------

def test_g17_a_beginning():
    row, = checked(market_of(A), R1, [beginning("2026-03-04", 300)]).rows
    assert (row.status, row.rule.net, row.actual.net, row.difference) == ("missed", D("2798.57"), D("2723.60"), D("-74.97"))
    assert (row.rule.tax, row.actual.tax) == (D("0.00"), D("0.00")), "no dividend was paid, so no tax is unknown"


@pytest.mark.parametrize("day, spec, code, levels", [
    ("2026-03-06", R1, "opening_true", {"day": "2026-03-06"}), ("2026-03-04", rule(None, BELOW, stop_pct=5), "opening_levels", {"levels": "stop"}),
    ("2026-03-04", rule(target_pct=5, max_hold_days=8, trailing_pct=3), "opening_levels", {"levels": "target,trailing,max_hold"})])
def test_g17_a_beginning_that_cannot_be_judged(day, spec, code, levels):
    result = checked(market_of(A), spec, [beginning(day, 300)])
    (buy, problem), = result.refused
    assert (buy.price, problem.code, dict(problem.values)) == (None, code, levels)
    assert result.rows == result.bought == result.holding == () and result.checked == 0


def test_g18_a_sale_after_the_last_bar():
    result = checked(market_of(A), R1, [G1_BUY, sold("s", "2026-03-16", 1000, "9.05")])
    row, = result.rows
    assert (row.status, row.actual.net, row.difference) == ("missed", D("9090.36"), D("-249.87"))
    (side, sale), = result.later
    assert (side, sale.id) == ("sell", "s")


# -- sold and bought again -------------------------------------------------------------------------------------------------------------

def test_g19_sold_and_bought_back_on_one_day():
    result = checked(market_of(UPWARDS), R1, [
        bought("a", "2026-03-02", 1000, "10.00"), sold("s", "2026-03-04", 1000, "10.50"), bought("b", "2026-03-04", 1000, "10.20")])
    row, = result.rows
    assert (row.status, row.again.by, shown(row.actual), row.rule.net, row.difference) == (
        "early", "own", ("10500.00", "15.46", "0.00", "0.00", "10484.54"), D("10200.00"), D("284.54"))
    assert result.holding == ("a",)


def test_g20_every_purchase_has_a_stop_of_its_own():
    result = checked(market_of(TWO_STOPS), rule(stop_pct=10), [
        bought("a", "2026-03-02", 1000, "8.00"), bought("b", "2026-03-05", 1000, "10.00"), sold("s", "2026-03-09", 1000, "9.00")])
    row, = result.rows
    assert (row.buy.id, row.status, row.difference, result.holding) == ("b", "on_time", D("0.00"), ("a",))


@pytest.mark.parametrize("purchases", [
    [bought("a", "2026-03-03", 500, "10.10"), bought("b", "2026-03-04", 500, "10.20")],
    [bought(f"a{number}", "2026-03-03", 100, "10.10") for number in range(10)]])
def test_g21_obeyed_with_several_purchases(purchases):
    result = checked(market_of(A), R1, [*purchases, sold("s", "2026-03-09", 1000, "9.35")])
    assert set(statuses(result)) == {"on_time"} and len(result.rows) == len(purchases)
    assert {row.difference for row in result.rows} == {D("0.00")}
    assert sum(row.actual.fee for row in result.rows) == D("9.77")


def test_g22_the_rule_buys_again():
    result = checked(market_of(VALLEY), OVER_THE_AVERAGE, [bought("a", "2026-03-05", 1000, "10.00")])
    row, = result.rows
    assert (row.status, row.again.by, row.again.event_id, row.again.day, row.again.price, row.again.fee) == ("missed", "rule", None, "2026-03-13", D("8.95"), D("5.09"))
    assert shown(row.actual) == ("8950.00", "0.00", "0.00", "0.00", "8950.00") and shown(row.rule) == ("9350.00", "14.86", "0.00", "0.00", "9335.14")
    assert (row.difference, row.sessions, result.holding) == (D("-385.14"), 4, ("a",))
    assert row.asked.seen[0][0] == "SMA 3" and row.asked.seen[0][1] == D("9.867")


def test_the_levels_of_the_rule_count_from_its_own_purchase():
    """4 % above his 10.10 is 10.50 and above the 10.35 the rule paid 10.77: the row has to say from where."""
    first, second = checked(market_of(A_PLUS), {**R2, "target_pct": 4}, [G1_BUY]).rows
    assert (first.own, first.again.day, first.again.price) == (None, "2026-03-18", D("10.35"))
    assert (second.asked.reason, second.asked.day, second.asked.price, second.own) == ("target", "2026-03-20", D("10.77"), ("2026-03-18", D("10.35")))


def test_g23_sold_at_its_second_exit():
    result = checked(market_of(VALLEY_AND_BACK), OVER_THE_AVERAGE, [bought("a", "2026-03-05", 1000, "10.00"), sold("s", "2026-03-23", 1000, "10.50")])
    assert [(row.number, row.status, str(row.difference)) for row in result.rows] == [(1, "missed", "-385.14"), (2, "on_time", "0.00")]


@pytest.mark.parametrize("sale, status", [([], "due"), ([sold("s", "2026-04-10", 1000, "19.30")], "on_time")])
def test_g24_a_dividend_still_held_or_sold_at_the_last_close(sale, status):
    row, = checked(market_of(Y, ONE_IN_CASH), rule(max_hold_days=3), [bought("a", "2026-04-01", 1000, "20.00"), *sale]).rows
    assert shown(row.actual) == ("19300.00", "14.84", "1000.00", "200.00", "20085.16")
    assert shown(row.rule) == ("19400.00", "14.89", "1000.00", "200.00", "20185.11")
    assert (row.status, row.difference) == (status, D("-99.95"))


def test_g25_bought_late():
    result = checked(market_of(A_LONG), R2, [G1_BUY, sold("s", "2026-03-09", 1000, "9.35"), bought("b", "2026-03-24", 1000, "11.00")])
    row, = result.bought
    assert (row.why, row.cost, row.result, row.sessions, row.parts, result.verdicts["b"]) == ("late", D("11005.11"), D("-650.01"), 4, (), "late")
    asked = row.rule
    assert (asked.signal, asked.conditions, asked.day, asked.price, asked.fee, asked.dividends, asked.cost) == (
        "2026-03-17", (0,), "2026-03-18", D("10.35"), D("5.10"), D("0.00"), D("10355.10"))
    assert result.not_bought == () and statuses(result) == ["on_time"] and result.rows[0].difference == D("0.00")


def test_g26_bought_before_the_signal():
    result = checked(market_of(A_PLUS), rule(ABOVE, stop_pct=20), [bought("a", "2026-03-13", 100, "9.10"), bought("b", "2026-03-18", 1000, "10.40")])
    row, = result.bought
    assert (result.verdicts, row.buy.id, row.result, row.parts[0].side.net) == ({"a": "not_asked", "b": "asked"}, "a", D("125.00"), D("1040.01"))


def test_g27_bonus_shares_and_a_dividend_between_sale_and_buy_back():
    result = checked(market_of(C, ONE_FOR_ONE), rule(max_hold_days=9), [
        bought("a", "2026-04-01", 1000, "20.00"), sold("s1", "2026-04-07", 1000, "20.60"), bought("b", "2026-04-09", 2000, "10.20")], [])
    early, due = result.rows
    assert (early.status, early.actual.net, early.rule.net, early.difference) == ("early", D("20579.04"), D("21400.00"), D("-820.96"))
    assert (due.status, due.actual.net, due.rule.net, due.difference, due.rule.tax) == ("due", D("21583.58"), D("21183.74"), D("399.84"), D("200.00"))
    assert whole(result) == D("-421.12")
    assert early.splits == due.splits == (("2026-04-08", D(2)),), "between the purchase and the end of each row"
    before, = checked(market_of(C, ONE_FOR_ONE), rule(max_hold_days=2), [bought("a", "2026-04-01", 1000, "20.00"), sold("s", "2026-04-07", 1000, "20.60")], []).rows
    assert before.splits == ()


def test_a_split_between_two_purchases_is_named():
    late, = checked(market_of(C, ONE_FOR_ONE), rule(compare(CLOSE, ">", 20.45), max_hold_days=30), [
        bought("a", "2026-04-01", 100, "20.00"), sold("s", "2026-04-02", 100, "20.20"), bought("b", "2026-04-13", 2000, "10.50")], []).bought[-1:]
    assert (late.why, late.rule.day, late.splits) == ("late", "2026-04-07", (("2026-04-08", D(2)),))
    alone, = checked(market_of(C, ONE_FOR_ONE), rule(compare(CLOSE, ">", 99)), [bought("a", "2026-04-07", 1000, "20.60")], SPLIT_IN_TWO).bought
    assert (alone.why, alone.splits) == ("no_signal", (("2026-04-08", D(2)),))


@pytest.mark.parametrize("day, price, difference", [("2026-03-06", "8.82", "1219.38"), ("2026-03-09", "7.94", "339.83")])
def test_g28_a_stop_at_limit_down(day, price, difference):
    row, = checked(market_of(LIMIT_DOWN), rule(stop_pct=8), [bought("a", "2026-03-04", 1000, "10.00"), sold("s", day, 1000, price)]).rows
    assert (row.asked.decided, row.asked.day, row.asked.price, row.asked.reason) == ("2026-03-06", "2026-03-10", D("7.6"), "stop")
    assert (row.status, str(row.difference)) == ("on_time", difference)


def test_g29_held_on_and_the_rule_back():
    result = checked(market_of(A_PLUS), R2, [G1_BUY])
    row, = result.rows
    assert (row.status, row.again.by, row.sessions, row.difference, result.holding) == ("missed", "rule", 7, D("1014.87"), ("a",))
    then = checked(market_of(A_PLUS), R2, [G1_BUY, sold("s", "2026-03-20", 1000, "10.80")]).rows
    assert [(row.status, str(row.difference)) for row in then] == [("missed", "1014.87"), ("early", "-99.95")]
    assert (then[1].actual.net, then[1].rule.net, then[1].asked, then[1].rule.day) == (D("10789.49"), D("10889.44"), None, None)


def test_g30_a_beginning_with_a_dividend():
    row, = checked(market_of(Y, ONE_IN_CASH), rule(None, compare(CLOSE, "<", 19.45)), [beginning("2026-04-01", 1000)]).rows
    assert (shown(row.actual), shown(row.rule), row.difference) == (
        ("19300.00", "14.84", "1000.00", None, "20285.16"), ("19400.00", "14.89", "1000.00", None, "20385.11"), D("-99.95"))


def test_g31_bought_and_sold_on_one_day():
    market = market_of(HONG_KONG, ticker="HKG:00700")
    row, = checked(market, rule(stop_pct=10), [
        bought("a", "2026-03-02", 100, 300, ticker="HKG:00700"), sold("s", "2026-03-02", 100, 303, ticker="HKG:00700")]).rows
    assert (row.status, shown(row.actual)[1], row.rule.net, row.difference) == ("early", "41.16", D("26963.95"), D("3294.89"))


def test_g32_beside_a_beginning_that_is_not_judged():
    result = checked(market_of(BEFORE_A), {**R2, "stop_pct": 5}, [
        beginning("2026-03-02", 300), bought("b", "2026-03-04", 500, "10.20"), sold("s", "2026-03-10", 500, "9.10")])
    row, = result.rows
    assert (result.verdicts, result.refused[0][1].code) == ({"b": "unknown"}, "opening_levels")
    assert (row.asked.price, row.asked.day, row.rule.net, row.actual.net, row.difference, row.status) == (
        D("9.69"), "2026-03-06", D("4837.53"), D("4542.67"), D("-294.86"), "on_time")


def test_g33_out_and_back_within_three_sessions():
    result = checked(market_of(A_PLUS), rule(compare(CLOSE, ">", 9.05), BELOW), [G1_BUY])
    assert [(row.status, row.asked.day, str(row.asked.price), row.again.day, str(row.again.price), str(row.rule.net), str(row.difference)) for row in result.rows] == [
        ("brief", "2026-03-09", "9.35", "2026-03-10", "9.5", "9335.13", "164.87"), ("missed", "2026-03-11", "9.1", "2026-03-16", "9.3", "9085.27", "214.73")]
    assert result.holding == ("a",) and departed(result) == D("214.73") and whole(result) == D("379.60")
