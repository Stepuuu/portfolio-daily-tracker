"""The cost model "size" through the service: the request, the reruns, the words, searches, saved runs, the export."""
import csv
import io
import json
import sys

import numpy as np
import pandas as pd
import pytest

import backtesting.presets as real_presets
from backtesting import checks as run_checks, export
from backtesting.run_costs import make_broker_config
from backtesting.run_plan import account_key, record_key
from backtesting.service import UserError, parse_spec
from backtesting.sweep import SweepService, parse_sweep, plan_sweep
from core.texts import english
from tests.backtesting.test_service import FakeLoader, svc, wave  # noqa: F401
from tests.backtesting.test_search import CODE

SIZE = {"cost_model": "size"}


@pytest.fixture
def frames():
    """A stock of which 1.5 million a day are traded: a hundred thousand is a large order there."""
    thin = wave(start="2015-06-01", base=20.0)
    thin["volume"], thin["amount"] = 60_000.0, thin["close"] * 60_000
    return {"SHA:600519": thin, "IDX:000300": wave(base=3800.0, seed=2, start="2015-06-01"), "HKG:00700": wave(base=300.0, seed=3, start="2015-06-01")}


def rough():
    """A swing that pays, and enough noise for a method of five days to trade hundreds of times."""
    dates, dice = pd.bdate_range("2015-06-01", "2026-11-16"), np.random.default_rng(1)
    close = 20 * (1 + 0.1 * np.sin(np.arange(len(dates)) / 25.0)) * np.exp(np.cumsum(dice.normal(0, 0.008, len(dates))))
    frame = pd.DataFrame({"open": close * (1 + dice.normal(0, 0.002, len(dates))), "close": close, "volume": 60_000.0, "amount": close * 60_000}, index=dates).round(2)
    frame["high"], frame["low"] = (frame[["open", "close"]].max(axis=1) * 1.005).round(2), (frame[["open", "close"]].min(axis=1) * 0.995).round(2)
    frame.index.name = "date"
    return frame


@pytest.fixture
def loader(frames):
    return FakeLoader(frames)


@pytest.fixture
def service(svc, monkeypatch):                                                               # noqa: F811
    monkeypatch.setitem(sys.modules, "backtesting.presets", real_presets)
    monkeypatch.setenv("TRACKER_ALLOW_CUSTOM_STRATEGIES", "1")
    return svc


def planned(service, **body):
    return service.plan(parse_spec({"ticker": "600519", "preset": "ma_trend", **body}))


def finished(service, **body):
    task = service.start(planned(service, **body))
    assert task.done_event.wait(300) and task.status == "completed", (task.error, task.problem)
    assert task.checks_done.wait(300)
    return task


# -- the request

def test_a_request_without_a_model_is_the_one_it_always_was(service):
    plain, named = planned(service), planned(service, cost_model="fixed", cost_times=2)
    assert "cost_model" not in plain.broker and plain.broker == named.broker and account_key(plain) == account_key(named)
    assert "cost_model" not in plain.spec_record() and make_broker_config(plain.broker).cost_model == "fixed"
    size, twice, none = planned(service, **SIZE), planned(service, **SIZE, cost_times=2), planned(service, cost_model="none", slippage_pct=0.002)
    assert (size.broker["cost_model"], size.broker["cost_times"], size.broker["slippage_pct"]) == ("size", 1.0, 0.0)
    assert (none.broker["cost_model"], none.broker["slippage_pct"], "cost_times" in none.broker) == ("none", 0.0, False)
    assert len({account_key(plan) for plan in (plain, size, twice, none)}) == len({record_key(plan) for plan in (plain, size, twice, none)}) == 4


def test_slippage_is_refused_beside_it(service):
    with pytest.raises(UserError, match="按单子大小估的时候不用填滑点。") as refused:
        planned(service, **SIZE, slippage_pct=0.0005)
    assert refused.value.errors == [{"field": "slippage_pct", "message": "按单子大小估的时候不用填滑点。"}] and refused.value.status == 422
    with pytest.raises(UserError, match="不用填滑点"):
        plan_sweep(service, parse_sweep({"tickers": ["600519"], "preset": "ma_trend", "grid": {}, **SIZE, "slippage_pct": 0.001}))
    from backend.api.backtest import BacktestRequest
    old = {"symbol": "600519", "start_date": "2024-01-02", "end_date": "2025-06-30", "strategy": "ma_trend_py"}
    with pytest.raises(UserError, match="不用填滑点"):
        service.plan_legacy(BacktestRequest(**old, **SIZE, slippage_pct=0.0002))
    assert service.plan_legacy(BacktestRequest(**old, **SIZE)).broker["cost_model"] == "size" and "cost_model" not in service.plan_legacy(BacktestRequest(**old)).broker


@pytest.mark.parametrize("wrong", [{"cost_model": "real"}, {"cost_model": "size", "cost_times": -1}, {"cost_model": "size", "cost_times": "x"}])
def test_a_model_that_there_is_not(wrong):
    with pytest.raises(UserError, match="买卖的代价"):
        parse_spec({"ticker": "600519", "preset": "ma_trend", **wrong})


@pytest.mark.parametrize("body, text, usual", [
    (SIZE, "按单子大小估（往高里估的）", True), ({**SIZE, "cost_times": 2}, "按单子大小估（往高里估的），两倍", False),
    ({**SIZE, "cost_times": 0.5}, "按单子大小估（往高里估的），一半", False), ({"cost_model": "none"}, "不计", False)])
def test_the_setting_in_words(service, body, text, usual):
    from backtesting.run_costs import assumptions_line
    from backtesting.run_settings import settings_of
    plan = planned(service, **body)
    rows = {row["key"]: row for row in settings_of(plan)}
    assert "slippage_pct" not in rows and rows["cost_model"] == {
        "key": "cost_model", "label": "买卖的代价", "value": body["cost_model"], "text": text, "default": usual, "group": "cost"}
    assert f"，买卖的代价{text}，下一个交易日开盘成交，真实价格" in assumptions_line(plan)
    assert not any("\u4e00" <= letter <= "\u9fff" for letter in english(rows["cost_model"]["text"]) + english(assumptions_line(plan)))


# -- a run and what is made after it

def test_the_run_is_repeated_without_with_half_and_with_twice_the_cost(service):
    result = finished(service, **SIZE, period="10y").result
    costs, facts = result["costs"], result["facts"]
    steps = costs["by_slippage"]
    assert [row["times"] for row in steps] == [0.0, 0.5, 1.0, 2.0] and steps[2]["total_return"] == pytest.approx(facts["total_return"], abs=1e-6)
    assert steps[0]["total_return"] > steps[1]["total_return"] > steps[2]["total_return"] > steps[3]["total_return"]
    without = service.simulate(planned(service, cost_model="none", period="10y"))
    assert without.total == pytest.approx(steps[0]["total_return"], abs=1e-6)
    assert service.simulate(planned(service, **SIZE, cost_times=2, period="10y")).total == pytest.approx(steps[3]["total_return"], abs=1e-6)
    parts = {part["key"]: part for part in costs["parts"]}
    assert (parts["spread"]["label"], parts["impact"]["label"], "slippage" in parts) == ("点差", "冲击", False)
    assert costs["slippage"] == round(parts["spread"]["amount"] + parts["impact"]["amount"], 2) and round(sum(part["amount"] for part in costs["parts"]), 2) == costs["total"]
    assert costs["break_even_slippage"] is None and costs["slippage_text"] is None
    assert facts["cost_model"] == "size" and result["manifest"]["spec"]["cost_times"] == 1.0
    assert result["trust"]["verdict"] != "bad" and next(check for check in result["trust"]["checks"] if check["id"] == "books")["status"] == "ok"
    assert all({"spread_cost", "impact_cost"} <= set(row) for row in [*result["fills"], *result["trades"]])
    share = next(text for text in costs["notes"] if text.startswith("最大的一笔占平时一天成交额的 "))
    assert "超过 1% 的单子，真实成交可能差得多，最好分几天买卖。" in share


def test_a_run_at_twice_the_estimate_is_one_of_the_four(service):
    steps = finished(service, **SIZE, cost_times=2).result["costs"]["by_slippage"]
    assert [row["times"] for row in steps] == [0.0, 0.5, 1.0, 2.0]
    none = finished(service, cost_model="none").result["costs"]
    assert (none["by_slippage"], none.get("break_even_text"), none["slippage"], none["slippage_text"]) == (None, None, 0, None)


def test_the_amount_from_which_on_it_only_equals_holding(service, frames):
    """The sentence is tried: the same method with that capital is about even with holding, with a third of it ahead and with three times as much behind."""
    frames["SHA:600519"] = rough()
    body = {**SIZE, "period": "10y", "params": {"period": 5}}
    result = finished(service, **body, capital=50_000).result
    text, goal = result["costs"]["break_even_text"], result["facts"]["same_stock_return"]
    assert text.startswith("按这段时间估算，本金到 ¥") and text.endswith(" 左右，比一直持有多赚的部分就被成本吃光了。只能看个大概。"), text
    amount = float(text.split("¥")[1].split(" ")[0].replace(",", ""))
    total = lambda capital: service.simulate(planned(service, **body, capital=capital)).total                          # noqa: E731
    assert total(amount / 3) > goal + 0.05 and total(amount) == pytest.approx(goal, abs=0.05) and total(amount * 3) < goal - 0.2
    assert english(text).startswith("Estimated from this period, with a capital of about ¥")


class Told:
    """What _capital asks of a finished run."""

    def __init__(self, total, spread=100.0, impact=300.0, shares=10_000, bought=True, usable=True):
        self.total, self.bought, self.compared, self.held, self.price_label, self.currency = total, bought, 0.2, {"usable": usable}, "价格（含分红）", "CNY"
        self.record = {"symbol": "X", "fills": [{"phase": "open", "symbol": "X", "side": "buy", "date": "2024-01-02", "quantity": shares, "price": 10.0,
                                                 "spread_cost": spread, "impact_cost": impact}]}
        self.market = None


@pytest.mark.parametrize("free, usual, share, again, said", [
    (0.10, 0.05, 0.001, None, "不算点差和冲击，它也没有跑赢一直持有。"),
    (0.50, 0.40, 0.001, Told(0.19), "按这段时间估算，本金到 ¥"),
    (0.50, 0.49, 0.050, Told(0.485), "本金到 ¥200,000 还没有被吃光。"),
    (0.50, 0.50, 0.001, None, None),
    (0.21, 0.05, 0.001, None, None)])                       # the spread alone eats it: no sentence is settled for this
def test_which_sentence_about_the_capital(monkeypatch, free, usual, share, again, said):
    asked = []
    monkeypatch.setattr(run_checks.trade_rows, "largest_share", lambda record, market: share)

    class State:
        plan = type("Plan", (), {"broker": {"cost_model": "size", "cost_times": 1.0}, "capital": 100_000.0})
        found, reruns, paid = Told(usual), [(1.0, usual), (0.0, free)], {1.0: (300.0, 100.0) if said is None else (100.0, 300.0)}

    def rerun(changes, capital):
        asked.append((changes, capital))
        return again
    text = run_checks._capital(State, rerun)
    assert text is None if said is None else text.startswith(said), text
    assert len(asked) == (again is not None) and all(changes == {"cost_times": 1.0} for changes, _ in asked)


# -- searches

@pytest.mark.parametrize("what", [{"preset": "ma_trend"}, {"code": CODE}], ids=["a preset", "code"])
def test_one_run_has_one_final_value_everywhere(service, what):
    """测策略, 找参数 (its first part) and 比方法 (one setting on a list)."""
    key, value = ("period", 20) if "preset" in what else ("fast", 10)
    body = {**what, **SIZE, "period": "3y", "capital": 300_000}
    alone = service.simulate(service.plan(parse_spec({"ticker": "600519", **body, "params": {key: value}})))
    searches = SweepService(service, processes=0)

    def searched(**more):
        task = searches.start(plan_sweep(service, parse_sweep({"tickers": ["600519"], **body, **more})))
        assert task.done_event.wait(300) and task.status == "completed", task.error
        return task.result
    whole = searched(params={key: value}, grid={})
    assert whole["tickers"][0]["whole"]["total_return"] == pytest.approx(alone.total, abs=1e-6)
    assert any("点差和冲击" in text for text in whole.get("caveats") or whole.get("notes") or [json.dumps(whole, ensure_ascii=False, default=str)])
    grid = searched(grid={key: [value, value * 2]})["tickers"][0]
    row, train = next(row for row in grid["rows"] if row["params"][key] == value), grid["train"]
    part = service.simulate(service.plan(parse_spec({"ticker": "600519", **{**body, "period": "custom"}, "params": {key: value}, "start_date": train["start"],
                                                     "end_date": train["end"]})))
    assert row["train"]["total_return"] == pytest.approx(part.total, abs=1e-6)


def test_the_sale_at_a_change_of_the_setting_pays_the_same_cost(service):
    from backtesting import sweep_runs
    plan = planned(service, preset="buy_and_hold", period="1y", **SIZE)
    found, config = service.simulate(plan), make_broker_config(plan.broker)
    record, last = found.record, found.record["equity"][-1]
    [fill] = [row for row in record["fills"] if row["phase"] == "end"]
    part = sweep_runs.leaving(record, found.market.facts, config, found.market)
    worth = fill["quantity"] * last["mark"][record["symbol"]]
    assert 0.0005 < part * record["final_value"] / worth < 0.02 and part * record["final_value"] == pytest.approx(round(part * record["final_value"], 2), abs=1e-6)
    adjusted = service.simulate(planned(service, preset="buy_and_hold", period="1y", adjust="qfq", **SIZE))
    assert sweep_runs.leaving(adjusted.record, adjusted.market.facts, config, adjusted.market) == pytest.approx(part, rel=0.01)
    assert sweep_runs.leaving(record, found.market.facts, make_broker_config(planned(service, cost_model="none").broker), found.market) == 0


# -- kept runs and files

def test_a_kept_run_opens_with_its_numbers_and_is_made_again_with_its_model(service):
    old, new = finished(service, save=True), finished(service, **SIZE, cost_times=0.5, save=True)
    for task, model in ((old, None), (new, "size")):
        saved = service.history_factory().get_run(task.id)
        assert saved["result"]["facts"] == json.loads(json.dumps(task.result["facts"])) and saved["result"]["costs"] == json.loads(json.dumps(task.result["costs"]))
        assert saved["manifest"]["spec"].get("cost_model") == model
        plan = service.plan_rerun(saved)
        assert (plan.broker.get("cost_model"), plan.broker.get("cost_times")) == ((model, 0.5) if model else (None, None))
        assert service.simulate(plan).record["final_value"] == task.result["facts"]["final_value"]
    assert "cost_model" not in old.result["facts"] and "spread_cost" not in old.result["fills"][0] and "notes" not in old.result["costs"]


def test_the_file_has_two_more_columns_and_their_sum(service):
    result = finished(service, **SIZE).result
    rows = lambda part: list(csv.DictReader(io.StringIO(export.to_csv(result, part).lstrip("\ufeff"))))                 # noqa: E731
    for row in rows("round_trips"):
        assert float(row["slippage"]) == pytest.approx(float(row["spread_cost"]) + float(row["impact_cost"]), abs=0.011)
    assert {"spread_cost", "impact_cost"} <= set(rows("fills")[0])
    assert {row["key"]: row["value"] for row in rows("manifest")}["cost_model"] == "size"
    whole = export.to_csv(result)
    assert "点差,冲击,滑点" in whole and "已在成交价里" not in whole
    fixed = finished(service).result
    assert "点差" not in export.to_csv(fixed) and "spread_cost" not in export.to_csv(fixed, "fills") and "滑点（已在成交价里）" in export.to_csv(fixed)


@pytest.mark.parametrize("what", [{"code": CODE}], ids=["code"])
def test_the_test_at_another_level_of_the_prices_raises_no_alarm(service, what):
    """Own code on prices adjusted to today, whose level a later dividend moves: with the cost by size as without."""
    told = {}
    for model in ("fixed", "size"):
        result = finished(service, preset=None, **what, adjust="qfq", cost_model=model).result
        told[model] = next(check for check in result["trust"]["checks"] if check["id"] == "lookahead")
    assert told["size"]["status"] == told["fixed"]["status"] == "ok", told


@pytest.mark.parametrize("model, bars", [("size", 21), (None, 0)])
def test_the_first_purchase_knows_what_the_stock_usually_trades(service, model, bars):
    """A method that looks back on nothing pays what the same purchase pays beside a method with a moving average; and it begins on the same day."""
    more = {} if model is None else {"cost_model": model}
    alone = planned(service, preset="buy_and_hold", capital=2_000_000, **more)
    assert alone.warmup == bars
    alone, beside = finished(service, preset="buy_and_hold", capital=2_000_000, **more), finished(service, preset="ma_trend", capital=2_000_000, **more)
    hold, same = alone.result["core"]["strategy"], beside.result["core"]["hold"]
    assert hold["total_return"] == same["total_return"] and hold["costs"] == same["costs"]
    assert alone.result["fills"][0]["date"] == "2023-11-17", "whatever is loaded before it, the first day stays"


def test_every_part_of_the_search_loads_them_too(service):
    from backtesting.run_costs import loaded_before
    plan = plan_sweep(service, parse_sweep({"tickers": ["600519"], "preset": "buy_and_hold", "grid": {}, **SIZE}))
    assert [item.warmup for item in plan.plans] == [21]
    assert [loaded_before(bars, {"cost_model": "size"}) for bars in (0, 20, 60)] == [21, 21, 60] and loaded_before(0, {}) == 0
