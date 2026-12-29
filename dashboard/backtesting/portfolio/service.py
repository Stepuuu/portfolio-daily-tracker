"""Runs of several stocks in one account: every route under /api/backtest/portfolios goes through here.

    portfolios = PortfolioService(runs)              ``runs``: the BacktestService, whose registry both kinds share: four runs at a time in all
    plan = portfolios.plan(spec)                     spec.PortfolioSpec -> plan.PortfolioPlan; UserError on bad input
    portfolios.preflight(plan)                       what can be said before; reads only what is stored
    portfolios.start(plan) -> PortfolioTask          in a thread of its own; ``snapshot()`` tells how far it is
    portfolios.opened(run_id), listed(), cancel(run_id), forget(run_id), now(run_id, held, money)

A run: the prices of one stock after the other, the account of the method, the line 买入后不动, the second program on both, the comparison and the
verdict. All of it is done before ``completed``; nothing is checked later. Finished runs are kept (store.py), failed and stopped ones until the
program ends. A stop takes effect at once: the run is ``cancelled``, and the thread, which may be in the middle of a download, ends by itself.

现在该拿什么 (now.py) is asked with somebody's shares. They are used for the one answer: no task, no file and no log line has them."""
from __future__ import annotations

import logging
import threading
from decimal import Decimal
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence, Tuple

from backtesting import simulation, storage, summary
from backtesting.analyzer import robust
from backtesting.broker.cash_rates import cash_rate
from backtesting.broker.ledger import BooksDoNotBalance
from backtesting.contracts import ActionsUnavailable, MarketData
from backtesting.data.repository import BarsUnavailableError
from backtesting.data.symbols import resolve
from backtesting.engine import MarketDataUnavailableError, RunCancelled
from backtesting.history.attempts import Tried, list_attempt, note_attempts, tried_lists
from backtesting.index_line import IndexLine
from backtesting.portfolio import compare, engine, page, referee, store, trust
from backtesting.portfolio import now as today
from backtesting.portfolio.calendar import account_days, base_day, decision_days, next_decision, open_after
from backtesting.portfolio.contracts import Evening, Holding, PortfolioRecord
from backtesting.portfolio.plan import PortfolioPlan, capital_for, dearest_lots, look, plan_of
from backtesting.portfolio.rates import RateMissing, Rates, load as load_rates
from backtesting.portfolio.spec import PortfolioSpec
from backtesting.run_plan import display_names
from backtesting.run_spec import UserError
from backtesting.run_task import PORTFOLIO, RunTask, now_text
from core.texts import msg, swapped

logger = logging.getLogger(__name__)


def not_found() -> UserError:
    return UserError(msg("没有找到这次结果。只留最近 {count} 次，再早的请重新测一次。", count=store.KEPT), 404)


class _Refused(Exception):
    """A run that cannot go on, with the stocks it is because of: the page offers to take them off."""

    def __init__(self, message: str, code: str, tickers: Sequence[str] = (), status: int = 422) -> None:
        super().__init__(message)
        self.error = {"status": status, "message": message, "code": code, "tickers": list(tickers), "fix": None}


class PortfolioTask(RunTask):
    """A run in the registry of the backtester. ``snapshot`` is the PortfolioSnapshot of the pages contract."""

    def __init__(self, plan: PortfolioPlan) -> None:
        super().__init__(plan.run_id, PORTFOLIO, plan.asked)
        self.title, self.about = page.title_of(plan), page.about_of(plan)
        self.doing: str = msg("正在排队")
        self.counted: Optional[Dict[str, int]] = None
        self.made: Optional[Dict[str, Any]] = None       # what 现在该拿什么 needs (now.made_of)

    def at(self, doing: str, done: Optional[int] = None, total: Optional[int] = None) -> None:
        with self.lock:
            self.doing, self.counted = doing, None if total is None else {"done": done or 0, "total": total}

    def _snapshot(self, with_result: bool) -> Dict[str, Any]:
        return {"id": self.id, "title": self.title, "status": self.status, "stage_text": None if self.finished else self.doing,
                "progress": None if self.finished else self.counted, "error": self.error, "request": self.request, "result": self.result if with_result else None}

    def item(self) -> Dict[str, Any]:
        """Its row in the list."""
        with self.lock:
            return _item(self, self.status, self.result)


def _item(task: PortfolioTask, status: str, result: Optional[Mapping[str, Any]]) -> Dict[str, Any]:
    return {"id": task.id, "created_at": task.created_at, "status": status, "title": task.title, "about": task.about,
            "total_return": result["core"]["strategy"]["total_return"] if result else None, "verdict": result["trust"]["verdict"] if result else None}


class PortfolioService:
    def __init__(self, runs) -> None:
        self.runs = runs

    # ------------------------------------------------------------ #
    #  Asking, starting, stopping
    # ------------------------------------------------------------ #

    def plan(self, spec: PortfolioSpec) -> PortfolioPlan:
        return plan_of(self.runs, spec)

    def preflight(self, plan: PortfolioPlan) -> Dict[str, Any]:
        return look(plan, self.runs._now_fn())

    def start(self, plan: PortfolioPlan) -> PortfolioTask:
        task = self.runs.registry.add(PortfolioTask(plan))
        try:
            threading.Thread(target=self._work, args=(task, plan), daemon=True, name=f"portfolio-{plan.run_id}").start()
        except RuntimeError:                     # no thread for it: failed, never left "queued"
            busy = msg("服务器暂时不能开始新的回测，请稍后再试")
            self._end(task, status="failed", error=_Refused(busy, "internal", status=503).error)
            raise UserError(busy, 503) from None
        return task

    def task(self, run_id: str) -> Optional[PortfolioTask]:
        return self.runs.registry.get(run_id, portfolio=True)

    def cancel(self, run_id: str) -> Dict[str, Any]:
        """The snapshot after it. A run that is over is not changed."""
        task = self.task(run_id)
        if task is None:
            raise not_found()
        with task.lock:
            if task.finished:
                raise UserError({"completed": msg("回测已经完成，不能再取消"), "failed": msg("回测已经失败，不能再取消"),
                                 "cancelled": msg("回测已经取消，不能再取消")}[task.status], 409)
            task.cancel_event.set()
            self._end(task, status="cancelled")
            return task.snapshot(with_result=False)

    def _end(self, task: PortfolioTask, **final: Any) -> bool:
        """The last state of a run; False when it has one already: a stop came first."""
        with task.lock:
            if task.finished:
                return False
            task.update(**final, stage="done" if final["status"] == "completed" else task.stage, finished_at=now_text())
            task.checks_done.set()
            task.done_event.set()
        self.runs.registry.evict()
        return True

    # ------------------------------------------------------------ #
    #  What is there
    # ------------------------------------------------------------ #

    def opened(self, run_id: str) -> Optional[Dict[str, Any]]:
        task = self.task(run_id)
        if task is not None:
            return task.snapshot()
        kept = store.read(run_id)
        return None if kept is None else {"id": run_id, "title": kept["item"]["title"], "status": "completed", "stage_text": None, "progress": None, "error": None,
                                          "request": kept["request"], "result": kept["result"]}

    def listed(self) -> List[Dict[str, Any]]:
        here = [task.item() for task in reversed(self.runs.registry.values()) if task.kind == PORTFOLIO]
        there = {row["id"] for row in here}
        rows = here + [row for row in store.items() if row["id"] not in there]
        return sorted(rows, key=lambda row: row["created_at"], reverse=True)[:store.KEPT]

    def forget(self, run_id: str) -> None:
        task = self.task(run_id)
        if task is not None and not task.finished:
            raise UserError(msg("这次还在算。先停下，再删掉。"), 409)
        if not any([self.runs.registry.remove(run_id, portfolio=True), store.forget(run_id)]):
            raise not_found()

    def now(self, run_id: str, held: Mapping[str, int], money: Decimal) -> Dict[str, Any]:
        """NowAnswer for these shares. They go nowhere else."""
        task, made = self.task(run_id), None
        if task is not None:
            if task.status != "completed":
                raise UserError(msg("回测还没有完成，完成后才能看现在该拿什么。"), 409)
            made = task.made
        else:
            kept = store.read(run_id)
            made = kept and kept["made"]
        if not made:
            raise not_found()
        return today.answer(made, held, money, newer=_newer_bars(made))

    # ------------------------------------------------------------ #
    #  A run
    # ------------------------------------------------------------ #

    def _work(self, task: PortfolioTask, plan: PortfolioPlan) -> None:
        final: Dict[str, Any] = {"status": "failed", "error": _Refused(msg("回测内部错误，详情见服务端日志"), "internal", status=500).error}
        try:
            with task.lock:
                if task.finished:
                    return
                task.update(status="running", started_at=now_text())
            result, made = self._result(plan, task)
            if task.cancelled():
                return
            unkept = self._keep(plan, task, result, made)
            if unkept:
                result = {**result, "notes": [*result["notes"], {"id": "not_kept", "text": unkept}]}
            task.made = made
            if not self._end(task, status="completed", result=result):           # stopped while it was written
                store.forget(task.id)
            return
        except RunCancelled:
            final = {"status": "cancelled"}
        except _Refused as exc:
            final["error"] = exc.error
        except RateMissing as exc:
            final["error"] = _Refused(str(exc), "rates").error
        except UserError as exc:
            final["error"] = {**_Refused(exc.message, exc.code, status=exc.status).error}
        except BooksDoNotBalance:
            logger.exception("[Backtest] portfolio %s: the books do not balance", plan.run_id)
            final["error"] = _Refused(msg("账目对不上，所以没有给出结果。这是程序的错误，不是设定的问题；详情见服务端日志。"), "internal", status=500).error
        except Exception as exc:
            logger.exception("[Backtest] portfolio %s failed", plan.run_id)
            unwritten = storage.why_not_written(exc)
            if unwritten:
                final["error"] = _Refused(msg("行情没有存下来，所以没有回测：{why}。", why=unwritten), "data", status=507).error
        finally:
            self._end(task, **final)             # does nothing when it is over already

    def _keep(self, plan: PortfolioPlan, task: PortfolioTask, result: Dict[str, Any], made: Dict[str, Any]) -> Optional[str]:
        """None: it is kept; else why not, a sentence."""
        try:
            store.keep(task.id, task.created_at, item=_item(task, "completed", result), result=result, request=plan.asked, made=made)
            return None
        except Exception as exc:
            logger.warning("[Backtest] portfolio %s was not kept (%s)", plan.run_id, type(exc).__name__, exc_info=True)
            why = storage.why_not_written(exc)
            return msg("这次结果没有存下来（{why}），程序重启后就没有了。", why=why or msg("详情见服务端日志"))

    def _prices(self, plan: PortfolioPlan, task: PortfolioTask) -> List[Holding]:
        """The bars of the list, one stock after the other: from the store, and what is lacking there from the providers at their own pace."""
        from backtesting.service import demo_data, refuse_wrong_data
        now, count, found = self.runs._now_fn(), len(plan.stocks), []
        for at, stock in enumerate(plan.stocks, 1):
            if task.cancelled():
                raise RunCancelled("回测已取消")
            task.at(msg("正在读行情：第 {at} 只，一共 {count} 只", at=at, count=count), at - 1, count)
            downloading = lambda at=at: task.at(msg("正在下载行情：第 {at} 只，一共 {count} 只", at=at, count=count), at - 1, count)             # noqa: E731
            try:
                if plan.demo and self.runs.loader_factory is None:
                    market = demo_data(stock.ticker, plan.start, plan.end, plan.warmup, now)
                else:
                    repository = simulation.open_repository(self.runs._loader(plan, now), now, downloading)
                    market = simulation.read(repository, stock.symbol, "real", plan.start, plan.end, plan.warmup)
                refuse_wrong_data(market)
            except ActionsUnavailable:
                raise _Refused(msg("{name} 的分红和拆股没有问到，现在还不能测。", name=stock.shown), "data", [stock.ticker]) from None
            except (BarsUnavailableError, MarketDataUnavailableError) as exc:
                logger.info("[Backtest] portfolio %s: no bars of %s (%s)", plan.run_id, stock.ticker, type(exc).__name__)
                raise _Refused(msg("{name} 的行情没有拿到。", name=stock.shown), "data", [stock.ticker]) from None
            except UserError as exc:
                raise _Refused(swapped(exc.message, stock.ticker, stock.shown), exc.code, [stock.ticker]) from None
            found.append(market)
        names = {} if plan.demo else display_names(plan.tickers)                 # a download may have brought them: 腾讯控股, where the list of the exchange has TENCENT
        return [_holding(stock, market, names.get(stock.ticker)) for stock, market in zip(plan.stocks, found)]

    def _result(self, plan: PortfolioPlan, task: PortfolioTask) -> Tuple[Dict[str, Any], Dict[str, Any]]:
        """(the result of the pages contract, what 现在该拿什么 needs)."""
        stocks = self._prices(plan, task)
        task.at(msg("正在准备"))
        base = base_day(stocks, plan.start)
        days = [day for day in account_days(stocks) if base <= day <= plan.end]
        if len(days) < 2:
            raise _Refused(msg("这段时间没有交易日，请选长一点的区间。"), "settings")
        foreign = plan.mixed or plan.index is not None and resolve(plan.index).currency != plan.home
        rates = load_rates(days[-1]) if foreign else Rates()
        if plan.capital is None:
            plan.capital = capital_for(plan, dearest_lots(plan, stocks, rates))
        after, configs = open_after(stocks), plan.configs()
        there = dict(costs=configs, exchange_cost=plan.exchange_cost, capital=plan.capital, rates=rates)
        span = dict(start=base, end=days[-1], stop=task.cancelled)

        scheduled = decision_days(days, plan.schedule.every, after)
        last: Dict[str, Evening] = {}
        code_check = None
        if plan.method["kind"] == "code":
            from backtesting.portfolio.own_code import decisions
            task.at(msg("正在隔离进程中计算和复核组合权重"))
            answers, code_check = decisions(plan.method, stocks, days, scheduled, task.cancelled)
            first = next((day for day in days if day in scheduled and answers[day] is not None), None)
            if first is None or first == days[-1]:
                raise UserError(msg("区间内没有可执行的调仓决定，请延长区间或调整预热天数。"), field="method")
            days = days[days.index(first):]
            span["start"] = first

            def method(evening: Evening):
                return answers[evening.day] if evening.day in scheduled else None
        else:
            method = plan.decide(scheduled)

        def decide(evening: Evening) -> Optional[Mapping[str, float]]:
            last["evening"] = evening
            return method(evening)
        task.at(msg("正在逐日模拟交易"), 0, len(days))
        record = engine.run(stocks, decide, leave_small=plan.leave_small, progress=lambda done, total: task.at(msg("正在逐日模拟交易"), done, total), **there, **span)
        target = answers[days[-1]] if code_check else _weights_of(plan, last["evening"])
        weights = {ticker: float(part) for ticker, part in (target or {}).items() if part > 0}
        task.at(msg("正在算“买入后不动”"))
        held = engine.hold(stocks, plan.weights, **there, **span)
        task.at(msg("正在用另一个程序核对"))
        reports = self._refereed(plan, record, held, stocks, there, task)
        if task.cancelled():
            raise RunCancelled("回测已取消")
        task.at(msg("正在算结果"))
        index = self._index(plan, stocks, days, rates)
        compared = compare.compare(record, held, stocks, parts=plan.weights, rate=lambda day: cash_rate(plan.home, day), index=index, chooses=plan.chooses)
        verdict = trust.build(core=compared.core, reports=reports, record=record, stocks=stocks, method=plan.method, schedule=plan.schedule, active=compared.active,
                              tried=self._tried(plan, days, compared), sign=summary.CURRENCY_SYMBOLS.get(plan.home, ""), held=held,
                              code_checks=code_check["checked"] if code_check else None)
        upcoming = after(days[-1]) if plan.schedule.every == "day" and not plan.schedule.band else next_decision(days[-1], plan.schedule.every, after)
        result = page.build(plan, record, stocks, compared, verdict, created_at=task.created_at, weights=weights, next_day=upcoming, index=index)
        made = today.made_of(plan, record, stocks, weights, upcoming)
        if code_check:
            result["code_check"] = code_check
            if days[0] != base:
                result["notes"].append({"id": "warmup", "text": msg("策略首次给出目标比例的日期为 {day}，所有净值曲线从这天开始。", day=days[0])})
            if target is None:
                made["unchanged"] = result["now"]["unchanged"] = True
        return result, made

    @staticmethod
    def _refereed(plan: PortfolioPlan, record: PortfolioRecord, held: PortfolioRecord, stocks: Sequence[Holding], there: Mapping[str, Any],
                  task: PortfolioTask) -> List[Optional[referee.RefereeReport]]:
        """The second program on the run and on the line it is compared with; None for one that it could not read: a doubt, never a pass."""
        def read(check: Callable[..., referee.RefereeReport], made: PortfolioRecord, **told: Any) -> Optional[referee.RefereeReport]:
            if task.cancelled():
                raise RunCancelled("回测已取消")
            try:
                return check(made, stocks, there["rates"], costs=there["costs"], exchange_cost=there["exchange_cost"], capital=there["capital"], **told)
            except Exception:
                logger.exception("[Backtest] the second program could not read portfolio %s", plan.run_id)
                return None
        return [read(referee.check, record, leave_small=plan.leave_small, method=plan.method, schedule=plan.schedule), read(referee.check_hold, held, parts=plan.weights)]

    def _index(self, plan: PortfolioPlan, stocks: Sequence[Holding], days: Sequence[str], rates: Rates) -> Optional[IndexLine]:
        if plan.demo and plan.benchmark.strip().lower() != "none":
            return IndexLine(reason=msg("演示模式没有指数行情，没有和大盘指数比较。"))
        if plan.index is None:
            return None
        now, own = self.runs._now_fn(), resolve(plan.index).market
        beside = next((stock for stock in plan.stocks if stock.symbol.market == own), plan.stocks[0]).symbol
        repository = simulation.open_repository(self.runs._loader(plan, now), now)
        line = self.runs._indexes.line(repository, plan.index, beside, days, plan.capital, lambda day: cash_rate(plan.home, day), foreign=len(plan.places) > 1)
        try:
            return compare.index_at_home(line, plan.home, rates)
        except RateMissing as exc:
            return IndexLine(ticker=line.ticker, name=line.name, label=line.label, reason=str(exc))

    @staticmethod
    def _tried(plan: PortfolioPlan, days: Sequence[str], compared: compare.Compared) -> Tried:
        """This run written down as a try, and how many there are on these stocks now. As for one stock the capital and the costs make no other try."""
        ratio = (None, None) if compared.active is None else (robust.daily_sharpe(compared.active), len(compared.active))
        settings = {"method": {key: value for key, value in plan.method.items() if key != "kind"}, "every": plan.schedule.every, "band": plan.schedule.band,
                    "leave_small": plan.leave_small}
        try:
            note_attempts([list_attempt(plan.tickers, days[1], days[-1], plan.method["kind"], settings, *ratio)])
            return tried_lists(plan.tickers, days[1], days[-1])
        except Exception:
            logger.warning("[Backtest] the tries of portfolio %s could not be counted", plan.run_id, exc_info=True)
            return Tried()


def _holding(stock, market: MarketData, name: Optional[str]) -> Holding:
    known = name or stock.name or (market.facts.name if market.facts is not None else None) or stock.symbol.code
    return Holding(stock.ticker, known, stock.symbol.currency, stock.symbol.market, market)


def _weights_of(plan: PortfolioPlan, evening: Evening) -> Mapping[str, float]:
    """What the method wants on this evening, whatever day it is."""
    return plan.weights if not plan.chooses else plan.decide({evening.day})(evening) or {}


def _newer_bars(made: Mapping[str, Any]) -> bool:
    """Whether a stock of the run has a stored bar after its last day. The invented prices of the demo have none to be told of."""
    if storage.demo_mode():
        return False
    try:
        with storage.for_reading():
            bars = simulation.open_store()
        if getattr(bars, "absent", False):
            return False
        for row in made["stocks"]:
            keys = bars.stored_symbols(resolve(row["ticker"]).store_keys)
            if any((bars.get_date_range(key, "")[1] or "") > made["day"] for key in keys):
                return True
    except Exception:
        logger.warning("[Backtest] the stored bars could not be looked at", exc_info=True)
    return False
