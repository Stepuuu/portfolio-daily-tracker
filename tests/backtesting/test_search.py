"""Searches of version 3: any strategy, processes beside the application, what a result is worth, one setting on many stocks (offline)."""
import itertools
import json
import math
import sys
import threading

import numpy as np
import pytest

import backtesting.presets as real_presets
from backtesting import history, sandbox, sweep_runs, sweep_stock
from backtesting.analyzer import measures, robust, trust
from backtesting.service import RunTask, UserError, parse_spec
from backtesting.sweep import SweepService, parse_sweep, plan_sweep
from backtesting.sweep_runs import Runners
from tests.backtesting.shapes import differences
from tests.backtesting.test_english import chinese_in
from tests.backtesting.test_service import frames, loader, svc, wave  # noqa: F401  (fixtures)

RULE = {"version": 2, "name": "站上均线", "entry": {"rule": "compare", "left": {"indicator": "close"}, "op": ">", "right": {"indicator": "sma", "period": 20}},
        "exits": [{"rule": "compare", "left": {"indicator": "close"}, "op": "<", "right": {"indicator": "sma", "period": 20}}], "position_pct": 100, "stop_pct": 8}
CODE = '''from backtesting.write import *

名称 = "双均线"


def position(bars, fast=Param(10, 2, 60, "快线"), slow=Param(30, 5, 250, "慢线")):
    return sma(bars.close, fast) > sma(bars.close, slow)
'''
FIGURES = {"total_return", "annualized_return", "max_drawdown", "sharpe_ratio", "calmar_ratio", "closed_trades", "fills", "fees_total", "exposure",
           "same_exposure_return"}


@pytest.fixture
def service(svc, monkeypatch, tmp_path):                                                     # noqa: F811
    from backend.api.backtest_strategies import _examples
    monkeypatch.setitem(sys.modules, "backtesting.presets", real_presets)
    monkeypatch.setenv("TRACKER_STRATEGY_DIR", str(tmp_path / "own"))
    monkeypatch.setattr(svc, "strategy_resolver", lambda name: _examples()[name])
    return svc


def search(service, processes=0, **body):
    plan = plan_sweep(service, parse_sweep({"tickers": ["600519"], "period": "3y", **body}))
    return SweepService(service, processes=processes).execute(plan, RunTask(plan.sweep_id, "sweep"))


def refused(service, **body):
    with pytest.raises(UserError) as excinfo:
        plan_sweep(service, parse_sweep({"tickers": ["600519"], "period": "3y", **body}))
    return excinfo.value


# -- what is searched ------------------------------------------------------------------------------------------------------------------------

def test_the_numbers_of_a_rule_are_searched_by_their_place(service):
    grid = {"/entry/right/period": [10, 60], "/stop_pct": [5, 12.0]}
    result = search(service, rule=RULE, grid=grid)
    item = result["tickers"][0]
    assert item["error"] is None and len(item["rows"]) == 4 and (result["preset"], result["strategy"], result["preset_name"]) == (None, None, "站上均线")
    assert result["param_labels"]["/entry/right/period"] and result["grid"] == {"/entry/right/period": [10, 60], "/stop_pct": [5, 12]}
    assert {(row["params"]["/entry/right/period"], row["params"]["/stop_pct"], row["params"]["/exits/0/right/period"]) for row in item["rows"]} == \
        {(10, 5, 20), (10, 12, 20), (60, 5, 20), (60, 12, 20)}
    # The same as the rule with this number written into it.
    row = next(row for row in item["rows"] if row["params"]["/entry/right/period"] == 60 and row["params"]["/stop_pct"] == 5)
    alone = {**RULE, "entry": {**RULE["entry"], "right": {"indicator": "sma", "period": 60}}, "stop_pct": 5}
    found = service.simulate(service.plan(parse_spec({"ticker": "600519", "rule": alone, "period": "custom", "start_date": item["train"]["start"],
                                                      "end_date": item["train"]["end"], "warmup": item["warmup"]})))
    assert row["train"]["total_return"] == pytest.approx(found.total, abs=1e-6)
    assert row["train"]["same_exposure_return"] == pytest.approx(found.same.total, abs=1e-6)


def test_a_strategy_of_the_library_is_searched_by_its_parameters(service):
    result = search(service, strategy="sma_cross", grid={"fast_period": [5, 10], "slow_period": [30, 60]})
    assert result["strategy"] == "sma_cross" and result["preset"] is None and result["preset_name"] == "SMA金叉策略"
    assert result["param_labels"]["fast_period"] == "短均线天数" and len(result["tickers"][0]["rows"]) == 4
    assert set(result["tickers"][0]["rows"][0]["train"]) == FIGURES


def test_code_is_searched_in_one_process(service, monkeypatch):
    monkeypatch.setenv("TRACKER_ALLOW_CUSTOM_STRATEGIES", "1")
    jobs = []
    run_job = sandbox.run_job
    monkeypatch.setattr(sandbox, "run_job", lambda kind, payload, *args, **more: jobs.append((kind, len(payload.get("tasks") or []))) or run_job(kind, payload, *args, **more))
    try:
        result = search(service, code=CODE, grid={"fast": [5, 10, 40], "slow": [30]}, tickers=["600519", "0700.HK"])
    finally:
        sandbox.shutdown()
    first, second = result["tickers"]
    assert first["error"] is second["error"] is None and len(first["rows"]) == 3 and set(first["rows"][0]["test"]) == FIGURES
    # Each stock has one process for all settings, and one for the stretches of the half-yearly choice.
    searches = [count for kind, count in jobs if kind == "search"]
    assert searches[::2] == [6, 6] and len(searches) == 4 and all(1 <= count <= 6 for count in searches[1::2]), jobs
    assert (result["preset"], result["strategy"], result["preset_name"]) == (None, None, "双均线")
    # A rule that says the same makes the same trades.
    rule = {"version": 2, "entry": {"rule": "compare", "left": {"indicator": "sma", "period": 5}, "op": ">", "right": {"indicator": "sma", "period": 30}},
            "exits": [{"rule": "compare", "left": {"indicator": "sma", "period": 5}, "op": "<=", "right": {"indicator": "sma", "period": 30}}], "position_pct": 100}
    same = search(service, rule=rule, grid={"/position_pct": [100, 99]})["tickers"][0]
    mine = next(row for row in first["rows"] if row["params"]["fast"] == 5)
    theirs = next(row for row in same["rows"] if row["params"]["/position_pct"] == 100)
    assert mine["train"]["fills"] == theirs["train"]["fills"] and mine["train"]["total_return"] == pytest.approx(theirs["train"]["total_return"], abs=0.02)
    assert first["best_run"]["trust"]["checks"] and service.registry.get(first["best_run"]["run_id"]).result["facts"]["fills"]


def test_a_mistake_in_one_setting_leaves_the_others(service, monkeypatch):
    monkeypatch.setenv("TRACKER_ALLOW_CUSTOM_STRATEGIES", "1")
    code = CODE.replace("    return sma", "    if fast == 40:\n        raise ValueError('nein')\n    return sma")
    try:
        item = search(service, code=code, grid={"fast": [5, 10, 40]})["tickers"][0]
        assert len(item["rows"]) == 2 and len(item["failed"]) == 1 and item["failed"][0]["params"]["fast"] == 40 and item["failed"][0]["error"]
    finally:
        sandbox.shutdown()


def test_own_code_that_looks_back_further_gets_more_history(service, monkeypatch):
    monkeypatch.setenv("TRACKER_ALLOW_CUSTOM_STRATEGIES", "1")
    code = '''from backtesting.write import *


def position(bars, half=Param(100, 2, 200, "一半")):
    return bars.close > sma(bars.close, half * 2)
'''
    loads = []
    load = service.load_market
    monkeypatch.setattr(service, "load_market", lambda plan, **more: loads.append(more.get("warmup")) or load(plan, **more))
    try:
        item = search(service, code=code, grid={"half": [90, 150]})["tickers"][0]
    finally:
        sandbox.shutdown()
    assert item["error"] is None and item["warmup"] >= 300 and len(item["rows"]) == 2, loads


@pytest.mark.parametrize("body, said, status", [
    ({"code": CODE, "grid": {"fast": [5]}}, "TRACKER_ALLOW_CUSTOM_STRATEGIES", 403), ({"grid": {"x": [1]}}, "选一个", 422),
    ({"preset": "ma_trend", "strategy": "sma_cross", "grid": {}}, "一个", 422), ({"rule": RULE, "grid": {"/entry/right/perio": [1]}}, "没有参数", 422),
    ({"rule": RULE, "grid": {"/stop_pct": ["a"]}}, "必须是数字", 422), ({"rule": RULE, "grid": {"/stop_pct": [True]}}, "必须是数字", 422),
    ({"rule": {**RULE, "entry": {"rule": "x"}}, "grid": {}}, "", 422), ({"strategy": "custom:nothing", "grid": {}}, "没有这个策略文件", 404),
    ({"preset": "ma_trend", "grid": {}, "tickers": [f"60{n:04d}" for n in range(31)]}, "最多比较 30 只", 422),
    ({"preset": "ma_trend", "grid": {}, "dividend_tax": "x"}, "", 422), ({"preset": "ma_trend", "grid": {}, "adjust": "x"}, "", 422),
    ({"rule": {**RULE, "entry": {"rule": "always"}, "exits": [], "stop_pct": 0}, "grid": {"/position_pct": [50, 100]}}, "只买一次", 422)])
def test_what_cannot_be_searched_says_so(service, body, said, status):
    service.strategy_resolver = None if body.get("strategy") == "custom:nothing" else service.strategy_resolver
    error = refused(service, **body)
    assert error.status == status and said in error.message and error.message


# -- processes --------------------------------------------------------------------------------------------------------------------------------------

def without_ids(result):
    return json.loads(json.dumps({**result, "sweep_id": "", "tickers": [{**item, "best_run": None} for item in result["tickers"]]}))


def test_processes_beside_the_application_give_the_same_numbers(service, monkeypatch):
    started = []
    real = sweep_runs._Runner
    monkeypatch.setattr(sweep_runs, "_Runner", lambda: started.append(real()) or started[-1])
    body = dict(preset="breakout", grid={"high_days": [10, 20, 40], "low_days": [5, 10]}, tickers=["600519", "0700.HK"])
    here = search(service, **body)
    history_before = history.attempts("SHA:600519", "2024-01-01", "2026-01-01")
    beside = search(service, processes=2, **body)
    assert without_ids(beside) == without_ids(here) and len(started) == 2, "two processes for the whole search"
    assert all(runner.process.poll() is not None for runner in started), "and none of them is left"
    assert history.attempts("SHA:600519", "2024-01-01", "2026-01-01") == history_before == 6


def test_a_process_that_dies_is_replaced_by_this_one(service, monkeypatch):
    body = dict(preset="ma_trend", grid={"period": [10, 20, 60]})
    here = search(service, **body)
    ask, asked = sweep_runs._Runner.ask, []

    def dying(self, message):
        asked.append(1)
        if len(asked) == 4:
            self.process.kill()
        return ask(self, message)
    monkeypatch.setattr(sweep_runs._Runner, "ask", dying)
    assert without_ids(search(service, processes=1, **body)) == without_ids(here)
    monkeypatch.setattr(sweep_runs.subprocess, "Popen", lambda *args, **more: (_ for _ in ()).throw(OSError("no more processes")))
    assert without_ids(search(service, processes=2, **body)) == without_ids(here)


def test_a_cancelled_search_ends_its_processes(service, monkeypatch):
    runners = []
    real = sweep_runs._Runner
    monkeypatch.setattr(sweep_runs, "_Runner", lambda: runners.append(real()) or runners[-1])
    sweeps = SweepService(service, processes=2)
    first = threading.Event()
    ask = real.ask
    monkeypatch.setattr(real, "ask", lambda self, message: first.set() or ask(self, message))
    task = sweeps.start(plan_sweep(service, parse_sweep({"tickers": ["600519"], "preset": "ma_trend", "grid": {"period": list(range(5, 65))}})))
    assert first.wait(30)
    sweeps.registry.cancel(task.id)
    assert task.done_event.wait(20) and task.status == "cancelled" and runners and all(runner.process.poll() is not None for runner in runners)


def test_a_strategy_from_elsewhere_runs_in_this_process(service, monkeypatch):
    from tests.backtesting.test_service import MaTrend
    monkeypatch.setattr(service, "strategy_resolver", lambda name: MaTrend)
    monkeypatch.setattr(sweep_runs, "_Runner", lambda: pytest.fail("this class is not known there"))
    assert sweep_runs._portable([(MaTrend, {"period": 5})]) is None
    from backtesting.strategies.rules import RuleStrategy
    assert sweep_runs._portable([(RuleStrategy, {"spec": {"a": object()}})]) is None
    with Runners(0) as runners:
        assert runners.most == 0


# -- what a result is worth ---------------------------------------------------------------------------------------------------------------------------

def test_the_verdict_counts_every_try_and_compares_with_the_same_exposure(service):
    item = search(service, preset="ma_trend", grid={"period": [10, 20, 60, 120]})["tickers"][0]
    said = item["verdict"]
    assert said["tries"] == 4 and said["same_exposure_return"] == item["rows"][0]["test"]["same_exposure_return"] and 0 <= said["deflated_sharpe"] <= 1
    assert said["code"] in ("ahead", "behind", "no_evidence", "few_trades")
    again = search(service, preset="ma_trend", grid={"period": [10, 20, 60, 120]})["tickers"][0]
    assert again["verdict"] == said, "the same settings are no new tries"
    more = search(service, preset="ma_trend", grid={"period": [15, 30, 60, 120]})["tickers"][0]
    assert more["verdict"]["tries"] == 6
    assert "active" not in item["rows"][0] and len(json.dumps(item)) < 60_000


def test_a_setting_chosen_again_every_half_year(service, frames):                                 # noqa: F811
    frames["SHA:600519"] = wave(start="2019-01-02")
    result = search(service, preset="ma_trend", grid={"period": [10, 20, 60]}, period="5y")
    item = result["tickers"][0]
    walk = item["walk_forward"]
    assert differences({"dates": ["x"], "net": [1.0], "same_exposure": [1.0], "total_return": 0.1, "same_exposure_return": 0.1,
                        "picks": [{"from": "x", "to": "x", "params": {}, "text": "x"}]}, walk) == []
    assert len(walk["dates"]) == len(walk["net"]) == len(walk["same_exposure"]) and walk["net"][0] == walk["same_exposure"][0] == 1
    assert walk["total_return"] == pytest.approx(walk["net"][-1] - 1, abs=1e-6)
    sessions = item["train"]["bars"] + item["test"]["bars"]
    assert len(walk["picks"]) == math.ceil((sessions - 504) / 126) and walk["picks"][-1]["to"] == item["test"]["end"] == walk["dates"][-1]
    assert walk["picks"][0]["text"] == f"均线天数 {walk['picks'][0]['params']['period']} 日"
    assert not any("每半年重新挑一次" in note for note in result["caveats"]), "it stands above the line itself, once"
    # Worked out by hand: the first setting is the one with the best two years before. It begins with cash, goes on for as long as it is chosen again,
    # and at the end of that time everything is sold with the costs of a sale, which are paid once.
    plans = {period: service.plan(parse_spec({"ticker": "600519", "preset": "ma_trend", "params": {"period": period}, "period": "custom", "warmup": item["warmup"],
                                              "start_date": item["train"]["start"], "end_date": item["train"]["end"]})) for period in (10, 20, 60)}
    found = {period: service.simulate(plan) for period, plan in plans.items()}
    active = {period: run.curve.returns - run.same.returns for period, run in found.items()}
    best = max(active, key=lambda period: robust.daily_sharpe(active[period][:504]))
    assert walk["picks"][0]["params"]["period"] == best
    stretches = [(key, list(group)) for key, group in itertools.groupby(walk["picks"], key=lambda pick: pick["params"]["period"])]
    assert len(stretches) > 1, "the example has a change"
    worth, place = 1.0, 0
    for number, (period, picks) in enumerate(stretches):
        run = service.simulate(service.plan(parse_spec({"ticker": "600519", "preset": "ma_trend", "params": {"period": period}, "period": "custom",
                                                        "warmup": item["warmup"], "start_date": picks[0]["from"], "end_date": picks[-1]["to"]})))
        place += len(run.record["dates"])
        last = run.record["equity"][-1]
        shares, mark = last["shares"].get(run.record["symbol"], 0), last["mark"].get(run.record["symbol"], 0)
        sale = 0.0
        if shares and number < len(stretches) - 1:                       # commission at least 5, stamp duty 0.05 %, transfer fee 0.001 %; a tick is 0.01
            price = math.floor(mark * (1 - 0.0005) * 100 + 1e-9) / 100
            fees = lambda value: max(round(value * 0.00025, 2), 5) + round(value * 0.0005, 2) + round(value * 0.00001, 2)                    # noqa: E731
            assert run.record["final_value"] == pytest.approx(last["total"] - fees(shares * mark), abs=0.02), "the last value is after the fees of a sale"
            sale = shares * (mark - price) + fees(shares * price) - fees(shares * mark)
        worth *= (run.record["final_value"] - sale) / run.record["capital"]
        assert walk["net"][place] == pytest.approx(worth, abs=2e-5), (number, period)
    assert place == len(walk["net"]) - 1


def test_too_short_for_a_rolling_choice(service):
    assert search(service, preset="ma_trend", grid={"period": [10, 20]}, period="1y", train_ratio=0.6)["tickers"][0]["walk_forward"] is None
    assert search(service, preset="ma_trend", grid={"period": [10]})["tickers"][0]["walk_forward"] is None, "nothing to choose from"


def test_a_setting_that_never_trades_does_not_spoil_the_verdict(service):
    never = {**RULE, "entry": {"rule": "compare", "left": {"indicator": "rsi", "period": 14}, "op": "<", "right": 1}}
    result = search(service, rule=RULE, grid={"/stop_pct": [5, 8, 20]})
    assert result["tickers"][0]["verdict"]["deflated_sharpe"] is not None
    idle = search(service, rule=never, grid={"/stop_pct": [5, 8]})["tickers"][0]
    assert idle["verdict"]["code"] == "unknown" and idle["rows"][0]["train"]["fills"] == 0 and idle["rows"][0]["train"]["total_return"] == 0


def test_a_strategy_that_reads_tomorrow_wins_no_search(service, monkeypatch):
    """The best setting is run once more with every check: a bad one takes the verdict back."""
    item = {"trust": {"checks": [{"id": "lookahead", "status": "bad", "text": "它用到了后来的行情。"}, {"id": "books", "status": "ok", "text": ""}]}, "run_id": "x"}
    said = sweep_stock.believed({"code": "ahead", "text": "…", "closed_trades": 30}, item, False)
    assert said["code"] == "unknown" and said["text"] == "检查没有通过：它用到了后来的行情。" and said["closed_trades"] == 30
    assert sweep_stock.believed({"code": "ahead"}, None, False) == {"code": "ahead"}


@pytest.mark.parametrize("lookahead, code", [("ok", "ahead"), ("unknown", "unknown"), (None, "unknown")])
def test_own_code_is_ahead_only_when_it_was_checked_for_later_prices(lookahead, code):
    run = None if lookahead is None else {"run_id": "x", "trust": {"title": trust.LEADS, "checks": [{"id": "lookahead", "status": lookahead, "text": ""}]}}
    assert sweep_stock.believed({"code": "ahead", "text": "…"}, run, True)["code"] == code
    assert sweep_stock.believed({"code": "behind", "text": "…"}, run, True)["code"] == "behind"


def test_code_that_reads_tomorrow_is_found_out(service, frames, monkeypatch):                      # noqa: F811
    monkeypatch.setenv("TRACKER_ALLOW_CUSTOM_STRATEGIES", "1")
    frames["SHE:000001"] = wave(seed=9, base=12.0)
    code = '''from backtesting.write import *
import numpy as np


def position(bars, days=Param(5, 1, 50, "天数")):
    later = np.append(np.asarray(bars.close)[1:], np.nan)
    return later > np.asarray(bars.close)
'''
    try:
        item = search(service, code=code, grid={"days": [5, 6]}, period="1y", train_ratio=0.6)["tickers"][0]
        assert item["verdict"]["code"] == "unknown" and item["verdict"]["text"].startswith("检查没有通过") and item["best_run"]["trust"]["verdict"] == "bad"
        many = search(service, code=code, grid={}, period="1y", tickers=["600519", "000001"])
    finally:
        sandbox.shutdown()
    assert [row["verdict"]["code"] for row in many["tickers"]] == ["unknown", "unknown"] and "没有通过检查" in many["summary"]
    assert many["tickers"][0]["best_run"] and many["tickers"][1]["best_run"] is None


def test_a_capital_below_one_lot_is_said(service, frames):                                      # noqa: F811
    """The stock is cheap enough at first and too dear later: the part to check on would be empty."""
    dear = wave(base=50.0)
    late = dear.index >= "2025-06-01"
    dear.loc[late, ["open", "high", "low", "close"]] *= 40
    frames["SHA:600519"] = dear
    item = search(service, preset="ma_trend", grid={"period": [10, 20]}, train_ratio=0.6, capital=100_000)["tickers"][0]
    assert item["error"] == "本金 ¥100,000 买不起一手" and "把本金调到" in item["note"] and "rows" not in item
    enough = item["fix"]["set"]["capital"]
    assert item["capital"] == 100_000 < enough and item["fix"]["label"] == f"改成 ¥{enough:,.0f}" and f"¥{enough:,.0f}" in item["note"]
    whole = search(service, preset="ma_trend", grid={}, capital=100_000)["tickers"][0]
    assert whole["error"] is None and "那些日子买不进" in whole["note"] and whole["fix"] == item["fix"]
    assert search(service, preset="ma_trend", grid={}, capital=10_000_000)["tickers"][0]["note"] is None
    # Nobody typed a capital: every stock begins with one that is enough for it.
    frames["SHE:000001"] = wave(seed=9, base=12.0)
    dear, cheap = search(service, preset="ma_trend", grid={"period": [10, 20]}, train_ratio=0.6, tickers=["600519", "000001"])["tickers"]
    assert (dear["capital"], cheap["capital"]) == (enough, 100_000) and dear["error"] is None and dear["note"] is None and dear["fix"] is None
    assert dear["best_run"]["request"].get("capital") is None and service.registry.get(dear["best_run"]["run_id"]).result["facts"]["capital"] == enough


def test_a_run_whose_books_are_wrong_is_left_out(service, monkeypatch):
    real = sweep_runs.one_run
    monkeypatch.setattr(sweep_runs, "one_run", lambda job, method, *more: {**(kept := real(job, method, *more)),
                                                                           "books": {"code": "cash", "date": "x"} if method[1]["spec"]["entry"].get("right", {}).get("period") == 20 else kept["books"]})
    result = search(service, preset="ma_trend", grid={"period": [10, 20, 60]})
    item = result["tickers"][0]
    assert [row["params"]["period"] for row in item["rows"]].count(20) == 0 and len(item["rows"]) == 2 and item["books_wrong"] == 2
    assert any("2 次模拟的账" in note for note in result["caveats"]) and item["failed"][0]["params"] == {"period": 20}


# -- one setting on many stocks ----------------------------------------------------------------------------------------------------------------------------

def test_one_setting_on_several_stocks(service, frames):                                         # noqa: F811
    frames["SHE:000001"] = wave(seed=9, base=12.0)
    frames["SHA:600036"] = wave(start="2026-09-01")
    result = search(service, strategy="sma_cross", params={"fast_period": 5}, tickers=["600519", "000001", "600036", "601318"])
    good, other, short, missing = result["tickers"]
    assert result["kind"] == "stocks" and result["combos"] == 1 and result["grid"] == {} and "rows" not in good
    found = service.simulate(service.plan(parse_spec({"ticker": "600519", "strategy": "sma_cross", "params": {"fast_period": 5}, "warmup": good["warmup"]})))
    assert good["whole"]["total_return"] == pytest.approx(found.total, abs=1e-6) and good["whole"]["hold_return"] == pytest.approx(found.hold.total, abs=1e-6)
    assert good["whole"]["same_exposure_return"] == pytest.approx(found.same.total, abs=1e-6) and FIGURES < set(good["whole"])
    assert good["whole"]["max_drawdown"] == pytest.approx(min(measures.drawdown(found.curve.values)), abs=1e-6)
    assert other["error"] is None and short["error"] is None and short["verdict"]["code"] in ("few_trades", "no_trades"), "a young stock is tested on what there is"
    assert "没有取到行情" in missing["error"] and good["best_run"] is None
    assert result["summary"].startswith("3 只股票里") or result["summary"].startswith("2 只股票里")
    assert any("看整体" in note for note in result["caveats"])


@pytest.mark.parametrize("figures, active, code", [
    ({"fills": 0, "closed_trades": 0, "total_return": 0.0, "same_exposure_return": 0.0}, [0.0] * 100, "no_trades"),
    ({"fills": 8, "closed_trades": 4, "total_return": 0.5, "same_exposure_return": 0.1}, [0.01, 0.0] * 100, "few_trades"),
    ({"fills": 40, "closed_trades": 20, "total_return": 0.1, "same_exposure_return": 0.2}, [0.01, -0.01] * 100, "behind"),
    ({"fills": 40, "closed_trades": 20, "total_return": 0.3, "same_exposure_return": 0.2}, [0.01, -0.0095] * 100, "no_evidence"),
    ({"fills": 40, "closed_trades": 20, "total_return": 0.9, "same_exposure_return": 0.2}, [0.01, -0.002] * 200, "ahead"),
    ({"fills": 40, "closed_trades": 20, "total_return": 0.9, "same_exposure_return": None}, None, "unknown")])
def test_the_words_about_one_setting(figures, active, code):
    said = sweep_stock.verdict_of_one(figures, 0.15, active, 7, around=(0.4, 1.8))
    assert said["code"] == code and said["tries"] == 7 and said["text"]
    assert differences({"code": "x", "text": "x", "closed_trades": 1, "deflated_sharpe": 0.1, "tries": 1, "same_exposure_return": 0.1}, said) == []


# -- the routes ---------------------------------------------------------------------------------------------------------------------------------------------

@pytest.fixture
def client(service, monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from backend.api import backtest
    monkeypatch.setattr(backtest, "SERVICE", service)
    app = FastAPI()
    app.include_router(backtest.router)
    return TestClient(app)


def test_a_rule_that_is_not_saved_is_searched_over_the_routes(client):
    from backend.api import backtest_sweeps
    body = {"tickers": ["600519"], "rule": RULE, "grid": {"/stop_pct": [5, 8]}, "period": "3y", "train_ratio": 0.7, "metric": "total_return"}
    begun = client.post("/api/backtest/sweeps", json=body)
    assert begun.status_code == 202 and begun.json()["poll"] == f"/api/backtest/sweeps/{begun.json()['sweep_id']}"
    assert backtest_sweeps.searches().registry.get(begun.json()["sweep_id"]).done_event.wait(60)
    found = client.get(begun.json()["poll"]).json()
    item = found["result"]["tickers"][0]
    assert found["status"] == "completed" and len(item["rows"]) == 2
    opened = client.get(f"/api/backtest/runs/{item['best_run']['run_id']}").json()
    assert opened["status"] == "completed" and opened["result"]["trust"]["verdict"] == item["best_run"]["trust"]["verdict"], "the page can open the best one"
    assert client.get("/api/backtest/history").json()["runs"] == [], "and nothing is in the records"


@pytest.mark.parametrize("body, status, field", [
    ({"code": CODE, "grid": {"fast": [5, 10]}}, 403, "code"), ({"preset": "ma_trend", "grid": {"speed": [1]}}, 422, "grid"),
    ({"preset": "ma_trend", "grid": {"period": [10]}, "metric": "luck"}, 422, "metric"), ({"preset": "ma_trend", "grid": {}, "surprise": 1}, 422, "surprise")])
def test_a_wrong_request_names_its_field(client, body, status, field):
    answer = client.post("/api/backtest/sweeps", json={"tickers": ["600519"], "period": "3y", "train_ratio": 0.7, "metric": "sharpe_ratio", **body})
    assert answer.status_code == status and answer.json()["detail"]
    assert field in [error["field"] for error in answer.json()["errors"]]


def test_the_end_of_the_application_stops_a_search(client, service, monkeypatch):
    from backend.api import backtest_selfcheck, backtest_sweeps
    begun, go = threading.Event(), threading.Event()
    load = service.load_market
    monkeypatch.setattr(service, "load_market", lambda plan, **more: (begun.set(), go.wait(20)) and load(plan, **more))
    sweep_id = client.post("/api/backtest/sweeps", json={"tickers": ["600519"], "preset": "ma_trend", "grid": {"period": [10, 20]}, "period": "3y", "train_ratio": 0.7,
                                                         "metric": "sharpe_ratio"}).json()["sweep_id"]
    assert begun.wait(20)
    backtest_selfcheck.stop()
    go.set()
    task = backtest_sweeps.searches().registry.get(sweep_id)
    assert task.done_event.wait(20) and task.status == "cancelled"


def test_a_search_is_english_on_an_english_page(service):
    from core.texts import current, spoken
    result = search(service, preset="ma_trend", grid={"period": [10, 20]})
    stocks = search(service, preset="rsi_rebound", grid={})
    token = current.set("en")
    try:
        assert chinese_in(spoken({**result, "tickers": [{**item, "best_run": None} for item in result["tickers"]]})) == {} and chinese_in(spoken(stocks)) == {}
    finally:
        current.reset(token)
