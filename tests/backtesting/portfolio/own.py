"""Runs of the second program alone (portfolio/referee.py), and what it works out written as a record: for tests that need a whole run of other stocks,
other settings, or of a program with a planted mistake.

    asked(name)                     what the public run ``name`` was asked, as arguments of check and work_out
    record_of(worked)               a PortfolioRecord
    stock(ticker, rows, ...)        a Holding of a few invented bars"""
from decimal import Decimal

import pandas as pd

from backtesting.broker import BrokerConfig
from backtesting.contracts import CorporateAction, MarketData
from backtesting.portfolio import referee
from backtesting.portfolio.contracts import PLACES, PORTFOLIO_VERSION, Holding, Schedule
from tests.backtesting.portfolio.cases import END, MONTH_ENDS, RATES, RUNS, START, by_ticker, configs, holdings


def asked(name):
    """({stocks, rates, costs, exchange_cost, capital, method or parts ...}, whether it is a hold line)."""
    run, method = RUNS[name], dict(RUNS[name].method)
    common = dict(stocks=holdings(run.codes), rates=RATES, costs=configs(run), exchange_cost=run.exchange_cost, capital=run.capital)
    weights = by_ticker(method["weights"]) if "weights" in method else None
    if method["kind"] == "hold":
        return {**common, "parts": weights}, True
    schedule = Schedule("day", method.pop("band")) if method["kind"] == "band" else Schedule("month")
    kind = "fixed" if method["kind"] == "band" else method["kind"]
    return {**common, "method": {**method, "kind": kind, **({"weights": weights} if weights else {})}, "schedule": schedule,
            "leave_small": run.leave_small, "retry": run.retry, "ends": MONTH_ENDS}, False


def worked(name, **other):
    """The public run ``name`` by the second program; a run of given days takes its decisions from there."""
    what, holds = asked(name)
    what.update(other)
    if holds:
        return referee.work_out_hold(base=START, last=END, **what)
    days = RUNS[name].method.get("days") if RUNS[name].method["kind"] == "given" else None
    what.setdefault("decisions", {day: by_ticker(weights) for day, weights in days.items()} if days else None)
    return referee.work_out(base=START, last=END, **what)


def _plain(value):
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, dict):
        return {key: _plain(part) for key, part in value.items()}
    return [_plain(part) for part in value] if isinstance(value, (list, tuple)) else value


def record_of(done):
    orders = [{"id": f"o{number}", **{name: getattr(order, name) for name in ("decided", "ticker", "side", "shares", "filled", "status")}, "tries": _plain(order.tries)}
              for number, order in enumerate(done.orders, 1)]
    if not orders:                               # the hold line: one for each stock
        bought = {}
        for fill in done.fills:
            bought[fill["ticker"]] = bought.get(fill["ticker"], 0) + fill["shares"]
        orders = [{"id": f"o{number}", "decided": done.dates[0], "ticker": ticker, "side": "buy", "shares": shares, "filled": shares, "status": "filled", "tries": []}
                  for number, (ticker, shares) in enumerate(bought.items(), 1)]
    order_of = {(order["decided"], order["ticker"], order["side"]): order["id"] for order in orders if order["status"] != "not_sent"}
    same = {name: _plain(getattr(done, name)) for name in ("home", "capital", "dates", "cash", "owed", "value", "held", "marks", "rates", "decisions", "events",
                                                           "earned", "exchange", "spent")}
    return {"version": PORTFOLIO_VERSION, "engine_version": "test", "tickers": list(done.held), "base_date": done.dates[0], **same, "orders": orders, "notes": [],
            "fills": [{**_plain(fill), "order": order_of[fill["decided"], fill["ticker"], fill["side"]]} for fill in done.fills]}


def stock(ticker, rows, *, place="CN", actions=(), sessions=None, name=None, facts=None):
    """``rows``: {day: (open, high, low, close, volume)}, or a number for a quiet day at that price with 10 million shares."""
    whole = {day: (row, row, row, row, 10_000_000) if isinstance(row, (int, float)) else row for day, row in rows.items()}
    frame = pd.DataFrame([list(map(float, row)) for row in whole.values()], columns=["open", "high", "low", "close", "volume"], index=pd.DatetimeIndex(list(whole)))
    market = MarketData.build(ticker, frame, [CorporateAction(**action) for action in actions], sessions=sessions, facts=facts)
    return Holding(ticker, name or ticker, PLACES[place], place, market)


def plain_costs(**settings):
    """No commission, no costs, no tax on dividends; the stamp duty and levies of the market are always there."""
    settings = {"commission_buy": 0.0, "commission_sell": 0.0, "min_commission": 0.0, "slippage_pct": 0.0, "cost_model": "none", "rights": "skip",
                "sell_retry_bars": 10 ** 6, **settings}
    return {place: BrokerConfig(**settings) for place in PLACES}


def weekdays(first, count):
    return pd.bdate_range(first, periods=count).strftime("%Y-%m-%d").tolist()
