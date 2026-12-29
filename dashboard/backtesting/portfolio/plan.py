"""From a request with several stocks to a plan, and what can be said before the run.

    plan = plan_of(planner, spec)                    everything resolved but the prices; a UserError says what is wrong
    capital_for(plan, dearest_lots(...))             the automatic capital: every part pays two of the dearest lots of the period
    look(plan, now) -> PortfolioPreflight            reads only what is stored: nothing is downloaded or written

Capital: the first of 1, 2, 5 x 10^k that is enough, from LEAST_CAPITAL to MOST_CAPITAL. Enough: every place of the method pays two of the dearest lots
of the period, and whole lots leave so little of the parts that 买入后不动 can be compared with (compare.hold_state). A typed one is never changed: when
it does not always pay a lot of a stock, that is said before the run, with the stocks and the capital that would do."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

import numpy as np
import pandas as pd

from backtesting import simulation, storage, summary
from backtesting.analyzer.measures import HOLD_SHARE
from backtesting.broker.market_rules import LotRule
from backtesting.broker.simulated import BrokerConfig
from backtesting.contracts import MarketData
from backtesting.data.repository import BarsUnavailableError
from backtesting.data.symbols import Symbol
from backtesting.portfolio import methods
from backtesting.portfolio.calendar import account_days, base_day
from backtesting.portfolio.contracts import Decide, Holding, Schedule
from backtesting.portfolio.engine import SPENT_BY, home_of
from backtesting.portfolio.rates import RateMissing, Rates, load as load_rates
from backtesting.portfolio.spec import PortfolioSpec
from backtesting.run_costs import COST_BARS, DEFAULT_SLIPPAGE, check_broker, make_broker_config, named_model
from backtesting.run_plan import Planner, account_settings, display_names, new_run_id, years_before
from backtesting.run_settings import DEFAULT_CAPITAL
from backtesting.run_spec import PERIOD_YEARS, UserError, planning
from core.texts import msg

#: As for one stock: below it the smallest commission decides the result. It also stands in the answer until there are prices.
LEAST_CAPITAL, MOST_CAPITAL = int(DEFAULT_CAPITAL), 10_000_000
LOTS = 2
#: What the parts of the hold line have to spend at its first opens for the automatic capital: a little more than what makes the line usable.
SPENT_ENOUGH = HOLD_SHARE + 0.01
#: Fees and costs of a purchase, about.
_WITH_COSTS = 1.003


@dataclass(frozen=True)
class Listed:
    """A stock of the list before its prices are read."""
    symbol: Symbol
    name: Optional[str]

    @property
    def ticker(self) -> str:
        return self.symbol.ticker

    @property
    def shown(self) -> str:
        return self.name or self.symbol.code


@dataclass
class PortfolioPlan:
    run_id: str
    stocks: List[Listed]
    weights: Dict[str, float]                    # the parts of 各买一样多 and 固定比例; for the methods that choose equal ones: those of the line 买入后不动
    typed: bool                                  # 固定比例
    method: Dict[str, Any]                       # as the second program takes it: {"kind": "fixed", "weights"}, {"kind": "top", ...}, {"kind": "above", "days"}
    schedule: Schedule
    period: str
    start: str
    end: str
    open_end: bool                               # the period ends with the data
    capital: Optional[float]                     # None: automatic, until the prices are there
    broker: Dict[str, Dict[str, Any]]            # BrokerConfig kwargs by market
    exchange_cost: float
    leave_small: float
    benchmark: str                               # auto none IDX:...
    index: Optional[str]
    demo: bool
    asked: Dict[str, Any] = field(default_factory=dict)
    capital_auto: bool = False

    @property
    def tickers(self) -> List[str]:
        return [stock.ticker for stock in self.stocks]

    @property
    def places(self) -> List[str]:
        """The markets of the list, CN HK US."""
        return [place for place in ("CN", "HK", "US") if any(stock.symbol.market == place for stock in self.stocks)]

    @property
    def home(self) -> str:
        return home_of([stock.symbol for stock in self.stocks])

    @property
    def mixed(self) -> bool:
        return len({stock.symbol.currency for stock in self.stocks}) > 1

    @property
    def chooses(self) -> bool:
        return self.method["kind"] != "fixed"

    @property
    def warmup(self) -> int:
        """Bars before the start: what the method looks back on the first evening, and what the first costs need."""
        return max(COST_BARS, self.method.get("lookback", 0) + 1, self.method.get("days", 0), self.method.get("trend", 0))

    def slot(self, ticker: str) -> float:
        """The part of the capital that a stock gets when the method holds it."""
        if self.method["kind"] == "score":
            return min(self.method["cap"], self.method["exposure"] / self.method["count"])
        return {"top": lambda: 1 / self.method["count"], "above": lambda: 1 / len(self.stocks)}.get(self.method["kind"], lambda: self.weights[ticker])()

    def configs(self) -> Dict[str, BrokerConfig]:
        return {place: make_broker_config(broker) for place, broker in self.broker.items()}

    def decide(self, days) -> Decide:
        """The method, deciding on ``days``."""
        kind = self.method["kind"]
        if kind == "score":
            return methods.score(days, **{k: v for k, v in self.method.items() if k != "kind"})
        if kind == "code":
            raise ValueError("A Python portfolio method needs a checked decision table")
        if kind == "top":
            return methods.top(self.method["count"], self.method["lookback"], days, self.method["skip_falling"])
        if kind == "above":
            return methods.above(self.method["days"], days)
        return methods.band(self.weights, self.schedule.band) if self.schedule.band else methods.fixed(self.weights, days)


@planning
def plan_of(planner: Planner, spec: PortfolioSpec, *, run_id: Optional[str] = None) -> PortfolioPlan:
    demo = storage.demo_mode()
    stocks = _stocks(planner, spec, demo)
    typed = any(stock.weight is not None for stock in spec.stocks)
    weights = {stock.ticker: float(asked.weight) if typed else 1 / len(stocks) for stock, asked in zip(stocks, spec.stocks)}
    kind = spec.method.kind
    method = {"kind": "fixed", "weights": weights} if kind == "fixed" else spec.method.model_dump()
    start, end = _window(planner.today(), spec)
    band = float(spec.schedule.band or 0)
    plan = PortfolioPlan(
        run_id=run_id or new_run_id(), stocks=stocks, weights=weights, typed=typed, method=method, schedule=Schedule(spec.schedule.every, band),
        period=spec.period, start=start.isoformat(), end=end.isoformat(), open_end=not (spec.period == "custom" and spec.end_date),
        capital=None if spec.capital is None else float(spec.capital), capital_auto=spec.capital is None,
        broker={place: _broker(spec, place) for place in ("CN", "HK", "US")}, exchange_cost=float(spec.costs.exchange_cost),
        leave_small=0.0 if band else float(spec.leave_small), benchmark=spec.benchmark, index=None, demo=demo, asked=_asked(spec, stocks))
    plan.index = _index(planner, plan)
    return plan


def _asked(spec: PortfolioSpec, stocks: List[Listed]) -> Dict[str, Any]:
    """The body as it was sent, with every stock by its whole ticker: 600519 is SHA:600519, as everywhere in the answers."""
    sent = spec.model_dump(mode="json", exclude_unset=True)
    return {**sent, "stocks": [{**row, "ticker": stock.ticker} for row, stock in zip(sent["stocks"], stocks)]}


def _stocks(planner: Planner, spec: PortfolioSpec, demo: bool) -> List[Listed]:
    found, names = [], {}
    for asked in spec.stocks:
        try:
            symbol, name = planner.symbol_of(asked.ticker, demo)
        except UserError as exc:
            raise UserError(exc.message, exc.status, field="stocks") from None
        if any(symbol.ticker == other.ticker for other in found):
            raise UserError(msg("{name} 在名单里有两次，留一次就够了。", name=display_names([symbol.ticker])[symbol.ticker] or symbol.code), field="stocks")
        found.append(symbol)
        names[symbol.ticker] = name
    known = {} if demo else display_names([symbol.ticker for symbol in found])                          # each source is opened once for all of them
    return [Listed(symbol, names[symbol.ticker] or known.get(symbol.ticker)) for symbol in found]


def _window(today: date, spec: PortfolioSpec) -> Tuple[date, date]:
    if spec.period == "custom":
        if not spec.start_date:
            raise UserError(msg("自定义区间需要开始日期 (start_date)"), field="start_date")
        start, end = date.fromisoformat(spec.start_date), min(date.fromisoformat(spec.end_date) if spec.end_date else today, today)
    elif spec.start_date or spec.end_date:
        raise UserError(msg("区间 {period} 按今天自动计算；要指定日期请把 period 设为 custom", period=spec.period), field="period")
    else:
        start, end = years_before(today, PERIOD_YEARS[spec.period]), today
    if start >= end:
        raise UserError(msg("开始日期 {start} 必须早于结束日期 {end}", start=start, end=end), field="start_date")
    return start, end


def _broker(spec: PortfolioSpec, place: str) -> Dict[str, Any]:
    """The settings of a market. Rights issues are not taken, and there is no interest on cash."""
    own = spec.costs.by_market.get(place)
    given = {key: getattr(own, key) if own is not None else None for key in ("commission_buy", "commission_sell", "min_commission", "dividend_tax")}
    account = account_settings({"dividend_tax": given.pop("dividend_tax")}, place)
    broker = {**given, "slippage_pct": DEFAULT_SLIPPAGE, "market": "auto", **account, "rights": "skip", **named_model(spec.costs)}
    check_broker(broker)
    return broker


def _index(planner: Planner, plan: PortfolioPlan) -> Optional[str]:
    from backtesting.portfolio.compare import usual_index
    choice = (plan.benchmark or "auto").strip()
    usual = usual_index([Holding(stock.ticker, stock.shown, stock.symbol.currency, stock.symbol.market, None) for stock in plan.stocks])          # type: ignore[arg-type]
    index = usual if choice.lower() == "auto" else planner._benchmark(choice, plan.stocks[0].symbol)              # a choice that is none is refused, demo or not
    return None if plan.demo else index


# ------------------------------------------------------------------ #
#  Capital and lots
# ------------------------------------------------------------------ #

@dataclass(frozen=True)
class DearLot:
    """The dearest lot of a stock in the period and its cheapest one, in home money at the rate of the day; and a share at the first open at which the hold
    line can buy it (None: it has no bar in the first SPENT_BY days)."""
    money: Decimal
    day: str
    least: Optional[Decimal] = None
    least_day: str = ""
    begin: Optional[Decimal] = None
    rule: Optional[LotRule] = None


def dearest_lots(plan: PortfolioPlan, stocks: Sequence[Holding], rates: Rates) -> Dict[str, Optional[DearLot]]:
    """Of every stock, from the evening of the first decision on."""
    first = base_day(stocks, plan.start) if stocks else plan.start
    opening = [day for day in account_days(stocks) if first < day <= plan.end][:SPENT_BY] if stocks else []
    return {stock.ticker: _dearest(plan, stock, rates, first, opening) for stock in stocks}


def _dearest(plan: PortfolioPlan, stock: Holding, rates: Rates, first: str, opening: Sequence[str]) -> Optional[DearLot]:
    """At the closes from ``first`` to the end of the period; None when it has no price there. ``opening``: the days on which the hold line buys."""
    raw = stock.market.raw
    closes = raw["close"][(raw.index >= pd.Timestamp(first)) & (raw.index <= pd.Timestamp(plan.end))]
    if not len(closes):
        return None
    config = make_broker_config(plan.broker[stock.place])
    config.know(stock.ticker, stock.market.facts)
    rate = (lambda day: Decimal(1)) if stock.currency == plan.home else _last_known(rates, stock.currency)
    days = closes.index.strftime("%Y-%m-%d").tolist()
    values = closes.to_numpy() if stock.currency == plan.home else closes.to_numpy() * np.array([float(rate(day)) for day in days])
    most, least, rule = int(values.argmax()), int(values.argmin()), config.lot_rule_for(stock.ticker)
    a_lot = lambda at: rule.minimum * Decimal(str(float(closes.iloc[at]))) * rate(days[at])                                                # noqa: E731
    bought = next((day for day in days if opening and opening[0] <= day <= opening[-1]), None)
    begin = None if bought is None else Decimal(str(float(raw["open"].loc[bought]))) * rate(bought)
    return DearLot(a_lot(most), days[most], a_lot(least), days[least], begin, rule)


def _last_known(rates: Rates, currency: str):
    """The rate of a day; of one that has none yet the newest there is: this is an estimate, the run itself asks for it."""
    def on(day: str) -> Decimal:
        try:
            return rates.on(currency, day)
        except RateMissing:
            return rates.on(currency, rates.dates[-1] if day > rates.dates[-1] else rates.dates[0])
    return on


def _spent(plan: PortfolioPlan, lots: Mapping[str, Optional[DearLot]], capital: float) -> float:
    """How much of its parts the line 买入后不动 spends at its first opens, about: the rest makes no whole lot."""
    whole = paid = 0.0
    for ticker, lot in lots.items():
        part = plan.weights[ticker] * capital
        if lot is not None and lot.begin is not None and lot.rule is not None and part > 0:
            share = float(lot.begin) * _WITH_COSTS
            whole, paid = whole + part, paid + lot.rule.round_buy(part / share) * share
    return paid / whole if whole else 1.0


def capital_for(plan: PortfolioPlan, lots: Mapping[str, Optional[DearLot]]) -> float:
    need = max((float(LOTS * lot.money) / plan.slot(ticker) for ticker, lot in lots.items() if lot is not None and plan.slot(ticker) > 0), default=0.0)
    round_ones = [step * 10 ** power for power in range(12) for step in (1, 2, 5)]
    pays = [capital for capital in round_ones if max(need * (1 - 1e-12), LEAST_CAPITAL) <= capital <= MOST_CAPITAL] or [MOST_CAPITAL]
    return float(next((capital for capital in pays if _spent(plan, lots, capital) >= SPENT_ENOUGH), max(pays, key=lambda capital: _spent(plan, lots, capital))))


def _too_dear(plan: PortfolioPlan, capital: float, lots: Mapping[str, Optional[DearLot]], names: Mapping[str, str]) -> Optional[Dict[str, Any]]:
    """The note about stocks of which the capital does not pay a lot on the dearest day: on others it may. The page can take them off the list."""
    short = [ticker for ticker, lot in lots.items() if lot is not None and 0 < plan.slot(ticker) * capital < lot.money]
    if not short:
        return None
    money = lambda value: summary.money(float(value), plan.home)                                          # noqa: E731
    worst = max(short, key=lambda ticker: lots[ticker].money)
    said = dict(capital=money(capital), name=names[worst], lot=money(lots[worst].money), day=lots[worst].day, share=money(plan.slot(worst) * capital))
    least = lots[worst].least
    if len(short) > 1:
        text = msg("按 {capital} 本金，有 {count} 只在最贵的时候买不起一手：{names}。最贵的是{name}，一手最贵时要 {lot}（{day}），分到的只有 {share}。", count=len(short),
                   names=msg("、").join(names[ticker] for ticker in short), **said)
    elif least is not None and plan.slot(worst) * capital < least:
        text = msg("按 {capital} 本金，{name}一手最便宜时也要 {lot}（{day}），分到的只有 {share}，多半一直买不到。", **{**said, "lot": money(least), "day": lots[worst].least_day})
    else:
        text = msg("按 {capital} 本金，{name}一手最贵时要 {lot}（{day}），分到的只有 {share}，有些日子会买不到。", **said)
    helps = not plan.capital_auto and capital_for(plan, lots) > capital
    return note("lot", "warn", text, short, {"label": msg("用自动的本金"), "set": {"capital": None}} if helps else None)


def note(name: str, status: str, text: str, tickers: Sequence[str] = (), fix: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    return {"id": name, "status": status, "text": text, "tickers": list(tickers), "fix": fix}


# ------------------------------------------------------------------ #
#  Before the run
# ------------------------------------------------------------------ #

def _stored(plan: PortfolioPlan, stock: Listed, now) -> Optional[MarketData]:
    if plan.demo:
        from backtesting.demo import demo_market
        return demo_market(stock.ticker, plan.start, plan.end, plan.warmup, now() if now is not None else None)
    try:
        return simulation.stored(stock.symbol, "real", plan.start, plan.end, plan.warmup, now)
    except BarsUnavailableError:
        return None


def look(plan: PortfolioPlan, now=None) -> Dict[str, Any]:
    """PortfolioPreflight of the pages contract."""
    found = {stock.ticker: _stored(plan, stock, now) for stock in plan.stocks}
    names = {stock.ticker: stock.name or (found[stock.ticker].facts.name if found[stock.ticker] is not None and found[stock.ticker].facts else None) or stock.symbol.code
             for stock in plan.stocks}
    there = [Holding(stock.ticker, names[stock.ticker], stock.symbol.currency, stock.symbol.market, found[stock.ticker]) for stock in plan.stocks
             if found[stock.ticker] is not None]
    rates = load_rates() if plan.mixed else Rates()
    lots = dearest_lots(plan, there, rates)
    capital = capital_for(plan, lots) if plan.capital is None else plan.capital
    notes, missing = [], [ticker for ticker, market in found.items() if market is None]
    for stock in there:
        wrong, state = next((check.text for check in stock.market.checks if check.status == "bad"), None), _state(stock.market)
        if wrong and state == "ready":                       # what is wrong in bars that will be updated may be right afterwards
            notes.append(note("data", "bad", msg("{name} 的行情有问题：{why}请先在“看数据”里更新，或者去掉它。", name=stock.name, why=wrong), [stock.ticker]))
    if plan.method["kind"] == "code":
        notes.append(note("estimate", "unknown", msg("预检按等权估算每只股票能分到的本金。实际比例和首次调仓日由运行时的 weights 决定。")))
    notes.append(_too_dear(plan, capital, lots, names))
    if missing:
        notes.append(note("missing", "unknown", msg("行情还没下载，先不知道一手要多少钱。") if len(missing) == len(found) else
                          msg("{names}：行情还没下载，先不知道一手要多少钱。", names=msg("、").join(names[ticker] for ticker in missing))))
    kept = [item for item in notes if item is not None]

    def row(stock: Listed) -> Dict[str, Any]:
        market, lot = found[stock.ticker], lots.get(stock.ticker)
        first, last = (None, None) if market is None else (day.strftime("%Y-%m-%d") for day in (market.raw.index[0], market.raw.index[-1]))
        return {"ticker": stock.ticker, "name": names[stock.ticker], "currency": stock.symbol.currency, "state": "missing" if market is None else _state(market),
                "first": first, "last": last, "lot_money": None if lot is None else round(float(lot.money), 2), "lot_day": None if lot is None else lot.day,
                "part_money": round(plan.slot(stock.ticker) * capital, 2)}
    return {"ready": not any(item["status"] == "bad" for item in kept), "home": plan.home, "capital": capital, "capital_auto": plan.capital_auto,
            "first_decision": base_day(there, plan.start) if there else None, "stocks": [row(stock) for stock in plan.stocks], "notes": kept}


def _state(market: MarketData) -> str:
    coverage = market.coverage
    return "stale" if coverage is not None and (coverage.offline or getattr(coverage, "ends_early", False)) else "ready"
