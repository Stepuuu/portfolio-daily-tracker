"""The part of a search (sweep.py) that belongs to one stock.

    Stock(service, plan, item, task, runners, advance, checked).result()     what the answer has for it; UserError when nothing can be compared

One Stock loads its prices once, with the history that the slowest setting needs, runs every setting on them (sweep_runs.py; own code all in one
process of its own), and works out what the rest of the answer says: the verdict, the rolling choice, the best setting once more with every check.

All settings of a stock are compared over the same days. Where there are no prices from before the start, as for a stock that was listed inside the
period, a setting can first decide when its slowest indicator has a value: then all of them, and always holding, begin on the day that the slowest
setting needs, and the answer says so (``counts_from``, ``counts_text``)."""
from __future__ import annotations

import dataclasses
import queue
import threading
import time
from datetime import date
from typing import Any, Dict, Iterator, List, Mapping, Optional, Sequence, Tuple

import numpy as np

from backtesting import checks, data_since, history, preflight, simulation, summary
from backtesting.analyzer import measures, robust, trust
from backtesting.analyzer.ahead import speaks_against
from backtesting.analyzer.caveats import interest_note, money_fund_note
from backtesting.analyzer.sweep_stats import CODES, _percent, in_training, summarise, walk_forward
from backtesting.analyzer.sweep_stats import said as sentence
from backtesting.broker import market_rules
from backtesting.broker.cash_rates import cash_rate
from backtesting.contracts import as_day
from backtesting.engine import RunCancelled
from backtesting.history import sweeps as kept_sweeps
from backtesting.history.attempts import Tried, tried
from backtesting.index_line import INDEX_BENCHMARKS
from backtesting.service import MAX_WARMUP, Plan, RunTask, UserError, attempt_of, make_broker_config, never_bought, new_run_id
from backtesting.strategies.rules import RuleStrategy
from backtesting.sweep_runs import Runners, kept_of, one_run
from core.texts import msg

MIN_TRAIN_BARS = 120           # about half a year; the Sharpe ratio itself needs 60
MIN_TEST_BARS = 60
CHOOSE, USE = 504, 126         # sessions of a rolling choice: two years to choose on, half a year to use
DISAGREES = msg("这次模拟的账和另一套程序算得不一样，没有采用。")

class TooDear(UserError):
    """One lot costs more than the capital that was typed: ``message`` for the row, ``note`` with the days and the price, ``fix`` with what would do."""

    def __init__(self, message: str, note: str, fix: Optional[Dict[str, Any]]):
        super().__init__(message, code="lot", fix=fix)
        self.note = note


def _joined(*parts: Mapping[str, Any]) -> Tuple[Optional[List[float]], Optional[List[float]]]:
    """(daily returns, those of the same exposure) of a setting over its parts, one after the other."""
    returns = [value for part in parts for value in part["returns"]]
    same = None if any(part["same"] is None for part in parts) else [value for part in parts for value in part["same"]]
    return returns, same


def _less(returns: List[float], same: Optional[List[float]]) -> Optional[List[float]]:
    return None if same is None else [own - other for own, other in zip(returns, same)]


def _net(returns: List[float]) -> List[float]:
    return [1.0, *np.round(np.cumprod(1 + np.asarray(returns)), 6).tolist()]


def setting_text(params: List[Dict[str, Any]], keys, values: Mapping[str, Any]) -> str:
    """均线天数 20 日，止损 8%: the parameters a search varies."""
    said = []
    for param in params:
        if param["key"] not in keys:
            continue
        value = values[param["key"]]
        shown = next((choice["label"] for choice in param.get("choices") or [] if choice["value"] == value), None)
        if isinstance(value, bool):
            shown = msg("是") if value else msg("否")
        elif shown is None:
            shown = f"{value:g}" if isinstance(value, (int, float)) and abs(value) < 1e6 else str(value)
        unit = param.get("unit")
        said.append(msg("{label} {value}%", label=param["label"], value=shown) if unit == "%" else
                    msg("{label} {value} {unit}", label=param["label"], value=shown, unit=unit) if unit else msg("{label} {value}", label=param["label"], value=shown))
    return msg("，").join(said)


def on_days(kept: Mapping[str, Any], days: Sequence[str]) -> Optional[Dict[str, Any]]:
    """{returns, same} of a run (kept_of) on just these sessions; None when it has no value for one of them. A run that begins within a halt is counted
    from the last trade before it: those sessions belong to nobody here."""
    places = {day: at for at, day in enumerate(kept["dates"][1:])}
    if any(day not in places for day in days):
        return None
    pick = lambda values: None if values is None else [values[places[day]] for day in days]            # noqa: E731
    return {"returns": pick(kept["returns"]), "same": pick(kept["same"])}


def half_years(table: List[Tuple[List[float], List[float]]], sessions: int) -> List[Dict[str, int]]:
    """Which setting would have been chosen for each half year on the two years before it: [{first, last, index}], places among the sessions.
    Empty when there is nothing to choose or less than one round. ``table``: per setting its daily returns and those of its same exposure, all of the
    same ``sessions``."""
    if len(table) < 2 or sessions < CHOOSE + USE or any(len(part) != sessions for row in table for part in row):
        return []
    return walk_forward([_less(returns, same) for returns, same in table], CHOOSE, USE)["picks"]


def in_one_go(picks: List[Dict[str, int]]) -> List[Dict[str, int]]:
    """The half years that follow one another with the same setting as one stretch: nothing is sold or bought between them."""
    out: List[Dict[str, int]] = []
    for pick in picks:
        if out and out[-1]["index"] == pick["index"]:
            out[-1] = {**out[-1], "last": pick["last"]}
        else:
            out.append(dict(pick))
    return out


def rolling(picks: List[Dict[str, int]], runs: List[Mapping[str, Any]], days: List[str], combos: List[Dict[str, Any]],
            texts: List[str], model: Optional[str] = None) -> Optional[Dict[str, Any]]:
    """WalkForward of the pages contract. ``picks``: of half_years; ``runs``: kept_of the run of each stretch of in_one_go, which began with
    cash. At the end of a stretch everything is sold: the next setting begins with cash again. The value at the end of a run has the fees and the
    tax of that sale in it; the slippage is taken off here (sweep_runs.leaving). After the last one nothing is sold, as in every other result.
    ``model``: the cost model, for the text.

    ``dates`` has the day before the first pick and every session after it, ``net`` and ``same_exposure`` one value for each of them. None when a stretch
    cannot be compared, or has no value for one of its days."""
    own, same = [], []
    for number, (stretch, run) in enumerate(zip(in_one_go(picks), runs)):
        part = on_days(run, days[stretch["first"]:stretch["last"] + 1])
        if part is None or part["same"] is None:
            return None
        if number < len(runs) - 1:
            part["returns"][-1] = (1 + part["returns"][-1]) * (1 - run["leaving"]) - 1
        own += part["returns"]
        same += part["same"]
    net, beside, dates = _net(own), _net(same), days[picks[0]["first"] - 1:picks[-1]["last"] + 1]
    if not len(net) == len(beside) == len(dates):
        return None
    return {"dates": dates, "net": net, "same_exposure": beside, "total_return": round(net[-1] - 1, 6), "same_exposure_return": round(beside[-1] - 1, 6),
            "picks": [{"from": days[pick["first"]], "to": days[pick["last"]], "params": combos[pick["index"]], "text": texts[pick["index"]]} for pick in picks],
            "text": {"size": msg("换一组数的那天，先按收盘价把手里的全部卖出，再用新的一组从现金开始；没有换就一直用下去。卖出和再买入的费用、税、点差和冲击都已经扣掉。"),
                     "none": msg("换一组数的那天，先按收盘价把手里的全部卖出，再用新的一组从现金开始；没有换就一直用下去。卖出和再买入的费用和税都已经扣掉。")}.get(
                model, msg("换一组数的那天，先按收盘价把手里的全部卖出，再用新的一组从现金开始；没有换就一直用下去。卖出和再买入的费用、税和滑点都已经扣掉。"))}


def tried_before(tries: int, stocks: int) -> str:
    """Among how many a result stands, a half sentence."""
    return msg("这段时间上试过 {tries} 组设定，这一组还在另外 {stocks} 只股票上试过", tries=tries, stocks=stocks) if stocks else \
        msg("这段时间上试过 {tries} 组设定", tries=tries)


def verdict_of_one(figures: Mapping[str, Any], hold: Optional[float], active: Optional[List[float]], tries: int, stocks: int = 0,
                   spread: Optional[float] = None, price: Optional[str] = None, around: Optional[Tuple[float, float]] = None, typed: int = 0) -> Dict[str, Any]:
    """SweepVerdict of one setting that nobody chose here, over a whole period: "ahead" on the conditions of the title of its own page
    (analyzer/ahead.py). ``tries``: settings tried on this stock and period; ``stocks``: how many others this one was tried on, those of the same
    list among them: who looks for the best of a list has chosen from all of it; ``spread``: as in robust.chance_of; ``price``: ``hold`` is the
    price by itself, called so (measures.price_label), because always holding could not buy enough; ``around``: the range of the Sharpe ratio; ``typed``: dates in the code."""
    same, own, trades = figures["same_exposure_return"], figures["total_return"], figures["closed_trades"]
    chance = None if active is None else robust.chance_of(active, tries + stocks, spread)
    out = {"closed_trades": trades, "deflated_sharpe": None if chance is None else round(chance, 4), "tries": tries, "other_stocks": stocks,
           "same_exposure_return": same}
    if not figures["fills"]:
        return {"code": "no_trades", "text": msg("这段时间一次都没有买入。"), **out}
    compared = (msg("收益 {own}，每天保持同样仓位是 {same}，{price}是 {hold}", own=_percent(own), same=_percent(same), hold=_percent(hold), price=price) if price else
                msg("收益 {own}，每天保持同样仓位是 {same}，一直持有是 {hold}", own=_percent(own), same=_percent(same), hold=_percent(hold)))
    reason = "unknown" if chance is None else speaks_against(trades=trades, total=own, hold=hold, same=same, around=around, chance=chance, typed=typed)
    return {"code": CODES[reason], **out, "text": sentence(reason, compared, trades=trades, around=around, chance=chance, typed=typed,
                                                           tried=tried_before(tries, stocks), price=price, picked=False)}


def bad_check(run: Optional[Mapping[str, Any]]) -> Optional[Mapping[str, Any]]:
    """The check of ``best_run`` that says its result cannot be used."""
    return None if run is None else next((check for check in run["trust"]["checks"] if check["status"] == "bad"), None)


def believed(said: Dict[str, Any], run: Optional[Mapping[str, Any]], own: bool, same_run: bool = True) -> Dict[str, Any]:
    """The verdict of a search, after the run with every check: a strategy that reads tomorrow's prices wins every search, so own code (``own``)
    is "ahead" only when the test for that has passed. ``same_run``: the run is of the setting and the stock that the verdict is about (in a list it is
    that of the first stock); then nothing is ahead here that is not ahead on its own page."""
    wrong = bad_check(run)
    if wrong is not None:
        return {**said, "code": "unknown", "text": msg("检查没有通过：{why}", why=wrong["text"])}
    if said["code"] != "ahead":
        return said
    looked = None if run is None else next((check for check in run["trust"]["checks"] if check["id"] == "lookahead"), None)
    if own and looked is not None and looked["status"] == "warn" and not trust.only_calendar(looked):
        return {**said, "code": "unknown", "text": looked["text"]}
    if own and (looked is None or looked["status"] not in ("ok", "warn")):
        return {**said, "code": "unknown", "text": msg("数字很好，但没能检查完它有没有用到后来的行情，先不下结论。")}
    if same_run and run is not None and run["trust"]["title"] != trust.LEADS:
        return {**said, "code": "no_evidence", "text": msg("样本外的数字很好，但同一组参数从头到尾跑一遍，结论是“{title}”：{why}", title=run["trust"]["title"],
                                                           why=run["trust"].get("reason") or run["trust"]["text"])}
    return said


class Stock:
    """The runs of a search on one stock."""

    def __init__(self, service, plan, item: Plan, task: RunTask, runners: Runners, advance, checked: Dict[str, Any]):
        """``plan``: the SweepPlan; ``item``: this stock's part of it. ``advance(count)`` tells that so many runs are done. ``checked["run"]``: with one
        setting on many stocks, the run that had every check."""
        self.service, self.plan, self.item, self.task, self.runners, self.advance = service, plan, item, task, runners, advance
        self.checked = checked
        self.market = service.load_market(item, warmup=item.warmup, task=task)
        preflight.fit_capital(item, self.market)
        self.warmup, self.refused, self.asked, self.moved = item.warmup, {}, item.start, False
        self._hold_from(item.start)
        self._warm_enough()
        self.bars = None if item.demo else data_since.bars_of(item.symbol.ticker, item.adjust, item.start, self.days[-1], self.warmup, service._now_fn())

    def _hold_from(self, start: str) -> None:
        """Always holding over the period from ``start`` on, and its sessions."""
        self.hold = self._bought(start, self.item.end)
        dates = self.hold["dates"]
        self.days = [day for day in dates[1:] if day >= start] or dates[1:]
        self.before = max((day for day in dates if day < self.days[0]), default=dates[0])        # the close that the first return is counted from

    # -- the same days for all ----------------------------------------------- #

    def _begin_together(self, found: Mapping[int, Mapping[str, Any]]) -> bool:
        """Whether one of these runs over the beginning of the period could decide later only than on its first day: then the period of this stock begins on
        the day that the slowest of them needed, and everything has to be run again."""
        begun = max((kept["dates"][1] for kept in found.values() if len(kept["dates"]) > 1), default=self.days[0])
        if begun <= self.days[0]:
            return False
        self.moved = True
        self.item = dataclasses.replace(self.item, start=begun)
        self.warmup = simulation.rows_before(self.market, begun)
        self._hold_from(begun)
        return True

    @property
    def _counts(self) -> Dict[str, Any]:
        """{counts_from, counts_text}: the first day that counts, when that is later than what was asked for, and why."""
        begins, first = self.days[0], as_day(self.market.raw.index[0])
        if not self.moved:
            late = (date.fromisoformat(begins) - date.fromisoformat(self.asked)).days > summary.SHORTFALL_DAYS
            return {"counts_from": begins if late else None, "counts_text": msg("{day} 才有行情，从这一天开始算。", day=begins) if late else None}
        needs = simulation.rows_before(self.market, begins)
        text = msg("{first} 才有行情，这个方法要先看 {count} 个交易日，所以从 {day} 开始算；一直持有也从这一天算起。", first=first, count=needs, day=begins) \
            if self.plan.spec.one_setting else \
            msg("{first} 才有行情，最慢的一组设定要先看 {count} 个交易日，所以全部设定和一直持有都从 {day} 开始算，这样才能互相比较。", first=first, count=needs, day=begins)
        return {"counts_from": begins, "counts_text": text}

    def _bought(self, start: str, end: str) -> Dict[str, Any]:
        """``_hold`` for days on which the stock can be bought; else a UserError: usually one lot costs more than the capital, and every
        setting would show 0 %."""
        held = self._hold(start, end)
        if not held["figures"]["fills"]:
            first, last = held["dates"][1], held["dates"][-1]
            if not self._traded(first, last):                # no capital would help
                raise UserError(msg("{start} 到 {end} 一直停牌，没有成交，什么都买不进。请换一段有成交的时间再找。", start=first, end=last))
            dear = self._too_dear()
            if dear is not None:
                raise TooDear(msg("本金 {capital} 买不起一手", capital=summary.money(self.item.capital, self.item.symbol.currency)), dear, self.fix)
            poor = any({row.get("reason"), *(row.get("reasons") or ())} & {"lot_unaffordable", "insufficient_cash"} for row in held["unfilled"])
            raise UserError(msg("{start} 到 {end} 一直没有买进的机会。{why}", start=first, end=last,
                                why=never_bought(self.item, held["unfilled"]) + (msg("请调大本金后再试。") if poor else msg("请换一段时间再试。"))))
        return held

    def _traded(self, start: str, end: str) -> bool:
        """Whether the stock traded at all on these days."""
        return bool((self.market.raw.loc[start:end, "volume"] > 0).any())

    @property
    def fix(self) -> Dict[str, Any]:
        """The change that would do when the capital is too small, as a button."""
        return preflight.capital_fix(self.item, preflight.lot_of(self.item, self.market)[0]["suggested_capital"])

    def _too_dear(self) -> Optional[str]:
        """On how many days of the period one lot costs more than the capital; None when it never does."""
        item, bars = self.item, self.market.raw
        shares = market_rules.lot_rule(item.symbol.ticker, item.market_code, item.broker.get("lot_size"), self.market.facts).minimum
        factors = {"qfq": self.market.factors / self.market.factors.iloc[-1], "hfq": self.market.factors}.get(item.adjust, 1.0)
        lots = (shares * bars["close"] * factors)[(bars.index >= item.start) & (bars.index <= item.end)]
        dear = lots[lots > item.capital]
        if not len(dear):
            return None
        money = lambda value: summary.money(value, item.symbol.currency)                             # noqa: E731
        return msg("有 {days} 个交易日一手（{shares} 股）比本金 {capital} 还贵，那些日子买不进；最贵的一天约 {most}。把本金调到 {enough} 再比，结果才有意义。",
                   days=len(dear), shares=shares, capital=money(item.capital), most=money(float(dear.max())),
                   enough=money(self.fix["set"]["capital"]))

    def _hold(self, start: str, end: str) -> Dict[str, Any]:
        """Always holding over these days: what every setting is compared with. ``hold``: {hold_return, hold_drawdown, hold_note} for the answer. When
        that account could not buy enough they are those of the price by itself, and the note says so (DECISIONS 18)."""
        kept = one_run(self._job([]), (RuleStrategy, {"spec": dict(simulation.SAME_STOCK_SPEC)}), start, end, self.task.cancelled)
        held = kept["held"] or {"usable": True}
        row = kept["figures"] if held["usable"] else held
        return {**kept, "hold": {"hold_return": row["total_return"], "hold_drawdown": row["max_drawdown"], "hold_note": held.get("note")}}

    def _job(self, methods: List[Tuple[type, Dict[str, Any]]]) -> Dict[str, Any]:
        """What Runners.run needs to know of this stock."""
        item = self.item
        return {"market": self.market, "label": item.label, "symbol": item.symbol, "currency": item.symbol.currency, "capital": item.capital,
                "broker": item.broker, "mode": item.adjust, "warmup": self.warmup, "methods": methods}

    def _warm_enough(self) -> None:
        """More history when an indicator of the setting that needs most has no value on the first day (a single run does the same)."""
        slowest = max(self.plan.methods, key=lambda method: method.warmup)
        if slowest.code is not None or not self.item.warmup_auto:
            return
        one = RunTask(new_run_id())                       # cancelled with the search; its progress is nobody's
        one.cancel_event = self.task.cancel_event
        found = self.service.simulate(dataclasses.replace(self.item, method=slowest), market=self.market, task=one)
        self._longer(simulation.lacking_warmup(found.record, self.item.start, self._loaded(), MAX_WARMUP))

    def _loaded(self) -> int:
        return simulation.rows_before(self.market, self.item.start)

    def _longer(self, more: Optional[int]) -> bool:
        """Load ``more`` bars before the start; whether that gave any."""
        loaded = self._loaded()
        if more is None or more <= loaded or loaded < self.warmup:
            return False
        market = self.service.load_market(self.item, warmup=min(more, MAX_WARMUP), task=self.task)
        if simulation.rows_before(market, self.item.start) <= loaded:
            return False
        self.market, self.warmup = market, simulation.rows_before(market, self.item.start)
        self.item = dataclasses.replace(self.item, warmup=self.warmup)
        return True

    # -- the runs -------------------------------------------------------- #

    def _runs(self, tasks: List[Tuple[int, str, str]]) -> Dict[int, Dict[str, Any]]:
        """{place in ``tasks``: kept_of the run}. A mistake in own code leaves its place out (``refused`` has it)."""
        self.refused: Dict[int, str] = {}
        made = self._own_code(tasks) if self.plan.methods[0].code is not None else self._built_in(tasks)
        out: Dict[int, Dict[str, Any]] = {}
        for place, kept in made:                          # (a second round with more history gives a place again)
            self.advance(1)
            if kept["books"] is not None:
                out.pop(place, None)
                self.refused[place] = DISAGREES
            else:
                out[place] = kept
        return out

    @property
    def books_wrong(self) -> int:
        """Runs the second program worked out differently."""
        return sum(said == DISAGREES for said in self.refused.values())

    def _built_in(self, tasks) -> Iterator[Tuple[int, Dict[str, Any]]]:
        return self.runners.run(self._job([(method.cls, method.kwargs) for method in self.plan.methods]), tasks, self.task.cancelled, expected=self.plan.runs)

    def _own_code(self, tasks) -> Iterator[Tuple[int, Dict[str, Any]]]:
        """All of them in one process of their own, one after the other (sandbox.py); from the beginning with more history when one looked
        back further than there was any."""
        for last in (False, False, True):
            needs = 0
            for place, kept, looked_back in self._in_child(tasks):
                needs = max(needs, looked_back or 0) if self.item.warmup_auto else 0
                yield place, kept
            if last or not self._longer(needs):
                return
            self.refused.clear()

    def _in_child(self, tasks) -> Iterator[Tuple[int, Dict[str, Any], Optional[int]]]:
        from backtesting import sandbox
        item, method = self.item, self.plan.methods[0]
        given = [{"params": dict(self.plan.methods[number].definition["kwargs"]), "start": start, "end": end} for number, start, end in tasks]
        payload = simulation.child_payload(method.code, method.class_name, {}, self.market, start=item.start, end=item.end, capital=item.capital,
                                           config=make_broker_config(item.broker), mode=item.adjust, label=item.label, warmup=self.warmup, tasks=given)
        rows: "queue.Queue[Any]" = queue.Queue()
        left = threading.Event()                          # nobody reads the answers any more

        def work() -> None:
            try:
                sandbox.run_job("search", payload, on_answer=rows.put, should_stop=lambda: left.is_set() or self.task.cancelled())
                rows.put(None)
            except BaseException as wrong:
                rows.put(wrong)
        threading.Thread(target=work, daemon=True, name="search-code").start()
        try:
            while (row := rows.get()) is not None:
                if isinstance(row, sandbox.Stopped):
                    raise RunCancelled("参数搜索已取消")
                if isinstance(row, BaseException):
                    raise row
                place = row["index"]
                if row["type"] == "problem":
                    self.refused[place] = row["problem"]["message"]
                    self.advance(1)
                    continue
                number, start, end = tasks[place]
                found = self.service.simulation_of(dataclasses.replace(item, method=self.plan.methods[number], start=start, end=end), row["record"], self.market)
                yield place, kept_of(found, make_broker_config(item.broker), item.capital), row.get("look_back")
        finally:
            left.set()

    # -- the best one once more --------------------------------------------- #

    def _request(self, method) -> Dict[str, Any]:
        """The body of POST /runs that makes this setting's run once more, over the days that the search counted."""
        asked = {key: value for key, value in (self.item.asked or {}).items() if value is not None and key not in ("benchmark", "save")}
        if self.moved:
            asked.update(period="custom", start_date=self.item.start, end_date=self.item.end)
        return {**asked, "ticker": self.item.symbol.ticker, "params": self.plan.asked[self.plan.methods.index(method)], "sweep_id": self.plan.sweep_id}

    @property
    def _others(self) -> int:
        """How many other stocks this search looks at."""
        return len(self.plan.plans) - 1

    def _whole_run(self, method, unseen=None) -> Optional[Dict[str, Any]]:
        """{run_id, trust, request}: this setting over the whole period as a normal run with all its checks and the index beside it, in the list
        of runs of this process (not saved), so that a page can open it. ``unseen``: what came out where the search did not look to choose it.
        None when it could not be made."""
        run, request = None, self._request(method)
        # The search itself was planned without an index; that is no choice of the person's.
        index = {} if self.item.demo else {"benchmark_choice": "auto", "benchmark": INDEX_BENCHMARKS.get(self.item.symbol.market),
                                           "chosen": self.item.chosen - {"benchmark"}}
        while run is None:
            if self.task.cancelled():
                raise RunCancelled("参数搜索已取消")
            try:
                run = self.service.start(dataclasses.replace(self.item, method=method, run_id=new_run_id(), save=False, asked=request, unseen=unseen,
                                                             beside=self._others, **index))
            except UserError as exc:
                if exc.status != 429:
                    return None
                time.sleep(0.2)                            # as many runs as may be going on already: when one of them is done
        while not run.checks_done.wait(0.1):
            if self.task.cancelled():
                run.cancel_event.set()
                run.stop_checks.set()
                raise RunCancelled("参数搜索已取消")
        return {"run_id": run.id, "trust": run.result["trust"], "request": request} if run.status == "completed" and run.result else None

    # -- the answer -------------------------------------------------------- #

    def _note(self, active: Mapping[int, Optional[List[float]]]) -> None:
        """Write down what was tried: every setting, with what it earned beyond the same exposure where it ran. ``active``: {number of the method: per
        session}."""
        def result(number: int) -> Tuple[Optional[float], Optional[int]]:
            own = active.get(number)
            return (None, None) if own is None else (robust.daily_sharpe(own), len(own))
        history.note_attempts([(self.item.symbol.ticker, self.days[0], self.days[-1], *self._attempt(method), *result(number))
                               for number, method in enumerate(self.plan.methods)])

    def _attempt(self, method) -> Tuple[Any, Any]:
        return attempt_of(dataclasses.replace(self.item, method=method))

    def _tried(self, method) -> Tried:
        """How much was tried on this stock and stretch, earlier searches and runs included, and on how many others ``method`` was."""
        known = tried(self.item.symbol.ticker, self.days[0], self.days[-1], *self._attempt(method))
        return known._replace(settings=max(known.settings, len(self.plan.methods)), stocks=max(known.stocks, self._others))

    def result(self) -> Dict[str, Any]:
        """What the answer has for this stock."""
        found = self._one() if self.plan.spec.one_setting else self._several()
        note = self._too_dear()
        return {"capital": self.item.capital, "note": note or money_fund_note(self.market.checks), "fix": None if note is None else self.fix,
                **self._counts, "notes": self._remarks(), "dividends_known": self._dividends_known, **found}

    @property
    def _dividends_known(self) -> bool:
        return simulation.dividends_known(self.market, self.days[0], self.days[-1])

    def _remarks(self) -> List[str]:
        """What makes the figures of this stock others than they seem, as a run says it at the head of its verdict."""
        said = (interest_note(self.item.broker.get("cash_rate"), self.item.symbol.currency, self.days), checks.no_dividends(self.market, self._dividends_known),
                trust.lot_text(checks.typed_lot(self.item, self.market)))
        return [text for text in said if text]

    def _around(self, returns: Sequence[float]) -> Optional[Tuple[float, float]]:
        """The range of the yearly Sharpe ratio of these daily returns, one for each session of the period."""
        free = measures.riskless([self.before, *self.days], lambda day: cash_rate(self.item.symbol.currency, day))
        return robust.sharpe_range(np.asarray(returns) - free) if len(returns) == len(free) else None

    def _one(self) -> Dict[str, Any]:
        for _ in range(3):
            start, end = self.days[0], self.days[-1]
            found = self._runs([(0, start, end)])
            if not self._begin_together(found):
                break
        if 0 not in found:
            raise UserError(self.refused[0])
        kept, hold = found[0], self.hold["hold"]
        part = on_days(kept, self.days) or {"returns": [], "same": None}
        active = _less(part["returns"], part["same"])
        method = self.plan.methods[0]
        self._note({0: active})
        # Code that reads tomorrow's prices does so on every stock: the first one it trades on is checked. The application's methods have tests.
        run = None
        own = method.code is not None and kept["figures"]["fills"] > 0
        if own and self.checked.get("run") is None:
            run = self.checked["run"] = self._whole_run(method)
        said = verdict_of_one(kept["figures"], hold["hold_return"], active, *self._tried(method)[:3],
                              price=measures.price_label(self._dividends_known) if hold["hold_note"] is not None else None, around=self._around(part["returns"]), typed=method.typed_days)
        return {"warmup": self.warmup, "books_wrong": self.books_wrong, "best_run": run,
                "whole": {"start": start, "end": end, "bars": len(self.days), **hold, **kept["figures"]},
                "verdict": believed(said, self.checked.get("run"), own, same_run=run is not None)}

    def _spans(self) -> List[Tuple[str, str]]:
        """The first and the last day of the training part and of the part after it."""
        days, cut = self.days, int(len(self.days) * self.plan.spec.train_ratio)
        if cut < MIN_TRAIN_BARS or len(days) - cut < MIN_TEST_BARS:
            raise UserError(msg("只有 {days} 个交易日，切开后训练期 {train} 天、样本外 {test} 天；至少需要 {train_least} 天和 "
                                "{test_least} 天，请选更长的区间", days=len(days), train=cut, test=len(days) - cut,
                                train_least=MIN_TRAIN_BARS, test_least=MIN_TEST_BARS))
        return [(days[0], days[cut - 1]), (days[cut], days[-1])]

    def _several(self) -> Dict[str, Any]:
        spec = self.plan.spec
        for _ in range(3):
            spans = self._spans()
            found = self._runs([(number, *span) for number in range(len(self.plan.methods)) for span in spans])
            if not self._begin_together({place: kept for place, kept in found.items() if not place % 2}):
                break
        days = self.days
        inside = [[day for day in days if start <= day <= end] for start, end in spans]
        halted = not self._traded(*spans[1])                 # then there is the training part, and nothing to test it on
        train, test = ({"start": start, "end": end, "bars": len(part), **({"hold_return": None, "hold_note": None} if halted and part is inside[1] else {
            key: value for key, value in self._bought(start, end)["hold"].items() if key != "hold_drawdown"})} for (start, end), part in zip(spans, inside))
        rows, table, texts, numbers = [], [], [], []
        for number, combo in enumerate(self.plan.combos):
            parts = [found.get(2 * number + part) for part in (0, 1)]
            if None in parts:
                continue
            on = [on_days(kept, part) for kept, part in zip(parts, inside)]
            if None in on:                                # it has no value for a day that the others have one for: nothing to compare
                self.refused[2 * number] = msg("这一组设定在一部分日子里没有结果，没法和别的比较。")
                continue
            returns, same = _joined(*on)
            rows.append({"params": combo, "train": parts[0]["figures"], "test": parts[1]["figures"], "active": _less(returns, same), "around": self._around(returns)})
            table.append((returns, same))
            texts.append(setting_text(self.plan.params, spec.grid, combo))
            numbers.append(number)
        self._note({number: row["active"] for number, row in zip(numbers, rows)})
        if not rows:
            raise UserError(next(iter(self.refused.values())))
        failed = [{"params": self.plan.combos[number], "error": self.refused[place]} for number in range(len(self.plan.combos))
                  for place in (2 * number, 2 * number + 1) if place in self.refused]
        wrong = self.books_wrong
        joined = self._chosen_again(table, [row["params"] for row in rows], texts, numbers) if all(same is not None for _, same in table) else None
        best = self.plan.methods[numbers[in_training(rows, spec.metric)[0][0]]]
        out = summarise(rows, train, test, spec.metric, *self._tried(best)[:3], typed=best.typed_days, dividends=self._dividends_known)
        if halted:
            last = as_day(self.market.raw.loc[:test["start"]].index[-1])
            left = sum(day <= last for day in days)
            cut = int(left * spec.train_ratio)
            out["verdict"].update(code="unknown", text=msg(
                "留出来检验的 {start} 到 {end} 一直停牌，没有成交，所以没有样本外的结果，这里只有训练期的，说明不了这组参数好不好。{help}", start=test["start"], end=test["end"],
                help=msg("把结束日期改到 {last}（停牌前最后一个交易日）再找，就有一段可以检验。", last=last) if cut >= MIN_TRAIN_BARS and left - cut >= MIN_TEST_BARS else
                msg("{last} 是停牌前最后一个交易日：把结束日期改到那天，再把开始日期提早一些，才有一段可以检验。", last=last)))
        run = self._whole_run(best, kept_sweeps.of_row(out["rows"][0], out["test"], chosen=True))
        return {"warmup": self.warmup, "books_wrong": wrong, **out, "verdict": believed(out["verdict"], run, best.code is not None), "walk_forward": joined,
                "best_run": run, "failed": list({str(row["params"]): row for row in failed}.values())}

    def _chosen_again(self, table, combos: List[Dict[str, Any]], texts: List[str], numbers: List[int]) -> Optional[Dict[str, Any]]:
        """WalkForward: what choosing again every half year would have come to, every change of the setting traded. ``numbers``: the method of each
        row of ``table``. None when there is nothing to choose, or a stretch could not be run."""
        picks = half_years(table, len(self.days))
        stretches = in_one_go(picks)
        runs = self._runs([(numbers[pick["index"]], self.days[pick["first"]], self.days[pick["last"]]) for pick in stretches]) if picks else {}
        if not runs or len(runs) < len(stretches):
            return None
        return rolling(picks, [runs[place] for place in range(len(stretches))], self.days, combos, texts, self.item.broker.get("cost_model"))
