"""The referee: works a finished run out a second time and names every difference.

``check(record, market)`` walks the sessions of a RunRecord (contracts.py) with the traded bars and corporate actions of the caller,
never with anything the run says about them. What it takes from the record are the orders: what was sent, when, and how the strategy
moved it. Everything that follows from them it finds itself: reference prices, limits, lots, ticks, which order fills when, at what
price and for how many shares, fees, dividends, bonus and rights shares, the holding-period tax, interest, and the account of every
day. It looks both ways: every fill in the record must be allowed, and every order that a bar should have filled must have been
filled, or have a reason that the bar confirms. For a run of written rules ``referee_signals.py`` also derives the orders again.

It shares no code with the engine and the broker: this file, referee_rules.py and referee_signals.py import the standard library,
numpy, each other and the types of contracts.py (a test reads their import lines). The rounding helpers of contracts.py are not used,
because the engine uses them.

Order of a session T after P (AMENDMENTS.md, accounting 4.1): interest on the cash at P's close; corporate actions with an ex-date in
(P, T], also when T is a halt; at the open all sales, then all purchases; then what the bar reaches later (a stop before a target);
money that is due becomes cash; the account is valued.

A problem is ``{date, code, symbol, order_id, field, expected, got}``. The codes are in BOOKS (the account does not add up) and RULES
(a fill or a missing fill that the market's rules do not give). What it cannot decide is listed in ``unchecked`` with the reason, never
passed over: a report with entries there is not a clean one.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from datetime import date
from decimal import ROUND_HALF_EVEN, Context, Decimal, localcontext
from functools import lru_cache
from typing import Any, Dict, Iterable, List, Mapping, NamedTuple, Optional, Sequence, Set, Tuple, Union

from backtesting.analyzer import referee_signals
from backtesting.analyzer.referee_rules import (
    CENT, CN, CURRENCIES, FREE_DAYS, HK, LIMITS, ONE, SAME, ZERO, CashRates, Fees, Lots, cash_rate, down, flat_tax_rate,
    grown, half_up, holding_tax_rate, in_force, in_list, limit_class, listing, lots_of, number, sold_same_day, tick_of, up, with_exchange,
)
from backtesting.contracts import CorporateAction, MarketData, RecordError, RunRecord, validate_record

#: The account does not add up.
BOOKS = ("record", "config", "data", "sessions", "interest", "event_missing", "event_extra", "event", "fees", "dividend_tax", "shares", "mark",
         "cash", "receivable", "total", "end_valuation", "final_value", "end_mark", "stale")
#: A fill that the market's rules do not allow, or one that they give and the run does not have.
RULES = ("halt", "too_early", "dead_order", "side", "outside_day", "beyond_limit", "limit_closed", "t_plus_one", "lot", "tick", "volume",
         "oversold", "overspent", "price", "basis", "quantity", "not_reached", "phase", "sequence", "fill_reason", "ambiguous", "missed_fill",
         "wrong_reason", "status", "order_level", "order_quantity", "trailing", "attached", *referee_signals.CODES)

VOLUME_SHARE = Decimal("0.10")       # all fills of one stock in one bar together
HALF_CENT = Decimal("0.005")
MONEY = Decimal("0.02")              # cash and totals may differ by this much, or by 1e-9 of the net value
LEVEL = Decimal("0.0001")            # an exit's level may have been rounded to four places

EXITS = ("stop", "trailing", "target")
STOPS = ("stop", "trailing")
AT_MARKET = ("market", "hold", "reinvest")               # filled at the open, whatever it is
MICRO = Decimal("0.000001")          # the rates of the cost by size have six decimals
SLACK = MICRO                        # and its amounts may differ by this part of the order, and a cent
#: Reasons that mean the same to a reader; the run may give either.
_ALIKE = ({"volume_cap", "limit_queue", "below_min_lot"}, {"insufficient_cash", "below_min_lot", "lot_unaffordable"},
          {"lot_rounding", "below_min_lot", "odd_lot"}, {"no_position", "position_closed", "odd_lot"})
#: What a bar or the account can say against an order. Every other reason in a record is a word of the engine's and is not judged.
_REASONS = {"limit_up", "limit_down", "limit_queue", "volume_cap", "suspended", "t_plus_one", "insufficient_cash", "below_min_lot",
            "lot_unaffordable", "lot_rounding", "odd_lot", "price_not_reached", "no_position", "position_closed"}


@dataclass
class RefereeReport:
    """``ok``: no problem found. ``clean``: and nothing was left unchecked."""

    compared_days: int = 0
    compared_fills: int = 0
    fills: int = 0                               # of them real ones, without the end valuation
    compared_orders: int = 0
    blocked: int = 0                             # purchases and sales that the bars did not let through at all
    max_difference: float = 0.0                  # largest difference of a day's net value
    signals: Optional[int] = None                # days on which the orders were derived again from the rules; None: not a rule run
    problems: List[Dict[str, Any]] = field(default_factory=list)
    unchecked: List[Dict[str, Any]] = field(default_factory=list)
    interest: float = 0.0                        # as the referee works it out
    final_value: Optional[float] = None

    @property
    def ok(self) -> bool:
        return not self.problems

    @property
    def clean(self) -> bool:
        return self.ok and not self.unchecked

    def of(self, codes: Iterable[str]) -> List[Dict[str, Any]]:
        wanted = set(codes)
        return [problem for problem in self.problems if problem["code"] in wanted]

    def to_dict(self) -> Dict[str, Any]:
        return {"ok": self.ok, **{name: getattr(self, name) for name in self.__dataclass_fields__}}


def check(record: RunRecord, market: Union[MarketData, Mapping[str, MarketData]], *, config: Optional[Mapping[str, Any]] = None,
          capital: Optional[float] = None, schedule: Optional[Mapping[str, Any]] = None, cash_rates: CashRates = None,
          spec: Optional[Mapping[str, Any]] = None) -> RefereeReport:
    """The report on one run.

    market       the caller's own data: one MarketData, or {symbol as in the record: MarketData} for several stocks
    config       the account settings the caller asked for; the record must say the same. None: the record's own are used
    capital      the same for the starting money
    schedule     a fee table instead of broker/fee_schedules.json (the examples without fees)
    cash_rates   {currency: [(from, yearly rate)]} or a function (currency, day) instead of broker/cash_rates.json
    spec         the rules the caller asked for; None: those in the record's parameters, when it is a run of rules"""
    with localcontext(Context(prec=34, rounding=ROUND_HALF_EVEN)):
        return _Referee(record, market, config, capital, schedule, cash_rates, spec).run()


# ------------------------------------------------------------------ #
#  One stock's data
# ------------------------------------------------------------------ #

class Bar(NamedTuple):
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    volume: Decimal


class DayLimits(NamedTuple):
    """The day's limit prices as traded, and whether the whole day stood at one of them."""
    up: Decimal
    down: Decimal
    shut_up: bool                                # nothing could be bought
    shut_down: bool                              # nothing could be sold


def _day_texts(index: Any) -> List[str]:
    return index.strftime("%Y-%m-%d").tolist()


def _factor_of(action: CorporateAction, close: Decimal) -> Decimal:
    """What the event leaves of the previous close for a holder: what he is paid is taken out."""
    rights = number(action.rights_ratio)
    worth = close - number(action.cash) + rights * number(action.rights_price)
    if action.spun_part is not None:             # the shares of a new company: by their part of both, not by their price
        worth = (worth + number(action.spun)) * (ONE - number(action.spun_part))
    return worth / (ONE + number(action.share_ratio) + rights) / close


def _official(action: CorporateAction, close: Decimal) -> Decimal:
    """The exchange's reference price, from which the limits are counted: its own figure where a source has it. It is another one when some
    shares get nothing (a company's own ones), and far away when creditors get the new shares."""
    return close * (number(action.reference_factor) if action.reference_factor is not None else _factor_of(action, close))


@lru_cache(maxsize=256)
def _weekdays(first: str, until: str) -> int:
    """How many there are from ``first`` on, before ``until``: the same two days are asked for on every bar of a stock."""
    start, end = date.fromisoformat(first), date.fromisoformat(until)
    return sum((start.toordinal() + step - 1) % 7 < 5 for step in range((end - start).days))


class _Stock:
    """Bars, events, sessions and rules of one symbol, in the prices of the run's mode."""

    def __init__(self, symbol: str, market: MarketData, mode: str, config: Mapping[str, Any], schedule: Any):
        self.symbol, self.market, self.mode, self.config = symbol, market, mode, config
        facts, self.item = market.facts, listing(market.ticker, config.get("market") or "auto")
        self.fees = Fees(self.item, config, schedule, facts.stamp_exempt)
        self.lots = Lots(config["lot_size"], config["lot_size"]) if config.get("lot_size") else lots_of(self.item, facts.lot)
        self.locked = False
        self.limit_class = limit_class(self.item, facts.limit_class)
        self.unsure_tick = self.item.market == HK and bool(facts.stamp_exempt) and not (in_list(self.item, "hk_etf") or in_list(self.item, "hk_reit"))
        self.listed = facts.listed or market.listed
        self.actions = sorted(market.actions, key=lambda action: action.ex_date)
        self.sessions = _day_texts(market.sessions)
        self.open_days = {day: at for at, day in enumerate(self.sessions)}
        self.days = _day_texts(market.raw.index)
        rows = zip(*(market.raw[name].tolist() for name in ("open", "high", "low", "close", "volume")))
        self.raw = {day: Bar(*(ZERO if value != value else number(value) for value in row)) for day, row in zip(self.days, rows)}
        self.place = {day: at for at, day in enumerate(self.days)}
        self._limits: Dict[str, Tuple[Optional[DayLimits], bool]] = {}
        self._usual: Dict[str, Optional[Tuple[Decimal, Decimal]]] = {}
        amounts = market.raw["amount"].tolist() if "amount" in market.raw else [0] * len(self.days)
        self.turnover = {day: number(amount) if amount > 0 else self.raw[day].close * self.raw[day].volume for day, amount in zip(self.days, amounts)}
        self._restate()

    def _restate(self) -> None:
        """F, S and the exchange's reference price of every bar, each event taking what the one before it left as its previous close."""
        self.growth, self.shares, self.reference = {}, {}, {}
        growth, shares, before, official, waiting = ONE, ONE, None, None, list(self.actions)
        for day in self.days:
            stepped = False
            while waiting and waiting[0].ex_date <= day:
                action = waiting.pop(0)
                if before is not None:
                    factor, official = _factor_of(action, before), _official(action, official)
                    before, growth, shares, stepped = before * factor, growth / factor, shares * (ONE + number(action.share_ratio)), True
            self.growth[day], self.shares[day] = growth, shares
            if before is not None:
                # Two prices this close are one: 29.81449998 between 29.814 and 29.815 is the half.
                self.reference[day] = half_up(official * (ONE + SAME), self.tick(day, official)) if stepped else before
            before = official = self.raw[day].close
        anchor = [number(value) for value in self.market.qfq_anchor] if self.mode == "qfq" else [ONE, ONE]
        self.scale = {day: self.growth[day] / anchor[0] if self.mode in ("qfq", "hfq") else ONE for day in self.days}
        self.spread = {day: self.shares[day] / anchor[1] if self.mode in ("qfq", "hfq") else ONE for day in self.days}

    def begin(self, day: str) -> None:
        """``locked``: shares bought in this session cannot be sold in it."""
        self.locked = bool(self.config.get("enforce_t_plus_one", True)) and not sold_same_day(self.item, day, self.market.facts.same_day_resale)

    def tick(self, day: str, price: Decimal) -> Decimal:
        return tick_of(self.item, day, price)

    def usual(self, day: str) -> Optional[Tuple[Decimal, Decimal]]:
        """(typical move, middle turnover) of the 20 traded days before ``day``; None with fewer than five, or when they are a month old."""
        if day not in self._usual:
            end = next((at for at in range(self.place.get(day, len(self.days)) - 1, -1, -1) if self.days[at] < day), -1) + 1
            days = [one for one in self.days[max(end - 20, 1):end] if self.turnover[one] > 0]
            if len(days) < 5 or (date.fromisoformat(day) - date.fromisoformat(days[-1])).days > 30:
                self._usual[day] = None
            else:
                moves = [self.raw[one].close / self.reference[one] - ONE for one in days]
                ranked = sorted(self.turnover[one] for one in days)
                middle = (ranked[(len(days) - 1) // 2] + ranked[len(days) // 2]) / 2
                self._usual[day] = half_up((sum(move * move for move in moves) / len(days)).sqrt(), MICRO), middle
        return self._usual[day]

    def bar(self, day: str) -> Optional[Bar]:
        """The day's bar in the prices of the run; None on a halt."""
        raw = self.raw.get(day)
        if raw is None or self.mode in ("real", ""):
            return raw
        scale = self.scale[day]
        return Bar(raw.open * scale, raw.high * scale, raw.low * scale, raw.close * scale, raw.volume / self.spread[day])

    def limits(self, day: str) -> Optional[DayLimits]:
        """The daily price limits, from the reference price. None without one: another market, the first bar, a new share, or a
        bar that traded beyond them (``doubted``)."""
        return self._day_limits(day)[0]

    def doubted(self, day: str) -> Optional[DayLimits]:
        """The limits of a day whose bar traded beyond them: the stock had other ones or none on that day, for a reason that its
        code and the known events do not show."""
        found, beyond = self._day_limits(day)
        return self._work_out_limits(day) if beyond and found is None else None

    def _day_limits(self, day: str) -> Tuple[Optional[DayLimits], bool]:
        if day not in self._limits:
            found = self._work_out_limits(day)
            beyond = found is not None and (self.raw[day].high > found.up or self.raw[day].low < found.down)
            self._limits[day] = (None if beyond else found, beyond)
        return self._limits[day]

    def _work_out_limits(self, day: str) -> Optional[DayLimits]:
        before, rows = self.reference.get(day), LIMITS.get(self.limit_class)
        if before is None or rows is None or self.item.market != CN or not self.config.get("enforce_price_limits", True):
            return None
        free = FREE_DAYS.get(self.limit_class)
        if free and self.listed and self._trading_day(day) <= in_force(free, self.listed):
            return None
        share, tick, raw = in_force(rows, day), self.tick(day, before), self.raw[day]
        if share is None:
            return None
        # Half up to the tick, but at least one tick away from the reference and never below one tick.
        high, low = max(half_up(before * (ONE + share), tick), before + tick), min(half_up(before * (ONE - share), tick), before - tick)
        low = max(low, tick)
        shut_up, shut_down = raw.open >= high and raw.low >= high, raw.open <= low and raw.high <= low
        if self.limit_class == "main" and self.market.facts.limit_class is None and raw.high == raw.low and day >= LIMITS["st"][0][0]:
            # Nobody says whether it was an ST share that day. One price all day, and that one the limit of an ST share: it was.
            narrow = in_force(LIMITS["st"], day)
            shut_up = shut_up or raw.close == max(half_up(before * (ONE + narrow), tick), before + tick)
            shut_down = shut_down or raw.close == max(min(half_up(before * (ONE - narrow), tick), before - tick), tick)
        blocks = self.config.get("block_one_word_limit", True)
        return DayLimits(high, low, shut_up and blocks, shut_down and blocks)

    def _trading_day(self, day: str) -> int:
        """1 on the first day of trading. Sessions before the loaded ones are counted as weekdays."""
        first = self.sessions[0]
        if self.listed >= first:
            return sum(self.listed <= other <= day for other in self.sessions[:self.open_days[day] + 1])
        return _weekdays(self.listed, first) + self.open_days[day] + 1


# ------------------------------------------------------------------ #
#  What is held, and what is working
# ------------------------------------------------------------------ #

class TaxLot:
    """Shares bought on one day, and what each of them has been paid since."""
    __slots__ = ("bought", "shares", "paid")

    def __init__(self, bought: str, shares: int):
        self.bought, self.shares = bought, shares
        self.paid: List[Tuple[Decimal, str]] = []          # (per share, record date)


class Holding:
    __slots__ = ("shares", "mark", "lots", "today", "used", "sides", "flat", "closed", "entry", "carry")

    def __init__(self) -> None:
        self.shares, self.mark = 0, ZERO
        self.lots: List[TaxLot] = []
        self.today = 0                                     # bought in this session
        self.used = ZERO                                   # of the day's volume
        self.sides = {"buy": 0, "sell": 0}                 # the shares of it that were bought and sold
        self.flat = True                                   # nothing was held at the open, once the sales there had filled
        self.closed = False                                # the last share was sold in this session
        self.entry: Optional[str] = None                   # day of the purchase that opened the position
        self.carry = ZERO                                  # dividend money still to be reinvested


class Work:
    """One order while it works."""

    def __init__(self, row: Mapping[str, Any], place: int):
        self.row, self.place, self.id, self.symbol = row, place, row["id"], row["symbol"]
        self.side, self.type = row["side"], row["type"]
        self.left: Optional[int] = row["quantity"]         # shares still to fill; None: the whole position
        self.level = None if row["level"] is None else number(row["level"])
        self.filled, self.waited = 0, 0
        self.ended: Optional[Set[str]] = None              # why it no longer works
        self.why: Set[str] = set()                         # every reason a bar gave for not filling it in full
        self.triggered = False                             # a stop that was reached and could not sell everything
        self.sold_out = False                              # it sold the last share there was
        self.unsure = False                                # adjusted prices: a bar may have ended it or not
        self.entry_phase: Optional[str] = None             # on the day of the purchase it protects: how that filled
        self.entry_price = ZERO                            # and at which price
        self.peak: Optional[Decimal] = None                # trailing: the highest price since the purchase
        self.seen = (row["level"], row["quantity"], 0)     # what the record last said it was, and how much had been filled then
        self.changes: Dict[str, List[Mapping[str, Any]]] = {}
        for change in row["changes"]:
            self.changes.setdefault(change["date"], []).append(change)

    @property
    def alive(self) -> bool:
        return self.ended is None

    @property
    def works(self) -> bool:
        """Something is left that it could do in this session."""
        return self.ended is None and not self.sold_out and self.left != 0

    @property
    def begun(self) -> bool:
        """A hold that owns a part of what it wants."""
        return self.type == "hold" and self.filled > 0

    @property
    def exit(self) -> bool:
        """A stop, a target or a trailing line that waits for its price; once a stop was reached it is a market sale."""
        return self.type in EXITS and not self.triggered

    @property
    def dated(self) -> bool:
        return self.row["not_before"] is not None

    def end(self, *reasons: str) -> None:
        self.ended = set(reasons)


class Attempt(NamedTuple):
    """What a bar gives an order at this moment."""
    phase: Optional[str]                                   # open, inside; None: the bar does not reach it
    quantity: int                                          # 0: nothing fills
    basis: Tuple[Decimal, ...] = ()                        # the first is the rule; the others are read the same
    price: Tuple[Decimal, ...] = ()
    why: frozenset = frozenset()                           # why nothing or not everything fills


class _Referee:
    def __init__(self, record, market, config, capital, schedule, cash_rates, spec):
        self.record, self.given, self.asked_capital = record, config, capital
        self.schedule, self.cash_rates, self.spec = schedule, cash_rates, spec
        self.markets = {record["symbol"]: market} if isinstance(market, MarketData) else dict(market)
        self.report, self.edge = RefereeReport(), ZERO
        self._said: Set[Tuple] = set()

    # -- the report ------------------------------------------------------

    def problem(self, code: str, day: Optional[str], expected: Any = None, got: Any = None, *, symbol: Optional[str] = None,
                order: Optional[str] = None, field: Optional[str] = None, once: bool = False) -> None:
        """``once``: a fault that repeats every day is said for its first day only."""
        key = (code, symbol, order, field)
        if once and key in self._said:
            return
        self._said.add(key)
        self.report.problems.append({"date": day, "code": code, "symbol": symbol, "order_id": order, "field": field,
                                     "expected": _plain(expected), "got": _plain(got)})

    def cannot(self, code: str, day: Optional[str], *, symbol: Optional[str] = None, order: Optional[str] = None) -> None:
        if (code, symbol, order) not in self._said:
            self._said.add((code, symbol, order))
            self.report.unchecked.append({"date": day, "code": code, "symbol": symbol, "order_id": order})

    # -- the walk ----------------------------------------------------------

    def run(self) -> RefereeReport:
        try:
            validate_record(self.record)
        except RecordError as wrong:
            self.problem("record", None, wrong.reason, None, field=wrong.path)
            return self.report
        if not self._settings():
            return self.report
        record, report = self.record, self.report
        self.cash, self.owed = number(record["capital"]), []
        self.held = {symbol: Holding() for symbol in self.stocks}
        self.works = {row["id"]: Work(row, place) for place, row in enumerate(record["orders"])}
        self.children: Dict[str, List[Work]] = {}
        for work in self.works.values():
            if work.row["attached_to"] is not None:
                self.children.setdefault(work.row["attached_to"], []).append(work)
        self.working: List[Work] = []
        self.starting: Dict[str, List[Work]] = {}
        for work in self.works.values():
            self.starting.setdefault(work.row["decided_on"], []).append(work)
        self.halts: Dict[str, List[str]] = {}
        self.closes: List[referee_signals.Close] = []
        self.replaced = self._replaced_on()
        self.taking: List[Tuple[str, Set[str], int]] = []
        self.gave_up: Set[str] = set()                     # stocks of which a triggered stop sold no more for too long, in this session
        fills: Dict[str, List[Mapping[str, Any]]] = {}
        for fill in record["fills"]:
            fills.setdefault(fill["date"], []).append(fill)
        self.filled_on: Dict[str, List[str]] = {}
        for fill in record["fills"]:
            self.filled_on.setdefault(fill["order_id"], []).append(fill["date"])
        rows = {row["date"]: row for row in record["equity"]}
        credited = Counter()
        for day, amount in record["interest"]:
            credited[day] += number(amount)
        self.away = {"cash": ZERO, "receivable": ZERO, "total": ZERO}

        before = record["base_date"]
        self.sent_on = set(self.starting) - {before, *record["dates"]}
        for day in sorted(self.sent_on):
            self.problem("too_early", day, "a session of the run", day, order=self.starting[day][0].id, field="decided_on")
        if before is not None:
            for symbol, stock in self.stocks.items():
                self.held[symbol].mark = self._last_close(stock, before)
            self.day = before
            self._account(before, rows[before])
            self._after_close(before)
        for day in record["dates"]:
            self.day = day
            for holding in self.held.values():
                holding.today, holding.used, holding.sides = 0, ZERO, {"buy": 0, "sell": 0}
            self._interest(before, day, credited.get(day, ZERO))
            self._events(before, day)
            self._match(before, day, [fill for fill in fills.get(day, []) if fill["phase"] != "end"])
            self._due(day)
            self._account(day, rows[day])
            self._after_close(day)
            before = day
        self._finish(before, [fill for fill in record["fills"] if fill["phase"] == "end"])
        self._statuses()
        report.compared_days, report.compared_fills = len(record["dates"]), len(record["fills"])
        report.compared_orders, report.fills = len(record["orders"]), sum(fill["phase"] != "end" for fill in record["fills"])
        self._signals()
        return report

    def _settings(self) -> bool:
        """The settings are those asked for, and the data layer's factors are right. False: nothing can be compared."""
        record, config = self.record, self.record["config"]
        if self.given is not None:
            for name in sorted(set(self.given) | set(config)):
                if name in self.given and self.given[name] != config.get(name):
                    self.problem("config", None, self.given[name], config.get(name), field=name)
            config = self.given
        if self.asked_capital is not None and self.asked_capital != record["capital"]:
            self.problem("config", None, self.asked_capital, record["capital"], field="capital")
        self.config, self.model = config, config.get("cost_model") or "fixed"
        symbols = {row["symbol"] for name in ("orders", "fills", "events") for row in record[name]} | {record["symbol"]}
        missing = sorted(symbols - set(self.markets))
        if missing:
            self.problem("data", None, sorted(self.markets), missing, field="symbols")
            return False
        self.mode = record["price_mode"]
        self.stocks = {symbol: _Stock(symbol, market, self.mode, config, self.schedule) for symbol, market in self.markets.items()}
        primary = self.stocks[record["symbol"]]
        if with_exchange(primary.market.ticker) != with_exchange(record["ticker"]):
            self.problem("data", None, primary.market.ticker, record["ticker"], field="ticker")
        for symbol, stock in self.stocks.items():
            self._compare_data(symbol, stock)
        self._sessions(primary)
        self.currency = CURRENCIES[primary.item.market]
        if len({stock.item.market for stock in self.stocks.values()}) > 1:
            self.cannot("currencies", None)                # one account in one currency is all a record can hold
        return True

    def _compare_data(self, symbol: str, stock: _Stock) -> None:
        for name, theirs, ours in (("factor", stock.market.factors, stock.growth), ("share_factor", stock.market.share_factors, stock.shares),
                                   ("reference", stock.market.reference, stock.reference)):
            for day, value in zip(stock.days, theirs.tolist()):
                mine = ours.get(day)
                if mine is None or value != value:
                    if (mine is None) != (value != value):
                        self.problem("data", day, mine, None if value != value else value, symbol=symbol, field=name, once=True)
                    continue
                # Outside the mainland nothing is worked out from the reference price: its last digit is not laid down.
                near = max(CENT, stock.tick(day, mine)) if name == "reference" and stock.item.market != CN else SAME * mine
                if abs(number(value) - mine) > near:
                    self.problem("data", day, mine, value, symbol=symbol, field=name, once=True)

    def _sessions(self, primary: _Stock) -> None:
        record = self.record
        dates, base = record["dates"], record["base_date"]
        if not dates:
            return
        first = base if base is not None else dates[0]
        expected = sorted({day for stock in self.stocks.values() for day in stock.sessions if first <= day <= dates[-1] and day != base})
        if expected != dates:
            lacking, extra = sorted(set(expected) - set(dates)), sorted(set(dates) - set(expected))
            self.problem("sessions", (lacking + extra)[0], lacking[:3] or None, extra[:3] or None)
        if base is not None and base not in primary.raw:
            # After a halt the run begins at the last session before its start, on which nothing was traded: decided on the last bar there is.
            between = [day for day in primary.sessions if base < day < dates[0]]
            if between or not any(day < base for day in primary.days):
                self.problem("sessions", base, "a day with a bar, or the last session of a halt", base, field="base_date")
        strange = [day for day in record["bar_dates"] if day not in primary.raw]
        if strange:
            self.problem("sessions", strange[0], "a day with a bar", strange[0], field="bar_dates")

    def _last_close(self, stock: _Stock, day: str) -> Decimal:
        known = [other for other in stock.days if other <= day]
        return stock.bar(known[-1]).close if known else ZERO

    def _replaced_on(self) -> Dict[str, str]:
        """{order: the day on which the next one of its kind was sent}."""
        out, later = {}, {}
        for row in reversed(self.record["orders"]):
            key = (row["symbol"], row["type"])
            if key in later:
                out[row["id"]] = later[key]
            later[key] = row["decided_on"]
        return out

    # -- interest and corporate actions -------------------------------------

    def _interest(self, before: Optional[str], day: str, credited: Decimal) -> None:
        if before is None:
            due = ZERO
        else:
            rate = cash_rate(self.config.get("cash_rate"), self.currency, before, self.cash_rates)
            if rate is None:
                self.cannot("cash_rates", day)
                self.cash += credited
                self.report.interest += float(credited)
                return
            due = self.cash * rate * (date.fromisoformat(day) - date.fromisoformat(before)).days / 365
        if abs(due - credited) > max(Decimal("1e-5"), abs(self.cash) * Decimal("1e-11"), abs(due) * SAME):
            self.problem("interest", day, due, credited)
        self.cash += due
        self.report.interest += float(due)

    def _events(self, before: Optional[str], day: str) -> None:
        said = {(row["symbol"], row["ex_date"]): row for row in self.record["events"] if row["date"] == day}
        for symbol, stock in self.stocks.items():
            if self.mode != "real":
                break
            if day not in stock.open_days:
                continue                                   # its own market was closed: booked in its next session
            begin = self._last_open(stock, before)
            due = [action for action in stock.actions if begin is not None and begin < action.ex_date <= day]
            for action in due:
                self._event(stock, action, day, said.pop((symbol, action.ex_date), None))
            for work in self.working:
                if due and work.symbol == symbol and work.alive:
                    self._compare_change(work, day)
        for (symbol, ex_date), row in said.items():
            # Without a base day the first session may list the events of its own day; nothing was held then.
            if not (before is None and ex_date == day and not row["shares_before"] and not row["dividend"]):
                self.problem("event_extra", day, None, ex_date, symbol=symbol)

    def _last_open(self, stock: _Stock, before: Optional[str]) -> Optional[str]:
        """The last session of the stock's own market up to ``before``. On the base day the account began in the prices of its last bar: what
        happened in a halt since is booked in the session after it."""
        if before is not None and before == self.record["base_date"] and stock.symbol == self.record["symbol"]:
            return max((day for day in stock.days if day <= before), default=before)
        if before is None or before in stock.open_days:
            return before
        earlier = [day for day in stock.sessions if day <= before]
        return earlier[-1] if earlier else None

    def _event(self, stock: _Stock, action: CorporateAction, day: str, row: Optional[Mapping[str, Any]]) -> None:
        holding, ratio = self.held[stock.symbol], number(action.share_ratio)
        shares, close = holding.shares, holding.mark
        factor = _factor_of(action, close)
        after = close * factor
        dividend = half_up(shares * number(action.cash))
        whole, part = grown(shares, ratio)
        fraction = half_up(part * after)
        due = max(action.pay_date or action.ex_date, action.ex_date)
        price = number(action.rights_price)
        offered, _ = grown(shares, number(action.rights_ratio) - ONE) if action.rights_ratio else (0, ZERO)
        taken = min(offered, int(max(down(self.cash, price), ZERO) / price)) \
            if offered and self.config.get("rights", "subscribe") == "subscribe" else 0
        lost = half_up((offered - taken) * (after - price)) if offered else ZERO
        self.cash -= taken * price
        for amount in (dividend - half_up(dividend * self._withheld(stock, action)), fraction):
            if amount:
                self.owed.append((due, amount, stock.symbol))
        self._grow_lots(stock, holding, action, whole, taken, day)
        holding.shares, holding.mark = whole + taken, after
        if shares and not holding.shares:                  # a reverse split made a fraction of the last share
            self._position_gone(stock.symbol)
        for work in self.working:
            if work.symbol == stock.symbol and work.alive:
                self._rebase(work, stock, factor, ratio, shares, holding.shares)
                if work.alive and work.exit and shares and not holding.shares:
                    work.end("position_closed", "no_position")
        expected = {"price_factor": factor, "shares_before": shares, "shares_after": holding.shares, "dividend": dividend,
                    "fraction_cash": fraction, "due": due, "rights_offered": offered, "rights_taken": taken, "rights_paid": taken * price,
                    "value_lost": lost, "cash_per_share": number(action.cash), "share_ratio": ratio}
        if row is None:
            self.problem("event_missing", day, {name: _plain(expected[name]) for name in ("dividend", "shares_after")}, None,
                         symbol=stock.symbol, field=action.ex_date)
            return
        for name, value in expected.items():
            got, near = row[name], SAME if name in ("price_factor", "cash_per_share", "share_ratio") else HALF_CENT
            if name == "due" and not (dividend or fraction):
                continue                                   # nothing is paid: any day is right
            if name == "value_lost" and value < 0 and got == 0:
                continue                                   # rights dearer than the share: letting them lapse loses nothing
            wrong = got != value if isinstance(value, (str, int)) else abs(number(got) - value) > near
            if wrong:
                self.problem("event", day, value, got, symbol=stock.symbol, field=name)

    def _grow_lots(self, stock: _Stock, holding: Holding, action: CorporateAction, whole: int, taken: int, day: str) -> None:
        """Old shares keep their day of purchase and are owed the dividend; bonus and rights shares are lots of their own."""
        if action.cash and not self._withheld(stock, action):      # (what was taxed when it was paid is not taxed again)
            for lot in holding.lots:
                lot.paid.append((number(action.cash), self._recorded(stock, action)))
        extra = whole - holding.shares
        if extra < 0:                                      # fewer shares after a reverse split: every lot shrinks alike
            if len(holding.lots) > 1 and self._taxed(stock):
                self.cannot("reverse_split_lots", day, symbol=stock.symbol)
            keep, rest = number(action.share_ratio) + ONE, whole
            for lot in holding.lots:
                shares = min(grown(lot.shares, number(action.share_ratio))[0], rest)
                lot.shares, rest, lot.paid = shares, rest - shares, [(paid / keep, recorded) for paid, recorded in lot.paid]
            if holding.lots:
                holding.lots[-1].shares += rest
        for shares in (extra, taken):
            if shares > 0:
                holding.lots.append(TaxLot(action.ex_date, shares))

    def _rebase(self, work: Work, stock: _Stock, factor: Decimal, ratio: Decimal, before: int, after: int) -> None:
        """An order that works over an ex-date: its level moves with the price, its shares with the shares."""
        if work.level is not None:
            work.level *= factor
        if work.peak is not None:
            work.peak *= factor
        if work.left is None or not ratio and work.side == "buy":
            return
        if work.side == "buy":
            work.left = grown(work.left, ratio)[0]
        elif work.left >= before:
            work.left = after
        else:
            work.left = stock.lots.after_event(grown(work.left, ratio)[0], after)
        if not work.left and work.side == "sell":          # what the event left of it is no quantity that can be sold
            work.end(*(("below_min_lot", "odd_lot") if after else ("position_closed", "no_position")))

    def _compare_change(self, work: Work, day: str) -> None:
        """What the record says the order became over the events of this session."""
        told = [change for change in work.changes.get(day, []) if change["cause"] == "event"]
        level, quantity, filled = (told[-1]["level"], told[-1]["quantity"], work.filled) if told else work.seen
        if work.level is not None and (level is None or abs(number(level) - work.level) > max(LEVEL, SAME * work.level)):
            self.problem("order_level", day, work.level, level, symbol=work.symbol, order=work.id)
        left = self.held[work.symbol].shares if work.left is None else work.left
        # Nothing told: the quantity is what it was when it was last told, less what was filled since.
        if quantity is not None and quantity - (work.filled - filled) != left and not (told and quantity == left + work.filled):
            self.problem("order_quantity", day, left, quantity, symbol=work.symbol, order=work.id)
        work.seen = (_plain(work.level), None if quantity is None else left, work.filled)

    # -- matching ------------------------------------------------------------

    def _start(self, day: str) -> None:
        """Orders sent at the close of ``day`` work from the next session on; an exit made by a purchase began with it."""
        for work in self.starting.get(day, []):
            if work not in self.working and work.ended is None:
                self.working.append(work)

    def _match(self, before: Optional[str], day: str, fills: Sequence[Mapping[str, Any]]) -> None:
        done: Set[str] = set()
        self.filled_today = {fill["order_id"] for fill in fills}
        self.bought_at_open = {fill["symbol"] for fill in fills if fill["phase"] == "open" and fill["side"] == "buy"}
        self.tried: Set[str] = set()
        self.gave_up = set()
        for stock in self.stocks.values():
            stock.begin(day)
        for holding in self.held.values():
            holding.flat, holding.closed = not holding.shares, False
        self._halts(day)
        for phase in ("open", "inside"):
            for fill in fills:
                if fill["phase"] == phase:
                    self._turns(day, phase, done, self.works[fill["order_id"]])
                    self._fill(fill, day, done)
            self._turns(day, phase, done)
        order = [("open", "inside").index(fill["phase"]) for fill in fills]
        if order != sorted(order):
            self.problem("sequence", day, "open before inside", [fill["no"] for fill in fills], field="phase")
        for symbol, holding in self.held.items():
            if holding.closed and not holding.shares:
                for work in self.working:
                    if work.symbol == symbol and work.exit and work.alive and work.id not in done:
                        work.end("position_closed", "no_position")
        self._age(day, done)

    def _turns(self, day: str, phase: str, done: Set[str], until: Optional[Work] = None) -> None:
        """The orders that the record does not fill today, each at its turn: with the shares and the cash there are before the fill of
        ``until`` (None: at the end of the phase)."""
        bar_of = lambda work: self.stocks[work.symbol].bar(day)                                       # noqa: E731
        if until is not None and (until not in self.working or bar_of(until) is None):
            return
        if phase == "open" and until is not None and until.side == "buy":
            for holding in self.held.values():             # exits whose turn found nothing to sell wait for a purchase at this open
                holding.flat = holding.flat or not holding.shares
        waiting = [(self._rank(work, self.stocks[work.symbol], bar_of(work)), at, work) for at, work in enumerate(self.working)
                   if work.alive and work.id not in done and work.id not in self.filled_today and work.id not in self.tried
                   and bar_of(work) is not None and not (work.dated and day < work.row["not_before"])]
        for rank, _, work in sorted(waiting, key=lambda item: item[:2]):
            if rank[0] and phase == "open":
                break
            inside = until is not None and until.side == "buy" and work.entry_phase == "inside" and self._rest_today(work)
            if not work.alive or until is not None and not inside and not self._before(work, until, day):
                continue                                   # (inside: the stop of a purchase in this bar was reached before the next one)
            # Whether a second purchase inside the bar came before or after the exits of the first is unknown: it must have been
            # possible at both moments.
            if until is not None and work.side == "buy" and until.entry_phase == "inside" and \
                    self._try(work, self.stocks[work.symbol], day, bar_of(work)).quantity:
                continue
            self.tried.add(work.id)
            self._not_filled(work, day, phase)

    def _halts(self, day: str) -> None:
        for symbol, stock in self.stocks.items():
            if day in stock.raw or day not in stock.open_days:
                continue
            if self.held[symbol].shares:
                self.halts.setdefault(symbol, []).append(day)
            for work in self.working:
                if work.alive and work.symbol == symbol and not work.exit and work.type != "reinvest":
                    if work.side == "buy" and not work.dated:
                        work.why.add("suspended")
                        work.end("suspended")
                    elif not work.dated or work.row["not_before"] <= day:
                        work.why.add("suspended")

    def _fill(self, fill: Mapping[str, Any], day: str, done: Set[str]) -> None:
        """One fill of the record: is it allowed, and is it what the rules give? Then it is booked."""
        work, stock = self.works[fill["order_id"]], self.stocks[fill["symbol"]]
        say = lambda code, expected=None, got=None, **more: self.problem(                             # noqa: E731
            code, day, expected, got, symbol=stock.symbol, order=work.id, **more)
        done.add(work.id)
        if fill["symbol"] != work.symbol or fill["side"] != work.side:
            say("side", f"{work.side} {work.symbol}", f"{fill['side']} {fill['symbol']}")
        bar = stock.bar(day)
        if bar is None:
            say("halt")
        elif not work.alive or work.left == 0 or work.sold_out:
            say("dead_order", sorted(work.ended or {"filled"}), fill["quantity"])
        elif work not in self.working:
            exit_today = work.row["attached_to"] is not None and work.row["decided_on"] == day
            say("t_plus_one" if exit_today and stock.locked else "too_early", work.row["decided_on"], day)
        elif work.dated and day < work.row["not_before"]:
            say("too_early", work.row["not_before"], day)
        else:
            self._judge(fill, work, stock, day, bar, say, done)
        self._book(fill, work, stock, day, say)

    def _judge(self, fill, work: Work, stock: _Stock, day: str, bar: Bar, say, done: Set[str]) -> None:
        near = lambda one, other: abs(one - other) <= SAME * max(abs(other), CENT)                                  # noqa: E731
        holding, given = self.held[stock.symbol], self._try(work, stock, day, bar)
        price, basis, quantity = number(fill["price"]), number(fill["basis"]), fill["quantity"]
        if given.price and not near(price, given.price[0]) and any(near(price, value) for value in given.price):
            given = self._try(work, stock, day, bar, price)          # a price that is read in two ways: the number of shares follows it
        if quantity != given.quantity and self.mode != "real":       # so does a tenth of an adjusted volume on the edge of a share
            for self.edge in (SAME, -SAME):
                other = self._try(work, stock, day, bar, price)
                given = other if other.quantity == quantity else given
            self.edge = ZERO
        work.why |= given.why
        if self.mode != "real" and given.why & {"volume_cap", "limit_queue"}:           # and on that edge the volume is the reason, or is not
            for self.edge in (SAME, -SAME):
                work.why |= self._try(work, stock, day, bar, price).why
            self.edge = ZERO
        limits = stock.limits(day)
        real, closed = self.mode == "real", bool(limits) and (limits.shut_up if work.side == "buy" else limits.shut_down)
        # The bar and the market.
        if not (bar.low <= price <= bar.high) and (real or not (near(price, bar.low) or near(price, bar.high))):
            say("outside_day", [bar.low, bar.high], price)
        elif real and limits and not (limits.down <= price <= limits.up):
            say("beyond_limit", [limits.down, limits.up], price)
        elif closed:
            say("limit_closed", limits.up if work.side == "buy" else limits.down, price)
        elif given.phase is None:
            say("not_reached", work.level, bar.low if work.type in STOPS or work.side == "buy" else bar.high)
        else:
            if fill["phase"] != given.phase and not (work.level is not None and near(work.level, bar.open)):
                say("phase", given.phase, fill["phase"])
            if real and not stock.unsure_tick and not self._on_tick(stock, day, bar, price):
                say("tick", stock.tick(day, price), price)
            elif not any(near(price, value) for value in given.price) and not self._unsure(stock, given, price, work):
                say("price", given.price[0], price)
            if not any(near(basis, value) for value in given.basis):
                say("basis", given.basis[0], basis)
        # The shares.
        if work.side == "sell":
            free = holding.shares - (holding.today if stock.locked else 0)
            if fill["ambiguous"]:                          # only a purchase leaves the question open
                say("ambiguous", False, True)
            if quantity > holding.shares:
                say("oversold", holding.shares, quantity)
            elif quantity > free:
                say("t_plus_one", free, quantity)
            elif not stock.lots.can_sell(quantity, holding.shares):
                say("lot", stock.lots.after_event(quantity, holding.shares), quantity)
            elif quantity != given.quantity and not closed and given.phase:
                self._wrong_quantity(fill, work, stock, day, bar, given, say)
        elif stock.lots.buy(quantity) != quantity:
            say("lot", stock.lots.buy(quantity), quantity)
        elif quantity != given.quantity and not closed and given.phase:
            self._wrong_quantity(fill, work, stock, day, bar, given, say)
        # The order of things.
        for other in self.working:
            if other is work or not other.alive or other.id in done or other.id not in self.filled_today or \
                    self.stocks[other.symbol].bar(day) is None or other.dated and day < other.row["not_before"]:
                continue                                   # (one without a fill today had its turn in _turns)
            if self._before(other, work, day) and not (other.side == "buy" and work.entry_phase == "inside"):
                theirs = self.stocks[other.symbol].bar(day)
                # An adjusted open is a product of floats: a level that is that open is reached with it or a moment later, as in "phase" above.
                if self.mode != "real" and other.level is not None and near(other.level, theirs.open):
                    continue
                first = self._try(other, self.stocks[other.symbol], day, theirs)
                if first.quantity and first.phase == given.phase and (other.symbol == work.symbol or work.side == "buy"):
                    say("sequence", other.id, work.id)
                    break
        self._reason(fill, work, say)

    def _wrong_quantity(self, fill, work, stock, day, bar, given, say) -> None:
        quantity = fill["quantity"]
        cap = self._room(work, stock, day, bar, number(fill["price"]), fill["phase"])[0]
        price = number(fill["price"])
        cost = quantity * price + self._charge(stock, "buy", quantity, price, day, work) if work.side == "buy" else ZERO
        if quantity > cap:
            say("volume", int(cap), quantity)
        elif cost > self.cash + CENT:
            say("overspent", self.cash, cost)
        else:
            say("quantity", given.quantity, quantity)

    def _unsure(self, stock: _Stock, given: Attempt, price: Decimal, work: Work) -> bool:
        """A Hong Kong fund that the exchange's lists do not name yet: a price within one step of the share table is let through, and the
        report says that it was not checked."""
        if not stock.unsure_tick:
            return False
        near = abs(price - given.price[0]) <= stock.tick(self.day, price)
        if near:
            self.cannot("hk_fund_tick", self.day, symbol=stock.symbol)
        return near

    @staticmethod
    def _on_tick(stock: _Stock, day: str, bar: Bar, price: Decimal) -> bool:
        tick = stock.tick(day, price)
        return down(price, tick) == up(price, tick) or price in bar[:4]

    def _reason(self, fill, work: Work, say) -> None:
        got = fill["reason"]
        if work.type in EXITS:
            allowed = {work.type}
        elif work.type == "reinvest":
            allowed = {"reinvest"}
        elif work.side == "buy":
            allowed = {"signal"}
        else:
            allowed = {"signal", "max_hold"}
            if self._rest_of(work):
                allowed = {self._rest_of(work).type}
        if got not in allowed:
            say("fill_reason", sorted(allowed), got)

    def _rest_of(self, work: Work) -> Optional[Work]:
        """The stop whose unsold rest this market sale is."""
        stop = self.works.get(work.id[:-len("-rest")]) if work.id.endswith("-rest") else None
        return stop if stop is not None and stop.type in STOPS else None

    def _rank(self, work: Work, stock: _Stock, bar: Bar) -> Tuple:
        """The place of an order in the session: sales before purchases at the open; later the stops, then targets and sales with a limit,
        then purchases, then the exits of a purchase made inside the bar. Of two of a kind the one whose level the price passes first is
        first: the higher stop, the lower target, the higher purchase."""
        phase, _ = self._reach(work, bar)
        level = ZERO if work.level is None else Decimal(f"{work.level:.8e}")                        # equal but for the noise of floats: equal
        if work.type in AT_MARKET or work.triggered:
            return (0, 0 if work.side == "sell" else 3, ZERO, work.place)
        if work.side == "buy":
            return (0, 4, ZERO, work.place) if phase == "open" else (1, 2, -level, work.place)
        late = 3 if work.entry_phase == "inside" else 0
        waits = phase == "open" and work.exit and self.held[work.symbol].flat          # for a purchase at this open
        if work.type in STOPS:
            return (0, 5 if waits else 1, -level, 0) if phase == "open" else (1, late, -level, 0)
        return (0, 6 if waits else 2, ZERO, 0) if phase == "open" else (1, late + 1, level, work.place)

    def _before(self, one: Work, other: Work, day: str) -> bool:
        """Whether the turn of ``one`` comes before that of ``other``. Between two stocks the levels say nothing: what is alike inside the
        bar has no order."""
        first, second = (self._rank(work, self.stocks[work.symbol], self.stocks[work.symbol].bar(day)) for work in (one, other))
        if first[:2] != second[:2]:
            return first < second
        if one.symbol != other.symbol:
            return not first[0] and one.place < other.place
        if first == second and one.type == other.type == "limit":              # two sales with a limit, both reached at the open
            return one.place < other.place
        return first < second

    def _reach(self, work: Work, bar: Bar) -> Tuple[Optional[str], Tuple[Decimal, ...]]:
        """(phase, prices before slippage) of an order against a bar: a stop and a purchase with a limit from above, a target and a sale
        with a limit from below."""
        if work.type in AT_MARKET or work.triggered:
            return "open", (bar.open,)
        level, falls = work.level, work.type in STOPS or work.side == "buy"
        if self.mode == "real":
            tick = self.stocks[work.symbol].tick(self.day, level)
            edge = level = down(level, tick) if falls else up(level, tick)
        else:                                              # adjusted prices: as good as reached is reached
            edge = level * (ONE + SAME if falls else ONE - SAME)
        if work.entry_phase is not None:                   # an exit on the day of its purchase
            start = bar.open if work.entry_phase == "open" else work.entry_price
            if falls:
                return ("inside", (min(start, level),)) if bar.low <= edge else (None, ())
            # Of a high before the purchase nobody knows: after one inside the bar only the close shows that a target was reached.
            return ("inside", (max(start, level),)) if (bar.high if work.entry_phase == "open" else bar.close) >= edge else (None, ())
        if bar.open <= edge if falls else bar.open >= edge:
            return "open", (bar.open,)
        return ("inside", (level,)) if (bar.low <= edge if falls else bar.high >= edge) else (None, ())

    def _prices(self, work: Work, stock: _Stock, day: str, bar: Bar, bases: Tuple[Decimal, ...]) -> Tuple[Decimal, ...]:
        """Fill prices: market orders and stops with slippage, then on the tick against the trader, also when the slippage is 0 and the
        open lies between two ticks; every price inside the day and its limits. Without fixed slippage: the open or the level itself."""
        if self.model != "fixed":
            return bases
        slips = work.type in (*AT_MARKET, *STOPS)
        slip = number(self.config.get("slippage_pct") or 0) if slips else ZERO
        buy, limits, out = work.side == "buy", stock.limits(day), []
        other = stock.doubted(day)
        for basis in bases:
            price = basis * (ONE + slip if buy else ONE - slip)
            if self.mode == "real":
                tick = stock.tick(day, price)
                price = (up if buy else down)(price, tick) if slips else price
                price = min(max(price, bar.low), bar.high)
                out.append(min(max(price, limits.down), limits.up) if limits else price)
                if other:                                  # the run may have used the limits this bar did not keep
                    out.append(min(price, other.up) if buy else max(price, other.down))
                continue
            # Adjusted prices have no tick; they stay inside the adjusted bar (DECISIONS 57). The limits may or may not have been applied: both are read.
            price = min(max(price, bar.low), bar.high)
            out.append(price)
            if limits:
                scale = stock.scale[day]
                out.append(min(price, limits.up * scale) if buy else max(price, limits.down * scale))
        return tuple(out)

    def _room(self, work: Work, stock: _Stock, day: str, bar: Bar, price: Decimal, phase: str) -> Tuple[Decimal, str]:
        """(shares the bar's volume still allows, the name of the bound): a tenth of the volume, less in the queue at a limit."""
        cap, name, limits = bar.volume * VOLUME_SHARE, "volume_cap", stock.limits(day)
        if limits:
            raw, scale = stock.raw[day], stock.scale[day]
            touched = (price / scale >= limits.up * (ONE - SAME) or phase != "open" and raw.high >= limits.up) if work.side == "buy" else \
                (price / scale <= limits.down * (ONE + SAME) or phase != "open" and raw.low <= limits.down)
            queue = bar.volume * number(self.config.get("limit_queue_fill_ratio", 0.03))
            if touched and queue < cap:
                cap, name = queue, "limit_queue"
        return max(cap * (ONE + self.edge) - self.held[stock.symbol].used, ZERO), name

    def _try(self, work: Work, stock: _Stock, day: str, bar: Bar, at: Optional[Decimal] = None) -> Attempt:
        """What this bar gives the order now, with the shares held and the cash there is at this moment. ``at``: the one of the
        possible prices to count with; the first without it."""
        holding, limits, why = self.held[stock.symbol], stock.limits(day), set()
        phase, bases = self._reach(work, bar)
        prices = self._prices(work, stock, day, bar, bases) if phase else ()
        if phase is None:
            why.add("price_not_reached")
        if limits and (limits.shut_up if work.side == "buy" else limits.shut_down):
            why.add("limit_up" if work.side == "buy" else "limit_down")
        if work.side == "sell":
            wanted = min(work.left, holding.shares) if work.left is not None else holding.shares
            free = holding.shares - (holding.today if stock.locked else 0)
            if not holding.shares:
                why.add("no_position")
            elif not stock.lots.can_sell(wanted, holding.shares):
                why.add("odd_lot")
            if holding.shares and free <= 0:
                why.add("t_plus_one")
            if why:
                return Attempt(phase, 0, bases, prices, frozenset(why))
            room, name = self._room(work, stock, day, bar, prices[0] if at is None else at, phase)
            most = min(room, Decimal(free))
            if most >= wanted:
                return Attempt(phase, wanted, bases, prices)
            bounds = {"t_plus_one"} if free < room else {name} if room < free else {"t_plus_one", name}
            return Attempt(phase, stock.lots.part_of_sale(most, holding.shares, wanted), bases, prices, frozenset(bounds))
        if why:
            return Attempt(phase, 0, bases, prices, frozenset(why))
        price = prices[0] if at is None else at
        room, name = self._room(work, stock, day, bar, price, phase)
        budget = min(holding.carry, self.cash) if work.type == "reinvest" else self.cash
        wanted = work.left
        if wanted is None and work.type == "hold":         # its first purchase: how many shares does its money pay at this price?
            wanted = self._affordable(stock, price, self._own_part(work), day, work)
        elif wanted is None or work.type == "reinvest":
            wanted = self._affordable(stock, price, budget, day, work)
        quantity = stock.lots.buy(wanted)
        if quantity < wanted:
            why.add("lot_rounding")
        if room < wanted:
            why.add(name)
        if room < quantity:
            quantity, why = stock.lots.buy(room), {name}
        if quantity and quantity * price + self._charge(stock, "buy", quantity, price, day, work) > budget + Decimal("1e-6"):
            quantity, why = min(quantity, self._affordable(stock, price, budget, day, work)), {"insufficient_cash"}
        if not quantity:
            why.add("below_min_lot")
        return Attempt(phase, quantity, bases, prices, frozenset(why))

    def _own_part(self, work: Work) -> Decimal:
        """The money of a hold at this moment: its percentage of the net value, as far as the cash goes."""
        worth = self.cash + sum((amount for _, amount, _ in self.owed), ZERO) + sum(
            (holding.shares * holding.mark for holding in self.held.values()), ZERO)
        return min(self.cash, worth * number(work.row["pct"]) / 100)

    def _hold_over(self, work: Work, stock: _Stock, day: str, price: Optional[Decimal]) -> None:
        """After the turn of a hold that has begun: is it complete, or is its money gone? ``price``: of this open, None when it was shut."""
        if not work.alive or not work.begun:
            return
        if not stock.lots.buy(work.left or 0):
            work.end("filled")
        elif price is not None:
            steps = (ZERO,) if self.mode == "real" else (ZERO, SAME, -SAME)
            broke = [not self._affordable(stock, price * (ONE + step), self.cash, day, work) for step in steps]
            if all(broke) or any(broke) and max(self.filled_on.get(work.id, [day])) <= day:      # on the edge of a lot: the record knows
                work.end("insufficient_cash")

    def _cost(self, stock: _Stock, side: str, shares: int, price: Decimal, day: str, work: Optional[Work]) -> Tuple[Decimal, Decimal]:
        """(half the spread, the price pushed away) that an order of the model "size" pays for whatever price there is. ``work``: the order that is
        matched on ``day``, after what filled before it on its side and inside the day's limits; None: a purchase as it is planned at a close."""
        if self.model != "size" or work is not None and work.type not in (*AT_MARKET, *STOPS) or not shares:
            return ZERO, ZERO
        scale = stock.scale.get(day) or stock.scale[max(one for one in stock.days if one <= day)]
        traded, usual = price if scale == ONE else half_up(price / scale, Decimal("1e-8")), stock.usual(day)
        before, times = self.held[stock.symbol].sides[side] if work is not None else 0, number(self.config.get("cost_times", 1))
        rates = [max(stock.tick(day, traded) / traded / 2, Decimal("0.0001")), Decimal("0.001")]
        if usual is not None:                              # what all of the day's shares pay less what those before have paid
            push = lambda count: count * (count * price / usual[1]).sqrt()                                          # noqa: E731
            rates[1] = usual[0] * (push(before + shares) - push(before)) / shares
        half, moved = (half_up(rate * times, MICRO) for rate in rates)
        limits, whole = stock.limits(day) if work is not None else None, half + moved
        if limits:
            whole = min(whole, max(down((limits.up - traded if side == "buy" else traded - limits.down) / traded, MICRO), ZERO))
        paid, first = half_up(shares * price * whole), half_up(shares * price * min(half, whole))
        return first, paid - first

    def _charge(self, stock: _Stock, side: str, shares: int, price: Decimal, day: str, work: Optional[Work]) -> Decimal:
        """Everything an order pays besides its price."""
        return stock.fees.total(side, shares, price, day) + sum(self._cost(stock, side, shares, price, day, work))

    def _affordable(self, stock: _Stock, price: Decimal, money: Decimal, day: str, work: Optional[Work] = None) -> int:
        """The largest purchase whose price, fees and cost ``money`` can pay."""
        fits = lambda shares: shares * price + self._charge(stock, "buy", shares, price, day, work) <= money + Decimal("1e-6")      # noqa: E731
        most = stock.lots.buy(money / price) if money > 0 else 0
        if not most or fits(most):
            return most
        low, high = -1, (most - stock.lots.least) // stock.lots.step
        while high - low > 1:                              # low fits (or is nothing), high does not
            middle = (low + high) // 2
            low, high = (middle, high) if fits(stock.lots.least + middle * stock.lots.step) else (low, middle)
        return 0 if low < 0 else stock.lots.least + low * stock.lots.step

    def _not_filled(self, work: Work, day: str, phase: str) -> None:
        """An order without a fill at its turn: the bar must not have given it one."""
        stock, holding = self.stocks[work.symbol], self.held[work.symbol]
        bar = stock.bar(day)

        given = self._try(work, stock, day, bar)
        near = [work.level is not None and abs(price - work.level) <= 2 * SAME * price for price in bar[:4]]
        # Its turn came with nothing left to sell, whatever the price did. At a level like the open that turn may be before a purchase of this
        # open or after it: then the record says whether it ended there.
        over = "no_position" in given.why and not work.exit and (
            not near[0] or work.symbol not in self.bought_at_open or work.row["reason"] == "position_closed")
        if self.mode != "real" and not work.triggered and not over and (given.quantity or not self._rest_today(work)) and any(near):
            work.why |= _REASONS                           # sixteen digits do not say whether the price was reached
            work.unsure = True
            return
        if given.quantity and self.mode != "real":
            self.edge = -SAME
            less, self.edge = self._try(work, stock, day, bar), ZERO
            given = given if less.quantity else less
        if not given.quantity and work.type == "hold":
            work.why |= given.why
            self._hold_over(work, stock, day, given.price[0] if given.price and "limit_up" not in given.why else None)
            return
        if not given.quantity:
            work.why |= given.why
            if "no_position" in given.why:
                if not work.exit:
                    work.end("no_position", "position_closed")
            elif "odd_lot" in given.why and (given.phase or not work.exit) and (
                    work.row["status"] in ("cancelled", "rejected") or work.row["status"] == "partial" and work.row["reason"] == "odd_lot"):
                work.end("odd_lot")
            elif work.type in STOPS and given.phase and not work.triggered:
                self._trigger(work)
            return
        if self._withdrawn_unknown(work):
            self.cannot("cancelled_when", day, symbol=work.symbol, order=work.id)
            work.end("cancelled")
            return
        if stock.doubted(day):
            self.cannot("limit_doubted", day, symbol=work.symbol, order=work.id)
            work.why |= {"limit_up", "limit_queue"} if work.side == "buy" else {"limit_down", "limit_queue"}
            if work.type in STOPS and not work.triggered:
                self._trigger(work)
            return
        self.problem("missed_fill", day, {"quantity": given.quantity, "price": _plain(given.price[0]), "type": work.type}, None,
                     symbol=work.symbol, order=work.id, field=work.type, once=True)

    def _position_gone(self, symbol: str, by: Optional[Work] = None) -> None:
        """The last share was sold: the exits of its purchases end at once, and so does the money to reinvest. Exits the strategy sent by
        itself end with the session, unless shares were bought again; other sales end at their next turn."""
        self.held[symbol].closed, self.held[symbol].carry = True, ZERO
        for other in self.working:
            if other is not by and other.works and other.symbol == symbol and (
                    other.exit and other.row["attached_to"] is not None or other.type == "reinvest"):
                other.end("position_closed", "no_position")

    def _stop_buying(self, symbol: str) -> None:
        """Who sells, or whose stop was reached, does not go on buying: the hold that has begun is over."""
        for other in self.working:
            if other.symbol == symbol and other.begun and other.alive:
                other.end("position_closed")

    def _withdrawn_unknown(self, work: Work) -> bool:
        """The strategy withdrew it, and the record does not say when."""
        return work.row["status"] in ("cancelled", "partial") and work.row["reason"] in ("cancelled", None) and not self._withdrawn_on(work)

    def _withdrawn_on(self, work: Work) -> Optional[str]:
        """The day after whose close the order no longer worked: a last change that changed nothing, or the order that replaced it."""
        reason, changes = work.row["reason"], work.row["changes"]
        if work.row["status"] not in ("cancelled", "partial") or reason not in ("cancelled", "replaced", None):
            return None
        if changes and changes[-1]["cause"] == "strategy":
            last, before = changes[-1], changes[-2] if len(changes) > 1 else work.row
            same = last["level"] == before["level"] and (last["quantity"] or 0) <= (before["quantity"] or 0)  # part may have filled
            if same and not any(day > last["date"] for day in self.filled_on.get(work.id, [])):
                return last["date"]
        return self.replaced.get(work.id) if reason == "replaced" else None

    def _trigger(self, work: Work, sold: bool = False) -> None:
        """A stop that was reached and could not sell (all) stays triggered: a market sale from the next open on. The record may
        carry the rest as an order of its own. ``sold``: it sold a part, and what that ended has ended at its turn: a hold that began
        after it on the same day goes on."""
        if self._rest_today(work):
            work.end("carried", *work.why)
        else:
            work.triggered, work.waited = True, -1         # the day of the trigger does not count
        if not sold:
            self._stop_buying(work.symbol)
        for other in self.working:                         # the other line of the same purchase has nothing left to protect
            if other is not work and other.alive and other.exit and other.type in STOPS and work.row["attached_to"] is not None and \
                    other.row["attached_to"] == work.row["attached_to"]:
                other.end("replaced", "cancelled")

    def _rest_today(self, work: Work) -> bool:
        rest = self.works.get(f"{work.id}-rest")
        return rest is not None and rest.row["decided_on"] == self.day

    # -- booking ---------------------------------------------------------------

    def _book(self, fill, work: Work, stock: _Stock, day: str, say) -> None:
        holding, quantity, price = self.held[stock.symbol], fill["quantity"], number(fill["price"])
        fees = self._fees(fill, stock, day, say, work)
        holding.used += quantity
        holding.sides[fill["side"]] += quantity

        if fill["side"] == "buy":
            if not holding.shares:
                holding.entry = day
                if fill["phase"] == "inside" and not stock.locked:           # what is left of the bar counts for the exits that waited
                    for other in self.working:
                        if other.symbol == work.symbol and other.exit and other.works:
                            other.entry_phase, other.entry_price = "inside", price
                            self.tried.discard(other.id)
            if work.type == "hold" and work.left is None:
                holding.sides["buy"] -= quantity           # as it was when this order came
                work.left = self._affordable(stock, price, self._own_part(work), day, work)
                holding.sides["buy"] += quantity
            self.cash -= quantity * price + fees
            holding.shares += quantity
            holding.today += quantity
            holding.lots.append(TaxLot(day, quantity))
            if work.type == "reinvest":
                holding.carry -= quantity * price + fees
            if fill["dividend_tax"]:
                say("dividend_tax", ZERO, fill["dividend_tax"])
        else:
            tax = self._tax(stock, holding, quantity, day)
            if abs(tax - number(fill["dividend_tax"])) > HALF_CENT:
                say("dividend_tax", tax, fill["dividend_tax"])
            self.cash += quantity * price - fees - tax
            holding.shares = max(holding.shares - quantity, 0)
            work.sold_out = not holding.shares
            if work.sold_out:
                self._position_gone(work.symbol, work)
            self._stop_buying(work.symbol)
        work.filled += quantity
        if work.left is not None:
            work.left = max(work.left - quantity, 0)
        if fill["side"] == "buy":
            self._attach(fill, work, stock, day, say)
            self._hold_over(work, stock, day, price)
        if self.cash < -MONEY and fill["side"] == "buy":     # a sale can cost more than it brings, one share at a least commission: that is owed
            say("overspent", ZERO, self.cash)

    def _fees(self, fill, stock: _Stock, day: str, say, work: Optional[Work] = None) -> Decimal:
        """The costs of the fill. An adjusted price, and the mark of a halt after an ex-date, have sixteen digits: an amount on the edge of a
        cent is right on either side there. The step is wider than what the rounding itself forgives (SAME). ``work``: None at the end valuation."""
        price, noise = number(fill["price"]), ZERO if self.mode == "real" and fill["phase"] != "end" else 2 * SAME
        ways = [stock.fees.of(fill["side"], fill["quantity"], price * (ONE + step), day) for step in (ZERO, noise, -noise)]
        total = ZERO
        for name in {**ways[0], **fill["fees"]}:
            got = number(fill["fees"].get(name, 0))
            fits = [way.get(name, ZERO) for way in ways if abs(way.get(name, ZERO) - got) <= HALF_CENT]
            if not fits:
                say("fees", ways[0].get(name, ZERO), got, field=name)
            total += fits[0] if fits else ways[0].get(name, ZERO)
        return total + self._beside(fill, stock, day, say, work)

    def _beside(self, fill, stock: _Stock, day: str, say, work: Optional[Work]) -> Decimal:
        """The cost by size of the fill, against the two amounts of the record. An amount within the allowed difference is taken as it stands."""
        own = self._cost(stock, fill["side"], fill["quantity"], number(fill["price"]), day, work) if work is not None else (ZERO, ZERO)
        allowed, total = fill["quantity"] * number(fill["price"]) * SLACK + CENT, ZERO
        for name, mine in zip(("spread_cost", "impact_cost"), own):
            got = fill.get(name)
            if got is None and self.model == "size" or got is not None and (self.model != "size" or abs(number(got) - mine) > allowed):
                say("fees", mine, got, field=name)
            total += number(got) if got is not None and abs(number(got) - mine) <= allowed else mine
        return total

    def _withheld(self, stock: _Stock, action: CorporateAction) -> Decimal:
        """The share of a dividend that is kept back when it is booked: Hong Kong and the US as the account says; mainland shares before
        the tax followed the time held."""
        if self.config.get("dividend_tax") != "rule":
            return ZERO
        if stock.item.market != CN:
            return number(self.config.get("dividend_tax_rate") or 0)
        return flat_tax_rate(self._recorded(stock, action)) if stock.item.kind == "stock" else ZERO

    @staticmethod
    def _recorded(stock: _Stock, action: CorporateAction) -> str:
        """The record date; where it is not stated the session before the ex-date."""
        return action.record_date or max((day for day in stock.sessions if day < action.ex_date), default=action.ex_date)

    def _taxed(self, stock: _Stock) -> bool:
        return self.config.get("dividend_tax") == "rule" and stock.item.market == CN and stock.item.kind == "stock"

    def _tax(self, stock: _Stock, holding: Holding, quantity: int, day: str) -> Decimal:
        """First in, first out: takes the shares out of their lots and gives the tax on the dividends they were paid."""
        by_age, tax = self._taxed(stock), ZERO
        while quantity > 0 and holding.lots:
            lot = holding.lots[0]
            used = min(quantity, lot.shares)
            for paid, recorded in lot.paid:
                tax += used * paid * holding_tax_rate(lot.bought, day, recorded) if by_age else ZERO
            lot.shares, quantity = lot.shares - used, quantity - used
            if not lot.shares:
                holding.lots.pop(0)
        return half_up(tax)

    def _attach(self, fill, work: Work, stock: _Stock, day: str, say) -> None:
        """The exits that belong to a purchase begin with its fill."""
        price, reached = number(fill["price"]), False
        exits = [child for child in self.children.get(work.id, [])]
        for child in exits:
            if child.row["decided_on"] != day:
                self.problem("attached", day, day, child.row["decided_on"], symbol=child.symbol, order=child.id, field="decided_on")
            share = number(child.row["pct"]) / 100
            level = price * (ONE + share if child.type == "target" else ONE - share)
            if abs(child.level - level) > max(LEVEL, SAME * level):
                self.problem("attached", day, level, child.level, symbol=child.symbol, order=child.id, field="level")
                child.level = level
            child.peak = price if child.type == "trailing" else None
            child.entry_phase, child.entry_price = fill["phase"], price
            if not stock.locked and child not in self.working and child.alive:
                self.working.append(child)
        if exits:                                          # they take the place of older ones of their kind: at once, or after the close (T+1)
            taking = (stock.symbol, {child.type for child in exits}, min(child.place for child in exits))
            self._replace(*taking) if not stock.locked else self.taking.append(taking)
        bar = stock.bar(day)
        if fill["phase"] == "inside" and bar is not None and not stock.locked:
            hit = any(self._reach(other, bar)[0] for other in self.working
                      if other.works and other.symbol == stock.symbol and other.exit and other.entry_phase == "inside")
            targets = [child for child in exits if child.type == "target"]
            touched = any(bar.high >= (up(child.level, stock.tick(day, child.level)) if self.mode == "real" else child.level) for child in targets)
            reached = touched and not hit
        if bool(fill["ambiguous"]) != reached:
            say("ambiguous", reached, bool(fill["ambiguous"]))

    def _replace(self, symbol: str, kinds: Set[str], place: int) -> None:
        for other in self.working:
            if other.works and other.exit and other.symbol == symbol and other.type in kinds and other.place < place:
                other.end("replaced", "cancelled")

    # -- the end of a session ------------------------------------------------------

    def _age(self, day: str, done: Set[str]) -> None:
        """After the matching: orders that are finished, that ran out of time, or whose position is gone."""
        for work in self.working:
            stock, holding = self.stocks[work.symbol], self.held[work.symbol]
            bar = stock.bar(day)
            if not work.alive or bar is None:
                continue
            filled = work.id in done
            if filled and (work.left == 0 or work.type == "reinvest" or work.sold_out):
                work.end("filled")
            elif work.type in STOPS and filled and not work.triggered:
                self._trigger(work, sold=True)
                work.waited = 0
            elif work.exit:
                pass                                       # stops and targets do not age
            elif work.type == "hold":
                pass                                       # goes on: _hold_over
            elif work.side == "buy":
                if filled:
                    work.end("partial")
                elif not work.dated:
                    work.waited += 1
                    if work.waited >= int(self.config.get("buy_expiry_bars", 1)):
                        work.end("expired")
            else:
                work.waited += 1
                if work.waited >= int(self.config.get("sell_retry_bars", 20)):
                    work.end("expired")
                    if self._rest_of(work) is not None:
                        self.gave_up.add(work.symbol)
        self.working = [work for work in self.working if work.alive]


    def _due(self, day: str) -> None:
        for due, amount, symbol in self.owed:
            if due <= day:
                self.cash += amount
                if self.config.get("reinvest_dividends"):
                    self.held[symbol].carry += amount
        self.owed = [row for row in self.owed if row[0] > day]
        for holding in self.held.values():
            if not holding.shares:
                holding.carry = ZERO                       # only what is still held is added to

    def _account(self, day: str, row: Mapping[str, Any]) -> None:
        """The account after the close against the record's row. A difference that stays the same is said once."""
        worth = ZERO
        for symbol, stock in self.stocks.items():
            holding, bar = self.held[symbol], stock.bar(day)
            if bar is not None:
                holding.mark = bar.close
            got = row["shares"].get(symbol, 0)
            if got != holding.shares:
                self.problem("shares", day, holding.shares, got, symbol=symbol)
                self._adopt(holding, got, day)
            if holding.shares:
                mark = row["mark"].get(symbol)
                if (mark is None or abs(number(mark) - holding.mark) > SAME * holding.mark):
                    self.problem("mark", day, holding.mark, mark, symbol=symbol)
            worth += holding.shares * holding.mark
        owed = sum((amount for _, amount, _ in self.owed), ZERO)
        mine = {"cash": self.cash, "receivable": owed, "total": self.cash + owed + worth}
        near = max(MONEY, SAME * abs(mine["total"]))
        for name, value in mine.items():
            away = number(row[name]) - value
            if name == "total":
                self.report.max_difference = max(self.report.max_difference, float(abs(away)))
            if abs(away) > near and abs(away - self.away[name]) > near:
                self.problem(name, day, value, row[name])
            self.away[name] = away
        self.total = mine["total"]

    @staticmethod
    def _adopt(holding: Holding, shares: int, day: str) -> None:
        """Go on with the record's shares after saying that they are wrong, or every later day would be wrong too."""
        change = shares - holding.shares
        if change > 0:
            holding.lots.append(TaxLot(day, change))
        while change < 0 and holding.lots:
            taken = min(-change, holding.lots[-1].shares)
            holding.lots[-1].shares -= taken
            change += taken
            if not holding.lots[-1].shares:
                holding.lots.pop()
        holding.shares = shares

    def _after_close(self, day: str) -> None:
        """What the strategy or the engine changed at the close: it counts from the next session on."""

        for work in self.starting.get(day, []):            # exits of today's purchase, also those that wait for the next session (T+1)
            if work.row["attached_to"] is not None and work.entry_phase and work.alive and work not in self.working:
                self.working.append(work)
        for taking in self.taking:
            self._replace(*taking)
        self.taking = []
        self._start(day)
        for work in self.working:
            if not work.alive:
                continue
            stock, holding = self.stocks[work.symbol], self.held[work.symbol]
            bar = stock.bar(day)
            for change in work.changes.get(day, []):
                if change["cause"] == "event":
                    continue
                if change["cause"] in ("strategy", "size"):
                    work.left = change["quantity"]
                    work.level = None if change["level"] is None else number(change["level"])
                work.seen = (change["level"], change["quantity"], work.filled)
            if work.type == "trailing" and work.peak is not None and bar is not None and holding.shares and not work.triggered:
                self._trail(work, day, bar)
            elif work.type == "trailing" and work.peak is None:
                for change in work.changes.get(day, []):
                    if change["cause"] == "trail":
                        if number(change["level"]) < work.level:
                            self.problem("trailing", day, work.level, change["level"], symbol=work.symbol, order=work.id)
                        work.level = number(change["level"])
            work.entry_phase = None
            if self._withdrawn_on(work) == day:
                work.end("cancelled", "replaced")
        self.working = [work for work in self.working if work.alive]
        self._closing(day)

    def _trail(self, work: Work, day: str, bar: Bar) -> None:
        """The trailing line follows the highest price since the purchase; on the day of a purchase inside the bar only its price."""
        if work.entry_phase != "inside":
            work.peak = max(work.peak, bar.high)
        level = max(work.level, work.peak * (ONE - number(work.row["pct"]) / 100))
        told = [change for change in work.changes.get(day, []) if change["cause"] == "trail"]
        got = number(told[-1]["level"]) if told else work.level
        if abs(got - level) > max(LEVEL, SAME * level):
            self.problem("trailing", day, level, got, symbol=work.symbol, order=work.id)
        work.level = level if self.mode == "real" or abs(got - level) > LEVEL else got          # adjusted prices: kept with four digits

    def _closing(self, day: str) -> None:
        """What the rules saw at this close, for the second derivation of the orders."""
        symbol = self.record["symbol"]
        holding = self.held[symbol]
        mine = [work for work in self.working if work.symbol == symbol and (
            work.row["decided_on"] != day or work.row["attached_to"] is not None or self._rest_of(work))]
        self.closes.append(referee_signals.Close(
            day=day, held=holding.shares, cash=self.cash, total=self.total, entry=holding.entry if holding.shares else None,
            buying=any(work.side == "buy" and work.type != "reinvest" for work in mine),
            selling=any(work.side == "sell" and (work.type in ("market", "limit") or work.triggered) for work in mine),
            gave_up=symbol in self.gave_up))

    # -- after the last session --------------------------------------------------------

    def _finish(self, last: Optional[str], ends: Sequence[Mapping[str, Any]]) -> None:
        """The end valuation: a sale of everything at the last mark, with its fees and tax and without slippage."""
        final = self.total if last is not None else self.cash
        by_symbol = {fill["symbol"]: fill for fill in ends}
        for symbol, stock in self.stocks.items():
            holding, fill = self.held[symbol], by_symbol.pop(symbol, None)
            if not holding.shares and fill is None:
                continue
            if fill is None or not holding.shares:
                self.problem("end_valuation", last, holding.shares, 0 if fill is None else fill["quantity"], symbol=symbol, field="quantity")
                if not holding.shares:
                    continue
            say = lambda code, expected=None, got=None, field=None, symbol=symbol: self.problem(                    # noqa: E731
                code, last, expected, got, symbol=symbol, field=field)
            when = last
            if fill is not None:
                when = fill["date"]
                own = [day for day in stock.days if day <= last]
                for name, value in (("quantity", holding.shares), ("price", holding.mark), ("basis", holding.mark)):
                    if abs(number(fill[name]) - value) > SAME * value:
                        say("end_valuation", value, fill[name], name)
                if fill["side"] != "sell" or not (own and own[-1] <= when <= last):
                    say("end_valuation", last, when, "date")
                if fill["ambiguous"]:
                    say("ambiguous", False, True)
            shares, mark = holding.shares, holding.mark
            fees = self._fees(fill, stock, when, say) if fill is not None and fill["quantity"] == shares \
                else stock.fees.total("sell", shares, mark, when)
            tax = self._tax(stock, holding, shares, when)
            if fill is not None and abs(tax - number(fill["dividend_tax"])) > HALF_CENT:
                say("dividend_tax", tax, fill["dividend_tax"])
            final -= fees + tax
            self._end_mark(stock, holding, shares, mark, last)
        for symbol, fill in by_symbol.items():
            self.problem("end_valuation", last, None, fill["quantity"], symbol=symbol)
        if len(self.stocks) == 1:
            self._stale()
        self.report.final_value = float(final)
        away = number(self.record["final_value"]) - final
        if abs(away) > max(MONEY, SAME * abs(final)) and abs(away - self.away["total"]) > MONEY:
            self.problem("final_value", last, final, self.record["final_value"])
        self.report.max_difference = max(self.report.max_difference, float(abs(away)))

    def _end_mark(self, stock: _Stock, holding: Holding, shares: int, mark: Decimal, last: str) -> None:
        """Whether the shares could really have been sold on the last day."""
        row = next((row for row in self.record["end_marks"] if row["symbol"] == stock.symbol), None)
        if row is None:
            self.problem("end_mark", last, shares, None, symbol=stock.symbol)
            return
        own = [day for day in stock.days if day <= last]
        open_day = [day for day in stock.sessions if day <= last][-1]
        limits = stock.limits(own[-1])
        blocked = "suspended" if own[-1] < open_day else "limit_down" if limits and limits.shut_down else \
            "t_plus_one" if stock.locked and holding.today else None
        kept = holding.today if blocked == "t_plus_one" else shares if blocked else 0
        for name, expected in (("quantity", shares), ("blocked", blocked), ("blocked_quantity", kept)):
            if row[name] != expected:
                self.problem("end_mark", last, expected, row[name], symbol=stock.symbol, field=name)
        if abs(number(row["price"]) - mark) > LEVEL:
            self.problem("end_mark", last, mark, row["price"], symbol=stock.symbol, field="price")

    def _stale(self) -> None:
        """The days on which held shares were valued without a price of that day."""
        said = {row["symbol"]: row["days"] for row in self.record["stale"]}
        for symbol in sorted(set(said) | set(self.halts)):
            days = self.halts.get(symbol, [])
            if said.get(symbol, 0) != len(days):
                self.problem("stale", days[0] if days else None, len(days), said.get(symbol, 0), symbol=symbol)

    def _statuses(self) -> None:
        """Every order ended the way the record says, for a reason that a bar gave."""
        for work in self.works.values():
            status, reason, ended = work.row["status"], work.row["reason"], work.ended
            whole = "filled" in (ended or ())
            say = lambda expected, got, code="status", work=work: self.problem(                                     # noqa: E731
                code, work.row["decided_on"], expected, got, symbol=work.symbol, order=work.id)
            plain = work.type in (*AT_MARKET, "limit")
            if plain and not work.filled and status != "cancelled":
                self.report.blocked += 1
            short = {"insufficient_cash", "lot_rounding", "partial"}           # a few lots less than planned may count as filled
            causes = work.why | (ended or set())
            if status == "filled" and not (whole or work.filled and ("carried" in (ended or ()) or work.why <= short)):
                say("not filled in full", status)
            elif status != "filled" and whole:
                say("filled", status)
            elif status == "partial" and not work.filled:
                say("nothing filled", status)
            elif status == "rejected" and work.filled:
                say("filled in part", status)
            elif status == "open_at_end" and ended is not None:
                say(sorted(ended), status)
            elif status in ("expired", "rejected") and ended is None and not work.unsure:
                say("still working", status)
            elif reason in _REASONS and not whole and not any(reason == mine or {reason, mine} <= alike for mine in causes for alike in _ALIKE):
                say(sorted(causes), reason, "wrong_reason")

    def _signals(self) -> None:
        """A run of written rules: which orders do they ask for at every close?"""
        spec = self.spec if self.spec is not None else self.record["parameters"].get("spec")
        if not isinstance(spec, Mapping) or spec.get("entry") is None:
            return
        stock = self.stocks[self.record["symbol"]]
        found = referee_signals.derive(spec, self.record, stock, self.closes, self._affordable)
        self.report.signals = found.days
        for item in found.problems:
            self.problem(item.pop("code"), item.pop("date"), item.pop("expected"), item.pop("got"), **item)
        for code, day in found.unchecked:
            self.cannot(code, day)


def _plain(value: Any) -> Any:
    """Plain JSON of what is compared: floats for Decimals."""
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, (list, tuple)):
        return [_plain(item) for item in value]
    if isinstance(value, dict):
        return {name: _plain(item) for name, item in value.items()}
    return value
