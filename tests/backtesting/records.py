"""Correct run records for tests, made without the application's engine.

    market = make_market("SHA:600000", {"2024-06-03": [10, 10.2, 9.9, 10.1, 1e6], ...}, [CorporateAction(...)])
    record = make_record(market, [buy("a", "2024-06-03", 1000, stop_pct=8)], capital=20000, rules=Rules(limit=0.10))
    record = golden_record(ledger("L4"))

``Desk`` is a small account and exchange of its own: exact fractions, one list of working orders, and the market's rules given by
the test (``Rules``) instead of being read from the ticker. It shares no code with the engine and none with the referee, so a
record on which the referee agrees was worked out twice. ``PROOF`` tests damage these records; ENGINE may compare its own."""
import calendar
import copy
import json
from dataclasses import dataclass, replace
from datetime import date
from fractions import Fraction
from math import ceil, floor
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple, Union

import pandas as pd

from backtesting.contracts import CorporateAction, InstrumentFacts, MarketData, new_record, validate_record
from tests.backtesting.golden import golden, market_data

#: Every field of BrokerConfig with the values these tests use when they do not say otherwise.
CONFIG = {
    "commission_buy": 0.0, "commission_sell": 0.0, "min_commission": 0.0, "slippage_pct": 0.0, "lot_size": None, "allow_short": False,
    "enforce_price_limits": True, "block_one_word_limit": True, "limit_queue_fill_ratio": 0.03, "market": "auto",
    "enforce_t_plus_one": True, "buy_expiry_bars": 1, "sell_retry_bars": 20, "cash_rate": 0.0, "dividend_tax": "none",
    "dividend_tax_rate": 0.0, "rights": "subscribe", "reinvest_dividends": False}


def exact(value) -> Fraction:
    return Fraction(repr(value) if isinstance(value, float) else str(value))


def cents(value: Fraction) -> Fraction:
    return Fraction(floor(value * 100 + Fraction(1, 2)), 100)


@dataclass(frozen=True)
class Rules:
    """What the exchange asks of this stock on every day of the test."""
    tick: Union[str, Callable[[str, Fraction], str]] = "0.01"
    least: int = 100                                       # smallest purchase, then steps of ``step``
    step: int = 100
    limit: Union[None, float, Callable[[str], Optional[float]]] = None          # 0.10; a function of the day
    same_day: bool = False                                 # shares bought today can be sold today
    fees: Tuple[Tuple[str, Tuple[str, ...], str], ...] = ()               # (name, sides, rate), each to the cent, half up
    tax: str = "age"                                       # age: by the time held (a tenth when booked if recorded before 2013); flat:
    #                                                        withheld when booked; none: a fund
    guess_st: bool = False                                 # one price all day, and that the limit of 5 %: an ST stock's limit

    def on(self, day: str, price: Fraction) -> Fraction:
        return Fraction(self.tick(day, price) if callable(self.tick) else self.tick)


CN2024 = (("transfer_fee", ("buy", "sell"), "0.00001"), ("stamp_duty", ("sell",), "0.0005"))


def schedule(rules: Rules) -> Dict[str, Any]:
    """The fee table that says the same as ``rules.fees``, for the referee."""
    parts = {name: {"sides": list(sides), "applies_to": ["stock", "fund", "index"], "rounding": "cent_half_up",
                    "rows": [{"from": "1990-01-01", "rate": rate}]} for name, sides, rate in rules.fees}
    return {"commission_defaults": {}, "markets": {name: {"components": parts} for name in ("a_share", "hk", "us")}}


# ------------------------------------------------------------------ #
#  Short names for tests
# ------------------------------------------------------------------ #

def make_market(ticker: str, bars: Dict[str, Sequence[float]], actions: Sequence[CorporateAction] = (), *, halts: Sequence[str] = (),
                facts: Optional[InstrumentFacts] = None, tick=None, listed=None) -> MarketData:
    frame = pd.DataFrame(list(bars.values()), columns=["open", "high", "low", "close", "volume"], index=pd.DatetimeIndex(list(bars)), dtype=float)
    return MarketData.build(ticker, frame, actions, sessions=sorted({*bars, *halts}), facts=facts, tick=tick, listed=listed)


def order(name: str, day: str, side: str, kind: str = "market", quantity: Optional[int] = None, level: Optional[float] = None, **more) -> Dict[str, Any]:
    """``more``: stop_pct, target_pct, trailing_pct, not_before; withdraw: a day at whose close the strategy takes it back; moves:
    {day: (quantity, level)}; reason of its fills."""
    return {"id": name, "decided_on": day, "side": side, "type": kind, "quantity": quantity, "level": level, **more}


def buy(name: str, day: str, quantity: int, kind: str = "market", level: Optional[float] = None, **more) -> Dict[str, Any]:
    return order(name, day, "buy", kind, quantity, level, **more)


def hold(name: str, day: str, percent: float, not_before: str, **more) -> Dict[str, Any]:
    """Own the stock from ``not_before`` on with ``percent`` of the account."""
    return order(name, day, "buy", "hold", None, not_before=not_before, percent=percent, **more)


def sell(name: str, day: str, quantity: Optional[int] = None, kind: str = "market", level: Optional[float] = None, **more) -> Dict[str, Any]:
    return order(name, day, "sell", kind, quantity, level, **more)


def make_record(market: MarketData, orders: Sequence[Dict[str, Any]] = (), *, capital: float = 100000, rules: Rules = Rules(),
                mode: str = "real", first: Optional[str] = None, base: bool = True, decide: Optional[Callable] = None,
                parameters: Optional[Dict[str, Any]] = None, **settings) -> Dict[str, Any]:
    """The record of a run of ``orders``. ``first``: the first session of the window (then the bars before it are a warm-up);
    without it the first bar is the base day (``base``) or, with base=False, the first session. ``decide(desk, day)`` may send
    more orders at a close: ``desk.send(order)``. ``settings``: fields of the account's configuration."""
    unknown = set(settings) - set(CONFIG)
    assert not unknown, f"no such settings: {unknown}"
    desk = Desk(market, orders, capital, rules, mode, {**CONFIG, **settings}, first, base, decide)
    record = desk.run(parameters or {})
    validate_record(record)
    return record


def golden_rules(case: Dict[str, Any]) -> Rules:
    given = case["input"]
    rates = golden()["fees"][given["fees"]]
    fees = tuple((name, sides, repr(rates[name])) for name, sides in (("transfer_fee", ("buy", "sell")), ("stamp_duty", ("sell",))) if rates[name])
    mainland = given["symbol"].startswith("SH")
    return Rules(tick=str(given["tick"]), least=given["lot"], step=given["lot"], same_day=not mainland, fees=fees,
                 tax="age" if mainland else "flat")


def golden_record(case: Dict[str, Any]) -> Dict[str, Any]:
    """The record of a case of golden/ledger.json, with the base day None, as its ledgers begin with a session. Its daily limits are
    switched off: the cases have none, and one of them falls by a fifth."""
    given = case["input"]
    orders = [{key: value for key, value in item.items() if value is not None} | {"quantity": item["quantity"], "level": item["level"]}
              for item in given["orders"]]
    return make_record(market_data(case), orders, capital=given["capital"], rules=golden_rules(case), base=False,
                       **{name: given[name] for name in ("slippage_pct", "cash_rate", "dividend_tax", "rights", "reinvest_dividends")},
                       enforce_price_limits=False)


# ------------------------------------------------------------------ #
#  The account and the exchange
# ------------------------------------------------------------------ #

def _later(day: str, months: int) -> str:
    start = date.fromisoformat(day)
    year, month = divmod(start.year * 12 + start.month - 1 + months, 12)
    return date(year, month + 1, min(start.day, calendar.monthrange(year, month + 1)[1])).isoformat()


def _days_between(one: str, other: str) -> int:
    return (date.fromisoformat(other) - date.fromisoformat(one)).days


class Desk:
    def __init__(self, market, orders, capital, rules, mode, config, first, base, decide):
        self.market, self.rules, self.mode, self.config, self.decide = market, rules, mode, config, decide
        self.symbol = market.ticker
        days = market.raw.index.strftime("%Y-%m-%d").tolist()
        self.raw = {day: [exact(value) for value in row] for day, row in zip(
            days, market.raw[["open", "high", "low", "close", "volume"]].to_numpy().tolist())}
        self.scale = dict.fromkeys(days, (Fraction(1), Fraction(1)))
        if mode in ("qfq", "hfq"):
            anchor = market.qfq_anchor if mode == "qfq" else (1.0, 1.0)
            self.scale = {day: (exact(f) / exact(anchor[0]), exact(s) / exact(anchor[1]))
                          for day, f, s in zip(days, market.factors.tolist(), market.share_factors.tolist())}
        self.reference = {day: None if value != value else exact(value) for day, value in zip(days, market.reference.tolist())}
        sessions = market.sessions.strftime("%Y-%m-%d").tolist()
        if first is not None:
            before = [day for day in days if day < first]
            self.base = before[-1] if before and base else None
            self.dates = [day for day in sessions if day >= first]
        else:
            self.base = sessions[0] if base else None
            self.dates = sessions[1:] if base else sessions
        self.bar_dates, self.actions = days, sorted(market.actions, key=lambda action: action.ex_date)
        self.planned = copy.deepcopy(list(orders))
        self.capital, self.cash = capital, exact(capital)
        self.held, self.mark, self.bought_today, self.used = 0, None, 0, Fraction(0)
        self.lots: List[List[Any]] = []                    # [bought, shares, [(per share, record day)]]
        self.owed: List[Tuple[str, Fraction]] = []
        self.carry, self.pay_day = Fraction(0), False
        self.working: List[Dict[str, Any]] = []
        self.rows: Dict[str, List[Any]] = {name: [] for name in ("orders", "fills", "events", "equity", "interest", "unfilled")}
        self.halts: List[str] = []

    # -- a day -----------------------------------------------------------------

    def bar(self, day: str) -> Optional[List[Fraction]]:
        if day not in self.raw:
            return None
        grow, shares = self.scale[day]
        row = self.raw[day]
        return [value * grow for value in row[:4]] + [row[4] / shares]

    def run(self, parameters: Dict[str, Any]) -> Dict[str, Any]:
        before = self.base
        if before is not None:
            self.mark = self.bar(before)[3]
            self.rows["equity"].append({"date": before, "shares": {}, "mark": {}, "cash": self.cash, "receivable": Fraction(0), "total": self.cash})
            self._closing(before)
        for day in self.dates:
            self.bought_today, self.used, self.emptied, self.flat = 0, Fraction(0), False, not self.held
            if before is not None:
                self._interest(before, day)
                self._events(before, day)
            bar = self.bar(day)
            if bar is None:
                self._halt(day)
            else:
                self._trade(day, bar)
                self.mark = bar[3]
            self._pay(day)
            owed = sum((amount for _, amount in self.owed), Fraction(0))
            self.total = self.cash + owed + self.held * self.mark
            self.rows["equity"].append({"date": day, "shares": {self.symbol: self.held} if self.held else {},
                                        "mark": {self.symbol: self.mark} if self.held else {}, "cash": self.cash, "receivable": owed, "total": self.total})
            self._closing(day)
            before = day
        return self._record(before, parameters)

    def _interest(self, before: str, day: str) -> None:
        rate = self.config["cash_rate"]
        amount = self.cash * exact(rate) * _days_between(before, day) / 365
        if amount:
            amount = Fraction(round(amount * 10 ** 14), 10 ** 14)          # or the fractions grow without end
            self.cash += amount
            self.rows["interest"].append([day, amount])

    def _events(self, before: str, day: str) -> None:
        for action in self.actions if self.mode == "real" else ():
            if not before < action.ex_date <= day:
                continue
            cash, ratio, offer, price = (exact(getattr(action, name)) for name in ("cash", "share_ratio", "rights_ratio", "rights_price"))
            left = self.mark - cash + offer * price                # the exchange's reference is for the limits
            if action.spun:
                left = left + exact(action.spun)
                left -= left * exact(action.spun_part)
            factor = left / (1 + ratio + offer) / self.mark
            held, after = self.held, self.mark * factor
            grown = self._grown(held, ratio)
            whole, dividend = floor(grown), cents(held * cash)
            fraction, due = cents((grown - whole) * after), max(action.pay_date or action.ex_date, action.ex_date)
            offered = floor(self._grown(held, offer - 1)) if offer else 0
            taken = min(offered, floor(self.cash / price)) if offered and self.config["rights"] == "subscribe" else 0
            self.cash -= taken * price
            flat = self.rules.tax == "flat" and self.config["dividend_tax"] == "rule"
            withheld = cents(dividend * exact(self.config["dividend_tax_rate"])) if flat else Fraction(0)
            recorded = action.record_date or max(day.strftime("%Y-%m-%d") for day in self.market.sessions if day.strftime("%Y-%m-%d") < action.ex_date)
            if self.rules.tax == "age" and self.config["dividend_tax"] == "rule" and recorded < "2013-01-01":
                withheld = cents(dividend / (10 if recorded >= "2005-06-13" else 5))
            self.owed += [(due, amount) for amount in (dividend - withheld, fraction) if amount]
            for lot in self.lots:
                lot[2].append((cash if not withheld else Fraction(0), recorded))
            if ratio < 0 and self.lots:
                assert len(self.lots) == 1 or self.rules.tax != "age", "which purchase gives the fraction of a merged share has no rule"
                left = whole
                for lot in self.lots:
                    lot[1], lot[2] = min(floor(self._grown(lot[1], ratio)), left), [(paid / (1 + ratio), recorded) for paid, recorded in lot[2]]
                    left -= lot[1]
                self.lots[-1][1] += left
                self.lots = [lot for lot in self.lots if lot[1]]
            self.lots += [[action.ex_date, shares, []] for shares in (whole - held, taken) if shares > 0]
            self.held, self.mark = whole + taken, after
            for work in list(self.working):
                self._rescale(work, day, factor, ratio, held)
                if held and not self.held and work in self.working and work["row"]["type"] in ("stop", "target", "trailing", "reinvest"):
                    self._end(work, "cancelled", "position_closed")                 # the last share became a fraction
            self.rows["events"].append({
                "date": day, "ex_date": action.ex_date, "symbol": self.symbol, "price_factor": factor, "shares_before": held,
                "shares_after": self.held, "dividend": dividend, "fraction_cash": fraction, "due": due, "rights_offered": offered,
                "rights_taken": taken, "rights_paid": taken * price, "value_lost": max(cents((offered - taken) * (after - price)), Fraction(0)),
                "kinds": list(action.kinds), "cash_per_share": cash, "share_ratio": ratio, "note": action.note})

    @staticmethod
    def _grown(shares: int, ratio: Fraction) -> Fraction:
        """1 / 3 is a float with sixteen digits: 300 shares become 400 and not 399.99."""
        exactly = shares * (1 + ratio)
        return Fraction(round(exactly)) if abs(exactly - round(exactly)) < Fraction(1, 10 ** 7) else exactly

    def _rescale(self, work, day: str, factor: Fraction, ratio: Fraction, held: int) -> None:
        before = work["left"], work["level"]
        if work["level"] is not None:
            work["level"] *= factor
        work["peak"] = None if work["peak"] is None else work["peak"] * factor
        if work["left"] is not None:
            grown = floor(self._grown(work["left"], ratio))
            if work["row"]["side"] == "buy":
                work["left"] = grown
            else:
                work["left"] = self.held if work["left"] >= held else next(
                    (part for part in range(grown, max(grown - 2 * self.rules.least, 0), -1) if self._sellable(part)), 0)
                if not work["left"]:
                    self._end(work, "cancelled", "below_min_lot" if self.held else "position_closed")
                    return
        if work["row"]["type"] != "hold" and (work["left"], work["level"]) != before:               # how many shares a hold wants is not written down
            self._note(work, day, "event")

    def _note(self, work, day: str, cause: str) -> None:
        left = None if work["row"]["type"] == "hold" else work["left"]
        changes, row = work["row"]["changes"], {"date": day, "quantity": left, "level": work["level"], "cause": cause}
        last = changes[-1] if changes else work["row"]
        if cause not in ("strategy", "event") and (last["quantity"], last["level"]) == (row["quantity"], row["level"]):
            return
        if cause == "event" and changes and changes[-1]["date"] == day and changes[-1]["cause"] == "event":
            changes.pop()                                  # two events booked in one session: one change
        changes.append(row)

    def _pay(self, day: str) -> None:
        paid = sum((amount for due, amount in self.owed if due <= day), Fraction(0))
        self.owed = [item for item in self.owed if item[0] > day]
        self.cash += paid
        if self.config["reinvest_dividends"]:
            self.carry += paid
            self.pay_day = paid > 0
        if not self.held:
            self.carry, self.pay_day = Fraction(0), False

    # -- matching ------------------------------------------------------------------

    def _halt(self, day: str) -> None:
        if self.held:
            self.halts.append(day)
        for work in list(self.working):
            if work["row"]["side"] == "buy" and work["row"]["not_before"] is None and work["row"]["type"] != "reinvest":
                self._end(work, "expired", "suspended")

    def _limits(self, day: str) -> Optional[Tuple[Fraction, Fraction]]:
        share = self.rules.limit(day) if callable(self.rules.limit) else self.rules.limit
        before = self.reference[day]
        if share is None or before is None or not self.config["enforce_price_limits"]:
            return None
        tick = self.rules.on(day, before)
        near = lambda value: floor(value / tick + Fraction(1, 2)) * tick                                             # noqa: E731
        # At least one tick away, never below one tick; a bar that traded beyond them had others, or none.
        up, down = max(near(before * (1 + exact(share))), before + tick), max(min(near(before * (1 - exact(share))), before - tick), tick)
        raw = self.raw[day]
        return None if raw[1] > up or raw[2] < down else (up, down)

    def _trade(self, day: str, bar: List[Fraction]) -> None:
        self.day, self.now, self.limits = day, bar, self._limits(day)
        for phase in ("open", "inside"):
            while True:                                    # one after the other: a purchase may add its exits to the same phase
                ready = [(self._rank(work, reached), work, reached) for work in self.working if not work["done_today"]
                         for reached in [self._reach(work)] if (reached or ("inside", None))[0] == phase]
                if not ready:
                    break
                _, work, reached = min(ready, key=lambda item: item[0])
                work["done_today"] = True
                if reached:
                    self._attempt(work, reached)
                elif work["row"]["type"] == "limit" and work["row"]["side"] == "sell" and not self.held:
                    self._gone(work)
                elif work["row"]["type"] == "limit":
                    self._wait(work, "price_not_reached")
        for work in list(self.working):
            if self.emptied and not self.held and work["row"]["type"] in ("stop", "target", "trailing"):
                self._end(work, "cancelled", "position_closed")
            work["done_today"] = False

    def _gone(self, work) -> None:
        """A sale whose turn came when nothing was held."""
        self._end(work, *(("cancelled", "position_closed") if self.emptied else ("rejected", "no_position")))

    def _level(self, work) -> Fraction:
        if self.mode != "real":
            return work["level"]
        tick = self.rules.on(self.day, work["level"])
        down = work["row"]["type"] in ("stop", "trailing") or work["row"]["side"] == "buy"
        return (floor if down else ceil)(work["level"] / tick) * tick

    def _reach(self, work) -> Optional[Tuple[str, Fraction]]:
        """(phase, basis) when the bar reaches the order."""
        open_, high, low, close, _ = self.now
        kind, side = work["row"]["type"], work["row"]["side"]
        if work["row"]["not_before"] is not None and self.day < work["row"]["not_before"]:
            return None
        if kind in ("market", "hold", "reinvest"):
            return "open", open_
        level = self._level(work)
        if work["born"] == self.day:                       # an exit on the day of its purchase
            seen = open_ if work["born_at"] == "open" else work.get("entry", open_)
            if kind != "target":
                return ("inside", min(seen, level)) if low <= level else None
            return ("inside", max(seen, level)) if (high if work["born_at"] == "open" else close) >= level else None
        if kind in ("stop", "trailing") or side == "buy":
            return ("open", open_) if open_ <= level else ("inside", level) if low <= level else None
        return ("open", open_) if open_ >= level else ("inside", level) if high >= level else None

    def _rank(self, work, reached) -> Tuple:
        """All sales before all purchases at the open; inside the bar the stops from above, then targets, then purchases, then what a
        purchase inside the bar brought with it."""
        kind, side, place = work["row"]["type"], work["row"]["side"], self.rows["orders"].index(work["row"])
        if reached and reached[0] == "open":
            waits = self.flat and kind in ("stop", "target", "trailing")               # for a purchase at this open
            return (1.5 if waits else 1 if side == "buy" else 0,
                    {"market": 0, "hold": 0, "stop": 1, "trailing": 1, "reinvest": 0}.get(kind, 2), -work["level"] if kind in ("stop", "trailing") else 0, place)
        if side == "buy":
            return (2, 0, -(work["level"] or 0), place)
        late = 3 if work["born"] == self.day and work["born_at"] == "inside" else 0
        return (late, 0, -work["level"]) if kind != "target" and kind != "limit" else (late + 1, 0, work["level"])

    def _price(self, kind: str, side: str, basis: Fraction) -> Fraction:
        _, high, low = self.now[:3]
        slip = exact(self.config["slippage_pct"]) if kind in ("market", "hold", "stop", "trailing", "reinvest") else Fraction(0)
        price = basis * (1 + slip if side == "buy" else 1 - slip)
        if self.mode == "real":
            tick = self.rules.on(self.day, price)
            price = (ceil if side == "buy" else floor)(price / tick) * tick
        price = min(max(price, low), high)
        if self.limits and self.mode == "real":
            price = min(price, self.limits[0]) if side == "buy" else max(price, self.limits[1])
        return price

    def fees(self, side: str, amount: Fraction) -> Dict[str, Fraction]:
        commission = max(cents(amount * exact(self.config[f"commission_{side}"])), cents(exact(self.config["min_commission"])))
        out = {"commission": commission, **{name: cents(amount * Fraction(rate)) for name, sides, rate in self.rules.fees if side in sides}}
        return {name: value for name, value in out.items() if value}

    def _sellable(self, shares: int, held: Optional[int] = None) -> bool:
        held = self.held if held is None else held
        if not 0 < shares <= held:
            return False
        if shares == held:
            return True
        if self.rules.step == self.rules.least:
            return shares % self.rules.step == 0 or shares % self.rules.step == held % self.rules.step
        return shares >= self.rules.least

    def _lots(self, shares) -> int:
        shares = floor(shares)
        return 0 if shares < self.rules.least else self.rules.least + (shares - self.rules.least) // self.rules.step * self.rules.step

    def _room(self, side: str, price: Fraction, phase: str) -> Tuple[Fraction, str]:
        _, high, low, _, volume = self.now
        room, name = volume / 10, "volume_cap"
        if self.limits:
            raw, grow = self.raw[self.day], self.scale[self.day][0]
            if side == "buy":
                touched = price / grow >= self.limits[0] or phase == "inside" and raw[1] >= self.limits[0]
            else:
                touched = price / grow <= self.limits[1] or phase == "inside" and raw[2] <= self.limits[1]
            queue = volume * exact(self.config["limit_queue_fill_ratio"])
            if touched and queue < room:
                room, name = queue, "limit_queue"
        return max(room - self.used, Fraction(0)), name

    def _shut(self, side: str) -> bool:
        """Whether the whole bar stood at the limit on the side that nobody would trade against."""
        if not self.limits:
            return False
        open_, high, low = self.raw[self.day][:3]
        if self.rules.guess_st and high == low:
            before = self.reference[self.day]
            narrow = cents(before * Fraction("1.05" if side == "buy" else "0.95"))
            if narrow == before:
                narrow += Fraction(1, 100) if side == "buy" else -Fraction(1, 100)
            if open_ == narrow:
                return True
        return min(open_, low) >= self.limits[0] if side == "buy" else max(open_, high) <= self.limits[1]

    def _attempt(self, work, reached) -> None:
        phase, basis = reached

        side, kind = work["row"]["side"], work["row"]["type"]
        price = self._price(kind if work["was"] is None else "market", side, basis)
        if side == "sell":
            self._sale(work, phase, basis, price)
            return
        if self._shut("buy"):
            self._missed_buy(work, "limit_up")
            self._enough(work, None, "limit_up")
            return
        room, name = self._room("buy", price, phase)
        budget = min(self.carry, self.cash) if kind == "reinvest" else self.cash
        if kind == "hold" and work["left"] is None:        # its first open: what does its part of the account pay?
            owed = sum((amount for _, amount in self.owed), Fraction(0))
            part = min(self.cash, (self.cash + owed + self.held * self.mark) * exact(work["row"]["pct"]) / 100)
            work["wanted"] = self._payable(price, part)
        wanted = self._lots(budget / price if kind == "reinvest" else work["wanted"] if kind == "hold" and work["left"] is None else work["left"])
        quantity, why = wanted, "lot_rounding"
        if room < quantity:
            quantity, why = self._lots(room), name
        if quantity > self._payable(price, budget):
            quantity, why = self._payable(price, budget), "insufficient_cash"
        if not quantity:
            self._missed_buy(work, why if why != "lot_rounding" else "below_min_lot")
            self._enough(work, price, why)
            return
        if kind == "hold" and work["left"] is None:
            work["left"] = work["wanted"]
        fees = self.fees("buy", quantity * price)
        paid = quantity * price + sum(fees.values())
        self.cash -= paid
        self.carry -= paid if kind == "reinvest" else 0
        if not self.held and phase == "inside" and self.rules.same_day:                 # what is left of the bar counts for waiting exits
            for other in self.working:
                if other["row"]["type"] in ("stop", "target", "trailing"):
                    other["born"], other["born_at"], other["done_today"], other["entry"] = self.day, "inside", False, price
        self.held += quantity
        self.bought_today += quantity
        self.used += quantity
        self.lots.append([self.day, quantity, []])
        fill = self._fill(work, phase, quantity, basis, price, fees, Fraction(0), "reinvest" if kind == "reinvest" else "signal")
        if kind == "hold":
            work["left"], work["filled"] = work["left"] - quantity, work["filled"] + quantity
            self._enough(work, price, why)
            return
        full = kind == "reinvest" or quantity == work["left"]
        self._end(work, "filled" if full else "partial", None if full else why)
        self._attach(work, fill, price, phase)

    def _payable(self, price: Fraction, money: Fraction) -> int:
        """The most shares that ``money`` pays with their fees."""
        shares = self._lots(money / price) if money > 0 else 0
        while shares and shares * price + sum(self.fees("buy", shares * price).values()) > money:
            shares = self._lots(shares - self.rules.step)
        return shares

    def _enough(self, work, price: Optional[Fraction], why: str) -> None:
        """A hold that owns some of it is over when it has all it wanted, or when the cash pays no further lot at this price."""
        if work["row"]["type"] != "hold" or not work["filled"]:
            return
        if not self._lots(work["left"]):
            self._end(work, "filled", None)
        elif price is not None and not self._payable(price, self.cash):
            self._end(work, "partial", "insufficient_cash")
        else:
            work["row"]["reason"] = why                    # it works on

    def _missed_buy(self, work, why: str) -> None:
        if work["row"]["not_before"] is not None:
            return                                         # a dated entry waits for a day on which it can be bought
        self._wait(work, why)

    def _attach(self, work, fill, price: Fraction, phase: str) -> None:
        exits = []
        for kind, sign in (("stop", -1), ("target", 1), ("trailing", -1)):
            pct = work["plan"].get(f"{kind}_pct")
            if pct is None:
                continue
            level = price * (1 + sign * exact(pct) / 100)
            exits.append(self._new({"id": f"{work['row']['id']}-{kind}", "decided_on": self.day, "side": "sell", "type": kind, "quantity": None,
                                    "level": level}, pct=pct, attached_to=work["row"]["id"], born=self.day, born_at=phase,
                                   peak=price if kind == "trailing" else None, entry=price))
        self.taking = getattr(self, "taking", []) + [exits]
        if self.rules.same_day:
            self._take()
            self.working += exits
            reached = [self._reach(exit_) for exit_ in exits]
            waiting = [other for other in self.working if other["born"] == self.day and other["born_at"] == "inside" and other not in exits]
            reached += [self._reach(other) for other in waiting]
            target = next((exit_ for exit_ in exits if exit_["row"]["type"] == "target"), None)
            fill["ambiguous"] = bool(phase == "inside" and target and not any(reached) and self.now[1] >= self._level(target))
        else:
            self.tomorrow = getattr(self, "tomorrow", []) + exits

    def _take(self) -> None:
        """The exits of a purchase take the place of older ones of the same kind."""
        for exits in filter(None, getattr(self, "taking", [])):
            kinds = {exit_["row"]["type"] for exit_ in exits}
            for other in list(self.working) + getattr(self, "tomorrow", []):
                if other["row"]["type"] in kinds and other["row"]["status"] == "open_at_end" and \
                        self.rows["orders"].index(other["row"]) < self.rows["orders"].index(exits[0]["row"]):
                    self._replaced(other)
        self.taking = []

    def _replaced(self, work) -> None:
        self._note(work, self.day, "strategy")
        self._end(work, "partial" if work["filled"] else "cancelled", "replaced")

    def _sale(self, work, phase: str, basis: Fraction, price: Fraction) -> None:
        kind = work["row"]["type"]
        if not self.held:
            if kind not in ("stop", "target", "trailing"):
                self._gone(work)
            elif phase == "open" and not self.flat:        # its turn comes again after the purchases of this open
                self.flat, work["done_today"] = True, False
            return
        wanted = self.held if work["left"] is None else min(work["left"], self.held)
        free = self.held if self.rules.same_day or not self.config["enforce_t_plus_one"] else self.held - self.bought_today
        room, name = self._room("sell", price, phase)
        if not self._sellable(wanted):
            self._end(work, "rejected", "odd_lot")
            return
        why = "limit_down" if self._shut("sell") else "t_plus_one" if free <= 0 else None
        quantity = 0
        if why is None:
            most = floor(min(room, free))
            why = name if room < free else "t_plus_one"
            quantity = wanted if most >= wanted else next(
                (part for part in range(most, max(most - 3 * max(self.rules.step, 2 * self.rules.least), 0), -1)
                 if self._sellable(part) and self._sellable(wanted - part, self.held - part)), 0)
        for other in list(self.working) if quantity or kind in ("stop", "trailing") else ():
            if other["row"]["type"] == "hold" and other["filled"]:
                self._end(other, "cancelled", "position_closed")                    # sold from: not bought further
        if quantity:
            fees, tax = self.fees("sell", quantity * price), self._tax(quantity)
            self.cash += quantity * price - sum(fees.values()) - tax
            self.held -= quantity
            self.used += quantity
            work["filled"] += quantity
            work["left"] = None if work["left"] is None else work["left"] - quantity
            self._fill(work, phase, quantity, basis, price, fees, tax, work["was"] or work["plan"].get("reason") or (
                kind if kind in ("stop", "target", "trailing") else "signal"))
        if quantity == wanted:
            self._end(work, "filled", None)
        elif kind in ("stop", "trailing"):                 # reached and not sold: a market sale from the next open on
            rest = self._new({"id": f"{work['row']['id']}-rest", "decided_on": self.day, "side": "sell", "type": "market",
                              "quantity": wanted - quantity, "level": None})
            rest["was"] = kind
            for other in list(self.working):
                if other is not work and work["row"]["attached_to"] == other["row"]["attached_to"] is not None and other["row"]["type"] in (
                        "stop", "trailing"):
                    self._replaced(other)                  # the other line of the same purchase has nothing left to protect
            self._end(work, "partial" if quantity else "cancelled", why)
            self.tomorrow = getattr(self, "tomorrow", []) + [rest]
        elif kind != "target":
            self._wait(work, why)
        if not self.held:
            self.emptied, self.carry = True, Fraction(0)
            for other in list(self.working):
                if other["row"]["attached_to"] or other["row"]["type"] == "reinvest":
                    self._end(other, "cancelled", "position_closed")

    def _tax(self, quantity: int) -> Fraction:
        tax = Fraction(0)
        while quantity:
            bought, shares, dividends = lot = self.lots[0]
            used = min(quantity, shares)
            for paid, recorded in dividends:
                rate = Fraction(1, 5) if self.day <= _later(bought, 1) else Fraction(1, 10) if self.day <= _later(bought, 12) else \
                    Fraction(1, 20) if "2013-01-01" <= recorded <= "2015-09-07" else Fraction(0)
                tax += used * paid * rate
            lot[1], quantity = shares - used, quantity - used
            if not lot[1]:
                self.lots.pop(0)
        return cents(tax) if self.config["dividend_tax"] == "rule" and self.rules.tax == "age" else Fraction(0)

    def _fill(self, work, phase, quantity, basis, price, fees, tax, reason):
        row = {"no": len(self.rows["fills"]) + 1, "order_id": work["row"]["id"], "date": self.day, "symbol": self.symbol, "side": work["row"]["side"],
               "phase": phase, "quantity": quantity, "basis": basis, "price": price, "fees": fees, "dividend_tax": tax, "reason": reason,
               "ambiguous": False}
        self.rows["fills"].append(row)
        return row

    # -- the life of an order --------------------------------------------------------

    def _new(self, plan: Dict[str, Any], **more) -> Dict[str, Any]:
        level = None if plan.get("level") is None else plan["level"] if isinstance(plan["level"], Fraction) else exact(plan["level"])
        row = {"id": plan["id"], "symbol": self.symbol, "side": plan["side"], "type": plan["type"], "quantity": plan.get("quantity"),
               "level": level, "pct": more.pop("pct", plan.get("percent")), "attached_to": more.pop("attached_to", None), "decided_on": plan["decided_on"],
               "not_before": plan.get("not_before"), "status": "open_at_end", "reason": None, "changes": []}
        self.rows["orders"].append(row)
        work = {"row": row, "plan": plan, "left": plan.get("quantity"), "level": level, "filled": 0, "waited": 0, "done_today": False,
                "born": None, "born_at": None, "peak": None, "was": None}
        work.update(more)
        return work

    def send(self, plan: Dict[str, Any]) -> None:
        for other in list(self.working) if plan["side"] == "sell" and plan["type"] in ("market", "limit") else ():
            if other["row"]["type"] == "hold" and other["filled"]:
                self.take_back(other, plan["decided_on"])
        self.working.append(self._new(plan))

    def take_back(self, work, day: str) -> None:
        """The strategy withdraws an order at the close of ``day``: its last change changes nothing."""
        self._note(work, day, "strategy")
        self._end(work, "partial" if work["filled"] else "cancelled", "cancelled")

    def move(self, work, day: str, level: float) -> None:
        """The strategy gives an order another level at the close of ``day``."""
        work["level"] = exact(level)
        self._note(work, day, "strategy")

    def _end(self, work, status: str, reason: Optional[str]) -> None:
        if work["filled"] and status in ("rejected", "cancelled"):
            status = "partial"
        work["row"].update(status=status, reason=reason)
        if work in self.working:
            self.working.remove(work)
        if status in ("expired", "partial", "rejected") and work["row"]["type"] != "reinvest":
            self.rows["unfilled"].append({
                "symbol": self.symbol, "direction": work["row"]["side"], "order_type": work["row"]["type"], "order_id": work["row"]["id"],
                "signal_date": work["row"]["decided_on"], "date": getattr(self, "day", None), "quantity": work["left"] or 0,
                "reason": reason, "outcome": status})

    def _wait(self, work, why: str) -> None:
        work["waited"] += 1
        if work["waited"] >= self.config["buy_expiry_bars" if work["row"]["side"] == "buy" else "sell_retry_bars"]:
            self._end(work, "partial" if work["filled"] else "expired", why)

    def _closing(self, day: str) -> None:
        """After the close: trailing lines move, the strategy changes and sends orders, a paid dividend is to be reinvested."""
        if self.rows["fills"]:
            self._take()
        for work in list(self.working) + getattr(self, "tomorrow", []):
            row, moved = work["row"], work["plan"].get("moves", {}).get(day)
            if row["status"] != "open_at_end":
                continue
            if row["type"] == "trailing" and self.bar(day):
                if not (work["born"] == day and work["born_at"] == "inside"):
                    work["peak"] = max(work["peak"], self.bar(day)[1])
                level = max(work["level"], work["peak"] * (1 - exact(row["pct"]) / 100))
                if level != work["level"]:
                    work["level"] = level
                    self._note(work, day, "trail")
            if moved:
                work["left"], work["level"] = moved[0], None if moved[1] is None else exact(moved[1])
                self._note(work, day, "strategy")
            if work["plan"].get("withdraw") == day:
                self.take_back(work, day)
        self.working += [work for work in getattr(self, "tomorrow", []) if work["row"]["status"] == "open_at_end"]
        self.tomorrow = []
        for plan in self.planned:
            if plan["decided_on"] == day:
                self.send(plan)
        if self.pay_day and self.held and self.carry > 0:
            self.send({"id": f"reinvest-{day}", "decided_on": day, "side": "buy", "type": "reinvest", "quantity": None})
        self.pay_day = False
        if self.decide:
            self.decide(self, day)

    # -- the record --------------------------------------------------------------------

    def _record(self, last: str, parameters: Dict[str, Any]) -> Dict[str, Any]:
        final, marks = self.total, []
        if self.held:
            shares, own = self.held, [day for day in self.bar_dates if day <= last][-1]
            self.day = own
            fees, tax = self.fees("sell", shares * self.mark), self._tax(shares)
            self.rows["fills"].append({
                "no": len(self.rows["fills"]) + 1, "order_id": None, "date": last, "symbol": self.symbol, "side": "sell", "phase": "end",
                "quantity": shares, "basis": self.mark, "price": self.mark, "fees": fees, "dividend_tax": tax, "reason": "end_mark", "ambiguous": False})
            final -= sum(fees.values()) + tax
            self.limits = self._limits(own)
            blocked = "suspended" if own < last else "limit_down" if self._shut("sell") else \
                "t_plus_one" if self.bought_today and not self.rules.same_day and self.config["enforce_t_plus_one"] else None
            marks = [{"symbol": self.symbol, "date": own, "quantity": shares, "price": self.mark, "pnl": 0.0, "blocked": blocked,
                      "blocked_quantity": self.bought_today if blocked == "t_plus_one" else shares if blocked else 0}]
        stale = [{"symbol": self.symbol, "days": len(self.halts), "first": self.halts[0], "last": self.halts[-1]}] if self.halts else []
        warmup = sum(day < self.dates[0] for day in self.bar_dates)
        return _plain(new_record(
            engine_version="test", price_mode=self.mode, symbol=self.symbol, ticker=self.market.ticker, capital=self.capital, warmup_rows=warmup,
            base_date=self.base, config=self.config, facts=self.market.facts.to_dict(), parameters=parameters,
            strategy={"name": "test", "class": "Test"}, seed=0, dates=self.dates, bar_dates=self.bar_dates, **self.rows, final_value=final,
            end_marks=marks, stale=stale))


def _plain(value: Any) -> Any:
    """Fractions as the floats an application would hold."""
    if isinstance(value, Fraction):
        return float(value)
    if isinstance(value, dict):
        return {name: _plain(item) for name, item in value.items()}
    return [_plain(item) for item in value] if isinstance(value, (list, tuple)) else value


def copy_of(record: Dict[str, Any]) -> Dict[str, Any]:
    return json.loads(json.dumps(record))


def with_limit(rules: Rules, limit: float) -> Rules:
    return replace(rules, limit=limit)
