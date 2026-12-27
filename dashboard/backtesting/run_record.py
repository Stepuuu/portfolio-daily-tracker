"""A finished run as one plain record (``contracts.RunRecord``): what the referee, the trust checks, the statistics and the
service read. Nothing is worked out here; everything is what the broker, the feed and the strategy wrote down during the run."""
import math
from typing import Any, Dict, List, Mapping, Optional, get_args

import numpy as np
import pandas as pd

from backtesting.contracts import FillReason, InstrumentFacts, RunRecord, StrategyError, as_day, new_record
from backtesting.strategies.base import Order, Trade
from core.texts import msg

FILL_REASONS = get_args(FillReason)
_SENT_TYPES = ("limit", "stop", "target", "trailing")          # the ones with a price level


class EventView:
    """A corporate action as ``on_corporate_action`` gets it: the fields of contracts.EventRow (``event.date``,
    ``event.shares_after``, ``event.dividend`` ...), read-only."""
    __slots__ = ("_EventView__row",)

    def __init__(self, row: Mapping[str, Any]):
        object.__setattr__(self, "_EventView__row", dict(row))

    def __getattr__(self, name: str):
        if name.startswith("__") or name == "_EventView__row":
            raise AttributeError(name)
        try:
            return self.__row[name]
        except KeyError:
            raise AttributeError(f"a corporate action has no {name!r}; it has {', '.join(self.__row)}") from None

    def __setattr__(self, name: str, value) -> None:
        raise StrategyError(msg("除权除息的记录不能改（event.{name}）。", name=name), kind="runtime",
                            hint=msg("要调整自己记住的价格，请写 self.{name} *= price_factor 这样的语句。", name="stop_price"))

    def __repr__(self) -> str:
        return f"EventView({self.__row})"


def plain(value: Any) -> Any:
    """``value`` as JSON knows it: numpy numbers and days become plain ones, NaN and infinity None, anything else its text."""
    if value is None or isinstance(value, (bool, str)):
        return value
    if isinstance(value, np.generic):
        value = value.item()
    if isinstance(value, bool):
        return value
    if isinstance(value, int):
        return int(value)
    if isinstance(value, float):
        return float(value) if math.isfinite(value) else None
    if isinstance(value, Mapping):
        return {str(key): plain(item) for key, item in value.items()}
    if isinstance(value, (list, tuple, set, frozenset, np.ndarray, pd.Index, pd.Series)):
        return [plain(item) for item in value]
    if hasattr(value, "strftime"):
        return as_day(value)
    return str(value)


def _count(quantity) -> int:
    return int(round(float(quantity)))


def order_row(order: Order, lot: int, at_end: bool) -> Dict[str, Any]:
    """contracts.OrderRow. ``at_end``: it still worked when the data ended."""
    kind = getattr(order, "record_type", order.order_type)       # broker.simulated.HoldEntry has a name of its own
    whole = order.follow_position or kind in ("reinvest", "hold")
    sent, changes = order.sent, [dict(change) for change in order.changes]
    quantity = None if whole else _count(sent["quantity"])
    if quantity == 0:                 # a dated entry that was less than one lot at the close it was sent
        quantity = lot
        changes.insert(0, {"date": sent["date"], "quantity": 0, "level": None, "cause": "size"})
    status = {"filled": "filled", "partial_cancelled": "partial", "rejected": "rejected", "expired": "expired"}.get(order.status, "cancelled")
    if at_end:
        status = "open_at_end"
    elif order.filled_qty and status in ("expired", "cancelled", "rejected"):
        status = "partial"
    untried = at_end and not getattr(order, "tried", True)       # the rest of a stop that triggered on the last session
    reason = order.withdrawn or ("end_of_data" if untried else order.reason) or None
    return {
        "id": order.order_id, "symbol": order.symbol, "side": order.direction, "type": kind, "quantity": quantity,
        "level": float(sent["level"]) if order.order_type in _SENT_TYPES else None,
        "pct": float(order.weight * 100) if kind == "hold" else None if order.attached_to is None else float(order.pct), "attached_to": order.attached_to,
        "decided_on": sent["date"], "not_before": order.not_before, "status": status,
        "reason": None if status == "filled" else reason, "changes": changes}


def fill_row(number: int, trade: Trade, last_day: str) -> Dict[str, Any]:
    """contracts.FillRow. The end valuation belongs to the last session of the run, whatever day the price is of."""
    end = trade.phase == "end"
    costs = {} if trade.spread_cost is None else {"spread_cost": float(trade.spread_cost), "impact_cost": float(trade.impact_cost)}
    return {
        "no": number, "order_id": None if end else trade.order_id, "date": last_day if end else as_day(trade.timestamp),
        "symbol": trade.symbol, "side": trade.direction, "phase": trade.phase, "quantity": _count(trade.quantity),
        "basis": float(trade.basis), "price": float(trade.price), "fees": {name: float(cost) for name, cost in trade.fees.items()},
        "dividend_tax": float(trade.dividend_tax),
        "reason": "end_mark" if end else trade.reason if trade.reason in FILL_REASONS and trade.reason != "end_mark" else "signal",
        "ambiguous": bool(trade.ambiguous), **costs}


def _config(config) -> Dict[str, Any]:
    schedule = config.fee_schedule
    return {**plain(config.settings()), "fee_schedule": None if schedule is None else plain(getattr(schedule, "data", str(schedule)))}


def _rows_of(strategy, name: str) -> Optional[List[Any]]:
    """What a strategy kept under ``name``: a list, or a method that gives it. None when it has no such thing."""
    rows = getattr(strategy, name, None)
    rows = rows() if callable(rows) else rows
    return None if rows is None else plain(rows)


def build_record(*, engine_version: str, mode: str, symbol: str, ticker: str, broker, strategy, feed, facts: Optional[InstrumentFacts],
                 base_day: Optional[str], end_marks: List[Dict[str, Any]], stale: List[Dict[str, Any]]) -> RunRecord:
    """The RunRecord of the run ``broker`` and ``strategy`` have finished; ``feed`` is the primary symbol's."""
    equity = [dict(row) for row in broker.equity_rows]
    dates = [row["date"] for row in equity if row["date"] != base_day]
    days, inside = [as_day(day) for day in feed.days], set(dates)
    last_day = dates[-1] if dates else base_day
    lines = _rows_of(strategy, "indicator_rows")
    return new_record(
        engine_version=engine_version, price_mode=mode, symbol=symbol, ticker=ticker, capital=float(broker.initial_cash),
        warmup_rows=sum(day < dates[0] for day in days) if dates else len(days), base_date=base_day, config=_config(broker.config),
        facts=plain((facts or InstrumentFacts()).to_dict()), parameters=plain(strategy.parameters),
        strategy={"name": str(strategy.name), "class": type(strategy).__name__}, dates=dates, bar_dates=days,
        orders=[order_row(order, broker.config.lot_for(order.symbol), id(order) in broker.open_at_end) for order in broker.book],
        fills=[fill_row(number, trade, last_day) for number, trade in enumerate(broker.trades, 1)],
        events=[plain(row) for row in broker.events], equity=equity, final_value=float(broker.total_value),
        interest=[[day, float(earned)] for day, earned in broker.ledger.interest if day in inside],
        unfilled=[{**plain(row), "quantity": float(row["quantity"])} for row in broker.unfilled],
        end_marks=[{**plain(row), "quantity": float(row["quantity"]), "blocked_quantity": float(row["blocked_quantity"])} for row in end_marks],
        stale=[plain(row) for row in stale],
        first_value={name: None if at is None else days[at] for name, at in feed.first_values().items()},
        indicators=lines if lines is not None else feed.lines(), plots=_rows_of(strategy, "plot_rows") or [],
        conditions=_rows_of(strategy, "condition_rows") or [], logs=_rows_of(strategy, "log_rows") or [],
        logs_dropped=int(getattr(strategy, "logs_dropped", 0)))
