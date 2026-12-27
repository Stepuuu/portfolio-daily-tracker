"""A run with several stocks in one account, and the line it is compared with.

    run(stocks, decide, ...)     the account of a method
    hold(stocks, parts, ...)     买入后不动: every stock of the list is bought once, with the part of the capital that was set aside for it

A day of the account, in this order: events with an ex-date up to today; the opens of the mainland and Hong Kong, then of New York, each time
all sales before all purchases; dividends that are due; the close, at which the account is valued; the decision, whose orders wait for the
next open. ``start`` is the base day: the account is worth its capital there, and it is always an evening of decision."""
from __future__ import annotations

from decimal import Decimal
from itertools import takewhile
from typing import Any, Callable, Dict, Iterator, List, Mapping, Optional, Sequence, Tuple

from backtesting.analyzer.caveats import fee_caveats
from backtesting.broker.ledger import ZERO, _decimal
from backtesting.broker.simulated import BrokerConfig
from backtesting.contracts import grow_shares
from backtesting.engine import ENGINE_VERSION, RunCancelled
from backtesting.portfolio.account import Broker, Stock, cents
from backtesting.portfolio.calendar import account_days
from backtesting.portfolio.contracts import PORTFOLIO_VERSION, Decide, Evening, Holding, PortfolioDecision, PortfolioOrder, PortfolioRecord
from backtesting.portfolio.rates import SOURCE, Rates
from backtesting.strategies.base import Order
from core.texts import msg

#: Markets that open when the others have closed.
LATE = ("US",)
#: The day after the base day on which is looked how much of the parts the hold line has spent.
SPENT_BY = 20

#: Reasons of the broker -> contracts.REASONS; the others have the same name.
_REASON = {"volume_cap": "volume", "limit_queue": "volume", "insufficient_cash": "cash", "below_min_lot": "lot_too_dear"}
_ONE = Decimal(1)

Stop = Callable[[], bool]


def home_of(stocks: Sequence[Holding]) -> str:
    """The currency of the account: that of the stocks when they share one, else CNY."""
    currencies = {stock.currency for stock in stocks}
    return currencies.pop() if len(currencies) == 1 else "CNY"


def reason_text(tried: Mapping[str, Any], home: str) -> str:
    """A try of a PortfolioOrder in words (DESIGN 2.8)."""
    from backtesting.summary import money
    reason = tried["reason"]
    if reason == "lot_too_dear":
        return msg("一手太贵：一手 {lot}，分到 {share}", lot=money(tried["lot"], home), share=money(tried["share"], home))
    return {"limit_down": msg("跌停，卖不掉"), "limit_up": msg("涨停，买不到"), "suspended": msg("停牌"), "cash_waiting": msg("钱不够，还在等卖出的钱"),
            "cash": msg("钱不够"), "volume": msg("当天成交太少，只成交了一部分"), "not_listed": msg("还没上市"),
            "fees_unpaid": msg("卖得的钱不够付费用，账户里也没有钱可以垫")}[reason]


class _Account:
    """What ``run`` and ``hold`` share: the days, what happens on each of them, and the record."""

    def __init__(self, stocks: Sequence[Holding], *, capital: float, costs: Mapping[str, BrokerConfig], exchange_cost: float, start: str, end: str,
                 rates: Rates, stop: Stop, progress: Callable[[int, int], None] = lambda done, total: None) -> None:
        self.days = [day for day in account_days(stocks) if start <= day <= end]
        if not self.days:
            raise ValueError(f"no market of the list was open from {start} to {end}")
        self.home, self.capital, self.exchange_cost = home_of(stocks), capital, exchange_cost
        self.stocks = [Stock(stock, self.days) for stock in stocks]
        self.of = {stock.ticker: stock for stock in self.stocks}
        self.broker = Broker(self.stocks, self.home, capital, costs, exchange_cost)
        self.purse = self.broker.ledger
        self.lots = {ticker: self.broker.config.lot_rule_for(ticker) for ticker in self.of}
        self.groups = [group for group in ({stock.ticker for stock in self.stocks if (stock.place in LATE) is late} for late in (False, True)) if group]
        self._rates, self._stop, self._progress = rates, stop, progress
        self.n, self.day = 0, self.days[0]
        self.orders: List[PortfolioOrder] = []
        self._by_id: Dict[str, PortfolioOrder] = {}
        self.decisions: List[PortfolioDecision] = []
        self.worth: Dict[str, Decimal] = {}
        self._cash, self._owed, self._value = [], [], []
        self._held: Dict[str, List[int]] = {ticker: [] for ticker in self.of}
        self._marks: Dict[str, List[Optional[float]]] = {ticker: [] for ticker in self.of}
        self._rate: Dict[str, List[float]] = {stock.currency: [] for stock in self.stocks if stock.currency != self.home}

    # -- the days --------------------------------------------------------- #

    def each_day(self) -> Iterator[int]:
        """0, 1, 2 ...: the rates of the day are known and its events are booked."""
        for self.n, self.day in enumerate(self.days):
            if self._stop():
                raise RunCancelled("run cancelled")
            for currency, line in self._rate.items():
                rate = self._rates.on(currency, self.day)
                line.append(float(rate))
                self.purse.rate.update((stock.ticker, rate) for stock in self.stocks if stock.currency == currency)
            if self.n:
                self._events()
            yield self.n
            self._progress(self.n + 1, len(self.days))

    def _events(self) -> None:
        for stock in self.stocks:
            while stock.booked < len(stock.actions) and stock.actions[stock.booked].ex_date <= self.day:
                waiting = self.broker.pending_orders(stock.ticker)
                self.broker.book_event(stock.ticker, stock.actions[stock.booked], self.day)
                stock.booked += 1
                for order in waiting:
                    if order.status == "cancelled":                       # a reverse split left nothing that can be sold
                        self._ended(order)

    def open(self, group: Sequence[str]) -> List[Tuple[Order, int]]:
        """The open of the markets of ``group``: every order that worked at it, with what is still missing of it."""
        broker, working = self.broker, [(order, order.filled_qty) for order in self.broker.pending_orders()
                                        if order.symbol in group and self.of[order.symbol].open[self.n]]
        bars = {ticker: self.of[ticker].bar(self.n) for ticker in dict.fromkeys(order.symbol for order, _ in working)}
        if working:
            broker.process_bars({ticker: bar for ticker, bar in bars.items() if bar is not None})
        for ticker, bar in bars.items():
            if bar is None:
                broker.process_missing_bar(ticker, self.day)
        for order, before in working:
            self._by_id[order.order_id]["filled"] += int(order.filled_qty - before)
        return [(order, int(order.quantity - order.filled_qty)) for order, _ in working]

    def close(self) -> Decimal:
        """Dividends arrive, the marks become today's closes; the value of the account."""
        purse = self.purse
        if self.n:
            purse.settle(self.day)
        for stock in self.stocks:
            mark = stock.close(self.n) if self.n else stock.mark_before(self.day)
            if mark is not None:
                purse.marks[stock.ticker] = mark
        self.worth, owed = {ticker: purse.worth(ticker) for ticker in self.of}, purse.owed_worth()
        value = purse.cash + owed + sum(self.worth.values(), ZERO)
        self._cash.append(float(purse.cash))
        self._owed.append(float(owed))
        self._value.append(float(value))
        for ticker in self.of:
            self._held[ticker].append(self.held(ticker))
            self._marks[ticker].append(purse.marks.get(ticker))
        return value

    def held(self, ticker: str) -> int:
        position = self.purse.positions.get(ticker)
        return int(position.quantity) if position else 0

    def in_home_money(self, ticker: str, shares: int, price: float) -> Decimal:
        return self.purse.home(ticker, self.purse.amount(price, shares))

    # -- orders ------------------------------------------------------------ #

    def wish(self, ticker: str, side: str, shares: int, status: str = "waiting", tries: Sequence[Dict[str, Any]] = ()) -> PortfolioOrder:
        """A new row of the record. ``waiting`` becomes one of contracts.STATUSES by the end."""
        row: PortfolioOrder = {"id": f"o{len(self.orders) + 1}", "decided": self.day, "ticker": ticker, "side": side, "shares": int(shares), "filled": 0,
                               "status": status, "tries": list(tries)}
        self.orders.append(row)
        self._by_id[row["id"]] = row
        return row

    def row_of(self, order: Order) -> PortfolioOrder:
        return self._by_id[order.order_id]

    def send(self, row: PortfolioOrder, shares: int) -> Order:
        """To the broker, for the next open. A row may be sent more than once, for what is missing."""
        row["status"] = "waiting"
        return self.broker.submit_order(Order(row["id"], row["ticker"], row["side"], "market", int(shares), 0.0, timestamp=row["decided"]))

    def in_line(self) -> None:
        """Purchases that are tried again keep their place, the largest amount of the decision first, also when only some of their markets were open today."""
        self.broker._pending_orders.sort(key=lambda order: int(order.order_id[1:]))

    def _ended(self, order: Order) -> None:
        row = self.row_of(order)
        row["status"] = "partial" if row["filled"] else "cancelled"

    def withdraw(self) -> None:
        for order in self.broker.pending_orders():
            self.broker.cancel_order(order, self.day)
            self._ended(order)

    def tried(self, reason: str, left: int, **more: Any) -> Dict[str, Any]:
        return {"date": self.day, "reason": _REASON.get(reason, reason), "left": int(left), **more}

    def too_dear(self, ticker: str, price: float, share: Decimal, left: int) -> Dict[str, Any]:
        """One lot costs more than ``share``, the home money there was for the stock."""
        lot = self.in_home_money(ticker, self.lots[ticker].minimum, price)
        return self.tried("lot_too_dear", left, lot=float(lot), share=float(cents(share)))

    # -- the record --------------------------------------------------------- #

    def record(self, spent: Optional[float] = None, notes: Sequence[Dict[str, Any]] = ()) -> PortfolioRecord:
        for row in self.orders:
            if row["status"] == "waiting":
                row["status"] = "open_at_end"
        tickers, purse = list(self.of), self.purse
        return {
            "version": PORTFOLIO_VERSION, "engine_version": ENGINE_VERSION, "home": self.home, "capital": float(self.capital), "tickers": tickers,
            "base_date": self.days[0], "dates": self.days, "cash": self._cash, "owed": self._owed, "value": self._value, "held": self._held,
            "marks": self._marks, "rates": self._rate, "decisions": self.decisions, "orders": self.orders, "fills": self.broker.fills,
            "events": self.broker.events, "earned": {ticker: float(purse.earned(ticker)) for ticker in tickers},
            "exchange": {ticker: float(purse.lost.get(ticker, ZERO)) for ticker in tickers}, "spent": spent, "notes": list(notes)}

    def notes(self) -> List[Dict[str, Any]]:
        out = [{"id": "end", "text": msg("最后一天按收盘价算，没有扣卖出的费用和税。")}]
        out += [{"id": "listed_later", "ticker": stock.ticker,
                 "text": msg("{name} {date} 才上市，在那以前它的份额留作现金。", name=stock.name, date=stock.first)}
                for stock in self.stocks if stock.first > self.days[0]]
        if self._rate:
            out += [{"id": "exchange", "text": msg("换汇按当天的参考汇率再扣 {cost}%。真实的换汇有额度，钱在市场之间转也要时间，这里没有算。",
                                                   cost=f"{self.exchange_cost * 100:.6g}")},
                    {"id": "rates", "text": SOURCE}]
        out += [{"id": note["code"], "text": note["text"]} for note in fee_caveats(self.broker.fee_assumptions)]
        return out


# ---------------------------------------------------------------------- #
#  The account of a method
# ---------------------------------------------------------------------- #

def run(stocks: Sequence[Holding], decide: Decide, *, capital: float, costs: Mapping[str, BrokerConfig], exchange_cost: float, start: str, end: str,
        leave_small: float, rates: Rates, retry: bool = True, stop: Stop = lambda: False,
        progress: Callable[[int, int], None] = lambda done, total: None) -> PortfolioRecord:
    """``costs``: the settings per market (CN HK US). ``leave_small``: a held stock that stays wanted is left alone when it is off by less than this
    share of its target. ``retry``: False only for rows of reference where a purchase has one try. RunCancelled when ``stop()`` says so."""
    account = _Account(stocks, capital=capital, costs=costs, exchange_cost=exchange_cost, start=start, end=end, rates=rates, stop=stop, progress=progress)
    since = 0
    for n in account.each_day():
        if n:
            for group in account.groups:
                _after_open(account, account.open(group), retry)
        value, since = account.close(), since + 1
        evening = _evening(account, value, since)
        weights = decide(evening)
        if weights is not None:
            since = 0
            _rebalance(account, evening, {ticker: float(weight) for ticker, weight in weights.items()}, _decimal(leave_small))
    return account.record(notes=account.notes())


def _evening(account: _Account, value: Decimal, since: int) -> Evening:
    n, stocks, lots = account.n, account.of, account.lots
    marks, rate = dict(account.purse.marks), dict(account.purse.rate)

    def whole(ticker: str, weight: float) -> int:
        mark = marks.get(ticker)
        return 0 if mark is None else lots[ticker].round_buy(int(value * _decimal(float(weight)) / _decimal(mark) / rate.get(ticker, _ONE)))

    return Evening(day=account.day, value=value, first=not n, since=since, worth=account.worth, held={ticker: account.held(ticker) for ticker in stocks},
                   fresh=frozenset(ticker for ticker, stock in stocks.items() if stock.row[n] >= 0),
                   halted=frozenset(ticker for ticker, stock in stocks.items() if stock.halted[n]),
                   whole=whole, signal=lambda ticker: stocks[ticker].signal[:stocks[ticker].seen[n]])


def _after_open(account: _Account, worked: Sequence[Tuple[Order, int]], retry: bool) -> None:
    """Writes down what every order got. What the cash did not pay is tried again at the next open of the stock as long as a sale still waits: it
    is one of the same decision, a new one takes all orders back."""
    selling = any(order.is_sell for order in account.broker.pending_orders())
    traded = {fill["order"] for fill in takewhile(lambda fill: fill["date"] == account.day, reversed(account.broker.fills))}
    for order, left in worked:
        row, lot = account.row_of(order), account.lots[order.symbol]
        if order.is_buy and order.order_id not in traded and not lot.round_buy(left) and account.of[order.symbol].bar(account.n) is not None \
                and order.reason != "limit_up":                               # a reverse split made less than a lot of the order
            price = account.of[order.symbol].bar(account.n).open
            row["tries"].append(account.too_dear(order.symbol, price, account.in_home_money(order.symbol, left, price), left))
            row["status"] = "partial" if row["filled"] else "expired"
        elif left <= 0 or order.is_buy and order.reason == "partial":         # partial: a split left a rest that makes no lot. Nobody misses it
            row["status"] = "filled"
        else:
            row["tries"].append(account.tried(order.reason, left))
            if order.is_buy:
                row["status"] = "partial" if row["filled"] else "expired"
                if retry and selling and order.reason == "insufficient_cash" and lot.round_buy(left) > 0:
                    row["tries"][-1]["reason"] = "cash_waiting"
                    account.send(row, left)
    account.in_line()


def _rebalance(account: _Account, evening: Evening, weights: Dict[str, float], leave_small: Decimal) -> None:
    """From weights to orders. Everything that still waits is taken back first."""
    account.withdraw()
    marks, rate = account.purse.marks, account.purse.rate
    target, alone, sales, purchases, unsent = {}, [], [], [], []
    for ticker, lot in account.lots.items():
        weight, mark = weights.get(ticker, 0.0), marks.get(ticker)
        if mark is None:
            if weight > 0:
                unsent.append((ticker, 0, account.tried("not_listed", 0)))
            continue
        have, want = evening.held[ticker], evening.whole(ticker, weight)
        target[ticker] = want
        if weight > 0 and not want:
            unsent.append((ticker, lot.minimum, account.too_dear(ticker, mark, evening.value * _decimal(weight), lot.minimum)))
        if want and have and abs(want - have) < leave_small * want:
            alone += [ticker] if want != have else []
        elif want < have:
            sales.append((ticker, lot.round_sell(have - want, have)))
        elif want > have:
            purchases.append(((want - have) * _decimal(mark) * rate.get(ticker, _ONE), ticker, lot.round_buy(want - have)))
    purchases.sort(key=lambda missing: -missing[0])                            # stable: ties in the order of the list
    for side, wanted in (("sell", sales), ("buy", [(ticker, shares) for _, ticker, shares in purchases])):
        for ticker, shares in wanted:
            if shares:
                account.send(account.wish(ticker, side, shares), shares)
    for ticker, shares, why in unsent:
        account.wish(ticker, "buy", shares, "not_sent", [why])
    account.decisions.append({"date": evening.day, "value": float(evening.value), "weights": weights, "target": target, "left_alone": alone})


# ---------------------------------------------------------------------- #
#  买入后不动
# ---------------------------------------------------------------------- #

def hold(stocks: Sequence[Holding], parts: Mapping[str, float], *, capital: float, costs: Mapping[str, BrokerConfig], exchange_cost: float, start: str,
         end: str, rates: Rates, stop: Stop = lambda: False) -> PortfolioRecord:
    """Each part of the capital is set aside on the base day. The first open that sells the stock and at which the part pays a lot decides how many
    shares it is: as many as the part pays there, everything included. What the volume leaves over is bought at the opens that follow, as far as
    the part still pays. Dividends stay cash. An order's ``tries`` have the first day of each reason only."""
    account = _Account(stocks, capital=capital, costs=costs, exchange_cost=exchange_cost, start=start, end=end, rates=rates, stop=stop)
    rows = {ticker: account.wish(ticker, "buy", 0) for ticker in account.of if parts.get(ticker, 0) > 0}
    left = {ticker: cents(_decimal(capital) * _decimal(float(parts[ticker]))) for ticker in rows}
    missing: Dict[str, int] = {}                                               # shares still to be bought, once their number is decided; 0: done
    spent, whole, share = ZERO, ZERO, None

    def note(ticker: str, tried: Dict[str, Any]) -> None:
        if all(tried["reason"] != other["reason"] for other in rows[ticker]["tries"]):
            rows[ticker]["tries"].append(tried)

    for n in account.each_day():
        if n:
            for ticker in missing:                                             # a split before the rest is bought: the rest grows too
                for action in account.of[ticker].actions:
                    if account.days[n - 1] < action.ex_date <= account.day:
                        missing[ticker] = grow_shares(missing[ticker], action.share_ratio)[0]
            for group in account.groups:
                before = {ticker: account.purse.moved.get(ticker, ZERO) for ticker in rows}
                for ticker in rows:
                    if ticker in group and missing.get(ticker) != 0:
                        _ask(account, rows[ticker], left[ticker], missing, note)
                for order, short in account.open(group):
                    ticker, got = order.symbol, int(order.filled_qty)
                    if short:
                        note(ticker, account.tried(order.reason, short))
                    if not got:
                        continue
                    if ticker not in missing:
                        rows[ticker]["shares"] = missing[ticker] = int(order.quantity)
                    missing[ticker] -= got
                    paid = before[ticker] - account.purse.moved[ticker]
                    left[ticker], spent = left[ticker] - paid, spent + paid
                    if not account.lots[ticker].round_buy(missing[ticker]):                   # all of it, or a rest that makes no lot
                        rows[ticker]["status"], missing[ticker] = "partial" if missing[ticker] else "filled", 0
        account.close()
        if n == min(SPENT_BY, len(account.days) - 1):
            there = [ticker for ticker in rows if any(row >= 0 for row in account.of[ticker].row[1:n + 1])]
            whole = sum((_decimal(float(parts[ticker])) for ticker in there), ZERO) * _decimal(capital)
            share = float(spent / whole) if whole else 0.0
    return account.record(spent=share)


def _ask(account: _Account, row: PortfolioOrder, part: Decimal, missing: Dict[str, int], note: Callable[[str, Dict[str, Any]], None]) -> None:
    """Before the open of a stock that is not all bought: an order for what its part pays there, or why there is none."""
    ticker = row["ticker"]
    stock, lot = account.of[ticker], account.lots[ticker]
    bar = stock.bar(account.n)
    if bar is None:
        if account.day < stock.first or stock.open[account.n]:
            note(ticker, account.tried("not_listed" if account.day < stock.first else "suspended", missing.get(ticker, 0)))
        return
    most = account.broker.affordable_at_open(bar, part)
    shares = min(most, lot.round_buy(missing.get(ticker, most)))
    if shares:
        account.send(row, shares)
    elif ticker in missing:                                                    # the rest no longer pays a lot
        missing[ticker], row["status"] = 0, "partial"
    else:
        note(ticker, account.too_dear(ticker, bar.open, part, 0))
