"""The shared types of a backtest: what the data layer hands to the engine, what a run gives back, and the errors between them.

Every part of the backtester builds against this file and nothing else of the others:

    CorporateAction, merge_actions, growth_factors, adjust_frame    dividends, splits, rights and the prices they make
    InstrumentFacts, DataCheck, MarketData                          everything one run knows about one instrument
    RunRecord, new_record, validate_record                          everything one run gives back, as plain JSON
    floor_to_tick ... round_money, grow_shares                      prices, money and shares, rounded in Decimal
    StrategyError, FutureDataError, problem_record                  a mistake in a strategy, as the pages show it
    BarsUnavailableError, ActionsUnavailable                        no bars, or no dividends and splits, to run on

Words used everywhere:

    raw             the price traded on that day, in that day's shares
    price_factor    what one event left of the previous close for a holder, below 1 for a dividend: what he was paid is taken out.
                    Prices and price levels are multiplied by it
    reference       the exchange's previous close of an ex-date, from which the day's limits are counted. The same thing in most
                    cases; not when some shares get nothing (a company's own ones) or when creditors get the new ones
    F(t)            growth factor: 1.0 on the first bar, times 1 / price_factor at every event. raw * F compares across events
    S(t)            share factor: 1.0 on the first bar, times 1 + share_ratio at every event (rights and cash are not in it)
    as of day t     price of day s: raw(s) * F(s) / F(t); volume of day s: volume(s) * S(t) / S(s)

This file imports the standard library, numpy and pandas only, so the referee and the child process of a strategy can use it.
It has therefore no texts for people: whoever raises an error or makes a DataCheck passes the text (``msg(...)``). The
messages of its own ValueErrors name the wrong value for a programmer.
"""
from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass, field, fields
from datetime import date, datetime
from decimal import ROUND_CEILING, ROUND_FLOOR, ROUND_HALF_EVEN, Context, Decimal
from functools import lru_cache
from typing import (
    Any, Callable, Dict, Iterable, List, Literal, Mapping, NewType, Optional, Sequence, Tuple, TypedDict, Union, get_args,
    get_origin, get_type_hints, is_typeddict,
)

import numpy as np
import pandas as pd

# ------------------------------------------------------------------ #
#  Price modes
# ------------------------------------------------------------------ #

#: How a run reads prices. real: signals on as-of prices, fills at traded prices, events booked in the account. qfq / hfq: both
#: on proportionally adjusted prices, events not booked. "": traded prices, events ignored. Stored, imported and loaded bars
#: know the last three only (data.quality.SUPPORTED_ADJUSTMENTS): "real" is a way to run, not a kind of bar.
PRICE_MODES = ("real", "qfq", "hfq", "")


def normalize_mode(mode: Optional[str]) -> str:
    """One of PRICE_MODES. "none" and None are "", as in repository.normalize_adjust; case and outer spaces do not matter."""
    value = "" if mode is None else str(mode).strip().lower()
    value = "" if value == "none" else value
    if value not in PRICE_MODES:
        raise ValueError(f"unknown price mode {mode!r}: use real, qfq, hfq or none")
    return value


def mode_name(mode: Optional[str]) -> str:
    """The mode as the API writes it: "none" instead of ""."""
    return normalize_mode(mode) or "none"


# ------------------------------------------------------------------ #
#  Errors
# ------------------------------------------------------------------ #

class BarsUnavailableError(RuntimeError):
    """No bars for the request: not in the cache, and the download was not made or failed."""


class NoBars(ValueError):
    """The source answered, and has no bars of this code for the days: another day or another code is needed, not another try."""


class ActionsUnavailable(BarsUnavailableError):
    """Dividends and splits could not be fetched: real, qfq and hfq cannot run. Never raised for "there are none"."""


#: What went wrong in a strategy (pages contract, `Problem.kind`).
ProblemKind = Literal["syntax", "import", "name", "future", "load", "runtime", "order", "timeout", "memory", "refused", "rule"]
PROBLEM_KINDS = get_args(ProblemKind)

Day = NewType("Day", str)                        # YYYY-MM-DD, the exchange's date


class ProblemFrame(TypedDict):
    line: int
    name: str
    text: str


class Problem(TypedDict):
    """The problem record of the pages contract. Lines and columns count from 1; end_column is the first column after the mark."""
    level: Literal["error", "warning"]
    kind: ProblemKind
    message: str
    hint: Optional[str]                          # what to do next
    line: Optional[int]                          # None: the whole file
    column: Optional[int]                        # None for errors at run time on Python 3.10
    end_column: Optional[int]
    bar_date: Optional[Day]                      # the day the strategy was on; None outside a run
    path: Optional[str]                          # rules: JSON pointer of the wrong part, /entry/all/0/right
    frames: List[ProblemFrame]                          # innermost last, the user's own file only


def problem_record(message: str, *, kind: str = "runtime", level: str = "error", hint: Optional[str] = None,
                   line: Optional[int] = None, column: Optional[int] = None, end_column: Optional[int] = None,
                   bar_date: Any = None, path: Optional[str] = None, frames: Iterable[Mapping[str, Any]] = ()) -> Problem:
    """A Problem with every key. ``message`` and ``hint`` are kept as given (a ``msg`` stays one). ValueError for a wrong value."""
    problem: Any = {"level": level, "kind": kind, "message": message, "hint": hint, "line": line, "column": column,
                    "end_column": end_column, "bar_date": None if bar_date is None else as_day(bar_date), "path": path,
                    "frames": [dict(frame) for frame in frames]}
    _require(problem, Problem, "problem")
    return problem


class StrategyError(Exception):
    """A mistake in a strategy, found while it is checked, loaded or run. ``problem`` is its Problem record.

    ``StrategyError(msg("..."), kind="order", hint=msg("..."))``; whoever knows the place adds it:
    ``error.problem.update(line=12, bar_date="2024-06-05", frames=[...])``."""

    kind = "runtime"

    def __init__(self, message: str, *, kind: Optional[str] = None, hint: Optional[str] = None, line: Optional[int] = None,
                 column: Optional[int] = None, end_column: Optional[int] = None, bar_date: Any = None,
                 path: Optional[str] = None, frames: Iterable[Mapping[str, Any]] = ()):
        super().__init__(message)
        self.problem: Problem = problem_record(
            message, kind=kind or type(self).kind, hint=hint, line=line, column=column, end_column=end_column,
            bar_date=bar_date, path=path, frames=frames)

    @staticmethod
    def from_problem(problem: Mapping[str, Any]) -> "StrategyError":
        """The error a child process reported; a FutureDataError when its kind is "future". ValueError for a wrong record."""
        _require(problem, Problem, "problem")
        values = {key: value for key, value in problem.items() if key not in ("message", "level")}
        return (FutureDataError if problem["kind"] == "future" else StrategyError)(problem["message"], **values)


class FutureDataError(StrategyError):
    """The strategy asked for the full table or for a day after the present one."""

    kind = "future"


# ------------------------------------------------------------------ #
#  Prices, money and shares in Decimal
# ------------------------------------------------------------------ #

_EXACT = Context(prec=40, rounding=ROUND_HALF_EVEN)
_NEAR = Decimal("1e-9")          # a price this close (relative) to a tick is that tick, a share count to a whole one is whole
_NOISE = Decimal("1e-14")        # what float products add to an amount of money (relative)
_CENT = Decimal("0.01")
_ONE = Decimal(1)

Number = Union[int, float, Decimal]


def _decimal(value: Any) -> Decimal:
    """The number as it is written: 0.1 is 0.1, not its binary neighbour."""
    number = value if isinstance(value, Decimal) else Decimal(int(value)) if isinstance(value, (int, np.integer)) \
        else Decimal(repr(float(value)))
    if not number.is_finite():
        raise ValueError(f"not a finite number: {value!r}")
    return number


def _whole(count: Decimal, near: Decimal, rounding: str) -> Decimal:
    """``count`` as a whole number: the next one when it is within ``near`` of it, else rounded."""
    nearest = count.to_integral_value(rounding=ROUND_HALF_EVEN)
    return nearest if _EXACT.subtract(nearest, count).copy_abs() <= near else count.to_integral_value(rounding=rounding)


def _half_up(count: Decimal, near: Decimal) -> Decimal:
    low = count.to_integral_value(rounding=ROUND_FLOOR)
    return _EXACT.add(low, _ONE) if _EXACT.add(_EXACT.subtract(count, low), near) >= Decimal("0.5") else low


def _on_ticks(price: Number, tick: Number, rounding: Optional[str]) -> float:
    value, step = _decimal(price), _decimal(tick)
    if step <= 0:
        raise ValueError(f"the tick must be above 0, got {tick!r}")
    count, near = _EXACT.divide(value, step), _EXACT.divide(_EXACT.multiply(value.copy_abs(), _NEAR), step)
    return float(_EXACT.multiply(_whole(count, near, rounding) if rounding else _half_up(count, near), step))


def floor_to_tick(price: Number, tick: Number) -> float:
    """The highest tick not above ``price``. A price within 1e-9 (relative) of a tick is that tick, here and below."""
    return _on_ticks(price, tick, ROUND_FLOOR)


def ceil_to_tick(price: Number, tick: Number) -> float:
    """The lowest tick not below ``price``."""
    return _on_ticks(price, tick, ROUND_CEILING)


def nearest_tick(price: Number, tick: Number) -> float:
    """The nearest tick, half up: reference prices and limit prices."""
    return _on_ticks(price, tick, None)


def is_on_tick(price: Number, tick: Number) -> bool:
    return nearest_tick(price, tick) == floor_to_tick(price, tick) == ceil_to_tick(price, tick)


def round_to_tick(price: Number, tick: Number, side: str) -> float:
    """A fill price after slippage, rounded against the trader: a buy up, a sell down. Clamp it to the bar and the limits after."""
    if side not in ("buy", "sell"):
        raise ValueError(f"side must be buy or sell, got {side!r}")
    return ceil_to_tick(price, tick) if side == "buy" else floor_to_tick(price, tick)


def order_level(level: Number, tick: Number, side: str, order_type: str) -> float:
    """The price a bar is compared with: a stop, a trailing stop and a buy limit rounded down, a target and a sell limit up.
    The order itself keeps the unrounded level."""
    if order_type in ("stop", "trailing") and side == "sell" or (order_type, side) == ("limit", "buy"):
        return floor_to_tick(level, tick)
    if (order_type, side) in (("target", "sell"), ("limit", "sell")):
        return ceil_to_tick(level, tick)
    raise ValueError(f"no price level for a {side} order of type {order_type!r}")


def round_money(*factors: Number) -> float:
    """The product of ``factors`` in cents, half up: ``round_money(shares, cash_per_share)`` is exact where floats are not."""
    product = _ONE
    for factor in factors:
        product = _EXACT.multiply(product, _decimal(factor))
    count = _EXACT.divide(product, _CENT)
    return float(_EXACT.multiply(_half_up(count, _EXACT.multiply(count.copy_abs(), _NOISE)), _CENT))


def grow_shares(shares: Number, share_ratio: Number) -> Tuple[int, float]:
    """(whole shares, fraction of a share) that ``shares`` become: 333 at 0.5 -> (499, 0.5), 100 at -0.9 -> (10, 0.0)."""
    grown = _EXACT.multiply(_decimal(shares), _EXACT.add(_ONE, _decimal(share_ratio)))
    whole = _whole(grown, _EXACT.multiply(grown.copy_abs(), _NEAR), ROUND_FLOOR)
    return int(whole), float(max(_EXACT.subtract(grown, whole), Decimal(0)))


# ------------------------------------------------------------------ #
#  Dividends, splits, rights
# ------------------------------------------------------------------ #

#: "unpaid": the exchange lowered the reference price and the holder got nothing, as in most reorganisations of a bankrupt company.
ACTION_KINDS = ("cash", "bonus", "split", "rights", "in_kind", "spin_off", "unpaid")

_DAY = re.compile(r"\d{4}-\d{2}-\d{2}")


def as_day(value: Any) -> str:
    """YYYY-MM-DD of a text (a time of day after it is dropped), a date or a Timestamp. ValueError when it is no day."""
    if isinstance(value, (datetime, date)):
        if value is pd.NaT:
            raise ValueError("no day: NaT")
        return value.strftime("%Y-%m-%d")
    text = str(value)
    if not _DAY.fullmatch(text[:10]) or len(text) > 10 and text[10] not in "T ":
        raise ValueError(f"not a day (YYYY-MM-DD): {value!r}")
    return date.fromisoformat(text[:10]).isoformat()


@dataclass(frozen=True)
class CorporateAction:
    """What one company or fund did on one ex-date. Amounts and ratios are per share held BEFORE it.

    ``cash``, shares and rights are what a holder gets, before tax; the account, F and every signal use them (``price_factor``).
    ``reference_factor`` is what the exchange did to the price; only the limits of the day use it (``reference_price``). They differ
    for a company that holds its own shares, and far for one whose new shares go to its creditors."""

    ex_date: str                                 # YYYY-MM-DD, the exchange's date
    cash: float = 0.0                            # in the currency of the quote; shares in kind and spin-offs at their value
    share_ratio: float = 0.0                     # new shares per old one: 10 for 8 more = 0.8, 5:1 split = 4, 1-for-10 = -0.9;
    #                                              as exact as a float can be (1 / 3, not 0.3333): shares are counted with it
    rights_ratio: float = 0.0                    # rights shares offered per old share
    rights_price: float = 0.0
    reference_factor: Optional[float] = None     # the exchange's reference price of the day / previous close, when a source
    #                                              states it (mainland stocks); it stands for the whole day. None: as paid
    pay_date: Optional[str] = None
    record_date: Optional[str] = None
    kinds: Tuple[str, ...] = ()                  # of ACTION_KINDS
    sources: Tuple[str, ...] = ()
    checked: bool = False                        # a second source agrees
    note: str = ""                               # shown to the user when not empty
    spun: float = 0.0                            # the part of ``cash`` that is the value of another company's shares (a spin-off)
    spun_part: Optional[float] = None            # what they were of the value of both companies together, at one and the same time after
    #                                              they were parted. F lowers the price by it: close - spun would mix the prices of two days

    def __post_init__(self):
        put = lambda name, value: object.__setattr__(self, name, value)        # noqa: E731
        put("ex_date", as_day(self.ex_date))
        for name in ("pay_date", "record_date"):
            put(name, None if getattr(self, name) in (None, "") else as_day(getattr(self, name)))
        for name in ("cash", "share_ratio", "rights_ratio", "rights_price", "reference_factor", "spun", "spun_part"):
            if getattr(self, name) is not None:
                put(name, float(_decimal(getattr(self, name))))
        for name in ("kinds", "sources"):
            value = getattr(self, name)
            put(name, (value,) if isinstance(value, str) else tuple(value))
        put("checked", bool(self.checked))
        wrong = ("cash is below 0" if self.cash < 0 else
                 "share_ratio must be above -1" if self.share_ratio <= -1 else
                 "rights_ratio is below 0" if self.rights_ratio < 0 else
                 "rights need a price above 0 (free shares are share_ratio)" if self.rights_ratio and self.rights_price <= 0 else
                 "reference_factor must be above 0" if self.reference_factor is not None and self.reference_factor <= 0 else
                 "spun must be a part of cash" if not 0 <= self.spun <= self.cash else
                 "spun and spun_part belong together, and the part is between 0 and 1"
                 if bool(self.spun) != (self.spun_part is not None) or self.spun_part is not None and not 0 < self.spun_part < 1 else
                 f"unknown kinds {self.kinds}" if set(self.kinds) - set(ACTION_KINDS) else None)
        if wrong:
            raise ValueError(f"corporate action of {self.ex_date}: {wrong}")

    @property
    def due(self) -> str:
        """The day its cash can be used: the pay date, never before the ex-date; the ex-date when it is not known."""
        return max(self.pay_date or self.ex_date, self.ex_date)

    def _left(self, prev_close: Number) -> Decimal:
        """What the event leaves of the previous close for a holder, not rounded."""
        close = _decimal(prev_close)
        if close <= 0:
            raise ValueError(f"corporate action of {self.ex_date}: previous close {prev_close!r} is not above 0")
        rights = _decimal(self.rights_ratio)
        paid = _EXACT.subtract(_decimal(self.cash), _decimal(self.spun))
        worth = _EXACT.add(_EXACT.subtract(close, paid), _EXACT.multiply(rights, _decimal(self.rights_price)))
        if worth <= 0:
            raise ValueError(f"corporate action of {self.ex_date}: pays {self.cash!r} on a previous close of {prev_close!r}")
        if self.spun_part is not None:
            worth = _EXACT.multiply(worth, _EXACT.subtract(_ONE, _decimal(self.spun_part)))
        return _EXACT.divide(worth, _EXACT.add(_EXACT.add(_ONE, _decimal(self.share_ratio)), rights))

    def _reference(self, prev_close: Number) -> Decimal:
        """The exchange's reference price, not rounded."""
        if self.reference_factor is None:
            return self._left(prev_close)
        close = _decimal(prev_close)
        if close <= 0:
            raise ValueError(f"corporate action of {self.ex_date}: previous close {prev_close!r} is not above 0")
        return _EXACT.multiply(close, _decimal(self.reference_factor))

    def price_factor(self, prev_close: Number) -> float:
        """What is left of the previous close for a holder, not rounded:
        (C - cash + rights_ratio * rights_price) / (1 + share_ratio + rights_ratio) / C; of a spin-off
        (C - (cash - spun) + rights_ratio * rights_price) * (1 - spun_part) / (1 + share_ratio + rights_ratio) / C."""
        return float(_EXACT.divide(self._left(prev_close), _decimal(prev_close)))

    def limit_factor(self, prev_close: Number) -> float:
        """The exchange's reference price / previous close, not rounded: ``reference_factor``, or what the amounts make of it."""
        return float(_EXACT.divide(self._reference(prev_close), _decimal(prev_close)))

    def reference_price(self, prev_close: Number, tick: Number) -> float:
        """What the exchange shows as the previous close on the ex-date, and counts the limits from: on the nearest tick, half up."""
        return nearest_tick(self._reference(prev_close), tick)

    def to_dict(self) -> Dict[str, Any]:
        """Plain JSON types; ``from_dict`` makes the same action of it."""
        out = {item.name: getattr(self, item.name) for item in fields(self)}
        return {**out, "kinds": list(self.kinds), "sources": list(self.sources)}

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "CorporateAction":
        unknown = sorted(set(data) - {item.name for item in fields(cls)})
        if unknown:
            raise ValueError(f"unknown fields of a corporate action: {', '.join(unknown)}")
        return cls(**data)


def merge_actions(actions: Iterable[CorporateAction]) -> List[CorporateAction]:
    """In date order, one per ex-date. Of one day: cash, share_ratio and rights_ratio add up (all are per old share), the rights
    price is the average weighted by ratio, the last pay date and record date count, ``checked`` only when all are.

    A stated reference_factor stands for the whole day; two different ones for one day raise ValueError."""
    days: Dict[str, List[CorporateAction]] = {}
    for action in actions:
        days.setdefault(action.ex_date, []).append(action)
    return [_merged(days[day]) if len(days[day]) > 1 else days[day][0] for day in sorted(days)]


def _merged(actions: Sequence[CorporateAction]) -> CorporateAction:
    def total(values: Iterable[Decimal]) -> Decimal:
        out = Decimal(0)
        for value in values:
            out = _EXACT.add(out, value)
        return out

    def last(days: Iterable[Optional[str]]) -> Optional[str]:
        return max((day for day in days if day), default=None)

    stated = [action.reference_factor for action in actions if action.reference_factor is not None]
    if any(not math.isclose(value, stated[0], rel_tol=1e-9) for value in stated):
        raise ValueError(f"corporate actions of {actions[0].ex_date}: two reference factors for one day, {stated}")
    rights = total(_decimal(action.rights_ratio) for action in actions)
    kept = _ONE
    for action in actions:
        kept = _EXACT.multiply(kept, _EXACT.subtract(_ONE, _decimal(action.spun_part or 0)))
    paid = total(_EXACT.multiply(_decimal(action.rights_ratio), _decimal(action.rights_price)) for action in actions)
    every = lambda name: tuple(dict.fromkeys(item for action in actions for item in getattr(action, name)))      # noqa: E731
    return CorporateAction(
        ex_date=actions[0].ex_date,
        cash=float(total(_decimal(action.cash) for action in actions)),
        share_ratio=float(total(_decimal(action.share_ratio) for action in actions)),
        rights_ratio=float(rights), rights_price=float(_EXACT.divide(paid, rights)) if rights else 0.0,
        reference_factor=stated[0] if stated else None,
        pay_date=last(action.pay_date for action in actions), record_date=last(action.record_date for action in actions),
        kinds=tuple(kind for kind in ACTION_KINDS if kind in every("kinds")), sources=every("sources"),
        checked=all(action.checked for action in actions),
        note="；".join(dict.fromkeys(action.note for action in actions if action.note)),
        spun=float(total(_decimal(action.spun) for action in actions)), spun_part=float(_EXACT.subtract(_ONE, kept)) if kept != _ONE else None)


def _days_of(index: Any, what: str) -> pd.DatetimeIndex:
    """A DatetimeIndex of ascending days without a time zone, each once."""
    if not isinstance(index, pd.DatetimeIndex):
        raise ValueError(f"{what} must have a DatetimeIndex, got {type(index).__name__}")
    if index.tz is not None or index.hasnans or not index.equals(index.normalize()):
        raise ValueError(f"{what} must have days without a time or a time zone")
    if not index.is_monotonic_increasing or not index.is_unique:
        raise ValueError(f"{what} must be in ascending order with every day once")
    return index


def _event_steps(raw: pd.DataFrame, actions: Iterable[CorporateAction]) -> Dict[int, Tuple[Decimal, Decimal, Decimal]]:
    """{position of the first bar from the ex-date on: (price factor, share growth, the exchange's reference price not rounded)} of all
    events between it and the bar before, chained: each takes what the one before left as its previous close."""
    days, closes, steps = _days_of(raw.index, "raw bars"), raw["close"].to_numpy(dtype=float), {}
    for action in merge_actions(actions):
        at = int(days.searchsorted(pd.Timestamp(action.ex_date)))
        if not 0 < at < len(days):
            continue                             # before the second bar or after the last: no price of this series steps
        close = _decimal(closes[at - 1])
        factor, growth, reference = steps.get(at, (_ONE, _ONE, close))
        before = _EXACT.multiply(close, factor)
        steps[at] = (_EXACT.multiply(factor, _EXACT.divide(action._left(before), before)),
                     _EXACT.multiply(growth, _EXACT.add(_ONE, _decimal(action.share_ratio))), action._reference(reference))
    return steps


def growth_factors(raw: pd.DataFrame, actions: Iterable[CorporateAction]) -> Tuple[pd.Series, pd.Series]:
    """(F, S) on the days of ``raw`` (its ``close`` is read), both 1.0 on the first bar, so cutting the end changes no value.

    An event steps the first bar on or after its ex-date; one on or before the first bar or after the last bar steps none. ``raw``
    must hold traded days only: a halted day filled with the old close would step without a price (MarketData.build drops them)."""
    growth, shares = np.ones(len(raw)), np.ones(len(raw))
    for at, (factor, more, _) in _event_steps(raw, actions).items():
        growth[at], shares[at] = float(_EXACT.divide(_ONE, factor)), float(more)
    return (pd.Series(np.cumprod(growth), index=raw.index, name="factor"),
            pd.Series(np.cumprod(shares), index=raw.index, name="share_factor"))


#: Columns that hold a price of their own day. Everything else but volume and pct_change is left alone by an adjustment.
PRICE_COLUMNS = ("open", "high", "low", "close", "vwap")


def _scaled(raw: pd.DataFrame, prices: pd.Series, shares: pd.Series, mode: str, sources: Iterable[str]) -> pd.DataFrame:
    out = raw.copy()
    for name in PRICE_COLUMNS:
        if name in out:
            out[name] = raw[name].astype(float) * prices
    if "volume" in out:
        out["volume"] = raw["volume"].astype(float) / shares
    if "pct_change" in out:
        out["pct_change"] = (out["close"] / out["close"].shift(1) - 1) * 100
    out.attrs.update(adjust=mode, factor_sources=list(dict.fromkeys(sources)))
    return out


def adjust_frame(raw: pd.DataFrame, actions: Iterable[CorporateAction], mode: str) -> pd.DataFrame:
    """A copy of ``raw`` in ``mode``: "qfq" is raw * F / F(last bar), "hfq" is raw * F; "real" and "" are the traded prices.

    Prices (PRICE_COLUMNS) take the growth factor, ``volume`` the share factor the other way; ``pct_change`` is worked out again
    in percent (the first bar has none: NaN); amount, turnover and columns this file does not know stay, so derive features
    after adjusting (an average price made of ``amount / volume`` would miss the cash: scale the raw one).
    ``attrs`` are kept; an adjusted frame also has ``adjust`` and ``factor_sources``."""
    mode, actions = normalize_mode(mode), list(actions)
    if mode in ("real", ""):
        return raw.copy()
    growth, shares = growth_factors(raw, actions)
    if mode == "qfq" and len(raw):
        growth, shares = growth / growth.iloc[-1], shares / shares.iloc[-1]
    return _scaled(raw, growth, shares, mode, (source for action in actions for source in action.sources))


# ------------------------------------------------------------------ #
#  Facts and checks
# ------------------------------------------------------------------ #

LOT_SOURCES = ("exchange", "rule", "assumed")
#: Which daily limit applies (broker/market_rules.py has the dated numbers). The first five are its own names of the boards.
LIMIT_CLASSES = ("main", "chinext", "star", "bse", "fund", "fund20", "st", "none")


@dataclass(frozen=True)
class InstrumentFacts:
    """What is known about an instrument beyond its code. None: not known, the rules decide from the code."""

    name: Optional[str] = None
    lot: Optional[int] = None                    # shares of one lot as the exchange states it
    lot_source: str = "rule"                     # exchange: from its list; rule: follows from the code; assumed: a guess, say so
    lot_as_of: Optional[str] = None              # the day of the exchange's list
    stamp_exempt: Optional[bool] = None          # Hong Kong: no stamp duty
    same_day_resale: Optional[bool] = None       # shares bought today can be sold today
    limit_class: Optional[str] = None            # of LIMIT_CLASSES
    listed: Optional[str] = None                 # first trading day

    def __post_init__(self):
        for name in ("lot_as_of", "listed"):
            if getattr(self, name) is not None:
                object.__setattr__(self, name, as_day(getattr(self, name)))
        if self.lot is not None and (isinstance(self.lot, bool) or not isinstance(self.lot, int) or self.lot < 1):
            raise ValueError(f"lot must be a whole number above 0, got {self.lot!r}")
        if self.lot_source not in LOT_SOURCES:
            raise ValueError(f"lot_source must be one of {LOT_SOURCES}, got {self.lot_source!r}")
        if self.limit_class is not None and self.limit_class not in LIMIT_CLASSES:
            raise ValueError(f"limit_class must be one of {LIMIT_CLASSES}, got {self.limit_class!r}")

    def to_dict(self) -> Dict[str, Any]:
        return {item.name: getattr(self, item.name) for item in fields(self)}

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "InstrumentFacts":
        """Names it does not know are left out: a store may have been written by a later version."""
        return cls(**{item.name: data[item.name] for item in fields(cls) if item.name in data})


CHECK_STATUSES = ("ok", "warn", "bad", "unknown")


@dataclass(frozen=True)
class DataCheck:
    """One check of the data. bad: do not run on it; warn: show it; unknown: could not be checked, ``text`` says why."""

    id: str                                      # sessions moves events second_source half_days scale fresh, or demo
    status: str                                  # of CHECK_STATUSES
    title: str
    text: str
    count: int = 0                               # how many days or events it is about
    dates: Tuple[str, ...] = ()
    detail: Dict[str, Any] = field(default_factory=dict)          # plain JSON

    def __post_init__(self):
        if self.status not in CHECK_STATUSES:
            raise ValueError(f"status must be one of {CHECK_STATUSES}, got {self.status!r}")
        object.__setattr__(self, "dates", tuple(as_day(day) for day in self.dates))

    def to_dict(self) -> Dict[str, Any]:
        out = {item.name: getattr(self, item.name) for item in fields(self)}
        return {**out, "dates": list(self.dates), "detail": dict(self.detail)}

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "DataCheck":
        return cls(**{item.name: data[item.name] for item in fields(cls) if item.name in data})


# ------------------------------------------------------------------ #
#  Everything a run knows about one instrument
# ------------------------------------------------------------------ #

BAR_COLUMNS = ("open", "high", "low", "close", "volume", "amount", "pct_change", "turnover")
MARKET_DATA_FORMAT = 1

Tick = Union[int, float, Decimal, Callable[[str, float], Number]]


def _default_tick(ticker: str) -> Decimal:
    """0.001 for exchange-traded funds of the mainland (as market_rules.price_tick), 0.01 for the rest."""
    return Decimal("0.001") if re.fullmatch(r"SHA:5\d{5}|SHE:1[568]\d{4}", ticker) else _CENT


@dataclass(eq=False)
class MarketData:
    """Traded bars of one instrument, warm-up included, with everything needed to value and restate them.

    Make it with ``build``, never by hand: ``factors``, ``share_factors`` and ``reference`` must belong to ``raw`` and
    ``actions``. Treat it as read-only; ``cut`` and ``with_future`` give new ones."""

    ticker: str
    raw: pd.DataFrame                            # BAR_COLUMNS as floats; traded days only; prices as traded, volume in shares
    actions: List[CorporateAction]               # merged, in date order, from the first bar to the last session
    factors: pd.Series                           # F(t), on the days of raw
    share_factors: pd.Series                     # S(t), on the days of raw
    reference: pd.Series                         # official previous close: the close before, on ex-dates the exchange's reference
    #                                              price on the tick; NaN on the first bar. The limits are counted from it
    sessions: pd.DatetimeIndex                   # days the exchange was open, from the first bar on; every day of raw is one. A
    #                                              session without a bar is a halt, also after the last bar
    facts: InstrumentFacts = field(default_factory=InstrumentFacts)
    listed: Optional[str] = None                 # first trading day when the data show it (they begin after the day asked for)
    coverage: Any = None                         # repository.Coverage of a loaded one; None when built, cut or read from JSON
    checks: List[DataCheck] = field(default_factory=list)
    qfq_anchor: Tuple[float, float] = (1.0, 1.0)      # (F, S) of the last bar of the whole data; a cut keeps it

    @classmethod
    def build(cls, ticker: str, raw: pd.DataFrame, actions: Iterable[CorporateAction] = (), *,
              sessions: Optional[Iterable[Any]] = None, facts: Optional[InstrumentFacts] = None, tick: Optional[Tick] = None,
              listed: Any = None, coverage: Any = None, checks: Iterable[DataCheck] = ()) -> "MarketData":
        """The one way to make it, for the repository, tests, the demo and the child process.

        raw       open, high, low, close, volume on ascending days; a missing amount, pct_change or turnover becomes NaN, other
                  columns are dropped. A row without trading (volume 0 and one price, in a series that has volume) is a halt: it
                  is left out and its day stays a session, or an event in the halt would be counted on the old price
        actions   any order; merged per day; those before the first bar or after the last day of the data are left out
        sessions  None: no calendar, every row of raw is a session. Else the exchange's days; days before the first bar are
                  dropped, days of raw it lacks are added. Give days after the last bar only when the stock was halted then
        tick      a number, or tick(day, price) -> number; for the reference prices. None: 0.001 for mainland funds, else 0.01

        ValueError for missing columns, prices that are not above 0, or days out of order."""
        lacking = [name for name in BAR_COLUMNS[:5] if name not in raw]
        if lacking:
            raise ValueError(f"raw bars of {ticker} lack {', '.join(lacking)}")
        _days_of(raw.index, f"raw bars of {ticker}")
        bars = pd.DataFrame({name: raw[name].to_numpy(dtype=float) if name in raw else np.nan for name in BAR_COLUMNS},
                            index=_plain(raw.index, "date"))
        rows, prices = bars.index, bars[list(BAR_COLUMNS[:4])].to_numpy()
        idle = (prices == prices[:, :1]).all(axis=1) & (bars["volume"] == 0).to_numpy()
        if (bars["volume"] > 0).any():
            bars, prices = bars[~idle], prices[~idle]
        priced = (np.isfinite(prices) & (prices > 0)).all(axis=1)
        if not priced.all():
            raise ValueError(f"raw bars of {ticker}: no price above 0 on {as_day(bars.index[~priced][0])}")
        if bars.empty:
            raise ValueError(f"no raw bars of {ticker}")
        days = rows if sessions is None else _sessions(sessions).union(rows)
        days = _plain(days[days >= bars.index[0]])
        first, last = as_day(bars.index[0]), as_day(days[-1])
        kept = [action for action in merge_actions(actions) if first <= action.ex_date <= last]
        factors, share_factors = growth_factors(bars, kept)
        reference = bars["close"].shift(1).rename("reference")
        for at, (_, _, price) in _event_steps(bars, kept).items():
            step = tick(as_day(bars.index[at]), float(price)) if callable(tick) else _default_tick(ticker) if tick is None else tick
            reference.iloc[at] = nearest_tick(price, step)
        return cls(ticker=ticker, raw=bars, actions=kept, factors=factors, share_factors=share_factors, reference=reference,
                   sessions=days, facts=facts or InstrumentFacts(), listed=None if listed is None else as_day(listed),
                   coverage=coverage, checks=list(checks), qfq_anchor=(float(factors.iloc[-1]), float(share_factors.iloc[-1])))

    def frame(self, mode: str) -> pd.DataFrame:
        """The bars as a run in ``mode`` reads them (adjust_frame): traded prices for "real" and "". The earlier rows of a cut
        are the same as those of the whole data in every mode, "qfq" included: its anchor is not moved."""
        mode = normalize_mode(mode)
        if mode in ("real", ""):
            return self.raw.copy()
        growth, shares = self.qfq_anchor if mode == "qfq" else (1.0, 1.0)
        return _scaled(self.raw, self.factors / growth, self.share_factors / shares, mode,
                       (source for action in self.actions for source in action.sources))

    def cut(self, last_day: Any, *, keep_sessions: bool = False) -> "MarketData":
        """The same data as it was at the end of ``last_day``: later bars and events are gone, every earlier value is identical.

        keep_sessions leaves the calendar whole, as the look-ahead test wants it: the days after the cut are then halts. Coverage
        and checks speak of the whole data and are not carried over. ValueError when no bar is left."""
        day = pd.Timestamp(as_day(last_day))
        rows = int(self.raw.index.searchsorted(day, side="right"))
        if not rows:
            raise ValueError(f"{self.ticker} has no bar up to {as_day(last_day)}")
        return MarketData(
            ticker=self.ticker, raw=self.raw.iloc[:rows].copy(), factors=self.factors.iloc[:rows].copy(),
            share_factors=self.share_factors.iloc[:rows].copy(), reference=self.reference.iloc[:rows].copy(),
            actions=[action for action in self.actions if action.ex_date <= as_day(last_day)],
            sessions=self.sessions if keep_sessions else self.sessions[self.sessions <= day],
            facts=self.facts, listed=self.listed, qfq_anchor=self.qfq_anchor)

    def with_future(self, last_day: Any, later: pd.DataFrame) -> "MarketData":
        """The cut at ``last_day`` followed by other bars, for the look-ahead test: no event after the cut, F and S stay there,
        calendar and qfq anchor of the whole data. ``later``: bars after ``last_day`` with the columns ``build`` needs."""
        head = self.cut(last_day, keep_sessions=True)
        if len(later) and later.index[0] <= pd.Timestamp(as_day(last_day)):
            raise ValueError(f"the other bars must begin after {as_day(last_day)}")
        tail = later.reindex(columns=list(BAR_COLUMNS)).astype(float)
        tail.index = _plain(tail.index, "date")
        whole = MarketData.build(self.ticker, pd.concat([head.raw, tail]) if len(tail) else head.raw, sessions=self.sessions)
        index = whole.raw.index
        reference = whole.reference.copy()
        reference.iloc[:len(head.raw)] = head.reference.to_numpy()
        return MarketData(
            ticker=self.ticker, raw=whole.raw, actions=head.actions, reference=reference, sessions=whole.sessions,
            factors=head.factors.reindex(index, method="ffill"), share_factors=head.share_factors.reindex(index, method="ffill"),
            facts=self.facts, listed=self.listed, qfq_anchor=self.qfq_anchor)

    def to_json(self) -> Dict[str, Any]:
        """A dictionary of plain JSON types (NaN is null) for ``json.dumps``. ``coverage`` stays behind: the parent keeps its own.
        Texts of the checks become plain Chinese when they are written."""
        return {
            "format": MARKET_DATA_FORMAT, "ticker": self.ticker, "dates": _day_list(self.raw.index),
            "bars": {name: _numbers(self.raw[name]) for name in BAR_COLUMNS},
            "factors": _numbers(self.factors), "share_factors": _numbers(self.share_factors),
            "reference": _numbers(self.reference), "sessions": _day_list(self.sessions),
            "actions": [action.to_dict() for action in self.actions], "facts": self.facts.to_dict(), "listed": self.listed,
            "checks": [check.to_dict() for check in self.checks], "qfq_anchor": list(self.qfq_anchor)}

    @classmethod
    def from_json(cls, data: Union[Mapping[str, Any], str, bytes]) -> "MarketData":
        """The data ``to_json`` was made of, bit for bit (nothing is worked out again); also from the JSON text."""
        if isinstance(data, (str, bytes)):
            data = json.loads(data)
        if data.get("format") != MARKET_DATA_FORMAT:
            raise ValueError(f"market data of format {data.get('format')!r}; this version reads {MARKET_DATA_FORMAT}")
        index = _plain(pd.DatetimeIndex(data["dates"]), "date")
        column = lambda values, name=None: pd.Series(np.array(values, dtype=float), index=index, name=name)      # noqa: E731
        return cls(
            ticker=data["ticker"], raw=pd.DataFrame({name: column(data["bars"][name]) for name in BAR_COLUMNS}, index=index),
            actions=[CorporateAction.from_dict(item) for item in data["actions"]],
            factors=column(data["factors"], "factor"), share_factors=column(data["share_factors"], "share_factor"),
            reference=column(data["reference"], "reference"), sessions=_plain(pd.DatetimeIndex(data["sessions"])),
            facts=InstrumentFacts.from_dict(data["facts"]), listed=data["listed"],
            checks=[DataCheck.from_dict(item) for item in data["checks"]], qfq_anchor=tuple(data["qfq_anchor"]))


def _sessions(days: Iterable[Any]) -> pd.DatetimeIndex:
    index = days if isinstance(days, pd.DatetimeIndex) else pd.DatetimeIndex([as_day(day) for day in days])
    return _plain(_days_of(index, "sessions"))


def _plain(index: pd.DatetimeIndex, name: Optional[str] = None) -> pd.DatetimeIndex:
    """The same days as every other index here: nanoseconds, no frequency."""
    return pd.DatetimeIndex(index.as_unit("ns").to_numpy(), name=name)


def _day_list(index: pd.DatetimeIndex) -> List[str]:
    return index.strftime("%Y-%m-%d").tolist()


def _numbers(series: pd.Series) -> List[Optional[float]]:
    return [None if math.isnan(value) else value for value in series.to_numpy(dtype=float).tolist()]


# ------------------------------------------------------------------ #
#  Everything a run gives back
# ------------------------------------------------------------------ #

RECORD_VERSION = 1

FillReason = Literal["signal", "stop", "target", "trailing", "max_hold", "reinvest", "end_mark"]
DatedNumber = Tuple[Day, float]                  # [day, number], a JSON list


class OrderChange(TypedDict):
    """What an order became. An event counts in the session it is booked in; the other causes are decided at the close of
    ``date`` and count from the next session on."""
    date: Day
    quantity: Optional[int]                      # both as they are after the change
    level: Optional[float]
    cause: Literal["event", "strategy", "trail", "size"]      # trail: the trailing line moved up; size: a dated entry is sized
    #                                                           again from the last close before the open it can fill at


class OrderRow(TypedDict):
    """An order as it was decided; what happened to it later is in ``changes`` and ``status``. Orders sent while the run is being
    closed (from on_trade of the end valuation, from on_stop) are not listed: no session is left to fill them.

    An exit that belongs to a purchase (stop_pct, target_pct, trailing_pct of ``buy``) is an order of its own, made by the fill:
    ``attached_to`` is the id of the purchase, ``pct`` the distance, ``level`` follows from the average fill price, and
    ``decided_on`` is the day of the fill. It works from the fill on, in T+1 markets from the next session on.

    A ``hold`` owns the stock from ``not_before`` on: a purchase at the open of ``pct`` percent of the account that goes on. The first
    open that sells some of it decides the number of shares: as many as the money pays, fees included, at that price (events change the
    number with the shares). What a tenth of the volume leaves over is bought at the opens after, until the number is reached or the cash
    pays no lot more. It does not age, waits over halts and locked limits, has no exits of its own, and ends when the stock is sold."""
    id: str                                      # any text, once per run
    symbol: str
    side: Literal["buy", "sell"]
    type: Literal["market", "hold", "limit", "stop", "target", "trailing", "reinvest"]
    quantity: Optional[int]                      # shares, None: the whole position at that time; hold: what the money pays
    level: Optional[float]                       # not rounded, in the prices of decided_on; None for market, hold and reinvest
    pct: Optional[float]                         # attached exits: 8 for 8 %; hold: 100 for the whole account; None for every other order
    attached_to: Optional[str]                   # attached exits: the id of the purchase; None for every other order
    decided_on: Day                              # the session at whose close it was sent; it works from the next one on
    not_before: Optional[Day]                    # dated entries: not filled before this day
    status: Literal["filled", "partial", "expired", "cancelled", "rejected", "open_at_end"]
    reason: Optional[str]                        # why it did not fill, or not in full (limit_up, suspended, ...); None when it did
    changes: List[OrderChange]                   # what it became: an event rescaled it, or the strategy moved it


class _Fill(TypedDict):
    no: int                                      # 1, 2, 3 ... in the order they were booked
    order_id: Optional[str]                      # None only for the end valuation
    date: Day
    symbol: str
    side: Literal["buy", "sell"]
    phase: Literal["open", "inside", "end"]
    quantity: int
    basis: float                                 # before slippage: the open, the level or the last mark
    price: float                                 # paid or received; slippage in money = |price - basis| * quantity
    fees: Dict[str, float]                       # by name, each in cents; their sum is what the fill cost
    dividend_tax: float                          # taken with a sale; not a fee
    reason: FillReason
    ambiguous: bool                              # a purchase inside the bar whose target only the high reached: the bar does not
    #                                              tell whether that was after the purchase


class FillRow(_Fill, total=False):
    """A fill. The end valuation is one too: phase "end", reason "end_mark", no order, at the last mark, with the fees and the
    dividend tax of a sale, without slippage and without the two costs.

    The last two fields are there in runs with the cost model ``size`` only, on every fill, 0 where the order pays none: half the spread
    and the push of the order's own size (broker/trade_costs.py), in cents, beside the fees and not among them; price = basis then."""
    spread_cost: float
    impact_cost: float


class EventRow(TypedDict):
    """A corporate action as the account booked it, also when nothing was held (then 0 shares and 0 money). Mode real only."""
    date: Day                                    # the session it was booked in: the first one on or after the ex-date
    ex_date: Day
    symbol: str
    price_factor: float
    shares_before: int
    shares_after: int                            # with bonus shares, splits and the rights taken
    dividend: float                              # cash for shares_before, before tax
    fraction_cash: float                         # paid for the fraction of a share
    due: Day                                     # the day both become usable cash
    rights_offered: int
    rights_taken: int
    rights_paid: float
    value_lost: float                            # of the rights not taken
    kinds: List[str]                             # of ACTION_KINDS
    cash_per_share: float
    share_ratio: float
    note: str


class EquityRow(TypedDict):
    """The account after the close of a session: total = cash + receivable + sum of shares * mark. The last row too: the end
    valuation comes after it (``final_value``)."""
    date: Day
    shares: Dict[str, int]                       # held symbols only
    mark: Dict[str, float]                       # what a share is valued at: the last close, lowered by later events; not rounded
    cash: float
    receivable: float                            # dividends and fractions not paid yet
    total: float


class IndicatorRow(TypedDict):
    key: str
    label: str
    pane: Literal["price", "own"]
    group: str                                   # lines of one pane that belong together
    scale: Literal["price", "none"]              # price: in that day's traded prices
    values: List[Optional[float]]                # one per day of bar_dates


class PlotRow(TypedDict):
    name: str
    values: List[DatedNumber]                    # what self.plot(name, value) was given


class ConditionRow(TypedDict):
    label: str
    true_days: int
    days: int


class LogRow(TypedDict):
    date: Optional[Day]
    level: Literal["info", "warn"]
    text: str
    line: Optional[int]                          # of the user's file


class UnfilledRow(TypedDict):
    """A signal that did not fill in full, as the broker logs it (SimulatedBroker.log_unfilled); it may have more fields."""
    symbol: str
    direction: Literal["buy", "sell"]
    order_type: str
    order_id: Optional[str]                      # None: it never became an order
    signal_date: Optional[Day]
    date: Optional[Day]
    quantity: float
    reason: str
    outcome: str


class EndMarkRow(TypedDict):
    symbol: str
    date: Day
    quantity: float
    price: float
    pnl: float
    blocked: Optional[str]                       # why it could not really be sold: suspended, limit_down, t_plus_one
    blocked_quantity: float


class StaleRow(TypedDict):
    """Days on which a held symbol had no bar and was valued at an older price."""
    symbol: str
    days: int
    first: Optional[Day]
    last: Optional[Day]


StrategyRow = TypedDict("StrategyRow", {"name": str, "class": str})


class RunRecord(TypedDict):
    """What a run gives back: plain JSON, days as YYYY-MM-DD, money and prices not rounded. A run in this process and one in a
    child process return exactly this, and the referee, the trust checks, the statistics and the service read nothing else.
    Field names and meanings change only here, with ``version``.

    With a base day the run begins at its close: equity[0] is (base_date, capital) and orders decided there fill on dates[0]. It
    is no session of the run: not in ``dates``. Identity: capital + profit of all trades + interest = final_value."""
    version: Literal[1]
    engine_version: str
    price_mode: Literal["real", "qfq", "hfq", ""]
    symbol: str                                  # label of the primary symbol, as in the rows
    ticker: str                                  # its canonical ticker
    capital: float
    warmup_rows: int                             # leading days of bar_dates before the first of ``dates``
    base_date: Optional[Day]                     # T0; None: first_decision="first_bar"
    config: Dict[str, Any]                       # BrokerConfig.settings()
    facts: Dict[str, Any]                        # InstrumentFacts.to_dict()
    parameters: Dict[str, Any]
    strategy: StrategyRow
    seed: Optional[int]                          # of random and numpy.random in a child process
    dates: List[Day]                             # every session of the run after the base day, halts included
    bar_dates: List[Day]                         # every loaded bar of the primary symbol, warm-up included
    orders: List[OrderRow]                       # in the order they were sent
    fills: List[FillRow]
    events: List[EventRow]
    equity: List[EquityRow]                      # one per day of dates, after the base row when there is a base day
    final_value: float                           # the last total less fees and dividend tax of the end valuation
    interest: List[DatedNumber]                  # credited on idle cash, per session
    unfilled: List[UnfilledRow]
    end_marks: List[EndMarkRow]
    stale: List[StaleRow]
    first_value: Dict[str, Optional[Day]]        # indicator: the first day it had a value; None: never
    indicators: List[IndicatorRow]
    plots: List[PlotRow]
    conditions: List[ConditionRow]               # rules: on how many days each condition was true
    logs: List[LogRow]                           # what the strategy wrote, oldest first
    logs_dropped: int                            # lines left out because there were too many


#: Rows that may have more fields than named above; every other unknown field is an error.
_OPEN_ROWS = (UnfilledRow,)

_EMPTY_RECORD: Dict[str, Callable[[], Any]] = {
    "version": lambda: RECORD_VERSION, "warmup_rows": int, "base_date": lambda: None, "seed": lambda: None, "logs_dropped": int,
    **{name: dict for name in ("config", "facts", "parameters", "first_value")},
    **{name: list for name in ("orders", "fills", "events", "interest", "unfilled", "end_marks", "stale", "indicators", "plots",
                               "conditions", "logs")}}


def new_record(**values: Any) -> RunRecord:
    """A record with every key: ``values``, and nothing (an empty list, 0, None) for what a run may do without.

    engine_version, price_mode, symbol, ticker, capital, strategy, dates, bar_dates, equity and final_value must be given;
    TypeError names what is missing or unknown. It is not validated: call ``validate_record`` when it is finished."""
    names = list(RunRecord.__annotations__)
    unknown = [name for name in values if name not in names]
    lacking = [name for name in names if name not in values and name not in _EMPTY_RECORD]
    if unknown or lacking:
        raise TypeError("a run record " + "; ".join(
            part for part in (f"has no {', '.join(unknown)}" if unknown else "",
                              f"needs {', '.join(lacking)}" if lacking else "") if part))
    record: Any = {name: values[name] if name in values else _EMPTY_RECORD[name]() for name in names}
    return record


class RecordError(ValueError):
    """A record that is not what RunRecord documents. ``path`` names the first wrong field: ``fills[3].price``."""

    def __init__(self, path: str, reason: str):
        super().__init__(f"{path}: {reason}")
        self.path, self.reason = path, reason


def validate_record(record: Any) -> None:
    """RecordError naming the first field that is missing, unknown, of a wrong type or out of place; None when all is well.

    Checked: every field and type of RunRecord (whole numbers are int, no NaN, no numpy or pandas values), the order of days,
    that equity has one row per session, that fills name an order and a session. Not checked: the arithmetic (the referee does)."""
    _require(record, RunRecord, "")
    wrong = next(_out_of_place(record), None)
    if wrong:
        raise RecordError(*wrong)


def _out_of_place(record: Mapping[str, Any]):
    """(path, reason) of what the types cannot say."""
    for name in ("dates", "bar_dates"):
        yield from _not_ascending(record[name], name, strictly=True)
    dates, base = set(record["dates"]), record["base_date"]
    if base is not None and record["dates"] and base >= record["dates"][0]:
        yield "base_date", f"{base} is not before the first of dates, {record['dates'][0]}"
    before = sum(day < record["dates"][0] for day in record["bar_dates"]) if record["dates"] else record["warmup_rows"]
    if record["warmup_rows"] != before:
        yield "warmup_rows", f"expected {before}, the days of bar_dates before the first of dates, got {record['warmup_rows']}"
    known = set()
    for number, order in enumerate(record["orders"]):
        if order["id"] in known:
            yield f"orders[{number}].id", f"{order['id']!r} is used twice"
        if order["attached_to"] is not None and order["attached_to"] not in known:
            yield f"orders[{number}].attached_to", f"{order['attached_to']!r} is no order before this one"
        if (order["pct"] is None) != (order["attached_to"] is None and order["type"] != "hold"):
            yield f"orders[{number}].pct", "an attached exit and a hold have a pct and no other order has one"
        if order["type"] == "hold" and (order["side"], order["quantity"]) != ("buy", None):
            yield f"orders[{number}].type", "a hold is a purchase without a number of shares"
        if order["type"] == "hold" and order["not_before"] is None:
            yield f"orders[{number}].not_before", "a hold has a day from which on it buys"
        known.add(order["id"])
        if order["quantity"] is not None and order["quantity"] <= 0:
            yield f"orders[{number}].quantity", "must be above 0"
        if (order["level"] is None) != (order["type"] in ("market", "hold", "reinvest")):
            yield f"orders[{number}].level", f"a {order['type']} order has {'no' if order['level'] is not None else 'a'} level"
    for number, fill in enumerate(record["fills"]):
        at = f"fills[{number}]"
        if fill["no"] != number + 1:
            yield f"{at}.no", f"expected {number + 1}, got {fill['no']}"
        if fill["order_id"] not in known and not (fill["order_id"] is None and fill["phase"] == "end"):
            yield f"{at}.order_id", f"{fill['order_id']!r} is no order of this run"
        if (fill["phase"] == "end") != (fill["reason"] == "end_mark"):
            yield f"{at}.reason", f"phase {fill['phase']} with reason {fill['reason']}: the end valuation has end and end_mark"
        if fill["date"] not in dates:
            yield f"{at}.date", f"{fill['date']} is not in dates"
        for name in ("quantity", "basis", "price"):
            if fill[name] <= 0:
                yield f"{at}.{name}", "must be above 0"
        for name, other in (("spread_cost", "impact_cost"), ("impact_cost", "spread_cost")):
            if name not in fill and other in fill:
                yield f"{at}.{name}", f"is missing beside {other}"
            if fill.get(name, 0) < 0:
                yield f"{at}.{name}", "is below 0"
    for name in ("fills", "events"):
        yield from _not_ascending([row["date"] for row in record[name]], name, field_name=".date")
    for number, event in enumerate(record["events"]):
        if event["date"] not in dates:
            yield f"events[{number}].date", f"{event['date']} is not in dates"
        if event["ex_date"] > event["date"]:
            yield f"events[{number}].ex_date", f"{event['ex_date']} is after {event['date']}, the day it was booked"
    expected = ([] if base is None else [base]) + record["dates"]
    for number, (row, day) in enumerate(zip(record["equity"], expected)):
        if row["date"] != day:
            yield f"equity[{number}].date", f"expected {day}, got {row['date']}"
    if len(record["equity"]) != len(expected):
        yield "equity", f"{len(record['equity'])} rows for {len(expected)} days (one per day of dates, and one for the base day)"
    for number, (day, _) in enumerate(record["interest"]):
        if day not in dates:
            yield f"interest[{number}][0]", f"{day} is not in dates"
    for number, line in enumerate(record["indicators"]):
        if len(line["values"]) != len(record["bar_dates"]):
            yield f"indicators[{number}].values", f"{len(line['values'])} values for {len(record['bar_dates'])} bars"


def _not_ascending(days: Sequence[str], name: str, strictly: bool = False, field_name: str = ""):
    for number, (before, day) in enumerate(zip(days, days[1:]), 1):
        if day < before or strictly and day == before:
            yield f"{name}[{number}]{field_name}", f"{day} after {before}"


def _require(value: Any, kind: Any, path: str) -> None:
    wrong = _wrong(value, kind, path)
    if wrong:
        raise RecordError(*wrong)


@lru_cache(maxsize=None)
def _fields_of(kind: Any) -> Dict[str, Any]:
    return get_type_hints(kind)


def _wrong(value: Any, kind: Any, path: str) -> Optional[Tuple[str, str]]:
    """(path, reason) of the first part of ``value`` that is not of the annotated ``kind``, in the order of the fields."""
    got = lambda expected: (path or "record", f"expected {expected}, got {_shown(value)}")            # noqa: E731
    if kind is Any:
        return _not_json(value, path)
    if kind is Day:
        return None if _is_day(value) else got("a day YYYY-MM-DD")
    if kind is float:
        fits = isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)
        return None if fits else got("a finite number")
    if kind in (int, str, bool):
        fits = isinstance(value, kind) and not (kind is int and isinstance(value, bool))
        return None if fits else got({int: "a whole number", str: "a text", bool: "true or false"}[kind])
    if is_typeddict(kind):
        if not isinstance(value, dict):
            return got("an object")
        parts, fields_ = _fields_of(kind), f"{path}." if path else ""
        for name, part in parts.items():
            if name not in value:
                if name in kind.__optional_keys__:
                    continue
                return fields_ + name, "is missing"
            wrong = _wrong(value[name], part, fields_ + name)
            if wrong:
                return wrong
        for name in value:
            if name not in parts:
                if kind not in _OPEN_ROWS:
                    return f"{fields_}{name}", "is not a field of the contract"
                wrong = _not_json(value[name], f"{fields_}{name}")
                if wrong:
                    return wrong
        return None
    origin, inner = get_origin(kind), get_args(kind)
    if origin is Literal:
        fits = isinstance(value, (str, int)) and not isinstance(value, bool) and value in inner
        return None if fits else got("one of " + ", ".join(repr(item) for item in inner))
    if origin is Union:                          # only Optional[...] is used
        return None if value is None else _wrong(value, inner[0], path)
    if origin is dict:
        if not isinstance(value, dict):
            return got("an object")
        for name, item in value.items():
            wrong = got("texts as names") if not isinstance(name, str) else _wrong(item, inner[1], f"{path}.{name}")
            if wrong:
                return wrong
        return None
    if origin in (list, tuple):
        if not isinstance(value, list) or origin is tuple and len(value) != len(inner):
            return got("a list" if origin is list else f"a list of {len(inner)}")
        kinds = inner if origin is tuple else inner * len(value)
        for number, (item, part) in enumerate(zip(value, kinds)):
            wrong = _wrong(item, part, f"{path}[{number}]")
            if wrong:
                return wrong
        return None
    raise TypeError(f"no rule for {kind!r}")     # a new annotation above needs one here


def _not_json(value: Any, path: str) -> Optional[Tuple[str, str]]:
    if value is None or isinstance(value, (str, bool, int)):
        return None
    if isinstance(value, float):
        return None if math.isfinite(value) else (path, f"expected a finite number, got {value!r}")
    if isinstance(value, dict):
        for name, item in value.items():
            if not isinstance(name, str):
                return path, f"expected texts as names, got {name!r}"
            wrong = _not_json(item, f"{path}.{name}")
            if wrong:
                return wrong
        return None
    if isinstance(value, list):
        return next(filter(None, (_not_json(item, f"{path}[{number}]") for number, item in enumerate(value))), None)
    return path, f"expected plain JSON, got {_shown(value)}"


@lru_cache(maxsize=65536)
def _calendar_day(text: str) -> bool:
    try:
        return bool(_DAY.fullmatch(text)) and bool(date.fromisoformat(text))
    except ValueError:
        return False


def _is_day(value: Any) -> bool:
    return isinstance(value, str) and _calendar_day(value)


def _shown(value: Any) -> str:
    text = repr(value)
    return f"{type(value).__name__} {text if len(text) <= 60 else text[:57] + '...'}"
