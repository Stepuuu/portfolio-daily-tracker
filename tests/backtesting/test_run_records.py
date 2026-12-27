"""Saved runs: the list, records of older versions, several beside each other, and runs made again."""
import gzip
import json
import sqlite3
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.api import backtest
from backtesting import history
from backtesting.service import parse_spec
from tests.backtesting.contract_sums import adds_up
from tests.backtesting.shapes import differences, example
from tests.backtesting.test_gate4_history import write_v321
from tests.backtesting.test_run_checks import GOOD
from tests.backtesting.test_run_sums import finished, loader, service  # noqa: F401  (fixtures)

#: The whole history file of two runs, written by version 4.2.0 (invented prices): 均线趋势 on SHA:600519 and sma_cross on HKG:00700.
SAVED_BY_V420 = Path(__file__).with_name("saved_by_v420.sql.gz")


def file_of(tmp_path):
    folder = tmp_path / "bt"
    folder.mkdir(exist_ok=True)
    return folder / "backtest_history.db"


def write_v420(path):
    with sqlite3.connect(path) as conn:
        conn.executescript(gzip.decompress(SAVED_BY_V420.read_bytes()).decode("utf8"))


@pytest.fixture
def client(service, monkeypatch):  # noqa: F811
    monkeypatch.setattr(backtest, "SERVICE", service)
    app = FastAPI()
    app.include_router(backtest.router)
    return TestClient(app)


def listed(client, **query):
    answer = client.get("/api/backtest/history", params=query)
    assert answer.status_code == 200, answer.text
    return answer.json()


# ------------------------------------------------------------------ #
#  The list
# ------------------------------------------------------------------ #

BODIES = [
    {"ticker": "600519", "preset": "ma_trend", "period": "10y"},
    {"ticker": "600519", "preset": "ma_trend", "period": "3y", "params": {"period": 60}, "notes": "慢一点的均线"},
    {"ticker": "AAPL", "strategy": "sma_cross", "period": "5y"},
    {"ticker": "00700", "preset": "buy_and_hold", "period": "1y"},
]


@pytest.fixture
def runs(client, service):  # noqa: F811
    return [finished(service, body) for body in BODIES]


def test_the_list_has_what_a_row_shows_without_opening_a_result(client, runs, tmp_path):
    with sqlite3.connect(tmp_path / "bt" / "backtest_history.db") as conn:
        conn.execute("UPDATE backtest_runs SET result_json = 'no result at all'")
    said = listed(client)
    assert differences(example("GET /history"), said) == [] and said["total"] == 4
    assert [row["run_id"] for row in said["runs"]] == [task.id for task in reversed(runs)]
    for row, task in zip(reversed(said["runs"]), runs):
        facts, core = task.result["facts"], task.result["core"]
        assert row["total_return"] == facts["total_return"] and row["era"] == "current" and row["trust"] == task.result["trust"]["verdict"]
        assert row["excess"] == pytest.approx(core["strategy"]["total_return"] - core["hold"]["total_return"], abs=1e-6)
        assert row["sharpe"] == pytest.approx(core["strategy"]["sharpe"] or 0, abs=1e-4) or core["strategy"]["sharpe"] is None
        assert 2 <= len(row["spark"]) <= 40 and row["spark"][0] == 1 and row["spark"][-1] == pytest.approx(1 + facts["total_return"], abs=0.02)
    assert [row["title"] for row in said["runs"]][-1].endswith(" · 均线趋势 20") and "均线天数" in said["runs"][-1]["params_text"]


def test_the_list_is_searched_and_sorted(client, runs):
    ids = [task.id for task in runs]

    def found(**query):
        said = listed(client, **query)
        assert said["total"] == len(said["runs"]) or query.get("limit")
        return [row["run_id"] for row in said["runs"]]
    assert found(q="均线趋势") == [ids[1], ids[0]] and found(q="慢一点") == [ids[1]] and found(q="均线 慢一点") == [ids[1]]
    assert found(q="600519") == [ids[1], ids[0]] == found(ticker="SHA:600519") == found(ticker="600519")
    assert found(q="100%") == [] == found(q="_____"), "a search for a sign is a search for that sign"
    assert found(strategy="ma_trend") == [ids[1], ids[0]] and found(strategy="sma_cross") == [ids[2]]
    by = {task.id: task.result for task in runs}
    assert found(sort="-return") == sorted(ids, key=lambda one: -by[one]["facts"]["total_return"])
    assert found(sort="drawdown") == sorted(ids, key=lambda one: -by[one]["facts"]["max_drawdown"])
    assert found(sort="run_date; DROP TABLE backtest_runs") == list(reversed(ids))
    assert found(limit=2) == [ids[3], ids[2]] and found(limit=2, offset=2) == [ids[1], ids[0]] and listed(client, limit=2)["total"] == 4
    assert client.post(f"/api/backtest/history/{ids[0]}/star").json()["starred"] is True
    assert found(starred=1) == [ids[0]] and found(starred="true") == [ids[0]]
    assert client.delete(f"/api/backtest/history/{ids[0]}").status_code == 200 and found(starred=1) == [] and found() == [ids[3], ids[2], ids[1]]


def test_what_is_written_after_the_checks_leaves_the_owners_marks_alone(service, client):  # noqa: F811
    task = finished(service, {"ticker": "600519", "preset": "ma_trend", "period": "3y"})
    store = history.open_history()
    store.toggle_star(task.id)
    client.put(f"/api/backtest/history/{task.id}/notes", json={"notes": "我的话"})
    store.update_reflection(task.id, {"analysis": "解读"})
    changed = {**store.get_run(task.id)["result"], "trust": {**task.result["trust"], "verdict": "bad"}}
    from backtesting.run_result import stored
    assert store.update_result(task.id, stored(changed)) is True
    [row] = store.list_runs()
    assert row["trust"] == "bad" and row["starred"] == 1 and row["notes"] == "我的话"
    kept = store.get_run(task.id)
    assert kept["reflection"]["analysis"] == "解读" and kept["result"]["trust"]["verdict"] == "bad"
    assert store.update_result("nothing", stored(changed)) is False


# ------------------------------------------------------------------ #
#  Records of older versions
# ------------------------------------------------------------------ #

def test_the_file_of_an_older_version_loses_no_row_and_gains_the_columns(tmp_path, monkeypatch):
    monkeypatch.setenv("TRACKER_BACKTEST_DIR", str(tmp_path / "bt"))
    path = file_of(tmp_path)
    write_v420(path)
    with sqlite3.connect(path) as conn:
        names = [row[1] for row in conn.execute("PRAGMA table_info(backtest_runs)")]
        before = conn.execute(f"SELECT {', '.join(names)} FROM backtest_runs ORDER BY run_id").fetchall()
    for _ in range(2):                                       # opening it again changes nothing
        history.open_history()
    with sqlite3.connect(path) as conn:
        assert conn.execute(f"SELECT {', '.join(names)} FROM backtest_runs ORDER BY run_id").fetchall() == before and len(before) == 2
        assert {"spark", "params_text", "title", "trust", "excess", "source_sha256"} <= {row[1] for row in conn.execute("PRAGMA table_info(backtest_runs)")}


def test_the_list_shows_older_runs_as_such(client, tmp_path):
    write_v420(file_of(tmp_path))
    rows = {row["ticker"]: row for row in listed(client)["runs"]}
    assert set(rows) == {"SHA:600519", "HKG:00700"}
    for row in rows.values():
        assert row["era"] == "legacy" and row["trust"] == "bad" and row["spark"] is None and row["title"].startswith(row["ticker"].split(":")[1] + " · ")
    assert "均线天数 20 日" in rows["SHA:600519"]["params_text"] and rows["SHA:600519"]["notes"] == "早先的记录"
    assert differences(example("GET /history"), listed(client)) == []


@pytest.mark.parametrize("ticker", ["SHA:600519", "HKG:00700"])
def test_a_run_of_an_older_version_opens_on_the_same_page(client, tmp_path, ticker):
    write_v420(file_of(tmp_path))
    [row] = listed(client, ticker=ticker)["runs"]
    said = client.get(f"/api/backtest/runs/{row['run_id']}", params={"view": "page"}).json()
    page = said["result"]
    assert said["status"] == "completed" and page["schema"] == 3 and page["era"] == "legacy" and page["trust"]["verdict"] == "bad"
    unlike = differences(example("GET /runs/{id}?view=page")["result"], page)
    assert [text for text in unlike if ".missing." not in text and not text.startswith((".settings[", ".source."))] == []
    assert page["facts"]["total_return"] == row["total_return"] and len(page["series"]["dates"]) > 60
    assert page["series"]["window"] == 0 and page["price_mode"] == "qfq" and page["settings"]
    whole = client.get(f"/api/backtest/runs/{row['run_id']}").json()["result"]
    assert whole["equity"] and whole["prices"] and [point["net_value"] for point in whole["equity"]] == pytest.approx(
        [value / page["series"]["capital"] for value in page["series"]["equity"]], abs=1e-5)
    wins = [trade for trade in page["trades"] if not trade["open"]]
    assert len(wins) == page["core"]["strategy"]["closed_trades"]


def test_a_record_of_v321_opens_too(client, tmp_path):
    write_v321(file_of(tmp_path))
    page = client.get("/api/backtest/runs/old-run", params={"view": "page"}).json()["result"]
    assert page["era"] == "legacy" and page["trust"]["verdict"] == "bad" and page["core"]["strategy"]["total_return"] == 0.12
    assert page["core"]["hold"] is None and page["series"]["dates"] == ["2024-01-02", "2024-03-01", "2024-06-28", "2024-12-31"]
    json.dumps(page, allow_nan=False)


def test_an_older_run_made_again_says_that_the_two_cannot_be_compared(client, service, tmp_path):  # noqa: F811
    write_v420(file_of(tmp_path))
    [row] = listed(client, ticker="SHA:600519")["runs"]
    old = client.get(f"/api/backtest/runs/{row['run_id']}", params={"view": "page"}).json()["result"]
    again = {}
    for prices in ("same", "real"):
        started = client.post(f"/api/backtest/history/{row['run_id']}/rerun", json={"save": True, "prices": prices})
        assert started.status_code == 202, started.text
        task = service.registry.get(started.json()["run_id"])
        assert task.done_event.wait(60) and task.status == "completed", task.error
        assert task.checks_done.wait(60)
        again[prices] = task.result
        assert [item["code"] for item in task.result["caveats"] if item["code"] in ("not_comparable", "data_changed", "data_unverified")] == ["not_comparable"]
        assert task.result["rerun"]["comparable"] is False and task.result["rerun"]["of"] == row["run_id"]
        adds_up(task.result, prices)
    assert again["same"]["price_mode"] == "qfq" and again["real"]["price_mode"] == "real"
    assert again["real"]["facts"]["first_date"] == old["facts"]["first_date"] and again["real"]["facts"]["capital"] == old["facts"]["capital"]
    assert client.post(f"/api/backtest/history/{row['run_id']}/rerun", json={"prices": "vendor"}).status_code == 422


# ------------------------------------------------------------------ #
#  Several beside each other, and made again
# ------------------------------------------------------------------ #

def test_runs_beside_each_other_say_what_differs(client, runs, service, tmp_path):  # noqa: F811
    first, second, apple, _ = runs
    unsaved = finished(service, {"ticker": "600519", "preset": "ma_trend", "period": "10y", "params": {"period": 30}, "save": False})
    said = client.get("/api/backtest/history/overlay", params={"ids": f"{first.id},{unsaved.id}"}).json()
    unlike = differences(example("GET /history/overlay"), said)
    assert [text for text in unlike if ".missing." not in text and ".settings[" not in text and ".source" not in text] == []
    assert [run["run_id"] for run in said["runs"]] == [first.id, unsaved.id] and said["missing"] == [] and said["warnings"] == []
    assert [(row["key"], row["values"]) for row in said["differences"] if row["label"] == "均线天数"] == [("period", ["20 日", "30 日"])]
    assert "本金" not in {row["label"] for row in said["differences"]}
    for run, task in zip(said["runs"], (first, unsaved)):
        assert run["net"][0] == 1 and run["dates"][0] == task.result["facts"]["base_date"] and len(run["net"]) == len(run["dates"])
        assert run["title"].startswith("均线趋势 ") and run["core"]["total_return"] == task.result["facts"]["total_return"]

    said = client.get("/api/backtest/history/overlay", params={"ids": f"{second.id},{apple.id},gone"}).json()
    assert said["missing"] == ["gone"] and any("日期" in text for text in said["warnings"]) and any("货币" in text for text in said["warnings"])
    assert {row["key"] for row in said["differences"]} >= {"ticker", "method"}
    for ids in ("", first.id, ",".join("abcdef")):
        assert client.get("/api/backtest/history/overlay", params={"ids": ids}).status_code == 422


def test_an_older_run_beside_a_new_one_is_warned_about(client, runs, tmp_path):
    path = tmp_path / "bt" / "backtest_history.db"
    write_v420(tmp_path / "old.db")
    with sqlite3.connect(tmp_path / "old.db") as old, sqlite3.connect(path) as conn:
        names = [row[1] for row in old.execute("PRAGMA table_info(backtest_runs)")]
        [values] = old.execute(f"SELECT {', '.join(names)} FROM backtest_runs WHERE ticker = 'SHA:600519'").fetchall()
        conn.execute(f"INSERT INTO backtest_runs ({', '.join(names)}) VALUES ({', '.join('?' * len(names))})", values)
    said = client.get("/api/backtest/history/overlay", params={"ids": f"{runs[0].id},{values[names.index('run_id')]}"}).json()
    assert [run["era"] for run in said["runs"]] == ["current", "legacy"] and any("旧版本" in text for text in said["warnings"])


def test_a_run_made_again_is_the_same_run(client, service):  # noqa: F811
    for body in ({"ticker": "600519", "preset": "ma_trend", "period": "5y", "dividend_tax": "none", "cash_rate": "market"},
                 {"ticker": "AAPL", "code": GOOD, "params": {"fast": 7}, "period": "3y", "dividend_tax": 0.1, "reinvest_dividends": True, "save": True},
                 {"ticker": "00700", "strategy": "rsi_mean_reversion", "period": "3y", "adjust": "qfq", "capital": 300_000}):
        first = finished(service, body)
        started = client.post(f"/api/backtest/history/{first.id}/rerun")
        assert started.status_code == 202, started.text
        again = service.registry.get(started.json()["run_id"])
        assert again.done_event.wait(60) and again.status == "completed", again.error
        assert again.checks_done.wait(120)
        for part in ("core", "series", "trades", "events", "settings", "price_mode"):
            assert json.dumps(again.result[part]) == json.dumps(first.result[part]), part
        rerun = again.result["rerun"]
        assert rerun["same_data"] is True and rerun["metrics_identical"] is True and rerun["same_strategy"] is True and rerun["comparable"] is True
        assert not {item["code"] for item in again.result["caveats"]} & {"data_changed", "strategy_changed", "settings_changed", "not_comparable"}


def test_own_code_is_not_run_again_while_it_is_switched_off(client, service, monkeypatch):  # noqa: F811
    first = finished(service, {"ticker": "AAPL", "code": GOOD, "period": "1y", "benchmark": "none", "save": True})
    monkeypatch.delenv("TRACKER_ALLOW_CUSTOM_STRATEGIES")
    refused = client.post(f"/api/backtest/history/{first.id}/rerun")
    assert refused.status_code == 403 and [item["field"] for item in refused.json()["errors"]] == ["code"]
    opened = client.get(f"/api/backtest/runs/{first.id}", params={"view": "page"})
    assert opened.status_code == 200 and opened.json()["result"]["source"]["code"] == GOOD, "it can still be read"


def test_what_the_other_parts_read_from_the_history(client, runs):
    assert history.runs_by_ticker() == {"SHA:600519": 2, "US:AAPL": 1, "HKG:00700": 1}
    last = history.last_runs()
    assert last["ma_trend"]["run_id"] == runs[1].id and last["sma_cross"]["total_return"] == runs[2].result["facts"]["total_return"]
    assert history.runs_by_source() == {}
    facts = runs[0].result["facts"]
    assert history.attempts("SHA:600519", facts["first_date"], facts["last_date"]) == 2, "the shorter one lies in it: it was tried on these days too"
    assert parse_spec({"ticker": "600519", "preset": "ma_trend", "period": "10y"}).period == "10y"


def test_a_saved_run_says_when_its_stored_bars_are_others_now(client, service, monkeypatch):  # noqa: F811
    from backtesting import data_since, simulation
    task = finished(service, {"ticker": "600519", "preset": "ma_trend", "period": "3y"})
    url, asked, real = f"/api/backtest/runs/{task.id}", [], data_since.changed
    monkeypatch.setattr(data_since, "changed", lambda *args: asked.append(1) or real(*args))

    def said():
        return client.get(url, params={"view": "page"}).json()["data_changed"]
    assert said() is None and asked == [], "the run read these bars itself"
    finished(service, {"ticker": "00700", "preset": "ma_trend", "period": "3y"})
    assert said() is None and len(asked) == 1 and said() is None and len(asked) == 1, "looked at again only when something was written"
    service.registry.clear()
    assert said() is None and len(asked) == 2, "the same after a restart"

    store, day = simulation.open_store(), task.result["series"]["dates"][-40]
    with store.connect() as conn:
        assert conn.execute("UPDATE daily_bars SET close = close + 0.01 WHERE symbol = 'SHA:600519' AND date = ?", (day,)).rowcount == 1
    assert said() == {"days": 1, "dates": [day]}
    first = task.result["events"][0]["date"]
    with store.connect() as conn:
        assert conn.execute("DELETE FROM corporate_actions WHERE symbol = 'SHA:600519' AND ex_date = ?", (first,)).rowcount == 1
    assert said() == {"days": 2, "dates": [first, day]}
    assert client.get(f"/api/backtest/runs/{task.id}").status_code == 200


def test_opening_a_saved_run_writes_nothing(client, service, tmp_path):  # noqa: F811
    task = finished(service, {"ticker": "AAPL", "preset": "ma_trend", "period": "1y"})
    service.registry.clear()
    folder = tmp_path / "bt"
    before = {path.name: (path.stat().st_mtime_ns, path.read_bytes()) for path in folder.iterdir()}
    url = f"/api/backtest/runs/{task.id}"
    for path in (url, f"{url}?view=page", f"{url}?figures=true", f"{url}/trust", f"{url}/export", f"{url}/export?format=json", "/api/backtest/history?q=AAPL",
                 f"/api/backtest/history/{task.id}", f"/api/backtest/history/overlay?ids={task.id},x", "/api/backtest/defaults?ticker=AAPL"):
        assert client.get(path).status_code == 200, path
    assert {path.name: (path.stat().st_mtime_ns, path.read_bytes()) for path in folder.iterdir()} == before
