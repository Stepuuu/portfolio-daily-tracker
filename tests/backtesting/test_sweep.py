"""Parameter search: the train / out-of-sample split, picking on the training part only, limits and the API (offline)."""
import sys
import threading

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

import backtesting.presets as real_presets
from backtesting import engine as engine_module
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


def execute(service, processes=0, **extra):
    """In this process, unless ``processes`` says otherwise."""
    plan = plan_sweep(service, parse_sweep(body(**extra)))
    return plan, SweepService(service, processes=processes).execute(plan, RunTask(plan.sweep_id, "sweep"))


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
    assert sorted(call[0] for call in loader.calls if not call[0].startswith("IDX:")) == ["HKG:00700", "SHA:600519"]       # indices: beside the best run
    assert service.history_factory().get_stats()["total_runs"] == 0


def test_one_instrument_without_bars_leaves_the_others(service):
    _, result = execute(service, tickers=["600519", "000001"])
    good, bad = result["tickers"]
    assert good["error"] is None and good["rows"]
    assert "没有取到行情" in bad["error"] and "rows" not in bad


def test_a_lot_dearer_than_the_capital_says_so_instead_of_zero_returns(service):
    _, result = execute(service, capital=1000)
    assert result["tickers"][0]["error"] == "本金 ¥1,000 买不起一手" and "买不进" in result["tickers"][0]["note"] and result["tickers"][0]["fix"]["set"]["capital"] > 1000


def test_too_short_a_history_is_refused_per_instrument(service, frames):
    frames["SHA:600519"] = wave(start="2026-06-01")
    _, result = execute(service, period="1y")
    assert "请选更长的区间" in result["tickers"][0]["error"]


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
    # A search without daily returns cannot tell luck from skill: "unknown" where it said "ahead" (test_sweep_verdict.py has the rest).
    (0.2, 0.1, 1, 4, 10, 5, "unknown"), (0.1, 0.1, 1, 4, 10, 5, "behind"), (0.2, 0.1, 3, 4, 10, 5, "unstable"),
    (0.2, 0.1, 2, 2, 10, 5, "unknown"), (0.0, 0.1, 1, 4, 0, 0, "no_trades"), (0.2, None, 1, 4, 10, 5, "unknown"),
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
    assert verdict_["code"] == "unknown" and (f"训练期只完成 {closed} 笔交易" in verdict_["text"]) is told


def test_a_pick_with_one_closed_trade_out_of_sample_is_never_called_ahead(service, frames):
    _, result = execute(service, grid={"period": [120, 150]}, period="1y", train_ratio=0.75)
    item = result["tickers"][0]
    assert item["rows"][0]["test"]["fills"] and item["rows"][0]["test"]["closed_trades"] < 5
    assert item["verdict"]["code"] == "few_trades"
    assert item["verdict"]["closed_trades"] == item["rows"][0]["test"]["closed_trades"]


@pytest.mark.parametrize("extra,text", [
    ({"grid": {"period": list(range(2, 100))}}, "最多 60 组"),
    ({"grid": {"period": list(range(2, 52))}, "tickers": ["600519", "000001", "600036"]}, "最多 240 次"),
    ({"tickers": [f"60000{n}" for n in range(7)]}, "最多比较 6 只"),
    ({"tickers": [" "]}, "至少选一只股票"), ({"tickers": ["IDX:000300"]}, "是指数"),
    ({"grid": {"speed": [1]}}, "没有参数 speed"), ({"grid": {"period": []}}, "至少要有一个候选值"),
    ({"grid": {"period": [1]}}, "均线天数"), ({"preset": "stop_target", "grid": {"stop_pct": [5, 8]}}, "没有东西可找"),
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
    sweeps, entered, go = SweepService(service, processes=0), threading.Event(), threading.Event()
    load = service.load_market

    def slow(plan, **more):
        entered.set()
        assert go.wait(20)
        return load(plan, **more)

    monkeypatch.setattr(service, "load_market", slow)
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
    from backend.api import backtest, backtest_sweeps
    monkeypatch.setattr(backtest, "SERVICE", service)
    app = FastAPI()
    app.include_router(backtest.router)
    client = TestClient(app)

    started = client.post("/api/backtest/sweeps", json=body())
    assert started.status_code == 202 and started.json()["runs"] == 8
    sweep_id = started.json()["sweep_id"]
    assert backtest_sweeps.searches().registry.get(sweep_id).done_event.wait(60)
    answer = client.get(f"/api/backtest/sweeps/{sweep_id}").json()
    assert answer["status"] == "completed" and answer["progress"] == 1.0
    assert len(answer["result"]["tickers"][0]["rows"]) == 4

    assert client.get("/api/backtest/sweeps/nope").status_code == 404
    assert client.post("/api/backtest/sweeps/nope/cancel").status_code == 404
    assert client.post("/api/backtest/sweeps", json=body(tickers=[])).status_code == 422
    assert sweep_module.MAX_RUNS == 240


@pytest.mark.parametrize("broken, shown", [("provider", "下载失败（数据源连接失败）"), ("engine", "内部错误，详情见服务端日志")])
def test_neither_a_run_nor_a_sweep_repeats_what_an_exception_said(service, loader, monkeypatch, broken, shown):
    from backend.api import backtest, backtest_sweeps

    class ProxyFailure(ConnectionError):
        pass

    def fail(*_, **__):
        raise ProxyFailure("HTTPSConnectionPool(host='proxy.internal', port=7890): refused")

    monkeypatch.setattr(*((loader, "get_daily") if broken == "provider" else (engine_module.BacktestEngine, "run")), fail)
    monkeypatch.setattr(backtest, "SERVICE", service)
    app = FastAPI()
    app.include_router(backtest.router)
    client = TestClient(app)
    for path, asked, registry in (("runs", {"ticker": "600519", "preset": "ma_trend", "save": False}, service.registry),
                                  ("sweeps", body(), backtest_sweeps.searches().registry)):
        started = client.post(f"/api/backtest/{path}", json=asked).json()
        key = started.get("run_id") or started["sweep_id"]
        assert registry.get(key).done_event.wait(60)
        answer = client.get(f"/api/backtest/{path}/{key}").text
        assert shown in answer, (path, answer[:400])
        assert "proxy.internal" not in answer and "ProxyFailure" not in answer, path
