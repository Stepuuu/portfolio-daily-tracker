"""One record for one run: a later run of the same settings takes the place of the older record. The address of the older one leads to the later one, and
nothing says of a record that was there that it had never been saved (f3-3, ruling 48)."""
import sqlite3

import pytest

from backtesting.history import BacktestHistoryStore
from backtesting.storage import for_reading, history_db_path
from tests.backtesting.test_kept_runs import PRESET, client, finished, loader, own_file, rows, service  # noqa: F401  (fixtures)

RUNS, HISTORY = "/api/backtest/runs", "/api/backtest/history"


def body(**more):
    return {**PRESET, **more}


def twice(service, **more):  # noqa: F811
    spec = body(**more)
    return finished(service, spec), finished(service, spec), spec


@pytest.fixture
def replaced(service, client):  # noqa: F811
    first, second, spec = twice(service)
    assert rows(client) == [second.id]
    return first.id, second.id, spec


def forget_the_process(service, *ids):  # noqa: F811
    """As after a restart: the registry knows none of them."""
    for run_id in ids:
        service.registry._tasks.pop(run_id, None)


@pytest.mark.parametrize("restarted", [False, True])
def test_the_older_address_leads_to_the_later_run(service, client, replaced, restarted):  # noqa: F811
    old, new, _ = replaced
    if restarted:
        forget_the_process(service, old, new)
    for path in (f"{RUNS}/{old}", f"{RUNS}/{old}?view=page", f"{RUNS}/{old}?include_result=false", f"{RUNS}/{old}/trust", f"{RUNS}/{old}/export", f"{HISTORY}/{old}"):
        answer = client.get(path)
        assert answer.status_code == 404 and answer.json()["replaced_by"] == new, path
        assert "同样的设置" in answer.json()["detail"] and "没有保存" not in answer.json()["detail"], path
    for path in (f"{RUNS}/{old}/save", f"{RUNS}/{old}/checks", f"{RUNS}/{old}/reflect", f"{HISTORY}/{old}/rerun"):
        answer = client.post(path)
        assert answer.status_code == 404 and answer.json()["replaced_by"] == new, path
    assert client.get(f"{RUNS}/{new}").status_code == 200 and rows(client) == [new], "and the later one is where it was"


def test_three_times(service, client):  # noqa: F811
    first, second, spec = twice(service)
    third = finished(service, spec)
    assert [client.get(f"{RUNS}/{task.id}").json()["replaced_by"] for task in (first, second)] == [third.id, third.id]


def test_a_deleted_record(service, client, replaced):  # noqa: F811
    old, new, _ = replaced
    client.delete(f"{HISTORY}/{new}")
    page = client.get(f"{RUNS}/{new}").json()
    assert page["status"] == "completed" and page["saved_to_history"] is False, "this process still has it: it can be kept again"
    assert client.post(f"{RUNS}/{new}/save").status_code == 200 and client.get(f"{RUNS}/{old}").json()["replaced_by"] is None
    client.delete(f"{HISTORY}/{new}"), forget_the_process(service, old, new)
    for run_id in (old, new):
        answer = client.get(f"{RUNS}/{run_id}")
        assert answer.status_code == 404 and answer.json()["replaced_by"] is None and "已经删除" in answer.json()["detail"]


def test_an_address_nobody_knows(client):  # noqa: F811
    answer = client.get(f"{RUNS}/nobody")
    assert answer.status_code == 404 and answer.json()["replaced_by"] is None
    assert "可能没有保存" in answer.json()["detail"] and "换成了后来" in answer.json()["detail"], "all it can be, not one of them"


def test_beside_each_other_the_later_one_takes_its_place(service, client, replaced):  # noqa: F811
    old, new, spec = replaced
    other = finished(service, {**spec, "ticker": "00700"})
    forget_the_process(service, old, new)
    answer = client.get(f"{HISTORY}/overlay?ids={old},{other.id}").json()
    assert [run["run_id"] for run in answer["runs"]] == [new, other.id] and answer["missing"] == []
    both = client.get(f"{HISTORY}/overlay?ids={old},{new},{other.id}").json()
    assert [run["run_id"] for run in both["runs"]] == [new, other.id], "once"


def test_the_newest_stored_run_of_a_strategy_is_asked_for_without_running(service, client):  # noqa: F811
    spec = {"ticker": "600519", "strategy": own_file()["id"], "period": "3y"}
    new = finished(service, spec).id
    other = finished(service, {**spec, "ticker": "00700"})
    before = len(service.registry._tasks)
    found = lambda **query: [row["run_id"] for row in client.get(HISTORY, params={"strategy": spec["strategy"], "limit": 1, **query}).json()["runs"]]       # noqa: E731
    assert found() == [other.id] and found(ticker="SHA:600519") == [new] and found(ticker="SHA:601318") == []
    listed = next(item for item in client.get("/api/backtest/strategies/library").json()["items"] if item["id"] == spec["strategy"])["last_run"]
    assert (listed["run_id"], listed["ticker"], listed["period"]) == (other.id, "HKG:00700", "3y") and "name" in listed
    assert len(service.registry._tasks) == before, "nothing was run"


def test_typed_days_are_the_period_of_the_last_run(service, client):  # noqa: F811
    spec = {"ticker": "600519", "strategy": own_file()["id"], "period": "custom", "start_date": "2024-01-02", "end_date": "2024-06-28"}
    finished(service, spec)
    last = next(item for item in client.get("/api/backtest/strategies/library").json()["items"] if item["id"] == spec["strategy"])["last_run"]
    assert "2024-01" in last["period"] and "至" in last["period"]


def test_a_file_of_an_earlier_version_is_read(tmp_path, service, client, replaced):  # noqa: F811
    """It has no such table; looking writes nothing."""
    old, _, _ = replaced
    forget_the_process(service, old)
    with sqlite3.connect(history_db_path()) as conn:
        conn.execute("DROP TABLE gone_runs")
    with for_reading():
        assert BacktestHistoryStore().fate(old) is None
    assert client.get(f"{RUNS}/{old}").status_code == 404
