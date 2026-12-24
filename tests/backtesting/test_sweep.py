"""Parameter search: the train / out-of-sample split, picking on the training part only, limits and the API (offline)."""
import sys
import threading
from dataclasses import replace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

import backtesting.presets as real_presets
from backtesting import engine as engine_module
from backtesting import service as service_module
from backtesting import sweep as sweep_module
from backtesting.data.store import DataStore
from backtesting.service import RunTask, UserError, parse_spec
from backtesting.sweep import SweepService, parse_sweep, plan_sweep, summarise, verdict
from tests.backtesting.test_service import frames, loader, svc, wave  # noqa: F401  (fixtures)


@pytest.fixture
def service(svc, monkeypatch):
    monkeypatch.setitem(sys.modules, "backtesting.presets", real_presets)
    return svc


def body(**extra):
    return {"tickers": ["600519"], "preset": "ma_trend", "grid": {"period": [10, 20, 60, 120]}, "period": "3y", **extra}


def execute(service, **extra):
    plan = plan_sweep(service, parse_sweep(body(**extra)))
    return plan, SweepService(service).execute(plan, RunTask(plan.sweep_id, "sweep"))


def test_the_two_parts_are_consecutive_and_every_figure_is_that_of_a_plain_backtest(service):
    _, result = execute(service)
    item = result["tickers"][0]
    train, test = item["train"], item["test"]

    whole = service.execute(service.plan(parse_spec({"ticker": "600519", "preset": "buy_and_hold", "save": False})))[0]
    days = [row["date"] for row in whole["equity"]]
    assert train["start"] == days[0] and test["end"] == days[-1]
    assert days.index(test["start"]) == days.index(train["end"]) + 1
    assert train["bars"] == int(len(days) * 0.7) and train["bars"] + test["bars"] == len(days)

    row = next(row for row in item["rows"] if row["params"] == {"period": 60})
    for part, span in (("train", train), ("test", test)):
        plan = service.plan(parse_spec({"ticker": "600519", "preset": "ma_trend", "params": {"period": 60}, "period": "custom",
                                        "start_date": span["start"], "end_date": span["end"], "warmup": item["warmup"], "save": False}))
        alone = service.execute(plan)[0]
        assert row[part]["total_return"] == alone["facts"]["total_return"]
        assert row[part]["closed_trades"] == alone["facts"]["closed_trades"]
        assert span["hold_return"] == alone["facts"]["same_stock_return"]


def test_out_of_sample_bars_never_change_what_is_picked(service, frames, tmp_path, monkeypatch):
    _, before = execute(service)
    item = before["tickers"][0]
    changed = frames["SHA:600519"].copy()
    later = changed.index >= item["test"]["start"]
    prices = ["open", "high", "low", "close"]
    changed.loc[later, prices] = (changed.loc[later, prices].mul([1 - 0.002 * n for n in range(later.sum())], axis=0)).round(2)
    frames["SHA:600519"] = changed
    monkeypatch.setattr(engine_module, "DataStore", lambda: DataStore(str(tmp_path / "fresh.sqlite")))    # an empty cache

    _, after = execute(service)
    again = after["tickers"][0]
    assert [row["params"] for row in again["rows"]] == [row["params"] for row in item["rows"]]
    assert [row["train"] for row in again["rows"]] == [row["train"] for row in item["rows"]]
    assert [row["test"] for row in again["rows"]] != [row["test"] for row in item["rows"]]


def test_bars_are_downloaded_once_per_instrument_and_nothing_is_saved(service, loader):
    _, result = execute(service, tickers=["600519", "0700.HK", "SHA:600519"])
    assert [item["ticker"] for item in result["tickers"]] == ["SHA:600519", "HKG:00700"]     # the same stock once
    assert sorted(call[0] for call in loader.calls) == ["HKG:00700", "SHA:600519"]
    assert service.history_factory().get_stats()["total_runs"] == 0


def test_one_instrument_without_bars_leaves_the_others(service):
    _, result = execute(service, tickers=["600519", "000001"])
    good, bad = result["tickers"]
    assert good["error"] is None and good["rows"]
    assert "没有取到行情" in bad["error"] and "rows" not in bad


def test_a_lot_dearer_than_the_capital_says_so_instead_of_zero_returns(service):
    _, result = execute(service, capital=1000)
    assert "买不进" in result["tickers"][0]["error"] and "请调大本金" in result["tickers"][0]["error"]


def test_too_short_a_history_is_refused_per_instrument(service, frames):
    frames["SHA:600519"] = wave(start="2026-06-01")
    _, result = execute(service, period="1y")
    assert "请选更长的区间" in result["tickers"][0]["error"]


def test_holding_the_stock_is_simulated_once_per_part_whatever_the_number_of_combinations(service, monkeypatch):
    calls = []
    simulate = service_module.same_stock_benchmark

    def counting(engine, plan, bars):
        calls.append((plan.symbol.ticker, plan.start, plan.end))
        return simulate(engine, plan, bars)

    monkeypatch.setattr(service_module, "same_stock_benchmark", counting)
    _, result = execute(service, tickers=["600519", "0700.HK"])
    expected = []
    for item in result["tickers"]:
        train, test = item["train"], item["test"]
        # The run over the whole range finds the days to split; then one simulation per part, not one per run.
        expected += [(item["ticker"], train["start"], train["end"]), (item["ticker"], test["start"], test["end"])]
    assert len(result["tickers"][0]["rows"]) == 4 and len(calls) == 6
    assert [call for call in calls if call in expected] == expected


def test_sharing_the_hold_simulation_changes_no_figure_and_never_reaches_another_run(service):
    def plan(period, holds=None, capital=100_000):
        made = service.plan(parse_spec({"ticker": "600519", "preset": "ma_trend", "params": {"period": period}, "warmup": 60,
                                        "capital": capital, "save": False}))
        return replace(made, holds=holds)

    def comparable(value):
        """Without what differs between two runs of the same specification: ids and the time of the run."""
        if isinstance(value, dict):
            return {key: comparable(item) for key, item in value.items() if key not in ("run_id", "order_id", "created_at")}
        return [comparable(item) for item in value] if isinstance(value, list) else value

    service.execute(plan(20))              # downloads the bars: the runs below read the same cache
    holds = {}
    alone, shared = service.execute(plan(20))[0], service.execute(plan(20, holds))[0]
    assert comparable(shared) == comparable(alone) and len(holds) == 1
    assert service.plan(parse_spec({"ticker": "600519", "preset": "ma_trend"})).holds is None      # opt-in
    # The second method reads the first one's simulation, and gets a copy it cannot spoil for the third.
    other = service.execute(plan(30, holds))[0]
    assert len(holds) == 1 and other["facts"]["same_stock_return"] == alone["facts"]["same_stock_return"]
    other["benchmark"]["same_stock"]["curve"].clear()
    assert comparable(service.execute(plan(20, holds))[0]) == comparable(alone)
    # Anything the simulation is computed from makes it another one.
    service.execute(plan(20, holds, capital=200_000))
    assert len(holds) == 2


def test_the_result_repeats_what_was_asked_for(service):
    _, result = execute(service, grid={"period": [10, 20, 20]}, train_ratio=0.6)
    assert result["grid"] == {"period": [10, 20, 20]} and result["params"] == {}
    assert (result["period"], result["start_date"], result["end_date"]) == ("3y", None, None)
    assert result["train_ratio"] == 0.6 and result["capital"] is None and result["grid_keys"] == ["period"]


def figures(sharpe, total, fills=20, closed=10):
    return {"sharpe_ratio": sharpe, "total_return": total, "calmar_ratio": None, "fills": fills, "closed_trades": closed}


def test_ranking_uses_the_training_part_and_puts_undefined_figures_last():
    rows = [{"params": {"period": n}, "train": figures(*a), "test": figures(*b)} for n, a, b in (
        (1, (None, 0.9), (3.0, 0.5)), (2, (0.5, 0.1), (0.1, 0.0)), (3, (1.5, 0.2), (-1.0, -0.2)), (4, (0.2, 0.0), (2.0, 0.3)))]
    out = summarise(rows, {}, {"hold_return": 0.1}, "sharpe_ratio")
    assert [row["params"]["period"] for row in out["rows"]] == [3, 2, 4, 1]
    assert out["rows"][0]["test_rank"] == 4 and out["verdict"]["code"] == "unstable"
    for row in rows:
        row["train"]["sharpe_ratio"] = None
    out = summarise(rows, {}, {"hold_return": 0.1}, "sharpe_ratio")
    assert out["metric_used"] == "total_return" and out["rows"][0]["params"]["period"] == 1


@pytest.mark.parametrize("total,hold,rank,count,fills,closed,code", [
    (0.2, 0.1, 1, 4, 10, 5, "ahead"), (0.1, 0.1, 1, 4, 10, 5, "behind"), (0.2, 0.1, 3, 4, 10, 5, "unstable"),
    (0.2, 0.1, 2, 2, 10, 5, "ahead"), (0.0, 0.1, 1, 4, 0, 0, "no_trades"), (0.2, None, 1, 4, 10, 5, "unknown"),
    # Fewer than 5 closed trades: neither ahead, behind nor unstable, whatever the figures say.
    (0.2, 0.1, 1, 4, 8, 4, "few_trades"), (0.2, 0.1, 1, 4, 2, 1, "few_trades"), (9.9, 0.1, 1, 1, 1, 0, "few_trades"),
    (0.0, 0.1, 1, 4, 2, 1, "few_trades"), (0.2, 0.1, 4, 4, 2, 1, "few_trades")])
def test_verdict(total, hold, rank, count, fills, closed, code):
    said = verdict({"test": figures(1.0, total, fills, closed)}, hold, rank, count)
    assert said["code"] == code and said["closed_trades"] == closed
    if code == "few_trades":
        assert (f"只完成 {closed} 笔交易" if closed else "没有一笔完整交易") in said["text"] and "跑赢" not in said["text"]


def test_a_combination_that_never_traded_is_not_picked_over_one_that_lost():
    idle, lost, lost_more = figures(None, 0.0, 0, 0), figures(-0.4, -0.05), figures(-0.9, -0.12)
    rows = [{"params": {"n": n}, "train": dict(train), "test": figures(0.3, 0.05)} for n, train in enumerate((idle, lost_more, lost))]
    for metric in ("sharpe_ratio", "total_return"):
        out = summarise(rows, {}, {"hold_return": 0.1}, metric)
        assert [row["params"]["n"] for row in out["rows"]] == [2, 1, 0], metric
        assert out["verdict"]["code"] == "behind" and "训练期" not in out["verdict"]["text"]
    # Nothing traded: the first row is no pick, whatever it did later.
    out = summarise([{"params": {"n": n}, "train": dict(idle), "test": figures(2.0, 0.5)} for n in range(3)], {}, {"hold_return": 0.1}, "sharpe_ratio")
    assert out["verdict"]["code"] == "unknown" and out["verdict"]["text"].startswith("训练期没有一组参数交易过，挑不出参数")


@pytest.mark.parametrize("closed, told", [(0, True), (4, True), (5, False)])
def test_a_pick_that_rests_on_a_few_training_trades_says_so(closed, told):
    rows = [{"params": {"n": 1}, "train": figures(2.0, 0.3, 8, closed), "test": figures(1.0, 0.2)}]
    verdict_ = summarise(rows, {}, {"hold_return": 0.1}, "sharpe_ratio")["verdict"]
    assert verdict_["code"] == "ahead" and (f"训练期只完成 {closed} 笔交易" in verdict_["text"]) is told


def test_a_pick_with_one_closed_trade_out_of_sample_is_never_called_ahead(service, frames):
    _, result = execute(service, grid={"period": [120, 150]}, period="1y", train_ratio=0.75)
    item = result["tickers"][0]
    assert item["rows"][0]["test"]["fills"] and item["rows"][0]["test"]["closed_trades"] < 5
    assert item["verdict"]["code"] == "few_trades"
    assert item["verdict"]["closed_trades"] == item["rows"][0]["test"]["closed_trades"]


@pytest.mark.parametrize("extra,text", [
    ({"grid": {"period": list(range(2, 100))}}, "最多 60 组"),
    ({"grid": {"period": list(range(2, 52))}, "tickers": ["600519", "000001", "600036"]}, "最多 240 次"),
    ({"tickers": [f"60000{n}" for n in range(7)]}, "最多比较 6 个"),
    ({"tickers": [" "]}, "至少填写一个标的"), ({"tickers": ["IDX:000300"]}, "是指数"),
    ({"grid": {"speed": [1]}}, "没有参数 speed"), ({"grid": {"period": []}}, "至少要有一个候选值"),
    ({"grid": {"period": [1]}}, "均线天数"), ({"preset": "stop_target", "grid": {}}, "不适合做参数搜索"),
    ({"preset": "nope", "grid": {}}, "没有这个方法"), ({"train_ratio": 0.95}, ""), ({"unknown": 1}, "不认识的字段")])
def test_requests_that_make_no_sense_are_refused(service, extra, text):
    with pytest.raises(UserError) as excinfo:
        plan_sweep(service, parse_sweep(body(**extra)))
    assert excinfo.value.status == 422 and text in excinfo.value.message


def test_contradicting_combinations_are_skipped_and_counted(service):
    plan = plan_sweep(service, parse_sweep(body(preset="rsi_rebound", grid={"buy_below": [30, 50], "sell_above": [50, 70]})))
    assert plan.skipped == 1 and len(plan.combos) == 3
    assert plan.combos[0] == {"buy_below": 30, "sell_above": 50, "max_hold_days": 20, "stop_pct": 8}


def test_cancelling_ends_the_sweep_and_frees_the_slot(service, monkeypatch):
    sweeps, entered, go = SweepService(service), threading.Event(), threading.Event()
    execute_run = service.execute

    def slow(plan, task=None):
        entered.set()
        assert go.wait(20)
        return execute_run(plan, task)

    monkeypatch.setattr(service, "execute", slow)
    task = sweeps.start(plan_sweep(service, parse_sweep(body())))
    assert entered.wait(20)
    with pytest.raises(UserError) as excinfo:
        sweeps.start(plan_sweep(service, parse_sweep(body())))
    assert excinfo.value.status == 429
    sweeps.registry.cancel(task.id)
    go.set()
    assert task.done_event.wait(20) and task.status == "cancelled" and task.result is None
    assert sweeps.registry.active() == 0


def test_api_starts_polls_and_answers_404_for_an_unknown_sweep(service, monkeypatch):
    from backend.api import backtest
    monkeypatch.setattr(backtest, "SERVICE", service)
    monkeypatch.setattr(backtest, "SWEEPS", SweepService(service))
    app = FastAPI()
    app.include_router(backtest.router)
    client = TestClient(app)

    started = client.post("/api/backtest/sweeps", json=body())
    assert started.status_code == 202 and started.json()["runs"] == 9
    sweep_id = started.json()["sweep_id"]
    assert backtest.SWEEPS.registry.get(sweep_id).done_event.wait(60)
    answer = client.get(f"/api/backtest/sweeps/{sweep_id}").json()
    assert answer["status"] == "completed" and answer["progress"] == 1.0
    assert len(answer["result"]["tickers"][0]["rows"]) == 4

    assert client.get("/api/backtest/sweeps/nope").status_code == 404
    assert client.post("/api/backtest/sweeps/nope/cancel").status_code == 404
    assert client.post("/api/backtest/sweeps", json=body(tickers=[])).status_code == 422
    assert sweep_module.MAX_RUNS == 240


@pytest.mark.parametrize("broken, shown", [("provider", "下载失败 (数据源连接失败)"), ("engine", "内部错误，详情见服务端日志")])
def test_neither_a_run_nor_a_sweep_repeats_what_an_exception_said(service, loader, monkeypatch, broken, shown):
    from backend.api import backtest

    class ProxyFailure(ConnectionError):
        pass

    def fail(*_, **__):
        raise ProxyFailure("HTTPSConnectionPool(host='proxy.internal', port=7890): refused")

    monkeypatch.setattr(*((loader, "get_daily") if broken == "provider" else (engine_module.BacktestEngine, "run")), fail)
    monkeypatch.setattr(backtest, "SERVICE", service)
    monkeypatch.setattr(backtest, "SWEEPS", SweepService(service))
    app = FastAPI()
    app.include_router(backtest.router)
    client = TestClient(app)
    for path, asked, registry in (("runs", {"ticker": "600519", "preset": "ma_trend", "save": False}, service.registry),
                                  ("sweeps", body(), backtest.SWEEPS.registry)):
        started = client.post(f"/api/backtest/{path}", json=asked).json()
        key = started.get("run_id") or started["sweep_id"]
        assert registry.get(key).done_event.wait(60)
        answer = client.get(f"/api/backtest/{path}/{key}").text
        assert shown in answer, (path, answer[:400])
        assert "proxy.internal" not in answer and "ProxyFailure" not in answer, path
