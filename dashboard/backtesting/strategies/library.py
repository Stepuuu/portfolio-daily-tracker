"""The strategies a person keeps: files in one folder, every saved text of them in a small database, one way to save.

    library = open_library()
    library.items()                      what GET /strategies/library lists of one's own; broken files are listed with their problem
    library.read("custom:s_1a2b3c4d")    a file with its draft
    library.check(body, load=True)       problems, parameters, the sentence and the code of a rule. Nothing is kept
    library.create(name=, body=)         a new file; save(id, body, base_sha256=), delete(id), versions(id), version(id, sha256)
    library.source("custom:x:Name")      what a run needs: the text or the rule, and the class

A body is {"kind": "code", "code": text} or {"kind": "rule", "rule": spec}. Code is a file ``<file>.py``, a rule ``<file>.rule.json``; both live in
strategies/custom or TRACKER_STRATEGY_DIR. New files are named by the server (s_ and 8 hex digits), because names may be Chinese; files that are
there already keep their ids. A file with several classes is listed once for each, as custom:<file>:<Class>.

A save checks first, loads code in the child process, writes another file beside the old one and puts it in its place in one step, so a crash
leaves the old or the new text, never half of one. A text that fails its check does not touch the file: it is kept as the draft of that file.
What is on disk may have been changed by an editor: a save names the version it began from (``base_sha256``), another one on disk is a Conflict,
and a version the database does not know yet is recorded before it is replaced. Deleting a file keeps its versions.

Reading never writes and never runs code: parameters come from the last check, or from the text when they are plain numbers. Rules need no switch;
code is written and loaded only with TRACKER_ALLOW_CUSTOM_STRATEGIES=1; the demo keeps nothing.
"""
from __future__ import annotations

import json
import os
import re
import secrets
import sqlite3
import tempfile
import threading
import time
from contextlib import closing, suppress
from datetime import datetime
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, Iterator, List, Mapping, Optional, Tuple

from backtesting import storage
from backtesting.contracts import problem_record
from backtesting.strategies import static_check
from backtesting.strategies.spec import check_spec, compact_spec, describe, normalize_spec, rule_params, to_python
from core.texts import msg, texts_of, with_texts

DEFAULT_DIR = Path(__file__).resolve().parent / "custom"
RULE_SUFFIX = ".rule.json"
MAX_SOURCE = 200_000                       # letters of one file
_FILE = re.compile(r"[A-Za-z][A-Za-z0-9_]*")

_TABLES = """
CREATE TABLE IF NOT EXISTS strategy_versions (
    number INTEGER PRIMARY KEY AUTOINCREMENT, file TEXT NOT NULL, kind TEXT NOT NULL, name TEXT NOT NULL, sha256 TEXT NOT NULL,
    source TEXT NOT NULL, note TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL, descriptor TEXT);
CREATE INDEX IF NOT EXISTS strategy_versions_by_file ON strategy_versions (file, kind, number);
CREATE TABLE IF NOT EXISTS strategy_drafts (
    file TEXT NOT NULL, kind TEXT NOT NULL, source TEXT NOT NULL, problem TEXT NOT NULL, saved_at TEXT NOT NULL, PRIMARY KEY (file, kind));
"""


class LibraryError(Exception):
    """Something the person can do about. The message is a sentence for him; ``status`` what an HTTP answer has."""
    status = 422


class NotFound(LibraryError):
    status = 404


class NotAllowed(LibraryError):
    """Own code is switched off, or this is the demo."""
    status = 403


class Conflict(LibraryError):
    """The file is not the version the edit began from. ``current`` is what is on disk now, as ``read`` gives it."""
    status = 409

    def __init__(self, message: str, current: Dict[str, Any]):
        super().__init__(message)
        self.current = current


class Refused(LibraryError):
    """The text has an error. ``problem`` is the first one, ``problems`` all; the file is as it was and the text is its draft."""

    def __init__(self, problems: List[Dict[str, Any]]):
        super().__init__(problems[0]["message"])
        self.problems, self.problem = problems, problems[0]


def code_allowed() -> bool:
    return os.environ.get("TRACKER_ALLOW_CUSTOM_STRATEGIES") == "1" and not storage.demo_mode()


def code_switch() -> Dict[str, Any]:
    """{allowed, reason, rights} for the page. ``rights``: what own code may do on this machine, for the place where it is written; None where none
    can run."""
    if storage.demo_mode():
        return {"allowed": False, "reason": msg("演示里不能运行自己写的代码"), "rights": None}
    rights = msg("自己写的代码在这台电脑上运行，有这个程序的全部权限（文件、网络、密钥）。只运行自己写的，或者看得懂的代码。")
    if code_allowed():
        return {"allowed": True, "reason": None, "rights": rights}
    return {"allowed": False, "reason": rights + msg("默认关闭：设置环境变量 TRACKER_ALLOW_CUSTOM_STRATEGIES=1 并重启后可以用；规则不受影响。"), "rights": rights}


def strategy_dir() -> Path:
    configured = os.environ.get("TRACKER_STRATEGY_DIR", "").strip()
    return Path(configured) if configured else DEFAULT_DIR


def database_path() -> Path:
    """The versions' database."""
    return Path(storage.library_db_path())


def open_library() -> "Library":
    return Library(strategy_dir(), database_path(), writable=not storage.demo_mode())


def _now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


@lru_cache(maxsize=256)
def _report(source: str) -> static_check.Report:
    return static_check.check(source)


# ------------------------------------------------------------------ #
#  Bodies
# ------------------------------------------------------------------ #

def _text_of(body: Mapping[str, Any]) -> Tuple[str, str]:
    """(kind, the text of its file)."""
    kind = body.get("kind")
    if kind == "code" and isinstance(body.get("code"), str):
        text = body["code"].replace("\r\n", "\n").replace("\r", "\n").lstrip("\ufeff")
        text += "" if text.endswith("\n") or not text else "\n"
    elif kind == "rule" and isinstance(body.get("rule"), dict):
        checked, _ = check_spec(body["rule"])
        kept = body["rule"] if checked is None else compact_spec(checked)
        text = json.dumps(kept, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    else:
        raise LibraryError(msg("要给出代码（kind: code）或者规则（kind: rule）"))
    if len(text) > MAX_SOURCE:
        raise LibraryError(msg("文件太长了，最多 {limit} 个字", limit=MAX_SOURCE))
    return kind, text


def _body_of(kind: str, text: str) -> Dict[str, Any]:
    if kind == "code":
        return {"kind": "code", "code": text}
    try:
        rule = json.loads(text)
    except ValueError:
        rule = None
    return {"kind": "rule", "rule": rule if isinstance(rule, dict) else {}}


def _rule_of(text: str) -> Tuple[Optional[Dict[str, Any]], List[Dict[str, Any]]]:
    try:
        spec = json.loads(text)
    except ValueError as error:
        return None, [problem_record(msg("规则文件不是有效的 JSON"), kind="rule", line=getattr(error, "lineno", None), column=getattr(error, "colno", None))]
    return check_spec(spec)


def check(body: Mapping[str, Any], load: bool = False, say=str) -> Dict[str, Any]:
    """CheckAnswer of the pages contract: {ok, problems, params, sentence, python}. ``load``: code is also loaded and tried in the child process, if
    own code is switched on (sandbox.Busy when no place is free). ``say``: the language of the code a rule is turned into."""
    return _checked(*_text_of(body), load, say)[0]


def _checked(kind: str, text: str, load: bool, say=str) -> Tuple[Dict[str, Any], Optional[Dict[str, Any]]]:
    """(CheckAnswer, descriptor of the child or None)."""
    if kind == "rule":
        spec, problems = _rule_of(text)
        answer = {"ok": spec is not None, "problems": problems, "params": None, "sentence": None, "python": None}
        if spec is not None:
            answer.update(params=rule_params(spec), sentence=describe(spec), python=to_python(spec, say))
        return answer, None
    report, descriptor = static_check.check(text), None
    problems, params = report.problems, report.params if report.ok else None
    if load and report.ok and code_allowed():
        from backtesting import sandbox
        found = sandbox.load(text)
        problems, descriptor = found["problems"], found["descriptor"]
        params = descriptor["classes"][0]["params"] if descriptor["classes"] else params
    return {"ok": not static_check.errors(problems), "problems": problems, "params": params, "sentence": None, "python": None}, descriptor


def _named(kind: str, body: Mapping[str, Any], name: str) -> Dict[str, Any]:
    """The body with ``name`` in it: the name of a rule, or 名称 of the code where that has one."""
    if kind == "rule":
        return {"kind": "rule", "rule": {**body["rule"], "name": name}}
    written = re.compile(r"""^(\s*名称\s*=\s*)(["'])[^"'\n]*\2""", re.MULTILINE)
    return {"kind": "code", "code": written.sub(lambda found: found[1] + json.dumps(name, ensure_ascii=False), body["code"], count=1)}


# ------------------------------------------------------------------ #
#  The library
# ------------------------------------------------------------------ #

_writing = threading.RLock()               # one save at a time in this process


class Library:
    def __init__(self, directory: Path, database: Path, writable: bool = True):
        self.directory, self.database, self.writable = Path(directory), Path(database), writable

    # -- files ------------------------------------------------------------ #

    def _files(self) -> Iterator[Tuple[str, str, Path]]:
        """(file, kind, path) of every strategy in the folder, by name. A link that leads out of the folder is left out."""
        if not self.writable or not self.directory.is_dir():
            return
        home = self.directory.resolve()
        for path in sorted(self.directory.iterdir(), key=lambda item: item.name):
            kind, file = ("rule", path.name[:-len(RULE_SUFFIX)]) if path.name.endswith(RULE_SUFFIX) else ("code", path.stem) if path.suffix == ".py" \
                else (None, "")
            if kind and _FILE.fullmatch(file) and path.is_file() and path.resolve().parent == home:
                yield file, kind, path

    def _find(self, strategy_id: str) -> Tuple[str, str, Path]:
        """(file, kind, path) of an id, with or without the class at its end."""
        parts = str(strategy_id).split(":")
        if len(parts) in (2, 3) and parts[0] == "custom":
            for file, kind, path in self._files():
                if file == parts[1]:
                    return file, kind, path
        raise NotFound(msg("没有这个策略文件：{id}", id=strategy_id))

    @staticmethod
    def _text(path: Path) -> str:
        try:
            return path.read_bytes().decode("utf-8").lstrip("\ufeff").replace("\r\n", "\n")
        except UnicodeDecodeError:
            raise LibraryError(msg("{file} 不是 UTF-8 文字，读不出来", file=path.name)) from None

    def _path(self, file: str, kind: str) -> Path:
        return self.directory / (file + (".py" if kind == "code" else RULE_SUFFIX))

    # -- database ----------------------------------------------------------- #

    def _reading(self) -> Optional[sqlite3.Connection]:
        """The database for reading, or None while there is none: reading creates nothing."""
        if not self.writable or not self.database.is_file() or not self.database.stat().st_size:
            return None
        connection = storage.open_for_reading(self.database, timeout=10)
        connection.row_factory = sqlite3.Row
        if not connection.execute("SELECT 1 FROM sqlite_master WHERE name = 'strategy_drafts'").fetchone():
            connection.close()
            return None
        return connection

    def _open(self) -> sqlite3.Connection:
        self.database.parent.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(self.database, timeout=10)
        connection.row_factory = sqlite3.Row
        connection.executescript(_TABLES)
        return connection

    def _rows(self, question: str, values: Tuple[Any, ...] = ()) -> List[sqlite3.Row]:
        connection = self._reading()
        if connection is None:
            return []
        with closing(connection):
            return connection.execute(question, values).fetchall()

    def _known(self, file: str, kind: str, sha256: str) -> Optional[sqlite3.Row]:
        """The newest version with this text."""
        rows = self._rows("SELECT * FROM strategy_versions WHERE file = ? AND kind = ? AND sha256 = ? ORDER BY number DESC LIMIT 1", (file, kind, sha256))
        return rows[0] if rows else None

    # -- reading ------------------------------------------------------------ #

    def items(self) -> List[Dict[str, Any]]:
        """LibraryItem rows of one's own strategies. ``last_run`` is None: the history knows it."""
        counts = {(row["file"], row["kind"]): row["count"] for row in
                  self._rows("SELECT file, kind, COUNT(*) AS count FROM strategy_versions GROUP BY file, kind")}
        out = []
        for file, kind, path in self._files():
            try:
                out += self._items_of(file, kind, path, counts.get((file, kind), 0))
            except (OSError, LibraryError) as error:
                broken = problem_record(error.args[0] if isinstance(error, LibraryError) else msg("{file} 读不出来", file=path.name), kind="load")
                out.append(self._item(file, kind, file, "", [], broken, None, None, counts.get((file, kind), 0)))
        return out

    @staticmethod
    def _item(file, kind, name, summary, params, problem, sha256, updated_at, versions) -> Dict[str, Any]:
        return {"id": f"custom:{file}", "kind": kind, "builtin": False, "name": name, "summary": summary, "params": params, "problem": problem,
                "sha256": sha256, "updated_at": updated_at, "versions": versions, "last_run": None}

    def _items_of(self, file: str, kind: str, path: Path, versions: int) -> List[Dict[str, Any]]:
        text = self._text(path)
        sha256, updated_at = static_check.source_sha256(text), _mtime(path)
        known = self._known(file, kind, sha256)
        if kind == "rule":
            spec, problems = _rule_of(text)
            name = (spec or {}).get("name") or (known and known["name"]) or file
            return [self._item(file, kind, name, "" if spec is None else describe(spec), [] if spec is None else rule_params(spec),
                               problems[0] if spec is None else None, sha256, updated_at, versions)]
        report = _report(text)
        problem = next(iter(static_check.errors(report.problems)), None)
        described = json.loads(known["descriptor"])["classes"] if known and known["descriptor"] else []
        name = report.name or (known and known["name"]) or None
        if len(report.classes) < 2:
            row = described[0] if described else {}
            return [self._item(file, kind, name or row.get("name") or (report.classes or [file])[0] if report.classes != ["position"] else name or file,
                               _summary(report.doc), row.get("params") or report.params or [], problem, sha256, updated_at, versions)]
        out = []
        for cls in report.classes:
            row = next((item for item in described if item["class"] == cls), {})
            own = static_check.check(text, cls)
            item = self._item(file, kind, row.get("name") or cls, _summary(own.doc), row.get("params") or own.params or [], problem, sha256, updated_at, versions)
            out.append({**item, "id": f"custom:{file}:{cls}"})
        return out

    def read(self, strategy_id: str) -> Dict[str, Any]:
        """StrategyFile of the pages contract."""
        file, kind, path = self._find(strategy_id)
        text = self._text(path)
        item = self._items_of(file, kind, path, 0)[0]
        drafts = self._rows("SELECT * FROM strategy_drafts WHERE file = ? AND kind = ?", (file, kind))
        draft = None
        if drafts:
            kept = json.loads(drafts[0]["problem"])
            draft = {"source": _body_of(kind, drafts[0]["source"]), "problem": with_texts(kept["problem"], kept["texts"]), "saved_at": drafts[0]["saved_at"]}
        return {**_body_of(kind, text), "id": f"custom:{file}", "name": item["name"], "sha256": item["sha256"], "updated_at": item["updated_at"],
                "params": item["params"], "problem": item["problem"], "draft": draft}

    def source(self, strategy_id: str) -> Dict[str, Any]:
        """What a run needs: {"kind", "code" or "rule", "class", "sha256", "file_id"}. A broken file raises Refused with its problem."""
        file, kind, path = self._find(strategy_id)
        text, parts = self._text(path), str(strategy_id).split(":")
        problems = _rule_of(text)[1] if kind == "rule" else _report(text).problems
        wrong = static_check.errors(problems)
        if wrong:
            raise Refused(wrong)
        body = {"kind": "rule", "rule": normalize_spec(json.loads(text))} if kind == "rule" else _body_of(kind, text)
        if len(parts) == 3 and (kind == "rule" or parts[2] not in _report(text).classes):
            raise NotFound(msg("没有这个策略文件：{id}", id=strategy_id))
        return {**body, "class": parts[2] if len(parts) == 3 else None, "sha256": static_check.source_sha256(text), "file_id": f"custom:{file}"}

    def versions(self, strategy_id: str) -> Dict[str, Any]:
        """FileVersions, newest first. ``runs`` is 0: the history knows how many. Those of a deleted file are still there."""
        file = str(strategy_id).split(":")[1] if str(strategy_id).startswith("custom:") else ""
        rows = self._rows("SELECT sha256, created_at, note FROM strategy_versions WHERE file = ? ORDER BY number DESC", (file,))
        if not rows:
            self._find(strategy_id)
        return {"items": [{"sha256": row["sha256"], "created_at": row["created_at"], "note": row["note"], "runs": 0} for row in rows]}

    def version(self, strategy_id: str, sha256: str) -> Dict[str, Any]:
        """The body of one version."""
        file = str(strategy_id).split(":")[1] if str(strategy_id).startswith("custom:") else ""
        rows = self._rows("SELECT kind, source FROM strategy_versions WHERE file = ? AND sha256 = ? ORDER BY number DESC LIMIT 1", (file, str(sha256)))
        if not rows:
            raise NotFound(msg("没有这个版本"))
        return _body_of(rows[0]["kind"], rows[0]["source"])

    # -- writing ------------------------------------------------------------ #

    def _may_write(self, kind: str) -> None:
        if not self.writable:
            raise NotAllowed(msg("演示里不能保存策略"))
        if kind == "code" and not code_allowed():
            raise NotAllowed(code_switch()["reason"])

    def create(self, name: str, body: Mapping[str, Any], note: str = "") -> Dict[str, Any]:
        """A new file under a name of its own. Refused leaves nothing behind."""
        name = " ".join(str(name).split())[:60]
        if not name:
            raise LibraryError(msg("给策略起一个名字"))
        kind, _ = _text_of(body)
        self._may_write(kind)
        kind, text = _text_of(_named(kind, body, name))
        answer, descriptor = _checked(kind, text, True)
        if not answer["ok"]:
            raise Refused(static_check.errors(answer["problems"]))
        with _writing:
            taken = {file for file, _, _ in self._files()} | {row["file"] for row in self._rows("SELECT DISTINCT file FROM strategy_versions")}
            file = next(found for found in iter(lambda: f"s_{secrets.token_hex(4)}", None) if found not in taken)
            self._put(file, kind, text, name, note, descriptor)
        return self.read(f"custom:{file}")

    def put(self, file: str, body: Mapping[str, Any], note: str = "") -> Dict[str, Any]:
        """Code under a file name one chose oneself: a new file, or the next version of the one that has the name."""
        self._may_write("code")
        if any(name == file for name, _, _ in self._files()):
            return self.save(f"custom:{file}", body, self.read(f"custom:{file}")["sha256"], note)
        if not _FILE.fullmatch(file):
            raise LibraryError(msg("策略文件名只允许字母、数字和下划线"))
        kind, text = _text_of(body)
        answer, descriptor = _checked(kind, text, True)
        if not answer["ok"]:
            raise Refused(static_check.errors(answer["problems"]))
        with _writing:
            self._put(file, kind, text, answer_name(kind, text) or file, note, descriptor)
        return self.read(f"custom:{file}")

    def save(self, strategy_id: str, body: Mapping[str, Any], base_sha256: str, note: str = "") -> Dict[str, Any]:
        """A new version of a file. Conflict when the file on disk is not ``base_sha256``; Refused when the text has an error, which is then the draft."""
        file, kind, path = self._find(strategy_id)
        if body.get("kind") != kind:
            raise LibraryError(msg("规则文件不能存成代码，代码也不能存成规则；请另存为新的策略"))
        self._may_write(kind)
        _, text = _text_of(body)
        self._same_version(file, path, base_sha256)
        answer, descriptor = _checked(kind, text, True)
        if not answer["ok"]:
            problems = static_check.errors(answer["problems"])
            self._keep_draft(file, kind, text, problems[0])
            raise Refused(problems)
        with _writing:
            old = self._same_version(file, path, base_sha256)            # the check took a while
            name = (answer_name(kind, text) or self._items_of(file, kind, path, 0)[0]["name"])
            self._put(file, kind, text, name, note, descriptor, old)
        return self.read(f"custom:{file}")

    def _same_version(self, file: str, path: Path, base_sha256: str) -> str:
        """The text on disk, when it is the version the edit began from."""
        text = self._text(path)
        if static_check.source_sha256(text) != base_sha256:
            raise Conflict(msg("这个文件在别处改过了：先看看现在的内容，再决定保留哪一份"), self.read(f"custom:{file}"))
        return text

    def _put(self, file: str, kind: str, text: str, name: str, note: str, descriptor: Optional[Dict[str, Any]], old: Optional[str] = None) -> None:
        """Write the version and the file. ``old``: what is on disk now; recorded as well when the database does not have it."""
        self.directory.mkdir(parents=True, exist_ok=True)
        path = self._path(file, kind)
        self._sweep()
        handle, temporary = tempfile.mkstemp(prefix=".saving-", dir=self.directory)
        try:
            with os.fdopen(handle, "w", encoding="utf-8", newline="\n") as out:
                out.write(text)
                out.flush()
                os.fsync(out.fileno())
            os.chmod(temporary, 0o600)
            with closing(self._open()) as connection, connection:
                if old is not None and not connection.execute("SELECT 1 FROM strategy_versions WHERE file = ? AND kind = ? AND sha256 = ?",
                                                              (file, kind, static_check.source_sha256(old))).fetchone():
                    self._version(connection, file, kind, name, old, msg("在别处修改的版本"), None)
                if old != text:
                    self._version(connection, file, kind, name, text, note, descriptor)
                connection.execute("DELETE FROM strategy_drafts WHERE file = ? AND kind = ?", (file, kind))
                os.replace(temporary, path)                              # inside: when this fails nothing of the above is kept
        except BaseException:
            Path(temporary).unlink(missing_ok=True)
            raise

    def _sweep(self) -> None:
        """Half-written files of a program that was killed while it saved. Those of today may belong to one that is at it."""
        for left in self.directory.glob(".saving-*"):
            with suppress(OSError):
                if time.time() - left.stat().st_mtime > 86_400:
                    left.unlink()

    @staticmethod
    def _version(connection, file, kind, name, text, note, descriptor) -> None:
        connection.execute("INSERT INTO strategy_versions (file, kind, name, sha256, source, note, created_at, descriptor) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                           (file, kind, str(name), static_check.source_sha256(text), text, str(note)[:200], _now(),
                            None if descriptor is None else json.dumps(descriptor, ensure_ascii=False)))

    def _keep_draft(self, file: str, kind: str, text: str, problem: Mapping[str, Any]) -> None:
        kept = json.dumps({"problem": problem, "texts": texts_of(problem)}, ensure_ascii=False)
        with _writing, closing(self._open()) as connection, connection:
            connection.execute("INSERT OR REPLACE INTO strategy_drafts (file, kind, source, problem, saved_at) VALUES (?, ?, ?, ?, ?)",
                               (file, kind, text, kept, _now()))

    def forget_draft(self, strategy_id: str) -> None:
        file, kind, _ = self._find(strategy_id)
        if self._rows("SELECT 1 FROM strategy_drafts WHERE file = ? AND kind = ?", (file, kind)):
            with _writing, closing(self._open()) as connection, connection:
                connection.execute("DELETE FROM strategy_drafts WHERE file = ? AND kind = ?", (file, kind))

    def delete(self, strategy_id: str) -> None:
        """Remove the file. Its versions stay, the last text among them."""
        file, kind, path = self._find(strategy_id)
        self._may_write(kind)
        with _writing:
            try:
                text = self._text(path)
            except LibraryError:
                raise LibraryError(msg("{file} 不是 UTF-8 文字，不能替你留一份底稿；请自己到文件夹里删除", file=path.name)) from None
            with closing(self._open()) as connection, connection:
                if not connection.execute("SELECT 1 FROM strategy_versions WHERE file = ? AND kind = ? AND sha256 = ?",
                                          (file, kind, static_check.source_sha256(text))).fetchone():
                    self._version(connection, file, kind, answer_name(kind, text) or file, text, msg("删除前的版本"), None)
                connection.execute("DELETE FROM strategy_drafts WHERE file = ? AND kind = ?", (file, kind))
                path.unlink()


def answer_name(kind: str, text: str) -> Optional[str]:
    """The name a text gives itself: 名称 of code, the name of a rule."""
    if kind == "code":
        return _report(text).name
    spec, _ = _rule_of(text)
    return (spec or {}).get("name")


def _summary(doc: str) -> str:
    return doc.strip().split("\n")[0][:200] if doc else ""


def _mtime(path: Path) -> str:
    return datetime.fromtimestamp(path.stat().st_mtime).astimezone().isoformat(timespec="seconds")


def template_items() -> List[Dict[str, Any]]:
    """What "新建策略" offers (templates.py)."""
    from backtesting.strategies import templates
    return templates.listed()
