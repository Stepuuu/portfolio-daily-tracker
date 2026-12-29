"""The second program for several stocks in one account: from the weights of every decision on it works the whole run out again.

    check(record, stocks, rates, costs=..., exchange_cost=..., leave_small=..., method=..., schedule=..., capital=...) -> RefereeReport
    check_hold(record, stocks, rates, costs=..., exchange_cost=..., parts=..., capital=...) -> RefereeReport       the line 买入后不动
    work_out(...), work_out_hold(...) -> Worked                       only the working out, with no record to compare it with

Written from the rules in words, not from the account. It shares no code with it: this file imports the standard library, the types of
contracts.py, and from the second program for one stock (analyzer/referee.py, referee_rules.py) the bars, limits, lots, ticks and fees of a
stock and the shape of the report; those import nothing of the broker either (a test reads the import lines). Everything is a Decimal, and
nothing may differ: not a share, not a cent, on no day.

One day: events; the opens, first of the mainland and Hong Kong, then of New York, in each all sales and then all purchases; dividends that
are due; the close; the decision, whose orders wait for the next open.

From the record come the evenings of decision and the weights. Both are worked out from the prices too for the methods of the program
(``fixed``, ``top``, ``above``); of another method they are believed, and ``unchecked`` says so. A difference is told once for each stock and kind,
on its first day: after one mistake every later day is another. The codes are in BOOKS (money, shares, events) and RULES (what was
decided and what filled); LABELS among them are words about an order on which no fill and no amount depends."""
from __future__ import annotations

import json
from bisect import bisect_left, bisect_right
from collections import Counter
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import ROUND_DOWN, ROUND_HALF_EVEN, ROUND_HALF_UP, Context, Decimal, localcontext
from functools import cached_property, lru_cache
from pathlib import Path
from typing import Any, Dict, FrozenSet, Iterable, List, Mapping, NamedTuple, Optional, Sequence, Set, Tuple

from backtesting.analyzer.referee import RefereeReport, _factor_of, _Stock
from backtesting.analyzer.referee_rules import CENT, CN, ONE, SAME, ZERO, down, flat_tax_rate, grown, half_up, holding_tax_rate, number, up
from backtesting.contracts import RecordError
from backtesting.portfolio.contracts import Holding, PortfolioRecord, Schedule, validate_portfolio

BOOKS = ("record", "config", "data", "sessions", "event_missing", "event_extra", "event", "fees", "costs", "dividend_tax", "rate", "exchange", "shares",
         "mark", "cash", "receivable", "total", "earned", "spent")
RULES = ("missed_fill", "extra_fill", "quantity", "price", "sequence", "decision_day", "weights", "target", "order", "left_alone", "status", "wrong_reason")
LABELS = ("left_alone", "status", "wrong_reason")

#: Who opens first.
GROUPS = (("CN", "HK"), ("US",))
#: The methods whose evenings and weights are worked out here too.
KNOWN = ("fixed", "top", "above", "score")
MICRO = Decimal("0.000001")
#: The costs of an order (DESIGN 1.1).
FLOOR, UNKNOWN, WINDOW, ENOUGH, OLDEST = Decimal("0.0001"), Decimal("0.001"), 20, 5, 30
VOLUME, QUEUE = Decimal("0.10"), Decimal("0.03")
#: After a decision a band is looked at again from this day on.
REST = 5
#: The hold line: so many days after the base day it is asked how much was spent.
SPENT_AFTER = 20
#: Two growths this close are a tie, whatever the last digits say.
TIE = Decimal("1e-12")


def _cents(value: Decimal) -> Decimal:
    return value.quantize(CENT, ROUND_HALF_UP)


# ------------------------------------------------------------------ #
#  The days of decision
# ------------------------------------------------------------------ #

@lru_cache(maxsize=1)
def _closures() -> Dict[str, Dict[str, FrozenSet[str]]]:
    """{market: {year: days it is closed}}, the facts of core/market/holidays.json."""
    table = json.loads((Path(__file__).resolve().parents[2] / "core" / "market" / "holidays.json").read_text("utf8"))
    return {place: {year: frozenset(entry["closed"] if isinstance(entry, dict) else entry) for year, entry in years.items()}
            for place, years in table.items() if not place.startswith("_")}


def _span(day: str, every: str) -> Tuple[int, ...]:
    """The week, month or quarter of a day."""
    when = date.fromisoformat(day)
    return tuple(when.isocalendar()[:2]) if every == "week" else (when.year, when.month) if every == "month" else (when.year, (when.month - 1) // 3)


def _later_session(day: str, every: str, places: Iterable[str]) -> bool:
    """Whether the calendars know one more session of a market in the week, month or quarter of ``day``. A year that is not in the table has
    its weekdays."""
    when, places = date.fromisoformat(day) + timedelta(days=1), sorted(places)
    while _span(when.isoformat(), every) == _span(day, every):
        text = when.isoformat()
        if when.weekday() < 5 and any(text not in _closures().get(place, {}).get(text[:4], ()) for place in places):
            return True
        when += timedelta(days=1)
    return False


def evenings(days: Sequence[str], every: str, places: Iterable[str]) -> Set[str]:
    """The last day of every week, month or quarter in ``days``; the very last day only when no market opens once more in it."""
    if every not in ("week", "month", "quarter") or not days:
        return set()
    out = {day for day, after in zip(days, days[1:]) if _span(day, every) != _span(after, every)}
    return out if _later_session(days[-1], every, places) else out | {days[-1]}


# ------------------------------------------------------------------ #
#  One stock
# ------------------------------------------------------------------ #

class Bill(NamedTuple):
    """What a fill costs or brings, in the currency of the stock."""
    shares: int
    price: Decimal
    fees: Dict[str, Decimal]
    spread: Decimal
    impact: Decimal
    tax: Decimal
    money: Decimal                               # paid for a purchase, received for a sale


class _Share(_Stock):
    """A stock of the list with the settings of its market, in traded prices."""

    def __init__(self, holding: Holding, settings: Mapping[str, Any]):
        super().__init__(holding.ticker, holding.market, "real", settings, None)
        self.place, self.currency = holding.place, holding.currency
        self.model, self.times = settings.get("cost_model") or "fixed", number(settings.get("cost_times", 1))
        self.slip = number(settings.get("slippage_pct") or 0) if self.model == "fixed" else ZERO
        self.amounts = holding.market.raw["amount"].tolist()
        # Outside the mainland the last digit of a reference price is not laid down: the data's own is used, once it was found near (check).
        self.before = self.reference if self.item.market == CN else {
            day: number(value) for day, value in zip(self.days, holding.market.reference.tolist()) if value == value}
        self._usual: Dict[str, Optional[Tuple[Decimal, Decimal]]] = {}

    @cached_property
    def signal(self) -> List[Decimal]:
        """Per session since the first bar the close with every dividend and split put back; in a halt the last one stands."""
        out: List[Decimal] = []
        for day in self.sessions:
            out.append(self.raw[day].close * self.growth[day] if day in self.raw else out[-1])
        return out

    def seen(self, day: str) -> int:
        """How many of its sessions there have been up to ``day``."""
        return bisect_right(self.sessions, day)

    def halted(self, day: str) -> bool:
        """The last session of its market up to ``day`` has no bar of it."""
        count = self.seen(day)
        return count > 0 and self.sessions[count - 1] not in self.raw

    def last_close(self, day: str) -> Optional[str]:
        at = bisect_right(self.days, day)
        return self.days[at - 1] if at else None

    def trades(self, day: str) -> bool:
        return day in self.raw and self.raw[day].volume > 0

    def usual(self, day: str) -> Optional[Tuple[Decimal, Decimal]]:
        """(the usual move of a day, the usual turnover) from the 20 traded days before ``day``; None when they are not known."""
        if day not in self._usual:
            end, rows = bisect_left(self.days, day), []
            for at in range(max(end - WINDOW, 1), end):              # the first bar has no close before it
                then, amount = self.days[at], self.amounts[at]
                bar = self.raw[then]
                turnover = number(amount) if amount > 0 else bar.close * bar.volume
                if turnover > 0:
                    rows.append((then, (bar.close / self.before[then] - 1) ** 2, turnover))
            known = len(rows) >= ENOUGH and (date.fromisoformat(day) - date.fromisoformat(rows[-1][0])).days <= OLDEST
            if known:
                money, half = sorted(row[2] for row in rows), len(rows) // 2
                known = ((sum(row[1] for row in rows) / len(rows)).sqrt().quantize(MICRO, ROUND_HALF_UP),
                         money[half] if len(rows) % 2 else (money[half - 1] + money[half]) / 2)
            self._usual[day] = known or None
        return self._usual[day]

    def costs(self, side: str, shares: int, price: Decimal, day: str) -> Tuple[Decimal, Decimal]:
        """(half the spread, the push of the order's own size), only in the model ``size``. No stock is bought or sold twice at one open, so
        there is nothing to add from earlier fills of the day."""
        if self.model != "size":
            return ZERO, ZERO
        known = self.usual(day)
        push = UNKNOWN if known is None else known[0] * (shares * price / known[1]).sqrt()
        spread, push = ((part * self.times).quantize(MICRO, ROUND_HALF_UP) for part in (max(self.tick(day, price) / price / 2, FLOOR), push))
        rate, limits = spread + push, self.limits(day)
        if limits:
            room = (limits.up - price if side == "buy" else price - limits.down) / price
            rate = min(rate, max(room, ZERO).quantize(MICRO, ROUND_DOWN))
        first = _cents(shares * price * min(spread, rate))
        return first, _cents(shares * price * rate) - first

    def price(self, side: str, day: str) -> Decimal:
        """The open; in the model ``fixed`` with its slippage, on the tick, inside the day and its limits."""
        bar = self.raw[day]
        if self.model != "fixed":
            return bar.open
        price = bar.open * (ONE + self.slip if side == "buy" else ONE - self.slip)
        price = min(max((up if side == "buy" else down)(price, self.tick(day, price)), bar.low), bar.high)
        limits = self.limits(day)
        return min(max(price, limits.down), limits.up) if limits else price

    def bill(self, side: str, shares: int, price: Decimal, day: str, tax: Decimal = ZERO) -> Bill:
        fees, (spread, impact) = self.fees.of(side, shares, price, day), self.costs(side, shares, price, day)
        extra = sum(fees.values(), ZERO) + spread + impact + tax
        return Bill(shares, price, fees, spread, impact, tax, _cents(shares * price + extra if side == "buy" else shares * price - extra))

    def room(self, side: str, price: Decimal, day: str) -> Decimal:
        """How many shares the day's volume lets through: a tenth, 3 % when it is filled at the limit."""
        limits = self.limits(day)
        near = limits and (price >= limits.up if side == "buy" else price <= limits.down)
        return self.raw[day].volume * (min(QUEUE, VOLUME) if near else VOLUME)

    def shut(self, side: str, day: str) -> bool:
        limits = self.limits(day)
        return bool(limits) and (limits.shut_up if side == "buy" else limits.shut_down)

    def withheld(self, recorded: str) -> Decimal:
        """The part of a dividend that never arrives."""
        if self.config.get("dividend_tax") != "rule":
            return ZERO
        if self.item.market != CN:
            return number(self.config.get("dividend_tax_rate") or 0)
        return flat_tax_rate(recorded) if self.item.kind == "stock" else ZERO

    @property
    def taxed(self) -> bool:
        return self.config.get("dividend_tax") == "rule" and self.item.market == CN and self.item.kind == "stock"


# ------------------------------------------------------------------ #
#  What is worked out
# ------------------------------------------------------------------ #

class Order:
    """A purchase or a sale of one decision."""
    __slots__ = ("decided", "ticker", "side", "shares", "left", "filled", "status", "tries")

    def __init__(self, decided: str, ticker: str, side: str, shares: int, status: Optional[str] = None):
        self.decided, self.ticker, self.side, self.shares, self.left = decided, ticker, side, shares, shares
        self.filled, self.status = 0, status
        self.tries: List[Dict[str, Any]] = []

    def tried(self, day: str, reason: str, **said: Any) -> None:
        self.tries.append({"date": day, "reason": reason, "left": self.left, **said})


@dataclass
class Worked:
    """A whole run as this program works it out; the lists of numbers have one per day of ``dates``."""
    dates: List[str]
    home: str
    capital: Decimal
    cash: List[Decimal] = field(default_factory=list)
    owed: List[Decimal] = field(default_factory=list)
    value: List[Decimal] = field(default_factory=list)
    held: Dict[str, List[int]] = field(default_factory=dict)
    marks: Dict[str, List[Optional[Decimal]]] = field(default_factory=dict)
    rates: Dict[str, List[Decimal]] = field(default_factory=dict)
    decisions: List[Dict[str, Any]] = field(default_factory=list)
    orders: List[Order] = field(default_factory=list)
    fills: List[Dict[str, Any]] = field(default_factory=list)
    events: List[Dict[str, Any]] = field(default_factory=list)
    earned: Dict[str, Decimal] = field(default_factory=dict)
    exchange: Dict[str, Decimal] = field(default_factory=dict)
    spent: Optional[Decimal] = None


class _Walk:
    """The purse, the shares and the events. What is bought and sold is said by the two classes below."""

    def __init__(self, stocks: Sequence[Holding], rates: Any, *, costs: Mapping[str, Any], exchange_cost: Any, capital: Any, days: Sequence[str]):
        settings = {place: _settings(config) for place, config in costs.items()}
        self.stocks = {holding.ticker: _Share(holding, settings[holding.place]) for holding in stocks}
        currencies = list(dict.fromkeys(holding.currency for holding in stocks))
        self.home = currencies[0] if len(currencies) == 1 else "CNY"
        self.lost_in_exchange, self.table = number(exchange_cost), rates
        self._rates: Dict[Tuple[str, str], Decimal] = {}
        self.days = list(days)
        self.cash = number(capital)
        self.owed: List[Tuple[str, _Share, Decimal]] = []                   # (due, stock, money)
        self.held = dict.fromkeys(self.stocks, 0)
        self.marks: Dict[str, Optional[Decimal]] = dict.fromkeys(self.stocks)
        self.lots: Dict[str, List[List[Any]]] = {ticker: [] for ticker in self.stocks}            # [day of purchase, shares, [(paid, recorded)]]
        self.next_event = dict.fromkeys(self.stocks, 0)
        self.out = Worked(self.days, self.home, self.cash, held={ticker: [] for ticker in self.stocks}, marks={ticker: [] for ticker in self.stocks},
                          rates={currency: [] for currency in currencies if currency != self.home},
                          earned=dict.fromkeys(self.stocks, ZERO), exchange=dict.fromkeys(self.stocks, ZERO))

    def rate(self, currency: str, day: str) -> Decimal:
        if currency == self.home:
            return ONE
        if (currency, day) not in self._rates:
            self._rates[currency, day] = number(self.table.on(currency, day))
        return self._rates[currency, day]

    def swap(self, stock: _Share, money: Decimal, day: str) -> Tuple[Decimal, Decimal]:
        """(money of the stock in home money, what the exchange costs)."""
        product = money * self.rate(stock.currency, day)
        return _cents(product), _cents(product * self.lost_in_exchange) if stock.currency != self.home else ZERO

    # -- the walk ----------------------------------------------------------

    def run(self) -> Worked:
        base = self.days[0]
        for ticker, stock in self.stocks.items():
            last = stock.last_close(base)
            if last is not None:
                self.marks[ticker] = stock.raw[last].close
                # An event in a halt that goes over the base day has lowered the price that is known; nothing was held.
                while self._due_event(ticker, base):
                    action = stock.actions[self.next_event[ticker] - 1]
                    if action.ex_date > last:
                        self.marks[ticker] *= _factor_of(action, self.marks[ticker])
        self._close(base)
        self.evening(base)
        for day in self.days[1:]:
            for ticker in self.stocks:
                while self._due_event(ticker, day):
                    self._event(ticker, self.stocks[ticker].actions[self.next_event[ticker] - 1], day)
            for group in GROUPS:
                self.open(day, group)
            self._arrive(day)
            self._close(day)
            self.evening(day)
        self.end(self.days[-1])
        for ticker, stock in self.stocks.items():
            self.out.earned[ticker] += self._worth(ticker, self.days[-1])
        for _, stock, money in self.owed:
            self.out.earned[stock.symbol] += self.swap(stock, money, self.days[-1])[0]
        return self.out

    def open(self, day: str, group: Tuple[str, ...]) -> None:
        raise NotImplementedError

    def evening(self, day: str) -> None:
        """After the close."""

    def end(self, day: str) -> None:
        """After the last evening."""

    def _worth(self, ticker: str, day: str) -> Decimal:
        shares = self.held[ticker]
        return _cents(shares * self.marks[ticker] * self.rate(self.stocks[ticker].currency, day)) if shares else ZERO

    def _close(self, day: str) -> None:
        out, worth = self.out, ZERO
        for ticker, stock in self.stocks.items():
            bar = stock.raw.get(day)
            if bar is not None:
                self.marks[ticker] = bar.close
            worth += self._worth(ticker, day)
            out.held[ticker].append(self.held[ticker])
            out.marks[ticker].append(self.marks[ticker])
        for currency, row in out.rates.items():
            row.append(self.rate(currency, day))
        owed = sum((self.swap(stock, money, day)[0] for _, stock, money in self.owed), ZERO)
        self.value = self.cash + owed + worth
        out.cash.append(self.cash)
        out.owed.append(owed)
        out.value.append(self.value)

    def _arrive(self, day: str) -> None:
        for due, stock, money in self.owed:
            if due <= day:
                got, lost = self.swap(stock, money, day)
                self.cash += got - lost
                self.out.earned[stock.symbol] += got - lost
                self.out.exchange[stock.symbol] += lost
        self.owed = [row for row in self.owed if row[0] > day]

    # -- fills ---------------------------------------------------------------

    def most(self, stock: _Share, wanted: int, price: Decimal, day: str, purse: Decimal) -> int:
        """The largest purchase of at most ``wanted`` shares that ``purse`` pays, everything included."""
        def fits(shares: int) -> bool:
            return sum(self.swap(stock, stock.bill("buy", shares, price, day).money, day)) <= purse
        count, lots = stock.lots.buy(wanted), stock.lots
        if not count or fits(count):
            return count
        low, high = -1, (count - lots.least) // lots.step
        while high - low > 1:                              # low fits, or is nothing; high does not
            middle = (low + high) // 2
            low, high = (middle, high) if fits(lots.least + middle * lots.step) else (low, middle)
        return 0 if low < 0 else lots.least + low * lots.step

    def book(self, stock: _Share, side: str, shares: int, price: Decimal, day: str, decided: str) -> Decimal:
        """Books a fill; what left the purse or came into it, in home money."""
        ticker = stock.symbol
        bill = stock.bill(side, shares, price, day, self._tax(stock, shares, day) if side == "sell" else ZERO)
        money, lost = self.swap(stock, bill.money, day)
        change = -money - lost if side == "buy" else money - lost
        self.cash += change
        self.out.earned[ticker] += change
        self.out.exchange[ticker] += lost
        self.held[ticker] += shares if side == "buy" else -shares
        if side == "buy":
            self.lots[ticker].append([day, shares, []])
        self.out.fills.append({"date": day, "decided": decided, "ticker": ticker, "side": side, "shares": shares, "price": bill.price, "fees": bill.fees,
                               "spread_cost": bill.spread, "impact_cost": bill.impact, "dividend_tax": bill.tax, "rate": self.rate(stock.currency, day),
                               "exchange": lost})
        return change

    def can_pay_for_sale(self, stock: _Share, shares: int, price: Decimal, day: str) -> bool:
        """Whether the purse carries a sale of which fees and tax take more than it brings."""
        lots = self.lots[stock.symbol]
        self.lots[stock.symbol] = [list(lot) for lot in lots]
        money, lost = self.swap(stock, stock.bill("sell", shares, price, day, self._tax(stock, shares, day)).money, day)
        self.lots[stock.symbol] = lots
        return self.cash + money - lost >= 0

    def _tax(self, stock: _Share, shares: int, day: str) -> Decimal:
        """Takes the shares out of their lots, the oldest first, and gives the tax on the dividends they were paid."""
        tax, lots = ZERO, self.lots[stock.symbol]
        while shares > 0 and lots:
            bought, there, paid = lots[0]
            used = min(shares, there)
            if stock.taxed:
                tax += sum((used * cash * holding_tax_rate(bought, day, recorded) for cash, recorded in paid), ZERO)
            lots[0][1], shares = there - used, shares - used
            if not lots[0][1]:
                lots.pop(0)
        return half_up(tax)

    # -- events ----------------------------------------------------------------

    def _due_event(self, ticker: str, day: str) -> bool:
        """Steps to the next event with an ex-date up to ``day``."""
        actions, at = self.stocks[ticker].actions, self.next_event[ticker]
        if at < len(actions) and actions[at].ex_date <= day:
            self.next_event[ticker] = at + 1
            return True
        return False

    def _event(self, ticker: str, action: Any, day: str) -> None:
        stock, close, before = self.stocks[ticker], self.marks[ticker], self.held[ticker]
        if close is None:                                  # before the first price nothing can be held, and there is nothing to restate
            return
        factor, ratio, cash = _factor_of(action, close), number(action.share_ratio), number(action.cash)
        at = bisect_left(stock.sessions, action.ex_date)
        recorded = action.record_date or (stock.sessions[at - 1] if at else action.ex_date)
        dividend, part = half_up(before * cash), stock.withheld(recorded)
        kept, (after, rest) = half_up(dividend * part), grown(before, ratio)
        fraction, due = half_up(rest * close * factor), max(action.pay_date or action.ex_date, action.ex_date)
        money = dividend - kept + fraction
        if money:
            self.owed.append((due, stock, money))
        lots = self.lots[ticker]
        if cash and not part:
            for lot in lots:
                lot[2].append((cash, recorded))
        if after < before:                                 # fewer shares: every lot shrinks alike, and what it was paid counts on what is left
            seen = kept_shares = 0
            for lot in lots:
                seen += lot[1]
                shares = after * seen // before - kept_shares
                lot[2] = [(paid * lot[1] / shares, then) for paid, then in lot[2]] if shares else []
                lot[1], kept_shares = shares, kept_shares + shares
            self.lots[ticker] = [lot for lot in lots if lot[1]]
        elif after > before:
            lots.append([action.ex_date, after - before, []])
        self.held[ticker], self.marks[ticker] = after, close * factor
        self.out.events.append({"date": day, "ex_date": action.ex_date, "symbol": ticker, "price_factor": factor, "shares_before": before,
                                "shares_after": after, "dividend": dividend, "fraction_cash": fraction, "due": due, "withheld": kept})
        if ratio:
            self.rebase(stock, ratio, before, after)

    def rebase(self, stock: _Share, ratio: Decimal, before: int, after: int) -> None:
        """A split while an order waits."""


# ------------------------------------------------------------------ #
#  An account that follows weights
# ------------------------------------------------------------------ #

class _ByWeights(_Walk):
    def __init__(self, stocks, rates, *, leave_small: Any, method: Mapping[str, Any], schedule: Schedule, decisions: Optional[Mapping[str, Mapping[str, float]]],
                 days: Sequence[str], ends: Optional[Iterable[str]], retry: bool, **more: Any):
        """``decisions``: {evening: weights} of the record; None: this program decides by itself."""
        super().__init__(stocks, rates, days=days, **more)
        self.band = number(schedule.band or 0) if method.get("kind") == "fixed" else ZERO
        self.small, self.method, self.retry = ZERO if self.band else number(leave_small), method, retry
        self.said, self.known = decisions, method.get("kind") in KNOWN
        self.ends = set(ends) if ends is not None else evenings(self.days, schedule.every, {holding.place for holding in stocks})
        if ends is None and schedule.every == "day" and method.get("kind") == "score":
            self.ends = set(self.days)
        self.waiting: List[Order] = []
        self.decided_at = 0                                # the place of the last decision among the days
        self.at = -1
        self.other_days: List[Tuple[str, bool, bool]] = []             # (evening, decided here, decided in the record)
        self.other_weights: List[Tuple[str, str, Decimal, Decimal]] = []
        self.either: Set[str] = set()                      # stocks so near the line between chosen and not that both answers are right
        self.place = ZERO                                  # the part of a chosen stock

    # -- what the method wants -------------------------------------------------

    def _wish(self, day: str) -> Optional[Dict[str, Decimal]]:
        """The weights of the method this evening, or None: it decides nothing."""
        first, kind = self.at == 0, self.method["kind"]
        if kind == "fixed":
            given = self.method.get("weights") or dict.fromkeys(self.stocks, 1 / len(self.stocks))
            weights = {ticker: number(part) for ticker, part in given.items()}
            if self.band:
                return weights if first or self.at - self.decided_at >= REST and self._too_far(day, weights) else None
            return weights if first or day in self.ends else None
        if not first and day not in self.ends:
            return None
        if kind == "score":
            return self._score(day)
        return self._best(day) if kind == "top" else self._above(day)

    def _too_far(self, day: str, weights: Mapping[str, Decimal]) -> bool:
        """Whether a stock with a bar today is more than the band away from its weight, and its target is another number of shares, nearer to it."""
        for ticker, weight in weights.items():
            stock = self.stocks[ticker]
            if day not in stock.raw or self.value <= 0:
                continue
            aim, away = weight * self.value, abs(self._worth(ticker, day) - weight * self.value)
            if away > self.band * self.value:
                target = self._whole(ticker, weight, day)
                if target != self.held[ticker] and abs(target * self.marks[ticker] * self.rate(stock.currency, day) - aim) < away:
                    return True
        return False

    def _can_be_chosen(self, day: str) -> List[str]:
        """A halted stock is not newly chosen; a held one keeps its place."""
        return [ticker for ticker, stock in self.stocks.items() if self.held[ticker] or not stock.halted(day)]

    def _score(self, day: str) -> Dict[str, Decimal]:
        """A second calculation of the rank, from the reference program's own signal history."""
        method = self.method
        count, back, trend = method["count"], method["lookback"], method["trend"]
        scores = {}
        self.place = min(number(method["cap"]), number(method["exposure"]) / count)
        self.either = set()
        for ticker in self._can_be_chosen(day):
            stock = self.stocks[ticker]
            n = stock.seen(day)
            if n < max(back + 1, trend):
                continue
            prices = stock.signal[n - back - 1:n]
            gain = round(prices[-1] / prices[0] - 1, 12)
            if method["skip_falling"] and gain <= 0:
                continue
            if trend and round(prices[-1] - sum(stock.signal[n - trend:n]) / trend, 12) <= 0:
                continue
            peak, worst, returns = prices[0], ZERO, []
            for previous, current in zip(prices, prices[1:]):
                peak = max(peak, current)
                worst = max(worst, 1 - current / peak)
                returns.append(current / previous - 1)
            mean = sum(returns) / back
            risk = (sum((value - mean) ** 2 for value in returns) * 252 / (back - 1)).sqrt()
            scores[ticker] = round(number(method["momentum"]) * gain - number(method["volatility"]) * risk
                                   - number(method["drawdown"]) * worst, 12)
        ranked = sorted(scores, key=scores.get, reverse=True)
        if len(ranked) > count:
            self.either = {ticker for ticker in ranked if abs(scores[ticker] - scores[ranked[count]]) <= TIE}
        return dict.fromkeys(ranked[:count], self.place)

    def _best(self, day: str) -> Dict[str, Decimal]:
        """The ``count`` best by growth over the last ``lookback`` sessions of their own market."""
        count, back, growth = int(self.method["count"]), int(self.method["lookback"]), {}
        for ticker in self._can_be_chosen(day):
            stock = self.stocks[ticker]
            now = stock.seen(day)
            if now > back:
                growth[ticker] = stock.signal[now - 1] / stock.signal[now - 1 - back] - 1
        rising, self.place = self.method.get("skip_falling", True), number(1 / count)
        ranked = sorted((ticker for ticker in growth if growth[ticker] > 0 or not rising), key=lambda ticker: -growth[ticker])       # ties: order of the list
        self.either = {ticker for ticker in growth if rising and abs(growth[ticker]) <= TIE}
        if len(ranked) > count and growth[ranked[count - 1]] - growth[ranked[count]] <= TIE:
            self.either |= {ticker for ticker in ranked if abs(growth[ticker] - growth[ranked[count]]) <= TIE}
        return dict.fromkeys(ranked[:count], self.place)

    def _above(self, day: str) -> Dict[str, Decimal]:
        """Every stock has a place, filled while its close is above the average of the last ``days`` sessions of its own market."""
        length, out = int(self.method["days"]), {}
        self.either, self.place = set(), number(1 / len(self.stocks))
        for ticker in self._can_be_chosen(day):
            stock = self.stocks[ticker]
            now = stock.seen(day)
            if now >= length:
                over = stock.signal[now - 1] * length / sum(stock.signal[now - length:now]) - 1
                if over > 0:
                    out[ticker] = self.place
                if abs(over) <= TIE:
                    self.either.add(ticker)
        return out

    def _compare_weights(self, day: str, mine: Mapping[str, Decimal], said: Mapping[str, float]) -> None:
        for ticker in self.stocks:
            one, other = mine.get(ticker, ZERO), number(said.get(ticker, 0) or 0)
            if abs(one - other) > SAME and not (ticker in self.either and min(abs(other), abs(other - self.place)) <= SAME):
                self.other_weights.append((day, ticker, one, other))

    # -- the evening -------------------------------------------------------------

    def _whole(self, ticker: str, weight: Decimal, day: str) -> int:
        """The target in valid shares, rounded down."""
        return self.stocks[ticker].lots.buy(int(self.value * weight // (self.marks[ticker] * self.rate(self.stocks[ticker].currency, day))))

    def evening(self, day: str) -> None:
        self.at += 1
        mine = self._wish(day) if self.known else None
        weights = mine
        if self.said is not None:
            weights = self.said.get(day)
            if self.known and (mine is None) != (weights is None):
                self.other_days.append((day, mine is not None, weights is not None))
            elif mine is not None:
                self._compare_weights(day, mine, weights)
            elif not self.known and self.at == 0 and weights is None:
                self.other_days.append((day, True, False))
        if weights is not None:
            self.decided_at = self.at
            self._decide(day, {ticker: number(weight or 0) for ticker, weight in weights.items()})

    def _decide(self, day: str, weights: Mapping[str, Decimal]) -> None:
        """A new decision takes the place of everything that still waits."""
        for order in self.waiting:
            order.status = "partial" if order.filled else "cancelled"
        sales, purchases, never, target, alone = [], [], [], {}, []
        for ticker, stock in self.stocks.items():
            weight, held = weights.get(ticker, ZERO), self.held[ticker]
            if self.marks[ticker] is None:
                if weight > 0:
                    never.append(self._never(day, ticker, 0, "not_listed"))
                continue
            unit = self.marks[ticker] * self.rate(stock.currency, day)
            want = target[ticker] = self._whole(ticker, weight, day)
            if weight > 0 and not want:
                never.append(self._never(day, ticker, stock.lots.least, "lot_too_dear", lot=_cents(stock.lots.least * unit), share=_cents(self.value * weight)))
            if want and held and abs(want - held) < self.small * want:
                if want != held:
                    alone.append(ticker)
            elif want < held:
                shares = stock.lots.after_event(held - want, held)
                if shares:
                    sales.append(Order(day, ticker, "sell", shares))
            elif stock.lots.buy(want - held):
                purchases.append(((want - held) * unit, Order(day, ticker, "buy", stock.lots.buy(want - held))))
        purchases.sort(key=lambda row: -row[0])            # the largest amount first, ties in the order of the list
        self.waiting = [*sales, *(order for _, order in purchases)]
        self.out.orders += [*self.waiting, *never]
        self.out.decisions.append({"date": day, "value": self.value, "weights": dict(weights), "target": target, "left_alone": alone})

    @staticmethod
    def _never(day: str, ticker: str, shares: int, reason: str, **said: Any) -> Order:
        order = Order(day, ticker, "buy", shares, "not_sent")
        order.tries.append({"date": day, "reason": reason, "left": shares, **said})
        return order

    # -- the open ------------------------------------------------------------------

    def open(self, day: str, group: Tuple[str, ...]) -> None:
        now = [order for order in self.waiting if self.stocks[order.ticker].place in group and day in self.stocks[order.ticker].open_days]
        for order in [order for order in now if order.side == "sell"]:
            self._sell(order, self.stocks[order.ticker], day)
        for order in [order for order in now if order.side == "buy"]:
            self._buy(order, self.stocks[order.ticker], day)
        self.waiting = [order for order in self.waiting if order.status is None]

    def _sell(self, order: Order, stock: _Share, day: str) -> None:
        """It waits without an end."""
        if not stock.trades(day):
            return order.tried(day, "suspended")
        if stock.shut("sell", day):
            return order.tried(day, "limit_down")
        price, held = stock.price("sell", day), self.held[order.ticker]
        wanted = stock.lots.after_event(order.left, held)
        room = stock.room("sell", price, day)
        shares = wanted if room >= wanted else stock.lots.part_of_sale(room, held, wanted)
        if shares and not self.can_pay_for_sale(stock, shares, price, day):
            return order.tried(day, "fees_unpaid")
        if shares:
            self.book(stock, "sell", shares, price, day, order.decided)
            order.filled, order.left = order.filled + shares, order.left - shares
        if shares == wanted:
            order.status = "filled"
        else:
            order.tried(day, "volume")

    def _buy(self, order: Order, stock: _Share, day: str) -> None:
        """A halt, a limit or the volume ends it. What the cash does not pay is tried again while a sale of the same decision still waits."""
        if not stock.trades(day) or stock.shut("buy", day):
            order.tried(day, "suspended" if not stock.trades(day) else "limit_up")
            order.status = "partial" if order.filled else "expired"
            return
        price, reason = stock.price("buy", day), None
        wanted, room = stock.lots.buy(order.left), stock.lots.buy(stock.room("buy", price, day))
        if not wanted:                                     # a reverse split made less than a lot of it
            unit = stock.raw[day].open * self.rate(stock.currency, day)
            order.tried(day, "lot_too_dear", lot=_cents(stock.lots.least * unit), share=_cents(order.left * unit))
            order.status = "partial" if order.filled else "expired"
            return
        if room < wanted:
            wanted, reason = room, "volume"
        shares = self.most(stock, wanted, price, day, self.cash)
        if shares < wanted:
            reason = "cash"
        if shares:
            self.book(stock, "buy", shares, price, day, order.decided)
            order.filled, order.left = order.filled + shares, order.left - shares
        if reason is None:                                 # what a split leaves of a lot is no rest
            order.status = "filled"
            return
        if reason == "cash" and self.retry and stock.lots.buy(order.left) and any(other.side == "sell" and other.status is None for other in self.waiting):
            return order.tried(day, "cash_waiting")
        order.tried(day, reason)
        order.status = "partial" if order.filled else "expired"

    def rebase(self, stock: _Share, ratio: Decimal, before: int, after: int) -> None:
        for order in self.waiting:
            if order.ticker == stock.symbol:
                order.left = grown(order.left, ratio)[0] if order.side == "buy" else \
                    after if order.left >= before else stock.lots.after_event(grown(order.left, ratio)[0], after)
                if order.side == "sell" and not order.left:                    # nothing is left that can be sold
                    order.status = "partial" if order.filled else "cancelled"
        self.waiting = [order for order in self.waiting if order.status is None]

    def end(self, day: str) -> None:
        for order in self.waiting:
            order.status = "open_at_end"


# ------------------------------------------------------------------ #
#  The line 买入后不动
# ------------------------------------------------------------------ #

class _Hold(_Walk):
    """Every part by itself: set aside on the base day, spent at the first open that sells the stock and at which it pays a lot."""

    def __init__(self, stocks, rates, *, parts: Mapping[str, Any], capital: Any, **more: Any):
        super().__init__(stocks, rates, capital=capital, **more)
        self.parts = {ticker: _cents(number(capital) * number(parts.get(ticker, 0) or 0)) for ticker in self.stocks}
        self.left = dict(self.parts)                       # dividends stay cash, so nothing is ever added
        self.goal: Dict[str, Optional[int]] = {ticker: None if part > 0 else 0 for ticker, part in self.parts.items()}       # shares still to buy; None: not decided
        self.after = 0

    def open(self, day: str, group: Tuple[str, ...]) -> None:
        for ticker, stock in self.stocks.items():
            if stock.place not in group or day not in stock.open_days or self.goal[ticker] == 0 or not stock.trades(day) or stock.shut("buy", day):
                continue
            price, goal = stock.price("buy", day), self.goal[ticker]
            wanted = goal if goal is not None else int(self.left[ticker] // (price * self.rate(stock.currency, day)))
            count = self.most(stock, wanted, price, day, self.left[ticker])
            if not count:
                self.goal[ticker] = goal and 0             # once begun, a part that pays no lot any more is done
                continue
            shares = stock.lots.buy(min(Decimal(count), stock.room("buy", price, day)))
            if shares:
                self.left[ticker] += self.book(stock, "buy", shares, price, day, self.days[0])
                rest = (count if goal is None else goal) - shares
                self.goal[ticker] = rest if stock.lots.buy(rest) else 0

    def rebase(self, stock: _Share, ratio: Decimal, before: int, after: int) -> None:
        goal = self.goal[stock.symbol]
        self.goal[stock.symbol] = goal and grown(goal, ratio)[0]

    def evening(self, day: str) -> None:
        if self.after == min(SPENT_AFTER, len(self.days) - 1):
            there = [ticker for ticker, stock in self.stocks.items() if any(one in stock.raw for one in self.days[1:self.after + 1])]
            parts = sum((self.parts[ticker] for ticker in there), ZERO)
            self.out.spent = 1 - sum((self.left[ticker] for ticker in there), ZERO) / parts if parts else ZERO
        self.after += 1


# ------------------------------------------------------------------ #
#  From outside
# ------------------------------------------------------------------ #

def _settings(config: Any) -> Dict[str, Any]:
    """The settings of a market as names and values, whatever class they come in."""
    return dict(config) if isinstance(config, Mapping) else {name: value for name, value in vars(config).items() if not name.startswith("_")}


def _exactly() -> Any:
    return localcontext(Context(prec=34, rounding=ROUND_HALF_EVEN))


def account_days(stocks: Sequence[Holding], base: str, last: str) -> List[str]:
    """Every day from the base day on on which a market of the list was open."""
    known = {day for holding in stocks for day in holding.market.sessions.strftime("%Y-%m-%d").tolist() if base <= day <= last}
    return sorted(known)


def work_out(stocks: Sequence[Holding], rates: Any, *, costs: Mapping[str, Any], exchange_cost: Any, leave_small: Any, method: Mapping[str, Any],
             schedule: Schedule, capital: Any, base: str, last: str, decisions: Optional[Mapping[str, Mapping[str, float]]] = None,
             ends: Optional[Iterable[str]] = None, retry: bool = True) -> Worked:
    """A run from ``base`` to ``last``. ``decisions``: {evening: weights} instead of those of the method; ``ends``: the evenings of decision instead
    of those of the calendar; ``retry`` False: a purchase that the cash does not pay lapses at once (only for the reference runs)."""
    with _exactly():
        return _ByWeights(stocks, rates, costs=costs, exchange_cost=exchange_cost, leave_small=leave_small, method=method, schedule=schedule, capital=capital,
                          days=account_days(stocks, base, last), decisions=decisions, ends=ends, retry=retry).run()


def work_out_hold(stocks: Sequence[Holding], rates: Any, *, costs: Mapping[str, Any], exchange_cost: Any, parts: Mapping[str, float], capital: Any,
                  base: str, last: str) -> Worked:
    with _exactly():
        return _Hold(stocks, rates, costs=costs, exchange_cost=exchange_cost, parts=parts, capital=capital, days=account_days(stocks, base, last)).run()


def check(record: PortfolioRecord, stocks: Sequence[Holding], rates: Any, *, costs: Mapping[str, Any], exchange_cost: Any, leave_small: Any,
          method: Mapping[str, Any], schedule: Schedule, capital: Any, ends: Optional[Iterable[str]] = None, retry: bool = True) -> RefereeReport:
    """The report on a run of a method.

    stocks, rates    the caller's own data; rates.on(currency, day) is CNY for one unit
    costs            the settings of every market (BrokerConfig, or the same as a mapping)
    method           as the request has it: {"kind": "fixed", "weights": {ticker: part}} (without weights: equal parts), {"kind": "top", "count",
                     "lookback", "skip_falling"}, {"kind": "above", "days"}. Of any other kind the evenings and weights are believed
    ends, retry      as in work_out"""
    with _exactly():
        compare = _Comparison(record, stocks, rates, capital)
        if not compare.readable:
            return compare.report
        walk = _ByWeights(stocks, rates, costs=costs, exchange_cost=exchange_cost, leave_small=leave_small, method=method, schedule=schedule, capital=capital,
                          days=account_days(stocks, record["base_date"], record["dates"][-1]),
                          decisions={row["date"]: row["weights"] for row in record["decisions"]}, ends=ends, retry=retry)
        return compare.with_method(walk)


def check_hold(record: PortfolioRecord, stocks: Sequence[Holding], rates: Any, *, costs: Mapping[str, Any], exchange_cost: Any,
               parts: Mapping[str, float], capital: Any) -> RefereeReport:
    """The report on the hold line. ``parts``: {ticker: its part of the capital}. What is said about its orders is not compared: the page does not show it."""
    with _exactly():
        compare = _Comparison(record, stocks, rates, capital)
        if not compare.readable:
            return compare.report
        return compare.with_hold(_Hold(stocks, rates, costs=costs, exchange_cost=exchange_cost, parts=parts, capital=capital,
                                       days=account_days(stocks, record["base_date"], record["dates"][-1])))


# ------------------------------------------------------------------ #
#  Against the record
# ------------------------------------------------------------------ #

class _Comparison:
    def __init__(self, record: PortfolioRecord, stocks: Sequence[Holding], rates: Any, capital: Any):
        self.record, self.report, self._told = record, RefereeReport(), set()
        try:
            validate_portfolio(record)
        except RecordError as wrong:
            self.say("record", None, wrong.reason, None, field=wrong.path)
        else:
            tickers, currencies = [holding.ticker for holding in stocks], {holding.currency for holding in stocks}
            asked = {"tickers": tickers, "capital": float(capital), "home": currencies.pop() if len(currencies) == 1 else "CNY"}
            for name, value in asked.items():
                if record[name] != value:
                    self.say("config", None, value, record[name], field=name)
        self.readable = self.report.ok

    def say(self, code: str, day: Optional[str], expected: Any, got: Any, *, symbol: Optional[str] = None, field: Optional[str] = None,
            order: Optional[str] = None) -> None:
        """Once for each kind and stock."""
        if (code, symbol, field) not in self._told:
            self._told.add((code, symbol, field))
            self.report.problems.append({"date": day, "code": code, "symbol": symbol, "order_id": order, "field": field, "expected": _plain(expected),
                                         "got": _plain(got)})

    def with_method(self, walk: _ByWeights) -> RefereeReport:
        worked = walk.run()
        for day, mine, said in walk.other_days:
            self.say("decision_day", day, mine, said)
        for day, ticker, mine, said in walk.other_weights:
            self.say("weights", day, mine, said, symbol=ticker)
        if not walk.known:
            self.report.unchecked.append({"date": None, "code": "method", "symbol": None, "order_id": None})
        self._decisions(worked)
        self._orders(worked)
        return self._rest(walk, worked)

    def with_hold(self, walk: _Hold) -> RefereeReport:
        worked, said = walk.run(), self.record["spent"]
        mine = None if worked.spent is None else worked.spent.quantize(Decimal("0.0001"), ROUND_HALF_UP)
        if (mine is None) != (said is None) or mine is not None and abs(number(said) - worked.spent) > Decimal("0.0001"):
            self.say("spent", worked.dates[min(SPENT_AFTER, len(worked.dates) - 1)], mine, said)
        return self._rest(walk, worked)

    def _rest(self, walk: _Walk, worked: Worked) -> RefereeReport:
        record, report = self.record, self.report
        self._data(walk)
        self._events(worked)
        self._fills(worked)
        self._days(worked)
        for name in ("earned", "exchange"):
            for ticker, value in getattr(worked, name).items():
                if number(record[name][ticker]) != value:
                    self.say(name, worked.dates[-1], value, record[name][ticker], symbol=ticker, field=name)
        # The first one is where it began: by day, on a day events, then fills, then the account, then the decision; words about orders last.
        place = {code: at for at, code in enumerate((*BOOKS[:7], *RULES[:5], *BOOKS[7:], *RULES[5:]))}
        report.problems.sort(key=lambda row: (row["code"] in LABELS, row["date"] or "", place[row["code"]]))
        report.compared_days, report.compared_fills = len(record["dates"]) - 1, len(record["fills"])
        report.compared_orders, report.fills = len(record["orders"]), len(record["fills"])
        report.blocked = sum(not order["filled"] for order in record["orders"])
        report.final_value = float(worked.value[-1])
        return report

    def _data(self, walk: _Walk) -> None:
        """The factors and reference prices of the data layer, from the closes and the events."""
        for ticker, stock in walk.stocks.items():
            market = stock.market
            for name, theirs, mine in (("factor", market.factors, stock.growth), ("reference", market.reference, stock.reference)):
                for day, value in zip(stock.days, theirs.tolist()):
                    own = mine.get(day)
                    if own is None or value != value:
                        if (own is None) != (value != value):
                            self.say("data", day, own, None if value != value else value, symbol=ticker, field=name)
                        continue
                    near = float(max(CENT, stock.tick(day, own))) if name == "reference" and stock.item.market != CN else 1e-9 * value
                    if abs(value - float(own)) > near:
                        self.say("data", day, own, value, symbol=ticker, field=name)

    def _events(self, worked: Worked) -> None:
        said = {(row["symbol"], row["ex_date"]): row for row in self.record["events"]}
        for mine in worked.events:
            row = said.pop((mine["symbol"], mine["ex_date"]), None)
            if row is None:
                self.say("event_missing", mine["date"], mine["dividend"] or mine["shares_after"], None, symbol=mine["symbol"], field=mine["ex_date"])
                continue
            for name in ("date", "shares_before", "shares_after", "dividend", "fraction_cash", "withheld", "due", "price_factor"):
                value, got = mine[name], row.get(name, 0)
                if name == "due" and not (mine["dividend"] or mine["fraction_cash"]):
                    continue                               # nothing is paid: any day is right
                if got != value if isinstance(value, (str, int)) else abs(number(got) - value) > (SAME if name == "price_factor" else ZERO):
                    self.say("event", mine["date"], value, got, symbol=mine["symbol"], field=name)
        for (ticker, ex_date), row in said.items():
            self.say("event_extra", row["date"], None, row["dividend"] or row["shares_after"], symbol=ticker, field=ex_date)

    def _fills(self, worked: Worked) -> None:
        name_of = lambda row: (row["date"], row["ticker"], row["side"])                               # noqa: E731
        said, order_of = self.record["fills"], {order["id"]: order for order in self.record["orders"]}
        mine, count = {name_of(row): row for row in worked.fills}, Counter(map(name_of, said))
        for row in said:
            own = mine.get(name_of(row))
            if own is None or count[name_of(row)] > 1 or own["decided"] != row["decided"]:
                self.say("extra_fill", row["date"], own and own["shares"], row["shares"], symbol=row["ticker"], field=row["side"], order=row["order"])
                continue
            for code, name, field_name in (("quantity", "shares", None), ("price", "price", None), ("costs", "spread_cost", "spread_cost"),
                                           ("costs", "impact_cost", "impact_cost"), ("dividend_tax", "dividend_tax", None), ("rate", "rate", None),
                                           ("exchange", "exchange", "fill")):
                if not _same_rate(row[name], own[name]) if code == "rate" else number(row[name]) != number(own[name]):
                    self.say(code, row["date"], own[name], row[name], symbol=row["ticker"], field=field_name, order=row["order"])
            for name in sorted({*row["fees"], *own["fees"]}):
                if number(row["fees"].get(name, 0)) != own["fees"].get(name, ZERO):
                    self.say("fees", row["date"], own["fees"].get(name, ZERO), row["fees"].get(name, 0), symbol=row["ticker"], field=name, order=row["order"])
            if order_of[row["order"]]["status"] == "not_sent":
                self.say("extra_fill", row["date"], None, row["shares"], symbol=row["ticker"], field=row["side"], order=row["order"])
        for name, own in mine.items():
            if not count[name]:
                self.say("missed_fill", own["date"], own["shares"], None, symbol=own["ticker"], field=own["side"])
        if len(said) == len(mine) == len(count):
            turned = next((row for row, own in zip(said, worked.fills) if name_of(row) != name_of(own)), None)
            if turned is not None:
                self.say("sequence", turned["date"], None, turned["shares"], symbol=turned["ticker"], order=turned["order"])

    def _days(self, worked: Worked) -> None:
        record, place = self.record, {day: at for at, day in enumerate(self.record["dates"])}
        for day in sorted(place.keys() ^ set(worked.dates)):
            self.say("sessions", day, day in worked.dates, day in place)
        for at, day in enumerate(worked.dates):
            if day not in place:
                continue
            there = place[day]
            for code, mine, said in (("cash", worked.cash, record["cash"]), ("receivable", worked.owed, record["owed"]), ("total", worked.value, record["value"])):
                away = abs(number(said[there]) - mine[at])
                if code == "total":
                    self.report.max_difference = max(self.report.max_difference, float(away))
                if away:
                    self.say(code, day, mine[at], said[there])
            for currency, rows in worked.rates.items():
                got = record["rates"].get(currency)
                if got is None or not _same_rate(got[there], rows[at]):
                    self.say("rate", day, rows[at], None if got is None else got[there], field=currency)
        for ticker in worked.held:
            held, marks, said, shown = worked.held[ticker], worked.marks[ticker], record["held"][ticker], record["marks"][ticker]
            for at, day in enumerate(worked.dates):
                there = place.get(day)
                if there is None:
                    continue
                if held[at] != said[there]:
                    self.say("shares", day, held[at], said[there], symbol=ticker)
                mark, got = marks[at], shown[there]
                if (mark is None) != (got is None) or mark is not None and abs(float(mark) - got) > 1e-9 * got:
                    self.say("mark", day, mark, got, symbol=ticker)

    def _decisions(self, worked: Worked) -> None:
        days, rows = set(worked.dates), self.record["decisions"]
        for row in rows:
            if row["date"] not in days:
                self.say("decision_day", row["date"], False, True)
        for mine, row in zip(worked.decisions, (row for row in rows if row["date"] in days)):
            day = row["date"]
            if number(row["value"]) != mine["value"]:
                self.say("total", day, mine["value"], row["value"])
            for ticker in sorted({*mine["target"], *row["target"]}):
                if mine["target"].get(ticker) != row["target"].get(ticker):
                    self.say("target", day, mine["target"].get(ticker), row["target"].get(ticker), symbol=ticker)
            if sorted(mine["left_alone"]) != sorted(row["left_alone"]):
                self.say("left_alone", day, len(mine["left_alone"]), len(row["left_alone"]))

    def _orders(self, worked: Worked) -> None:
        name_of = lambda order: (order["decided"], order["ticker"], order["side"], order["status"] == "not_sent")                   # noqa: E731
        said = {name_of(row): row for row in self.record["orders"]}
        for mine in worked.orders:
            never = mine.status == "not_sent"
            row = said.pop((mine.decided, mine.ticker, mine.side, never), None)
            if row is None:
                # A stock whose target became 0 is sold: whether it is also listed as too dear is a matter of words.
                if not never or not worked.held[mine.ticker][worked.dates.index(mine.decided)]:
                    self.say("status" if never else "order", mine.decided, mine.shares, None, symbol=mine.ticker, field=mine.side)
                continue
            more = dict(symbol=mine.ticker, order=row["id"])
            if row["shares"] != mine.shares:
                self.say("status" if never else "order", mine.decided, mine.shares, row["shares"], field=mine.side, **more)
            if row["status"] != mine.status:
                self.say("status", mine.decided, mine.status, row["status"], **more)
            for own, tried in zip([*mine.tries, *[None] * len(row["tries"])], [*row["tries"], *[None] * len(mine.tries)]):
                if own is None and tried is None:
                    break
                alike = own is not None and tried is not None and (own["date"], own["reason"], own["left"]) == (tried["date"], tried["reason"], tried["left"]) and \
                    all(abs(number(tried.get(name, own[name])) - own[name]) <= CENT for name in ("lot", "share") if name in own)
                if not alike:
                    self.say("wrong_reason", (own or tried)["date"], own and own["reason"], tried and tried["reason"], **more)
                    break
        for (decided, ticker, side, never), row in said.items():
            self.say("status" if never else "order", decided, None, row["shares"], symbol=ticker, field=side, order=row["id"])


def _same_rate(one: Any, other: Decimal) -> bool:
    """A record has rates as floats; the money that was made with them is compared to the cent anyhow."""
    return abs(float(one) - float(other)) <= 1e-12 * abs(float(other))


def _plain(value: Any) -> Any:
    return float(value) if isinstance(value, Decimal) else value
