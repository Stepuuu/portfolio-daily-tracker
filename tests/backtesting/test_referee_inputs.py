"""The referee (analyzer/referee.py) and what it is given: it shares no code with the engine, measures against what the caller asked for, and
says aloud what it could not check. And random runs: correct ones, and the same with one random error."""
import ast
import sys
from collections import Counter
from pathlib import Path

import pandas as pd
import pytest

from backtesting.analyzer import referee, referee_rules
from backtesting.contracts import CorporateAction, InstrumentFacts
from tests.backtesting.damage import WITHOUT_EFFECT, unnoticed
from tests.backtesting.random_records import random_case
from tests.backtesting.records import CN2024, Rules, buy, copy_of, make_market, make_record, schedule, sell

V = 10_000_000
FREE = schedule(Rules())


def codes(record, market, **more):
    report = referee.check(record, market, **{"schedule": FREE, **more})
    return [problem["code"] for problem in report.problems], [row["code"] for row in report.unchecked]


# ------------------------------------------------------------------ independence

@pytest.mark.parametrize("name", ["referee", "referee_rules", "referee_signals"])
def test_it_shares_no_code_with_the_engine(name):
    """The standard library, numpy, the types of contracts.py and the other two files, nothing else: no import inside a function either."""
    tree = ast.parse((Path(referee.__file__).parent / f"{name}.py").read_text("utf8"))
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found |= {alias.name for alias in node.names}
        elif isinstance(node, ast.ImportFrom):
            assert not node.level
            found |= {f"{node.module}.{alias.name}" if node.module == "backtesting.analyzer" else node.module for alias in node.names}
        assert not (isinstance(node, ast.Name) and node.id in ("__import__", "eval", "exec"))
    allowed = {"numpy", "backtesting.contracts", "backtesting.analyzer.referee_rules", "backtesting.analyzer.referee_signals"}
    assert {item for item in found if item.split(".")[0] not in sys.stdlib_module_names} <= allowed, found


def test_the_facts_it_shares_are_files_of_numbers():
    text = (Path(referee_rules.__file__)).read_text("utf8")
    used = {part.split('"')[0] for part in text.split('BROKER_FILES / "')[1:]}
    assert used == {"fee_schedules.json", "cash_rates.json", "instrument_lists.json"}


# ------------------------------------------------------------------ what the caller asked for

DAYS = {"2024-03-04": [10, 10.2, 9.9, 10, V], "2024-03-05": [10, 10.3, 9.9, 10.2, V], "2024-03-06": [10.2, 10.4, 10.1, 10.3, V], "2024-03-07": [10.3, 10.6, 10.2, 10.5, V]}
ORDERS = [buy("a", "2024-03-04", 1000), sell("b", "2024-03-06", 400)]


def simple(ticker="SHA:600000", rules=Rules(), **settings):
    market = make_market(ticker, DAYS)
    return market, make_record(market, ORDERS, rules=rules, **settings)


def test_the_settings_are_those_asked_for():
    market, record = simple(cash_rate=0.03)
    assert codes(record, market, config=record["config"], capital=100000) == ([], [])
    assert codes(record, market, config={**record["config"], "slippage_pct": 0.001})[0][0] == "config"
    assert codes(record, market, capital=200000)[0][0] == "config"
    lacking = copy_of(record)
    del lacking["config"]["dividend_tax"]
    assert codes(lacking, market, config=record["config"])[0][0] == "config"


def test_the_prices_are_the_callers_own():
    """A child process that ran on other prices than its parent holds is found out."""
    market, record = simple()
    other = make_market("SHA:600000", {**DAYS, "2024-03-05": [10.5, 10.6, 10.4, 10.5, V]})
    assert codes(record, other)[0]
    assert codes(record, make_market("SHA:600004", DAYS))[0][0] == "data"
    assert codes(record, make_market("SHA:600000", {day: bar for day, bar in DAYS.items() if day != "2024-03-06"}))[0][0] == "sessions"
    assert codes(record, {"SHA:600004": market})[0] == ["data"]
    assert codes(record, {"SHA:600000": market, "SHA:600004": make_market("SHA:600004", DAYS)}) == ([], [])


def test_factors_that_do_not_belong_to_the_events_are_found():
    market = make_market("SHA:600000", {**DAYS, "2024-03-07": [9.3, 9.6, 9.2, 9.5, V]}, [CorporateAction("2024-03-07", cash=1.0)])
    record = make_record(market, ORDERS)
    assert codes(record, market) == ([], [])
    for name in ("factors", "share_factors", "reference"):
        changed = market.cut("2024-03-07")
        setattr(changed, name, getattr(market, name) * pd.Series([1, 1, 1, 1.001], index=market.raw.index))
        assert codes(record, changed)[0][0] == "data"


def test_the_real_fee_table():
    """Without a table the application's own is read: a purchase of 1000 at 10.00 and a sale of 400 at 10.30 in March 2024."""
    market, record = simple(rules=Rules(fees=CN2024), commission_buy=0.00025, commission_sell=0.00025, min_commission=5.0)
    assert codes(record, market, schedule=None) == ([], [])
    assert record["fills"][0]["fees"] == {"commission": 5.0, "transfer_fee": 0.1} and record["fills"][1]["fees"] == {
        "commission": 5.0, "transfer_fee": 0.04, "stamp_duty": 2.06}
    record["fills"][1]["fees"]["stamp_duty"] = 4.12                # the rate until August 2023
    assert codes(record, market, schedule=None)[0][0] == "fees"


def test_interest_from_a_dated_table():
    """1 % until the 6th, 2 % after: one night each on the cash that is left."""
    market, record = simple()
    rates = {"CNY": [("2020-01-01", 0.01), ("2024-03-06", 0.02)]}
    paid = copy_of(record)
    paid["config"]["cash_rate"] = "market"
    first = 100000 * 0.01 / 365                            # from the close of the 4th
    second = (90000 + first) * 0.01 / 365
    third = (90000 + first + second) * 0.02 / 365          # the rate of the 6th
    paid["interest"] = [[day, amount] for day, amount in zip(record["dates"], (first, second, third))]
    for row, so_far in zip(paid["equity"][1:], (first, first + second, first + second + third)):
        row["cash"] += so_far
        row["total"] += so_far
    paid["final_value"] += first + second + third
    assert codes(paid, market, cash_rates=rates) == ([], [])
    assert codes(paid, market, cash_rates=lambda currency, day: 0.01 if day < "2024-03-06" else 0.02) == ([], [])
    assert codes(paid, market, cash_rates={"CNY": [("2020-01-01", 0.01)]})[0][0] == "interest"


# ------------------------------------------------------------------ what it cannot say, it says

def test_an_unknown_rate_is_not_passed_over():
    market, record = simple()
    record["config"]["cash_rate"] = "market"
    problems, unchecked = codes(record, market, cash_rates={"USD": [("2020-01-01", 0.05)]})
    assert not problems and unchecked == ["cash_rates"]


def test_two_currencies_in_one_account_are_not_passed_over():
    market, record = simple()
    assert codes(record, {"SHA:600000": market, "US:TEST": make_market("US:TEST", DAYS)}) == ([], ["currencies"])


def test_a_bar_beyond_the_limits_is_named_when_a_purchase_waits_for_it():
    """The price rose by 20 % on a board with 10 %: another limit held on that day than the code tells, so nothing can be said about it."""
    bars = {**DAYS, "2024-03-05": [12, 12, 12, 12, V], "2024-03-06": [12, 12.2, 11.8, 12, V], "2024-03-07": [12, 12.2, 11.9, 12, V]}
    market = make_market("SHA:600000", bars)
    record = make_record(market, [buy("a", "2024-03-04", 1000)])
    assert codes(record, market) == ([], [])                       # it did fill: every price of the bar is possible
    missed = make_record(market, [])
    row = {**record["orders"][0], "status": "expired", "reason": "limit_up"}
    missed["orders"] = [row]
    problems, unchecked = codes(missed, market)
    assert (problems, unchecked) == ([], ["limit_doubted"])


def test_a_reverse_split_of_several_purchases_with_tax_is_named():
    bars = {**DAYS, "2024-03-07": [103, 106, 102, 105, V]}
    market = make_market("SHA:600000", bars, [CorporateAction("2024-03-07", share_ratio=-0.9, reference_factor=10.0)])
    record = make_record(market, [buy("a", "2024-03-04", 1000)], dividend_tax="rule")
    assert codes(record, market) == ([], [])
    two = make_record(make_market("SHA:600000", bars, [CorporateAction("2024-03-07", share_ratio=-0.9, reference_factor=10.0)]),
                      [buy("a", "2024-03-04", 1000), buy("b", "2024-03-05", 1000)], rules=Rules(tax="none"))
    two["config"]["dividend_tax"] = "rule"                         # no dividend was paid, so the numbers are the same
    assert codes(two, market) == ([], ["reverse_split_lots"])


def test_a_withdrawal_without_its_day_is_named():
    market = make_market("SHA:600000", DAYS)
    record = make_record(market, [buy("a", "2024-03-04", 1000), {**sell("goal", "2024-03-05", None, "limit", 10.55)}])
    record["fills"] = [fill for fill in record["fills"] if fill["order_id"] != "goal"]
    order = next(row for row in record["orders"] if row["id"] == "goal")
    order.update(status="cancelled", reason="cancelled", changes=[])
    problems, unchecked = codes(record, market)
    assert "cancelled_when" in unchecked


def test_a_fund_the_lists_do_not_name_is_named():
    """Its ticks are smaller than those of a share: 18.03 cannot be judged."""
    market = make_market("HKG:09999", {day: [18.02, 18.2, 17.9, 18.03, V] for day in DAYS}, facts=InstrumentFacts(lot=100, lot_source="exchange", stamp_exempt=True))
    record = make_record(market, [buy("a", "2024-03-04", 1000)], rules=Rules(same_day=True, tick="0.01", tax="flat"), slippage_pct=0.0005)
    assert record["fills"][0]["price"] == 18.03
    assert codes(record, market) == ([], ["hk_fund_tick"])


def test_a_record_that_is_none_is_a_problem_not_a_crash():
    market, record = simple()
    for damage in (lambda r: r.pop("equity"), lambda r: r["fills"][0].pop("price"), lambda r: r["dates"].reverse(), lambda r: r.update(version=7)):
        wrong = copy_of(record)
        damage(wrong)
        report = referee.check(wrong, market)
        assert [problem["code"] for problem in report.problems] == ["record"] and not report.ok and not report.clean


def test_a_run_without_an_order_is_checked_too():
    market = make_market("SHA:600000", DAYS)
    record = make_record(market, [], cash_rate=0.02)
    report = referee.check(record, market, schedule=FREE)
    assert report.clean and report.compared_days == 3 and report.fills == 0 and report.interest == pytest.approx(100000 * 0.02 * 3 / 365, abs=0.01)


# ------------------------------------------------------------------ random runs

@pytest.mark.parametrize("part", range(8))
def test_random_correct_runs_are_not_accused(part):
    """Events, halts, limits, partial fills, withdrawn orders, all markets and price modes (tools/backtest_proof.py takes thousands)."""
    done = Counter()
    for seed in range(1000 * part, 1000 * part + 25):
        market, rules, record = random_case(seed)
        report = referee.check(record, market, schedule=schedule(rules))
        assert not report.problems, (seed, record["price_mode"], report.problems[:2])
        done.update(fill["reason"] for fill in record["fills"])
    assert done["signal"] > 50 and done["stop"] + done["trailing"] > 5


@pytest.mark.parametrize("part", range(8))
def test_a_random_error_is_found_wherever_an_amount_depends_on_it(part):
    """Any changed price, share, fee, tax, day of payment, interest, balance, level that filled. What can go unnoticed is what an order that came
    to nothing had asked for, and the word for its end."""
    tried, missed = Counter(), []
    for seed in range(500 * part, 500 * part + 12):
        counted, lost = unnoticed(seed)
        tried += counted
        missed += lost
    assert sum(tried.values()) > 200 and not [item for item in missed if item[0] not in WITHOUT_EFFECT]
    assert len(missed) < 0.12 * sum(tried.values())


def test_a_fee_on_the_edge_of_a_unit_is_right_on_either_side_only_where_the_price_has_no_tick():
    """Hong Kong rounds the stamp duty up to the dollar: 3990 x 100.00000000000001 x 0.1 % is 399 or 400, whatever the last digit says."""
    table = {"commission_defaults": {}, "markets": {"hk": {"components": {"stamp_duty": {
        "sides": ["buy", "sell"], "applies_to": ["stock"], "rounding": "dollar_up", "rows": [{"from": "1990-01-01", "rate": "0.001"}]}}}}}
    days = {day: [100, 101, 99, 100, V] for day in DAYS}
    market = make_market("HKG:00005", days, facts=InstrumentFacts(lot=10, lot_source="exchange"))
    for mode, price, duty, found in (("real", 100.0, 399.0, []), ("real", 100.0, 400.0, ["fees"]), ("qfq", 100.0, 400.0, []), ("qfq", 100.0, 398.0, ["fees"]),
                                     ("qfq", 100.0, 401.0, ["fees"])):
        record = make_record(market, [buy("a", "2024-03-04", 3990)], capital=1_000_000, mode=mode,
                             rules=Rules(least=10, step=10, same_day=True, tax="flat", tick="0.05", fees=(("stamp_duty", ("buy", "sell"), "0.001"),)))
        assert codes(record, market, schedule=table) == ([], [])
        off = duty - record["fills"][0]["fees"]["stamp_duty"]
        record["fills"][0]["fees"]["stamp_duty"] = duty
        for row in record["equity"][1:]:
            row["cash"] -= off
            row["total"] -= off
        record["final_value"] -= off
        assert codes(record, market, schedule=table)[0][:1] == found, (mode, duty)


@pytest.mark.parametrize("seed, order, reason", [
    # Two sales of everything at one opening, on adjusted prices, then a purchase of an older order. The first took all, so the second was over; its level was
    # the low of the day to the last digit, and the referee, which leaves such an order open, expected it to sell the new shares on the next day.
    (7821479, "o5", "position_closed"),
    # A sale that had sold a part before an ex-date and was no whole lot after it: over, and not still waiting.
    (7944043, "o12", "odd_lot"),
    # A stop that sold a part at an opening, and holding that began after it at the same one: it goes on.
    (7946791, "o9", "volume_cap"),
    # Adjusted prices: a target sold everything at an open that was also the level of a waiting sale; the referee let that sale live, for the next holding.
    (9996695, "o9", "position_closed"),
    # A part of a sale was filled, and on the next day an event that changed nothing: the record need not repeat the quantity.
    (13005097, "o4", "cancelled"),
    # Three sales at one open: the oldest, an odd number of shares, has its turn before the others, while no odd number can be sold.
    (15025380, None, None),
    # Adjusted prices: a waiting sale at a level equal to the open at which everything was sold and bought again. The record says that it ended there.
    (15025653, None, None)])
def test_cases_that_only_tens_of_thousands_of_random_runs_have(seed, order, reason):
    market, rules, record = random_case(seed)
    assert order is None or [row["reason"] for row in record["orders"] if row["id"] == order] == [reason], "the seed gives another case now"
    assert referee.check(record, market, schedule=schedule(rules)).problems == []


def test_an_order_that_an_event_changed_without_a_word_is_noticed_after_it_was_filled_in_part():
    """Half of a sale was filled, then 10 shares became 20: the record must say that twice as many are still to sell."""
    market, rules, record = random_case(13005097)
    from backtesting.analyzer.referee import Work
    row = {"id": "a", "symbol": "US:TEST", "side": "sell", "type": "limit", "quantity": 1000, "level": 10.0, "changes": [], "not_before": None}
    judge, work = referee._Referee(record, market, None, None, schedule(rules), None, None), Work(row, 0)
    for filled, left, expected in ((400, 600, 0), (400, 1200, 1), (900, 100, 0), (900, 150, 1)):
        judge.report, judge._said, work.seen = referee.RefereeReport(), set(), (10.0, 1000, 0)
        work.filled, work.left = filled, left
        judge._compare_change(work, "2024-01-05")
        assert [problem["code"] for problem in judge.report.problems] == ["order_quantity"] * expected, (filled, left)
