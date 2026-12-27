"""Several stocks in one account (portfolio/engine.py, account.py): the public runs and the golden rows fill by fill and day by day, what each reason
looks like, and what holds for every run."""
import json
import os
import random
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

import pandas as pd
import pytest

from backtesting.broker import BrokerConfig
from backtesting.contracts import CorporateAction, MarketData
from backtesting.engine import RunCancelled
from backtesting.portfolio import methods, referee
from backtesting.portfolio.contracts import PLACES, REASONS, Holding, Schedule, validate_portfolio
from backtesting.portfolio.engine import hold, home_of, reason_text, run
from tests.backtesting.portfolio.cases import CODES, END, MONTH_ENDS, PUBLIC, RATES, RUNS, START, Rates, Run, configs, holdings, record, reference, ticker_of
from tests.backtesting.portfolio.own import plain_costs
from tests.backtesting.real_runs import free

exact = lambda value: Decimal(str(value))                                                                          # noqa: E731


def method_of(asked, days=MONTH_ENDS, data=PUBLIC):
    how, named = asked.method, lambda weights: {ticker_of(code, data): float(weight) for code, weight in weights.items()}
    return {"fixed": lambda: methods.fixed(named(how["weights"]), days), "band": lambda: methods.band(named(how["weights"]), how["band"]),
            "top": lambda: methods.top(how["count"], how["lookback"], days, how["skip_falling"]), "above": lambda: methods.above(how["days"], days),
            "given": lambda: lambda evening: named(how["days"][evening.day]) if evening.day in how["days"] else None}[how["kind"]]()


def play(asked, stocks=None, start=START, end=END, days=MONTH_ENDS, data=PUBLIC, rates=RATES):
    stocks = stocks or holdings(asked.codes, data)
    common = dict(capital=asked.capital, costs=configs(asked), exchange_cost=asked.exchange_cost, start=start, end=end, rates=rates)
    if asked.method["kind"] == "hold":
        made = hold(stocks, {ticker_of(code, data): float(part) for code, part in asked.method["weights"].items()}, **common)
    else:
        made = run(stocks, method_of(asked, days, data), leave_small=asked.leave_small, retry=asked.retry, **common)
    validate_portfolio(made)
    json.dumps(made)
    return made


def holds_for_every_run(made):
    assert min(made["cash"]) >= 0 and min(map(min, made["held"].values())) >= 0
    assert sum(map(exact, made["earned"].values())) == exact(made["value"][-1]) - exact(made["capital"])
    assert made["events"] or all(order["filled"] <= order["shares"] for order in made["orders"])


# ---- the two sets of answers ------------------------------------------------------------------------------------------------------- #

@pytest.mark.parametrize("name", RUNS)
def test_a_public_run(name):
    """The whole record: fills, decisions, orders with their tries, events and every daily number."""
    made, wanted = play(RUNS[name]), record(name)
    holds_for_every_run(made)
    if wanted["spent"] is not None:
        made["spent"] = round(made["spent"], 4)
    assert {field: made[field] == wanted[field] for field in wanted if field not in ("engine_version", "notes")} \
        == {field: True for field in wanted if field not in ("engine_version", "notes")}


GOLD = reference()
CASES = {case["id"]: case for case in GOLD["cases"]} if GOLD else {}
PLAIN = dict(cost_times=0.0, exchange_cost=0.0, leave_small=0.0, dividend_tax="none", retry=False)
WAIT, BAND = {**PLAIN, "retry": True}, {"leave_small": 0.0}
FIVE, MIXED = ("600519", "688981", "000002", "002594", "300750"), ("510300", "300750", "00700", "NVDA")
C60, THREE = {"510300": 0.6, "002594": 0.4}, {"510300": 0.4, "300750": 0.4, "600519": 0.2}
EVEN = {code: 0.2 for code in FIVE}


def of_case(name, **settings):
    """A case of cases.json: (run, start, end, days, changes of the bars)."""
    def made():
        case = CASES[name]
        how = case["decide"]
        method = {"weights": lambda: {"kind": "fixed", "weights": how["weights"]}, "dated": lambda: {"kind": "given", "days": how["days"]},
                  "top": lambda: {"kind": "top", "count": how["top"], "lookback": how["lookback"], "skip_falling": False},
                  "band": lambda: {"kind": "band", "weights": how["weights"], "band": float(how["band"])}}[how["kind"]]()
        return Run(tuple(case["stocks"]), method, capital=float(case["capital"]), **settings), case["start"], case["end"], set(how.get("days", ())), \
            {"bar_changes": case.get("bar_changes", [])}
    return made


def of(codes, method, start="2022-08-31", days="a", capital=1_000_000.0, end="2026-12-24", changes=lambda: {}, **settings):
    return lambda: (Run(tuple(codes), method, capital=capital, **settings), start, end, set(CASES[days]["decide"]["days"]), changes())


def held_line(codes, weights, start="2022-08-31", capital=1_000_000.0, changes=lambda: {}):
    return of(codes, {"kind": "hold", "weights": weights}, start, capital=capital, changes=changes)


def _sessions(day, count):
    days = GOLD["sessions"]["CN"]
    return days[days.index(day):][:count]


def _at_the_lower_limit(code="000002", day="2023-02-01", count=25):
    """One price at the limit for ``count`` sessions, then the old returns go on."""
    cent, bars = Decimal("0.01"), GOLD["bars"][code]
    cut = next(at for at, row in enumerate(bars) if row[0] >= day)
    price, out = exact(bars[cut - 1][4]), []
    for at, row in enumerate(bars[cut:]):
        if at < count:
            price = (price * Decimal("0.9")).quantize(cent, ROUND_HALF_UP)
            out.append([row[0], *[float(price)] * 4, 100000])
        else:
            factor = price / exact(bars[cut + count - 1][4])
            out.append([row[0], *(float((exact(value) * factor).quantize(cent, ROUND_HALF_UP)) for value in row[1:5]), row[5]])
    return {"bar_changes": [{"stock": code, "bars": out}]}


BEST, GIVEN = {"kind": "top", "count": 2, "lookback": 60, "skip_falling": True}, {"kind": "given", "days": {
    "2022-12-30": {"000002": 0.5, "300750": 0.5}, "2023-01-31": {"600519": 0.5, "300750": 0.5}}}
#: row: (what was asked, fills, final value) as in the design; the files of the reference have every fill and day.
ROWS = {
    "a0": (of_case("a", **PLAIN), 125, 948126.31), "b0": (of_case("b", **PLAIN), 93, 917476.55), "c0": (of_case("c", **WAIT), 23, 494733.27),
    "d1": (of_case("d1", **PLAIN), 6, 866106.80), "d1w": (of_case("d1", **WAIT), 7, 808708.01), "d2": (of_case("d2", **PLAIN), 6, 952307.56),
    "d2w": (of_case("d2", **WAIT), 7, 913998.79), "d3": (of_case("d3", **PLAIN), 4, 982653.55), "d3w": (of_case("d3", **WAIT), 4, 982653.55),
    "e0": (of_case("e", **PLAIN), 13, 1246272.85), "f0": (of_case("f", **PLAIN), 160, 2065291.21), "f0w": (of_case("f", **WAIT), 181, 2055537.92),
    "f1w": (of_case("f", leave_small=0.0, dividend_tax="none"), 180, 2027394.43), "c1": (of_case("c", leave_small=0.0, dividend_tax="none", exchange_cost=0.0), 23, 494497.79),
    "a": (of_case("a"), 85, 951173.86), "b": (of_case("b"), 67, 890630.83), "c": (of_case("c", **BAND), 23, 494497.79), "d1p": (of_case("d1"), 7, 807788.99),
    "e": (of_case("e"), 12, 1235440.08), "f": (of_case("f"), 66, 2059668.37), "f_withheld": (of_case("f", withheld=0.1), 67, 2057621.10),
    "b_none": (of_case("b", cost_times=0.0), 69, 901087.85), "b_double": (of_case("b", cost_times=2.0), 66, 858055.07),
    "top_page": (of(FIVE, BEST, "2022-11-30", "b"), 67, 725131.63), "top_mixed": (of(MIXED, BEST, "2022-11-30", "f"), 63, 2783655.72),
    "top_halted": (of(FIVE, BEST, "2022-11-30", "b", changes=lambda: {"gone": {"688981": _sessions("2025-09-10", 60)}}), 69, 774639.48),
    "above": (of(FIVE, {"kind": "above", "days": 200}, "2023-06-30"), 66, 977699.22),
    "band_small": (of(C60, {"kind": "band", "weights": C60, "band": 0.05}, capital=100_000.0, **BAND), 12, 96703.03),
    "band_moutai": (of(THREE, {"kind": "band", "weights": THREE, "band": 0.05}, capital=300_000.0, **BAND), 25, 310806.68),
    "sale_waits": (of(("600519", "300750", "000002"), GIVEN, "2022-12-30", end="2023-12-29", changes=_at_the_lower_limit), 3, 423395.45),
    "hold_a": (held_line(FIVE, EVEN), 5, 1124032.73), "hold_b": (held_line(FIVE, EVEN, "2022-11-30"), 5, 1179248.95),
    "hold_a_halt": (held_line(FIVE, EVEN, changes=lambda: {"gone": {"688981": _sessions("2022-08-31", 2)[1:]}}), 5, 1126419.34),
    "hold_a_later": (held_line(FIVE, EVEN, changes=lambda: {"first": {"688981": "2024-02-01"}}), 5, 1089756.89),
    "hold_a_small": (held_line(FIVE, EVEN, capital=100_000.0), 4, 127872.56), "hold_above": (held_line(FIVE, EVEN, "2023-06-30"), 5, 1073612.95),
    "hold_c": (held_line(C60, C60, capital=500_000.0), 2, 478614.80), "hold_f": (held_line(MIXED, {code: 0.25 for code in MIXED}), 4, 3173458.57)}


@pytest.mark.skipif(GOLD is None, reason="PDT_REFERENCE is not set")
@pytest.mark.parametrize("name", ROWS)
def test_a_golden_row(name):
    asked, fills, final = ROWS[name]
    asked, start, end, days, changes = asked()
    made = play(asked, holdings(asked.codes, GOLD, **changes), start, end, days, GOLD, Rates(GOLD))
    holds_for_every_run(made)
    assert (len(made["fills"]), made["value"][-1]) == (fills, final)
    wanted = json.loads((Path(os.environ["PDT_REFERENCE"]) / "prototype" / "settled" / "golden" / f"{name}.json").read_text("utf8"))
    code = {ticker_of(one, GOLD): one for one in asked.codes}
    shown = [[fill["date"], code[fill["ticker"]], fill["shares"] * (1 if fill["side"] == "buy" else -1), exact(fill["price"]), sum(map(exact, fill["fees"].values())),
              exact(fill["spread_cost"]) + exact(fill["impact_cost"]), exact(fill["dividend_tax"])] for fill in made["fills"]]
    assert shown == [[*row[:3], *map(exact, row[3:])] for row in wanted["all_fills"]]
    assert list(zip(made["dates"], map(exact, made["value"]))) == [(day, exact(value)) for day, value in wanted["values"]]
    by_code = lambda numbers: {code[ticker]: number for ticker, number in numbers.items()}                         # noqa: E731
    assert [[row["date"], by_code(row["weights"]), by_code(row["target"])] for row in made["decisions"]] == [[day, weights, target] for day, _, weights, target in wanted["decided"]]
    assert {one: exact(value) for one, value in by_code(made["earned"]).items()} == {one: exact(value) for one, value in wanted["earned"].items()}
    assert sum(map(exact, made["exchange"].values())) == exact(wanted["exchange"])
    assert by_code({ticker: held[-1] for ticker, held in made["held"].items()}) == wanted["held"]
    if "spent" in wanted:
        assert round(made["spent"], 4) == wanted["spent"]


# ---- what each reason looks like --------------------------------------------------------------------------------------------------- #

DAYS = [str(day.date()) for day in pd.bdate_range("2024-03-01", periods=30)]


def stock(rows, ticker="SHA:600001", place="CN", actions=(), sessions=DAYS, listed=None):
    """``rows``: {day: (open, close) or (open, high, low, close[, volume])}; other sessions from the first row on are halts. Days as numbers of DAYS."""
    table = {DAYS[day]: row if len(row) > 2 else (row[0], max(row), min(row), row[1]) for day, row in rows.items()}
    frame = pd.DataFrame([[*row[:4], row[4] if len(row) > 4 else 1e7] for row in table.values()], columns=["open", "high", "low", "close", "volume"],
                         index=pd.DatetimeIndex(list(table)), dtype=float)
    return Holding(ticker, ticker[-4:], PLACES[place], place, MarketData.build(ticker, frame, actions, sessions=sessions, listed=listed))


def steady(price, count=30, **changes):
    return {**{day: (price, price * 1.02, price * 0.98, price) for day in range(count)}, **{int(day[1:]): row for day, row in changes.items()}}


def plain(**more):
    """Neither fees nor costs."""
    return {place: free(cost_model="none", **more) for place in PLACES}


def made_of(stocks, plan, end=12, capital=100_000.0, costs=None, exchange_cost=0.0, leave_small=0.0, start=0, rates=RATES, **more):
    """``plan``: {number of the day: weights}."""
    plan = {DAYS[day]: weights for day, weights in plan.items()}
    made = run(stocks, lambda evening: plan.get(evening.day), capital=capital, costs=costs or plain(), exchange_cost=exchange_cost, start=DAYS[start], end=DAYS[end],
               leave_small=leave_small, rates=rates, **more)
    validate_portfolio(made)
    holds_for_every_run(made)
    return made


def shown(order):
    return order["side"], order["shares"], order["filled"], order["status"], [(DAYS.index(tried["date"]), tried["reason"], tried["left"]) for tried in order["tries"]]


ONE, TWO = "SHA:600001", "SHA:600002"


def test_a_purchase_at_the_upper_limit_lapses_and_a_sale_at_the_lower_one_waits():
    up, down = {"_1": (11, 11, 11, 11)}, {"_3": (9, 9, 9, 9), "_4": (8.1, 8.1, 8.1, 8.1), "_5": (8.0, 8.0)}
    made = made_of([stock(steady(10, **up))], {0: {ONE: 1.0}})
    assert [shown(order) for order in made["orders"]] == [("buy", 10000, 0, "expired", [(1, "limit_up", 10000)])] and made["fills"] == []
    made = made_of([stock(steady(10, **down))], {0: {ONE: 0.5}, 2: {}})
    assert shown(made["orders"][1]) == ("sell", 5000, 5000, "filled", [(3, "limit_down", 5000), (4, "limit_down", 5000)])
    assert made["fills"][1]["date"] == DAYS[5] and made["fills"][1]["price"] == 8.0


def test_opened_at_the_limit_and_traded_away_later_fills_as_far_as_the_queue_goes():
    made = made_of([stock(steady(10, _1=(11, 11, 10.5, 10.6, 100_000)))], {0: {ONE: 0.5}})
    assert shown(made["orders"][0]) == ("buy", 5000, 3000, "partial", [(1, "volume", 2000)]), "3 % of the day at the limit"


def test_a_tenth_of_the_day_and_what_becomes_of_the_rest():
    thin = {f"_{day}": (10, 10.2, 9.8, 10, 20_000) for day in range(1, 8)}
    made = made_of([stock(steady(10, **thin))], {0: {ONE: 0.5}, 1: {ONE: 0.0}})
    assert [shown(order) for order in made["orders"]] == [("buy", 5000, 2000, "partial", [(1, "volume", 3000)]), ("sell", 2000, 2000, "filled", [])]
    wide = {f"_{day}": (10, 10.2, 9.8, 10, 20_000) for day in range(3, 9)}
    made = made_of([stock(steady(10, **wide))], {0: {ONE: 0.5}, 2: {}})
    assert shown(made["orders"][1]) == ("sell", 5000, 5000, "filled", [(3, "volume", 3000), (4, "volume", 1000)]), "a sale goes on until it is done"
    made = made_of([stock(steady(10, **wide))], {0: {ONE: 0.5}, 2: {}, 3: {ONE: 0.25}})
    assert [shown(order) for order in made["orders"][1:]] == [("sell", 5000, 2000, "partial", [(3, "volume", 3000)]), ("sell", 500, 500, "filled", [])]


def test_a_halt():
    halted = {day: row for day, row in steady(10).items() if day not in (1, 5, 6)}
    made = made_of([stock(halted)], {0: {ONE: 0.5}, 2: {ONE: 0.5}, 4: {}})
    assert [shown(order) for order in made["orders"]] == [
        ("buy", 5000, 0, "expired", [(1, "suspended", 5000)]), ("buy", 5000, 5000, "filled", []), ("sell", 5000, 5000, "filled", [(5, "suspended", 5000), (6, "suspended", 5000)])]
    made = made_of([stock({day: row for day, row in steady(10).items() if day < 5})], {0: {ONE: 0.5}, 4: {}, 8: {ONE: 0.4}, 9: {}}, end=11)
    assert [order["status"] for order in made["orders"]] == ["filled", "cancelled", "cancelled", "open_at_end"], "the next decision takes its place"
    assert made["marks"][ONE][-1] == 10.0 and made["value"][-1] == 100_000


def test_money_that_a_waiting_sale_has_to_bring():
    first = stock(steady(10, _4=(9, 9, 9, 9), _5=(9, 9.2, 8.8, 9)))
    second = stock({**steady(10), 6: (10.1, 10.1)}, TWO)
    made = made_of([first, second], {0: {ONE: 0.9}, 3: {TWO: 0.9}})
    sale, purchase = made["orders"][1:]
    assert shown(sale) == ("sell", 9000, 9000, "filled", [(4, "limit_down", 9000)])
    assert shown(purchase) == ("buy", 9000, 9000, "filled", [(4, "cash_waiting", 8000)]), "one order, with one id for both fills"
    assert [(fill["date"], fill["order"], fill["shares"]) for fill in made["fills"][1:]] == [(DAYS[4], "o3", 1000), (DAYS[5], "o2", 9000), (DAYS[5], "o3", 8000)]
    alone = made_of([first, second], {0: {ONE: 0.9}, 3: {TWO: 0.9}}, retry=False)
    assert shown(alone["orders"][2]) == ("buy", 9000, 1000, "partial", [(4, "cash", 8000)])
    # Opened higher than it closed, and nothing is sold: the last try is the first one.
    dear = stock(steady(10, _1=(10.4, 10.4)))
    assert shown(made_of([dear], {0: {ONE: 1.0}})["orders"][0]) == ("buy", 10000, 9600, "partial", [(1, "cash", 400)])


def test_a_lot_that_is_too_dear_and_a_stock_that_is_not_listed():
    later = stock({day: row for day, row in steady(20).items() if day >= 5}, TWO)
    made = made_of([stock(steady(1500)), later], {0: {ONE: 0.5, TWO: 0.5}, 6: {TWO: 0.5}})
    assert [shown(order) for order in made["orders"]] == [("buy", 100, 0, "not_sent", [(0, "lot_too_dear", 100)]), ("buy", 0, 0, "not_sent", [(0, "not_listed", 0)]),
                                                          ("buy", 2500, 2500, "filled", [])]
    assert (made["orders"][0]["tries"][0]["lot"], made["orders"][0]["tries"][0]["share"]) == (150_000.0, 50_000.0)
    assert made["decisions"][0]["target"] == {ONE: 0}, "without a price there is no target"
    assert [(note["id"], note.get("ticker")) for note in made["notes"]] == [("end", None), ("listed_later", TWO)]
    assert made["notes"][1]["text"] == f"0002 {DAYS[5]} 才上市，在那以前它的份额留作现金。"


def test_every_reason_has_its_words():
    said = {reason: reason_text({"reason": reason, "lot": 123400.0, "share": 56780.2}, "CNY") for reason in REASONS}
    assert said == {"limit_down": "跌停，卖不掉", "limit_up": "涨停，买不到", "suspended": "停牌", "cash_waiting": "钱不够，还在等卖出的钱", "cash": "钱不够",
                    "lot_too_dear": "一手太贵：一手 ¥123,400，分到 ¥56,780", "volume": "当天成交太少，只成交了一部分", "not_listed": "还没上市",
                    "fees_unpaid": "卖得的钱不够付费用，账户里也没有钱可以垫"}


def test_a_sale_that_brings_less_than_its_fees_waits_until_the_cash_can_pay_them():
    """100 shares at 1 yuan with a least fee of 100: selling them costs money, and there are 5 yuan."""
    one, costs = stock(steady(1.0, _4=(0.94, 0.96, 0.93, 0.94), _5=(0.94, 0.96, 0.93, 0.94))), plain_costs(min_commission=100.0)
    made = made_of([one], {0: {ONE: 0.5}, 3: {}}, capital=205.0, costs=costs)
    assert shown(made["orders"][1]) == ("sell", 100, 100, "filled", [(4, "fees_unpaid", 100), (5, "fees_unpaid", 100)])
    assert made["cash"][1:6] == [5.0] * 5 and made["cash"][-1] == 4.95, "at 1.00 it brings the fee, and the stamp duty is there"
    plan = {DAYS[0]: {ONE: 0.5}, DAYS[3]: {}}
    told = dict(costs=costs, exchange_cost=0.0, leave_small=0.0, capital=205.0, method={"kind": "given"}, schedule=Schedule("once"))
    assert referee.check(made, [one], RATES, **told).problems == []
    alone = referee.work_out([one], RATES, base=DAYS[0], last=DAYS[12], decisions=plan, **told)
    assert [(order.side, order.status, [row["reason"] for row in order.tries]) for order in alone.orders] == [("buy", "filled", []), ("sell", "filled", ["fees_unpaid"] * 2)]


def test_small_changes_are_left_alone_only_when_the_stock_stays():
    stocks = [stock(steady(10, _3=(10.5, 10.5))), stock(steady(10), TWO)]
    made = made_of(stocks, {0: {ONE: 0.5, TWO: 0.5}, 3: {ONE: 0.5, TWO: 0.5}}, leave_small=0.1)
    assert made["decisions"][1]["left_alone"] == [ONE, TWO] and len(made["fills"]) == 2
    assert len(made_of(stocks, {0: {ONE: 0.5, TWO: 0.5}, 3: {ONE: 0.5, TWO: 0.5}})["fills"]) == 4
    gone = made_of(stocks, {0: {ONE: 0.5, TWO: 0.05}, 3: {ONE: 0.5}}, leave_small=0.1)
    assert gone["decisions"][1]["left_alone"] == [ONE] and gone["fills"][-1]["side"] == "sell", "a target of nothing is sold, however little it is"


def test_the_largest_missing_amount_is_bought_first():
    three = [stock(steady(10), ONE), stock(steady(10, _1=(10.4, 10.4)), TWO), stock(steady(10), "SHA:600003")]
    made = made_of(three, {0: {ONE: 0.3, TWO: 0.4, "SHA:600003": 0.3}})
    assert [fill["ticker"] for fill in made["fills"]] == [TWO, ONE, "SHA:600003"]
    assert shown(made["orders"][2]) == ("buy", 3000, 2800, "partial", [(1, "cash", 200)])


# ---- events, listings, settings ------------------------------------------------------------------------------------------------------ #

def test_a_reverse_split_between_the_evening_and_the_open():
    event = CorporateAction(ex_date=DAYS[1], share_ratio=-0.9)
    made = made_of([stock({0: (10, 10), **{day: (100, 100) for day in range(1, 30)}}, "HKG:00001", "HK", [event])], {0: {"HKG:00001": 0.09}})
    order, = made["orders"]
    assert shown(order) == ("buy", 900, 0, "expired", [(1, "lot_too_dear", 90)]) and (order["tries"][0]["lot"], order["tries"][0]["share"]) == (10_000.0, 9_000.0)
    split = CorporateAction(ex_date=DAYS[3], share_ratio=-0.9)
    rows = {**{day: (10, 10) for day in range(3)}, **{day: (100, 100) for day in range(3, 30)}}
    for weight, sold, status, held in ((0.12, 20, "filled", 100), (0.10, 0, "cancelled", 100)):
        made = made_of([stock(rows, "HKG:00001", "HK", [split])], {0: {"HKG:00001": weight}, 2: {"HKG:00001": weight / 2}})
        assert (made["orders"][1]["filled"], made["orders"][1]["status"], made["held"]["HKG:00001"][-1]) == (sold, status, held), "60 of 120: the odd 20; 50 of 100: nothing"


def test_a_dividend_is_owed_from_the_ex_date_and_arrives_later():
    pays = CorporateAction(ex_date=DAYS[3], cash=0.5, pay_date=DAYS[6])
    made = made_of([stock({**{day: (10, 10) for day in range(3)}, **{day: (9.5, 9.5) for day in range(3, 30)}}, actions=[pays])], {0: {ONE: 0.5}, 8: {}},
                   costs=plain(dividend_tax="rule"))
    assert made["owed"][2:7] == [0.0, 2500.0, 2500.0, 2500.0, 0.0] and set(made["value"][:9]) == {100_000.0}
    assert made["fills"][-1]["dividend_tax"] == 500.0 and made["earned"][ONE] == -500.0, "sold within a month: 20 %"


def test_the_mark_of_a_stock_that_is_halted_on_the_base_day_knows_the_events_of_the_halt():
    pays = CorporateAction(ex_date=DAYS[4], cash=1.0, pay_date=DAYS[4])
    halted = {day: row for day, row in steady(10).items() if day < 3 or day > 7}
    made = made_of([stock({**halted, **{day: (9, 9) for day in range(8, 30)}}, actions=[pays]), stock(steady(10), TWO)], {6: {ONE: 0.45}}, start=6)
    assert made["marks"][ONE][0] == 9.0 and made["decisions"][0]["target"][ONE] == 5000 and made["events"] == []
    assert made["orders"][0]["tries"][0]["reason"] == "suspended"


def test_a_new_listing_has_no_limit_for_its_first_days():
    rows = lambda price: {**{day: (10, 10) for day in range(2, 4)}, **{day: (price, price) for day in range(4, 30)}}      # noqa: E731
    bought = lambda price, listed: shown(made_of([stock(steady(10)), stock(rows(price), TWO, listed=listed)], {0: {}, 3: {TWO: 0.5}})["orders"][0])      # noqa: E731
    assert bought(11, DAYS[2]) == bought(18, DAYS[2]) == ("buy", 5000, 5000, "filled", [])
    assert bought(11, None) == ("buy", 5000, 0, "expired", [(4, "limit_up", 5000)]), "nobody knows that it is new"


def test_the_three_models_of_cost():
    model = lambda name, **more: {place: BrokerConfig(commission_buy=0.0, min_commission=0.0, cost_model=name, **more) for place in PLACES}      # noqa: E731
    bought = lambda costs: made_of([stock(steady(10))], {8: {ONE: 0.5}}, costs=costs, start=8)["fills"][0]                                    # noqa: E731
    paid = bought(model("fixed", slippage_pct=0.001))
    assert (paid["price"], paid["spread_cost"], paid["impact_cost"]) == (10.01, 0.0, 0.0)
    assert bought(model("none", slippage_pct=0.001))["price"] == 10.0
    one, two = bought(model("size", slippage_pct=0.001)), bought(model("size", cost_times=2.0))
    assert (one["price"], one["spread_cost"], one["impact_cost"]) == (10.0, 25.0, 0.0), "half a tick of 10.00; prices that never moved push nothing"
    assert two["spread_cost"] == 50.0


def test_the_settings_belong_to_the_markets():
    costs = {"CN": BrokerConfig(commission_buy=0.001, min_commission=5.0, cost_model="none"), "HK": BrokerConfig(commission_buy=0.002, min_commission=0.0, cost_model="none"),
             "US": BrokerConfig(commission_buy=0.0, cost_model="none")}
    three = [stock(steady(10)), stock(steady(10), "HKG:00001", "HK"), stock(steady(10), "NYSE:ZZZB", "US")]
    made = made_of(three, {0: {ONE: 0.1, "HKG:00001": 0.1, "NYSE:ZZZB": 0.1}}, costs=costs, rates=Always(HKD=0.9, USD=7.0))
    fees = {fill["ticker"]: fill["fees"].get("commission", 0.0) for fill in made["fills"]}
    assert fees == {ONE: 10.0, "HKG:00001": 22.0, "NYSE:ZZZB": 0.0} and [fill["ticker"] for fill in made["fills"]][-1] == "NYSE:ZZZB", "New York opens last"
    with pytest.raises(ValueError, match="fees and dividend tax only"):
        made_of(three, {}, costs={**costs, "US": BrokerConfig(cost_model="size")}, rates=Always(HKD=0.9, USD=7.0))
    # A sale waits without an end and rights are not taken, whatever the settings say.
    waits = made_of([stock({**steady(10, 3)})], {0: {ONE: 0.5}, 2: {}}, end=29, costs=plain(sell_retry_bars=3))
    assert shown(waits["orders"][1])[3] == "open_at_end" and len(waits["orders"][1]["tries"]) == 27
    rights = CorporateAction(ex_date=DAYS[4], rights_ratio=0.3, rights_price=5.0)
    assert made_of([stock(steady(10), actions=[rights])], {0: {ONE: 0.5}})["events"][0]["rights_taken"] == 0


class Always:
    def __init__(self, **rates):
        self.rates = rates

    def on(self, currency, day):
        return exact(self.rates[currency])


def test_the_currency_of_the_account():
    mainland, hong_kong, new_york = stock(steady(10)), stock(steady(10), "HKG:00001", "HK"), stock(steady(10), "NYSE:ZZZB", "US")
    assert [home_of(stocks) for stocks in ([mainland], [hong_kong], [new_york, new_york], [hong_kong, new_york])] == ["CNY", "HKD", "USD", "CNY"]
    made = made_of([hong_kong, stock(steady(10), "HKG:00002", "HK")], {0: {"HKG:00001": 0.5}}, exchange_cost=0.002, rates=None)
    assert (made["home"], made["rates"], made["exchange"]["HKG:00001"], made["fills"][0]["rate"]) == ("HKD", {}, 0.0, 1.0)
    assert [note["id"] for note in made["notes"]] == ["end"]
    mixed = made_of([mainland, new_york], {0: {"NYSE:ZZZB": 0.5}, 5: {}}, exchange_cost=0.002, rates=Always(USD=7.123))
    bought, sold = mixed["fills"]
    assert bought["shares"] == 50_000 // 71.23 == 701 and (bought["rate"], bought["exchange"]) == (7.123, 99.86)
    assert mixed["cash"][1] == round(100_000 - 49_932.23 - 99.86, 2)
    assert mixed["exchange"]["NYSE:ZZZB"] == round(bought["exchange"] + sold["exchange"], 2)
    assert mixed["earned"][ONE] == 0.0 and [note["id"] for note in mixed["notes"]] == ["end", "exchange", "rates"] and "再扣 0.2%。" in mixed["notes"][1]["text"]


# ---- the hold line --------------------------------------------------------------------------------------------------------------------- #

def held_of(stocks, parts, end=25, capital=100_000.0, **more):
    made = hold(stocks, parts, capital=capital, costs=plain(), exchange_cost=0.0, start=DAYS[0], end=DAYS[end], rates=RATES, **more)
    validate_portfolio(made)
    holds_for_every_run(made)
    return made


def test_the_hold_line_buys_every_part_once_at_the_first_open_that_sells():
    thin = {f"_{day}": (10, 10.2, 9.8, 10, 20_000) for day in range(1, 5)}
    made = held_of([stock(steady(10, **thin)), stock({**steady(10), 1: (11, 11, 11, 11), 2: (12, 12)}, TWO)], {ONE: 0.5, TWO: 0.5})
    assert [shown(order) for order in made["orders"]] == [("buy", 5000, 5000, "filled", [(1, "volume", 3000)]), ("buy", 4100, 4100, "filled", [(1, "limit_up", 4500)])]
    assert [fill["date"] for fill in made["fills"] if fill["ticker"] == ONE] == DAYS[1:4] and made["spent"] == round((50_000 + 49_200) / 100_000, 6)
    assert made["decisions"] == [] and made["notes"] == [] and {fill["decided"] for fill in made["fills"]} == {DAYS[0]}


def test_the_hold_line_waits_for_a_lot_it_can_pay_and_stops_when_the_rest_pays_none():
    falls = stock({**{day: (600, 600) for day in range(4)}, **{day: (490, 490) for day in range(4, 30)}})
    made = held_of([falls, stock(steady(1000), TWO)], {ONE: 0.5, TWO: 0.5})
    assert shown(made["orders"][0]) == ("buy", 100, 100, "filled", [(1, "lot_too_dear", 0)]) and made["fills"][0]["date"] == DAYS[4]
    assert (made["orders"][0]["tries"][0]["lot"], made["orders"][0]["tries"][0]["share"]) == (60_000.0, 50_000.0)
    assert shown(made["orders"][1]) == ("buy", 0, 0, "open_at_end", [(1, "lot_too_dear", 0)]) and made["spent"] == 0.49
    rises = {**steady(10, _1=(10, 10.2, 9.8, 10, 48_000)), **{day: (10.9, 11, 10.8, 10.9, 10_000) for day in range(2, 30)}}
    made = held_of([stock(rises)], {ONE: 0.5})
    assert (made["orders"][0]["shares"], made["orders"][0]["status"], made["orders"][0]["filled"]) == (5000, "partial", 4900), "of the 200 missing the 2,000 left pay one lot at 10.90"


def test_a_split_before_the_rest_is_bought():
    split = CorporateAction(ex_date=DAYS[2], share_ratio=1.0)
    rows = {0: (10, 10), 1: (10, 10, 10, 10, 20_000), **{day: (5, 5) for day in range(2, 30)}}
    made = held_of([stock(rows, actions=[split])], {ONE: 0.5})
    assert [fill["shares"] for fill in made["fills"]] == [2000, 6000] and made["held"][ONE][-1] == 10_000 and made["orders"][0]["status"] == "filled"


def test_a_stock_without_a_bar_in_the_first_twenty_days_does_not_count_as_not_spent():
    later = stock({day: row for day, row in steady(10).items() if day > 22}, TWO)
    made = held_of([stock(steady(10)), later], {ONE: 0.5, TWO: 0.5})
    assert made["spent"] == 1.0 and shown(made["orders"][1]) == ("buy", 5000, 5000, "filled", [(1, "not_listed", 0)])
    assert held_of([later], {TWO: 1.0}, end=25)["spent"] == 1.0, "the days of the account begin with its first bar"


# ---- the evening, cancelling, what holds for every run ----------------------------------------------------------------------------------- #

def test_an_evening_knows_its_day_and_keeps_it():
    seen = []
    stocks = holdings()
    run(stocks, lambda evening: seen.append(evening) or ({ticker_of("605991"): 0.5} if evening.first else None), capital=1e6, costs=configs(RUNS["top_mixed"]),
        exchange_cost=0.002, start=START, end="2023-12-29", leave_small=0.1, rates=RATES)
    first, last, halt = seen[0], seen[-1], next(evening for evening in seen if evening.day == "2023-11-02")
    assert (first.first, first.since, last.first, last.since) == (True, 1, False, len(seen) - 1)
    assert ticker_of("688999") in halt.halted and ticker_of("688999") not in halt.fresh and list(halt.held) == [ticker_of(code) for code in CODES]
    assert len(first.signal(ticker_of("605992"))) == 0 and first.whole(ticker_of("605992"), 0.5) == 0 and first.worth[ticker_of("605992")] == 0
    line = halt.signal(ticker_of("688999"))
    assert line[-1] == line[-2] == line[-3] and len(line) == sum(day <= halt.day for day in PUBLIC["sessions"]["CN"])
    with pytest.raises(ValueError):
        line[0] = 1.0
    # Kept evenings answer as they did on their day, so the page can ask a method for the last one after the run.
    assert first.whole(ticker_of("519901"), 0.5) == int(1e6 / 2 / PUBLIC["bars"]["519901"][[row[0] for row in PUBLIC["bars"]["519901"]].index(START)][4]) // 100 * 100
    assert len(methods.top(2, 20, {last.day})(last)) == 2


def test_stop_and_progress():
    told, asked = [], []
    stocks = holdings(["519901", "605991"])
    run(stocks, methods.fixed({}, ()), capital=1e5, costs=plain(), exchange_cost=0.0, start=START, end="2023-09-28", leave_small=0.0, rates=RATES,
        progress=lambda done, total: told.append((done, total)))
    assert told[0] == (1, len(told)) and told[-1] == (len(told), len(told))
    for line in (run, hold):
        what = methods.fixed({}, ()) if line is run else {ticker_of("519901"): 1.0}
        with pytest.raises(RunCancelled):
            line(stocks, what, capital=1e5, costs=plain(), exchange_cost=0.0, start=START, end=END, rates=RATES, stop=lambda: asked.append(1) or len(asked) % 5 == 0,
                 **({"leave_small": 0.0} if line is run else {}))
    assert len(asked) == 10
    with pytest.raises(ValueError):
        run(stocks, methods.fixed({}, ()), capital=1e5, costs=plain(), exchange_cost=0.0, start="2030-01-01", end="2030-02-01", leave_small=0.0, rates=RATES)


def any_run(rnd):
    codes = tuple(rnd.sample(CODES, rnd.randint(2, 6)))
    raw = [rnd.random() for _ in codes]
    weights = {code: round(part / sum(raw) * rnd.choice([0.99, 0.8]), 3) for code, part in zip(codes, raw)}
    method = rnd.choice([{"kind": "fixed", "weights": weights}, {"kind": "band", "weights": weights, "band": rnd.choice([0.02, 0.05])}, {"kind": "hold", "weights": weights},
                         {"kind": "top", "count": rnd.randint(1, 3), "lookback": rnd.choice([5, 20]), "skip_falling": rnd.random() < 0.5},
                         {"kind": "above", "days": rnd.choice([5, 20])}])
    asked = Run(codes, method, capital=rnd.choice([50_000.0, 333_333.0, 2_000_000.0]), cost_times=rnd.choice([0.0, 1.0, 2.0]), exchange_cost=rnd.choice([0.0, 0.002]),
                leave_small=0.0 if method["kind"] == "band" else rnd.choice([0.0, 0.1]), withheld=rnd.choice([0.0, 0.1]))
    gone = {}
    for code in codes:
        days = [row[0] for row in PUBLIC["bars"][code]]
        at = rnd.randrange(30, len(days) - 30)
        gone[code] = days[at:at + rnd.choice([0, 1, 5])]
    return asked, gone


@pytest.mark.parametrize("seed", range(20))
def test_what_comes_later_changes_nothing_before(seed):
    """200 random runs on data that ends on a random day: up to that day everything is as with the whole data."""
    rnd = random.Random(seed)
    for _ in range(10):
        asked, gone = any_run(rnd)
        whole = holdings(asked.codes, gone=gone)
        listed = max(stock.market.raw.index[0] for stock in whole).strftime("%Y-%m-%d")
        day = rnd.choice([day for day in PUBLIC["sessions"]["CN"] if max(listed, "2023-07-10") <= day < "2024-06-01"])
        cut = [Holding(stock.ticker, stock.name, stock.currency, stock.place, stock.market.cut(day)) for stock in whole]
        long, short = play(asked, whole), play(asked, cut, end=day)
        holds_for_every_run(long)
        holds_for_every_run(short)
        days = len(short["dates"])
        assert long["dates"][:days] == short["dates"]
        for name in ("cash", "owed", "value"):
            assert long[name][:days] == short[name], (name, asked)
        for name in ("held", "marks", "rates"):
            assert {key: line[:days] for key, line in long[name].items()} == short[name], (name, asked)
        for name in ("decisions", "fills", "events"):
            assert [row for row in long[name] if row["date"] <= day] == short[name], (name, asked)
        assert [(order["id"], order["shares"]) for order in long["orders"] if order["decided"] <= day and order["shares"]][:len(short["orders"])] \
            == [(order["id"], order["shares"]) for order in short["orders"] if order["shares"]] or asked.method["kind"] == "hold"
