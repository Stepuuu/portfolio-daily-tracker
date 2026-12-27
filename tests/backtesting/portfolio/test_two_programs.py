"""The account (portfolio/engine.py) read by the second program (portfolio/referee.py): the public runs, the golden rows, and random portfolios of invented
stocks with halts, limits, thin days, splits, dividends and late listings. Nobody may differ by a share or a cent."""
import dataclasses
import os
import random

import numpy as np
import pandas as pd
import pytest

from backtesting.broker import BrokerConfig
from backtesting.contracts import CorporateAction, MarketData
from backtesting.portfolio import engine, methods, referee
from backtesting.portfolio.calendar import account_days, base_day, decision_days, open_after
from backtesting.portfolio.contracts import PLACES, Holding, Schedule, validate_portfolio
from backtesting.portfolio.rates import Rates
from tests.backtesting.portfolio.cases import RUNS, holdings, reference
from tests.backtesting.portfolio.own import asked
from tests.backtesting.portfolio.test_account import GOLD, ROWS, play
from tests.backtesting.portfolio.test_referee import GOLDEN, golden

MARKETS = {"CN": ("SHA:600{:03d}", "SHE:300{:03d}", "SHA:688{:03d}"), "HK": ("HKG:0{:04d}",), "US": ("NYSE:Z{:s}",)}


def problems(report):
    return [(row["code"], row["date"], row["symbol"], row["got"], row["expected"]) for row in report.problems]


@pytest.mark.parametrize("name", RUNS)
def test_a_public_run(name):
    what, holds = asked(name)
    assert problems((referee.check_hold if holds else referee.check)(play(RUNS[name]), **what)) == []


@pytest.mark.skipif(GOLD is None, reason="PDT_REFERENCE is not set")
@pytest.mark.parametrize("name", sorted(set(ROWS) & set(GOLDEN)))
def test_a_golden_row(name):
    case, start, end, days, changes = ROWS[name][0]()
    made = play(case, holdings(case.codes, GOLD, **changes), start, end, days, GOLD, engine_rates())
    codes, method, other, *_ = GOLDEN[name]
    what, _ = golden(codes, method, **other)
    assert problems((referee.check_hold if method == "hold" else referee.check)(made, **what)) == []


def engine_rates():
    from tests.backtesting.portfolio.cases import Rates as Invented
    return Invented(reference())


# ---- random portfolios ------------------------------------------------------------------------------------------------------------- #

def a_stock(dice, number, place, days):
    """A random walk on whole cents. Now and then a halt, a day at the limit, a day on which hardly anybody trades, a dividend, a split."""
    code = dice.choice(MARKETS[place])
    ticker = code.format("ABCDEFGHJ"[number % 9] + "KLMNPQRST"[number // 9 % 9] if place == "US" else number)
    kept = list(days[dice.randrange(0, len(days) // 2) if dice.random() < 0.3 else 0:])
    for _ in range(dice.choice([0, 0, 1, 2])):
        at = dice.randrange(5, len(kept) - 12)
        del kept[at:at + dice.choice([1, 3, 10])]
    price, daily, volume = dice.choice([3.0, 12.0, 80.0, 900.0]), dice.choice([0.01, 0.03]), dice.choice([2e4, 5e5, 2e7])
    limit = 0.1 if ticker.startswith("SHA:600") else 0.2 if place == "CN" else 9.0
    actions, events = [], {kept[dice.randrange(8, len(kept))]: dice.choice(["cash", "cash", "split", "join"]) for _ in range(dice.choice([0, 1, 3]))}
    rows = []
    for at, day in enumerate(kept):
        kind = events.get(day) if at else None
        if kind == "cash":
            cash = max(round(price * 0.03, 2), 0.01)
            actions.append(CorporateAction(ex_date=day, cash=cash, pay_date=kept[min(at + dice.choice([0, 4, 40]), len(kept) - 1)]))
            price -= cash
        elif kind:
            ratio = 1.0 if kind == "split" else -0.9
            actions.append(CorporateAction(ex_date=day, share_ratio=ratio))
            price = price / (1 + ratio)
        before = round(price, 2)
        wild = dice.random() < 0.02 and at
        move = (dice.choice([-1, 1]) * min(limit, 0.3)) if wild else dice.gauss(0, daily)
        top, floor = round(before * (1 + limit), 2), max(round(before * (1 - limit), 2), 0.01)
        close = min(max(round(before * (1 + move), 2), floor), top)
        opened = close if wild and dice.random() < 0.6 else min(max(round(before * (1 + dice.gauss(0, daily / 3)), 2), floor), top)
        rows.append([opened, max(opened, close), min(opened, close), close, volume * dice.choice([1, 1, 1, 0.02]) * dice.uniform(0.5, 1.5) // 1])
        price = close
    frame = pd.DataFrame(rows, columns=["open", "high", "low", "close", "volume"], index=pd.DatetimeIndex(kept), dtype=float)
    return Holding(ticker, ticker, PLACES[place], place, MarketData.build(ticker, frame, actions, sessions=[day for day in days if day >= kept[0]]))


def a_portfolio(seed, poor=False):
    """(the record of the account, what the second program is told) of a method, and the same of its hold line. ``poor``: hardly any money, large fees."""
    dice = random.Random(seed)
    places = dice.choice([["CN"], ["CN"], ["HK"], ["US"], ["CN", "HK"], ["CN", "HK", "US"]])
    weekdays = pd.bdate_range("2023-01-02", periods=260).strftime("%Y-%m-%d").tolist()
    open_on = {place: [day for day in weekdays if random.Random(f"{place}{day}").random() > 0.03] for place in places}
    stocks = [a_stock(dice, 10 * seed % 900 + number + 1, places[number % len(places)], open_on[places[number % len(places)]]) for number in range(dice.randint(2, 7))]
    tickers = [stock.ticker for stock in stocks]
    capital = dice.choice([20_000.0, 150_000.0, 1_000_000.0, 30_000_000.0])
    model = dice.choice([dict(cost_model="size", cost_times=dice.choice([0.5, 1.0, 2.0])), dict(cost_model="none"), dict(cost_model="fixed", slippage_pct=0.0005)])
    costs = {place: BrokerConfig(**{"slippage_pct": 0.0, **model}, dividend_tax="rule", dividend_tax_rate=0.0 if place == "CN" else dice.choice([0.0, 0.1]),
                                 commission_buy=dice.choice([None, 0.0003]), commission_sell=None, rights="skip", sell_retry_bars=10 ** 9) for place in PLACES}
    if poor:
        capital, costs = dice.choice([300.0, 900.0, 4000.0]), {place: dataclasses.replace(config, min_commission=dice.choice([20.0, 100.0])) for place, config in costs.items()}
    exchange, small, rates = dice.choice([0.0, 0.002]), dice.choice([0.0, 0.1]), Rates()
    start = base_day(stocks, dice.choice(weekdays[20:80]))
    end = dice.choice(weekdays[-40:])
    line = [day for day in account_days(stocks) if start <= day <= end]
    raw = np.array([dice.random() for _ in tickers])
    weights = {ticker: round(float(part) * dice.choice([1.0, 0.8]), 2) for ticker, part in zip(tickers, raw / raw.sum() * 0.96)}
    every, kind, band = dice.choice(["week", "month", "quarter"]), dice.choice(["fixed", "band", "top", "above"]), dice.choice([0.02, 0.05])
    days = decision_days(line, every, open_after(stocks))
    if kind == "band":
        method, schedule, decide, small = {"kind": "fixed", "weights": weights}, Schedule("day", band), methods.band(weights, band), 0.0
    elif kind == "fixed":
        method, schedule, decide = {"kind": "fixed", "weights": weights}, Schedule(every), methods.fixed(weights, days)
    elif kind == "top":
        method = {"kind": "top", "count": dice.randint(1, len(tickers)), "lookback": dice.choice([5, 20]), "skip_falling": dice.random() < 0.7}
        schedule, decide = Schedule(every), methods.top(method["count"], method["lookback"], days, method["skip_falling"])
    else:
        method, schedule = {"kind": "above", "days": dice.choice([5, 20])}, Schedule(every)
        decide = methods.above(method["days"], days)
    common, there = dict(costs=costs, exchange_cost=exchange, capital=capital, rates=rates), dict(start=start, end=end)
    made = engine.run(stocks, decide, leave_small=small, **common, **there)
    held = engine.hold(stocks, weights, **common, **there)
    return (made, dict(stocks=stocks, leave_small=small, method=method, schedule=schedule, **common)), (held, dict(stocks=stocks, parts=weights, **common))


@pytest.mark.parametrize("seed", range(int(os.environ.get("PDT_PORTFOLIOS_FROM", 0)), int(os.environ.get("PDT_PORTFOLIOS_TO", 40))))
def test_random_portfolios(seed):
    (made, told), (held, told_hold) = a_portfolio(seed)
    for record in (made, held):
        validate_portfolio(record)
    assert problems(referee.check(made, **told)) == []
    assert problems(referee.check_hold(held, **told_hold)) == []


def test_accounts_with_hardly_any_money():
    """Fees that are more than the shares are worth: the books balance, and both programs refuse the same sales."""
    refused = 0
    for seed in range(60):
        (made, told), (held, told_hold) = a_portfolio(seed, poor=True)
        validate_portfolio(made)
        refused += sum(row["reason"] == "fees_unpaid" for order in made["orders"] for row in order["tries"])
        assert problems(referee.check(made, **told)) == [] and problems(referee.check_hold(held, **told_hold)) == [], seed
    assert refused
