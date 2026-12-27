"""Searches that outlive the program: the list, one opened again, what has changed since, and a run opened from one of its rows."""
import sqlite3
import threading

import pytest

from backend.api import backtest_sweeps
from backtesting import simulation
from backtesting.history import sweeps as kept
from backtesting.run_spec import UserError
from backtesting.run_task import RunTask
from backtesting.service import parse_spec
from backtesting.sweep import SweepService
from tests.backtesting.shapes import differences
from tests.backtesting.test_english import chinese_in
from tests.backtesting.test_search import CODE, RULE, client, service  # noqa: F401  (fixtures)
from tests.backtesting.test_service import frames, loader, svc, wave  # noqa: F401  (fixtures)
from tests.backtesting.waiting import ended

BODY = {"tickers": ["600519"], "preset": "ma_trend", "grid": {"period": [10, 20, 60]}, "period": "3y", "train_ratio": 0.7, "metric": "sharpe_ratio"}
BASE = "/api/backtest/sweeps"


@pytest.fixture(autouse=True)
def anew(monkeypatch):
    monkeypatch.setattr(backtest_sweeps, "_SWEEPS", None)


def made(client, **more):  # noqa: F811
    begun = client.post(BASE, json={**BODY, **more})
    assert begun.status_code == 202, begun.text
    task = backtest_sweeps.searches().registry.get(begun.json()["sweep_id"])
    assert ended(task) and task.status == "completed", task.error
    return client.get(begun.json()["poll"]).json()


def restarted(service):  # noqa: F811
    """Another process: nothing of the searches and runs is in memory."""
    backtest_sweeps._SWEEPS = SweepService(service)
    service.registry.clear()


def checks_of(task):
    assert ended(task, task.done_event, task.checks_done) and task.status == "completed", task.error
    return {check["id"]: check for check in task.result["trust"]["checks"]}


def test_a_search_can_be_opened_after_a_restart(client, service):  # noqa: F811
    before = made(client)
    assert before["request"] == BODY and before["note"] is None and before["data_changed"] is None
    restarted(service)
    after = client.get(f"{BASE}/{before['sweep_id'] if 'sweep_id' in before else before['run_id']}").json()
    assert after["status"] == "completed" and after["result"] == before["result"] and after["request"] == BODY
    assert after["made_at"] == before["created_at"] and after["engine_version"] and after["note"] is None and after["data_changed"] is None
    # The run of the best setting is gone with the process, but can be made again.
    best = after["result"]["tickers"][0]["best_run"]
    assert client.get(f"/api/backtest/runs/{best['run_id']}").status_code == 404
    assert client.post("/api/backtest/runs", json=best["request"]).status_code == 202


def test_the_list_names_what_was_searched(client, service):  # noqa: F811
    first, second = made(client), made(client, grid={}, params={"period": 30}, tickers=["600519", "00700"])
    said = client.get(BASE).json()
    assert said["kept"] is True and [item["sweep_id"] for item in said["items"]] == [second["run_id"], first["run_id"]]
    assert differences({"sweep_id": "", "created_at": "", "status": "", "kind": "", "title": "", "method": "", "tickers": [{"ticker": "", "name": None}], "combos": 1,
                        "preset": None, "strategy": None, "period": "", "start_date": None, "end_date": None, "text": ""}, said["items"][0]) == []
    stocks, settings = said["items"]
    assert (stocks["kind"], stocks["combos"], settings["kind"], settings["combos"]) == ("stocks", 1, "settings", 3)
    assert settings["title"].endswith(" · 均线趋势 · 近 3 年") and "等 2 只" in stocks["title"] and stocks["text"] == second["result"]["summary"]
    assert settings["text"] and len(settings["text"]) < 20
    restarted(service)
    assert client.get(BASE).json() == said
    assert client.delete(f"{BASE}/{first['run_id']}").json() == {"sweep_id": first["run_id"], "deleted": True}
    assert [item["sweep_id"] for item in client.get(BASE).json()["items"]] == [second["run_id"]]
    assert client.delete(f"{BASE}/{first['run_id']}").status_code == 404 == client.get(f"{BASE}/{first['run_id']}").status_code


def test_only_the_last_ones_are_kept(client, service, monkeypatch, tmp_path):  # noqa: F811
    monkeypatch.setattr(kept, "KEPT", 2)
    ids = [made(client, grid={"period": [10, number]})["run_id"] for number in (20, 30, 40)]
    restarted(service)
    assert [item["sweep_id"] for item in client.get(BASE).json()["items"]] == ids[:0:-1]
    refused = client.get(f"{BASE}/{ids[0]}")
    assert refused.status_code == 404 and "只留最近 2 次" in refused.json()["detail"]
    with sqlite3.connect(tmp_path / "bt" / "backtest_history.db") as conn:
        assert conn.execute("SELECT COUNT(*) FROM kept_sweeps").fetchone() == (2,)


def test_prices_that_were_updated_since_are_named(client, service, frames):  # noqa: F811
    before = made(client, tickers=["600519", "00700"])
    restarted(service)
    changed = simulation.open_store()
    frame = frames["HKG:00700"].copy()
    frame.loc["2025-03-03":"2025-03-07", ["open", "high", "low", "close"]] *= 0.9
    changed.delete_symbol("HKG:00700")
    frames["HKG:00700"] = frame
    service.load_market(service.plan(parse_spec({"ticker": "00700", "preset": "ma_trend", "period": "3y", "warmup": 90})))
    after = client.get(f"{BASE}/{before['run_id']}").json()
    assert after["data_changed"] == {"tickers": ["HKG:00700"]} and "的行情后来更新过" in after["note"] and after["result"] == before["result"]
    # An older program.
    with sqlite3.connect(service.history_factory().db_path) as conn:
        conn.execute("UPDATE kept_sweeps SET engine_version = '3.0.0-old'")
    older = client.get(f"{BASE}/{before['run_id']}").json()
    assert older["engine_version"] == "3.0.0-old" and "旧版程序（3.0.0-old）" in older["note"]
    english = client.get(f"{BASE}/{before['run_id']}", headers={"Accept-Language": "en"}).json()
    assert english["status"] == "completed"


def test_a_search_that_could_not_be_kept_says_so_and_can_be_kept_later(client, service, monkeypatch):  # noqa: F811
    """The whole disk was full: the page showed the search as if it were in the records, and after a restart it was gone (s1-4)."""
    real, broken = kept.keep, [sqlite3.OperationalError("database or disk is full")]

    def full(*args, **more):
        if broken:
            raise broken[0]
        return real(*args, **more)
    monkeypatch.setattr(kept, "keep", full)
    said, searches = made(client), backtest_sweeps.searches()
    note = "这次找参数没有存下来：磁盘可能满了。程序重启后就没有了。"
    assert (said["status"], said["save_note"], said["can_save"], said["made_at"]) == ("completed", note, True, None) and said["result"]
    assert [(item["kept"], item["status"]) for item in client.get(BASE).json()["items"]] == [(False, "completed")]
    with pytest.raises(UserError) as still:
        searches.save(said["run_id"])
    assert still.value.status == 507 and still.value.message == note and searches.opened(said["run_id"])["can_save"]
    broken.clear()
    now = searches.save(said["run_id"])
    assert (now["save_note"], now["can_save"], now["made_at"]) == (None, False, said["created_at"])
    assert [item["kept"] for item in client.get(BASE).json()["items"]] == [True] and searches.save("nothing") is None
    restarted(service)
    again = client.get(f"{BASE}/{said['run_id']}").json()
    assert again["result"] == said["result"] and again["save_note"] is None and again["can_save"] is False
    assert backtest_sweeps.searches().save(said["run_id"])["status"] == "completed", "what is kept already stays so"


def test_the_note_is_there_as_soon_as_the_search_is_done(client, monkeypatch):  # noqa: F811
    """The page asks no more once it reads completed."""
    first, real = [], RunTask.update

    def update(self, **fields):
        real(self, **fields)
        if self.kind == "sweep" and self.status == "completed":
            first.append(self.save_note)
    monkeypatch.setattr(RunTask, "update", update)
    monkeypatch.setattr(kept, "keep", lambda *args, **more: (_ for _ in ()).throw(PermissionError(13, "no")))
    made(client)
    assert first and first[0] == "这次找参数没有存下来：数据文件夹不能写入。程序重启后就没有了。"


def test_a_search_is_not_kept_while_it_runs_or_by_a_demonstration(client, service, monkeypatch):  # noqa: F811
    said, searches = made(client), backtest_sweeps.searches()
    monkeypatch.setenv("TRACKER_DEMO_MODE", "1")
    with pytest.raises(UserError) as demo:
        searches.save(said["run_id"])
    monkeypatch.delenv("TRACKER_DEMO_MODE")
    task = searches.registry.get(said["run_id"])
    task.status = "running"
    with pytest.raises(UserError) as early:
        searches.save(said["run_id"])
    task.status = "completed"
    assert (demo.value.status, early.value.status) == (403, 409)


def test_new_days_are_no_change(client, service, frames):  # noqa: F811
    before = made(client)
    restarted(service)
    more = wave(end="2026-12-04")
    more.loc[frames["SHA:600519"].index] = frames["SHA:600519"]
    frames["SHA:600519"] = more
    import datetime
    service.today = lambda: datetime.date(2026, 12, 7)
    service.load_market(service.plan(parse_spec({"ticker": "600519", "preset": "ma_trend", "period": "3y"})))
    assert client.get(f"{BASE}/{before['run_id']}").json()["data_changed"] is None


def test_the_best_run_knows_its_unseen_part_and_has_the_index(client, service):  # noqa: F811
    stock = made(client)["result"]["tickers"][0]
    best, row, test = service.registry.get(stock["best_run"]["run_id"]), stock["rows"][0], stock["test"]
    check = checks_of(best)["out_of_sample"]
    ahead = (row["test"]["total_return"] - row["test"]["same_exposure_return"]) * 100
    assert f"在挑选时没见过的 {test['start']} 到 {test['end']} 里" in check["text"] and f"{abs(ahead):.1f} 个百分点" in check["text"]
    assert check["status"] == ("ok" if ahead > 0 else "warn") and best.result["core"]["index"] is not None
    assert best.snapshot()["request"] == stock["best_run"]["request"] and best.saved is False


@pytest.mark.parametrize("method", [{"preset": "ma_trend", "grid": {"period": [10, 20, 60]}}, {"rule": RULE, "grid": {"/entry/right/period": [10, 20, 60]}},
                                    {"code": CODE, "grid": {"fast": [5, 10, 15]}}], ids=["a preset", "a rule", "code"])
def test_a_run_opened_from_a_row_knows_what_the_search_found(client, service, monkeypatch, method):  # noqa: F811
    monkeypatch.setenv("TRACKER_ALLOW_CUSTOM_STRATEGIES", "1")
    search = made(client, **{"preset": None, **method})
    stock = search["result"]["tickers"][0]
    what = {key: value for key, value in method.items() if key != "grid"}

    def opened(row, **more):
        body = {"ticker": "600519", **what, "params": {key: row["params"][key] for key in method["grid"]}, "period": "3y", "sweep_id": search["run_id"], "save": False, **more}
        return checks_of(service.start(service.plan(parse_spec(body))))["out_of_sample"]
    first, last = opened(stock["rows"][0]), opened(stock["rows"][-1])
    assert first["status"] in ("ok", "warn") and "在挑选时没见过的" in first["text"]
    assert last["status"] == "skipped" and "不是训练期选出的第一名" in last["text"]
    plain = "没有留出一段没见过的数据来检验。"
    assert opened(stock["rows"][0], slippage_pct=0.004)["text"] == plain, "other costs: the search did not make this run"
    assert opened(stock["rows"][0], sweep_id="gone")["text"] == plain and \
        opened(stock["rows"][0], period="custom", start_date="2026-02-02", end_date="2026-11-13")["text"] == plain


def test_a_search_that_is_going_on_is_in_the_list_and_not_forgotten(client, service, monkeypatch):  # noqa: F811
    begun, go = threading.Event(), threading.Event()
    load = service.load_market
    monkeypatch.setattr(service, "load_market", lambda plan, **more: (begun.set(), go.wait(20)) and load(plan, **more))
    sweep_id = client.post(BASE, json=BODY).json()["sweep_id"]
    assert begun.wait(20)
    [item] = client.get(BASE).json()["items"]
    said = client.get(f"{BASE}/{sweep_id}").json()
    refused = client.delete(f"{BASE}/{sweep_id}")
    go.set()
    assert item["status"] == "running" and item["text"] is None and refused.status_code == 409 and said["stage_text"].startswith("正在试 ") and said["made_at"] is None
    assert backtest_sweeps.searches().registry.get(sweep_id).done_event.wait(600)


def test_a_kept_search_is_english_on_an_english_page(client, service):  # noqa: F811
    from core.texts import current, spoken
    sweep_id = made(client)["run_id"]
    restarted(service)
    token = current.set("en")
    try:
        found = backtest_sweeps.searches().opened(sweep_id)
        found["result"] = {**found["result"], "tickers": [{**row, "best_run": None} for row in found["result"]["tickers"]]}
        assert chinese_in(spoken(found)) == {} and chinese_in(spoken(backtest_sweeps.searches().listed())) == {}
    finally:
        current.reset(token)


def test_the_demo_keeps_them_in_memory(monkeypatch, tmp_path):
    monkeypatch.setenv("TRACKER_DEMO_MODE", "1")
    monkeypatch.setenv("TRACKER_BACKTEST_DIR", str(tmp_path / "bt"))
    monkeypatch.setattr(kept, "_memory", type(kept._memory)())
    assert kept.keep("one", "2026-01-02", item={"sweep_id": "one"}, result={"tickers": []}, request={}, made={}) is None
    assert kept.items() == [{"sweep_id": "one"}] and kept.read("one")["result"] == {"tickers": []} and kept.forget("one") is True and kept.items() == []
    assert not (tmp_path / "bt").exists()
