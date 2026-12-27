"""The service of several stocks (portfolio/service.py) with its routes, page (page.py) and store (store.py): invented bars, no network."""
import json
import logging
import sqlite3
import threading
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.api import backtest, backtest_portfolios
from backend.language import HEADER, Answer, LanguageOfRequest
from backtesting.history.attempts import tried_lists
from backtesting.portfolio import compare, engine, methods, page, referee, service as portfolio_service, store, trust
from backtesting.portfolio.calendar import account_days, base_day, decision_days, next_decision, open_after
from backtesting.portfolio.plan import plan_of
from backtesting.portfolio.spec import parse
from backtesting.broker.cash_rates import cash_rate
from backtesting.index_line import IndexLine
from tests.backtesting.portfolio import cases
from tests.backtesting.shapes import differences
from tests.backtesting.test_english import chinese_in
from tests.backtesting.test_search import service  # noqa: F401  (fixtures)
from tests.backtesting.test_service import frames, loader, svc, wave  # noqa: F401  (fixtures)
from tests.backtesting.waiting import ended

BASE = "/api/backtest/portfolios"
EXAMPLES = json.loads((Path(__file__).resolve().parents[3] / "dashboard/frontend/tests/fixtures/backtestPortfolio.json").read_text("utf8"))
TOP = {"stocks": [{"ticker": "600519"}, {"ticker": "300750"}, {"ticker": "510300"}], "method": {"kind": "top", "count": 2, "lookback": 20}, "period": "1y",
       "costs": {"cost_model": "size"}}
EVEN = {**TOP, "method": {"kind": "fixed"}}


@pytest.fixture(autouse=True)
def three(frames, monkeypatch):  # noqa: F811
    """Three mainland stocks of the loader; 510300 is a fund, all in home money."""
    frames["SHE:300750"], frames["SHA:510300"] = wave(base=20.0, seed=5), wave(base=4.0, seed=6)
    monkeypatch.setattr(backtest_portfolios, "_SERVICE", None)
    store._memory.clear()


@pytest.fixture
def client(service, monkeypatch):  # noqa: F811
    monkeypatch.setattr(backtest, "SERVICE", service)
    app = FastAPI(default_response_class=Answer)
    app.add_middleware(LanguageOfRequest)
    app.include_router(backtest.router)
    return TestClient(app)


def begun(client, body=TOP):
    answer = client.post(f"{BASE}/runs", json=body)
    assert answer.status_code == 202, answer.text
    return backtest_portfolios.portfolios().task(answer.json()["id"])


def made(client, body=TOP):
    task = begun(client, body)
    assert ended(task) and task.status == "completed", task.error
    return client.get(f"{BASE}/runs/{task.id}").json()


# ---- the answers fit the contract ------------------------------------------------------------------------------------------------------------- #

def test_every_answer_has_the_shape_of_the_contract(client):
    look = client.post(f"{BASE}/preflight", json=TOP).json()
    assert look["ready"] and look["capital_auto"] and [row["state"] for row in look["stocks"]] == ["missing"] * 3 and look["first_decision"] is None
    assert look["notes"] == [{"id": "missing", "status": "unknown", "text": "行情还没下载，先不知道一手要多少钱。", "tickers": [], "fix": None}]
    found = made(client)
    asked = {**TOP, "stocks": [{"ticker": ticker} for ticker in ("SHA:600519", "SHE:300750", "SHA:510300")]}          # as it was sent, by whole tickers
    wanted = json.loads(json.dumps({**EXAMPLES["GET /portfolios/runs/{id}"], "request": asked}))
    wanted["result"]["now"]["weights"], wanted["result"]["fills"][0]["fees"] = {}, {}                                 # by stock, and by what a market takes
    assert found["request"] == asked and not differences(wanted, found)
    stored = {**TOP, "capital": 4000, "period": "custom", "start_date": "2025-11-17", "end_date": "2026-11-16"}
    look = client.post(f"{BASE}/preflight", json=stored).json()
    assert not differences(EXAMPLES["POST /portfolios/preflight"], look) and look["notes"][0]["fix"]["set"] == {"capital": None}
    assert [row["state"] for row in look["stocks"]] == ["ready"] * 3 and all(row["lot_money"] and row["lot_day"] for row in look["stocks"])
    assert {row["state"] for row in client.post(f"{BASE}/preflight", json=TOP).json()["stocks"]} == {"stale"}         # a session more by now: a run asks for it
    assert not differences(EXAMPLES["GET /portfolios/runs"], client.get(f"{BASE}/runs").json())
    shares = client.post(f"{BASE}/runs/{found['id']}/now", json={"held": {"600519": 300}, "money": 20_000})
    assert shares.status_code == 200 and not differences(EXAMPLES["POST /portfolios/runs/{id}/now  (answer)"], shares.json())
    assert client.delete(f"{BASE}/runs/{found['id']}").json() == {"id": found["id"], "deleted": True}
    assert client.get(f"{BASE}/runs/{found['id']}").status_code == 404 and client.get(f"{BASE}/runs").json() == {"runs": []}


def test_the_numbers_of_a_run_go_together(client):
    result = made(client, {**TOP, "costs": {"cost_model": "size", "cost_times": 2}})["result"]
    line, core = result["series"]["equity"], result["core"]["strategy"]
    assert line[0] == result["series"]["capital"] and core["total_return"] == pytest.approx(line[-1] / line[0] - 1, abs=2e-6)
    assert sum(row["earned"] for row in result["stocks"]) == pytest.approx(line[-1] - line[0], abs=0.02)
    assert sum(row["costs"] for row in result["stocks"]) == pytest.approx(result["costs"]["total"], abs=0.005) == sum(part["amount"] for part in result["costs"]["parts"])
    assert result["costs"]["parts"] == sorted(result["costs"]["parts"], key=lambda part: -part["amount"])
    assert result["title"] == "三只股票 · 涨得最多的 2 只 · 近 1 年" and result["now"]["next"] == "2026-11-30" and result["now"]["open_end"]
    settings = {row["key"]: row for row in result["settings"]}
    assert settings["cost_model"]["text"].endswith("两倍") and not settings["cost_model"]["default"] and settings["capital"]["default"] and settings["schedule"]["default"]
    assert {check["id"]: check["status"] for check in result["trust"]["checks"]}.items() >= {"books": "ok", "rules": "ok"}.items()
    for row in result["rebalances"]:
        assert row["done_on"] is None or row["done_on"] > row["date"]


@pytest.mark.parametrize("name, day", [("GET /portfolios/runs/{id}  (mainland)", "2024-06-28")])
def test_the_page_makes_the_example_of_the_contract(service, name, day):  # noqa: F811
    """The example that the pages are tested with was made by other code (ground-tools): all but the index, and what a real run has besides."""
    wanted = EXAMPLES[name]
    plan = plan_of(service, parse(wanted["request"]))
    stocks = cases.holdings([ticker[4:] for ticker in plan.tickers])
    base = base_day(stocks, plan.start)
    days = [at for at in account_days(stocks) if base <= at <= plan.end]
    there = dict(costs=plan.configs(), exchange_cost=plan.exchange_cost, capital=plan.capital)
    record = engine.run(stocks, plan.decide(decision_days(days, plan.schedule.every, open_after(stocks))), leave_small=plan.leave_small, start=base, end=days[-1],
                        rates=cases.RATES, **there)
    held = engine.hold(stocks, plan.weights, start=base, end=days[-1], rates=cases.RATES, **there)
    compared = compare.compare(record, held, stocks, parts=plan.weights, rate=lambda at: cash_rate("CNY", at), chooses=False)
    reports = [referee.check(record, stocks, cases.RATES, leave_small=plan.leave_small, method=plan.method, schedule=plan.schedule, **there),
               referee.check_hold(held, stocks, cases.RATES, parts=plan.weights, **there)]
    verdict = trust.build(core=compared.core, reports=reports, record=record, stocks=stocks, method=plan.method, schedule=plan.schedule, active=compared.active, sign="¥")
    result = page.build(plan, record, stocks, compared, verdict, created_at="", weights=plan.weights, next_day=next_decision(days[-1], "month", open_after(stocks)))
    for part in ("rebalances", "fills", "blocked", "costs", "drawdowns", "title", "home", "mixed"):
        assert json.loads(json.dumps(result[part])) == wanted["result"][part], part
    assert result["now"] == {**wanted["result"]["now"], "open_end": False} and result["now"]["next"] == day
    assert [{**row, "name": None, "note": None} for row in result["stocks"]] == [{**row, "name": None, "note": None} for row in wanted["result"]["stocks"]]
    assert [row["text"] for row in result["settings"]][:-1] == [row["text"] for row in wanted["result"]["settings"]][:-1]


# ---- the run is the account of the engine ------------------------------------------------------------------------------------------------------- #

def test_the_last_evening_is_asked_whatever_day_it_is(client):
    """2026-11-16 is no last session of a month: the method decides nothing, and the page shows what it would have."""
    result = made(client)["result"]
    assert result["now"]["day"] == "2026-11-16" and result["rebalances"][-1]["date"] == "2026-10-30"
    weights = result["now"]["weights"]
    assert set(weights) <= {"SHA:600519", "SHE:300750", "SHA:510300"} and all(part == 0.5 for part in weights.values())
    even = made(client, {**EVEN, "schedule": {"every": "day", "band": 0.05}})["result"]
    assert even["now"]["weights"] == {ticker: pytest.approx(1 / 3) for ticker in ("SHA:600519", "SHE:300750", "SHA:510300")}
    assert "leave_small" not in {row["key"] for row in even["settings"]}


def test_a_method_never_sees_a_later_day(client, frames):  # noqa: F811
    """Other prices after an evening change nothing that was decided and traded until then."""
    whole = made(client)["result"]
    for frame in frames.values():
        frame.loc["2026-08-01":, ["open", "high", "low", "close"]] *= 1.5
    other = made(client, {**TOP, "period": "custom", "start_date": "2025-11-17", "end_date": "2026-07-31"})["result"]
    assert [fill for fill in whole["fills"] if fill["date"] <= "2026-07-31"] == other["fills"]


def test_tries_on_the_same_list_are_counted(client):
    made(client)
    second = made(client, {**TOP, "method": {"kind": "top", "count": 1, "lookback": 20}})["result"]
    first, last = second["series"]["dates"][1], second["series"]["dates"][-1]
    assert tried_lists(["SHA:510300", "SHA:600519", "SHE:300750"], first, last).count == 2


# ---- what goes wrong ------------------------------------------------------------------------------------------------------------------------------ #

def test_a_stock_without_prices_is_named_and_can_be_taken_off(client, frames):  # noqa: F811
    del frames["SHE:300750"]
    task = begun(client)
    assert ended(task) and task.status == "failed"
    error = client.get(f"{BASE}/runs/{task.id}").json()["error"]
    assert error["code"] == "data" and error["tickers"] == ["SHE:300750"] and error["message"].endswith(" 的行情没有拿到。") and error["fix"] is None
    assert [row["status"] for row in client.get(f"{BASE}/runs").json()["runs"]] == ["failed"] and store.items() == []


def test_a_program_error_is_said_without_its_text(client, monkeypatch, caplog):
    monkeypatch.setattr(engine, "hold", lambda *_, **__: 1 / 0)
    task = begun(client)
    assert ended(task)
    assert task.error == {"status": 500, "message": "回测内部错误，详情见服务端日志", "code": "internal", "tickers": [], "fix": None} and "ZeroDivisionError" in caplog.text


def test_a_result_that_cannot_be_kept_is_still_a_result(client, monkeypatch):
    def full(*_, **__):
        raise sqlite3.OperationalError("database or disk is full")
    monkeypatch.setattr(store, "keep", full)
    result = made(client)["result"]
    assert result["notes"][-1]["id"] == "not_kept" and result["notes"][-1]["text"].endswith("程序重启后就没有了。")


def test_a_second_program_that_breaks_is_a_doubt(client, monkeypatch):
    monkeypatch.setattr(referee, "check", lambda *_, **__: 1 / 0)
    checks = {check["id"]: check for check in made(client)["result"]["trust"]["checks"]}
    assert checks["books"]["status"] != "ok" and checks["rules"]["status"] != "ok"


@pytest.mark.parametrize("body, status", [([], 422), ({"stocks": []}, 422), ("{", 400)])
def test_a_body_that_is_none_is_refused(client, body, status):
    for path in ("runs", "preflight"):
        answer = client.post(f"{BASE}/{path}", content=body if isinstance(body, str) else json.dumps(body), headers={"content-type": "application/json"})
        assert answer.status_code in (status, 422) and answer.json()["detail"]


# ---- stopping, and others at the same time ------------------------------------------------------------------------------------------------------------ #

@pytest.fixture
def gate(service, monkeypatch):  # noqa: F811
    """Every download waits until the gate is opened."""
    opened, reached = threading.Event(), threading.Event()
    source = service.loader_factory(None)
    asked = source.get_daily

    def waits(*args, **kwargs):
        reached.set()
        assert opened.wait(60)
        return asked(*args, **kwargs)
    monkeypatch.setattr(source, "get_daily", waits)
    yield reached, opened
    opened.set()


def test_a_stop_takes_effect_at_once(client, gate):
    reached, opened = gate
    task = begun(client)
    assert reached.wait(60)
    running = client.get(f"{BASE}/runs/{task.id}").json()
    assert running["status"] == "running" and running["stage_text"] == "正在下载行情：第 1 只，一共 3 只" and running["progress"] == {"done": 0, "total": 3}
    assert client.delete(f"{BASE}/runs/{task.id}").status_code == 409 and client.post(f"{BASE}/runs/{task.id}/now", json={"held": {}}).status_code == 409
    stopped = client.post(f"{BASE}/runs/{task.id}/cancel").json()                                                    # while the download is still waiting
    assert stopped["status"] == "cancelled" and stopped["stage_text"] is None and stopped["result"] is None and stopped["error"] is None
    assert client.post(f"{BASE}/runs/{task.id}/cancel").status_code == 409
    opened.set()
    for thread in [thread for thread in threading.enumerate() if thread.name == f"portfolio-{task.id}"]:
        thread.join(60)
    assert client.get(f"{BASE}/runs/{task.id}").json() == stopped and store.items() == []


def test_runs_of_both_kinds_share_the_places_and_not_the_routes(client, service, gate):  # noqa: F811
    _, opened = gate
    many = [begun(client) for _ in range(service.registry.max_active - 1)]
    one = client.post("/api/backtest/runs", json={"ticker": "600519", "preset": "ma_trend", "period": "1y"}).json()["run_id"]
    assert client.post(f"{BASE}/runs", json=TOP).status_code == 429
    for path in (f"/api/backtest/runs/{many[0].id}", f"{BASE}/runs/{one}"):
        assert client.get(path).status_code == 404
    assert client.post(f"/api/backtest/runs/{many[0].id}/cancel").status_code == 404 and client.post(f"{BASE}/runs/{one}/cancel").status_code == 404
    opened.set()
    single = service.registry.get(one)
    assert ended(single) and single.status == "completed" and all(ended(task) and task.status == "completed" for task in many)
    alone = service.registry.get(client.post("/api/backtest/runs", json={"ticker": "600519", "preset": "ma_trend", "period": "1y"}).json()["run_id"])
    assert ended(alone) and alone.result["core"] == single.result["core"]
    assert many[0].result["series"] == many[1].result["series"] and many[0].id not in {row.get("run_id") for row in client.get("/api/backtest/runs").json().get("items", [])}


# ---- keeping -------------------------------------------------------------------------------------------------------------------------------------------- #

def test_a_restart_keeps_the_runs(client, service):  # noqa: F811
    before = made(client)
    listed, shares = client.get(f"{BASE}/runs").json(), {"held": {"600519": 200}, "money": 1000}
    now = client.post(f"{BASE}/runs/{before['id']}/now", json=shares).json()
    service.registry.clear()
    backtest_portfolios._SERVICE = None
    assert client.get(f"{BASE}/runs/{before['id']}").json() == before and client.get(f"{BASE}/runs").json() == listed
    assert client.post(f"{BASE}/runs/{before['id']}/now", json=shares).json() == now
    assert client.delete(f"{BASE}/runs/{before['id']}").status_code == 200 and client.get(f"{BASE}/runs/{before['id']}").status_code == 404
    assert client.delete(f"{BASE}/runs/{before['id']}").status_code == 404


def test_only_the_last_are_kept(svc, monkeypatch):  # noqa: F811
    monkeypatch.setattr(store, "KEPT", 3)
    for number in range(5):
        store.keep(f"run{number}", f"2026-11-17T10:00:0{number}+08:00", item={"id": f"run{number}"}, result={}, request={}, made={})
    assert [row["id"] for row in store.items()] == ["run4", "run3", "run2"] and store.read("run1") is None


def test_what_somebody_holds_is_nowhere_afterwards(client, tmp_path, caplog):
    caplog.set_level(logging.DEBUG)
    found = made(client)
    before = {path: path.stat().st_mtime_ns for path in (tmp_path / "bt").rglob("*") if path.is_file()}
    held, money = 7_351_900, 918_273_645
    for body in ({"held": {"600519": held}, "money": money}, {"held": {"600519": held + 0.5}, "money": money}, {"held": {"600519": held}, "money": -money}):
        answer = client.post(f"{BASE}/runs/{found['id']}/now", json=body)
        if answer.status_code != 200:
            assert str(held) not in answer.text and str(money) not in answer.text
    task = backtest_portfolios.portfolios().task(found["id"])
    kept = json.dumps([task.snapshot(), task.made, store.read(found["id"])], default=str) + caplog.text
    files = [path for path in tmp_path.rglob("*") if path.is_file()]
    for number in (held, money):
        assert str(number) not in kept and f"{number:,}" not in kept
        assert not any(str(number).encode() in path.read_bytes() for path in files)
    assert {path: path.stat().st_mtime_ns for path in before} == before


# ---- the demo and the languages ------------------------------------------------------------------------------------------------------------------------- #

DEMO = {"stocks": [{"ticker": ticker} for ticker in ("SHA:DEMO1", "SHA:DEMO2", "HKG:09999")], "method": {"kind": "above", "days": 60}, "period": "1y"}


@pytest.fixture
def demo(service, monkeypatch, tmp_path):  # noqa: F811
    from core.demo_seed import write_fake_quotes
    from core.market.runtime import set_market_runtime
    (tmp_path / "portfolio").mkdir()
    names = {"SHA:DEMO1": "示例甲", "SHA:DEMO2": "示例乙", "HKG:09999": "示例丙"}
    write_fake_quotes(tmp_path / "portfolio", {"date": "2026-08-28", "groups": {"A": {"positions": [
        {"name": name, "ticker": ticker, "quantity": 1000, "cost_price": 50} for ticker, name in names.items()]}}}, dict.fromkeys(names, 60.0), {"CNY": 1, "HKD": 0.9})
    monkeypatch.setenv("PORTFOLIO_DIR", str(tmp_path / "portfolio"))
    monkeypatch.setenv("TRACKER_DEMO_MODE", "1")
    monkeypatch.setattr(service, "loader_factory", None)
    set_market_runtime(None)
    yield
    set_market_runtime(None)


def test_the_demo_runs_on_invented_prices_and_keeps_no_file(client, demo, tmp_path):
    found = made(client, DEMO)
    assert found["result"]["core"]["index"] is None and any("演示模式没有指数行情" in note["text"] for note in found["result"]["notes"]) and found["result"]["mixed"]
    assert [row["id"] for row in client.get(f"{BASE}/runs").json()["runs"]] == [found["id"]] and not list(tmp_path.rglob("*.db"))
    assert client.post(f"{BASE}/runs", json={**DEMO, "stocks": [{"ticker": "SHA:601988"}, DEMO["stocks"][0]]}).status_code == 403
    look = client.post(f"{BASE}/preflight", json=DEMO).json()
    assert look["ready"] and [(row["name"], row["state"]) for row in look["stocks"]] == [("示例甲", "ready"), ("示例乙", "ready"), ("示例丙", "ready")]
    now = client.post(f"{BASE}/runs/{found['id']}/now", json={"held": {"SHA:DEMO1": 100}, "money": 50_000}).json()
    assert now["total"] > 50_000 and not now["newer_bars"]


def test_every_answer_is_there_in_english(client, monkeypatch):
    english = {HEADER: "en"}
    found = made(client)
    names = {row["name"] for row in found["result"]["stocks"]}
    for answer in (client.get(f"{BASE}/runs/{found['id']}", headers=english), client.get(f"{BASE}/runs", headers=english),
                   client.post(f"{BASE}/preflight", json={**TOP, "capital": 4000}, headers=english),
                   client.post(f"{BASE}/runs/{found['id']}/now", json={"held": {"600519": 100, "AAPL": 3}, "money": 9}, headers=english),
                   client.post(f"{BASE}/runs", json={**TOP, "schedule": {"every": "day"}}, headers=english), client.get(f"{BASE}/runs/none", headers=english)):
        text = answer.text
        for name in names:
            text = text.replace(name, "NAME")
        assert not chinese_in(json.loads(text))
