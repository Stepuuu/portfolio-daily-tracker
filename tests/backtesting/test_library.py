"""strategies/library.py: files, versions, drafts, conflicts, and that reading neither writes nor runs anything."""
import json
import os
import time
from pathlib import Path

import pytest

from backtesting.strategies import library
from backtesting.strategies.library import Conflict, Library, LibraryError, NotAllowed, NotFound, Refused
from core.texts import Msg, english

HEAD = "from backtesting.write import *\n"
CODE = HEAD + '名称 = "双均线"\ndef position(bars, fast=Param(10, 2, 60, "快线")):\n    return sma(bars.close, fast) > sma(bars.close, 30)\n'
RULE = {"version": 2, "name": "站上均线", "entry": {"rule": "compare", "left": {"indicator": "close"}, "op": ">", "right": {"indicator": "sma", "period": 20}},
        "exits": [{"rule": "compare", "left": {"indicator": "close"}, "op": "<", "right": {"indicator": "sma", "period": 20}}], "stop_pct": 8}


@pytest.fixture
def loads(monkeypatch):
    """The child process is not started: what it would say is ``problems`` and the descriptor of a class with one parameter."""
    from backtesting import sandbox
    said = {"problems": [], "calls": 0}

    def load(source, param_sets=None, **more):
        said["calls"] += 1
        return {"problems": said["problems"], "descriptor": {"classes": [{"class": "position", "name": "双均线", "params": [{"key": "fast"}]}], "imports": {}}}
    monkeypatch.setattr(sandbox, "load", load)
    return said


@pytest.fixture
def shelf(tmp_path, monkeypatch, loads):
    monkeypatch.setenv("TRACKER_ALLOW_CUSTOM_STRATEGIES", "1")
    monkeypatch.delenv("TRACKER_DEMO_MODE", raising=False)
    return Library(tmp_path / "own", tmp_path / "db" / "versions.db")


def code(text=CODE):
    return {"kind": "code", "code": text}


def rule(**more):
    return {"kind": "rule", "rule": {**RULE, **more}}


def files(path):
    return {str(item.relative_to(path)): item.read_bytes() for item in sorted(path.rglob("*")) if item.is_file()}


# -- keeping ------------------------------------------------------------------ #

def test_a_new_file_has_a_name_of_its_own_and_a_first_version(shelf):
    made = shelf.create("  我的  双均线 ", code(), note="开始")
    assert made["id"].startswith("custom:s_") and len(made["id"]) == len("custom:s_") + 8 and made["name"] == "我的 双均线"
    assert '名称 = "我的 双均线"' in made["code"] and made["problem"] is None and made["draft"] is None and made["params"] == [{"key": "fast"}]
    assert (shelf.directory / f"{made['id'][7:]}.py").read_text("utf-8") == made["code"]
    assert [(row["note"], row["sha256"], row["runs"]) for row in shelf.versions(made["id"])["items"]] == [("开始", made["sha256"], 0)]
    assert shelf.version(made["id"], made["sha256"]) == {"kind": "code", "code": made["code"]}


def test_code_without_a_name_in_it_keeps_the_given_one(shelf):
    made = shelf.create("无名", code(CODE.replace('名称 = "双均线"\n', "")))
    assert made["name"] == "无名" and "名称" not in made["code"] and shelf.items()[0]["name"] == "无名"


def test_a_rule_is_a_file_too(shelf):
    made = shelf.create("站上均线 20", rule())
    assert made["kind"] == "rule" and made["rule"]["name"] == "站上均线 20" and made["name"] == "站上均线 20"
    assert "target_pct" not in made["rule"], "what is off is left out"
    assert (shelf.directory / f"{made['id'][7:]}.rule.json").is_file()
    [item] = shelf.items()
    assert item["summary"] == "收盘价大于 20 日均线时买入；收盘价小于 20 日均线时卖出；亏 8% 止损。" and item["versions"] == 1
    assert {param["key"] for param in item["params"]} == {"/entry/right/period", "/exits/0/right/period", "/stop_pct", "/position_pct"}


def test_saving_makes_a_version_and_a_saved_file_is_never_half_written(shelf, monkeypatch):
    made = shelf.create("x", code())
    text = made["code"].replace("30", "40")
    saved = shelf.save(made["id"], code(text), made["sha256"], note="慢一点")
    assert saved["code"] == text and [row["note"] for row in shelf.versions(made["id"])["items"]] == ["慢一点", ""]
    assert shelf.save(made["id"], code(text), saved["sha256"])["sha256"] == saved["sha256"] and len(shelf.versions(made["id"])["items"]) == 2, "no change, no version"
    before = files(shelf.directory)

    def broken(*args):
        raise OSError("disk full")
    monkeypatch.setattr(library.os, "replace", broken)
    with pytest.raises(OSError):
        shelf.save(made["id"], code(text.replace("40", "50")), saved["sha256"])
    assert files(shelf.directory) == before and len(shelf.versions(made["id"])["items"]) == 2, "neither the file nor a version, and nothing is left lying about"


def test_a_text_with_a_mistake_is_kept_as_a_draft_and_the_file_as_it_was(shelf, loads):
    made = shelf.create("x", code())
    wrong = made["code"].replace("sma(bars.close, 30)", "smaa(bars.close, 30)")
    with pytest.raises(Refused) as caught:
        shelf.save(made["id"], code(wrong), made["sha256"])
    assert caught.value.problem["line"] == 4 and caught.value.status == 422 and "smaa" in str(caught.value)
    kept = shelf.read(made["id"])
    assert kept["code"] == made["code"] and kept["draft"]["source"] == code(wrong) and kept["draft"]["problem"] == caught.value.problem
    assert isinstance(kept["draft"]["problem"]["message"], Msg) and english(kept["draft"]["problem"]["message"]) == "There is no name smaa"
    shelf.save(made["id"], code(made["code"].replace("30", "35")), made["sha256"])
    assert shelf.read(made["id"])["draft"] is None, "what was saved after it replaces it"
    loads["problems"] = [{**caught.value.problem, "message": "试跑出错"}]
    with pytest.raises(Refused, match="试跑出错"):
        shelf.save(made["id"], code(made["code"]), shelf.read(made["id"])["sha256"])
    shelf.forget_draft(made["id"])
    assert shelf.read(made["id"])["draft"] is None


def test_a_wrong_rule_is_kept_as_a_draft_with_its_place(shelf):
    made = shelf.create("x", rule())
    with pytest.raises(Refused) as caught:
        shelf.save(made["id"], rule(stop_pct=200), made["sha256"])
    assert caught.value.problem["path"] == "/stop_pct" and shelf.read(made["id"])["draft"]["source"]["rule"]["stop_pct"] == 200


def test_a_wrong_new_file_leaves_nothing(shelf):
    with pytest.raises(Refused):
        shelf.create("x", code("def position(bars)\n"))
    assert not shelf.directory.exists() and not shelf.database.exists()
    with pytest.raises(LibraryError, match="起一个名字"):
        shelf.create("  ", code())
    with pytest.raises(LibraryError, match="要给出代码"):
        shelf.create("x", {"kind": "code"})
    with pytest.raises(LibraryError, match="文件太长了"):
        shelf.create("x", code("#" * 300_000))


def test_what_an_editor_changed_is_never_overwritten_unseen(shelf):
    made = shelf.create("x", code())
    path = shelf.directory / f"{made['id'][7:]}.py"
    path.write_text(made["code"].replace("30", "33"), "utf-8")
    with pytest.raises(Conflict) as caught:
        shelf.save(made["id"], code(made["code"].replace("30", "40")), made["sha256"])
    assert caught.value.status == 409 and "33" in caught.value.current["code"]
    saved = shelf.save(made["id"], code(made["code"].replace("30", "40")), caught.value.current["sha256"])
    notes = [row["note"] for row in shelf.versions(made["id"])["items"]]
    assert notes == ["", "在别处修改的版本", ""] and "33" in shelf.version(made["id"], shelf.versions(made["id"])["items"][1]["sha256"])["code"]
    assert "40" in saved["code"]


def test_deleting_keeps_the_versions(shelf):
    made = shelf.create("x", code())
    path = shelf.directory / f"{made['id'][7:]}.py"
    path.write_text(made["code"] + "# 在外面加的\n", "utf-8")
    shelf.delete(made["id"])
    assert not path.exists() and shelf.items() == []
    rows = shelf.versions(made["id"])["items"]
    assert [row["note"] for row in rows] == ["删除前的版本", ""] and "在外面加的" in shelf.version(made["id"], rows[0]["sha256"])["code"]
    with pytest.raises(NotFound):
        shelf.read(made["id"])


def test_kinds_are_not_mixed(shelf):
    made = shelf.create("x", rule())
    with pytest.raises(LibraryError, match="另存为新的策略"):
        shelf.save(made["id"], code(), made["sha256"])


# -- files that were there before -------------------------------------------------- #

def put(shelf, name, text):
    shelf.directory.mkdir(parents=True, exist_ok=True)
    (shelf.directory / name).write_text(text, "utf-8")


OLD = "from backtesting.strategies.base import Strategy\nclass {name}(Strategy):\n    '''{doc}'''\n    parameters = {{'n': 5}}\n    def on_bar(self):\n        self.buy(pct_cash=0.5)\n"


def test_files_of_before_keep_their_ids(shelf):
    put(shelf, "my_trend.py", OLD.format(name="Trend", doc="跟着走"))
    put(shelf, "two.py", OLD.format(name="First", doc="一") + OLD.format(name="Second", doc="二").split("\n", 1)[1])
    put(shelf, "_draft.py", CODE)
    put(shelf, "__init__.py", "")
    put(shelf, "notes.txt", "x")
    assert [(item["id"], item["name"], item["summary"], item["versions"]) for item in shelf.items()] == [
        ("custom:my_trend", "Trend", "跟着走", 0), ("custom:two:First", "First", "一", 0), ("custom:two:Second", "Second", "二", 0)]
    assert shelf.source("custom:two:Second")["class"] == "Second" and shelf.source("custom:my_trend")["class"] is None
    assert shelf.read("custom:two:Second")["id"] == "custom:two"
    for wrong in ("custom:two:Third", "custom:none", "custom:../two", "preset:x", "custom:__init__", ""):
        with pytest.raises(NotFound):
            shelf.source(wrong)


def test_a_broken_file_is_listed_with_its_problem(shelf):
    put(shelf, "broken.py", "def position(bars)\n    return 1\n")
    put(shelf, "odd.rule.json", "{")
    put(shelf, "wrong.rule.json", json.dumps({**RULE, "stop_pct": -1}))
    (shelf.directory / "bytes.py").write_bytes(b"\xff\xfe\x00")
    items = {item["id"]: item for item in shelf.items()}
    assert items["custom:broken"]["problem"]["line"] == 1 and items["custom:odd"]["problem"]["message"] == "规则文件不是有效的 JSON"
    assert items["custom:wrong"]["problem"]["path"] == "/stop_pct" and "不是 UTF-8 文字" in items["custom:bytes"]["problem"]["message"]
    assert shelf.read("custom:broken")["code"].startswith("def position") and shelf.read("custom:odd")["rule"] == {}
    with pytest.raises(Refused):
        shelf.source("custom:broken")


def test_a_link_out_of_the_folder_is_no_strategy(shelf, tmp_path):
    (tmp_path / "secret.py").write_text(CODE, "utf-8")
    shelf.directory.mkdir(parents=True)
    try:
        os.symlink(tmp_path / "secret.py", shelf.directory / "link.py")
    except OSError:
        pytest.skip("no links here")
    assert shelf.items() == []


# -- who may do what ------------------------------------------------------------------- #

def test_reading_writes_nothing_and_runs_nothing(shelf, loads, tmp_path):
    assert shelf.items() == [] and list(tmp_path.iterdir()) == []
    put(shelf, "mine.py", CODE)
    before = files(tmp_path)
    shelf.items(), shelf.read("custom:mine"), shelf.versions("custom:mine"), shelf.source("custom:mine")
    assert files(tmp_path) == before and loads["calls"] == 0
    made = shelf.create("x", code())
    before, calls = files(tmp_path), loads["calls"]
    shelf.items(), shelf.read(made["id"]), shelf.versions(made["id"]), shelf.version(made["id"], made["sha256"]), shelf.source(made["id"])
    assert files(tmp_path) == before and loads["calls"] == calls


def test_code_needs_the_switch_and_rules_do_not(shelf, monkeypatch, loads):
    monkeypatch.delenv("TRACKER_ALLOW_CUSTOM_STRATEGIES")
    with pytest.raises(NotAllowed, match="TRACKER_ALLOW_CUSTOM_STRATEGIES=1") as caught:
        shelf.create("x", code())
    switch = library.code_switch()
    assert caught.value.status == 403 and (switch["allowed"], switch["reason"]) == (False, str(caught.value))
    assert "全部权限（文件、网络、密钥）" in switch["rights"] and switch["reason"].startswith(switch["rights"]), "what own code may do is said where it is switched on"
    monkeypatch.setenv("TRACKER_ALLOW_CUSTOM_STRATEGIES", "1")
    assert library.code_switch() == {"allowed": True, "reason": None, "rights": switch["rights"]}, "and where it is written"
    monkeypatch.delenv("TRACKER_ALLOW_CUSTOM_STRATEGIES")
    assert shelf.create("x", rule())["kind"] == "rule"
    answer = library.check(code(), load=True)
    assert answer["ok"] and loads["calls"] == 0, "the text is checked, nothing is loaded"


def test_the_demo_keeps_nothing(monkeypatch, tmp_path):
    monkeypatch.setenv("TRACKER_DEMO_MODE", "1")
    monkeypatch.setenv("PORTFOLIO_DIR", str(tmp_path))
    monkeypatch.setenv("TRACKER_ALLOW_CUSTOM_STRATEGIES", "1")
    monkeypatch.setenv("TRACKER_STRATEGY_DIR", str(tmp_path / "own"))
    put(Library(tmp_path / "own", tmp_path / "x.db"), "mine.py", CODE)
    shelf = library.open_library()
    assert shelf.items() == [] and library.code_switch()["allowed"] is False and library.code_switch()["rights"] is None
    with pytest.raises(NotAllowed):
        shelf.create("x", rule())


def test_where_the_files_and_the_versions_are(monkeypatch, tmp_path):
    monkeypatch.delenv("TRACKER_DEMO_MODE", raising=False)
    monkeypatch.delenv("TRACKER_STRATEGY_DIR", raising=False)
    monkeypatch.setenv("TRACKER_BACKTEST_DIR", str(tmp_path))
    shelf = library.open_library()
    assert shelf.directory == Path(library.__file__).resolve().parent / "custom" and shelf.database.parent == tmp_path
    monkeypatch.setenv("TRACKER_STRATEGY_DIR", str(tmp_path / "mine"))
    assert library.open_library().directory == tmp_path / "mine"


# -- checking ------------------------------------------------------------------------------ #

def test_the_answer_to_a_check(shelf, loads):
    answer = library.check(code())
    assert answer == {"ok": True, "problems": [], "params": [{"key": "fast", "label": "快线", "type": "integer", "unit": None, "default": 10, "min": 2,
                                                              "max": 60, "step": 1, "choices": None}], "sentence": None, "python": None}
    assert library.check(code(), load=True)["params"] == [{"key": "fast"}] and loads["calls"] == 1
    wrong = library.check(code("x = "), load=True)
    assert not wrong["ok"] and wrong["params"] is None and loads["calls"] == 1, "nothing is loaded that cannot be read"
    answer = library.check(rule())
    assert answer["ok"] and answer["sentence"].startswith("收盘价大于 20 日均线时买入") and "class Rule(Strategy):" in answer["python"]
    wrong = library.check(rule(stop_pct=-1))
    assert not wrong["ok"] and wrong["params"] is wrong["sentence"] is wrong["python"] is None


def test_a_real_save_loads_the_code_in_a_child(tmp_path, monkeypatch, children):  # noqa: F811
    monkeypatch.setenv("TRACKER_ALLOW_CUSTOM_STRATEGIES", "1")
    shelf = Library(tmp_path / "own", tmp_path / "versions.db")
    made = shelf.create("x", code(HEAD + "n = 4 * 5\ndef position(bars, days=Param(n, 1, 60, '天数')):\n    return bars.close > sma(bars.close, days)\n"))
    assert made["params"][0]["default"] == 20 and shelf.items()[0]["params"][0]["label"] == "天数", "a worked-out parameter is known from the load"
    with pytest.raises(Refused) as caught:
        shelf.create("x", code(HEAD + "def position(bars):\n    return (bars.close > 0) * 95\n"))
    assert caught.value.problem["kind"] == "order" and len(shelf.items()) == 1


from tests.backtesting.strategy_runs import children  # noqa: E402, F401 - a fixture


def test_what_a_program_left_that_was_killed_while_it_saved_goes_after_a_day(shelf):
    made = shelf.create("x", code())
    old, recent = shelf.directory / ".saving-old1", shelf.directory / ".saving-new1"
    for path in (old, recent):
        path.write_text("half")
    os.utime(old, (time.time() - 100_000,) * 2)
    shelf.save(made["id"], code(made["code"].replace("30", "40")), made["sha256"])
    assert not old.exists() and recent.exists(), "one of today may belong to a program that is at it"
