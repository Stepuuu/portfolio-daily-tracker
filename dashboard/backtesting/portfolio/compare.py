"""What a run with several stocks is compared with, and the figures of the page: its lines, rows, years, falls and the honest sentences.

    found = compare(record, held, stocks, parts=..., rate=..., index=..., chooses=...) -> Compared

    hold            买入后不动: the record of the hold line (every stock of the list, whatever the method)
    stock           这些股票本身: the same parts without lots and costs; each part follows its stock from the first close there is, the rest is cash
    same_exposure   每天同样仓位: per day e x b. b: the return of the list put back to its parts every evening, only of the stocks that had a price the
                    evening before, their parts scaled to 100 %; e: the average part of the method's account that was in shares
    index           in home money

Everything is in home money. ``active`` is what the method earned beyond the same exposure, day by day: every statement about luck is made of it."""
from __future__ import annotations

from bisect import bisect_right
from collections import Counter
from dataclasses import dataclass, replace
from decimal import ROUND_HALF_UP, Decimal
from typing import Any, Dict, List, Mapping, Optional, Sequence

import numpy as np

from backtesting.analyzer import measures
from backtesting.analyzer.ahead import EQUAL
from backtesting.data.symbols import BENCHMARK_SERIES, resolve
from backtesting.index_line import INDEX_BENCHMARKS, IndexLine
from backtesting.portfolio import luck
from backtesting.portfolio.contracts import Holding, PortfolioRecord
from core.texts import msg

HOLD, STOCK, SAME = msg("买入后不动"), msg("这些股票本身"), msg("每天同样仓位")
#: Less of the parts spent than this after so many days: the hold line did not hold the stocks (measures.HOLD_SHARE).
SPENT = measures.HOLD_SHARE
#: Without a price on more than so many of the last sessions of its market a stock may be worth much less than its last price.
GONE = 60
#: So many stocks are named in a sentence; of more it says how many.
NAMED = 3
#: One stock made at least this part of the profit: it is said.
MOST_OF_IT = 0.5
#: What an account pays, by part. dividend_tax: with what is withheld in Hong Kong and New York.
PARTS = ("commission", "stamp_duty", "other_fees", "spread", "impact", "slippage", "dividend_tax", "exchange")
_CENT = Decimal("0.01")
_MONEY = {"CNY": msg("人民币"), "HKD": msg("港元"), "USD": msg("美元")}
_ACCOUNT_ONLY = ("closed_trades", "win_rate", "win_low", "win_high")


@dataclass(frozen=True)
class Compared:
    core: Dict[str, Optional[Dict[str, Any]]]    # strategy hold stock same_exposure index: CoreRows
    series: Dict[str, Any]
    yearly: List[Dict[str, Any]]
    drawdowns: List[Dict[str, Any]]
    honest: List[str]
    active: Optional[List[float]]                # None: nothing was bought
    traded: int                                  # decisions that led to a fill
    lucky: Optional[float]                       # the part of the random choices that did worse


# ------------------------------------------------------------------ #
#  Costs
# ------------------------------------------------------------------ #

def _number(value: Any) -> Decimal:
    return Decimal(str(value))


def _cents(value: Decimal) -> Decimal:
    return value.quantize(_CENT, ROUND_HALF_UP)


def costs_of(record: PortfolioRecord, stocks: Sequence[Holding]) -> Dict[str, Dict[str, Decimal]]:
    """{ticker: {part of PARTS: home money}}, every amount in cents, so the parts and the stocks add up to the same total. ``slippage``: only with the
    cost model ``fixed``, what the price of a fill is worse than the open."""
    place = {day: at for at, day in enumerate(record["dates"])}
    rate = lambda currency, day: _number(record["rates"][currency][place[day]]) if currency in record["rates"] else Decimal(1)          # noqa: E731
    out = {holding.ticker: dict.fromkeys(PARTS, Decimal(0)) for holding in stocks}
    currency, opens = {holding.ticker: holding.currency for holding in stocks}, {}
    for fill in record["fills"]:
        ticker, parts = fill["ticker"], out[fill["ticker"]]
        if ticker not in opens:
            raw = next(holding.market.raw for holding in stocks if holding.ticker == ticker)
            opens[ticker] = dict(zip(raw.index.strftime("%Y-%m-%d"), raw["open"].tolist()))
        for name, amount in fill["fees"].items():
            parts[name if name in ("commission", "stamp_duty") else "other_fees"] += _number(amount) * _number(fill["rate"])
        worse = abs(_number(fill["price"]) - _number(opens[ticker].get(fill["date"], fill["price"]))) * fill["shares"]
        for name, amount in (("spread", fill["spread_cost"]), ("impact", fill["impact_cost"]), ("slippage", worse), ("dividend_tax", fill["dividend_tax"])):
            parts[name] += _number(amount) * _number(fill["rate"])
    for event in record["events"]:
        if event["withheld"]:
            out[event["symbol"]]["dividend_tax"] += _number(event["withheld"]) * rate(currency[event["symbol"]], _arrival(event, record))
    for ticker, amount in record["exchange"].items():
        out[ticker]["exchange"] = _number(amount)
    return {ticker: {name: _cents(amount) for name, amount in parts.items()} for ticker, parts in out.items()}


def _arrival(event: Mapping[str, Any], record: PortfolioRecord) -> str:
    """The day a dividend became cash; the last one of the run while it is owed."""
    return next((day for day in record["dates"] if day >= event["due"]), record["dates"][-1])


def dividends_of(record: PortfolioRecord, stocks: Sequence[Holding]) -> float:
    """Dividends and what was paid for fractions of shares, before tax and before the exchange."""
    place, currency = {day: at for at, day in enumerate(record["dates"])}, {holding.ticker: holding.currency for holding in stocks}
    total = Decimal(0)
    for event in record["events"]:
        money, rates = _number(event["dividend"]) + _number(event["fraction_cash"]), record["rates"].get(currency[event["symbol"]])
        total += money if rates is None or not money else money * _number(rates[place[_arrival(event, record)]])
    return float(_cents(total))


# ------------------------------------------------------------------ #
#  Lines
# ------------------------------------------------------------------ #

def home_closes(record: PortfolioRecord, stocks: Sequence[Holding]) -> np.ndarray:
    """[stock, day]: what a share of the beginning is worth in home money with every dividend put back in, at the last close up to each day; NaN before
    the first one."""
    dates = record["dates"]
    return np.array([measures.stock_closes(holding.market, dates) * np.array(record["rates"].get(holding.currency, [1.0] * len(dates)), dtype=float)
                     for holding in stocks])


def _of_itself(closes: np.ndarray, parts: np.ndarray, capital: float) -> np.ndarray:
    """Each part follows its stock from the first close there is; before that, and what the parts leave over, is cash."""
    total = np.full(closes.shape[1], capital * (1 - parts.sum()))
    for line, part in zip(closes, parts):
        known = line[np.isfinite(line)]
        total += capital * part * (np.where(np.isfinite(line), line, known[0]) / known[0] if len(known) else 1.0)
    return total


def _basket(closes: np.ndarray, parts: np.ndarray) -> np.ndarray:
    """The daily returns of the list put back to its parts every evening."""
    known = np.isfinite(closes[:, :-1])
    with np.errstate(invalid="ignore"):
        moves = np.where(known, closes[:, 1:] / closes[:, :-1] - 1, 0.0)
    weight = np.where(known, parts[:, None], 0.0)
    whole = weight.sum(axis=0)
    return np.divide((weight * moves).sum(axis=0), whole, out=np.zeros(len(whole)), where=whole > 0)


def invested(record: PortfolioRecord) -> List[float]:
    """Shares' value / net value at every close. Money owed is not invested."""
    return [(value - cash - owed) / value if value > 0 else 0.0 for value, cash, owed in zip(record["value"], record["cash"], record["owed"])]


def _account(record: PortfolioRecord, rate: measures.Rate) -> measures.Curve:
    """An account that never bought is no method: its excess is 0 every day."""
    values, bought = np.array(record["value"], dtype=float), any(fill["side"] == "buy" for fill in record["fills"])
    curve = measures.Curve(list(record["dates"]), values, measures.riskless(record["dates"], rate))
    return curve if bought else replace(curve, hurdle=curve.returns)


def usual_index(stocks: Sequence[Holding]) -> str:
    """The index of the market with most stocks; of several alike that of the first stock."""
    count = Counter(holding.place for holding in stocks)
    return INDEX_BENCHMARKS[max(dict.fromkeys(holding.place for holding in stocks), key=lambda place: count[place])]


def index_at_home(line: IndexLine, home: str, rates: Any) -> IndexLine:
    """The line of an index in home money; the same when it is in it already. ``rates.on(currency, day)``: CNY for one unit."""
    currency = resolve(line.series or line.ticker).currency if line.ticker else home
    if line.curve is None or currency == home:
        return line
    rate = lambda name, day: 1.0 if name == "CNY" else float(rates.on(name, day))                    # noqa: E731
    turned = np.array([rate(currency, day) / rate(home, day) for day in line.curve.dates])
    name, money, own = line.name or line.ticker, _MONEY.get(home, home), line.ticker.split(":", 1)[-1] in BENCHMARK_SERIES
    label = msg("{name}（按{money}算）", name=name, money=money) if own else msg("{name}（含分红，按{money}算）", name=name, money=money) if line.dividends else \
        msg("{name}（不含分红，按{money}算）", name=name, money=money)            # (own: a series whose name says already that it has them)
    return replace(line, curve=replace(line.curve, values=line.curve.values * turned / turned[0]), label=label)


# ------------------------------------------------------------------ #
#  Rows
# ------------------------------------------------------------------ #

def _account_row(label: str, curve: measures.Curve, record: PortfolioRecord, stocks: Sequence[Holding], share: float) -> Dict[str, Any]:
    row = measures.core_row(label, curve, invested=share, record=record)          # type: ignore[arg-type]
    paid = costs_of(record, stocks)
    part = lambda *names: float(sum((amounts[name] for amounts in paid.values() for name in names), Decimal(0)))                           # noqa: E731
    row.update(fees=part("commission", "stamp_duty", "other_fees"), slippage=part("spread", "impact", "slippage"), costs=part(*PARTS),
               dividends=dividends_of(record, stocks))
    for name in ("fees", "slippage", "costs", "dividends"):
        row["missing"].pop(name, None)
    row["missing"].update(dict.fromkeys(_ACCOUNT_ONLY, msg("几只股票放在一起，不一笔一笔地算。")))
    return row


_WHY = {"volume": msg("每天最多买当天成交量的 10%"), "lot": msg("一手比分到的钱贵"), "shut": msg("开头那些天停牌或者涨停，没有买到"),
        "rest": msg("按整手买，剩下的零钱不够再买一手")}


def hold_state(held: PortfolioRecord, parts: Mapping[str, float]) -> Dict[str, Any]:
    """Whether the hold line really held the stocks: {usable, note}. ``spent``: how much of the parts whose stock had a bar was spent after 20 days. The
    note says what most of the money that is left was left for."""
    spent = held["spent"] or 0.0
    if spent >= SPENT:
        return {"usable": True, "note": None}
    day, left = held["dates"][min(20, len(held["dates"]) - 1)], Counter()
    for order in held["orders"]:
        reasons = {row["reason"] for row in order["tries"] if row["date"] <= day}
        paid = sum(((fill["price"] * fill["shares"] + sum(fill["fees"].values()) + fill["spread_cost"] + fill["impact_cost"]) * fill["rate"] + fill["exchange"]
                    for fill in held["fills"] if fill["ticker"] == order["ticker"] and fill["date"] <= day), 0.0)
        why = "volume" if "volume" in reasons else "rest" if paid else "lot" if "lot_too_dear" in reasons else "shut" if reasons & {"suspended", "limit_up"} else None
        if why:                                                      # (None: it was not listed yet)
            left[why] += held["capital"] * float(parts.get(order["ticker"], 0) or 0) - paid
    why = _WHY[left.most_common(1)[0][0] if left else "rest"]
    return {"usable": False, "note": msg("{why}，20 个交易日后只有 {share} 的钱买成了股票，所以不和它比，改和这些股票本身比。", why=why, share=f"{spent * 100:.0f}%")}


def listed(names: Sequence[str]) -> str:
    said = msg("、").join(names[:NAMED])
    return said if len(names) <= NAMED else msg("{names} 等 {count} 只", names=said, count=len(names))


def gone_day(holding: Holding, dates: Sequence[str]) -> Optional[str]:
    """Since when a stock has had no price, when that is more than GONE of the last sessions of its market; None for any other."""
    days, traded = (index.strftime("%Y-%m-%d").tolist() for index in (holding.market.sessions, holding.market.raw.index))
    there = traded[:bisect_right(traded, dates[-1])]
    without = [day for day in days if dates[0] < day <= dates[-1] and (not there or day > there[-1])]
    return without[0] if len(without) > GONE else None


def _made(value: float) -> str:
    share = f"{abs(value) * 100:.1f}%"
    return msg("亏 {share}", share=share) if value < 0 and share != "0.0%" else msg("赚 {share}", share=share)


def _picked(rose: bool, gone: bool) -> str:
    """What the choice of today's stocks brings along, only as far as it is true of these."""
    if rose:
        return msg("这些股票是今天挑的，里面已经有涨起来的。") if gone else msg("这些股票是今天挑的，里面已经有涨起来的，没有当年退市和跌没的。")
    return msg("这些股票是今天挑的，不是当年挑的。") if gone else msg("这些股票是今天挑的，里面没有当年退市和跌没的。")


def honest_sentences(core: Mapping[str, Any], record: PortfolioRecord, names: Mapping[str, str], lucky: Optional[float] = None, *, rose: bool = True,
                     gone: bool = False) -> List[str]:
    """What stands under the verdict: the list was made today; one stock that made most of the profit; the choice against a random one. Nothing where nothing
    was bought. ``rose``: a stock of the list is worth more at the end than at the beginning; ``gone``: one has no prices any more (gone_day)."""
    if not any(fill["side"] == "buy" for fill in record["fills"]):
        return []
    hold, index = core["hold"], core["index"]
    total = (hold if hold["usable"] else core["stock"])["total_return"] or 0.0
    earned = msg("同样的股票买入后不动{made}", made=_made(total)) if hold["usable"] else msg("这些股票本身{made}", made=_made(total))
    if index is None or index["total_return"] is None:
        said = msg("{earned}。", earned=earned)
    elif total - index["total_return"] >= EQUAL:
        said = msg("{earned}，{index_label}{made}。这个差距不能算方法的功劳。", earned=earned, index_label=index["label"], made=_made(index["total_return"]))
    else:                                                            # the list did no better: there is no lead that somebody could take for merit
        said = msg("{earned}，{index_label}{made}。", earned=earned, index_label=index["label"], made=_made(index["total_return"]))
    out = [_picked(rose, gone) + said]
    profit = record["value"][-1] - record["capital"]
    best = max(record["earned"], key=lambda ticker: record["earned"][ticker])
    if profit > 0 and record["earned"][best] >= MOST_OF_IT * profit:
        share = record["earned"][best] / profit
        out.append(msg("{name} 一只就赚了全部利润的 {share}。", name=names[best], share=f"{share * 100:.0f}%") if round(profit - record["earned"][best], 2) > 0 else
                   msg("全部利润都来自 {name}，其余的加起来没有赚钱。", name=names[best]))
    if lucky is not None:
        out.append(msg("同样的日子随便挑，1,000 次里有 {share} 不如它。", share=f"{lucky * 100:.0f}%"))
    return out


def compare(record: PortfolioRecord, held: PortfolioRecord, stocks: Sequence[Holding], *, parts: Mapping[str, float], rate: measures.Rate,
            index: Optional[IndexLine] = None, chooses: bool = False, label: Optional[str] = None) -> Compared:
    """``held``: the hold line over the same days. ``parts``: {ticker: its part of the list}, equal or typed. ``rate``: the yearly riskless rate of the home
    currency on a day. ``index``: in home money already (index_at_home). ``chooses``: the method picks among the stocks, so a random choice is made
    beside it. ``label``: what the method is called in the table."""
    dates, capital = list(record["dates"]), float(record["capital"])
    if held["dates"] != dates:
        raise ValueError("the hold line has other days than the run")
    closes, part = home_closes(record, stocks), np.array([float(parts.get(holding.ticker, 0) or 0) for holding in stocks])
    mine, hold, free = _account(record, rate), _account(held, rate), measures.riskless(dates, rate)
    placed, bought = invested(record), any(fill["side"] == "buy" for fill in record["fills"])
    average = lambda shares: float(np.mean(shares[1:])) if len(shares) > 1 else 0.0                   # noqa: E731
    share = average(placed)
    itself = measures.Curve(dates, _of_itself(closes, part, capital), free)
    same = measures.Curve(dates, capital * np.concatenate([[1.0], np.cumprod(1 + share * _basket(closes, part))]), free) if bought else None
    line = index.curve if index is not None else None
    state = hold_state(held, parts)
    core = {
        "strategy": _account_row(label or msg("这个方法"), mine, record, stocks, share),
        "hold": {**_account_row(HOLD, hold, held, stocks, average(invested(held))), **state},
        "stock": measures.core_row(STOCK, itself), "same_exposure": None if same is None else measures.core_row(SAME, same, invested=share),
        "index": None if index is None or line is None else measures.core_row(index.label or index.name or index.ticker or "", line)}
    money = lambda curve: None if curve is None else [round(value, 2) for value in curve.values.tolist()]                       # noqa: E731
    lucky = luck.better_than(record["decisions"], [holding.ticker for holding in stocks], closes, dates) if chooses and bought else None
    known = [row[np.isfinite(row)] for row in closes]
    honest = honest_sentences(core, record, {holding.ticker: holding.name for holding in stocks}, lucky,
                              rose=any(len(row) and row[-1] > row[0] for row in known), gone=any(gone_day(holding, dates) for holding in stocks))
    return Compared(
        core=core, honest=honest, lucky=lucky,
        series={"dates": dates, "capital": record["capital"], "equity": money(mine), "hold": money(hold), "stock": money(itself), "same_exposure": money(same),
                "index": money(line), "drawdown": measures.drawdown(mine.values), "position": [round(value, 6) for value in placed]},
        # As everywhere the years stand beside what the verdict goes by.
        yearly=measures.yearly(mine, hold if state["usable"] else itself, line, [{"sell_date": fill["date"]} for fill in record["fills"]]),
        drawdowns=measures.drawdowns(mine) if bought else [], active=None if same is None else (mine.returns - same.returns).tolist(),
        traded=len({fill["decided"] for fill in record["fills"]}))
