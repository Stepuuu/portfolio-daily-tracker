"""Rule-generated caveats for a backtest result.

Each caveat is ``{"code", "level", "text"}``: ``code`` is stable for code that
reads the result, ``level`` is ``info`` or ``warning``, ``text`` is the Chinese
sentence shown to the user. Rules only read facts the run recorded; nothing is
inferred from the strategy's code.
"""
from __future__ import annotations

from collections import Counter
from typing import Any, Dict, Iterable, List, Optional, Sequence

from backtesting.broker import market_rules
from backtesting.broker.cash_rates import cash_rate
from backtesting.broker.fees import NOT_MODELLED, OLD_TRANSFER_FEE, TRANSFER_FEE_BY_VALUE, not_modelled_hk
from backtesting.summary import CURRENCY_SYMBOLS, money
from core.texts import msg

INFO, WARNING = "info", "warning"

REASON_TEXT = {
    "lot_unaffordable": msg("一手超过可用资金"),
    "insufficient_cash": msg("资金不足"),
    "limit_up": msg("涨停买不进"),
    "limit_down": msg("跌停卖不出"),
    "suspended": msg("停牌或缺少当日行情"),
    "t_plus_one": msg("T+1 当日不能卖出"),
    "volume_cap": msg("超过当日成交量的 10%"),
    "limit_queue": msg("涨跌停排队只成交一部分"),
    "below_min_lot": msg("数量不足一手"),
    "no_position": msg("没有可卖持仓"),
    "price_not_reached": msg("限价未触及"),
    "lot_rounding": msg("数量不是整手"),
    "end_of_data": msg("数据结束时仍未成交"),
    "position_closed": msg("持仓已被同一根K线上更早的卖出卖完"),
    "odd_lot": msg("卖出数量不符合整手规则（不足一手的零股须一次性全部卖出，不能卖零碎股数）"),
}

FINAL_MISS = ("expired", "open_at_end", "rejected", "cancelled")


def caveat(code: str, level: str, text: str) -> Dict[str, str]:
    return {"code": code, "level": level, "text": text}


def _money(value, digits: int = 0) -> str:
    return f"{float(value):,.{digits}f}"


def lot_caveats(unfilled: Iterable[dict], symbols: Iterable[str], config) -> List[Dict[str, str]]:
    out = []
    unaffordable = [entry for entry in unfilled if entry.get("reason") == "lot_unaffordable"]
    if unaffordable:
        first = unaffordable[0]
        cost, budget = float(first.get("lot_cost", 0)), float(first.get("budget", 0))
        digits = 2 if _money(cost) == _money(budget) else 0                   # else it says that 152,440 is more than 152,440
        out.append(caveat(
            "lot_unaffordable", WARNING,
            msg("有 {count} 次买入信号没有下单：一手（{lot} 股，约 {lot_cost}）超过该信号可用的资金（约 {budget}）。交易少或为零是资金不够一手，不是没有信号；可提高本金或仓位比例，"
                "或核对每手股数。", count=len(unaffordable), lot=first.get('lot'), lot_cost=_money(cost, digits), budget=_money(budget, digits)),
        ))
    assumed = [symbol for symbol in symbols if config.lot_rule_for(symbol).assumed]
    if assumed:
        out.append(caveat(
            "lot_assumed", INFO,
            msg("{symbols}：{note}。", symbols=msg("、").join(assumed), note=market_rules.HK_LOT_NOTE),
        ))
    return out


def _reasons(counts: Counter) -> str:
    return msg("，").join(msg("{reason} {count} 次", reason=REASON_TEXT.get(reason, reason), count=count)
                         for reason, count in counts.most_common())


def unfilled_caveats(unfilled: Iterable[dict]) -> List[Dict[str, str]]:
    entries = [entry for entry in unfilled if entry.get("reason") != "lot_unaffordable"]
    waiting = [entry for entry in entries if entry.get("reason") == "end_of_data"]
    entries = [entry for entry in entries if entry.get("reason") != "end_of_data"]
    # Nothing went wrong with those: there was no next day.
    still = [caveat("unfilled_signals", INFO, msg("最后一天收盘后还有 {count} 个委托在等，要到下一个交易日才能成交，没有算进来。", count=len(waiting)))] if waiting else []
    if not entries:
        return still
    counts = Counter(entry.get("reason") for entry in entries)
    reasons = _reasons(counts)
    missed = sum(1 for entry in entries if entry.get("outcome") in FINAL_MISS)
    late = sum(1 for entry in entries if entry.get("outcome") == "filled_late")
    partial = sum(1 for entry in entries if entry.get("outcome") == "partial")
    outcomes = msg("，").join(text for text in (
        msg("{missed} 个最终没有成交", missed=missed) if missed else "",
        msg("{late} 个推迟成交", late=late) if late else "",
        msg("{partial} 个只成交了一部分", partial=partial) if partial else "",
    ) if text)
    return [caveat(
        "unfilled_signals", WARNING if missed else INFO,
        msg("有 {count} 个委托没有按时全部成交（{reasons}）：{outcomes}。按条件买入的只等 1 天，按日期买入和一直持有会等到能买为止；卖不出的最多再试 20 天。每一个都列在“交易”里。",
            count=len(entries), reasons=reasons, outcomes=outcomes),
    ), *still]


def stop_carried_caveats(unfilled: Iterable[dict], config=None) -> List[Dict[str, str]]:
    """Stops that triggered but could not sell in full on the trigger bar."""
    carried = [entry for entry in unfilled if entry.get("carried_by")]
    if not carried:
        return []
    counts = Counter((entry.get("reasons") or [entry.get("reason")])[0] for entry in carried)
    reasons = _reasons(counts)
    missed = sum(1 for entry in carried if entry.get("outcome") in FINAL_MISS)
    retry = getattr(config, "sell_retry_bars", 20)
    return [caveat(
        "stop_carried", WARNING if missed else INFO,
        msg("有 {count} 个止损触发后当天没能全部卖出（{reasons}）：止损一旦触发就不再撤回，未卖出的部分转为市价卖单，从下一个交易日起按开盘价卖出（与普通卖单一样最多重试 {retry} 个交易日），"
            "成交价可能明显低于止损价", count=len(carried), reasons=reasons, retry=retry)
        + (msg("；其中 {missed} 个最终仍未卖出，之后这部分持仓没有止损保护", missed=missed) if missed else "")
        + msg("。每一个都列在“交易”里。"),
    )]


def warmup_caveats(warmup_info: Dict[str, Dict[str, Any]], bar_counts: Dict[str, int]) -> List[Dict[str, str]]:
    out = []
    for symbol, info in warmup_info.items():
        needed, available = info.get("bars", 0), info.get("available", 0)
        if not needed:
            continue
        if info.get("first_date") is None:
            out.append(caveat(
                "warmup_short", WARNING,
                msg("{symbol}只有 {bars} 天行情，不超过要提前读的 {needed} 天，策略一次也没有运行。", symbol=symbol,
                    bars=bar_counts.get(symbol, 0), needed=needed),
            ))
        elif info.get("requested_start") and available < needed:
            out.append(caveat(
                "warmup_short", WARNING,
                msg("{symbol}在开始日 {requested_start} 之前只有 {available} 天行情，少于要提前读的 {needed} 天：策略从 {first_date} "
                    "才开始运行，此前不交易，也不计入收益和风险统计。", symbol=symbol, requested_start=info['requested_start'],
                    available=available, needed=needed, first_date=info['first_date']),
            ))
    return out


FEW_TRADES = 10


def few_trades_caveats(closed_trades: Optional[int]) -> List[Dict[str, str]]:
    if closed_trades is None or closed_trades >= FEW_TRADES:
        return []
    return [caveat(
        "few_trades", WARNING,
        msg("只有 {closed_trades} 笔完整交易（少于 {few_trades} 笔）：胜率、盈亏比、利润因子等交易统计偶然性很大，不足以判断这个方法好不好。",
            closed_trades=closed_trades, few_trades=FEW_TRADES),
    )]


#: What stands in front of an amount, by the market of BrokerConfig.
_SIGNS = {market_rules.A_SHARE: CURRENCY_SYMBOLS["CNY"], market_rules.HK: CURRENCY_SYMBOLS["HKD"], market_rules.US: CURRENCY_SYMBOLS["USD"]}


def end_mark_caveats(end_mark: Optional[Dict[str, Any]], config=None) -> List[Dict[str, str]]:
    if not end_mark:
        return []
    markets = {config.market_for(position["symbol"]) for position in end_mark["positions"]} if hasattr(config, "market_for") else set()
    sign, pnl = _SIGNS.get(markets.pop(), "") if len(markets) == 1 else "", end_mark["pnl"]
    symbols = msg("、").join(position["symbol"] for position in end_mark["positions"])
    text = (msg("最后还拿着{symbols}：按 {date} 的收盘价算，扣掉卖出要付的费用。这笔 {pnl} 算在总收益里，不算在胜率里。",
                symbols=symbols, date=end_mark['date'], pnl=f"{'-' if pnl < 0 else '+'}{sign}{abs(pnl):,.2f}"))
    blocked = [p for p in end_mark["positions"] if p.get("blocked")]
    if blocked:
        detail = msg("；").join(p["symbol"] + " " + _blocked_text(p) for p in blocked)
        return [caveat("end_mark", WARNING, text + msg("其中{detail}，实际无法按这个价格卖出，结果可能偏乐观。", detail=detail))]
    return [caveat("end_mark", INFO, text)]


def _blocked_text(position: Dict[str, Any]) -> str:
    """Why an end-marked position could not really be sold on its last day."""
    if position["blocked"] == "limit_down":
        return msg("当日一字跌停")
    if position["blocked"] == "t_plus_one":
        quantity = position.get("blocked_quantity") or 0
        whole = not quantity or quantity >= position.get("quantity", quantity)
        if whole:
            return msg("当日买入（A 股 T+1，当天不能卖出）")
        return msg("有 {quantity} 股是当日买入（A 股 T+1，当天不能卖出）", quantity=f"{quantity:g}")
    return msg("当日停牌或没有行情")


def adjustment_caveats(adjustments: Optional[Dict[str, str]]) -> List[Dict[str, str]]:
    """Unadjusted (adjust="") symbols: dividends and corporate actions are not in the prices."""
    raw = [symbol for symbol, adjust in (adjustments or {}).items() if adjust == ""]
    if not raw:
        return []
    indices = [symbol for symbol in raw if str(symbol).upper().startswith("IDX:")]
    stocks = [symbol for symbol in raw if symbol not in indices]
    out = []
    if stocks:
        out.append(caveat(
            "unadjusted_prices", WARNING,
            msg("{symbols} 用的是不复权价格：分红、送转、拆合股都没有计入，除权日的价格下跳被当成亏损，分红现金也没有到账，收益被低估或扭曲。疑似除权日扫描只能发现大幅跳空，发现不了现金分红，"
                "没有发现不代表结果可靠；要得到可靠的收益，请把价格改成“真实价格”。", symbols=msg("、").join(stocks)),
        ))
    if indices:
        out.append(caveat(
            "unadjusted_prices", INFO,
            msg("{symbols} 是价格指数，不含成分股分红：按它计算的收益低于跟踪该指数的全收益投资。", symbols=msg("、").join(indices)),
        ))
    return out


MARKET_NAMES = {"a_share": msg("A股"), "hk": msg("港股"), "us": msg("美股")}
CURRENCIES = {"a_share": "CNY", "hk": "HKD", "us": "USD"}


def fee_caveats(fee_assumptions: Iterable) -> List[Dict[str, str]]:
    assumptions = list(fee_assumptions)
    if not assumptions:
        return []
    markets = sorted({market for market, _ in assumptions})
    first = min(day for _, day in assumptions)
    names = msg("、").join(MARKET_NAMES.get(market, market) for market in markets)
    return [caveat(
        "fee_assumed", WARNING,
        msg("有 {count} 个交易日的成交早于费率表收录的起始日期（最早 {first}，{markets}）：这些成交的税费按最早收录的费率估算（早期费率简化），与当时实际费率可能不同。",
            count=len(assumptions), first=first, markets=names),
    )]


def fee_limit_caveats(symbols: Iterable[str], config, first_day: Optional[str] = None) -> List[Dict[str, str]]:
    """One fee_not_modelled caveat per market the run touches whose fees are not
    fully modelled (fee_schedules.json `ignored`, worded in fees.NOT_MODELLED; for HK
    the ETF stamp-duty relief only where it can apply, fees.not_modelled_hk). ``first_day``: of the run;
    what was charged otherwise until 2015 is told to a run that reaches so far back."""
    markets: Dict[str, List[str]] = {}
    for symbol in symbols:
        try:
            market = config.market_for(symbol)
        except ValueError:
            continue
        markets.setdefault(market, []).append(symbol)
    out = []
    for market in sorted(markets, key=lambda m: list(MARKET_NAMES).index(m) if m in MARKET_NAMES else 9):
        level, text = not_modelled_hk(markets[market]) if market == "hk" else NOT_MODELLED.get(market, ("", ""))
        if market == "a_share" and first_day is not None and str(first_day) < TRANSFER_FEE_BY_VALUE:
            text = text + OLD_TRANSFER_FEE
        if text:
            out.append(caveat("fee_not_modelled", WARNING if level == "warning" else INFO, text))
    return out


def tax_caveats(events: Iterable[Dict[str, Any]], config) -> List[Dict[str, str]]:
    """What the dividend tax of a run leaves out (events: rows of the run record, contracts.EventRow)."""
    held = [event for event in events if event["shares_before"]]
    markets = {event["symbol"]: config.market_for(event["symbol"]) for event in held}
    ruled = getattr(config, "dividend_tax", "none") == "rule"
    rate = getattr(config, "dividend_tax_rate", 0.0) if ruled else 0.0
    out = []
    for mainland in (True, False):
        if ruled if mainland else rate:
            continue
        # Shares of another company, booked at their value, are no dividend; the page keeps the two apart as well.
        paid = [event for event in held if event["dividend"] > 0 and (markets[event["symbol"]] == "a_share") is mainland
                and not {"spin_off", "in_kind"} & set(event["kinds"])]
        if not paid:
            continue
        symbols = msg("、").join(dict.fromkeys(event["symbol"] for event in paid))
        amount = msg("、").join(money(sum(event["dividend"] for event in paid if markets[event["symbol"]] == market), CURRENCIES[market])
                               for market in CURRENCIES if market in {markets[event["symbol"]] for event in paid})
        out.append(caveat("dividend_tax_not_taken", INFO, msg(
            "{symbols}的分红 {amount} 没有扣股息税：这次的设定是不算。实际持有不到一年就卖出要补扣，收益会低一些。", symbols=symbols, amount=amount) if mainland else msg(
            "{symbols}的分红 {amount} 没有扣股息税：每个人的税率不同，在“设定”里填上税率就会扣。", symbols=symbols, amount=amount)))
    bonus = [event for event in held if ruled and markets[event["symbol"]] == "a_share" and event["share_ratio"] > 0 and "bonus" in event["kinds"]]
    if bonus:
        out.append(caveat("bonus_tax_not_modelled", INFO, msg(
            "{symbols}在 {dates} 送转股：送股按每股 1 元面值计的股息税没有计算，转增股本来就不扣。",
            symbols=msg("、").join(dict.fromkeys(event["symbol"] for event in bonus)), dates=msg("、").join(event["ex_date"] for event in bonus[:3]))))
    return out


#: So much above what cash could really earn (yearly) is no rounding any more.
RATE_MARGIN = 0.01


def _above_market(typed: Any, currency: str, dates: Sequence[str]) -> Optional[Dict[str, str]]:
    """{rate, usual} in words when a typed interest rate lies far above the market's of the time, else None."""
    if not isinstance(typed, (int, float)) or isinstance(typed, bool) or not typed or not dates:
        return None
    try:
        usual = max(cash_rate(currency, day) for day in (dates[0], dates[len(dates) // 2], dates[-1]))
    except ValueError:                                                    # no table for this currency
        return None
    return {"rate": f"{typed * 100:g}%", "usual": f"{usual * 100:.1f}%"} if typed > usual + RATE_MARGIN else None


def interest_caveats(record, currency: str) -> List[Dict[str, str]]:
    """What a typed interest rate far above the market's of the time did to the return: money that no method earned. ``record``: the run
    record."""
    said, earned = _above_market(record["config"].get("cash_rate"), currency, record["dates"]), sum(amount for _, amount in record["interest"])
    if said is None or earned <= 0:
        return []
    return [caveat("interest_above_market", WARNING, msg(
        "现金按你设的每年 {rate} 计息，当时的市场利率最高约 {usual}：总收益里光利息就有 {points} 个百分点，那不是方法赚的。",
        points=f"{earned / record['capital'] * 100:.1f}", **said))]


def interest_note(typed: Any, currency: str, dates: Sequence[str]) -> Optional[str]:
    """The same for the many runs of a search, each with interest of its own: ``typed`` is what was put in as the interest on cash."""
    said = _above_market(typed, currency, dates)
    return None if said is None else msg("现金按你设的每年 {rate} 计息，当时的市场利率最高约 {usual}：下面的收益里都有这样的利息，那不是方法赚的。", **said)


#: How the data layer's note about a money market fund begins (data/loader.py) whose price does not hold what it earns.
MONEY_FUND = "这是货币基金"


def money_fund_note(checks: Iterable[Any]) -> Optional[str]:
    """That note, when one of the data checks (contracts.DataCheck, or its dict) has it: whoever sees 0 % must read it beside the 0 %."""
    details = (check.get("detail") if isinstance(check, dict) else check.detail for check in checks)
    return next((note for detail in details for note in (detail or {}).get("notes") or () if note.startswith(MONEY_FUND)), None)


def money_fund_caveats(checks: Iterable[Any]) -> List[Dict[str, str]]:
    note = money_fund_note(checks)
    return [] if note is None else [caveat("money_fund", WARNING, note)]


def build_caveats(
    *,
    unfilled: List[dict],
    symbols: List[str],
    config,
    warmup_info: Optional[Dict[str, Dict[str, Any]]] = None,
    bar_counts: Optional[Dict[str, int]] = None,
    end_mark: Optional[Dict[str, Any]] = None,
    closed_trades: Optional[int] = None,
    fee_assumptions: Iterable = (),
    extra: Optional[List[Dict[str, Any]]] = None,
    adjustments: Optional[Dict[str, str]] = None,
    single_entry: bool = False,
    events: Iterable[Dict[str, Any]] = (),
    first_day: Optional[str] = None,
) -> List[Dict[str, str]]:
    """All caveats of a run, warnings first.

    Codes: warmup_short, lot_unaffordable, lot_assumed, unfilled_signals,
    stop_carried, few_trades, end_mark, fee_assumed, fee_not_modelled,
    unadjusted_prices, dividend_tax_not_taken, bonus_tax_not_modelled.

    adjustments: symbol -> adjust ("qfq" / "hfq" / "") of the bars each symbol
    ran on; an unadjusted symbol always gets the unadjusted_prices caveat.
    single_entry: the strategy buys at most once by design (一直持有, a buy date):
    one round trip at most, so there is no few_trades caveat (nothing to act on).
    events: the corporate actions as the account booked them (the run record's rows).
    first_day: of the run (YYYY-MM-DD).
    """
    out: List[Dict[str, str]] = []
    out += adjustment_caveats(adjustments)
    out += warmup_caveats(warmup_info or {}, bar_counts or {})
    out += lot_caveats(unfilled, symbols, config)
    out += unfilled_caveats(unfilled)
    out += stop_carried_caveats(unfilled, config)
    out += [] if single_entry else few_trades_caveats(closed_trades)
    out += end_mark_caveats(end_mark, config)
    out += fee_caveats(fee_assumptions)
    out += fee_limit_caveats(symbols, config, first_day)
    out += tax_caveats(events, config)
    out += list(extra or [])
    order = {WARNING: 0, INFO: 1}
    return sorted(out, key=lambda item: order.get(item["level"], 2))


def reason_counts(unfilled: Iterable[dict]) -> Counter:
    return Counter(entry.get("reason") for entry in unfilled)
