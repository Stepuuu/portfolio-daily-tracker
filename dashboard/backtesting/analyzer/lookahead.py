"""The look-ahead test: does a strategy decide the same when the days after a date are other ones, or missing?

Pure functions on data and records; whoever runs the strategy (sandbox_child.py for code) puts them together:

    if compare_orders(first, second, last_day):               # two runs on the same data: a random number without a seed
        ...                                                   # `repeat` is bad and nothing below is asked
    for day, how, change in cut_plan(choose_cuts(record, sessions, seed), start):
        found += compare_orders(record, rerun(other_future(market, day, seed, how, change)), day)
    every_day(formulas, table, first, seconds)                # columns worked out at once: every day of the run as the last one known
    level_changes(rerun, market, start, capital)              # prices adjusted to today: nobody knew their level at the time (level_unknown)

A strategy that uses only what it could know sends the same orders up to ``day`` in all of them. Cutting alone is not enough: a
comparison with a missing value is false, so a strategy that skips a purchase when tomorrow falls behaves honestly on the very day
that is tested. With another tomorrow in place it is found, and that tomorrow is an extreme one, up and down: a rule for big falls only
is not touched by an ordinary day. No difference is no proof: it was not found in what was tried.

The data is cut, never restated: F, S, the anchor of ``qfq`` and the calendar stay, so earlier prices are the same to the last bit. Only
``at_level`` changes them, all by one constant."""
from __future__ import annotations

import math
import random
import time
from typing import Any, Callable, Dict, Iterable, Iterator, List, Mapping, NamedTuple, Optional, Sequence, Tuple

import numpy as np
import pandas as pd

from backtesting.contracts import MarketData, RunRecord, as_day

CUTS = 12                                        # dates in all
WITH_ORDER = 8                                   # of them, days on which an order was sent
HOWS = ("up", "down", "removed")                 # what becomes of the days after a date
#: The first other day moves by one of these: a rule may ask for "more than 5 %" as well as for "between 5 and 15 %".
SIZES = (0.21, 0.11, 0.07)
#: Sessions after a date that a run still sees: a formula that looks further ahead is found where they are all removed.
AHEAD = 45
SAME_LEVEL = 1e-9                                # relative: what floats of a sum in another order may differ by

#: Order types that follow from fills and events. They repeat what the orders of the strategy already show.
_FOLLOWING = ("reinvest",)


def choose_cuts(record: RunRecord, sessions: Optional[Iterable[Any]] = None, seed: int = 0, count: int = CUTS) -> List[str]:
    """Up to ``count`` days on which the data is to end, in date order: two thirds days with an order, the rest days without. The
    base day counts: orders are sent at its close. The last session is left out, it has no future. ``sessions``: more days to choose
    from are not needed, those of the run are known; given ones must be among them."""
    if not record["dates"]:
        return []
    days = [day for day in (record["base_date"], *record["dates"][:-1]) if day is not None]
    if sessions is not None:
        given = set(_days(sessions))
        days = [day for day in days if day in given]
    if not days:
        return []
    known = set(days)
    sent = sorted({order["decided_on"] for order in _own(record["orders"]) if order["decided_on"] in known})
    quiet = [day for day in days if day not in set(sent)]
    chance = random.Random(f"cuts:{seed}")
    wanted = round(count * WITH_ORDER / CUTS)
    take = min(len(sent), max(wanted, count - len(quiet)))
    return sorted(_spread(sent, take, chance) + _spread(quiet, min(len(quiet), count - take), chance))


def _spread(days: Sequence[str], count: int, chance: random.Random) -> List[str]:
    """One day drawn from each of ``count`` equal parts of the time, so that no part of the run is left out."""
    if count <= 0:
        return []
    edges = [round(len(days) * at / count) for at in range(count + 1)]
    return [days[chance.randrange(low, high)] for low, high in zip(edges, edges[1:])]


def remove_future(market: MarketData, day: str) -> MarketData:
    """The data as it was at the close of ``day``; the calendar goes on, so the later sessions are halts."""
    return market.cut(day, keep_sessions=True)


def cut_plan(days: Sequence[str], start: str) -> List[Tuple[str, str, float]]:
    """(date, how, first move) of every run of the test, in date order: a process that makes them one after the other has never seen what
    really came after the date it is at. ``start``: the first day of the run; with everything after an earlier date removed there is none.

    When only the run with everything removed differs, the strategy may have asked no more than which day is the next session: the exchange's
    calendar, which everybody knew (DECISIONS 44). Or it looked further ahead than AHEAD. ``to_the_end`` tells the two apart."""
    return [(day, how, {"up": 1, "down": -1}.get(how, 0) * SIZES[number % len(SIZES)])
            for number, day in enumerate(days) for how in HOWS if how != "removed" or day >= start]


def to_the_end(day: str) -> List[Tuple[str, str, float]]:
    """Two more runs for such a date, each with other prices up to the last day of the period."""
    return [(day, how, sign * SIZES[0]) for how, sign in (("up", 1), ("down", -1))]


def other_future(market: MarketData, day: str, seed: int, how: str, change: float = 0.0) -> MarketData:
    """The data for one run of ``cut_plan``."""
    return remove_future(market, day) if how == "removed" else replace_future(market, day, seed, change)


def last_session(market: MarketData, day: str, end: str, how: str) -> str:
    """Where a run of the test may end: what is ordered after ``day`` is not looked at."""
    at = int(market.sessions.searchsorted(pd.Timestamp(day), side="right")) - 1 + (2 if how == "removed" else AHEAD)
    return min(end, as_day(market.sessions[at])) if at < len(market.sessions) else end


def replace_future(market: MarketData, day: str, seed: int, first: Optional[float] = None) -> MarketData:
    """The same up to ``day``; every later bar is the bar at the cut, moved by steps as large as the stock's own. No events there.

    The next day is an extreme one: ``first`` is its change (None: one of SIZES against the real move), its volume is many times the usual
    one or nearly nothing. The size of the later steps is random, their direction is not: it goes against the real move of that day. A
    strategy that looked at a later direction then decides otherwise every time, not every second time, also over several days."""
    raw = market.raw
    later = raw.index[raw.index > pd.Timestamp(as_day(day))]
    past = raw.loc[raw.index <= pd.Timestamp(as_day(day))]
    if not len(later) or past.empty:
        return remove_future(market, day)
    chance = random.Random(f"{market.ticker}:{as_day(day)}:{seed}")
    grown = np.log((raw["close"] * market.factors.reindex(raw.index)).to_numpy(dtype=float))
    moves, real = np.diff(grown[:len(past)])[-250:], np.diff(grown[len(past) - 1:]).tolist()
    size = float(np.std(moves)) if len(moves) > 1 else 0.0
    size = min(max(size, 0.005), 0.10) if math.isfinite(size) else 0.02       # a price that never moved must move now
    last = past.iloc[-1]
    rows, level = [], 0.0
    shape = [math.log(float(last[name]) / float(last["close"])) for name in ("open", "high", "low")]
    volumes = past["volume"].to_numpy(dtype=float)[-250:]
    for number, move in enumerate(real):
        # Clearly up or clearly down: with a step near nothing "tomorrow rises" would not change its answer.
        side = -1 if move > 1e-9 else 1 if move < -1e-9 else chance.choice((-1, 1))
        step = side * size * (0.5 + abs(chance.gauss(0, 1)))
        if not number:
            step = math.log1p(side * SIZES[seed % len(SIZES)] if first is None else first)
        step = step if abs(level + step) < 3 else -step
        level += step
        close = float(last["close"]) * math.exp(level)
        start = close * math.exp(shape[0] - step * chance.random())
        high = max(start, close) * math.exp(abs(shape[1]) * chance.random() + size * chance.random() / 4)
        low = min(start, close) * math.exp(-abs(shape[2]) * chance.random() - size * chance.random() / 4)
        volume = float(volumes[chance.randrange(len(volumes))]) if len(volumes) else 0.0
        if not number and len(volumes):
            volume = other_volume(volumes, step > 0)
        rows.append([*(max(round(price, 4), 0.0001) for price in (start, high, low, close)), volume or float(last["volume"]) or 1.0])
    other = pd.DataFrame(rows, columns=["open", "high", "low", "close", "volume"], index=later)
    return market.with_future(day, other)


def other_volume(volumes: Sequence[float], much: bool) -> float:
    """More shares than on any of these days, or hardly any."""
    return float(np.nanmax(volumes)) * 3 if much else max(round(float(np.nanmin(volumes)) / 10), 1.0)


# ------------------------------------------------------------------ #
#  Every day as the last one
# ------------------------------------------------------------------ #

#: From a table of bars to one value per bar: what a strategy worked out for all days at once.
Formula = Callable[[pd.DataFrame], np.ndarray]


class EveryDay(NamedTuple):
    """``tested``: how many days were the last one known; ``found``: (place of the day, change of the next one) where an earlier value was another."""
    tested: int
    found: List[Tuple[int, float]]


def every_day(formulas: Sequence[Formula], table: pd.DataFrame, first: int, seconds: float, enough: int = 40) -> EveryDay:
    """Works ``formulas`` out again with the bars up to a day and one extreme day after it, for every day from the bar ``first`` on, each in both
    directions, for as long as ``seconds`` lasts: then the days that were done lie evenly over the time. Ends early after ``enough`` finds."""
    last, end = len(table) - 1, time.monotonic() + seconds
    whole = [formula(table) for formula in formulas]
    columns = {name: table[name].to_numpy(dtype=float) for name in table.columns if table[name].dtype.kind in "fiu"}
    done: set = set()
    found: Dict[int, float] = {}
    for at, change in _turns(max(first, 0), last):
        if time.monotonic() > end or len(found) >= enough:
            break
        if at in found:
            continue
        other = _next_day(columns, table.index, at, change)
        for formula, values in zip(formulas, whole):
            if other_values(values[:at + 1], formula(other)[:at + 1]):
                found[at] = change
                break
        done.add(at)
    return EveryDay(len(done), sorted(found.items()))


def _turns(first: int, last: int) -> Iterator[Tuple[int, float]]:
    """(place, change of the next day) for every place in ``first`` .. ``last`` - 1, twice, once in each direction, in an order whose beginning is
    spread over all of them."""
    count = last - first
    if count <= 0:
        return
    stride = max(int(count * 0.618), 1)
    while math.gcd(stride, count) != 1:
        stride += 1
    for turn in (1, -1):
        for number in range(count):
            at = first + number * stride % count
            yield at, turn * (-1) ** at * SIZES[at % len(SIZES)]


def _next_day(columns: Mapping[str, np.ndarray], index: pd.Index, at: int, change: float) -> pd.DataFrame:
    """The bars up to ``at`` and one more: a move of ``change``, with a volume to match."""
    close, new = columns["close"][at], {name: values[at] for name, values in columns.items()}
    then = close * (1 + change)
    start = close * (1 + change / 2)
    new.update(open=start, close=then, high=max(start, then) * 1.001, low=min(start, then) * 0.999)
    if "traded_close" in columns:                        # the same day as traded: what the prices are adjusted by does not change overnight
        new.update({f"traded_{name}": new[name] * columns["traded_close"][at] / close for name in ("open", "high", "low", "close")})
    if "volume" in columns:
        new["volume"] = other_volume(columns["volume"][max(at - 250, 0):at + 1], change > 0)
        if "amount" in columns:
            new["amount"] = new["volume"] * then / new.get("factor", 1.0) * new.get("share_factor", 1.0)
    return pd.DataFrame({name: np.append(values[:at + 1], new[name]) for name, values in columns.items()}, index=index[:at + 2])


def other_values(before: np.ndarray, after: np.ndarray) -> bool:
    """Whether a column changed, by more than floats do that were added up in another order."""
    if len(after) < len(before):
        return True
    if np.array_equal(before, after, equal_nan=True):
        return False
    return not np.allclose(before, after, rtol=SAME_LEVEL, atol=SAME_LEVEL * max(float(np.nanmax(np.abs(before), initial=0.0)), 1e-12), equal_nan=True)


# ------------------------------------------------------------------ #
#  The level of adjusted prices
# ------------------------------------------------------------------ #

def level_unknown(market: MarketData, first_day: str) -> Optional[float]:
    """How many times as high as in prices adjusted to today (qfq) people traded on ``first_day``: the splits and dividends that made the
    difference came later, and nobody knew them. As few binary digits as will do. None when it is not worth speaking of."""
    at = int(market.factors.index.searchsorted(pd.Timestamp(first_day), side="right")) - 1
    times = float(market.qfq_anchor[0] / market.factors.iloc[max(at, 0)])
    if not math.isfinite(times) or times <= 0:
        return None
    unit = 2.0 ** (math.floor(math.log2(times)) - 6)
    times = round(times / unit) * unit
    return None if abs(times - 1) < 0.01 else times


def at_level(market: MarketData, times: float) -> MarketData:
    """The same data whose qfq prices are all ``times`` as high; events, volumes and the calendar stay."""
    growth, shares = market.qfq_anchor
    return MarketData(ticker=market.ticker, raw=market.raw, actions=market.actions, reference=market.reference, sessions=market.sessions,
                      factors=market.factors, share_factors=market.share_factors, facts=market.facts, listed=market.listed,
                      qfq_anchor=(growth / times, shares))


def compare_sides(before: RunRecord, after: RunRecord) -> List[Dict[str, Any]]:
    """The orders that only one of two runs has, by day, side and type: with prices of another level the numbers of shares and the prices of the
    orders are others by themselves. Rows as in compare_orders."""
    sent = [[(order["decided_on"], order["symbol"], order["side"], order["type"]) for order in _own(run["orders"])] for run in (before, after)]
    out = []
    for only, mine, others, orders in (("before", sent[0], sent[1], before["orders"]), ("after", sent[1], sent[0], after["orders"])):
        rest = list(others)
        for key, order in zip(mine, _own(orders)):
            if key in rest:
                rest.remove(key)
            else:
                out.append({"date": key[0], "symbol": key[1], "side": key[2], "type": key[3], "quantity": order["quantity"], "level": order["level"], "only": only})
    return sorted(out, key=lambda row: (row["date"], row["side"], row["only"]))


def short_of_money(record: RunRecord) -> bool:
    """Whether something the strategy wanted came to nothing, not even to an order, because the money did not pay for one share."""
    return any(row["reason"] in ("lot_unaffordable", "below_min_lot", "insufficient_cash") and row["outcome"] not in ("partial", "filled_late")
               for row in record["unfilled"])


#: The account of the runs at other levels: whole shares, no fees and no limit by the volume, all of which know a level of their own.
PLAIN = {"min_commission": 0.0, "commission_buy": 0.0, "commission_sell": 0.0, "slippage_pct": 0.0, "cost_model": "none", "lot_size": 1, "volume_cap": 1e6,
         "round_sales": True}


#: So many times as high a cent hardly counts any more.
FAR = 1024.0
#: How far a method may be from itself there, when all it does with the level is to round: orders more or less, and days on which it is in or out.
#: With ten orders or fewer that can be chance.
SAME_ORDERS, SAME_DAYS, FEW_ORDERS = 0.10, 0.15, 10


def only_rounding(base: RunRecord, far: RunRecord, further: RunRecord) -> bool:
    """Whether a cent is all that a method knows of the level of the prices (DECISIONS 62). ``far``, ``further``: the runs where the prices and the
    capital are FAR and twice FAR times as high, so that a rounded price is as good as an exact one.

    Their orders must be equal, but that alone says little: a method that buys below 100 sends equal orders there too, none at all. So it must also
    trade there as it did in ``base``: about as many orders, and holding on about the same days. Of 9 methods that round and 56 with a fixed price
    or a fixed amount of money per share (real prices of eight stocks, five years) this lets all of the first through and none of the others; of 51
    and 158 on invented stocks, 47 and none."""
    many, there = len(_own(base["orders"])), len(_own(far["orders"]))
    if not there or many <= FEW_ORDERS or abs(there - many) > max(SAME_ORDERS * many, 2) or compare_sides(far, further):
        return False
    holding = [{row["date"]: any(row["shares"].values()) for row in record["equity"]} for record in (base, far)]
    return sum(holding[0][day] != holding[1].get(day) for day in holding[0]) <= SAME_DAYS * len(holding[0])


def level_changes(run: Callable[..., RunRecord], market: MarketData, start: str, capital: float) -> Dict[str, Any]:
    """Whether a strategy decides by the level of prices adjusted to today, which later splits and dividends made: {times, differences, changed,
    orders, rounding}; ``times`` None when their level was no other on the first day; ``rounding``: that is all the level does (only_rounding).
    ``run(market, capital, **config)`` makes one run, with these fields of BrokerConfig.

    First the same capital at another level (DECISIONS 42). Whoever looks at changes in per cent, buys for a share of the account or for an amount
    of money, or stops at a loss in money, sends the same orders at every level. The one thing in the way is that a dear share cannot be cut: so at
    the lower level as many shares make a lot as make one at the higher, and every purchase is the same money in both runs. Only when the orders
    change there the method can have a fixed price in it, and even then not when a harmless reason is left:
    - it buys a number of shares: that costs more at a higher level, and with a capital that grows with the prices the orders are the same
    - an amount of money pays for no share at a higher level, but for some at a lower one

    A power of two changes no digit of a price: prices that are equal stay equal."""
    times = level_unknown(market, start)
    if times is None:
        return {"times": None, "differences": [], "changed": 0, "orders": 0, "rounding": False}
    made: Dict[Tuple[float, float, int], RunRecord] = {}

    def at(by: float, money: float = 1.0, lot: int = 1) -> RunRecord:
        if (by, money, lot) not in made:
            made[by, money, lot] = run(at_level(market, by) if by != 1 else market, capital * money, **{**PLAIN, "lot_size": lot})
        return made[by, money, lot]

    exact = 2.0 ** max(math.ceil(math.log2(times)), 1) if times > 1 else 0.5
    base = at(1.0, lot=max(int(exact), 1))
    if not compare_sides(base, at(exact, lot=max(int(1 / exact), 1))):
        return {"times": exact, "differences": [], "changed": 0, "orders": len(base["orders"]), "rounding": False}
    base = at(1.0)
    differences = compare_sides(base, at(times))
    if differences and any(not compare_sides(base, at(by, money)) for by, money in ((exact, 1.0), (times, times), (exact, exact))):
        differences = []
    if differences:
        rich, more = at(1.0, 20.0), max(exact, 2.0)
        if not compare_sides(rich, at(1 / more, 20.0)):
            higher = at(more, 20.0 * more)
            if short_of_money(higher) or not compare_sides(rich, higher):
                differences = []
    rounding = bool(differences) and only_rounding(base, at(FAR, FAR), at(2 * FAR, 2 * FAR))
    return {"times": times, "differences": differences[:20], "changed": len(differences), "orders": len(base["orders"]), "rounding": rounding}


# ------------------------------------------------------------------ #
#  Comparing
# ------------------------------------------------------------------ #

def compare_orders(before: RunRecord, after: RunRecord, day: str) -> List[Dict[str, Any]]:
    """The orders sent up to the close of ``day`` that only one of the runs has; [] when they are the same.

    Compared by day, symbol, side, type, quantity and level, not by id, status or fill: what became of an order after ``day`` may
    differ. What the strategy did to an order up to ``day`` counts too. Each entry: {date, symbol, side, type, quantity, level, only}
    with only = "before" (the run on the whole data) or "after"."""
    left, right = ([row for order in _own(run["orders"]) for row in _sent(order, day)] for run in (before, after))
    out = []
    for only, mine, others in (("before", left, right), ("after", right, left)):
        rest = list(others)
        for row in mine:
            match = next((other for other in rest if _same(row, other)), None)
            if match is None:
                out.append({**row, "only": only})
            else:
                rest.remove(match)
    return sorted(out, key=lambda row: (row["date"], row["side"], row["only"]))


def _own(orders: Iterable[Mapping[str, Any]]) -> List[Mapping[str, Any]]:
    return [order for order in orders if order["type"] not in _FOLLOWING]


def _sent(order: Mapping[str, Any], day: str) -> List[Dict[str, Any]]:
    """The order as it was sent, and as the strategy or the engine changed it, up to the close of ``day``."""
    base = {name: order[name] for name in ("symbol", "side", "type")}
    steps = [(order["decided_on"], order["quantity"], order["level"])]
    steps += [(change["date"], change["quantity"], change["level"]) for change in order["changes"] if change["cause"] == "strategy"]
    return [{"date": when, **base, "quantity": quantity, "level": level} for when, quantity, level in steps if when <= day]


def _same(one: Mapping[str, Any], other: Mapping[str, Any]) -> bool:
    if any(one[name] != other[name] for name in ("date", "symbol", "side", "type", "quantity")):
        return False
    left, right = one["level"], other["level"]
    if left is None or right is None:
        return left is right
    return abs(left - right) <= SAME_LEVEL * max(abs(left), abs(right))


def compare_positions(before: Sequence[float], after: Sequence[float], days: Sequence[str], day: str) -> List[Dict[str, Any]]:
    """For strategies that give one wanted position per bar (``position(bars)``): the days up to ``day`` with another position. ``days``
    are the bars of the longer vector; the shorter one belongs to the first of them."""
    out = []
    for at, when in enumerate(days):
        if when > day:
            break
        left, right = (_wanted(values, at) for values in (before, after))
        if left is None or right is None or abs(left - right) > SAME_LEVEL * max(1.0, abs(left)):
            out.append({"date": when, "before": left, "after": right})
    return out


def _wanted(values: Sequence[float], at: int) -> Optional[float]:
    if at >= len(values):
        return None
    value = float(values[at])
    return 0.0 if math.isnan(value) else value                 # no value is no position


def _days(sessions: Iterable[Any]) -> List[str]:
    if isinstance(sessions, pd.DatetimeIndex):
        return sessions.strftime("%Y-%m-%d").tolist()
    return [as_day(day) for day in sessions]
