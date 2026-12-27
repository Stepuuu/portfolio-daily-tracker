"""The account of a run: the BrokerConfig its settings make, what earlier versions meant by their fee fields, and one line that says it."""
from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Any, Dict, Mapping, Optional, Tuple

from backtesting import summary
from backtesting.analyzer.trades import FEE_NAMES as FEE_COMPONENT_NAMES  # noqa: F401
from backtesting.broker import market_rules
from backtesting.broker.fees import default_schedule
from backtesting.broker.simulated import BrokerConfig
from backtesting.data.symbols import Symbol
from backtesting.index_line import INDEX_NAMES
from backtesting.run_spec import UserError
from core.texts import msg

MARKET_CODES = {"CN": market_rules.A_SHARE, "HK": market_rules.HK, "US": market_rules.US}



FEE_RATES = {
    "transfer_fee": msg("过户费 {rate}"), "trading_fee": msg("交易费 {rate}"), "sfc_levy": msg("证监会征费 {rate}"),
    "afrc_levy": msg("会财局征费 {rate}"),
}


SIDE_NAMES = {("sell",): msg("卖出"), ("buy",): msg("买入"), ("buy", "sell"): msg("双边")}


def translate_legacy_fees(commission_sell, basis, market: str, ticker: str):
    """(components the sell rate includes, record or None) for the legacy routes.

    basis "commission_only": the fields are the broker commission; nothing changes.
    basis "legacy_inclusive" or missing (every client before fee_basis existed): the
    v3.2 meaning. v3.2 charged a sale exactly commission_sell (at least min_commission)
    and nothing else: the rate folded in the stamp duty of its time (the old page's
    default 0.0013 = commission 0.0003 + stamp duty 0.001, labelled 含印花税). Such a
    sale is charged the same here: the sent rate as the commission and no stamp duty on
    top of it (the sell rate includes ["stamp_duty"], see InclusiveSellConfig); the fees
    v3.2 did not know, which the dated schedule lists separately (A-share transfer fee,
    HK trading fee and levies, US SEC fee), are added at the rates of the trade date.
    Buys are unchanged: commission_buy was the commission only, and the dated taxes and
    levies of a buy are charged as for any request.
    Nothing changes, and nothing is recorded, when commission_sell is not sent (the
    market default is a commission only) or the market charges no stamp duty on this
    instrument's sales (the rate means the same either way). The record (basis, the sent
    and the used sell rate, what the rate includes and what is still charged on top)
    goes into the manifest and the legacy_fees_translated caveat.
    """
    if basis == "commission_only" or commission_sell is None:
        return [], None
    schedule = default_schedule()
    kind = market_rules.instrument_kind(ticker, market)
    sold = {name: spec for name, spec in schedule.components(market).items()
            if "sell" in spec["sides"] and kind in spec["applies_to"]}
    if "stamp_duty" not in sold:
        return [], None
    included = ["stamp_duty"]
    return included, {"basis": "legacy_inclusive", "commission_sell_sent": commission_sell,
                      "commission_sell_used": commission_sell, "included_in_sell_rate": included,
                      "charged_on_top": [name for name in sold if name not in included]}


@dataclass
class InclusiveSellConfig(BrokerConfig):
    """BrokerConfig whose sell commission rate already includes some dated components.

    A legacy request's commission_sell includes the stamp duty (translate_legacy_fees):
    a sale is charged that rate as the commission and the components named in
    sell_rate_includes are not charged again; every other component of the schedule
    is. Buys are charged as by BrokerConfig."""
    sell_rate_includes: Tuple[str, ...] = ()

    def fees_for(self, symbol: str, side: str, quantity, price, when):
        fees = super().fees_for(symbol, side, quantity, price, when)
        if side != "sell" or not self.sell_rate_includes:
            return fees
        dropped = Decimal(0)
        for name in self.sell_rate_includes:
            amount = getattr(fees, name, 0.0) or 0.0
            if amount:
                dropped += Decimal(str(amount))
                setattr(fees, name, 0.0)
            if name in fees.assumed_components:
                fees.assumed_components.remove(name)
        fees.assumed = bool(fees.assumed_components)
        fees.total = float(Decimal(str(fees.total)) - dropped)
        return fees


def check_broker(broker: Dict[str, Any]) -> None:
    def number(value):
        return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(float(value))

    for key, label in (("commission_buy", msg("买入佣金率")), ("commission_sell", msg("卖出佣金率"))):
        value = broker.get(key)
        if value is not None and not (number(value) and 0 <= value < 1):
            raise UserError(msg("{label}必须是 0 到 1 之间的小数（0.0003 表示 0.03%），收到 {value}", label=label,
                                value=f"{value!r}"))
    minimum = broker.get("min_commission")
    if minimum is not None and not (number(minimum) and minimum >= 0):
        raise UserError(msg("最低佣金不能为负数，收到 {value}", value=f"{minimum!r}"))
    slippage = broker.get("slippage_pct")
    if not (number(slippage) and 0 <= slippage < 1):
        raise UserError(msg("滑点必须是 0 到 1 之间的小数（0.0005 表示 0.05%），收到 {value}", value=f"{slippage!r}"))
    try:
        make_broker_config(broker)
    except ValueError:
        raise UserError(msg("交易成本的设定不正确")) from None


#: Bars before the start that the cost of the first trade needs: trade_costs.WINDOW traded days, and one with a close before them.
COST_BARS = 21


def loaded_before(bars: int, broker: Mapping[str, Any]) -> int:
    """How many bars are loaded before the start for a method that looks back ``bars``. The model "size" has to know what is usual for the stock on the first
    trade already, whatever the method reads. The method still begins on the day it began."""
    return max(bars, COST_BARS) if broker.get("cost_model") == "size" else bars


MODEL_TEXT = {"size": msg("按单子大小估（往高里估的）"), "fixed": msg("固定比例"), "none": msg("不计")}
TIMES_TEXT = {0.5: msg("一半"), 2.0: msg("两倍")}


def named_model(spec: Any) -> Dict[str, Any]:
    """The cost model of a request or of a saved record, as fields of ``broker``. Nothing for "fixed", which is also what a request or a record without
    one means: kept searches and records are found again by a fingerprint of these fields (run_plan.account_key)."""
    given = {key: spec.get(key) if isinstance(spec, Mapping) else getattr(spec, key, None) for key in ("cost_model", "cost_times")}
    if (given["cost_model"] or "fixed") == "fixed":
        return {}
    times = {"cost_times": float(1 if given["cost_times"] is None else given["cost_times"])} if given["cost_model"] == "size" else {}
    return {"cost_model": given["cost_model"], **times, "slippage_pct": 0.0}


def model_of(broker: Mapping[str, Any]) -> Dict[str, Any]:
    """The fields that name the cost model in what is told and kept of a run; nothing for "fixed"."""
    return {key: broker[key] for key in ("cost_model", "cost_times") if broker.get(key) is not None}


def refuse_slippage(model: Optional[str], sent: Any) -> None:
    if model == "size" and sent is not None:
        raise UserError(msg("按单子大小估的时候不用填滑点。"), field="slippage_pct")


def model_text(broker: Mapping[str, Any]) -> str:
    """按单子大小估（往高里估的），两倍."""
    said, times = MODEL_TEXT[broker.get("cost_model") or "fixed"], broker.get("cost_times", 1.0)
    return said if times == 1 else msg("，").join([said, TIMES_TEXT.get(times) or msg("{times} 倍", times=f"{times:g}")])


#: What the account does with dividends, rights and idle cash (BrokerConfig fields of real prices).
ACCOUNT_SETTINGS = ("dividend_tax", "dividend_tax_rate", "reinvest_dividends", "rights", "cash_rate")


def make_broker_config(broker: Dict[str, Any]) -> BrokerConfig:
    settings = dict(
        commission_buy=broker.get("commission_buy"), commission_sell=broker.get("commission_sell"),
        min_commission=broker.get("min_commission"), slippage_pct=broker.get("slippage_pct", DEFAULT_SLIPPAGE),
        lot_size=broker.get("lot_size"), market=broker.get("market", "auto"), **model_of(broker),
        **{key: broker[key] for key in ACCOUNT_SETTINGS if broker.get(key) is not None},
    )
    included = broker.get("sell_rate_includes")
    if included:
        return InclusiveSellConfig(**settings, sell_rate_includes=tuple(included))
    return BrokerConfig(**settings)


DEFAULT_SLIPPAGE = 0.0005            # 0.05% per side (plan section 7)


def lot_text(lot) -> str:
    if lot.assumed:
        return msg("每手按 {minimum} 股（请核对）", minimum=lot.minimum)
    if lot.minimum == lot.step == 1:
        return msg("按 1 股交易")
    if lot.step == 1:
        return msg("最少 {minimum} 股，之后 1 股递增", minimum=lot.minimum)
    return msg("每手 {minimum} 股", minimum=lot.minimum)


def identity_line(symbol: Symbol, name: Optional[str], lot) -> str:
    parts = ([name] if name and name != symbol.ticker else []) + [
        symbol.ticker, summary.MARKET_LABELS[symbol.market], symbol.currency, lot_text(lot)]
    return msg(" · ").join(parts)


def dated_rate_text(schedule, market: str, component: str, start=None, end=None) -> str:
    """The rate of one dated component over [start, end] as the run was charged it:
    "0.002%", or "0.002%（2022-04-29 起 0.001%）" when it changed inside the window.
    Without a window, the rate in force today."""
    def day(value):
        return value if isinstance(value, date) or value is None else date.fromisoformat(str(value)[:10])

    first, last = day(start), day(end)
    if first is None:
        first = last = date.today()
    rate, _ = schedule.rate(market, component, first)
    changes = sorted((date.fromisoformat(row["from"]), row["rate"])
                     for row in schedule.components(market)[component]["rows"])
    later = [msg("{when} 起 {rate}%", when=when.isoformat(), rate=f"{float(value) * 100:.3g}")
             for when, value in changes if first < when <= (last or first)]
    shown = f"{float(rate) * 100:.3g}%"
    return msg("{rate}（{changes}）", rate=shown, changes=msg("、").join(later)) if later else shown


def assumptions_line(plan, start=None, end=None) -> str:
    """One Chinese line of the run's assumptions (fees, slippage, execution, prices, benchmark).

    start, end: the dates the run traded on (YYYY-MM-DD or date). The rates of the
    dated components are those of these dates (dated_rate_text), not today's."""
    market = plan.market_code
    schedule = default_schedule()
    label = summary.MARKET_LABELS[plan.symbol.market]
    unit = summary.CURRENCY_UNITS.get(plan.symbol.currency, plan.symbol.currency)
    broker = plan.broker
    rate_default, min_default = schedule.commission_default(market)
    buy = broker.get("commission_buy")
    sell = broker.get("commission_sell")
    minimum = broker.get("min_commission")
    rate = float(rate_default) if buy is None and sell is None else None
    if rate is not None:
        commission = msg("佣金 0") if rate == 0 and (minimum or float(min_default)) == 0 else \
            msg("佣金 {rate} 最低 {least} {unit}", rate=f"{rate * 100:.3g}%",
                least=f"{float(minimum if minimum is not None else min_default):g}", unit=unit)
    else:
        sides = {f"{(buy if buy is not None else float(rate_default)) * 100:.3g}%",
                 f"{(sell if sell is not None else float(rate_default)) * 100:.3g}%"}
        commission = msg("佣金 {rate} 最低 {least} {unit}", rate="/".join(sorted(sides)),
                         least=f"{float(minimum if minimum is not None else min_default):g}", unit=unit)
    kind = market_rules.instrument_kind(plan.symbol.ticker, market)
    included = set(broker.get("sell_rate_includes") or [])
    taxes = []
    for component, spec in schedule.components(market).items():
        if kind not in spec["applies_to"]:
            continue
        if component == "stamp_duty" and getattr(getattr(plan, "facts", None), "stamp_exempt", None):
            continue
        both = "buy" in spec["sides"]
        if component == "sec_fee":
            taxes.append(msg("卖出 SEC 费按当时费率"))
        elif component == "stamp_duty" and component in included:
            # A legacy request's sell rate already holds it (translate_legacy_fees).
            taxes.append(msg("买入印花税按当时税率，卖出印花税含在卖出佣金里") if both else msg("卖出印花税含在卖出佣金里"))
        elif component == "stamp_duty":
            taxes.append(msg("印花税按当时税率（双边）") if both else msg("卖出印花税按当时税率"))
        else:
            taxes.append(FEE_RATES[component].format(
                rate=dated_rate_text(schedule, market, component, start, end)))
    fees = msg("{market}费率（{fees}）", market=label, fees=msg("，").join([commission] + taxes))
    slippage = float(broker.get("slippage_pct") if broker.get("slippage_pct") is not None else DEFAULT_SLIPPAGE)
    benchmark = getattr(plan, "benchmark", None)
    compare = msg("对比{index}", index=INDEX_NAMES.get(benchmark, benchmark)) if benchmark else msg("不对比指数")
    if model_of(broker):
        return {"hfq": msg("{fees}，买卖的代价{model}，下一个交易日开盘成交，后复权，{compare}"),
                "real": msg("{fees}，买卖的代价{model}，下一个交易日开盘成交，真实价格，{compare}"),
                "": msg("{fees}，买卖的代价{model}，下一个交易日开盘成交，不复权，{compare}")}.get(
            getattr(plan, "adjust", "qfq"), msg("{fees}，买卖的代价{model}，下一个交易日开盘成交，前复权，{compare}")).format(
            fees=fees, model=model_text(broker), compare=compare)
    line = {"hfq": msg("{fees}，滑点 {slippage}%，下一个交易日开盘成交，后复权，{compare}"),
            "real": msg("{fees}，滑点 {slippage}%，下一个交易日开盘成交，真实价格，{compare}"),
            "": msg("{fees}，滑点 {slippage}%，下一个交易日开盘成交，不复权，{compare}")}.get(
        getattr(plan, "adjust", "qfq"), msg("{fees}，滑点 {slippage}%，下一个交易日开盘成交，前复权，{compare}"))
    return line.format(fees=fees, slippage=f"{slippage * 100:.3g}", compare=compare)
