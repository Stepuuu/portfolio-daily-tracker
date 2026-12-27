"""From a request to a plan: everything a run needs, resolved, or a UserError that says what is wrong.

    plan = Planner(...).plan(parse_spec(body))          POST /runs
    plan = planner.plan_legacy(request)                 the routes of earlier versions
    plan = planner.plan_rerun(saved, prices="same")     a saved run once more

``service.BacktestService`` is a Planner that also runs what it planned. Nothing is loaded, downloaded or written here."""
from __future__ import annotations

import copy
import dataclasses
import logging
import math
import uuid
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any, Callable, Dict, FrozenSet, Iterable, List, Mapping, Optional, Tuple

from backtesting import storage, summary
from backtesting.contracts import InstrumentFacts
from backtesting.data.find import find
from backtesting.data.repository import normalize_adjust
from backtesting.data.symbols import INDEX, Symbol, SymbolError, resolve
from backtesting.index_line import INDEX_BENCHMARKS, INDEX_NAMES, index_label
from backtesting.history import sweeps as kept_sweeps
from backtesting.history.attempts import fingerprint
from backtesting.provenance import canonical_json, compare_dependencies, jsonable
from backtesting.reruns import on_vendor_prices
from backtesting.run_costs import DEFAULT_SLIPPAGE, MARKET_CODES, check_broker, loaded_before, model_of, named_model, refuse_slippage, translate_legacy_fees
from backtesting.run_method import (
    CODE, DEFAULT_WARMUP, Method, class_method, code_method, load_presets, preset_entry_day, preset_method, rule_method,
)
from backtesting.run_settings import DEFAULT_CAPITAL  # noqa: F401
from backtesting.run_spec import PERIOD_YEARS, RunSpec, UserError, parse_day, planning
from backtesting.saved_texts import strategy_text
from backtesting.simulation import open_store
from core.texts import msg, recognised, swapped

logger = logging.getLogger(__name__)

# Of what strategies/spec.py says of a saved rule, the one that a sound record can meet (that file is part of the
# fingerprint of every saved run, so its texts are named here instead of being changed there).
_SPEC_ERRORS = (msg("不支持的 spec 版本 {version} (当前 {current})"),)
#: What an account did before it had these settings: with prices that contain the dividends there is nothing to set.
ACCOUNT_DEFAULTS = {"dividend_tax": "rule", "dividend_tax_rate": 0.0, "reinvest_dividends": False, "rights": "subscribe", "cash_rate": 0.0}


def new_run_id() -> str:
    return uuid.uuid4().hex[:12]


def attempt_of(plan) -> Tuple[str, Dict[str, Any]]:
    """(what is tried, with which parameters) for history.note_attempt: the id of a preset or a strategy of the application, the text of a
    person's own; the price mode and the account belong to the parameters, the capital and the costs do not."""
    method = plan.method
    what = method.sha256 or f"{method.info['kind']}:{method.info['id']}"
    if method.rule is not None and method.sha256:
        what = canonical_json({key: value for key, value in method.rule.items() if key != "name"})
    return what, {**method.values, "price_mode": plan.adjust}


def setting_key(plan) -> str:
    """The same for two plans that run one method with the same numbers on the same kind of prices."""
    return fingerprint(list(attempt_of(plan)))


def account_key(plan) -> str:
    """The same for two plans with the same costs, lots, taxes and prices."""
    return fingerprint([plan.adjust, plan.broker])


def record_key(plan) -> str:
    """The same for two runs that make one record of the history: one text with its parameters, on one stock, over the same period as it was
    asked for (近 3 年 is that on every day), with the same capital, costs, prices and comparison."""
    dates = [plan.start, None if plan.open_end else plan.requested_end]
    period = dates if plan.period_preset == "custom" or plan.rerun_of else [plan.period_preset]
    return fingerprint([plan.symbol.ticker, setting_key(plan), account_key(plan), period, plan.capital, (plan.benchmark_choice or "auto").strip().lower(),
                        None if plan.warmup_auto else plan.warmup])


def years_before(day: date, years: int) -> date:
    try:
        return day.replace(year=day.year - years)
    except ValueError:                 # 29 February
        return day.replace(year=day.year - years, day=28)


def _ledger_names() -> Dict[str, str]:
    """{ticker: the name that the ledger holds for the position}."""
    out: Dict[str, str] = {}
    try:
        from core.ledger import active_ledger
        ledger = active_ledger()
        for account in ledger.state()["accounts"].values() if ledger is not None else ():
            for held, position in account.get("positions", {}).items():
                try:
                    out.setdefault(resolve(held).ticker, position.get("name") or "")
                except SymbolError:
                    continue
    except Exception:
        return {}
    return out


def instrument_name(ticker: str) -> Optional[str]:
    """A display name: the index table, or the name the ledger holds for the position."""
    return INDEX_NAMES.get(ticker) or _ledger_names().get(ticker) or None


def _stored_facts(tickers: Iterable[str]) -> Dict[str, Dict[str, Any]]:
    """What the store of the bars learned about instruments, their names among it ("贵州茅台", "腾讯控股"). Reads only."""
    try:
        with storage.for_reading():
            store = open_store()
        return {} if getattr(store, "absent", False) else {ticker: store.load_facts(ticker) for ticker in tickers}
    except Exception:
        logger.warning("[Backtest] the stored names cannot be read", exc_info=True)
        return {}


def display_names(tickers: Iterable[str]) -> Dict[str, Optional[str]]:
    """{ticker: name} as the downloaded prices, the ledger or the lists of the exchanges have it, in this order: what the prices came with is
    the instrument's own name. None where nobody has one. Each source is opened once."""
    wanted = list(dict.fromkeys(ticker for ticker in tickers if ticker))
    if not wanted:
        return {}
    named, stored = _ledger_names(), _stored_facts(wanted)
    out: Dict[str, Optional[str]] = {}
    for ticker in wanted:
        out[ticker] = INDEX_NAMES.get(ticker) or stored.get(ticker, {}).get("name") or named.get(ticker) or None
        if out[ticker] is None:
            try:
                out[ticker] = known_facts(resolve(ticker)).name
            except SymbolError:
                pass
    return out


def known_facts(symbol: Symbol) -> InstrumentFacts:
    """What is known about an instrument without its bars: the name, the lot of the exchange's list. Reads only."""
    from backtesting.data import instruments
    return instruments.facts(symbol, directory=Path(storage.bars_db_path()).parent)


@dataclass
class Plan:
    """One run, resolved."""

    run_id: str
    label: str                     # symbol label inside the engine (canonical, or as typed for legacy)
    symbol: Symbol
    name: Optional[str]
    method: Method
    period_preset: str
    start: str
    end: str
    capital: float
    broker: Dict[str, Any]         # BrokerConfig kwargs
    commission_defaulted: bool
    adjust: str
    allow_unadjusted: bool
    benchmark_choice: str          # auto / none / IDX:...
    benchmark: Optional[str]       # index ticker or None
    warmup: int
    warmup_auto: bool
    tags: List[str] = field(default_factory=list)
    notes: str = ""
    save: bool = True
    demo: bool = False
    legacy: bool = False
    rerun_of: Optional[str] = None
    requested_end: Optional[str] = None
    original: Optional[Dict[str, Any]] = None      # the saved run a rerun reproduces
    rerun_notes: List[Dict[str, str]] = field(default_factory=list)   # caveats found while planning a rerun
    same_strategy: Optional[bool] = None           # a rerun ran the saved definition (None: not recorded)
    legacy_fees: Optional[Dict[str, Any]] = None   # translate_legacy_fees(): the sell rate includes stamp duty
    chosen: FrozenSet[str] = frozenset()           # the fields the person chose otherwise than the usual
    replaces: Optional[str] = None
    benchmark_series: Optional[str] = None         # a rerun reads the series the saved run read
    facts: Optional[InstrumentFacts] = None        # what is known about the instrument; filled in when its bars are read
    capital_auto: bool = False                     # nobody typed the capital: preflight.fit_capital raises it when one lot costs more
    open_end: bool = False                         # chosen dates without a last day: up to today, whichever day that is
    asked: Optional[Dict[str, Any]] = None         # the body of the request, only the fields that were sent
    unseen: Any = None                             # trust.Unseen: what came out where a search did not look when it chose this setting
    beside: int = 0                                # on how many other stocks the search this run belongs to tries the same setting

    @property
    def market_code(self) -> str:
        return MARKET_CODES[self.symbol.market]

    @property
    def known_name(self) -> Optional[str]:
        return self.name or (self.facts.name if self.facts is not None else None)

    def said(self, text: str) -> str:
        """``text`` with the name of the stock (else its bare code) where a program writes SHA:600519."""
        return swapped(text, self.label, self.known_name or self.symbol.code)

    @property
    def strategy_cls(self) -> Optional[type]:
        return self.method.cls

    @property
    def strategy_kwargs(self) -> Dict[str, Any]:
        return self.method.kwargs

    @property
    def strategy_info(self) -> Dict[str, Any]:
        return self.method.info

    @property
    def definition(self) -> Dict[str, Any]:
        return self.method.definition

    @property
    def params_form(self) -> List[Dict[str, Any]]:
        return self.method.form

    @property
    def param_values(self) -> Dict[str, Any]:
        return self.method.values

    @property
    def remembers(self) -> bool:
        """The method keeps prices from one day to the next, so it runs on adjusted prices unless told otherwise."""
        return self.method.mode == "qfq"

    @property
    def benchmark_label(self) -> Optional[str]:
        return index_label(self.benchmark) if self.benchmark else None

    def strategy_named(self) -> Dict[str, Any]:
        """What the run is told to have run; ``draft`` when it was not the saved text of a file."""
        said = {key: self.strategy_info.get(key) for key in ("kind", "id", "name", "class", "params")}
        return {**said, "draft": True} if self.method.draft else said

    def spec_record(self) -> Dict[str, Any]:
        """The resolved settings, enough to rerun (period with absolute dates)."""
        broker = self.broker
        tax = broker.get("dividend_tax", "rule")
        rate = broker.get("dividend_tax_rate") or 0.0
        return {
            "ticker": self.symbol.ticker, "label": self.label, "market": self.symbol.market,
            "currency": self.symbol.currency, "kind": self.symbol.kind,
            "strategy": self.strategy_named(),
            "preset": {"id": self.strategy_info["id"], "params": self.strategy_info.get("params")}
            if self.strategy_info.get("kind") == "preset" else None,
            "strategy_kwargs": jsonable(self.strategy_kwargs),
            "strategy_definition": self.definition,
            "period": {"preset": self.period_preset, "start": self.start, "end": self.end,
                       "requested_end": self.requested_end or self.end},
            "capital": self.capital, "capital_auto": self.capital_auto,
            "commission_buy": broker.get("commission_buy"),
            "commission_sell": broker.get("commission_sell"),
            "min_commission": broker.get("min_commission"),
            "slippage_pct": broker.get("slippage_pct"), **model_of(broker),
            "lot_size": broker.get("lot_size"),
            "sell_rate_includes": broker.get("sell_rate_includes"),
            "dividend_tax": rate if tax == "rule" and rate and self.symbol.market != "CN" else tax,
            "reinvest_dividends": bool(broker.get("reinvest_dividends")), "rights": broker.get("rights", "subscribe"),
            "cash_rate": broker.get("cash_rate", 0.0),
            "adjust": self.adjust, "allow_unadjusted": self.allow_unadjusted,
            "benchmark": self.benchmark_choice, "warmup": self.warmup, "warmup_auto": self.warmup_auto,
            "legacy": self.legacy, "demo": self.demo, "legacy_fees": self.legacy_fees,
        }


def usual_model(broker: Mapping[str, Any]) -> bool:
    """Whether the costs are those that a run has when nobody chooses: by the size of the order, as estimated, or the older fixed ones."""
    return broker.get("cost_model") in (None, "size") and broker.get("cost_times", 1) == 1


def account_settings(spec: Any, market: str) -> Dict[str, Any]:
    """What the account does with dividends, rights and idle cash, as BrokerConfig fields. ``spec``: a RunSpec or a saved record of one."""
    given = {key: (spec.get(key) if isinstance(spec, Mapping) else getattr(spec, key, None))
             for key in ("dividend_tax", "reinvest_dividends", "rights", "cash_rate")}
    out = dict(ACCOUNT_DEFAULTS)
    tax = given["dividend_tax"]
    if isinstance(tax, (int, float)) and not isinstance(tax, bool):
        if market == "CN" and tax:
            raise UserError(msg("A 股的股息税按持有时间计算，不能填一个固定税率；可以选“按规则”或“不扣”"),
                            errors=[{"field": "dividend_tax", "message": msg("A 股不能填固定税率")}])
        out.update(dividend_tax="rule" if tax else "none", dividend_tax_rate=float(tax))
    elif tax:
        out["dividend_tax"] = tax
    out.update({key: given[key] for key in ("reinvest_dividends", "rights", "cash_rate") if given[key] is not None})
    return out


class Planner:
    """Turns requests into plans. The strategies of the application come from ``strategy_resolver``, the presets from ``presets_loader``, a
    person's own files from the strategy library."""

    def __init__(self, *, strategy_resolver: Optional[Callable[[str], type]] = None, presets_loader: Callable[[], Any] = load_presets,
                 today: Optional[Callable[[], date]] = None):
        self.strategy_resolver = strategy_resolver
        self.presets_loader = presets_loader
        self.today = today or date.today

    # ------------------------------------------------------------ #
    #  What is traded, by which method, against what
    # ------------------------------------------------------------ #

    def _symbol(self, text, demo: bool) -> Tuple[Symbol, Optional[str]]:
        symbol, name = self.symbol_of(text, demo)
        return symbol, name or display_names([symbol.ticker])[symbol.ticker]

    def symbol_of(self, text, demo: bool) -> Tuple[Symbol, Optional[str]]:
        """What can be traded under this name; the name only in the demo: ``display_names`` opens its sources once for many."""
        if demo:
            from backtesting.demo import demo_symbol, demo_tickers
            tickers = demo_tickers()
            key = str(text).strip().upper().replace("：", ":")
            if key not in tickers:
                allowed = msg("、").join(tickers) or msg("无")
                raise UserError(msg("演示模式只能回测演示持仓里的股票：{allowed}", allowed=allowed), 403, field="ticker")
            return demo_symbol(key), tickers[key]["name"]
        try:
            symbol = find(text)
        except SymbolError as exc:
            raise UserError(str(exc), field="ticker") from None
        if symbol.kind == INDEX:
            raise UserError(msg("{name} 是指数，不能买卖。可以回测跟踪它的 ETF，例如沪深300 用 510300。",
                                name=INDEX_NAMES.get(symbol.ticker, symbol.code)), field="ticker")
        return symbol, None

    def method(self, *, preset: Optional[str] = None, strategy: Optional[str] = None, code: Optional[str] = None,
               rule: Optional[Mapping[str, Any]] = None, params: Any = None, file_id: Optional[str] = None, legacy: bool = False) -> Method:
        """What a request wants to run: exactly one of the four."""
        given = [value for value in (preset, strategy, code, rule) if value]
        if len(given) != 1:
            if code is None and rule is None:
                raise UserError(msg("请在预设方法 (preset) 和策略 (strategy) 中选一个"), field="strategy")
            raise UserError(msg("预设方法、策略、代码和规则只能给一个"), field="strategy")
        params = {} if params is None else params
        if not isinstance(params, dict):
            raise UserError(msg("参数 (params) 必须是对象"), field="params")
        if preset:
            return preset_method(self.presets_loader(), preset, params)
        if rule:
            return rule_method(rule, params, {"id": file_id, "name": None, "file_id": file_id, "draft": True})
        if code:
            self._code_allowed()
            return code_method(code, None, params, {"id": file_id, "name": None, "file_id": file_id, "draft": True})
        if str(strategy).startswith("custom:"):
            own = self._own_file(str(strategy), params)
            if own is not None:
                return own
        if self.strategy_resolver is None:
            raise UserError(msg("没有可用的策略列表"), 503)
        try:
            cls = self.strategy_resolver(strategy)
        except ValueError as exc:
            raise UserError(str(exc), field="strategy") from None
        return class_method(cls, params, {"id": strategy}, strict=not legacy)

    @staticmethod
    def _code_allowed() -> None:
        from backtesting.strategies import library
        switch = library.code_switch()
        if not switch["allowed"]:
            raise UserError(switch["reason"], 403, [{"field": "code", "message": switch["reason"]}], code="settings")

    def _own_file(self, strategy: str, params: Dict[str, Any]) -> Optional[Method]:
        """A person's own file; None when there is no such file and a resolver of a test may know the id."""
        from backtesting.strategies import library
        shelf = library.open_library()
        try:
            found = shelf.source(strategy)
        except library.Refused as error:
            self._code_allowed()                 # while own code is switched off that is what has to be said, not what is wrong in it
            raise UserError(error.args[0], 422, [{"field": "strategy", "message": error.args[0]}], problem=error.problem, code="strategy") from None
        except library.LibraryError as error:
            if error.status == 404 and self.strategy_resolver is not None:
                return None
            raise UserError(error.args[0], error.status, [{"field": "strategy", "message": error.args[0]}]) from None
        info = {"id": strategy, "file_id": found["file_id"], "draft": False, "sha256": found["sha256"],
                "name": next((item["name"] for item in shelf.items() if item["id"] == strategy), None)}
        if found["kind"] == "rule":
            return rule_method(found["rule"], params, info)
        self._code_allowed()
        return code_method(found["code"], found["class"], params, info)

    def _benchmark(self, choice: str, symbol: Symbol) -> Optional[str]:
        value = (choice or "auto").strip()
        if value.lower() == "auto":
            return INDEX_BENCHMARKS.get(symbol.market)
        if value.lower() == "none":
            return None
        try:
            index = resolve(value)
        except SymbolError as exc:
            raise UserError(msg("对比指数：{exc}", exc=exc), field="benchmark") from None
        if index.kind != INDEX:
            raise UserError(msg("对比指数只能是 auto、none 或指数的代码（例如 IDX:000300）"), field="benchmark")
        return index.ticker

    # ------------------------------------------------------------ #
    #  Requests
    # ------------------------------------------------------------ #

    @planning
    def plan(self, spec: RunSpec, *, run_id: Optional[str] = None) -> Plan:
        demo = storage.demo_mode()
        symbol, name = self._symbol(spec.ticker, demo)
        method = self.method(preset=spec.preset, strategy=spec.strategy, code=spec.code, rule=spec.rule, params=spec.params, file_id=spec.file_id)
        start, end = self._window(spec, method)
        commission_buy = spec.commission_buy if spec.commission_buy is not None else spec.commission_rate
        commission_sell = spec.commission_sell if spec.commission_sell is not None else spec.commission_rate
        benchmark = self._benchmark(spec.benchmark, symbol)       # an invalid choice is refused, demo or not
        if demo:
            benchmark = None        # the demo has no index bars and opens no bar cache, whichever index is asked for
        capital = float(spec.capital) if spec.capital is not None else DEFAULT_CAPITAL
        refuse_slippage(spec.cost_model, spec.slippage_pct)
        slippage, model = spec.slippage_pct if spec.slippage_pct is not None else DEFAULT_SLIPPAGE, named_model(spec)
        account = account_settings(spec, symbol.market)
        adjust = method.mode if spec.adjust is None else spec.adjust
        usual = {"capital": capital == DEFAULT_CAPITAL, "slippage_pct": slippage == DEFAULT_SLIPPAGE, "cost_model": usual_model(model),
                 "period": spec.period == "3y", "adjust": adjust == method.mode, "benchmark": spec.benchmark.strip().lower() == "auto",
                 "dividend_tax": (account["dividend_tax"], account["dividend_tax_rate"]) == ("rule", 0.0),
                 **{key: account[key] == ACCOUNT_DEFAULTS[key] for key in ("reinvest_dividends", "rights", "cash_rate")}}
        broker = {"commission_buy": commission_buy, "commission_sell": commission_sell, "min_commission": spec.min_commission, "slippage_pct": slippage,
                  "lot_size": spec.lot_size, "market": MARKET_CODES[symbol.market], **account, **model}
        plan = Plan(
            run_id=run_id or new_run_id(), label=symbol.ticker, symbol=symbol, name=name, method=method,
            period_preset=spec.period, start=start.isoformat(), end=end.isoformat(),
            requested_end=end.isoformat(), capital=capital, broker=broker,
            commission_defaulted=commission_buy is None and commission_sell is None and spec.min_commission is None,
            adjust=adjust, allow_unadjusted=spec.allow_unadjusted,
            benchmark_choice=spec.benchmark, benchmark=benchmark,
            warmup=loaded_before(spec.warmup if spec.warmup is not None else method.warmup, broker), warmup_auto=spec.warmup is None,
            # A demo run completes in memory: it is never saved, whatever the request says. A text nobody saved is not kept unless asked for.
            tags=list(spec.tags), notes=spec.notes, save=not demo and (not method.draft if spec.save is None else spec.save), demo=demo,
            capital_auto=spec.capital is None, open_end=spec.period == "custom" and not spec.end_date, asked=spec.model_dump(mode="json", exclude_unset=True),
            chosen=frozenset(key for key, same in usual.items() if not same), replaces=spec.replaces,
            facts=None if demo else known_facts(symbol),
        )
        if spec.sweep_id:
            plan.unseen = kept_sweeps.unseen(spec.sweep_id, symbol.ticker, setting_key(plan), account_key(plan), plan.start, plan.end)
        return plan

    def _window(self, spec: RunSpec, method: Method) -> Tuple[date, date]:
        """(first, last day) of the period; the first moves back to a buy date before it."""
        today = self.today()
        if spec.period == "custom":
            if not spec.start_date:
                raise UserError(msg("自定义区间需要开始日期 (start_date)"), field="start_date")
            start = date.fromisoformat(spec.start_date)
            end = date.fromisoformat(spec.end_date) if spec.end_date else today
        else:
            if spec.start_date or spec.end_date:
                raise UserError(msg("区间 {period} 按今天自动计算；要指定日期请把 period 设为 custom", period=spec.period), field="period")
            end = today
            start = years_before(today, PERIOD_YEARS[spec.period])
        entry_day = preset_entry_day(method.info) or (method.rule or {}).get("entry_date")
        if isinstance(entry_day, str):
            entry_day = parse_day(entry_day)
        if entry_day:
            if entry_day > end:
                raise UserError(msg("买入日期 {entry_day} 晚于回测结束日期 {end}", entry_day=entry_day, end=end), field="params")
            if entry_day < start:
                if spec.period == "custom":
                    raise UserError(msg("买入日期 {entry_day} 早于回测开始日期 {start}；请把开始日期提前", entry_day=entry_day,
                                        start=start), field="params")
                start = entry_day           # a holding is backtested from its entry date
        end = min(end, today)
        if start >= end:
            raise UserError(msg("开始日期 {start} 必须早于结束日期 {end}", start=start, end=end), field="start_date")
        return start, end

    @planning
    def plan_legacy(self, req, *, run_id: Optional[str] = None) -> Plan:
        """The legacy BacktestRequest as a plan: dates and strategy as sent, label as typed."""
        demo = storage.demo_mode()
        symbol, name = self._symbol(req.symbol, demo)
        method = self.method(strategy=req.strategy, params=req.params, legacy=True)
        try:
            start, end = parse_day(req.start_date), parse_day(req.end_date)
        except ValueError as exc:
            raise UserError(str(exc), field="start_date") from None
        if start >= end:
            raise UserError(msg("开始日期 {start} 必须早于结束日期 {end}", start=start, end=end), field="start_date")
        try:
            adjust = normalize_adjust(req.adjust)
        except ValueError as exc:
            raise UserError(str(exc), field="adjust") from None
        if not (isinstance(req.initial_cash, (int, float)) and math.isfinite(req.initial_cash)
                and req.initial_cash > 0):
            raise UserError(msg("本金必须是大于 0 的数字"), field="capital")
        broker = {"commission_buy": req.commission_buy, "commission_sell": req.commission_sell,
                  "min_commission": req.min_commission, "slippage_pct": req.slippage_pct,
                  "lot_size": req.lot_size, "market": MARKET_CODES[symbol.market], **named_model(req)}
        refuse_slippage(getattr(req, "cost_model", None), req.slippage_pct if "slippage_pct" in getattr(req, "model_fields_set", ()) else None)
        check_broker(broker)
        included, legacy_fees = translate_legacy_fees(req.commission_sell, getattr(req, "fee_basis", None),
                                                      broker["market"], symbol.ticker)
        if included:
            broker["sell_rate_includes"] = included
        choice = getattr(req, "benchmark", "none") or "none"
        return Plan(
            run_id=run_id or new_run_id(), label=str(req.symbol).strip(), symbol=symbol, name=name, method=method, period_preset="custom",
            start=start.isoformat(), end=end.isoformat(), requested_end=end.isoformat(),
            capital=float(req.initial_cash), broker=broker,
            commission_defaulted=req.commission_buy is None and req.commission_sell is None
            and req.min_commission is None,
            adjust=adjust, allow_unadjusted=bool(getattr(req, "allow_unadjusted", False)),
            benchmark_choice=choice, benchmark=None if demo else self._benchmark(choice, symbol),
            warmup=loaded_before(int(req.warmup), broker), warmup_auto=False, tags=list(req.tags), notes=req.notes, save=not demo,
            demo=demo, legacy=True, legacy_fees=legacy_fees, chosen=frozenset({"period", "capital", "adjust", "benchmark"}),
        )

    def with_params(self, plan: Plan, params: Dict[str, Any]) -> Plan:
        """The same plan with other parameters of its method, on top of those it has."""
        old, info = plan.method, plan.strategy_info
        both = {**(info.get("params") or {}), **params}
        keep = {"id": info.get("id"), "name": info.get("name"), "file_id": old.file_id, "draft": old.draft, "sha256": old.sha256}
        if info.get("kind") == "preset":
            method = preset_method(self.presets_loader(), info["id"], both)
        elif old.code is not None:
            method = code_method(old.code, old.class_name, both, keep)
        elif old.rule is not None:
            method = rule_method(old.rule, params, keep)
            method.info["params"] = jsonable(both)
        else:
            method = class_method(old.cls, both, keep, strict=not plan.legacy)
        return dataclasses.replace(plan, method=method, warmup=max(plan.warmup, method.warmup) if plan.warmup_auto else plan.warmup)

    # ------------------------------------------------------------ #
    #  Saved runs
    # ------------------------------------------------------------ #

    @planning
    def plan_rerun(self, saved: Dict[str, Any], *, save: bool = False, prices: str = "same") -> Plan:
        """``prices``: "same" keeps every saved setting; "real" runs on traded prices with the dividends booked in the account."""
        manifest = saved.get("manifest") or {}
        spec = manifest.get("spec")
        if not spec:
            raise UserError(msg("这条记录是旧版本保存的，缺少当时的设定，无法重跑"))
        demo = storage.demo_mode()
        if bool(spec.get("demo")) != demo:
            raise UserError(msg("演示数据的记录只能在演示模式下重跑，真实记录只能在正常模式下重跑"), 403)
        symbol, name = self._symbol(spec["ticker"], demo)
        method, notes, same = self._replayed(spec)
        saved_resolved = manifest.get("resolved") if isinstance(manifest.get("resolved"), dict) else {}
        unverified: List[str] = []
        if demo:
            benchmark = None
        elif "benchmark_ticker" in saved_resolved:
            benchmark = saved_resolved["benchmark_ticker"]       # what "auto" meant then, not today
        else:
            benchmark, known = self._saved_benchmark(saved, spec, symbol)
            if not known:
                unverified.append(msg("对比指数（“auto”现在是 {index}）",
                                      index=INDEX_NAMES.get(benchmark, benchmark) or msg("不比较")))
        broker = {key: spec.get(key) for key in ("commission_buy", "commission_sell", "min_commission",
                                                 "slippage_pct", "lot_size")}
        if spec.get("sell_rate_includes"):
            broker["sell_rate_includes"] = list(spec["sell_rate_includes"])
        broker["market"] = MARKET_CODES[symbol.market]
        broker.update({**account_settings(spec, symbol.market), **named_model(spec)})
        adjust = "real" if prices == "real" else spec.get("adjust", "qfq")
        account = {key: broker[key] for key in ACCOUNT_DEFAULTS}
        period = spec.get("period") or {}
        warmup_auto = bool(spec.get("warmup_auto"))
        warmup = int(spec.get("warmup", DEFAULT_WARMUP))
        # The settings of the saved run, as chosen then: what differs from the usual was chosen.
        usual = {"capital": float(spec["capital"]) == DEFAULT_CAPITAL or bool(spec.get("capital_auto")),
                 "slippage_pct": broker["slippage_pct"] in (None, DEFAULT_SLIPPAGE), "cost_model": usual_model(broker),
                 "period": period.get("preset", "custom") == "3y", "adjust": adjust == method.mode,
                 "benchmark": (spec.get("benchmark") or "none").lower() == "auto",
                 "dividend_tax": (account["dividend_tax"], account["dividend_tax_rate"]) == ("rule", 0.0),
                 **{key: account[key] == ACCOUNT_DEFAULTS[key] for key in ("reinvest_dividends", "rights", "cash_rate")}}
        return Plan(
            run_id=new_run_id(), label=spec.get("label") or symbol.ticker, symbol=symbol, name=name, method=method,
            rerun_notes=notes, same_strategy=same,
            period_preset=period.get("preset", "custom"), start=period["start"], end=period["end"],
            requested_end=period.get("requested_end"), capital=float(spec["capital"]), broker=broker,
            commission_defaulted=broker["commission_buy"] is None and broker["commission_sell"] is None
            and broker["min_commission"] is None,
            adjust=adjust, allow_unadjusted=bool(spec.get("allow_unadjusted")),
            benchmark_choice=spec.get("benchmark", "none"), benchmark=benchmark,
            benchmark_series=None if on_vendor_prices(manifest) or prices == "real" else saved_resolved.get("benchmark_series") or benchmark,
            warmup=max(warmup, method.warmup) if warmup_auto else warmup, warmup_auto=warmup_auto,
            save=save and not demo, demo=demo, legacy=bool(spec.get("legacy")), rerun_of=saved.get("run_id"), capital_auto=bool(spec.get("capital_auto")),
            legacy_fees=spec.get("legacy_fees") if isinstance(spec.get("legacy_fees"), dict) else None,
            chosen=frozenset(key for key, same_as_usual in usual.items() if not same_as_usual),
            original={"manifest": manifest, "metrics": ((saved.get("result") or {}).get("metrics")),
                      "run_id": saved.get("run_id"), "unverified_settings": unverified},
        )

    def _saved_benchmark(self, saved: Dict[str, Any], spec: Dict[str, Any], symbol: Symbol):
        """(index ticker or None, known) for a record saved without manifest.resolved: the
        index its result compared with (facts.index_ticker, else an IDX: coverage of its
        manifest), or what its explicit choice names. "auto" with neither recorded is
        resolved as today and known=False (the rerun says it could not check it)."""
        choice = (spec.get("benchmark") or "none").strip()
        if choice.lower() != "auto":
            return self._benchmark(choice, symbol), True
        facts = (saved.get("result") or {}).get("facts") or {}
        if "index_ticker" in facts:
            return facts["index_ticker"], True
        for item in (saved.get("manifest") or {}).get("coverage") or []:
            if str(item.get("ticker", "")).startswith("IDX:"):
                return item["ticker"], True
        return self._benchmark(choice, symbol), False

    def _replayed(self, spec: Dict[str, Any]) -> Tuple[Method, List[Dict[str, str]], Optional[bool]]:
        """(the method of a saved run, caveats, whether it is the saved one; None: not known)."""
        strategy, definition = spec.get("strategy") or {}, spec.get("strategy_definition")
        if isinstance(definition, dict) and definition.get("parameters") is not None:
            return self._replay_strategy(strategy, definition)
        # Saved before the resolved definition was recorded: today's definition with the
        # saved params, and a caveat that it cannot be checked against the original.
        key = "preset" if strategy.get("kind") == "preset" else "strategy"
        method = self.method(**{key: strategy.get("id")}, params=strategy.get("params") or {}, legacy=bool(spec.get("legacy")))
        return method, [summary.strategy_unverified_caveat(method.info.get("name") or method.info.get("id"))], None

    def _replay_strategy(self, strategy: Dict[str, Any], definition: Dict[str, Any]) -> Tuple[Method, List[Dict[str, str]], Optional[bool]]:
        """The method to rerun a saved strategy_definition.

        A rule (a preset's too) and Python somebody wrote replay what was saved: the rule is data, and the text runs in a process of its
        own like any own code. When today's preset or file is something else, an info strategy_changed caveat says so. A strategy of the
        application is today's class with every saved parameter passed explicitly, so a changed default changes nothing; when its source
        or class differs from the saved hash, a warning strategy_changed caveat says the code changed."""
        kind, strategy_id = definition.get("kind"), definition.get("id")
        saved_parameters = definition.get("parameters") or {}
        info = {"id": strategy_id, "name": strategy_text(strategy.get("name"), strategy_id if kind == "preset" else None) or strategy_id,
                "file_id": _file_of(strategy_id), "draft": bool(strategy.get("draft"))}
        notes: List[Dict[str, str]] = []
        source, rule = definition.get("source"), definition.get("rule_spec")
        if isinstance(source, str) and source and (kind == CODE or strategy_id is None or _file_of(strategy_id)):
            return self._replay_code(strategy, definition, info)
        if kind == "preset" or isinstance(rule, dict):
            method = self._replay_rule(strategy, definition, info, notes)
        else:
            if self.strategy_resolver is None:
                raise UserError(msg("没有可用的策略列表"), 503)
            try:
                cls = self.strategy_resolver(strategy_id)
            except ValueError as exc:
                raise UserError(msg("策略 {name} 现在不可用，无法重跑：{exc}", name=strategy_id, exc=exc)) from None
            method = class_method(cls, dict(saved_parameters), {"id": strategy_id}, strict=False)
            method.info["params"] = strategy.get("params") or {}
        now, name = method.definition, info["name"]
        changes = []
        if now["class"] != definition.get("class"):
            changes.append(msg("类 {before} → {after}", before=definition.get("class"), after=now["class"]))
        if now["source_sha256"] != definition.get("source_sha256"):
            before, after = definition.get("source_sha256"), now["source_sha256"]
            changes.append(msg("源码 {before} → {after}", before=before[:8] if before else msg("未记录"),
                               after=after[:8] if after else msg("读不到")))
        if method.rule is None:
            current_keys = set(getattr(method.cls, "parameters", None) or {})
            gone, new = sorted(set(saved_parameters) - current_keys), sorted(current_keys - set(saved_parameters))
            if gone or new:
                changes.append(msg("参数 {changes}", changes=msg("；").join(
                    ([msg("去掉了 {names}", names=msg("、").join(gone))] if gone else [])
                    + ([msg("新增 {names}", names=msg("、").join(new))] if new else []))))
        moved, unknown = compare_dependencies(definition.get("dependencies"), now["dependencies"])
        local_before, local_now = definition.get("local_modules"), now.get("local_modules") or {}
        if isinstance(local_before, dict):
            more_moved, more_unknown = compare_dependencies(local_before, local_now)
            moved, unknown = moved + more_moved, unknown + more_unknown
        elif local_now:
            # Saved before the project's own modules were fingerprinted: they cannot be compared.
            unknown = unknown + [name.replace(".", "/") + ".py" for name in local_now]
        if moved:
            changes.append(msg("依赖的代码 {changes}", changes=msg("；").join(moved)))
        if changes:
            return method, [summary.strategy_changed_caveat(name, changes=changes)] + notes, False
        if unknown:
            # Nothing found changed, but not everything the signals depend on could be compared.
            return method, notes + [summary.strategy_unverified_caveat(name, unknown)], None
        return method, notes, now["sha256"] == definition.get("sha256")

    def _replay_rule(self, strategy: Dict[str, Any], definition: Dict[str, Any], info: Dict[str, Any], notes: List[Dict[str, str]]) -> Method:
        """A saved rule as it was saved; ``notes`` gets a word when today's preset of that name is another one."""
        from backtesting.strategies.rules import RuleStrategy, normalize_spec
        preset, strategy_id = definition.get("kind") == "preset", definition.get("id")
        current, rule = None, definition.get("rule_spec")
        module = self.presets_loader() if preset else None
        if module is not None:
            try:
                current = module.build(strategy_id, dict(definition.get("resolved_params") or {}))
            except ValueError:
                current = None
            except Exception:
                # Only the "today's definition differs" note depends on it: the saved rule replays.
                logger.exception("[Backtest] preset %r failed while building for a rerun", strategy_id)
                current = None
        if definition.get("class") == RuleStrategy.__name__ and isinstance(rule, dict):
            try:
                spec = normalize_spec(copy.deepcopy(rule))
            except ValueError as exc:
                raise UserError(msg("保存的规则无法在这个版本重放：{exc}", exc=recognised(str(exc), _SPEC_ERRORS))) from None
            method = rule_method(spec, {}, info)
        elif current is not None:
            method = preset_method(module, strategy_id, dict(definition.get("resolved_params") or {}))
        else:
            raise UserError(msg("预设方法 {name} 现在不可用，无法按当时的设定重跑", name=strategy_id))
        if preset:
            described_as = preset_method(module, strategy_id, {}) if module is not None and current is not None else None
            method.info.update(kind="preset", resolved=method.kwargs.get("spec"))
            method.form = described_as.form if described_as is not None else []
            method.values = dict((method.rule or {}).get("params") or definition.get("resolved_params") or {})
            method.definition.update(kind="preset", resolved_params=definition.get("resolved_params"))
            parameters = definition.get("parameters") or {}
            today = None if current is None else jsonable({**(getattr(current[0], "parameters", None) or {}), **current[1]})
            if current is None or current[0].__name__ != definition.get("class") or today != parameters:
                notes.append(summary.strategy_changed_caveat(info["name"], replayed=True))
        method.info["params"] = strategy.get("params") or {}
        return method

    def _replay_code(self, strategy: Dict[str, Any], definition: Dict[str, Any], info: Dict[str, Any]) -> Tuple[Method, List[Dict[str, str]], Optional[bool]]:
        """The saved text once more, with every saved parameter."""
        self._code_allowed()
        method = code_method(definition["source"], definition.get("class") or None, dict(definition.get("parameters") or {}), info)
        method.info["params"] = strategy.get("params") or {}
        notes = []
        if info["file_id"] and not info["draft"]:
            from backtesting.strategies import library
            try:
                today = library.open_library().source(info["file_id"])["sha256"]
            except library.LibraryError:
                today = None
            if today != definition.get("source_sha256"):
                notes.append(summary.strategy_changed_caveat(info["name"], replayed=True))
        moved, _ = compare_dependencies(definition.get("dependencies"), method.definition["dependencies"]) \
            if definition.get("kind") == CODE else ([], [])
        if moved:
            notes.insert(0, summary.strategy_changed_caveat(info["name"], changes=[msg("依赖的代码 {changes}", changes=msg("；").join(moved))]))
        return method, notes, not moved and method.definition["source_sha256"] == definition.get("source_sha256")


def _file_of(strategy_id: Optional[str]) -> Optional[str]:
    """custom:<file>:<Class> -> custom:<file>; None for a strategy of the application."""
    text = str(strategy_id or "")
    return ":".join(text.split(":")[:2]) if text.startswith("custom:") else None
