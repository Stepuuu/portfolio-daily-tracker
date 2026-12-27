"""The runs of this process: how far each one is, what came out, and which checks are still made (``RunSnapshot3`` of the pages contract)."""
from __future__ import annotations

import threading
from collections import OrderedDict
from datetime import datetime
from typing import Any, Dict, List, Optional

from backtesting.run_spec import UserError
from core.texts import msg


def now_text() -> str:
    """The time with its offset, to the second."""
    return datetime.now().astimezone().isoformat(timespec="seconds")


STAGES = (("prepare_data", msg("准备数据")), ("simulate", msg("模拟交易")), ("stats", msg("统计")))


STAGE_LABELS = {**dict(STAGES), "done": msg("完成")}


STAGE_DETAILS = {"cache": msg("本地缓存"), "download": msg("下载中，第一次要 5 到 20 秒"), "demo": msg("演示数据（本地生成）")}
#: The same as a whole sentence, by the detail of the stage.
STAGE_TEXTS = {STAGE_DETAILS["cache"]: msg("正在读行情"), STAGE_DETAILS["download"]: msg("正在下载行情，第一次要 5 到 20 秒"),
               STAGE_DETAILS["demo"]: msg("正在生成演示行情"), None: msg("正在准备行情")}


#: The kind of a run with several stocks (portfolio/service.py). It has routes of its own: nobody else is given its task.
PORTFOLIO = "portfolio"


class RunTask:
    """One run in the registry.

    Worker threads (the run, the reflection) change a task only under its lock
    (`update`, `set_reflection`, `report`), and readers copy it under the same lock
    (`snapshot`, `legacy_status`, `legacy_copy`). The dicts it holds (result, legacy,
    error, reflection) are never changed in place once set: a change replaces the
    dict, so what a reader holds stays consistent.
    """

    _FIELDS = frozenset({"status", "stage", "stage_detail", "progress", "started_at", "finished_at", "result",
                         "legacy", "error", "reflection", "subject", "saved", "checks", "problem", "logs", "logs_dropped", "starred", "data_changed",
                         "save_note", "replaced"})

    def __init__(self, run_id: str, kind: str = "run", request: Optional[Dict[str, Any]] = None):
        self.lock = threading.RLock()
        self.id = run_id
        self.kind = kind                       # run / legacy / rerun / saved (loaded from history) / portfolio
        self.request = request                 # the body it was asked with, only the fields that were sent; None: a saved run
        self.subject: Optional[str] = None     # the stock a search is at
        self.status = "queued"                 # queued / running / completed / failed / cancelled
        self.stage: Optional[str] = None       # prepare_data / simulate / stats / done
        self.stage_detail: Optional[str] = None
        self.progress: Optional[float] = None
        self.created_at = now_text()
        self.started_at: Optional[str] = None
        self.finished_at: Optional[str] = None
        self.result: Optional[Dict[str, Any]] = None
        self.legacy: Optional[Dict[str, Any]] = None
        self.error: Optional[Dict[str, Any]] = None
        self.reflection: Dict[str, Any] = {"status": "none", "result": None, "message": None}
        self.saved = False
        self.replaced = False                  # it was saved, and a later run of the same settings took the place of its record
        self.save_note: Optional[str] = None                       # it should have been kept and was not: why
        self.problem: Optional[Dict[str, Any]] = None              # the mistake of the strategy that ended the run
        self.logs: List[Dict[str, Any]] = []                       # what a failed strategy wrote before
        self.logs_dropped = 0
        self.checks: Optional[Dict[str, Any]] = None               # {state, done, total} of the checks after the run; None: nothing left
        self.starred: Optional[bool] = None                        # None: not a saved run
        self.data_changed: Optional[Dict[str, Any]] = None
        self.data_seen: Any = None                        # data_since.signature() of the bars that data_changed speaks of
        self.plan: Any = None                                      # what ran, while its checks may still need it
        self.checks_done = threading.Event()                       # nothing is checked any more
        self.stop_checks = threading.Event()
        self.cancel_event = threading.Event()
        self.done_event = threading.Event()
        self.reflection_done = threading.Event()

    def update(self, **fields) -> None:
        unknown = set(fields) - self._FIELDS
        if unknown:
            raise AttributeError(f"RunTask has no field {', '.join(sorted(unknown))}")
        with self.lock:
            for key, value in fields.items():
                setattr(self, key, value)

    def set_reflection(self, state: Dict[str, Any], legacy: Optional[Dict[str, Any]] = None) -> None:
        """Replace the reflection state (and the legacy response's reflection keys)."""
        with self.lock:
            self.reflection = dict(state)
            if legacy and self.legacy is not None:
                self.legacy = {**self.legacy, **legacy}

    def legacy_copy(self) -> Optional[Dict[str, Any]]:
        with self.lock:
            return dict(self.legacy) if self.legacy is not None else None

    # Callbacks for the engine.
    def report(self, stage: str, detail: Any = None) -> None:
        with self.lock:
            if stage == "simulate" and isinstance(detail, (int, float)):
                self.stage, self.progress = "simulate", float(detail)
            elif stage in STAGE_LABELS:
                self.stage = stage
                self.stage_detail = STAGE_DETAILS.get(detail, detail) if isinstance(detail, str) else None
                self.progress = None

    def cancelled(self) -> bool:
        return self.cancel_event.is_set()

    @property
    def finished(self) -> bool:
        return self.status in ("completed", "failed", "cancelled")

    @property
    def stage_text(self) -> str:
        """What it is doing, one sentence that says nothing twice."""
        if self.subject:                       # a search: which of its stocks it is at
            return msg("正在下载 {name} 的行情，第一次要 5 到 20 秒", name=self.subject) if self.stage_detail == STAGE_DETAILS["download"] else \
                msg("正在试 {name}", name=self.subject)
        if self.stage == "prepare_data":
            return STAGE_TEXTS.get(self.stage_detail, STAGE_TEXTS[None])
        return {"simulate": msg("正在逐日模拟交易"), "stats": msg("正在算结果")}.get(self.stage, msg("正在排队"))

    @property
    def checking(self) -> bool:
        return bool(self.checks) and self.checks["state"] in ("waiting", "running")

    def told(self, done: Optional[int] = None, state: Optional[str] = None, total: Optional[int] = None, **parts: Any) -> None:
        """The checks after the run went on: how far they are, and the parts of the result they changed (trust, costs, robust)."""
        with self.lock:
            before = self.checks or {"state": "waiting", "done": 0, "total": 0}
            self.checks = {"state": state or before["state"], "done": before["done"] if done is None else done,
                           "total": before["total"] if total is None else total}
            if parts and self.result is not None:
                self.result = {**self.result, **parts}

    def trust_answer(self) -> Dict[str, Any]:
        """TrustAnswer of the pages contract."""
        with self.lock:
            result = self.result or {}
            return {"checks": self.checks, "trust": result.get("trust"), "costs": result.get("costs"), "robust": result.get("robust")}

    @property
    def reflecting(self) -> bool:
        return self.reflection.get("status") == "pending"

    def snapshot(self, with_result: bool = True) -> Dict[str, Any]:
        with self.lock:
            return self._snapshot(with_result)

    def _snapshot(self, with_result: bool) -> Dict[str, Any]:
        return {
            "run_id": self.id,
            "kind": self.kind,
            "status": self.status,
            "stage": self.stage,
            "stage_label": STAGE_LABELS.get(self.stage) if self.stage else None,
            "stage_detail": self.stage_detail,
            "progress": self.progress,
            "stages": [{"id": key, "label": label} for key, label in STAGES],
            "created_at": self.created_at,
            "started_at": self.started_at,
            "finished_at": self.finished_at,
            "error": self.error,
            "saved_to_history": self.saved,
            "reflection": dict(self.reflection),
            "result": self.result if with_result else None,
            "problem": self.problem,
            "logs": self.logs,
            "logs_dropped": self.logs_dropped,
            "checks": self.checks,
            "starred": self.starred,
            "data_changed": self.data_changed,
            "save_note": None if self.saved else self.save_note,
            "request": self.request,
            "stage_text": None if self.finished else self.stage_text,
        }

    def legacy_status(self) -> Dict[str, Any]:
        with self.lock:
            return self._legacy_status()

    def _legacy_status(self) -> Dict[str, Any]:
        """The shape of the legacy GET /status/{run_id}."""
        status = {"queued": "running"}.get(self.status, self.status)
        if self.status == "completed":
            progress = "完成"
        elif self.error:
            progress = f"错误: {self.error['message']}"
        elif self.status == "cancelled":
            progress = "已取消"
        else:
            progress = STAGE_LABELS.get(self.stage, "排队中") if self.stage else "排队中"
        out = {"status": status, "progress": progress, "run_id": self.id, "has_result": self.legacy is not None}
        if self.error:
            out["message"] = self.error["message"]
        return out


class TaskRegistry:
    """In-process runs: at most `max_active` unfinished, at most `max_finished` kept after."""

    def __init__(self, max_finished: int = 50, max_active: int = 4):
        self.max_finished = max_finished
        self.max_active = max_active
        self._tasks: "OrderedDict[str, RunTask]" = OrderedDict()
        self._lock = threading.Lock()

    def __len__(self) -> int:
        return len(self._tasks)

    def __contains__(self, run_id) -> bool:
        return run_id in self._tasks

    def get(self, run_id: str, *, portfolio: bool = False) -> Optional[RunTask]:
        """The task of a run; one with several stocks only for who asks for those, and the other way round."""
        with self._lock:
            return self._get(run_id, portfolio)

    def _get(self, run_id: str, portfolio: bool) -> Optional[RunTask]:
        task = self._tasks.get(run_id)
        return task if task is not None and (task.kind == PORTFOLIO) is portfolio else None

    def values(self) -> List[RunTask]:
        with self._lock:
            return list(self._tasks.values())

    def remove(self, run_id: str, *, portfolio: bool = False) -> bool:
        """Drop a finished task; whether there was one."""
        with self._lock:
            return self._get(run_id, portfolio) is not None and self._tasks.pop(run_id, None) is not None

    def clear(self) -> None:
        with self._lock:
            for task in self._tasks.values():
                task.cancel_event.set()
                task.stop_checks.set()
            self._tasks.clear()

    def active(self) -> int:
        with self._lock:
            return self._active()

    def _active(self) -> int:
        return sum(1 for task in self._tasks.values() if not task.finished)

    def add(self, task: RunTask, *, limit: bool = True) -> RunTask:
        with self._lock:
            if limit and self._active() >= self.max_active:
                raise UserError(msg("同时进行的回测已有 {count} 个，请等其中一个完成后再试", count=self.max_active), 429)
            self._tasks[task.id] = task
            self._evict()
        return task

    def add_if_absent(self, task: RunTask) -> RunTask:
        """The task registered under task.id, or `task` registered now (never replaces one)."""
        with self._lock:
            current = self._tasks.get(task.id)
            if current is not None:
                return current
            self._tasks[task.id] = task
            self._evict()
        return task

    def _evict(self) -> None:
        # A run whose reflection is still being written, or which is still being checked, stays: its worker updates
        # this object, and a task rebuilt from history in its place would never see it.
        finished = [run_id for run_id, task in self._tasks.items() if task.finished and not task.reflecting and not task.checking]
        for run_id in finished[:max(0, len(finished) - self.max_finished)]:
            del self._tasks[run_id]

    def evict(self) -> None:
        with self._lock:
            self._evict()

    def cancel(self, run_id: str) -> Optional[RunTask]:
        """Stop a run that is not finished, or the checks of one that is: its result stays."""
        task = self.get(run_id)
        if task is not None:
            (task.stop_checks if task.finished else task.cancel_event).set()
        return task

    def stop_checks(self, run_id: str) -> None:
        """Nobody looks at this run any more: its checks need not go on. A run that is not finished goes on."""
        task = self.get(run_id)
        if task is not None:
            task.stop_checks.set()
