"""The look-ahead test (analyzer/lookahead.py): strategies that peek are found, honest ones are never accused, and the data before a
date is the same to the last bit."""
import numpy as np
import pandas as pd
import pytest

from backtesting.analyzer import lookahead
from backtesting.contracts import CorporateAction, MarketData
from tests.backtesting.random_records import random_case
from tests.backtesting.records import Rules, buy, make_record, sell

US = Rules(least=1, step=1, same_day=True, tax="flat")


def walk(seed, count=160):
    dice, days = np.random.default_rng(seed), pd.bdate_range("2023-01-02", periods=count)
    close = np.round(50 * np.cumprod(1 + dice.normal(0.0003, 0.018, count)), 2)
    open_ = np.round(np.r_[50.0, close[:-1]] * (1 + dice.normal(0, 0.004, count)), 2)
    raw = pd.DataFrame({"open": open_, "high": np.maximum(open_, close) + 0.1, "low": np.minimum(open_, close) - 0.1, "close": close,
                        "volume": np.round(1e7 * np.exp(dice.normal(0, 0.4, count)))}, index=days)
    actions = [CorporateAction(str(days[40].date()), cash=0.4), CorporateAction(str(days[90].date()), share_ratio=0.5)] if count > 90 else []
    return MarketData.build("US:TEST", raw, actions)


class View:
    """What a badly protected strategy could reach: all the prices, and where it is."""

    def __init__(self, market):
        self.close = (market.raw["close"] * market.factors).to_numpy()
        self.low = market.raw["low"].to_numpy()
        self.volume = market.raw["volume"].to_numpy()
        self.place = {str(day.date()): at for at, day in enumerate(market.raw.index)}

    def next(self, at, name="close"):
        values = getattr(self, name)
        return values[at + 1] if at + 1 < len(values) else float("nan")


def mean(view, at, span):
    return view.close[max(at - span + 1, 0):at + 1].mean()


# A strategy: (view, place of today, days since the purchase or None) -> "buy", "sell", a limit price, or None.
def crossing(view, at, held):
    return "buy" if held is None and mean(view, at, 5) > mean(view, at, 20) else "sell" if held is not None and mean(view, at, 5) < mean(view, at, 20) else None


def breakout(view, at, held):
    return "buy" if held is None and at >= 20 and view.close[at] >= view.close[at - 20:at + 1].max() else "sell" if held is not None and held >= 5 else None


def limit_below(view, at, held):
    return round(view.low[at] * 0.99, 2) if held is None else "sell" if held >= 3 else None


def quiet_days(view, at, held):
    return "buy" if held is None and view.volume[at] < view.volume[max(at - 10, 0):at + 1].mean() else "sell" if held is not None and held >= 4 else None


def only_if_tomorrow_rises(view, at, held):
    return "buy" if held is None and view.next(at) > view.close[at] else "sell" if held is not None and held >= 2 else None


def not_if_tomorrow_falls(view, at, held):
    """Honest on the day the data ends: a comparison with a missing price is false."""
    wanted = crossing(view, at, held)
    return None if wanted == "buy" and view.next(at) < view.close[at] else wanted


def stays_if_tomorrow_rises(view, at, held):
    return "buy" if held is None else "sell" if held >= 3 and not view.next(at) > view.close[at] else None


def below_the_mean_of_everything(view, at, held):
    return "buy" if held is None and view.close[at] < view.close.mean() else "sell" if held is not None and view.close[at] > view.close.mean() else None


def limit_at_tomorrows_low(view, at, held):
    low = view.next(at, "low")
    return (round(low, 2) if low == low else round(view.low[at], 2)) if held is None else "sell" if held >= 2 else None


def highest_of_the_centre(view, at, held):
    """A smoothed line that reaches five days into the future."""
    middle = view.close[max(at - 5, 0):at + 6].mean()
    return "buy" if held is None and view.close[at] < middle else "sell" if held is not None and view.close[at] > middle else None


HONEST = [crossing, breakout, limit_below, quiet_days]
CHEATS = [only_if_tomorrow_rises, not_if_tomorrow_falls, stays_if_tomorrow_rises, below_the_mean_of_everything, limit_at_tomorrows_low, highest_of_the_centre]


def run(strategy, market, mode="real"):
    view, bought = View(market), {}

    def decide(desk, day):
        at = view.place.get(day)
        if at is None:
            return
        if not desk.held:
            bought.pop("at", None)
        elif "at" not in bought:
            bought["at"] = at
        said = strategy(view, at, at - bought["at"] if "at" in bought else None)
        if said == "sell":
            desk.send(sell(f"s{day}", day))
        elif said is not None:
            level = {} if said == "buy" else {"kind": "limit", "level": float(said)}
            desk.send(buy(f"b{day}", day, 100, stop_pct=8, **level))
    return make_record(market, rules=US, decide=decide, mode=mode)


def found(strategy, market, seed):
    record = run(strategy, market)
    out = []
    for day in lookahead.choose_cuts(record, market.sessions, seed):
        for other in (lookahead.replace_future(market, day, seed), lookahead.remove_future(market, day)):
            out += lookahead.compare_orders(record, run(strategy, other), day)
    return out


@pytest.mark.parametrize("strategy", HONEST, ids=lambda item: item.__name__)
def test_an_honest_strategy_is_never_accused(strategy):
    for seed in range(8):
        assert found(strategy, walk(seed), seed) == []


@pytest.mark.parametrize("strategy", CHEATS, ids=lambda item: item.__name__)
def test_a_strategy_that_peeks_is_found(strategy):
    for seed in range(12):
        rows = found(strategy, walk(seed), seed)
        assert rows, seed
        assert set(rows[0]) == {"date", "symbol", "side", "type", "quantity", "level", "only"} and {row["only"] for row in rows} <= {"before", "after"}


def test_removing_the_future_alone_does_not_find_a_strategy_that_only_skips():
    """Why the future is replaced too."""
    for seed in range(5):
        market = walk(seed)
        record = run(not_if_tomorrow_falls, market)
        for day in lookahead.choose_cuts(record, market.sessions, seed):
            assert [row for row in lookahead.compare_orders(record, run(not_if_tomorrow_falls, lookahead.remove_future(market, day)), day) if row["only"] == "before"] == []


# ------------------------------------------------------------------ the dates

def test_the_dates_are_days_with_and_without_an_order_spread_over_the_run():
    market = walk(3)
    record = run(crossing, market)
    sent = {order["decided_on"] for order in record["orders"]}
    cuts = lookahead.choose_cuts(record, market.sessions, 1)
    assert len(cuts) == len(set(cuts)) == 12 and cuts == sorted(cuts) and cuts[-1] < record["dates"][-1] and cuts[0] >= record["base_date"]
    assert sum(day in sent for day in cuts) == 8
    assert lookahead.choose_cuts(record, market.sessions, 1) == cuts == lookahead.choose_cuts(record, None, 1) and lookahead.choose_cuts(record, market.sessions, 2) != cuts
    thirds = {record["dates"].index(day) * 3 // len(record["dates"]) for day in cuts if day in record["dates"]}
    assert thirds == {0, 1, 2}


def test_few_orders_few_days_none():
    market = walk(3, 30)
    quiet = make_record(market, rules=US)
    assert len(lookahead.choose_cuts(quiet, market.sessions, 1)) == 12                          # all of them without an order
    one = make_record(market, [buy("a", "2023-01-12", 10)], rules=US)
    assert "2023-01-12" in lookahead.choose_cuts(one, market.sessions, 1) and len(lookahead.choose_cuts(one, market.sessions, 1)) == 12
    small = make_record(walk(3, 4), rules=US)
    assert lookahead.choose_cuts(small, None, 1) == [small["base_date"], *small["dates"][:-1]]
    empty = {**small, "dates": []}
    assert lookahead.choose_cuts(empty, None, 1) == []


# ------------------------------------------------------------------ the data

@pytest.mark.parametrize("mode", ["real", "qfq", "hfq"])
@pytest.mark.parametrize("seed", range(6))
def test_what_was_before_the_date_is_the_same_to_the_last_bit(seed, mode):
    market = random_case(seed)[0] if seed % 2 else walk(seed)
    days = market.raw.index
    for at in (1, len(days) // 2, len(days) - 2):
        day = days[at]
        other, cut = lookahead.replace_future(market, day, seed), lookahead.remove_future(market, day)
        for changed in (other, cut):
            for name in ("factors", "share_factors", "reference"):
                assert getattr(changed, name).loc[:day].equals(getattr(market, name).loc[:day]), name
            assert changed.frame(mode).loc[:day].equals(market.frame(mode).loc[:day])
            assert changed.sessions.equals(market.sessions) and changed.qfq_anchor == market.qfq_anchor
        assert len(cut.raw) == at + 1 and other.raw.index.equals(days)
        later = other.raw.loc[other.raw.index > day]
        assert (later["high"] >= later[["open", "close"]].max(axis=1)).all() and (later["low"] <= later[["open", "close"]].min(axis=1)).all()
        assert (later[["open", "high", "low", "close", "volume"]] > 0).all().all() and not later["close"].equals(market.raw["close"].loc[later.index])
        assert all(action.ex_date <= str(day.date()) for action in other.actions)
        assert lookahead.replace_future(market, day, seed).raw.equals(other.raw) and not lookahead.replace_future(market, day, seed + 1).raw.equals(other.raw)


def test_the_invented_prices_move_as_much_as_the_stock_but_the_other_way():
    market = walk(5, 600)
    real = np.diff(np.log(market.raw["close"] * market.factors))
    for at in (120, 300, 301, 302, 450):
        closes = np.log([lookahead.replace_future(market, market.raw.index[at], seed).raw["close"].iloc[at:].to_numpy() for seed in range(60)])
        steps = np.diff(closes, axis=1)
        assert (np.sign(steps[:, real[at:] != 0]) == -np.sign(real[at:][real[at:] != 0])).mean() > 0.99
        assert 0.7 < np.median(np.abs(steps)) / np.std(real[:at]) < 1.7 and np.std(steps[:, 0]) > 0.002                 # as large, and never the same
    still = walk(1, 30)
    still.raw.loc[:, ["open", "high", "low", "close"]] = 10.0                                   # a price that never moved moves now
    moved = lookahead.replace_future(still, still.raw.index[10], 1).raw["close"].iloc[11:]
    assert moved.nunique() > 10


# ------------------------------------------------------------------ the comparisons

def test_only_what_was_sent_up_to_the_day_counts():
    market = walk(2, 30)
    days = [str(day.date()) for day in market.raw.index]
    first = make_record(market, [buy("a", days[3], 10, "limit", 40.0), buy("b", days[8], 10)], rules=US)
    second = make_record(market, [buy("x", days[3], 10, "limit", 40.0 + 1e-12), buy("b", days[8], 11), buy("c", days[9], 5)], rules=US)
    assert lookahead.compare_orders(first, second, days[7]) == []                               # ids and rounding do not count
    rows = lookahead.compare_orders(first, second, days[8])
    assert [(row["quantity"], row["only"]) for row in rows] == [(11, "after"), (10, "before")] and rows[0]["date"] == days[8]
    assert [row["quantity"] for row in lookahead.compare_orders(first, second, days[29])] == [11, 10, 5]
    twice = make_record(market, [buy("a", days[3], 10, "limit", 40.0), buy("a2", days[3], 10, "limit", 40.0), buy("b", days[8], 10)], rules=US)
    assert len(lookahead.compare_orders(first, twice, days[29])) == 1                            # the same order twice is one too many


def test_an_order_taken_back_because_of_the_future_is_found():
    market = walk(2, 30)
    days = [str(day.date()) for day in market.raw.index]
    kept, taken = (make_record(market, [buy("a", days[2], 10), sell("s", days[4], None, "stop", 20.0, **more)], rules=US) for more in ({}, {"withdraw": days[9]}))
    assert lookahead.compare_orders(kept, taken, days[8]) == []
    assert [row["only"] for row in lookahead.compare_orders(kept, taken, days[9])] == ["after"]


def test_wanted_positions():
    days, nan = [f"d{number}" for number in range(6)], float("nan")
    one = [0, 1, 1, 0.5, 0, 1]
    assert lookahead.compare_positions(one, [nan, 1, 1 + 1e-12, 0.5, 1], days, "d3") == []
    assert lookahead.compare_positions(one, [0, 1, 0, 0.5], days, "d3") == [{"date": "d2", "before": 1.0, "after": 0.0}]
    assert lookahead.compare_positions(one, [0, 1, 1], days, "d3") == [{"date": "d3", "before": 0.5, "after": None}]
