"""What a run with several stocks is compared with (portfolio/compare.py, luck.py, index_line.py): lines worked out by hand, the settled table, the sentences."""
import copy
from decimal import Decimal
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from backtesting.analyzer import measures, robust
from backtesting.broker.cash_rates import cash_rate
from backtesting.contracts import InstrumentFacts
from backtesting.data.symbols import resolve
from backtesting.index_line import INDEX_NAMES, IndexLine, IndexReader
from backtesting.portfolio import compare, luck, referee
from backtesting.portfolio.contracts import Schedule
from core.texts import english
from tests.backtesting.portfolio.cases import PUBLIC, RATES, RUNS, by_ticker, holdings, record, ticker_of
from tests.backtesting.portfolio.own import plain_costs, record_of, stock, weekdays
from tests.backtesting.portfolio.test_referee import GOLDEN, golden, needs_reference
from tests.backtesting.shapes import differences, example

FREE = lambda day: 0.0                                                                                              # noqa: E731
MIXED, EVEN = holdings(RUNS["top_mixed"].codes), by_ticker(RUNS["equal_mixed"].method["weights"])


def compared(name="top_mixed", **more):
    return compare.compare(record(name), record("hold_mixed"), MIXED, parts=EVEN, rate=lambda day: cash_rate("CNY", day), **{"chooses": True, **more})


# ------------------------------------------------------------------ by hand

DAYS = weekdays("2023-03-01", 4)


def by_hand():
    """Two mainland stocks and an American one that lists on the second day; every price is a round one."""
    free = InstrumentFacts(limit_class="none")
    stocks = [stock("SHA:600001", dict(zip(DAYS, (10.0, 11.0, 11.0, 12.1))), facts=free), stock("SHA:600002", dict(zip(DAYS, (20.0, 20.0, 18.0, 18.0))), facts=free),
              stock("NASDAQ:ZZZZ", dict(zip(DAYS[1:], (50.0, 50.0, 60.0))), place="US")]
    rates = SimpleNamespace(on=lambda currency, day: Decimal(dict(zip(DAYS, ("7", "7", "7.7", "7.7")))[day]))
    return stocks, rates


def test_the_lines_by_hand():
    stocks, rates = by_hand()
    parts = {"SHA:600001": 0.5, "SHA:600002": 0.25, "NASDAQ:ZZZZ": 0.15}
    what = dict(costs=plain_costs(), exchange_cost=0.0, capital=100_000.0, base=DAYS[0], last=DAYS[-1])
    done = referee.work_out(stocks, rates, leave_small=0.0, method={"kind": "given"}, schedule=Schedule("once"), decisions={DAYS[0]: {"SHA:600001": 0.5}}, **what)
    found = compare.compare(record_of(done), record_of(referee.work_out_hold(stocks, rates, parts=parts, **what)), stocks, parts=parts, rate=FREE)
    # 50,000 in the first (+10 %, 0, +10 %), 25,000 in the second (0, -10 %, 0), 15,000 in the third from its first close on, in yuan (+10 %, +20 %); 10,000 stay cash.
    assert found.series["stock"] == pytest.approx([100_000, 105_000, 104_000, 112_800], abs=0.01)
    # The list put back every evening: 2/3 and 1/3 on the first day (the third had no price the evening before), then 5/9, 5/18, 1/6.
    basket = [2 / 3 * 0.1, 5 / 9 * 0 - 5 / 18 * 0.1 + 1 / 6 * 0.1, 5 / 9 * 0.1 + 1 / 6 * 0.2]
    assert compare._basket(compare.home_closes(record_of(done), stocks), np.array([0.5, 0.25, 0.15])) == pytest.approx(basket)
    # 5,000 shares bought at the open of the second day, at 11.00: 55,000 of 100,000.
    share = np.mean(found.series["position"][1:])
    assert found.core["strategy"]["exposure"] == pytest.approx(share, abs=1e-6)
    assert found.series["same_exposure"] == pytest.approx(100_000 * np.cumprod([1, *(1 + share * np.array(basket))]), abs=1)
    equity = np.array(found.series["equity"])
    assert found.active == pytest.approx(equity[1:] / equity[:-1] - 1 - share * np.array(basket), abs=1e-6)
    assert found.traded == 1 and found.lucky is None and found.series["index"] is None and found.core["index"] is None
    assert found.series["drawdown"][0] == 0 and [row["trades"] for row in found.yearly] == [len(done.fills)]


def test_a_dividend_and_a_split_are_no_fall_in_the_lines():
    events = [{"ex_date": DAYS[2], "share_ratio": 1.0}, {"ex_date": DAYS[1], "cash": 1.0}]
    stocks = [stock("SHA:600001", dict(zip(DAYS, (10.0, 9.0, 4.5, 4.5))), actions=events), stock("SHA:600002", dict.fromkeys(DAYS, 5.0))]
    done = referee.work_out(stocks, RATES, costs=plain_costs(), exchange_cost=0.0, leave_small=0.0, method={"kind": "fixed"}, schedule=Schedule("once"),
                            capital=100_000.0, base=DAYS[0], last=DAYS[-1])
    assert compare.home_closes(record_of(done), stocks)[0] == pytest.approx([10.0] * 4)


def test_who_never_bought_has_no_line_of_the_same_exposure_and_no_ratio():
    stocks, rates = by_hand()
    what = dict(costs=plain_costs(), exchange_cost=0.0, capital=100_000.0, base=DAYS[0], last=DAYS[-1])
    done = referee.work_out(stocks, rates, leave_small=0.0, method={"kind": "given"}, schedule=Schedule("once"), decisions={DAYS[0]: {}}, **what)
    parts = dict.fromkeys(done.held, 1 / 3)
    found = compare.compare(record_of(done), record_of(referee.work_out_hold(stocks, rates, parts=parts, **what)), stocks, parts=parts, rate=lambda day: 0.02, chooses=True)
    assert found.core["same_exposure"] is None and found.active is None and found.drawdowns == [] and found.lucky is None
    assert found.core["strategy"]["total_return"] is None and found.core["strategy"]["missing"]["total_return"] == "这段时间一次都没有买入。"


# ------------------------------------------------------------------ the page

def test_the_parts_of_the_page_have_the_shape_of_its_example():
    found, page = compared(), example("GET /portfolios/runs/{id}")["result"]
    for name in ("core", "series", "yearly", "drawdowns"):
        got = getattr(found, name)
        if name == "core":
            got = {**got, "index": got["stock"]}
        assert differences({**page["series"], "index": None} if name == "series" else page[name], got) == [], name
    assert len({len(rows) for key, rows in found.series.items() if key != "capital" and rows is not None}) == 1
    assert {found.series[name][0] for name in ("equity", "hold", "stock", "same_exposure")} == {1_000_000}


def test_the_costs_of_the_account_add_up_from_stock_to_total():
    made, found = record("top_all"), compared("top_all")
    paid = compare.costs_of(made, MIXED)
    row = found.core["strategy"]
    assert sum(sum(parts.values()) for parts in paid.values()) == Decimal(str(row["costs"]))
    assert row["slippage"] == float(sum(parts["spread"] + parts["impact"] for parts in paid.values())) and sum(parts["slippage"] for parts in paid.values()) == 0
    assert sum(parts["exchange"] for parts in paid.values()) == Decimal("6921.01")
    assert paid[ticker_of("ZZZA")]["dividend_tax"] > 0, "what was withheld abroad is a tax on dividends"
    assert row["dividends"] > 0 and set(row["missing"]) == {"closed_trades", "win_rate", "win_low", "win_high"}
    # A price with slippage in it (the model ``fixed``): what it is worse than the open.
    fill = made["fills"][0]
    fill.update(price=round(fill["price"] + 0.05, 2), spread_cost=0.0, impact_cost=0.0)
    assert compare.costs_of(made, MIXED)[fill["ticker"]]["slippage"] == round(Decimal(str(fill["shares"])) * Decimal("0.05") * Decimal(str(fill["rate"])), 2)


def test_the_hold_line_that_could_not_buy_is_not_used():
    held = record("hold_mixed")
    assert compare.hold_state(held, EVEN) == {"usable": True, "note": None}
    held["spent"] = 0.384
    state = compare.hold_state(held, EVEN)
    assert not state["usable"] and state["note"] == "按整手买，剩下的零钱不够再买一手，20 个交易日后只有 38% 的钱买成了股票，所以不和它比，改和这些股票本身比。"
    first = held["orders"][0]
    held["fills"] = [fill for fill in held["fills"] if fill["ticker"] != first["ticker"]]
    for reason, said in (("lot_too_dear", "一手比分到的钱贵，"), ("suspended", "开头那些天停牌或者涨停，没有买到，"), ("volume", "每天最多买当天成交量的 10%，")):
        first["tries"] = [{"date": held["dates"][1], "reason": reason, "left": 100}]
        assert compare.hold_state(held, EVEN)["note"].startswith(said), "what most of the money that is left was left for"
    found = compare.compare(record("top_mixed"), held, MIXED, parts=EVEN, rate=FREE)
    assert measures.compared(found.core) is found.core["stock"] and "这些股票本身亏 2.0%" in found.honest[0]
    stock_line = found.series["stock"]
    last_year = [at for at, day in enumerate(found.series["dates"]) if day < "2024"][-1]
    assert found.yearly[-1]["hold"] == pytest.approx(stock_line[-1] / stock_line[last_year] - 1, abs=1e-4), "the years stand beside what the verdict goes by"
    with pytest.raises(ValueError):
        compare.compare(record("equal_cn"), held, MIXED, parts=EVEN, rate=FREE)


# ------------------------------------------------------------------ the honest sentences

def core_with(hold=0.1, index=None, label="沪深300（含分红）"):
    return {"hold": {"total_return": hold, "usable": True}, "stock": {"total_return": 0.3}, "index": index if index is None else {"total_return": index, "label": label}}


def test_the_honest_sentences():
    made, names = record("top_mixed"), {holding.ticker: holding.name for holding in MIXED}
    first = "这些股票是今天挑的，里面已经有涨起来的，没有当年退市和跌没的。"
    say = lambda **core: compare.honest_sentences(core_with(**core), made, names)                               # noqa: E731
    assert say(index=0.05) == [first + "同样的股票买入后不动赚 10.0%，沪深300（含分红）赚 5.0%。这个差距不能算方法的功劳。"]
    assert say() == [first + "同样的股票买入后不动赚 10.0%。"], "no index: no difference to speak of"
    # Only what is true of these stocks: no lead over the index, a loss, a stock that has gone, a list of which nothing rose.
    assert say(index=0.25) == [first + "同样的股票买入后不动赚 10.0%，沪深300（含分红）赚 25.0%。"]
    assert say(hold=-0.1, index=-0.3) == [first + "同样的股票买入后不动亏 10.0%，沪深300（含分红）亏 30.0%。这个差距不能算方法的功劳。"]
    picked = lambda **more: compare.honest_sentences(core_with(), made, names, **more)[0].split("同样")[0]       # noqa: E731
    assert picked(gone=True) == "这些股票是今天挑的，里面已经有涨起来的。" and picked(rose=False) == "这些股票是今天挑的，里面没有当年退市和跌没的。"
    assert picked(rose=False, gone=True) == "这些股票是今天挑的，不是当年挑的。"
    assert compare.honest_sentences(core_with(), {**made, "fills": []}, names) == [], "nothing was bought"
    made["earned"], made["value"][-1] = dict(zip(made["earned"], (0.0, 830.0, 100.0, 70.0, 0.0, 0.0))), made["capital"] + 1000
    assert say()[1:] == ["invented 605991 一只就赚了全部利润的 83%。"]
    made["earned"] = dict(zip(made["earned"], (-200.0, 1200.0, 0.0, 0.0, 0.0, 0.0)))
    assert say()[1:] == ["全部利润都来自 invented 605991，其余的加起来没有赚钱。"]
    made["earned"] = dict(zip(made["earned"], (400.0, 499.0, 101.0, 0.0, 0.0, 0.0)))
    assert say()[1:] == [] and compare.honest_sentences(core_with(), made, names, 0.434)[1:] == ["同样的日子随便挑，1,000 次里有 43% 不如它。"]
    assert english(say(index=0.05)[0]).startswith("These stocks were picked today") and "CSI 300" not in english(say()[0])


def test_a_random_choice_beside_the_method():
    """Three stocks, one goes up, one down, one lists later: who always holds the first is better than two thirds of the draws and equal to the rest."""
    dates, closes = weekdays("2023-01-02", 41), np.vstack([1.01 ** np.arange(41), 0.99 ** np.arange(41), np.full(41, np.nan)])
    closes[2, 20:] = 5.0
    say = lambda decisions, **more: luck.better_than(decisions, ["A", "B", "C"], closes, dates, **more)          # noqa: E731
    always = [{"date": dates[0], "weights": {"A": 1.0, "B": 0.0}}]
    assert say(always) == pytest.approx(0.75, abs=0.03), "half of the draws are the same stock, and count half"
    assert say([{"date": dates[0], "weights": {"B": 1.0}}]) == pytest.approx(0.25, abs=0.03)
    assert say([{"date": dates[0], "weights": {"A": 0.5, "B": 0.5}}]) == 0.5, "nothing else could have been chosen"
    assert say([{"date": dates[25], "weights": {"A": 1.0}}]) == pytest.approx(5 / 6, abs=0.03) and say(always) == say(always)
    assert say([{"date": dates[0], "weights": {}}]) is None and say([]) is None


# ------------------------------------------------------------------ the index

def test_the_index_is_the_one_of_the_market_with_most_stocks():
    assert compare.usual_index(MIXED) == "IDX:000300" == compare.usual_index(MIXED[:1] + MIXED[4:5])
    assert compare.usual_index(MIXED[4:5] + MIXED[:1]) == "IDX:HSI" and compare.usual_index(MIXED[5:]) == "IDX:SPX"


def test_an_index_in_another_currency_is_turned_into_home_money():
    dates = list(PUBLIC["fx"]["USD"])[:3]
    curve = measures.Curve(dates, np.array([100.0, 110.0, 121.0]), np.zeros(2))
    line = IndexLine(ticker="IDX:SPX", name=INDEX_NAMES["IDX:SPX"], label="标普500（不含分红）", series="IDX:SPX", curve=curve)
    turned = compare.index_at_home(line, "CNY", RATES)
    rate = [PUBLIC["fx"]["USD"][day] for day in dates]
    assert turned.curve.values == pytest.approx([100.0, 110.0 * rate[1] / rate[0], 121.0 * rate[2] / rate[0]]) and turned.label == "标普500（不含分红，按人民币算）"
    assert compare.index_at_home(line, "USD", RATES) is line and english(turned.label) == "S&P 500 (without dividends, in yuan)"
    home = IndexLine(ticker="IDX:000300", name="沪深300", label="沪深300（含分红）", series="IDX:H00300", curve=curve, dividends=True)
    assert compare.index_at_home(home, "CNY", RATES) is home
    assert compare.index_at_home(home, "USD", RATES).label == "沪深300（含分红，按美元算）"
    without = IndexLine(ticker="IDX:HSI", reason="没有")
    assert compare.index_at_home(without, "CNY", RATES) is without


class Bars:
    """A repository with one index and nothing else."""

    def __init__(self, days):
        self.frame = pd.DataFrame({"close": np.arange(1.0, len(days) + 1)}, index=pd.DatetimeIndex(days))

    def load(self, series, since, until, adjust):
        days = self.frame.index.strftime("%Y-%m-%d").tolist()
        return self.frame, SimpleNamespace(unverified=[], splice_seams=[], dropped_provisional=[], first=days[0], last=days[-1], source="t", offline=True, to_dict=dict)


def test_a_mixed_list_has_days_on_which_the_index_was_closed():
    """2023-10-02 is a holiday on the mainland and a session in New York. For a mainland stock such a day would be a hole in the index."""
    days = ["2023-09-27", "2023-09-28", "2023-10-02", "2023-10-09"]
    read = lambda run, known, **more: IndexReader().line(Bars(known), "IDX:000300", resolve("SHA:600519"), run, 100.0, FREE, "IDX:000300", **more)     # noqa: E731
    mainland = [day for day in days if day != "2023-10-02"]
    assert read(mainland, mainland).curve is not None and read(days, mainland).curve is None
    line = read(days, mainland, foreign=True)
    assert line.closed == ["2023-10-02"] and line.curve.values.tolist() == [100.0, 200.0, 200.0, 300.0]
    # A day that is no holiday is a hole for them too, and before the table of holidays begins nothing explains one.
    assert "2023-09-28" in read(days, ["2023-09-27", "2023-10-09"], foreign=True).reason
    old = read(["2019-09-27", "2019-10-02", "2019-10-08"], ["2019-09-27", "2019-10-08"], foreign=True)
    assert old.curve is None and "2019 年没有沪深300所在市场的休市表" in old.reason


# ------------------------------------------------------------------ the settled table

#: Row: method, hold, stock, e, same exposure, decisions that traded, chance after 1 and 12 tries, luck, title.
TABLE = {
    "b": (-0.109369, 0.179249, 0.194883, 0.949286, -0.003694, 29, 0.4605, 0.0388, 0.43, "没有跑赢买入后不动"),
    "top_page": (-0.274868, 0.179249, 0.194883, 0.762367, 0.012360, 35, 0.2423, 0.0090, 0.30, "没有跑赢买入后不动"),
    "above": (-0.022301, 0.073613, 0.066624, 0.437210, 0.005622, 35, 0.4873, 0.0449, 0.41, "没有跑赢买入后不动"),
    "top_mixed": (1.783656, 1.822464, 1.861876, 0.742088, 0.841617, 37, 0.9048, 0.3602, 0.99, "没有跑赢买入后不动，但比同样仓位好"),
    "f": (1.059668, 2.173459, 2.033287, 0.968041, 1.069990, 36, 0.4526, 0.0368, None, "调仓没有多赚"),
    "a": (-0.048826, 0.124033, 0.110139, 0.897696, -0.055817, 42, 0.6184, 0.0856, None, "调仓没有多赚")}


@needs_reference
@pytest.mark.parametrize("name", TABLE)
def test_the_table_of_the_golden_rows(name):
    from backtesting.history.attempts import Tried
    from backtesting.portfolio import trust
    codes, method, other, *_ = GOLDEN[name]
    what, done = golden(codes, method, **other)
    parts, start = {ticker: 1 / len(codes) for ticker in done.held}, {key: value for key, value in other.items() if key == "start"}
    asked, held = golden(codes, "hold", **start)
    mine, hold = record_of(done), record_of(held)
    found = compare.compare(mine, hold, what["stocks"], parts=parts, rate=lambda day: cash_rate("CNY", day), chooses=method["kind"] != "fixed")
    total, held_, itself, share, same, traded, once, twelve, lucky, title = TABLE[name]
    core = found.core
    assert [core[row]["total_return"] for row in ("strategy", "hold", "stock", "same_exposure")] == [total, held_, itself, same]
    assert (core["strategy"]["exposure"], found.traded) == (share, traded)
    assert [round(robust.chance_of(found.active, tries), 4) for tries in (1, 12)] == [once, twelve]
    assert found.lucky is lucky if lucky is None else found.lucky == pytest.approx(lucky, abs=0.04)
    reports = [referee.check(mine, **what), referee.check_hold(hold, **asked)]
    panel = trust.build(core=core, reports=reports, record=mine, stocks=what["stocks"], method=method, schedule=Schedule("month"), active=found.active, tried=Tried(settings=12))
    assert panel["title"] == title and {check["id"]: check["status"] for check in panel["checks"]}["rules"] == "ok"
    if name == "f":
        assert found.honest[1] == "Nvidia 一只就赚了全部利润的 83%。"


def test_the_records_are_left_as_they_were():
    mine, held = record("top_mixed"), record("hold_mixed")
    kept = copy.deepcopy((mine, held))
    compare.compare(mine, held, MIXED, parts=EVEN, rate=FREE, chooses=True)
    assert (mine, held) == kept
