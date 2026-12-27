"""What becomes of a run after its numbers are there: checks that were cut short are made up, a run that could not be kept says so, and the list of
records says when the prices have changed since (offline)."""
import json
import sqlite3
import threading

import pandas as pd
import pytest

from backend.api import backtest
from backtesting import checks as run_checks, data_since, simulation, storage
from backtesting.history import BacktestHistoryStore
from backtesting.service import parse_spec
from tests.backtesting.test_run_checks import CHEAT, GOOD, client  # noqa: F401  (fixtures)
from tests.backtesting.test_run_sums import finished, loader, service  # noqa: F401  (fixtures)
from tests.backtesting.waiting import ended

BASE = "/api/backtest"
BODY = {"ticker": "600519", "preset": "ma_trend", "period": "3y"}


@pytest.fixture(autouse=True)
def the_list_waits(monkeypatch):
    """What the list of records can say is what is tested here, not how much of it a busy machine works out in 0.4 s."""
    monkeypatch.setattr(data_since, "LONGEST", 600.0)


def begun(body):
    task = backtest.SERVICE.start(backtest.SERVICE.plan(parse_spec(body)))
    assert ended(task) and task.status == "completed", task.error
    return task


def cut_short(monkeypatch, body):
    """A kept run whose checks were stopped before the first of them was done, as another run does that takes its place on the page."""
    go, real = threading.Event(), run_checks.Checks.answer if "code" in body else run_checks.Checks.slipped
    name = real.__name__

    def held(self, *args):
        go.wait(600)
        real(self, *args)
    monkeypatch.setattr(run_checks.Checks, name, held)
    task = begun(body)
    task.stop_checks.set()
    go.set()
    assert ended(task, task.checks_done)
    monkeypatch.setattr(run_checks.Checks, name, real)
    return task


def made_up(client, run_id):  # noqa: F811
    answer = client.post(f"{BASE}/runs/{run_id}/checks")
    assert answer.status_code == 202, answer.text
    assert answer.json()["result"] is None and answer.json()["run_id"] == run_id
    task = backtest.SERVICE.registry.get(run_id)
    assert ended(task, task.checks_done)
    return client.get(f"{BASE}/runs/{run_id}/trust").json()


# -- A8 ------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("restarted", [False, True])
def test_checks_that_were_cut_short_are_made_up(client, monkeypatch, restarted):  # noqa: F811
    whole = begun(BODY)
    assert ended(whole, whole.checks_done) and whole.checks is None
    task = cut_short(monkeypatch, {**BODY, "warmup": whole.plan.warmup, "capital": 100_001})
    if restarted:
        backtest.SERVICE.registry.clear()
    opened = client.get(f"{BASE}/runs/{task.id}?view=page").json()
    assert opened["checks"]["state"] == "stopped" and opened["checks"]["done"] < opened["checks"]["total"] and opened["result"]["robust"] is None
    numbers = {name: opened["result"][name] for name in ("facts", "core", "series", "trades")}
    said = made_up(client, task.id)
    assert said["checks"] is None and said["robust"] and [step["times"] for step in said["costs"]["by_slippage"]] == [0, 1, 2, 3]
    after = client.get(f"{BASE}/runs/{task.id}?view=page").json()
    assert {name: after["result"][name] for name in numbers} == numbers, "the numbers stay as they were"
    backtest.SERVICE.registry.clear()
    kept = client.get(f"{BASE}/runs/{task.id}?view=page").json()
    assert kept["checks"] is None and kept["result"]["robust"] == after["result"]["robust"], "and the record has it"
    assert "checks_left" not in json.dumps(BacktestHistoryStore().get_run(task.id)["result"])
    assert client.post(f"{BASE}/runs/{task.id}/checks").json()["checks"] is None, "nothing is left: nothing is done"


def test_own_code_that_looks_ahead_is_found_when_its_record_is_opened(client, monkeypatch):  # noqa: F811
    """The checker's case: the run was replaced before its look-ahead test had an answer, and stayed in the records."""
    monkeypatch.setenv("TRACKER_ALLOW_CUSTOM_STRATEGIES", "1")
    task = cut_short(monkeypatch, {"ticker": "600519", "code": CHEAT, "period": "3y", "save": True})
    backtest.SERVICE.registry.clear()
    before = client.get(f"{BASE}/runs/{task.id}?view=page").json()
    assert before["checks"]["state"] == "stopped" and next(row for row in before["result"]["trust"]["checks"] if row["id"] == "lookahead")["status"] == "unknown"
    said = made_up(client, task.id)
    assert next(row for row in said["trust"]["checks"] if row["id"] == "lookahead")["status"] == "bad" and said["trust"]["verdict"] == "bad"
    row = next(row for row in client.get(f"{BASE}/history").json()["runs"] if row["run_id"] == task.id)
    assert row["trust"] == "bad", "the list says it as well"


def test_honest_own_code_gets_its_answer(client, monkeypatch):  # noqa: F811
    monkeypatch.setenv("TRACKER_ALLOW_CUSTOM_STRATEGIES", "1")
    task = cut_short(monkeypatch, {"ticker": "600519", "code": GOOD, "period": "3y", "save": True})
    backtest.SERVICE.registry.clear()
    known = {row["id"]: row["status"] for row in made_up(client, task.id)["trust"]["checks"]}
    assert known["lookahead"] == known["repeat"] == "ok"


def test_checks_are_not_made_up_on_other_prices(client, monkeypatch):  # noqa: F811
    task = cut_short(monkeypatch, BODY)
    backtest.SERVICE.registry.clear()
    with simulation.open_store().connect() as conn:
        conn.execute("UPDATE daily_bars SET close = close + 0.01 WHERE symbol = 'SHA:600519' AND date = ?", (task.result["series"]["dates"][-40],))
    refused = client.post(f"{BASE}/runs/{task.id}/checks")
    assert refused.status_code == 409 and "行情和当时不一样了" in refused.json()["detail"]
    assert client.get(f"{BASE}/runs/{task.id}").json()["checks"]["state"] == "stopped", "and it stays as it is"
    monkeypatch.setattr("backtesting.service.ENGINE_VERSION", "9.9.9")
    assert "旧版程序" in client.post(f"{BASE}/runs/{task.id}/checks").json()["detail"]


def test_checks_of_what_is_not_there(client):  # noqa: F811
    assert client.post(f"{BASE}/runs/nothing1/checks").status_code == 404


def test_a_run_the_service_died_with_is_made_up_too(client, monkeypatch):  # noqa: F811
    """The record is written before the checks begin: it says from then on that they are not done."""
    go = threading.Event()
    monkeypatch.setattr(run_checks.Checks, "slipped", lambda self, *args: go.wait(600))
    task = begun(BODY)
    left = BacktestHistoryStore().get_run(task.id)["result"]["checks_left"]
    assert left["done"] == 0 < left["total"]
    go.set()
    assert ended(task, task.checks_done)


# -- S7 ------------------------------------------------------------------------------------------------------------

class Full(BacktestHistoryStore):
    def save_run(self, *args, **kwargs):
        raise sqlite3.OperationalError("database or disk is full")


def test_a_run_that_could_not_be_kept_says_so(client, monkeypatch):  # noqa: F811
    real = backtest.SERVICE.history_factory
    monkeypatch.setattr(backtest.SERVICE, "history_factory", lambda: Full())
    task = begun(BODY)
    said = client.get(f"{BASE}/runs/{task.id}?view=page").json()
    assert (said["status"], said["saved_to_history"], said["save_note"]) == ("completed", False, "这次回测没有存下来：磁盘可能满了。程序重启后就没有了。")
    again = client.post(f"{BASE}/runs/{task.id}/save")
    assert again.status_code == 507 and "磁盘可能满了" in again.json()["detail"]
    monkeypatch.setattr(backtest.SERVICE, "history_factory", real)
    assert client.post(f"{BASE}/runs/{task.id}/save").status_code == 200
    said = client.get(f"{BASE}/runs/{task.id}?view=page").json()
    assert said["saved_to_history"] is True and said["save_note"] is None
    assert begun({**BODY, "save": False}).snapshot()["save_note"] is None, "nobody wanted to keep it"


@pytest.mark.parametrize("raised, said", [
    (sqlite3.OperationalError("database or disk is full"), "磁盘可能满了"), (sqlite3.OperationalError("disk I/O error"), "磁盘可能满了"),
    (OSError(28, "No space left on device"), "磁盘可能满了"), (OSError(27, "File too large"), "磁盘可能满了"),
    (sqlite3.OperationalError("attempt to write a readonly database"), "数据文件夹不能写入"), (PermissionError(13, "x"), "数据文件夹不能写入"),
    (sqlite3.OperationalError("database is locked"), "数据文件正被另一个程序占用"), (sqlite3.DatabaseError("database disk image is malformed"), "数据文件损坏了"),
    (ConnectionError("refused"), None), (TimeoutError("x"), None), (ValueError("full"), None), (OSError(2, "no such file"), None),
    (sqlite3.OperationalError("no such column: x"), None), (None, None)])
def test_what_kept_something_from_being_written(raised, said):
    assert storage.why_not_written(raised) == said
    if raised is not None:
        try:
            raise RuntimeError("wrapped") from raised
        except RuntimeError as exc:
            assert storage.why_not_written(exc) == said


def test_a_new_stock_on_a_full_disk_is_not_the_fault_of_the_source(client, monkeypatch):  # noqa: F811
    from backtesting.data.store import DataStore

    def full(self, *args, **kwargs):
        raise sqlite3.OperationalError("database or disk is full")
    monkeypatch.setattr(DataStore, "save_daily", full)
    task = backtest.SERVICE.start(backtest.SERVICE.plan(parse_spec(BODY)))
    assert ended(task) and task.status == "failed"
    assert (task.error["status"], task.error["message"]) == (507, "行情没有存下来，所以没有回测：磁盘可能满了。")


def test_an_update_on_a_full_disk_says_so(monkeypatch, tmp_path):
    from backtesting.data.store import DataStore
    from backtesting.data.updates import UpdateService
    from tests.fake_market import TICKER, World
    world = World(monkeypatch, tmp_path)
    updates = UpdateService(lambda: world.repo, lambda: world.moment)

    def full(self, *args, **kwargs):
        raise sqlite3.OperationalError("database or disk is full")
    monkeypatch.setattr(DataStore, "save_daily", full)
    [item] = updates.wait(updates.start([TICKER])["id"], 600)["items"]
    assert (item["status"], item["message"]) == ("failed", "没有存下来：磁盘可能满了。已经存的行情没有变。")


# -- A14 -----------------------------------------------------------------------------------------------------------

def marks(client):  # noqa: F811
    return {row["run_id"]: row["data_changed"] for row in client.get(f"{BASE}/history").json()["runs"]}


@pytest.fixture
def prices(loader):  # noqa: F811
    """The invented sources, as they were again afterwards."""
    before = dict(loader.stocks)
    yield loader.stocks
    loader.stocks.update(before)


def corrected(prices, ticker, first, last):
    """The source sends others from now on, and the stored ones are gone."""
    frame, events = prices[ticker]
    frame = frame.copy()
    frame.loc[first:last, ["open", "high", "low", "close"]] *= 0.97
    prices[ticker] = (frame.round(2), events)
    simulation.open_store().delete_symbol(ticker)


def test_the_list_says_which_records_were_made_with_other_prices(client, service, prices):  # noqa: F811
    old, other = begun(BODY), begun({**BODY, "ticker": "00700"})
    assert ended(old, old.checks_done) and ended(other, other.checks_done)
    assert marks(client) == {old.id: False, other.id: False}
    corrected(prices, "SHA:600519", "2025-02-03", "2025-03-28")
    assert marks(client)[old.id] is None, "nothing is stored: nobody can tell"
    new = begun({**BODY, "capital": 200_000})
    assert ended(new, new.checks_done)
    assert marks(client) == {old.id: True, new.id: False, other.id: False}
    assert client.get(f"{BASE}/runs/{old.id}?view=page").json()["data_changed"]["days"] == 40


def test_fewer_days_before_the_start_are_no_change(client, service):  # noqa: F811
    long = begun({**BODY, "warmup": 200})
    assert ended(long, long.checks_done)
    simulation.open_store().delete_symbol("SHA:600519")
    short = begun({**BODY, "warmup": 20, "capital": 200_000})
    assert ended(short, short.checks_done)
    assert marks(client) == {long.id: False, short.id: False} and client.get(f"{BASE}/runs/{long.id}?view=page").json()["data_changed"] is None


def test_a_long_list_does_not_wait_for_all_of_them(client, monkeypatch):  # noqa: F811
    """What takes too long is worked out beside the answer and is there the next time; what is known is not worked out again."""
    ids = [begun({**BODY, "capital": 100_000 + number}).id for number in range(3)]
    looked, real = [], data_since._look
    monkeypatch.setattr(data_since, "_known", type(data_since._known)())
    monkeypatch.setattr(data_since, "_look", lambda row, *more: looked.append(row[0]) or real(row, *more))
    monkeypatch.setattr(data_since, "LONGEST", -1.0)
    assert marks(client) == dict.fromkeys(ids)
    data_since._worker.join(600)
    assert marks(client) == dict.fromkeys(ids, False) and sorted(looked) == sorted(ids), "each once"


def test_a_search_opened_again_names_the_stock_whose_prices_changed(client, service, prices, monkeypatch):  # noqa: F811
    """The checker's case: deleted, and run again with a shorter average before the start; the search looked back further."""
    from backend.api import backtest_sweeps
    monkeypatch.setattr(backtest_sweeps, "_SWEEPS", None)
    body = {"tickers": ["600519"], "preset": "ma_trend", "grid": {"period": [10, 20, 60]}, "period": "3y", "train_ratio": 0.7, "metric": "sharpe_ratio"}
    started = client.post(f"{BASE}/sweeps", json=body).json()
    task = backtest_sweeps.searches().registry.get(started["sweep_id"])
    assert ended(task) and task.status == "completed", task.error
    url = f"{BASE}/sweeps/{started['sweep_id']}"
    assert client.get(url).json()["data_changed"] is None
    simulation.open_store().delete_symbol("SHA:600519")
    begun({**BODY, "params": {"period": 5}})
    assert client.get(url).json()["data_changed"] is None, "the same prices, with fewer days before the start"
    corrected(prices, "SHA:600519", "2025-02-03", "2025-03-28")
    begun({**BODY, "params": {"period": 5}})
    assert client.get(url).json()["data_changed"] == {"tickers": ["SHA:600519"]}
    assert pd.Timestamp("2025-02-03").dayofweek == 0
