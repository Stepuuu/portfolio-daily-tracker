"""The backtest for an English page (``X-Tracker-Language: en``): what every route of the page answers is English, what is
stored and what a Chinese page gets is as before, and a run opens in English whichever version saved it. Offline, with
fictional prices."""
import json
import re
import sqlite3
import sys
import time

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

import backtesting.presets as real_presets
from backend.api import backtest, backtest_data
from backend.language import HEADER, Answer, LanguageOfRequest
from backtesting import saved_texts, service as service_module
from backtesting.data.loader import DataLoader
from backtesting.data.store import DataStore
from backtesting.reflection.llm_reflector import BacktestReflector
from core.texts import current, english, msg, texts_of
from core.texts_en import ENGLISH
from tests.backtesting.test_service import TODAY, FakeLoader, wave

CHINESE = re.compile("[\u3000-\u303f\u3400-\u9fff\uff00-\uffef]")
EN = {HEADER: "en"}
# What stays Chinese in an English answer, and why.
STAYS = {
    r"(result\.)?manifest\.coverage\[\]\.warnings\[\]": "no page shows it; the fields beside it say the same",
    r"(result\.)?manifest\.resolved\.same_stock_spec\.name": "part of a rule that a rerun compares with the saved one",
    r"(result\.)?manifest\.spec\.strategy.*\.name": "the rule of a run saved by an earlier version, which a rerun compares; no page shows it",
    r"(result\.)?facts\.strategy\.id": "a record of v3 has nothing but the name for it",
    r"(result\.)?assumptions\.fees": "no page shows it; English, with the Chinese names of two fees in brackets",
    r"source_code|(result\.)?source\.code": "the code of a strategy",
    r"request\..*": "what the person sent",
    r"(result\.)?logs\[\]\.text": "what a strategy writes into its log is its own words",
}


def chinese_in(answer, allowed=STAYS):
    """The Chinese texts of an answer, by their place in it, except those allowed to stay."""
    found = {}

    def walk(value, path):
        if isinstance(value, dict):
            for key, item in value.items():
                if not (key.endswith("_original") and key[:-9] in value):
                    walk(item, f"{path}.{key}" if path else key)
        elif isinstance(value, list):
            for item in value:
                walk(item, path + "[]")
        elif isinstance(value, str) and CHINESE.search(value) and not any(re.fullmatch(where, path) for where in allowed):
            found.setdefault(path, value)
    walk(answer, "")
    return found


@pytest.fixture
def loader(tmp_path, monkeypatch):
    monkeypatch.setenv("TRACKER_BACKTEST_DIR", str(tmp_path / "bt"))
    monkeypatch.setenv("PORTFOLIO_DIR", str(tmp_path / "portfolio"))
    for name in ("TRACKER_DEMO_MODE", "TRACKER_ALLOW_CUSTOM_STRATEGIES"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setitem(sys.modules, "backtesting.presets", real_presets)
    loader = FakeLoader({"SHA:600519": wave(), "IDX:000300": wave(base=3800.0, seed=2), "HKG:00700": wave(base=300.0, seed=3),
                         "IDX:HSI": wave(base=18000.0, seed=4), "US:AAPL": wave(base=180.0, seed=5),
                         "IDX:SPX": wave(base=4800.0, seed=6)})
    monkeypatch.setattr(backtest.SERVICE, "loader_factory", lambda plan: loader)
    monkeypatch.setattr(backtest.SERVICE, "today", lambda: TODAY)
    monkeypatch.setattr(DataLoader, "get_daily", lambda self, *args, **kwargs: loader.get_daily(*args, **kwargs))
    monkeypatch.setattr(BacktestReflector, "_get_llm_provider", lambda self: None)
    for cached in (saved_texts._known, saved_texts._told):      # another test may have replaced the presets
        cached.cache_clear()
    backtest.SERVICE.registry.clear()
    yield loader
    backtest.SERVICE.registry.clear()


@pytest.fixture
def client(loader):
    app = FastAPI(default_response_class=Answer)
    app.include_router(backtest.router)
    app.add_middleware(LanguageOfRequest)

    @app.exception_handler(HTTPException)
    async def refused(request, exc):
        return Answer({"detail": exc.detail}, exc.status_code)
    return TestClient(app)


def finished(client, path, headers=EN):
    """The last answer to a poll; every answer on the way is checked too."""
    deadline = time.time() + 60
    while time.time() < deadline:
        body = client.get(path, headers=headers).json()
        if headers:
            assert chinese_in(body) == {}
        if body["status"] in ("completed", "failed", "cancelled"):
            return body
        time.sleep(0.02)
    raise AssertionError("not finished")


def run(client, headers=EN, **spec):
    started = client.post("/api/backtest/runs", headers=headers, json={"ticker": "600519", "preset": "ma_trend", **spec})
    assert started.status_code == 202, started.text
    body = finished(client, started.json()["poll"], headers)
    assert body["status"] == "completed", body["error"]
    assert backtest.SERVICE.registry.get(body["run_id"]).checks_done.wait(60)      # what is checked afterwards changes parts of the result
    return finished(client, started.json()["poll"], headers)


def database(tmp_path):
    return next((tmp_path / "bt").glob("*history*"))


def stored(tmp_path, run_id):
    with sqlite3.connect(database(tmp_path)) as conn:
        conn.row_factory = sqlite3.Row
        return dict(conn.execute("SELECT * FROM backtest_runs WHERE run_id = ?", (run_id,)).fetchone())


def change(tmp_path, run_id, edit, column="result_json"):
    value = json.loads(stored(tmp_path, run_id)[column])
    edit(value)
    with sqlite3.connect(database(tmp_path)) as conn:
        conn.execute(f"UPDATE backtest_runs SET {column} = ? WHERE run_id = ?", (json.dumps(value, ensure_ascii=False), run_id))
    backtest.SERVICE.registry.clear()


RUNS = [
    {}, {"preset": "buy_and_hold", "benchmark": "none"}, {"preset": "rsi_rebound", "period": "1y"},
    {"preset": "breakout", "ticker": "0700.HK"}, {"preset": "stop_target", "ticker": "AAPL", "params": {"entry_date": "2025-03-03"}},
    {"adjust": "", "allow_unadjusted": True}, {"adjust": "hfq", "commission_buy": 0.0003, "commission_sell": 0.0005},
    {"capital": 5000}, {"preset": None, "strategy": "sma_cross"}, {"preset": None, "strategy": "dual_ma", "period": "5y"},
    {"period": "custom", "start_date": "2010-01-04", "end_date": "2023-06-30", "benchmark": "IDX:000905"},
]


@pytest.mark.parametrize("spec", RUNS, ids=lambda spec: "-".join(str(value) for value in spec.values() if value) or "plain")
def test_a_run_is_english_from_its_start_until_it_is_opened_again_in_a_later_version(client, tmp_path, spec):
    first = run(client, **spec)
    path = f"/api/backtest/runs/{first['run_id']}"
    assert chinese_in(client.get(path, params={"figures": True}, headers=EN).json()) == {}
    chinese = client.get(path).json()["result"]
    assert CHINESE.search(chinese["headline_zh"]) and chinese["caveats"]

    # What is stored is the Chinese; how its texts were made stands beside it and leaves the backend in no answer.
    row = stored(tmp_path, first["run_id"])
    saved = json.loads(row["result_json"])
    assert saved.pop("_texts") and saved == {key: value for key, value in chinese.items() if key not in ("equity", "prices", "benchmark")} | {
        key: saved[key] for key in ("benchmark",) if key in saved}
    assert row["headline_zh"] == chinese["headline_zh"] and row["strategy_name"] == chinese["facts"]["strategy"]["name"]
    assert "_texts" not in client.get(f"/api/backtest/history/{first['run_id']}").text

    # The list is told from the stored Chinese.
    [listed] = client.get("/api/backtest/history", headers=EN).json()["runs"]
    assert chinese_in(listed) == {} and listed["headline_zh"] == first["result"]["headline_zh"]
    assert listed["strategy_name"] == first["result"]["facts"]["strategy"]["name"]
    assert client.get("/api/backtest/history").json()["runs"][0]["headline_zh"] == row["headline_zh"]

    backtest.SERVICE.registry.clear()                    # a restart: the run comes from the history
    assert finished(client, path)["result"] == first["result"]
    assert client.get(path).json()["result"] == chinese


@pytest.mark.parametrize("kept", [True, False], ids=["its texts kept", "nothing beside the texts"])
def test_a_run_saved_by_an_earlier_version_is_english(client, tmp_path, kept):
    """Version 4.2.0 kept how its texts were made; the versions before it did not, so they are told from the Chinese."""
    from tests.backtesting.test_run_records import write_v420
    (tmp_path / "bt").mkdir(exist_ok=True)
    write_v420(tmp_path / "bt" / "backtest_history.db")
    rows = client.get("/api/backtest/history", headers=EN).json()["runs"]
    assert len(rows) == 2 and chinese_in([{**row, "notes": "", "tags": ""} for row in rows]) == {}
    for row in rows:
        if not kept:
            change(tmp_path, row["run_id"], lambda saved: saved.pop("_texts"))
        path = f"/api/backtest/runs/{row['run_id']}"
        said = finished(client, path)["result"]
        assert said["era"] == "legacy" and said["trust"]["text"] and said["headline_zh"] == row["headline_zh"]
        assert chinese_in(client.get(path, params={"view": "page"}, headers=EN).json()) == {}
        assert CHINESE.search(client.get(path).json()["result"]["trust"]["text"])


def test_a_name_or_note_of_a_person_is_never_translated(client, tmp_path):
    first = run(client, tags=["突破"], notes="信号")
    with sqlite3.connect(database(tmp_path)) as conn:
        conn.execute("UPDATE backtest_runs SET strategy_name = '我的突破', preset = NULL")
    row = client.get("/api/backtest/history", headers=EN).json()["runs"][0]
    assert row["run_id"] == first["run_id"] and row["strategy_name"] == "我的突破"
    assert json.loads(row["tags"]) == ["突破"] and row["notes"] == "信号"


def test_the_language_of_a_request_changes_no_figure_and_no_fingerprint(client, tmp_path):
    plain = run(client)["run_id"]
    client.put(f"/api/backtest/history/{plain}/notes", json={"notes": "stays beside the next one"})
    told = run(client, headers=EN)["run_id"]

    def comparable(run_id):
        saved = json.loads(stored(tmp_path, run_id)["result_json"])
        for part in (saved, saved["manifest"]):
            part.pop("created_at"), part.pop("run_id", None)
        for item in saved["manifest"]["coverage"]:
            item.pop("fetched_at"), item.pop("cached"), item.pop("warnings")
        return re.sub(r'"order_id": "\w+"', "", json.dumps(saved, ensure_ascii=False))      # drawn by chance
    assert comparable(plain) == comparable(told)
    definition = json.loads(stored(tmp_path, told)["manifest_json"])["spec"]["strategy_definition"]
    assert definition["rule_spec"]["name"] == "均线趋势"
    again = client.post(f"/api/backtest/history/{plain}/rerun", headers=EN)
    assert finished(client, again.json()["poll"])["result"]["rerun"]["metrics_identical"] is True


def older(manifest):
    manifest["engine_version"] = "3.9.0"
    manifest["data_hash_version"] = 1


def moved(manifest):
    manifest["resolved"]["lot"] = {"minimum": 200, "step": 200, "assumed": False}
    manifest["resolved"]["runtime"] = {"python": "3.9.0"}
    manifest["coverage"][0]["sha256"] = "0" * 64
    definition = manifest["spec"]["strategy_definition"]
    definition["source_sha256"] = "1" * 64
    definition["dependencies"]["backtesting.factors.gone"] = "2" * 64


def undocumented(manifest):
    manifest.pop("resolved")
    manifest["spec"]["strategy_definition"].pop("dependencies")


def without_definition(manifest):
    manifest["spec"].pop("strategy_definition")
    manifest["coverage"][0]["features_sha256"] = "0" * 64


def renamed(manifest):
    manifest["spec"]["strategy_definition"]["rule_spec"]["position_pct"] = 50
    manifest["spec"]["strategy_definition"]["parameters"]["spec"]["position_pct"] = 50


@pytest.mark.parametrize("edit, spec", [
    (older, {}), (moved, {}), (undocumented, {}), (without_definition, {}), (renamed, {}),
    *((edit, {"preset": None, "strategy": "sma_cross"}) for edit in (moved, without_definition))])
def test_what_a_rerun_says_about_the_saved_record_is_english(client, tmp_path, edit, spec):
    run_id = run(client, **spec)["run_id"]
    change(tmp_path, run_id, edit, "manifest_json")
    started = client.post(f"/api/backtest/history/{run_id}/rerun", headers=EN, json={"save": True})
    assert started.status_code == 202, started.text
    again = finished(client, started.json()["poll"])
    assert again["status"] == "completed", again["error"]
    # A completed rerun can still be filling in robustness and slippage. Compare the same stage after reload.
    assert backtest.SERVICE.registry.get(again["run_id"]).checks_done.wait(60)
    again = finished(client, started.json()["poll"])
    codes = {item["code"] for item in again["result"]["caveats"]}
    assert codes & {"data_unverified", "strategy_changed", "strategy_unverified", "settings_unverified", "settings_changed"}
    backtest.SERVICE.registry.clear()
    assert finished(client, started.json()["poll"])["result"] == again["result"]


def test_a_record_of_v3_is_english(client, tmp_path):
    curve = [{"date": day, "net_value": value, "drawdown": 0.0} for day, value in (("2024-01-02", 1.0), ("2024-06-28", 1.1))]
    run(client)                                          # creates the database
    history = backtest._get_history_store()
    for run_id, more in (("old", {"max_drawdown": -0.08}), ("empty", {})):
        history.save_run({"run_id": run_id, "strategy_name": "双均线ATR止损策略", "primary_symbol": "600519", "initial_cash": 1000,
                          "final_value": 1100, "total_return": 0.1, "annualized_return": 0.2, **more},
                         equity_curve=curve if more else None,
                         trades=[{"date": "2024-01-02", "symbol": "600519", "direction": "buy", "quantity": 100, "price": 10}] if more else None)
        body = finished(client, f"/api/backtest/runs/{run_id}")
        assert body["result"]["legacy"]["saved_by"] == "v3.2.1 or earlier"
        assert body["result"]["facts"]["strategy"]["name"] == "Two moving averages with an ATR stop"
        refused = client.post(f"/api/backtest/history/{run_id}/rerun", headers=EN)
        assert refused.status_code == 422 and chinese_in(refused.json()) == {}


def test_the_lists_and_defaults_the_forms_are_made_from_are_english(client):
    presets = client.get("/api/backtest/presets", headers=EN).json()
    assert [item["name"] for item in presets["presets"]][:2] == ["Holding (for comparison)", "Moving average"]
    answers = [presets, client.get("/api/backtest/strategies", headers=EN).json()]
    answers += [client.get(f"/api/backtest/strategies/{name}/source", headers=EN).json() for name in ("sma_cross", "rsi_reversion", "dual_ma")]
    answers += [client.get("/api/backtest/defaults", params={"ticker": ticker}, headers=EN).json()
                for ticker in ("600519", "0700.HK", "AAPL", "SHA:510300", "688111")]
    assert [chinese_in(answer) for answer in answers] == [{}] * len(answers)
    assert client.get("/api/backtest/presets").json()["presets"][1]["name"] == "均线趋势"


SPEC = {"ticker": "600519", "preset": "ma_trend"}
SWEEP = {"tickers": ["600519"], "preset": "ma_trend", "grid": {"period": [10, 20]}}
REFUSED = [
    *(("/runs", body) for body in (
        [], {**SPEC, "colour": 1}, {"preset": "ma_trend"}, {**SPEC, "ticker": ""}, {**SPEC, "ticker": "???"}, {**SPEC, "ticker": 7},
        {**SPEC, "ticker": "IDX:000300"}, {**SPEC, "ticker": "IDX:000999"}, {**SPEC, "ticker": "SHA:000001"},
        {**SPEC, "ticker": "SHE:600519"}, {**SPEC, "ticker": "BJE:830000"}, {**SPEC, "ticker": "830000"}, {**SPEC, "ticker": "900901"},
        {**SPEC, "ticker": "501018"}, {**SPEC, "ticker": "ETF:600519"}, {**SPEC, "ticker": "HKG:ABC"}, {**SPEC, "ticker": "LSE:VOD"},
        {**SPEC, "ticker": "NASDAQ:A_B"}, {**SPEC, "ticker": "SHA:60051"}, {**SPEC, "ticker": "SHE:399001"},
        {**SPEC, "strategy": "sma_cross"}, {"ticker": "600519", "strategy": "nothing"}, {"ticker": "600519", "preset": "nothing"},
        {"ticker": "600519", "strategy": "sma_cross", "params": {"nothing": 1}},
        {"ticker": "600519", "strategy": "sma_cross", "params": {"fast_period": "x"}}, {**SPEC, "params": 3},
        {**SPEC, "params": {"nothing": 1}}, {**SPEC, "params": {"period": "x"}}, {**SPEC, "params": {"period": 1.5}},
        {**SPEC, "params": {"period": 1000}}, {**SPEC, "preset": "rsi_rebound", "params": {"buy_below": 50, "sell_above": 50}},
        *({**SPEC, "preset": "stop_target", "params": {"entry_date": day}}
          for day in ("soon", "2025-02-30", "1800-01-01", "2030-01-01")),
        {**SPEC, "period": "2y"}, {**SPEC, "period": "custom"}, {**SPEC, "start_date": "2024-01-01"},
        {**SPEC, "period": "custom", "start_date": "2024-1-1"}, {**SPEC, "period": "custom", "start_date": "2024-02-30"},
        {**SPEC, "period": "custom", "start_date": "1980-01-01"},
        {**SPEC, "period": "custom", "start_date": "2025-01-02", "end_date": "2024-01-02"},
        {**SPEC, "capital": 0}, {**SPEC, "capital": "much"}, {**SPEC, "capital": 1e30}, {**SPEC, "commission_rate": 2},
        {**SPEC, "commission_buy": -1}, {**SPEC, "min_commission": -1}, {**SPEC, "slippage_pct": 1}, {**SPEC, "lot_size": 0},
        {**SPEC, "lot_size": 1.5}, {**SPEC, "adjust": "xyz"}, {**SPEC, "allow_unadjusted": "perhaps"}, {**SPEC, "benchmark": "600519"},
        {**SPEC, "benchmark": "???"}, {**SPEC, "warmup": -1}, {**SPEC, "warmup": 100000}, {**SPEC, "tags": "x"},
        {**SPEC, "tags": [1]}, {**SPEC, "notes": 5}, {**SPEC, "save": "perhaps"})),
    *(("/sweeps", {**SWEEP, **body}) for body in (
        {"preset": "stop_target"}, {"preset": "nothing"}, {"grid": {"nothing": [1]}}, {"grid": {"period": []}},
        {"grid": {"period": list(range(2, 250))}}, {"tickers": []}, {"tickers": [" "]}, {"tickers": [f"60{n:04}" for n in range(40)]},
        {"tickers": ["???"]}, {"grid": {"period": [1]}}, {"metric": "luck"}, {"train_ratio": 5}, {"period": "custom"})),
    ("/sweeps", 5), ("/runs/nothing/cancel", {}), ("/runs/nothing/reflect", {}), ("/sweeps/nothing/cancel", {}),
    ("/history/nothing/rerun", {}), ("/history/nothing/rerun", {"other": 1}),
]


@pytest.mark.parametrize("path, body", REFUSED, ids=lambda value: None if isinstance(value, str) else json.dumps(value)[:70])
def test_a_refusal_is_english_and_keeps_the_chinese_beside_it(client, path, body):
    chinese = client.post("/api/backtest" + path, json=body)
    told = client.post("/api/backtest" + path, json=body, headers=EN)
    assert chinese.status_code == told.status_code and 400 <= told.status_code < 500, chinese.text
    assert CHINESE.search(chinese.json()["detail"]) and "detail_original" not in chinese.json()
    assert chinese_in(told.json()) == {}
    assert told.json()["detail_original"] == chinese.json()["detail"]
    assert [item["field"] for item in told.json()["errors"]] == [item["field"] for item in chinese.json()["errors"]]


def test_other_refusals_are_english(client):
    done = run(client)["run_id"]
    answers = [client.post("/api/backtest/runs", content=raw, headers=EN) for raw in (b"", b"{", b"[" * 100_000)]
    answers += [client.post(f"/api/backtest/runs/{done}/cancel", headers=EN), client.delete("/api/backtest/history/nothing", headers=EN)]
    answers += [client.get("/api/backtest" + path, headers=EN) for path in (
        "/runs/nothing", "/sweeps/nothing", "/runs/nothing/export", f"/runs/{done}/export?format=pdf", f"/runs/{done}/export?part=all",
        "/defaults", "/defaults?ticker=???", "/strategies/nothing/source")]
    for answer in answers:
        assert 400 <= answer.status_code < 500 and chinese_in(answer.json()) == {}, answer.text


def test_a_run_that_fails_says_why_in_english(client, loader, monkeypatch):
    def failed(**spec):
        started = client.post("/api/backtest/runs", headers=EN, json={**SPEC, **spec})
        body = finished(client, started.json()["poll"])
        assert body["status"] == "failed"
        return body["error"]["message"]

    assert failed(ticker="000001").startswith("No prices were received: The prices of 000001 from ")
    split = wave()
    split.loc["2025-03-03":, ["open", "high", "low", "close", "amount"]] /= 2
    loader.frames["SHA:600000"] = split.round(2)
    assert "look like ex-dates" in failed(ticker="600000", adjust="")
    monkeypatch.setattr(service_module, "build_result", lambda *args, **kwargs: 1 / 0)
    assert failed() == "Internal error in the backtest; see the server log"


def test_prices_with_trouble_are_told_in_english(client, loader):
    """Caveats about the prices: a stock that was listed late and suspended, an index with a gap, a failed download."""
    frame = wave(start="2024-05-06")
    loader.frames["SHA:600519"] = frame.drop(frame.index[(frame.index > "2025-02-03") & (frame.index < "2025-04-01")])
    index = loader.frames["IDX:000300"]
    loader.frames["IDX:000300"] = index.drop(index.index[(index.index >= "2025-06-09") & (index.index <= "2025-06-20")])
    result = run(client)["result"]
    assert {"coverage_short", "index_unavailable"} <= {item["code"] for item in result["caveats"]}
    loader.frames.pop("IDX:000300")
    loader.frames["SHA:600519"] = loader.frames["SHA:600519"].loc[:"2026-10-30"]
    run(client, period="1y")
    loader.frames["SHA:600000"] = wave()
    run(client, ticker="600000", period="1y")
    loader.frames.clear()
    codes = {item["code"] for ticker in ("600519", "600000") for item in run(client, ticker=ticker, period="5y")["result"]["caveats"]}
    assert {"offline_cache", "index_unavailable"} <= codes


def test_a_parameter_search_is_english(client, loader):
    loader.frames["HKG:00005"] = wave(start="2026-07-01", base=60)
    started = client.post("/api/backtest/sweeps", headers=EN, json={
        "tickers": ["600519", "0700.HK", "HKG:00005", "000001"], "preset": "rsi_rebound",
        "grid": {"buy_below": [30, 50], "sell_above": [50]}, "period": "1y"})
    assert started.status_code == 202, started.text
    body = finished(client, started.json()["poll"])
    result = body["result"]
    assert result["preset_name"] == "Rebound after a fall" and result["skipped"] == 1 and len(result["caveats"]) == 3
    assert [bool(item["error"]) for item in result["tickers"]] == [False, False, True, True]
    assert all(item["verdict"]["text"].endswith(".") for item in result["tickers"][:2])
    assert CHINESE.search(client.get(started.json()["poll"]).json()["result"]["preset_name"])


def test_every_verdict_of_a_search_is_english():
    from backtesting.sweep import verdict
    part = {"total_return": 0.1, "closed_trades": 20, "fills": 40}
    said = [verdict({"test": {**part, **test}, "train": {**part, **train}}, hold, rank, 6) for test, train, hold, rank in (
        ({}, {"fills": 0}, 0.1, 1), ({"fills": 0, "closed_trades": 0}, {}, 0.1, 1), ({}, {}, None, 1), ({"closed_trades": 2}, {}, 0.2, 1),
        ({"closed_trades": 0}, {}, 0.2, 1), ({}, {}, 0.05, 5), ({}, {}, 0.2, 1), ({}, {}, 0.05, 1), ({}, {"closed_trades": 1}, 0.05, 1))]
    assert {item["code"] for item in said} == {"unknown", "no_trades", "few_trades", "unstable", "behind"}       # "ahead" needs daily returns
    assert [item["text"] for item in said if CHINESE.search(english(item["text"]))] == []


def test_the_data_tab_is_english(client, loader, monkeypatch):
    def send(**body):
        return client.post("/api/backtest/data/download", headers=EN, json={"start_date": "2025-01-02", "end_date": "2025-12-31", **body})

    loader.frames["600519"] = loader.frames["SHA:600519"]
    done = send(symbol="600519")
    assert done.status_code == 200 and chinese_in(done.json()) == {}, done.text
    assert client.post("/api/backtest/data/download", json={
        "symbol": "600519", "start_date": "2025-01-02", "end_date": "2025-12-31"}).json()["adjustments"][0]["label"] == "真实价格"
    broken = loader.frames["SHA:600519"].copy()
    broken["high"] = broken["low"] - 1
    loader.frames.update({"SHA:600000": broken, "600000": broken})
    for symbol in ("000001", "600000", "???"):
        refused = send(symbol=symbol)
        assert 400 <= refused.status_code <= 502 and chinese_in(refused.json()) == {}, refused.text

    def send_csv(content, adjust="", symbol="600519"):
        return client.post("/api/backtest/data/import-csv", headers=EN, data={"symbol": symbol, "adjust": adjust},
                           files={"file": ("bars.csv", content, "text/csv")})
    bars = loader.frames["SHA:600519"].loc["2025-01-02":"2025-06-30"]
    assert send_csv(bars.to_csv()).status_code == 200
    head = "date,open,high,low,close,volume\n"
    monkeypatch.setattr(backtest_data, "MAX_CSV_BYTES", 2 * 1024 * 1024)
    for content, adjust in ((b"\xff\xfe\x00", ""), (b"x" * (2 * 1024 * 1024 + 1), ""), ("date,open\n2025-01-02,1\n", ""),
                            ("date,open,open,high,low,close,volume\n", ""), (head + "2025-01-02,5,4,3,5,100\n", ""),
                            (head + "soon,a,b,c,d,e\n", ""), (bars.to_csv(), "xyz")):
        refused = send_csv(content, adjust)
        assert 400 <= refused.status_code < 500 and chinese_in(refused.json()) == {}, refused.text
    for path in ("/data/cache", "/data/symbols", "/data/preview/600519"):
        assert chinese_in(client.get("/api/backtest" + path, headers=EN).json()) == {}, path


def test_the_reading_made_by_rules_is_english_and_a_models_words_stay(client, tmp_path, monkeypatch):
    def reading(run_id):
        assert client.post(f"/api/backtest/runs/{run_id}/reflect", headers=EN).status_code == 202
        assert backtest.SERVICE.registry.get(run_id).reflection_done.wait(30)
        return client.get(f"/api/backtest/runs/{run_id}", headers=EN).json()["reflection"]

    for spec in ({}, {"preset": "rsi_rebound", "ticker": "0700.HK"}, {"period": "custom", "start_date": "2026-10-08", "end_date": "2026-11-10"}):
        first = run(client, **spec)["run_id"]
        said = reading(first)
        assert said["status"] == "completed" and said["result"]["source"] == "rules" and chinese_in(said) == {}
        raw = stored(tmp_path, first)["reflection_text"]
        assert "策略分析" in json.loads(raw)["analysis"] and "_texts" in json.loads(raw)
        backtest.SERVICE.registry.clear()
        assert client.get(f"/api/backtest/runs/{first}", headers=EN).json()["reflection"] == said
        assert client.get(f"/api/backtest/runs/{first}").json()["reflection"]["result"]["analysis"] == json.loads(raw)["analysis"]

    prompts = []

    class Model:
        async def chat(self, messages, stream=False):
            prompts.append(messages[0]["content"])
            return "模型写的解读"
    monkeypatch.setattr(BacktestReflector, "_get_llm_provider", lambda self: Model())
    said = reading(run(client)["run_id"])
    assert said["result"]["analysis"] == "模型写的解读" and said["result"]["title"] == "AI reading"
    run_id = run(client, headers=None)["run_id"]
    client.post(f"/api/backtest/runs/{run_id}/reflect")
    assert backtest.SERVICE.registry.get(run_id).reflection_done.wait(30)
    assert prompts[0] == prompts[1] and "均线趋势" in prompts[0], "the prompt is the same in either language"
    monkeypatch.setattr(backtest.SERVICE, "reflector_factory", lambda use_llm: 1 / 0)
    failed = reading(run_id)
    assert failed["status"] == "failed" and chinese_in(failed) == {}


def test_the_demo_is_english(client, tmp_path, monkeypatch):
    from core.demo_seed import write_fake_quotes
    from core.market.runtime import set_market_runtime
    holdings = {"date": "2026-08-28", "groups": {"Account": {"positions": [
        {"name": "Sample fund", "ticker": "SHA:DEMO", "quantity": 1000, "cost_price": 50}]}}}
    (tmp_path / "portfolio").mkdir()
    write_fake_quotes(tmp_path / "portfolio", holdings, {"SHA:DEMO": 61.2}, {"CNY": 1})
    monkeypatch.setenv("TRACKER_DEMO_MODE", "1")
    monkeypatch.setattr(backtest.SERVICE, "loader_factory", None)
    set_market_runtime(None)
    try:
        result = run(client, ticker="SHA:DEMO")["result"]
        assert result["caveats"] and "demo_data" in {item["code"] for item in result["caveats"]}
        refused = client.post("/api/backtest/runs", headers=EN, json=SPEC)
        assert refused.status_code == 403 and chinese_in(refused.json()) == {}
        for path in ("/data/cache", "/history", "/defaults?ticker=SHA:DEMO", "/defaults?ticker=600519"):
            assert chinese_in(client.get("/api/backtest" + path, headers=EN).json()) == {}, path
    finally:
        set_market_runtime(None)


def test_the_files_for_a_program_stay_chinese_and_the_one_for_people_is_in_the_language_of_the_page(client):
    run_id = run(client)["run_id"]
    assert CHINESE.search(client.get(f"/api/backtest/runs/{run_id}/export?format=json", headers=EN).json()["headline_zh"])
    for query in ("format=json", "format=csv&part=fills", "format=csv&part=round_trips"):
        path = f"/api/backtest/runs/{run_id}/export?{query}"
        assert client.get(path, headers=EN).content == client.get(path).content, query
    read = [client.get(f"/api/backtest/runs/{run_id}/export?format=csv", headers=headers).content.decode("utf-8-sig") for headers in ({}, EN)]
    assert read[0].startswith("[结果]\n股票,") and read[1].startswith("[Result]\n") and "\n[Trades]\nNo.,Bought on,Bought at,Shares bought,Sold on," in read[1]
    assert [line for line in read[1].split("[For checking]")[0].splitlines() if CHINESE.search(line) and "贵州茅台" not in line] == []


def test_every_label_of_the_tables_has_its_english():
    """Reasons and caveats that no run above meets: every text of the tables, and what the functions make of rare facts."""
    from backtesting import summary
    from backtesting.analyzer import caveats
    from backtesting.broker import fees
    from backtesting.broker.simulated import BrokerConfig
    tables = [summary.EXIT_REASON_ZH, summary.METRIC_NOTES, summary.DATA_RULES, service_module.UNFILLED_REASON_ZH, service_module.INDEX_NAMES,
              service_module.FIELD_LABELS, service_module.SETTING_LABELS, service_module.STAGE_LABELS, service_module.STAGE_DETAILS, caveats.REASON_TEXT]
    texts = [text for table in tables for text in table.values()] + [text for _, text in fees.NOT_MODELLED.values()]
    texts += [summary.end_mark_blocked_text(*facts) for facts in (("suspended", 100, 0), ("limit_down", 100, 0), ("t_plus_one", 100, 100),
                                                                 ("t_plus_one", 300, 100), ("other", 1, 1))]
    missed = [{"reason": reason, "outcome": outcome, "carried_by": "m1"} for reason in ("limit_down", "suspended")
              for outcome in ("expired", "filled_late", "partial")]
    marks = {"date": "2026-11-16", "pnl": -12.5, "positions": [
        {"symbol": "SHA:600519", "quantity": 300, "blocked": blocked, "blocked_quantity": 100} for blocked in ("limit_down", "t_plus_one", "suspended")]}
    made = caveats.build_caveats(
        unfilled=[*missed, {"reason": "lot_unaffordable", "lot": 100, "lot_cost": 160_000, "budget": 95_000}],
        symbols=["SHA:600519", "HKG:00700", "HKG:02800", "NASDAQ:AAPL"], config=BrokerConfig(), end_mark=marks, closed_trades=3,
        warmup_info={"A": {"bars": 60, "available": 0}, "B": {"bars": 60, "available": 5, "requested_start": "2024-01-02", "first_date": "2024-03-01"}},
        bar_counts={"A": 1}, fee_assumptions=[("a_share", "2005-01-04"), ("hk", "2003-01-02")], adjustments={"SHA:600519": "", "IDX:000300": ""})
    texts += [item["text"] for item in made]
    assert [text for text in texts if CHINESE.search(english(text))] == []
    assert [text for text in texts if not CHINESE.search(text)] == []


def test_a_text_that_only_looks_like_one_of_the_templates_stays():
    for text in ("突破了", "2024 年的突破", "信号，不错", "我的笔记。期间没有成交。", "", None, 5, "Breakout"):
        assert saved_texts.told(text) is text
    assert english(saved_texts.told("期间没有成交。")) == "There was no fill in this period."
    assert texts_of({"a": saved_texts.told("信号"), "b": "信号"}) == {"a": {"key": "信号", "values": {}}}


@pytest.mark.parametrize("name, method, shown", [
    ("SMA金叉策略", "sma_cross", "SMA crossover"), ("均线趋势", "ma_trend", "Moving average"), ("SMA金叉策略", "custom:s_1", "SMA金叉策略"),
    ("均线趋势", "custom:s_1", "均线趋势"), ("均线趋势", None, "均线趋势")])
def test_the_name_of_a_method_is_translated_and_the_name_someone_chose_is_not(name, method, shown):
    assert english(saved_texts.strategy_text(name, method)) == shown


def test_a_sentence_that_is_no_longer_written_is_still_told(monkeypatch):
    """Saved runs keep the words of their day: a reworded sentence stays in saved_texts.RETIRED."""
    old = "以前的说法：成交 {count} 笔，{why}。"
    monkeypatch.setitem(ENGLISH, old, "As it was said before: {count} {count:fill|fills}, {why}.")
    known = saved_texts._known.__wrapped__
    monkeypatch.setattr(saved_texts, "_told", saved_texts._told.__wrapped__)
    monkeypatch.setattr(saved_texts, "_known", known)
    stored = "以前的说法：成交 3 笔，资金不足。"
    assert english(saved_texts.told(stored)) == stored
    monkeypatch.setattr(saved_texts, "RETIRED", (msg(old),))
    assert english(saved_texts.told(stored)) == "As it was said before: 3 fills, not enough cash."
    assert english(saved_texts.told_result({"caveats": [{"text": stored}]})["caveats"][0]["text"]) == "As it was said before: 3 fills, not enough cash."


def test_nothing_is_told_for_a_chinese_page(client, monkeypatch):
    run(client, headers=None)
    monkeypatch.setattr(backtest, "told", lambda text: pytest.fail("a Chinese page gets the column as it is stored"))
    assert client.get("/api/backtest/history").status_code == 200 and current.get() == "zh"
