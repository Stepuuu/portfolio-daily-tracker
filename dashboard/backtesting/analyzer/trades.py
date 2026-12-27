"""Trades, costs and distribution of a finished run, from its RunRecord (contracts.py) and the traded bars.

A trade is a round trip: from the first purchase out of nothing to the sale of the last share, whatever happened to the number of
shares in between. Its money is exact, so that ``capital + sum of pnl + interest = final value`` (``unexplained`` gives the rest):

    cost = purchases + their fees + rights paid
    pnl  = sales - their fees + dividends and paid-out fractions - tax on dividends - cost

With the cost model "size" what a fill paid for the spread and for its own push (``beside``) stands with its fees; fixed slippage is in the prices.

A dividend belongs to the trade that held the shares on the ex-date, also when it is paid later. A position left at the end is a
trade with ``open``: valued at the last price, less the fees and the tax of a sale."""
from __future__ import annotations

import math
from bisect import bisect_left
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple, Union

from backtesting import summary
from backtesting.broker import market_rules
from backtesting.broker.trade_costs import UsualDays
from backtesting.contracts import MarketData, RunRecord, round_money
from core.texts import msg

BREAKEVEN = 0.005                                # less than half a cent is neither a win nor a loss

EXIT_REASONS = summary.EXIT_REASON_ZH

#: What a sale or a purchase pays besides the commission, by the names of the fee schedule.
FEE_NAMES = {
    "stamp_duty": msg("印花税"), "transfer_fee": msg("过户费"), "trading_fee": msg("交易费"), "sfc_levy": msg("证监会征费"),
    "afrc_levy": msg("会财局征费"), "sec_fee": msg("SEC 费"),
}

Markets = Union[MarketData, Mapping[str, MarketData]]


def _by_symbol(record: RunRecord, market: Markets) -> Mapping[str, MarketData]:
    return {record["symbol"]: market} if isinstance(market, MarketData) else market


def withheld(record: RunRecord, event: Mapping[str, Any]) -> float:
    """The tax kept back when a dividend is booked: the flat rate of Hong Kong and the US, and of mainland stocks until 2012. Since
    then the mainland's is taken at the sale."""
    config, market = record["config"], record["config"].get("market") or "auto"
    if config.get("dividend_tax") != "rule" or not event["dividend"]:
        return 0.0
    ticker = record["ticker"] if event["symbol"] == record["symbol"] else event["symbol"]
    rate = market_rules.withheld_at_payment(ticker, event["ex_date"], market) if market_rules.market_for(ticker, market) == market_rules.A_SHARE \
        else config.get("dividend_tax_rate") or 0
    return round_money(event["dividend"], rate) if rate else 0.0


class _Trip:
    """A position while the fills and events are walked through."""

    def __init__(self, fill: Mapping[str, Any], order: Mapping[str, Any]):
        self.symbol, self.first, self.signal = fill["symbol"], fill, order["decided_on"]
        self.buys: List[Mapping[str, Any]] = []
        self.sells: List[Mapping[str, Any]] = []
        self.rights = self.dividends = self.tax = 0.0
        self.held = 0
        self.gone: Optional[Tuple[str, float]] = None      # (day, price) when a reverse split left no share

    def add(self, fill: Mapping[str, Any]) -> None:
        (self.buys if fill["side"] == "buy" else self.sells).append(fill)
        self.held += fill["quantity"] if fill["side"] == "buy" else -fill["quantity"]
        self.tax += fill["dividend_tax"]


def trades_of(record: RunRecord, market: Markets) -> List[Dict[str, Any]]:
    """The trades of a run in the order they were opened, as in the pages contract (Trade), money to the cent."""
    orders = {order["id"]: order for order in record["orders"]}
    walk = [(event["date"], 0, at, event) for at, event in enumerate(record["events"])] + \
        [(fill["date"], 1, at, fill) for at, fill in enumerate(record["fills"])]
    open_trips: Dict[str, _Trip] = {}
    trips: List[_Trip] = []
    for day, is_fill, _, row in sorted(walk, key=lambda item: item[:3]):
        trip = open_trips.get(row["symbol"])
        if is_fill:
            if trip is None:
                if row["side"] == "sell":
                    continue                               # a sale without a purchase: the referee has named it
                trip = open_trips[row["symbol"]] = _Trip(row, orders[row["order_id"]])
                trips.append(trip)
            trip.add(row)
        elif trip is not None:
            trip.dividends += row["dividend"] + row["fraction_cash"]
            trip.rights += row["rights_paid"]
            trip.tax += withheld(record, row)
            trip.held = row["shares_after"]
            if not trip.held:
                trip.gone = (day, row["fraction_cash"] / max(row["shares_before"], 1))
        if trip is not None and trip.held <= 0:
            del open_trips[row["symbol"]]
    markets, place = _by_symbol(record, market), {day: at for at, day in enumerate(record["dates"])}
    out: List[Dict[str, Any]] = []
    total = 0.0
    for number, trip in enumerate(trips, 1):
        row = _row(trip, number, place, markets[trip.symbol], record["price_mode"])
        total += 0.0 if row["open"] else row["pnl"]
        out.append({**row, "running_total": None if row["open"] else round(total, 2)})
    return out


def _row(trip: _Trip, number: int, place: Mapping[str, int], market: MarketData, mode: str) -> Dict[str, Any]:
    fills = trip.buys + trip.sells
    last = trip.sells[-1] if trip.sells else None
    ended = last is None or last["phase"] == "end"
    value = lambda rows: sum(fill["quantity"] * fill["price"] for fill in rows)                    # noqa: E731
    fees = lambda rows: sum(sum(fill["fees"].values()) for fill in rows)                          # noqa: E731
    paid = lambda rows: fees(rows) + sum(beside(fill) for fill in rows)                            # noqa: E731
    bought, sold = sum(fill["quantity"] for fill in trip.buys), sum(fill["quantity"] for fill in trip.sells)
    cost = value(trip.buys) + paid(trip.buys) + trip.rights
    pnl = value(trip.sells) - paid(trip.sells) + trip.dividends - trip.tax - cost
    if trip.gone:
        end, price, ended, reason = trip.gone[0], trip.gone[1], False, "signal"
    else:
        end = last["date"] if last else trip.first["date"]
        price, reason = value(trip.sells) / sold if sold else trip.first["price"], last["reason"] if last else "end_mark"
    worst, best = _extremes(trip, market, mode)
    return {
        "no": number, "signal_date": trip.signal, "buy_date": trip.first["date"], "buy_price": round(value(trip.buys) / bought, 4),
        "buy_quantity": bought, "sell_date": None if ended else end, "sell_price": round(price, 4), "sell_quantity": sold, "open": ended,
        "days": place.get(end, 0) - place.get(trip.first["date"], 0), "cost": round(cost, 2), "pnl": round(pnl, 2),
        "return": round(pnl / cost, 6) if cost else 0.0, "dividends": round(trip.dividends, 2), "dividend_tax": round(trip.tax, 2),
        "fees": round(fees(fills), 2), "slippage": round(sum(slippage_of(fill) for fill in fills), 2), **spread_and_impact(fills), "mae": worst, "mfe": best,
        "ambiguous": any(fill["ambiguous"] for fill in fills), "exit_reason": reason, "exit_reason_zh": EXIT_REASONS.get(reason, reason),
        "fills": sum(fill["phase"] != "end" for fill in fills)}


def beside(fill: Mapping[str, Any]) -> float:
    """What a fill paid beside its price and its fees: the two amounts of the cost model "size"."""
    return fill.get("spread_cost", 0.0) + fill.get("impact_cost", 0.0)


def slippage_of(fill: Mapping[str, Any]) -> float:
    if "spread_cost" in fill:
        return beside(fill)
    return 0.0 if fill["phase"] == "end" else abs(fill["price"] - fill["basis"]) * fill["quantity"]


def spread_and_impact(fills: Sequence[Mapping[str, Any]]) -> Dict[str, float]:
    """The sums of the two amounts; nothing when the fills have none."""
    return {name: round(sum(fill[name] for fill in fills), 2) for name in ("spread_cost", "impact_cost")} if fills and "spread_cost" in fills[0] else {}


def largest_share(record: RunRecord, market: Markets) -> Optional[float]:
    """The largest order of the run as a part of what is usually traded in a day (trade_costs.UsualDays), all fills of a stock on one side of a day
    being one order. None when that is not known for any."""
    markets, orders, usual = _by_symbol(record, market), {}, {}
    for fill in record["fills"]:
        if fill["phase"] != "end":
            key = fill["symbol"], fill["side"], fill["date"]
            orders[key] = orders.get(key, 0.0) + fill["quantity"] * fill["price"]
    shares = []
    for (symbol, _, day), money in orders.items():
        known = usual.setdefault(symbol, UsualDays(markets[symbol])).on(day)
        if known is not None:
            shares.append(money / float(known.turnover))
    return max(shares, default=None)


#: An order of more than this part of a usual day may get prices far from any estimate.
LARGE = 0.01


def cost_notes(record: RunRecord, market: Markets) -> List[str]:
    """What the estimate of the cost model "size" leaves open about this run, whole sentences."""
    share, out = largest_share(record, market), []
    if share is not None and share > LARGE:
        out.append(msg("最大的一笔占平时一天成交额的 {share}。超过 1% 的单子，真实成交可能差得多，最好分几天买卖。",
                       share=f"{share * 100:.0f}%" if share >= 0.1 else f"{max(share * 100, 1.1):.1f}%"))
    stops = {order["id"] for order in record["orders"] if order["type"] in ("stop", "trailing")}
    if any(fill["order_id"] in stops and fill["phase"] != "end" for fill in record["fills"]):
        out.append(msg("止损单平均在止损价附近成交，但十次里大约有一次差 0.9% 以上（只量过三天，证据不多）。"))
    return out


def _extremes(trip: _Trip, market: MarketData, mode: str) -> Tuple[Optional[float], Optional[float]]:
    """(mae, mfe): the worst and the best price while it was held against the average purchase price, all of them restated to the first
    day of purchase, so an ex-date is no fall.

    What the bar does not tell is left out: of a purchase inside the bar only that day's low (the price had to fall to the limit) and
    close count, of a sale inside the bar only the open and the price of the sale; a sale at the open is over before the day begins."""
    bars = market.frame(mode)
    days = bars.index.strftime("%Y-%m-%d").tolist()
    place = {day: at for at, day in enumerate(days)}
    growth = market.factors.to_numpy(dtype=float) if mode == "real" else [1.0] * len(days)
    first, last = trip.first, trip.sells[-1] if trip.sells else None
    if first["date"] not in place:
        return None, None
    begin, unit = place[first["date"]], growth[place[first["date"]]]
    scale = lambda fill: growth[place[fill["date"]]] / unit if fill["date"] in place else None     # noqa: E731
    units = [(fill["quantity"] * fill["price"], scale(fill)) for fill in trip.buys]
    if any(part is None for _, part in units):
        return None, None
    paid = sum(money for money, _ in units) / sum(fill["quantity"] / part for fill, (_, part) in zip(trip.buys, units))
    end = len(days) - 1 if last is None or last["phase"] == "end" else place.get(last["date"], len(days) - 1)
    if trip.gone:
        end = max((at for day, at in place.items() if day < trip.gone[0]), default=begin)
        last = None
    lows, highs = bars["low"].to_numpy(dtype=float), bars["high"].to_numpy(dtype=float)
    opens, closes = bars["open"].to_numpy(dtype=float), bars["close"].to_numpy(dtype=float)
    seen: List[float] = []
    for at in range(begin, end + 1):
        up = growth[at] / unit
        prices = [lows[at], highs[at]]
        if at == begin and first["phase"] == "inside":
            prices = [lows[at], closes[at]]
        if last is not None and last["phase"] != "end" and at == end:
            prices = [last["price"]] if last["phase"] == "open" else [last["price"]] + ([opens[at]] if at > begin else [])
        seen += [price * up for price in prices]
    seen = [price for price in seen if math.isfinite(price)]
    if not seen or paid <= 0:
        return None, None
    return round(min(min(seen) / paid - 1, 0.0), 6), round(max(max(seen) / paid - 1, 0.0), 6)


def _value_before(record: RunRecord, trades: Sequence[Mapping[str, Any]]) -> List[float]:
    """The net value at the close before each trade began."""
    days, totals = [row["date"] for row in record["equity"]], [row["total"] for row in record["equity"]]
    places = [bisect_left(days, trade["buy_date"]) for trade in trades]
    return [totals[at - 1] if at else record["capital"] for at in places]


def shares_at_entry(record: RunRecord, trades: Sequence[Mapping[str, Any]]) -> List[float]:
    """For each trade the part of the account that its purchase took (cost / net value at the close before), at most 1."""
    return [min(trade["cost"] / total, 1.0) if total > 0 else 1.0 for trade, total in zip(trades, _value_before(record, trades))]


def unexplained(record: RunRecord, trades: Sequence[Mapping[str, Any]]) -> float:
    """final value - (capital + profit of all trades + interest). At real prices within 0.02, or a trade is wrong. Where amounts are no whole
    cents (adjusted prices, prices below one dollar) every trade may add half a cent, because its profit is rounded to one."""
    return record["final_value"] - record["capital"] - sum(trade["pnl"] for trade in trades) - sum(amount for _, amount in record["interest"])


# ------------------------------------------------------------------ #
#  Distribution
# ------------------------------------------------------------------ #

_WIDTHS = (0.002, 0.005, 0.01, 0.02, 0.05, 0.1, 0.2, 0.5, 1.0, 2.0, 5.0, 10.0)
_MOST_BINS = 24


def trade_stats(record: RunRecord, trades: Sequence[Mapping[str, Any]]) -> Dict[str, Any]:
    """The completed trades: averages of their returns, wins against losses in money (as in BacktestStats), the total return without the
    best ones, and a histogram of their returns with an edge at 0."""
    closed = [trade for trade in trades if not trade["open"]]
    returns = sorted(trade["return"] for trade in closed)
    wins, losses = ([trade for trade in closed if sign * trade["pnl"] >= BREAKEVEN] for sign in (1, -1))
    mean = lambda rows, name: sum(row[name] for row in rows) / len(rows) if rows else None          # noqa: E731
    won, lost = mean(wins, "pnl"), mean(losses, "pnl")
    gains, falls = sum(row["pnl"] for row in wins), -sum(row["pnl"] for row in losses)
    middle = len(returns) // 2
    return {
        "average": _six(mean(closed, "return")),
        "median": _six(None if not returns else returns[middle] if len(returns) % 2 else (returns[middle - 1] + returns[middle]) / 2),
        "average_win": _six(mean(wins, "return")), "average_loss": _six(mean(losses, "return")),
        "payoff": round(won / -lost, 4) if won and lost else None, "profit_factor": round(gains / falls, 4) if falls and closed else None,
        "average_days": None if not closed else round(mean(closed, "days"), 1),
        "without_best_1": _without(record, closed, 1), "without_best_3": _without(record, closed, 3), "bins": _bins(returns)}


def _without(record: RunRecord, closed: Sequence[Mapping[str, Any]], count: int) -> Optional[float]:
    """The total return if the account had stood still during its best ``count`` trades; None when there are no more trades than that. Each trade made
    the account grow by (1 + profit / net value before it), and what came after it was bought with that: taking the money of late, large trades from
    the first capital gave less than -100 %."""
    if len(closed) <= count:
        return None
    grown = sorted((1 + trade["pnl"] / total for trade, total in zip(closed, _value_before(record, closed)) if total > 0), reverse=True)
    return _six(record["final_value"] / record["capital"] / math.prod(grown[:count]) - 1)


def _bins(returns: Sequence[float]) -> List[Dict[str, Any]]:
    if not returns:
        return []
    width = next((step for step in _WIDTHS if (returns[-1] - returns[0]) / step < _MOST_BINS - 1), _WIDTHS[-1])
    place = lambda value: math.floor(value / width + 1e-9)                                          # noqa: E731
    counts: Dict[int, int] = {}
    for value in returns:
        counts[place(value)] = counts.get(place(value), 0) + 1
    return [{"from": round(at * width, 6), "to": round((at + 1) * width, 6), "count": counts.get(at, 0)} for at in range(min(counts), max(counts) + 1)]


# ------------------------------------------------------------------ #
#  Costs
# ------------------------------------------------------------------ #

def cost_parts(amounts: Mapping[str, float], levies: Sequence[str]) -> List[Dict[str, Any]]:
    """What the total is made of, largest first, without what is 0. ``levies``: the names of what is in ``other_fees``."""
    labels = {"commission": msg("佣金"), "stamp_duty": FEE_NAMES["stamp_duty"], "slippage": msg("滑点"), "dividend_tax": msg("股息税"),
              "spread": msg("点差"), "impact": msg("冲击"),
              "other_fees": msg("、").join(FEE_NAMES.get(name, name) for name in levies) or msg("其他费用")}
    return [{"key": key, "label": labels[key], "amount": amount} for key, amount in sorted(amounts.items(), key=lambda item: -item[1]) if amount]


def cost_text(parts: Sequence[Mapping[str, Any]], total: float, currency: str) -> str:
    """成本 ¥1,234.56：佣金 ¥800.00、滑点 ¥434.56。"""
    sign = summary.CURRENCY_SYMBOLS.get(currency, "")
    money = lambda amount: f"{sign}{amount:,.2f}"                                                  # noqa: E731
    if not parts:
        return msg("没有付过费用。")
    named = msg("、").join(msg("{label} {amount}", label=part["label"], amount=money(part["amount"])) for part in parts)
    return msg("一共 {total}：{parts}。", total=money(total), parts=named)


def slippage_paid(record: RunRecord) -> Tuple[Optional[float], Optional[str]]:
    """(what the slippage was on the average, a part of the traded value, in words). Only what was sent as a market order or a stop pays any, and the
    end valuation is no trade. On real prices a fill stands on a tick, rounded against the trader: for a cheap stock that is much more than the setting."""
    rate, limits = float(record["config"].get("slippage_pct") or 0), {order["id"] for order in record["orders"] if order["type"] == "limit"}
    traded = [fill for fill in record["fills"] if fill["phase"] != "end" and fill["order_id"] not in limits]
    value = sum(fill["quantity"] * fill["basis"] for fill in traded)
    if not value:
        return None, None
    paid = sum(slippage_of(fill) for fill in traded) / value
    if not rate or (record["config"].get("cost_model") or "fixed") != "fixed":
        return _six(paid), None
    figures = dict(rate=_percent_text(rate), paid=_percent_text(paid))
    said = msg("每边 {rate}，至少一个最小报价单位；这次实际平均 {paid}", **figures) if record["price_mode"] == "real" else \
        msg("每边 {rate}；这次实际平均 {paid}", **figures)
    less = paid < rate and figures["paid"] != figures["rate"]            # who buys at an open that is the high of the day pays none
    return _six(paid), msg("{said}。成交价不会超出当天的最高价和最低价，所以可以更少", said=said) if less else said


def _percent_text(rate: float) -> str:
    """0.0005 -> 0.05%, 0.0016929 -> 0.17%, 0.0000123 -> 0.0012%."""
    return f"{rate * 100:.2f}%" if rate >= 0.0001 or not rate else f"{rate * 100:.2g}%"


def costs(record: RunRecord, by_slippage: Optional[Sequence[Mapping[str, Any]]] = None, break_even: Optional[float] = None, *,
          currency: str = "", market: Optional[Markets] = None) -> Dict[str, Any]:
    """What the run paid (Costs of the pages contract), the end valuation included. ``by_slippage`` and ``break_even`` come from the later
    reruns: None until then. The total is the sum of the parts as they are shown, in cents. ``market``: for the notes of the cost model "size"."""
    parts: Dict[str, float] = {}
    for fill in record["fills"]:
        for name, amount in fill["fees"].items():
            parts[name] = parts.get(name, 0.0) + amount
    commission, stamp = parts.pop("commission", 0.0), parts.pop("stamp_duty", 0.0)
    tax = sum(fill["dividend_tax"] for fill in record["fills"]) + sum(withheld(record, event) for event in record["events"])
    split = spread_and_impact(record["fills"])
    slippage = sum(split.values()) if split else sum(slippage_of(fill) for fill in record["fills"])
    amounts = {"commission": round(commission, 2), "stamp_duty": round(stamp, 2), "other_fees": round(sum(parts.values()), 2),
               "dividend_tax": round(tax, 2), "slippage": round(slippage, 2)}
    total = round(sum(amounts.values()), 2)
    gross = record["final_value"] - record["capital"] + total
    shown = {**{key: amount for key, amount in amounts.items() if key != "slippage"}, "spread": split["spread_cost"], "impact": split["impact_cost"]} \
        if split else amounts
    named = cost_parts(shown, [name for name, amount in parts.items() if amount])
    paid, said = slippage_paid(record)
    notes = {"notes": cost_notes(record, market) or None} if market is not None and record["config"].get("cost_model") == "size" else {}
    return {
        **amounts, "total": total, "parts": named, "text": cost_text(named, total, currency), "slippage_paid": paid, "slippage_text": said,
        "dividends": round(sum(event["dividend"] + event["fraction_cash"] for event in record["events"]), 2),
        "interest": round(sum(amount for _, amount in record["interest"]), 2),
        "share_of_gross": _six(total / gross) if gross > 0 else None,
        "by_slippage": None if by_slippage is None else [dict(row) for row in by_slippage], "break_even_slippage": _six(break_even), **notes}


def _six(value: Optional[float]) -> Optional[float]:
    return None if value is None or not math.isfinite(value) else round(value, 6)
