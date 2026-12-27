"""The shared examples (golden/ledger.json) are right in themselves: every price, share, fee, tax, interest and total is worked
out again here with exact fractions from the inputs of a case, by code that shares nothing with the application."""
import calendar
import json
from datetime import date
from fractions import Fraction
from math import ceil, floor

import pytest

from tests.backtesting.golden import PATH, golden, ledger, ledgers, market_data

DATA = golden()
IDS = [case["id"] for case in DATA["ledgers"]]
TICK = Fraction(1, 100)


def exact(value):
    return Fraction(str(value))


def half_up(value, step=TICK):
    return floor(value / step + Fraction(1, 2)) * step


def shown(value, places=6):
    """A number as the file writes it: rounded, a whole one without a point."""
    value = round(float(value), places)
    return int(value) if value == int(value) else value


def price_of(side, kind, level, bar, slippage=0, limit_up=None, limit_down=None):
    """The fill price of one order against one bar, or None (AMENDMENTS.md, "fills in real mode")."""
    open_, high, low = (exact(value) for value in bar[:3])
    if kind == "market":
        price = open_
    elif kind == "stop" or side == "buy":                                         # a stop and a buy limit: rounded down
        level = floor(exact(level) / TICK) * TICK
        if low > level:
            return None
        price = min(open_, level)
    else:                                                                         # a target and a sell limit: rounded up
        level = ceil(exact(level) / TICK) * TICK
        if high < level:
            return None
        price = max(open_, level)
    if kind in ("market", "stop"):
        price = ceil(price * (1 + exact(slippage)) / TICK) * TICK if side == "buy" else floor(price * (1 - exact(slippage)) / TICK) * TICK
    price = min(max(price, low), high)
    if limit_up is not None:
        price = min(price, exact(limit_up)) if side == "buy" else max(price, exact(limit_down))
    return price


# ------------------------------------------------------------------ #
#  The small tables
# ------------------------------------------------------------------ #

def test_the_file_is_the_whole_set():
    assert set(DATA) == {"format", "about", "fees", "prices", "ex_date_limits", "entry_day", "as_of", "base", "ledgers"}
    assert len(DATA["prices"]) == 15 and len(DATA["entry_day"]) == 9 and len(IDS) == len(set(IDS)) == 19
    assert ledger("L4") == ledger("L4_split_in_halt") == next(case for case in ledgers() if case["id"].startswith("L4_"))
    shapes = [{key: sorted(case[key]) for key in ("input", "expected")} for case in DATA["ledgers"]]
    assert all(shape == shapes[0] for shape in shapes), "one format: every case has every field"
    for name in ("equity", "fills", "events", "round_trips", "unfilled"):
        assert len({tuple(row) for case in DATA["ledgers"] for row in case["expected"][name]}) == 1, name
    assert json.loads(PATH.read_text("utf8")) == DATA


@pytest.mark.parametrize("row", DATA["prices"], ids=lambda row: row["id"])
def test_prices(row):
    price = price_of(row["side"], row["type"], row["level"], (row["open"], row["high"], row["low"]), row["slippage_pct"],
                     row["limit_up"], row["limit_down"])
    assert (None if price is None else shown(price)) == row["price"]


def test_limits_of_an_ex_date_start_from_the_reference_price():
    row = DATA["ex_date_limits"]
    reference, share = exact(row["prev_close"]) - exact(row["cash"]), exact(row["limit_pct"])
    assert [shown(half_up(value)) for value in (reference, reference * (1 + share), reference * (1 - share))] == \
        [row["reference"], row["limit_up"], row["limit_down"]]


@pytest.mark.parametrize("row", DATA["entry_day"], ids=lambda row: row["id"])
def test_exits_on_the_day_of_the_purchase(row):
    open_, high, low, close = (exact(value) for value in row["bar"])
    fill = price_of("buy", row["type"], row["level"], row["bar"])
    assert shown(fill) == row["fill"]
    level = lambda name, sign: None if row[name] is None else fill * (1 + sign * exact(row[name]) / 100)          # noqa: E731
    stop, target, trailing = level("stop_pct", -1), level("target_pct", 1), level("trailing_pct", -1)
    at_open = fill == open_
    found, ambiguous = (None, None, None), False
    if row["market"] != "CN":                                                      # T+1: the levels begin on the next session
        # Below the limit the low counts whenever the purchase was: the price passed the limit first.
        if stop is not None and low <= stop:
            found = ("same", stop, "stop")
        elif trailing is not None and low <= trailing:
            found = ("same", trailing, "trailing")
        elif target is not None and (high if at_open else close) >= target:
            found = ("same", target, "target")
        elif target is not None and high >= target:
            ambiguous = True
    if found[0] is None and row["next_bar"]:
        line = max(trailing, high * (1 - exact(row["trailing_pct"]) / 100)) if trailing is not None else stop
        if exact(row["next_bar"][2]) <= line:
            found = ("next", min(exact(row["next_bar"][0]), line), "trailing" if trailing is not None else "stop")
    assert [found[0], None if found[1] is None else shown(found[1]), found[2], ambiguous] == \
        [row["exit_day"], row["exit"], row["reason"], row["ambiguous"]]


def test_as_of_values():
    table = DATA["as_of"]
    close, high, low, volume = ([exact(value) for value in table[name]] for name in ("close", "high", "low", "volume"))
    event = table["event"]
    at = event["before_bar"] - 1
    reference = (close[at - 1] - exact(event["cash"])) / (1 + exact(event["share_ratio"]))
    assert shown(reference) == event["reference"] and shown(reference / close[at - 1]) == event["price_factor"]
    growth = [Fraction(1)] * at + [close[at - 1] / reference] * (len(close) - at)
    shares = [Fraction(1)] * at + [1 + exact(event["share_ratio"])] * (len(close) - at)
    assert [shown(value) for value in growth] == table["F"] and [shown(value) for value in shares] == table["S"]
    up_close, up_high, up_low = ([value * f for value, f in zip(row, growth)] for row in (close, high, low))
    flow = [value / s for value, s in zip(volume, shares)]
    ranges = [max(up_high[i] - up_low[i], abs(up_high[i] - up_close[i - 1]), abs(up_low[i] - up_close[i - 1])) for i in range(1, len(close))]
    atr, ema = [None, None, (ranges[0] + ranges[1]) / 2], [up_close[0]]
    for value in ranges[2:]:
        atr.append((atr[-1] + value) / 2)
    for value in up_close[1:]:
        ema.append(value * Fraction(2, 3) + ema[-1] * Fraction(1, 3))
    for bar, seen in table["seen_at_bar"].items():
        t = int(bar) - 1
        assert seen == {
            "close": [shown(value / growth[t]) for value in up_close[:t + 1]],
            "volume": [shown(value * shares[t]) for value in flow[:t + 1]],
            "sma3": shown(sum(up_close[t - 2:t + 1]) / 3 / growth[t]),
            "sma3_offset_1": shown(sum(up_close[t - 3:t]) / 3 / growth[t]) if t >= 3 else None,
            "ema2": shown(ema[t] / growth[t]), "atr2": shown(atr[t] / growth[t]),
            "change_pct_1": shown((up_close[t] / up_close[t - 1] - 1) * 100, 4),
            "volume_sma3": shown(sum(flow[t - 2:t + 1]) / 3 * shares[t]),
            "highest_close_2": shown(max(up_close[t - 2:t]) / growth[t])}, bar


def test_base_of_returns():
    row = DATA["base"]
    capital, before, first = exact(row["capital"]), row["last_bar_before"], row["first_session"]
    lots = lambda price: floor(capital / exact(price) / row["lot"]) * row["lot"]                                  # noqa: E731
    assert (lots(before["close"]), lots(first["open"])) == (row["planned_shares"], row["shares"])
    cash = capital - row["shares"] * exact(first["open"])
    total = cash + row["shares"] * exact(first["close"])
    assert shown(cash) == row["cash"] and row["base_date"] == before["date"]
    assert row["equity"] == [[before["date"], shown(capital)], [first["date"], shown(total)]]
    assert shown(total / capital - 1) == row["first_daily_return"] and row["daily_returns"] == len(row["equity"]) - 1


# ------------------------------------------------------------------ #
#  The ledgers
# ------------------------------------------------------------------ #

def months_later(day, months):
    year, month = divmod(day.year * 12 + day.month - 1 + months, 12)
    return date(year, month + 1, min(day.day, calendar.monthrange(year, month + 1)[1]))


class Replay:
    """Walks the sessions of a case. The file says which orders filled and how many shares; everything else is worked out."""

    def __init__(self, case):
        self.given, self.expected = case["input"], case["expected"]
        self.rates = {name: exact(value) for name, value in DATA["fees"][self.given["fees"]].items()}
        self.cash, self.held, self.mark = exact(self.given["capital"]), 0, None
        self.lots, self.owed, self.working = [], [], {}        # [bought, shares, dividends per share]; [due, amount]; id: order
        self.stop, self.stopped_from, self.interest, self.carry = None, None, Fraction(0), Fraction(0)
        self.equity, self.fills, self.events, self.trips, self.unfilled = [], [], [], [], []
        self.new_trip()

    def new_trip(self):
        self.trip = dict.fromkeys(("paid", "got", "dividends", "fractions", "tax"), Fraction(0))

    def run(self):
        sessions, before = self.given["sessions"], None
        for day in sessions:
            if before:
                gap = (date.fromisoformat(day) - date.fromisoformat(before)).days
                credited = self.cash * exact(self.given["cash_rate"]) * gap / 365
                self.cash, self.interest = self.cash + credited, self.interest + credited
                for action in sorted(self.given["actions"], key=lambda item: item["ex_date"]):
                    if before < action["ex_date"] <= day:
                        self.event(day, action)
            self.match(day, self.given["bars"].get(day))
            due = [amount for when, amount in self.owed if when <= day]
            self.owed = [item for item in self.owed if item[0] > day]
            self.cash += sum(due)
            self.carry += sum(due) if self.given["reinvest_dividends"] else 0
            owed = sum((amount for _, amount in self.owed), Fraction(0))
            total = self.cash + owed + self.held * self.mark
            self.equity.append({"date": day, "shares": self.held, "mark": shown(self.mark), "cash": shown(self.cash),
                                "receivable": shown(owed), "total": shown(total)})
            for order in self.given["orders"]:
                if order["decided_on"] == day:
                    level = None if order["level"] is None else exact(order["level"])
                    self.working[order["id"]] = {**order, "level": level, "quantity": order["quantity"] or self.held}
            before = day
        # Capital + profit of all trips, the open one at its value, + interest = final value.
        closed = sum((trip["exact"] for trip in self.trips), Fraction(0))
        still = self.held * self.mark - self.trip["paid"] + self.trip["got"] + self.trip["dividends"] + self.trip["fractions"] - self.trip["tax"]
        assert exact(self.given["capital"]) + closed + still + self.interest == total
        return self

    def event(self, day, action):
        close, held = self.mark, self.held
        cash, ratio, offer, price = (exact(action[name]) for name in ("cash", "share_ratio", "rights_ratio", "rights_price"))
        after = (close - cash + offer * price) / (1 + ratio + offer)
        factor = after / close
        due = max(action["pay_date"] or action["ex_date"], action["ex_date"])
        dividend, grown = half_up(held * cash), held * (1 + ratio)
        whole = floor(grown)
        fraction = half_up((grown - whole) * after)
        self.owed += [[due, amount] for amount in (dividend, fraction) if amount]
        offered = floor(held * offer)
        taken = min(offered, floor(self.cash / price)) if offered and self.given["rights"] == "subscribe" else 0
        self.cash -= taken * price
        for lot in self.lots:
            lot[2] += cash
        if ratio < 0 and held:
            assert len(self.lots) == 1, "the file has no reverse split over several purchases"
            self.lots[0][1] = whole
        self.lots += [[action["ex_date"], shares, Fraction(0)] for shares in (whole - held, taken) if shares > 0]
        self.held, self.mark = whole + taken, after
        self.trip["paid"] += taken * price
        self.trip["dividends"] += dividend
        self.trip["fractions"] += fraction
        self.stop = None if self.stop is None else self.stop * factor
        for order in self.working.values():
            order["level"] = None if order["level"] is None else order["level"] * factor
            grown = floor(order["quantity"] * (1 + ratio))
            order["quantity"] = grown if order["side"] == "buy" else self.held if order["quantity"] >= held \
                else floor(Fraction(grown, self.given["lot"])) * self.given["lot"]
        self.events.append({
            "date": day, "ex_date": action["ex_date"], "price_factor": shown(factor, 9), "reference": shown(half_up(after)),
            "mark": shown(after), "shares_before": held, "shares_after": self.held, "dividend": shown(dividend),
            "fraction_cash": shown(fraction), "due": due, "rights_offered": offered, "rights_taken": taken,
            "rights_paid": shown(taken * price), "value_lost": shown(half_up((offered - taken) * (after - price))),
            "stop_level": None if self.stop is None else shown(self.stop),
            "orders": [{"id": name, "quantity": order["quantity"], "level": None if order["level"] is None else shown(order["level"])}
                       for name, order in self.working.items()]})

    def match(self, day, bar):
        if bar is None:                                           # a halt: a purchase dies, a sale waits
            for name in [name for name, order in self.working.items() if order["side"] == "buy"]:
                self.unfilled.append({"order_id": name, "date": day, "reason": "suspended"})
                del self.working[name]
            return
        for fill in [fill for fill in self.expected["fills"] if fill["date"] == day]:
            self.fill(day, bar, fill)
        for name, order in list(self.working.items()):
            assert price_of(order["side"], order["type"], order["level"], bar) is None, f"{name} could have filled on {day}"
            assert order["side"] == "sell", "the file has no purchase that the bar did not reach"
        if self.stop is not None and self.stopped_from < day:
            assert price_of("sell", "stop", self.stop, bar) is None, f"the stop was reached on {day}"
        self.mark = exact(bar[3])

    def fill(self, day, bar, row):
        if row["order_id"] == "reinvest":                         # the next open after the dividend became cash
            assert self.given["reinvest_dividends"] and self.held and self.carry and row["reason"] == "reinvest"
            order, budget = {"side": "buy", "type": "market", "level": None, "quantity": self.carry, "stop_pct": None}, self.carry
        else:
            order, budget = self.working.pop(row["order_id"]), self.cash
            assert row["reason"] == "signal"
        price = price_of(order["side"], order["type"], order["level"], bar, self.given["slippage_pct"])
        if order["side"] == "buy":
            quantity = floor(Fraction(order["quantity"]) / self.given["lot"]) * self.given["lot"]
            while quantity * price + self.fees("buy", quantity * price) > budget:
                quantity -= self.given["lot"]
        else:
            quantity = min(order["quantity"], self.held)
        fees, tax, parts = self.fees(order["side"], quantity * price), Fraction(0), []
        if order["side"] == "buy":
            self.lots.append([day, quantity, Fraction(0)])
            self.cash -= quantity * price + fees
            self.held += quantity
            self.trip["paid"] += quantity * price + fees
            self.carry -= quantity * price + fees if row["order_id"] == "reinvest" else 0
            if order["stop_pct"]:
                self.stop, self.stopped_from = price * (1 - exact(order["stop_pct"]) / 100), day
        else:
            tax, parts = self.tax(day, quantity)
            self.cash += quantity * price - fees - tax
            self.held -= quantity
            self.trip["got"] += quantity * price - fees
            self.trip["tax"] += tax
        level = None if self.stop is None or not order["stop_pct"] else shown(self.stop)
        self.fills.append({"date": day, "order_id": row["order_id"], "side": order["side"], "quantity": quantity, "price": shown(price),
                           "fees": shown(fees), "dividend_tax": shown(tax), "tax_lots": parts, "stop_level": level, "reason": row["reason"]})
        if not self.held:
            trip = self.trip
            profit = trip["got"] - trip["paid"] + trip["dividends"] + trip["fractions"] - trip["tax"]
            self.trips.append({"exact": profit, "closed": day, "cost": shown(trip["paid"]), "pnl": shown(profit),
                               "return": shown(profit / trip["paid"]), "dividends": shown(trip["dividends"]),
                               "fraction_cash": shown(trip["fractions"]), "dividend_tax": shown(trip["tax"])})
            self.stop = None
            self.new_trip()

    def fees(self, side, amount):
        commission = max(half_up(amount * self.rates["commission"]), self.rates["min_commission"])
        return commission + half_up(amount * self.rates["transfer_fee"]) + (half_up(amount * self.rates["stamp_duty"]) if side == "sell" else 0)

    def tax(self, day, quantity):
        """First in, first out; 20 % up to one calendar month after the purchase, 10 % up to one year, then nothing."""
        tax, parts, sold = Fraction(0), [], date.fromisoformat(day)
        while quantity:
            bought, shares, dividends = lot = self.lots[0]
            used, since = min(quantity, shares), date.fromisoformat(bought)
            rate = Fraction(1, 5) if sold <= months_later(since, 1) else Fraction(1, 10) if sold <= months_later(since, 12) else Fraction(0)
            tax += used * dividends * rate
            parts.append([bought, used, shown(dividends), shown(rate)])
            lot[1], quantity = shares - used, quantity - used
            if not lot[1]:
                self.lots.pop(0)
        return (half_up(tax), parts) if self.given["dividend_tax"] == "rule" else (Fraction(0), [])


@pytest.mark.parametrize("case", DATA["ledgers"], ids=IDS)
def test_every_number_of_a_ledger(case):
    replay = Replay(case).run()
    expected = case["expected"]
    assert replay.events == expected["events"]
    assert replay.fills == expected["fills"]
    assert replay.equity == expected["equity"]
    assert [{key: value for key, value in trip.items() if key != "exact"} for trip in replay.trips] == expected["round_trips"]
    assert replay.unfilled == expected["unfilled"]
    assert shown(replay.interest) == expected["interest"]


@pytest.mark.parametrize("case", DATA["ledgers"], ids=IDS)
def test_market_data_of_a_ledger(case):
    """What the loader makes of a case has the factors and reference prices the ledger was worked out with."""
    market, given = market_data(case), case["input"]
    assert [day.strftime("%Y-%m-%d") for day in market.sessions] == given["sessions"]
    assert [day.strftime("%Y-%m-%d") for day in market.raw.index] == list(given["bars"])
    assert market.facts.lot == given["lot"] and [action.ex_date for action in market.actions] == [a["ex_date"] for a in given["actions"]]
    events = {row["ex_date"]: row for row in case["expected"]["events"]}
    growth, shares, last, before = 1.0, 1.0, None, None
    for day in market.raw.index:
        passed = [events[a.ex_date] for a in market.actions if last is not None and last < a.ex_date <= day.strftime("%Y-%m-%d")]
        for row, action in zip(passed, [a for a in market.actions if a.ex_date in {row["ex_date"] for row in passed}]):
            growth, shares = growth / row["price_factor"], shares * (1 + action.share_ratio)
        assert market.factors[day] == pytest.approx(growth, rel=3e-9) and market.share_factors[day] == pytest.approx(shares, rel=1e-15)
        if last is not None:
            assert market.reference[day] == (passed[-1]["reference"] if passed else before)
        last, before = day.strftime("%Y-%m-%d"), market.raw["close"][day]
