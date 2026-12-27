"""The referee (analyzer/referee.py): it agrees with every correct ledger, and it finds and names every error put into one.

Two kinds of errors. A changed number in a finished record is what a slip in one place leaves behind. ``Desk`` with a wrong rule is
what a broken engine leaves behind: every later number of its record follows from the error, so nothing in it contradicts itself.
"""
from dataclasses import replace
from fractions import Fraction
from math import floor

import pytest

from backtesting.analyzer import referee
from backtesting.contracts import CorporateAction, InstrumentFacts
from tests.backtesting import records
from tests.backtesting.golden import golden, ledgers, market_data
from tests.backtesting.records import CN2024, Desk, Rules, buy, cents, copy_of, exact, golden_record, golden_rules, make_market, make_record, schedule, sell

V = 1_000_000
FREE = schedule(Rules())


# ------------------------------------------------------------------ #
#  Correct records
# ------------------------------------------------------------------ #

@pytest.mark.parametrize("case", ledgers(), ids=lambda case: case["id"])
def test_no_golden_ledger_is_accused(case):
    record = golden_record(case)
    for row, expected in zip(record["equity"], case["expected"]["equity"]):
        assert [round(sum(row["shares"].values()), 6), *(round(row[name], 6) for name in ("cash", "receivable", "total"))] == \
            [expected[name] for name in ("shares", "cash", "receivable", "total")]
    report = referee.check(record, market_data(case), schedule=schedule(golden_rules(case)))
    assert report.problems == [] and report.unchecked == []
    assert (report.compared_days, report.compared_fills) == (len(record["dates"]), len(record["fills"]))
    assert report.final_value == pytest.approx(record["final_value"], abs=1e-9)


@pytest.mark.parametrize("row", golden()["entry_day"], ids=lambda row: row["id"])
def test_exits_on_the_day_of_a_purchase(row):
    """The nine cases of the entry day: the referee allows the expected exit and no other one."""
    mainland = row["market"] == "CN"
    ticker, rules = ("SHA:600000", Rules()) if mainland else ("US:TEST", Rules(least=1, step=1, same_day=True, tax="flat"))
    bars = {"2025-06-02": [row["bar"][0]] * 4 + [V], "2025-06-03": row["bar"] + [V]}
    if row["next_bar"]:
        bars["2025-06-04"] = row["next_bar"] + [V]
    exits = {name: row[name] for name in ("stop_pct", "target_pct", "trailing_pct") if row[name] is not None}
    market = make_market(ticker, bars)
    record = make_record(market, [buy("a", "2025-06-02", 100, row["type"], row["level"], **exits)], rules=rules, enforce_price_limits=False)
    first, *rest = record["fills"]
    assert (first["price"], first["ambiguous"]) == (row["fill"], row["ambiguous"])
    assert [(fill["price"], fill["reason"]) for fill in rest if fill["phase"] != "end"] == ([(row["exit"], row["reason"])] if row["exit"] else [])
    assert codes(record, market) == []
    wrong = copy_of(record)
    wrong["fills"][0]["ambiguous"] = not wrong["fills"][0]["ambiguous"]
    assert codes(wrong, market) == ["ambiguous"]


@pytest.mark.parametrize("row", golden()["prices"], ids=lambda row: row["id"])
def test_prices_of_one_order_against_one_bar(row):
    """The fifteen prices of the golden file, as the only fill of a run; one tick away on either side is refused."""
    lot, day = 100, "2024-06-04"
    calm = [row["open"]] * 4 + [V]
    bar = [row["open"], row["high"], row["low"], row["open"], V]
    limited = row["limit_up"] is not None
    bars = {"2024-05-31": calm, "2024-06-03": calm, day: bar}
    actions = []
    if limited:                                            # P15: the limits of an ex-date
        bars.update({"2024-05-31": [10, 10, 10, 10, V], "2024-06-03": [10, 10, 10, 10, V]})
        actions = [CorporateAction(day, cash=1.0)]
    market = make_market("SHA:600000", bars, actions)
    kind = "limit" if row["type"] == "limit" else row["type"]
    orders = [buy("a", "2024-06-03", lot, kind, row["level"])] if row["side"] == "buy" else \
        [buy("in", "2024-05-31", lot), sell("a", "2024-06-03", None, kind, row["level"])]
    # The limits of these quiet stocks are far away, or those of the file.
    record = make_record(market, orders, rules=Rules(limit=0.10 if limited else None), slippage_pct=row["slippage_pct"], enforce_price_limits=limited)
    if limited:
        assert (market.reference.iloc[-1], row["limit_up"], row["limit_down"]) == (9.0, 9.9, 8.1)
    assert codes(record, market) == []
    fill = next((fill for fill in record["fills"] if fill["order_id"] == "a"), None)
    assert (fill and fill["price"]) == row["price"]
    if fill:
        for step in (0.01, -0.01):
            wrong = copy_of(record)
            next(item for item in wrong["fills"] if item["order_id"] == "a")["price"] = round(fill["price"] + step, 2)
            assert {"price", "outside_day"} & set(codes(wrong, market)), step


def test_the_base_of_returns():
    row = golden()["base"]
    first = row["first_session"]
    market = make_market("SHA:600000", {row["base_date"]: [row["last_bar_before"]["close"]] * 4 + [V],
                                        first["date"]: [first["open"], first["close"], first["open"], first["close"], V]})
    record = make_record(market, [buy("a", row["base_date"], row["planned_shares"])], capital=row["capital"])
    assert [[item["date"], item["total"]] for item in record["equity"]] == row["equity"] and record["base_date"] == row["base_date"]
    assert record["fills"][0]["quantity"] == row["shares"] and record["equity"][-1]["cash"] == row["cash"]
    assert referee.check(record, market, schedule=FREE).clean


def codes(record, market, **more):
    return [problem["code"] for problem in referee.check(record, market, **{"schedule": FREE, **more}).problems]


# ------------------------------------------------------------------ #
#  A few runs in which everything happens
# ------------------------------------------------------------------ #

FEES = dict(commission_buy=0.00025, commission_sell=0.00025, min_commission=5.0)
MAINLAND = Rules(limit=0.10, fees=CN2024)
AMERICA = Rules(least=1, step=1, same_day=True, tax="flat")


class Scene:
    """A market, the orders sent to it, and the settings: ``run(desk)`` gives the record of a correct or of a broken desk."""

    def __init__(self, market, orders, rules, **settings):
        self.market, self.orders, self.rules, self.settings = market, orders, rules, settings

    def run(self, desk=Desk):
        capital = self.settings.get("capital", 100000)
        config = {**records.CONFIG, **{name: value for name, value in self.settings.items() if name in records.CONFIG}}
        return desk(self.market, self.orders, capital, self.rules, self.settings.get("mode", "real"), config, None, True, None).run({})

    def check(self, record, **more):
        return referee.check(record, self.market, schedule=schedule(self.rules), cash_rates=self.settings.get("rates"), **more)


def _stock():
    """A mainland stock: a dividend with bonus shares while a sale works, a halt, a stop, more purchases, shares left at the end."""
    bars = {
        "2024-06-03": [10.00, 10.10, 9.90, 10.00, V], "2024-06-04": [10.03, 10.20, 9.95, 10.10, V],
        "2024-06-05": [7.40, 7.50, 7.30, 7.42, V], "2024-06-07": [7.45, 7.60, 7.41, 7.55, V], "2024-06-11": [7.56, 7.62, 7.50, 7.60, V],
        "2024-06-12": [7.60, 7.65, 6.90, 7.05, V], "2024-06-13": [7.03, 7.20, 7.00, 7.15, V], "2024-06-14": [7.16, 7.30, 7.05, 7.25, V],
        "2024-06-17": [7.25, 7.40, 7.20, 7.35, V], "2024-06-18": [7.40, 7.80, 7.38, 7.70, V], "2024-07-17": [7.70, 7.80, 7.60, 7.75, V],
        "2024-07-18": [7.75, 7.90, 7.70, 7.85, V], "2024-07-19": [7.85, 7.95, 7.80, 7.90, V]}
    actions = [CorporateAction("2024-06-05", cash=0.5, share_ratio=0.3, pay_date="2024-06-07", record_date="2024-06-04"),
               CorporateAction("2024-07-18", cash=0.2, record_date="2024-07-17")]
    orders = [
        buy("a", "2024-06-03", 3000, stop_pct=5, target_pct=30), sell("part", "2024-06-04", 900), buy("dies", "2024-06-05", 200),
        buy("b", "2024-06-12", 2000, "limit", 7.18, trailing_pct=9), buy("c", "2024-06-17", 1000),
        sell("some", "2024-07-17", 1500)]
    return Scene(make_market("SHA:600000", bars, actions, halts=["2024-06-06"]), orders, MAINLAND, capital=60000,
                 slippage_pct=0.0005, cash_rate=0.03, dividend_tax="rule", **FEES)


def _board():
    """Limits and volumes: a purchase on a day shut at the limit, one that waits in the queue, one cut to a tenth of the volume, a stop
    behind a day shut at the lower limit, a stop below which the price opens."""
    bars = {
        "2024-03-01": [20.00, 20.10, 19.90, 20.00, V], "2024-03-04": [22.00, 22.00, 22.00, 22.00, 50000],
        "2024-03-05": [23.00, 24.20, 22.90, 24.20, 100000], "2024-03-06": [24.10, 24.50, 23.80, 24.00, 30000],
        "2024-03-07": [24.00, 24.10, 23.50, 23.60, V], "2024-03-08": [21.24, 21.24, 21.24, 21.24, 20000],
        "2024-03-11": [20.00, 20.60, 19.60, 20.40, 40000], "2024-03-12": [20.50, 20.90, 20.30, 20.80, V],
        "2024-03-13": [20.80, 21.00, 20.60, 20.90, V], "2024-03-14": [19.90, 20.10, 19.70, 20.00, V]}
    orders = [buy("shut", "2024-03-01", 500), buy("queue", "2024-03-04", 5000, "limit", 22.95), buy("thin", "2024-03-05", 5000, stop_pct=8),
              buy("gap", "2024-03-12", 1000, stop_pct=3)]
    return Scene(make_market("SHA:600000", bars), orders, MAINLAND, capital=200000, slippage_pct=0.0005, **FEES)


def _america():
    """The same day's shares can be sold: a stop and a target on the day of the purchase, a trailing line, a purchase inside the bar."""
    bars = {
        "2025-06-02": [100, 101, 99, 100, V], "2025-06-03": [100, 104, 91, 95, V], "2025-06-04": [95, 118, 94, 116, V],
        "2025-06-05": [116, 122, 110, 112, V], "2025-06-06": [112, 125, 111, 124, V], "2025-06-09": [124, 131, 120, 130, V],
        "2025-06-10": [129, 130, 112, 114, V], "2025-06-11": [114, 118, 112, 116, V], "2025-06-12": [116, 119, 115, 118, V],
        "2025-06-13": [58, 60, 57, 59, 2 * V], "2025-06-17": [59, 61, 58, 60, 2 * V]}
    actions = [CorporateAction("2025-06-06", cash=0.4, pay_date="2025-06-11"), CorporateAction("2025-06-13", share_ratio=1),
               CorporateAction("2025-06-16", cash=0.5)]
    orders = [buy("stop", "2025-06-02", 100, stop_pct=8, target_pct=20), buy("goal", "2025-06-03", 100, target_pct=20, stop_pct=30),
              buy("dip", "2025-06-04", 100, "limit", 111.0, target_pct=5), buy("trail", "2025-06-06", 201, trailing_pct=10),
              buy("last", "2025-06-11", 51)]
    return Scene(make_market("US:TEST", bars, actions, halts=["2025-06-16"]), orders, AMERICA, dividend_tax="rule", dividend_tax_rate=0.1, slippage_pct=0.0005)


def _hongkong():
    """Lots of 400, bonus shares that leave a fraction and odd shares, rights taken and lapsed, the tick of the price."""
    bars = {
        "2024-05-02": [18.02, 18.20, 17.90, 18.00, V], "2024-05-03": [18.02, 18.30, 17.96, 18.10, V], "2024-05-06": [16.50, 16.70, 16.30, 16.60, V],
        "2024-05-07": [16.60, 16.80, 16.44, 16.70, V], "2024-05-08": [15.00, 15.30, 14.90, 15.20, V], "2024-05-09": [15.20, 15.40, 15.00, 15.10, V],
        "2024-05-10": [15.10, 15.20, 14.90, 15.00, V]}
    actions = [CorporateAction("2024-05-06", share_ratio=0.1234), CorporateAction("2024-05-08", cash=0.25, rights_ratio=0.5, rights_price=11.0, pay_date="2024-05-20")]
    orders = [buy("a", "2024-05-02", 2000), sell("odd", "2024-05-06", 246), sell("lots", "2024-05-07", 800)]
    rules = Rules(least=400, step=400, same_day=True, tax="flat", tick="0.02")
    return Scene(make_market("HKG:00005", bars, actions, facts=InstrumentFacts(lot=400, lot_source="exchange"), tick="0.02"), orders, rules,
                 capital=40000, slippage_pct=0.001, **FEES)


def _ages():
    """Two purchases, one dividend, sold one month, one year and more than a year later."""
    days = {"2024-03-08": 10, "2024-03-11": 10, "2024-06-20": 10, "2024-06-21": 9, "2024-07-22": 9, "2025-03-10": 9, "2025-03-11": 9,
            "2025-03-12": 9, "2025-06-23": 9, "2025-06-24": 9}
    orders = [buy("a", "2024-03-08", 1000), buy("b", "2024-03-11", 900), sell("month", "2024-06-21", 200), sell("year", "2025-03-10", 500),
              sell("free", "2025-03-11", 600), sell("rest", "2025-06-23", None)]
    return Scene(make_market("SHA:600000", {day: [price] * 4 + [V] for day, price in days.items()},
                             [CorporateAction("2024-06-21", cash=1.0, record_date="2024-06-20")]), orders, MAINLAND, capital=20000, dividend_tax="rule")


def _reinvest():
    days = {"2025-06-02": 50, "2025-06-03": 50, "2025-06-04": 48, "2025-06-05": 48, "2025-06-06": 48, "2025-06-09": 49, "2025-06-10": 49}
    return Scene(make_market("US:TEST", {day: [price] * 4 + [V] for day, price in days.items()},
                             [CorporateAction("2025-06-04", cash=2.0, pay_date="2025-06-05"), CorporateAction("2025-06-09", cash=0.9)]),
                 [buy("a", "2025-06-02", 90)], AMERICA, capital=5000, reinvest_dividends=True)


SCENES = {"stock": _stock(), "board": _board(), "america": _america(), "hongkong": _hongkong(), "ages": _ages(), "reinvest": _reinvest()}
RIGHT = {name: scene.run() for name, scene in SCENES.items()}


@pytest.mark.parametrize("name", SCENES)
def test_the_scenes_are_correct(name):
    report = SCENES[name].check(RIGHT[name])
    assert report.problems == [] and report.unchecked == []


def test_everything_happens_in_the_scenes():
    """The errors below need something to go wrong with."""
    seen = {(fill["reason"], fill["phase"]) for record in RIGHT.values() for fill in record["fills"]}
    assert {("signal", "open"), ("signal", "inside"), ("stop", "inside"), ("stop", "open"), ("target", "inside"), ("trailing", "inside"),
            ("reinvest", "open"), ("end_mark", "end")} <= seen
    reasons = {order["reason"] for record in RIGHT.values() for order in record["orders"]}
    assert {"limit_up", "limit_queue", "volume_cap", "position_closed"} <= reasons
    assert any(fill["ambiguous"] for fill in RIGHT["america"]["fills"])
    taxes = [fill["dividend_tax"] for fill in RIGHT["ages"]["fills"] if fill["side"] == "sell"]
    assert taxes == [20.0, 50.0, 30.0, 0.0]                # 10 % of 200, 10 % of 500, lot one free and 300 of lot two at 10 %, free


# ------------------------------------------------------------------ #
#  Errors put into a finished record
# ------------------------------------------------------------------ #

def fill_of(record, order_id, number=0):
    return [fill for fill in record["fills"] if fill["order_id"] == order_id][number]


def order_of(record, order_id):
    return next(order for order in record["orders"] if order["id"] == order_id)


def day_of(record, day):
    return next(row for row in record["equity"] if row["date"] == day)


def event_of(record, ex_date):
    return next(row for row in record["events"] if row["ex_date"] == ex_date)


def put(row, **values):
    for name, value in values.items():
        row[name] = value(row[name]) if callable(value) else value


def drop_fill(record, order_id):
    record["fills"] = [fill for fill in record["fills"] if fill["order_id"] != order_id]
    for number, fill in enumerate(record["fills"], 1):
        fill["no"] = number


def move_fill(record, order_id, day):
    fill_of(record, order_id)["date"] = day
    record["fills"].sort(key=lambda fill: fill["date"])
    for number, fill in enumerate(record["fills"], 1):
        fill["no"] = number


def swap_fills(record, one, other):
    fills = record["fills"]
    left, right = fills.index(fill_of(record, one)), fills.index(fill_of(record, other))
    fills[left], fills[right] = {**fills[right], "no": left + 1}, {**fills[left], "no": right + 1}


def twice(record, order_id):
    at = record["fills"].index(fill_of(record, order_id))
    record["fills"].insert(at, dict(record["fills"][at]))
    for number, fill in enumerate(record["fills"], 1):
        fill["no"] = number


def from_day(record, day, name, amount):
    for row in record["equity"]:
        if row["date"] >= day:
            row[name] += amount
            row["total"] += amount


def without_day(record, day):
    record["dates"].remove(day)
    for name in ("equity", "events", "fills"):
        record[name] = [row for row in record[name] if row["date"] != day]
    record["interest"] = [row for row in record["interest"] if row[0] != day]


def without_change(record, order_id, cause):
    order = order_of(record, order_id)
    order["changes"] = [change for change in order["changes"] if change["cause"] != cause]


#: name: (scene, the error, the code of the first problem)
EDITS = {
    # prices
    "a purchase one tick above the day's high": ("stock", lambda r: put(fill_of(r, "a"), price=10.21), "outside_day"),
    "a stop one tick below the day's low": ("stock", lambda r: put(fill_of(r, "a-stop"), price=6.89), "outside_day"),
    "a purchase one tick cheaper": ("stock", lambda r: put(fill_of(r, "a"), price=10.03), "price"),
    "a sale one tick dearer": ("stock", lambda r: put(fill_of(r, "part"), price=7.40), "price"),
    "a price between two ticks": ("stock", lambda r: put(fill_of(r, "a"), price=10.035), "tick"),
    "a Hong Kong price between two ticks": ("hongkong", lambda r: put(fill_of(r, "a"), price=18.05), "tick"),
    "the price before slippage is not the open": ("stock", lambda r: put(fill_of(r, "a"), basis=10.02), "basis"),
    "a stop that fills at its level after a gap": ("board", lambda r: put(fill_of(r, "gap-stop"), price=20.09, basis=20.10), "price"),
    # shares
    "one share too many": ("stock", lambda r: put(fill_of(r, "a"), quantity=3001), "lot"),
    "a lot too few": ("stock", lambda r: put(fill_of(r, "a"), quantity=2900), "quantity"),
    "a sale of half a lot": ("stock", lambda r: put(fill_of(r, "part"), quantity=850), "lot"),
    "a sale of part of the odd shares": ("hongkong", lambda r: put(fill_of(r, "odd"), quantity=100), "lot"),
    "more shares sold than held": ("ages", lambda r: put(fill_of(r, "rest"), quantity=700), "oversold"),
    "more than a tenth of the day's volume": ("board", lambda r: put(fill_of(r, "thin"), quantity=3100), "volume"),
    "more than the queue at the limit": ("board", lambda r: put(fill_of(r, "queue"), quantity=5000), "volume"),
    "more shares than the cash pays": ("ages", lambda r: put(fill_of(r, "b"), quantity=1100), "overspent"),
    # days and phases
    "a fill on a halt": ("stock", lambda r: (r["fills"].insert(2, {**fill_of(r, "b"), "order_id": "dies", "date": "2024-06-06", "quantity": 200,
        "price": 7.42, "basis": 7.42}), [put(fill, no=at) for at, fill in enumerate(r["fills"], 1)]), "halt"),
    "a fill on the day of its order": ("stock", lambda r: move_fill(r, "c", "2024-06-17"), "too_early"),
    "a purchase on the day it was shut at the limit": ("board", lambda r: (put(order_of(r, "shut"), status="filled", reason=None), put(
        fill_of(r, "queue"), order_id="shut", date="2024-03-04", phase="open", quantity=500, basis=22.0, price=22.0)), "limit_closed"),
    "a sale of shares bought that day": ("stock", lambda r: (r["fills"].insert(1, {**fill_of(r, "a-stop"), "no": 2, "date": "2024-06-04", "price": 9.95,
        "basis": 9.95}), [put(fill, no=at) for at, fill in enumerate(r["fills"], 1)]), "t_plus_one"),
    "inside instead of at the open": ("stock", lambda r: put(fill_of(r, "a"), phase="inside"), "phase"),
    "the inside of a bar before its open": ("america", lambda r: swap_fills(r, "goal", "goal-target"), "sequence"),
    "a fill counted twice": ("stock", lambda r: twice(r, "part"), "dead_order"),
    "a fill for an order that is gone": ("stock", lambda r: move_fill(r, "c", "2024-07-19"), "missed_fill"),
    # missing fills
    "a missed stop": ("stock", lambda r: drop_fill(r, "a-stop"), "missed_fill"),
    "a missed purchase": ("stock", lambda r: drop_fill(r, "c"), "missed_fill"),
    "a missed sale": ("stock", lambda r: drop_fill(r, "part"), "missed_fill"),
    "a missed target": ("america", lambda r: drop_fill(r, "goal-target"), "missed_fill"),
    "a missed purchase with a limit": ("stock", lambda r: drop_fill(r, "b"), "missed_fill"),
    "a missed reinvestment": ("reinvest", lambda r: drop_fill(r, "reinvest-2025-06-05"), "missed_fill"),
    # fees and taxes
    "stamp duty on a purchase": ("stock", lambda r: fill_of(r, "a")["fees"].update(stamp_duty=15.05), "fees"),
    "no stamp duty on a sale": ("stock", lambda r: fill_of(r, "part")["fees"].pop("stamp_duty"), "fees"),
    "less than the least commission": ("stock", lambda r: fill_of(r, "part")["fees"].update(commission=1.7), "fees"),
    "half the transfer fee": ("stock", lambda r: fill_of(r, "a")["fees"].update(transfer_fee=0.15), "fees"),
    "a fee with an unknown name": ("stock", lambda r: fill_of(r, "a")["fees"].update(extra=1.0), "fees"),
    "10 % dividend tax instead of 20 %": ("stock", lambda r: put(fill_of(r, "part"), dividend_tax=lambda tax: tax / 2), "dividend_tax"),
    "a cent too much dividend tax": ("ages", lambda r: put(fill_of(r, "year"), dividend_tax=50.01), "dividend_tax"),
    "dividend tax on a purchase": ("stock", lambda r: put(fill_of(r, "c"), dividend_tax=3.0), "dividend_tax"),
    # corporate actions
    "a dividend of twice the shares": ("stock", lambda r: put(event_of(r, "2024-06-05"), dividend=3000.0), "event"),
    "a dividend that is not booked": ("stock", lambda r: r["events"].remove(event_of(r, "2024-07-18")), "event_missing"),
    "a dividend that never was": ("stock", lambda r: r["events"].insert(1, {**event_of(r, "2024-06-05"), "date": "2024-06-12", "ex_date": "2024-06-12"}), "event_extra"),
    "a dividend paid on the ex-date": ("stock", lambda r: put(event_of(r, "2024-06-05"), due="2024-06-05"), "event"),
    "a share too many after bonus shares": ("stock", lambda r: put(event_of(r, "2024-06-05"), shares_after=3901), "event"),
    "a factor from the rounded reference price": ("stock", lambda r: put(event_of(r, "2024-06-05"), price_factor=7.38 / 10.10), "event"),
    "rights taken that were not offered": ("hongkong", lambda r: put(event_of(r, "2024-05-08"), rights_taken=lambda n: n + 1), "event"),
    "the lapsed rights lose nothing": ("hongkong", lambda r: put(event_of(r, "2024-05-08"), value_lost=0.0), "event"),
    # money
    "interest one day short": ("stock", lambda r: r["interest"].__setitem__(-1, [r["interest"][-1][0], r["interest"][-1][1] / 2]), "interest"),
    "interest not credited": ("stock", lambda r: r["interest"].pop(3), "interest"),
    "cash changed by hand on one day": ("stock", lambda r: put(day_of(r, "2024-06-14"), cash=lambda cash: cash + 1), "cash"),
    "cash changed by hand from one day on": ("stock", lambda r: from_day(r, "2024-06-14", "cash", 0.05), "cash"),
    "a dividend that is owed is forgotten": ("stock", lambda r: put(day_of(r, "2024-06-05"), receivable=0.0), "receivable"),
    "a total that is not the sum": ("stock", lambda r: put(day_of(r, "2024-06-14"), total=lambda total: total + 0.5), "total"),
    "one share more in the account": ("stock", lambda r: put(day_of(r, "2024-06-07"), shares={"SHA:600000": 3901}), "shares"),
    "a halt valued at the last close": ("america", lambda r: put(day_of(r, "2025-06-16"), mark={"US:TEST": 59.0}), "mark"),
    "the end valued without its costs": ("stock", lambda r: put(r, final_value=r["equity"][-1]["total"]), "final_value"),
    "no end valuation": ("stock", lambda r: r["fills"].pop(), "end_valuation"),
    "an end valuation at another price": ("stock", lambda r: put(r["fills"][-1], price=7.95, basis=7.95), "end_valuation"),
    "an end valuation of fewer shares": ("stock", lambda r: put(r["fills"][-1], quantity=lambda n: n - 100), "end_valuation"),
    "more capital than was asked for": ("stock", lambda r: put(r, capital=61000.0), "cash"),
    # orders and what is said about them
    "a level not lowered on the ex-date": ("stock", lambda r: without_change(r, "a-stop", "event"), "order_level"),
    "a level lowered by the dividend only": ("stock", lambda r: order_of(r, "a-stop")["changes"][0].update(level=8.7768), "order_level"),
    "a trailing line that does not follow": ("america", lambda r: without_change(r, "trail-trailing", "trail"), "trailing"),
    "an exit measured from the open": ("stock", lambda r: put(order_of(r, "a-stop"), level=10.03 * 0.92), "attached"),
    "an exit that begins a day late": ("america", lambda r: put(order_of(r, "stop-target"), decided_on="2025-06-04"), "attached"),
    "a stop called a signal": ("stock", lambda r: put(fill_of(r, "a-stop"), reason="signal"), "fill_reason"),
    "a doubt that there is none": ("america", lambda r: put(fill_of(r, "stop"), ambiguous=True), "ambiguous"),
    "a doubt that is not told": ("america", lambda r: put(fill_of(r, "dip"), ambiguous=False), "ambiguous"),
    "an expired order called filled": ("board", lambda r: put(order_of(r, "shut"), status="filled", reason=None), "status"),
    "a filled order called expired": ("stock", lambda r: put(order_of(r, "c"), status="expired", reason="limit_up"), "status"),
    "another reason than the bar gives": ("board", lambda r: put(order_of(r, "shut"), reason="insufficient_cash"), "wrong_reason"),
    "a halt that is not reported": ("stock", lambda r: r["stale"].clear(), "stale"),
    "shares at the end that could not be sold": ("stock", lambda r: put(r["end_marks"][0], blocked="suspended"), "end_mark"),
    "a session left out": ("stock", lambda r: without_day(r, "2024-06-06"), "sessions"),
    # the form
    "a number that is none": ("stock", lambda r: put(day_of(r, "2024-06-14"), cash=float("nan")), "record"),
    "a fill of an unknown order": ("stock", lambda r: put(fill_of(r, "a"), order_id="nobody"), "record"),
}


@pytest.mark.parametrize("name", EDITS)
def test_an_error_in_a_finished_record_is_found_and_named(name):
    scene, damage, expected = EDITS[name]
    wrong = copy_of(RIGHT[scene])
    damage(wrong)
    problems = SCENES[scene].check(wrong).problems
    assert problems and problems[0]["code"] == expected, [(item["date"], item["code"], item["order_id"], item["field"], item["expected"], item["got"])
                                                          for item in problems[:4]]


# ------------------------------------------------------------------ #
#  Runs of an exchange or an account with a wrong rule
# ------------------------------------------------------------------ #

class Broken(Desk):
    """A desk with one method that is wrong; ``way`` says which."""


def broken(**methods):
    return type("Broken", (Desk,), methods)


def _no_stops(self, work):
    return None if work["row"]["type"] in ("stop", "trailing") else Desk._reach(self, work)


def _stop_keeps_its_level(self, work):
    reached = Desk._reach(self, work)
    return (reached[0], self._level(work)) if reached and work["row"]["type"] == "stop" else reached


def _targets_first(self, work, reached):
    rank = Desk._rank(self, work, reached)
    return (rank[0] + (-2 if work["row"]["type"] == "target" else 0), *rank[1:]) if reached[0] == "inside" else rank


def _limits_from_the_close(self, day):
    before = [other for other in self.bar_dates if other < day]
    kept, self.reference = self.reference, {**self.reference, day: self.raw[before[-1]][3] if before else None}
    found, self.reference = Desk._limits(self, day), kept
    return found


def _double_limits(self, day):
    self.rules = replace(self.rules, limit=0.20)
    return Desk._limits(self, day)


def _due_at_once(self, before, day):
    Desk._events(self, before, day)
    self.owed = [(day, amount) for _, amount in self.owed]


def _dividends_twice(self, before, day):
    owed = len(self.owed)
    Desk._events(self, before, day)
    self.owed += self.owed[owed:]


def _always_20(self, quantity):
    tax = sum((min(quantity, lot[1]) * paid / 5 for lot in self.lots[:1] for paid, _ in lot[2]), Fraction(0))
    Desk._tax(self, quantity)
    return cents(tax)


def _last_in_first_out(self, quantity):
    self.lots.reverse()
    tax = Desk._tax(self, quantity)
    self.lots.reverse()
    return tax


def _a_day_per_session(self, before, day):
    amount = self.cash * exact(self.config["cash_rate"]) / 365
    self.cash += amount
    self.rows["interest"].append([day, amount])


def _on_everything(self, before, day):
    cash, self.cash = self.cash, self.cash + self.held * (self.mark or 0)
    whole = self.cash
    Desk._interest(self, before, day)
    self.cash = cash + self.cash - whole


def _levels_stay(self, work, day, factor, ratio, held):
    level = work["level"]
    Desk._rescale(self, work, day, Fraction(1), ratio, held)
    work["level"] = level


def _shares_stay(self, work, day, factor, ratio, held):
    left = work["left"]
    Desk._rescale(self, work, day, factor, Fraction(0), held)
    work["left"] = left


def _fills_at_the_close(self, work):
    reached = Desk._reach(self, work)
    return (reached[0], self.now[3]) if reached and work["row"]["type"] == "market" else reached


def _slippage_for_the_trader(self, kind, side, basis):
    slip, self.config = self.config, {**self.config, "slippage_pct": 0.0}
    price = Desk._price(self, kind, side, basis)
    self.config = slip
    return price - Fraction(1, 100) if side == "buy" else price


def _not_on_the_tick(self, kind, side, basis):
    slip = exact(self.config["slippage_pct"]) if kind != "limit" and kind != "target" else 0
    return min(max(basis * (1 + slip if side == "buy" else 1 - slip), self.now[2]), self.now[1])


def _no_least_commission(self, side, amount):
    config, self.config = self.config, {**self.config, "min_commission": 0.0}
    out, self.config = Desk.fees(self, side, amount), config
    return out


def _stamp_duty_both_ways(self, side, amount):
    return {**Desk.fees(self, side, amount), "stamp_duty": cents(amount * Fraction("0.0005"))}


def _fees_not_counted(self, work, reached):
    self.free = work["row"]["side"] == "buy"
    Desk._attempt(self, work, reached)


def _purchases_first(self, work, reached):
    rank = Desk._rank(self, work, reached)
    return (-1, *rank[1:]) if reached[0] == "open" and work["row"]["side"] == "buy" else rank


def _purchases_wait(self, work, why):
    if work["row"]["side"] == "sell":
        Desk._wait(self, work, why)


def _halts_are_forgotten(self, day):
    if self.held:
        self.halts.append(day)


def _from_the_close(self, day):
    kept, bar = self.bar, self.bar(day)
    self.bar = lambda when: None if bar is None else [bar[0], bar[3], *bar[2:]]
    Desk._closing(self, day)
    self.bar = kept


def _spends_all(self, day):
    self.carry = self.cash
    Desk._closing(self, day)


def _rights_for_nothing(self, before, day):
    cash = self.cash
    Desk._events(self, before, day)
    self.cash = cash


def _high_counts(self, work):
    if work["row"]["type"] == "target" and work["born"] == self.day and work["born_at"] == "inside":
        return ("inside", self._level(work)) if self.now[1] >= self._level(work) else None
    return Desk._reach(self, work)


def _no_exit_on_the_first_day(self, work):
    return None if work["born"] == self.day else Desk._reach(self, work)


def _limit_is_the_price(self, work):
    reached = Desk._reach(self, work)
    return (reached[0], self._level(work)) if reached and work["row"]["type"] == "limit" else reached


def _rounded_shares(shares, ratio):
    return Fraction(floor(shares * (1 + ratio) + Fraction(1, 2)))


def _no_queue(self, side, price, phase):
    limits, self.limits = self.limits, None
    out, self.limits = Desk._room(self, side, price, phase), limits
    return out


def _own_volume(self, side, price, phase):
    used, self.used = self.used, Fraction(0)
    out, self.used = Desk._room(self, side, price, phase), used
    return out


def _end_without_costs(self, last, parameters):
    self.rules = replace(self.rules, fees=())
    return Desk._record(self, last, parameters)


def _swap_scene():
    """A sale in the morning pays for a purchase in the same morning, whose stop the same day reaches; a day that reaches both exits; the
    limits of an ex-date; two purchases that share a small volume."""
    bars = {"2024-06-03": [10, 10, 10, 10, V], "2024-06-04": [10, 10.1, 9.9, 10, V], "2024-06-05": [10, 10.2, 9.4, 10.1, V],
            "2024-06-06": [10.1, 11.0, 9.2, 10.0, 80000], "2024-06-07": [9.9, 9.9, 9.9, 9.9, 50000], "2024-06-11": [9.9, 10.2, 9.8, 10.0, V],
            "2024-06-12": [10.0, 10.1, 9.8, 9.9, 10000]}
    orders = [buy("a", "2024-06-03", 1000), sell("out", "2024-06-04"), buy("in", "2024-06-04", 1900, stop_pct=5, target_pct=5),
              buy("up", "2024-06-06", 1000), buy("two", "2024-06-11", 700), buy("three", "2024-06-11", 500)]
    return Scene(make_market("SHA:600000", bars, [CorporateAction("2024-06-07", cash=1.0)]), orders, MAINLAND, capital=20000, **FEES)


def _strict_year(self, quantity):
    """The day a year after the purchase counts as more than a year."""
    day, self.day = self.day, {"2025-03-11": "2025-03-12"}.get(self.day, self.day)
    tax, self.day = Desk._tax(self, quantity), day
    return tax


SCENES["swap"] = _swap_scene()
RIGHT["swap"] = SCENES["swap"].run()

#: name: (scene, the broken desk, the code of the first problem)
WRONG_RULES = {
    "stops are never reached": ("stock", broken(_reach=_no_stops), "missed_fill"),
    "a gapped stop fills at its level": ("board", broken(_reach=_stop_keeps_its_level), "price"),
    "the target counts before the stop": ("swap", broken(_rank=_targets_first), "missed_fill"),
    "limits from yesterday's close on an ex-date": ("swap", broken(_limits=_limits_from_the_close), "limit_closed"),
    "no limits at all": ("board", broken(_limits=lambda self, day: None), "limit_closed"),
    "a fifth instead of a tenth as the limit": ("board", broken(_limits=_double_limits), "limit_closed"),
    "no queue at the limit": ("board", broken(_room=_no_queue), "volume"),
    "a purchase on a day shut at the limit": ("board", broken(_shut=lambda self, side: False), "limit_closed"),
    "no T+1": ("swap", broken(run=lambda self, parameters: setattr(self, "rules", replace(self.rules, same_day=True)) or Desk.run(self, parameters)), "t_plus_one"),
    "every order has the volume for itself": ("swap", broken(_room=_own_volume), "volume"),
    "a dividend is cash on the ex-date": ("stock", broken(_events=_due_at_once), "cash"),
    "dividends are paid twice": ("stock", broken(_events=_dividends_twice), "receivable"),
    "the tax is always 20 %": ("ages", broken(_tax=_always_20), "dividend_tax"),
    "the last shares are sold first": ("ages", broken(_tax=_last_in_first_out), "dividend_tax"),
    "a year ends a day early": ("ages", broken(_tax=_strict_year), "dividend_tax"),
    "interest for a day per session": ("stock", broken(_interest=_a_day_per_session), "interest"),
    "interest on shares too": ("stock", broken(_interest=_on_everything), "interest"),
    "fractions of shares are rounded up": ("hongkong", broken(_grown=staticmethod(_rounded_shares)), "event"),
    "levels do not move on an ex-date": ("stock", broken(_rescale=_levels_stay), "order_level"),
    "orders do not grow with the shares": ("stock", broken(_rescale=_shares_stay), "order_quantity"),
    "orders fill at the close": ("stock", broken(_reach=_fills_at_the_close), "price"),
    "slippage helps": ("stock", broken(_price=_slippage_for_the_trader), "price"),
    "prices between ticks": ("stock", broken(_price=_not_on_the_tick), "tick"),
    "no least commission": ("stock", broken(fees=_no_least_commission), "fees"),
    "stamp duty both ways": ("stock", broken(fees=_stamp_duty_both_ways), "fees"),
    "purchases before sales": ("swap", broken(_rank=_purchases_first), "sequence"),
    "unfilled purchases live on": ("board", broken(_wait=_purchases_wait), "dead_order"),
    "purchases live through a halt": ("stock", broken(_halt=_halts_are_forgotten), "dead_order"),
    "a trailing line from the close": ("america", broken(_closing=_from_the_close), "trailing"),
    "all cash is reinvested": ("reinvest", broken(_closing=_spends_all), "quantity"),
    "rights cost nothing": ("hongkong", broken(_events=_rights_for_nothing), "cash"),
    "the high before the purchase counts": ("america", broken(_reach=_high_counts), "ambiguous"),
    "no exit on the first day": ("america", broken(_reach=_no_exit_on_the_first_day), "missed_fill"),
    "a limit is the price even when the open is better": ("stock", broken(_reach=_limit_is_the_price), "price"),
    "the end costs nothing": ("stock", broken(_record=_end_without_costs), "fees"),
}


@pytest.mark.parametrize("name", WRONG_RULES)
def test_a_run_with_a_wrong_rule_is_found_and_named(name):
    scene, desk, expected = WRONG_RULES[name]
    wrong = SCENES[scene].run(desk)
    assert wrong != RIGHT[scene], "the scene has nothing that this rule changes"
    problems = SCENES[scene].check(wrong).problems
    assert problems and problems[0]["code"] == expected, [(item["date"], item["code"], item["order_id"], item["field"], item["expected"], item["got"])
                                                          for item in problems[:4]]
