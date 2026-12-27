"""Random written rules of version 2 on random markets, for comparing the engine's orders with the referee's second derivation of them.

``random_run(seed)`` needs the engine and the rules of version 3 (``ready()``); test_referee_signals.py runs some, tools/backtest_proof.py as
many as asked for."""
import dataclasses
import inspect
import random

from tests.backtesting.random_records import KINDS, random_market


def ready():
    """Whether the engine takes a MarketData and the rules know the indicators of version 2."""
    try:
        from backtesting.engine import BacktestEngine
        from backtesting.strategies.indicators import INDICATORS
    except ImportError:
        return False
    return bool(INDICATORS) and "first_decision" in inspect.signature(BacktestEngine.__init__).parameters


def _operand(dice, like=None):
    """(the indicator, an operand with it): one with the unit of ``like``, when given."""
    from backtesting.strategies.indicators import INDICATORS
    item = dice.choice([entry for entry in INDICATORS.values() if like is None or (entry.unit, entry.difference) == (like.unit, like.difference)])
    out = {"indicator": item.id}
    values = {given.key: dice.randint(max(int(given.min), 1), 25) if given.whole else dice.choice([1.0, 1.5, 2.0, 2.5]) for given in item.args}
    for name, low, high in (("k", 1, 5), ("d", 1, 5), ("fast", 2, 8), ("slow", 9, 20)):
        if name in values:
            values[name] = dice.randint(low, high)
    if item.single:
        out["period"] = values["period"]
    elif item.args:
        out["args"] = values
    if dice.random() < 0.2:
        out["offset"] = dice.randint(1, 5)
    if dice.random() < 0.2:
        out["times"] = dice.choice([0.95, 1.05, 1.5, 0.5])
    return item, out


def _comparison(dice, market):
    from backtesting.strategies.indicators import INDICATORS
    item, left = _operand(dice)
    alike = sum((entry.unit, entry.difference) == (item.unit, item.difference) for entry in INDICATORS.values())
    if dice.random() < 0.3 or alike < 2:
        close = float(market.raw["close"].iloc[len(market.raw) // 2])
        price = close * (dice.uniform(0, 0.02) if item.difference else dice.uniform(0.9, 1.1))
        right = round({"price": price, "shares": 50000.0, "money": 1e6, "percent": dice.uniform(-3, 5), "index": dice.uniform(20, 80)}[item.unit], 3)
    else:
        right = _operand(dice, item)[1]
    return {"rule": "compare", "left": left, "op": dice.choice([">", "<", ">=", "<=", "cross_above", "cross_below"]), "right": right}


def _condition(dice, market, depth=0):
    if depth < 2 and dice.random() < 0.35:
        return {dice.choice(["all", "any"]): [_condition(dice, market, depth + 1) for _ in range(dice.randint(2, 3))]}
    return _comparison(dice, market)


def random_spec(dice, market):
    some = lambda values, share: dice.choice(values) if dice.random() < share else None             # noqa: E731
    spec = {"version": 2, "entry": _condition(dice, market), "exits": [_condition(dice, market) for _ in range(dice.randint(0, 2))],
            "position_pct": dice.choice([100, 100, 50, 30]), "stop_pct": some([5, 8, 12], 0.4), "target_pct": some([10, 20], 0.3),
            "trailing_pct": some([6, 10], 0.3), "max_hold_days": some([1, 3, 10], 0.4), "cooldown_days": some([1, 3, 5], 0.3), "entry_date": None}
    if dice.random() < 0.16:                               # holding, from the start or from a day
        spec.update(entry={"rule": "always"}, entry_date=some([str(day.date()) for day in market.sessions[-40:]], 0.5))
        if dice.random() < 0.7:                            # without a stop it buys over as many days as it takes
            spec.update(stop_pct=None, target_pct=None, trailing_pct=None)
    return spec


def between_ticks(seed, market, share=0.2):
    """In that share of the markets some opening prices lie between two ticks, as in prints of the US and in invented prices. It has dice of
    its own: what a seed gives otherwise stays as it was."""
    dice = random.Random(f"between {seed}")
    if dice.random() >= share:
        return market
    raw = market.raw.copy()
    raw["open"] = [round(low + (high - low) * dice.random(), 5) if dice.random() < 0.5 else opened
                   for opened, high, low in zip(raw["open"], raw["high"], raw["low"])]
    return dataclasses.replace(market, raw=raw)


def random_run(seed):
    """(market, spec, record) of the real engine."""
    from backtesting.broker.simulated import BrokerConfig
    from backtesting.engine import BacktestEngine
    from backtesting.strategies.rules import RuleStrategy
    dice = random.Random(seed)
    market = between_ticks(seed, random_market(dice, dice.choice(list(KINDS)), dice.randint(80, 260))[0])
    spec, mode = random_spec(dice, market), dice.choice(["real"] * 4 + ["qfq", "hfq"])
    config = BrokerConfig(slippage_pct=dice.choice([0.0, 0.0005]), cash_rate=dice.choice([0.0, "market"]) if mode == "real" else 0.0,
                          dividend_tax=dice.choice(["rule", "rule", "none"]), dividend_tax_rate=dice.choice([0.0, 0.1, 0.2]),
                          reinvest_dividends=dice.random() < 0.2, rights=dice.choice(["subscribe", "skip"]))
    engine = BacktestEngine(dice.choice([20000.0, 100000.0, 1e6]), config, use_cache=False, loader=object(),
                            first_decision=dice.choice(["before_start"] * 3 + ["first_bar"]))
    warmup = dice.choice([0, 20, 40])
    engine.add_data(market.ticker, str(market.raw.index[warmup].date()), str(market.sessions[-1].date()), adjust=mode, market=market, warmup=warmup)
    engine.add_strategy(RuleStrategy, spec=spec)
    return market, spec, engine.run().record()
