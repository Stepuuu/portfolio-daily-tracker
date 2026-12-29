"""``PortfolioResult`` of the pages contract (frontend/src/features/backtest/portfolio/contract.ts) from a finished run.

    build(plan, record, stocks, compared, trust, now=..., index=...) -> the result
    title_of(plan)                                  五只股票 · 涨得最多的 2 只 · 近 5 年
    about_of(plan)                                  每周末调仓 · 本金 ¥300,000: what tells two runs of the same title apart
    settings_of(plan, last, index_label)            every setting in words

It works nothing out anew: money comes from the record, the comparison from compare.py, and every cost by stock and part from ``compare.costs_of``."""
from __future__ import annotations

from collections import defaultdict
from decimal import Decimal
from typing import Any, Dict, List, Mapping, Optional, Sequence

from backtesting import summary
from backtesting.broker.fees import default_schedule
from backtesting.contracts import grow_shares
from backtesting.index_line import IndexLine
from backtesting.portfolio.compare import Compared, _cents, _number, costs_of
from backtesting.portfolio.contracts import Holding, PortfolioRecord
from backtesting.portfolio.engine import reason_text
from backtesting.portfolio.plan import PortfolioPlan
from backtesting.portfolio.trust import gone_text
from backtesting.run_costs import MARKET_CODES, model_text
from backtesting.run_plan import usual_model
from backtesting.run_settings import PERIOD_TEXT, number_text, percent
from core.texts import msg

SCHEMA = 1
PART_LABELS = {"commission": msg("佣金"), "stamp_duty": msg("印花税"), "other_fees": msg("过户费等"), "spread": msg("点差（估计）"), "impact": msg("冲击（估计）"),
               "slippage": msg("滑点"), "dividend_tax": msg("股息税"), "exchange": msg("换汇")}
FEES = ("commission", "stamp_duty", "other_fees")
_COUNTED = {2: msg("两只股票"), 3: msg("三只股票"), 4: msg("四只股票"), 5: msg("五只股票"), 6: msg("六只股票"), 7: msg("七只股票"), 8: msg("八只股票"),
            9: msg("九只股票"), 10: msg("十只股票")}
_MONTHS = (msg("1 月"), msg("2 月"), msg("3 月"), msg("4 月"), msg("5 月"), msg("6 月"), msg("7 月"), msg("8 月"), msg("9 月"), msg("10 月"), msg("11 月"), msg("12 月"))
_SCHEDULES = {"day": msg("每天收盘后决定"), "week": msg("每周最后一个交易日收盘后决定"), "month": msg("每月最后一个交易日收盘后决定"), "quarter": msg("每季度最后一个交易日收盘后决定"),
              "once": msg("只在开始时买一次")}
_EVENINGS = {"day": msg("每日调仓"), "week": msg("每周末调仓"), "month": msg("每月末调仓"), "quarter": msg("每季度末调仓"), "once": msg("只在开始时买一次")}
#: The evenings of a method when nobody chooses, and the band that 固定比例 has then; what 涨得最多的几只 looks back.
USUAL_BAND, USUAL_LOOKBACK = 0.05, 60
_IN = {("CN",): msg("A 股{said}"), ("HK",): msg("港股{said}"), ("US",): msg("美股{said}"), ("HK", "US"): msg("港股和美股{said}")}


def _six(value: Any) -> float:
    return round(float(value), 6) + 0.0


def _day(day: str) -> str:
    return msg("{month} {day} 日", month=_MONTHS[int(day[5:7]) - 1], day=int(day[8:10]))


# ------------------------------------------------------------------ #
#  Words
# ------------------------------------------------------------------ #

def _way(plan: PortfolioPlan) -> str:
    method = plan.method
    if method["kind"] == "score":
        return msg("多因子排名前 {count} 只", count=method["count"])
    if method["kind"] == "code":
        return method["name"].strip() or msg("自定义组合策略")
    if method["kind"] == "top":
        return msg("涨得最多的 {count} 只", count=method["count"])
    if method["kind"] == "above":
        return msg("各自在 {days} 日均线上才拿", days=method["days"])
    return msg("各买一样多")


def title_of(plan: PortfolioPlan) -> str:
    count = len(plan.stocks)
    span = PERIOD_TEXT[plan.period] if plan.period != "custom" else msg("{start} 起", start=plan.start) if plan.open_end else \
        msg("{start} 至 {end}", start=plan.start, end=plan.end)
    stocks = _COUNTED.get(count) or msg("{count} 只股票", count=count)
    # (a whole template: the two words alone are the name of a cost model as well, which is called otherwise in English)
    return msg("{stocks} · 固定比例 · {span}", stocks=stocks, span=span) if plan.typed else msg(" · ").join([stocks, _way(plan), span])


def about_of(plan: PortfolioPlan) -> str:
    """What the title leaves out and somebody chose: when it rebalances, how far it looks back, the capital."""
    band, method = plan.schedule.band, plan.method
    said = [msg("偏离 {band} 个百分点以上才调仓", band=f"{band * 100:g}") if band else _EVENINGS[plan.schedule.every]]
    if method["kind"] == "top" and method["lookback"] != USUAL_LOOKBACK:
        said.append(msg("看最近 {days} 个交易日", days=method["lookback"]))
    if not plan.capital_auto:
        said.append(msg("本金 {capital}", capital=summary.money(plan.capital, plan.home)))
    return msg(" · ").join(said)


def _setting(key: str, label: str, value: Any, text: str, default: bool, group: str) -> Dict[str, Any]:
    return {"key": key, "label": label, "value": value, "text": text, "default": bool(default), "group": group}


def _share(part: float) -> str:
    return f"{part * 100:.4g}%"


def _method_text(plan: PortfolioPlan) -> str:
    method = plan.method
    if method["kind"] == "code":
        return msg("{name}，预热 {days} 个交易日", name=_way(plan), days=method["lookback"])
    if method["kind"] == "score":
        trend = msg("站上 {days} 日均线", days=method["trend"]) if method["trend"] else msg("不看均线")
        rising = msg("不要在跌的") if method["skip_falling"] else msg("下跌也参与排名")
        return msg("近 {days} 日，收益 × {gain} − 年化波动 × {vol} − 最大回撤 × {draw}。{trend}，{rising}。前 {count} 只各占 {share}。",
                   days=method["lookback"], gain=f"{method['momentum']:g}", vol=f"{method['volatility']:g}", draw=f"{method['drawdown']:g}",
                   trend=trend, rising=rising, count=method["count"], share=_share(plan.slot(plan.tickers[0])))
    if method["kind"] == "top":
        return msg("涨得最多的 {count} 只，看最近 {days} 个交易日，不要在跌的", count=method["count"], days=method["lookback"]) if method["skip_falling"] else \
            msg("涨得最多的 {count} 只，看最近 {days} 个交易日，在跌的也要", count=method["count"], days=method["lookback"])
    if method["kind"] == "above":
        return msg("各自在 {days} 日均线上才拿，每只最多 {share}", days=method["days"], share=_share(1 / len(plan.stocks)))
    if not plan.typed:
        return msg("各买一样多，每只 {share}", share=_share(1 / len(plan.stocks)))
    listed = msg("、").join(msg("{name} {share}", name=stock.shown, share=_share(plan.weights[stock.ticker])) for stock in plan.stocks)
    rest = 1 - sum(plan.weights.values())
    return msg("固定比例：{listed}", listed=listed) if rest < 5e-7 else msg("固定比例：{listed}，其余 {rest} 留作现金", listed=listed, rest=_share(rest))


def _schedule_text(plan: PortfolioPlan) -> str:
    if plan.schedule.band:
        return msg("每天收盘后看，有一只偏离超过 {band} 个百分点才调", band=f"{plan.schedule.band * 100:g}")
    return _SCHEDULES[plan.schedule.every]


def _by_market(said: Mapping[str, str]) -> str:
    """{market: what is so there} as one sentence; Hong Kong and New York together where it is the same."""
    groups = [("CN",), ("HK", "US")] if "HK" in said and said.get("US") == said["HK"] else [("CN",), ("HK",), ("US",)]
    return msg("；").join(_IN[group].format(said=said[group[0]]) for group in groups if group[0] in said)


def _commission_text(plan: PortfolioPlan) -> str:
    said, schedule = {}, default_schedule()
    for place in plan.places:
        broker, unit = plan.broker[place], summary.CURRENCY_UNITS[{"CN": "CNY", "HK": "HKD", "US": "USD"}[place]]
        usual, least = (float(value) for value in schedule.commission_default(MARKET_CODES[place]))
        buy, sell = (usual if broker[side] is None else broker[side] for side in ("commission_buy", "commission_sell"))
        least = least if broker["min_commission"] is None else broker["min_commission"]
        sides = msg("每边 {rate}", rate=percent(buy)) if buy == sell else msg("买入 {buy}、卖出 {sell}", buy=percent(buy), sell=percent(sell))
        what = msg("没有") if not (buy or sell or least) else msg("{sides}，每笔最低 {least} {unit}", sides=sides, least=number_text(least), unit=unit) if least else sides
        said[place] = what
    return _by_market(said)


def _tax_text(plan: PortfolioPlan) -> str:
    said = {}
    for place in plan.places:
        broker = plan.broker[place]
        rate = broker["dividend_tax_rate"] or 0.0
        what = msg("不算") if broker["dividend_tax"] == "none" and place == "CN" else msg("按持有时间扣") if place == "CN" else \
            msg("每次分红扣 {rate}", rate=percent(rate)) if rate and broker["dividend_tax"] == "rule" else msg("没有扣")
        said[place] = what
    return _by_market(said)


def settings_of(plan: PortfolioPlan, last: str, index_label: Optional[str]) -> List[Dict[str, Any]]:
    own = [plan.broker[place] for place in plan.places]
    model, capital = own[0], summary.money(plan.capital, plan.home)
    usual_evenings = plan.schedule.band == USUAL_BAND if plan.typed else plan.schedule.every == "month"
    out = [
        _setting("method", msg("怎么分"), plan.method["kind"], _method_text(plan), False, "strategy"),
        _setting("schedule", msg("调仓"), plan.schedule.every, _schedule_text(plan), usual_evenings, "strategy"),
        _setting("dates", msg("区间"), plan.period, msg("{period}（{start} 至 {end}）", period=PERIOD_TEXT[plan.period], start=plan.start, end=last),
                 plan.period == "5y", "period"),
        _setting("capital", msg("本金"), plan.capital, msg("{capital}（自动，每只都买得起两手）", capital=capital) if plan.capital_auto else capital,
                 plan.capital_auto, "account")]
    if not plan.schedule.band:
        out.append(_setting("leave_small", msg("小变动不动"), plan.leave_small, msg("相差不到 {share} 就不动", share=_share(plan.leave_small)) if plan.leave_small else
                            msg("差一手也调"), plan.leave_small == 0.1, "account"))
    fixed = msg("固定比例，每边 {rate}", rate=percent(model["slippage_pct"]))
    out += [
        _setting("cost_model", msg("买卖的代价"), model.get("cost_model") or "fixed", model_text(model) if model.get("cost_model") else fixed,
                 usual_model(model) and model.get("cost_model") == "size", "cost"),
        _setting("commission", msg("佣金"), None, _commission_text(plan),
                 all(broker[key] is None for broker in own for key in ("commission_buy", "commission_sell", "min_commission")), "cost"),
        _setting("dividend_tax", msg("股息税"), "rule", _tax_text(plan), all(not plan.broker[place]["dividend_tax_rate"] and
                 (place != "CN" or plan.broker[place]["dividend_tax"] == "rule") for place in plan.places), "cost")]
    if plan.mixed:
        out.append(_setting("exchange_cost", msg("换汇"), plan.exchange_cost, msg("每次扣 {rate}", rate=percent(plan.exchange_cost)), plan.exchange_cost == 0.002, "cost"))
    out += [
        _setting("end", msg("最后一天"), "close", msg("最后一天按收盘价算，没有扣卖出的费用和税。"), True, "price"),
        _setting("benchmark", msg("对比指数"), plan.benchmark, index_label or msg("不对比"), plan.benchmark.strip().lower() == "auto", "price")]
    return out


# ------------------------------------------------------------------ #
#  Tables
# ------------------------------------------------------------------ #

class _Tables:
    def __init__(self, record: PortfolioRecord, stocks: Sequence[Holding]) -> None:
        self.record, self.stocks = record, stocks
        self.place = {day: at for at, day in enumerate(record["dates"])}
        self.currency = {stock.ticker: stock.currency for stock in stocks}
        self.fills_of: Dict[tuple, List[Mapping[str, Any]]] = defaultdict(list)          # (evening of the decision, stock) -> its fills
        self.fills_on: Dict[str, List[Mapping[str, Any]]] = defaultdict(list)
        self.orders_on: Dict[str, Dict[str, Mapping[str, Any]]] = defaultdict(dict)
        for fill in record["fills"]:
            self.fills_of[fill["decided"], fill["ticker"]].append(fill)
            self.fills_on[fill["decided"]].append(fill)
        for order in record["orders"]:                # a stock that is sold because its target pays no lot has two rows: the one that was sent counts
            if order["status"] != "not_sent" or order["ticker"] not in self.orders_on[order["decided"]]:
                self.orders_on[order["decided"]][order["ticker"]] = order

    def rate(self, ticker: str, at: int) -> Decimal:
        rates = self.record["rates"].get(self.currency[ticker])
        return Decimal(1) if rates is None else _number(rates[at])

    def worth(self, ticker: str, at: int) -> Decimal:
        held, mark = self.record["held"][ticker][at], self.record["marks"][ticker][at]
        return Decimal(0) if not held or mark is None else _cents(held * _number(mark) * self.rate(ticker, at))

    def stocks_rows(self, costs: Mapping[str, Mapping[str, Decimal]]) -> List[Dict[str, Any]]:
        record, last = self.record, len(self.record["dates"]) - 1
        values, notes = [_number(value) for value in record["value"]], {}
        for item in record["notes"]:
            if item.get("ticker"):
                notes.setdefault(item["ticker"], item["text"])
        out = []
        for stock in self.stocks:
            ticker, paid = stock.ticker, costs[stock.ticker]
            shares = [float(self.worth(ticker, at) / values[at]) if values[at] > 0 else 0.0 for at in range(1, last + 1)]
            out.append({
                "ticker": ticker, "name": stock.name, "currency": stock.currency, "earned": record["earned"][ticker],
                "average": _six(sum(shares) / len(shares)) if shares else 0.0, "weight": _six(shares[-1]) if shares else 0.0,
                "target": _six(record["decisions"][-1]["weights"].get(ticker, 0)), "costs": float(sum(paid.values(), Decimal(0))),
                "fees": float(sum((paid[name] for name in FEES), Decimal(0))), "exchange": float(paid["exchange"]),
                "note": gone_text(stock, record["dates"]) or notes.get(ticker)})
        return out

    def _spent(self, fills: Sequence[Mapping[str, Any]], opens: Mapping[str, Mapping[str, float]]) -> float:
        """Everything that these fills cost, by part to the cent as ``compare.costs_of`` does it."""
        parts: Dict[str, Decimal] = defaultdict(Decimal)
        for fill in fills:
            rate = _number(fill["rate"])
            for name, amount in fill["fees"].items():
                parts[name if name in ("commission", "stamp_duty") else "other_fees"] += _number(amount) * rate
            worse = abs(_number(fill["price"]) - _number(opens[fill["ticker"]].get(fill["date"], fill["price"]))) * fill["shares"]
            for name, amount in (("spread", fill["spread_cost"]), ("impact", fill["impact_cost"]), ("slippage", worse), ("dividend_tax", fill["dividend_tax"])):
                parts[name] += _number(amount) * rate
            parts["exchange"] += _number(fill["exchange"])
        return float(sum(map(_cents, parts.values()), Decimal(0)))

    def rebalances(self, home: str, leave_small: float) -> List[Dict[str, Any]]:
        record, opens, out = self.record, {}, []
        for stock in self.stocks:
            raw = stock.market.raw
            opens[stock.ticker] = dict(zip(raw.index.strftime("%Y-%m-%d"), raw["open"].tolist()))
        for decision in record["decisions"]:
            day, fills, value = decision["date"], self.fills_on[decision["date"]], _number(decision["value"])
            at, done = self.place[day], fills[-1]["date"] if fills else None
            until, off, rows = self.place[done] if done else at, Decimal(0), []
            for ticker in record["tickers"]:
                # A split between the decision and its last fill: everything in the shares of that day.
                splits = [event["share_ratio"] for event in record["events"] if event["symbol"] == ticker and event["share_ratio"] and day < event["date"] <= (done or day)]
                target, before = decision["target"].get(ticker, 0), record["held"][ticker][at]
                for ratio in splits:
                    target, before = grow_shares(target, ratio)[0], grow_shares(before, ratio)[0]
                after = record["held"][ticker][until] if done else before
                if not (target or before or decision["weights"].get(ticker)):
                    continue
                reason = text = None
                order = self.orders_on[day].get(ticker)
                if ticker in decision["left_alone"]:
                    reason, text = "left_alone", msg("相差不到 {share}，没有动", share=_share(leave_small))
                elif order is not None and order["status"] != "filled" and order["tries"]:
                    reason, text = order["tries"][-1]["reason"], reason_text(order["tries"][-1], home)
                rows.append({"ticker": ticker, "target": target, "before": before, "after": after, "reason": reason, "text": text})
                mark = _number(record["marks"][ticker][at] or 0)
                for ratio in splits:
                    mark /= 1 + _number(ratio)
                # Against the part it was meant to have: a target that was rounded down to nothing is not reached because nothing is held.
                off += abs(value * _number(decision["weights"].get(ticker, 0) or 0) - after * mark * self.rate(ticker, at))
            traded = sum((_number(fill["price"]) * fill["shares"] * _number(fill["rate"]) for fill in fills), Decimal(0))
            out.append({"date": day, "done_on": done, "value": decision["value"], "traded": float(_cents(traded)), "costs": self._spent(fills, opens),
                        "off": _six(off / value) if value > 0 else 0.0, "rows": rows})
        return out

    def blocked(self, home: str) -> List[Dict[str, Any]]:
        out = []
        for order in self.record["orders"]:
            if not order["tries"]:
                continue
            first, fills = order["tries"][0], [fill for fill in self.fills_of[order["decided"], order["ticker"]] if fill["order"] == order["id"]]
            out.append({"date": first["date"], "ticker": order["ticker"], "side": order["side"], "shares": order["shares"], "reason": first["reason"],
                        "text": reason_text(first, home), "ended": _ended(order, fills)})
        return sorted(out, key=lambda row: row["date"])


def _ended(order: Mapping[str, Any], fills: Sequence[Mapping[str, Any]]) -> str:
    """What became of an order that did not fill in full at once."""
    buys, status = order["side"] == "buy", order["status"]
    if status == "not_sent":
        return msg("这次没有买。")
    day = _day(fills[-1]["date"]) if fills else None
    if status == "filled" and fills:
        return msg("{day}买到了。", day=day) if buys else msg("{day}卖掉了。", day=day)
    count = f"{order['filled']:,}"
    if status == "open_at_end":
        if not fills:
            return msg("到最后一天还没有买到。") if buys else msg("到最后一天还没有卖掉。")
        return msg("到最后一天买到 {count} 股，其余还在等。", count=count) if buys else msg("到最后一天卖掉 {count} 股，其余还在等。", count=count)
    if fills:
        return msg("到 {day}买到 {count} 股，其余没有再买。", day=day, count=count) if buys else msg("到 {day}卖掉 {count} 股，其余没有再卖。", day=day, count=count)
    return msg("没有买成。") if buys else msg("到下一次调仓也没有卖掉。")


# ------------------------------------------------------------------ #
#  The result
# ------------------------------------------------------------------ #

_FILL = ("date", "decided", "ticker", "side", "shares", "price", "fees", "spread_cost", "impact_cost", "dividend_tax", "rate", "exchange")


def build(plan: PortfolioPlan, record: PortfolioRecord, stocks: Sequence[Holding], compared: Compared, trust: Mapping[str, Any], *, created_at: str,
          weights: Mapping[str, float], next_day: Optional[str], index: Optional[IndexLine] = None) -> Dict[str, Any]:
    """``weights``: what the method would hold if it decided on the last evening; ``next_day``: when it decides again by the calendars."""
    tables, costs = _Tables(record, stocks), costs_of(record, stocks)
    whole = {name: sum((paid[name] for paid in costs.values()), Decimal(0)) for name in PART_LABELS}
    total, last = sum(whole.values(), Decimal(0)), record["dates"][-1]
    parts = sorted(({"key": name, "label": PART_LABELS[name], "amount": float(amount)} for name, amount in whole.items() if amount), key=lambda row: -row["amount"])
    notes = [dict(item) for item in record["notes"]]
    if index is not None and index.curve is None and index.reason:
        notes.append({"id": "index", "text": index.reason})
    label = (index.label or index.name) if index is not None else None
    return {
        "schema": SCHEMA, "id": plan.run_id, "created_at": created_at, "engine_version": record["engine_version"], "title": title_of(plan), "home": plan.home,
        "mixed": plan.mixed, "trust": trust, "honest": compared.honest, "core": compared.core, "series": compared.series, "stocks": tables.stocks_rows(costs),
        "rebalances": tables.rebalances(plan.home, plan.leave_small), "fills": [{name: fill[name] for name in _FILL} for fill in record["fills"]],
        "blocked": tables.blocked(plan.home),
        "costs": {"parts": parts, "total": float(total), "share": _six(total / _number(record["capital"]))},
        "now": {"day": last, "next": next_day, "weights": {ticker: float(weight) for ticker, weight in weights.items() if weight > 0}, "open_end": plan.open_end},
        "yearly": compared.yearly, "drawdowns": compared.drawdowns, "settings": settings_of(plan, last, label), "notes": notes}
