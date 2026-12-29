"""The process an own strategy runs in: ``python -m backtesting.sandbox_child``, started and stopped by sandbox.py.

It imports numpy, pandas and the engine, says that it is ready, reads one job from its standard input, answers it line by line and ends.
Every answer is one line of JSON on what was its standard output when it started; whatever the strategy prints goes into its log.

    {"type": "ready"}                                           the imports are done
    {"type": "progress", "stage": "simulate", "share": 0.4}
    {"type": "record", "index": 0, "record": {...}, "look_back": 34, "texts": ...}         one finished run (contracts.RunRecord)
    {"type": "repeat", "same": true, "differences": []}         the same run once more
    {"type": "cut", "day": "2024-03-01", "how": "up" | "down" | "removed", "differences": [...], "problem": null, "columns": 0, "extra": false, "full": false}
                                                                one run with other days after ``day``; ``columns``: how many own columns had other values
                                                                up to it; ``extra``: a day that the row "days" pointed at; ``full``: with other prices up to
                                                                the last day, where only the missing days had changed something
    {"type": "days", "tested": 2500, "total": 2500}             columns worked out at once: with so many days as the last one known they were the same
    {"type": "level", "times": 40.25, "differences": [...], "changed": 2, "orders": 40, "rounding": false}
                                                                prices adjusted to today, all multiplied: how many of the orders of the run changed; times
                                                                null: nothing to test; ``rounding``: only by rounding to a cent
    {"type": "problem", "index": 0, "problem": {...}, "logs": [...], "logs_dropped": 0, "texts": ...}
    {"type": "descriptor", "descriptor": {...}, "problems": [...], "texts": ...}
    {"type": "failed", "message": "..."}                        a fault of the application, not of the strategy; the traceback is on stderr
    {"type": "end", "complete": true}                           false: the checks ran out of time

Jobs (sandbox.py says what goes into them): ``load`` describes a source, ``run`` makes one run and, with ``verify``, repeats it and tests it
for the use of later prices, ``search`` makes a list of runs of one strategy on one set of bars.

The look-ahead dates are run in processes of their own (``Clean``), made before the source runs for the first time: they never see what really
came after a date, wherever the first run may have put it.

Its limits are guards against accidents, not a wall: memory as the machine has it, time by the clock and by the processor, no files, connections or
programs (sandbox_guard.py), nothing of the server in its environment, a directory of its own. On macOS, where the address space cannot be limited,
the memory in use is watched instead.
"""
from __future__ import annotations

import contextlib
import gc
import json
import os
import shutil
import subprocess
import sys
import threading
import time

from backtesting import sandbox_guard as guard

FILE_SIZE = 16 * 1024 ** 2
LARGE = 200 * 1024 ** 2                # a process that never had more is not worth looking through for what can go
STACK = 512 * 1024                     # of a thread that only waits; the usual 8 MB would come out of the memory of the strategy
IDLE = 15 * 60                         # seconds a child waits for its job; the parent stops an idle one earlier
EVERY_DAY = 0.15                       # of the time for the checks: what testing every day of a run may take
CONFIRMED = 6                          # days that this points at are run again as dates of the look-ahead test
TO_THE_END = 4                         # dates per process where only the missing days changed something, run again with other prices to the end
_MODULE = "own_strategy"


# ------------------------------------------------------------------ #
#  Before anything else is imported
# ------------------------------------------------------------------ #

def _own_output():
    """The pipe to the parent. After this, prints of any library go to stderr."""
    channel = os.fdopen(os.dup(1), "w", encoding="utf-8", newline="\n")
    os.dup2(2, 1)
    sys.stdout = sys.stderr
    return channel


def _limit(name: str, soft: int, hard=None) -> bool:
    """Set a limit of this process as far as the system lets it. False when it does not."""
    try:
        import resource
        kind = getattr(resource, name)
        ceiling = resource.getrlimit(kind)[1]
        allowed = lambda value: value if ceiling == resource.RLIM_INFINITY else min(value, ceiling)          # noqa: E731
        resource.setrlimit(kind, (allowed(soft), allowed(hard if hard is not None else soft)))
        return True
    except (ImportError, AttributeError, ValueError, OSError):
        return False


class Answers:
    """Lines to the parent."""

    def __init__(self, channel, gone=None):
        """``gone``: what to do when nobody reads them any more, as the parent has ended; None: that is raised."""
        self.channel, self.gone, self.lock, self.told = channel, gone, threading.Lock(), 0.0

    def send(self, type_: str, **content) -> None:
        from core.texts import texts_of
        texts = {key: found for key, found in ((key, texts_of(value)) for key, value in content.items()) if found}
        self.pass_on(json.dumps({"type": type_, **content, **({"texts": texts} if texts else {})}, ensure_ascii=False, allow_nan=False, default=_plain) + "\n")

    def pass_on(self, line: str) -> None:
        """A whole line, as it is."""
        try:
            with self.lock:
                self.channel.write(line)
                self.channel.flush()
        except (OSError, ValueError):
            if self.gone is None:
                raise
            self.gone()

    def progress(self, stage: str, share: float) -> None:
        now = time.monotonic()
        if now - self.told > 0.15:
            self.told = now
            self.send("progress", stage=stage, share=round(float(share), 3))


def _plain(value):
    """numpy numbers and days that slipped into an answer."""
    if hasattr(value, "item"):
        return value.item()
    if hasattr(value, "strftime"):
        return value.strftime("%Y-%m-%d")
    raise TypeError(f"not JSON: {type(value).__name__}")


# ------------------------------------------------------------------ #
#  Time and memory
# ------------------------------------------------------------------ #

class OutOfTime(BaseException):
    """The time of a part of the job is over. Not an Exception, so that ``except Exception`` of a strategy does not swallow it."""


class Enough(BaseException):
    """A strategy that works out all days at once has done so: its trades follow from that and are not needed."""


class Clock:
    """Raises OutOfTime in whatever is running when the time is over; a second later, if that was swallowed, it calls ``last``."""

    def __init__(self, last):
        self.last, self.running, self.rung = last, False, False
        try:
            import signal
            signal.signal(signal.SIGALRM, self._ring)
            self.timer = lambda first, then: signal.setitimer(signal.ITIMER_REAL, first, then)
        except (ImportError, AttributeError, ValueError):
            self.timer = lambda first, then: None                    # the parent's own limit is left

    def start(self, seconds: float) -> None:
        self.running, self.rung = True, False
        self.timer(max(seconds, 0.05), 1.0)

    def stop(self) -> None:
        self.running = False
        self.timer(0, 0)

    def _ring(self, number, frame) -> None:
        if not self.running:
            return
        if self.rung:
            self.last(frame)
        self.rung = True
        raise OutOfTime()


def _limit_memory(share: int) -> bool:
    """``share`` bytes for this process, on top of the addresses that Python and its libraries take up without using them. False when the system
    cannot limit it."""
    space, used = guard.in_use()
    return sys.platform != "darwin" and _limit("RLIMIT_AS", space - used + share if space else share)


def _most_used() -> int:
    """The most memory this process has had, in bytes."""
    try:
        import resource
    except ImportError:
        return 0
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * (1 if sys.platform == "darwin" else 1024)


def _watch_memory(most: int, too_much) -> None:
    """For systems without a limit of the address space: call ``too_much`` when more than ``most`` is in use."""
    def watch():
        while True:
            if _most_used() > most:
                too_much()
            time.sleep(0.2)
    threading.Thread(target=watch, daemon=True).start()


def _watch_parent(parent: int, keeper) -> None:
    """End this process, and what it started, soon after ``parent`` is gone: a server that is killed cannot do it."""
    def watch():
        while os.getppid() == parent:
            time.sleep(1.0)
        _leave(keeper, tidy=True)
    if parent and os.getppid() == parent:
        threading.Thread(target=watch, daemon=True).start()


def _leave(keeper, tidy: bool = False) -> None:
    """The end of this process and of all that it started. ``tidy``: its folder too, when nobody is left who would remove it."""
    with keeper.off() if keeper is not None else contextlib.nullcontext():
        guard.end_family(os.getpid())
        if tidy and os.path.basename(os.getcwd()).startswith(guard.PREFIX):
            shutil.rmtree(os.getcwd(), ignore_errors=True)
        os._exit(0)


# ------------------------------------------------------------------ #
#  The source as a module
# ------------------------------------------------------------------ #

class Module:
    """A strategy file. ``fresh()`` runs it from its first line in a new namespace, so that one run leaves nothing for the next."""

    def __init__(self, source: str, *, portfolio=False):
        from backtesting.strategies import static_check
        self.source, self.report = source, static_check.check(source, strategy="weights" if portfolio else None)
        self.logs: list = []                                         # what it printed outside a running strategy
        self.dropped = 0                                             # lines of that which were too many
        self.strategy = None                                         # the instance that is running
        self.kept = None                                             # sandbox_guard.Kept, from before the first line of it ran

    @property
    def names(self):
        """What its file defines, for hints about a wrong name."""
        return self.report.names

    def fresh(self, seed: int, *, portfolio=False):
        """[(name, class)] of its strategies in the order of the file."""
        import random
        import types

        import numpy as np

        from backtesting.contracts import StrategyError
        from backtesting.strategies import static_check
        from backtesting.strategies.authoring import STRATEGY_FILE
        from backtesting.strategies.authoring import Strategy as Own
        from backtesting.strategies.base import Strategy
        from backtesting.strategies.columns import PositionStrategy
        from core.texts import msg
        if self.kept is None:
            self.kept = guard.Kept(static_check.ALLOWED)
        self.kept.restore()
        self.logs, self.dropped = [], 0
        random.seed(seed)
        np.random.seed(seed % 2 ** 32)
        module = types.ModuleType(_MODULE)
        module.__dict__["__builtins__"] = self._builtins()
        sys.modules[_MODULE] = module
        exec(compile(self.source, STRATEGY_FILE, "exec"), module.__dict__)
        found = module.__dict__
        if portfolio:
            if not callable(found.get("weights")):
                raise StrategyError(msg("请定义 weights(closes) 函数。"), kind="load")
            return found["weights"]
        own = [item for item in found.values() if isinstance(item, type) and issubclass(item, Strategy) and item.__module__ == _MODULE]
        own = [item for item in dict.fromkeys(own) if not any(other is not item and issubclass(other, item) for other in own)]
        name = found.get("名称") if isinstance(found.get("名称"), str) else None
        out = [("position", PositionStrategy.of(found["position"], name))] if callable(found.get("position")) else []
        if len(own) == 1 and not out and name and issubclass(own[0], Own) and own[0].名称 is None:
            own[0].name = name
        out += [(item.__name__, item) for item in own]
        if not out:
            raise StrategyError(msg("没有找到策略"), kind="load",
                                hint=msg("写一个函数 def position(bars):，返回每天要不要持有；或者写 class 名字(Strategy):，里面有 init 和 next。"))
        return out

    def _builtins(self):
        """The built-in names as the strategy gets them: print goes to the log, files and the like are refused, imports are looked at."""
        import builtins

        from backtesting.contracts import StrategyError
        from backtesting.strategies import static_check
        from core.texts import msg
        names = dict(vars(builtins))

        def refuse(name, what):
            def refused(*args, **more):
                raise StrategyError(msg("策略里不能用 {name}（{what}）", name=name, what=what), kind="refused", hint=static_check.refused_hint(name))
            refused.__name__ = name
            return refused
        for name, what in static_check._REFUSED_CALLS.items():
            names[name] = refuse(name, what)

        def look(name, globals=None, locals=None, fromlist=(), level=0):
            if isinstance(fromlist, list):                           # not a line of the strategy: strptime and strftime of datetime ask in this way for what they need
                return builtins.__import__(name, globals, locals, fromlist, level)
            if level or not any(name == item or name.startswith(item + ".") for item in static_check.ALLOWED) and name != "backtesting":
                raise StrategyError(msg("策略不能引用 {module}", module=name), kind="import", hint=static_check.import_hint(name))
            return builtins.__import__(name, globals, locals, fromlist, level)
        names["__import__"] = look
        names["print"] = self._print
        return names

    def _print(self, *texts, sep=" ", end="\n", file=None, flush=False) -> None:
        from backtesting.strategies.base import MAX_LOG_ROWS, one_line
        text = (" " if sep is None else str(sep)).join(map(str, texts))
        if self.strategy is not None and getattr(self.strategy, "_data", None) is not None:
            self.strategy.log(text)
        elif len(self.logs) < MAX_LOG_ROWS:
            self.logs.append({"date": None, "level": "info", "text": one_line(text), "line": sys._getframe(1).f_lineno})
        else:
            self.dropped += 1


# ------------------------------------------------------------------ #
#  One run
# ------------------------------------------------------------------ #

class Runner:
    """Runs of one strategy on one set of bars."""

    def __init__(self, module: Module, payload, answers: Answers):
        from backtesting.broker.simulated import BrokerConfig
        self.module, self.payload, self.answers = module, payload, answers
        self.config = lambda: BrokerConfig(**payload.get("config") or {})
        self.seed = int(payload.get("seed", 0))
        self.strategy = None                                         # of the last run, also of one that broke off

    def pick(self, classes):
        """The class the job names; the first when it names none."""
        from backtesting.contracts import StrategyError
        from core.texts import msg
        wanted = self.payload.get("class")
        for name, cls in classes:
            if wanted in (None, name):
                return cls
        raise StrategyError(msg("文件里没有 {name}", name=wanted), kind="load",
                            hint=msg("有的是 {names}。", names=msg("、").join([name for name, _ in classes])))

    def run(self, market, params, start, end, until=None, mode=None, capital=None, config=None, quiet=False, once=False):
        """The RunRecord of one run, begun afresh. ``until``: a day after which the strategy is not asked any more (look-ahead test); ``capital``
        and ``config`` (fields of BrokerConfig) other than those of the job; ``once``: Enough is raised after its first decision."""
        from backtesting.engine import BacktestEngine
        from backtesting.strategies.base import kept_lines
        self.forget()
        cls = self._watched(self.pick(self.module.fresh(self.seed)), until, once)
        values = self._values(cls, params)
        settings = self.config()
        for name, value in (config or {}).items():
            setattr(settings, name, value)
        engine = BacktestEngine(float(self.payload.get("capital", 1_000_000)) if capital is None else capital, settings, use_cache=False, loader=object(),
                                first_decision="before_start", progress=self._progress if until is None and not quiet else None)
        engine.add_data(self.payload.get("symbol") or market.ticker, start, end, adjust=self.payload.get("price_mode", "real") if mode is None else mode,
                        market=market, warmup=int(self.payload.get("warmup", 0)))
        engine.add_strategy(cls, **values)
        record = engine.run().record()
        record["seed"] = self.seed
        if self.module.logs:
            record["logs"], dropped = kept_lines(self.module.logs + record["logs"])
            record["logs_dropped"] += dropped + self.module.dropped
        return record

    def forget(self) -> None:
        """What the strategy before kept goes before the next one begins: both together would take twice the memory of the one that is allowed."""
        self.strategy = self.module.strategy = None
        if _most_used() > LARGE:
            gc.collect()

    def _progress(self, stage, detail) -> None:
        if stage == "simulate" and isinstance(detail, (int, float)):
            self.answers.progress(stage, detail)

    @staticmethod
    def _values(cls, params):
        """The parameters of the run, checked against the Params of the strategy."""
        from backtesting.contracts import StrategyError
        from backtesting.strategies.authoring import Param, resolve_params
        from backtesting.strategies.authoring import Strategy as Own
        if not issubclass(cls, Own):
            known = {key: _older_param(value) for key, value in (cls.parameters or {}).items()}
        else:
            known = {**{key: _older_param(value) for key, value in cls.parameters.items()}, **cls._params}
        try:
            return resolve_params({key: item for key, item in known.items() if isinstance(item, Param)}, params, cls.name)
        except ValueError as error:
            raise StrategyError(error.args[0], kind="load") from None

    def _watched(self, cls, until, once=False):
        """The class with two additions: its instance is known here, and after ``until`` nobody asks it. ``once``: Enough after its first decision."""
        runner, module = self, self.module

        def begin(self, *args, **more):
            runner.strategy = module.strategy = self
            super(made, self).__init__(*args, **more)
        body = {"__init__": begin, "__module__": cls.__module__, "__qualname__": cls.__qualname__, "__doc__": cls.__doc__}
        if until is not None:
            for name in ("on_bar", "on_trade", "on_order", "on_corporate_action", "on_stop"):
                body[name] = _until(getattr(cls, name), until)
        if once:
            decide = body.get("on_bar", cls.on_bar)

            def first_only(self, *args, **more):
                decide(self, *args, **more)
                raise Enough
            body["on_bar"] = first_only
        made = type(cls.__name__, (cls,), body)
        return made

    def day(self):
        """The day the last run was on."""
        return _day_of(self.strategy)

    def logs(self):
        """(lines, lines dropped) the last run wrote."""
        from backtesting.strategies.base import kept_lines
        rows, dropped = kept_lines(self.module.logs + list(getattr(self.strategy, "log_rows", None) or []))
        return rows, dropped + self.module.dropped + int(getattr(self.strategy, "logs_dropped", 0) or 0)

    def formulas(self):
        """What the last strategy worked out for all days at once, each as a function of the table of bars, with the random numbers of a run; [] when
        it did not."""
        import random

        import numpy as np

        def afresh(formula):
            def work(bars):
                random.seed(self.seed)
                np.random.seed(self.seed % 2 ** 32)
                return formula(bars)
            return work
        own = getattr(self.strategy, "formulas", None)
        return [afresh(formula) for formula in (own() if callable(own) else getattr(getattr(self.strategy, "_desk", None), "formulas", ()))]

    def look_back(self) -> float:
        """Bars before the day of a decision that the strategy read, indicators included; None for the older style, which is not measured."""
        desk = getattr(self.strategy, "_desk", None)
        return None if desk is None else int(-(-desk.lookback // 1))


def _until(own, day):
    def asked(self, *args, **more):
        today = _day_of(self)
        if today is None or today <= day:
            return own(self, *args, **more)
        return None
    return asked


def _day_of(strategy):
    from backtesting.contracts import as_day
    bar = getattr(getattr(strategy, "_feed", None), "current_bar", None)
    return None if bar is None else as_day(bar.date)


def _older_param(value):
    """A Param for a plain default of the older style; None for what a page cannot show (a list, a dict)."""
    from backtesting.contracts import StrategyError
    from backtesting.strategies.authoring import Param
    if isinstance(value, Param):
        return value
    try:
        return Param(value) if not isinstance(value, str) else Param(value, choices=[value])
    except StrategyError:
        return None


# ------------------------------------------------------------------ #
#  Jobs
# ------------------------------------------------------------------ #

class Job:
    """``keeper``: the guard of this process (sandbox_guard.Guard), which goes up before the strategy runs; None in a process that has other work too, as
    that of a test."""

    def __init__(self, job, answers: Answers, keeper=None):
        self.kind, self.payload, self.limits, self.answers = job["kind"], job["payload"], job.get("limits") or {}, answers
        self.keeper = keeper
        self.module, self.runner, self.index, self.checking, self.complete = None, None, 0, False, True
        self.error, self.seconds = None, 0.0                         # what the last attempt ended with, and the time it had
        self.clock = Clock(self.give_up)
        self.clean: list = []                                        # processes for the look-ahead dates (Clean)

    # -- mistakes --------------------------------------------------------- #

    def problem_of(self, error, day=None):
        """The problem record of what a run ended with, or None when it is not the strategy's fault."""
        from backtesting.contracts import StrategyError
        from backtesting.strategies import mistakes
        if isinstance(error, OutOfTime):
            return self.out_of_time(mistakes.own_frames(error.__traceback__, self.module.source), day)
        own = mistakes.own_frames(error.__traceback__, self.module.source)
        if not own and not isinstance(error, (StrategyError, MemoryError, SyntaxError)) and not mistakes.wrong_brackets(error):
            return None
        problem = mistakes.error_problem(error, self.module.source, day, self.module.names)
        if problem["line"] is None and problem["kind"] != "memory":
            problem["line"] = self.module.report.answer_line           # what position() gave back was wrong: its last return
        return problem

    def out_of_time(self, frames, day):
        from backtesting.contracts import problem_record
        from backtesting.strategies.mistakes import place
        from core.texts import msg
        return problem_record(
            msg("{seconds} 秒内没有算完，已经停下", seconds=f"{self.seconds:g}"), kind="timeout", bar_date=day, **place(frames),
            hint=msg("停下时正在算这一行。看看是不是有不会结束的循环；每天重复算的指标放到 init 里只算一次。") if frames else
            msg("把区间改短，或者减少每天的计算。"))

    def tell(self, problem) -> None:
        rows, dropped = self.runner.logs() if self.runner is not None else (self.module.logs if self.module else [], 0)
        self.answers.send("problem", index=self.index, problem=problem, logs=rows, logs_dropped=dropped)

    def give_up(self, frame) -> None:
        """The time was over a second ago and the strategy went on: say so and end the process."""
        from backtesting.strategies.mistakes import stack_frames
        if self.checking:
            self.answers.send("end", complete=False)
        else:
            self.tell(self.out_of_time(stack_frames(frame, self.module.source if self.module else ""), self.runner and self.runner.day()))
            self.answers.send("end", complete=False)
        _leave(self.keeper)

    def too_much_memory(self) -> None:
        from backtesting.strategies.mistakes import stack_frames
        frame = sys._current_frames().get(threading.main_thread().ident)
        self.tell(self.no_memory(stack_frames(frame, self.module.source)))
        self.answers.send("end", complete=False)
        _leave(self.keeper)

    def no_memory(self, frames=()):
        from backtesting.contracts import problem_record
        from backtesting.strategies.mistakes import place
        from core.texts import msg
        return problem_record(msg("内存用完了"), kind="memory", bar_date=self.runner and self.runner.day(), **place(frames),
                              hint=msg("这一行要的数据太大；不要在 next 里越存越多，也不要生成很大的表。") if frames else msg("策略存下的数据太多：不要在 next 里越存越多，也不要生成很大的表。"))

    def attempt(self, seconds, work):
        """``work()`` within ``seconds``: (result, None), or (None, problem). Faults of the application are raised."""
        self.error, self.seconds = None, float(seconds)
        try:
            self.clock.start(seconds)
            try:
                result = work()
            finally:
                self.clock.stop()
            return result, None
        except (Exception, OutOfTime, SystemExit, KeyboardInterrupt, GeneratorExit) as error:      # noqa: B014 - BaseExceptions of a strategy
            self.error = error
            problem = self.problem_of(error, self.runner.day() if self.runner is not None else None)
            if problem is None:
                raise
            return None, problem

    # -- what is asked for -------------------------------------------------- #

    def do(self) -> None:
        self.module = Module(self.payload["source"], portfolio=self.kind == "portfolio")
        wrong = next((problem for problem in self.module.report.problems if problem["level"] == "error" and problem["kind"] == "syntax"), None)
        if self.kind == "load":
            self.load()
        elif wrong:
            self.tell(wrong)
        elif self.kind == "portfolio":
            from backtesting.portfolio.own_code import run_in_child
            self.begin()
            result, problem = self.attempt(self.limits["run"], lambda: run_in_child(self.module, self.payload))
            if problem is not None:
                self.tell(problem)
            else:
                self.answers.send("portfolio", **result)
        elif self.kind == "run":
            self.run()
        elif self.kind == "search":
            self.search()
        else:
            raise ValueError(f"unknown job {self.kind!r}")
        self.answers.send("end", complete=self.complete)

    def begin(self) -> None:
        """Whatever runs from here on may be the strategy's: the guard is up, and this process ends when the server does."""
        if self.keeper is not None:
            _watch_parent(int(os.environ.get("BACKTEST_SERVER") or 0), self.keeper)
            self.keeper.on()

    def run(self) -> None:
        from backtesting.contracts import MarketData
        payload = self.payload
        market = MarketData.from_json(payload["market"])
        self.runner = Runner(self.module, payload, self.answers)
        params, start, end = payload.get("params"), payload["start"], payload["end"]
        if payload.get("verify"):
            Clean.begin(self)
        self.begin()
        try:
            record, problem = self.attempt(self.limits.get("run", 60), lambda: self.runner.run(market, params, start, end))
            if problem is not None:
                self.tell(problem)
                return
            try:
                self.answers.send("record", index=0, record=record, look_back=self.runner.look_back())
            except MemoryError:                                      # there was just enough for the run, and none for writing it down
                record = None
                self.runner.forget()
                self.tell(self.no_memory())
                return
            if payload.get("verify"):
                self.checking = True
                wanted = self._wanted()
                room = int(self.limits.get("family", 4 * guard.MOST) // max(_most_used(), 1))
                _, late = self.attempt(self.limits.get("checks", 60), lambda: self.verify(market, params, start, end, record, wanted, room))
                self.complete = late is None
        finally:
            with self.keeper.off() if self.keeper is not None else contextlib.nullcontext():
                for clean in self.clean:
                    clean.close()

    def _wanted(self):
        """What position() wants: ([day of every bar], [share]), for the comparison; None for a class."""
        wanted = getattr(self.runner.strategy, "wanted", None)
        return tuple(map(list, zip(*wanted()))) if callable(wanted) else None

    def verify(self, market, params, start, end, record, wanted, room) -> None:
        """The run once more; then again with other days, or none, after some dates, in the clean processes; meanwhile here every day as the last one
        known, and the level of adjusted prices. What was ordered up to such a day must not change. ``room``: for how many processes like this one
        there is memory, this one among them; with fewer than three they take turns."""
        from backtesting.analyzer import lookahead
        large = room < 3
        again = self.runner.run(market, params, start, end)
        last = record["dates"][-1] if record["dates"] else record["base_date"]
        differences = lookahead.compare_orders(record, again, last)
        same = not differences and again["final_value"] == record["final_value"] and self._wanted() == wanted
        formulas = [] if large else self.runner.formulas()
        columns = [formula(self.runner.strategy._desk.whole()).tolist() for formula in formulas] if wanted is None else []
        if large:
            self.runner.forget()
        self.answers.send("repeat", same=same, differences=differences[:20])
        if not same:
            return
        steps = lookahead.cut_plan(lookahead.choose_cuts(record, market.sessions, self.runner.seed), start)
        known = {"orders": record["orders"], "wanted": wanted, "columns": columns}
        working, spare = (self.clean[:1], None) if room < 4 or len(self.clean) < 3 else (self.clean[:-1], self.clean[-1])
        # Each gets every second date, both of them in the order of time.
        days = sorted({day for day, _, _ in steps})
        for number, clean in enumerate(working):
            mine = set(days[number::len(working)])
            clean.ask({**known, "steps": [step for step in steps if step[0] in mine]})
        tested = self.every_day(formulas, market, record, known, spare or working[0]) if formulas else (0, len(record["dates"]))
        if large:
            working[0].wait()
        self.level(market, params, start, end)
        for clean in working:
            clean.wait()
        self.answers.send("days", tested=tested[0], total=tested[1])

    def every_day(self, formulas, market, record, known, clean):
        """(days that were the last one known without a change to what was worked out before, days of the run). Days with a change are run again as
        dates of the look-ahead test in a clean process: only that is a finding, as an own formula may keep something from call to call. When none of
        them comes to anything, nothing is claimed for the days: 0."""
        from backtesting.analyzer import lookahead
        desk, total = self.runner.strategy._desk, len(record["dates"])
        table = desk.whole()
        try:
            found = lookahead.every_day(formulas, table, int(desk.first) - 1, EVERY_DAY * self.limits.get("checks", 60))
        except OutOfTime:
            raise
        except Exception:                                            # it needs what a shorter table does not have: the dates tell whether that matters
            return 0, total
        if not found.found:
            return min(found.tested, total), total
        days = {table.index[at].strftime("%Y-%m-%d"): change for at, change in found.found}
        ordered = [day for day in days if any(order["decided_on"] == day for order in known["orders"])]
        chosen = sorted((ordered + [day for day in days if day not in ordered])[:CONFIRMED])
        clean.ask({**known, "extra": True, "steps": [(day, "up" if days[day] > 0 else "down", days[day]) for day in chosen]})
        clean.wait()
        return 0, total

    def level(self, market, params, start, end) -> None:
        """Prices adjusted to today: at the time nobody knew how high they would stand now (lookahead.level_changes)."""
        from backtesting.analyzer import lookahead
        if self.payload.get("price_mode", "real") != "qfq":
            self.answers.send("level", times=None, differences=[], changed=0, orders=0)
            return
        run = lambda other, capital, **config: self.runner.run(other, params, start, end, quiet=True, capital=capital, config=config)                   # noqa: E731
        self.answers.send("level", **lookahead.level_changes(run, market, start, float(self.payload.get("capital", 1_000_000))))

    def cut(self, market, params, start, day, how, end, known, full=False) -> dict:
        """One run on ``market``, which is another one after ``day``: what it changed up to there, as a row of the answer. position() works out all
        days at once and its orders follow from that: it is stopped as soon as it has. ``full``: with every day up to ``end``."""
        from backtesting.analyzer import lookahead
        problem, differences, columns, wanted, after = None, [], 0, known["wanted"], None
        try:
            last = end if full else lookahead.last_session(market, day, end, how)
            after = self.runner.run(market, params, start, last, until=day, once=wanted is not None)
        except Enough:
            pass
        except (OutOfTime, MemoryError):                             # says nothing about the days that are missing
            raise
        except (Exception, SystemExit) as error:
            problem = self.problem_of(error, self.runner.day())
            if problem is None:
                raise
        if problem is None:
            # A share that differs may come to no order: it is future data all the same.
            differences = lookahead.compare_orders(known, after, day) if wanted is None else \
                lookahead.compare_positions(wanted[1], self._wanted()[1], wanted[0], day)
            if known.get("columns"):
                table = self.runner.strategy._desk.whole()
                upto = int(table.index.searchsorted(day, side="right"))
                columns = sum(lookahead.other_values(np_array(before[:upto]), formula(table)[:upto])
                              for before, formula in zip(known["columns"], self.runner.formulas()))
        return {"day": day, "how": how, "differences": list(differences)[:20], "problem": problem, "columns": columns, "extra": full or bool(known.get("extra")),
                "full": full}

    def search(self) -> None:
        """Many runs: ``tasks`` with params, start and end each. A run that fails or takes too long is told and the next one follows."""
        from backtesting.contracts import MarketData
        market = MarketData.from_json(self.payload["market"])
        self.runner = Runner(self.module, self.payload, self.answers)
        self.begin()
        for self.index, task in enumerate(self.payload["tasks"]):
            params, start, end = task.get("params"), task.get("start") or self.payload["start"], task.get("end") or self.payload["end"]
            record, problem = self.attempt(self.limits.get("run", 60), lambda: self.runner.run(market, params, start, end))
            if problem is not None:
                self.tell(problem)
                continue
            if self.payload.get("slim", True):
                record.update(indicators=[], plots=[], conditions=[], logs=[], logs_dropped=0)
            self.answers.send("record", index=self.index, record=record, look_back=self.runner.look_back())

    # -- describing a source ------------------------------------------------- #

    def load(self) -> None:
        """What a page and a plan have to know about a source: its strategies and their parameters, and the mistakes a short trial finds."""
        report, problems, classes = self.module.report, [], []
        self.begin()
        if report.ok:
            found, problem = self.attempt(self.limits.get("run", 10), lambda: self.module.fresh(0))
            if problem is not None:
                problems.append(problem)
            for name, cls in found or []:
                row, wrong = self.describe(name, cls)
                classes.append(row)
                problems += wrong
        self.answers.send("descriptor", problems=report.problems + problems, descriptor={
            "classes": classes, "source_sha256": report.sha256, "imports": _sources_of(report.imports), "name": report.name})

    def describe(self, name, cls):
        """(row of the descriptor, problems of the trial) of one strategy."""
        from backtesting.strategies import static_check
        from backtesting.strategies.authoring import Param
        from backtesting.strategies.authoring import Strategy as Own
        from backtesting.strategies.columns import PositionStrategy
        report = self.module.report
        form = "function" if issubclass(cls, PositionStrategy) else "class" if issubclass(cls, Own) else "legacy"
        params = {key: _older_param(value) for key, value in (cls.parameters or {}).items()}
        params.update(getattr(cls, "_params", {}))
        if name != report.classes[0]:
            report = static_check.check(self.module.source, name)
        row = {"name": str(getattr(cls, "name", name)), "class": name, "doc": (cls.__doc__ or "").strip(), "form": form,
               "params": [item.describe(key) for key, item in params.items() if isinstance(item, Param)], "warmup_bars": None,
               "defines_on_corporate_action": report.defines_on_corporate_action, "remembers_prices": report.remembers_prices, "price_mode": report.price_mode}
        problems = []
        for given in [None, *(self.payload.get("param_sets") or [])]:
            needed, problem = self.trial(name, cls, given)
            if given is None:
                row["warmup_bars"] = needed
                problems += [problem] if problem is not None else []
            else:
                row.setdefault("warmups", []).append(needed)
        return row, problems

    def trial(self, name, cls, params):
        """(bars of warm-up, problem) of a short run on made-up prices with a dividend and a bonus issue in them. A mistake that depends on the
        prices is a warning: the made-up ones prove nothing about the real ones."""
        from backtesting.contracts import StrategyError
        from core.texts import msg
        self.runner = Runner(self.module, {"class": name, "price_mode": self.module.report.price_mode, "seed": 0}, self.answers)
        needed, problem = 0, None
        for days in (160, 1200, 3300):
            market = _made_up(days)
            start = market.raw.index[max(days - 120, 1)].strftime("%Y-%m-%d")
            self.runner.payload["warmup"] = days
            record, problem = self.attempt(self.limits.get("trial", 5),
                                           lambda: self.runner.run(market, params, start, market.raw.index[-1].strftime("%Y-%m-%d")))
            needed = self._needed(cls, record)
            if needed < days - 120:
                break
        if problem is not None:
            surely = problem["kind"] not in ("runtime", "timeout") or isinstance(self.error, (TypeError, RecursionError, StrategyError))
            problem = {**problem, "bar_date": None, **({} if surely else {"level": "warning"}),
                       "message": problem["message"] if surely else msg("用一段虚构的行情试跑时出错：") + problem["message"]}
        return needed, problem

    def _needed(self, cls, record) -> int:
        """Bars to load before the first day: what was read back, the day of the first decision, and five to spare, as for rules."""
        back = self.runner.look_back()
        if back is None:
            declared = getattr(cls, "warmup_bars", None)
            back = declared if isinstance(declared, int) and not isinstance(declared, bool) else 60
            for day in (record or {}).get("first_value", {}).values():
                back = max(back, record["bar_dates"].index(day) if day else 0)
        return min(back + 6, 3000)


def _made_up(days: int):
    """Bars that go up and down for the trial run: 20 to 40 days each way, a dividend of 1 % and a bonus issue of 3 for 10 near the end."""
    import numpy as np
    import pandas as pd

    from backtesting.contracts import CorporateAction, MarketData
    rng = np.random.default_rng(7)
    trend = 0.012 * np.sign(np.sin(np.arange(days) * 2 * np.pi / 55 + 0.3))
    close = np.round(20 * np.exp(np.cumsum(trend + rng.normal(0, 0.012, days)) * 0.6), 2)
    index = pd.bdate_range(end="2024-06-28", periods=days)
    raw = pd.DataFrame({"open": np.round(np.r_[close[0], close[:-1]] * (1 + rng.normal(0, 0.004, days)), 2), "close": close}, index=index)
    raw["high"], raw["low"] = np.round(raw[["open", "close"]].max(axis=1) * 1.008, 2), np.round(raw[["open", "close"]].min(axis=1) * 0.992, 2)
    raw["volume"] = np.round(1e6 * np.exp(rng.normal(0, 0.5, days)))
    raw["amount"] = raw["volume"] * raw["close"]
    actions = [CorporateAction(index[days - 80].strftime("%Y-%m-%d"), cash=round(float(close[days - 81]) * 0.01, 2), kinds="cash"),
               CorporateAction(index[days - 40].strftime("%Y-%m-%d"), share_ratio=0.3, kinds="bonus")]
    return MarketData.build("US:TRIAL", raw[["open", "high", "low", "close", "volume", "amount"]], actions)


def _sources_of(imports):
    """{module: sha256} of the modules of this application the source imports."""
    import hashlib
    found = {}
    for name in imports:
        path = getattr(sys.modules.get(name), "__file__", None)
        if name.startswith("backtesting") and path and path.endswith(".py"):
            with open(path, "rb") as file:
                found[name] = hashlib.sha256(file.read()).hexdigest()
    return found


def np_array(values):
    import numpy as np
    return np.asarray(values, dtype=float)


# ------------------------------------------------------------------ #
#  Processes that never saw what came after
# ------------------------------------------------------------------ #

class Clean:
    """A process for dates of the look-ahead test, made before the strategy's source has run on the real prices. It takes lists of dates, works
    them off in the order of time, and its answers go on to the server. On Linux it is a copy of this process, elsewhere a new one."""

    def __init__(self, job: Job):
        self.job, self.answers, self.idle, self.failed = job, job.answers, threading.Event(), False
        self.idle.set()
        self.pid, self.process = None, None
        if sys.platform.startswith("linux") and hasattr(os, "fork") and not os.environ.get("BACKTEST_NO_FORK"):
            self._copy()
        else:
            self._start()

    @classmethod
    def begin(cls, job: Job) -> None:
        """Fill ``job.clean``: two to work at the same time, where there are two processors, and one that is asked about the days ``every_day`` points
        at. Where a new process has to be started, which takes a second and as much memory as this one, a single one does it all."""
        job.clean.append(cls(job))
        if job.clean[0].process is None:
            try:
                count = len(os.sched_getaffinity(0))
            except AttributeError:
                count = os.cpu_count() or 1
            for _ in range(2 if count > 1 else 1):
                job.clean.append(cls(job))
        for clean in job.clean:                                      # after the last copy was made: a copy is made without other threads
            threading.Thread(target=clean._read, daemon=True).start()

    def _copy(self) -> None:
        asks, answers = os.pipe(), os.pipe()
        self.pid = os.fork()
        if self.pid == 0:
            try:
                os.close(asks[1])
                os.close(answers[0])
                for other in self.job.clean:
                    other.let_go()
                _work_cleanly({"kind": self.job.kind, "payload": self.job.payload, "limits": self.job.limits}, os.fdopen(asks[0], "r", encoding="utf-8"),
                              os.fdopen(answers[1], "w", encoding="utf-8"), os.getppid())
            finally:
                os._exit(0)
        os.close(asks[0])
        os.close(answers[1])
        self.asks, self.told = os.fdopen(asks[1], "w", encoding="utf-8"), os.fdopen(answers[0], "r", encoding="utf-8")

    def _start(self) -> None:
        self.process = subprocess.Popen([sys.executable, "-m", "backtesting.sandbox_child", "clean"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                        text=True, encoding="utf-8", env={**os.environ, "BACKTEST_SERVER": str(os.getpid())})
        self.asks, self.told = self.process.stdin, self.process.stdout
        self._write({"kind": self.job.kind, "payload": self.job.payload, "limits": self.job.limits})

    def let_go(self) -> None:
        """In a copy of this process: the pipes are not its own."""
        for stream in (self.asks, self.told):
            os.close(stream.fileno())

    def _write(self, content) -> None:
        try:
            self.asks.write(json.dumps(content, ensure_ascii=False, default=_plain) + "\n")
            self.asks.flush()
        except (OSError, ValueError):                                # it has ended; _read says so
            pass

    def ask(self, tasks) -> None:
        self.wait()
        self.idle.clear()
        self._write(tasks)

    def _read(self) -> None:
        try:
            for line in self.told:
                if line.startswith('{"type": "cut"'):
                    self.answers.pass_on(line)
                elif line.startswith('{"type": "done"'):
                    self.idle.set()
                elif line.startswith('{"type": "failed"'):
                    self.failed = True
        except (OSError, ValueError):
            pass
        self.failed = self.failed or not self.idle.is_set()
        self.idle.set()

    def wait(self) -> None:
        """Until it has done what it was asked. A Trouble when it could not."""
        while not self.idle.wait(0.05):
            pass
        if self.failed:
            raise Trouble("a process of the look-ahead test ended")

    def close(self) -> None:
        guard.end([self.pid] if self.pid else [self.process.pid])
        try:
            os.waitpid(self.pid, 0) if self.pid else self.process.wait()
        except OSError:
            pass


class Trouble(RuntimeError):
    """Something of ours went wrong in the checks: they are not finished, and the run stands."""


def _work_cleanly(job, asks, told, parent: int) -> None:
    """What a Clean does: lists of dates, one after the other, until nothing comes any more."""
    from backtesting.analyzer import lookahead
    from backtesting.contracts import MarketData
    keeper = guard.Guard()
    answers = Answers(told, lambda: _leave(keeper))
    work = Job(job, answers, keeper)
    work.checking = True
    work.module = Module(job["payload"]["source"])
    work.runner = Runner(work.module, job["payload"], answers)
    market, payload = MarketData.from_json(job["payload"]["market"]), job["payload"]
    _watch_parent(parent, work.keeper)
    work.keeper.on()

    def one(known, number, day, how, change, full=False) -> bool:
        """A run with another future; whether it found anything."""
        row = work.cut(lookahead.other_future(market, day, work.runner.seed + number, how, change), payload.get("params"), payload["start"], day, how,
                       payload["end"], known, full)
        answers.send("cut", **row)
        return bool(row["differences"] or row["problem"] or row["columns"])

    def dates(known) -> None:
        found, looked = set(), 0
        for number, (day, how, change) in enumerate(known["steps"]):
            if not one(known, number, day, how, change):
                continue
            if how == "removed" and day not in found and looked < TO_THE_END:       # the calendar, or something further ahead than the others showed
                looked += 1
                for step, (_, other, move) in enumerate(lookahead.to_the_end(day)):
                    if one(known, number + step + 1, day, other, move, full=True):
                        found.add(day)
            found.add(day)
    for line in asks:
        try:
            _, late = work.attempt(job["limits"].get("checks", 60), lambda: dates(json.loads(line)))         # noqa: B023 - done before the next line
        except Exception:
            import traceback
            traceback.print_exc()
            late = True
        if late is not None:
            answers.send("failed", message="")
            break
        answers.send("done")
    _leave(work.keeper)


# ------------------------------------------------------------------ #

def _job(seconds: float):
    """The line of the parent, or None when none comes: the parent is gone, or did not need this child."""
    try:
        import select
        if not select.select([0], [], [], seconds)[0]:
            return None
    except (ImportError, OSError, ValueError):
        pass
    with os.fdopen(os.dup(0), "rb") as pipe:
        line = pipe.readline()
    null = os.open(os.devnull, os.O_RDONLY)
    os.dup2(null, 0)
    return json.loads(line) if line.endswith(b"\n") else None


def main() -> None:
    channel = _own_output()
    answers = Answers(channel, lambda: _leave(None, tidy=True))
    guard.goes_first()
    threading.stack_size(STACK)
    _limit("RLIMIT_FSIZE", FILE_SIZE)
    _limit("RLIMIT_CORE", 0)
    import backtesting.engine                                                                        # noqa: F401 - what a run needs, before the job
    from backtesting.analyzer import lookahead                                                       # noqa: F401
    from backtesting.strategies import columns, mistakes, static_check                               # noqa: F401
    from backtesting.data.sessions import was_closed
    was_closed("CN", "2024-01-01")                                   # reads the holiday table, for bars.last_of_month: later no file is open to it
    if sys.argv[1:] == ["clean"]:
        with os.fdopen(os.dup(0), "r", encoding="utf-8") as asks:
            os.dup2(os.open(os.devnull, os.O_RDONLY), 0)
            job = json.loads(asks.readline() or "null")
            if job is not None:
                _set_limits(job)
                _work_cleanly(job, asks, channel, int(os.environ.get("BACKTEST_SERVER") or 0))
        return
    guard.adopt()
    answers.send("ready")
    job = _job(IDLE)
    if job is None:                                                  # nobody wants it any more; it may be that nobody is left who would remove its folder
        _leave(None, tidy=True)
    limited, keeper = _set_limits(job), guard.Guard()
    answers.gone = lambda: _leave(keeper, tidy=True)
    work = Job(job, answers, keeper)
    if not limited:
        _watch_memory((job.get("limits") or {}).get("memory", guard.MOST), work.too_much_memory)
    try:
        work.do()
    except Exception as error:
        import traceback
        traceback.print_exc()
        answers.send("failed", message=f"{type(error).__name__}: {error}"[:500])
    _leave(keeper)


def _set_limits(job) -> bool:
    """The time by the processor and the memory for a job. Whether the system limits the memory."""
    limits = job.get("limits") or {}
    whole = (limits.get("run", 60) * max(len(job["payload"].get("tasks") or [0]), 1) + limits.get("checks", 60)) + 30 + time.process_time()
    _limit("RLIMIT_CPU", int(whole), int(whole) + 5)
    return _limit_memory(int(limits.get("memory", guard.MOST)))


if __name__ == "__main__":
    main()
