"""The parts of a result the pages of version 3 draw, made from one simulation (``RunResult3`` of the pages contract,
frontend/src/features/backtest/contract.ts).

    parts = page_parts(found, index=..., label=...)     series, events, trades, core, yearly ... of a Simulation
    page_view(result)                                   a result without the tables that ``series`` repeats
    old_tables(result)                                  the tables of the earlier versions (equity, prices, benchmark), from ``series``

Numbers are rounded here, once: ratios 6 places, money 2, prices 4, the growth and share factors 8, other lines 6 significant digits.
A saved result holds ``series`` only; ``ledger`` beside it keeps the cash of every day, which the old tables show."""
from __future__ import annotations

import logging
import math
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

import numpy as np
import pandas as pd

from backtesting import storage
from backtesting.analyzer import measures, trades as trade_rows
from backtesting.contracts import CorporateAction, MarketData, RunRecord, as_day
from backtesting.data import spin_offs
from backtesting.data.actions import describe
from backtesting.data.repository import BarRepository
from backtesting.index_line import IndexLine
from backtesting.simulation import Simulation, open_store
from core.texts import msg

logger = logging.getLogger(__name__)

SCHEMA = 3
MOST_LINES = 8
#: Sessions of the warm-up that are sent for the chart; the indicators themselves were worked out on all of them.
MOST_WARMUP = 260
MOST_LOGS = 2000
#: Tables of the earlier versions that ``series`` repeats.
OLD_TABLES = ("equity", "prices")


def _rounded(values: Iterable[Any], places: int) -> List[Optional[float]]:
    return [None if value is None or not math.isfinite(value) else round(float(value), places) for value in values]


def significant(value: Optional[float], digits: int = 6) -> Optional[float]:
    if value is None or not math.isfinite(value):
        return None
    return float(f"{value:.{digits}g}")


# ------------------------------------------------------------------ #
#  Events
# ------------------------------------------------------------------ #

def _kind(kinds: Sequence[str]) -> str:
    """One word for an event of several parts: the one that moves the price most."""
    return next((kind for kind in ("split", "spin_off", "rights", "in_kind", "bonus", "cash", "unpaid") if kind in kinds), "cash")


def event_steps(market: MarketData, days: Sequence[str]) -> List[Tuple[str, CorporateAction, float]]:
    """(day, event, price factor) of every event of the data, in order. ``days``: the sessions; an event counts from the first of them on or
    after its ex-date, also when the stock did not trade that day. Each factor takes the price the event before it left."""
    raw, out = market.raw, []
    bars, closes = raw.index, raw["close"].to_numpy(dtype=float)
    reference, after_bar = None, -1
    for action in market.actions:
        at = int(bars.searchsorted(pd.Timestamp(action.ex_date)))
        if at == 0:
            continue
        if reference is None or after_bar != at:
            reference, after_bar = closes[at - 1], at
        factor = action.price_factor(reference)
        reference *= factor
        day = next((day for day in days if day >= action.ex_date), None)
        if day is not None:
            out.append((day, action, factor))
    return out


def run_events(found: Simulation, steps: Sequence[Tuple[str, CorporateAction, float]]) -> List[Dict[str, Any]]:
    """RunEvent rows of the period: what every event was, and what the account got of it."""
    record = found.record
    booked = {(row["ex_date"]): row for row in record["events"] if row["symbol"] == record["symbol"]}
    first, out = record["dates"][0] if record["dates"] else "", []
    for day, action, factor in steps:
        if day < first:
            continue
        row = booked.get(action.ex_date)
        out.append({
            "date": day, "kind": _kind(action.kinds), "text": describe(action, found.currency), "cash_per_share": action.cash,
            "share_ratio": action.share_ratio, "price_factor": round(factor, 10),
            "reference_factor": round(action.reference_factor or factor, 10), "shares_held": row["shares_before"] if row else 0,
            "received": round(row["dividend"] + row["fraction_cash"], 2) if row else 0.0,
            "shares_added": row["shares_after"] - row["shares_before"] if row else 0, "paid_on": action.pay_date, "child": spin_offs.handed_out(record["symbol"], action)})
    return out


# ------------------------------------------------------------------ #
#  Series
# ------------------------------------------------------------------ #

def _lines(record: RunRecord, places: Mapping[str, int], count: int) -> Tuple[List[Dict[str, Any]], int]:
    """The indicators and plots of a run on the days of the series: (at most MOST_LINES of them, how many were left out)."""
    out = []
    for row in record["indicators"]:
        price = row["scale"] == "price"
        values: List[Optional[float]] = [None] * count
        for day, value in zip(record["bar_dates"], row["values"]):
            at = places.get(day)
            if at is not None and value is not None:
                values[at] = round(value, 4) if price and abs(value) >= 1 else significant(value)
        out.append({"key": row["key"], "label": row["label"], "pane": row["pane"], "group": row["group"], "scale": row["scale"], "values": values})
    for row in record["plots"]:
        values = [None] * count
        for day, value in row["values"]:
            if day in places:
                values[places[day]] = significant(value)
        out.append({"key": f"plot:{row['name']}", "label": row["name"], "pane": "own", "group": row["name"], "scale": "none", "values": values})
    out = [row for row in out if any(value is not None for value in row["values"])]
    return out[:MOST_LINES], max(len(out) - MOST_LINES, 0)


def _placed(dates: Sequence[str], places: Mapping[str, int], values: Iterable[Any], count: int, places_after: int = 2) -> List[Optional[float]]:
    out: List[Optional[float]] = [None] * count
    for day, value in zip(dates, values):
        at = places.get(day)
        if at is not None and value is not None and math.isfinite(value):
            out[at] = round(float(value), places_after)
    return out


def account_values(record: RunRecord) -> Tuple[List[str], List[float]]:
    """(days, net values at the close) from the base day on. The last one is the final value, as in the total return: shares still held are
    valued at the last close, less the fees and the tax of a sale. So the end of a line and the figure of the table are one number."""
    days, values = [row["date"] for row in record["equity"]], [row["total"] for row in record["equity"]]
    return days, [*values[:-1], record["final_value"]] if values else values


def end_note(found: Simulation) -> Optional[str]:
    """What the last point of the lines holds, when the run or holding still had shares then."""
    kept = [run for run in (found, found.hold) if run is not None and any(fill["phase"] == "end" for fill in run.record["fills"])]
    return msg("期末还拿着的股票按最后收盘价算，已经扣掉卖出要付的费用和税；图上的最后一点和表里的收益是同一个数。") if kept else None


def series_of(found: Simulation, index: Optional[IndexLine], steps: Sequence[Tuple[str, CorporateAction, float]]) -> Dict[str, Any]:
    """``Series`` of the pages contract."""
    record, market = found.record, found.market
    sessions = [day for day in market.sessions.strftime("%Y-%m-%d").tolist() if not record["dates"] or day <= record["dates"][-1]]
    known = set(sessions)
    sessions = sorted(known.union(record["dates"], [record["base_date"]] if record["base_date"] else []))
    start = sessions.index(record["dates"][0]) if record["dates"] else len(sessions)
    cut = max(start - MOST_WARMUP, 0)
    dates, window = sessions[cut:], start - cut
    count, places = len(dates), {day: at for at, day in enumerate(dates)}
    bars = market.raw
    days = bars.index.strftime("%Y-%m-%d").tolist()

    def column(name: str, digits: int) -> List[Optional[float]]:
        return _placed(days, places, bars[name].tolist(), count, digits)

    growth, shares = np.ones(count), np.ones(count)
    for day, action, factor in steps:
        at = places.get(day)
        if at:                                   # an event on the first day of the series is part of its scale
            growth[at] /= factor
            shares[at] *= 1 + action.share_ratio
    volume = [None if value is None else int(value) for value in column("volume", 0)]
    held_days, held = account_values(record)
    hold_days, hold = account_values(found.hold.record) if found.hold is not None else ([], [])
    lines, dropped = _lines(record, places, count)
    base = [record["base_date"]] if record["base_date"] is not None else []
    return {
        "dates": dates, "window": window, "capital": round(record["capital"], 2),
        **{name: column(name, 4) for name in ("open", "high", "low", "close")}, "volume": volume,
        "factor": _rounded(np.cumprod(growth), 8), "share_factor": _rounded(np.cumprod(shares), 8),
        "equity": _placed(held_days, places, held, count), "hold": _placed(hold_days, places, hold, count),
        "same_exposure": None if found.same is None else _placed(found.same.dates, places, found.same.values, count),
        "index": None if index is None or index.curve is None else
        _placed(index.curve.dates, places, [None if day in index.closed else value for day, value in zip(index.curve.dates, index.curve.values)], count),
        "drawdown": _placed(held_days, places, _falls(held), count, 6),
        "hold_drawdown": _placed(hold_days, places, _falls(hold), count, 6),
        "position": _placed([*base, *record["dates"]], places, [*([0.0] if base else []), *measures.position(record)], count, 6),
        "indicators": lines, "indicators_dropped": dropped, "end_note": end_note(found)}


def _falls(values: Sequence[float]) -> List[float]:
    """The drawdown of the values as they are shown, in cents."""
    return measures.drawdown([round(value, 2) for value in values]) if values else []


# ------------------------------------------------------------------ #
#  What the method wants to do next
# ------------------------------------------------------------------ #

def _wanted(order: Mapping[str, Any], record: RunRecord) -> str:
    """What is left of one open order, in words: 开盘买入 300 股."""
    now = order["changes"][-1] if order["changes"] else order
    done = sum(row["quantity"] for row in record["fills"] if row["order_id"] == order["id"])
    left, level, buys = None if now["quantity"] is None else f"{now['quantity'] - done:,}", now["level"], order["side"] == "buy"
    # A level is in the prices of the run; 后复权 is on a scale nobody trades on.
    price = None if level is None or record["price_mode"] == "hfq" else f"{level:,.{2 if level >= 10 else 3}f}"
    if order["type"] == "limit" and price and left:
        return msg("限价 {level} 买入 {count} 股", level=price, count=left) if buys else msg("限价 {level} 卖出 {count} 股", level=price, count=left)
    if order["type"] in ("stop", "trailing") and price:
        return msg("在跌到 {level} 时卖出", level=price)
    if left is None or order["type"] == "hold":
        return msg("开盘全部买入") if buys else msg("开盘全部卖出")
    return msg("开盘买入 {count} 股", count=left) if buys else msg("开盘卖出 {count} 股", count=left)


def next_order(record: RunRecord) -> Optional[Dict[str, Any]]:
    """What the close of the last day decided for the session after it: {day, side, text}, or None. Taken from the orders that were open when the
    data ended: those of that evening, and older ones that still wait for a session that fills them (a sale at the lower limit). An order that
    waits for a price since an earlier day is not among them, nor what came with a purchase, a dividend that is put back into the stock, or a
    purchase that is dated later."""
    if not record["dates"]:
        return None
    day = record["dates"][-1]
    orders = [order for order in record["orders"] if order["status"] == "open_at_end" and order["symbol"] == record["symbol"] and order["attached_to"] is None
              and (order["type"] in ("market", "hold") or order["type"] != "reinvest" and order["decided_on"] == day) and (order["not_before"] or "") <= day]
    if not orders:
        return None
    sides = {order["side"] for order in orders}
    # A sale comes before a purchase, as in the engine.
    said = msg("，").join(_wanted(order, record) for order in sorted(orders, key=lambda order: order["side"] == "buy"))
    text = msg("按 {day} 的收盘，这个方法下一个交易日要{what}。这是照规则算出来的，不是买卖建议。", day=day, what=said)
    return {"day": day, "side": sides.pop() if len(sides) == 1 else "both", "text": text}


# ------------------------------------------------------------------ #
#  Everything a page draws
# ------------------------------------------------------------------ #

def core_rows(found: Simulation, index: Optional[IndexLine], label: str) -> Dict[str, Optional[Dict[str, Any]]]:
    """The lines of the comparison (CoreRow), of which some may be None. ``hold`` also says whether that account really held the stock
    (``usable``) and, when not, why (``note``); ``stock`` is the stock by itself. measures.compared picks the one of the two that counts."""
    def traded(run: Simulation, name: str) -> Dict[str, Any]:
        row = measures.core_row(name, run.curve, invested=run.share, record=run.record, trades=run.trades, costs=run.costs)
        if row["max_drawdown"] is not None:      # of the values in cents, as the chart shows them
            row["max_drawdown"] = min(_falls(account_values(run.record)[1]))
        return row

    same, stock = found.same, found.stock
    return {
        "strategy": traded(found, label),
        "hold": {**traded(found.hold, msg("一直持有") if found.held["usable"] else msg("一直持有（没买够）")), **found.held} if found.hold is not None else None,
        "stock": measures.core_row(found.price_label, stock) if stock is not None else None,
        "same_exposure": measures.core_row(measures.same_exposure_label(found.share), same, invested=found.share)
        if same is not None and found.bought else None,
        "index": measures.core_row(index.label or index.name or index.ticker, index.curve, invested=1.0) if index is not None and index.curve is not None else None}



def page_parts(found: Simulation, *, index: Optional[IndexLine] = None, label: str) -> Dict[str, Any]:
    """The fields of RunResult3 that come from the run itself. ``label``: what the method is called in the comparison. ``compared_with``: the row
    of ``core`` that ``hold`` in ``yearly`` and ``rolling`` stands for."""
    record = found.record
    days = found.market.sessions.strftime("%Y-%m-%d").tolist()
    steps = event_steps(found.market, days)
    # The years and the rolling year are set against what the verdict is: always holding, or the price itself when that bought too little.
    beside = found.hold.curve if found.held["usable"] else found.stock
    line = index.curve if index is not None else None
    bought = found.bought
    return {
        "core": core_rows(found, index, label), "series": series_of(found, index, steps), "events": run_events(found, steps),
        "trades": found.trades, "trade_stats": trade_rows.trade_stats(record, found.trades),
        "compared_with": "hold" if found.held["usable"] else "stock" if found.stock is not None else None,
        "yearly": measures.yearly(found.curve, beside, line, found.trades), "drawdowns": measures.drawdowns(found.curve) if bought else [],
        "rolling": measures.rolling(found.curve, beside) if bought else None, "costs": found.costs,
        "logs": record["logs"][:MOST_LOGS], "logs_dropped": record["logs_dropped"] + max(len(record["logs"]) - MOST_LOGS, 0),
        # Every one, in the order of the rule: the form puts the days beside each condition by its place.
        "conditions": [dict(row) for row in record["conditions"]],
        "next_order": next_order(record),
        "ledger": {"cash": [round(row["cash"] + row["receivable"], 2) for row in record["equity"]]}}


# ------------------------------------------------------------------ #
#  Views of a finished result
# ------------------------------------------------------------------ #

def stored_to(ticker: str) -> Optional[str]:
    """The last stored session of a stock; None when nothing of it is stored (the demo) or it cannot be read."""
    try:
        with storage.for_reading():
            store = open_store()
        if getattr(store, "absent", False):
            return None
        return max((held["last"] for held in BarRepository(store=store, loader=object()).available(ticker).values()), default=None)
    except Exception:
        logger.info("[Backtest] the stored days of %s could not be read", ticker, exc_info=True)
        return None


def page_view(result: Mapping[str, Any]) -> Dict[str, Any]:
    """GET /runs/{id}?view=page: the result without the tables that ``series`` repeats. ``next_order`` is an order for the coming session: of a run
    that ends before the stored days of the stock do, today or in the record of last week, it is left out."""
    out = {key: value for key, value in result.items() if key not in (*OLD_TABLES, "benchmark", "ledger")}
    order = out.get("next_order")
    if order and (stored_to(result["facts"]["ticker"]) or "") > order["day"]:
        out["next_order"] = None
    return out


def old_tables(result: Mapping[str, Any]) -> Dict[str, Any]:
    """The result with the tables of the earlier versions, made from ``series``: equity (one row per day of the run, without the base
    day), prices (the traded bars of the period) and benchmark (the curves as value / capital). The last row of equity is the account
    after the end valuation, all of it in cash, as those versions had it."""
    series = result.get("series")
    if not series or "equity" in result:
        return dict(result)
    dates, window, capital = series["dates"], series["window"], series["capital"]
    base = max(window - 1, 0)
    cash = (result.get("ledger") or {}).get("cash") or []
    cash = [None] * max(len(dates) - base - len(cash), 0) + list(cash)
    final = (result.get("facts") or {}).get("final_value")
    ended = any(trade["open"] for trade in result.get("trades") or [])
    rows, top = [], capital
    for at in range(window, len(dates)):
        value, free = series["equity"][at], cash[at - base] if at - base < len(cash) else None
        if value is None:
            continue
        if at == len(dates) - 1 and ended and final is not None:
            value = free = final
        top = max(top, value)
        free = value if free is None else free
        rows.append({"date": dates[at], "total_value": value, "cash": free, "market_value": round(value - free, 2),
                     "net_value": round(value / capital, 6), "drawdown": round(value / top - 1, 6)})
    prices = [{"date": dates[at], **{name: series[name][at] for name in ("open", "high", "low", "close")}}
              for at in range(window, len(dates)) if series["close"][at] is not None]
    benchmark = {}
    for name, line in (("same_stock", "hold"), ("index", "index")):
        part = (result.get("benchmark") or {}).get(name)
        benchmark[name] = part and {**part, "curve": curve_rows(series, line)}
    same = benchmark.get("same_stock")
    if same and same.get("curve") and same.get("total_return") is not None:
        same["curve"][-1]["value"] = round(1 + same["total_return"], 6)
    return {**result, "equity": rows, "prices": prices, "benchmark": benchmark}


def net_rows(result: Mapping[str, Any]) -> List[Dict[str, Any]]:
    """[{date, net_value, drawdown}] of every day of the run: the daily curve of the older routes."""
    return [{"date": row["date"], "net_value": round(row["net_value"], 4), "drawdown": round(row["drawdown"], 4)}
            for row in old_tables(result)["equity"]]


def curve_rows(series: Mapping[str, Any], line: str) -> List[Dict[str, Any]]:
    """One line of the series as [{date, value}] from the first day on, value / capital; a closed day keeps the last value."""
    values, last, out = series.get(line) or [], None, []
    for at, value in enumerate(values):
        last = value if value is not None else last
        if at >= series["window"] and last is not None:
            out.append({"date": series["dates"][at], "value": round(last / series["capital"], 6)})
    return out


def day_of(value: Any) -> str:
    return as_day(value)
