"""A second simulator of real mode, to compare the engine with. It is written from the specification (AMENDMENTS.md, the accounting
texts; the rules of an order's life from the documentation of BrokerConfig, LotRule and SimulatedBroker) and imports nothing of the
application. Slow and plain on purpose: exact fractions everywhere, one list of orders, every session worked through from the top.

    world = random_world(seed)                    # bars, sessions, events, settings and what the method does on each day
    outcome = simulate(world)                     # {"fills", "equity", "events", "trips", "interest", "status"}

What the method does is data (``world["plan"]``: {day: [instruction]}), so the engine can be given the same."""
import calendar
import random
from datetime import date, timedelta
from fractions import Fraction
from math import ceil, floor

CENT = Fraction(1, 100)


def exact(value):
    """The number as it is written: 0.1 is one tenth."""
    return value if isinstance(value, Fraction) else Fraction(value) if isinstance(value, int) else Fraction(repr(float(value)))


def half_up(value, step=CENT):
    return floor(value / step + Fraction(1, 2)) * step


def on_ticks(price, tick, up):
    """Rounded up or down to a tick; within 1e-9 of one it is that tick."""
    count = price / tick
    nearest = floor(count + Fraction(1, 2))
    if abs(count - nearest) <= count * Fraction(1, 10 ** 9):
        return nearest * tick
    return (ceil(count) if up else floor(count)) * tick


def later(day, months):
    """The same day of a later month, or its last day."""
    start = date.fromisoformat(day)
    index = start.month - 1 + months
    year, month = start.year + index // 12, index % 12 + 1
    return date(year, month, min(start.day, calendar.monthrange(year, month)[1])).isoformat()


# ------------------------------------------------------------------ #
#  The instruments: minimum and step of a purchase, tick, daily limit, resale on the same day, what is charged
# ------------------------------------------------------------------ #

KINDS = {
    "main": dict(market="cn", least=100, step=100, tick=CENT, limit=Fraction(1, 10), same_day=False, taxed=True, stamp=True, maybe_st=True),
    "chinext": dict(market="cn", least=100, step=100, tick=CENT, limit=Fraction(1, 5), same_day=False, taxed=True, stamp=True, maybe_st=False),
    "star": dict(market="cn", least=200, step=1, tick=CENT, limit=Fraction(1, 5), same_day=False, taxed=True, stamp=True, maybe_st=False),
    "gold_fund": dict(market="cn", least=100, step=100, tick=CENT / 10, limit=Fraction(1, 10), same_day=True, taxed=False, stamp=False, maybe_st=False),
    "us": dict(market="us", least=1, step=1, tick=CENT, limit=None, same_day=True, taxed=False, stamp=False, maybe_st=False),
}


class Kind:
    def __init__(self, name):
        self.__dict__.update(KINDS[name])

    def buyable(self, quantity):
        """The largest number of shares up to ``quantity`` that can be bought."""
        quantity = floor(quantity)
        return 0 if quantity < self.least else self.least + (quantity - self.least) // self.step * self.step

    def sellable(self, quantity, held):
        """May ``quantity`` of ``held`` shares be sold in one order?"""
        if not 0 < quantity <= held or quantity != floor(quantity):
            return False
        if quantity == held or quantity >= self.least and (quantity - self.least) % self.step == 0:
            return True
        odd = held % self.step if self.least == self.step else 0
        return bool(odd) and quantity >= odd and (quantity - odd) % self.step == 0

    def most_sellable(self, quantity, held, rest_of=None):
        """The largest legal sale up to ``quantity``; with ``rest_of`` the rest of that order must stay legal too."""
        quantity = min(floor(quantity), held)
        while quantity > 0:
            if self.sellable(quantity, held) and (rest_of is None or quantity == rest_of
                                                  or self.sellable(rest_of - quantity, held - quantity)):
                return quantity
            quantity -= 1
        return 0


class Order:
    def __init__(self, number, symbol, side, kind, quantity, level, day, **more):
        self.number, self.symbol, self.side, self.kind, self.quantity, self.level, self.day = number, symbol, side, kind, quantity, level, day
        self.whole = quantity is None                 # a sale of whatever is held
        self.status, self.waited = "working", 0
        self.not_before = self.share_of = self.stop = self.target = self.trailing = None
        self.holds, self.got = False, 0               # "own it from that day on", and how much of it there is
        self.protects = self.percent = self.high = None
        self.reason, self.begins, self.quiet_high = "signal", None, None
        self.__dict__.update(more)

    def works(self):
        return self.status == "working"


class Simulation:
    def __init__(self, world):
        self.world, self.set = world, world["settings"]
        self.kinds = {name: Kind(stock["kind"]) for name, stock in world["stocks"].items()}
        self.bars = {name: {day: tuple(exact(value) for value in bar) for day, bar in stock["bars"].items()} for name, stock in world["stocks"].items()}
        self.cash = exact(world["capital"])
        self.held = {name: 0 for name in world["stocks"]}
        self.mark, self.official = {}, {}
        self.owed, self.lots = [], {name: [] for name in world["stocks"]}
        self.orders, self.fills, self.events, self.equity, self.trips, self.interest = [], [], [], [], [], []
        self.open_trip, self.carried, self.bought, self.volume_used = {}, {}, {}, {}
        self.number = 0

    # -- costs and rules ------------------------------------------------- #

    def fees(self, name, side, quantity, price):
        amount, kind, rate = quantity * price, self.kinds[name], self.set
        total = max(half_up(amount * exact(rate["commission"])), exact(rate["min_commission"]))
        if kind.market == "cn" and kind.stamp:
            total += half_up(amount * exact(rate["transfer_fee"]))
            if side == "sell":
                total += half_up(amount * exact(rate["stamp_duty"]))
        return total

    def affordable(self, name, price, budget):
        """The most shares whose price and fees ``budget`` pays."""
        kind = self.kinds[name]
        quantity = kind.buyable(budget / price) if budget > 0 else 0
        while quantity > 0 and quantity * price + self.fees(name, "buy", quantity, price) > budget:
            quantity = kind.buyable(quantity - kind.step) if quantity > kind.least else 0
        return quantity

    def limits(self, name, bar):
        """(up, down) of the day, None without a limit or when the bar shows that they were others."""
        share = self.kinds[name].limit
        if share is None or name not in self.official:
            return None
        up, down = (half_up(self.official[name] * (1 + sign * share), self.kinds[name].tick) for sign in (1, -1))
        half = self.kinds[name].tick / 2
        return None if bar[1] > up + half or bar[2] < down - half else (up, down)

    def stuck(self, name, bar, side):
        """A one-price board on which this side finds nobody: at the limit, or where a 5 % limit would be if one may apply."""
        limits = self.limits(name, bar)
        if limits is None:
            return False
        if self.kinds[name].maybe_st and bar[1] == bar[2]:
            tick, step = self.kinds[name].tick, Fraction(1 if side == "buy" else -1, 20)
            narrow = half_up(self.official[name] * (1 + step), tick)
            if narrow == self.official[name]:
                narrow += tick if side == "buy" else -tick
            if bar[3] == narrow:
                return True
        return bar[0] >= limits[0] and bar[2] >= limits[0] if side == "buy" else bar[0] <= limits[1] and bar[1] <= limits[1]

    def account(self):
        return self.cash + sum(amount for _, _, amount in self.owed) + sum(self.held[name] * self.mark[name] for name in self.held if self.held[name])

    # -- the run ----------------------------------------------------------- #

    def run(self):
        stocks, plan = self.world["stocks"], self.world["plan"]
        primary = next(iter(stocks))
        opened = {}
        for name, stock in stocks.items():
            first = min(stock["bars"])
            opened.setdefault(self.kinds[name].market, set()).update(day for day in stock["sessions"] if day >= first)
        calendar_ = sorted(set().union(*opened.values()))
        base, previous, booked = self.world["base"], None, {name: "" for name in stocks}
        for day in calendar_:
            here = [name for name in stocks if day in opened[self.kinds[name].market]]
            self.today = day
            if previous is not None:
                for order in self.orders:                       # sized with what was known at the close before
                    if order.works() and order.not_before and order.symbol in here and order.not_before <= day and order.share_of and not order.holds:
                        order.quantity = self.affordable(order.symbol, self.mark[order.symbol], self.budget(order.share_of))
                days = (date.fromisoformat(day) - date.fromisoformat(previous)).days
                earned = self.cash * exact(self.set["cash_rate"]) * days / 365
                self.cash += earned
                self.interest.append((day, earned))
            for name in here:
                for action in sorted(stocks[name]["actions"], key=lambda item: item["ex_date"]):
                    if booked[name] < action["ex_date"] <= day and name in self.mark:
                        self.corporate_action(name, action, day)
                booked[name] = day
            bars = {name: self.bars[name][day] for name in here if day in self.bars[name]}
            self.match(day, here, bars)
            for due, name, amount in [item for item in self.owed if item[0] <= day]:
                self.cash += amount
                if self.set["reinvest"] and self.held[name]:
                    self.carried[name] = self.carried.get(name, 0) + amount
                    if not any(order.works() and order.kind == "reinvest" and order.symbol == name for order in self.orders):
                        self.send(name, "buy", "reinvest", 0, None, day)
            self.owed = [item for item in self.owed if item[0] > day]
            for name, bar in bars.items():
                self.mark[name] = self.official[name] = bar[3]
                for order in self.orders:
                    if order.works() and order.kind == "trailing" and order.symbol == name and order.quiet_high != day:
                        order.high = max(order.high, bar[1])
                        order.level = max(order.level, order.high * (1 - order.percent / 100))
            if day >= base:
                self.equity.append({"date": day, "cash": self.cash, "receivable": sum((amount for _, _, amount in self.owed), Fraction(0)),
                                    "shares": {name: count for name, count in self.held.items() if count},
                                    "mark": {name: self.mark[name] for name, count in self.held.items() if count}, "total": self.account()})
                previous = day
                if primary in bars:
                    for instruction in plan.get(day, ()):
                        self.obey(instruction, day)
        self.finish(calendar_[-1])
        return self

    def corporate_action(self, name, action, day):
        cash, ratio, rights, price = (exact(action.get(key, 0)) for key in ("cash", "share_ratio", "rights_ratio", "rights_price"))
        close, shares = self.mark[name], self.held[name]
        factor = (close - cash + rights * price) / (1 + ratio + rights) / close
        reference = close * factor
        dividend = half_up(shares * cash)
        grown = shares * (1 + ratio)
        whole = floor(grown)
        fraction = half_up((grown - whole) * reference)
        due = max(action.get("pay_date") or action["ex_date"], action["ex_date"])
        # Hong Kong and the US: a flat share of the dividend is kept back and never arrives. Mainland shares: a tenth of what was
        # recorded before 2013 (the record date is the session before), and then no further tax.
        kind, recorded = self.kinds[name], max((other for other in self.world["stocks"][name]["sessions"] if other < action["ex_date"]), default="")
        flat = exact(self.set["dividend_tax_rate"]) if kind.market != "cn" else Fraction(1, 10) if kind.taxed and recorded < "2013-01-01" else 0
        kept_back = half_up(dividend * flat) if self.set["dividend_tax"] == "rule" else Fraction(0)
        by_time = not (kind.market == "cn" and flat)
        for amount in (dividend - kept_back, fraction):
            if amount:
                self.owed.append((due, name, amount))
        offered = floor(shares * rights)
        taken = min(offered, floor(self.cash / price)) if offered and self.set["rights"] == "subscribe" else 0
        self.cash -= taken * price
        if shares:
            trip = self.open_trip[name]
            trip["paid"] += taken * price
            trip["dividends"] += dividend + fraction
            trip["tax"] += kept_back
            lots = self.lots[name]
            for lot in lots:
                lot["received"] += cash if by_time else 0
                lot["until_2015"] = lot.get("until_2015", 0) + (cash if by_time and recorded <= "2015-09-07" else 0)
            if whole < shares:                            # fewer shares: each lot shrinks, what it was paid stays its own
                left, before = whole, shares
                for lot in lots:
                    kept = lot["shares"] * whole // shares if lot is not lots[-1] else left
                    before -= lot["shares"]
                    for paid in ("received", "until_2015"):
                        lot[paid] = lot.get(paid, 0) * lot["shares"] / kept if kept else 0
                    lot["shares"], left = kept, left - kept
            elif whole > shares:
                lots.append({"day": action["ex_date"], "shares": whole - shares, "received": Fraction(0)})
            if taken:
                lots.append({"day": action["ex_date"], "shares": taken, "received": Fraction(0)})
        now = whole + taken
        for order in self.orders:
            if not order.works() or order.symbol != name:
                continue
            if order.level is not None:
                order.level *= factor
            if order.high is not None:
                order.high *= factor
            if order.whole or order.kind == "reinvest":
                continue
            if order.side == "buy":
                order.quantity = floor(order.quantity * (1 + ratio))
            elif order.quantity >= shares:
                order.quantity = now
            else:
                order.quantity = self.kinds[name].most_sellable(floor(order.quantity * (1 + ratio)), now)
            if order.side == "sell" and order.quantity <= 0:
                order.status = "cancelled"
        self.held[name], self.mark[name] = now, reference
        self.official[name] = half_up(reference, self.kinds[name].tick)
        if shares and not now:
            self.flat(name, day)
        self.events.append({"date": day, "symbol": name, "factor": factor, "before": shares, "after": now, "dividend": dividend,
                            "fraction": fraction, "due": due, "offered": offered, "taken": taken,
                            "lost": half_up((offered - taken) * (reference - price)) if offered > taken else Fraction(0)})

    # -- matching ------------------------------------------------------------ #

    def match(self, day, here, bars):
        self.sold_out, self.volume_used, self.bought = set(), {}, {}
        for order in self.orders:                             # sessions without a bar
            if order.works() and order.symbol in here and order.symbol not in bars and order.day < day:
                if order.side == "buy" and order.kind != "reinvest" and not order.not_before:
                    order.status = "expired"
        ready = [order for order in self.orders if order.works() and order.symbol in bars and order.day < day
                 and not (order.not_before and day < order.not_before) and not (order.begins and day <= order.begins)]
        sells = [order for order in ready if order.side == "sell"]
        buys = [order for order in ready if order.side == "buy"]
        opens = {name: bar[0] for name, bar in bars.items()}

        def gapped(order):
            return opens[order.symbol] <= self.compare(order)

        def above(order):
            return opens[order.symbol] >= self.compare(order)

        stops = sorted((order for order in sells if order.kind in ("stop", "trailing")), key=lambda order: -order.level)
        rises = [order for order in sells if order.kind in ("target", "limit")]
        # The open: sales, then purchases.
        for order in [order for order in sells if order.kind == "market"] + [order for order in stops if gapped(order)] + \
                [order for order in rises if above(order)]:
            if order.works() and (self.held[order.symbol] or order.kind in ("market", "limit")):
                self.sell(order, bars[order.symbol], day, "open", opens[order.symbol])
        fresh = []
        for order in [order for order in buys if order.kind in ("market", "reinvest")] + \
                [order for order in buys if order.kind == "limit" and gapped(order)]:
            before = self.held[order.symbol]
            if not order.works():
                continue                                      # sold from at this open: it does not go on
            if order.holds:
                fill = self.own(order, bars[order.symbol], day)
            else:
                fill = self.buy(order, bars[order.symbol], day, "open", opens[order.symbol])
            if fill and not before:                           # exits that were waiting for a position meet the rest of the day
                fresh += [other for other in stops + rises if other.symbol == order.symbol and other.works() and other.kind != "limit"
                          and (gapped(other) if other.kind != "target" else above(other))]
            fresh += self.protect(order, fill, day) if fill else []
        # Inside the bar: stops, then what waits for a higher price, then purchases below the open.
        waiting = [order for order in stops + rises if order.works() and order not in fresh and not (
            gapped(order) if order.kind in ("stop", "trailing") else above(order))] + fresh
        falls = sorted((order for order in waiting if order.kind in ("stop", "trailing")), key=lambda order: -order.level)
        for order in [order for order in falls if gapped(order)] + [order for order in waiting if order.kind == "target" and order in fresh and above(order)] + \
                [order for order in falls if not gapped(order)]:
            bar = bars[order.symbol]
            if not order.works() or not self.held[order.symbol]:
                continue
            if order.kind == "target":
                self.sell(order, bar, day, "open", bar[0])
            elif bar[2] <= self.compare(order):
                self.sell(order, bar, day, "open" if gapped(order) else "inside", min(bar[0], self.compare(order)))
        for order in sorted((order for order in waiting if order.kind in ("target", "limit")), key=lambda order: order.level):
            bar = bars[order.symbol]
            if order.works() and not above(order):
                if bar[1] >= self.compare(order):
                    if self.held[order.symbol] or order.kind == "limit":
                        self.sell(order, bar, day, "inside", max(bar[0], self.compare(order)))
                elif order.kind == "limit" and not self.kinds[order.symbol].sellable(min(order.quantity, self.held[order.symbol]), self.held[order.symbol]):
                    order.status = "cancelled"                # nothing to sell (sold out on this bar, never held), or no legal sale
                elif order.kind == "limit":
                    self.wait(order, bar, "sell")
        for order in sorted((order for order in buys if order.kind == "limit" and order.works() and not gapped(order)), key=lambda order: -order.level):
            bar, name = bars[order.symbol], order.symbol
            if bar[2] > self.compare(order):
                self.wait(order, bar, "buy")
                continue
            before = self.held[name]
            fill = self.buy(order, bar, day, "inside", self.compare(order))
            if fill:
                self.inside_purchase(order, fill, bar, day, before)
        for order in self.orders:
            if order.works() and order.side == "sell" and order.kind in ("stop", "trailing", "target") and order.symbol in self.sold_out \
                    and not self.held[order.symbol]:
                order.status = "cancelled"
        for made in [order for order in self.orders if order.works() and order.begins == day]:
            self.replace(made)

    def compare(self, order):
        """The level on the tick: stops and buy limits down, targets and sell limits up."""
        up = order.side == "sell" and order.kind in ("target", "limit")
        return on_ticks(order.level, self.kinds[order.symbol].tick, up)

    def wait(self, order, bar, side):
        """A bar went by without a fill: a purchase ends, a sale has 20 such bars. A bar without trading counts for no sale."""
        if order.not_before:
            return
        order.waited += 1
        if side == "buy" or order.waited >= self.set["sell_retry_bars"]:
            order.status = "expired"

    def paid_price(self, order, bar, basis):
        slip, tick = exact(self.set["slippage"]), self.kinds[order.symbol].tick
        price = basis
        if order.kind in ("market", "reinvest", "stop", "trailing"):
            price = on_ticks(basis * (1 + slip), tick, True) if order.side == "buy" else on_ticks(basis * (1 - slip), tick, False)
        price = min(max(price, bar[2]), bar[1])
        limits = self.limits(order.symbol, bar)
        if limits:
            price = min(price, limits[0]) if order.side == "buy" else max(price, limits[1])
        return price

    def volume_left(self, order, bar, price, phase):
        limits, share = self.limits(order.symbol, bar), Fraction(1, 10)
        if limits:
            reached = price >= limits[0] or phase == "inside" and bar[1] >= limits[0] if order.side == "buy" else \
                price <= limits[1] or phase == "inside" and bar[2] <= limits[1]
            share = Fraction(3, 100) if reached else share
        return max(bar[4] * share - self.volume_used.get(order.symbol, 0), 0)

    def buy(self, order, bar, day, phase, basis):
        """The fill, or None (then the order waits or ends)."""
        name = order.symbol
        kind = self.kinds[name]
        if order.not_before and not order.quantity:
            return None
        if order.kind == "reinvest" and name not in self.carried:                    # sold out, perhaps bought again since
            order.status = "cancelled"
            return None
        quantity, price = 0, self.paid_price(order, bar, basis)
        if not self.stuck(name, bar, "buy"):
            wanted = order.quantity if order.kind != "reinvest" else self.affordable(name, price, min(self.carried[name], self.cash))
            quantity = kind.buyable(min(wanted, self.volume_left(order, bar, price, phase)))
            if quantity and quantity * price + self.fees(name, "buy", quantity, price) > self.cash:
                quantity = min(quantity, self.affordable(name, price, self.cash))
        if not quantity:
            self.wait(order, bar, "buy")
            return None
        order.status = "filled" if order.kind == "reinvest" or quantity == order.quantity else "partial"
        return self.book_purchase(order, quantity, price, basis, day, phase)

    def own(self, order, bar, day):
        """Own the stock from that day on: the first open that sells any says how many shares the money is, and the opens after it bring
        what was missing, until all of them are there or the money pays no further lot."""
        name, fill, pays = order.symbol, None, None
        kind = self.kinds[name]
        if not self.stuck(name, bar, "buy"):
            price = self.paid_price(order, bar, bar[0])
            wanted = order.quantity if order.got else self.affordable(name, price, self.budget(order.share_of))
            quantity = kind.buyable(min(wanted, self.volume_left(order, bar, price, "open")))
            quantity = min(quantity, self.affordable(name, price, self.cash))
            if quantity:
                fill = self.book_purchase(order, quantity, price, bar[0], day, "open")
                order.got, order.quantity = order.got + quantity, wanted - quantity
            pays = self.affordable(name, price, self.cash)
        if order.got and (not kind.buyable(order.quantity) or pays == 0):
            order.status = "filled"
        return fill

    def over(self, name):
        """The stock was sold or is about to be: nobody goes on buying it."""
        for order in self.orders:
            if order.works() and order.holds and order.got and order.symbol == name:
                order.status = "cancelled"

    def book_purchase(self, order, quantity, price, basis, day, phase):
        name = order.symbol
        fees = self.fees(name, "buy", quantity, price)
        self.cash -= quantity * price + fees
        if order.kind == "reinvest":
            self.carried[name] -= quantity * price + fees
        self.held[name] += quantity
        self.bought[name] = self.bought.get(name, 0) + quantity
        self.volume_used[name] = self.volume_used.get(name, 0) + quantity
        self.lots[name].append({"day": day, "shares": quantity, "received": Fraction(0)})
        trip = self.open_trip.setdefault(name, {"symbol": name, "paid": Fraction(0), "got": Fraction(0), "dividends": Fraction(0), "tax": Fraction(0)})
        trip["paid"] += quantity * price + fees
        fill = {"date": day, "symbol": name, "side": "buy", "quantity": quantity, "price": price, "basis": basis, "fees": fees, "tax": Fraction(0),
                "phase": phase, "reason": "reinvest" if order.kind == "reinvest" else "signal", "ambiguous": False}
        self.fills.append(fill)
        return fill

    def sell(self, order, bar, day, phase, basis):
        """Sell what can be sold. A stop that could not sell everything goes on as a market sale."""
        name, kind, held = order.symbol, self.kinds[order.symbol], self.held[order.symbol]
        if not held:                                          # sold out earlier in this bar, or never held
            order.status = "cancelled" if name in self.sold_out else "rejected"
            return
        wanted = held if order.whole else min(order.quantity, held)
        if not kind.sellable(wanted, held):
            order.status = "rejected"
            return
        price, quantity = self.paid_price(order, bar, basis), 0
        free = held if kind.same_day else held - self.bought.get(name, 0)
        if free > 0 and not self.stuck(name, bar, "sell"):
            most = min(self.volume_left(order, bar, price, phase), free)
            quantity = wanted if most >= wanted else kind.most_sellable(most, held, rest_of=wanted)
        if quantity:
            self.book_sale(name, quantity, price, basis, day, phase, order.kind if order.kind in ("stop", "trailing", "target") else order.reason)
            self.volume_used[name] = self.volume_used.get(name, 0) + quantity
            if not order.whole:
                order.quantity -= quantity
        if not self.held[name] or not order.whole and order.quantity <= 0:
            order.status = "filled"
        elif order.kind in ("stop", "trailing"):
            order.status = "triggered"
            self.over(name)
            rest = self.send(name, "sell", "market", wanted - quantity, None, day, reason=order.kind)
            rest.waited = 0
            for other in self.orders:                         # the other line of the same purchase protects nothing any more
                if other.works() and order.protects is not None and other.protects == order.protects and other.kind in ("stop", "trailing"):
                    other.status = "cancelled"
        elif order.kind != "target":
            self.wait(order, bar, "sell")

    def book_sale(self, name, quantity, price, basis, day, phase, reason):
        fees, tax, left = self.fees(name, "sell", quantity, price), Fraction(0), quantity
        lots = self.lots[name]
        while left:
            used = min(left, lots[0]["shares"])
            bought = lots[0]["day"]
            rate = Fraction(1, 5) if day <= later(bought, 1) else Fraction(1, 10) if day <= later(bought, 12) else 0
            if self.set["dividend_tax"] == "rule" and self.kinds[name].taxed:
                tax += used * (lots[0]["received"] * rate if rate else lots[0].get("until_2015", 0) / 20)
            lots[0]["shares"] -= used
            left -= used
            if not lots[0]["shares"]:
                lots.pop(0)
        tax = half_up(tax)
        self.cash += quantity * price - fees - tax
        self.held[name] -= quantity
        self.over(name)
        trip = self.open_trip[name]
        trip["got"] += quantity * price - fees
        trip["tax"] += tax
        self.fills.append({"date": day, "symbol": name, "side": "sell", "quantity": quantity, "price": price, "basis": basis, "fees": fees, "tax": tax,
                           "phase": phase, "reason": reason, "ambiguous": False})
        if not self.held[name]:
            self.sold_out.add(name)
            self.flat(name, day)

    def flat(self, name, day):
        self.trips.append({**self.open_trip.pop(name), "closed": day})
        self.carried.pop(name, None)
        self.lots[name] = []
        for order in self.orders:
            if order.works() and order.symbol == name and order.protects is not None:
                order.status = "cancelled"

    # -- exits that come with a purchase --------------------------------------- #

    def protect(self, order, fill, day):
        """Stop, trailing line and target from the fill price. Returned: those that work on this day already."""
        made = []
        for kind, percent in (("stop", order.stop), ("trailing", order.trailing), ("target", order.target)):
            if percent:
                share = exact(percent) / 100
                level = fill["price"] * (1 + share if kind == "target" else 1 - share)
                made.append(self.send(order.symbol, "sell", kind, None, level, day, protects=order.number, percent=exact(percent), high=fill["price"],
                                      quiet_high=day if fill["phase"] == "inside" else None))
        if self.kinds[order.symbol].same_day:
            for item in made:
                self.replace(item)
            return made
        for item in made:
            item.begins = day
        return []

    def replace(self, made):
        """One exit of a kind works for a position: the latest purchase's."""
        for other in self.orders:
            if other.works() and other is not made and other.symbol == made.symbol and other.side == "sell" and other.kind == made.kind \
                    and other.kind in ("stop", "trailing", "target") and other.number < made.number:
                other.status = "cancelled"

    def inside_purchase(self, order, fill, bar, day, before):
        """Bought below the open: the low came after the purchase or with it, the high nobody knows; the close decides."""
        name = order.symbol
        exits = self.protect(order, fill, day)
        if not before and self.kinds[name].same_day:
            exits += [other for other in self.orders if other.works() and other.symbol == name and other.side == "sell" and other.protects is None
                      and other.kind in ("stop", "target") and other.day < day]
        sold = False
        for item in sorted((item for item in exits if item.kind in ("stop", "trailing")), key=lambda item: -item.level):
            if item.works() and self.held[name] and bar[2] <= self.compare(item):
                self.sell(item, bar, day, "inside", min(fill["price"], self.compare(item)))
                sold = True
        for item in [item for item in exits if item.kind == "target"]:
            if item.works() and self.held[name] and bar[3] >= self.compare(item):
                self.sell(item, bar, day, "inside", max(fill["price"], self.compare(item)))
                sold = True
        fill["ambiguous"] = not sold and any(item.kind == "target" and item.protects is not None and bar[1] >= self.compare(item) > bar[3] for item in exits)

    # -- what the method does ----------------------------------------------------- #

    def send(self, name, side, kind, quantity, level, day, **more):
        self.number += 1
        self.orders.append(Order(self.number, name, side, kind, quantity, level, day, **more))
        return self.orders[-1]

    def budget(self, share_of):
        what, share = share_of
        return self.cash * exact(share) if what == "cash" else min(self.cash, exact(share) * self.account())

    def obey(self, instruction, day):
        what, name, given = instruction
        if name not in self.mark:
            return
        if what == "buy":
            size, value = given["size"]
            quantity = value if size == "shares" else self.affordable(name, self.mark[name], self.budget((size, value)))
            if quantity or given.get("not_before") and size != "shares":
                holds = size == "account" and given["kind"] == "market" and bool(given.get("not_before")) and not any(
                    given.get(name) for name in ("stop_pct", "target_pct", "trailing_pct"))
                self.send(name, "buy", given["kind"], quantity, None if given["kind"] == "market" else exact(given["level"]), day,
                          share_of=None if size == "shares" else (size, value), not_before=given.get("not_before"), stop=given.get("stop_pct"),
                          target=given.get("target_pct"), trailing=given.get("trailing_pct"), holds=holds)
        elif what == "sell":
            quantity = given["shares"] if given["shares"] is not None else self.held[name]
            if quantity:
                self.send(name, "sell", given["kind"], quantity, None if given["kind"] == "market" else exact(given["level"]), day,
                          reason=given.get("reason") or "signal")
                self.over(name)
        elif what == "close" and self.held[name]:          # everything at the next open: what waits for a price is withdrawn, what goes to the open stays
            left = self.held[name]
            for order in self.orders:
                if order.works() and order.symbol == name and order.side == "sell":
                    if order.kind == "limit":
                        order.status = "cancelled"
                    elif order.kind == "market":
                        left -= order.quantity
            if left > 0:
                self.send(name, "sell", "market", left, None, day, reason=given.get("reason") or "signal")
                self.over(name)
        elif what in ("stop", "target"):
            for order in self.orders:
                if order.works() and order.symbol == name and order.kind == what:
                    order.status = "cancelled"
            self.send(name, "sell", what, given["shares"], exact(given["level"]), day)
        elif what == "cancel":
            for order in self.orders:
                if order.works() and order.symbol == name and order.kind != "reinvest":
                    order.status = "cancelled"

    def finish(self, day):
        """The end valuation: at the mark, with the fees and the dividend tax of a sale on the last session of the run."""
        self.volume_used, self.sold_out = {}, set()
        for name in self.world["stocks"]:
            if self.held[name]:
                self.book_sale(name, self.held[name], self.mark[name], self.mark[name], day, "end", "end_mark")
        self.final = self.account()


def simulate(world):
    return Simulation(world).run()


# ------------------------------------------------------------------ #
#  Random markets
# ------------------------------------------------------------------ #

SYMBOLS = {"main": "600000", "chinext": "300750", "star": "688981", "gold_fund": "518880", "us": "US:TEST"}


NEW_YEAR = ("2013-01-01", "2013-01-02", "2013-01-03")       # closed: the last record date of 2012 has its ex-date on the 4th


def weekdays(count, start="2024-01-02"):
    day, out = date.fromisoformat(start), []
    while len(out) < count:
        if day.weekday() < 5 and day.isoformat() not in NEW_YEAR:
            out.append(day.isoformat())
        day += timedelta(days=1)
    return out


def random_actions(dice, sessions, kind):
    """What the company does: (day of the event, amounts as shares of the price then)."""
    out = {}
    for _ in range(dice.choice([0, 1, 1, 2, 3])):
        day, what = dice.choice(sessions[1:]), dice.random()
        action = {}
        if what < 0.55:
            action["cash_part"] = dice.choice([0.004, 0.02, 0.06])
        if what > 0.35:
            action["share_ratio"] = dice.choice([0.1, 0.3, 0.5, 1.0, 2.0] if kind != "us" else [0.5, 1.0, 3.0, -0.5, -0.9, 0.05])
        if kind in ("main", "chinext") and dice.random() < 0.25:
            action["rights_ratio"], action["rights_part"] = dice.choice([0.1, 0.3]), dice.choice([0.6, 0.8])
        if dice.random() < 0.6:
            action["pay_date"] = (date.fromisoformat(day) + timedelta(days=dice.choice([0, 1, 5, 20]))).isoformat()
        if dice.random() < 0.2:                               # an ex-date on a day the exchange was closed
            day = (date.fromisoformat(day) - timedelta(days=dice.choice([1, 2]))).isoformat()
        out[day] = action
    return out


def random_stock(dice, kind, sessions):
    """Bars on ticks inside the limits of the day, halts, one-price boards, days with little trading, and events."""
    rules, tick = KINDS[kind], float(KINDS[kind]["tick"])
    places = 3 if tick < 0.01 else 2
    close = round(dice.choice([3.0, 12.0, 47.0, 160.0] + [1.9, 5.0] * (kind == "main")) * dice.uniform(0.8, 1.25), places)
    planned, actions, bars = random_actions(dice, sessions, kind), [], {}
    halted = set()
    for _ in range(dice.choice([0, 0, 1, 2])):
        first, length = dice.randrange(2, len(sessions)), dice.choice([1, 2, 4, 9])
        halted.update(sessions[first:first + length])
    mark, wild = close, dice.choice([0.008, 0.02, 0.04])
    before = ""
    for session in sessions:
        for day in sorted(day for day in planned if before < day <= session):
            if not bars:
                continue
            given = planned[day]
            action = {"ex_date": day, "share_ratio": given.get("share_ratio", 0.0), "cash": round(mark * given.get("cash_part", 0.0), 3),
                      "rights_ratio": given.get("rights_ratio", 0.0), "rights_price": round(mark * given.get("rights_part", 0.0), 2),
                      "pay_date": given.get("pay_date")}
            actions.append(action)
            mark = (mark - action["cash"] + action["rights_ratio"] * action["rights_price"]) / (1 + action["share_ratio"] + action["rights_ratio"])
        before = session
        if session in halted:
            continue
        reference = floor(mark / tick + 0.5) * tick
        low_end, high_end = tick, 1e9
        if rules["limit"]:
            low_end, high_end = (float(half_up(exact(round(reference, places)) * (1 + sign * rules["limit"]), rules["tick"])) for sign in (-1, 1))
        inside = lambda price: round(min(max(round(price / tick) * tick, low_end), high_end), places)          # noqa: E731
        open_, close = inside(reference * (1 + dice.gauss(0, wild / 2))), inside(reference * (1 + dice.gauss(0, wild)))
        high = inside(max(open_, close) * (1 + abs(dice.gauss(0, wild / 2))))
        low = inside(min(open_, close) * (1 - abs(dice.gauss(0, wild / 2))))
        board = dice.random()
        if rules["limit"] and board < 0.08:
            end = high_end if board < 0.04 else low_end
            if board < 0.02 or 0.04 <= board < 0.06:
                open_ = high = low = close = round(end, places)
            elif end == high_end:
                high = close = round(end, places)
            else:
                low = close = round(end, places)
        elif board > 0.985:
            open_ = high = low = close                         # one price all day, somewhere
        elif board > 0.94 and rules["maybe_st"]:               # the limit of an ST share, or a cent beside it
            open_ = high = low = close = inside(float(half_up(exact(round(reference, places)) * Fraction(dice.choice([19, 21]), 20))) + dice.choice([0, 0, 0.01, -0.01]))
        bars[session] = (open_, max(high, open_, close), min(low, open_, close), close, dice.choice([800, 5_000, 60_000, 3_000_000, 3_000_000, 3_000_000]))
        mark = close
    return {"kind": kind, "bars": bars, "sessions": list(sessions), "actions": actions}


def random_instruction(dice, name, stock, close, day, sessions):
    """One thing the method does at the close of ``day``."""
    what = dice.choice(["buy", "buy", "buy", "sell", "close", "stop", "target", "cancel"])
    shares = dice.choice([None, None, 100, 200, 300, 1000, 137])
    if what == "buy":
        kind = dice.choice(["market", "market", "limit"])
        size = dice.choice([("shares", dice.choice([100, 200, 250, 1000, 5000, 321])), ("cash", dice.choice([0.3, 0.95, 1.0])), ("account", dice.choice([0.25, 0.5, 1.0]))])
        given = {"kind": kind, "size": size}
        if kind == "limit":
            given["level"] = round(close * dice.choice([0.95, 0.98, 0.995, 1.0, 1.02]), 3)
        if dice.random() < 0.5:
            given["stop_pct"] = dice.choice([2, 5, 8, 12.5])
        if dice.random() < 0.35:
            given["target_pct"] = dice.choice([2, 6, 15])
        if dice.random() < 0.3:
            given["trailing_pct"] = dice.choice([3, 7.5])
        if kind == "market" and dice.random() < 0.15:
            given["not_before"] = (date.fromisoformat(day) + timedelta(days=dice.choice([1, 3, 10, 30]))).isoformat()
        if dice.random() < 0.12:                               # own it from some day on, whatever number of days that takes
            given = {"kind": "market", "size": ("account", dice.choice([0.4, 1.0, 1.0])),
                     "not_before": (date.fromisoformat(day) + timedelta(days=dice.choice([1, 1, 5, 20]))).isoformat()}
        return ("buy", name, given)
    if what == "sell":
        kind = dice.choice(["market", "limit"])
        return ("sell", name, {"kind": kind, "shares": shares, "level": round(close * dice.choice([0.99, 1.01, 1.03]), 3) if kind == "limit" else None,
                               "reason": dice.choice([None, "max_hold"])})
    if what in ("stop", "target"):
        level = close * (dice.choice([0.9, 0.96, 0.99]) if what == "stop" else dice.choice([1.01, 1.04, 1.1]))
        return (what, name, {"level": round(level, 3), "shares": dice.choice([None, None, 100, 300])})
    return (what, name, {"reason": dice.choice([None, "max_hold"])} if what == "close" else {})


def random_world(seed):
    dice = random.Random(seed)
    early = dice.random() < 0.2                                # the winter in which the dividend tax changed; what is newer than that stays out
    sessions = weekdays(dice.choice([40, 90, 330]), "2012-11-01") if early else weekdays(dice.choice([12, 40, 90]) if seed % 7 else 290)
    kinds = [dice.choice(["main", "main", "chinext", "star", "gold_fund", "us", "us"] if not early else ["main", "main", "us"])]
    if dice.random() < 0.3:
        kinds.append(dice.choice([kind for kind in (("main", "us", "gold_fund", "star") if not early else ("main", "us")) if kind != kinds[0]]))
    stocks = {}
    for kind in kinds:
        closed = set(dice.sample(sessions[1:], len(sessions) // 15)) if kind == "us" else set()
        stock = random_stock(dice, kind, [day for day in sessions if day not in closed])
        # Below a dollar the ticks of the US are finer, and a mainland limit of a cent or less has rules of its own.
        while min(bar[2] for bar in stock["bars"].values()) < (1.5 if kind == "us" else 0.5):
            stock = random_stock(dice, kind, [day for day in sessions if day not in closed])
        stocks[SYMBOLS[kind]] = stock
    # Two mainland stocks share one calendar.
    plan, busy = {}, dice.choice([0.1, 0.3, 0.6])
    primary = next(iter(stocks))
    closes = {name: stock["bars"][min(stock["bars"])][3] for name, stock in stocks.items()}
    for day in sessions:
        for name, stock in stocks.items():
            closes[name] = stock["bars"][day][3] if day in stock["bars"] else closes[name]
        if day in stocks[primary]["bars"] and dice.random() < busy:
            plan[day] = [random_instruction(dice, name, stocks[name], closes[name], day, sessions)
                         for name in dice.choices(list(stocks), k=dice.choice([1, 1, 2, 3]))]
    fees = dice.random() < 0.7
    return {
        "seed": seed, "capital": dice.choice([10_000, 100_000, 1_000_000]), "base": min(stocks[primary]["bars"]), "stocks": stocks, "plan": plan,
        "settings": {
            "commission": 0.0003 if fees else 0.0, "min_commission": 5.0 if fees and dice.random() < 0.5 else 0.0,
            "transfer_fee": 0.00001 if fees else 0.0, "stamp_duty": 0.0005 if fees else 0.0, "slippage": dice.choice([0.0, 0.0002, 0.003]),
            "dividend_tax": dice.choice(["none", "rule"]), "dividend_tax_rate": dice.choice([0.0, 0.1, 0.28]), "reinvest": dice.random() < 0.3,
            "rights": dice.choice(["subscribe", "subscribe", "skip"]), "cash_rate": dice.choice([0.0, 0.0365]),
            "sell_retry_bars": dice.choice([20, 20, 3])}}
