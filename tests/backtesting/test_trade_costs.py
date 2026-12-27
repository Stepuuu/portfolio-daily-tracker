"""backtesting/broker/trade_costs.py: half the spread plus the push of the order's own size, worked by hand."""
from decimal import Decimal as D

import numpy as np
import pandas as pd
import pytest

from backtesting.broker import BrokerConfig
from backtesting.broker.trade_costs import FLOOR, MODELS, Usual, UsualDays, amounts, cost, largest, usual
from backtesting.contracts import CorporateAction, MarketData
from backtesting.run_record import fill_row
from backtesting.simulation import account_settings
from backtesting.strategies.base import Trade

CALM = Usual(D("0.020000"), D("100000000"), 20)          # moves 2 % a day, trades 100 million a day


@pytest.mark.parametrize("asked, spread, impact, rate, money", [
    (("buy", 10_000, "10.00"), "0.000500", "0.000632", "0.001132", "113.20"),
    (("buy", 100_000, "10.00"), "0.000500", "0.002000", "0.002500", "2500.00"),
    (("sell", 10_000, "9.20"), "0.000543", "0.000607", "0.001150", "105.80"),            # a stop at 9.20 that the day reached
    (("buy", 100, "1518.75"), "0.000100", "0.000779", "0.000879", "133.50")])
def test_the_examples(asked, spread, impact, rate, money):
    found = cost(*asked, "0.01", CALM)
    assert (found.spread, found.impact, found.rate, found.money) == (D(spread), D(impact), D(rate), D(money))
    assert sum(amounts(found, *asked[1:])) == found.money


def test_no_order_trades_beyond_the_price_limit():
    found = cost("buy", 10_000, "10.99", "0.01", CALM, limit="11.00")                    # one tick below it
    assert (found.rate, found.money) == (D("0.000909"), D("99.90"))
    assert amounts(found, 10_000, "10.99") == (D("50.00"), D("49.90")), "the spread first"
    assert cost("buy", 10_000, "11.00", "0.01", CALM, limit="11.00").money == 0
    assert cost("sell", 10_000, "9.00", "0.01", CALM, limit="9.00").money == 0
    assert cost("sell", 10_000, "9.01", "0.01", CALM, limit="9.00").rate == D("0.001109")


def test_two_halves_on_one_day_cost_what_the_whole_order_costs():
    first, second = cost("buy", 50_000, "10.00", "0.01", CALM), cost("buy", 50_000, "10.00", "0.01", CALM, already=50_000)
    assert (first.money, second.money) == (D("957.00"), D("1543.00"))
    assert first.money + second.money == cost("buy", 100_000, "10.00", "0.01", CALM).money


def test_a_stock_nobody_knows_costs_a_tenth_of_a_percent_more_than_its_spread():
    found = cost("buy", 10_000, "10.00", "0.01", None)
    assert (found.impact, found.money) == (D("0.001000"), D("150.00"))
    assert cost("buy", 100, "1518.75", "0.01", CALM).spread == FLOOR


def test_times_goes_over_both_parts():
    assert cost("buy", 10_000, "10.00", "0.01", CALM, times=0).money == 0
    assert cost("buy", 10_000, "10.00", "0.01", CALM, times=2).money == D("226.50"), "each rate has six places: 0.001000 and 0.001265"
    assert cost("buy", 10_000, "10.00", "0.01", CALM, times="0.5").money == D("56.60")


@pytest.mark.parametrize("wrong", [dict(side="hold"), dict(shares=0), dict(already=-1)])
def test_an_order_that_is_none_is_refused(wrong):
    asked = {"side": "buy", "shares": 100, "already": 0, **wrong}
    with pytest.raises(ValueError):
        cost(asked["side"], asked["shares"], "10.00", "0.01", CALM, already=asked["already"])


def test_the_usual_day():
    swing = usual(["10", "10.2", "10", "10.2", "10", "10.2"], ["10", "10", "10.2", "10", "10.2", "10"], [5, 1, 4, 2, 3, 6])
    assert swing == Usual(D("0.018115"), D("3.5"), 6)
    assert usual([1, 2], [1, 1], [1, 1]) is None
    with pytest.raises(ValueError):
        usual([1] * 6, [1] * 5, [1] * 6)
    with pytest.raises(ValueError):
        usual([1] * 6, [1] * 6, [1] * 5 + [0])


def test_from_which_capital_on_nothing_is_left():
    assert round(largest(100_000, "0.190", "0.110", 0, 2_600, 3_470), -4) == 1_310_000
    assert largest(100_000, "0.05", "0.04", "0.06", 10, 10) is None, "behind already without costs"
    assert largest(100_000, "0.19", "0.18", 0, 10, 0) == D("Infinity"), "the size does not matter"


# ---- UsualDays ------------------------------------------------------------------------------------------------------------------- #

def market(closes, volume=1000.0, amount=None, actions=(), start="2024-03-01", days=None):
    index = pd.bdate_range(start, periods=len(closes)) if days is None else pd.DatetimeIndex(days)
    frame = pd.DataFrame({name: np.array(closes, dtype=float) for name in ("open", "high", "low", "close")}, index=index)
    frame["high"] += 0.01                                # traded: a day of one price without volume is a halt
    frame["volume"] = volume
    if amount is not None:
        frame["amount"] = amount
    return MarketData.build("SHA:600000", frame, actions)


def day(number, start="2024-03-01"):
    return pd.bdate_range(start, periods=number + 1)[-1].strftime("%Y-%m-%d")


def test_only_days_before_the_fill_count_and_the_first_bar_is_none_of_them():
    closes = [10 + n / 10 for n in range(30)]
    known = UsualDays(market(closes))
    assert known.on(day(5)) is None, "four days have a close before them"
    assert known.on(day(6)) == usual(closes[1:6], closes[:5], [close * 1000 for close in closes[1:6]])
    assert known.on(day(25)) == usual(closes[5:25], closes[4:24], [D(str(close)) * 1000 for close in closes[5:25]])
    assert known.on(day(25)).days == 20 and known.on(day(25)) is known.on(day(25)), "remembered"
    other = UsualDays(market(closes[:25] + [99.0] * 5))
    assert other.on(day(25)) == known.on(day(25)), "nothing of the day of the fill or later"
    assert known.on("2024-02-01") is None and known.on(day(0)) is None


def test_a_dividend_is_no_move_and_the_exchanges_reference_price_counts():
    paid = CorporateAction(ex_date=day(10), cash=1.0)
    flat = UsualDays(market([10.0] * 10 + [9.0] * 10, actions=[paid]))
    assert flat.on(day(20)).move == 0
    assert UsualDays(market([10.0] * 10 + [9.0] * 10)).on(day(20)).move == usual([9.0] * 19, [10.0] + [9.0] * 18, [1] * 19).move


def test_the_amount_counts_where_there_is_one():
    amount = [np.nan if n % 2 else 5000.0 for n in range(12)]
    assert UsualDays(market([10.0] * 12, amount=amount)).on(day(11)).turnover == usual([1] * 10, [1] * 10, [10000, 5000] * 5).turnover == 7500
    assert UsualDays(market([10.0] * 12, amount=0.0)).on(day(11)).turnover == 10000
    assert UsualDays(market([10.0] * 12, volume=0.0)).on(day(11)) is None, "no volume and no amount: nobody knows"


def test_days_long_ago_say_nothing():
    days = [day(n) for n in range(10)]                    # the last one is 2024-03-14
    known = UsualDays(market([10.0] * 11, days=[*days, "2024-04-30"]))
    assert known.on("2024-04-13") is not None and known.on("2024-04-14") is None, "30 and 31 calendar days"
    assert known.on("2024-04-30") is None


# ---- where the model is written down ----------------------------------------------------------------------------------------------- #

def test_a_run_that_names_no_model_is_written_down_as_before():
    assert MODELS == ("fixed", "size", "none") and BrokerConfig().cost_model == "fixed"
    usual_ones = BrokerConfig().settings()
    assert usual_ones == BrokerConfig(cost_model="fixed").settings() == account_settings(BrokerConfig())
    assert not {"cost_model", "cost_times", "fee_schedule"} & set(usual_ones) and usual_ones["slippage_pct"] == 0.0002
    assert BrokerConfig(cost_model="size", cost_times=2).settings() == {**usual_ones, "cost_model": "size", "cost_times": 2}
    assert BrokerConfig(**BrokerConfig(cost_model="size").settings()).cost_model == "size", "as a child process makes it"
    for wrong in (dict(cost_model="big"), dict(cost_times=-1), dict(cost_times=float("nan")), dict(cost_times="2")):
        with pytest.raises(ValueError):
            BrokerConfig(**wrong)


def test_a_fill_has_the_two_costs_only_when_there_are_some():
    trade = Trade("t1", "o1", "A", "buy", 100, 10.0, 5.0, "2024-03-01", basis=10.0)
    row = fill_row(1, trade, "2024-03-01")
    assert not {"spread_cost", "impact_cost"} & set(row)
    trade.spread_cost, trade.impact_cost = D("0.50"), D("0.00")
    assert fill_row(1, trade, "2024-03-01") == {**row, "spread_cost": 0.5, "impact_cost": 0.0}
