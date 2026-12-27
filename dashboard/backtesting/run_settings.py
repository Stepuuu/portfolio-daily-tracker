"""The settings of a run in words: ``settings`` of a result and of the look before a run (``Setting`` of the pages contract).

    settings_of(plan, last=None) -> [{key, label, value, text, default, group}]
    params_text(settings)        "均线天数 20 日 · 止损 8%", for a list row

``key`` is the field of POST /runs ("dates" stands for period, start_date and end_date: a preset has a parameter of the name period), or the
name of a parameter (group "strategy"); ``value`` what the request would hold; ``default``: it is what a run gets when nobody chooses, also when the
request names it (a run opened from a search names all of its settings)."""
from __future__ import annotations

import math
from typing import Any, Dict, List, Mapping, Optional

from backtesting import summary
from backtesting.broker import market_rules
from backtesting.broker.fees import default_schedule
from backtesting.contracts import mode_name
from backtesting.run_costs import model_of, model_text
from core.texts import msg

PERIOD_TEXT = {"1y": msg("近 1 年"), "3y": msg("近 3 年"), "5y": msg("近 5 年"), "10y": msg("近 10 年"), "custom": msg("自选日期")}
PRICE_TEXT = {"real": msg("真实价格，分红和拆股记进账户"), "qfq": msg("前复权：分红算作立刻再买入，成交价和股数不是当时的"),
              "hfq": msg("后复权：分红算作立刻再买入，成交价和股数不是当时的"), "none": msg("不复权：分红和拆股都没有计入")}
#: The capital of a run when nobody typed one and it pays for a lot.
DEFAULT_CAPITAL = 100_000.0
#: Why the prices are adjusted although nobody asked for it.
REMEMBERS = msg("前复权：这个策略自己记住价格，按前复权运行")


def number_text(value: Any) -> str:
    """12.0 -> 12, 0.05 -> 0.05."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return str(value)
    return f"{value:,.0f}" if float(value).is_integer() and abs(value) < 1e15 else f"{value:.10g}"


def value_text(param: Mapping[str, Any], value: Any) -> str:
    """A parameter's value with its unit: 20 日, 8%, 开."""
    if value is None or value == "":
        return msg("不限") if "date" in (param.get("type"), param.get("unit")) else msg("没有")
    if isinstance(value, bool):
        return msg("开") if value else msg("关")
    chosen = next((choice["label"] for choice in param.get("choices") or [] if choice["value"] == value), None)
    if chosen is not None:
        return chosen
    text, unit = number_text(value), param.get("unit")
    if not unit or unit == "date":
        return text
    return f"{text}%" if unit == "%" else msg("{value} {unit}", value=text, unit=unit)


def percent(rate: float) -> str:
    """0.00025 -> 0.025%."""
    return f"{rate * 100:.6g}%"


def _setting(key: str, label: str, value: Any, text: str, default: bool, group: str) -> Dict[str, Any]:
    return {"key": key, "label": label, "value": value, "text": text, "default": bool(default), "group": group}


def params_of(plan) -> List[Dict[str, Any]]:
    """The parameters of the method as the plan has them: Param rows with ``value`` and ``chosen``."""
    asked = plan.strategy_info.get("params") or {}
    known = {param["key"]: param for param in plan.params_form or ()}
    values = plan.param_values
    out = []
    for key in [*known, *(key for key in values if key not in known)]:
        if key in ("spec",) or key not in values and key not in known:
            continue
        param = known.get(key) or {"key": key, "label": key, "unit": None, "choices": None, "type": None}
        usual, value = param.get("default"), values.get(key, param.get("default"))
        out.append({**param, "value": value, "chosen": key in asked and (usual is None or value != usual)})
    return out


def lot_text(plan, lot: market_rules.LotRule, ruled: market_rules.LotRule) -> str:
    """The shares of a lot, and how far that is known. ``ruled``: the lot when nobody types one."""
    count = f"{lot.minimum:,}"
    if lot.assumed:
        return msg("{count} 股", count=count) + msg("（没有查到，先按这个算）")
    if plan.symbol.market == "HK" and lot == ruled:
        # The exchange states one number, that of today; companies change it.
        return msg("按今天的每手 {count} 股，以前可能不同", count=count)
    return msg("{count} 股", count=count)


def dividend_tax_text(plan) -> str:
    """What happens to the dividends of this instrument, in words."""
    rule, rate = plan.broker.get("dividend_tax"), plan.broker.get("dividend_tax_rate") or 0
    if rule == "none":
        return msg("不算")
    if plan.symbol.market == "CN":
        if plan.symbol.kind == "etf":
            return msg("基金分红不扣税")
        now = msg("按持有时间扣：一个月内 20%，一年内 10%，更久不扣")
        before = msg("{said}；2013 年到 2015-09-07 的分红，拿满一年以上扣 5%", said=now)                  # the notice of 2012, until that of 2015
        return now if plan.start >= "2015-09-08" else before if plan.start > "2013-01-04" else \
            msg("{said}；2013 年以前的分红到账时先扣 10%", said=before)
    return msg("每次分红扣 {rate}", rate=percent(rate)) if rate else msg("没有扣（可以填自己的税率）")


def capital_text(plan) -> str:
    """¥100,000; a raised one that nobody typed says why it is another amount than usual."""
    amount = summary.money(plan.capital, plan.symbol.currency)
    return msg("{amount}，买得起一手的整数本金", amount=amount) if getattr(plan, "capital_auto", False) and plan.capital != DEFAULT_CAPITAL else amount


def settings_of(plan, last: Optional[str] = None) -> List[Dict[str, Any]]:
    """Every setting of the plan. ``last``: the last day of the bars, when the run has been made."""
    broker, chosen, market = plan.broker, plan.chosen, plan.market_code
    schedule = default_schedule()
    rate, minimum = (float(value) for value in schedule.commission_default(market))
    lot, ruled = (market_rules.lot_rule(plan.symbol.ticker, market, typed, plan.facts) for typed in (broker.get("lot_size"), None))
    unit = summary.CURRENCY_UNITS.get(plan.symbol.currency, plan.symbol.currency)
    used = lambda name, usual: usual if broker.get(name) is None else broker[name]                    # noqa: E731
    out = [_setting(param["key"], param["label"], param["value"], value_text(param, param["value"]), not param["chosen"], "strategy")
           for param in params_of(plan)]
    out.append(_setting("dates", msg("区间"), plan.period_preset, msg("{period}（{start} 至 {end}）", period=PERIOD_TEXT.get(plan.period_preset, plan.period_preset),
                        start=plan.start, end=last or plan.end), "period" not in chosen, "period"))
    out.append(_setting("warmup", msg("提前读的天数"), plan.warmup, msg("{count} 个交易日", count=plan.warmup),
                        plan.warmup_auto or plan.warmup == getattr(getattr(plan, "method", None), "warmup", None), "period"))
    out.append(_setting("capital", msg("本金"), plan.capital, capital_text(plan), "capital" not in chosen, "account"))
    # On the STAR board and in Beijing the step is one share: a typed 200 or 100 is another rule there.
    out.append(_setting("lot_size", msg("每手股数"), lot.minimum, lot_text(plan, lot, ruled),
                        broker.get("lot_size") is None or (lot.minimum, lot.step) == (ruled.minimum, ruled.step), "account"))
    if plan.adjust == "real":
        cash = broker.get("cash_rate") or 0
        tax = broker.get("dividend_tax_rate") if broker.get("dividend_tax") != "none" and "dividend_tax" in chosen and broker.get("dividend_tax_rate") \
            else broker.get("dividend_tax")
        out += [
            _setting("dividend_tax", msg("股息税"), tax, dividend_tax_text(plan), "dividend_tax" not in chosen, "account"),
            _setting("reinvest_dividends", msg("分红再买入"), bool(broker.get("reinvest_dividends")),
                     msg("到账后买回同一只股票") if broker.get("reinvest_dividends") else msg("留作现金"), "reinvest_dividends" not in chosen, "account"),
            _setting("rights", msg("配股"), broker.get("rights"), msg("钱够就参加") if broker.get("rights") == "subscribe" else msg("不参加"),
                     "rights" not in chosen, "account"),
            _setting("cash_rate", msg("现金利息"), cash, msg("按当时的市场利率") if cash == "market" else msg("不计") if not cash else
                     msg("每年 {rate}", rate=percent(cash)), "cash_rate" not in chosen, "account")]
    for key, label, usual in (("commission_buy", msg("买入佣金"), rate), ("commission_sell", msg("卖出佣金"), rate)):
        out.append(_setting(key, label, used(key, usual), percent(used(key, usual)), used(key, usual) == usual, "cost"))
    least = used("min_commission", minimum)
    out.append(_setting("min_commission", msg("每笔最低佣金"), least, msg("{value} {unit}", value=number_text(least), unit=unit), least == minimum, "cost"))
    slip = float(broker.get("slippage_pct") or 0)
    out.append(_setting("cost_model", msg("买卖的代价"), broker["cost_model"], model_text(broker), "cost_model" not in chosen, "cost") if model_of(broker) else
               _setting("slippage_pct", msg("滑点"), slip, msg("每边 {rate}", rate=percent(slip)), "slippage_pct" not in chosen, "cost"))
    mode = mode_name(plan.adjust)
    out.append(_setting("adjust", msg("价格"), mode, REMEMBERS if mode == "qfq" and plan.remembers and "adjust" not in chosen else PRICE_TEXT[mode],
                        "adjust" not in chosen, "price"))
    out.append(_setting("fill", msg("成交"), "next_open", msg("收盘后下单，下一个交易日开盘成交"), True, "price"))
    out.append(_setting("benchmark", msg("对比指数"), plan.benchmark or "none", plan.benchmark_label or msg("不对比"), "benchmark" not in chosen, "price"))
    return out


def params_text(settings: List[Dict[str, Any]], most: int = 6) -> str:
    """快线天数 10 日 · 慢线天数 30 日: the parameters of a run in one line, and its prices when they are not the traded ones: two runs of a list on
    different prices are no comparison. A date that nobody chose is left out."""
    shown = [msg("{label} {text}", label=item["label"], text=item["text"]) for item in settings
             if item["group"] == "strategy" and item["value"] not in (None, "")][:most]
    prices = next((item["value"] for item in settings if item["key"] == "adjust"), "real")
    shown += [summary.ADJUST_LABELS["" if prices == "none" else prices]] if prices in ("qfq", "hfq", "none") else []
    return msg(" · ").join(shown) if shown else ""


def short_params(settings: List[Dict[str, Any]], most: int = 2) -> str:
    """10/30: the numbers of a run, for its title. Only one or two numbers of days, as everybody writes them: 8/20/10 for per cent, per cent and days, or
    20/1.2 for days and a ratio, does not say what it is; params_text does."""
    given = [item for item in settings if item["group"] == "strategy"]
    days = all(str(item["text"]).endswith("日") and isinstance(item["value"], (int, float)) and math.isfinite(item["value"]) for item in given)
    return "/".join(number_text(item["value"]) for item in given) if days and len(given) <= most else ""


def method_line(method: str, settings: List[Dict[str, Any]]) -> str:
    """双均线 10/30."""
    numbers = short_params(settings)
    return msg("{label} {text}", label=method, text=numbers) if numbers else method


def title_of(name: Optional[str], ticker: str, method: str, settings: List[Dict[str, Any]]) -> str:
    """贵州茅台 · 双均线 10/30."""
    return msg(" · ").join([name or ticker.split(":", 1)[-1], method_line(method, settings)])
