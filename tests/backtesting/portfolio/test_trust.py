"""The verdict on a run with several stocks and what stands behind it (portfolio/trust.py), and how tries on lists are counted (history/attempts.py)."""
import json
import sys

import pytest

from backtesting.analyzer import ahead
from backtesting.contracts import DataCheck
from backtesting.history.attempts import Tried, list_attempt, note_attempts, tried, tried_lists
from backtesting.portfolio import compare, referee, trust
from backtesting.portfolio.contracts import Schedule
from core.texts import english
from tests.backtesting.portfolio.cases import RATES, RUNS, by_ticker, holdings, record
from tests.backtesting.portfolio.own import asked, plain_costs, record_of, stock, weekdays
from tests.backtesting.portfolio.useless import SETTINGS, leading
from tests.backtesting.shapes import differences, example

MONTH = Schedule("month")
GOOD = [{"id": "data", "status": "ok", "text": ""}]


@pytest.fixture(autouse=True)
def own_history(tmp_path, monkeypatch):
    monkeypatch.setenv("TRACKER_BACKTEST_DIR", str(tmp_path / "bt"))


# ------------------------------------------------------------------ every row of the verdict

def rows(total, hold, same, *, usable=True, itself=None, fall=-0.30, fall_of_hold=-0.20, low=0.4):
    line = lambda value, deepest: {"total_return": value, "max_drawdown": deepest, "sharpe_low": low, "sharpe_high": low + 1.8}                          # noqa: E731
    return {"strategy": line(total, fall), "hold": {**line(hold, fall_of_hold), "usable": usable}, "stock": line(hold if itself is None else itself, -0.25),
            "same_exposure": {"total_return": same}, "index": None}


def say(core, kind="top", *, schedule=MONTH, decisions=40, traded=30, bought=True, chance=0.99, tried=Tried(3), checks=GOOD, missed=((), ())):
    title, text = trust._sentence(checks, core, kind, schedule, decisions, traded, bought, chance, tried, missed)
    assert english(title) != title and english(text) != text and "{" not in title + text
    return str(title), str(text)


def test_first_what_makes_any_figure_worthless():
    bad = [*GOOD, {"id": "books", "status": "bad", "text": "两套程序对不上。"}]
    assert trust._sentence(bad, rows(0.5, 0.1, 0.1), "top", MONTH, 40, 30, True, 0.99, Tried()) == ("不能用", "两套程序对不上。")
    assert say(rows(None, 0.1, None), bought=False) == ("没有交易", "这段时间一次都没有买入。")


def test_who_bought_once_did_what_the_hold_line_does():
    same = rows(0.10, 0.10, 0.10)
    assert say(same, "fixed", schedule=Schedule("once"), decisions=1, traded=1) == ("就是买入后不动", "只在开始时买了一次，和对照的“买入后不动”是同一回事。")
    assert say(same, "fixed", schedule=Schedule("day", 0.05), decisions=1, traded=1) == ("就是买入后不动", "一直没有偏离超过 5 个百分点，只在开始时买了一次。")
    # The same thing only when the lines end at the same place.
    once, band = dict(kind="fixed", schedule=Schedule("once"), decisions=1, traded=1), dict(kind="fixed", schedule=Schedule("day", 0.05), decisions=1, traded=1)
    assert say(rows(0.1049, 0.10, 0.1), **once)[0] == "就是买入后不动" != say(rows(0.1051, 0.10, 0.1), **once)[0]
    assert say(rows(-0.026, 0.10, 0.1), **once, missed=(["甲"], ["乙"])) == (
        "只在开始时买了一次", "比买入后不动少 12.6 个百分点；甲那天没有买到，后来没有再买，对照的“买入后不动”后来买了。")
    assert say(rows(0.05, 0.10, 0.1), **once, missed=([], ["甲", "乙", "丙", "丁"])) == (
        "只在开始时买了一次", "比买入后不动少 5.0 个百分点；甲、乙、丙 等 4 只那天没有买够，后来没有再买，对照的“买入后不动”买得更多。")
    assert say(rows(0.15, 0.10, 0.1), **band) == ("只在开始时买了一次", "一直没有偏离超过 5 个百分点，只在开始时买了一次。比买入后不动多 5.0 个百分点；买的股数和日子不完全一样。")
    assert say(rows(0.15, 0.10, 0.1, usable=False), **once) == ("只在开始时买了一次", "比这些股票本身多 5.0 个百分点。")
    # Who chose once bought other stocks than all of the list: the sentence would be wrong.
    assert say(rows(0.30, 0.10, 0.10), "top", schedule=Schedule("once"), decisions=1, traded=1) == (
        "看不出好坏", "只调过 1 次仓：比买入后不动多 20.0 个百分点，比同样仓位多 20.0 个百分点。")


def test_fewer_than_six_decisions_that_traded_say_nothing_but_with_a_band():
    assert say(rows(0.30, 0.10, 0.10), "above", traded=5) == ("看不出好坏", "只调过 5 次仓：比买入后不动多 20.0 个百分点，比同样仓位多 20.0 个百分点。")
    assert say(rows(0.30, 0.10, 0.10), "above", traded=6)[0] == "这段历史里领先"
    assert say(rows(0.30, 0.10, 0.10), "fixed", schedule=Schedule("day", 0.05), decisions=3, traded=3)[0] == "调仓多赚了"


def test_who_only_puts_the_parts_back():
    assert say(rows(0.05, 0.10, 0.02), "fixed") == ("调仓没有多赚", "比买入后不动少 5.0 个百分点；最深跌得多 10.0 个百分点。")
    assert say(rows(0.10, 0.10, 0.02, fall=-0.2), "fixed") == ("调仓没有多赚", "和买入后不动一样；最深跌得一样多。")
    assert say(rows(-0.05, -0.10, 0.02), "fixed") == ("亏得比买入后不动少", "比买入后不动多 5.0 个百分点；还是亏了 5.0%，不能算好。")
    assert say(rows(0.15, 0.10, 0.20), "fixed") == ("调仓多赚了", "比买入后不动多 5.0 个百分点；只说明过去，不代表以后。")


@pytest.mark.parametrize("kind", trust.CHOOSING)
def test_who_chooses(kind):
    halves = "比买入后不动{} 个百分点，比同样仓位{} 个百分点；".format
    assert say(rows(0.05, 0.10, 0.08, fall=-0.15), kind) == ("没有跑赢买入后不动", halves("少 5.0", "少 3.0") + "最深跌得少 5.0 个百分点。")
    assert say(rows(-0.05, -0.10, -0.01), kind) == ("亏得比买入后不动少", halves("多 5.0", "少 4.0") + "还是亏了 5.0%，不能算好。")
    assert say(rows(-0.05, 0.10, -0.20), kind) == ("没有跑赢买入后不动，但比同样仓位好", halves("少 15.0", "多 15.0") + "还是亏了 5.0%，不能算好。")
    lucky = "试过 3 次，扣除碰巧的成分后，比同样仓位好的把握是 60%，要到 95% 才算数。"
    assert say(rows(0.05, 0.10, 0.02), kind, chance=0.6) == ("没有跑赢买入后不动，但比同样仓位好", halves("少 5.0", "多 3.0") + lucky)
    assert say(rows(0.15, 0.10, 0.20), kind) == ("多赚的不是靠挑股票", halves("多 5.0", "少 5.0") + "只说明过去，不代表以后。")
    assert say(rows(0.30, 0.10, 0.20), kind) == ("这段历史里领先", halves("多 20.0", "多 10.0") + "只说明过去，不代表以后。")
    assert say(rows(0.30, 0.10, 0.20), kind, chance=0.6) == ("分不清是不是运气", halves("多 20.0", "多 10.0") + lucky)
    assert say(rows(0.30, 0.10, 0.20, low=-0.2), kind) == ("分不清是不是运气", halves("多 20.0", "多 10.0") + "夏普大约在 -0.2 到 1.6 之间，分不清是不是运气。")


def test_without_a_hold_line_everything_is_said_of_the_stocks_themselves():
    core = lambda total, same: rows(total, 0.02, same, usable=False, itself=0.10)                                 # noqa: E731
    assert say(core(0.05, 0.08)) == ("没有跑赢这些股票本身", "比这些股票本身少 5.0 个百分点，比同样仓位少 3.0 个百分点；最深跌得多 5.0 个百分点。")
    assert say(core(0.05, 0.02))[0] == "没有跑赢这些股票本身，但比同样仓位好" and say(core(0.30, 0.20))[0] == "这段历史里领先"
    assert say(core(0.05, 0.08), "fixed") == ("调仓没有多赚", "比这些股票本身少 5.0 个百分点；最深跌得多 5.0 个百分点。")
    assert say(rows(-0.05, 0.02, -0.01, usable=False, itself=-0.10))[0] == "亏得比这些股票本身少"


def test_the_number_of_trades_that_is_enough_is_an_argument():
    figures = dict(total=0.3, hold=0.1, same=0.1, around=(0.5, 1.5), chance=0.99)
    assert [ahead.speaks_against(trades=trades, **figures) for trades in (9, 10)] == ["trades", None]
    assert [ahead.speaks_against(trades=trades, few=6, **figures) for trades in (5, 6)] == ["trades", None]


def test_a_halt_on_the_first_morning_is_named():
    """What was not to be had that day is never bought by who buys once; the hold line buys it on the next."""
    days = weekdays("2023-01-02", 40)
    late = stock("SHA:600001", {day: round(10 * 1.03 ** at, 2) for at, day in enumerate(days) if at != 1}, sessions=days, name="停牌股")
    stocks, parts = [late, stock("SHA:600002", dict.fromkeys(days, 10.0), name="另一只")], {"SHA:600001": 0.5, "SHA:600002": 0.5}
    there = dict(costs=plain_costs(), exchange_cost=0.0, capital=100_000.0, base=days[0], last=days[-1])
    method, once = {"kind": "fixed", "weights": parts}, Schedule("once")
    made = record_of(referee.work_out(stocks, RATES, leave_small=0.0, method=method, schedule=once, **there))
    held = record_of(referee.work_out_hold(stocks, RATES, parts=parts, **there))
    found = compare.compare(made, held, stocks, parts=parts, rate=lambda day: 0.0)
    said = lambda **more: trust.build(core=found.core, reports=[None, None], record=made, stocks=stocks, method=method, schedule=once, active=found.active, **more)     # noqa: E731
    assert found.core["hold"]["total_return"] > 0.9 and abs(found.core["strategy"]["total_return"]) < 0.001
    panel = said(held=held)
    assert panel["title"] == "只在开始时买了一次" and panel["reason"].startswith("比买入后不动少 ")
    assert panel["reason"].endswith("个百分点；停牌股那天没有买到，后来没有再买，对照的“买入后不动”后来买了。")


# ------------------------------------------------------------------ the checks

def built(name="top_mixed", change=None, change_hold=None, tried=Tried(), stocks=None):
    made, held, what, line = record(name), record("hold_mixed"), asked(name)[0], asked("hold_mixed")[0]
    for one, edit in ((made, change), (held, change_hold)):
        if edit:
            edit(one)
    stocks = stocks or what["stocks"]
    found = compare.compare(made, held, stocks, parts=by_ticker(RUNS["hold_mixed"].method["weights"]), rate=lambda day: 0.015, chooses=True)
    return trust.build(core=found.core, reports=[referee.check(made, **what), referee.check_hold(held, **line)], record=made, stocks=stocks, method=what["method"],
                       schedule=MONTH, active=found.active, tried=tried, sign="¥")


def test_the_panel_of_a_right_run():
    panel = built()
    assert differences(example("GET /portfolios/runs/{id}")["result"]["trust"], panel) == [] and json.dumps(panel)
    checks = {check["id"]: check for check in panel["checks"]}
    assert tuple(checks) == trust.IDS and [checks[name]["status"] for name in trust.IDS] == ["unknown", "ok", "ok", "skipped", "skipped", "ok"]
    assert checks["books"]["text"] == "用另一套程序重算了 258 天的现金、持股和净值，最大相差 ¥0.00。"
    assert checks["rules"]["text"] == "另一个程序从比例重新算了一遍，29 笔成交和每天的净值一分不差。"
    assert checks["tries"]["text"] == "这些股票的这段时间，第 1 次试。"
    assert panel["title"] == "没有跑赢买入后不动" and panel["reason"].startswith("比买入后不动少 6.6 个百分点，比同样仓位少 11.0 个百分点；最深跌得多 9.8 个百分点。")
    assert panel["verdict"] == "warn", "nobody checked these prices"
    assert all(english(check["text"]) != check["text"] for check in panel["checks"])


def test_two_programs_that_disagree_make_it_worthless():
    panel = built(change=lambda made: made["value"].__setitem__(100, made["value"][100] + 0.01))
    books = next(check for check in panel["checks"] if check["id"] == "books")
    assert (panel["verdict"], panel["title"]) == ("bad", "不能用") and books["text"].startswith("两套程序对不上：") and "的净值，一个是 ¥" in books["text"]
    rules = next(check for check in panel["checks"] if check["id"] == "rules")
    assert rules["status"] == "ok" and "一分不差" not in rules["text"]
    panel = built(change=lambda made: made["decisions"][1]["weights"].update({"SHA:519901": 0.4}))
    rules = next(check for check in panel["checks"] if check["id"] == "rules")
    assert rules["status"] == "bad" and "2023-07-31 的invented 519901的比例，一个是 40%，一个是 50%" in rules["text"] and english(rules["evidence"][0]["text"])
    # The line it is compared with counts too: a wrong one makes every sentence about it wrong.
    assert built(change_hold=lambda held: held["cash"].__setitem__(9, 1.0))["title"] == "不能用"
    assert "capital" in next(check["text"] for check in built(change=lambda made: made.update(capital=999_999.0))["checks"] if check["id"] == "books")


def test_words_about_an_order_are_only_a_doubt():
    panel = built(change=lambda made: made["orders"][0].update(status="partial"))
    rules = next(check for check in panel["checks"] if check["id"] == "rules")
    assert (rules["status"], rules["text"]) == ("warn", "1 个委托写明的结果和另一套程序的判断不一样；成交和金额都对得上。") and rules["evidence"]
    assert panel["title"] != "不能用"


def test_a_program_that_could_not_be_run_is_a_doubt_and_no_blessing():
    made, stocks = record("top_mixed"), holdings(RUNS["top_mixed"].codes)
    found = compare.compare(made, record("hold_mixed"), stocks, parts={}, rate=lambda day: 0.0)
    panel = trust.build(core=found.core, reports=[None, None], record=made, stocks=stocks, method={"kind": "top"}, schedule=MONTH, active=found.active)
    assert [check["status"] for check in panel["checks"][1:3]] == ["unknown", "unknown"] and panel["verdict"] == "warn"


# ------------------------------------------------------------------ the prices

def checked(status, text="", **more):
    return DataCheck(id=more.pop("id", "moves"), status=status, title="", text=text, **more)


def test_the_worst_stock_speaks_for_the_list():
    days = weekdays("2023-01-02", 100)
    fine = [checked("ok"), *(checked("ok", id=name) for name in ("sessions", "events", "second_source"))]
    make = lambda number, checks: stock(f"SHA:60000{number}", dict.fromkeys(days, 10.0), name=f"股{number}")                      # noqa: E731

    def panel(*lists):
        stocks = [make(number, checks) for number, checks in enumerate(lists, 1)]
        for holding, checks in zip(stocks, lists):
            holding.market.checks[:] = checks
        return trust.data_check(stocks, days)
    assert panel(fine, fine)["text"] == "2 只股票的行情都核对过，没有发现问题。"
    doubt = panel(fine, [*fine, checked("warn", "有一天涨跌很大。")])
    assert doubt["status"] == "warn" and doubt["text"].startswith("股2：") and doubt["evidence"][0]["text"] == "股2：有一天涨跌很大。"
    bad = panel([], [*fine, checked("bad", "有一天价格是 0。")])
    assert bad["status"] == "bad" and bad["text"].startswith("2 只股票的行情有疑问。股2：") and len(bad["evidence"]) == 2
    partly = checked("unknown", "只核对了一部分。", id="second_source", detail={"partly": True, "compared": 80, "days": 100})
    assert panel(fine, [*fine[:3], partly])["remark"] == "partly" and "remark" not in panel([], [*fine[:3], partly])


def test_a_stock_without_prices_at_the_end_is_named():
    days = weekdays("2023-01-02", 100)
    gone = lambda count: stock("SHA:600001", dict.fromkeys(days[:-count], 10.0), sessions=days, name="退市股")     # noqa: E731
    other = stock("SHA:600002", dict.fromkeys(days, 10.0))
    check = trust.data_check([other, gone(61)], days)
    assert check["status"] == "warn" and f"退市股 从 {days[39]} 起没有行情（停牌或退市），按最后的价格算，真实的可能低得多。" in check["text"]
    split = stock("SHA:600003", dict.fromkeys(days, 10.0), name="先来的")
    split.market.checks[:] = [checked("warn", "有一天涨跌很大。")]
    first = trust.data_check([split, other, gone(61)], days)["text"]
    assert first.startswith("3 只股票的行情有疑问。退市股 从 "), "the stock without prices is what matters most of the doubts"
    assert "从" not in trust.data_check([other, gone(60)], days)["text"]
    assert "从" not in trust.data_check([other, gone(61)], days[:60])["text"], "at the end of this run it still had them"


# ------------------------------------------------------------------ what was tried

@pytest.fixture
def in_memory(monkeypatch):
    monkeypatch.setattr(sys.modules["backtesting.history.attempts"], "_kept", {})           # (the package has a function of that name)
    monkeypatch.setattr("backtesting.storage.demo_mode", lambda: True)


FIVE, LIST = ("2020-01-02", "2024-12-31"), ["SHA:600001", "SHA:600002", "SHA:600003", "SHA:600004"]


def test_tries_count_over_all_lists_with_half_of_the_stocks():
    note_attempts([list_attempt(LIST, *FIVE, "top", {"count": 2, "lookback": back}, back / 1000, 1200) for back in (20, 40, 60)])
    assert tried_lists(LIST[::-1], *FIVE).settings == 3 and tried_lists(LIST, "2015-01-02", "2024-12-31").settings == 3
    assert tried_lists([*LIST, "SHA:600005"], *FIVE).settings == 3, "adding a stock does not start the count again"
    assert tried_lists([*LIST[:2], "SHA:600008", "SHA:600009"], *FIVE).settings == 3 and tried_lists([*LIST[:2], *(f"HKG:{n:05d}" for n in range(1, 30))], *FIVE).settings == 3
    assert tried_lists([LIST[0], "SHA:600007", "SHA:600008", "SHA:600009"], *FIVE).settings == 1, "one of four"
    assert tried_lists(LIST, "2010-01-04", "2014-12-31") == Tried(elsewhere=3), "another time: named, not counted"
    # The same setting on another list is another try, the same list in another order is not, nor is a week later.
    note_attempts([list_attempt([*LIST[:3], "SHA:600009"], *FIVE, "top", {"count": 2, "lookback": 20}, 0.5, 1200), list_attempt(LIST[::-1], *FIVE, "top", {"count": 2, "lookback": 20}, 0.02, 1200),
                   list_attempt(LIST, "2020-01-09", "2025-01-07", "top", {"count": 2, "lookback": 20}, 0.021, 1200)])
    assert tried_lists(LIST, *FIVE).settings == 4


def test_what_is_counted_for_one_stock_knows_nothing_of_lists():
    note_attempts([("SHA:600001", *FIVE, "ma", {"n": 5}, 0.01, 1200), list_attempt(LIST, *FIVE, "ma", {"n": 5}, 0.02, 1200)])
    assert tried("SHA:600001", *FIVE, "ma", {"n": 5}) == Tried(1, 0) and tried_lists(LIST, *FIVE) == Tried(1)


def test_the_demo_counts_them_in_memory(in_memory):
    note_attempts([list_attempt(LIST, *FIVE, "top", {"count": count}, count / 100, 1200) for count in range(1, 8)] + [("SHA:600001", *FIVE, "ma", {}, 0.3, 1200)])
    known = tried_lists(LIST, *FIVE)
    assert known.settings == 7 and known.spread is not None and tried("SHA:600001", *FIVE).settings == 1


def test_the_sentence_about_tries():
    assert "remark" not in trust.tries_check(Tried(3)) and trust.tries_check(Tried(4))["remark"] == "many_tries"
    assert trust.tries_check(Tried(12))["text"] == "这些股票的这段时间，已经试过 12 次（换设定、换起止日期、换掉几只股票都算）。试得越多，越容易碰巧挑到好看的。"
    assert trust.tries_check(Tried(1, elsewhere=6))["text"].endswith("这些股票在别的时间段还试过 6 次。")


def test_luck_alone_is_seldom_called_ahead(in_memory):
    """Ten stocks of a kind, five years, twelve settings one after the other, in a market of 8 % a year (in a stronger one it is more often: useless.py).
    A real edge is still found."""
    found, titles = leading(100)
    assert found <= 4 and sum(titles.values()) == 100 * len(SETTINGS)
    assert leading(12, edge=0.12)[0] >= 10
