"""The figures of the result page from finished runs: core rows, same exposure, years, drawdowns, rolling year, position, small curve.

Everything is worked out on a ``Curve``: the value at every close from the base day on, and per day the *hurdle*, what the whole
account would have earned without risk. ``rate(day)`` is the yearly risk-free rate of the account's currency on a day (``broker``
``cash_rate(currency, day)`` with the currency filled in).

The Sharpe and Sortino ratios are the usual ones (DECISIONS 19): the return of the account less the risk-free rate, on all of its
money, invested or not:

    excess(T) = r(T) - rf(T)          rf(T) = rate(P) x calendar days from P to T / 365
    Sharpe    = mean(excess) / standard deviation(excess, n - 1) x sqrt(252)                  (Sharpe 1994, "The Sharpe Ratio")
    Sortino   = mean(excess) x 252 / (sqrt(mean(min(excess, 0)^2)) x sqrt(252))              (Sortino and Price 1994)

So cash that earns nothing counts against a method that waits with it; ``same_exposure`` is the comparison that does not. A run that
never bought is no method at all: its excess is 0 every day, and it has no ratio.

What is compared with (DECISIONS 18): ``Simulation.hold``, the account that buys the stock at once and keeps it. When that account did
not really hold the stock (``holding_state``), the stock by itself (``stock_curve``) takes its place: ``compared``."""
from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence

import numpy as np

from backtesting.analyzer import robust
from backtesting.contracts import MarketData, RunRecord
from core.texts import msg

DAYS_PER_YEAR = 365.25
#: From so many calendar days on there is a yearly return, and what is made of it. "近 1 年" has 365, less the days without trade at its ends.
YEAR_FROM = 360
TOO_SHORT = msg("不到一年，折算成每年的收益会夸大，所以不算。")
ROLLING = 252
Rate = Callable[[str], float]


@dataclass(frozen=True)
class Curve:
    """Values at the close of ``dates``; dates[0] is the base (the close before the first day, or the first close when there is none).
    ``hurdle[t]`` belongs to the return from dates[t] to dates[t + 1]."""
    dates: List[str]
    values: np.ndarray
    hurdle: np.ndarray

    @property
    def returns(self) -> np.ndarray:
        with np.errstate(divide="ignore", invalid="ignore"):
            return np.where(self.values[:-1] > 0, self.values[1:] / self.values[:-1] - 1, 0.0)

    @property
    def excess(self) -> np.ndarray:
        return self.returns - self.hurdle

    @property
    def total(self) -> Optional[float]:
        return float(self.values[-1] / self.values[0] - 1) if len(self.values) > 1 and self.values[0] > 0 else None


def _gap(before: str, day: str) -> int:
    return (date.fromisoformat(day) - date.fromisoformat(before)).days


def riskless(dates: Sequence[str], rate: Rate) -> np.ndarray:
    """What a unit of money earns between the days: rate(P) x calendar days / 365, one value per step."""
    return np.array([rate(before) * _gap(before, day) / 365 for before, day in zip(dates, dates[1:])], dtype=float)


# ------------------------------------------------------------------ #
#  Curves
# ------------------------------------------------------------------ #

def _base(record: RunRecord) -> List[Mapping[str, Any]]:
    """Rows of the account from the base day on. Without a base day the first close is not a return: the capital stands before it."""
    rows = record["equity"]
    if record["base_date"] is not None or not rows:
        return list(rows)
    before = (date.fromisoformat(rows[0]["date"]) - timedelta(days=1)).isoformat()
    return [{"date": before, "shares": {}, "mark": {}, "cash": record["capital"], "receivable": 0.0, "total": record["capital"]}, *rows]


def hurdle(record: RunRecord, rate: Rate) -> np.ndarray:
    """Per return of the run what the whole account earned without risk; for a run that never bought its own returns."""
    rows = _base(record)
    if any(fill["side"] == "buy" for fill in record["fills"]):
        return riskless([row["date"] for row in rows], rate)
    totals = [row["total"] for row in rows]
    return np.array([now / before - 1 if before > 0 else 0.0 for before, now in zip(totals, totals[1:])], dtype=float)


def curve_of(record: RunRecord, rate: Rate) -> Curve:
    """The run itself. The end valuation is in the last value, as in the total return."""
    rows = _base(record)
    values = np.array([row["total"] for row in rows], dtype=float)
    if len(values):
        values[-1] = record["final_value"]
    return Curve([row["date"] for row in rows], values, hurdle(record, rate))


def position(record: RunRecord) -> List[Optional[float]]:
    """Shares' value / net value at every close of ``dates``."""
    rows = record["equity"][1:] if record["base_date"] is not None else record["equity"]
    out = []
    for row in rows:
        worth = sum(shares * row["mark"][symbol] for symbol, shares in row["shares"].items())
        out.append(_six(worth / row["total"]) if row["total"] > 0 else None)
    return out


def exposure(record: RunRecord) -> Optional[float]:
    """The average of ``position`` over all sessions after the base day. Receivables are not invested money."""
    known = [part for part in position(record) if part is not None]
    return float(np.mean(known)) if known else None


def stock_closes(market: MarketData, dates: Sequence[str], mode: str = "real") -> np.ndarray:
    """The stock with everything it paid (raw x F), at the last close up to each day; NaN before its first bar."""
    frame = market.raw["close"] * market.factors if mode in ("real", "hfq", "qfq") else market.raw["close"]
    days = market.raw.index.strftime("%Y-%m-%d").tolist()
    values, out, at = frame.to_numpy(dtype=float), [], -1
    for day in dates:
        while at + 1 < len(days) and days[at + 1] <= day:
            at += 1
        out.append(values[at] if at >= 0 else math.nan)
    return np.array(out, dtype=float)


def stock_curve(record: RunRecord, market: MarketData, rate: Rate) -> Optional[Curve]:
    """The stock by itself over the days of the run, scaled to its capital: the price with every dividend put back in, no lots, no costs.
    From the close of the base day; from the first close there is when the stock had none by then. Whatever prices the run is on: also beside
    a run on unadjusted ones, which counts no dividends."""
    dates = [row["date"] for row in _base(record)]
    closes = stock_closes(market, dates)
    known = closes[np.isfinite(closes)]
    if len(dates) < 2 or not len(known) or known[0] <= 0:
        return None
    return Curve(dates, record["capital"] * np.where(np.isfinite(closes), closes, known[0]) / known[0], riskless(dates, rate))


def price_label(dividends: bool = True) -> str:
    """What the stock by itself is called. ``dividends``: they are in the line (Simulation.dividends_known); a line without them must say so."""
    return msg("价格（含分红）") if dividends else msg("价格（不含分红）")


#: After so many sessions so much of the account must be in the stock, or it is no "always holding" (DECISIONS 18).
HOLD_SESSIONS, HOLD_SHARE = 20, 0.9


def holding_state(record: RunRecord, price: Optional[str] = None) -> Dict[str, Any]:
    """Whether the account of "always holding" really held the stock: {usable}, and when it did not {usable, note}, the sentence for people
    (``price``: what the stock by itself is called there, price_label).

    It did not when the first purchase came later than the first session on which the market sold any (one lot cost more than the
    capital, or was more than a tenth of the volume; a halt and a locked limit do not count, nobody could buy then), or when less than
    HOLD_SHARE of the account was in the stock at the close of the HOLD_SESSIONS-th session from the purchase on (the last one of a
    shorter run)."""
    bought = [fill["date"] for fill in record["fills"] if fill["side"] == "buy"]
    if not bought:
        return {"usable": False}                            # the reason is told where it was found (run_result.never_bought)
    first, possible = bought[0], next((row["possible_since"] for row in record["unfilled"] if row.get("possible_since")), None)
    if possible is not None and possible < first:
        dear = any("lot_unaffordable" in (row.get("reasons") or ()) for row in record["unfilled"])
        why = msg("最早 {possible} 就能买，但一手超过了本金，到 {bought} 才买进。", possible=possible, bought=first) if dear else \
            msg("最早 {possible} 就能买，但成交太少，一手都买不进，到 {bought} 才买进。", possible=possible, bought=first)
    else:
        begun = record["dates"].index(first)
        at = min(begun + HOLD_SESSIONS, len(record["dates"])) - 1
        share = position(record)[at] or 0.0
        if share >= HOLD_SHARE:
            return {"usable": True}
        going = bought[-1] > record["dates"][at] or any(order["type"] == "hold" and order["status"] == "open_at_end" for order in record["orders"])
        said = {"count": at - begun + 1, "share": f"{share * 100:.0f}%"}
        why = msg("成交太少（每天最多买当天成交量的 10%），{count} 个交易日后只有 {share} 的钱买成了股票。", **said) if going else \
            msg("一手太贵，本金凑不成整手，{count} 个交易日后只有 {share} 的钱买成了股票。", **said)
    return {"usable": False, "note": msg("{why}所以不和它比，改和{price}比。", why=why, price=price or price_label())}


def compared(core: Mapping[str, Any]) -> Optional[Mapping[str, Any]]:
    """The CoreRow a run is judged against: always holding, or the stock by itself when that account held too little of it or never bought.
    None when there is neither. Rows of an earlier version do not know the difference: always holding then."""
    hold, stock = core.get("hold"), core.get("stock")
    return hold if hold is not None and hold.get("usable", True) else stock or hold


def same_exposure(record: RunRecord, market: MarketData, rate: Rate, share: Optional[float] = None) -> Optional[Curve]:
    """The stock held every day for the run's average share, without costs; its cash earns what the run's cash earned:

        r(T) = w r_stock(T) + (1 - w) i(T)        i: interest credited / cash at the close before (rf when there was no cash)"""
    rows = _base(record)
    share = exposure(record) if share is None else share
    if share is None or len(rows) < 2:
        return None
    dates = [row["date"] for row in rows]
    closes = stock_closes(market, dates, record["price_mode"])
    if math.isnan(closes[0]):                              # no close before the first day: the first open is not known here
        closes[0] = closes[1]
    stock = closes[1:] / closes[:-1] - 1
    free = riskless(dates, rate)
    credited: Dict[str, float] = {}
    for day, amount in record["interest"]:
        credited[day] = credited.get(day, 0.0) + amount
    earns = bool(record["config"].get("cash_rate"))
    interest = np.array([credited.get(row["date"], 0.0) / before["cash"] if before["cash"] > 0 else rf if earns else 0.0
                         for before, row, rf in zip(rows, rows[1:], free)])
    if not np.isfinite(stock).all():
        return None
    values = record["capital"] * np.concatenate([[1.0], np.cumprod(1 + share * stock + (1 - share) * interest)])
    return Curve(dates, values, free)


def index_curve(dates: Sequence[str], days: Sequence[str], closes: Sequence[float], capital: float, rate: Rate) -> Optional[Curve]:
    """An index scaled to ``capital`` at the base day, on the days of the run; on a day it was closed the last close stands."""
    out, at, known = [], -1, list(days)
    for day in dates:
        while at + 1 < len(known) and known[at + 1] <= day:
            at += 1
        out.append(float(closes[at]) if at >= 0 else math.nan)
    values = np.array(out, dtype=float)
    if len(values) < 2 or not np.isfinite(values).all() or values[0] <= 0:
        return None
    return Curve(list(dates), capital * values / values[0], riskless(dates, rate))


def drawdown(values: Sequence[float]) -> List[float]:
    """At every close the distance from the highest one so far, 0 or below."""
    data = np.asarray(values, dtype=float)
    return [] if not len(data) else [_six(value) or 0.0 for value in (data / np.maximum.accumulate(data) - 1).tolist()]


def spark(values: Sequence[float], capital: Optional[float] = None, most: int = 40) -> List[float]:
    """The curve as at most ``most`` numbers (value / capital, 4 places) for a list row: evenly spread, first and last kept."""
    data = [float(value) for value in values if value is not None and math.isfinite(value)]
    base = capital or (data[0] if data else 0)
    if not data or base <= 0:
        return []
    if len(data) > most:
        data = [data[round(at * (len(data) - 1) / (most - 1))] for at in range(most)]
    return [round(value / base, 4) for value in data]


# ------------------------------------------------------------------ #
#  Rows and tables
# ------------------------------------------------------------------ #

def annualized(total: Optional[float], first: str, last: str) -> Optional[float]:
    """(1 + total)^(365.25 / calendar days) - 1; None below YEAR_FROM days: a rate per year made of a part of one exaggerates (DECISIONS 46)."""
    days = _gap(first, last)
    if total is None or days < YEAR_FROM:
        return None
    if total <= -1:
        return -1.0
    grown = math.log1p(total) * DAYS_PER_YEAR / days
    return math.expm1(grown) if grown < 50 else None


def core_row(label: str, curve: Optional[Curve], *, invested: Optional[float] = None, record: Optional[RunRecord] = None,
             trades: Optional[Sequence[Mapping[str, Any]]] = None, costs: Optional[Mapping[str, Any]] = None,
             no_curve: Optional[str] = None) -> Dict[str, Any]:
    """A CoreRow of the pages contract. ``record`` with ``trades`` and ``costs`` (trades.py) for a line that really traded; without them
    the columns of the account stay empty and ``missing`` says why."""
    row: Dict[str, Any] = dict.fromkeys((
        "total_return", "annualized_return", "max_drawdown", "volatility", "sharpe", "sharpe_low", "sharpe_high", "exposure", "closed_trades",
        "win_rate", "win_low", "win_high", "fees", "slippage", "costs", "dividends", "final_value"))
    missing: Dict[str, str] = {}
    if curve is None or curve.total is None:
        missing.update(dict.fromkeys(row, no_curve or msg("没有净值记录")))
        return {"label": label, **row, "missing": missing}
    returns, excess = curve.returns, curve.excess
    row.update(total_return=_six(curve.total), annualized_return=_six(annualized(curve.total, curve.dates[0], curve.dates[-1])),
               max_drawdown=min(drawdown(curve.values)), exposure=_six(invested), final_value=round(float(curve.values[-1]), 2))
    if row["annualized_return"] is None:
        missing["annualized_return"] = TOO_SHORT
    if len(returns) >= 2:
        row["volatility"] = _six(float(returns.std(ddof=1)) * math.sqrt(robust.SESSIONS_PER_YEAR))
    else:
        missing["volatility"] = msg("少于 2 个日收益。")
    sharpe, around = robust.yearly_sharpe(excess), robust.sharpe_range(excess)
    if sharpe is None or around is None:
        few = len(excess) < robust.MIN_RETURNS_FOR_RATIOS
        missing.update(dict.fromkeys(("sharpe", "sharpe_low", "sharpe_high"), msg(
            "日收益只有 {count} 个, 少于 {least} 个, 不计算", count=len(excess), least=robust.MIN_RETURNS_FOR_RATIOS) if few
            else msg("扣除无风险利息后每天的收益都一样，算不出来。")))
    else:
        row.update(sharpe=round(sharpe, 4), sharpe_low=round(around[0], 4), sharpe_high=round(around[1], 4))
    if record is not None and not any(fill["side"] == "buy" for fill in record["fills"]):      # a line that is the cash is no result
        for name in ("total_return", "annualized_return", "max_drawdown", "volatility", "sharpe", "sharpe_low", "sharpe_high"):
            row[name], missing[name] = None, msg("这段时间一次都没有买入。")
    if invested is None:
        missing["exposure"] = msg("只是一条对照线，没有账户。")
    if record is None or trades is None or costs is None:
        missing.update(dict.fromkeys(("closed_trades", "win_rate", "win_low", "win_high", "fees", "slippage", "costs", "dividends"),
                                     msg("只是一条对照线，没有买卖。")))
        return {"label": label, **row, "missing": missing}
    closed = [trade for trade in trades if not trade["open"]]
    wins, losses = (sum(sign * trade["pnl"] >= 0.005 for trade in closed) for sign in (1, -1))
    row.update(closed_trades=len(closed), fees=round(costs["commission"] + costs["stamp_duty"] + costs["other_fees"], 2),
               slippage=costs["slippage"], costs=costs["total"], dividends=costs["dividends"])
    if wins + losses:
        low, high = robust.wilson(wins, wins + losses) or (0.0, 1.0)
        row.update(win_rate=_six(wins / (wins + losses)), win_low=_six(low), win_high=_six(high))
    else:
        missing.update(dict.fromkeys(("win_rate", "win_low", "win_high"), msg("还没有完成一笔有盈亏的交易。")))
    return {"label": label, **row, "missing": missing}


def same_exposure_label(share: float) -> str:
    return msg("每天保持 {share} 仓位", share=f"{share * 100:.0f}%")


def _until_new_year(day: str) -> int:
    """Weekdays left in the year after ``day``."""
    start = date.fromisoformat(day)
    return sum((start + timedelta(days=step)).weekday() < 5 for step in range(1, (date(start.year, 12, 31) - start).days + 1))


def yearly(strategy: Curve, hold: Optional[Curve], index: Optional[Curve], trades: Sequence[Mapping[str, Any]]) -> List[Dict[str, Any]]:
    """One row per calendar year: returns from the last close of the year before (or the base day), the deepest fall within the year
    from its own peak, and the trades completed in it. ``partial``: the run does not cover the whole year."""
    dates = strategy.dates
    out = []
    for year in sorted({int(day[:4]) for day in dates[1:]}):
        inside = [at for at, day in enumerate(dates) if at and int(day[:4]) == year]
        first, last = inside[0] - 1, inside[-1]
        change = lambda curve: None if curve is None else _six(float(curve.values[last] / curve.values[first] - 1))        # noqa: E731
        out.append({
            "year": year, "partial": dates[first][:4] == str(year) or bool(dates[last] == dates[-1] and _until_new_year(dates[last])),
            "strategy": change(strategy), "hold": change(hold), "index": change(index),
            "max_drawdown": min(drawdown(strategy.values[first:last + 1])),
            "trades": sum(trade["sell_date"] is not None and int(trade["sell_date"][:4]) == year for trade in trades)})
    return out


def drawdowns(curve: Curve, count: int = 5) -> List[Dict[str, Any]]:
    """The deepest falls: from a peak to the lowest close before the next new high. Days are sessions."""
    values, dates = curve.values.tolist(), curve.dates
    found, peak, trough = [], 0, 0
    for at in range(1, len(values) + 1):
        over = at == len(values)
        if not over and values[at] < values[peak]:
            trough = at if trough == peak or values[at] < values[trough] else trough
            continue
        if trough > peak:
            found.append({"peak": dates[peak], "trough": dates[trough], "recovered": None if over else dates[at],
                          "depth": _six(values[trough] / values[peak] - 1), "days_down": trough - peak, "days_back": None if over else at - trough})
        peak = trough = at
    return sorted(found, key=lambda row: row["depth"])[:count]


def rolling(strategy: Curve, hold: Optional[Curve], span: int = ROLLING) -> Optional[Dict[str, Any]]:
    """Return and Sharpe ratio of the last ``span`` sessions, at the last close of every week; None when the run is shorter."""
    dates = strategy.dates
    if hold is None or len(dates) <= span:
        return None
    ends = [at for at in range(span, len(dates))
            if at == len(dates) - 1 or date.fromisoformat(dates[at]).isocalendar()[:2] != date.fromisoformat(dates[at + 1]).isocalendar()[:2]]
    change = lambda curve, at: _six(float(curve.values[at] / curve.values[at - span] - 1))         # noqa: E731
    excess = strategy.excess
    sharpes = [robust.yearly_sharpe(excess[at - span:at]) for at in ends]
    return {"dates": [dates[at] for at in ends], "strategy": [change(strategy, at) for at in ends], "hold": [change(hold, at) for at in ends],
            "sharpe": [None if value is None else round(value, 4) for value in sharpes]}



def true_days(label: str, mask: Sequence[Any]) -> Dict[str, Any]:
    """A ConditionRow of the run record from a mask with one value per day of the run."""
    values = np.asarray(mask, dtype=bool)
    return {"label": label, "true_days": int(values.sum()), "days": int(len(values))}


def _six(value: Optional[float]) -> Optional[float]:
    return None if value is None or not math.isfinite(value) else round(value, 6)
