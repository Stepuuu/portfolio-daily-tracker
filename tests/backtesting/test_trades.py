"""Round trips, distribution and costs of a run (analyzer/trades.py): the shared examples, hand values and the sum of the money."""
import math

import pytest

from backtesting.analyzer import trades
from backtesting.contracts import CorporateAction
from tests.backtesting.golden import golden
from tests.backtesting.records import CN2024, Rules, buy, copy_of, golden_record, make_market, make_record, market_data, sell
from tests.backtesting.random_records import random_case

LEDGERS = {case["id"]: case for case in golden()["ledgers"]}
US = Rules(least=1, step=1, same_day=True, tax="flat")


def bars(*rows, start=3, volume=1e7):
    """Days of June 2024 from (open, high, low, close) or one price for all four."""
    days = [f"2024-06-{day:02}" for day in (3, 4, 5, 6, 7, 11, 12, 13, 14, 17, 18, 19, 20, 21)]
    return {day: [*(row if isinstance(row, tuple) else (row,) * 4), volume] for day, row in zip(days, rows)}


@pytest.mark.parametrize("case", LEDGERS.values(), ids=LEDGERS)
def test_the_round_trips_of_the_shared_examples(case):
    record = golden_record(case)
    found = trades.trades_of(record, market_data(case))
    closed = [trade for trade in found if not trade["open"]]
    expected = case["expected"]["round_trips"]
    assert [trade["sell_date"] for trade in closed] == [trip["closed"] for trip in expected]
    for trade, trip in zip(closed, expected):
        assert trade["cost"] == pytest.approx(trip["cost"], abs=0.005) and trade["pnl"] == pytest.approx(trip["pnl"], abs=0.005)
        assert trade["return"] == pytest.approx(trip["return"], abs=1e-6) and trade["dividend_tax"] == pytest.approx(trip["dividend_tax"], abs=0.005)
        assert trade["dividends"] == pytest.approx(trip["dividends"] + trip["fraction_cash"], abs=0.005)
    assert abs(trades.unexplained(record, found)) <= 0.02


@pytest.mark.parametrize("seed", range(60))
def test_the_profit_of_all_trades_and_the_interest_is_the_whole_change_of_the_account(seed):
    market, _, record = random_case(seed)
    found = trades.trades_of(record, market)
    assert abs(trades.unexplained(record, found)) <= 0.02 + 0.005 * len(found)                    # each profit is rounded to the cent
    if any(fill["side"] == "sell" for fill in record["fills"]):
        assert found and found[-1]["running_total"] in (None, round(sum(trade["pnl"] for trade in found if not trade["open"]), 2))
    for trade in found:
        assert (trade["sell_date"] is None) == trade["open"] and trade["fills"] >= (1 if trade["open"] else 2 if trade["sell_quantity"] else 1)
        assert trade["mae"] <= 0 <= trade["mfe"] and trade["days"] >= 0


def test_a_trade_worked_out_by_hand():
    # 1,000 at 10.00 (fee 0.10), bonus 3 for 10 and 0.50 a share on the 6th, 1,300 sold at 8.00: fees 0.10 + 5.20, tax 20 % of 500.
    market = make_market("SHA:600000", bars(10, 10, 10, (7.4, 7.5, 7.0, 7.2), 8, 8), [CorporateAction("2024-06-06", cash=0.5, share_ratio=0.3)])
    record = make_record(market, [buy("a", "2024-06-03", 1000), sell("b", "2024-06-06")], capital=20000, rules=Rules(fees=CN2024), dividend_tax="rule")
    row, = trades.trades_of(record, market)
    assert (row["buy_date"], row["sell_date"], row["signal_date"], row["days"]) == ("2024-06-04", "2024-06-07", "2024-06-03", 3)
    assert (row["buy_quantity"], row["sell_quantity"], row["buy_price"], row["sell_price"]) == (1000, 1300, 10.0, 8.0)
    assert (row["cost"], row["dividends"], row["dividend_tax"], row["fees"]) == (10000.10, 500.0, 100.0, 0.10 + 0.10 + 5.20)
    assert row["pnl"] == round(10400 - 5.30 + 500 - 100 - 10000.10, 2) and row["return"] == round(row["pnl"] / 10000.10, 6)
    # The lowest price while it was held, 7.00 after the event, is 7.00 x 1.3 + 0.5 x growth: F = 10 / ((10 - 0.5) / 1.3) = 1.368421
    factor = 10 / (9.5 / 1.3)
    assert row["mae"] == pytest.approx(7.0 * factor / 10 - 1, abs=1e-6) and row["mfe"] == pytest.approx(8.0 * factor / 10 - 1, abs=1e-6)
    assert (row["exit_reason"], str(row["exit_reason_zh"]), row["open"], row["fills"]) == ("signal", "条件卖出", False, 2)


def test_only_prices_after_the_purchase_and_before_the_sale_count():
    # Bought at 9.00 inside a bar whose high (11) came nobody knows when; sold by the stop at 8.10 inside a bar that then fell to 7.
    market = make_market("US:TEST", bars(10, (10, 11, 8.9, 9.5), (9.4, 9.8, 7.0, 7.1), 7))
    record = make_record(market, [buy("a", "2024-06-03", 10, "limit", 9.0, stop_pct=10)], rules=US)
    row, = trades.trades_of(record, market)
    assert (row["sell_price"], row["mae"], row["mfe"]) == (8.1, -0.1, round(9.5 / 9 - 1, 6))
    # Sold at the open: nothing of that day counts but the price itself.
    record = make_record(market, [buy("a", "2024-06-03", 10), sell("b", "2024-06-04")], rules=US)
    row, = trades.trades_of(record, market)
    assert (row["buy_price"], row["sell_price"], row["mae"], row["mfe"]) == (10.0, 9.4, round(8.9 / 10 - 1, 6), 0.1)


def test_a_sale_in_parts_is_one_trade_and_a_second_purchase_starts_the_next():
    market = make_market("US:TEST", bars(10, 10, 12, 11, 9, 8, 8))
    record = make_record(market, [buy("a", "2024-06-03", 100), sell("b", "2024-06-04", 40), sell("c", "2024-06-05"), buy("d", "2024-06-06", 50)], rules=US)
    first, second = trades.trades_of(record, market)
    assert (first["sell_quantity"], first["sell_price"], first["pnl"], first["fills"]) == (100, round((40 * 12 + 60 * 11) / 100, 4), 140.0, 3)
    assert second["open"] and second["sell_date"] is None and second["pnl"] == -50.0 and second["running_total"] is None and second["exit_reason"] == "end_mark"


def test_the_flat_tax_of_other_markets_is_part_of_the_trade():
    market = make_market("US:TEST", bars(100, 100, 99, 99), [CorporateAction("2024-06-05", cash=1.0)])
    record = make_record(market, [buy("a", "2024-06-03", 10)], rules=US, dividend_tax="rule", dividend_tax_rate=0.1)
    row, = trades.trades_of(record, market)
    assert (row["dividends"], row["dividend_tax"], row["pnl"]) == (10.0, 1.0, -1.0) and trades.costs(record)["dividend_tax"] == 1.0


def test_a_position_that_a_reverse_split_leaves_without_a_share_is_over():
    market = make_market("US:TEST", bars(10, 10, 20, 20), [CorporateAction("2024-06-05", share_ratio=-0.5)])
    record = make_record(market, [buy("a", "2024-06-03", 1)], rules=US)
    row, = trades.trades_of(record, market)
    assert not row["open"] and row["sell_date"] == "2024-06-05" and row["pnl"] == 0.0 and row["sell_quantity"] == 0


def test_the_distribution_by_hand():
    market = make_market("US:TEST", bars(*[10] * 14))
    record = make_record(market, rules=US, capital=1000)
    # Each bought on its own day, with 1,000 to begin with; the account is worth what the trades before it left.
    earned_, dates, worth = [20, 10, -5, -5, 0, 3], [row["date"] for row in record["equity"]], 1000.0
    rows = []
    for at, earned in enumerate(earned_):
        rows.append({"open": at == 5, "return": earned / 100, "pnl": float(earned), "days": 9 if at == 0 else 1 if at == 5 else 2, "buy_date": dates[at + 1]})
        record["equity"][at]["total"] = worth
        worth += earned
    record["final_value"] = worth
    out = trades.trade_stats(record, rows)
    assert out["average"] == 0.04 and out["median"] == 0.0 and out["average_win"] == 0.15 and out["average_loss"] == -0.05
    assert out["payoff"] == 3.0 and out["profit_factor"] == 3.0 and out["average_days"] == 3.4
    assert out["without_best_1"] == pytest.approx(1023 / 1000 / 1.02 - 1, abs=1e-6)
    assert out["without_best_3"] == pytest.approx(1023 / 1000 / (1.02 * (1030 / 1020)) - 1, abs=1e-6), "the third best made nothing"
    assert sum(item["count"] for item in out["bins"]) == 5 and any(item["from"] == 0 for item in out["bins"])
    for item in out["bins"]:
        inside = sum(item["from"] - 1e-12 <= value < item["to"] - 1e-12 for value in (0.2, 0.1, -0.05, -0.05, 0.0))
        assert inside == item["count"], item
    nothing = trades.trade_stats(record, [])
    assert nothing["bins"] == [] and all(value is None for name, value in nothing.items() if name != "bins")


@pytest.mark.parametrize("part", [1.0, 0.4])
def test_without_the_best_trades_nobody_loses_more_than_everything(part):
    """TSLA, the 20-day average, ten years: +1,035.54 % in all and "-367.25 %" without the best three. The late trades are large because the early ones won:
    their money cannot be taken from the first capital."""
    gains = [0.5, -0.1, 0.8, -0.05, 1.2, -0.1, 0.9, 0.3, -0.2, 1.5]
    record, rows, worth = {"capital": 1000.0, "equity": []}, [], 1000.0
    for at, gain in enumerate(gains):
        record["equity"].append({"date": f"2024-06-{2 * at + 1:02}", "total": worth})
        rows.append({"open": False, "return": gain, "pnl": worth * part * gain, "cost": worth * part, "days": 1, "buy_date": f"2024-06-{2 * at + 2:02}"})
        worth *= 1 + part * gain
    record["final_value"] = worth
    out = trades.trade_stats(record, rows)
    left = math.prod(1 + part * gain for gain in sorted(gains)[:-3]) - 1
    assert out["without_best_3"] == pytest.approx(left, abs=1e-6) and left > -1
    assert trades.shares_at_entry(record, rows) == pytest.approx([part] * len(gains))


@pytest.mark.parametrize("returns", [[0.001], [-0.3, 0.9], [0.07, 0.07], [i / 1000 for i in range(-90, 91, 3)], [-0.999, 25.0]])
def test_every_trade_is_in_one_bin_and_zero_is_an_edge(returns):
    bins = trades._bins(sorted(returns))
    assert sum(item["count"] for item in bins) == len(returns) and len(bins) <= 27
    assert all(one["to"] == other["from"] for one, other in zip(bins, bins[1:])) and not any(item["from"] < 0 < item["to"] for item in bins)


def test_the_costs_by_hand():
    market = make_market("SHA:600000", bars(10, 10, 10.5, 11))
    record = make_record(market, [buy("a", "2024-06-03", 1000), sell("b", "2024-06-05")], capital=20000, rules=Rules(fees=CN2024),
                         commission_buy=0.0003, commission_sell=0.0003, min_commission=5.0, slippage_pct=0.002)
    out = trades.costs(record, [{"times": 0, "total_return": 0.05}], 0.0123456789)
    # Bought at 10.02 but the day's high was 10.00: clamped, no slippage. Sold at 11 - 0.022 -> 10.97, clamped to 11.00.
    assert out["slippage"] == 0.0 and out["commission"] == 10.0 and out["stamp_duty"] == 5.5 and out["other_fees"] == round(0.1 + 0.11, 2)
    assert out["total"] == 15.71 and out["share_of_gross"] == pytest.approx(15.71 / 1000) and out["break_even_slippage"] == 0.012346
    assert out["by_slippage"] == [{"times": 0, "total_return": 0.05}] and out["interest"] == out["dividends"] == 0.0
    market = make_market("SHA:600000", bars(10, (10, 10.5, 9.5, 10), (10, 10.5, 9.5, 10), (10, 10.5, 9.5, 10)))
    record = make_record(market, [buy("a", "2024-06-03", 1000), sell("b", "2024-06-05")], capital=20000, slippage_pct=0.002)
    out = trades.costs(record)
    assert out["slippage"] == 40.0 and out["share_of_gross"] is None and out["by_slippage"] is None               # 2 x 1,000 x 0.02; it lost


def test_what_is_read_is_not_changed():
    market, _, record = random_case(4)
    before = copy_of(record)
    trades.trade_stats(record, trades.trades_of(record, market)), trades.costs(record)
    assert record == before
