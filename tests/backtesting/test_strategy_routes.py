"""The routes of the write page (backend/api/backtest_strategies.py), tried as somebody does who writes his first strategy."""
import json
import threading

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.api import backtest
from backend.language import LanguageOfRequest
from backtesting import history, sandbox, storage
from backtesting.strategies import library, listing
from tests.backtesting.shapes import answers_like, example
from tests.backtesting.test_english import STAYS, chinese_in

BASE = "/api/backtest/strategies"
HEAD = "from backtesting.write import *\n\n"
CODE = HEAD + '名称 = "双均线"\n\n\ndef position(bars, fast=Param(10, 2, 60, "快线")):\n    return sma(bars.close, fast) > sma(bars.close, 30)\n'
RULE = example("POST /strategies/files  (body)")["rule"]


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setenv("TRACKER_BACKTEST_DIR", str(tmp_path / "bt"))
    monkeypatch.setenv("TRACKER_STRATEGY_DIR", str(tmp_path / "own"))
    monkeypatch.setenv("TRACKER_ALLOW_CUSTOM_STRATEGIES", "1")
    monkeypatch.delenv("TRACKER_DEMO_MODE", raising=False)
    monkeypatch.setattr(sandbox, "warm", lambda: warmed.append(1))
    warmed.clear()
    app = FastAPI()
    app.add_middleware(LanguageOfRequest)
    app.include_router(backtest.router)
    return TestClient(app)


warmed = []


@pytest.fixture
def quick(monkeypatch):
    """No child process: every code loads, with what the text says of its parameters."""
    monkeypatch.setattr(sandbox, "load", lambda source, param_sets=None, **more: {"problems": [], "descriptor": {"classes": [
        {"class": "position", "name": "双均线", "params": library._report(source).params or []}], "imports": {}}})


def new(client, status=201, **body):
    answer = client.post(f"{BASE}/files", json={"kind": "code", "code": CODE, "name": "双均线", **body})
    assert answer.status_code == status, answer.text
    return answer.json()


def path_of(tmp_path, made, suffix=".py"):
    return tmp_path / "own" / (made["id"][7:] + suffix)


# -- the list ------------------------------------------------------------------------------------------------------------------------------

def test_the_library_lists_everything_that_can_be_tested(client, quick, tmp_path):
    new(client, note="第一次")
    client.post(f"{BASE}/files", json={"kind": "rule", "rule": RULE, "name": "放量"}).raise_for_status()
    (tmp_path / "own" / "broken.py").write_text("def position(bars)\n    return 1\n", encoding="utf-8")
    answer = client.get(f"{BASE}/library").json()
    answers_like("GET /strategies/library", answer)
    items = {item["id"]: item for item in answer["items"]}
    assert list(items)[:8] == ["buy_and_hold", "ma_trend", "rsi_rebound", "breakout", "stop_target", "sma_cross", "rsi_mean_reversion", "dual_ma"]
    assert items["ma_trend"]["params"][0] == {"key": "period", "label": "均线天数", "type": "integer", "unit": "日", "default": 20, "min": 2, "max": 250,
                                              "step": 1, "choices": None}
    assert items["stop_target"]["params"][0]["type"] == "date"
    broken = items["custom:broken"]
    assert broken["problem"]["line"] == 1 and broken["problem"]["message"], "a broken file is listed with what is wrong"
    assert sorted(item["kind"] for item in items.values() if not item["builtin"]) == ["code", "code", "rule"]
    assert answer["code"] == {"allowed": True, "reason": None, "rights": library.code_switch()["rights"]} and answer["code"]["rights"] and len(answer["templates"]) == 9 and {"id", "name", "text", "rule", "code"} == set(answer["templates"][0])


def test_a_name_the_program_gave_goes_with_the_numbers_of_the_rule(client):
    def saved(made, name, **changes):
        rule = {"version": 2, "entry": {"rule": "always"}, "exits": [], "stop_pct": 8, **changes, "name": name}
        return client.put(f"{BASE}/files/{made['id']}", json={"kind": "rule", "rule": rule, "base_sha256": made["sha256"]}).json()
    made = client.post(f"{BASE}/files", json={"kind": "rule", "rule": {"version": 2, "entry": {"rule": "always"}, "exits": [], "stop_pct": 8}, "name": "亏 8% 就走"}).json()
    twelve = saved(made, "亏 8% 就走", stop_pct=12)
    assert (twelve["name"], twelve["rule"]["name"], twelve["rule"]["stop_pct"]) == ("亏 12% 就走", "亏 12% 就走", 12)
    assert saved(twelve, "我的底线", stop_pct=10)["name"] == "我的底线", "a name he typed stays"
    second = client.post(f"{BASE}/files", json={"kind": "rule", "rule": {"version": 2, "entry": {"rule": "always"}, "exits": [], "stop_pct": 9}, "name": "Down 9%, out"}).json()
    assert saved(second, "Down 9%, out", stop_pct=7)["name"] == "Down 7%, out", "in the language it was written in"
    third = client.post(f"{BASE}/files", json={"kind": "rule", "rule": {"version": 2, "entry": {"rule": "always"}, "exits": [], "stop_pct": 9}, "name": "亏 9% 就走"}).json()
    client.post(f"{BASE}/files", json={"kind": "rule", "rule": {"version": 2, "entry": {"rule": "always"}, "exits": [], "stop_pct": 6}, "name": "亏 6% 就走"}).raise_for_status()
    assert saved(third, "亏 9% 就走", stop_pct=6)["name"] == "亏 6% 就走 2", "no two of one name"


def test_the_examples_have_the_parameters_their_classes_have():
    from backend.api.backtest_strategies import _examples
    classes = _examples()
    for key, about in listing.EXAMPLES.items():
        assert listing.to_class(key, {param["key"]: param["default"] for param in about["params"]}) == classes[key].parameters
        assert about["name"] == classes[key].name and all(param["min"] <= param["default"] <= param["max"] for param in about["params"])
    assert set(classes) == set(listing.EXAMPLES) | set(listing.SAME)
    assert listing.params_of(strategy="rsi") == listing.params_of(strategy="rsi_mean_reversion") and listing.params_of(strategy="custom:x") is None
    assert [param["key"] for param in listing.params_of(preset="breakout")] == ["high_days", "low_days"] and listing.params_of(preset="x") is None


def test_a_strategy_shows_its_newest_run(client, quick, monkeypatch):
    made = new(client)
    run = {"run_id": "r1", "ticker": "SHA:600519", "total_return": 0.1, "created_at": "2026-12-01T10:00:00+08:00"}
    later = {**run, "run_id": "r2", "created_at": "2026-12-02T10:00:00+08:00"}
    monkeypatch.setattr(history, "last_runs", lambda: {made["id"]: run, "rsi": run, "rsi_mean_reversion": later, "ma_trend": later})
    items = {item["id"]: item["last_run"] for item in client.get(f"{BASE}/library").json()["items"]}
    assert items[made["id"]] == run and items["rsi_mean_reversion"] == later and items["ma_trend"] == later and items["breakout"] is None


# -- a first strategy --------------------------------------------------------------------------------------------------------------------------

def test_from_nothing_to_a_saved_strategy_and_back(client, quick, tmp_path):
    checked = client.post(f"{BASE}/check", json={"kind": "code", "code": CODE, "load": True}).json()
    answers_like("POST /strategies/check", checked)
    assert checked["ok"] and [param["label"] for param in checked["params"]] == ["快线"]
    made = new(client, name="我的第一个策略", note="第一次")
    answers_like("GET /strategies/files/{id}", {**made, "rule": RULE})
    assert made["name"] == "我的第一个策略" and '名称 = "我的第一个策略"' in made["code"] and made["sha256"]
    opened = client.get(f"{BASE}/files/{made['id']}").json()
    assert opened == made
    saved = client.put(f"{BASE}/files/{made['id']}", json={"kind": "code", "code": made["code"].replace("30", "50"), "base_sha256": made["sha256"], "note": "慢线 50"})
    assert saved.status_code == 200 and "50)" in saved.json()["code"] and saved.json()["sha256"] != made["sha256"]
    versions = client.get(f"{BASE}/files/{made['id']}/versions").json()
    answers_like("GET /strategies/files/{id}/versions", versions)
    assert [item["note"] for item in versions["items"]] == ["慢线 50", "第一次"]
    first = client.get(f"{BASE}/files/{made['id']}/versions/{versions['items'][1]['sha256']}").json()
    assert first == {"kind": "code", "code": made["code"]}
    assert client.get(f"{BASE}/files/{made['id']}/versions/{'0' * 64}").status_code == 404


def test_a_rule_is_checked_with_its_sentence_and_its_code(client):
    checked = client.post(f"{BASE}/check", json=example("POST /strategies/check  (body)")).json()
    answers_like("POST /strategies/check", checked)
    assert checked["ok"] and "买入" in checked["sentence"] and checked["python"].startswith("from backtesting.write import") and warmed == []
    wrong = client.post(f"{BASE}/check", json={"kind": "rule", "rule": {**RULE, "stop_pct": 500}}).json()
    assert not wrong["ok"] and wrong["problems"][0]["path"] == "/stop_pct" and wrong["params"] is None


@pytest.mark.parametrize("code, line, said", [
    ("def position(bars)\n    return 1\n", 1, "冒号"), (HEAD + "def position(bars):\nreturn 1\n", 4, None), (HEAD + "def position(bars):\n    return smaa(bars.close, 5) > 1\n", 4, "smaa"),
    (HEAD + "x = 1\n", None, None), (HEAD + "def position(bars):\n    return bars.close.shift(-1) > bars.close\n", 4, None), ("", None, None),
    (HEAD + "import os\n\n\ndef position(bars):\n    os.remove('x')\n    return 1\n", 3, None), (HEAD + "def position(bars):\n    return “1”\n", 4, None), ("\x00", None, None)],
    ids=["colon", "indent", "name", "no strategy", "tomorrow", "empty", "import", "quotes", "nul"])
def test_a_wrong_text_says_what_and_where(client, code, line, said):
    """Checked without a child process; the message is a sentence, the line the one to look at."""
    answer = client.post(f"{BASE}/check", json={"kind": "code", "code": code})
    assert answer.status_code == 200, answer.text
    problem = next(problem for problem in answer.json()["problems"] if problem["level"] == "error")
    assert problem["message"] and (line is None or problem["line"] == line) and (said is None or said in problem["message"]), problem
    refused = client.post(f"{BASE}/files", json={"kind": "code", "code": code, "name": "x"})
    assert refused.status_code == 422 and refused.json()["problem"]["message"] == refused.json()["detail"] and refused.json()["errors"][0]["field"] == "code"
    assert client.get(f"{BASE}/library").json()["items"][-1]["builtin"], "nothing was kept"
    spoken = client.post(f"{BASE}/check", json={"kind": "code", "code": code}, headers={"X-Tracker-Language": "en"}).json()
    assert chinese_in({"problems": [{**problem, "frames": []} for problem in spoken["problems"]]}) == {}


def test_a_text_that_cannot_be_saved_is_kept_as_the_draft(client, quick):
    made = new(client)
    broken = made["code"].replace("return", "retrun")
    refused = client.put(f"{BASE}/files/{made['id']}", json={"kind": "code", "code": broken, "base_sha256": made["sha256"]})
    assert refused.status_code == 422 and refused.json()["problem"]["line"] == 7
    opened = client.get(f"{BASE}/files/{made['id']}").json()
    assert opened["code"] == made["code"] and opened["draft"]["source"]["code"] == broken and opened["draft"]["problem"] == refused.json()["problem"]
    assert client.delete(f"{BASE}/files/{made['id']}/draft").json()["draft"] is None
    assert client.get(f"{BASE}/files/{made['id']}").json()["draft"] is None


# -- names ---------------------------------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("name", ["均线 + 放量", "a/b\\c", "../../etc/passwd", "“引号\"和'", "很长" * 100, "x\ny", "策略 🚀"])
def test_any_name_is_a_name(client, quick, name, tmp_path):
    made = new(client, name=name)
    assert made["name"] == " ".join(name.split())[:60] and made["id"].startswith("custom:s_")
    assert library._report(made["code"]).ok and [path.name for path in (tmp_path / "own").iterdir()] == [f"{made['id'][7:]}.py"]
    assert client.get(f"{BASE}/library").json()["items"][-1]["name"] == made["name"]


@pytest.mark.parametrize("body, said", [
    ({"name": ""}, "名字不能为空"), ({"name": "   "}, "名字不能为空"), ({"name": None}, "名字不能为空"), ({"name": 5}, "名字不能为空"), ({"note": 5}, "备注不能为空"),
    ({"kind": "text"}, "要给出代码"), ({"code": 5}, "要给出代码"), ({"kind": "rule"}, "要给出代码"), ({"kind": "rule", "code": None, "rule": []}, "要给出代码"),
    ({"filename": "x"}, "不认识的字段 filename"), ({"code": CODE + "# \ud800"}, "读不出来的字符")])
def test_a_request_that_makes_no_sense(client, quick, body, said):
    whole = {"kind": "code", "code": CODE, "name": "x", **body}
    answer = client.post(f"{BASE}/files", content=json.dumps(whole))
    assert answer.status_code == 422 and said in answer.json()["detail"], answer.text


def test_a_second_strategy_of_the_same_name_gets_a_number(client, quick):
    """A save clicked twice, or "另存为" without a new name."""
    made = [new(client, name=name) for name in ("同名", "同名", " 同名 ", "同名 2")]
    assert [item["name"] for item in made] == ["同名", "同名 2", "同名 3", "同名 2 2"] and len({item["id"] for item in made}) == 4


# -- two tabs, other programs ------------------------------------------------------------------------------------------------------------------------

def test_two_tabs_that_save_the_same_file(client, quick):
    made = new(client)
    one = client.put(f"{BASE}/files/{made['id']}", json={"kind": "code", "code": made["code"].replace("30", "40"), "base_sha256": made["sha256"]}).json()
    two = client.put(f"{BASE}/files/{made['id']}", json={"kind": "code", "code": made["code"].replace("30", "60"), "base_sha256": made["sha256"]})
    assert two.status_code == 409 and two.json()["current"]["code"] == one["code"] and "别处改过" in two.json()["detail"]
    kept = client.put(f"{BASE}/files/{made['id']}", json={"kind": "code", "code": made["code"].replace("30", "60"), "base_sha256": two.json()["current"]["sha256"]})
    assert kept.status_code == 200 and "60)" in kept.json()["code"], "his own text after he has looked"


def test_two_saves_at_the_same_moment(client, quick):
    made = new(client)
    answers = []

    def save(days):
        answers.append(client.put(f"{BASE}/files/{made['id']}", json={"kind": "code", "code": made["code"].replace("30", days), "base_sha256": made["sha256"]}).status_code)
    threads = [threading.Thread(target=save, args=(str(days),)) for days in range(40, 48)]
    [thread.start() for thread in threads], [thread.join() for thread in threads]
    assert sorted(answers) == [200] + [409] * 7, "one is saved, the others are told"
    assert len(client.get(f"{BASE}/files/{made['id']}/versions").json()["items"]) == 2


def test_a_file_that_was_changed_on_disk(client, quick, tmp_path):
    made = new(client)
    elsewhere = made["code"].replace("30", "99")
    path_of(tmp_path, made).write_text(elsewhere, encoding="utf-8")
    refused = client.put(f"{BASE}/files/{made['id']}", json={"kind": "code", "code": made["code"].replace("30", "40"), "base_sha256": made["sha256"]})
    assert refused.status_code == 409 and refused.json()["current"]["code"] == elsewhere
    saved = client.put(f"{BASE}/files/{made['id']}", json={"kind": "code", "code": made["code"].replace("30", "40"), "base_sha256": refused.json()["current"]["sha256"]})
    assert saved.status_code == 200
    texts = [client.get(f"{BASE}/files/{made['id']}/versions/{item['sha256']}").json()["code"] for item in client.get(f"{BASE}/files/{made['id']}/versions").json()["items"]]
    assert elsewhere in texts, "what the editor wrote is not lost"


def test_a_file_that_vanished(client, quick, tmp_path):
    made = new(client)
    path_of(tmp_path, made).unlink()
    assert client.get(f"{BASE}/files/{made['id']}").status_code == 404
    gone = client.put(f"{BASE}/files/{made['id']}", json={"kind": "code", "code": CODE, "base_sha256": made["sha256"]})
    assert gone.status_code == 404 and "没有这个策略文件" in gone.json()["detail"]
    assert client.get(f"{BASE}/files/{made['id']}/versions").status_code == 200


def test_a_very_long_text(client, quick):
    long = CODE + "# 很长\n" * 60_000                                       # 300,000 letters
    for answer in (client.post(f"{BASE}/check", json={"kind": "code", "code": long}), client.post(f"{BASE}/files", json={"kind": "code", "code": long, "name": "长"})):
        assert answer.status_code == 422 and "太长" in answer.json()["detail"]
    assert client.post(f"{BASE}/check", json={"kind": "code", "code": "#" * 3_000_000}).status_code == 413
    assert client.post(f"{BASE}/check", json={"kind": "code", "code": CODE + "x = " + "(" * 5000 + ")" * 5000}).json()["ok"] is False
    deep = "[" * 100_000 + "]" * 100_000
    assert client.post(f"{BASE}/check", content='{"kind": "rule", "rule": ' + deep + "}").status_code == 422


# -- deleting -------------------------------------------------------------------------------------------------------------------------------------------

def test_deleting_a_strategy_that_has_runs(client, quick, monkeypatch, tmp_path):
    made = new(client)
    run = {"run_id": "r1", "ticker": "SHA:600519", "total_return": 0.1, "created_at": "2026-12-01T10:00:00+08:00"}
    monkeypatch.setattr(history, "last_runs", lambda: {made["id"]: run})
    monkeypatch.setattr(history, "runs_by_source", lambda: {made["sha256"]: 3}, raising=False)
    assert client.get(f"{BASE}/files/{made['id']}/versions").json()["items"][0]["runs"] == 3
    assert client.delete(f"{BASE}/files/{made['id']}").json() == {"deleted": made["id"]}
    assert not path_of(tmp_path, made).exists() and made["id"] not in [item["id"] for item in client.get(f"{BASE}/library").json()["items"]]
    assert client.get(f"{BASE}/files/{made['id']}/versions").json()["items"][0]["runs"] == 3, "its texts and its runs stay"
    assert client.delete(f"{BASE}/files/{made['id']}").status_code == 404
    assert client.delete(f"{BASE}/files/custom:../../x").status_code == 404 and client.delete(f"{BASE}/files/ma_trend").status_code == 404


# -- the switch and the demo -------------------------------------------------------------------------------------------------------------------------------

def test_without_the_switch_rules_work_and_code_does_not(client, quick, monkeypatch):
    made = new(client)
    monkeypatch.delenv("TRACKER_ALLOW_CUSTOM_STRATEGIES")
    monkeypatch.setattr(sandbox, "load", lambda *args, **more: pytest.fail("nothing is loaded"))
    warmed.clear()
    for answer in (client.post(f"{BASE}/files", json={"kind": "code", "code": CODE, "name": "x"}), client.delete(f"{BASE}/files/{made['id']}"),
                   client.put(f"{BASE}/files/{made['id']}", json={"kind": "code", "code": CODE, "base_sha256": made["sha256"]}),
                   client.post(f"{BASE}/upload", json={"filename": "x", "code": CODE}), client.delete(f"{BASE}/custom/{made['id'][7:]}")):
        assert answer.status_code == 403 and answer.json()["errors"][0]["field"] == "code" and "TRACKER_ALLOW_CUSTOM_STRATEGIES" in answer.json()["detail"]
    assert client.post(f"{BASE}/check", json={"kind": "code", "code": CODE, "load": True}).json()["ok"] is True, "the text is still checked"
    assert client.get(f"{BASE}/files/{made['id']}").json()["code"] == made["code"] and warmed == []
    assert new(client, kind="rule", rule=RULE, code=None, name="规则")["kind"] == "rule"
    assert client.get(f"{BASE}/library").json()["code"]["allowed"] is False


def test_the_demo_shows_and_checks_and_keeps_nothing(client, quick, monkeypatch, tmp_path):
    new(client)
    monkeypatch.setenv("TRACKER_DEMO_MODE", "1")
    listed = client.get(f"{BASE}/library").json()
    assert all(item["builtin"] for item in listed["items"]) and listed["code"]["allowed"] is False and len(listed["templates"]) == 9
    assert client.post(f"{BASE}/check", json={"kind": "rule", "rule": RULE}).json()["ok"] is True
    before = sorted(path.name for path in (tmp_path / "own").iterdir())
    refused = client.post(f"{BASE}/files", json={"kind": "rule", "rule": RULE, "name": "x"})
    assert refused.status_code == 403 and "演示" in refused.json()["detail"] and sorted(path.name for path in (tmp_path / "own").iterdir()) == before


# -- in earnest ------------------------------------------------------------------------------------------------------------------------------------------------

def test_code_is_really_loaded_in_a_process_of_its_own(client, tmp_path):
    """No stand-in: a file that only fails when it is loaded, and one that is right."""
    try:
        fails = client.post(f"{BASE}/check", json={"kind": "code", "code": HEAD + "days = {}['x']\n\n\ndef position(bars):\n    return 1\n", "load": True}).json()
        assert fails["ok"] is False and fails["problems"][0]["line"] == 3
        checked = client.post(f"{BASE}/check", json={"kind": "code", "code": CODE, "load": True}).json()
        assert checked["ok"] is True and checked["params"][0]["key"] == "fast" and warmed
        assert new(client)["params"] == checked["params"]
    finally:
        sandbox.shutdown()


def test_every_place_taken_is_said(client, monkeypatch):
    def busy(*args, **more):
        raise sandbox.Busy("no place")
    monkeypatch.setattr(sandbox, "load", busy)
    answer = client.post(f"{BASE}/check", json={"kind": "code", "code": CODE, "load": True})
    assert answer.status_code == 429 and "等几秒" in answer.json()["detail"]


def test_the_answers_are_english_on_an_english_page(client, quick):
    made = new(client, name="Mine", code=CODE.replace("双均线", "Mine").replace("快线", "fast"))
    said = {"X-Tracker-Language": "en"}
    for answer in (client.get(f"{BASE}/library", headers=said), client.get(f"{BASE}/files/{made['id']}", headers=said),
                   client.post(f"{BASE}/check", headers=said, json={"kind": "rule", "rule": {**RULE, "name": "x"}}), client.get(f"{BASE}/files/x", headers=said),
                   client.post(f"{BASE}/files", headers=said, json={}), client.delete(f"{BASE}/files/custom:none", headers=said)):
        assert chinese_in(answer.json(), (*STAYS, "code", "python", r"templates\[\]\.(code|rule\.name)")) == {}, answer.text[:500]
    assert storage.library_db_path()


# ------------------------------------------------------------------ #
#  The examples as people read them
# ------------------------------------------------------------------ #

def test_the_examples_have_no_part_of_one_in_their_forms():
    for about in listing.EXAMPLES.values():
        for param in about["params"]:
            assert param["min"] <= param["default"] <= param["max"] and "0.0" not in param["label"], param
            assert param["unit"] == "%" or not param["key"].endswith("_pct"), param


@pytest.mark.parametrize("given, held", [({"position_pct": 95}, 0.95), ({"position_pct": 0.95}, 0.95), ({"position_pct": 100}, 1.0), ({"position_pct": 1}, 1),
                                         ({"stop_loss_pct": 8}, 0.08), ({"stop_loss_pct": 0.08}, 0.08), ({"stop_loss_pct": 1}, 0.01), ({"stop_loss_pct": 0.5}, 0.5)])
def test_percent_and_the_part_of_one_that_earlier_versions_sent_are_the_same(given, held):
    (key,) = given
    assert listing.to_class("rsi", given) == {key: held} and listing.to_people("rsi", {key: held}) == {key: round(held * 100, 6)}
    assert listing.to_class("ma_trend", given) == given == listing.to_people("custom:x", given), "only the examples"


@pytest.mark.parametrize("given", [{"position_pct": 3}, {"position_pct": 120}, {"position_pct": 0}, {"stop_loss_pct": 60}, {"stop_loss_pct": -5}])
def test_a_percentage_out_of_range_is_refused(given):
    with pytest.raises(ValueError, match="%"):
        listing.to_class("rsi_mean_reversion", given)


def test_a_line_of_an_examples_log_is_a_sentence_in_both_languages():
    from core.texts import english
    said = listing.log_text("sma_cross", "金叉买入 fast=101.25 slow=99.80")
    assert said == "短均线 101.25 上穿长均线 99.80，买入" and english(said) == "The short average 101.25 crossed above the long one 99.80: buy"
    assert listing.log_text("custom:x", "金叉买入 fast=1 slow=2") == "金叉买入 fast=1 slow=2" and listing.log_text("rsi", "别的") == "别的"
    # Every line that the classes write is known.
    import inspect
    import re
    from backtesting.strategies.examples import dual_ma, rsi_mean_reversion, sma_cross
    for module in (dual_ma, rsi_mean_reversion, sma_cross):
        source = inspect.getsource(module)
        for call in re.findall(r"self\.log\((.*?)\)\n", source, re.DOTALL):
            line = "".join(re.findall(r'f"([^"]*)"', call))
            text = re.sub(r"\{[^{}]*\}", "12.5", line)
            assert listing.log_text("dual_ma", text) != text, line
