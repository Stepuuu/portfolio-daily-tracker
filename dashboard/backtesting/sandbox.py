"""Running own strategies in processes of their own (sandbox_child.py): starting, limits, stopping, answers.

    answer = run_job("run", payload, on_answer=show, should_stop=cancelled)
    described = load(source)                      # parameters, warm-up and mistakes of a source, remembered by its sha256
    warm()                                        # when somebody opens the page to write on: the next job starts at once
    shutdown()                                    # when the application ends

A child does one job. At most MAX_CHILDREN exist at a time for the whole server, fewer on a small machine (sandbox_guard.places); a job that finds
none free waits (stage "queued"). One spare child, which has finished its imports and has not seen any strategy, is kept ready from the first use
until SPARE_SECONDS after the last one. It counts among them. Nothing is started when this module is imported, and the server starts nothing by
itself.

What is guarded against: endless loops (killed by the clock, with the line and the day), too much memory (a quarter of the machine's, at most 2 GB),
files, connections, other programs, input, sys.exit, prints and answers without end. A child does not get the server's environment as its own.

It is not a security boundary: an own strategy runs with the rights of the server's user. Code that is written to get round these guards can read
and delete the files of that user, use the network, and on Linux read the environment of the server, with its keys, from /proc. That is why own
code has to be switched on (TRACKER_ALLOW_CUSTOM_STRATEGIES), and why the page says to run only what one has written or understands.
"""
from __future__ import annotations

import atexit
import contextlib
import json
import logging
import os
import queue
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
import weakref
from collections import OrderedDict
from pathlib import Path
from typing import Any, Callable, Dict, List, Mapping, Optional

from backtesting import sandbox_guard as guard
from backtesting.contracts import MarketData, StrategyError
from core.texts import msg, with_texts

logger = logging.getLogger(__name__)

MAX_CHILDREN = 4
SPARE_SECONDS = 600                        # without a job, then the spare child is stopped
RUN_SECONDS = 60                           # one run
CHECK_SECONDS = 60                         # its repetition and look-ahead test together
LOAD_SECONDS = 10                          # describing a source; its trial runs have a limit of their own in the child
LOAD_WAIT = 5                              # how long ``load`` waits for a free place before it is Busy
START_SECONDS = 60                         # until a child has finished its imports
GRACE = 5                                  # how much later than the child's own clock the parent ends it
LONGEST = 64 * 1024 ** 2                   # bytes of one answer; a run of ten years has about two million

#: How a child is started. Tests put another command here.
COMMAND: List[str] = [sys.executable, "-m", "backtesting.sandbox_child"]
_BASE = Path(__file__).resolve().parents[1]
#: What a child gets of the server's environment: what the interpreter and its libraries need to start.
_KEEP = ("PATH", "LANG", "LC_ALL", "LC_CTYPE", "TZ", "LD_LIBRARY_PATH", "DYLD_LIBRARY_PATH", "SYSTEMROOT", "WINDIR", "PYTHONHOME", "VIRTUAL_ENV")


class SandboxError(RuntimeError):
    """The strategy could not be run, and it is not its fault."""


class Busy(SandboxError):
    """All places are taken. Try again in a moment (429)."""


class Stopped(SandboxError):
    """``should_stop`` said so before there was a result."""


# ------------------------------------------------------------------ #
#  One child
# ------------------------------------------------------------------ #

class _Child:
    def __init__(self):
        self.directory = guard.folder()
        self.errors = tempfile.TemporaryFile()
        self.closed, self.too_long, self.ending = False, False, threading.Lock()
        try:
            self.process = subprocess.Popen(COMMAND, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=self.errors, cwd=self.directory,
                                            env=self._environment(), start_new_session=os.name == "posix")
        except OSError:
            self.errors.close()
            shutil.rmtree(self.directory, ignore_errors=True)
            raise
        self.rows: "queue.Queue[Optional[Dict[str, Any]]]" = queue.Queue()
        threading.Thread(target=self._read, daemon=True, name="backtest-child").start()

    def _environment(self) -> Dict[str, str]:
        kept = {name: os.environ[name] for name in _KEEP if name in os.environ}
        return {**kept, "PYTHONPATH": str(_BASE), "PYTHONUNBUFFERED": "1", "PYTHONDONTWRITEBYTECODE": "1", "PYTHONHASHSEED": "0",
                "PYTHONSAFEPATH": "1", "PYTHONIOENCODING": "utf-8", "OPENBLAS_NUM_THREADS": "1", "OMP_NUM_THREADS": "1", "MKL_NUM_THREADS": "1",
                "HOME": self.directory, "TMPDIR": self.directory, "TRACKER_BACKTEST_DIR": self.directory, "PORTFOLIO_DIR": self.directory,
                "BACKTEST_SERVER": str(os.getpid()),
                # Else every thread takes addresses for 64 MB that it does not use, and the limit counts them (sandbox_child._limit_memory).
                "MALLOC_ARENA_MAX": "1"}

    def _read(self) -> None:
        """Its answers, one at a time, then None. One without end is not taken in."""
        with contextlib.suppress(ValueError, OSError):
            while line := self.process.stdout.readline(LONGEST):
                if len(line) >= LONGEST:
                    self.too_long = True
                    break
                self.rows.put(json.loads(line))
        self.rows.put(None)

    def send(self, job: Mapping[str, Any]) -> None:
        with contextlib.suppress(BrokenPipeError):                   # it is gone: the end of its answers says how
            self.process.stdin.write(json.dumps(job, ensure_ascii=False, allow_nan=False).encode("utf-8") + b"\n")
            self.process.stdin.flush()

    @property
    def alive(self) -> bool:
        return not self.closed and self.process.poll() is None

    def said_last(self) -> str:
        """The end of what it wrote to stderr, for the log of the server."""
        with contextlib.suppress(ValueError, OSError):
            self.errors.seek(0, os.SEEK_END)
            self.errors.seek(max(self.errors.tell() - 4000, 0))
            return self.errors.read().decode("utf-8", "replace")
        return ""

    def close(self) -> None:
        """End it and everything it started, and remove what it left. Who asks for it while somebody else is at it waits until that is done: the
        application must not end in the middle."""
        with self.ending:
            if self.closed:
                return
            self.closed = True
            with contextlib.suppress(ProcessLookupError, PermissionError):
                if os.name == "posix":
                    if self.process.poll() is None:
                        os.kill(self.process.pid, signal.SIGSTOP)    # it starts nothing more while its family is ended
                        guard.end_family(self.process.pid)           # also what has left its group; it adopts them (sandbox_guard.adopt)
                    os.killpg(self.process.pid, signal.SIGKILL)      # its own group
                else:
                    self.process.kill()
            self.process.wait()
            for stream in (self.process.stdin, self.errors):
                with contextlib.suppress(OSError, ValueError):
                    stream.close()
            shutil.rmtree(self.directory, ignore_errors=True)


# ------------------------------------------------------------------ #
#  The places
# ------------------------------------------------------------------ #

class _Places:
    """At most as many children as ``most`` says, one of them possibly spare."""

    def __init__(self):
        self.changed, self.taken = threading.Condition(), 0
        self.making = threading.Lock()                   # held while a child is started: who ends them all waits for that one
        self.stops = 0                                   # how often the spare child was stopped: one that was still starting then goes too
        self.spare: Optional[_Child] = None
        self.timer: Optional[threading.Timer] = None
        self.children: "weakref.WeakSet[_Child]" = weakref.WeakSet()
        self.swept = False

    @property
    def most(self) -> int:
        return guard.places(most=MAX_CHILDREN)

    def take(self, wait: Optional[float], should_stop: Callable[[], bool], waiting: Callable[[], None]) -> _Child:
        """A child for one job: the spare one, else a new one. Busy when none was free for ``wait`` seconds (None: as long as it takes)."""
        end = None if wait is None else time.monotonic() + wait
        with self.changed:
            while True:
                child, self.spare = self.spare, None
                if child is not None and child.alive:
                    return child
                if child is not None:
                    self._drop(child)
                if self.taken < self.most:
                    self.taken += 1
                    break
                if should_stop():
                    raise Stopped(msg("已停止"))
                if end is not None and time.monotonic() >= end:
                    raise Busy(msg("现在有 {count} 个策略在运行，请等一会儿再试", count=self.most))
                waiting()
                self.changed.wait(0.1)
        return self._started()

    def _started(self, stops: Optional[int] = None) -> Optional[_Child]:
        """A new child in a place that is taken already. ``stops``: none, and the place is free again, when the spare child was stopped since."""
        try:
            with self.making:
                if stops is not None and stops != self.stops:
                    child = None
                else:
                    if not self.swept:
                        self.swept = True
                        guard.sweep()
                    child = _Child()
                    self.children.add(child)
            if child is None:
                with self.changed:
                    self.taken -= 1
                    self.changed.notify_all()
            return child
        except BaseException:
            with self.changed:
                self.taken -= 1
                self.changed.notify_all()
            raise

    def _drop(self, child: _Child) -> None:
        child.close()
        self.taken -= 1
        self.changed.notify_all()

    def leave(self, child: _Child) -> None:
        child.close()
        with self.changed:
            self.taken -= 1
            self.changed.notify_all()

    def refill(self, stops: Optional[int] = None) -> None:
        """Have a spare child ready, when there is a place for one, and stop it when nothing comes for a while. ``stops``: do nothing when the
        spare child was stopped since."""
        with self.changed:
            stops = self.stops if stops is None else stops
            if stops != self.stops:
                return
            if self.timer is not None:
                self.timer.cancel()
            self.timer = threading.Timer(SPARE_SECONDS, self.stop_spare)
            self.timer.daemon = True
            self.timer.start()
            if self.spare is not None and self.spare.alive or self.taken >= self.most:
                return
            if self.spare is not None:
                self._drop(self.spare)
                self.spare = None
            self.taken += 1
        child = self._started(stops)
        if child is None:
            return
        with self.changed:
            if self.spare is None and stops == self.stops:
                self.spare = child
                self.changed.notify_all()
                return
        self.leave(child)

    def stop_spare(self) -> None:
        with self.changed:
            child, self.spare = self.spare, None
            self.stops += 1
            if self.timer is not None:
                self.timer.cancel()
                self.timer = None
            if child is not None:
                self._drop(child)

    def end_all(self) -> None:
        """The spare child and those that are at work; their jobs end as those of a process that died."""
        self.stop_spare()
        with self.making:                                # one that is being started just now is among them then
            children = list(self.children)
        for child in children:
            child.close()


_places = _Places()
atexit.register(_places.end_all)


def warm() -> None:
    """Start the spare child in the background, if there is none: call it when somebody opens the page to write strategies on. Never fails."""
    stops = _places.stops

    def start() -> None:
        with contextlib.suppress(OSError):
            _places.refill(stops)
    threading.Thread(target=start, daemon=True, name="backtest-spare").start()


def shutdown() -> None:
    """The application ends: so do all children, with what they started and their folders."""
    _places.end_all()


# ------------------------------------------------------------------ #
#  Jobs
# ------------------------------------------------------------------ #

def run_payload(source: str, market: MarketData, start: str, end: str, *, params: Optional[Mapping[str, Any]] = None, class_name: Optional[str] = None,
                capital: float = 1_000_000, config: Optional[Mapping[str, Any]] = None, price_mode: str = "real", warmup: int = 0, seed: int = 0,
                symbol: Optional[str] = None, verify: bool = True, tasks: Optional[List[Mapping[str, Any]]] = None, slim: bool = True) -> Dict[str, Any]:
    """What ``run_job`` takes for "run" and "search". ``config``: fields of BrokerConfig, as record["config"] has them; ``warmup``: bars before
    ``start``, all of them in ``market``; ``tasks`` (search): {"params", "start", "end"} each; ``slim``: their records without indicators and logs."""
    settings = dict(config or {})
    if settings.pop("fee_schedule", None) is not None:
        raise ValueError("a fee schedule of its own cannot be passed to a child process")
    job = {"source": source, "class": class_name, "params": dict(params or {}), "market": market.to_json(), "start": start, "end": end,
           "capital": float(capital), "config": settings, "price_mode": price_mode, "warmup": int(warmup), "seed": int(seed),
           "symbol": symbol or market.ticker, "verify": bool(verify)}
    return job if tasks is None else {**job, "tasks": [dict(task) for task in tasks], "slim": slim}


def run_job(kind: str, payload: Mapping[str, Any], timeout: Optional[float] = None, on_progress: Optional[Callable[[str, float], None]] = None,
            should_stop: Optional[Callable[[], bool]] = None, *, on_answer: Optional[Callable[[Dict[str, Any]], None]] = None,
            check_seconds: float = CHECK_SECONDS, wait: Optional[float] = None) -> Dict[str, Any]:
    """One job in a child process, from start to end.

    ``kind``: "run" -> {"record", "look_back", "repeat", "cuts", "days", "level", "complete"}; "search" -> {"records": [{"index", "record" or
    "problem"}], "complete"}; "load" -> {"descriptor", "problems", "complete"}. ``complete`` False: the checks were not finished; the record is valid.
    ``on_answer`` gets every row as it comes ("record", then "repeat", then each "cut", "level" and "days"; for a search each "record" or "problem",
    which are then not collected). ``on_progress(stage, share)``: queued, starting, simulate.
    ``timeout``: seconds for one run (default 60). ``wait``: seconds to wait for a free place, None: as long as it takes.

    A mistake of the strategy raises its StrategyError, with ``logs`` (what it wrote before) and ``logs_dropped`` as attributes; a stop before
    the record Stopped, after it an answer that is not complete; no free place Busy; a fault of ours SandboxError."""
    told, stop = on_progress or (lambda stage, share: None), should_stop or (lambda: False)
    limits = {"run": float(timeout or (LOAD_SECONDS if kind == "load" else RUN_SECONDS)), "checks": float(check_seconds), "memory": guard.share(),
              "family": guard.family()}
    child = _places.take(wait, stop, lambda: told("queued", 0.0))
    try:
        if kind != "load":
            warm()
        conversation = _Conversation(child, kind, limits, told, stop, on_answer)
        return conversation.hold({"kind": kind, "payload": payload, "limits": limits})
    finally:
        _places.leave(child)
        if kind == "load":
            warm()


class _Conversation:
    """The answers of one child to one job."""

    def __init__(self, child, kind, limits, told, stop, on_answer):
        self.child, self.kind, self.limits, self.told, self.stop, self.on_answer = child, kind, limits, told, stop, on_answer
        self.answer: Dict[str, Any] = {"run": {"record": None, "look_back": None, "repeat": None, "cuts": [], "days": None, "level": None}, "search": {"records": []},
                                       "portfolio": {"weights": None, "logs": [], "dropped": 0, "checked": 0},
                                       "load": {"descriptor": None, "problems": []}}.get(kind, {})
        self.answer["complete"] = False

    @property
    def has_result(self) -> bool:
        return self.kind == "run" and self.answer["record"] is not None

    def hold(self, job: Mapping[str, Any]) -> Dict[str, Any]:
        self.told("starting", 0.0)
        row = self.next(time.monotonic() + START_SECONDS)
        if row is None and self.child.closed:                        # the application ends (shutdown)
            raise Stopped(msg("已停止"))
        if row is None or row["type"] != "ready":
            raise self.fault(msg("运行策略的程序没有启动起来，原因写进了服务的日志"))
        self.child.send(job)
        end = time.monotonic() + self.limits["run"] * (3 if self.kind == "load" else 1) + GRACE
        while True:
            row = self.next(end)
            if row is None:
                if self.has_result:
                    return self.answer
                raise self.gone(time.monotonic() >= end)
            kind = row.pop("type")
            row = {**row, **with_texts({key: row[key] for key in row.get("texts", {})}, row.pop("texts", {}))}
            if kind == "progress":
                self.told(row["stage"], row["share"])
            elif kind == "end":
                self.answer["complete"] = row["complete"]
                return self.answer
            elif kind == "failed":
                fault = self.fault(msg("运行策略的程序自己出错了，原因写进了服务的日志"), row["message"])
                if self.has_result:
                    return self.answer                               # a fault of the checks: they are unknown, the run is valid
                raise fault
            else:
                self.take(kind, row)
                if self.kind == "search":
                    end = time.monotonic() + self.limits["run"] + GRACE
                elif kind == "record":
                    end = time.monotonic() + self.limits["checks"] + GRACE

    def next(self, end: float) -> Optional[Dict[str, Any]]:
        """The next row; None when the child has ended or the time is over. Stopped when that was asked for and there is no result yet."""
        while True:
            if self.stop():
                if self.has_result:
                    return None
                raise Stopped(msg("已停止"))
            with contextlib.suppress(queue.Empty):
                return self.child.rows.get(timeout=min(0.1, max(end - time.monotonic(), 0.001)))
            if time.monotonic() >= end:
                return None

    def take(self, kind: str, row: Dict[str, Any]) -> None:
        if kind == "problem" and self.kind != "search":
            error = StrategyError.from_problem(row["problem"])
            error.logs, error.logs_dropped = row["logs"], row["logs_dropped"]
            raise error
        if self.kind == "search":
            if self.on_answer is None:
                self.answer["records"].append(row)
        elif kind == "cut":
            self.answer["cuts"].append(row)
        elif kind in ("repeat", "days", "level"):
            self.answer[kind] = row
        else:
            self.answer.update({key: value for key, value in row.items() if key in self.answer})
        if self.on_answer is not None and self.kind != "load":
            self.on_answer({"type": kind, **row})

    def fault(self, message: str, detail: str = "") -> SandboxError:
        logger.warning("strategy process failed: %s\n%s", detail, self.child.said_last())
        return SandboxError(message)

    def gone(self, too_late: bool) -> Exception:
        """Why there is no answer: the time was over and even the child's own clock could not interrupt it, or it died."""
        if self.child.closed:                                        # the application ends (shutdown)
            return Stopped(msg("已停止"))
        if self.child.too_long:
            return StrategyError(msg("这次回测的结果太大，没有接收"), kind="memory", hint=msg("多半是策略记了太多内容：少写一些 self.log(…)、print 和 self.plot(…)。"))
        if too_late:
            return StrategyError(msg("{seconds} 秒内没有算完，已经停下", seconds=f"{self.limits['run']:g}"), kind="timeout",
                                 hint=msg("把区间改短，或者减少每天的计算。"))
        code = self.child.process.wait()
        logger.warning("strategy process ended with %s\n%s", code, self.child.said_last())
        if code == -getattr(signal, "SIGXCPU", 0):
            return StrategyError(msg("用掉的计算时间太多，已经停下"), kind="timeout", hint=msg("把区间改短，或者减少每天的计算。"))
        if code == -9:
            return StrategyError(msg("内存用完了"), kind="memory", hint=msg("这一行要的数据太大；不要在 next 里越存越多，也不要生成很大的表。"))
        return StrategyError(msg("运行这个策略的进程突然停了（{code}）", code=code), kind="runtime",
                             hint=msg("多半是数据太大或者内存不够：把区间改短，或者减少每天的计算。"))


# ------------------------------------------------------------------ #
#  Describing a source
# ------------------------------------------------------------------ #

_described: "OrderedDict[str, Dict[str, Any]]" = OrderedDict()
_described_lock = threading.Lock()
_REMEMBERED = 200


def load(source: str, param_sets: Optional[List[Mapping[str, Any]]] = None, *, wait: Optional[float] = LOAD_WAIT,
         should_stop: Optional[Callable[[], bool]] = None) -> Dict[str, Any]:
    """{"descriptor": {classes, source_sha256, imports, name}, "problems": [...]}: what a source is, loaded and tried in a child on made-up prices.

    ``problems`` holds those of the static check too; nothing is loaded when that finds an error. With ``param_sets`` each class has ``warmups``: the
    bars of warm-up for each set. Remembered by the sha256 of the source. Busy when no place is free for ``wait`` seconds."""
    from backtesting.strategies import static_check
    key = json.dumps([static_check.source_sha256(source), [dict(params) for params in param_sets or []]], sort_keys=True, default=str)
    with _described_lock:
        if key in _described:
            _described.move_to_end(key)
            return json_copy(_described[key])
    report = static_check.check(source)
    if not report.ok:
        return {"descriptor": {"classes": [], "source_sha256": report.sha256, "imports": {}, "name": report.name}, "problems": report.problems}
    try:
        answer = run_job("load", {"source": source, "param_sets": [dict(params) for params in param_sets or []]}, should_stop=should_stop, wait=wait)
    except StrategyError as error:
        return {"descriptor": {"classes": [], "source_sha256": report.sha256, "imports": {}, "name": report.name}, "problems": [*report.problems, error.problem]}
    found = {"descriptor": answer["descriptor"], "problems": answer["problems"]}
    with _described_lock:
        _described[key] = found
        while len(_described) > _REMEMBERED:
            _described.popitem(last=False)
    return json_copy(found)


def json_copy(value: Any) -> Any:
    """Another copy of plain content, its texts kept as they are."""
    if isinstance(value, dict):
        return {key: json_copy(item) for key, item in value.items()}
    if isinstance(value, list):
        return [json_copy(item) for item in value]
    return value
