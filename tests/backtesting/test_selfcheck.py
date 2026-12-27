"""The program's check of itself (backtesting/selfcheck.py), the route that shows it, and what the backtester does beside the requests."""
import asyncio
import copy
import gzip
import json
import subprocess
import sys
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.api import backtest, backtest_selfcheck
from backend.compressed import SMALLEST, Compressed
from backend.language import Answer, LanguageOfRequest
from backtesting import selfcheck
from backtesting.contracts import MarketData
from tests.backtesting.shapes import answers_like
from tests.backtesting.test_english import chinese_in

URL = "/api/backtest/selfcheck"


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setenv("TRACKER_BACKTEST_DIR", str(tmp_path / "bt"))
    monkeypatch.delenv("TRACKER_DEMO_MODE", raising=False)
    app = FastAPI(default_response_class=Answer)
    app.add_middleware(LanguageOfRequest)
    app.include_router(backtest.router)
    return TestClient(app)


@pytest.fixture(scope="module")
def answer():
    return selfcheck.run()


def test_the_program_passes_its_own_check(answer):
    assert answer["status"] == "ok" and [item["id"] for item in answer["items"]] == ["ledgers", "referee", "look_ahead"], answer
    assert "19 个手算的账户" in answer["items"][0]["text"] and "40 组随机行情" in answer["items"][1]["text"]
    assert int(answer["items"][1]["text"].split("，")[1].split()[0].replace(",", "")) > 200, "the comparisons have trades in them"


def test_before_it_ran_and_after(client, answer, tmp_path):
    first = client.get(URL).json()
    answers_like("GET /selfcheck", first)
    assert first["ran_at"] is None and first["status"] == "unknown" and "还没有核对过" in first["items"][0]["text"] and selfcheck.needed()
    assert not (tmp_path / "bt").exists(), "a look changes nothing"
    selfcheck.keep(answer)
    assert client.get(URL).json() == json.loads(json.dumps(answer)) and not selfcheck.needed()
    english = client.get(URL, headers={"X-Tracker-Language": "en"}).json()
    assert chinese_in(english) == {} and english["items"][0]["text"].startswith("19 ")


def test_a_changed_program_is_checked_again(client, answer, monkeypatch):
    selfcheck.keep(answer)
    monkeypatch.setattr(selfcheck, "fingerprint", lambda: "another")
    assert selfcheck.needed() and client.get(URL).json()["ran_at"] is None
    selfcheck._path().write_text("{broken", encoding="utf-8")
    assert client.get(URL).json()["status"] == "unknown"


def test_the_demo_does_not_check(client, monkeypatch, tmp_path):
    monkeypatch.setenv("PORTFOLIO_DIR", str(tmp_path / "portfolio"))
    monkeypatch.setenv("TRACKER_DEMO_MODE", "1")
    assert not selfcheck.needed() and "演示" in client.get(URL).json()["items"][0]["text"]


# -- it finds what is wrong --------------------------------------------------------------------------------------------------------------

def test_a_cent_too_much_is_found_in_the_examples():
    data = json.loads(selfcheck.LEDGERS.read_text("utf-8"))
    for case in data["ledgers"]:
        _, record = selfcheck.example(case, data["fees"][case["input"]["fees"]])
        assert selfcheck.difference(case, record) is None, case["id"]
        changed = copy.deepcopy(record)
        changed["equity"][-1]["cash"] += 0.01
        assert selfcheck.difference(case, changed) == record["dates"][-1]


def test_a_broken_engine_is_reported(monkeypatch):
    from backtesting.broker.simulated import SimulatedBroker
    right = SimulatedBroker._fill_price
    monkeypatch.setattr(SimulatedBroker, "_fill_price", lambda self, order, bar, basis: right(self, order, bar, basis) + (0.01 if order.is_sell else 0))
    answer = selfcheck.run()
    states = {item["id"]: item for item in answer["items"]}
    assert answer["status"] == "bad" and states["ledgers"]["status"] == states["referee"]["status"] == "bad"
    assert "先不要相信" in states["ledgers"]["text"]


def test_a_crash_is_a_finding(monkeypatch):
    monkeypatch.setattr(selfcheck, "_look_ahead", lambda: 1 / 0)
    monkeypatch.setattr(selfcheck, "_referee", lambda: ("ok", "x"))
    item = selfcheck.run()["items"][-1]
    assert item["status"] == "bad" and "division" not in item["text"]


def test_a_look_ahead_test_that_sees_nothing_is_reported(monkeypatch):
    from backtesting.analyzer import lookahead
    monkeypatch.setattr(lookahead, "compare_orders", lambda *args: [])
    assert selfcheck._look_ahead()[0] == "bad"
    monkeypatch.setattr(lookahead, "compare_orders", lambda *args: [{"date": "x"}])
    status, text = selfcheck._look_ahead()
    assert status == "bad" and "老实" in text


def test_the_random_prices_are_those_of_an_exchange():
    reasons, kinds = set(), set()
    for seed in range(20):
        market, record, report = selfcheck.comparison(seed)
        reasons, kinds = reasons | {fill["reason"] for fill in record["fills"]}, kinds | {order["type"] for order in record["orders"]}
        assert isinstance(market, MarketData) and report.ok, report.problems[:1]
        change = (market.raw["open"] / market.raw["close"].shift(1) / (market.factors.shift(1) / market.factors) - 1).abs().max()
        assert change < (0.25 if market.ticker.startswith("SH") else 1)
    assert reasons >= {"signal", "stop"} and kinds >= {"market", "hold"}


# -- beside the application ----------------------------------------------------------------------------------------------------------------

def test_it_runs_once_in_another_process(client, tmp_path, monkeypatch):
    began = []
    real = asyncio.create_subprocess_exec

    async def quick(*command, **options):
        began.append(command)
        said = "from backtesting import selfcheck as s; s.keep({**s.stored(), 'ran_at': '2026-12-26T00:00:00+08:00', 'status': 'ok'})"
        return await real(sys.executable, "-c", said, **options)
    monkeypatch.setattr(asyncio, "create_subprocess_exec", quick)
    asyncio.run(selfcheck.keep_up_to_date(0))
    assert client.get(URL).json()["status"] == "ok" and began[0][1:] == ("-m", "backtesting.selfcheck", "--keep")
    asyncio.run(selfcheck.keep_up_to_date(0))
    assert len(began) == 1, "the same program is not checked twice"


def test_it_is_said_while_it_runs_and_ends_with_the_application(client, monkeypatch):
    real, children = asyncio.create_subprocess_exec, []

    async def slow(*command, **options):
        children.append(await real(sys.executable, "-c", "import time; time.sleep(60)", **options))
        return children[-1]
    monkeypatch.setattr(asyncio, "create_subprocess_exec", slow)

    async def life():
        task = asyncio.create_task(selfcheck.keep_up_to_date(0))
        while not children or not selfcheck._running:
            await asyncio.sleep(0.02)
        said = selfcheck.stored()
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
        return said
    said = asyncio.run(life())
    assert said["status"] == "running" and said["items"][0]["status"] == "running" and children[0].returncode is not None and not selfcheck._running


def test_the_application_starts_without_the_heavy_parts():
    """No sandbox, library or check of itself before somebody asks for it."""
    root = Path(__file__).resolve().parents[2]
    code = ("import sys; sys.path[:0] = [%r]; import backend.main; "
            "print([name for name in ('backtesting.sandbox', 'backtesting.strategies.library', 'backtesting.strategies.authoring', 'backtesting.selfcheck') if name in sys.modules])"
            % str(root / "dashboard"))
    done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=120, cwd=str(root / "dashboard"))
    assert done.stdout.strip().endswith("[]"), done.stdout[-500:] + done.stderr[-1500:]


def test_the_application_ends_what_the_backtester_left_running(monkeypatch):
    from backend import features
    from backend.api import backtest_data
    assert backtest_selfcheck.background in features.background_tasks()
    ended = []
    monkeypatch.setattr(backtest_data, "stop_updates", lambda: ended.append("updates"))

    async def life():
        async with backtest_selfcheck.background(None):
            await asyncio.sleep(0)
    asyncio.run(life())
    assert ended == ["updates"]


# -- compressed answers ------------------------------------------------------------------------------------------------------------------------

def test_long_answers_of_the_backtester_are_compressed():
    app = FastAPI()
    app.add_middleware(Compressed, prefix="/api/backtest/")
    long, short = {"rows": list(range(SMALLEST))}, {"rows": 1}
    app.add_api_route("/api/backtest/long", lambda: long)
    app.add_api_route("/api/backtest/short", lambda: short)
    app.add_api_route("/api/other", lambda: long)
    client = TestClient(app)
    packed = client.get("/api/backtest/long")
    assert packed.headers["content-encoding"] == "gzip" and packed.json() == long and int(packed.headers["content-length"]) < SMALLEST * 4
    assert "content-encoding" not in client.get("/api/backtest/short").headers and "content-encoding" not in client.get("/api/other").headers
    plain = client.get("/api/backtest/long", headers={"Accept-Encoding": "identity"})
    assert "content-encoding" not in plain.headers and plain.json() == long and gzip


def test_the_real_application_compresses_them(monkeypatch, tmp_path):
    monkeypatch.setenv("TRACKER_BACKTEST_DIR", str(tmp_path))
    from backend.main import app
    client = TestClient(app, base_url="http://localhost")
    assert client.get("/api/backtest/strategies/library").headers.get("content-encoding") == "gzip"
    assert "content-encoding" not in client.get("/api/backtest/data/symbols").headers


def test_the_research_part_alone_checks_itself_too(monkeypatch, tmp_path):
    """After 22 minutes with TRACKER_LAB_ONLY=1 the page still said 这个版本还没有核对过."""
    from backend.main import app
    for name, value in (("TRACKER_LAB_ONLY", "1"), ("TRACKER_DEMO_MODE", "0"), ("TRACKER_BACKTEST_DIR", str(tmp_path / "bt")), ("PORTFOLIO_DIR", str(tmp_path / "pf")),
                        ("TRACKER_LAB_DIR", str(tmp_path / "lab"))):
        monkeypatch.setenv(name, value)
    seen = []

    async def check():
        seen.append("begun")
        try:
            await asyncio.Event().wait()
        finally:
            seen.append("ended")
    monkeypatch.setattr(selfcheck, "keep_up_to_date", check)
    with TestClient(app, base_url="http://localhost") as one:
        assert one.get("/health").status_code == 200 and seen == ["begun"]
    assert seen == ["begun", "ended"], "and it is stopped with the application"
