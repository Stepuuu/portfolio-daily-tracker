"""按规则对账, the first way: which sale does a rule ask for of one purchase?

The engine's own broker answers it (``backtesting.broker.simulated``), one purchase at a time and through its public methods only, so that
price limits, halts, ticks, ex-dates and the order of stop and target are the engine's. A booked purchase has a day and no hour: it fills
at its own price, nothing can sell it on that day, and the trailing line starts at that price (design 3.3).

A standing rule has versions (``model.Stretch``). Each close is read with the version of its day, and after the last close of a version the
next one takes the shares over: from the same price and the same highest price since, so that nothing starts anew (loop design, E2 and E4)."""
from __future__ import annotations

from bisect import bisect_left, bisect_right
from dataclasses import replace
from decimal import Decimal
from typing import Dict, List, Mapping, Optional, Sequence, Tuple, Union

import numpy as np
from pandas import Timestamp

from backtesting.broker.market_rules import tick_size
from backtesting.broker.simulated import BrokerConfig, SimulatedBroker
from backtesting.contracts import MarketData, order_level
from backtesting.data.feed import SessionBar
from backtesting.strategies.base import Order
from backtesting.strategies.spec import conditions, normalize_spec, rule_indicators, rule_signal, single_entry, warmup_bars
from core.rule_check.model import Asked, Step, Stretch
from core.rule_check.money import as_decimal, counted

SHARES = 10_000                      # only the day and the price of the sale are wanted, whatever he bought
PLENTY = 1e12                        # volume of every traded bar: neither the volume limit nor a queue at the limit may bite
LEVELS = ("stop_pct", "target_pct", "trailing_pct")
SEEN = Decimal("0.001")              # an indicator is shown with three decimals at most
NEAR = Decimal("1e-9")               # what the factors of the ex-dates leave of two equal prices (relative)


class NoPurchase:
    """Nobody could buy at that open, or the order was for a day on which the stock was halted."""


NO_PURCHASE = NoPurchase()


class BarsBeyond:
    """The bars of a stretch that has ended and those after it: how what he sold in it went on. Shares are those of its bar ``last``."""

    def __init__(self, market: MarketData, market_word: str, last: int):
        self.market, self.market_word = market, market_word
        self.days: List[str] = market.raw.index.strftime("%Y-%m-%d").tolist()
        self.place = {day: at for at, day in enumerate(self.days)}
        self.closes = [as_decimal(price) for price in market.raw["close"].tolist()]
        self._shares, self._unit = [as_decimal(factor) for factor in market.share_factors.tolist()], last

    def shares_now(self, at: int) -> Decimal:
        """How many shares of bar ``last`` one share of bar ``at`` is."""
        return self._shares[self._unit] / self._shares[at]


def warmup_of(rule: Mapping) -> int:
    """How many bars the rule has to see before its first decision; 1 when it reads nothing from before the present bar."""
    return warmup_bars(normalize_spec(rule))


class RuleOnStock:
    """One rule, or the versions of a standing one, on the bars of one stock: on which closes the conditions are true, and the sale it asks
    for of any purchase.

    ``market_word`` (a_share, hk, us) names the market, so that the invented codes of the demos work too. ``entry`` and ``exit``: the
    entry condition and any of the exit conditions, bar by bar, each read with the version of that bar (``step``). Before the first session
    of a standing rule no exit is asked for, and the entry is that of its first version. While a version without an entry condition is in
    force, which says nothing about purchases, the entry is that of the next one that has one: a purchase just after the change is held
    against it. A stop, a target, a trailing line and a holding limit are in ``follow``. ``market`` ends with the stretch; ``beyond`` has
    the bars after it too, which decide nothing."""

    def __init__(self, market: MarketData, rule: Union[Mapping, Stretch], market_word: str):
        steps = rule.steps if isinstance(rule, Stretch) else (Step("", rule),)
        until = rule.until if isinstance(rule, Stretch) else None
        self.beyond, self.market_word = market, market_word
        self.market = market = market if until is None or until >= market.raw.index[-1].strftime("%Y-%m-%d") else market.cut(until)
        stamps = list(market.raw.index)
        self.days: List[str] = [stamp.strftime("%Y-%m-%d") for stamp in stamps]
        self.place: Dict[str, int] = {day: at for at, day in enumerate(self.days)}
        self.last = len(self.days) - 1
        steps = tuple(Step(step.first, normalize_spec(step.rule)) for step in steps)
        #: The same rule or versions with normalised texts: what the second way is told.
        self.course: Union[Mapping, Stretch] = replace(rule, steps=steps) if isinstance(rule, Stretch) else steps[0].rule
        starts = [bisect_left(self.days, step.first) for step in steps]
        begun = max(1, sum(start <= self.last for start in starts))          # a version that has not begun yet is not known here
        self.rules: List[Mapping] = [step.rule for step in steps[:begun]]
        self.starts: List[int] = starts[:begun]                              # the first bar of each version
        self.step: List[int] = [max(bisect_right(self.starts, at) - 1, 0) for at in range(len(self.days))]
        self.rule = self.rules[-1]                                           # the one in force at the last close
        self._judges = [not single_entry(rule) for rule in self.rules]
        self.judges_entry = self._judges[-1]
        self._table = market.frame("hfq")
        self._factors = {"factor": market.factors.to_numpy(), "share_factor": market.share_factors.to_numpy()}
        self._true: Dict[Tuple[int, str], np.ndarray] = {}
        self._read_conditions()
        self.opens = [as_decimal(price) for price in market.raw["open"].tolist()]
        self.closes = [as_decimal(price) for price in market.raw["close"].tolist()]
        self.growth = [as_decimal(factor) for factor in self._factors["factor"].tolist()]
        self._shares = [as_decimal(factor) for factor in self._factors["share_factor"].tolist()]
        self._bars = self._session_bars(stamps)
        self._sessions: List[Tuple[Timestamp, str]] = [(session, session.strftime("%Y-%m-%d")) for session in market.sessions]
        self._session_of = {day: at for at, (_, day) in enumerate(self._sessions)}
        self._place_of = [{path: at for at, (path, _, _) in enumerate(conditions(rule))} for rule in self.rules]
        self._known: Dict[tuple, Union[Asked, None, NoPurchase]] = {}
        self._paid: Dict[int, Decimal] = {}
        self._lines: Dict[int, List[Mapping]] = {}

    def _read_conditions(self) -> None:
        count = len(self._table)
        #: Any of the exit conditions of each version on every close, also when another one was in force.
        self._exits = [np.zeros(count, dtype=bool) for _ in self.rules]
        self.entry, self.exit = np.zeros(count, dtype=bool), np.zeros(count, dtype=bool)
        for number, rule in enumerate(self.rules):
            for at, node in enumerate(rule["exits"]):
                self._exits[number] |= self._true_on(number, f"/exits/{at}", node)
            start = self.starts[number]
            reads = next((later for later in range(number, len(self.rules)) if self._judges[later]), number)
            self.entry[start if number else 0:] = self._true_on(reads, "/entry", self.rules[reads]["entry"])[start if number else 0:]
            self.exit[start:] = self._exits[number][start:]

    def _true_on(self, version: int, path: str, node: Mapping) -> np.ndarray:
        """On which closes the condition or group at ``path`` of a version is true."""
        if (version, path) not in self._true:
            self._true[version, path] = np.asarray(rule_signal(self._table, node, **self._factors), dtype=bool)
        return self._true[version, path]

    def _session_bars(self, stamps: List[Timestamp]) -> List[SessionBar]:
        """The traded bars as the broker takes them, with the exchange's previous close and the number of the trading day."""
        listed = self.market.listed
        first = bisect_left(self.days, listed) if listed is not None else len(self.days)
        first = first if first < len(self.days) and self.days[first] == listed else None
        raw, before = self.market.raw, self.market.reference.tolist()
        volumes = bool((raw["volume"] > 0).any())            # some sources have none at all: then every bar was traded
        columns = zip(stamps, *(raw[name].tolist() for name in ("open", "high", "low", "close", "volume")), before)
        return [SessionBar(self.market.ticker, stamp, open_, high, low, close, PLENTY if volume > 0 or not volumes else 0.0,
                           previous if previous == previous else 0.0, previous if previous > 0 else None, 1.0,
                           None if first is None else at - first + 1)
                for at, (stamp, open_, high, low, close, volume, previous) in enumerate(columns)]

    def halts_before(self, at: int) -> List[Timestamp]:
        """The sessions between bar ``at`` and the bar before it, on which nothing was traded."""
        return [stamp for stamp, _ in self._sessions[self._session_of[self.days[at - 1]] + 1:self._session_of[self.days[at]]]] if at else []

    def shares_now(self, at: int) -> Decimal:
        """How many shares of the last bar one share of bar ``at`` has become."""
        return self._shares[self.last] / self._shares[at]

    def onward(self) -> Union["RuleOnStock", "BarsBeyond"]:
        """The same bars and those after the end of the stretch, by the same numbers and counted in the same shares."""
        return self if self.beyond is self.market else BarsBeyond(self.beyond, self.market_word, self.last)

    def judges_at(self, at: int) -> bool:
        """The version of bar ``at`` has an entry condition: it buys by itself, and purchases are held against it. The session after the last
        bar goes by the version of the last one, here and in ``rests_at``."""
        return self._judges[self.step[min(at, self.last)]]

    def rests_at(self, at: int) -> int:
        """Sessions the version of bar ``at`` waits after a sale before it buys again."""
        return self.rules[self.step[min(at, self.last)]].get("cooldown_days") or 0

    def why(self, at: int, side: str) -> Tuple[int, ...]:
        """Places in ``spec.conditions`` of the version of bar ``at`` of the conditions that made the ``side`` (entry, exits) true at its close."""
        version = self.step[at]
        rule = self.rules[version]
        nodes = [("/entry", rule["entry"])] if side == "entry" else [(f"/exits/{number}", node) for number, node in enumerate(rule["exits"])]
        return tuple(self._place_of[version][path] for start, node in nodes for path in self._made_true(version, node, start, at))

    def _made_true(self, version: int, node: Mapping, path: str, at: int) -> List[str]:
        """A condition of a group that is not true as a whole did not decide anything."""
        if not self._true_on(version, path, node)[at]:
            return []
        key = next((key for key in ("all", "any") if key in node), None)
        if key is None:
            return [path] if node["rule"] == "compare" else []
        return [found for number, item in enumerate(node[key]) for found in self._made_true(version, item, f"{path}/{key}/{number}", at)]

    def seen(self, at: int) -> Tuple[Tuple[str, Decimal], ...]:
        """The indicators the exit conditions read, as they stood at the close of bar ``at``, in the prices of that day."""
        version = self.step[at]
        if version not in self._lines:
            self._lines[version] = rule_indicators(self._table, {**self.rules[version], "entry": {"rule": "always"}}, **self._factors)
        values = [(line["label"], line["values"][at]) for line in self._lines[version]]
        return tuple((label, as_decimal(value).quantize(SEEN)) for label, value in values if value is not None)

    def closes_since(self, asked: Asked) -> Tuple[Tuple[str, Decimal, bool], ...]:
        """(day, close in the prices of the last bar, whether the reason still holds) from the decision on, read with the version that decided.
        A condition is true or not; of a level it counts whether the close is beyond the line of that day, which every ex-date moves; the
        end of a holding time stays reached (loop design, 3.3a)."""
        first, growth = self.place[asked.decided], self.growth
        version = self.step[first]
        if asked.reason in ("stop", "target", "trailing"):
            share = as_decimal(self.rules[version][f"{asked.reason}_pct"]) / 100
            level = asked.anchor * (1 + share if asked.reason == "target" else 1 - share)
            tick = tick_size(self.market.ticker, asked.decided, float(level), self.market.facts, market=self.market_word)
            line = as_decimal(order_level(level, tick, "sell", asked.reason)) * growth[first]
            gap = [(self.closes[at] * growth[at] - line) * (-1 if asked.reason == "target" else 1) for at in range(first, self.last + 1)]
            still = [beyond <= line * NEAR for beyond in gap]
        else:
            still = [asked.reason != "signal" or bool(true) for true in self._exits[version][first:]]
        return tuple((self.days[at], counted(self.closes[at] * growth[at] / growth[self.last]), true) for at, true in enumerate(still, first))

    def follow(self, at: int, price: Decimal, *, at_open: bool = False, levels: bool = True) -> Union[Asked, None, NoPurchase]:
        """The first sale the rule asks for of a purchase on bar ``at``; None: not asked until the last bar.

        ``price`` is his own. With ``at_open`` the rule itself buys at that bar's open: the real bar, and ``NoPurchase`` when nobody could.
        ``levels`` False: only the exit conditions, for shares nobody knows the price and the day of."""
        key = (at, None if at_open else price, levels)
        if key not in self._known:
            self._known[key] = _Followed(self, at, self.opens[at] if at_open else price, at_open, levels).sale()
        return self._known[key]

    @property
    def answers(self) -> Dict[tuple, Asked]:
        """What ``follow`` has said so far: {(bar, price or None for the open, levels): the sale}. For the second way to look at again."""
        return {key: asked for key, asked in self._known.items() if isinstance(asked, Asked)}

    def pays(self, at: int) -> Decimal:
        """What the rule pays when it buys at the open of bar ``at``: the open, or the next tick above it when the open is on none."""
        self.follow(at, self.opens[at], at_open=True)
        return self._paid[at]


class _Followed:
    """One purchase in the hands of the broker, session by session."""

    def __init__(self, stock: RuleOnStock, at: int, price: Decimal, at_open: bool, levels: bool):
        self.stock, self.at, self.price, self.at_open, self.levels = stock, at, float(price), at_open, levels
        self.symbol, self.actions = stock.market.ticker, [action for action in stock.market.actions if action.ex_date > stock.days[at]]
        self.version = stock.step[at]                          # whose stop, target and trailing line the broker has
        self.broker = self._new_broker()
        self.decided: Optional[Tuple[int, str]] = None         # (bar, reason) of the sale that waits for the next open
        #: What was decided first while nobody could sell: a level that was reached, or the sale that waited already.
        self.first: Optional[Tuple[int, str]] = None
        self.sell_again = False                                # a triggered stop gave up selling: nothing protects the shares any more

    def _new_broker(self) -> SimulatedBroker:
        broker = SimulatedBroker(SHARES * self.price * 3 + 1e6, BrokerConfig(slippage_pct=0.0, rights="skip", market=self.stock.market_word))
        broker.config.know(self.symbol, self.stock.market.facts)
        broker.use_real_prices(self.symbol)
        return broker

    def sale(self) -> Union[Asked, None, NoPurchase]:
        done = self._buy()
        if done is not None:
            return done
        self._decide(self.at)
        self._hand_over(self.at)
        stock = self.stock
        for stamp, day in stock._sessions[stock._session_of[stock.days[self.at]] + 1:]:
            while self.actions and self.actions[0].ex_date <= day:
                self.broker.book_event(self.symbol, self.actions.pop(0), day)
            at = stock.place.get(day)
            if at is None:
                self.broker.process_missing_bar(self.symbol, stamp)
                self.broker.settle(stamp)
                continue
            sold = self._session(at)
            if sold is not None:
                return sold
        return self._still_waiting()

    def _flat(self, at: int, price: float, high: Optional[float] = None) -> SessionBar:
        """A session of bar ``at`` with nothing but one price in it: what is bought there costs that price, and no exit can be reached."""
        return SessionBar(self.symbol, self.stock._bars[at].date, price, high or price, price, price, PLENTY, price, price, 1.0, None)

    def _fill(self, at: int, bar: SessionBar, halted: Sequence[Timestamp] = ()) -> List:
        """Buys on ``bar`` with the levels of the version in charge. ``halted``: the sessions without a trade that the order meets before it; as
        in a run, the first of them ends it."""
        rule = self.stock.rules[self.version]
        self.broker.submit_order(Order("own", self.symbol, "buy", "market", SHARES, 0.0, timestamp=self.stock._bars[max(at - 1, 0)].date,
                                       **({name: rule[name] for name in LEVELS} if self.levels else {})))
        for stamp in halted:
            self.broker.process_missing_bar(self.symbol, stamp)
            self.broker.settle(stamp)
        trades, _ = self.broker.process_bars({self.symbol: bar})[self.symbol]
        self.broker.settle(bar.date)
        return trades

    def _buy(self) -> Union[Asked, None, NoPurchase]:
        """Buys; what it returns ends the matter: nobody could, or the shares were sold again on that day."""
        stock, bar = self.stock, self.stock._bars[self.at]
        given = bar if self.at_open else self._flat(self.at, self.price)
        trades = self._fill(self.at, given, stock.halts_before(self.at) if self.at_open else ())
        if self.at_open and trades:
            stock._paid[self.at] = as_decimal(trades[0].price)
            self.price = trades[0].price
        sold = next((trade for trade in trades if trade.direction == "sell"), None)
        if sold is not None:
            return self._asked(self.at, sold.reason, self.at, sold.price)
        if self.broker.get_position(self.symbol) is None:
            return NO_PURCHASE
        self.broker.update_positions_price(self.symbol, bar.close)          # the next ex-date counts from the real close
        self.broker.move_trailing_lines({self.symbol: given})
        return None

    def _hand_over(self, at: int) -> None:
        """After the close of bar ``at``: the version that begins with the next bar takes the shares over, as if it had bought them itself,
        with its own levels but from the same price and the same highest price since. A sale that is decided is carried out by the version
        that decided it, so nothing changes hands then."""
        stock = self.stock
        if self.decided is not None or self.first is not None or at == stock.last or stock.step[at + 1] == self.version:
            return
        self.version, self.broker = stock.step[at + 1], self._new_broker()
        price = float(self._counted_from("stop", at))
        self._fill(at, self._flat(at, price))
        self.broker.update_positions_price(self.symbol, stock._bars[at].close)
        self.broker.move_trailing_lines({self.symbol: self._flat(at, price, float(self._counted_from("trailing", at + 1, at)))})

    def _counted_from(self, reason: str, until: int, prices_of: Optional[int] = None) -> Decimal:
        """The price a level counts from, in the prices of bar ``prices_of`` (None: of ``until``): that of the purchase or, for a trailing
        line, the highest one since, up to the bar before ``until``. The high of the day he bought on may be from before his purchase."""
        stock, growth = self.stock, self.stock.growth
        best = as_decimal(self.price) * growth[self.at]
        if reason == "trailing":
            since = self.at if self.at_open else self.at + 1
            best = max([best, *(as_decimal(stock._bars[bar].high) * growth[bar] for bar in range(since, until))])
        return best / growth[until if prices_of is None else prices_of]

    def _session(self, at: int) -> Optional[Asked]:
        bar, broker = self.stock._bars[at], self.broker
        trades, changed = broker.process_bars({self.symbol: bar})[self.symbol]
        broker.settle(bar.date)
        sold = next((trade for trade in trades if trade.direction == "sell"), None)
        if sold is not None:
            if self.first is not None:
                return self._asked(*self.first, at, sold.price)
            return self._asked(self.decided[0] if sold.reason in ("signal", "max_hold") else at, sold.reason, at, sold.price)
        for order in changed:
            if order.status == "triggered" and self.first is None:
                self.first = self.decided or (at, order.order_type)
            self.sell_again |= order.status == "expired" and order.is_sell and order.exit_reason in ("stop", "trailing")
        broker.update_positions_price(self.symbol, bar.close)
        broker.move_trailing_lines({self.symbol: bar})
        if not any(order.is_sell and order.order_type in ("market", "limit") for order in broker.pending_orders(self.symbol)):
            self._decide(at)
            self._hand_over(at)
        return None

    def _decide(self, at: int) -> None:
        """At the close, as ``RuleStrategy._manage`` does it: an exit condition, else the holding limit, of the version of that day."""
        most = self.stock.rules[self.stock.step[at]]["max_hold_days"] if self.levels else None
        if self.stock.exit[at] or self.sell_again:
            reason = "signal"
        elif most and at - self.at >= most and at >= self.stock.starts[0]:
            reason = "max_hold"
        else:
            self.decided = None
            return
        self.decided = (at, reason)
        self.broker.submit_order(Order(
            self.broker.new_id("x"), self.symbol, "sell", "market", self.broker.get_position(self.symbol).quantity, 0.0,
            timestamp=self.stock._bars[at].date, exit_reason=None if reason == "signal" else reason))

    def _still_waiting(self) -> Optional[Asked]:
        first = self.first or self.decided
        return self._asked(*first) if first is not None else None

    def _asked(self, decided: int, reason: str, at: Optional[int] = None, price: Optional[float] = None) -> Asked:
        stock, signal = self.stock, reason == "signal"
        return Asked(decided=stock.days[decided], day=None if at is None else stock.days[at], price=None if price is None else as_decimal(price),
                     reason=reason, close=stock.closes[decided], conditions=stock.why(decided, "exits") if signal else (),
                     seen=stock.seen(decided) if signal else (),
                     anchor=None if signal or reason == "max_hold" else counted(self._counted_from(reason, decided)))
