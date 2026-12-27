"""What holding was like, from stored bars: one instrument over the usual spans and years (``DataStats``), several beside each other
(``DataCompare``).

Everything is worked out on the traded close times the growth factor F, so dividends, splits and rights count and buying and selling
costs nothing. The figures are those of analyzer/measures.py, as in the core table of a run. Nothing is read, downloaded or written
here: the callers bring MarketData."""
from __future__ import annotations

from datetime import date, timedelta
from typing import Any, Dict, List, NamedTuple, Optional, Sequence, Tuple

import numpy as np
import pandas as pd

from backtesting.analyzer import measures
from backtesting.broker.cash_rates import cash_rate
from backtesting.contracts import MarketData
from backtesting.data.actions import Note, money_fund_text
from core.texts import msg

SPANS = {"1y": 1, "3y": 3, "5y": 5, "10y": 10}
SPAN_SLACK = 7                 # calendar days: the first stored bar may be the first session after the holidays a span begins in
MIN_COMMON_DAYS = 60
FIGURES = ("total_return", "annualized_return", "volatility", "max_drawdown")
#: A run is refused when one of these checks is bad: then no return over its days is shown either.
REFUSING = ("moves", "events", "imported")


class Held(NamedTuple):
    """An instrument to look at."""
    market: MarketData
    name: Optional[str]
    currency: str
    kind: str = "stock"        # "index": without its dividends; "total_return": an index that has them in it
    notes: Sequence[Note] = ()  # what is remarked about its events

    def fund(self, first: str, last: str) -> Optional[str]:
        """The sentence about a money market fund with its income from ``first`` to ``last``: that is in no price. None: it is no such fund."""
        return money_fund_text(self.notes, first, last)

    def problem(self, first: str, last: str) -> Optional[str]:
        """Why there is no return from the close of ``first`` to that of ``last``: a run over these days is refused for it. None: there is one."""
        for check in self.market.checks:
            if check.id not in REFUSING or check.status != "bad":
                continue
            days = (check.detail["first"], check.detail["last"]) if check.id == "imported" else None
            if days[0] <= last and days[1] >= first if days else not check.dates or any(first < day <= last for day in check.dates):
                return msg("这段时间的收益没有算，因为行情有问题，回测也不会用它：{why}", why=check.text)
        return None

    def dividends_known(self, first: str, last: str) -> bool:
        """Somebody was asked for the dividends of the days after ``first`` up to ``last``: a return over them has them in it. What was never asked
        for is not nothing, and neither is what a money market fund earned."""
        known = getattr(self.market.coverage, "actions", None)
        if self.kind == "total_return":
            return True
        if self.kind == "index" or known is not None and known["checked"] is None or self.fund(first, last) is not None:
            return False
        span = known.get("asked_for") if known is not None else None
        return span is None or span[0] <= first and span[1] >= last


def curve(held: Held) -> measures.Curve:
    """The close times F on every session up to the last bar; a halted day keeps the value of the day before."""
    market = held.market
    days = market.sessions[market.sessions <= market.raw.index[-1]].strftime("%Y-%m-%d").tolist()
    return measures.Curve(days, measures.stock_closes(market, days), measures.riskless(days, lambda day: cash_rate(held.currency, day)))


def _part(whole: measures.Curve, first: int, last: Optional[int] = None) -> measures.Curve:
    """From the close of ``first`` to that of ``last``."""
    last = len(whole.dates) - 1 if last is None else last
    return measures.Curve(whole.dates[first:last + 1], whole.values[first:last + 1], whole.hurdle[first:last])


def _years_before(day: str, years: int) -> str:
    return (pd.Timestamp(day) - pd.DateOffset(years=years)).strftime("%Y-%m-%d")


def _begin(dates: Sequence[str], day: str) -> Optional[int]:
    """The last close on or before ``day``, from which a span is counted; None when the bars begin later."""
    at = int(np.searchsorted(dates, day, side="right")) - 1
    if at >= 0:
        return at
    late = (date.fromisoformat(dates[0]) - date.fromisoformat(day)).days
    return 0 if late <= SPAN_SLACK else None


def stats(ticker: str, held: Optional[Held]) -> Dict[str, Any]:
    """``DataStats``. ``held``: None when nothing is stored. ``dividends``: every return here has them in it; of a single row its own field says
    it. ``dividends_note``: why not, in a sentence. ``problem``: why a figure is None, of a row and of the whole (Held.problem)."""
    empty = {"ticker": ticker, "currency": held.currency if held else None, "last": None, "spans": [], "yearly": [], "dividends_12m": None,
             "dividend_yield": None, "dividends": False, "dividends_note": None, "notes": [], "problem": None}
    if held is None:
        return empty
    whole = curve(held)
    last = whole.dates[-1]
    begins = {key: _begin(whole.dates, _years_before(last, years)) for key, years in SPANS.items()}
    fund = held.fund(whole.dates[begins["1y"] or 0], last)
    spans = []
    for key, first in {**begins, "all": 0}.items():
        if first is not None and first < len(whole.dates) - 1:
            row, why = measures.core_row("", _part(whole, first)), held.problem(whole.dates[first], last)
            row = {**row, "sharpe": None} if fund else dict.fromkeys(row) if why else row             # a fund's price stands still, so it says nothing against cash
            spans.append({"key": key, "start": whole.dates[first], **{name: row[name] for name in FIGURES}, "sharpe": row["sharpe"],
                          "dividends": held.dividends_known(whole.dates[first], last), "problem": why})
    years = []
    for row in measures.yearly(whole, None, None, []):
        days = max(f"{row['year'] - 1}-12-31", whole.dates[0]), min(f"{row['year']}-12-31", last)
        why = held.problem(*days)
        years.append({"year": row["year"], "partial": row["partial"], "total_return": None if why else row["strategy"], "max_drawdown": None if why else row["max_drawdown"],
                      "dividends": held.dividends_known(*days), "problem": why})
    paid = _paid_last_year(held, last)
    close = float(held.market.raw["close"].iloc[-1])
    known = held.dividends_known(whole.dates[0], last)
    why = None if known or fund else msg("价格指数不含分红。") if held.kind == "index" else next(
        (check.text for check in held.market.checks if check.id == "events" and check.status != "ok"), None)
    return {**empty, "last": last, "spans": spans, "yearly": years, "dividends_12m": None if paid is None else round(paid, 6),
            "dividend_yield": None if paid is None else round(paid / close, 6), "dividends": known, "dividends_note": why, "notes": [fund] if fund else [],
            "problem": held.problem(whole.dates[0], last)}


def _paid_last_year(held: Held, last: str) -> Optional[float]:
    """Cash paid per share of today with an ex-date in the 365 days up to ``last``; None when nobody said what was paid, of all of it or of one event. What a spin-off
    or shares in kind were worth is not cash and is left out."""
    market, since = held.market, (date.fromisoformat(last) - timedelta(days=365)).isoformat()
    first = market.raw.index[0].strftime("%Y-%m-%d")
    if not getattr(market.coverage, "actions", None) or not held.dividends_known(max(since, first), last) or held.problem(max(since, first), last):
        return None
    paid, later = 0.0, 1.0
    for action in reversed(market.actions):                      # a payment is per share of its day: later issues and splits divide it
        later *= 1 + action.share_ratio
        if since < action.ex_date <= last and not {"spin_off", "in_kind"} & set(action.kinds):
            paid += action.cash / later
    return paid


def compare(instruments: Sequence[Held], start: Optional[str] = None, end: Optional[str] = None, missing: Sequence[str] = ()) -> Dict[str, Any]:
    """``DataCompare``: every line is 1 on the first day all of them have, and ends on the last such day."""
    out: Dict[str, Any] = {"dates": [], "lines": [], "correlation": [], "warnings": [], "missing": list(missing)}
    curves = [curve(held) for held in instruments]
    common = _common(curves, start, end)
    if len(common) < 2:
        if len(curves) > 1:
            out["warnings"].append(msg("它们没有共同的交易日，放不到一张图里。"))
        return out
    first, last = common[0], common[-1]
    parts = [_part(item, item.dates.index(first), item.dates.index(last)) for item in curves]
    out["dates"] = sorted(set().union(*(part.dates for part in parts)))
    for held, part in zip(instruments, parts):
        at = dict(zip(part.dates, (part.values / part.values[0]).round(6).tolist()))
        row, why = measures.core_row("", part), held.problem(first, last)
        out["lines"].append({"ticker": held.market.ticker, "name": held.name, "currency": held.currency, "values": [at.get(day) for day in out["dates"]],
                             **{name: None if why else row[name] for name in FIGURES}, "dividends": held.dividends_known(first, last), "problem": why})
    refused = [line["problem"] is not None for line in out["lines"]]
    out["correlation"] = [[None if refused[a] or refused[b] else value for b, value in enumerate(row)] for a, row in enumerate(_correlation(parts, common))]
    out["warnings"] = _warnings(instruments, curves, parts, start, end)
    return out


def _common(curves: Sequence[measures.Curve], start: Optional[str], end: Optional[str]) -> List[str]:
    """Days inside the window on which all of them were open."""
    if not curves:
        return []
    days = set(curves[0].dates).intersection(*(item.dates for item in curves[1:]))
    return sorted(day for day in days if (start is None or day >= start) and (end is None or day <= end))


def _correlation(parts: Sequence[measures.Curve], common: Sequence[str]) -> List[List[Optional[float]]]:
    """Of the returns from one common day to the next; a line that never moves has none."""
    count = len(parts)
    if len(common) < MIN_COMMON_DAYS:
        return [[None] * count for _ in range(count)]
    returns = []
    for part in parts:
        at = {day: value for day, value in zip(part.dates, part.values.tolist())}
        closes = np.array([at[day] for day in common])
        returns.append(closes[1:] / closes[:-1] - 1)
    alive = [float(row.std()) > 1e-12 for row in returns]
    return [[None if not (alive[a] and alive[b]) else 1.0 if a == b else round(float(np.corrcoef(returns[a], returns[b])[0, 1]), 6)
             for b in range(count)] for a in range(count)]


def _warnings(instruments: Sequence[Held], curves: Sequence[measures.Curve], parts: Sequence[measures.Curve], start: Optional[str],
              end: Optional[str]) -> List[str]:
    label = lambda held: held.name or held.market.ticker                                                          # noqa: E731
    first, last = parts[0].dates[0], parts[0].dates[-1]
    out = []
    late = max(range(len(curves)), key=lambda at: curves[at].dates[0])
    if start is None and curves[late].dates[0] > min(item.dates[0] for item in curves) or start is not None and _far(start, first):
        out.append(msg("只能从 {day} 开始比：{name} 存着的行情从这时才有。", day=first, name=label(instruments[late])))
    early = min(range(len(curves)), key=lambda at: curves[at].dates[-1])
    wanted = max(item.dates[-1] for item in curves) if end is None else min(end, max(item.dates[-1] for item in curves))
    if _far(last, wanted):
        out.append(msg("只能比到 {day}：{name} 存着的行情到这时为止，可以先更新。", day=last, name=label(instruments[early])))
    if len({held.currency for held in instruments}) > 1:
        out.append(msg("它们用不同的货币报价，这里没有换算汇率。"))
    plain = [label(held) for held in instruments if held.kind == "index"]
    if plain and len(plain) < len(instruments):
        out.append(msg("{names} 是价格指数，不含分红；股票的线含分红。", names=msg("、").join(plain)))
    out += [msg("{name}：{text}", name=label(held), text=said) for held in instruments if (said := held.problem(first, last) or held.fund(first, last))]
    unknown = [label(held) for held in instruments if held.kind != "index" and not held.dividends_known(first, last) and not held.fund(first, last)]
    if unknown:
        out.append(msg("{names} 的分红还没有问过，或者没有问全：它的线不含分红，会偏低。先更新再比。", names=msg("、").join(unknown)))
    return out


def _far(one: str, other: str) -> bool:
    """More than a holiday lies between the two days."""
    return (date.fromisoformat(other) - date.fromisoformat(one)).days > 10


class DayError(ValueError):
    """A day of a query that cannot be used. The message is a sentence for people."""


def window(start: Optional[str], end: Optional[str]) -> Tuple[Optional[str], Optional[str]]:
    """The days of a query, checked. DayError when they make no window."""
    out = []
    for text in (start, end):
        text = (text or "").strip()
        try:
            out.append(date.fromisoformat(text).isoformat() if text else None)
        except ValueError:
            raise DayError(msg("日期 {text} 看不懂，请写成 2024-01-31 这样", text=text[:20])) from None
    if out[0] and out[1] and out[0] > out[1]:
        raise DayError(msg("开始日期不能晚于结束日期"))
    return out[0], out[1]
