"""What is checked about a run, before and after its numbers are shown (Trust, Robust and ``checks`` of the pages contract).

Before the run is "completed": the bars (data layer), the books and the fills (the referee, a second program), the number of trades.
Afterwards, in this order and one step at a time, so that the page sees how far it is:

    repeat        the same run once more; its orders must be the same                                   own Python only
    look-ahead    after up to 12 dates the bars are others (a day of extreme gains, of extreme losses) or none: the orders before stay the same;
                  what the code works out for all days at once is worked out again with every day as the last one known; prices adjusted to today
                  are all multiplied                                                                     own Python only
    level         the last of these, prices adjusted to today multiplied, for a rule that a person put together: it can name a price
    slippage      the run at 0, 2 and 3 times its slippage, and the slippage at which it only equals holding; where orders pay by their size, the run
                  at 0, half and twice that cost
    capital       by their size only: from which capital on it only equals holding (_capital)
    random        its trades on random days

A method of the application is not run twice: the automatic tests of the program do that for each of them. A check that was stopped, or
that could not be made, is "unknown", never "ok"."""
from __future__ import annotations

import logging
import math
from collections import Counter
from dataclasses import dataclass, field
from functools import cached_property
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence, Tuple

from backtesting import history, simulation, summary
from backtesting.analyzer import referee, robust as robustness, trades as trade_rows, trust
from backtesting.analyzer.caveats import interest_caveats, money_fund_caveats, money_fund_note
from backtesting.analyzer.lookahead import choose_cuts, cut_plan, level_changes, level_unknown
from backtesting.analyzer.sweep_stats import active_returns
from backtesting.broker import market_rules
from backtesting.broker.trade_costs import largest
from backtesting.data.actions import COMPANY
from backtesting.engine import RunCancelled
from backtesting.history.attempts import Tried, tried
from backtesting.run_costs import make_broker_config
from backtesting.simulation import Simulation, account_settings
from core.texts import msg

logger = logging.getLogger(__name__)

OTHER_SLIPPAGE = (0, 2, 3)                       # times the run's own
#: Of the cost by size, times the estimate (不计, 一半, 照估计, 两倍); the run itself is one of them and is not made again.
COST_TIMES = (0.0, 0.5, 1.0, 2.0)
#: No order larger than this part of a usual day is judged: it does not fill in a day.
MOST_OF_A_DAY = 0.10
#: Steps of the look-ahead test besides its dates: every day as the last one, and the level of the prices.
AT_ONCE = 2
#: Up to this share of the orders of a run may come from rounding when the level of the prices changes.
FEW_CHANGED = 0.05
#: For a run without slippage: what it could bear.
SLIPPAGE_STEPS = (0.0005, 0.001, 0.0015)


def refereed(found: Simulation, plan) -> Optional[referee.RefereeReport]:
    """The books and the fills worked out by the second program; None when it does not know the fees of the run (a request of an older
    page, whose sell rate holds the stamp duty), or could not do it."""
    if plan.broker.get("sell_rate_includes"):
        return None
    try:
        return referee.check(found.record, found.market, config=account_settings(make_broker_config(plan.broker)), capital=plan.capital, spec=plan.method.rule)
    except Exception:
        logger.exception("[Backtest] the second program could not read run %s", plan.run_id)
        return None


def beyond_same(found: Simulation) -> Optional[List[float]]:
    """Per session what a run earned beyond holding the same exposure; None when it bought nothing or that cannot be worked out."""
    return None if not found.bought or found.same is None else active_returns(found.curve, found.same)


def counted(plan, found: Simulation, attempt: Tuple[Any, Any], note: bool = True) -> Tried:
    """This run written down as a try (``attempt``: run_plan.attempt_of), and how many there are on its stock and period now. ``note`` False: it was
    written down before, as when the checks of a kept run are made up."""
    days = found.record["dates"]
    if not days:
        return Tried()
    try:
        active = beyond_same(found)
        result = (None, None) if active is None else (robustness.daily_sharpe(active), len(active))
        if note:
            history.note_attempt(plan.symbol.ticker, days[0], days[-1], *attempt, *result)
        known = tried(plan.symbol.ticker, days[0], days[-1], *attempt)
        return known._replace(stocks=max(known.stocks, plan.beside))
    except Exception as exc:                     # the count is an extra: a run does not fail for it
        logger.warning("[Backtest] the attempt could not be counted (%s)", type(exc).__name__)
        return Tried(stocks=plan.beside)


@dataclass
class Checks:
    """What is known so far about one run."""

    plan: Any
    found: Simulation
    core: Mapping[str, Any]
    report: Optional[referee.RefereeReport]
    tried: Tried
    later: bool = True                           # whether anything is checked afterwards
    repeats: Optional[bool] = None
    repeat_changed: Sequence[Mapping[str, Any]] = ()
    days: Dict[str, int] = field(default_factory=dict)             # date of the look-ahead test -> how many runs it takes
    cuts: Dict[str, int] = field(default_factory=dict)             # date -> how many of its runs are done
    changed: List[Tuple[str, Sequence[Mapping[str, Any]]]] = field(default_factory=list)          # what other prices after a date changed
    #: The same where everything after the date was gone. It counts beside the others; by itself it is a question about the calendar, once a run
    #: with other prices to the very end (``full``) has shown that no later price is behind it (DECISIONS 44).
    gone: List[Tuple[str, Sequence[Mapping[str, Any]]]] = field(default_factory=list)
    full: List[str] = field(default_factory=list)
    broken: List[Tuple[str, str]] = field(default_factory=list)                        # (date, how it failed without the later bars)
    columns: List[str] = field(default_factory=list)               # dates on which an own column changed, and no order
    every: Optional[int] = None                                    # how many days were the last one known; None: not told yet
    level: Optional[Mapping[str, Any]] = None                      # the row "level" of the process
    reruns: List[Tuple[float, float]] = field(default_factory=list)                    # (slippage, or times the cost by size; total return)
    paid: Dict[float, Tuple[float, float]] = field(default_factory=dict)               # by size: times -> what its spread and its push came to
    capital_text: Optional[str] = None                                                 # by size: from which capital on it only equals holding
    robust: Optional[Dict[str, Any]] = None
    done: int = 0
    state: str = "waiting"                       # waiting, running, done, stopped

    def __post_init__(self):
        record, method = self.found.record, self.plan.method
        if not self.later:
            self.state, self.steps = "done", []
            return
        self.own = method.code is not None
        if self.own:
            self.days = dict(Counter(day for day, _, _ in cut_plan(choose_cuts(record, self.found.market.sessions), self.plan.start)))
        slip, self.by_size = float(self.plan.broker.get("slippage_pct") or 0), self.plan.broker.get("cost_model") == "size"
        self.slippage = [slip * times for times in OTHER_SLIPPAGE] if slip else list(SLIPPAGE_STEPS)
        if self.by_size:
            slip = float(self.plan.broker["cost_times"])
            self.slippage = [times for times in COST_TIMES if times != slip]
            self.paid[slip] = _paid(self.found)
        elif self.plan.broker.get("cost_model") == "none":
            self.slippage = []
        self.reruns.append((slip, self.found.total))
        self.steps = (["slippage"] * len(self.slippage) + ["capital"] * (self.by_size and not method.single) if self.found.bought else []) + ["random"]
        if self._names_prices:
            self.steps.insert(0, "level")

    @cached_property
    def _names_prices(self) -> bool:
        """A rule that a person put together, on prices adjusted to today whose level nobody knew at the time."""
        method, record = self.plan.method, self.found.record
        return self.later and self._a_rule and record["price_mode"] == "qfq" and self.found.bought and level_unknown(self.found.market, self.plan.start) is not None

    @property
    def _a_rule(self) -> bool:
        return self.plan.method.rule is not None and self.plan.method.info.get("kind") != "preset"

    @cached_property
    def chance(self) -> Optional[float]:
        """The chance that the method beats the same exposure at all, after the luck of the best of all tries."""
        active = beyond_same(self.found)
        return None if active is None else robustness.chance_of(active, self.tried.count, self.tried.spread)

    @property
    def total(self) -> int:
        return (1 + sum(self.days.values()) + AT_ONCE if self.later and self.plan.method.code is not None else 0) + len(self.steps)

    @property
    def running(self) -> bool:
        return self.state in ("waiting", "running")

    def told(self) -> Optional[Dict[str, Any]]:
        """``checks`` of a snapshot."""
        return {"state": self.state, "done": self.done, "total": self.total} if self.total else None

    # -- what came in ------------------------------------------------------- #

    def answer(self, row: Mapping[str, Any]) -> None:
        """A row of the process that runs own Python: the repetition, or one run of the look-ahead test."""
        self.state = "running"
        self.done += not row.get("extra")        # a date that "days" pointed at was not planned
        if row["type"] == "repeat":
            self.repeats, self.repeat_changed = bool(row["same"]), row["differences"] or ()
            if not self.repeats:                 # nothing can be said about the dates then
                self.done += sum(self.days.values()) + AT_ONCE
        elif row["type"] == "days":
            self.every = row["tested"]
        elif row["type"] == "level":
            self.level = row
        elif row["type"] == "cut":
            if not row.get("extra"):
                self.cuts[row["day"]] = self.cuts.get(row["day"], 0) + 1
            other, gone = (row["day"], list(row["differences"] or ())), row.get("how") == "removed"
            if row.get("full"):
                self.full.append(row["day"])
            if other[1] or row.get("problem") or gone and row.get("columns"):
                found = self.gone if gone else self.changed
                if other not in found:           # all ways of taking the later bars away find the same
                    found.append(other)
                    found.sort(key=lambda item: item[0])
            elif row.get("columns") and row["day"] not in self.columns:
                self.columns.append(row["day"])
            if row.get("problem"):               # it fails only without the later days: it needs them
                self.broken.append((row["day"], row["problem"]["message"]))

    def levelled(self, row: Optional[Mapping[str, Any]]) -> None:
        """The answer of ``level`` for a rule; None: it was stopped."""
        self.state, self.level = "running", row
        self.done += 1

    def slipped(self, slip: float, total: Optional[float]) -> None:
        self.done += 1
        if total is not None:
            self.reruns.append((slip, total))

    # -- what is said ------------------------------------------------------- #

    def trust(self) -> Dict[str, Any]:
        method, found, level = self.plan.method, self.found, self.level or {}
        looked, waits = None, self.running and self.later and (method.code is not None or self._names_prices and self.level is None)
        few = 0 < level.get("changed", 0) <= FEW_CHANGED * level.get("orders", 0) or bool(level.get("rounding"))
        if self.later and method.code is not None:
            done = sum(self.cuts.get(day, 0) >= runs for day, runs in self.days.items())
            whole = done >= len(self.days) and self.every is not None and self.level is not None
            # What only the missing days changed is future data when other prices change something too; alone it is not, when that was looked at.
            changed = sorted([*self.changed, *self.gone], key=lambda item: item[0]) if self.changed or self.columns else []
            looked = trust.LookAhead(len(self.days), done, changed, not self.running or whole, whole=whole and (not self.gone or bool(self.full)),
                                     days=self.every or 0, times=level.get("times"), level=level.get("differences") or (), columns=self.columns, few=few,
                                     rounding=bool(level.get("rounding")), calendar=[] if changed else [day for day, _ in self.gone])
        elif self._names_prices:
            looked = trust.LookAhead(0, 0, finished=not self.running or self.level is not None, whole=self.level is not None, few=few,
                                     times=level_unknown(found.market, self.plan.start), level=level.get("differences") or ())
        events = self._events()
        panel = trust.build_trust(
            core=self.core, bought=found.bought, data=found.market.checks, events=len(events), halted=self._halted(), report=self.report,
            announced=any(COMPANY in action.sources for action in events),
            built_in=method.code is None, lookahead=looked, repeats=self.repeats, repeat_changed=self.repeat_changed,
            running=(self.done, self.total) if waits else None,
            single=method.single, sold=any(fill["side"] == "sell" and fill["phase"] != "end" for fill in found.record["fills"]),
            unfilled=len(found.record["unfilled"]), unseen=getattr(self.plan, "unseen", None), tries=self.tried.settings,
            stocks=self.tried.stocks, chance=self.chance,
            sign=summary.CURRENCY_SYMBOLS.get(found.currency, ""), market=self.plan.symbol.market, lot=typed_lot(self.plan, found.market), rule=self._a_rule,
            typed=method.typed_days, price=found.price_label, elsewhere=self.tried.elsewhere)
        looked_at = next(check for check in panel["checks"] if check["id"] == "lookahead")
        failed = [{"date": day, "text": msg("没有 {day} 之后的行情，策略就运行不下去：{why}", day=day, why=why)} for day, why in self.broken]
        # An order that two of the days change is told once.
        looked_at["evidence"] = list({(row["date"], row["text"]): row for row in [*failed, *(looked_at["evidence"] or ())]}.values())
        # What makes a figure another than it seems stands beside it: interest that no method earned, income that is not in the price.
        for remark in [*interest_caveats(found.record, found.currency), *money_fund_caveats(found.market.checks)]:
            panel["text"] = remark["text"] + panel["text"]
        missing = no_dividends(found.market, found.dividends_known) if found.bought else None
        if missing is not None:                              # the page prints the one or the other
            panel["text"], panel["reason"] = missing + panel["text"], missing + panel["reason"]
        return panel

    def _events(self) -> List[Any]:
        """The corporate actions of the period."""
        dates = self.found.record["dates"]
        return [action for action in self.found.market.actions if dates and dates[0] <= action.ex_date <= dates[-1]]

    def _halted(self) -> int:
        traded = set(self.found.market.raw.index.strftime("%Y-%m-%d"))
        return sum(day not in traded for day in self.found.record["dates"])

    def costs(self) -> Dict[str, Any]:
        """Costs of the pages contract with the runs at other slippage, once all of them are there."""
        costs, own = dict(self.found.costs), float(self.plan.broker.get("slippage_pct") or 0)
        known = dict(self.reruns)
        if self.plan.broker.get("cost_model"):                       # by size, or none at all
            if self.later and self.found.bought and self.by_size and len(known) > len(self.slippage):
                costs["by_slippage"] = [{"times": times, "total_return": round(total, 6)} for times, total in sorted(known.items())]
                costs["break_even_text"] = self.capital_text
            return costs
        if self.later and self.found.bought and len(known) > len(self.slippage):
            if own:
                costs["by_slippage"] = [{"times": times, "total_return": round(known[own * times], 6)} for times in range(4) if own * times in known]
            hold = self.found.compared
            level = robustness.break_even_slippage(self.reruns, hold)
            costs["break_even_slippage"] = None if level is None or not math.isfinite(level) else round(level, 6)
            if hold is not None and not self.plan.method.single:
                costs["break_even_text"] = _break_even_text(costs["break_even_slippage"], known.get(0.0), hold, None if self.found.held["usable"] else self.found.price_label)
        return costs

    def work_out_robust(self) -> None:
        """The random days and the probabilities."""
        found, record = self.found, self.found.record
        factors = found.market.factors if record["price_mode"] != "" else 1.0
        bars = (found.market.raw["open"] * factors)[found.market.raw.index >= record["dates"][0]] if record["dates"] else []
        self.robust = robustness.robust(
            found.curve.excess, found.trades, [day.strftime("%Y-%m-%d") for day in getattr(bars, "index", ())], list(bars),
            trade_rows.shares_at_entry(record, found.trades), tries=self.tried.settings, stocks=self.tried.stocks, chance=self.chance,
            single=self.plan.method.single)
        self.done += 1

    def parts(self) -> Dict[str, Any]:
        """The parts of the result that the checks change."""
        return {"trust": self.trust(), "costs": self.costs(), "robust": self.robust}

    def stopped(self) -> "Checks":
        """The same, as it stands when nothing more is checked."""
        self.state = "stopped" if self.done < self.total else "done"
        return self


def no_dividends(market: Any, known: bool) -> Optional[str]:
    """That nobody knows the dividends of the days (``known`` False: Simulation.dividends_known); None when they are known, and for a money market fund,
    which has a sentence of its own."""
    return None if known or money_fund_note(market.checks) is not None else msg("没有这段时间的分红数据，这里的收益都不含分红。")


def _break_even_text(level: Optional[float], free: Optional[float], hold: float, price: Optional[str] = None) -> Optional[str]:
    """The sentence for the slippage at which a method only equals holding (``price``: the stock by itself, called so), or for why there is none.
    ``free``: its return without slippage."""
    if level is not None:
        rate = f"{level * 100:.3g}%"
        return msg("每边滑点到 {rate} 时，就和{price}打平。", rate=rate, price=price) if price else msg("每边滑点到 {rate} 时，就和一直持有打平。", rate=rate)
    if free is None:
        return None
    if free > hold:
        return msg("买卖很少，滑点再大也几乎不改变结果。")
    return msg("没有滑点时也没有跑赢{price}，所以没有打平的那一点。", price=price) if price else msg("没有滑点时也没有跑赢一直持有，所以没有打平的那一点。")


def _paid(found: Simulation) -> Tuple[float, float]:
    """What the spread and the own push of all orders came to."""
    paid = trade_rows.spread_and_impact(found.record["fills"])
    return paid.get("spread_cost", 0.0), paid.get("impact_cost", 0.0)


def _capital(checks: Checks, rerun: Callable[..., Optional[Simulation]]) -> Optional[str]:
    """From about which capital on the method only equals holding, a sentence; None when there is nothing to compare with, when the size does not
    matter, or when what it is ahead is less than the spread alone.

    ``largest`` estimates it from the run without these costs and the one with them. That amount, at most the one whose largest order is a tenth of a
    usual day, is run once; from that run the estimate is made again, much nearer to it than from far below or above."""
    found, plan, goal, known = checks.found, checks.plan, checks.found.compared, dict(checks.reruns)
    times = float(plan.broker["cost_times"]) or 1.0
    if goal is None or 0.0 not in known or times not in known or min(goal, *known.values()) <= -1:
        return None
    price = None if found.held["usable"] else found.price_label
    if known[0.0] <= goal:
        return msg("不算点差和冲击，它也没有跑赢{price}。", price=price) if price else msg("不算点差和冲击，它也没有跑赢一直持有。")
    amount = largest(plan.capital, known[0.0], known[times], goal, *checks.paid[times])
    if amount is None or not amount.is_finite():
        return None
    share = trade_rows.largest_share(found.record, found.market)
    most = plan.capital * MOST_OF_A_DAY / share if share else math.inf
    if known[times] > goal:
        most = max(most, plan.capital)
    asked = _round(min(float(amount), most))
    tried = rerun({"cost_times": times}, asked)
    if tried is None:
        return None
    if not tried.bought or tried.total <= -1:                 # it does not pay for one lot
        return None
    again = largest(asked, known[0.0], tried.total, goal, *_paid(tried))
    amount = amount if again is None or not again.is_finite() else again
    if float(amount) >= most and tried.total > goal:
        return msg("本金到 {amount} 还没有被吃光。", amount=summary.money(_round(most), found.currency))
    said = summary.money(_round(min(float(amount), most)), found.currency)
    return msg("按这段时间估算，本金到 {amount} 左右，比{price}多赚的部分就被成本吃光了。只能看个大概。", amount=said, price=price) if price else \
        msg("按这段时间估算，本金到 {amount} 左右，比一直持有多赚的部分就被成本吃光了。只能看个大概。", amount=said)


def _round(amount: float) -> float:
    """Two digits: 1,312,345 is 1,300,000. It is an estimate."""
    return float(f"{amount:.2g}")


def typed_lot(plan, market) -> Optional[trust.Lot]:
    """The shares of a lot that the person typed and what the exchange takes; None when nothing was typed."""
    typed, symbol = plan.broker.get("lot_size"), plan.symbol
    if typed is None:
        return None
    rule = market_rules.lot_rule(symbol.ticker, plan.market_code, None, market.facts)
    return trust.Lot(int(typed), rule.minimum, rule.step)


def rule_at_other_levels(checks: Checks, should_stop: Callable[[], bool]) -> Optional[Dict[str, Any]]:
    """The answer of lookahead.level_changes for a rule: whether its orders go by the level of the prices. None when it was stopped."""
    plan, found = checks.plan, checks.found

    def run(market, capital, **settings):
        config = make_broker_config(plan.broker)
        for name, value in settings.items():
            setattr(config, name, value)
        return simulation.in_process(plan.strategy_cls, plan.strategy_kwargs, market, start=plan.start, end=plan.end, capital=capital, config=config, mode="qfq",
                                     label=plan.label, symbol=plan.symbol, currency=plan.symbol.currency, warmup=plan.warmup, should_stop=should_stop).record
    try:
        return level_changes(run, found.market, plan.start, plan.capital)
    except RunCancelled:
        return None


def slippage_steps(checks: Checks, rerun: Callable[..., Optional[Simulation]], should_stop: Callable[[], bool], tell: Callable[[], None]) -> bool:
    """The level of the prices (for a rule), the runs at other slippage and the random days; ``rerun(changes of the account, capital=None)`` makes the run
    once more. False when it was stopped."""
    slippage = iter(checks.slippage)
    for step in checks.steps:
        if should_stop():
            return False
        if step == "level":
            row = rule_at_other_levels(checks, should_stop)
            if row is None:
                return False
            checks.levelled(row)
        elif step == "random":
            checks.work_out_robust()
        elif step == "capital":
            checks.capital_text = _capital(checks, rerun)
            if should_stop():
                return False
            checks.done += 1
        else:
            slip = next(slippage)
            again = rerun({"cost_times" if checks.by_size else "slippage_pct": slip})
            if again is None and should_stop():
                return False
            if again is not None and checks.by_size:
                checks.paid[slip] = _paid(again)
            checks.slipped(slip, None if again is None else again.total)
        tell()
    return True
