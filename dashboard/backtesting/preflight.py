"""What can be said about a run before it is made (``Preflight`` of the pages contract): whether one lot can be paid, which bars are stored,
the first day of a decision and of a fill, and every setting in words.

Reads only what is stored: nothing is downloaded, nothing is written and no code of a person is executed."""
from __future__ import annotations

import logging
import math
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd

from backtesting import summary
from backtesting.broker import market_rules
from backtesting.contracts import MarketData
from backtesting.data.repository import BarsUnavailableError
from backtesting.run_plan import DEFAULT_CAPITAL, Plan
from backtesting.run_settings import settings_of
from backtesting.simulation import stored
from core.texts import msg

logger = logging.getLogger(__name__)

LOTS_TO_SPREAD = 3                               # the capital that is suggested pays so many lots at the last close
FEES_ON_TOP = 1.01                               # a purchase costs a little more than its shares


def suggested_capital(cost: float, dearest: float = 0.0) -> float:
    """The first of 1, 2, 5 x 10^k that pays three lots at ``cost`` each, and one on the day it was ``dearest``."""
    aim = max(LOTS_TO_SPREAD * cost, FEES_ON_TOP * dearest)
    power = 10 ** math.floor(math.log10(aim)) if aim > 0 else 1
    return float(next(step * power for step in (1, 2, 5, 10) if step * power >= aim * (1 - 1e-12)))


def _scaled(plan: Plan, market: MarketData, column: str) -> pd.Series:
    """The prices of the plan's period as its mode has them."""
    scale = market.factors / market.factors.iloc[-1] if plan.adjust == "qfq" else market.factors if plan.adjust == "hfq" else 1.0
    prices = market.raw[column] * scale
    return prices[(prices.index >= pd.Timestamp(plan.start)) & (prices.index <= pd.Timestamp(plan.end))]


def enough_capital(plan: Plan, market: MarketData) -> float:
    """What the service takes when nobody typed a capital: the usual 100,000, or the suggested one when a lot costs more than that on any day
    of the period."""
    closes, highs = _scaled(plan, market, "close"), _scaled(plan, market, "high")
    if not len(closes):
        return DEFAULT_CAPITAL
    lot = market_rules.lot_rule(plan.symbol.ticker, plan.market_code, plan.broker.get("lot_size"), plan.facts).minimum
    dearest = lot * float(highs.max())
    return DEFAULT_CAPITAL if FEES_ON_TOP * dearest <= DEFAULT_CAPITAL else suggested_capital(lot * float(closes.iloc[-1]), dearest)


def fit_capital(plan: Plan, market: Optional[MarketData]) -> None:
    """Give a plan without a typed capital the one that is enough. A typed one is never changed; it counts as chosen when it is another than
    that. A rerun keeps the amount of the saved run."""
    if market is None or not len(market.raw) or plan.legacy or plan.rerun_of is not None:
        return
    enough = enough_capital(plan, market)
    if plan.capital_auto:
        plan.capital = enough
    plan.chosen = plan.chosen - {"capital"} if plan.capital == enough else plan.chosen | {"capital"}


def capital_fix(plan: Plan, capital: float) -> Dict[str, Any]:
    """The button that puts a too small capital right."""
    return {"label": msg("改成 {money}", money=summary.money(capital, plan.symbol.currency)), "set": {"capital": capital}}


def lot_of(plan: Plan, market: Optional[MarketData]) -> Tuple[Dict[str, Any], Optional[Dict[str, Any]]]:
    """(``lot`` of the contract, the Note about it or None). bad: one lot costs more than the capital on every day of the period, so nothing
    can be bought; warn: on the last day, or on some days; unknown: no stored bars. A price of an adjusted run is an adjusted one."""
    rule = market_rules.lot_rule(plan.symbol.ticker, plan.market_code, plan.broker.get("lot_size"), plan.facts)
    facts = plan.facts
    source = "assumed" if rule.assumed else "exchange" if facts is not None and facts.lot_source == "exchange" and plan.broker.get("lot_size") is None else "rule"
    out = {"shares": rule.minimum, "source": source, "cost": None, "on": None, "suggested_capital": None}
    if market is None or not len(market.raw):
        return out, {"id": "lot", "status": "unknown", "text": msg("还没有行情，不知道一手要多少钱。"), "fix": None}
    inside, highs = _scaled(plan, market, "close"), _scaled(plan, market, "high")
    if not len(inside):
        return out, None
    cost, day = rule.minimum * float(inside.iloc[-1]), inside.index[-1].strftime("%Y-%m-%d")
    lowest, dearest = rule.minimum * float(inside.min()), rule.minimum * float(highs.max())
    out.update(cost=round(cost, 2), on=day, suggested_capital=suggested_capital(cost, dearest))
    money = lambda value: summary.money(value, plan.symbol.currency)                               # noqa: E731
    fix = capital_fix(plan, out["suggested_capital"])
    if lowest > plan.capital:
        return out, {"id": "lot", "status": "bad", "fix": fix, "text": msg(
            "本金 {capital} 买不起一手：{shares} 股最便宜的一天也要约 {cost}（{day} 收盘价）。", capital=money(plan.capital), shares=rule.minimum, cost=money(lowest),
            day=inside.idxmin().strftime("%Y-%m-%d"))}
    if cost > plan.capital:
        return out, {"id": "lot", "status": "warn", "fix": fix, "text": msg(
            "按最近的收盘价，本金 {capital} 买不起一手：{shares} 股约 {cost}（{day}）。早些日子买得起。", capital=money(plan.capital), shares=rule.minimum,
            cost=money(cost), day=day)}
    if dearest > plan.capital:
        return out, {"id": "lot", "status": "warn", "fix": fix, "text": msg(
            "有些日子本金 {capital} 买不起一手：最贵时 {shares} 股要 {cost}（{day}）。", capital=money(plan.capital), shares=rule.minimum, cost=money(dearest),
            day=highs.idxmax().strftime("%Y-%m-%d"))}
    if rule.assumed:
        return out, {"id": "lot", "status": "warn", "fix": None, "text": msg(
            "没有查到每手股数，先按 {shares} 股算；可以在设定里填实际的。", shares=rule.minimum)}
    return out, None


def stored_bars(plan: Plan, now=None) -> Optional[MarketData]:
    """The stored bars of the plan with its warm-up; None when there are none."""
    if plan.demo:
        from backtesting.demo import demo_market
        return demo_market(plan.symbol.ticker, plan.start, plan.end, max(plan.warmup, 1), now() if now is not None else None)
    try:
        return stored(plan.symbol, plan.adjust, plan.start, plan.end, plan.warmup, now)
    except BarsUnavailableError:
        return None


def _data(plan: Plan, market: Optional[MarketData]) -> Tuple[Dict[str, Any], Optional[Dict[str, Any]]]:
    if market is None:
        return {"state": "missing", "first": None, "last": None}, \
            {"id": "data", "status": "unknown", "text": msg("还没有这只股票的行情，运行时先下载，第一次要 5 到 20 秒。"), "fix": None}
    first, last = (day.strftime("%Y-%m-%d") for day in (market.raw.index[0], market.raw.index[-1]))
    wrong = next((check.text for check in market.checks if check.status == "bad"), None)
    coverage = market.coverage
    stale = coverage is not None and (coverage.offline or getattr(coverage, "ends_early", False))
    out = {"state": "stale" if stale else "ready", "first": first, "last": last}
    if stale:                                    # what is wrong may be put right by the download
        return out, {"id": "data", "status": "warn", "text": msg("行情存到 {last}，运行时会先更新。", last=last), "fix": None}
    if wrong:
        return out, {"id": "data", "status": "bad", "text": msg("行情有问题：{why}请先在“看数据”里更新。", why=wrong), "fix": None}
    return out, None


def look(plan: Plan, now=None) -> Dict[str, Any]:
    """Preflight of the pages contract."""
    market = stored_bars(plan, now)
    if market is not None:
        plan.facts = market.facts
        fit_capital(plan, market)
    data, about_data = _data(plan, market)
    lot, about_lot = lot_of(plan, market)
    decision = fill = None
    notes: List[Optional[Dict[str, Any]]] = [about_lot if market is not None else None, about_data]
    if market is not None:
        days = market.sessions
        inside = days[days >= pd.Timestamp(plan.start)]
        before = market.raw.index[market.raw.index < pd.Timestamp(plan.start)]
        if len(inside):
            fill = inside[0].strftime("%Y-%m-%d")
        if len(before):
            decision = before[-1].strftime("%Y-%m-%d")
        elif len(inside) > 1:                    # no earlier bar: the first decision is made at the first close
            decision, fill = fill, inside[1].strftime("%Y-%m-%d")
            if data["state"] == "ready":
                notes.append({"id": "period", "status": "warn", "fix": None,
                              "text": msg("行情从 {first} 才开始，早于这一天的部分测不了。", first=data["first"])})
    problem = plan.method.problem
    if problem is not None:
        text = problem["message"] if problem["line"] is None else msg("第 {line} 行：{message}", line=problem["line"], message=problem["message"])
        notes.append({"id": "strategy", "status": "bad", "text": text, "fix": None})
    if plan.remembers and "adjust" not in plan.chosen:
        notes.append({"id": "price", "status": "warn", "fix": None, "text": msg("这个策略自己记住价格，按前复权运行：分红算作立刻再买入，不扣税；成交价和股数不是当时的。")})
    kept = [note for note in notes if note is not None]
    return {
        "ticker": plan.symbol.ticker, "name": plan.known_name, "currency": plan.symbol.currency,
        "ready": not any(note["status"] == "bad" for note in kept), "notes": kept, "lot": lot, "data": data, "first_decision": decision, "first_fill": fill,
        "warmup_bars": plan.warmup, "settings": settings_of(plan)}
