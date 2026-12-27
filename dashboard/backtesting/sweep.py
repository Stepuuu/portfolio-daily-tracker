"""Searches: one method with many settings, or one method on many stocks, with a check on data that was not used to choose.

    plan_sweep(service, parse_sweep(body)) -> SweepPlan     everything is looked at first; what makes no sense raises UserError
    SweepService(service).start(plan) -> RunTask            runs in the background; task.result is kept in memory only

The method is anything a run takes: a preset, a strategy of the library, a rule or code that is not saved. ``grid`` names its parameters by the
keys of Param (for a rule the place of the number, '/entry/right/period') with the values to try.

With a grid (several settings, a few stocks). The sessions of each stock are cut in two: settings are chosen on the first part (training) and only
looked at on the second (test). Both parts begin with all the money and no shares, every run is the same simulation a normal run makes
(service.simulate: same fills, costs, taxes, dividends) and is worked out again by the second program (referee), and all settings of a stock share
the longest warm-up, so their first day is the same; where there are no prices from before the start they all begin on the day that the slowest
one needs, and the answer says so (sweep_stock.py). sweep_stats.py says what the best one is worth: "ahead" only when its daily returns
beat holding the same average amount of the stock by more than the luck of so many tries explains, tries of earlier days included, and when
nothing else speaks against it that keeps a run from being called ahead (analyzer/ahead.py).
``walk_forward`` is the other way to look at it: chosen again every half year on the two years before, and the parts used joined to one line.

Without a grid (one setting, many stocks). Nothing is chosen, so nothing is cut: each stock has one run over the whole period
(``tickers[].whole``) beside holding and beside the same exposure.

The best setting of a stock is run once more over the whole period with every check a normal run has; when one of them says that the result cannot be
used, the verdict says so too. ``best_run`` names that run, it can be opened like any other.

Every combination is written down as a try (history.note_attempts), and the last searches are kept with their results (history/sweeps.py): opened
again they say when they were made, and whether the program or the stored prices are others now."""
from __future__ import annotations

import dataclasses
import itertools
import logging
import math
import threading
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Dict, List, Literal, Mapping, Optional, Union

from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictStr, ValidationError

from backtesting.analyzer.sweep_stats import (  # noqa: F401  (the names stay importable from here)
    FEW_TEST_TRADES, FEW_TRAIN_TRADES, _out_of_sample, _ranked, summarise, verdict,
)
from backtesting import data_since, storage
from backtesting.contracts import StrategyError
from backtesting.data.repository import BarsUnavailableError
from backtesting.engine import ENGINE_VERSION, MarketDataUnavailableError, RunCancelled
from backtesting.history import sweeps as kept_sweeps
from backtesting.run_costs import loaded_before, model_of
from backtesting.run_plan import account_key, setting_key
from backtesting.run_settings import PERIOD_TEXT
from backtesting.service import BacktestService, Plan, RunSpec, RunTask, TaskRegistry, UserError, new_run_id, validation_error
from backtesting.sweep_runs import Runners
from backtesting.sweep_stock import Stock, bad_check
from core.texts import msg

logger = logging.getLogger(__name__)

MAX_TICKERS = 6                # with several settings
MAX_STOCKS = 30                # with one
MAX_COMBOS = 60
MAX_RUNS = 240                 # tickers × combinations × 2 parts
METRICS = {"sharpe_ratio": msg("夏普比率"), "total_return": msg("总收益"), "calmar_ratio": msg("收益回撤比")}


Value = Union[StrictBool, StrictStr, float]


class SweepSpec(BaseModel):
    """POST /api/backtest/sweeps: SweepBody3 of the pages contract."""
    model_config = ConfigDict(extra="forbid")

    tickers: List[str] = Field(..., min_length=1, max_length=50)
    preset: Optional[str] = None
    strategy: Optional[str] = None
    code: Optional[str] = Field(None, max_length=400_000)
    rule: Optional[Dict[str, Any]] = None
    file_id: Optional[str] = Field(None, max_length=200)
    params: Dict[str, Any] = Field(default_factory=dict, description="所有组合共用的参数")
    grid: Dict[str, List[Value]] = Field(default_factory=dict, description="要搜索的参数: 键 -> 候选值; 空: 一种设置在很多股票上试")
    period: Literal["1y", "3y", "5y", "10y", "custom"] = "5y"
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    train_ratio: float = Field(0.7, ge=0.5, le=0.9, allow_inf_nan=False)
    metric: Literal["sharpe_ratio", "total_return", "calmar_ratio"] = "sharpe_ratio"
    capital: Optional[float] = Field(None, gt=0, le=1e12, allow_inf_nan=False)
    slippage_pct: Optional[float] = Field(None, ge=0, lt=0.05, allow_inf_nan=False)
    # Checked by RunSpec, whose fields they are.
    cost_model: Any = None
    cost_times: Any = None
    adjust: Optional[str] = None
    dividend_tax: Any = None
    reinvest_dividends: Optional[bool] = None
    rights: Any = None
    cash_rate: Any = None
    commission_rate: Any = None
    commission_buy: Any = None
    commission_sell: Any = None
    min_commission: Any = None
    lot_size: Any = None

    @property
    def one_setting(self) -> bool:
        return not self.grid


_ACCOUNT = ("capital", "slippage_pct", "cost_model", "cost_times", "adjust", "dividend_tax", "reinvest_dividends", "rights", "cash_rate",
            "commission_rate", "commission_buy", "commission_sell", "min_commission", "lot_size")


@dataclass
class SweepPlan:
    sweep_id: str
    spec: SweepSpec
    name: str                                  # of the method
    params: List[Dict[str, Any]]               # its Param rows
    combos: List[Dict[str, Any]]               # full parameter values of each combination
    skipped: int                               # combinations the method refused
    methods: List[Any]                         # run_method.Method of each combination
    asked: List[Dict[str, Any]]                # the ``params`` of a request that makes each combination
    plans: List[Plan]                          # one per stock, with the first combination

    @property
    def runs(self) -> int:
        """Per stock: the one setting on the whole range, or every setting on both parts. Holding, which all are compared with, is not counted."""
        return len(self.plans) * (1 if self.spec.one_setting else 2 * len(self.combos))


def parse_sweep(body: Any) -> SweepSpec:
    if not isinstance(body, dict):
        raise UserError(msg("请求体必须是 JSON 对象"))
    try:
        return SweepSpec.model_validate(body)
    except ValidationError as exc:
        raise validation_error(exc) from None


def _number(value: Any) -> Any:
    return int(value) if isinstance(value, float) and value.is_integer() else value


def _bad_grid(message: str) -> UserError:
    return UserError(message, errors=[{"field": "grid", "message": message}])


def _choices(name: str, params: Mapping[str, Mapping[str, Any]], grid: Mapping[str, List[Any]]) -> Dict[str, List[Any]]:
    """The values to try of every parameter in the grid, each once; UserError for one the method does not have or that cannot be a value of it."""
    out = {}
    for key, values in grid.items():
        param = params.get(key)
        if param is None:
            raise _bad_grid(msg("方法「{name}」没有参数 {key}", name=name, key=key))
        label, kind, listed = param["label"], param.get("type") or "number", param.get("choices")
        if not values:
            raise _bad_grid(msg("「{label}」至少要有一个候选值", label=label))
        for value in values:
            if listed:
                if value not in [choice["value"] for choice in listed]:
                    raise _bad_grid(msg("「{label}」没有 {value} 这一项", label=label, value=value))
            elif kind == "boolean":
                if not isinstance(value, bool):
                    raise _bad_grid(msg("「{label}」的候选值只能是“是”和“否”", label=label))
            elif kind == "date":
                raise _bad_grid(msg("「{label}」是日期，不能用来找参数", label=label))
            elif isinstance(value, (bool, str)) or not math.isfinite(value):
                raise _bad_grid(msg("「{label}」的候选值必须是数字", label=label))
        out[key] = list(dict.fromkeys(_number(value) for value in values))
    return out


def plan_sweep(service: BacktestService, spec: SweepSpec) -> SweepPlan:
    what = {"preset": spec.preset, "strategy": spec.strategy, "code": spec.code, "rule": spec.rule, "file_id": spec.file_id}
    base = service.method(**what)                                # with its own numbers: what is wrong with the method itself is said first
    if base.problem is not None:
        raise UserError(base.problem["message"], errors=[{"field": "code" if spec.code else "strategy", "message": base.problem["message"]}],
                        problem=base.problem, code="strategy")
    params = {param["key"]: param for param in base.form}
    name = base.info["name"]
    choices = _choices(name, params, spec.grid)
    if not spec.one_setting and (base.single or spec.preset == "stop_target"):
        raise UserError(msg("「{name}」只买一次，没有东西可找；请到“测策略”里用。", name=name))
    total = math.prod(len(values) for values in choices.values())
    if total > MAX_COMBOS:
        raise UserError(msg("一共 {total} 组参数，最多 {most} 组；请减少候选值", total=total, most=MAX_COMBOS))
    combos, methods, given_params, skipped, refusal = [], [], [], 0, None
    for values in itertools.product(*choices.values()):
        asked = {**spec.params, **dict(zip(choices, values))}
        try:
            method = service.method(**what, params=asked)
        except UserError as exc:
            if exc.status != 422:
                raise
            skipped, refusal = skipped + 1, exc
            continue
        given_params.append(asked)
        methods.append(method)
        combos.append({key: method.values.get(key, param.get("default")) for key, param in params.items()})
    if not methods:
        raise refusal

    texts = list(dict.fromkeys(text.strip() for text in spec.tickers if text.strip()))
    if not texts:
        raise UserError(msg("请至少选一只股票"))
    most = MAX_STOCKS if spec.one_setting else MAX_TICKERS
    if len(texts) > most:
        raise UserError(msg("一次最多比较 {most} 只股票，现在有 {count} 只", most=most, count=len(texts)))
    if not spec.one_setting and len(texts) * len(combos) * 2 > MAX_RUNS:
        raise UserError(msg("{stocks} 只股票 × {sets} 组参数 × 两段 = {runs} 次回测，最多 {most} 次；请减少股票或候选值",
                            stocks=len(texts), sets=len(combos), runs=len(texts) * len(combos) * 2, most=MAX_RUNS))

    warmup = max(method.warmup for method in methods)            # one length for all: their first day is the same
    given = {key: value for key in _ACCOUNT if (value := getattr(spec, key)) is not None}
    plans: Dict[str, Plan] = {}
    for text in texts:
        try:
            plan = service.plan(RunSpec(
                ticker=text, **what, params=given_params[0], period=spec.period, start_date=spec.start_date, end_date=spec.end_date, benchmark="none",
                save=False, **given))
        except ValidationError as exc:
            raise validation_error(exc) from None
        except UserError as exc:
            raise UserError(msg("{ticker}：{message}", ticker=text, message=exc.message), exc.status, exc.errors) from None
        plans.setdefault(plan.symbol.ticker, dataclasses.replace(plan, warmup=loaded_before(warmup, plan.broker)))
    return SweepPlan(new_run_id(), spec, name, list(base.form), combos, skipped, methods, given_params, list(plans.values()))


# ------------------------------------------------------------------ #
#  Running
# ------------------------------------------------------------------ #

class SweepService:
    """One search at a time: it is up to a few hundred runs."""

    def __init__(self, service: BacktestService, registry: Optional[TaskRegistry] = None, processes: Optional[int] = None):
        self.service = service
        self.registry = registry or TaskRegistry(max_finished=10, max_active=1)
        self.processes = processes                 # None: as the machine allows
        self._changed: Dict[str, Any] = {}         # sweep_id -> (signature of the stored bars, the stocks whose bars are others now)
        self._made: Dict[str, Any] = {}            # sweep_id -> with which costs and on which bars, of those that could not be kept yet

    def start(self, plan: SweepPlan) -> RunTask:
        task = RunTask(plan.sweep_id, "sweep", plan.spec.model_dump(mode="json", exclude_unset=True))
        task.plan = plan
        try:
            self.registry.add(task)
        except UserError:
            raise UserError(msg("已经有一次找参数在运行，请等它完成，或先取消它"), 429) from None
        threading.Thread(target=self._work, args=(task, plan), daemon=True, name=f"sweep-{plan.sweep_id}").start()
        return task

    def stop(self) -> None:
        """The application ends."""
        for task in self.registry.values():
            task.cancel_event.set()

    # -- what is kept ------------------------------------------------------- #

    def listed(self) -> Dict[str, Any]:
        """SweepList of the pages contract: what is going on now and the kept ones, newest first."""
        kept = [{**item, "kept": not storage.demo_mode()} for item in kept_sweeps.items()]
        known = {item["sweep_id"] for item in kept}
        here = [{**self._item(task), "kept": False} for task in reversed(self.registry.values())
                if task.id not in known and task.status in ("queued", "running", "completed")]
        return {"kept": not storage.demo_mode(), "items": (here + kept)[:kept_sweeps.KEPT]}

    def _item(self, task: RunTask, result: Optional[Mapping[str, Any]] = None) -> Dict[str, Any]:
        plan, spec, result = task.plan, task.plan.spec, result or task.result
        names = {row["ticker"]: row["name"] for row in result["tickers"]} if result else {}
        stocks = [{"ticker": item.symbol.ticker, "name": names.get(item.symbol.ticker) or item.known_name} for item in plan.plans]
        first = stocks[0]["name"] or stocks[0]["ticker"].split(":", 1)[1]
        period = msg("{start} 到 {end}", start=plan.plans[0].start, end=plan.plans[0].end) if spec.period == "custom" else PERIOD_TEXT[spec.period]
        who = first if len(stocks) == 1 else msg("{name} 等 {count} 只", name=first, count=len(stocks))
        return {"sweep_id": task.id, "created_at": task.created_at, "status": "completed" if result else task.status, "kind": "stocks" if spec.one_setting else "settings",
                "title": msg(" · ").join([who, plan.name, period]), "method": plan.name, "tickers": stocks, "combos": len(plan.combos), "preset": spec.preset,
                "strategy": spec.strategy, "period": spec.period, "start_date": spec.start_date, "end_date": spec.end_date,
                "text": _in_short(result) if result else None}

    def _keep(self, task: RunTask, result: Mapping[str, Any], made: Mapping[str, Any]) -> Optional[str]:
        """Write a finished search down. Why that did not work, a sentence for the page; None: it is kept. The search itself is done and stays
        readable until the program ends."""
        plan = task.plan
        try:
            settings = [setting_key(dataclasses.replace(plan.plans[0], method=method)) for method in plan.methods]
            kept_sweeps.keep(task.id, task.created_at, item=self._item(task, result), result=result, request=task.request,
                             made={"settings": settings, "combos": plan.combos, "tickers": made})
        except Exception as exc:
            logger.warning("[Backtest] search %s could not be kept", task.id, exc_info=True)
            why = storage.why_not_written(exc)
            return msg("这次找参数没有存下来：{why}。程序重启后就没有了。", why=why) if why else \
                msg("这次找参数没有存下来，原因写进了服务的日志。程序重启后就没有了。")
        return None

    def save(self, sweep_id: str) -> Optional[Dict[str, Any]]:
        """Keep a search once more that could not be kept when it was done: its snapshot (``opened``); None when there is no such search."""
        task = self.registry.get(sweep_id)
        if task is not None and task.status != "completed":
            raise UserError(msg("这次找参数还没有做完，做完以后才能保存"), 409)
        if task is not None and storage.demo_mode():
            raise UserError(msg("演示模式不保存。"), 403)
        if task is not None and task.save_note is not None:
            task.update(save_note=self._keep(task, task.result, self._made.get(sweep_id) or {}))
            if task.save_note is not None:
                raise UserError(task.save_note, 507)
            self._made.pop(sweep_id, None)
        return self.opened(sweep_id)

    def opened(self, sweep_id: str) -> Optional[Dict[str, Any]]:
        """The snapshot of GET /sweeps/{id} with SweepKept of the pages contract: of a search of this process, or of a kept one; None: there is no
        such search."""
        task, kept = self.registry.get(sweep_id), None
        if task is None or task.status == "completed":
            kept = kept_sweeps.read(sweep_id)
        if task is None:
            if kept is None:
                return None
            task = RunTask(sweep_id, "sweep", kept["request"])
            task.created_at = kept["created_at"]
            task.update(status="completed", stage="done", progress=1.0, result=kept["result"], finished_at=kept["created_at"])
        return {**task.snapshot(), "can_save": task.save_note is not None, **(
            self._since(sweep_id, kept) if kept is not None else {"made_at": None, "note": None, "engine_version": None, "data_changed": None})}

    def _since(self, sweep_id: str, kept: Mapping[str, Any]) -> Dict[str, Any]:
        """What is no longer as it was when the search was made. The stored prices are looked at again only when something was written into them."""
        seen, stocks = data_since.signature(), kept["made"]["tickers"]
        known = self._changed.get(sweep_id)
        if known is None or known[0] != seen:
            now = self.service._now_fn()
            known = self._changed[sweep_id] = (seen, [ticker for ticker, was in stocks.items() if not data_since.still(ticker, was, now)])
        names = {row["ticker"]: row["name"] or row["ticker"].split(":", 1)[1] for row in kept["result"]["tickers"]}
        notes = [msg("{names} 的行情后来更新过，现在重新找一次，数字会和这里不一样。", names=msg("、").join(names.get(ticker, ticker) for ticker in known[1]))] if known[1] else []
        if kept["engine_version"] != ENGINE_VERSION:
            notes.append(msg("这是旧版程序（{version}）做的，现在重新找一次，数字可能不一样。", version=kept["engine_version"]))
        return {"made_at": kept["created_at"], "engine_version": kept["engine_version"], "note": msg("").join(notes) if notes else None,
                "data_changed": {"tickers": known[1]} if known[1] else None}

    def forget(self, sweep_id: str) -> bool:
        """Whether there was such a search; one that is going on is not forgotten but refused."""
        task = self.registry.get(sweep_id)
        if task is not None and not task.finished:
            raise UserError(msg("这次找参数还没有做完，先取消它"), 409)
        self._changed.pop(sweep_id, None)
        self._made.pop(sweep_id, None)
        return any([self.registry.remove(sweep_id), kept_sweeps.forget(sweep_id)])

    def _work(self, task: RunTask, plan: SweepPlan) -> None:
        task.update(status="running", started_at=datetime.now().isoformat(timespec="seconds"))
        final: Dict[str, Any]
        made: Dict[str, Any] = {}
        try:
            result = self.execute(plan, task, made)
            note = self._keep(task, result, made)          # before it is told to be done: the page asks no more then
            if note is not None:
                self._made[task.id] = made
            final = {"result": result, "save_note": note, "status": "completed", "stage": "done", "progress": 1.0}
        except RunCancelled:
            final = {"status": "cancelled"}
        except BaseException:              # logged, never echoed; the worker always ends in a final state
            logger.exception("[Backtest] sweep %s failed", plan.sweep_id)
            final = {"status": "failed", "error": {
                "status": 500, "message": msg("找参数时程序出错了，详情见服务端日志")}}
        task.update(**final, finished_at=datetime.now().isoformat(timespec="seconds"))
        task.done_event.set()
        self.registry.evict()
        self._made = {key: value for key, value in self._made.items() if self.registry.get(key) is not None}

    def execute(self, plan: SweepPlan, task: RunTask, made: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """The answer. ``made`` gets, per stock, with which costs and on which bars its runs were made."""
        each, results, checked = plan.runs // len(plan.plans), [], {}
        with Runners(self.processes) as runners:
            for number, item in enumerate(plan.plans):
                ticker = item.symbol.ticker
                counted = [0]

                def advance(count: int = 1, ticker=ticker, number=number, counted=counted):
                    if task.cancelled():
                        raise RunCancelled("参数搜索已取消")
                    counted[0] = min(counted[0] + count, each)              # a second round with more history is not counted twice
                    task.update(stage="simulate", stage_detail=ticker, progress=min((number * each + counted[0]) / plan.runs, 1.0))

                task.update(subject=item.known_name or ticker.split(":", 1)[1])
                advance(0)
                entry: Dict[str, Any] = {"ticker": ticker, "name": item.known_name, "currency": item.symbol.currency, "error": None, "warmup": item.warmup}
                try:
                    stock = Stock(self.service, plan, item, task, runners, advance, checked)
                    if made is not None:
                        made[ticker] = {"account": account_key(item), **(stock.bars or {})}
                    entry.update(stock.result())
                except RunCancelled:
                    raise
                except UserError as exc:
                    entry.update(error=exc.message, note=getattr(exc, "note", None), fix=exc.fix, capital=item.capital)
                except (MarketDataUnavailableError, BarsUnavailableError) as exc:
                    entry["error"] = msg("没有取到行情：{exc}", exc=item.said(str(exc)))
                except StrategyError as exc:
                    entry["error"] = exc.problem["message"]
                except Exception:              # one instrument's failure leaves the others' results
                    logger.exception("[Backtest] sweep %s failed for %s", plan.sweep_id, ticker)
                    entry["error"] = msg("回测内部错误，详情见服务端日志")
                entry["name"] = item.known_name                                # the download may have brought it
                results.append(entry)
        return self._answer(plan, results)

    def _answer(self, plan: SweepPlan, results: List[Dict[str, Any]]) -> Dict[str, Any]:
        spec = plan.spec
        return {
            "sweep_id": plan.sweep_id, "kind": "stocks" if spec.one_setting else "settings", "preset": spec.preset, "strategy": spec.strategy, "preset_name": plan.name,
            "param_labels": {param["key"]: param["label"] for param in plan.params}, "grid_keys": list(spec.grid), "metric": spec.metric,
            # As asked for, so that a page that opens the search can fill its form.
            "grid": {key: [_number(value) for value in values] for key, values in spec.grid.items()},
            "params": spec.params, "start_date": spec.start_date, "end_date": spec.end_date,
            "metric_label": METRICS[spec.metric], "train_ratio": spec.train_ratio, "period": spec.period, "adjust": plan.plans[0].adjust,
            "capital": spec.capital, **model_of(plan.plans[0].broker), "combos": len(plan.combos), "skipped": plan.skipped, "demo": plan.plans[0].demo, "tickers": results,
            "summary": _summary(results) if spec.one_setting else None, "caveats": [*_remarks(results), *_caveats(plan, results)],
        }


#: What a verdict comes to, for a list of searches.
IN_SHORT = {
    "ahead": msg("比同样仓位的持有更好"), "behind": msg("没有跑赢同样仓位的持有"), "no_evidence": msg("没有证据说明它更好"), "unstable": msg("样本外不稳定"),
    "few_trades": msg("交易太少，看不出好坏"), "no_trades": msg("没有交易"), "unknown": msg("没有结论"),
}


def _in_short(result: Mapping[str, Any]) -> Optional[str]:
    """The verdict in a few words: of the one stock, or on how many of several something speaks for the method."""
    if result["summary"]:
        return result["summary"]
    known = [row["verdict"]["code"] for row in result["tickers"] if row["error"] is None]
    if not known:
        return result["tickers"][0]["error"]
    return IN_SHORT[known[0]] if len(result["tickers"]) == 1 else \
        msg("{count} 只里 {ahead} 只有证据说明它更好", count=len(result["tickers"]), ahead=known.count("ahead"))


def _remarks(results: List[Dict[str, Any]]) -> List[str]:
    """What makes the figures of the stocks others than they seem, each sentence once."""
    return list(dict.fromkeys(note for row in results for note in row.get("notes") or ()))


def _summary(results: List[Dict[str, Any]]) -> str:
    if any(bad_check(row.get("best_run")) is not None for row in results):
        return msg("这个策略没有通过检查，下面的数字都不能用。")
    known = [row for row in results if row["error"] is None and row["whole"]["fills"]]
    if not known:
        return msg("没有一只股票有可以比较的结果。")
    better = lambda name: sum(row["whole"][name] is not None and row["whole"]["total_return"] > row["whole"][name] for row in known)       # noqa: E731
    same, hold = better("same_exposure_return"), better("hold_return")
    said = msg("{count} 只股票里，没有一只跑赢同样仓位的持有，也没有一只跑赢一直持有。", count=len(known)) if not same and not hold and len(known) > 1 else \
        msg("{count} 只股票里，{same} 只跑赢同样仓位的持有，{hold} 只跑赢一直持有。", count=len(known), same=same, hold=hold)
    # Interest that no method earned, orders that the exchange would not have taken: that comes first, as in the verdict of a run.
    return msg("").join([*_remarks(results), said])


def _caveats(plan: SweepPlan, results: List[Dict[str, Any]]) -> List[str]:
    model = plan.plans[0].broker.get("cost_model")
    if plan.spec.one_setting:
        notes = [msg("总有几只股票碰巧好看：看整体，不要只看最好的那一只。"),
                 msg("“同样仓位”是每天都拿着这只股票，拿的比例和这个方法平均的仓位一样，不买不卖，也不算费用。"),
                 {"size": msg("结果已扣除佣金、税费、点差和冲击。"), "none": msg("结果已扣除佣金和税费。")}.get(model, msg("结果已扣除佣金、税费和滑点。"))]
        if any(row.get("best_run") for row in results):
            notes.append(msg("有没有用到后来的行情，只在第一只有成交的股票上检查过。"))
    else:
        notes = [msg("样本外只检验一次才有意义：看过结果再回头改参数，样本外也就变成了训练数据。"),
                 {"size": msg("结果已扣除佣金、税费、点差和冲击；两段各自从全额本金、空仓开始。"),
                  "none": msg("结果已扣除佣金和税费；两段各自从全额本金、空仓开始。")}.get(model, msg("结果已扣除佣金、税费和滑点；两段各自从全额本金、空仓开始。"))]
        if len(plan.combos) > 1:
            notes.insert(0, msg("每只股票试了 {count} 组参数，试得越多，训练期第一名越可能只是运气，请以样本外为准。", count=len(plan.combos)))

    if plan.skipped:
        notes.append(msg("有 {skipped} 组参数互相矛盾（例如买入线高于卖出线），已跳过。", skipped=plan.skipped))
    wrong = sum(row.get("books_wrong", 0) for row in results)
    if wrong:
        notes.append(msg("有 {count} 次模拟的账和另一套程序算得不一样，已经从结果里去掉；原因写进了服务端日志。", count=wrong))
    return [*plan.methods[0].twice, *notes]
