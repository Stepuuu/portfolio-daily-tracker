"""The last price of every stored instrument, its change and the year behind it, in one answer (GET /data/quotes): the figures beside each row of
the list of the data page. The page asked for the bars of each stock before, 200 requests for 200 stocks.

    quotes(store, tickers)      {ticker: {last, close, change, year, spark, dividends, problem} or None}

Change and year are those of the close times the growth factor, so dividends and splits are in them; ``dividends``: whether anybody was asked for
them. The year begins at the last close on or before the same day a year ago, as span 1y of DataStats. ``problem``: why change or year is None: a check found days in it on which a run is refused. Each one is
kept in memory until the bars or the events of the instrument are others, or its checks."""
from __future__ import annotations

import json
from typing import Any, Dict, Iterable, List, Optional, Tuple

import numpy as np
import pandas as pd

from backtesting.contracts import CorporateAction, MarketData, growth_factors
from backtesting.data.catalogue import chosen_series, file_of, halted_days, kept
from backtesting.data.checks import list_days
from backtesting.data.holding import REFUSING
from backtesting.data.store import DataStore
from core.texts import msg

POINTS = 40
SLACK = 7                       # calendar days: a stock whose bars begin a little after the day, over a holiday, has its year too


def quotes(store: DataStore, tickers: Optional[Iterable[str]] = None) -> Dict[str, Optional[Dict[str, Any]]]:
    """``tickers``: only these; one that is not stored is None."""
    if store.absent:
        return {ticker: None for ticker in tickers or ()}
    with store.connect() as conn:
        about, chosen = store.overview(conn), chosen_series(store, conn)
        wanted = sorted(chosen) if tickers is None else list(tickers)
        out: Dict[str, Optional[Dict[str, Any]]] = {}
        for ticker in wanted:
            if ticker not in chosen:
                out[ticker] = None
                continue
            sym, key, adjust = chosen[ticker]
            asked = about.asked.get(ticker) if sym.adjustable and not adjust else ("", "9", "")
            bad = tuple((name, *about.checks.get(ticker, {}).get(name, ("", ""))) for name in REFUSING) if not adjust else ()
            out[ticker] = kept((file_of(store), key, adjust, "quote", asked, bad), about, lambda: _quote(conn, ticker, key, adjust, asked, any(row[1] == "bad" for row in bad)))
    return out


def _quote(conn, ticker: str, key: str, adjust: str, asked: Optional[Tuple[str, str, str]], refused: bool = False) -> Optional[Dict[str, Any]]:
    """``refused``: a check of the stored series is bad, on some of its days."""
    last = conn.execute("SELECT MAX(date) FROM daily_bars WHERE symbol=? AND adjust=?", (key, adjust)).fetchone()[0]
    begin = (pd.Timestamp(last) - pd.DateOffset(years=1)).strftime("%Y-%m-%d")
    first = conn.execute("SELECT MAX(date) FROM daily_bars WHERE symbol=? AND adjust=? AND date<=?", (key, adjust, begin)).fetchone()[0]
    rows = conn.execute("SELECT date, open, high, low, close, volume FROM daily_bars WHERE symbol=? AND adjust=? AND date>=? ORDER BY date",
                        (key, adjust, first or "")).fetchall()
    bars = pd.DataFrame(rows, columns=["date", "open", "high", "low", "close", "volume"]).set_index("date").astype(float)
    bars.index = pd.DatetimeIndex(bars.index)
    whole = first is not None or (bars.index[0] - pd.Timestamp(begin)).days <= SLACK
    notes, actions = _events(conn, ticker, str(bars.index[0].date()), last) if not adjust and asked is not None else ([], [])
    # A money market fund: what it earned is in no price, so its year is not known here.
    return _figures(bars, actions, whole_year=whole and not any(note.get("income") for note in notes),
                    dividends=asked is not None and asked[0] <= (first or last) and asked[1] >= last, wrong=_wrong_days(conn, ticker) if refused else ())


def _wrong_days(conn, ticker: str) -> List[str]:
    """The days for which a run is refused, by the last review of the stored series."""
    rows = conn.execute(f"SELECT id, data FROM data_checks WHERE symbol=? AND status='bad' AND id IN ({','.join('?' * len(REFUSING))})", (ticker, *REFUSING)).fetchall()
    found = set()
    for name, text in rows:
        data = json.loads(text)
        found.update([data["detail"]["last"]] if name == "imported" else data["dates"])
    return sorted(found)


def quotes_of(market: MarketData) -> Dict[str, Any]:
    """The same of bars that are not stored (the demo's)."""
    begin = market.raw.index[-1] - pd.DateOffset(years=1)
    at = max(int(market.raw.index.searchsorted(begin, side="right")) - 1, 0)
    return _figures(market.raw.iloc[at:], market.actions, whole_year=True, dividends=True)


def _figures(bars: pd.DataFrame, actions: Iterable[CorporateAction], whole_year: bool, dividends: bool, wrong: Iterable[str] = ()) -> Dict[str, Any]:
    """``wrong``: days whose move is not to be believed (_wrong_days)."""
    traded = bars[~halted_days(bars)]
    first, last = (day.strftime("%Y-%m-%d") for day in (traded.index[0], traded.index[-1]))
    known = [action for action in actions if first < action.ex_date <= last]
    grown = (traded["close"] * growth_factors(traded, known)[0]).reindex(bars.index).ffill()
    halted = bars.index[-1] not in traded.index
    between = lambda at: None if not np.isfinite(grown.iloc[at]) else round(float(grown.iloc[-1] / grown.iloc[at] - 1), 8)          # noqa: E731
    begins = lambda at: bars.index[at].strftime("%Y-%m-%d")                                      # noqa: E731
    wrong = [day for day in wrong if begins(0) < day <= begins(-1)]
    today = len(bars) > 1 and not halted and not any(day > begins(-2) for day in wrong)
    return {"last": begins(-1), "close": None if halted else round(float(bars["close"].iloc[-1]), 4), "change": between(-2) if today else None,
            "year": between(0) if whole_year and not wrong else None, "spark": _spark(grown), "dividends": dividends,
            "problem": msg("{days}，行情或分红有问题，回测不会用，所以这一年的涨跌没有算。打开这只股票能看到原因。", days=list_days(wrong)) if wrong else None}


def _events(conn, ticker: str, first: str, last: str) -> Tuple[List[Dict[str, Any]], List[CorporateAction]]:
    found = conn.execute("SELECT action FROM corporate_actions WHERE symbol=? AND ex_date>? AND ex_date<=? ORDER BY ex_date", (ticker, first, last)).fetchall()
    noted = conn.execute("SELECT notes FROM action_coverage WHERE symbol=?", (ticker,)).fetchone()
    return json.loads(noted[0]) if noted is not None else [], [CorporateAction.from_dict(json.loads(text)) for text, in found]


def _spark(grown: pd.Series) -> List[float]:
    """At most POINTS values of the year, 1 at the first."""
    values = grown.dropna().to_numpy()
    if not len(values):
        return []
    places = np.unique(np.linspace(0, len(values) - 1, min(POINTS, len(values))).round().astype(int))
    return (values[places] / values[0]).round(6).tolist()
