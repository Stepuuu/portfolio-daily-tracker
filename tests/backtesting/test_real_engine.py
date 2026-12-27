"""What surrounds the account in version 3: the base day, what a strategy may read and send, rules on real prices, halts and limits in the adjusted modes,
the record. The account itself: test_real_golden.py, test_real_order_of_events.py, test_independent.py."""
import json

import numpy as np
import pandas as pd
import pytest

from backtesting.analyzer import referee
from backtesting.broker.ledger import BooksDoNotBalance, months_after
from backtesting.broker.simulated import BrokerConfig, SimulatedBroker
from backtesting.contracts import FutureDataError, InstrumentFacts, MarketData, StrategyError, validate_record
from backtesting.engine import ENGINE_VERSION, BacktestEngine
from backtesting.simulation import account_settings
from backtesting.strategies.base import Strategy
from backtesting.strategies.examples import DualMaStrategy, RsiMeanReversionStrategy, SmaCrossStrategy
from backtesting.strategies.rules import RuleStrategy
from tests.backtesting.real_runs import Script, days, event, fills, free, play, table, totals

D = days(60)
CN = "600000"
CLOSE, SMA3 = {"indicator": "close"}, {"indicator": "sma", "period": 3}


def compare(left, op, right):
    return {"rule": "compare", "left": left, "op": op, "right": right}


def codes(result):
    return {item["code"]: str(item["text"]) for item in result.caveats}


def wave(count=200, seed=3, start=50.0):
    rng = np.random.default_rng(seed)
    close = np.round(start * np.exp(np.cumsum(rng.normal(0, 0.02, count))), 2)
    open_ = np.round(close * np.exp(rng.normal(0, 0.005, count)), 2)
    high, low = np.round(np.maximum(open_, close) * 1.008, 2), np.round(np.minimum(open_, close) * 0.992, 2)
    return table(list(zip(open_, high, low, close)), start="2024-01-02")


def split_market(bars, at, symbol="US:TEST"):
    """The same stock with a 1 : 1 split before bar ``at``: later prices are half."""
    raw = bars.copy()
    raw.iloc[at:, :4] = raw.iloc[at:, :4] / 2
    raw.iloc[at:, 4] *= 2
    return MarketData.build(symbol, raw, [event(str(bars.index[at].date()), share_ratio=1.0)], tick=0.0001)


# ------------------------------------------------------------------ #
#  The base day
# ------------------------------------------------------------------ #

def test_with_a_base_day_the_first_order_fills_on_the_first_day_of_the_window():
    result = play(wave(30), start="2024-01-15", first_decision="before_start", strategy=RuleStrategy, spec={"entry": {"rule": "always"}})
    record = result.record()
    assert (record["base_date"], record["dates"][0], record["warmup_rows"]) == ("2024-01-12", "2024-01-15", 9)
    assert record["equity"][0] == {"date": "2024-01-12", "shares": {}, "mark": {}, "cash": 100_000.0, "receivable": 0.0, "total": 100_000.0}
    assert fills(result)[0][0] == "2024-01-15" and record["orders"][0]["decided_on"] == "2024-01-12"
    period = result.period
    assert (period["base_date"], period["first_date"], period["bars"]) == ("2024-01-12", "2024-01-15", len(record["dates"]))
    assert result.stats.benchmark_return == pytest.approx(wave(30)["close"].iloc[-1] / wave(30)["close"].iloc[8] - 1)


def test_the_default_decides_at_the_first_bar_of_the_window_as_before():
    result = play(wave(30), start="2024-01-15", strategy=RuleStrategy, spec={"entry": {"rule": "always"}})
    assert result.record()["base_date"] is None and result.record()["equity"][0]["date"] == "2024-01-15" and fills(result)[0][0] == "2024-01-16"


def test_the_base_day_waits_for_the_indicators_of_the_rule_and_says_so():
    spec = {"entry": compare(CLOSE, ">", {"indicator": "sma", "period": 20}), "exits": [compare(CLOSE, "<", {"indicator": "sma", "period": 5})]}
    bars = wave(60)
    result = play(bars, start="2024-01-10", first_decision="before_start", strategy=RuleStrategy, spec=spec)
    base = str(bars.index[19].date())
    record = result.record()
    assert record["base_date"] == base and set(record["first_value"].values()) == {base, str(bars.index[4].date())}
    assert base in codes(result)["warmup_short"] and "SMA " in codes(result)["warmup_short"]
    enough = play(bars, start=str(bars.index[40].date()), first_decision="before_start", strategy=RuleStrategy, spec=spec)
    assert enough.record()["base_date"] == str(bars.index[39].date()) and "warmup_short" not in codes(enough)


def test_an_indicator_that_never_has_a_value_does_not_stop_the_run():
    spec = {"entry": compare(CLOSE, ">", {"indicator": "sma", "period": 100})}
    result = play(wave(30), start="2024-01-10", first_decision="before_start", strategy=RuleStrategy, spec=spec)
    assert result.record()["base_date"] == "2024-01-09" and result.record()["first_value"] != {} and None in result.record()["first_value"].values()
    assert "一直没有数值" in codes(result)["warmup_short"] and result.trades == []


def test_without_a_bar_before_the_start_the_base_is_the_first_bar():
    result = play(wave(10), start="2023-06-01", first_decision="before_start", strategy=RuleStrategy, spec={"entry": {"rule": "always"}})
    assert result.record()["base_date"] == "2024-01-02" and fills(result)[0][0] == "2024-01-03"
    assert "2023-06-01 之前没有行情，所以 2024-01-02 收盘后才做第一次决定" in codes(result)["no_day_before"]
    assert "no_day_before" not in codes(play(wave(10), start="2024-01-03", first_decision="before_start", strategy=RuleStrategy, spec={"entry": {"rule": "always"}}))
    with pytest.raises(ValueError, match="first_decision"):
        BacktestEngine(1000.0, first_decision="now")


# ------------------------------------------------------------------ #
#  What a strategy may read
# ------------------------------------------------------------------ #

@pytest.mark.parametrize("read", [
    lambda s: s.data._df, lambda s: s.data.total_bars, lambda s: s.data.is_done, lambda s: s.data.whole_table(), lambda s: s.data.days,
    lambda s: s.data._table, lambda s: s.data.advance(), lambda s: s.data.closes, lambda s: s.get_data("US:TEST")._df, lambda s: setattr(s.data, "_cursor", 3)])
def test_what_lies_behind_the_view_is_refused_with_a_way_out(read):
    with pytest.raises(FutureDataError) as caught:
        play(table([10, 11, 12]), {D[1]: read})
    problem = caught.value.problem
    assert problem["kind"] == "future" and problem["bar_date"] == D[1] and problem["hint"]


def test_a_strategy_reaches_neither_the_engine_nor_the_account():
    def look(s):
        for name in ("broker", "_data_feeds", "loaded_frame"):
            assert not hasattr(s._engine, name)
        held = s.get_position()
        held.quantity = 1e9
        assert s.get_position().quantity == 100

    play(table([10, 10, 10]), {D[0]: lambda s: s.buy(quantity=100), D[1]: look})


def test_copies_of_the_past_in_the_prices_of_today():
    seen = {}

    def look(s):
        window = s.data.history(3)
        seen.update(window=window["close"].tolist(), volume=s.data.get_series("volume").tolist(), before=s.data.close(1), high=s.data.high(2),
                    bar=(s.data.current_bar.close, s.data.current_bar.prev_close, s.data.current_bar.pct_change), sma=s.sma(2), index=s.data.current_index)
        window["close"] = 0.0
        assert s.data.close(1) == 5.0 and s.data.history(3)["close"].tolist() == seen["window"]

    play(table([(10, 12, 10, 10), 10, (5, 5.6, 5, 5.5), 5.5], volume=100), {D[2]: look}, actions=[event(D[2], share_ratio=1.0)])
    assert seen["window"] == [5.0, 5.0, 5.5] and seen["volume"] == [200, 200, 100] and seen["before"] == 5.0 and seen["high"] == 6.0
    assert seen["bar"] == (5.5, 5.0, pytest.approx(10.0)) and seen["sma"] == 5.25 and seen["index"] == 2


def test_the_features_of_the_table_are_as_of_too():
    seen = {}
    bars = wave(80)
    market = split_market(bars, 70)
    look = {str(bars.index[75].date()): lambda s: seen.update(
        {name: s.data.get_factor(name) for name in ("ma_20", "ema_12", "atr_14", "bb_upper_20", "macd_line", "rsi_14", "prev_close", "volume_ma_20", "hist_vol_20")})}
    play(market, look)
    halved, seen = dict(seen), {}
    look = {str(bars.index[75].date()): lambda s: seen.update({name: s.data.get_factor(name) for name in halved})}
    play(bars, look)
    scale = {"rsi_14": 1.0, "hist_vol_20": 1.0, "volume_ma_20": 2.0}
    assert halved == {name: pytest.approx(value * scale.get(name, 0.5), rel=1e-9) for name, value in seen.items()}


def test_the_average_price_of_a_day_is_the_traded_one():
    bars = table([10, 10, 9, 9]).assign(amount=[1.01e7, 1.0e7, 0.91e7, 0.9e7])
    seen = []
    play(bars, {D[2]: lambda s: seen.append(s.data.get_series("vwap").tolist())}, actions=[event(D[2], cash=1.0)])
    assert seen == [[pytest.approx(10.1 * 0.9), pytest.approx(9.0), pytest.approx(9.1)]]


@pytest.mark.parametrize("mode", ["real", "qfq"])
def test_helpers_are_the_indicators_of_the_whole_history(mode):
    from backtesting.factors.technical import TechnicalFactors
    bars, seen = wave(150), {}
    day = str(bars.index[140].date())
    play(bars, {day: lambda s: seen.update(rsi=s.rsi(6), ema=s.ema(30), sma=s.sma(10), high=s.sma(10, "high"), atr=s.atr(5), none=s.sma(200))}, mode=mode)
    close = bars["close"]
    assert seen["rsi"] == pytest.approx(TechnicalFactors.rsi(close, 6).iloc[140]) and seen["ema"] == pytest.approx(TechnicalFactors.ema(close, 30).iloc[140])
    assert seen["sma"] == pytest.approx(close.iloc[131:141].mean()) and seen["high"] == pytest.approx(bars["high"].iloc[131:141].mean())
    assert seen["atr"] == pytest.approx(TechnicalFactors.atr(bars["high"], bars["low"], close, 5).iloc[140]) and np.isnan(seen["none"])


# ------------------------------------------------------------------ #
#  What a strategy may send
# ------------------------------------------------------------------ #

@pytest.mark.parametrize("send, word", [
    (lambda s: s.buy(pct_cash=float("nan")), "pct_cash"), (lambda s: s.buy(quantity="100"), "quantity"), (lambda s: s.buy(quantity=100, weight=0.5), "weight"),
    (lambda s: s.buy(weight=50), "weight"), (lambda s: s.buy(quantity=100, stop_pct=-8), "stop_pct"), (lambda s: s.buy(quantity=100, trailing_pct=100), "trailing_pct"),
    (lambda s: s.buy(quantity=100, not_before="next week"), "not_before"), (lambda s: s.sell(quantity=100, reason="tired"), "reason")])
def test_an_order_that_cannot_be_meant_says_what_to_do(send, word):
    with pytest.raises(StrategyError) as caught:
        play(table([10, 11, 12]), {D[1]: send})
    problem = caught.value.problem
    assert problem["kind"] == "order" and word in problem["message"] and problem["hint"] and problem["bar_date"] == D[1]


def test_an_order_the_broker_refuses_is_in_the_log():
    result = play(table([10, 11, 12]), {D[1]: lambda s: s.buy(quantity=100, order_type="stop", price=9.0)})
    row, = result.record()["logs"]
    assert (row["date"], row["level"]) == (D[1], "warn") and "没有发出" in row["text"] and result.record()["orders"] == []


def test_logs_and_plots_are_in_the_record():
    def write(s):
        s.log("first")
        s.log("second", level="warn")
        s.plot("line", 1.5)
        s.plot("line", 2.5)
        s.plot("line", float("nan"))

    result = play(table([10, 11, 12]), {D[1]: write, D[2]: lambda s: s.plot("line", 3)})
    record = result.record()
    assert [(row["date"], row["level"], row["text"]) for row in record["logs"]] == [(D[1], "info", "first"), (D[1], "warn", "second")]
    assert record["plots"] == [{"name": "line", "values": [[D[1], 2.5], [D[2], 3.0]]}] and record["logs_dropped"] == 0


def test_only_so_many_lines_of_a_log_are_kept(monkeypatch):
    from backtesting.strategies import base
    monkeypatch.setattr(base, "MAX_LOG_ROWS", 5)
    result = play(table([10] * 10), {day: lambda s: s.log("x") for day in D[:10]})
    assert (len(result.record()["logs"]), result.record()["logs_dropped"]) == (5, 5)


def test_a_strategy_may_name_the_reason_of_a_trade_and_change_nothing_else():
    class Marks(Script):
        def on_trade(self, trade):
            trade.reason, trade.price, trade.fees["commission"] = "my own", 1.0, 99.0

    result = play(table([10, 10, 11, 11]), {D[0]: lambda s: s.buy(quantity=100), D[1]: lambda s: s.close_position(reason="max_hold")}, strategy=Marks)
    assert [(trade.reason, trade.price, trade.fees) for trade in result.trades] == [("my own", 10.0, {}), ("my own", 11.0, {})]
    assert [row["reason"] for row in result.record()["fills"]] == ["signal", "signal"], "the record knows its own reasons only"


def test_reasons_and_withdrawn_orders_are_in_the_record():
    plan = {D[0]: lambda s: s.buy(quantity=100), D[1]: lambda s: s.set_stop(5.0), D[2]: lambda s: s.cancel_order(s.get_pending_orders()[0]),
            D[3]: lambda s: s.close_position(reason="max_hold")}
    result = play(table([10] * 6), plan)
    stop = result.record()["orders"][1]
    assert (stop["type"], stop["quantity"], stop["level"], stop["status"], stop["reason"]) == ("stop", None, 5.0, "cancelled", "cancelled")
    assert stop["changes"] == [{"date": D[2], "quantity": None, "level": 5.0, "cause": "strategy"}]
    assert fills(result)[-1][-1] == "max_hold"


# ------------------------------------------------------------------ #
#  Rules on real prices
# ------------------------------------------------------------------ #

def trades_of(result):
    return [(fill["date"], fill["side"], fill["reason"]) for fill in result.record()["fills"]]


@pytest.mark.parametrize("cls, given", [
    (RuleStrategy, {"spec": {"entry": compare(CLOSE, ">", {"indicator": "sma", "period": 10}), "exits": [compare(CLOSE, "<", {"indicator": "sma", "period": 10})],
                             "stop_pct": 4, "trailing_pct": 6, "target_pct": 9, "max_hold_days": 12}}),
    (RuleStrategy, {"spec": {"entry": compare({"indicator": "rsi", "period": 6}, "<", 40), "exits": [compare({"indicator": "rsi", "period": 6}, ">", 60)]}}),
    (SmaCrossStrategy, {"fast_period": 4, "slow_period": 12}), (DualMaStrategy, {"short_period": 5, "long_period": 15, "atr_period": 5}),
    (RsiMeanReversionStrategy, {"rsi_period": 5, "rsi_oversold": 45, "rsi_overbought": 60, "ma_filter_period": 10})])
def test_a_split_or_a_dividend_makes_no_signal(cls, given):
    """The same market with a split in it (prices so high that a tick hardly matters): the same trades on the same days."""
    count = 0
    for at in (60, 90, 131):
        bars = wave(200, seed=at, start=5000.0)
        config = free(enforce_price_limits=False)
        plain, after = (play(data, strategy=cls, config=config, capital=100_000_000, **given) for data in (bars, split_market(bars, at)))
        assert trades_of(after) == trades_of(plain)
        assert totals(after)[-1] == pytest.approx(totals(plain)[-1], rel=2e-3)
        assert "stale_levels" not in codes(after)
        count += len(plain.trades)
    assert count >= 6


def test_a_fixed_price_in_a_rule_is_compared_with_the_price_of_the_day():
    # 10 -> 5 by a split: "close below 6" is true from the split on, and not before.
    result = play(table([10, 10, 5, 5, 5]), strategy=RuleStrategy, spec={"entry": compare(CLOSE, "<", 6)}, actions=[event(D[2], share_ratio=1.0)])
    assert fills(result)[0][0] == D[3]


@pytest.mark.parametrize("mode", ["real", "qfq", ""])
def test_equal_numbers_are_neither_above_nor_below(mode):
    # The average of three equal closes is not exactly the close in floating point.
    bars = table([10, 0.1 + 0.2, 0.3, 0.3, 0.3, 0.3, 0.3], dates=D[:7])
    for op, bought in ((">", False), ("<", False), (">=", True), ("<=", True)):
        result = play(bars, strategy=RuleStrategy, spec={"entry": compare(CLOSE, op, SMA3)}, mode=mode, start=D[4], warmup=4, config=free(enforce_price_limits=False),
                      symbol="US:TEST")
        assert bool(result.trades) is bought, op


def test_a_strategy_that_remembers_a_price_is_warned_about_an_ex_date_it_held_over():
    class Remembers(Strategy):
        name = "Remembers"

        def on_init(self):
            self.entry = None

        def on_bar(self):
            if self.entry is None:
                self.buy(quantity=100)
                self.entry = self.data.close()

    given = dict(actions=[event(D[2], share_ratio=1.0)], strategy=Remembers)
    bars = table([10, 10, 5, 5])
    assert D[2] in codes(play(bars, **given))["stale_levels"]
    Remembers.remembers_prices = False                     # the static check found none
    assert "stale_levels" not in codes(play(bars, **given))
    del Remembers.remembers_prices
    small = play(table([10, 10, 9.99, 9.99]), strategy=Remembers, actions=[event(D[2], cash=0.01)])
    assert "stale_levels" not in codes(small)


def test_orders_do_not_depend_on_what_comes_later():
    """The check PROOF builds, by hand: other bars after a day, the same orders up to it."""
    bars = wave(160, seed=8)
    market = split_market(bars, 90)
    spec = {"entry": compare(CLOSE, ">", {"indicator": "ema", "period": 8}), "exits": [compare(CLOSE, "<", {"indicator": "sma", "period": 8})], "trailing_pct": 5}

    def orders(data, last):
        record = play(data, strategy=RuleStrategy, spec=spec, start="2024-02-01", first_decision="before_start").record()
        return [(row["decided_on"], row["side"], row["type"], row["quantity"], row["level"], row["pct"]) for row in record["orders"] if row["decided_on"] <= last]

    for cut in (60, 89, 90, 120):
        last = str(market.raw.index[cut].date())
        later = market.raw.iloc[cut + 1:].copy()
        later.iloc[:, :4] *= 1.7
        whole = orders(market, last)
        assert whole and orders(market.with_future(last, later), last) == whole == orders(market.cut(last, keep_sessions=True), last)


# ------------------------------------------------------------------ #
#  The adjusted modes
# ------------------------------------------------------------------ #

def test_limits_are_tested_on_the_traded_prices_in_every_mode():
    # The traded close goes 10.00 -> 11.00 (limit up all day); on the adjusted scale 5.4545 -> 6.00 its rounding would hide it at such prices.
    bars = table([10, 10, (11, 11, 11, 11), 11.5, 5.75])
    market = MarketData.build("SHA:600000", bars, [event(D[4], share_ratio=1.0)])
    for mode in ("real", "qfq", "hfq", ""):
        result = play(market, {D[1]: lambda s: s.buy(quantity=100)}, symbol=CN, mode=mode)
        assert fills(result) == [] and [row["reason"] for row in result.record()["unfilled"]] == ["limit_up"], mode


def test_a_fill_at_the_limit_of_an_adjusted_bar_is_the_limit_on_its_scale():
    bars = table([10, (10.99, 11.0, 10.5, 10.8), 10.8, 5.4])
    market = MarketData.build("SHA:600000", bars, [event(D[3], share_ratio=1.0)])
    result = play(market, {D[0]: lambda s: s.buy(quantity=100)}, symbol=CN, mode="qfq", config=free(slippage_pct=0.01))
    assert fills(result)[0][3] == pytest.approx(5.5)


@pytest.mark.parametrize("mode", ["qfq", ""])
def test_the_other_modes_book_no_events_and_the_real_one_does(mode):
    market = MarketData.build("US:TEST", table([10, 10, 9, 9]), [event(D[2], cash=1.0)])
    other = play(market, {D[0]: lambda s: s.buy(quantity=100)}, mode=mode)
    assert other.record()["events"] == [] and other.record()["price_mode"] == mode
    assert totals(other)[-1] == (100_000 if mode == "qfq" else 99_900)
    assert len(play(market, {D[0]: lambda s: s.buy(quantity=100)}).record()["events"]) == 1


def test_interest_and_same_day_protection_work_in_the_adjusted_modes_too():
    bars = table([10, (10, 10, 9, 9.5), 9.5, 9.5])
    result = play(bars, {D[0]: lambda s: s.buy(quantity=100, stop_pct=8)}, mode="qfq", config=free(cash_rate=0.365))
    assert fills(result)[-1] == (D[1], "sell", 100, 9.2, "stop")
    assert [day for day, _ in result.record()["interest"]] == D[1:4]


def test_real_and_adjusted_prices_do_not_mix_in_one_run():
    engine = BacktestEngine(1000.0, free(), use_cache=False, loader=object())
    engine.add_data("US:AAA", "", "", adjust="real", df=table([10, 10]), warmup=0)
    with pytest.raises(ValueError, match="real"):
        engine.add_data("US:BBB", "", "", adjust="qfq", df=table([10, 10]), warmup=0)


# ------------------------------------------------------------------ #
#  The record, the settings, the books
# ------------------------------------------------------------------ #

def test_the_record_is_plain_json_with_the_settings_and_the_facts():
    result = play(wave(40), strategy=RuleStrategy, spec={"entry": compare(CLOSE, ">", SMA3)}, symbol=CN, config=BrokerConfig(cash_rate=0.02, dividend_tax="rule"),
                  facts=InstrumentFacts(name="Test", limit_class="main"))
    record = json.loads(json.dumps(result.record()))
    validate_record(record)
    assert record == result.record() and record["engine_version"] == ENGINE_VERSION == "3.0.1"
    assert record["config"]["cash_rate"] == 0.02 and record["config"]["dividend_tax"] == "rule" and record["config"]["fee_schedule"] is None
    assert record["facts"]["limit_class"] == "main" and record["strategy"]["class"] == "RuleStrategy" and record["parameters"]["spec"]["entry"]["op"] == ">"
    line, = record["indicators"]
    assert line["scale"] == "price" and line["values"][:2] == [None, None] and line["values"][2] == pytest.approx(wave(40)["close"].iloc[:3].mean())


@pytest.mark.parametrize("given", [{"dividend_tax": "yes"}, {"rights": "sell"}, {"cash_rate": "high"}, {"cash_rate": -0.1}, {"dividend_tax_rate": 1.0}])
def test_wrong_settings_are_refused(given):
    with pytest.raises(ValueError):
        BrokerConfig(**given)


def test_facts_of_one_run_do_not_reach_the_next():
    config = free()
    lots = []
    for facts in (InstrumentFacts(lot=500, lot_source="exchange"), None):
        result = play(table([10, 10, 10]), {D[0]: lambda s: s.buy(pct_cash=1.0)}, capital=12_000, symbol="HKG:00700", config=config, facts=facts)
        lots.append(fills(result)[0][2])
    assert lots == [1000, 1200]


def test_books_that_do_not_balance_stop_the_run():
    broker = SimulatedBroker(1000.0, free())
    broker.use_real_prices("US:TEST")
    broker.ledger.buy("US:TEST", D[0], 10, 10.0, 0.0)
    broker.ledger.check()
    broker.ledger.positions["US:TEST"].quantity = 11
    with pytest.raises(BooksDoNotBalance, match="US:TEST"):
        broker.ledger.check()
    broker.ledger.positions["US:TEST"].quantity = 10
    broker.ledger.cash += 1
    with pytest.raises(BooksDoNotBalance, match="901.00"):
        broker.ledger.check()


def test_a_purchase_uses_the_last_cent():
    # 100 x 9.99 + 0.99 (fee) = 999.99; floats would say it is a little more.
    result = play(table([9.99, 9.99, 9.99]), {D[0]: lambda s: s.buy(pct_cash=1.0)}, capital=999.99,
                  config=free(min_commission=0.99, fee_schedule=None))
    assert fills(result)[0][2] == 100 and result.record()["equity"][-1]["cash"] == 0.0


@pytest.mark.parametrize("day, months, expected", [("2024-01-31", 1, "2024-02-29"), ("2023-01-31", 1, "2023-02-28"), ("2024-02-29", 12, "2025-02-28"), ("2024-12-15", 1, "2025-01-15")])
def test_a_month_later(day, months, expected):
    assert months_after(day, months) == expected


def test_a_reverse_split_keeps_what_each_lot_was_paid():
    # Two lots of 150 and 50; 1.00 paid to the first only; 1 for 10 leaves 15 and 5: the first still answers for 150.00 of dividends.
    broker = SimulatedBroker(100_000.0, free(dividend_tax="rule"))
    broker.use_real_prices(CN)
    ledger = broker.ledger
    ledger.buy(CN, D[0], 150, 10.0, 0.0)
    ledger.marks[CN] = 10.0
    ledger.book_event(CN, D[1], event(D[1], cash=1.0), "skip")
    ledger.buy(CN, D[2], 50, 9.0, 0.0)
    ledger.book_event(CN, D[3], event(D[3], share_ratio=-0.9), "skip")
    assert [(lot.shares, float(lot.shares * sum(cash for cash, _ in lot.dividends))) for lot in ledger.lots[CN]] == [(15, 150.0), (5, 0.0)]
    pnl, tax = ledger.sell(CN, D[4], 20, 90.0, 0.0, taxed=True)
    assert tax == 30.0
    ledger.settle(D[4])
    ledger.check()


@pytest.mark.parametrize("slippage", [0.0, 0.0001])
def test_an_opening_price_between_two_ticks_is_filled_at_the_worse_tick_and_both_programs_say_so(slippage):
    """The contract (contracts.py, prices): a fill is on the tick, against the trader. Nobody can trade at 10.004 where the tick is a cent."""
    market = MarketData.build(CN, table([10.0, (10.004, 10.2, 9.9, 10.1), (10.006, 10.2, 9.9, 10.1), 10.0]))
    config = free(slippage_pct=slippage)
    result = play(market, {D[0]: lambda s: s.buy(quantity=100), D[1]: lambda s: s.close_position()}, symbol=CN, config=config)
    assert [row[3] for row in fills(result)] == [10.01, 10.0]
    report = referee.check(result.record(), market, config=account_settings(config), capital=100_000.0)
    assert [row for row in report.problems if row["code"] in ("price", "basis", "tick", "outside_day")] == []             # its fees are the real ones


def test_pandas_timestamps_and_strings_are_the_same_day():
    result = play(table([10, 10, 10]), {D[0]: lambda s: s.buy(quantity=100, not_before=pd.Timestamp(D[2]))})
    assert fills(result)[0][0] == D[2]


def test_every_mode_starts_on_the_same_day_with_the_same_history():
    bars = wave(120)
    market = split_market(bars, 70)
    spec = {"entry": compare(CLOSE, ">", {"indicator": "ema", "period": 10})}
    runs = [play(market, strategy=RuleStrategy, spec=spec, mode=mode, start="2024-03-01", first_decision="before_start").record() for mode in ("real", "qfq", "hfq")]
    assert len({(record["base_date"], record["warmup_rows"], tuple(record["dates"])) for record in runs}) == 1
    days_ = [[row["decided_on"] for row in record["orders"] if row["side"] == "buy"] for record in runs]
    assert days_[0] == days_[1] == days_[2] and days_[0]
