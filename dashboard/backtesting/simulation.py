"""One simulation: the bars of a plan, the run on them, and what it is compared with. No history, no later checks.

    repository = open_repository(loader, now, told)          # the stored bars; its load_market gives contracts.MarketData
    found = in_process(cls, kwargs, market, ...)             # a built-in method, a rule or a built-in strategy
    payload = child_payload(source, ...)                     # Python somebody wrote: a process of its own (sandbox.run_job) runs it, and
    result = result_of_record(record, market, ...)           # its record gives the same engine.BacktestResult

A ``Simulation`` holds ``record`` (contracts.RunRecord) and ``market``, and from them, worked out when somebody asks:

    curve     measures.Curve of the run (the end valuation is in its last value)
    same      measures.Curve of the stock held every day for the run's average share; None when nothing could be compared
    hold      the Simulation of always holding: buying with everything from the first open on and keeping the shares, with the same costs,
              lots and prices; None when it never bought (``hold_reason`` says why)
    held      whether that account really held the stock, and in words why not (measures.holding_state)
    stock     measures.Curve of the stock by itself, dividends put back in, without lots and costs
    trades    the trades of the pages contract; ``costs`` what the run paid
    result    engine.BacktestResult of a run in this process, else None

``BacktestService.simulate`` is the one caller: it loads the bars, runs, and runs once more with a longer warm-up when an indicator
asked for it."""
from __future__ import annotations

import logging
import math
import types
from dataclasses import dataclass, field
from datetime import datetime
from functools import cached_property
from typing import Any, Callable, Dict, List, Mapping, Optional, Tuple

import pandas as pd

from backtesting import engine as engine_module, storage
from backtesting.analyzer import measures, trades as trade_rows
from backtesting.analyzer.caveats import money_fund_note
from backtesting.broker.cash_rates import cash_rate
from backtesting.broker.simulated import Terms
from backtesting.contracts import ActionsUnavailable, MarketData, RunRecord, as_day
from backtesting.data.repository import BarRepository, market_sha256
from backtesting.engine import BacktestEngine, BacktestResult, RunCancelled
from backtesting.strategies.base import Strategy, Trade

logger = logging.getLogger(__name__)

#: The rule of the comparison (DECISIONS 18): buy with all the capital at the first open that sells any (whole lots, fees included), on the
#: opens after it what a tenth of the volume left over, hold to the end.
SAME_STOCK_SPEC = {"entry": {"rule": "always"}, "exits": [], "position_pct": 100, "name": "一直持有"}


def dividends_known(market: MarketData, first: str, last: str) -> bool:
    """Whether the return of the stock from ``first`` to ``last`` has its dividends in it: somebody was asked for them, over all of these days. What was
    never asked for is not nothing (DECISIONS 65), and neither is what a money market fund earned, which is in no price."""
    known = getattr(market.coverage, "actions", None)
    if money_fund_note(market.checks) is not None:
        return False
    if known is None:                            # bars that somebody handed in with their events, and the demo
        return True
    span = known.get("asked_for")
    first = max(first, as_day(market.raw.index[0]))                      # a stock has no dividend before its first day
    return known["checked"] is not None and (span is None or span[0] <= first and span[1] >= min(last, as_day(market.raw.index[-1])))


@dataclass(eq=False)
class Simulation:
    """A finished run and what is worked out from it. Nothing in it is changed once it is made."""

    record: RunRecord
    market: MarketData                           # what the run read: the bars up to its end
    currency: str
    result: Any = None                           # engine.BacktestResult
    engine: Any = field(default=None, repr=False)                   # of a run in this process
    make_hold: Optional[Callable[["Simulation"], Tuple[Optional["Simulation"], Optional[str]]]] = field(default=None, repr=False)

    def rate(self, day: str) -> float:
        """The risk-free rate of the currency from the close of ``day`` on, a yearly fraction."""
        return cash_rate(self.currency, day)

    @cached_property
    def curve(self) -> measures.Curve:
        return measures.curve_of(self.record, self.rate)

    @cached_property
    def share(self) -> Optional[float]:
        """The average part of the account that was invested."""
        return measures.exposure(self.record)

    @cached_property
    def same(self) -> Optional[measures.Curve]:
        return measures.same_exposure(self.record, self.market, self.rate)

    @cached_property
    def trades(self) -> List[Dict[str, Any]]:
        return trade_rows.trades_of(self.record, self.market)

    @cached_property
    def costs(self) -> Dict[str, Any]:
        return trade_rows.costs(self.record, currency=self.currency, market=self.market)

    @cached_property
    def _held(self) -> Tuple[Optional["Simulation"], Optional[str]]:
        return self.make_hold(self) if self.make_hold is not None else (None, None)

    @property
    def hold(self) -> Optional["Simulation"]:
        return self._held[0]

    @cached_property
    def held(self) -> Dict[str, Any]:
        return measures.holding_state(self.hold.record, self.price_label) if self.hold is not None else {"usable": False}

    @cached_property
    def dividends_known(self) -> bool:
        """Whether the dividends of these days are in the figures; when not, none of them has any, the run's own included."""
        days = self.record["dates"]
        return not days or dividends_known(self.market, days[0], days[-1])

    @property
    def price_label(self) -> str:
        """What ``stock`` is called, in the table and in every sentence: 价格（含分红） or 价格（不含分红）."""
        return measures.price_label(self.dividends_known)

    @cached_property
    def stock(self) -> Optional[measures.Curve]:
        return measures.stock_curve(self.record, self.market, self.rate)

    @property
    def compared(self) -> Optional[float]:
        """The total return this run is judged against (measures.compared): of always holding, or of the stock by itself."""
        return self.hold.total if self.held["usable"] else self.stock.total if self.stock is not None else None

    @property
    def hold_reason(self) -> Optional[str]:
        """Why there is no comparison with holding, a sentence; None when there is one."""
        return self._held[1]

    @property
    def total(self) -> float:
        """The total return: final value against the capital."""
        return self.record["final_value"] / self.record["capital"] - 1

    @property
    def bought(self) -> bool:
        return any(fill["side"] == "buy" for fill in self.record["fills"])


# ------------------------------------------------------------------ #
#  Bars
# ------------------------------------------------------------------ #

class _Reporting:
    """A loader that says once that something is downloaded. Everything else is the loader's."""

    def __init__(self, loader, told: Callable[[], None]):
        self._loader, self._told, self.asked = loader, told, False

    def get_daily(self, *args, **kwargs):
        if not self.asked:
            self.asked = True
            self._told()
        return self._loader.get_daily(*args, **kwargs)

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        return getattr(self._loader, name)


def open_store():
    """The stored bars: the store of the engine, looked up when it is needed."""
    return engine_module.DataStore()


def open_repository(loader=None, now=None, told: Callable[[], None] = lambda: None) -> BarRepository:
    """The stored bars behind ``loader`` (None: the providers)."""
    if loader is None:
        from backtesting.data.loader import DataLoader
        loader = DataLoader(source="akshare", now=now)
    return BarRepository(store=open_store(), loader=_Reporting(loader, told), now=now)


def stored(symbol, mode: str, start: str, end: str, warmup: int, now=None) -> Optional[MarketData]:
    """What ``read`` gives from the stored bars alone: nothing is downloaded, written or created. None when nothing is stored yet."""
    with storage.for_reading():
        store = open_store()
    if getattr(store, "absent", False):
        return None
    return read(BarRepository(store=store, loader=object(), now=now), symbol, mode, start, end, max(warmup, 1), download=False)


def read(repository: BarRepository, symbol, mode: str, start: str, end: str, warmup: int, download: bool = True) -> MarketData:
    """The bars a run in this price mode reads.

    An adjusted series that the owner put in himself is taken as it is: no events are known for it, and only its days are checked. Prices as
    they were traded, with the events ignored ("" in the engine), can be had without the events; every other mode needs them."""
    if mode in ("qfq", "hfq") and repository._imported(symbol, mode, start, end):
        return repository.imported_market(symbol, start, end, mode, warmup_bars=warmup)
    try:
        return repository.load_market(symbol, start, end, warmup_bars=warmup, allow_download=download)
    except ActionsUnavailable:
        if mode != "":
            raise
        return repository.market_without_events(symbol, start, end, warmup_bars=warmup, allow_download=download)


def market_hash(market: MarketData) -> str:
    """repository.market_sha256 of the bars, events and sessions; worked out once per object."""
    known = market.__dict__.get("_sha256")
    if known is None:
        known = market.__dict__["_sha256"] = market_sha256(market.raw, market.actions, market.sessions)
    return known


def rows_before(market: MarketData, day: str) -> int:
    """How many bars there are before ``day``."""
    return int(market.raw.index.searchsorted(pd.Timestamp(day)))


# ------------------------------------------------------------------ #
#  Runs
# ------------------------------------------------------------------ #

def account_settings(config) -> Dict[str, Any]:
    """The fields of a BrokerConfig as the run record and a child process know them, without a fee table of its own."""
    return config.settings()


def in_process(strategy_cls, kwargs: Mapping[str, Any], market: MarketData, *, start: str, end: str, capital: float, config, mode: str,
               label: str, symbol, currency: str, warmup: int = 0, run_id: Optional[str] = None,
               progress: Optional[Callable[[str, Any], None]] = None, should_stop: Optional[Callable[[], bool]] = None, now=None) -> Simulation:
    """A run of a strategy class that belongs to the application, in this process."""
    engine = BacktestEngine(capital, config, use_cache=False, loader=object(), first_decision="before_start", run_id=run_id,
                            progress=progress, should_stop=should_stop, now=now)
    engine.add_data(label, start, end, adjust=mode, market=market, warmup=warmup, ticker=symbol)
    engine.add_strategy(strategy_cls, **kwargs)
    result = engine.run()
    if should_stop is not None and should_stop():
        raise RunCancelled("回测已取消")
    return Simulation(result.record(), result.markets[label], currency, result, engine)


def holding(found: Simulation, *, config, symbol, run_id: Optional[str] = None) -> Tuple[Simulation, bool]:
    """(the run of always holding over the same days as ``found``, whether it bought)."""
    from backtesting.strategies.rules import RuleStrategy
    record = found.record
    held = in_process(RuleStrategy, {"spec": dict(SAME_STOCK_SPEC)}, found.market, start=record["dates"][0], end=record["dates"][-1],
                      capital=record["capital"], config=config, mode=record["price_mode"], label=record["symbol"], symbol=symbol,
                      currency=found.currency, run_id=run_id)
    total = held.total
    if not math.isfinite(total):
        raise ArithmeticError("the comparison's total return is not finite")
    return held, held.bought


def lacking_warmup(record: RunRecord, start: str, loaded: int, most: int) -> Optional[int]:
    """The number of bars before ``start`` that would give every indicator a value on the first day, when ``loaded`` were not enough;
    None when they were. An indicator without any value asks for ``most``."""
    first = record["first_value"]
    if not first or loaded >= most:
        return None
    days = record["bar_dates"]
    base = max(sum(day < as_day(start) for day in days) - 1, 0)
    late = [None if day is None else days.index(day) - base for day in first.values()]
    if None in late:
        return most
    extra = max(late)
    return None if extra <= 0 else min(loaded + extra, most)


# ------------------------------------------------------------------ #
#  Own Python, in a process of its own
# ------------------------------------------------------------------ #

def child_payload(source: str, class_name: Optional[str], params: Mapping[str, Any], market: MarketData, *, start: str, end: str, capital: float,
                  config, mode: str, label: str, warmup: int, verify: bool = False, tasks=None) -> Dict[str, Any]:
    """What sandbox.run_job takes for a run of ``source`` with the account of ``config``."""
    from backtesting import sandbox
    return sandbox.run_payload(source, market, start, end, params=params, class_name=class_name, capital=capital, config=account_settings(config),
                               price_mode=mode, warmup=warmup, symbol=label, verify=verify, tasks=tasks)


@dataclass(frozen=True)
class Traits:
    """What the static check found out about a strategy that ran elsewhere."""
    remembers_prices: bool = True
    follows_events: bool = False                 # it defines on_corporate_action
    single_entry: bool = False


class _Account:
    """The account of a finished run as BacktestResult reads it, made from the record."""

    def __init__(self, record: RunRecord, config, facts):
        self.config, self.initial_cash = config, record["capital"]
        config.know(record["symbol"], facts)
        self.events, self.unfilled = record["events"], record["unfilled"]
        self.trades = _trades(record)
        rows = [(pd.Timestamp(row["date"]), row["total"], row["cash"], row["total"] - row["cash"]) for row in record["equity"]]
        if rows and any(fill["phase"] == "end" for fill in record["fills"]):
            rows[-1] = (rows[-1][0], record["final_value"], record["final_value"], 0.0)
        self.equity_curve = rows

    def terms(self, symbol: str) -> Terms:
        return Terms(symbol, self.config)

    @property
    def fee_assumptions(self) -> List[Tuple[str, str]]:
        found = {}
        for trade in self.trades:
            fees = self.config.fees_for(trade.symbol, trade.direction, trade.quantity, trade.price, trade.timestamp)
            if fees.assumed:
                found[(fees.market, str(trade.timestamp)[:10])] = None
        return list(found)


def _trades(record: RunRecord) -> List[Trade]:
    """The fills with the profit of every sale: income less fees, dividend tax and the part of the cost that was sold."""
    walk = sorted([(event["date"], 0, at, event) for at, event in enumerate(record["events"])]
                  + [(fill["date"], 1, at, fill) for at, fill in enumerate(record["fills"])], key=lambda item: item[:3])
    held: Dict[str, List[float]] = {}            # symbol -> [shares, what they cost]
    out = []
    for _, is_fill, _, row in walk:
        position = held.setdefault(row["symbol"], [0.0, 0.0])
        if not is_fill:
            if position[0]:
                position[:] = [float(row["shares_after"]), position[1] + row["rights_paid"]] if row["shares_after"] else [0.0, 0.0]
            continue
        fees, amount, profit = sum(row["fees"].values()), row["quantity"] * row["price"], 0.0
        beside = {name: row[name] for name in ("spread_cost", "impact_cost") if name in row}          # of the cost model "size"
        paid = fees + sum(beside.values())
        if row["side"] == "buy":
            position[0] += row["quantity"]
            position[1] += amount + paid
        else:
            cost = position[1] * min(row["quantity"] / position[0], 1.0) if position[0] else 0.0
            profit = amount - paid - row["dividend_tax"] - cost
            position[0] = max(position[0] - row["quantity"], 0.0)
            position[1] = position[1] - cost if position[0] else 0.0
        out.append(Trade(
            trade_id=f"t{row['no']:05d}", order_id=row["order_id"] or "", symbol=row["symbol"], direction=row["side"], quantity=row["quantity"],
            price=row["price"], commission=round(fees, 2), timestamp=pd.Timestamp(row["date"]), pnl=profit, fees=dict(row["fees"]), reason=row["reason"],
            basis=row["basis"], phase=row["phase"], dividend_tax=row["dividend_tax"], ambiguous=row["ambiguous"], **beside))
    return out


def result_of_record(record: RunRecord, market: MarketData, *, config, kind: str, start: str, run_id: str, warmup: int, traits: Traits) -> BacktestResult:
    """engine.BacktestResult of a run that was made in another process: the same statistics, notes and tables, from its record."""
    label, days = record["symbol"], [pd.Timestamp(day) for day in record["bar_dates"]]
    base = record["bar_dates"].index(record["base_date"]) if record["base_date"] in record["bar_dates"] else None
    closes = (market.raw["close"] * (market.factors if record["price_mode"] != "" else 1.0)).tolist()
    place = {day: at for at, day in enumerate(record["bar_dates"])}
    feed = types.SimpleNamespace(
        days=days, closes=closes, warmup=base or 0, total_bars=len(days),
        first_values=lambda: {name: None if day is None else place[day] for name, day in record["first_value"].items()},
        label_of=lambda name: next((line["label"] for line in record["indicators"] if line["key"] == name), name))
    methods: Dict[str, Any] = {"on_bar": lambda self: None}
    if traits.follows_events:
        methods["on_corporate_action"] = lambda self, event, price_factor: None
    strategy = object.__new__(type(record["strategy"]["class"], (Strategy,), methods))
    strategy.__dict__.update(name=record["strategy"]["name"], parameters=record["parameters"], remembers_prices=traits.remembers_prices,
                             single_entry=traits.single_entry)
    loaded = rows_before(market, start)
    kept = min(loaded, warmup)
    first = loaded - kept + warmup               # the engine's word for it: the first bar after so many of warm-up
    result = BacktestResult(
        run_id=run_id, run_date=datetime.now().strftime("%Y-%m-%d %H:%M:%S"), strategy_name=record["strategy"]["name"], strategy_params=record["parameters"],
        primary_symbol=label, broker=_Account(record, config, market.facts), strategy=strategy, data_feeds={label: feed}, end_marks=record["end_marks"],
        warmup_info={label: {"bars": warmup, "available": kept, "requested_start": start,
                             "first_date": record["bar_dates"][first] if first < len(record["bar_dates"]) else None}},
        coverage={label: market.coverage} if market.coverage is not None else {}, adjust={label: record["price_mode"]}, kinds={label: kind},
        stale_valuations=record["stale"], markets={label: market}, tickers={label: record["ticker"]}, base=base, starts={label: start})
    result._record = record
    return result
