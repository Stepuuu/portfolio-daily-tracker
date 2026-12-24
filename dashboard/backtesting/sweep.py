"""参数搜索: 一个预设方法 × 多组参数 × 多个标的, 带样本外检验.

每个标的的历史按交易日切成两段: 前一段 (训练期) 用来挑参数, 后一段 (样本外) 只用来检验.
挑选只看训练期的指标, 样本外的数字从不参与排序或挑选. 两段各自从全额本金、空仓开始,
每次都是 `BacktestService.execute` 的一次完整回测 (同样的撮合、费用、复权规则), 但不写入历史.

一个标的的所有回测用同一个预热长度 (各组参数里最长的那个), 所以每组参数的第一个可交易日相同;
"一直持有" 的对照因此也相同, 每个标的每一段只模拟一次 (Plan.holds).

训练期没有成交的组合排在最后, 不管用什么指标 (不交易的收益是 0, 不能赢过亏钱的组合). 一组都没有成交就挑不出参数:
结论是 unknown. 除此之外结论 (verdict) 只看样本外: 没有成交 -> no_trades, 没有可比的收益 -> unknown, 完整交易少于
FEW_TEST_TRADES 笔 -> few_trades (几笔交易的结果多半是运气, 不说跑赢也不说没跑赢), 之后才是 unstable / behind /
ahead. 挑选本身只靠训练期不到 FEW_TRAIN_TRADES 笔完整交易时, 结论里也会说明.

    plan_sweep(service, body) -> SweepPlan       同步检查请求, 不合理的请求抛 UserError
    SweepService(service).start(plan) -> RunTask 后台运行; 结果在 task.result, 只保留在内存里
"""
from __future__ import annotations

import itertools
import logging
import math
import threading
import time
from dataclasses import dataclass, replace
from datetime import datetime
from typing import Any, Dict, List, Literal, Optional, Tuple

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from backtesting.data.repository import BarsUnavailableError
from backtesting.engine import MarketDataUnavailableError, RunCancelled
from backtesting.service import (
    BacktestService, Plan, RunSpec, RunTask, TaskRegistry, UserError, new_run_id, validation_error,
)
from core.texts import msg

logger = logging.getLogger(__name__)

MAX_TICKERS = 6
MAX_COMBOS = 60
MAX_RUNS = 240                 # tickers × combinations × 2 parts
MIN_TRAIN_BARS = 120           # about half a year; the Sharpe ratio itself needs 60
MIN_TEST_BARS = 60
FEW_TEST_TRADES = 5            # fewer closed out-of-sample trades say nothing about the parameters
FEW_TRAIN_TRADES = 5           # and a pick that rests on fewer closed trades is picked by luck
METRICS = {"sharpe_ratio": msg("夏普比率"), "total_return": msg("总收益"), "calmar_ratio": msg("收益回撤比")}
# A one-time entry has nothing to repeat out of sample.
UNSUPPORTED_PRESETS = {"stop_target": msg("「止损止盈（持仓）」只买入一次，不适合做参数搜索；请在快速回测里使用")}


class SweepSpec(BaseModel):
    """POST /api/backtest/sweeps."""
    model_config = ConfigDict(extra="forbid")

    tickers: List[str] = Field(..., min_length=1, max_length=50)
    preset: str
    params: Dict[str, Any] = Field(default_factory=dict, description="所有组合共用的参数")
    grid: Dict[str, List[float]] = Field(default_factory=dict, description="要搜索的参数: 键 -> 候选值")
    period: Literal["1y", "3y", "5y", "custom"] = "5y"
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    train_ratio: float = Field(0.7, ge=0.5, le=0.9, allow_inf_nan=False)
    metric: Literal["sharpe_ratio", "total_return", "calmar_ratio"] = "sharpe_ratio"
    capital: Optional[float] = Field(None, gt=0, le=1e12, allow_inf_nan=False)
    slippage_pct: Optional[float] = Field(None, ge=0, lt=0.05, allow_inf_nan=False)


@dataclass
class SweepPlan:
    sweep_id: str
    spec: SweepSpec
    preset_name: str
    param_labels: Dict[str, str]
    combos: List[Dict[str, Any]]           # full parameter values of each combination
    skipped: int                           # combinations the preset refused
    plans: List[Tuple[str, Optional[str], List[Plan]]]      # (ticker, name, one plan per combination)

    @property
    def runs(self) -> int:
        return sum(1 + 2 * len(plans) for _, _, plans in self.plans)


def parse_sweep(body: Any) -> SweepSpec:
    if not isinstance(body, dict):
        raise UserError(msg("请求体必须是 JSON 对象"))
    try:
        return SweepSpec.model_validate(body)
    except ValidationError as exc:
        raise validation_error(exc) from None


def _number(value: float):
    return int(value) if float(value).is_integer() else float(value)


def plan_sweep(service: BacktestService, spec: SweepSpec) -> SweepPlan:
    if spec.preset in UNSUPPORTED_PRESETS:
        raise UserError(UNSUPPORTED_PRESETS[spec.preset])
    module = service.presets_loader()
    if module is None:
        raise UserError(msg("预设方法尚未安装"), 503)
    info = next((item for item in module.describe() if item["id"] == spec.preset), None)
    if info is None:
        raise UserError(msg("没有这个方法: {preset}", preset=spec.preset))
    known = {param["key"]: param for param in info["params"]}
    for key, values in spec.grid.items():
        if key not in known:
            raise UserError(msg("方法「{name}」没有参数 {key}", name=info['name'], key=key))
        if not values:
            raise UserError(msg("「{label}」至少要有一个候选值", label=known[key]['label']))
        if not all(math.isfinite(value) for value in values):
            raise UserError(msg("「{label}」的候选值必须是数字", label=known[key]['label']))

    keys = list(spec.grid)
    choices = [list(dict.fromkeys(_number(value) for value in spec.grid[key])) for key in keys]
    total = math.prod(len(values) for values in choices)
    if total > MAX_COMBOS:
        raise UserError(msg("一共 {total} 组参数，最多 {most} 组；请减少候选值", total=total, most=MAX_COMBOS))
    combos, skipped, refusal = [], 0, None
    for values in itertools.product(*choices):
        params = {**spec.params, **dict(zip(keys, values))}
        try:
            module.build(spec.preset, params)
        except ValueError as exc:
            skipped, refusal = skipped + 1, exc
            continue
        combos.append({key: params.get(key) if params.get(key) is not None else param["default"]
                       for key, param in known.items()})
    if not combos:
        raise UserError(str(refusal))

    texts = list(dict.fromkeys(text.strip() for text in spec.tickers if text.strip()))
    if not texts:
        raise UserError(msg("请至少填写一个标的"))
    if len(texts) > MAX_TICKERS:
        raise UserError(msg("一次最多比较 {most} 个标的，现在有 {count} 个", most=MAX_TICKERS, count=len(texts)))
    if len(texts) * len(combos) * 2 > MAX_RUNS:
        raise UserError(msg("{stocks} 个标的 × {sets} 组参数 × 两段 = {runs} 次回测，最多 {most} 次；请减少标的或候选值",
                            stocks=len(texts), sets=len(combos), runs=len(texts) * len(combos) * 2, most=MAX_RUNS))

    plans, seen = [], set()
    for text in texts:
        made = []
        for params in combos:
            try:
                made.append(service.plan(RunSpec(
                    ticker=text, preset=spec.preset, params=params, period=spec.period, start_date=spec.start_date,
                    end_date=spec.end_date, capital=spec.capital, slippage_pct=spec.slippage_pct,
                    benchmark="none", save=False)))
            except ValidationError as exc:
                raise validation_error(exc) from None
            except UserError as exc:
                raise UserError(msg("{ticker}：{message}", ticker=text, message=exc.message), exc.status, exc.errors) from None
        ticker = made[0].symbol.ticker
        if ticker in seen:
            continue
        seen.add(ticker)
        warmup = max(plan.warmup for plan in made)
        plans.append((ticker, made[0].name, [replace(plan, warmup=warmup) for plan in made]))
    return SweepPlan(new_run_id(), spec, info["name"], {key: param["label"] for key, param in known.items()},
                     combos, skipped, plans)


# ------------------------------------------------------------------ #
#  Results
# ------------------------------------------------------------------ #

def _figures(result: Dict[str, Any]) -> Dict[str, Any]:
    facts, metrics = result["facts"], result["metrics"]
    return {
        "total_return": facts["total_return"], "annualized_return": facts["annualized_return"],
        "max_drawdown": facts["max_drawdown"], "sharpe_ratio": metrics.get("sharpe_ratio"),
        "calmar_ratio": metrics.get("calmar_ratio"), "closed_trades": facts["closed_trades"],
        "fills": facts["fills"], "fees_total": facts["fees_total"],
    }


def _part(result: Dict[str, Any]) -> Dict[str, Any]:
    facts = result["facts"]
    return {"start": facts["first_date"], "end": facts["last_date"], "bars": facts["period"]["bars"],
            "hold_return": facts["same_stock_return"]}


def _ranked(rows: List[Dict[str, Any]], part: str, metric: str) -> List[int]:
    """Row indices, best first; an undefined figure ranks last. Ties keep the grid's order.

    In the training part a combination that never traded comes after all the others: its return of zero is no result,
    and it would otherwise be picked wherever the ones that did trade lost money."""
    def key(index):
        value = rows[index][part][metric]
        idle = part == "train" and not rows[index][part]["fills"]
        return (idle, value is None, -(value if value is not None else 0.0))
    return sorted(range(len(rows)), key=key)


def _percent(value: Optional[float]) -> str:
    return msg("不可用") if value is None else f"{value * 100:+.1f}%"


def verdict(best: Dict[str, Any], hold: Optional[float], rank: int, count: int) -> Dict[str, Any]:
    """What the out-of-sample part says about the parameters picked on the training part.

    {code, text, closed_trades}; the codes are in the order they are checked (see the module's docstring)."""
    test, train = best["test"], best.get("train")
    trades = test["closed_trades"]

    def says(code: str, text: str) -> Dict[str, Any]:
        return {"code": code, "text": text, "closed_trades": trades}

    if train is not None and not train["fills"]:
        return says("unknown", msg("训练期没有一组参数交易过，挑不出参数：排第一只是因为在搜索范围里列在最前，样本外的结果也说明不了它好不好。"))
    said = _out_of_sample(test, hold, rank, count, says)
    if train is not None and train["closed_trades"] < FEW_TRAIN_TRADES:
        said["text"] += msg("另外，它在训练期只完成 {trades} 笔交易（少于 {few} 笔），排到第一本身就可能是碰巧。",
                            trades=train["closed_trades"], few=FEW_TRAIN_TRADES)
    return said


def _out_of_sample(test: Dict[str, Any], hold: Optional[float], rank: int, count: int, says) -> Dict[str, Any]:
    trades = test["closed_trades"]
    if not test["fills"]:
        return says("no_trades", msg("样本外一次都没有交易，无法检验这组参数。"))
    if hold is None or test["total_return"] is None:
        return says("unknown", msg("样本外缺少可比较的收益，无法判断。"))
    compared = msg("样本外收益 {own}，同期一直持有 {hold}", own=_percent(test["total_return"]), hold=_percent(hold))
    if trades < FEW_TEST_TRADES:
        done = msg("样本外只完成 {trades} 笔交易（少于 {few} 笔）", trades=trades, few=FEW_TEST_TRADES) if trades \
            else msg("样本外买入后到最后还没有卖出，没有一笔完整交易")
        return says("few_trades", msg("{done}，结果多半是运气，说明不了这组参数好不好。{compared}。", done=done,
                                      compared=compared))
    if count >= 4 and rank > count / 2:
        return says("unstable", msg("{compared}；训练期第一的参数在样本外只排第 {rank}/{count}，很可能是碰巧挑中的。",
                                    compared=compared, rank=rank, count=count))
    if test["total_return"] <= hold:
        return says("behind", msg("{compared}，没有跑赢一直持有。", compared=compared))
    return says("ahead", msg("{compared}，跑赢了一直持有；这只是一段历史，不代表以后也会这样。", compared=compared))


def summarise(rows: List[Dict[str, Any]], train: Dict[str, Any], test: Dict[str, Any], metric: str) -> Dict[str, Any]:
    used = metric
    if all(row["train"][metric] is None for row in rows):
        used = "total_return"
    order = _ranked(rows, "train", used)
    test_rank = {index: place for place, index in enumerate(_ranked(rows, "test", used), 1)}
    ordered = [{**rows[index], "train_rank": place, "test_rank": test_rank[index]}
               for place, index in enumerate(order, 1)]
    best = ordered[0]
    return {"train": train, "test": test, "metric_used": used, "rows": ordered,
            "verdict": verdict(best, test["hold_return"], best["test_rank"], len(ordered))}


# ------------------------------------------------------------------ #
#  Running
# ------------------------------------------------------------------ #

class SweepService:
    """One sweep at a time: a sweep is up to a few hundred backtests in one thread."""

    def __init__(self, service: BacktestService, registry: Optional[TaskRegistry] = None):
        self.service = service
        self.registry = registry or TaskRegistry(max_finished=10, max_active=1)

    def start(self, plan: SweepPlan) -> RunTask:
        task = RunTask(plan.sweep_id, "sweep")
        try:
            self.registry.add(task)
        except UserError:
            raise UserError(msg("已有一个参数搜索在运行，请等它完成或取消后再试"), 429) from None
        threading.Thread(target=self._work, args=(task, plan), daemon=True, name=f"sweep-{plan.sweep_id}").start()
        return task

    def _work(self, task: RunTask, plan: SweepPlan) -> None:
        task.update(status="running", started_at=datetime.now().isoformat(timespec="seconds"))
        final: Dict[str, Any]
        try:
            final = {"result": self.execute(plan, task), "status": "completed", "stage": "done", "progress": 1.0}
        except RunCancelled:
            final = {"status": "cancelled"}
        except BaseException:              # logged, never echoed; the worker always ends in a final state
            logger.exception("[Backtest] sweep %s failed", plan.sweep_id)
            final = {"status": "failed", "error": {
                "status": 500, "message": msg("参数搜索内部错误，详情见服务端日志")}}
        task.update(**final, finished_at=datetime.now().isoformat(timespec="seconds"))
        task.done_event.set()
        self.registry.evict()

    def execute(self, plan: SweepPlan, task: RunTask) -> Dict[str, Any]:
        done, results = 0, []
        for ticker, name, plans in plan.plans:
            step = 1 + 2 * len(plans)

            def advance(count: int, ticker=ticker, done=done):
                task.update(stage="simulate", stage_detail=ticker, progress=(done + count) / plan.runs)

            advance(0)
            entry: Dict[str, Any] = {"ticker": ticker, "name": name, "currency": plans[0].symbol.currency, "error": None,
                                     "warmup": plans[0].warmup}
            try:
                entry.update(self._ticker(plan, plans, task, advance))
            except RunCancelled:
                raise
            except UserError as exc:
                entry["error"] = exc.message
            except (MarketDataUnavailableError, BarsUnavailableError) as exc:
                entry["error"] = msg("没有取到行情：{exc}", exc=exc)
            except Exception:              # one instrument's failure leaves the others' results
                logger.exception("[Backtest] sweep %s failed for %s", plan.sweep_id, ticker)
                entry["error"] = msg("回测内部错误，详情见服务端日志")
            results.append(entry)
            done += step
        spec = plan.spec
        return {
            "sweep_id": plan.sweep_id, "preset": spec.preset, "preset_name": plan.preset_name,
            "param_labels": plan.param_labels, "grid_keys": list(spec.grid), "metric": spec.metric,
            # As asked for, so that a page that opens the search can fill its form.
            "grid": {key: [_number(value) for value in values] for key, values in spec.grid.items()},
            "params": spec.params, "start_date": spec.start_date, "end_date": spec.end_date,
            "metric_label": METRICS[spec.metric], "train_ratio": spec.train_ratio, "period": spec.period,
            "capital": spec.capital, "combos": len(plan.combos), "skipped": plan.skipped, "demo": plans[0].demo, "tickers": results,
            "caveats": self._caveats(plan),
        }

    @staticmethod
    def _caveats(plan: SweepPlan) -> List[str]:
        notes = [msg("样本外只检验一次才有意义：看过结果再回头改参数，样本外也就变成了训练数据。"),
                 msg("结果已扣除佣金、税费和滑点；两段各自从全额本金、空仓开始。")]
        if len(plan.combos) > 1:
            notes.insert(0, msg("每个标的试了 {count} 组参数，试得越多，训练期第一名越可能只是运气，请以样本外为准。",
                                count=len(plan.combos)))
        if plan.skipped:
            notes.append(msg("有 {skipped} 组参数互相矛盾（例如买入线高于卖出线），已跳过。", skipped=plan.skipped))
        return notes

    def _run(self, plan: Plan, task: RunTask, start: str, end: str) -> Dict[str, Any]:
        if task.cancelled():
            raise RunCancelled("参数搜索已取消")
        child = RunTask(new_run_id())
        child.cancel_event = task.cancel_event
        result, _ = self.service.execute(
            replace(plan, run_id=child.id, start=start, end=end, requested_end=end, period_preset="custom"), child)
        time.sleep(0.005)                  # the other requests of this process get their turn
        return result

    def _ticker(self, plan: SweepPlan, plans: List[Plan], task: RunTask, advance) -> Dict[str, Any]:
        # The whole range once: downloads the bars both parts read, and gives the trading days to split.
        whole = self._run(plans[0], task, plans[0].start, plans[0].end)
        days = [row["date"] for row in whole["equity"]]
        cut = int(len(days) * plan.spec.train_ratio)
        if cut < MIN_TRAIN_BARS or len(days) - cut < MIN_TEST_BARS:
            raise UserError(msg("只有 {days} 个交易日，切开后训练期 {train} 天、样本外 {test} 天；至少需要 {train_least} 天和 "
                                "{test_least} 天，请选更长的区间", days=len(days), train=cut, test=len(days) - cut,
                                train_least=MIN_TRAIN_BARS, test_least=MIN_TEST_BARS))
        if whole["facts"]["same_stock_return"] is None and not whole["facts"]["fills"]:
            # Usually one lot costs more than the capital: every combination would show 0%.
            raise UserError(whole["facts"]["same_stock_reason"] + msg("请调大本金后再试。"))
        advance(1)
        rows, train, test = [], None, None
        holds: Dict[str, Dict[str, Any]] = {}          # 一直持有, simulated once per part
        plans = [replace(item, holds=holds) for item in plans]
        for index, (params, item) in enumerate(zip(plan.combos, plans)):
            first = self._run(item, task, days[0], days[cut - 1])
            second = self._run(item, task, days[cut], days[-1])
            train, test = train or _part(first), test or _part(second)
            rows.append({"params": params, "train": _figures(first), "test": _figures(second)})
            advance(1 + 2 * (index + 1))
        return summarise(rows, train, test, plan.spec.metric)
