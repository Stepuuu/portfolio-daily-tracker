"""Requests nobody means to send: they get an answer in words (4xx), never a 500, and nothing is said to be done that was not (offline)."""
import json

import pytest
from fastapi.testclient import TestClient

from backtesting import storage
from backtesting.history import BacktestHistoryStore

BASE = "/api/backtest"
LONG = "9" * 24


@pytest.fixture
def client(tmp_path, monkeypatch):
    from backend.main import app
    for name, value in (("TRACKER_BACKTEST_DIR", "bt"), ("PORTFOLIO_DIR", "portfolio"), ("TRACKER_LAB_DIR", "lab"), ("TRACKER_STRATEGY_DIR", "own")):
        monkeypatch.setenv(name, str(tmp_path / value))
    monkeypatch.setenv("TRACKER_LAB_ONLY", "1")
    monkeypatch.delenv("TRACKER_DEMO_MODE", raising=False)
    BacktestHistoryStore().save_run({"run_id": "kept1", "strategy_name": "x", "primary_symbol": "600519", "total_trades": 9})
    return TestClient(app, base_url="http://localhost", raise_server_exceptions=False)


@pytest.mark.parametrize("path", [f"/history/best?top_n={LONG}", f"/history/best?top_n=-{LONG}", f"/history/lessons?limit={LONG}", f"/history?limit={LONG}",
                                  f"/history?offset={LONG}", f"/data/preview/600519?limit={LONG}&offset={LONG}"])
def test_a_number_too_long_for_the_database(client, path):
    answer = client.get(BASE + path)
    assert answer.status_code == 200, answer.text


RUN = '{"symbol": "600519", "start_date": "2024-01-01", "end_date": "2024-06-28", "strategy": "sma_cross", "initial_cash": %s, "notes": %s, "params": {"fast_period": %s}}'
ODD = ["NaN", "Infinity", "-Infinity", "1e999", "1" + "0" * 400, "9" * 5000, '"\\ud83d"', '{"\\ud83d": 1}']


@pytest.mark.parametrize("odd", ODD, ids=lambda text: text[:12])
@pytest.mark.parametrize("path", ["/run", "/run-sync", "/history/compare", "/data/download", "/runs", "/runs/preflight", "/sweeps", "/data/update", "/data/imported",
                                  "/strategies/check", "/history/kept1/notes"])
def test_a_body_with_something_nobody_can_work_with(client, path, odd):
    for body in (RUN % (odd, '""', 5), RUN % (100000, odd, 5), RUN % (100000, '""', odd), '{"run_ids": [%s]}' % odd, '{"tickers": [%s]}' % odd, '{"notes": %s}' % odd,
                 '{"symbol": %s, "start_date": "2024-01-01", "end_date": "2024-06-28"}' % odd, odd):
        answer = client.request("PUT" if path.endswith("notes") else "POST", BASE + path, content=body.encode(), headers={"content-type": "application/json"})
        assert 400 <= answer.status_code < 500, (path, body[:90], answer.status_code, answer.text[:200])
        assert answer.json()["detail"], "it says why"


@pytest.mark.parametrize("deep", [80, 2_000, 100_000])
@pytest.mark.parametrize("path", ["/run", "/run-sync", "/data/download", "/data/import-csv", "/history/compare", "/strategies/upload", "/runs", "/runs/preflight", "/sweeps",
                                  "/data/update", "/data/imported", "/data/imported/volume", "/strategies/check", "/history/kept1/notes"])
def test_a_body_of_brackets_in_brackets(client, path, deep):
    """2,000 of them were a "500" on the older routes (S15): the body was left to a route that reads it once more, and the reading itself ends."""
    nested = "[" * deep + "]" * deep
    for kind in ("application/json", "application/problem+json; charset=utf-8", None):
        for body in (nested, '{"symbol": %s}' % nested, '{"notes": %s}' % nested, '{"a":' * deep + "1" + "}" * deep):
            answer = client.request("PUT" if path.endswith("notes") else "POST", BASE + path, content=body.encode(), headers={"content-type": kind} if kind else {})
            assert answer.status_code == 422 and answer.json()["detail"] == "请求体嵌套太深", (path, answer.status_code, answer.text[:200])


@pytest.mark.parametrize("first, last, said", [("2024-13-45", "2024-06-28", "2024-13-45"), ("2024-01-02", "2024-02-30", "2024-02-30"), ("2024-06-28", "2024-01-02", "晚于"),
                                               ("", "2024-06-28", "都要写"), ("昨天", "2024-06-28", "看不懂")])
def test_a_download_of_days_that_are_none(client, first, last, said):
    """It answered 502, "the data cannot be read", as if the source had been asked."""
    answer = client.post(BASE + "/data/download", json={"symbol": "600519", "start_date": first, "end_date": last})
    assert answer.status_code == 422 and said in answer.json()["detail"], answer.text


def test_the_field_is_named(client):
    answer = client.post(BASE + "/run", content=(RUN % ("NaN", '""', 5)).encode(), headers={"content-type": "application/json"})
    assert answer.status_code == 422 and answer.json()["errors"] == [{"field": "initial_cash", "message": "这个数字不能用，请填一个普通的数字"}]


def test_a_validation_error_can_always_be_sent(client):
    """Also on the routes of the rest of the application, which read their bodies themselves."""
    from backend.main import app, validated_request_error
    from fastapi.exceptions import RequestValidationError
    import asyncio

    class Asked:
        url = type("url", (), {"path": "/api/other"})
    for sent in (float("nan"), "\ud83d"):
        answer = asyncio.run(validated_request_error(Asked, RequestValidationError([{"loc": ("body", "x"), "msg": "bad", "type": "t", "input": sent}])))
        assert answer.status_code == 422 and json.loads(answer.body)["detail"][0]["loc"] == ["body", "x"]
    assert app


def test_a_record_that_is_not_there_is_not_changed(client):
    assert client.put(BASE + "/history/nothing1/notes", json={"notes": "x"}).status_code == 404
    assert client.post(BASE + "/history/nothing1/star").status_code == 404
    assert client.put(BASE + "/history/kept1/notes", json={"notes": "看过了"}).json() == {"run_id": "kept1", "updated": True}
    assert client.put(BASE + "/history/kept1/notes", json={"notes": 5}).status_code == 422
    assert client.post(BASE + "/history/kept1/star").json() == {"run_id": "kept1", "starred": True}
    kept = BacktestHistoryStore(storage.history_db_path()).get_run("kept1")
    assert kept["notes"] == "看过了" and kept["starred"]


def test_runs_that_are_all_gone_are_named(client):
    answer = client.get(BASE + "/history/overlay?ids=gone1,gone2")
    assert answer.status_code == 200 and answer.json() == {"runs": [], "differences": [], "warnings": [], "missing": ["gone1", "gone2"]}


@pytest.mark.parametrize("raised, status, said", [("disk I/O error", 507, "磁盘可能满了"), ("attempt to write a readonly database", 507, "数据文件夹不能写入"),
                                                  ("database is locked", 507, "正被另一个程序占用")])
def test_a_page_says_why_the_stored_data_cannot_be_used(client, monkeypatch, raised, status, said):
    """A write that was cut off cannot be undone in a folder without room: that was "500" on every page."""
    import sqlite3

    from backend.api import backtest_data

    def broken():
        raise sqlite3.OperationalError(raised)
    monkeypatch.setattr(backtest_data, "_open_store", broken)
    answer = client.get("/api/backtest/data/catalog")
    assert answer.status_code == status and answer.json() == {"detail": f"现在用不了存下来的数据：{answer.json()['detail'].split('：', 1)[1]}", "errors": []}
    assert said in answer.json()["detail"]


def test_a_mistake_of_ours_is_still_one(client, monkeypatch):
    import sqlite3

    from backend.api import backtest_data

    def broken():
        raise sqlite3.OperationalError("no such column: x")
    monkeypatch.setattr(backtest_data, "_open_store", broken)
    assert client.get("/api/backtest/data/catalog").status_code == 500
