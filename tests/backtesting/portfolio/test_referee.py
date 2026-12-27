"""The second program for several stocks: it comes to the settled answers by itself, it agrees with right records, and it finds planted mistakes."""
import ast
import copy
import json
import os
import time
from decimal import Decimal
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from backtesting.contracts import InstrumentFacts, MarketData
from backtesting.portfolio import referee
from backtesting.portfolio.contracts import Holding, Schedule, validate_portfolio
from backtesting.portfolio.referee import BOOKS, LABELS, RULES
from tests.backtesting.portfolio.cases import ANSWERS, CODES, END, PUBLIC, RATES, RUNS, START, Rates, Run, configs, holdings, record, reference, ticker_of
from tests.backtesting.portfolio.own import asked, plain_costs, record_of, stock, weekdays, worked

exact = lambda value: Decimal(str(value))                                                                          # noqa: E731
PORTFOLIO = Path(referee.__file__).resolve().parent


def report(name, made, **other):
    what, holds = asked(name)
    what.update(other)
    return referee.check_hold(made, **what) if holds else referee.check(made, **what)


# ------------------------------------------------------------------ the public runs, and the golden ones

@pytest.mark.parametrize("name", RUNS)
def test_a_right_record_has_no_difference_at_all(name):
    found = report(name, record(name))
    assert found.problems == [] and found.max_difference == 0.0 and found.final_value == float(ANSWERS[name]["final"])
    assert (found.fills, found.compared_days) == (ANSWERS[name]["fills"], len(ANSWERS[name]["values"]) - 1)
    assert [row["code"] for row in found.unchecked] == (["method"] if RUNS[name].method["kind"] == "given" else [])


@pytest.mark.parametrize("name", RUNS)
def test_it_comes_to_the_settled_answers_without_a_record(name):
    done, answer = worked(name), ANSWERS[name]
    code = {ticker_of(code): code for code in CODES}
    assert done.value == list(map(exact, answer["values"]))
    assert [[fill["date"], code[fill["ticker"]], fill["shares"] * (1 if fill["side"] == "buy" else -1)] for fill in done.fills] == [row[:3] for row in answer["all_fills"]]
    assert [[row["date"], {code[ticker]: shares for ticker, shares in row["target"].items()}] for row in done.decisions] == [[day, target] for day, _, target in answer["decided"]]
    assert {code[ticker]: money for ticker, money in done.earned.items()} == {name: exact(money) for name, money in answer["earned"].items()}
    assert sum(done.earned.values()) == done.value[-1] - done.capital and sum(done.exchange.values()) == exact(answer["exchange"])
    validate_portfolio(record_of(done))


needs_reference = pytest.mark.skipif(not os.environ.get("PDT_REFERENCE"), reason="PDT_REFERENCE names the folder of the golden cases with real prices")
_FIVE, _MIXED = ("600519", "688981", "000002", "002594", "300750"), ("510300", "300750", "00700", "NVDA")
_60, _THREE = {"510300": 0.6, "002594": 0.4}, {"510300": 0.4, "300750": 0.4, "600519": 0.2}
_PLAIN = dict(times=0.0, exchange=0.0, small=0.0, tax="none", retry=False)
_WAIT, _LATER = {**_PLAIN, "retry": True}, dict(start="2022-11-30")
_TWO = {"kind": "top", "count": 2, "lookback": 60, "skip_falling": False}
_EVEN = {"kind": "fixed"}
#: name: (stocks, method, what differs from a run of the page, fills, final value, more of the table)
GOLDEN = {
    "a0": (_FIVE, _EVEN, _PLAIN, 125, "948126.31"), "b0": (_FIVE, _TWO, {**_PLAIN, **_LATER}, 93, "917476.55"),
    "c0": (tuple(_60), {**_EVEN, "weights": _60}, {**_WAIT, "band": 0.05, "capital": 5e5}, 23, "494733.27"),
    "d1": (_FIVE, _TWO, {**_PLAIN, "case": "d1"}, 6, "866106.80"), "d1w": (_FIVE, _TWO, {**_WAIT, "case": "d1"}, 7, "808708.01"),
    "d2": (_FIVE, _TWO, {**_PLAIN, "case": "d2"}, 6, "952307.56"), "d2w": (_FIVE, _TWO, {**_WAIT, "case": "d2"}, 7, "913998.79"),
    "d3": (_FIVE, _TWO, {**_PLAIN, "case": "d3"}, 4, "982653.55"), "d3w": (_FIVE, _TWO, {**_WAIT, "case": "d3"}, 4, "982653.55"),
    "e0": (("600519", "002594", "300750"), None, {**_PLAIN, "case": "e"}, 13, "1246272.85"),
    "f0": (_MIXED, _EVEN, _PLAIN, 160, "2065291.21"), "f0w": (_MIXED, _EVEN, _WAIT, 181, "2055537.92"),
    "a": (_FIVE, _EVEN, {}, 85, "951173.86", {"spread": "911.71", "impact": "479.00"}),
    "b": (_FIVE, _TWO, _LATER, 67, "890630.83", {"tax": "5160.56"}), "top_page": (_FIVE, {**_TWO, "skip_falling": True}, _LATER, 67, "725131.63", {"tax": "4167.64"}),
    "top_halted": (_FIVE, {**_TWO, "skip_falling": True}, {**_LATER, "halted": ("688981", "2025-09-10", 60)}, 69, "774639.48"),
    "above": (_FIVE, {"kind": "above", "days": 200}, dict(start="2023-06-30"), 66, "977699.22", {"tax": "653.17"}),
    "c": (tuple(_60), {**_EVEN, "weights": _60}, dict(band=0.05, capital=5e5), 23, "494497.79", {"decisions": 12}),
    "band_small": (tuple(_60), {**_EVEN, "weights": _60}, dict(band=0.05, capital=1e5), 12, "96703.03", {"decisions": 7}),
    "band_moutai": (tuple(_THREE), {**_EVEN, "weights": _THREE}, dict(band=0.05, capital=3e5), 25, "310806.68", {"decisions": 18}),
    "d1p": (_FIVE, _TWO, {"case": "d1"}, 7, "807788.99"), "e": (("600519", "002594", "300750"), None, {"case": "e"}, 12, "1235440.08", {"tax": "2602.08"}),
    "f": (_MIXED, _EVEN, {}, 66, "2059668.37", {"exchange": "5487.14"}), "f_withheld": (_MIXED, _EVEN, dict(withheld=0.1), 67, "2057621.10", {"exchange": "5457.38"}),
    "top_mixed": (_MIXED, {**_TWO, "skip_falling": True}, _LATER, 63, "2783655.72", {"exchange": "58965.91"}),
    "b_none": (_FIVE, _TWO, {**_LATER, "times": 0.0}, 69, "901087.85"), "b_double": (_FIVE, _TWO, {**_LATER, "times": 2.0}, 66, "858055.07"),
    "hold_a": (_FIVE, "hold", {}, 5, "1124032.73", {"spent": "0.9825"}),
    "hold_a_halt": (_FIVE, "hold", {"halted": ("688981", "2022-09-01", 1)}, 5, "1126419.34", {"spent": "0.9825"}),
    "hold_a_later": (_FIVE, "hold", {"first": {"688981": "2024-02-01"}}, 5, "1089756.89", {"spent": "0.9781"}),
    "hold_a_small": (_FIVE, "hold", {"capital": 1e5}, 4, "127872.56", {"spent": "0.3840"}), "hold_b": (_FIVE, "hold", _LATER, 5, "1179248.95", {"spent": "0.9510"}),
    "hold_above": (_FIVE, "hold", dict(start="2023-06-30"), 5, "1073612.95", {"spent": "0.9366"}),
    "hold_c": (tuple(_60), "hold", dict(capital=5e5, parts=_60), 2, "478614.80", {"spent": "0.9992"}), "hold_f": (_MIXED, "hold", {}, 4, "3173458.57", {"spent": "0.9791"})}


def golden(codes, method, *, times=1.0, exchange=0.002, small=0.1, tax="rule", withheld=0.0, retry=True, capital=1e6, start="2022-08-31", end="2026-12-24", band=0.0,
           case=None, halted=None, first=None, parts=None):
    """(the arguments of check or check_hold, the run by the second program) of a golden row. It finds the evenings of decision by the calendar."""
    data = reference()
    case, by_ticker = next((row for row in data["cases"] if row["id"] == case), None), lambda weights: {ticker_of(code, data): float(part) for code, part in weights.items()}
    gone, sessions = {}, data["sessions"]["CN"]
    if halted:
        gone = {halted[0]: sessions[sessions.index(halted[1]):][:halted[2]]}
    start, end = (case["start"], case["end"]) if case else (start, end)
    stocks = holdings(codes, data, gone=gone, first=first or {}, bar_changes=case.get("bar_changes", ()) if case else ())
    what = dict(stocks=stocks, rates=Rates(data), costs=configs(Run(codes, {}, cost_times=times, dividend_tax=tax, withheld=withheld)), exchange_cost=exchange, capital=capital)
    if method == "hold":
        what["parts"] = by_ticker(parts or dict.fromkeys(codes, 1 / len(codes)))
        return what, referee.work_out_hold(base=start, last=end, **what)
    plan = None
    if method is None:
        method, plan = {"kind": "given"}, {day: by_ticker(weights) for day, weights in case["decide"]["days"].items()}
    if "weights" in method:
        method = {**method, "weights": by_ticker(method["weights"])}
    what.update(method=method, schedule=Schedule("day", band) if band else Schedule("month"), leave_small=small, retry=retry)
    return what, referee.work_out(base=start, last=end, decisions=plan, **what)


@needs_reference
@pytest.mark.parametrize("name", GOLDEN)
def test_the_golden_rows(name):
    codes, method, other, fills, final, more = (*GOLDEN[name], {})[:6]
    what, done = golden(codes, method, **other)
    assert (len(done.fills), str(done.value[-1])) == (fills, final)
    found = {"spread": sum(fill["spread_cost"] for fill in done.fills), "impact": sum(fill["impact_cost"] for fill in done.fills), "decisions": len(done.decisions),
             "tax": sum(fill["dividend_tax"] for fill in done.fills), "exchange": sum(done.exchange.values()),
             "spent": done.spent and done.spent.quantize(Decimal("0.0001"))}
    assert {key: str(found[key]) for key in more} == {key: str(value) for key, value in more.items()}
    # Every fill and every day as in the settled file, where the folder has it.
    kept = Path(os.environ["PDT_REFERENCE"]) / "prototype" / "settled" / "golden" / f"{name}.json"
    if kept.exists():
        row, data = json.loads(kept.read_text("utf8")), reference()
        assert done.value == [exact(value) for _, value in row["values"]]
        mine = [(fill["date"], fill["ticker"], fill["shares"] * (1 if fill["side"] == "buy" else -1), fill["price"], sum(fill["fees"].values()),
                 fill["spread_cost"] + fill["impact_cost"]) for fill in done.fills]
        assert sorted(mine) == sorted((day, ticker_of(code, data), shares, *map(exact, money[:3])) for day, code, shares, *money in row["all_fills"])
    checked = (referee.check_hold if method == "hold" else referee.check)(record_of(done), **what)
    assert checked.ok and checked.max_difference == 0


@needs_reference
def test_a_halted_stock_is_not_chosen_in_the_golden_row_and_a_sale_waits_25_days():
    _, done = golden(*GOLDEN["top_halted"][:2], **GOLDEN["top_halted"][2])
    chosen = {row["date"]: [ticker for ticker, weight in row["weights"].items() if weight] for row in done.decisions}
    assert all("SHA:688981" not in chosen[day] for day in ("2025-09-30", "2025-10-31", "2025-11-28"))
    data = copy.deepcopy(reference())
    rows, price, scale = data["bars"]["000002"], None, None
    at = next(number for number, row in enumerate(rows) if row[0] >= "2023-02-01")
    for number, row in enumerate(rows[at:]):
        if number < 25:
            price = ((price or exact(rows[at - 1][4])) * Decimal("0.9")).quantize(Decimal("0.01"), "ROUND_HALF_UP")
            scale = price / exact(row[4])
            row[1:] = [float(price)] * 4 + [100000]
        else:
            row[1:5] = [float((exact(value) * scale).quantize(Decimal("0.01"), "ROUND_HALF_UP")) for value in row[1:5]]
    codes = ("600519", "300750", "000002")
    plan = {"2022-12-30": {"SHE:000002": 0.5, "SHE:300750": 0.5}, "2023-01-31": {"SHA:600519": 0.5, "SHE:300750": 0.5}}
    done = referee.work_out(holdings(codes, data), Rates(data), costs=configs(Run(codes, {})), exchange_cost=0.002, leave_small=0.1, method={"kind": "given"},
                            schedule=Schedule(), capital=1e6, base="2022-12-30", last="2023-12-29", decisions=plan)
    assert (len(done.fills), str(done.value[-1])) == (3, "423395.45")
    assert [fill["date"] for fill in done.fills if fill["side"] == "sell"] == ["2023-03-08"]


# ------------------------------------------------------------------ planted mistakes

def _patched(owner, name, change):
    """A second program with one mistake: ``change(old)`` gives the wrong method."""
    def plant(monkeypatch):
        monkeypatch.setattr(owner, name, change(getattr(owner, name)))
    return plant


def _late(old):
    return lambda days, every, places: {days[min(days.index(day) + 1, len(days) - 1)] for day in old(days, every, places)}


def _one_more(old):
    return lambda self, *rest: old(self, *rest) + (len(self.out.fills) == 4)


def _always_again(old):
    def buy(self, order, stock, day):
        old(self, order, stock, day)
        order.status = None if order.status in ("partial", "expired") and order.tries[-1]["reason"] == "cash" else order.status
    return buy


def _tax_free(old):
    def tax(self, stock, shares, day):
        old(self, stock, shares, day)
        return Decimal(0)
    return tax


def _youngest_first(old):
    def tax(self, stock, shares, day):
        self.lots[stock.symbol].reverse()
        out = old(self, stock, shares, day)
        self.lots[stock.symbol].reverse()
        return out
    return tax


def _gives_up(old):
    def sell(self, order, stock, day):
        old(self, order, stock, day)
        order.status = order.status or ("expired" if len(order.tries) >= 3 else None)
    return sell


def _no_dividends(old):
    def event(self, ticker, action, day):
        old(self, ticker, action, day)
        self.out.events[-1:] = [row for row in self.out.events[-1:] if not row["dividend"]]
        self.owed = []
    return event


def _due_at_once(old):
    def event(self, ticker, action, day):
        old(self, ticker, action, day)
        self.owed = [(day, stock, money) for _, stock, money in self.owed]
    return event


def _yesterday(old):
    return lambda self, currency, day: old(self, currency, self.days[max(self.days.index(day) - 1, 0)])


def _without_cost_of_dividends(old):
    def arrive(self, day):
        kept, self.lost_in_exchange = self.lost_in_exchange, Decimal(0)
        old(self, day)
        self.lost_in_exchange = kept
    return arrive


def _with_the_day_itself(old):
    return lambda self, day: old(self, (pd.Timestamp(day) + pd.Timedelta(days=1)).strftime("%Y-%m-%d"))


def _sales_free(old):
    return lambda self, side, *rest: old(self, side, *rest) if side == "buy" else (Decimal(0), Decimal(0))


def _fees_of_the_day_before(old):
    def bill(self, side, shares, price, day, tax=Decimal(0)):
        right = old(self, side, shares, price, day, tax)
        fees = self.fees.of(side, shares, self.raw[self.days[self.days.index(day) - 1]].close, day)
        more = sum(fees.values()) - sum(right.fees.values())
        return right._replace(fees=fees, money=right.money + (more if side == "buy" else -more))
    return bill


def _purchases_first(old):
    def open_(self, day, group):
        for order in self.waiting:
            order.side = {"buy": "sell", "sell": "buy"}[order.side]
        now = [order for order in self.waiting if self.stocks[order.ticker].place in group and day in self.stocks[order.ticker].open_days]
        for order in self.waiting:
            order.side = {"buy": "sell", "sell": "buy"}[order.side]
        for order in sorted(now, key=lambda order: order.side != "buy"):
            (self._buy if order.side == "buy" else self._sell)(order, self.stocks[order.ticker], day)
        self.waiting = [order for order in self.waiting if order.status is None]
    return open_


def _old_orders_stay(old):
    def decide(self, day, weights):
        before = [order for order in self.waiting if order.side == "sell"]
        old(self, day, weights)
        for order in before:
            order.status = None
        self.waiting = [*before, *self.waiting]
    return decide


def _to_the_nearest(old):
    return lambda self, ticker, weight, day: self.stocks[ticker].lots.buy(
        int(self.value * weight / (self.marks[ticker] * self.rate(self.stocks[ticker].currency, day)) + self.stocks[ticker].lots.step // 2 + 1))


def _at_any_price(old):
    return lambda self, side, day: False


def _bare_closes(old):
    def signal(self):
        out = []
        for day in self.sessions:
            out.append(self.raw[day].close if day in self.raw else out[-1])
        return out
    return property(signal)


def _no_rest(old):
    def wish(self, day):
        self.decided_at = min(self.decided_at, self.at - referee.REST)
        return old(self, day)
    return wish


def _all(old):
    return lambda self, day: list(self.stocks)


def _pays_everything(old):
    return lambda self, stock, wanted, price, day, purse: stock.lots.buy(wanted)


def _order_keeps_its_shares(old):
    return lambda self, stock, ratio, before, after: None


def _all_home(old):
    return lambda self, recorded: Decimal(0)


def _spends_dividends(old):
    def arrive(self, day):
        before = dict(self.out.earned)
        old(self, day)
        for ticker, money in self.out.earned.items():
            if money != before[ticker]:
                self.left[ticker] += money - before[ticker]
                self.goal[ticker] = None
    return arrive


_ONE = {"kind": "top", "count": 1, "lookback": 10, "skip_falling": False}
_CHANGED = {"2023-06-30": {"SHA:605991": 0.6, "SHA:688999": 0.3}, "2023-10-30": {"SHA:605991": 0.5, "SHA:519901": 0.4}, "2023-11-06": {"SHA:605991": 0.5, "SHA:688999": 0.3}}
#: what went wrong: (public run, the planted mistake, other settings of the wrong program, codes of which one is among the first day's problems,
#:                   what both are asked instead of the public run)
MISTAKES = {
    "one share more": ("equal_mixed", _patched(referee._Walk, "most", _one_more), {}, {"quantity"}),
    "fees from the price of the day before": ("equal_cn", _patched(referee._Share, "bill", _fees_of_the_day_before), {}, {"fees"}),
    "a purchase the cash does not pay": ("dated", _patched(referee._Walk, "most", _pays_everything), {}, {"quantity"}),
    "a skipped dividend": ("equal_mixed", _patched(referee._Walk, "_event", _no_dividends), {}, {"event_missing"}),
    "a dividend that is there before it is paid": ("equal_mixed", _patched(referee._Walk, "_event", _due_at_once), {}, {"cash"}),
    "a decision a day late": ("top_mixed", _patched(referee, "evenings", _late), {"ends": None}, {"decision_day"}),
    "a rate of another day": ("equal_mixed", _patched(referee._Walk, "rate", _yesterday), {}, {"rate"}),
    "tried again without a waiting sale": ("top_mixed", _patched(referee._ByWeights, "_buy", _always_again), {}, {"extra_fill", "wrong_reason", "status"}),
    "not tried again though a sale waits": ("dated", None, {"retry": False}, {"wrong_reason", "missed_fill"}),
    "a halted stock newly chosen": ("top_all", _patched(referee._ByWeights, "_can_be_chosen", _all), {}, {"weights"}, {"method": _ONE}),
    "a falling stock chosen": ("top_mixed", None, {"method": {"kind": "top", "count": 2, "lookback": 20, "skip_falling": False}}, {"weights"}),
    "growth over one session less": ("top_mixed", None, {"method": {"kind": "top", "count": 2, "lookback": 19, "skip_falling": True}}, {"weights"}),
    "an average of one session less": ("above_mixed", None, {"method": {"kind": "above", "days": 19}}, {"weights"}),
    "a split taken for a fall": ("top_mixed", _patched(referee._Share, "signal", _bare_closes), {}, {"weights"}),
    "purchases before sales": ("top_mixed", _patched(referee._ByWeights, "open", _purchases_first), {}, {"sequence", "missed_fill", "quantity"}),
    "the other markets after New York": ("equal_mixed", lambda patch: patch.setattr(referee, "GROUPS", referee.GROUPS[::-1]), {}, {"sequence", "quantity"}),
    "orders of an old decision go on": ("dated", _patched(referee._ByWeights, "_decide", _old_orders_stay), {}, {"extra_fill"}, {"decisions": _CHANGED}),
    "a sale that is given up": ("dated", _patched(referee._ByWeights, "_sell", _gives_up), {}, {"missed_fill"}),
    "a sale at the locked limit": ("dated", _patched(referee._Share, "shut", _at_any_price), {}, {"extra_fill"}),
    "a target that is not rounded down": ("equal_cn", _patched(referee._ByWeights, "_whole", _to_the_nearest), {}, {"target"}),
    "small changes traded": ("equal_cn", None, {"leave_small": 0.0}, {"extra_fill", "left_alone"}),
    "a waiting order that a split forgets": ("dated", _patched(referee._ByWeights, "rebase", _order_keeps_its_shares), {}, {"quantity", "wrong_reason"}),
    "a band without its days of rest": ("band_mixed", _patched(referee._ByWeights, "_wish", _no_rest), {}, {"decision_day"}),
    "another band": ("band_mixed", None, {"schedule": Schedule("day", 0.021)}, {"decision_day"}),
    "costs that know the day itself": ("equal_cn", _patched(referee._Share, "usual", _with_the_day_itself), {}, {"costs"}),
    "sales without costs": ("equal_cn", _patched(referee._Share, "costs", _sales_free), {}, {"costs"}),
    "no tax on dividends": ("dated", _patched(referee._Walk, "_tax", _tax_free), {}, {"dividend_tax"}),
    "the youngest shares sold first": ("band_mixed", _patched(referee._Walk, "_tax", _youngest_first), {}, {"dividend_tax"}),
    "nothing withheld abroad": ("top_all", _patched(referee._Share, "withheld", _all_home), {}, {"event"}),
    "no exchange cost on a dividend": ("equal_mixed", _patched(referee._Walk, "_arrive", _without_cost_of_dividends), {}, {"cash"}),
    "another exchange cost": ("top_mixed", None, {"exchange_cost": 0.001}, {"exchange"}),
    "costs times two": ("above_mixed", None, {"costs": configs(Run((), {}, cost_times=2.0))}, {"costs"}),
    "a hold line that spends its dividends": ("hold_mixed", _patched(referee._Hold, "_arrive", _spends_dividends), {}, {"extra_fill"}),
    "a hold line with other parts": ("hold_cn", None, {"parts": {ticker_of(code): 0.25 for code in RUNS["hold_cn"].codes}}, {"quantity", "extra_fill"}),
}


@pytest.mark.parametrize("what", MISTAKES)
def test_a_program_with_a_mistake_is_found_out(what, monkeypatch):
    """Its books balance, everything in its record fits together, and it is wrong."""
    name, plant, other, codes, both = (*MISTAKES[what], {})[:5]
    with monkeypatch.context() as patch:
        if plant is not None:
            plant(patch)
        made = record_of(worked(name, **{**both, **other}))
    validate_portfolio(made)
    right = {key: value for key, value in both.items() if key != "decisions"}
    found = report(name, made, **right, **({"ends": None} if "ends" in other else {}))
    assert found.problems, what
    first = {row["code"] for row in found.problems if row["date"] == found.problems[0]["date"]}
    assert codes & first and not found.ok, (what, found.problems[:4])


def _fill(at, **change):
    return lambda made: made["fills"][at].update(change)


def _drop_fill(made):
    gone = made["fills"].pop(3)
    order = next(order for order in made["orders"] if order["id"] == gone["order"])
    order["filled"] -= gone["shares"]


def _twice(made):
    made["fills"].insert(1, dict(made["fills"][0]))
    made["orders"][0]["filled"] *= 2


def _moved(made):
    one, other = list(made["earned"])[:2]
    made["earned"][one], made["earned"][other] = round(made["earned"][one] + 0.01, 2), round(made["earned"][other] - 0.01, 2)


def _without_a_day(made):
    for rows in (made["dates"], made["cash"], made["owed"], made["value"], *made["held"].values(), *made["marks"].values(), *made["rates"].values()):
        rows.pop(50)


def _add(name, at, amount):
    return lambda made: made[name].__setitem__(at, round(made[name][at] + amount, 2))


@pytest.mark.parametrize("code, change", [
    ("price", _fill(0, price=72.95)), ("fees", lambda made: made["fills"][2]["fees"].update(commission=1.0)), ("costs", _fill(1, impact_cost=0.0)),
    ("exchange", _fill(0, exchange=0.0)), ("rate", _fill(0, rate=1.0)), ("dividend_tax", _fill(2, dividend_tax=0.01)), ("missed_fill", _drop_fill),
    ("extra_fill", _twice), ("sequence", lambda made: made["fills"].insert(1, made["fills"].pop(2))), ("total", _add("value", 100, 0.01)), ("cash", _add("cash", 7, -0.01)),
    ("receivable", _add("owed", 7, 0.01)), ("earned", _moved), ("sessions", _without_a_day), ("config", lambda made: made.update(capital=999_999.0)),
    ("shares", lambda made: made["held"]["HKG:09991"].__setitem__(5, 7601)), ("mark", lambda made: made["marks"]["HKG:09991"].__setitem__(5, 1.0)),
    ("event", lambda made: made["events"][-1].update(dividend=1.0)), ("event_extra", lambda made: made["events"].append({**made["events"][0], "ex_date": "2023-07-11"})),
    ("event_missing", lambda made: made["events"].pop()), ("weights", lambda made: made["decisions"][1]["weights"].update({"SHA:519901": 0.4})),
    ("target", lambda made: made["decisions"][1]["target"].update({"SHA:519901": 1})), ("left_alone", lambda made: made["decisions"][3]["left_alone"].clear()),
    ("status", lambda made: made["orders"][0].update(status="partial")), ("wrong_reason", lambda made: made["orders"][8]["tries"][0].update(reason="cash")),
    ("order", lambda made: made["orders"][0].update(shares=7700)), ("record", lambda made: made.pop("spent"))])
def test_a_changed_record_is_found_out(code, change):
    made = record("top_mixed")
    change(made)
    found = report("top_mixed", made)
    assert code in {row["code"] for row in found.problems}, found.problems[:4]
    assert {row["code"] for row in found.problems} <= {*BOOKS, *RULES}


def test_every_code_is_one_of_the_two_kinds_and_words_are_no_wrong_money():
    assert not set(BOOKS) & set(RULES) and set(LABELS) < set(RULES)
    made = record("top_mixed")
    made["orders"][0]["status"] = "partial"
    assert [row["code"] for row in report("top_mixed", made).problems] == ["status"]


def test_the_hold_line_says_how_much_it_spent():
    made = record("hold_cn")
    made["spent"] = 0.9
    assert [(row["code"], row["expected"]) for row in report("hold_cn", made).problems] == [("spent", ANSWERS["hold_cn"]["spent"])]


# ------------------------------------------------------------------ rules that no public run needs, on bars made for them

DAYS = weekdays("2023-03-01", 12)


def small(stocks, plan, *, capital=100_000.0, retry=True, costs=None, method=None, schedule=Schedule("once"), last=DAYS[-1], leave_small=0.0):
    return referee.work_out(stocks, RATES, costs=costs or plain_costs(), exchange_cost=0.0, leave_small=leave_small, method=method or {"kind": "given"}, schedule=schedule,
                            capital=capital, base=DAYS[0], last=last, decisions=plan, retry=retry)


def test_a_tenth_of_the_volume_and_three_per_cent_in_the_queue_at_the_limit():
    """A purchase takes what it gets and lapses, a sale goes on the next day; what is left of it can still be sold."""
    rows = {day: 10.0 for day in DAYS}
    rows[DAYS[1]] = (10.0, 10.0, 10.0, 10.0, 45_678)                             # a tenth: 4,567, whole lots: 4,500
    rows[DAYS[3]] = (10.0, 10.0, 10.0, 10.0, 12_345)                             # 1,234 of 4,500: 1,200
    rows[DAYS[4]] = (9.0, 9.4, 9.0, 9.2, 20_000)                                 # opens at the lower limit and trades later: 3 % of it, 600
    one = stock("SHA:600001", rows)
    done = small([one, stock("SHA:600002", {day: 5.0 for day in DAYS})], {DAYS[0]: {"SHA:600001": 0.9}, DAYS[2]: {}})
    assert [(fill["date"], fill["side"], fill["shares"]) for fill in done.fills] == [
        (DAYS[1], "buy", 4500), (DAYS[3], "sell", 1200), (DAYS[4], "sell", 600), (DAYS[5], "sell", 2700)]
    first, second = done.orders
    assert (first.shares, first.filled, first.status, first.tries) == (9000, 4500, "partial", [{"date": DAYS[1], "reason": "volume", "left": 4500}])
    assert second.status == "filled" and [(row["date"], row["reason"], row["left"]) for row in second.tries] == [(DAYS[3], "volume", 3300), (DAYS[4], "volume", 2700)]


def test_locked_at_the_upper_limit_halted_too_dear_and_not_listed():
    locked, dear = {day: 10.0 for day in DAYS}, {day: 900.0 for day in DAYS}
    locked[DAYS[1]] = (11.0, 11.0, 11.0, 11.0, 5_000_000)
    halted = {day: 20.0 for day in DAYS if day != DAYS[1]}
    done = small([stock("SHA:600001", locked), stock("SHA:600002", dear), stock("SHA:600003", halted, sessions=DAYS), stock("SHA:600004", {day: 8.0 for day in DAYS[5:]})],
                 {DAYS[0]: {f"SHA:60000{number}": 0.25 for number in (1, 2, 3, 4)}})
    assert done.fills == [] and done.value == [Decimal(100_000)] * len(DAYS)
    assert [(order.ticker[-1], order.status, order.tries[0]["reason"], order.shares) for order in done.orders] == [
        ("1", "expired", "limit_up", 2500), ("3", "expired", "suspended", 1200), ("2", "not_sent", "lot_too_dear", 100), ("4", "not_sent", "not_listed", 0)]
    assert done.orders[2].tries[0]["lot"] == 90_000 and done.orders[2].tries[0]["share"] == 25_000


def test_the_model_with_a_fixed_slippage_has_it_in_the_price():
    rows = {day: (10.0, 10.2, 9.9, 10.1, 10_000_000) for day in DAYS}
    done = small([stock("SHA:600001", rows), stock("SHA:600002", {day: 5.0 for day in DAYS})], {DAYS[0]: {"SHA:600001": 0.5}, DAYS[3]: {}},
                 costs=plain_costs(cost_model="fixed", slippage_pct=0.0005))
    assert [(fill["side"], fill["price"], fill["spread_cost"], fill["impact_cost"]) for fill in done.fills] == [("buy", Decimal("10.01"), 0, 0), ("sell", Decimal("9.99"), 0, 0)]


def test_the_costs_of_the_table_in_the_plan():
    """Tick 0.01, a usual move of 2 %, a usual turnover of 100 million (BUILD, part B): 50.00 and 63.20 for 10,000 shares at 10.00."""
    days = weekdays("2023-01-02", 31)
    close, rows = Decimal(10), {}
    for number, day in enumerate(days):
        before, close = close, Decimal(10) if number % 2 == 0 else Decimal("10.20") if number % 4 == 1 else Decimal("9.80")
        rows[day] = (float(before), float(max(before, close)), float(min(before, close)), float(close), float(Decimal(100_000_000) / close))
    share = referee._Share(stock("SHA:600001", rows), {"cost_model": "size", "cost_times": 1.0})
    share._usual[days[-1]] = (Decimal("0.02"), Decimal(100_000_000))
    share._limits[days[-1]] = (None, False)
    costs = lambda shares, price, side="buy": share.costs(side, shares, Decimal(price), days[-1])                                  # noqa: E731
    assert costs(10_000, "10.00") == (Decimal("50.00"), Decimal("63.20")) and sum(costs(100_000, "10.00")) == Decimal("2500.00")
    share._limits[days[-1]] = (referee._Stock.limits.__globals__["DayLimits"](Decimal("11.00"), Decimal("9.00"), False, False), False)
    assert sum(costs(10_000, "10.99")) == Decimal("99.90") and sum(costs(10_000, "11.00")) == 0
    share._usual[days[-1]] = None
    assert sum(costs(10_000, "10.00")) == Decimal("150.00")
    assert share.usual(days[20])[0] > 0 and share.usual(days[5]) is None, "four days with a close before them are too few"
    assert share.usual("2023-04-14") is None, "the newest of them is too old"


def test_the_account_of_an_american_list_is_in_dollars():
    stocks = [stock(ticker, {day: price for day in DAYS}, place="US") for ticker, price in (("NASDAQ:AAAA", 10.0), ("NYSE:BBBB", 25.0))]
    done = small(stocks, None, method={"kind": "fixed"})
    assert done.home == "USD" and done.rates == {} and done.cash[-1] == 0 and done.held["NYSE:BBBB"][-1] == 2000 and sum(done.exchange.values()) == 0


def test_a_reverse_split_leaves_shares_money_for_the_rest_and_the_time_they_were_held():
    split = [{"ex_date": DAYS[4], "share_ratio": -0.9}, {"ex_date": DAYS[2], "cash": 0.1}]
    rows = {day: 10.0 if number < 4 else 100.0 for number, day in enumerate(DAYS)}
    done = small([stock("HKG:01234", rows, place="HK", actions=split), stock("HKG:01235", {day: 5.0 for day in DAYS}, place="HK")],
                 {DAYS[0]: {"HKG:01234": 0.0155}, DAYS[2]: {"HKG:01234": 0.5}})
    event = done.events[-1]
    assert event["date"] == DAYS[4] and event["shares_after"] == event["shares_before"] // 10
    assert event["fraction_cash"] == (event["shares_before"] % 10) * 10 and done.held["HKG:01234"][-1] == event["shares_after"]


# ------------------------------------------------------------------ the days of decision

def test_the_last_evening_decides_only_when_the_calendars_know_no_later_session():
    days = weekdays("2026-09-01", 22)                                            # until Wednesday, September 30
    assert days[-1] == "2026-09-30" and referee.evenings(days, "month", ["CN"]) == {days[-1]} and referee.evenings(days[:-1], "month", ["CN"]) == set()
    # The mainland is closed from October 1 to 7; the week of September 28 ends there on Wednesday, in New York on Friday.
    assert days[-1] in referee.evenings(days, "week", ["CN"]) and days[-1] not in referee.evenings(days, "week", ["CN", "US"])
    assert days[-1] in referee.evenings(days, "quarter", ["CN", "HK", "US"]) and referee.evenings(days, "once", ["CN"]) == referee.evenings(days, "day", ["CN"]) == set()
    assert referee.evenings(["2030-01-30", "2030-01-31"], "month", ["CN"]) == {"2030-01-31"}, "a year without a table has its weekdays"


def test_the_ends_of_weeks_and_quarters():
    days = weekdays("2023-12-27", 70)
    assert sorted(referee.evenings(days, "quarter", ["CN"])) == ["2023-12-29", "2024-03-29"]
    weeks = referee.evenings(days, "week", ["CN"])
    assert {"2023-12-29", "2024-01-05"} <= weeks and all(pd.Timestamp(day).weekday() == 4 for day in weeks - {days[-1]})


def test_two_answers_within_the_last_digit_are_both_right():
    """A halted stock whose closes are all the same is exactly its own average; a sum of floats may say a hair more or less."""
    flat = stock("SHA:600001", {day: 0.1 + 0.2 for day in DAYS[:4]}, sessions=DAYS)
    other = stock("SHA:600002", {day: 5.0 + number / 100 for number, day in enumerate(DAYS)})
    what = dict(costs=plain_costs(), exchange_cost=0.0, leave_small=0.0, method={"kind": "above", "days": 3}, schedule=Schedule("week"), capital=100_000.0)
    done = referee.work_out([flat, other], RATES, base=DAYS[3], last=DAYS[-1], **what)
    made = record_of(done)
    assert referee.check(made, [flat, other], RATES, **what).ok
    made["decisions"][0]["weights"]["SHA:600002"] = 0.0
    assert "weights" in {row["code"] for row in referee.check(made, [flat, other], RATES, **what).problems}
    walk = referee._ByWeights([flat, other], RATES, days=DAYS[3:], decisions=None, ends=None, retry=True, **what)
    walk.at, walk.value, walk.marks = 0, Decimal(1), {"SHA:600001": Decimal(1), "SHA:600002": Decimal(1)}
    walk._compare_weights(DAYS[3], walk._above(DAYS[3]), {"SHA:600001": 0.5, "SHA:600002": 0.5})
    assert walk.either == {"SHA:600001"} and walk.other_weights == []
    walk._compare_weights(DAYS[3], walk._above(DAYS[3]), {"SHA:600001": 0.4, "SHA:600002": 0.5})
    assert [row[1] for row in walk.other_weights] == ["SHA:600001"], "but only with the part of a chosen stock"


# ------------------------------------------------------------------ independent, and fast

def test_it_shares_no_code_with_the_account():
    allowed = {"backtesting.analyzer.referee", "backtesting.analyzer.referee_rules", "backtesting.contracts", "backtesting.portfolio.contracts"}
    tree = ast.parse((PORTFOLIO / "referee.py").read_text("utf8"))
    names = {node.module for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)} | {
        alias.name for node in ast.walk(tree) if isinstance(node, ast.Import) for alias in node.names}
    assert {name for name in names if name.startswith("backtesting")} <= allowed
    assert {name.split(".")[0] for name in names} <= {"__future__", "json", "bisect", "collections", "dataclasses", "datetime", "decimal", "functools", "pathlib", "typing",
                                                      "backtesting"}


def fifty(count=50, years=6):
    dice, days, stocks = np.random.default_rng(5), pd.bdate_range("2018-01-01", periods=242 * years), []
    for number in range(count):
        close = np.round(20 * np.exp(np.cumsum(dice.normal(0.0002, 0.02, len(days)))), 2)
        start = np.round(np.concatenate([[20.0], close[:-1]]) * (1 + dice.normal(0, 0.004, len(days))), 2)
        frame = pd.DataFrame({"open": start, "high": np.maximum(start, close), "low": np.minimum(start, close), "close": close,
                              "volume": dice.integers(3, 9, len(days)) * 1_000_000.0}, index=days)
        ticker = f"SHA:{600000 + number}"
        stocks.append(Holding(ticker, ticker, "CNY", "CN", MarketData.build(ticker, frame, facts=InstrumentFacts(limit_class="none"))))
    return stocks, days.strftime("%Y-%m-%d").tolist()


def test_fifty_stocks_over_six_years_take_a_few_seconds():
    stocks, days = fifty()
    what = dict(costs=configs(Run((), {})), exchange_cost=0.002, leave_small=0.1, method={"kind": "fixed"}, schedule=Schedule("month"), capital=10_000_000.0)
    made = record_of(referee.work_out(stocks, RATES, base=days[0], last=days[-1], **what))
    began = time.process_time()
    found = referee.check(made, stocks, RATES, **what)
    spent = time.process_time() - began
    assert found.ok and found.fills > 1000
    assert spent < 6, "3 seconds on a quiet machine"


def test_the_public_set_is_what_it_was_made_from():
    assert PUBLIC["stocks"].keys() == set(CODES) and (START, END) == ("2023-06-30", "2024-06-27")
