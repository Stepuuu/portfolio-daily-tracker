"""What is checked about a run before and after its numbers are shown, and the routes around a run: preflight, trust, save, cancel, replaces."""
import json
import threading
import time

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.api import backtest
from backtesting import checks as run_checks, simulation
from backtesting.service import parse_spec
from backtesting.strategies.spec import conditions, normalize_spec
from tests.backtesting.contract_sums import adds_up
from tests.backtesting.shapes import differences, example
from tests.backtesting.test_strategy_routes import RULE
from tests.backtesting.test_run_sums import finished, loader, service  # noqa: F401  (fixtures)

GOOD = """from backtesting.write import *


def position(bars, fast=Param(10, 2, 60, "快线"), slow=Param(30, 5, 250, "慢线")):
    return (sma(bars.close, fast) > sma(bars.close, slow)) * 1.0
"""
#: Compares every day with the highest price of the whole period.
CHEAT = """from backtesting.write import *


def position(bars):
    top = float(max(bars.close.to_numpy()))
    return (bars.close < top * 0.7) * 1.0
"""
BROKEN = """from backtesting.write import *


class Broken(Strategy):
    name = "半路出错"

    days = 0

    def on_bar(self):
        self.days += 1
        self.log(f"第 {self.days} 天")
        if self.days > 80:
            self.wrong = 1 / 0
"""


def checks_of(task):
    return {item["id"]: item for item in task.result["trust"]["checks"]}


def test_a_method_of_the_application_is_checked_and_its_costs_are_worked_out(service):
    task = finished(service, {"ticker": "600519", "preset": "ma_trend", "period": "10y"})
    known, result = checks_of(task), task.result
    assert [known[name]["status"] for name in ("books", "rules")] == ["ok", "ok"]
    assert known["lookahead"]["status"] == known["repeat"]["status"] == "skipped", "the tests of the program do that"
    steps = result["costs"]["by_slippage"]
    assert [step["times"] for step in steps] == [0, 1, 2, 3]
    assert steps[1]["total_return"] == result["facts"]["total_return"]
    assert steps[0]["total_return"] > steps[1]["total_return"] > steps[2]["total_return"] > steps[3]["total_return"]
    plan = service.plan(parse_spec({"ticker": "600519", "preset": "ma_trend", "period": "10y", "slippage_pct": 0.001}))
    assert service.simulate(plan).total == pytest.approx(steps[2]["total_return"], abs=1e-6)
    robust = result["robust"]
    assert robust["random_entry"] is None and "random_entry" in robust["missing"] or robust["random_entry"]["draws"] >= 500 \
        and 0 <= robust["random_entry"]["percentile"] <= 1
    assert robust["tries"] == 1
    assert task.checks is None, "nothing is being checked any more"
    saved = service.history_factory().get_run(task.id)["result"]
    assert [saved[name] for name in ("trust", "costs", "robust")] == [json.loads(json.dumps(result[name])) for name in ("trust", "costs", "robust")]


def test_a_run_without_slippage_still_says_how_much_it_could_bear(service):
    result = finished(service, {"ticker": "600519", "preset": "ma_trend", "period": "10y", "slippage_pct": 0}).result
    hold = result["facts"]["same_stock_return"]
    level = result["costs"]["break_even_slippage"]
    assert result["costs"]["by_slippage"] is None and (level is None) == (result["facts"]["total_return"] < hold)
    assert ("没有滑点时也没有跑赢" if level is None else "就和一直持有打平") in result["costs"]["break_even_text"]


@pytest.mark.parametrize("level, free, said", [
    (0.0012, 0.4, "每边滑点到 0.12% 时"), (None, 0.1, "没有滑点时也没有跑赢"), (None, 0.4, "几乎不改变结果"), (None, None, None)])
def test_why_there_is_no_slippage_that_only_equals_holding(level, free, said):
    text = run_checks._break_even_text(level, free, 0.2)
    assert text is None if said is None else said in text


def test_own_code_is_repeated_and_cut_and_its_answer_comes_first(service):
    task = service.start(service.plan(parse_spec({"ticker": "AAPL", "code": GOOD, "period": "3y", "params": {"fast": 5}})))
    assert task.done_event.wait(600) and task.status == "completed", (task.error, task.problem)
    first = task.snapshot()
    assert first["checks"] is None or first["checks"]["state"] in ("waiting", "running", "done")
    assert task.checks_done.wait(600)
    result, known = task.result, checks_of(task)
    adds_up({key: value for key, value in result.items()}, "own code")
    assert known["repeat"]["status"] == "ok" and known["lookahead"]["status"] == "ok" and result["trust"]["verdict"] != "bad"
    assert result["source"] == {"kind": "code", "code": GOOD} and result["file_id"] is None
    assert result["manifest"]["spec"]["strategy_definition"]["source"] == GOOD
    assert [(row["key"], row["value"]) for row in result["settings"] if row["group"] == "strategy"] == [("fast", 5), ("slow", 30)]


def test_own_code_that_uses_later_prices_is_called_unusable_with_the_evidence(service):
    task = finished(service, {"ticker": "600519", "code": CHEAT, "period": "3y", "benchmark": "none", "save": True})
    trust = task.result["trust"]
    assert trust["verdict"] == "bad" and trust["title"] == "不能用" and "不能用" in trust["text"]
    found = checks_of(task)["lookahead"]
    assert found["status"] == "bad" and found["evidence"]
    assert len({(row["date"], row["text"]) for row in found["evidence"]}) == len(found["evidence"])
    [row] = service.history_factory().list_runs(limit=1)
    assert row["run_id"] == task.id and row["trust"] == "bad", "the list says so too"


def test_a_run_whose_books_do_not_agree_is_shown_as_unusable(service, monkeypatch):
    real = simulation.in_process

    def tampered(*args, **kwargs):
        found = real(*args, **kwargs)
        found.record["equity"][200]["cash"] += 5.0
        return found
    monkeypatch.setattr(simulation, "in_process", tampered)
    result = finished(service, {"ticker": "600519", "preset": "ma_trend", "period": "3y"}).result
    known = {item["id"]: item for item in result["trust"]["checks"]}
    assert result["trust"]["verdict"] == "bad" and known["books"]["status"] == "bad" and known["books"]["evidence"]


def test_books_that_do_not_balance_give_no_result(service, monkeypatch):
    from backtesting.broker.ledger import BooksDoNotBalance

    def wrong(*args, **kwargs):
        raise BooksDoNotBalance("2024-05-06: 0.03")
    monkeypatch.setattr(simulation, "in_process", wrong)
    task = service.start(service.plan(parse_spec({"ticker": "600519", "preset": "ma_trend", "period": "1y"})))
    assert task.done_event.wait(600) and task.status == "failed" and task.result is None
    assert task.error["code"] == "internal" and task.error["message"].startswith("账目对不上") and service.history_factory().list_runs() == []


def test_own_code_that_fails_says_where_and_keeps_its_log(service):
    task = service.start(service.plan(parse_spec({"ticker": "600519", "code": BROKEN, "period": "1y", "benchmark": "none"})))
    assert task.done_event.wait(600) and task.status == "failed" and task.result is None
    said = json.loads(json.dumps(task.snapshot()))
    want = example("GET /runs/{id}  (failed)")
    assert [row for row in differences({key: want[key] for key in ("error", "problem", "logs")}, said) if ".bar_date" not in row] == []
    assert said["error"]["code"] == "strategy" and said["problem"]["line"] == 13 and said["problem"]["bar_date"]
    assert said["logs"][-1]["text"] == "第 81 天" and said["logs"][-1]["date"] == said["problem"]["bar_date"]
    assert service.history_factory().list_runs() == [], "a failed run is not kept"


def test_a_mistake_that_is_seen_without_running_needs_no_bars(service, loader):
    calls, real = [], loader.get_daily
    loader.get_daily = lambda *args, **kwargs: calls.append(args) or real(*args, **kwargs)
    try:
        task = service.start(service.plan(parse_spec({"ticker": "00700", "code": "def position(bars:\n    return 1\n"})))
        assert task.done_event.wait(600) and task.status == "failed" and task.problem["kind"] == "syntax" and task.problem["line"] == 1
    finally:
        del loader.get_daily


def slow_steps(monkeypatch):
    """The checks wait at their first step until they are let go: (whether those of a task got there within a minute, the event)."""
    there, go, real = set(), threading.Event(), run_checks.Checks.slipped

    def slipped(self, slip, total):
        there.add(self.plan.run_id)
        go.wait(20)
        real(self, slip, total)
    monkeypatch.setattr(run_checks.Checks, "slipped", slipped)

    def reached(task):
        until = time.monotonic() + 60
        while task.id not in there and time.monotonic() < until:
            time.sleep(0.01)
        return task.id in there
    return reached, go


def test_the_checks_can_be_stopped_and_the_result_stays(service, monkeypatch):
    reached, go = slow_steps(monkeypatch)
    task = service.start(service.plan(parse_spec({"ticker": "600519", "preset": "ma_trend", "period": "3y"})))
    assert reached(task) and task.status == "completed" and task.snapshot()["checks"]["state"] == "running"
    service.registry.cancel(task.id)
    go.set()
    assert task.checks_done.wait(600)
    said = task.snapshot()
    assert said["status"] == "completed" and said["checks"]["state"] == "stopped" and said["checks"]["done"] < said["checks"]["total"]
    assert task.result["costs"]["by_slippage"] is None and task.result["robust"] is None
    saved = service.history_factory().get_run(task.id)["result"]
    assert saved["facts"]["total_return"] == task.result["facts"]["total_return"] and saved["robust"] is None


def test_the_next_run_of_a_form_stops_the_checks_of_the_one_it_replaces(service, monkeypatch):
    reached, go = slow_steps(monkeypatch)
    first = service.start(service.plan(parse_spec({"ticker": "600519", "preset": "ma_trend", "period": "3y"})))
    assert reached(first)
    second = service.start(service.plan(parse_spec({"ticker": "600519", "preset": "ma_trend", "period": "3y", "params": {"period": 30},
                                                    "replaces": first.id})))
    go.set()
    assert first.checks_done.wait(600) and first.snapshot()["checks"]["state"] == "stopped" and first.status == "completed"
    assert second.done_event.wait(600) and second.checks_done.wait(600) and second.status == "completed" and second.checks is None


def test_checks_do_not_use_up_the_places_for_runs(service, monkeypatch):
    reached, go = slow_steps(monkeypatch)
    try:
        tasks = []
        for period in range(20, 27):                         # more than the four that may run at once
            tasks.append(service.start(service.plan(parse_spec({"ticker": "600519", "preset": "ma_trend", "period": "1y",
                                                                "params": {"period": period}}))))
            assert tasks[-1].done_event.wait(600) and tasks[-1].status == "completed", tasks[-1].error
        assert service.registry.active() == 0 and all(not task.checks_done.is_set() for task in tasks)
    finally:
        go.set()
    assert all(task.checks_done.wait(600) for task in tasks)


# ------------------------------------------------------------------ #
#  The routes
# ------------------------------------------------------------------ #

@pytest.fixture
def client(service, monkeypatch):
    monkeypatch.setattr(backtest, "SERVICE", service)
    app = FastAPI()
    app.include_router(backtest.router)
    return TestClient(app)


def started(client, **body):
    answer = client.post("/api/backtest/runs", json={"ticker": "600519", "preset": "ma_trend", "period": "3y", **body})
    assert answer.status_code == 202, answer.text
    task = backtest.SERVICE.registry.get(answer.json()["run_id"])
    assert task.done_event.wait(600) and task.status == "completed", task.error
    return task


def test_the_page_asks_for_the_checks_without_the_result(client):
    task = started(client)
    url = f"/api/backtest/runs/{task.id}"
    assert task.checks_done.wait(600)
    said = client.get(f"{url}/trust").json()
    assert set(said) == {"checks", "trust", "costs", "robust"} == set(example("GET /runs/{id}/trust"))
    page = client.get(url, params={"view": "page"}).json()
    assert {key: page["result"][key] for key in ("trust", "costs", "robust")} == {key: said[key] for key in ("trust", "costs", "robust")}
    assert not {"equity", "prices", "benchmark", "ledger"} & set(page["result"]) and page["checks"] is None
    whole = client.get(url).json()["result"]
    assert whole["equity"] and whole["prices"] and whole["benchmark"]["same_stock"]["curve"]
    assert client.get("/api/backtest/runs/nothing/trust").status_code == 404
    backtest.SERVICE.registry.clear()                        # after a restart it comes from the history
    assert client.get(f"{url}/trust").json() == {**said, "checks": None}
    again = client.get(url, params={"view": "page"}).json()
    assert again["result"] == page["result"]


def test_a_run_that_was_not_kept_can_be_kept_later(client):
    task = started(client, save=False, notes="以后再看")
    assert client.get("/api/backtest/history").json()["total"] == 0 and task.saved is False
    kept = client.post(f"/api/backtest/runs/{task.id}/save")
    assert kept.status_code == 200 and kept.json() == {"run_id": task.id, "saved": True}
    assert client.post(f"/api/backtest/runs/{task.id}/save").json()["saved"] is True, "twice is no mistake"
    listed = client.get("/api/backtest/history").json()
    assert listed["total"] == 1 and listed["runs"][0]["run_id"] == task.id and listed["runs"][0]["notes"] == "以后再看"
    assert task.checks_done.wait(600)
    saved = client.get(f"/api/backtest/history/{task.id}").json()["result"]
    assert saved["robust"] == json.loads(json.dumps(task.result["robust"])), "what was checked after it was kept is kept too"
    missing = client.post("/api/backtest/runs/nothing/save")
    assert missing.status_code == 404 and "重启" in missing.json()["detail"]


def test_what_is_checked_while_a_run_is_written_reaches_the_record(client, monkeypatch):
    task = started(client, save=False)
    assert task.checks_done.wait(600)
    before, late = dict(task.result), {"percentile": 0.5}
    keep = backtest.SERVICE._save

    def slow(*args, **kwargs):
        done = keep(*args, **kwargs)
        task.update(result={**task.result, "robust": late})              # the last check ends now; it saw saved = False
        return done
    monkeypatch.setattr(backtest.SERVICE, "_save", slow)
    assert client.post(f"/api/backtest/runs/{task.id}/save").status_code == 200 and before["robust"] != late
    assert client.get(f"/api/backtest/history/{task.id}").json()["result"]["robust"] == late


def counted(monkeypatch):
    """How often the expensive things are done from now on."""
    import sqlite3

    from backtesting.data.loader import DataLoader
    from backtesting.data.repository import BarRepository
    from backtesting.engine import BacktestEngine
    work = {"connections": 0, "bars read": 0, "simulated": 0, "asked": 0}

    def count(owner, name, what):
        real = getattr(owner, name)

        def noted(*args, **kwargs):
            work[what] += 1
            return real(*args, **kwargs)
        monkeypatch.setattr(owner, name, noted)
    count(sqlite3, "connect", "connections"), count(BarRepository, "load_market", "bars read"), count(BacktestEngine, "run", "simulated")
    count(DataLoader, "get_daily", "asked")
    return work


def test_a_look_before_the_run_reads_only_what_is_there_and_is_quick(client, tmp_path, monkeypatch):
    body = {"ticker": "600519", "preset": "ma_trend", "period": "3y", "capital": 5000}
    first = client.post("/api/backtest/runs/preflight", json=body)
    assert first.status_code == 200 and not (tmp_path / "bt").exists(), "nothing was written or downloaded"
    assert first.json()["data"]["state"] == "missing" and first.json()["ready"] is True
    task = started(client)                                   # now there are bars
    assert task.checks_done.wait(600)
    before = {path: path.stat().st_mtime_ns for path in (tmp_path / "bt").iterdir()}
    client.post("/api/backtest/runs/preflight", json=body)
    work = counted(monkeypatch)
    said = client.post("/api/backtest/runs/preflight", json=body).json()
    # By the work, not by the clock: the bars of the one stock are read once, nothing is simulated or asked for.
    assert work["bars read"] == 1 and work["simulated"] == work["asked"] == 0 and work["connections"] <= 40, work
    assert {path: path.stat().st_mtime_ns for path in (tmp_path / "bt").iterdir()} == before
    assert [row for row in differences(example("POST /runs/preflight"), said) if not row.startswith((".settings[", ".notes["))] == []
    assert said["lot"]["shares"] == 100 and said["lot"]["cost"] > 0 and said["first_decision"] < said["first_fill"]
    assert said["first_decision"] == task.result["facts"]["base_date"] and said["first_fill"] == task.result["facts"]["first_date"]
    same = {row["key"]: row["text"] for row in task.result["settings"] if row["key"] not in ("capital", "dates")}
    assert {row["key"]: row["text"] for row in said["settings"] if row["key"] in same} == same, "the same words before and after"


def test_a_look_before_the_run_says_what_would_stop_it(client):
    assert started(client).checks_done.wait(600)
    said = client.post("/api/backtest/runs/preflight", json={"ticker": "600519", "preset": "ma_trend", "period": "3y", "capital": 300}).json()
    [note] = [note for note in said["notes"] if note["id"] == "lot"]
    assert said["ready"] is False and note["status"] == "bad" and note["fix"]["set"]["capital"] == said["lot"]["suggested_capital"]
    failed = backtest.SERVICE.start(backtest.SERVICE.plan(parse_spec({"ticker": "600519", "preset": "ma_trend", "period": "3y", "capital": 300})))
    assert failed.done_event.wait(600) and failed.error["code"] == "lot" and failed.error["message"] == note["text"] and failed.error["fix"] == note["fix"]
    fixed = backtest.SERVICE.start(backtest.SERVICE.plan(parse_spec({"ticker": "600519", "preset": "ma_trend", "period": "3y", **note["fix"]["set"]})))
    assert fixed.done_event.wait(600) and fixed.status == "completed"
    wrong = client.post("/api/backtest/runs/preflight", json={"ticker": "600519", "preset": "ma_trend", "params": {"period": 1}})
    assert wrong.status_code == 422 and wrong.json()["errors"], "the same refusals as a run"


def test_own_code_needs_the_switch_and_says_so(client, monkeypatch):
    monkeypatch.delenv("TRACKER_ALLOW_CUSTOM_STRATEGIES")
    for path in ("/runs", "/runs/preflight"):
        refused = client.post("/api/backtest" + path, json={"ticker": "600519", "code": GOOD})
        assert refused.status_code == 403 and [item["field"] for item in refused.json()["errors"]] == ["code"]
    rule = {"version": 2, "name": "我的规则", "entry": {"rule": "always"}, "exits": [], "position_pct": 100}
    assert client.post("/api/backtest/runs/preflight", json={"ticker": "600519", "rule": rule}).status_code == 200, "a rule is no code"


def test_a_draft_belongs_to_its_file_and_names_what_it_ran(client, tmp_path):
    made = client.post("/api/backtest/strategies/files", json={"kind": "code", "name": "我的均线", "code": GOOD}).json()
    task = started(client, preset=None, strategy=None, code=GOOD.replace("10, 2, 60", "8, 2, 60"), file_id=made["id"], save=True)
    assert task.result["file_id"] == made["id"] and task.result["manifest"]["spec"]["strategy"]["draft"] is True
    saved = started(client, preset=None, strategy=made["id"])
    assert saved.result["source_sha256"] == made["sha256"] and "draft" not in saved.result["manifest"]["spec"]["strategy"]
    assert task.checks_done.wait(600) and saved.checks_done.wait(600)
    from backtesting import history
    assert history.runs_by_source() == {made["sha256"]: 1, task.result["source_sha256"]: 1}
    assert history.last_runs()[made["id"]]["run_id"] == saved.id
    assert history.runs_by_ticker() == {"SHA:600519": 2}
    versions = client.get(f"/api/backtest/strategies/files/{made['id']}/versions").json()["items"]
    assert [item["sha256"] for item in versions] == [made["sha256"]]


LONG = """from backtesting.write import *


def position(bars):
    return (bars.close > sma(bars.close, 200)) * 1.0
"""
LONG_CLASS = """from backtesting.write import *


class Long(Strategy):
    name = "长均线"

    def on_bar(self):
        if self.data.close() > self.sma(200):
            if not self.get_position():
                self.buy(pct_cash=1.0)
        elif self.get_position():
            self.close_position()
"""


@pytest.mark.parametrize("code", [LONG, LONG_CLASS], ids=["a function", "a class"])
def test_an_average_longer_than_the_bars_read_before_the_start_gets_more_of_them(service, code):
    """Nothing in the parameters says 200 days: the first try finds it out, and the run is made once more with enough bars."""
    task = finished(service, {"ticker": "600519", "code": code, "period": "3y", "benchmark": "none", "save": False})
    result = task.result
    assert result["facts"]["warmup_bars"] >= 200 and "warmup_short" not in {item["code"] for item in result["caveats"]}
    assert result["series"]["window"] >= 200 and checks_of(task)["repeat"]["status"] == "ok"
    chosen = finished(service, {"ticker": "600519", "code": code, "period": "3y", "benchmark": "none", "save": False, "warmup": 60}).result
    assert chosen["facts"]["warmup_bars"] == 60 and "warmup_short" in {item["code"] for item in chosen["caveats"]}, "what the person chose stays"


def test_a_rule_runs_from_its_file_and_as_a_draft_and_says_when_its_conditions_held(client):
    rule = {**RULE, "name": "回调买入"}
    made = client.post("/api/backtest/strategies/files", json={"kind": "rule", "name": rule["name"], "rule": rule})
    assert made.status_code == 201, made.text
    saved = started(client, preset=None, strategy=made.json()["id"])
    draft = started(client, preset=None, rule=rule, file_id=made.json()["id"])
    for task in (saved, draft):
        assert task.checks_done.wait(600)
        result = task.result
        adds_up(result, "a rule")
        assert result["source"]["kind"] == "rule" and result["source"]["rule"]["name"] == rule["name"] and result["file_id"] == made.json()["id"]
        assert all(0 <= row["true_days"] <= row["days"] for row in result["conditions"])
        # Every condition in the order of the rule: the form puts the days beside each by its place.
        assert [row["label"].split("：")[0] for row in result["conditions"]] == [name for _, name, _ in conditions(normalize_spec(rule))]
        assert {item["id"]: item["status"] for item in result["trust"]["checks"]}["lookahead"] == "skipped"
    assert saved.result["core"] == draft.result["core"] and saved.result["source_sha256"] == draft.result["source_sha256"]


def test_no_free_place_for_own_code_is_said_as_such(service, monkeypatch):
    from backtesting import sandbox

    def busy(*args, **kwargs):
        raise sandbox.Busy("现在有 4 个策略在运行，请等一会儿再试")
    monkeypatch.setattr(sandbox, "run_job", busy)
    task = service.start(service.plan(parse_spec({"ticker": "600519", "code": GOOD, "period": "1y"})))
    assert task.done_event.wait(600) and task.status == "failed"
    assert task.error["status"] == 429 and "请等一会儿" in task.error["message"] and task.checks_done.is_set()
