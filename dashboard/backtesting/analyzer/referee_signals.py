"""The second derivation of the orders of written rules: which purchases and sales do the rules ask for at every close?

For the referee (referee.py). The indicators are worked out here once more, from the definitions in AMENDMENTS.md (accounting 4.3)
and with other formulas than the application's where there is a choice, on traded prices times the referee's own growth factor. A
price-like value of an earlier day is read as it is seen on the day of the decision: divided by that day's factor, also for
``offset`` and for yesterday's side of a cross.

Uses the standard library and numpy only."""
from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal
from typing import Any, Callable, Dict, List, Mapping, NamedTuple, Optional, Tuple

import numpy as np

CODES = ("signal_missing", "signal_extra", "signal_size", "exit_missing")
EQUAL = 1e-9
NOISE = Decimal("1e-9")


class Close(NamedTuple):
    """The account at one close, before anything is decided on it."""
    day: str
    held: int
    cash: Decimal
    total: Decimal
    entry: Optional[str]                         # day of the first purchase of what is held
    buying: bool                                 # a purchase sent earlier still works
    selling: bool
    gave_up: bool                                # what a triggered stop could not sell waited in vain today: the position has no exit left


class Derived(NamedTuple):
    days: Optional[int]                          # closes at which the rules were read again; None: these rules cannot be read here
    problems: List[Dict[str, Any]]
    unchecked: List[Tuple[str, Optional[str]]]


class Unknown(Exception):
    """An indicator or a rule this file has no definition of."""


# ------------------------------------------------------------------ #
#  Indicators
# ------------------------------------------------------------------ #

class Series(NamedTuple):
    """One value per bar. kind: price (raw x F), volume (raw / S) or none; unit: the smallest size a difference is measured by."""
    values: np.ndarray
    kind: str
    unit: Any = 1.0


def _windows(values: np.ndarray, n: int) -> np.ndarray:
    return np.lib.stride_tricks.sliding_window_view(values, n)


def _over(values: np.ndarray, n: int, what: Callable[..., np.ndarray]) -> np.ndarray:
    out = np.full(len(values), np.nan)
    if len(values) >= n:
        out[n - 1:] = what(_windows(values, n), axis=1)
    return out


def _mean(windows: np.ndarray, axis: int) -> np.ndarray:
    """Around the first value of each window, so that a mean of equal prices is that price."""
    first = windows[:, :1]
    return first[:, 0] + (windows - first).sum(axis=axis) / windows.shape[1]


def _before(values: np.ndarray, n: int = 1) -> np.ndarray:
    out = np.full(len(values), np.nan)
    if n < len(values):
        out[n:] = values[:len(values) - n]
    return out


def _smooth(values: np.ndarray, share: float) -> np.ndarray:
    """out = share x value + (1 - share) x out of the bar before, from the first known value on."""
    out, last = np.full(len(values), np.nan), None
    for at, value in enumerate(values.tolist()):
        if value == value:
            last = value if last is None else last + share * (value - last)
            out[at] = last
    return out


def _wilder(values: np.ndarray, n: int) -> np.ndarray:
    """The mean of the first ``n`` values, then a smoothing with 1 / n."""
    out, seen = np.full(len(values), np.nan), []
    last = None
    for at, value in enumerate(values.tolist()):
        if value != value:
            continue
        if last is None:
            seen.append(value)
            if len(seen) == n:
                last = out[at] = sum(seen) / n
        else:
            last = out[at] = last + (value - last) / n
    return out


class Table:
    """The bars of one stock for the rules: prices x F, volume / S."""

    def __init__(self, stock: Any):
        real = stock.mode == "real"
        bars = [stock.raw[day] for day in stock.days]
        self.days = stock.days
        growth = np.array([float(stock.growth[day] if real else stock.scale[day]) for day in stock.days])
        shares = np.array([float(stock.shares[day] if real else stock.spread[day]) for day in stock.days])
        self.open, self.high, self.low, self.close = (np.array([float(getattr(bar, name)) for bar in bars]) * growth
                                                      for name in ("open", "high", "low", "close"))
        self.volume = np.array([float(bar.volume) for bar in bars]) / shares
        self.amount = stock.market.raw["amount"].to_numpy(dtype=float)
        one = np.ones(len(bars))
        self.factor, self.share_factor = (growth, shares) if real else (one, one)

    # Each returns a Series; the arguments have the names of the operand's fields.
    def sma(self, period):
        return Series(_over(self.close, period, _mean), "price")

    def ema(self, period):
        return Series(_smooth(self.close, 2 / (period + 1)), "price")

    def rsi(self, period):
        last = _before(self.close)
        move = self.close - last
        with np.errstate(invalid="ignore"):                # a price that stood still over an ex-date moves by 1e-16 here
            move = np.where(np.abs(move) <= EQUAL * np.maximum(self.close, last), 0.0, move)
        gain, loss = _wilder(np.maximum(move, 0), period), _wilder(np.maximum(-move, 0), period)
        with np.errstate(invalid="ignore", divide="ignore"):
            return Series(np.where(gain + loss > 0, 100 * gain / (gain + loss), np.nan), "none")

    def _dif(self, fast, slow):
        return _smooth(self.close, 2 / (fast + 1)) - _smooth(self.close, 2 / (slow + 1))

    def macd_dif(self, fast=12, slow=26, signal=9):
        return Series(self._dif(fast, slow), "price", self.close)

    def macd_dea(self, fast=12, slow=26, signal=9):
        return Series(_smooth(self._dif(fast, slow), 2 / (signal + 1)), "price", self.close)

    def macd_hist(self, fast=12, slow=26, signal=9):
        dif = self._dif(fast, slow)
        return Series(dif - _smooth(dif, 2 / (signal + 1)), "price", self.close)

    def _band(self, period, width):
        middle = _over(self.close, period, _mean)
        spread = _over(self.close, period, lambda windows, axis: np.sqrt(
            ((windows - _mean(windows, axis)[:, None]) ** 2).sum(axis=axis) / period))         # all of them, not a sample: / n
        return Series(middle + width * spread, "price")

    def boll_upper(self, period=20, width=2.0):
        return self._band(period, width)

    def boll_mid(self, period=20, width=2.0):
        return self._band(period, 0.0)

    def boll_lower(self, period=20, width=2.0):
        return self._band(period, -width)

    def atr(self, period=14):
        last = _before(self.close)
        return Series(_wilder(np.maximum(self.high, last) - np.minimum(self.low, last), period), "price")

    def highest_close(self, period):
        return Series(_before(_over(self.close, period, np.max)), "price")

    def lowest_close(self, period):
        return Series(_before(_over(self.close, period, np.min)), "price")

    def highest(self, period):
        return Series(_before(_over(self.high, period, np.max)), "price")

    def lowest(self, period):
        return Series(_before(_over(self.low, period, np.min)), "price")

    def volume_sma(self, period):
        return Series(_over(self.volume, period, _mean), "volume")

    def change_pct(self, period=1):
        return Series((self.close / _before(self.close, period) - 1) * 100, "none")

    def volatility(self, period=20):
        with np.errstate(invalid="ignore"):
            steps = np.diff(np.log(self.close), prepend=np.nan)
        spread = _over(steps, period, lambda windows, axis: np.sqrt(((windows - _mean(windows, axis)[:, None]) ** 2).sum(axis=axis) / (period - 1)))
        return Series(spread * np.sqrt(252) * 100, "none")

    def _k(self, n, k):
        low, high = _over(self.low, n, np.min), _over(self.high, n, np.max)
        with np.errstate(invalid="ignore", divide="ignore"):
            place = np.where(high - low <= EQUAL * high, 50.0, 100 * (self.close - low) / (high - low))
        return _smooth(np.where(np.isnan(low), np.nan, place), 1 / k)

    def kdj_k(self, n=9, k=3, d=3):
        return Series(self._k(n, k), "none")

    def kdj_d(self, n=9, k=3, d=3):
        return Series(_smooth(self._k(n, k), 1 / d), "none")

    def of(self, operand: Mapping[str, Any]) -> Series:
        name = operand["indicator"]
        if name in ("open", "high", "low", "close"):
            return Series(getattr(self, name), "price")
        if name == "volume":
            return Series(self.volume, "volume")
        if name == "amount":
            return Series(self.amount, "none")
        make = getattr(self, name, None) if not name.startswith("_") and name not in ("of", "days", "factor") else None
        if not callable(make):
            raise Unknown(name)
        given = dict(operand.get("args") or {})
        if operand.get("period") is not None:
            given["period"] = int(operand["period"])
        try:
            return make(**{key: int(value) if key != "width" else float(value) for key, value in given.items()})
        except TypeError as wrong:
            raise Unknown(name) from wrong

    def seen(self, operand: Any, back: int = 0) -> Tuple[np.ndarray, Any]:
        """(the operand ``back`` bars ago as it is seen today, the unit of its differences)."""
        if not isinstance(operand, Mapping):
            return np.full(len(self.days), float(operand)), 1.0
        series = self.of(operand)
        values = _before(series.values, int(operand.get("offset") or 0) + back) if (operand.get("offset") or back) else series.values
        if series.kind == "price":
            values = values / self.factor
        elif series.kind == "volume":
            values = values * self.share_factor
        unit = series.unit if isinstance(series.unit, float) else series.unit / self.factor
        return values * float(operand.get("times") or 1.0), unit

    # -- rules -------------------------------------------------------------

    def true_on(self, rule: Mapping[str, Any]) -> np.ndarray:
        """On which bars the rule is true at the close. A value that is not known makes it false."""
        if "all" in rule:
            return np.logical_and.reduce([self.true_on(part) for part in rule["all"]])
        if "any" in rule:
            return np.logical_or.reduce([self.true_on(part) for part in rule["any"]])
        if rule.get("rule") == "always":
            return np.ones(len(self.days), dtype=bool)
        op, now = rule["op"], self._sign(rule, 0)
        if op in ("cross_above", "cross_below"):
            then = self._sign(rule, 1)
            return (now == 1) & (then <= 0) if op == "cross_above" else (now == -1) & (then >= 0)
        tests = {">": now == 1, "<": now == -1, ">=": now >= 0, "<=": now <= 0}
        if op not in tests:
            raise Unknown(op)
        return tests[op]

    def _sign(self, rule: Mapping[str, Any], back: int) -> np.ndarray:
        """1, 0, -1: left above, equal to, below right; NaN when one of them is not known."""
        (left, one), (right, other) = self.seen(rule["left"], back), self.seen(rule["right"], back)
        with np.errstate(invalid="ignore"):
            near = EQUAL * np.maximum(np.maximum(np.abs(left), np.abs(right)), np.maximum(one, other))
            return np.where(np.isnan(left) | np.isnan(right), np.nan, np.where(np.abs(left - right) <= near, 0.0, np.sign(left - right)))


# ------------------------------------------------------------------ #
#  The orders
# ------------------------------------------------------------------ #

def derive(spec: Mapping[str, Any], record: Mapping[str, Any], stock: Any, closes: List[Close], affordable: Callable) -> Derived:
    """Compares the orders of the record, close by close, with those the rules ask for. ``affordable(stock, price, money, day)``:
    the largest purchase that ``money`` can pay."""
    try:
        table = Table(stock)
        wants_in = table.true_on(spec["entry"])
        wants_out = np.zeros(len(table.days), dtype=bool)
        for rule in spec.get("exits") or []:
            wants_out = wants_out | table.true_on(rule)
    except (Unknown, KeyError, ValueError):
        return Derived(None, [], [("rules_not_read", None)])
    symbol, place = record["symbol"], {day: at for at, day in enumerate(table.days)}
    once = "rule" in spec["entry"] and spec["entry"]["rule"] == "always"
    # Bought once and without an exit of its own: an order that goes on until the money of the first day is in the stock.
    holds = once and not any(spec.get(f"{name}_pct") for name in ("stop", "target", "trailing"))
    sent: Dict[str, Dict[str, List[Mapping[str, Any]]]] = {}
    for order in record["orders"]:
        if order["symbol"] == symbol and order["attached_to"] is None and order["type"] != "reinvest" and not order["id"].endswith("-rest"):
            sent.setdefault(order["decided_on"], {"buy": [], "sell": []})[order["side"]].append(order)
    sales = [place[fill["date"]] for fill in record["fills"] if fill["side"] == "sell" and fill["symbol"] == symbol and fill["date"] in place]
    problems: List[Dict[str, Any]] = []

    def say(code, day, expected, got, order=None, field=None):
        problems.append({"code": code, "date": day, "expected": expected, "got": got, "symbol": symbol,
                         "order": None if order is None else order["id"], "field": field})

    entered, bare, read = False, False, 0
    for close in closes:
        at = place.get(close.day)
        if at is None and close.day == record["base_date"]:      # a halt at the start: decided on the last bar there is
            at = max((there for day, there in place.items() if day <= close.day), default=None)
        orders = sent.pop(close.day, {"buy": [], "sell": []})
        entered = entered or close.held > 0 or any(fill["date"] == close.day and fill["side"] == "buy" for fill in record["fills"])
        if at is None:
            for order in orders["buy"] + orders["sell"]:
                say("signal_extra", close.day, None, order["side"], order)
            continue
        read += 1
        waits = spec.get("cooldown_days") and any(at - sold < spec["cooldown_days"] for sold in sales if sold <= at) and not close.held
        buy = not close.held and not close.buying and bool(wants_in[at]) and not (once and entered) and not waits
        shares = 0 if not buy or holds else _size(spec, stock, close, affordable, orders["buy"][0]["quantity"] if orders["buy"] else None)
        if buy and once and orders["buy"]:                 # an order for a day is sent even when it is less than a lot tonight
            shares = shares or orders["buy"][0]["quantity"] or 0
        for order in orders["buy"]:
            if (order["type"] == "hold") != holds or holds and abs(order["pct"] - float(spec.get("position_pct", 100))) > EQUAL:
                say("signal_size", close.day, "hold" if holds else "market", order["type"], order, "type")
        if once and orders["buy"]:
            tomorrow = (date.fromisoformat(close.day) + timedelta(days=1)).isoformat()
            if orders["buy"][0]["not_before"] != max(spec.get("entry_date") or tomorrow, tomorrow):
                say("signal_size", close.day, spec.get("entry_date") or tomorrow, orders["buy"][0]["not_before"], orders["buy"][0], "not_before")
        why, bare = None, (bare or close.gave_up) and close.held > 0
        if close.held and not close.selling:
            held = at - place[close.entry] if close.entry in place else 0
            why = "signal" if wants_out[at] or bare else "max_hold" if spec.get("max_hold_days") and held >= spec["max_hold_days"] else None
        _compare(say, close, orders, shares, buy and (holds or shares > 0), why)
    for day, orders in sent.items():
        for order in orders["buy"] + orders["sell"]:
            say("signal_extra", day, None, order["side"], order)
    _exits(say, spec, record, symbol)
    return Derived(read, problems, [])


def _size(spec: Mapping[str, Any], stock: Any, close: Close, affordable: Callable, sent: Optional[int]) -> int:
    """position_pct of the account, never more than the cash, at the close of the decision. An adjusted price has sixteen digits: there
    the number of shares ``sent`` is right when the money reaches for it but for the last of them."""
    last = stock.bar(close.day) or stock.bar(max(day for day in stock.days if day <= close.day))              # the second: a halt at the start
    budget, price = min(close.cash, close.total * Decimal(repr(float(spec.get("position_pct", 100)))) / 100), last.close
    shares = affordable(stock, price, budget, close.day)
    if stock.mode != "real" and sent and sent != shares and sent in (
            affordable(stock, price, budget * (1 + step), close.day) for step in (NOISE, -NOISE)):
        return sent
    return shares


def _compare(say: Callable, close: Close, orders: Mapping[str, List[Mapping[str, Any]]], shares: int, buy: bool, why: Optional[str]) -> None:
    buys, sells = orders["buy"], orders["sell"]
    if buy and not buys:
        say("signal_missing", close.day, "buy", None)
    for order in buys[1 if buy else 0:]:
        say("signal_extra", close.day, None, "buy", order)
    if shares and buys and buys[0]["quantity"] is not None and buys[0]["quantity"] != shares:
        say("signal_size", close.day, shares, buys[0]["quantity"], buys[0])
    if why and not sells:
        say("signal_missing", close.day, "sell", None, field=why)
    for order in sells[1 if why else 0:]:
        say("signal_extra", close.day, None, "sell", order)
    if why and sells and sells[0]["quantity"] not in (None, close.held):
        say("signal_size", close.day, close.held, sells[0]["quantity"], sells[0])


def _exits(say: Callable, spec: Mapping[str, Any], record: Mapping[str, Any], symbol: str) -> None:
    """Every purchase has the stop, target and trailing line of the rules, and no other."""
    asked = {name: float(spec[f"{name}_pct"]) for name in ("stop", "target", "trailing") if spec.get(f"{name}_pct")}
    made: Dict[str, Dict[str, float]] = {}
    for order in record["orders"]:
        if order["attached_to"] is not None:
            made.setdefault(order["attached_to"], {})[order["type"]] = float(order["pct"])
    for fill in record["fills"]:
        if fill["side"] == "buy" and fill["symbol"] == symbol and fill["reason"] != "reinvest" and made.get(fill["order_id"], {}) != asked:
            say("exit_missing", fill["date"], asked, made.get(fill["order_id"], {}), {"id": fill["order_id"]})
