"""backtesting/contracts.py: the shared types of a backtest (dividends and splits, market data, the run record, errors)."""
import ast
import copy
import dataclasses
import json
import math
import pickle
import random
import sys
from datetime import date
from decimal import Decimal, localcontext
from fractions import Fraction

import numpy as np
import pandas as pd
import pytest

from backtesting import contracts
from backtesting.contracts import (
    ACTION_KINDS, BAR_COLUMNS, PROBLEM_KINDS, ActionsUnavailable, BarsUnavailableError, CorporateAction, DataCheck, FutureDataError,
    InstrumentFacts, MarketData, RecordError, RunRecord, StrategyError, adjust_frame, as_day, ceil_to_tick, floor_to_tick, grow_shares,
    growth_factors, is_on_tick, merge_actions, mode_name, nearest_tick, new_record, normalize_mode, order_level, problem_record,
    round_money, round_to_tick, validate_record,
)
from core.texts import Msg, msg


def bars(closes, start="2024-06-03", **columns):
    """One-price bars on business days, volume 1,000 unless given."""
    index = pd.bdate_range(start, periods=len(closes))
    frame = pd.DataFrame({name: np.array(closes, dtype=float) for name in ("open", "high", "low", "close")}, index=index)
    frame["volume"] = 1000.0
    for name, values in columns.items():
        frame[name] = np.array(values, dtype=float)
    return frame


def day(index, start="2024-06-03"):
    return pd.bdate_range(start, periods=index + 1)[-1].strftime("%Y-%m-%d")


def same(one: MarketData, other: MarketData, coverage=False):
    """Bit for bit the same data."""
    pd.testing.assert_frame_equal(one.raw, other.raw, check_exact=True)
    for name in ("factors", "share_factors", "reference"):
        pd.testing.assert_series_equal(getattr(one, name), getattr(other, name), check_exact=True)
    pd.testing.assert_index_equal(one.sessions, other.sessions)
    for name in ("ticker", "actions", "facts", "listed", "checks", "qfq_anchor"):
        assert getattr(one, name) == getattr(other, name), name


# ------------------------------------------------------------------ #
#  The file itself
# ------------------------------------------------------------------ #

def test_it_imports_the_standard_library_numpy_and_pandas_only():
    """The referee (no code of the engine) and the child process of a strategy read it."""
    tree = ast.parse(open(contracts.__file__, encoding="utf8").read())
    names = {alias.name for node in ast.walk(tree) if isinstance(node, ast.Import) for alias in node.names}
    names |= {"." * node.level + (node.module or "") for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)}
    assert {name.split(".")[0] for name in names} <= set(sys.stdlib_module_names) | {"numpy", "pandas"}


def test_the_error_of_missing_bars_is_the_one_everybody_catches():
    from backtesting.data import repository
    from backtesting.engine import MarketDataUnavailableError
    assert repository.BarsUnavailableError is BarsUnavailableError and issubclass(MarketDataUnavailableError, BarsUnavailableError)
    assert issubclass(ActionsUnavailable, BarsUnavailableError)
    assert str(ActionsUnavailable(msg("没有行情"))) == "没有行情"


@pytest.mark.parametrize("given, mode", [("real", "real"), (" QFQ ", "qfq"), ("hfq", "hfq"), ("", ""), ("none", ""), ("None", ""), (None, "")])
def test_price_modes(given, mode):
    assert normalize_mode(given) == mode and mode_name(given) == (mode or "none")


@pytest.mark.parametrize("wrong", ["raw", "qfq2", 1, True, "前复权"])
def test_an_unknown_price_mode_is_refused(wrong):
    with pytest.raises(ValueError, match="price mode"):
        normalize_mode(wrong)


def test_real_is_a_way_to_run_not_a_kind_of_stored_bar():
    from backtesting.data.quality import SUPPORTED_ADJUSTMENTS
    from backtesting.data.repository import normalize_adjust
    assert set(contracts.PRICE_MODES) - set(SUPPORTED_ADJUSTMENTS) == {"real"}
    with pytest.raises(ValueError):
        normalize_adjust("real")


# ------------------------------------------------------------------ #
#  Decimal helpers
# ------------------------------------------------------------------ #

@pytest.mark.parametrize("price, tick, down, near, up", [
    (1.11, 0.01, 1.11, 1.11, 1.11), (0.29, 0.01, 0.29, 0.29, 0.29), (1.005, 0.01, 1.0, 1.01, 1.01), (9.204, 0.01, 9.2, 9.2, 9.21),
    (19.06125, 0.01, 19.06, 19.06, 19.07), (12.004, 0.01, 12.0, 12.0, 12.01), (10.1 + 0.2, 0.01, 10.3, 10.3, 10.3),
    (3.4565, 0.001, 3.456, 3.457, 3.457), (0.2526, Decimal("0.005"), 0.25, 0.255, 0.255), (330.1, 0.2, 330.0, 330.2, 330.2),
    (212.98888888888889, 0.01, 212.98, 212.99, 212.99), (0.12345, 0.0001, 0.1234, 0.1235, 0.1235), (5, 1, 5.0, 5.0, 5.0),
])
def test_ticks(price, tick, down, near, up):
    assert (floor_to_tick(price, tick), nearest_tick(price, tick), ceil_to_tick(price, tick)) == (down, near, up)
    assert round_to_tick(price, tick, "buy") == up and round_to_tick(price, tick, "sell") == down
    assert is_on_tick(price, tick) == (down == up)


def test_every_price_on_a_tick_stays_where_it_is():
    """Plain floats move 2,294 of these prices up and 9,132 down (review-accounting.md)."""
    for cents in [*range(1, 100_001, 7), *range(1, 3000)]:
        price = cents / 100
        assert floor_to_tick(price, 0.01) == ceil_to_tick(price, 0.01) == nearest_tick(price, 0.01) == price


def test_ticks_agree_with_exact_fractions():
    random.seed(7)
    for _ in range(4000):
        tick = random.choice(["0.01", "0.001", "0.05", "0.2", "0.0001"])
        price = round(random.uniform(0.01, 900), 6)
        count = Fraction(str(price)) / Fraction(tick)
        down, up = math.floor(count), math.ceil(count)
        assert floor_to_tick(price, tick) == float(down * Fraction(tick)) and ceil_to_tick(price, tick) == float(up * Fraction(tick))
        assert nearest_tick(price, tick) == float(math.floor(count + Fraction(1, 2)) * Fraction(tick))


def test_float_noise_around_a_tick_or_half_a_tick_does_not_count():
    assert floor_to_tick(9.2 * (1 - 3e-10), 0.01) == 9.2 and ceil_to_tick(9.2 * (1 + 3e-10), 0.01) == 9.2
    assert floor_to_tick(9.2 * (1 - 3e-7), 0.01) == 9.19 and ceil_to_tick(9.2 * (1 + 3e-7), 0.01) == 9.21
    assert nearest_tick(10.005 * (1 - 3e-10), 0.01) == 10.01 and nearest_tick(10.005 * (1 - 3e-7), 0.01) == 10.0


def test_the_helpers_do_not_depend_on_the_decimal_context_of_a_strategy():
    with localcontext() as context:
        context.prec = 3
        assert ceil_to_tick(1234.561, 0.01) == 1234.57 and nearest_tick(1234.565, 0.01) == 1234.57
        assert round_money(1234.56, 7) == 8641.92 and grow_shares(123457, 0.5) == (185185, 0.5)
        assert CorporateAction("2024-06-05", cash=0.25, share_ratio=0.3).reference_price(1510, 0.01) == 1161.35


@pytest.mark.parametrize("side, kind, level, expected", [
    ("sell", "stop", 9.204, 9.2), ("sell", "trailing", 9.209, 9.2), ("buy", "limit", 19.06125, 19.06),
    ("sell", "target", 12.004, 12.01), ("sell", "limit", 12.004, 12.01), ("sell", "stop", 9.2, 9.2), ("sell", "target", 9.2, 9.2)])
def test_order_levels(side, kind, level, expected):
    assert order_level(level, 0.01, side, kind) == expected


@pytest.mark.parametrize("side, kind", [("buy", "stop"), ("buy", "market"), ("sell", "market"), ("buy", "target"), ("hold", "limit")])
def test_orders_without_a_level(side, kind):
    with pytest.raises(ValueError):
        order_level(9.2, 0.01, side, kind)


@pytest.mark.parametrize("wrong", [float("nan"), float("inf")])
def test_no_rounding_of_what_is_no_number(wrong):
    for call in (lambda: floor_to_tick(wrong, 0.01), lambda: nearest_tick(1.0, wrong), lambda: round_money(wrong)):
        with pytest.raises(ValueError):
            call()
    with pytest.raises(ValueError):
        floor_to_tick(1.0, 0)
    with pytest.raises(ValueError):
        round_to_tick(1.0, 0.01, "short")


@pytest.mark.parametrize("factors, money", [
    ((2.675,), 2.68), ((1.005,), 1.01), ((900, 0.25), 225.0), ((333, 0.0045), 1.5), ((35, 0.019), 0.67), ((0.5, 20), 10.0),
    ((-1.005,), -1.0), ((0.1, 0.05), 0.01), ((123456789, 0.015), 1851851.84), ((1e9, 0.0123456), 12345600.0), ((0,), 0.0)])
def test_money_is_rounded_half_up_to_the_cent(factors, money):
    assert round_money(*factors) == money


@pytest.mark.parametrize("shares, ratio, whole, rest", [
    (333, 0.5, 499, 0.5), (100, -0.9, 10, 0.0), (200, 0.8, 360, 0.0), (100, 4.0, 500, 0.0), (300, 1 / 3, 400, 0.0), (155, -0.9, 15, 0.5),
    (1000, 0, 1000, 0.0), (0, 0.5, 0, 0.0), (7, -0.875, 0, 0.875)])
def test_shares_after_a_split_are_whole_numbers(shares, ratio, whole, rest):
    grown, fraction = grow_shares(shares, ratio)
    assert (type(grown), grown) == (int, whole) and fraction == pytest.approx(rest, abs=1e-9)


# ------------------------------------------------------------------ #
#  One event
# ------------------------------------------------------------------ #

@pytest.mark.parametrize("fields, close, factor, reference", [
    ({"cash": 1.0}, 10.0, 0.9, 9.0),
    ({"cash": 2.52, "share_ratio": 0.8}, 385.90, 0.551927673, 212.99),       # 300750 on 2023-04-26, the exchange's own figure
    ({"cash": 0.25, "share_ratio": 0.3}, 10.0, 0.75, 7.5),
    ({"share_ratio": -0.9}, 2.0, 10.0, 20.0),
    ({"share_ratio": 4.0}, 500.0, 0.2, 100.0),
    ({"rights_ratio": 0.3, "rights_price": 6.0}, 10.0, 0.907692308, 9.08),
    ({"cash": 3.0, "reference_factor": 0.9442}, 49.8, 0.939759036, 47.02),   # pays 3.00, the price is lowered by less
    ({"kinds": ("unpaid",), "reference_factor": 0.4300699}, 2.86, 1.0, 1.23),   # 600734 on 2022-02-15: the holder got nothing
    ({"cash": 68.24, "spun": 68.24, "spun_part": 0.845601}, 77.65, 0.154399, 11.99),      # CTVA, 2026-10-01: 12.46 and 68.24 at one time
    ({"cash": 41.0, "spun": 40.0, "spun_part": 0.4, "share_ratio": -0.5}, 101.0, 1.188118812, 120.0),    # a dividend of 1 and a merger with it
    ({"cash": 0.005}, 10.01, 0.999500500, 10.01),                            # 10.005: half a tick goes up
    ({}, 10.0, 1.0, 10.0),
])
def test_price_factor_and_reference_price(fields, close, factor, reference):
    action = CorporateAction("2024-06-05", **fields)
    assert action.price_factor(close) == pytest.approx(factor, abs=5e-10)
    assert action.reference_price(close, 0.01) == reference


def test_the_growth_over_a_spin_off_is_what_the_holder_made():
    """With the price of the new share from the same close: (close + value) / close before, however large the part is."""
    for before, after, value in ((100.0, 82.0, 19.0), (77.65, 12.57, 68.26), (50.0, 55.0, 1.0)):
        raw = bars([before, after, after * 1.1])
        action = CorporateAction(day(1), cash=value, spun=value, spun_part=value / (value + after))
        growth, _ = growth_factors(raw, [action])
        assert after * growth.iloc[1] / before == pytest.approx((after + value) / before, rel=1e-12)
        assert merge_actions([action, CorporateAction(day(1), cash=0.5)])[0].spun_part == pytest.approx(action.spun_part, rel=1e-12)


@pytest.mark.parametrize("fields", [{"cash": 1.0, "spun": 2.0, "spun_part": 0.1}, {"cash": 1.0, "spun": 1.0}, {"cash": 1.0, "spun_part": 0.1},
                                    {"cash": 1.0, "spun": 1.0, "spun_part": 1.0}, {"cash": 1.0, "spun": 1.0, "spun_part": 0.0}])
def test_a_spin_off_states_its_value_and_its_part(fields):
    with pytest.raises(ValueError, match="spun"):
        CorporateAction("2024-06-05", **fields)


def test_an_event_that_pays_the_whole_price_is_refused():
    with pytest.raises(ValueError, match="2024-06-05"):
        CorporateAction("2024-06-05", cash=10.0).price_factor(10.0)
    with pytest.raises(ValueError):
        CorporateAction("2024-06-05", cash=1.0).reference_price(0, 0.01)


@pytest.mark.parametrize("fields, wrong", [
    ({"cash": -0.1}, "cash"), ({"share_ratio": -1}, "share_ratio"), ({"rights_ratio": -0.1}, "rights_ratio"),
    ({"rights_ratio": 0.3}, "price"), ({"reference_factor": 0}, "reference_factor"), ({"kinds": ("gift",)}, "gift"),
    ({"cash": float("nan")}, "nan"), ({"pay_date": "soon"}, "soon"), ({"ex_date": "20240605"}, "20240605"), ({"ex_date": "2024-02-30"}, "day is out of range")])
def test_an_impossible_event_is_refused(fields, wrong):
    with pytest.raises(ValueError, match=wrong):
        CorporateAction(**{"ex_date": "2024-06-05", **fields})


def test_an_event_takes_days_and_lists_as_they_come():
    action = CorporateAction(pd.Timestamp("2024-06-05"), cash=np.float64(0.5), pay_date=date(2024, 6, 7), record_date="", kinds=["cash"],
                             sources="tencent")
    assert action == CorporateAction("2024-06-05", 0.5, pay_date="2024-06-07", kinds=("cash",), sources=("tencent",))
    assert type(action.cash) is float and hash(action) and action.due == "2024-06-07"
    assert CorporateAction("2024-06-05", pay_date="2024-06-01").due == CorporateAction("2024-06-05").due == "2024-06-05"
    with pytest.raises(dataclasses.FrozenInstanceError):
        action.cash = 1.0


def test_an_event_survives_json():
    action = CorporateAction("2024-06-05", 0.1 + 0.2, 0.3, 0.2, 4.68, 0.7123456789012345, "2024-06-07", "2024-06-04",
                             ("cash", "rights"), ("a", "b"), True, "备注")
    assert CorporateAction.from_dict(json.loads(json.dumps(action.to_dict()))) == action
    with pytest.raises(ValueError, match="factor"):
        CorporateAction.from_dict({"ex_date": "2024-06-05", "factor": 0.9})


@pytest.mark.parametrize("value, shown", [("2024-06-05", "2024-06-05"), ("2024-06-05T09:30:00", "2024-06-05"), (date(2024, 6, 5), "2024-06-05"),
                                          (np.datetime64("2024-06-05"), "2024-06-05")])
def test_days(value, shown):
    assert as_day(value) == shown


@pytest.mark.parametrize("value", ["2024-6-5", "05/06/2024", "", None, 20240605, pd.NaT, "2024-06-05abc"])
def test_what_is_no_day(value):
    with pytest.raises(ValueError):
        as_day(value)


# ------------------------------------------------------------------ #
#  Several events
# ------------------------------------------------------------------ #

def test_events_of_one_day_are_merged_before_anything_else():
    late, bonus, special = (
        CorporateAction("2024-07-01", cash=0.3, checked=True),
        CorporateAction("2024-06-05", share_ratio=0.3, record_date="2024-06-04", kinds=("bonus",), sources=("b", "a"), checked=True, note="x"),
        CorporateAction("2024-06-05", cash=0.1, pay_date="2024-06-07", kinds=("cash",), sources=("a",), checked=False, note="y"))
    dividend = CorporateAction("2024-06-05", cash=0.2, pay_date="2024-06-06", kinds=("cash",), sources=("a",), checked=True, note="x")
    first, second = merge_actions(iter([late, bonus, special, dividend]))
    assert second is late
    assert first == CorporateAction("2024-06-05", cash=0.3, share_ratio=0.3, pay_date="2024-06-07", record_date="2024-06-04",
                                    kinds=("cash", "bonus"), sources=("b", "a"), checked=False, note="x；y")
    assert merge_actions([]) == [] and merge_actions([first]) == [first]


def test_merged_rights_cost_the_same_money():
    [both] = merge_actions([CorporateAction("2024-06-05", rights_ratio=0.1, rights_price=5), CorporateAction("2024-06-05", rights_ratio=0.3, rights_price=7)])
    assert both.rights_ratio == 0.4 and both.rights_price == 6.5


def test_the_exchange_has_one_reference_price_a_day():
    cash, bonus = CorporateAction("2024-06-05", cash=1, reference_factor=0.45), CorporateAction("2024-06-05", share_ratio=1)
    assert merge_actions([cash, bonus])[0].reference_factor == 0.45
    assert merge_actions([cash, dataclasses.replace(bonus, reference_factor=0.45)])[0].reference_factor == 0.45
    with pytest.raises(ValueError, match="2024-06-05.*0.45.*0.5"):
        merge_actions([cash, dataclasses.replace(bonus, reference_factor=0.5)])


def test_growth_and_share_factors():
    raw = bars([10, 11, 12, 5.5, 6])
    growth, shares = growth_factors(raw, [CorporateAction(day(3), cash=1.2, share_ratio=1.0)])
    assert growth.tolist() == pytest.approx([1, 1, 1, 12 / 5.4, 12 / 5.4], rel=1e-15) and shares.tolist() == [1, 1, 1, 2, 2]
    assert growth.index.equals(raw.index) and growth.iloc[0] == 1.0


def test_events_in_one_gap_are_chained():
    """Two dividends of 1.00 inside a halt: 10 -> 9 -> 8, so 0.8 and not 0.81."""
    raw = bars([10, 10, 8, 8]).set_axis(pd.DatetimeIndex(["2024-06-03", "2024-06-04", "2024-06-07", "2024-06-11"]))
    twice = [CorporateAction("2024-06-06", cash=1.0), CorporateAction("2024-06-05", cash=1.0)]
    growth, shares = growth_factors(raw, twice)
    assert growth.tolist() == [1, 1, 1.25, 1.25] and shares.tolist() == [1, 1, 1, 1]
    market = MarketData.build("SHA:600000", raw, twice, sessions=pd.bdate_range("2024-06-03", "2024-06-11").drop("2024-06-10"))
    assert market.reference.tolist()[1:] == [10.0, 8.0, 8.0] and len(market.sessions) == 6


def test_rights_step_the_price_and_not_the_volume():
    raw = bars([10, 10, 9.08])
    growth, shares = growth_factors(raw, [CorporateAction(day(2), rights_ratio=0.3, rights_price=6)])
    assert growth.iloc[-1] == pytest.approx(10 / (11.8 / 1.3)) and shares.tolist() == [1, 1, 1]


def test_events_outside_the_bars_step_nothing():
    raw = bars([10, 11, 12])
    outside = [CorporateAction(when, share_ratio=1) for when in ("2024-05-01", day(0), "2024-07-01")]
    growth, shares = growth_factors(raw, outside)
    assert growth.tolist() == shares.tolist() == [1, 1, 1]
    assert [len(series) for series in growth_factors(raw.iloc[:0], outside)] == [0, 0]


def test_cutting_the_end_changes_no_earlier_factor():
    random.seed(3)
    raw = bars([round(random.uniform(5, 50), 2) for _ in range(300)])
    actions = [CorporateAction(day(n), cash=round(random.uniform(0, 1), 3), share_ratio=random.choice([0, 0, 0.3, 1.0, -0.5]))
               for n in random.sample(range(1, 300), 40)]
    growth, shares = growth_factors(raw, actions)
    for rows in (1, 2, 57, 130, 299):
        for whole, cut in zip((growth, shares), growth_factors(raw.iloc[:rows], actions)):
            assert whole.iloc[:rows].tolist() == cut.tolist()


@pytest.mark.parametrize("index", [["a", "b"], pd.DatetimeIndex(["2024-06-04", "2024-06-03"]), pd.DatetimeIndex(["2024-06-03", "2024-06-03"]),
                                   pd.DatetimeIndex(["2024-06-03", "2024-06-04"], tz="Asia/Shanghai"),
                                   pd.DatetimeIndex(["2024-06-03 15:00", "2024-06-04 15:00"])])
def test_bars_need_ascending_days(index):
    with pytest.raises(ValueError):
        growth_factors(bars([10, 11]).set_axis(index), [])


# ------------------------------------------------------------------ #
#  Adjusted frames
# ------------------------------------------------------------------ #

def test_adjusted_frames():
    raw = bars([10, 11, 12, 5.5, 6], volume=[1000, 1200, 900, 2400, 2000], amount=[1, 2, 3, 4, 5], pct_change=[9, 9, 9, -54, 9],
               turnover=[1, 1, 1, 1, 1], vwap=[10, 11, 12, 5.4, 6], my_own=[1, 2, 3, 4, 5])
    raw.attrs["source"] = "tencent.newfqkline"
    before = raw.copy(deep=True)
    action = CorporateAction(day(3), cash=1.2, share_ratio=1.0, sources=("a", "b"))
    ahead, back = adjust_frame(raw, [action], "qfq"), adjust_frame(raw, [action], "hfq")
    # As seen on the last day: the "as of" row of the shared examples (golden/ledger.json).
    assert ahead["close"].tolist() == pytest.approx([4.5, 4.95, 5.4, 5.5, 6]) and ahead["volume"].tolist() == [2000, 2400, 1800, 2400, 2000]
    assert back["close"].tolist() == pytest.approx([10, 11, 12, 12.2222222, 13.3333333]) and back["volume"].tolist() == [1000, 1200, 900, 1200, 1000]
    assert ahead["close"].iloc[-1] == 6 and back["close"].iloc[0] == 10
    for frame, mode in ((ahead, "qfq"), (back, "hfq")):
        assert frame["pct_change"].tolist()[1:] == pytest.approx([10, 9.090909, 1.851852, 9.090909]) and math.isnan(frame["pct_change"].iloc[0])
        assert (frame["vwap"] / raw["vwap"]).tolist() == pytest.approx((frame["close"] / raw["close"]).tolist())
        for name in ("amount", "turnover", "my_own"):
            assert frame[name].tolist() == raw[name].tolist()
        assert frame.attrs == {"source": "tencent.newfqkline", "adjust": mode, "factor_sources": ["a", "b"]}
    pd.testing.assert_frame_equal(raw, before)
    assert raw.attrs == {"source": "tencent.newfqkline"}
    for mode in ("", "none", "real"):
        plain = adjust_frame(raw, [action], mode)
        pd.testing.assert_frame_equal(plain, raw)
        assert plain is not raw and "adjust" not in plain.attrs


def test_the_two_adjustments_differ_by_one_constant_and_return_the_same():
    random.seed(5)
    raw = bars([round(random.uniform(8, 12), 2) for _ in range(120)])
    actions = [CorporateAction(day(n), cash=0.31, share_ratio=0.2) for n in (20, 50, 90)]
    ahead, back = adjust_frame(raw, actions, "qfq"), adjust_frame(raw, actions, "hfq")
    ratio = back["close"] / ahead["close"]
    assert ratio.max() == pytest.approx(ratio.min(), rel=1e-12)
    # What a holder of one share made: price, new shares and dividends reinvested at the reference price.
    held = 1.0
    for number in range(1, 120):
        if number in (20, 50, 90):
            old = raw["close"].iloc[number - 1]
            held *= 1.2 + 0.31 / ((old - 0.31) / 1.2)
    assert back["close"].iloc[-1] / back["close"].iloc[0] == pytest.approx(held * raw["close"].iloc[-1] / raw["close"].iloc[0], rel=1e-12)


def test_a_frame_without_events_keeps_its_prices_to_the_last_bit():
    raw = bars([10.01, 11.13, 12.37])
    for mode in ("qfq", "hfq"):
        assert adjust_frame(raw, [], mode)["close"].tolist() == raw["close"].tolist()


# ------------------------------------------------------------------ #
#  Market data
# ------------------------------------------------------------------ #

EVENTS = [CorporateAction(day(3), cash=1.2, share_ratio=1.0, sources=("a",)), CorporateAction(day(6), cash=0.13, pay_date=day(8))]


def market(**given):
    raw = bars([10, 11, 12, 5.5, 6, 6.2, 6.05, 6.1, 6.33, 6.4], volume=range(1000, 1010), amount=[float("nan")] * 10)
    return MarketData.build("SHA:600000", raw, given.pop("actions", EVENTS), **{
        "facts": InstrumentFacts(name="浦发银行", lot=100), "listed": "2024-06-03", "coverage": {"sha256": "x"},
        "checks": [DataCheck("events", "ok", msg("没有行情"), "text", 2, (day(3), day(6)), {"n": 1})], **given})


def test_build_makes_everything_that_belongs_together():
    data = market()
    assert list(data.raw.columns) == list(BAR_COLUMNS) and data.raw["pct_change"].isna().all() and data.raw["open"].dtype == float
    assert data.raw.index.name == "date" and data.sessions.equals(pd.DatetimeIndex(data.raw.index))
    growth, shares = growth_factors(data.raw, EVENTS)
    assert data.factors.tolist() == growth.tolist() and data.share_factors.tolist() == shares.tolist()
    assert math.isnan(data.reference.iloc[0]) and data.reference.tolist()[1:] == [10, 11, 5.4, 5.5, 6, 6.07, 6.05, 6.1, 6.33]
    assert data.qfq_anchor == (growth.iloc[-1], shares.iloc[-1]) and data.actions == EVENTS and data.listed == "2024-06-03"
    empty = MarketData.build("SHA:DEMO", bars([10, 11]))
    assert (empty.actions, empty.facts, empty.listed, empty.coverage, empty.checks) == ([], InstrumentFacts(), None, None, [])


def test_build_changes_nothing_it_was_given():
    raw, actions = bars([10, 11, 12, 5.5]), [EVENTS[0]]
    before = raw.copy(deep=True)
    data = MarketData.build("SHA:600000", raw, actions)
    data.raw.iloc[0, 0] = 99.0
    pd.testing.assert_frame_equal(raw, before)
    assert raw.index.name is None and actions == [EVENTS[0]]


def test_a_day_without_trading_is_a_halt_and_not_a_bar():
    """A source that fills a halt with the last close would put a bonus on the old price: 100 % in one night, and back."""
    raw = bars([10, 10, 10, 10, 5.1], volume=[900, 900, 0, 0, 900])
    bonus = CorporateAction(day(2), share_ratio=1.0)
    data = MarketData.build("SHA:600000", raw, [bonus])
    assert len(data.raw) == 3 and len(data.sessions) == 5 and data.factors.tolist() == [1, 1, 2] and data.reference.iloc[-1] == 5.0
    raw.iloc[2:4, :4] = 0.0                                         # other sources write no price at all
    same(MarketData.build("SHA:600000", raw, [bonus]), data)
    moved = bars([10, 10, 10], volume=[900, 0, 900], high=[10, 10.4, 10])
    assert len(MarketData.build("SHA:600000", moved).raw) == 3, "prices moved: the volume is missing, not the trading"
    index = bars([3000, 3010, 3020], volume=[0, 0, 0])
    assert len(MarketData.build("IDX:000300", index).raw) == 3, "an index without a volume"


def test_the_sessions_are_the_calendar_and_the_days_with_a_bar():
    raw = bars([10, 11, 12]).drop(pd.Timestamp(day(1)))
    calendar = [pd.Timestamp("2024-05-31"), *pd.bdate_range("2024-06-03", periods=5).drop(day(2))]
    for given in (calendar, [when.strftime("%Y-%m-%d") for when in calendar], pd.DatetimeIndex(calendar)):
        data = MarketData.build("SHA:600000", raw, [CorporateAction(day(4), cash=1), CorporateAction(day(5), cash=1)], sessions=given)
        assert data.sessions.equals(pd.bdate_range("2024-06-03", periods=5)), "a halt inside and to the end; nothing before the first bar"
        assert [action.ex_date for action in data.actions] == [day(4)] and data.factors.tolist() == [1, 1]


def test_the_tick_of_a_reference_price():
    raw, dividend = bars([3.4, 3.4, 3.3]), [CorporateAction(day(2), cash=0.0304)]
    last = lambda ticker, **given: MarketData.build(ticker, raw, dividend, **given).reference.iloc[-1]                # noqa: E731
    assert last("SHA:600000") == 3.37 and last("SHA:510300") == last("SHE:159915") == 3.37 and last("SHA:510300", tick=0.0001) == 3.3696
    asked = []
    assert last("HKG:00700", tick=lambda when, price: asked.append((when, round(price, 4))) or 0.05) == 3.35
    assert asked == [(day(2), 3.3696)]


@pytest.mark.parametrize("ticker", ["SHA:600000", "SHA:688981", "SHE:300750", "SHE:000001", "SHA:510300", "SHA:588000", "SHE:159915",
                                    "SHA:513100", "HKG:00700", "US:AAPL"])
def test_the_default_tick_is_the_one_of_the_market_rules(ticker):
    from backtesting.broker.market_rules import price_tick
    assert contracts._default_tick(ticker) == price_tick(ticker)


@pytest.mark.parametrize("change, wrong", [
    (lambda raw: raw.drop(columns="low"), "low"), (lambda raw: raw.iloc[:0], "no raw bars"), (lambda raw: raw.iloc[::-1], "ascending"),
    (lambda raw: raw.assign(close=[10, float("nan"), 12]), "2024-06-04"), (lambda raw: raw.assign(open=[10, 11, 0]), "2024-06-05"),
    (lambda raw: raw.reset_index(), "DatetimeIndex")])
def test_bars_that_cannot_be_right_are_refused(change, wrong):
    with pytest.raises(ValueError, match=wrong):
        MarketData.build("SHA:600000", change(bars([10, 11, 12])))


def test_json_gives_back_the_same_bits():
    data = market(sessions=pd.bdate_range("2024-06-03", periods=12))
    text = json.dumps(data.to_json(), allow_nan=False, ensure_ascii=False)
    for again in (MarketData.from_json(text), MarketData.from_json(json.loads(text)), MarketData.from_json(text.encode())):
        same(again, data)
        assert again.coverage is None
        assert again.frame("qfq").equals(data.frame("qfq"))
    assert json.dumps(MarketData.from_json(text).to_json(), allow_nan=False, ensure_ascii=False) == text
    with pytest.raises(ValueError, match="format"):
        MarketData.from_json({**data.to_json(), "format": 2})


@pytest.mark.parametrize("mode", contracts.PRICE_MODES)
def test_the_frame_of_a_mode(mode):
    data = market()
    pd.testing.assert_frame_equal(data.frame(mode), adjust_frame(data.raw, data.actions, mode))
    changed = data.frame(mode)
    changed.iloc[:, :] = 0.0
    assert data.raw["close"].iloc[0] == 10


@pytest.mark.parametrize("last", range(10))
def test_a_cut_is_the_data_as_it_was(last):
    """No earlier value moves in any mode; qfq keeps its anchor (a new one would accuse honest strategies)."""
    data = market()
    cut = data.cut(day(last))
    assert len(cut.raw) == len(cut.sessions) == last + 1 and cut.coverage is None and cut.checks == []
    assert [action.ex_date for action in cut.actions] == [when for when in (day(3), day(6)) if when <= day(last)]
    for name in ("factors", "share_factors", "reference"):
        pd.testing.assert_series_equal(getattr(cut, name), getattr(data, name).iloc[:last + 1], check_exact=True)
    for mode in contracts.PRICE_MODES:
        frame, whole = cut.frame(mode), data.frame(mode).iloc[:last + 1]
        assert frame.to_numpy().tobytes() == whole.to_numpy().tobytes(), mode
    assert data.cut(day(last), keep_sessions=True).sessions.equals(data.sessions)
    same(MarketData.from_json(cut.to_json()), cut)


def test_a_cut_of_nothing_and_of_everything():
    data = market()
    same(data.cut("2030-01-01"), dataclasses.replace(data, checks=[], coverage=None))
    with pytest.raises(ValueError, match="2024-06-02"):
        data.cut("2024-06-02")
    halted = MarketData.build("SHA:600000", bars([10, 11]), [CorporateAction(day(3), cash=1)], sessions=pd.bdate_range(day(0), periods=6))
    assert len(halted.cut(day(2)).actions) == 0 and len(halted.cut(day(3)).actions) == 1 and len(halted.cut(day(3)).sessions) == 4


def test_another_future_leaves_the_past_alone():
    data = market(sessions=pd.bdate_range("2024-06-03", periods=12))
    later = data.raw.iloc[5:, :5] * 1.5
    other = data.with_future(day(4), later)
    assert other.raw["close"].tolist() == [10, 11, 12, 5.5, 6, *(later["close"].tolist())] and other.sessions.equals(data.sessions)
    assert [action.ex_date for action in other.actions] == [day(3)] and other.qfq_anchor == data.qfq_anchor
    for name in ("factors", "share_factors"):
        values = getattr(data, name).tolist()[:5]
        assert getattr(other, name).tolist() == values + values[-1:] * 5
    assert other.reference.tolist()[1:7] == [10, 11, 5.4, 5.5, 6, later["close"].iloc[0]]
    for mode in contracts.PRICE_MODES:
        assert other.frame(mode).iloc[:5].to_numpy().tobytes() == data.frame(mode).iloc[:5].to_numpy().tobytes(), mode
    same(data.with_future(day(4), later.iloc[:0]), data.cut(day(4), keep_sessions=True))
    with pytest.raises(ValueError):
        data.with_future(day(4), data.raw)


# ------------------------------------------------------------------ #
#  Facts and checks
# ------------------------------------------------------------------ #

def test_facts():
    facts = InstrumentFacts("腾讯控股", 100, "exchange", "2026-12-24", False, True, "none", date(2004, 6, 16))
    assert InstrumentFacts.from_dict(json.loads(json.dumps({**facts.to_dict(), "of_a_later_version": 1}))) == facts
    assert facts.listed == "2004-06-16" and set(InstrumentFacts().to_dict().values()) == {None, "rule"}
    for wrong in ({"lot": 0}, {"lot": 100.0}, {"lot": True}, {"lot_source": "web"}, {"limit_class": "20"}, {"lot_as_of": "x"}):
        with pytest.raises(ValueError):
            InstrumentFacts(**wrong)


def test_the_limit_classes_are_the_boards_of_the_market_rules():
    from backtesting.broker import market_rules
    assert set(market_rules.LIMIT_TABLE) <= set(contracts.LIMIT_CLASSES)


def test_data_checks():
    check = DataCheck("moves", "warn", msg("没有行情"), "text", 1, ["2024-06-05"], {"a": [1]})
    assert DataCheck.from_dict(json.loads(json.dumps(check.to_dict()))) == check and isinstance(check.title, Msg)
    assert check.dates == ("2024-06-05",) and DataCheck("demo", "unknown", "", "").to_dict()["detail"] == {}
    with pytest.raises(ValueError):
        DataCheck("moves", "running", "", "")


# ------------------------------------------------------------------ #
#  Problems of a strategy
# ------------------------------------------------------------------ #

PROBLEM_KEYS = {"level", "kind", "message", "hint", "line", "column", "end_column", "bar_date", "path", "frames"}       # pages contract


def test_a_strategy_error_carries_the_record_of_the_pages():
    error = StrategyError(msg("没有行情"), kind="order", hint=msg("请稍后重试。"), bar_date=pd.Timestamp("2024-06-05"))
    assert str(error) == "没有行情" and set(error.problem) == PROBLEM_KEYS
    assert isinstance(error.problem["message"], Msg) and isinstance(error.problem["hint"], Msg), "still translatable"
    assert (error.problem["level"], error.problem["kind"], error.problem["bar_date"], error.problem["frames"]) == ("error", "order", "2024-06-05", [])
    error.problem.update(line=3, frames=[{"line": 3, "name": "next", "text": "self.buy(2)"}])
    again = StrategyError.from_problem(json.loads(json.dumps(error.problem)))
    assert type(again) is StrategyError and again.problem == error.problem and str(again) == str(error)
    assert pickle.loads(pickle.dumps(error)).problem == error.problem


def test_the_error_of_a_look_into_the_future():
    error = FutureDataError(msg("没有行情"))
    assert isinstance(error, StrategyError) and error.problem["kind"] == "future" and not isinstance(error, (AttributeError, ValueError))
    assert type(StrategyError.from_problem(error.problem)) is FutureDataError
    assert StrategyError("x").problem["kind"] == "runtime"


@pytest.mark.parametrize("wrong", [{"kind": "typo"}, {"level": "info"}, {"line": 1.5}, {"line": True}, {"bar_date": "June"},
                                   {"frames": [{"line": 1}]}, {"hint": 3}])
def test_a_wrong_problem_is_refused(wrong):
    with pytest.raises(ValueError):
        problem_record("x", **wrong)


def test_a_warning_of_the_static_check_is_a_problem_too():
    problem = problem_record("x", kind="rule", level="warning", path="/entry/all/0/right")
    assert set(problem) == PROBLEM_KEYS and problem["level"] == "warning"
    assert PROBLEM_KINDS == ("syntax", "import", "name", "future", "load", "runtime", "order", "timeout", "memory", "refused", "rule")


# ------------------------------------------------------------------ #
#  The record of a run
# ------------------------------------------------------------------ #

def record() -> RunRecord:
    """A small run with one of everything: decided at T0's close, a bonus in a halt, half sold, the rest marked."""
    days = [day(n) for n in range(4)]
    row = lambda when, shares, mark, cash, owed: {                                                               # noqa: E731
        "date": when, "shares": {"A": shares} if shares else {}, "mark": {"A": mark}, "cash": cash, "receivable": owed,
        "total": cash + owed + shares * mark}
    order = {"symbol": "A", "pct": None, "attached_to": None, "not_before": None, "reason": None, "changes": []}
    fill = {"symbol": "A", "fees": {"commission": 5.0, "transfer_fee": 0.01}, "dividend_tax": 0.0, "ambiguous": False}
    return new_record(
        engine_version="3.0.0", price_mode="real", symbol="A", ticker="SHA:600000", capital=10000, strategy={"name": "x", "class": "X"},
        warmup_rows=2, base_date="2024-05-31", seed=7, config={"slippage_pct": 0.0002, "lot_size": None}, facts=InstrumentFacts().to_dict(),
        parameters={"fast": 5}, dates=days, bar_dates=["2024-05-30", "2024-05-31", days[0], days[1], days[3]],
        orders=[{**order, "id": "o1", "side": "buy", "type": "market", "quantity": 500, "level": None, "decided_on": "2024-05-31",
                 "status": "filled"},
                {**order, "id": "o2", "side": "sell", "type": "stop", "quantity": None, "level": 9.2092, "decided_on": days[0], "status": "open_at_end",
                 "pct": 8, "attached_to": "o1", "changes": [{"date": days[2], "quantity": None, "level": 4.6046, "cause": "event"}]},
                {**order, "id": "o3", "side": "sell", "type": "market", "quantity": 500, "level": None, "decided_on": days[1],
                 "status": "filled"}],
        fills=[{**fill, "no": 1, "order_id": "o1", "date": days[0], "side": "buy", "phase": "open", "quantity": 500,
                "basis": 10.0, "price": 10.01, "reason": "signal"},
               {**fill, "no": 2, "order_id": "o3", "date": days[3], "side": "sell", "phase": "open", "quantity": 500,
                "basis": 5.0, "price": 4.99, "reason": "signal"},
               {**fill, "no": 3, "order_id": None, "date": days[3], "side": "sell", "phase": "end", "quantity": 500,
                "basis": 5.0, "price": 5.0, "reason": "end_mark"}],
        events=[{"date": days[2], "ex_date": days[2], "symbol": "A", "price_factor": 0.5, "shares_before": 500, "shares_after": 1000, "dividend": 0.0,
                 "fraction_cash": 0.0, "due": days[2], "rights_offered": 0, "rights_taken": 0, "rights_paid": 0.0, "value_lost": 0.0, "kinds": ["bonus"],
                 "cash_per_share": 0.0, "share_ratio": 1.0, "note": ""}],
        equity=[row("2024-05-31", 0, 10.0, 10000.0, 0.0), row(days[0], 500, 10.0, 4989.99, 0.0), row(days[1], 500, 10.0, 4989.99, 0.0),
                row(days[2], 1000, 5.0, 4989.99, 0.0), row(days[3], 500, 5.0, 7479.98, 0.0)],
        final_value=9974.97, interest=[[days[0], 0.27]],
        unfilled=[{"symbol": "A", "direction": "buy", "order_type": "market", "order_id": None, "signal_date": days[0], "date": days[1], "quantity": 100,
                   "reason": "limit_up", "outcome": "expired", "reasons": ["limit_up"], "lot": 100}],
        end_marks=[{"symbol": "A", "date": days[3], "quantity": 500, "price": 5.0, "pnl": -12.5, "blocked": None, "blocked_quantity": 0}],
        stale=[{"symbol": "A", "days": 1, "first": days[2], "last": days[2]}], first_value={"sma20": "2024-05-31", "sma250": None},
        indicators=[{"key": "sma20", "label": "均线 20", "pane": "price", "group": "ma", "scale": "price", "values": [None, 10.0, 10.0, 10, 5.0]}],
        plots=[{"name": "level", "values": [[days[0], 9.2]]}], conditions=[{"label": "x", "true_days": 1, "days": 4}],
        logs=[{"date": None, "level": "info", "text": "hello", "line": None}, {"date": days[1], "level": "warn", "text": "x", "line": 12}])


def test_a_right_record_passes_also_after_json():
    made = record()
    assert validate_record(made) is None and validate_record(json.loads(json.dumps(made, allow_nan=False))) is None
    assert list(made) == list(RunRecord.__annotations__) and made["version"] == contracts.RECORD_VERSION


def test_a_new_record_has_every_key_and_refuses_others():
    needed = {name: record()[name] for name in ("engine_version", "price_mode", "symbol", "ticker", "capital", "strategy", "final_value")}
    made = new_record(**needed, dates=[], bar_dates=[], equity=[])
    validate_record(made)
    assert made["orders"] == [] and made["base_date"] is None and made["logs_dropped"] == 0 and made["seed"] is None
    assert new_record(**needed, dates=[], bar_dates=[], equity=[])["orders"] is not made["orders"]
    with pytest.raises(TypeError, match="needs symbol"):
        new_record(**{name: value for name, value in needed.items() if name != "symbol"}, dates=[], bar_dates=[], equity=[])
    with pytest.raises(TypeError, match="has no caveats"):
        new_record(**needed, dates=[], bar_dates=[], equity=[], caveats=[])


def test_the_two_costs_of_a_fill_may_be_absent_but_only_together():
    made = record()
    for fill in made["fills"]:
        assert not {"spread_cost", "impact_cost"} & set(fill)
    made["fills"][0].update(spread_cost=2.5, impact_cost=0.0)
    validate_record(made)
    for path, wrong in (("spread_cost", {"impact_cost": 1.0}), ("impact_cost", {"spread_cost": 1.0}), ("spread_cost", {"spread_cost": -0.01, "impact_cost": 0.0}),
                        ("impact_cost", {"spread_cost": 0.0, "impact_cost": None}), ("cost", {"cost": 1.0})):
        made = record()
        made["fills"][1].update(wrong)
        with pytest.raises(RecordError) as caught:
            validate_record(made)
        assert caught.value.path == f"fills[1].{path}"


@pytest.mark.parametrize("name", list(RunRecord.__annotations__))
def test_every_missing_field_is_named(name):
    wrong = record()
    del wrong[name]
    with pytest.raises(RecordError, match=f"^{name}: is missing"):
        validate_record(wrong)


@pytest.mark.parametrize("path, value", [
    ("version", 2), ("price_mode", "none"), ("capital", "10000"), ("capital", float("nan")), ("capital", True), ("warmup_rows", 1.0),
    ("warmup_rows", 9), ("base_date", "31.5.2024"), ("base_date", "2024-06-03"), ("base_date", None), ("config", []),
    ("config.slippage_pct", float("inf")), ("config.lot_size", (1,)), ("facts.lot", np.int64(100)), ("strategy.class", None), ("strategy.kind", "x"),
    ("dates[1]", "2024-06-03"), ("dates[1]", "2024-02-30"), ("dates[1]", pd.Timestamp("2024-06-04")), ("bar_dates[2]", "2024-01-01"),
    ("orders[1].id", "o1"), ("orders[1].type", "stopp"), ("orders[1].level", None), ("orders[0].level", 9.0), ("orders[0].quantity", 500.0),
    ("orders[0].quantity", 0), ("orders[1].attached_to", "o3"), ("orders[1].pct", None),
    ("orders[2].pct", 8.0), ("orders[1].changes[0].cause", "luck"), ("orders[2].status", "done"), ("fills[1].no", 1), ("fills[0].order_id", "o9"),
    ("fills[0].order_id", None), ("fills[2].reason", "signal"), ("fills[0].phase", "close"), ("fills[0].quantity", -5), ("fills[0].price", 0),
    ("fills[0].price", None), ("fills[0].fees.commission", "5"), ("fills[0].date", "2024-05-31"),
    ("fills[0].ambiguous", 0), ("fills[0].pnl", 1.0), ("events[0].shares_after", 1000.5), ("events[0].ex_date", "2024-06-06"),
    ("events[0].date", "2024-06-09"), ("events[0].kinds[0]", 1), ("equity[2].date", "2024-06-05"), ("equity[1].shares.A", 500.0),
    ("equity[1].total", float("nan")), ("equity[4].cash", None), ("interest[0][0]", "2024-05-31"), ("interest[0][1]", None), ("interest[0]", ["2024-06-03"]),
    ("unfilled[0].reason", None), ("unfilled[0].lot", {1}), ("first_value.sma20", 5), ("indicators[0].pane", "sub"), ("indicators[0].values", [1.0]),
    ("indicators[0].values[1]", "10"), ("logs[1].level", "error"), ("logs[1].line", 1.5), ("logs_dropped", None), ("caveats", [])])
def test_the_first_wrong_field_is_named(path, value):
    wrong = record()
    *way, last = path.replace("[", ".[").split(".")
    step = lambda key: int(key[1:-1]) if key.startswith("[") else key                                            # noqa: E731
    place = wrong
    for key in way:
        place = place[step(key)]
    place[step(last)] = value
    with pytest.raises(RecordError) as caught:
        validate_record(wrong)
    # Without its base day the record has one row too many: the first row is where the days go apart.
    expected = "equity[0].date" if path == "base_date" and value is None else path
    assert caught.value.path == expected and str(caught.value).startswith(expected + ": ")


def test_rows_out_of_order_or_missing():
    wrong = record()
    wrong["equity"].pop()
    with pytest.raises(RecordError, match="^equity: 4 rows for 5 days"):
        validate_record(wrong)
    wrong = record()
    wrong["fills"][0]["date"], wrong["fills"][1]["date"] = wrong["fills"][1]["date"], wrong["fills"][0]["date"]
    with pytest.raises(RecordError, match=r"^fills\[1\]\.date"):
        validate_record(wrong)


@pytest.mark.parametrize("wrong", [None, [], "x", 5])
def test_what_is_no_record_at_all(wrong):
    with pytest.raises(RecordError, match="^record: expected an object"):
        validate_record(wrong)


def test_a_long_record_is_checked_in_a_moment():
    import time
    made = record()
    days = [when.strftime("%Y-%m-%d") for when in pd.bdate_range("2015-01-01", periods=2600)]
    row = made["equity"][1]
    made.update(base_date=None, dates=days, bar_dates=days, warmup_rows=0, orders=[], fills=[], events=[], interest=[], indicators=[],
                equity=[{**copy.deepcopy(row), "date": when} for when in days])
    began = time.perf_counter()
    validate_record(made)
    assert time.perf_counter() - began < 2.0


# ------------------------------------------------------------------ #
#  Files that were split (step 0): the old names still work
# ------------------------------------------------------------------ #

def test_the_old_names_of_the_split_files_are_the_new_ones():
    from backtesting import sweep
    from backtesting.analyzer import sweep_stats
    from backtesting.strategies import rules, spec
    for name in ("SPEC_VERSION", "EXIT_REASON_LABELS", "INDICATORS", "OPERATORS", "RULE_NAMES", "MAX_PERIOD", "ENTRY_DATE_RANGE", "parse_entry_date",
                 "normalize_spec", "indicator_series", "rule_signal", "uses_indicators", "single_entry", "holds_to_end"):
        assert getattr(rules, name) is getattr(spec, name), name
    for name in ("FEW_TEST_TRADES", "FEW_TRAIN_TRADES", "verdict", "summarise", "_ranked", "_out_of_sample"):
        assert getattr(sweep, name) is getattr(sweep_stats, name), name
    assert rules.RuleStrategy.__module__ == "backtesting.strategies.rules"


def test_a_saved_run_is_fingerprinted_with_the_code_of_its_rules():
    from backtesting.service import signal_dependencies
    from backtesting.strategies.rules import RuleStrategy
    assert "backtesting.strategies.spec" in signal_dependencies(RuleStrategy)
