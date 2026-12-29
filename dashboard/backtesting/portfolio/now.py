"""现在该拿什么: what a method would hold if it decided on the last evening of its run, against the shares somebody has today.

    made_of(plan, record, ...)                  what a kept run needs for it: prices, rates and lots of the last evening. Nobody's shares are in it
    answer(made, held, money, newer=...)        NowAnswer of the pages contract

The shares come with the request and go with the answer: nothing here writes them, keeps them or puts them into a log."""
from __future__ import annotations

from decimal import ROUND_DOWN, ROUND_HALF_UP, Decimal
from typing import Any, Dict, List, Mapping, Optional, Sequence

import pandas as pd

from backtesting import summary
from backtesting.broker.market_rules import LotRule
from backtesting.data.symbols import SymbolError, resolve
from backtesting.portfolio import methods
from backtesting.portfolio.compare import listed
from backtesting.portfolio.contracts import Evening, Holding, PortfolioRecord
from backtesting.portfolio.plan import PortfolioPlan
from core.texts import msg

_CENT = Decimal("0.01")


def made_of(plan: PortfolioPlan, record: PortfolioRecord, stocks: Sequence[Holding], weights: Mapping[str, float], next_day: Optional[str]) -> Dict[str, Any]:
    configs, rows = plan.configs(), []
    for stock in stocks:
        config, rates = configs[stock.place], record["rates"].get(stock.currency)
        config.know(stock.ticker, stock.market.facts)
        lot = config.lot_rule_for(stock.ticker)
        rows.append({"ticker": stock.ticker, "name": stock.name, "mark": record["marks"][stock.ticker][-1], "rate": 1.0 if rates is None else rates[-1],
                     "lot": [lot.minimum, lot.step], "halted": _halted(stock, record["dates"][-1]), "had": any(record["held"][stock.ticker])})
    return {"day": record["dates"][-1], "next": next_day, "home": plan.home, "stocks": rows, "weights": {ticker: float(part) for ticker, part in weights.items()},
            "leave_small": plan.leave_small, "band": plan.schedule.band, "once": plan.schedule.every == "once", "capital": record["capital"]}


def _halted(stock: Holding, last: str) -> Optional[str]:
    """The day of its last price when the last session of its market has none: nobody can buy or sell it now. None when it traded."""
    sessions, traded = (index[:index.searchsorted(pd.Timestamp(last), side="right")] for index in (stock.market.sessions, stock.market.raw.index))
    return traded[-1].strftime("%Y-%m-%d") if len(traded) and len(sessions) and traded[-1] < sessions[-1] else None


def _number(value: Any) -> Decimal:
    return Decimal(str(value))


def _cents(value: Decimal) -> Decimal:
    return value.quantize(_CENT, ROUND_HALF_UP)


def _canonical(held: Mapping[str, int], list_: Sequence[str]) -> Dict[str, int]:
    """By the tickers of the list; a stock that nobody knows stays as it was sent."""
    out: Dict[str, int] = {}
    for sent, shares in held.items():
        ticker = str(sent).strip().upper()
        if ticker not in list_:
            try:
                ticker = resolve(sent).ticker
            except SymbolError:
                pass
        out[ticker] = out.get(ticker, 0) + shares
    return out


def answer(made: Mapping[str, Any], held: Mapping[str, int], money: Decimal, *, newer: bool) -> Dict[str, Any]:
    stocks = {row["ticker"]: row for row in made["stocks"]}
    held, home, small = _canonical(held, list(stocks)), made["home"], _number(made["leave_small"])
    unit = {ticker: _number(row["mark"] or 0) * _number(row["rate"]) for ticker, row in stocks.items()}
    lots = {ticker: LotRule(*row["lot"]) for ticker, row in stocks.items()}
    mine = {ticker: held.get(ticker, 0) for ticker in stocks}
    worth = {ticker: _cents(shares * unit[ticker]) for ticker, shares in mine.items()}
    total, weights = sum(worth.values(), money), made["weights"]

    def whole(ticker: str, weight: float) -> int:
        return lots[ticker].round_buy(int(total * _number(weight) / unit[ticker])) if unit[ticker] else 0

    inside, once = False, bool(made.get("once"))
    if made["band"] and total > 0:
        evening = Evening(day=made["day"], value=total, first=False, since=methods.REST, worth=worth, held=mine, halted=frozenset(),
                          fresh=frozenset(ticker for ticker, row in stocks.items() if not row.get("halted")),
                          whole=whole, signal=lambda ticker: None)                                      # type: ignore[arg-type, return-value]
        inside = methods.band(weights, made["band"])(evening) is None
    shown = lambda value: summary.money(float(value), home)                                                # noqa: E731

    def row_of(ticker: str, row: Mapping[str, Any]) -> Dict[str, Any]:
        have, weight, lot = mine[ticker], weights.get(ticker, 0.0), lots[ticker]
        if made.get("unchanged"):
            return {"ticker": ticker, "name": row["name"], "held": have, "worth": float(worth[ticker]), "target": have,
                    "target_worth": float(worth[ticker]), "change": 0, "change_worth": 0.0, "leave": True, "quiet": True,
                    "text": msg("维持现有持股。")}
        want, halted = whole(ticker, weight), row.get("halted")
        close = bool(want and have and want != have and abs(want - have) < small * want)
        still = inside or close or once or bool(halted)
        change = 0 if still or want == have else lot.round_buy(want - have) if want > have else -int(lot.round_sell(have - want, have))
        moved, held_now, quiet = _cents(abs(change) * unit[ticker]), f"{have:,}", False
        dear = msg("一手 {lot}，比分到的 {share} 贵，按这个方法拿不了。", lot=shown(lot.minimum * unit[ticker]), share=shown(total * _number(weight))) \
            if weight > 0 and not want and unit[ticker] else None
        if halted and (have or weight > 0):
            text = msg("现在 {held} 股：停牌，现在买卖不了，最后的价格是 {date} 的。", held=held_now, date=halted)
        elif inside:
            text = msg("现在占 {part}%，目标 {goal}%，不用动", part=f"{worth[ticker] / total * 100:.1f}", goal=f"{weight * 100:.4g}")
        elif once:
            text = dear or msg("从今天开始的话是 {target} 股，约 {money}；现在 {held} 股", target=f"{want:,}", money=shown(want * unit[ticker]), held=held_now)
        elif dear and not have:
            text = dear
        else:
            what = msg("相差不到 {share}，可以不动", share=f"{float(small) * 100:g}%") if close else \
                msg("买 {count} 股，约 {money}", count=f"{change:,}", money=shown(moved)) if change > 0 else \
                msg("卖 {count} 股，约 {money}", count=f"{-change:,}", money=shown(moved)) if change < 0 else \
                msg("不用动") if want == have else msg("差的不到一手，不用动")
            text, quiet = msg("现在 {held} 股，该拿 {target} 股：{what}", held=held_now, target=f"{want:,}", what=what), change == 0 and not dear
            if dear:
                text = text + msg("。") + dear
        return {"ticker": ticker, "name": row["name"], "held": have, "worth": float(worth[ticker]), "target": want, "target_worth": float(_cents(want * unit[ticker])),
                "change": change, "change_worth": float(moved.copy_sign(change)) + 0.0, "leave": still, "quiet": quiet, "text": text}

    rows: List[Dict[str, Any]] = [row_of(ticker, row) for ticker, row in stocks.items()]
    outside = sum(1 for ticker, shares in held.items() if shares and ticker not in stocks)
    lead = msg("这个方法买了就不再动。下面是从今天开始用它的话，按 {day} 的收盘价该拿多少：", day=made["day"]) if once else msg("按 {day} 的收盘价，如果现在调仓：", day=made["day"])
    if made.get("unchanged"):
        lead = msg("{day} 策略返回 None，本次维持原仓位。", day=made["day"])
    elif not any(weight > 0 for weight in weights.values()):
        lead = msg("现在没有一只符合条件，按这个方法全部留作现金。") + lead
    texts = [lead]
    texts += [msg("都在范围内，现在不用动。")] if inside else []
    texts += [msg("按你选的日子，下一次调仓是 {next}。", next=made["next"])] if made["next"] else []
    texts += [msg("另外 {n} 只不在这份名单里，没有算进来。", n=outside)] if outside else []
    return {"day": made["day"], "next": made["next"], "total": float(total), "rows": rows, "inside_band": inside, "newer_bars": newer,
            "own": _with_own_money(made, rows, total, weights, unit), "texts": [*texts, msg("这里只是算给你看，没有下单。")]}


def _with_own_money(made: Mapping[str, Any], rows: Sequence[Mapping[str, Any]], total: Decimal, weights: Mapping[str, float],
                    unit: Mapping[str, Decimal]) -> Optional[Dict[str, Any]]:
    """The run had more money than he has and held a stock of which his part pays no lot: his own result would be another one. ``capital``: his money in two
    figures, for a run with it. It is only offered; a run that is asked for keeps its capital, as every run does, and the sentence says so."""
    had = {row["ticker"]: row.get("had") and not row.get("halted") for row in made["stocks"]}
    beyond = [row["name"] for row in rows if had[row["ticker"]] and weights.get(row["ticker"], 0) > 0 and not row["target"] and unit[row["ticker"]]]
    if not beyond or total < 1 or total >= _number(made.get("capital") or 0):
        return None
    capital = total.quantize(Decimal(1).scaleb(total.adjusted() - 1), ROUND_DOWN)
    shown = lambda value: summary.money(float(value), made["home"])                                         # noqa: E731
    return {"capital": float(capital), "text": msg(
        "这次回测用的本金是 {capital}，所以买得起{names}；你的钱买不起一手，自己照着做，结果会不一样。可以用 {own} 当本金再测一次，这个本金会和那次结果一起存下来。",
        capital=shown(made["capital"]), names=listed(beyond), own=shown(capital))}
