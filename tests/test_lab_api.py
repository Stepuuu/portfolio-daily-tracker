"""Exercise research HTTP boundaries without models, accounts or market traffic."""
import asyncio
import re

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.testclient import TestClient
import pytest

from backend.api.lab import router
from backend.main import validated_request_error
from core.lab_data import demo_records, metadata
from core.lab_fetch import provider_symbol
from core.lab_service import LabService


def client_for(service):
    app = FastAPI()
    app.state.lab_service = service
    app.include_router(router)
    app.add_exception_handler(RequestValidationError, validated_request_error)
    return TestClient(app)


def test_api_idempotency_cancellation_export_and_input_privacy(tmp_path):
    service = LabService(tmp_path)
    records = demo_records()
    data = service.store.add_dataset(metadata(records, "Fixture", "synthetic", True), records)
    with client_for(service) as client:
        payload = {"dataset_id": data["id"], "client_request_id": "retry-http-1"}
        first = client.post("/api/lab/runs", json=payload)
        assert first.status_code == 202
        identifier = first.json()["id"]
        assert client.post("/api/lab/runs", json=payload).json()["id"] == identifier
        assert client.post("/api/lab/runs", json={**payload, "template_id": "volatility"}).status_code == 409
        assert client.get(f"/api/lab/runs/{identifier}/result").status_code == 409
        cancelled = client.post(f"/api/lab/runs/{identifier}/cancel").json()
        assert cancelled["status"] == "cancelled"
        assert client.post(f"/api/lab/runs/{identifier}/retry").json()["id"] != identifier
        export = client.get(f"/api/lab/runs/{identifier}/export")
        assert "checkpoint" not in export.json()
        assert "export_notice" in export.json()
        sentinel = "SYNTHETIC_CREDENTIAL_DO_NOT_REFLECT"
        rejected = client.put("/api/lab/connections", json={"id": "example", "name": "Example",
            "provider": "openai", "model": "example", "api_key": sentinel,
            "base_url": f"https://example.invalid/?token={sentinel}"})
        assert rejected.status_code == 422
        assert sentinel not in rejected.text
        assert service.store.connections() == []


def test_demo_allows_only_synthetic_manual_work(tmp_path):
    service = LabService(tmp_path, demo=True)
    records = demo_records()
    demo = service.store.add_dataset(metadata(records, "Demo", "synthetic", True), records)
    imported = service.store.add_dataset(metadata(records, "Imported", "csv", False), records)
    with client_for(service) as client:
        assert client.post("/api/lab/runs", json={"dataset_id": demo["id"]}).status_code == 202
        assert client.post("/api/lab/runs", json={"dataset_id": imported["id"]}).status_code == 422
        assert client.post("/api/lab/runs", json={"dataset_id": demo["id"], "mode": "agent", "connection_id": "fake"}).status_code == 422
        assert client.put("/api/lab/connections", json={"id": "fake", "name": "Fake", "provider": "codex_cli"}).status_code == 403
        assert client.post("/api/lab/datasets/import", files={"file": ("example.csv", b"none")}).status_code == 403


@pytest.mark.parametrize("original,expected", [
    ("SHA:600000", "600000"), ("SHE:000001", "000001"), ("HKG:700", "0700.HK"),
    ("NASDAQ:EXAMPLE", "EXAMPLE"), ("EXAMPLE.US", "EXAMPLE"), ("700.HK", "0700.HK"),
])
def test_exchange_codes_map_without_exposing_portfolio(original, expected):
    assert provider_symbol(original) == expected


def test_demo_isolates_inherited_storage_and_rejects_legacy_queue(tmp_path, monkeypatch):
    monkeypatch.setenv('TRACKER_LAB_DIR', str(tmp_path))
    private = LabService()
    records = demo_records()
    data = private.store.add_dataset(metadata(records, 'Private fixture', 'csv'), records)
    private.store.save_connection({'id': 'private-connection', 'provider': 'openai', 'model': 'fixture'})
    original = private.store.submit({'mode': 'agent', 'dataset_id': data['id']})
    demo = LabService(demo=True)
    assert demo.store.path != private.store.path
    with client_for(demo) as client:
        for route in ['datasets', 'runs', 'connections']:
            assert client.get('/api/lab/' + route).json() == []
    async def scenario():
        await demo.start()
        try:
            dataset = demo.store.datasets()[0]
            queued = demo.store.submit({'mode': 'agent', 'dataset_id': dataset['id'],
                                       'timeout_seconds': 30, 'max_experiments': 1})
            for _ in range(80):
                run = demo.public_run(queued)
                if run['status'] == 'failed':
                    break
                await asyncio.sleep(.03)
            assert run['status'] == 'failed'
            assert run['progress']['model_calls'] == 0
            assert private.store.get(original)['status'] == 'queued'
        finally:
            await demo.stop()
    asyncio.run(scenario())


ENGLISH = {"X-Tracker-Language": "en"}
CHINESE = re.compile("[\u3000-\u303f\u3400-\u9fff\uff00-\uffef]")


@pytest.fixture
def speaking(tmp_path, monkeypatch):
    """The lab in the whole app, where the header decides the language, with nothing running in the background."""
    from backend import main
    service = LabService(tmp_path)
    monkeypatch.setattr(main.app.state, "lab_service", service, raising=False)
    return service, TestClient(main.app, base_url="http://localhost")      # not entered: no worker starts


def both(client, method, path, **more):
    """The Chinese answer and the English one, which differ in words only."""
    chinese = client.request(method, path, **more)
    english = client.request(method, path, **{**more, "headers": ENGLISH})
    assert chinese.status_code == english.status_code
    return chinese.json(), english.json()


def test_a_kept_run_is_shown_in_the_language_of_the_page(speaking):
    service, client = speaking
    info = service.store.add_dataset(metadata(demo_records(), "合成股票 · 方法学习", "synthetic", True), demo_records())
    typed = service.store.add_dataset(metadata(demo_records()[:9], "我的数据", "csv"), demo_records()[:9])
    service.store.save_connection({"id": "codex_cli", "name": "Codex 官方客户端", "provider": "codex_cli", "model": ""})
    service.store.save_connection({"id": "older", "provider": "openai", "model": "fixture"})
    identifier = service.store.submit({"dataset_id": info["id"], "objective": "我自己的问题"}, "kept")
    # As earlier versions wrote it: plain Chinese, and a text of a model.
    failed = "实验参数或数据不满足方法要求（例如样本太短、参数超出范围）"
    service.store.claim("worker")
    for kind, text in {"experiment": "正在运行实验 1 / 3", "evaluated": f"实验 1 失败：{failed}", "other": "以前的一句话"}.items():
        service.store.checkpoint(identifier, "worker", kind, {}, text)
    service.store.finish(identifier, "worker", result={"experiments": [{"id": "experiment_1", "status": "failed", "error": failed}],
                                                      "agent_review": {"conclusion": "模型写的结论"}})
    chinese, english = both(client, "GET", f"/api/lab/runs/{identifier}")
    assert [event["message"] for event in chinese["events"]] == [
        "研究已加入队列", "开始研究", "正在运行实验 1 / 3", f"实验 1 失败：{failed}", "以前的一句话", "研究完成，结果和方法已保存"]
    said = [event["message"] for event in english["events"]]
    assert said[2] == "Running experiment 1 of 3" and said[3].startswith("Experiment 1 failed: The parameters")
    assert said.pop(4) == "以前的一句话" and not CHINESE.search("".join(said))
    assert not CHINESE.search(english["result"]["experiments"][0]["error"])
    assert english["result"]["agent_review"] == chinese["result"]["agent_review"]
    assert english["request"] == chinese["request"], "what a person typed, and what a run is loaded from, stays"
    names = [{item["id"]: item["name"] for item in answer} for answer in both(client, "GET", "/api/lab/datasets")]
    assert names == [{info["id"]: "合成股票 · 方法学习", typed["id"]: "我的数据"}, {info["id"]: "Synthetic · for learning", typed["id"]: "我的数据"}]
    connections = [{item["id"]: item.get("name") for item in answer} for answer in both(client, "GET", "/api/lab/connections")]
    assert connections == [{"codex_cli": "Codex 官方客户端", "older": None}, {"codex_cli": "Codex official client", "older": None}]
    # The file for the user is the record as it is kept, whatever the language.
    export = [client.get(f"/api/lab/runs/{identifier}/export", headers=headers).content for headers in ({}, ENGLISH)]
    assert export[0] == export[1] and failed in export[0].decode()


def test_a_failed_run_says_why_in_the_language_of_the_page(speaking):
    service, client = speaking
    identifier = service.store.submit({"dataset_id": "ds_" + "0" * 24}, "failed")
    service.store.claim("worker")
    service.store.finish(identifier, "worker", error="实验均未通过，已保存失败原因供修订数据或参数")
    for path in (f"/api/lab/runs/{identifier}", "/api/lab/runs"):
        chinese, english = both(client, "GET", path)
        chinese, english = (answer if isinstance(answer, dict) else answer[0] for answer in (chinese, english))
        assert chinese["error"] == "实验均未通过，已保存失败原因供修订数据或参数"
        assert english["error"].startswith("No experiment succeeded")


def test_what_the_lab_refuses_is_said_in_the_language_of_the_page(speaking):
    service, client = speaking
    market = {"name": "x", "symbols": ["DEMO", "DEMO"], "start": "2024-01-01", "end": "2024-12-31"}
    header = "date,symbol,open,high,low,close,volume\n"
    asked = [
        ("GET", "/api/lab/runs/none", {}, "未找到研究、数据或模型连接"),
        ("POST", "/api/lab/runs", {"json": {"dataset_id": "ds_" + "0" * 24}}, "未找到研究、数据或模型连接"),
        ("POST", "/api/lab/runs", {"json": {"dataset_id": "ds_" + "0" * 24, "mode": "agent"}}, "Value error, 自动研究需要选择模型连接"),
        ("POST", "/api/lab/datasets/market", {"json": market}, "Value error, 股票代码无效或重复"),
        ("POST", "/api/lab/datasets/market", {"json": {**market, "symbols": ["DEMO"]}}, "本地尚无行情缓存，请导入 CSV 或下载所选股票行情"),
        ("PUT", "/api/lab/connections", {"json": {"id": "a", "name": "A", "provider": "openai", "model": ""}}, "Value error, API 连接需要填写模型名称"),
        ("PUT", "/api/lab/connections", {"json": {"id": "a", "name": "A", "provider": "other", "model": "m"}}, "未注册的模型适配器"),
        *[("POST", "/api/lab/datasets/import", {"files": {"file": ("a.csv", header + rows)}}, text) for rows, text in {
            "": "数据需要包含 1–25000 行", "2024-01-02,DEMO,inf,1,1,1,1\n": "行情存在缺失值、非有限数或超出范围的数值",
            "2024-01-02,DEMO,1,1,2,1,1\n": "最高价/最低价与开收盘价格不一致"}.items()],
    ]
    for method, path, more, text in asked:
        chinese, english = both(client, method, path, **more)
        first = lambda answer: answer["detail"] if isinstance(answer["detail"], str) else answer["detail"][0]["msg"]     # noqa: E731
        assert first(chinese) == text, path
        assert not CHINESE.search(first(english)) and "Value error" not in first(english), first(english)


def test_a_message_with_something_to_hide_is_still_cut():
    from core.lab_service import safe_message
    from core.texts import Msg, msg
    assert isinstance(safe_message(ValueError(msg("研究尚未完成"))), Msg)
    assert safe_message(ValueError("failed at /" "home/somebody/file with token=abc")) == "failed at [local path] with [redacted]"
    assert len(safe_message("x" * 5000)) == 1200
