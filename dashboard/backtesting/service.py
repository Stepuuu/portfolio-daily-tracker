"""Backtest run service: the one path every backtest route takes.

    service = BacktestService(strategy_resolver=...)
    plan = service.plan(spec)                 # RunSpec -> everything resolved; UserError on bad input (run_plan.py)
    task = service.start(plan)                # runs in a background thread, bounded registry
    service.registry.get(task.id).snapshot()  # status, stage, result when done; then how far the checks are
    found = service.simulate(plan, params=..., start=..., end=...)       # one run and nothing else: what searches use

A run goes through these steps:

    bars        load_market: stored or downloaded, checked; a request that cannot buy one lot ends here
    simulate    a method of the application in this process, own Python in a process of its own (sandbox.py); once more with a longer
                warm-up when an indicator had no value on the first day
    result      run_result.build_result: RunResult3 of the pages contract with the fields of earlier versions; the referee has read the run
    completed   the page has its numbers, the history its record
    checks      checks.py: the repeat, the look-ahead days, other slippage, random days; the result and the record are updated

The routes of earlier versions (/run, /run-sync) are mapped onto the same plan (``plan_legacy``) and get their old response shape
back with additive fields only (``run_result.legacy_response``); nothing is checked after them.

Errors a user can fix are ``UserError`` (HTTP 4xx with a Chinese message) or ``StrategyError`` (with the line);
anything else is logged and reported as an internal error without its text.
"""
from __future__ import annotations

import asyncio
import copy
import dataclasses
import logging
import re
import threading
from dataclasses import dataclass, field
from datetime import date
from typing import Any, Callable, Dict, List, Optional, Tuple

import pandas as pd

from backtesting import checks as run_checks, data_since, history, page_result, preflight, run_result, simulation, storage, summary
from backtesting.broker import market_rules
from backtesting.broker.cash_rates import cash_rate
from backtesting.broker.fees import default_schedule
from backtesting.broker.ledger import BooksDoNotBalance
from backtesting.contracts import ActionsUnavailable, MarketData, StrategyError
from backtesting.data.repository import BarsUnavailableError, Coverage
from backtesting.data.symbols import Symbol
from backtesting.engine import ENGINE_VERSION, MarketDataUnavailableError, RunCancelled

from backtesting.index_line import INDEX_BENCHMARKS, INDEX_NAMES, IndexLine, IndexReader, _holiday_table, index_session_gaps  # noqa: F401
from backtesting.provenance import (  # noqa: F401  (this and other names of the parts stay importable from here)
    STRATEGY_SOURCE_ATTR, canonical_json, compare_dependencies, signal_dependencies, strategy_definition, strategy_source,
)
from backtesting.reruns import DATA_HASH_VERSION, SETTING_LABELS, resolved_settings, settings_caveats  # noqa: F401
from backtesting.run_costs import (  # noqa: F401
    DEFAULT_SLIPPAGE, FEE_COMPONENT_NAMES, FEE_RATES, MARKET_CODES, SIDE_NAMES, assumptions_line, dated_rate_text, identity_line, make_broker_config,
)
from backtesting.run_method import DEFAULT_WARMUP, PRESETS_MISSING, auto_warmup, load_presets  # noqa: F401
from backtesting.run_plan import (  # noqa: F401
    DEFAULT_CAPITAL, Plan, Planner, attempt_of, display_names, instrument_name, known_facts, new_run_id, record_key, years_before,
)
from backtesting.run_result import UNFILLED_REASON_ZH, build_result, legacy_response, never_bought, stored  # noqa: F401
from backtesting.run_spec import FIELD_LABELS, MAX_WARMUP, RunSpec, UserError, parse_day, parse_spec, validation_error  # noqa: F401
from backtesting.run_task import STAGE_DETAILS, STAGE_LABELS, STAGES, RunTask, TaskRegistry, now_text  # noqa: F401
from backtesting.simulation import SAME_STOCK_SPEC, Simulation  # noqa: F401
from core.texts import kept, msg

logger = logging.getLogger(__name__)

KEPT_HOLDS = 24                      # comparisons with holding that are remembered: a search asks for the same few again and again
#: Kinds of tasks whose results are checked afterwards; the oldest routes know nothing of checks.
CHECKED = ("run", "rerun")


def not_found() -> UserError:
    return UserError(msg("没有找到这次回测。它可能没有保存，程序重启后就没有了；也可能记录已经删除，或者换成了后来用同样设置跑的一次。留着的都在“记录”里。"), 404)


class BacktestService(Planner):
    """Plans (Planner), runs, checks and finds runs."""

    def __init__(
        self,
        *,
        strategy_resolver: Optional[Callable[[str], type]] = None,
        presets_loader: Callable[[], Any] = load_presets,
        history_factory: Optional[Callable[[], Any]] = None,
        history_reader: Optional[Callable[[], Any]] = None,
        loader_factory: Optional[Callable[[Plan], Any]] = None,
        today: Optional[Callable[[], date]] = None,
        registry: Optional[TaskRegistry] = None,
        reflector_factory: Optional[Callable[[bool], Any]] = None,
    ):
        """
        Args:
            strategy_resolver: id -> class of a strategy of the application (raises ValueError for an unknown id)
            presets_loader:    returns the presets module or None
            history_factory:   returns a BacktestHistoryStore (default: the configured location)
            history_reader:    the store for reading a saved run (default: history_factory); one that
                               creates no database before the first save
            loader_factory:    plan -> loader for the bars (default: DataLoader; the demo's own bars in demo)
            today:             the date "近3年" is counted back from (default: today)
            reflector_factory: use_llm -> object with async reflect_facts(payload)
        """
        super().__init__(strategy_resolver=strategy_resolver, presets_loader=presets_loader, today=today)
        self.history_factory = history_factory or _default_history
        self.history_reader = history_reader
        self.loader_factory = loader_factory
        self.registry = registry or TaskRegistry()
        self.reflector_factory = reflector_factory or _default_reflector
        self._indexes = IndexReader()
        self._holds: Dict[str, Any] = {}               # (the run of 一直持有, whether it bought) of the last comparisons, by what they depend on
        self._holds_lock = threading.Lock()
        self._reflecting: Dict[str, RunTask] = {}      # run_id -> task whose reflection is in flight
        self._reflecting_lock = threading.Lock()

    # ------------------------------------------------------------ #
    #  Before a run
    # ------------------------------------------------------------ #

    def preflight(self, plan: Plan) -> Dict[str, Any]:
        """Preflight of the pages contract. Reads only what is stored."""
        return preflight.look(plan, self._now_fn())

    # ------------------------------------------------------------ #
    #  Running
    # ------------------------------------------------------------ #

    def start(self, plan: Plan, kind: str = "run", reflect_after: bool = False) -> RunTask:
        """Run in a background thread. reflect_after: start the AI reading once the run is done
        (it never delays the result)."""
        if plan.replaces:
            self.registry.stop_checks(plan.replaces)
        task = self.registry.add(RunTask(plan.run_id, kind, plan.asked))
        thread = threading.Thread(target=self._work, args=(task, plan, reflect_after), daemon=True,
                                  name=f"backtest-{plan.run_id}")
        try:
            thread.start()
        except RuntimeError:               # no thread for it: failed, never left "queued"
            logger.exception("[Backtest] run %s could not start", plan.run_id)
            self._finish(task, status="failed", error=_error(503, msg("服务器暂时不能开始新的回测，请稍后再试")))
            raise UserError(msg("服务器暂时不能开始新的回测，请稍后再试"), 503) from None
        return task

    def run_inline(self, plan: Plan, kind: str = "legacy", reflect_after: bool = False) -> RunTask:
        """Run in the calling thread (legacy /run-sync); the task is visible in the registry."""
        task = self.registry.add(RunTask(plan.run_id, kind))
        self._work(task, plan, reflect_after)
        return task

    def _work(self, task: RunTask, plan: Plan, reflect_after: bool = False) -> None:
        """The run, its result, then its checks: everything of one run happens in one thread."""
        task.update(status="running", started_at=now_text())
        after: Dict[str, run_checks.Checks] = {}

        def completed(found: Simulation) -> None:
            # A cancel that arrives after the simulation finished is too late: the
            # result may already be saved, so it is reported as completed.
            state = self._checks(plan, found, task, later=task.kind in CHECKED and not plan.legacy)
            result, legacy = self._told(plan, found, state, task)
            after["checks"] = state
            task.data_seen = data_since.signature()
            with task.lock:                 # the result, its status and a pending reading appear together
                task.plan = plan
                task.update(result=result, legacy={**legacy, "reflection_status": "pending"} if reflect_after
                            else legacy, saved=bool(legacy.get("saved_to_history")), starred=False if legacy.get("saved_to_history") else None,
                            checks=state.told() if state.later else None, status="completed")        # its log is in the result, and only there
                if reflect_after:
                    task.set_reflection({"status": "pending", "result": None, "message": None})
                    task.reflection_done.clear()
            if not state.later or not state.total:
                task.checks_done.set()
            self._finish(task)
            if reflect_after:
                self._start_reflection(task)

        final: Dict[str, Any] = {}
        try:
            if plan.method.code is None:
                completed(self._run(plan, task))
            else:
                self._run_code(plan, task, completed, lambda row: self._checked(task, after["checks"], row))
        except Exception as exc:             # after "completed" only a check can fail: it is unknown then, and the result stays
            if task.finished:
                logger.exception("[Backtest] a check of run %s failed", plan.run_id)
            else:
                final = self._failure(plan, exc)
        except BaseException:                # the worker ends cleanly, whatever it was
            logger.exception("[Backtest] run %s failed", plan.run_id)
            final = _internal()
        finally:
            if not task.finished:
                task.checks_done.set()
                self._finish(task, **final)
        if "checks" in after and after["checks"].later:
            self._check_on(task, plan, after["checks"])

    @staticmethod
    def _failure(plan: Plan, exc: Exception) -> Dict[str, Any]:
        """The last state of a run that ended with an error: what the page says about it."""
        from backtesting import sandbox
        if isinstance(exc, (RunCancelled, sandbox.Stopped)):
            return {"status": "cancelled"}
        if isinstance(exc, UserError):
            return {"status": "failed", "error": _error(exc.status, plan.said(exc.message), exc.code, exc.fix), "problem": exc.problem}
        if isinstance(exc, StrategyError):
            problem = exc.problem
            code = problem["kind"] if problem["kind"] in ("timeout", "memory") else "strategy"
            return {"status": "failed", "error": _error(422, problem["message"], code), "problem": problem,
                    "logs": list(getattr(exc, "logs", None) or ())[:page_result.MOST_LOGS], "logs_dropped": int(getattr(exc, "logs_dropped", 0) or 0)}
        if isinstance(exc, (MarketDataUnavailableError, BarsUnavailableError)):
            # The prices are there, the dividends are not: they can be left out, and that is written on the result.
            fix = {"label": msg("先不算分红和拆股"), "set": {"adjust": "none"}} if isinstance(exc, ActionsUnavailable) else None
            return {"status": "failed", "error": _error(422, msg("没有取到行情：{exc}", exc=plan.said(str(exc))), "data", fix)}
        if isinstance(exc, sandbox.Busy):
            return {"status": "failed", "error": _error(429, exc.args[0], "internal")}
        logger.error("[Backtest] run %s failed", plan.run_id, exc_info=exc)
        if isinstance(exc, BooksDoNotBalance):
            return {"status": "failed", "error": _error(500, msg("账目对不上，所以没有给出结果。这是程序的错误，不是设定的问题；详情见服务端日志。"), "internal")}
        if isinstance(exc, sandbox.SandboxError):
            return {"status": "failed", "error": _error(500, exc.args[0], "internal")}
        unwritten = storage.why_not_written(exc)
        if unwritten:
            return {"status": "failed", "error": _error(507, msg("行情没有存下来，所以没有回测：{why}。", why=unwritten), "data")}
        return _internal()

    def _finish(self, task: RunTask, **final) -> None:
        """The last state of a run: whatever happened, it is finished and done_event is set."""
        with task.lock:
            if final:
                task.update(**final)
            if not task.finished:           # nothing above set a final state
                task.update(status="failed", error=task.error or _error(500, msg("回测内部错误（未知），详情见服务端日志"), "internal"))
            task.update(stage="done" if task.status == "completed" else task.stage, finished_at=now_text())
        task.done_event.set()
        self._evict()

    def _evict(self) -> None:
        try:
            self.registry.evict()
        except Exception:
            logger.exception("[Backtest] registry eviction failed")

    def _loader(self, plan: Plan, now):
        if self.loader_factory is not None:
            return self.loader_factory(plan)
        if plan.demo:
            from backtesting.demo import DemoLoader
            return DemoLoader(now=now)
        return None

    def _now_fn(self):
        today = self.today()
        if today == date.today():
            return None                                  # the repository's own clock
        moment = pd.Timestamp(today) + pd.Timedelta(hours=18)
        return lambda: moment

    # ------------------------------------------------------------ #
    #  One simulation (what searches use too)
    # ------------------------------------------------------------ #

    def load_market(self, plan: Plan, *, start: Optional[str] = None, end: Optional[str] = None, warmup: Optional[int] = None,
                    task: Optional[RunTask] = None) -> MarketData:
        """The bars, events and facts a run of ``plan`` reads, ``warmup`` bars before the start included (default: the plan's).

        BarsUnavailableError when there are none; a UserError when a check says that they are wrong, or when a run without dividends and splits
        would take one of them for a rise or a fall. A single run, a search and a list all come through here."""
        report = task.report if task is not None else (lambda stage, detail=None: None)
        start, end, warmup = start or plan.start, end or plan.end, max(plan.warmup if warmup is None else warmup, 1)
        now = self._now_fn()
        if plan.demo and self.loader_factory is None:
            report("prepare_data", "demo")
            market = demo_data(plan.symbol.ticker, start, end, warmup, now)
        else:
            report("prepare_data", "cache")
            repository = simulation.open_repository(self._loader(plan, now), now, lambda: report("prepare_data", "download"))
            market = simulation.read(repository, plan.symbol, plan.adjust, start, end, warmup)
        refuse_wrong_data(market)
        if market.coverage is not None:
            market.coverage = dataclasses.replace(market.coverage, adjust=plan.adjust,
                                                  suspected_corporate_actions=_jumps(market, start) if plan.adjust == "" else [])
            if plan.adjust == "" and not plan.allow_unadjusted:
                refuse_jumps(market)
        plan.facts = market.facts
        if not plan.demo:                        # the download may have brought the name: 腾讯控股, where the list of the exchange has TENCENT
            plan.name = display_names([plan.symbol.ticker])[plan.symbol.ticker] or plan.name
        return market

    def simulate(self, plan: Plan, *, start: Optional[str] = None, end: Optional[str] = None, params: Optional[Dict[str, Any]] = None,
                 market: Optional[MarketData] = None, task: Optional[RunTask] = None) -> Simulation:
        """Run ``plan`` once: the record, its bars, and what it is compared with. Nothing is saved and nothing is checked afterwards.

        start, end   another range than the plan's (a part of a search)
        params       other parameters of its method, on top of the plan's
        market       bars already loaded, with the warm-up in front; more after ``end`` do no harm. None: loaded, and loaded once more
                     with a longer warm-up when an indicator had no value on the first day
        task         gets the progress; its cancel ends the run with RunCancelled

        RunCancelled, StrategyError (a mistake in the strategy), UserError, BarsUnavailableError."""
        plan = self.with_params(plan, params) if params else plan
        start, end, given = start or plan.start, end or plan.end, market is not None
        if market is None:
            market = self.load_market(plan, start=start, end=end, task=task)
            preflight.fit_capital(plan, market)
        found, needs = self._simulated(plan, market, start, end, task)
        if given or not plan.warmup_auto:
            return found
        longer = self._longer(plan, market, start, end, needs(found), task)
        return found if longer is None else self._simulated(plan, longer, start, end, task)[0]

    def _longer(self, plan: Plan, market: MarketData, start: str, end: str, more: Optional[int], task: Optional[RunTask]) -> Optional[MarketData]:
        """The bars with ``more`` before the start; None when that is not asked for, or there are no more."""
        loaded = simulation.rows_before(market, start)
        if more is None or more <= loaded or loaded < plan.warmup:
            return None
        longer = self.load_market(plan, start=start, end=end, warmup=min(more, MAX_WARMUP), task=task)
        return longer if simulation.rows_before(longer, start) > loaded else None

    def _simulated(self, plan: Plan, market: MarketData, start: str, end: str, task: Optional[RunTask]) -> Tuple[Simulation, Callable[[Simulation], Optional[int]]]:
        """(the run, what tells how many bars before the start it would have needed; None: enough)."""
        loaded = simulation.rows_before(market, start)
        if plan.method.code is not None:
            seen: Dict[str, Any] = {}
            found = self._run_child(plan, market, start, end, task, on_record=lambda row: seen.update(row))
            return found, lambda _: seen.get("look_back")
        found = simulation.in_process(
            plan.strategy_cls, plan.strategy_kwargs, market, start=start, end=end, capital=plan.capital,
            config=make_broker_config(plan.broker), mode=plan.adjust, label=plan.label, symbol=plan.symbol, currency=plan.symbol.currency,
            warmup=plan.warmup, run_id=plan.run_id, progress=task.report if task is not None else None,
            should_stop=task.cancelled if task is not None else None, now=self._now_fn())
        found.make_hold = lambda run: self._hold(plan, run)
        return found, lambda run: simulation.lacking_warmup(run.record, start, loaded, MAX_WARMUP)

    def simulation_of(self, plan: Plan, record: Dict[str, Any], market: MarketData, *, start: Optional[str] = None) -> Simulation:
        """A Simulation from a record that a process of its own made (a task of sandbox.run_job): the same numbers as any other run."""
        start = start or plan.start
        record = {**record, "strategy": {**record["strategy"], "name": plan.strategy_info["name"]}}
        cut = market.cut(record["dates"][-1]) if record["dates"] and str(market.sessions[-1].date()) > record["dates"][-1] else market
        found = Simulation(record, cut, plan.symbol.currency, simulation.result_of_record(
            record, cut, config=make_broker_config(plan.broker), kind=plan.symbol.kind, start=start, run_id=plan.run_id, warmup=plan.warmup,
            traits=plan.method.traits))
        found.make_hold = lambda run: self._hold(plan, run)
        return found

    def _run_child(self, plan: Plan, market: MarketData, start: str, end: str, task: Optional[RunTask], *, verify: bool = False,
             on_record: Callable[[Dict[str, Any]], None] = lambda row: None, on_check: Callable[[Dict[str, Any]], None] = lambda row: None,
             slippage: Optional[float] = None, stop: Optional[Callable[[], bool]] = None) -> Simulation:
        """A run of own Python in a process of its own. ``on_record`` gets its first answer at once, ``on_check`` each later one."""
        from backtesting import sandbox
        method = plan.method
        if method.problem is not None:
            raise StrategyError.from_problem(method.problem)
        broker = plan.broker if slippage is None else {**plan.broker, "slippage_pct": slippage}
        payload = simulation.child_payload(method.code, method.class_name, method.info.get("all_params") or _own_params(method), market, start=start, end=end,
                                           capital=plan.capital, config=make_broker_config(broker), mode=plan.adjust, label=plan.label,
                                           warmup=simulation.rows_before(market, start), verify=verify)

        def progress(stage: str, share: float) -> None:
            if task is not None and not task.finished:
                task.report("simulate", share if stage == "simulate" else 0.0)

        answer = sandbox.run_job(
            "run", payload, on_progress=progress, should_stop=stop or (task.cancelled if task is not None else None),
            on_answer=lambda row: on_record(row) if row["type"] == "record" else on_check(row))
        return self.simulation_of(plan, answer["record"], market, start=start)

    def _hold(self, plan: Plan, run: Simulation) -> Tuple[Optional[Simulation], Optional[str]]:
        """Holding the stock over the days of ``run``. The last ones are remembered: it does not depend on the method."""
        record = run.record
        key = canonical_json([simulation.market_hash(run.market), record["ticker"], record["base_date"], record["dates"][0], record["dates"][-1],
                              record["price_mode"], record["capital"], plan.broker]) if record["dates"] else None
        if key is None:
            return None, msg("这段区间没有可以交易的日子，算不出“一直持有”的对照收益。")
        with self._holds_lock:
            known = self._holds.get(key)
        if known is None:
            try:
                known = simulation.holding(run, config=make_broker_config(plan.broker), symbol=plan.symbol, run_id=f"{plan.run_id}-hold")
            except Exception:                    # the comparison must never fail the run itself
                logger.exception("[Backtest] the same-stock comparison of run %s failed", plan.run_id)
                return None, msg("“一直持有”的对照没有算出来（内部错误，详情见服务端日志）；这一栏是不可用，不是 0。")
            with self._holds_lock:
                self._holds[key] = known
                while len(self._holds) > KEPT_HOLDS:
                    self._holds.pop(next(iter(self._holds)))
        held, bought = known
        return (held, None) if bought else (None, never_bought(plan, held.record["unfilled"]))

    # ------------------------------------------------------------ #
    #  One run: from the plan to its result
    # ------------------------------------------------------------ #

    def _bars(self, plan: Plan, task: RunTask) -> MarketData:
        """The bars of a run; a UserError when nothing can be bought or the prices jump for no reason."""
        market = self.load_market(plan, task=task)
        preflight.fit_capital(plan, market)
        note = preflight.lot_of(plan, market)[1]
        if note is not None and note["status"] == "bad" and not plan.legacy:
            raise UserError(note["text"], code="lot", fix=note["fix"])
        return market

    def _run(self, plan: Plan, task: RunTask) -> Simulation:
        """A run in this process, once more with a longer warm-up when that is needed."""
        market = self._bars(plan, task)
        task.report("simulate", 0.0)
        found, needs = self._simulated(plan, market, plan.start, plan.end, task)
        longer = self._longer(plan, market, plan.start, plan.end, needs(found), task) if plan.warmup_auto else None
        if longer is not None:
            plan.warmup = simulation.rows_before(longer, plan.start)
            found, _ = self._simulated(plan, longer, plan.start, plan.end, task)
        if task.cancelled():
            raise RunCancelled("回测已取消")
        return found

    def _run_code(self, plan: Plan, task: RunTask, completed: Callable[[Simulation], None], on_check: Callable[[Dict[str, Any]], None]) -> None:
        """A run of own Python: ``completed`` with its numbers as soon as they are there, ``on_check`` with every answer of the checks that the
        same process goes on with. When it looked back further than there were bars, it is made once more with more of them."""
        market = self._bars(plan, task)
        verify = task.kind in CHECKED
        for last in (False, True):
            again: List[MarketData] = []

            def record(row: Dict[str, Any]) -> None:
                longer = None if last or not plan.warmup_auto else self._longer(plan, market, plan.start, plan.end, row.get("look_back"), None)
                if longer is not None:
                    again.append(longer)
                    return
                if task.cancelled():
                    raise RunCancelled("回测已取消")
                completed(self.simulation_of(plan, row["record"], market))

            self._run_child(plan, market, plan.start, plan.end, task, verify=verify, on_record=record, on_check=lambda row: None if again else on_check(row),
                      stop=lambda: bool(again) or (task.stop_checks.is_set() if task.finished else task.cancelled()))
            if not again:
                return
            market = again[0]
            plan.warmup = simulation.rows_before(market, plan.start)

    def execute(self, plan: Plan, task: Optional[RunTask] = None) -> Tuple[Dict[str, Any], Dict[str, Any]]:
        """Run the plan: (result, legacy response dict). Saves to history when plan.save; makes no later checks."""
        task = task or RunTask(plan.run_id, "legacy")
        out: List[Simulation] = []
        if plan.method.code is None:
            out.append(self._run(plan, task))
        else:
            self._run_code(plan, task, out.append, lambda row: None)
        return self._told(plan, out[0], self._checks(plan, out[0], task, later=False), task)

    def _index(self, plan: Plan, found: Simulation) -> Optional[IndexLine]:
        """The index beside the run, None when there is none to compare with."""
        record = found.record
        if plan.demo and (plan.benchmark_choice or "auto").strip().lower() != "none":
            return IndexLine(reason=msg("演示模式没有指数行情，没有和大盘指数比较。"))
        if plan.benchmark is None or not record["dates"]:
            return None
        now = self._now_fn()
        repository = simulation.open_repository(self._loader(plan, now), now)
        days = ([record["base_date"]] if record["base_date"] not in (None, *record["dates"][:1]) else []) + list(record["dates"])
        return self._indexes.line(repository, plan.benchmark, plan.symbol, days, plan.capital, lambda day: cash_rate(plan.symbol.currency, day),
                                  plan.benchmark_series)

    def _checks(self, plan: Plan, found: Simulation, task: RunTask, *, later: bool) -> run_checks.Checks:
        """What is known when the numbers are: the referee has read the run, and this try is counted."""
        task.report("stats")
        return run_checks.Checks(plan, found, {}, run_checks.refereed(found, plan), run_checks.counted(plan, found, attempt_of(plan)), later)

    def _told(self, plan: Plan, found: Simulation, state: run_checks.Checks, task: RunTask) -> Tuple[Dict[str, Any], Dict[str, Any]]:
        """(result, legacy response); saved when the plan asks for it."""
        index = self._index(plan, found)
        parts = page_result.page_parts(found, index=index, label=msg("这个策略"))
        state.core = parts["core"]
        result = build_result(plan, found, index, state, parts)
        legacy = legacy_response(plan, found.result, result)
        why = self._save(plan, found.result, result, legacy, state) if plan.save else None
        legacy["saved_to_history"] = plan.save and why is None
        task.update(save_note=why)
        return result, legacy

    def _save(self, plan: Plan, run, result: Dict[str, Any], legacy: Dict[str, Any], state: Optional[run_checks.Checks] = None,
              left: Optional[Dict[str, Any]] = None) -> Optional[str]:
        """Keep the run. None: it is kept; else why not, a sentence. ``left``: the checks of a run that were cut short (RunTask.checks)."""
        try:
            history = self.history_factory()
            record = {**legacy, "strategy_name": plan.strategy_info["name"], "run_date": run.run_date,
                      "start_date": plan.start, "end_date": plan.end if plan.legacy else
                      (result["facts"]["last_date"] or plan.end)}
            history.save_run(
                result_dict=record,
                reflection=None,
                equity_curve=None,                       # it is in the result, once
                trades=result["fills"],
                broker_config={key: plan.broker.get(key) for key in
                               ("commission_buy", "commission_sell", "min_commission", "slippage_pct", "lot_size")},
                tags=plan.tags,
                notes=plan.notes,
                manifest=result["manifest"],
                result=stored({**result, **as_stopped(state, result), **_left(state.told() if state is not None and state.later else left)}),
                run_key=None if plan.legacy else record_key(plan),
            )
        except Exception as exc:
            logger.warning("[Backtest] 保存回测历史失败 (%s)", type(exc).__name__, exc_info=True)
            why = storage.why_not_written(exc)
            return msg("这次回测没有存下来：{why}。程序重启后就没有了。", why=why) if why else \
                msg("这次回测没有存下来，原因写进了服务的日志。程序重启后就没有了。")
        try:
            for old in history.drop_older(plan.run_id, keep=[plan.rerun_of] if plan.rerun_of else ()):
                replaced = self.registry.get(old)
                if replaced is not None:
                    replaced.update(saved=False, starred=None, replaced=True)
        except Exception as exc:                 # it is kept; only the older ones of the same settings are still there too
            logger.warning("[Backtest] the older records were not removed (%s)", type(exc).__name__)
        return None

    def save(self, run_id: str) -> RunTask:
        """Keep a finished run that was made without saving it."""
        task = self.registry.get(run_id)
        if task is None or task.replaced:
            raise not_found()
        with task.lock:
            if task.status != "completed" or not task.result:
                raise UserError(msg("回测还没有完成，完成后才能保存"), 409)
            if task.saved:
                return task
            plan, result, legacy = task.plan, task.result, dict(task.legacy or {})
            if plan is None or plan.demo:
                raise UserError(msg("演示模式不保存回测。"), 403)
            left = task.checks
        why = self._save(plan, _Dated(result), result, legacy, left=left)
        if why is not None:
            task.update(save_note=why)
            raise UserError(why, 507)
        task.update(saved=True, starred=False, save_note=None)
        if task.result is not result:                    # a check ended while this was written, and saw a run that nobody keeps
            self._update_record(task)
        return task

    def _update_record(self, task: RunTask) -> None:
        self.history_factory().update_result(task.id, stored({**task.result, **_left(task.checks)}))

    # ------------------------------------------------------------ #
    #  The checks after a run
    # ------------------------------------------------------------ #

    @staticmethod
    def _checked(task: RunTask, state: run_checks.Checks, row: Dict[str, Any]) -> None:
        """An answer of the process that repeats a run of own Python."""
        state.answer(row)
        task.told(done=state.done, state="running", **state.parts())

    def _check_on(self, task: RunTask, plan: Plan, state: run_checks.Checks) -> None:
        """What is left to check in this process, then the record is updated. Never fails the run: a check that could not be made is unknown."""
        stopped = task.stop_checks.is_set
        try:
            state.state = "running"
            task.told(done=state.done, state="running")

            def rerun(slippage: float) -> Optional[float]:
                try:
                    if plan.method.code is not None:
                        return self._run_child(plan, state.found.market, plan.start, plan.end, None, slippage=slippage, stop=stopped).total
                    other = dataclasses.replace(plan, broker={**plan.broker, "slippage_pct": slippage})
                    return self._simulated(other, state.found.market, plan.start, plan.end, None)[0].total
                except Exception:
                    if not stopped():
                        logger.exception("[Backtest] run %s with another slippage failed", plan.run_id)
                    return None

            whole = run_checks.slippage_steps(state, rerun, stopped, lambda: task.told(done=state.done, state="running", **state.parts()))
            state.stopped() if not whole else setattr(state, "state", "done")
        except Exception:
            logger.exception("[Backtest] the checks of run %s failed", plan.run_id)
            state.stopped()
        finally:
            task.told(done=state.done, state=state.state, **state.parts())
            if state.state == "done":
                task.update(checks=None)
            if task.saved:
                try:
                    self._update_record(task)
                except Exception as exc:
                    logger.warning("[Backtest] the checked result was not saved (%s)", type(exc).__name__)
            task.checks_done.set()
            self._evict()

    def make_up_checks(self, run_id: str) -> RunTask:
        """The checks of a finished run that were cut short, once more from their beginning: the run is made again on the stored bars, and when
        it is the same as then, it is checked. A UserError when it cannot be: the bars or the program are others now.

        The numbers of the run stay as they are; trust, costs and robust go on as after a fresh run."""
        task = self.find(run_id)
        if task is None:
            raise not_found()
        with task.lock:
            if task.status != "completed" or not task.result:
                raise UserError(msg("回测还没有完成，完成后才有检查的结果"), 409)
            if not task.checks or task.checking:         # nothing is left, or it is going on
                return task
        plan, market = self._as_it_was(task)
        with task.lock:
            if task.checking:                            # two pages asked at the same time
                return task
            task.stop_checks.clear()
            task.checks_done.clear()
            task.told(done=0, state="waiting")
        try:
            threading.Thread(target=self._make_up, args=(task, plan, market), daemon=True, name=f"checks-{task.id}").start()
        except RuntimeError:
            task.told(state="stopped")
            task.checks_done.set()
            raise UserError(msg("服务器暂时不能开始新的回测，请稍后再试"), 503) from None
        return task

    def _as_it_was(self, task: RunTask) -> Tuple[Plan, MarketData]:
        """The plan of a finished run and its bars, from what is stored alone; a UserError when they are not the same any more."""
        plan, manifest = task.plan, task.result.get("manifest") or {}
        if manifest.get("engine_version") != ENGINE_VERSION:
            raise UserError(msg("检查没有补做：这次回测是旧版程序做的。重新运行一次，就会检查。"), 409)
        if plan is None:
            saved = (self.history_reader or self.history_factory)().get_run(task.id)
            if not saved:
                raise not_found()
            plan = dataclasses.replace(self.plan_rerun(saved), run_id=task.id)
        market = None
        try:
            market = demo_data(plan.symbol.ticker, plan.start, plan.end, max(plan.warmup, 1), self._now_fn()) if plan.demo else \
                simulation.stored(plan.symbol, plan.adjust, plan.start, plan.end, plan.warmup, self._now_fn())
        except BarsUnavailableError:
            pass
        was = next(iter(manifest.get("coverage") or []), {}).get("sha256")
        if market is None or market.coverage.sha256 != was:
            raise UserError(msg("检查没有补做：这段时间的行情和当时不一样了。重新运行一次，就会检查新的结果。"), 409)
        return plan, market

    def _make_up(self, task: RunTask, plan: Plan, market: MarketData) -> None:
        """In a thread of its own. Whatever happens, the numbers stay, and the checks end."""
        state: List[run_checks.Checks] = []

        def again(found: Simulation) -> None:
            core = page_result.page_parts(found, index=None, label=msg("这个策略"))["core"]
            was, now = (row["strategy"].get("total_return") for row in (task.result["core"], core))
            if was is None or now is None or abs(was - now) > 1e-6:
                raise _NotTheSame(f"{was} then, {now} now")
            state.append(run_checks.Checks(plan, found, core, run_checks.refereed(found, plan), run_checks.counted(plan, found, attempt_of(plan), note=False), True))
            task.told(done=0, state="running", total=state[0].total)
        try:
            if plan.method.code is None:
                again(self._simulated(plan, market, plan.start, plan.end, None)[0])
            else:
                self._run_child(plan, market, plan.start, plan.end, None, verify=True, stop=task.stop_checks.is_set,
                                on_record=lambda row: again(self.simulation_of(plan, row["record"], market)), on_check=lambda row: self._checked(task, state[0], row))
        except Exception as exc:
            if not state:                                # not even the run could be made again: nothing is there to be checked
                logger.warning("[Backtest] the checks of run %s were not made up: %s", task.id, exc, exc_info=not isinstance(exc, _NotTheSame))
                task.update(checks=None)
                task.checks_done.set()
                self._evict()
                return
            if not task.stop_checks.is_set():
                logger.exception("[Backtest] a check of run %s failed", task.id)
        self._check_on(task, plan, state[0])

    # ------------------------------------------------------------ #
    #  Finished runs
    # ------------------------------------------------------------ #

    def fate(self, run_id: str) -> Optional[Dict[str, Any]]:
        """What became of a run that ``find`` does not know: {replaced_by: the record that took its place, None: it was deleted}; None: nobody knows."""
        try:
            return (self.history_reader or self.history_factory)().fate(run_id)
        except Exception:
            logger.warning("[Backtest] what became of run %s could not be read", str(run_id)[:80], exc_info=True)
            return None

    def find(self, run_id: str) -> Optional[RunTask]:
        """The task of a run: running, finished in this process, or rebuilt from the
        history (a finished run saved by any process; one saved without a result, by v3.2.1 or
        earlier, as history.legacy_result translates it: read-only, marked legacy)."""
        task = self.registry.get(run_id)
        if task is not None:                     # one whose record gave way to a later one is looked for under that one's address
            return None if task.replaced else task
        with self._reflecting_lock:
            pending = self._reflecting.get(run_id)
        if pending is not None:
            return self.registry.add(pending, limit=False)
        try:
            saved = (self.history_reader or self.history_factory)().get_run(run_id)
        except Exception:
            saved = None
        if not saved:
            return None
        from backtesting.history import as_schema3
        try:
            result = as_schema3(saved)
        except Exception:
            logger.exception("[Backtest] saved run %s could not be read", run_id)
            return None
        left = result.pop(CHECKS_LEFT, None)
        task = RunTask(run_id, "saved")
        task.update(status="completed", stage="done", result=result, saved=True, starred=bool(saved.get("starred")),
                    checks={"state": "stopped", "done": left["done"], "total": left["total"]} if left else None, finished_at=saved.get("created_at"))
        if saved.get("reflection"):
            task.set_reflection({"status": "completed", "result": saved["reflection"], "message": None})
        task.done_event.set()
        task.checks_done.set()
        # While the record was read, another request may have registered the run (and
        # finished and saved a reading on it): that task wins, the snapshot is dropped.
        with self._reflecting_lock:
            pending = self._reflecting.get(run_id)
        registered = self.registry.add_if_absent(pending if pending is not None else task)
        if registered is task and not saved.get("reflection"):
            # A reading saved after the read above was published before this task was
            # registered: read it once more (a reading published later reaches this task).
            try:
                again = (self.history_reader or self.history_factory)().get_run(run_id)
            except Exception:
                again = None
            if again and again.get("reflection") and not task.reflecting:
                task.set_reflection({"status": "completed", "result": again["reflection"], "message": None})
        return registered

    def look_at_data(self, task: RunTask) -> None:
        """Bring ``data_changed`` of a finished run up to date; worked out again only when something was written into the bars since."""
        with task.lock:
            result = task.result if task.status == "completed" else None
        seen = data_since.signature()
        if result is None or task.data_seen == seen:
            return
        task.update(data_changed=data_since.changed(result, self._now_fn()))
        task.data_seen = seen

    def changed_since(self, records, run_ids: List[str]) -> Dict[str, Optional[bool]]:
        """{run id: whether the stored bars of its period are others now}, of the rows of a list; None: nobody can tell, or not yet."""
        def result_of(run_id: str) -> Optional[Dict[str, Any]]:
            saved = records.get_run(run_id)
            return history.as_schema3(saved) if saved else None
        try:
            return data_since.of_records(records.manifests(run_ids), result_of, self._now_fn())
        except Exception:
            logger.exception("[Backtest] the records could not be compared with the stored bars")
            return {}

    def reflect(self, run_id: str, task: Optional[RunTask] = None) -> RunTask:
        task = task or self.find(run_id)
        if task is None:
            raise not_found()
        with task.lock:                     # one reading at a time per run
            if task.status != "completed" or not task.result:
                raise UserError(msg("回测还没有完成，完成后才能生成解读"), 409)
            if task.reflecting:
                return task
            task.set_reflection({"status": "pending", "result": None, "message": None},
                                {"reflection_status": "pending"})
            task.reflection_done.clear()
        self._start_reflection(task)
        return task

    def _start_reflection(self, task: RunTask) -> None:
        with self._reflecting_lock:
            self._reflecting[task.id] = task
        thread = threading.Thread(target=self._reflect_work, args=(task,), daemon=True, name=f"reflect-{task.id}")
        try:
            thread.start()
        except RuntimeError:
            logger.warning("[Backtest] 解读未能启动 (RuntimeError)")
            self._publish_reflection(task, {"status": "failed", "result": None,
                                            "message": msg("解读没有启动（服务器忙）")},
                                     {"reflection_status": "failed"})

    def _reflect_work(self, task: RunTask) -> None:
        from backtesting.reflection.llm_reflector import safe_error_summary
        state = {"status": "failed", "result": None, "message": msg("解读没有生成（内部错误）")}
        legacy = {"reflection_status": "failed"}
        try:
            reflector = self.reflector_factory(not storage.demo_mode())
            reflection = asyncio.run(reflector.reflect_facts(reflection_payload(task.result)))
            # Saved first: a task rebuilt from history after this point reads it.
            if task.saved:
                try:
                    self.history_factory().update_reflection(task.id, reflection)
                except Exception as exc:
                    logger.warning("[Backtest] 保存解读失败 (%s)", type(exc).__name__)
            state = {"status": "completed", "result": reflection, "message": None}
            legacy = {"reflection": reflection, "reflection_status": "completed"}
        except Exception as exc:
            # Provider errors can quote request headers (a key); only the class is logged.
            logger.warning("[Backtest] 解读失败 (%s)", safe_error_summary(exc))
            state = {"status": "failed", "result": None,
                     "message": msg("解读没有生成（{kind}）", kind=type(exc).__name__)}
        except BaseException as exc:
            logger.warning("[Backtest] 解读失败 (%s)", type(exc).__name__)
        finally:
            self._publish_reflection(task, state, legacy)

    def _publish_reflection(self, task: RunTask, state: Dict[str, Any], legacy: Dict[str, Any]) -> None:
        """Give the outcome to the task and to any task registered under its id since
        (a run rebuilt from history in its place), then release the waiters."""
        targets = [task]
        current = self.registry.get(task.id)
        if current is not None and current is not task:
            targets.append(current)
        for target in targets:
            target.set_reflection(state, legacy)
        with self._reflecting_lock:
            if self._reflecting.get(task.id) is task:
                del self._reflecting[task.id]
        for target in targets:
            target.reflection_done.set()
        try:
            self.registry.evict()
        except Exception:
            logger.exception("[Backtest] registry eviction failed")

    def defaults(self, ticker: str) -> Dict[str, Any]:
        demo = storage.demo_mode()
        symbol, name = self._symbol(ticker, demo)
        market = MARKET_CODES[symbol.market]
        facts = known_facts(symbol) if not demo else None
        lot = market_rules.lot_rule(symbol.ticker, market, facts=facts)
        schedule = default_schedule()
        rate, minimum = schedule.commission_default(market)
        kind = market_rules.instrument_kind(symbol.ticker, market)
        today = self.today()
        taxes = []
        for component, spec in schedule.components(market).items():
            if kind not in spec["applies_to"]:
                continue
            value, _ = schedule.rate(market, component, today)
            taxes.append({"id": component, "name": FEE_COMPONENT_NAMES.get(component, component),
                          "rate": float(value), "sides": list(spec["sides"]),
                          "side_label": SIDE_NAMES.get(tuple(spec["sides"]), "/".join(spec["sides"]))})
        benchmark = None if demo else INDEX_BENCHMARKS.get(symbol.market)
        local = {}
        if not demo:
            try:
                from backtesting.data.repository import BarRepository
                from backtesting.storage import for_reading
                with for_reading():
                    store = simulation.open_store()
                if not getattr(store, "absent", False):      # no cache yet: nothing local, and none is created
                    local = BarRepository(store=store, loader=object()).available(symbol)
            except Exception:
                local = {}
        plan_like = _DefaultsPlan(symbol, name, lot, benchmark, demo)
        return {
            "ticker": symbol.ticker, "name": name, "market": symbol.market,
            "market_label": summary.MARKET_LABELS[symbol.market], "kind": symbol.kind,
            "currency": symbol.currency, "demo": demo,
            "capital": DEFAULT_CAPITAL, "period": "3y",
            "lot": {"minimum": lot.minimum, "step": lot.step, "assumed": lot.assumed, "note": lot.note or None},
            "commission": {"rate": float(rate), "min": float(minimum), "source": "market_default"},
            "taxes": taxes,
            "slippage_pct": DEFAULT_SLIPPAGE,
            "adjust": "real",
            "benchmark": {"ticker": benchmark, "name": INDEX_NAMES.get(benchmark)} if benchmark else None,
            "fee_schedule_version": schedule.version,
            "local_data": {adjust or "none": {k: v for k, v in info.items() if k in ("first", "last", "rows")}
                           for adjust, info in local.items()},
            "line_zh": identity_line(symbol, name, lot),
            "assumptions_zh": assumptions_line(plan_like, today, today),
        }


@dataclass
class _DefaultsPlan:
    """The fields assumptions_line reads, for GET /defaults (no strategy yet)."""
    symbol: Symbol
    name: Optional[str]
    lot: Any
    benchmark: Optional[str]
    demo: bool
    adjust: str = "real"
    facts: Any = None
    broker: Dict[str, Any] = field(default_factory=lambda: {"slippage_pct": DEFAULT_SLIPPAGE})

    @property
    def market_code(self) -> str:
        return MARKET_CODES[self.symbol.market]


# ------------------------------------------------------------------ #
#  Helpers
# ------------------------------------------------------------------ #

class _Dated:
    """The day a run in memory was made, for its row in the history."""

    def __init__(self, result: Dict[str, Any]):
        self.run_date = pd.Timestamp(result["created_at"]).tz_localize(None).strftime("%Y-%m-%d %H:%M:%S")


def _error(status: int, message: str, code: str = "internal", fix: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    return {"status": status, "message": message, "code": code, "fix": fix}


def _internal() -> Dict[str, Any]:
    return {"status": "failed", "error": _error(500, msg("回测内部错误，详情见服务端日志"))}


def _own_params(method) -> Dict[str, Any]:
    """What own Python gets: only the parameters that were asked for; the others keep the values it was written with."""
    return dict(method.definition["kwargs"])



#: In a kept result whose checks were not finished: {done, total}. It is taken out when the record is opened (RunTask.checks).
CHECKS_LEFT = "checks_left"


class _NotTheSame(RuntimeError):
    """The run made again has other numbers than then."""


def _left(checks: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """What a record says about checks that are not finished; {} when they are."""
    return {CHECKS_LEFT: {"done": checks["done"], "total": checks["total"]}} if checks and checks["state"] != "done" else {}


def as_stopped(state: Optional[run_checks.Checks], result: Dict[str, Any]) -> Dict[str, Any]:
    """The checks of a record as they stand if nothing more were done: a server that ends in the middle must not leave "running" behind."""
    if state is None or not state.later:
        return {}
    kept_state, state.state = state.state, "stopped"
    try:
        return state.parts()
    finally:
        state.state = kept_state


def _jumps(market: MarketData, start: str) -> List[str]:
    """The days on which unadjusted prices jump although nothing was won or lost: share events, and jumps nobody can explain. A day of which the
    owner said that the price really moved like that is none, whatever the prices are."""
    known = [action.ex_date for action in market.actions if action.share_ratio or action.rights_ratio]
    odd = [row for check in market.checks if check.id == "moves" and check.status in ("warn", "bad") for row in check.detail.get("days", ())]
    said = {row["date"] for row in odd if row["confirmed"]}
    return sorted(day for day in {*known, *(row["date"] for row in odd), *(market.coverage.suspected_corporate_actions or ())} - said if day >= start)


def refuse_jumps(market: MarketData) -> None:
    """A UserError when prices without dividends and splits jump (``coverage.suspected_corporate_actions``). Real prices are the way out only where the
    dividends are known: else that run would be refused as well."""
    jumps = market.coverage.suspected_corporate_actions
    if not jumps:
        return
    days = msg("、").join(jumps[:5])
    if (market.coverage.actions or {}).get("asked") is False:
        raise UserError(msg("不复权价格在 {dates} 有大幅跳空，而这只股票的分红和拆合股还没有问到，分不清是真实的涨跌还是除权，所以没有回测。请先在“看数据”里联网更新这只股票；"
                            "要是你查过、确定是真实的涨跌，也可以在那里确认。", dates=days), code="data")
    raise UserError(msg("不复权价格在 {dates} 有疑似除权或拆合股的跳空，回测会把它当成真实涨跌。请把价格改成“真实价格”。", dates=days), code="data",
                    fix={"label": msg("改用真实价格"), "set": {"adjust": "real"}})


def refuse_wrong_data(market: MarketData) -> None:
    """A UserError when a check found the bars wrong: no run on them."""
    wrong = [check.text for check in market.checks if check.status == "bad"]
    own = next((check.text for check in market.checks if check.id == "imported" and check.status == "bad"), None)
    if own:                                      # it ends with what he has to do; that another source differs is the same thing once more
        raise UserError(msg("{ticker} 的行情有问题，没有回测：{why}在“看数据”里打开这只股票就能选。", ticker=market.ticker, why=own), code="data")
    if wrong and market.coverage is not None and market.coverage.source == "import" and market.coverage.adjust in ("qfq", "hfq"):
        raise UserError(msg("导入的{ticker}复权价有问题，没有回测：{why}请重新导入完整的文件，或者把价格改成“真实价格”。", ticker=market.ticker, why="".join(wrong)),
                        code="data", fix={"label": msg("改用真实价格"), "set": {"adjust": "real"}})
    if wrong:
        raise UserError(msg("{ticker} 的行情有问题，没有回测：{why}请在“看数据”里更新这只股票，或者换一段日期。", ticker=market.ticker, why="".join(wrong)), code="data")


def demo_data(ticker: str, start: str, end: str, warmup: int, now=None) -> MarketData:
    """The invented bars of a demo ticker, described like loaded ones."""
    from backtesting.demo import DEMO_SOURCE, demo_market
    market = demo_market(ticker, start, end, warmup, now() if now is not None else None)
    days = market.raw.index
    before = simulation.rows_before(market, start)
    market.coverage = Coverage(
        ticker=ticker, adjust="real", source=DEMO_SOURCE, requested_start=start, requested_end=end, first=days[0].strftime("%Y-%m-%d"),
        last=days[-1].strftime("%Y-%m-%d"), rows=len(days), complete=True, offline=False, fetched_at=None,
        sha256=simulation.market_hash(market), warmup_bars=warmup, warmup_rows=before)
    return market


_CONTROL = re.compile(r"[\x00-\x1f\x7f\u2028\u2029]+")


def _one_line(text, limit: int) -> str:
    text = kept(text, _CONTROL.sub(" ", str(text)).strip())
    return text if len(text) <= limit else text[:limit - 1] + "…"


def reflection_payload(result: Dict[str, Any]) -> Dict[str, Any]:
    """What the reflector reads of a RunResult: a copy whose free text (names from the
    ledger, strategy names and parameters, symbols, caveat texts, the headline) is one
    line without control characters and of bounded length. Numbers are unchanged; the
    stored result is not touched. The reflector then shows every such text to the model
    only as {"untrusted_text": ...} (llm_reflector.prompt_sections)."""
    payload = copy.deepcopy(result)
    facts = payload.get("facts") or {}
    for key in ("name", "label", "index_name"):
        if isinstance(facts.get(key), str):
            facts[key] = _one_line(facts[key], 60)
    strategy = facts.get("strategy") if isinstance(facts.get("strategy"), dict) else {}
    for key in ("name", "id", "class"):
        if isinstance(strategy.get(key), str):
            strategy[key] = _one_line(strategy[key], 60)

    def clean(value):
        if isinstance(value, str):
            return _one_line(value, 60)
        if isinstance(value, dict):
            return {_one_line(k, 60): clean(v) for k, v in value.items()}
        if isinstance(value, list):
            return [clean(v) for v in value]
        return value

    if "params" in strategy:
        strategy["params"] = clean(strategy["params"])
    for caveat in payload.get("caveats") or []:
        if isinstance(caveat, dict) and isinstance(caveat.get("text"), str):
            caveat["text"] = _one_line(caveat["text"], 400)
    for trip in payload.get("round_trips") or []:
        if isinstance(trip, dict) and isinstance(trip.get("symbol"), str):
            trip["symbol"] = _one_line(trip["symbol"], 40)
    if isinstance(payload.get("headline_zh"), str):
        payload["headline_zh"] = _one_line(payload["headline_zh"], 600)
    return payload


def _default_history():
    from backtesting.history import open_history
    return open_history()          # demo mode: an empty store that creates nothing


def _default_reflector(use_llm: bool):
    from backtesting.reflection import BacktestReflector
    return BacktestReflector(use_llm=use_llm)
