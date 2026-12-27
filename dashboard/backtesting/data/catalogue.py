"""What the bar cache holds, for the data page: the list of instruments, the stored bars of one, and its checks.

Everything here answers from the store alone: nothing is downloaded, worked out anew for the list, or written, so a GET may call it
(open the store inside ``storage.for_reading()``). The shapes are those of the pages contract: ``Catalog``, ``DataSeries``,
``DataQuality``.

The list of all instruments is read with one connection and a few questions for all of them; what takes the days of a series (how many
there are, which are missing) is kept until something is downloaded or imported into that series.
"""
from __future__ import annotations

import json
import math
import os
import threading
from collections import OrderedDict
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Mapping, NamedTuple, Optional, Sequence, Set, Tuple

import numpy as np
import pandas as pd

from backtesting.contracts import CorporateAction, DataCheck, MarketData, adjust_frame, growth_factors
from backtesting.data import checks, imports, instruments, lines, spin_offs
from backtesting.data.actions import describe, read_by
from backtesting.data.repository import CHOICE, BarRepository, last_settled_session
from backtesting.data.sessions import SESSION_INDEX, expected_sessions, table_begins
from backtesting.data.store import IMPORT, OLD_NAMES, DataStore, Overview, _aware
from backtesting.data.symbols import INDEX, Symbol, SymbolError, resolve
from core.market.closes import SOURCE_NAMES as PROVIDER_NAMES
from core.texts import msg

GAPS_SHOWN, SERIES_YEARS, SERIES_MOST, DIFFERENCES_SHOWN = 20, 10, 6600, 50
#: Sources of a stored series that are no provider's.
OTHER_SOURCES = {"import": msg("自己导入的 CSV"), "unknown": msg("来源没有记录"), "download": msg("来源没有记录"), "loader": msg("来源没有记录")}


def source_name(source: Optional[str]) -> str:
    """腾讯财经, not the name of the address; of several, joined with "+" as Coverage has them, each once."""
    names = [OTHER_SOURCES.get(one) or PROVIDER_NAMES.get(one, one) for one in (source or "unknown").split("+")]
    return names[0] if len(set(names)) == 1 else msg("、").join(dict.fromkeys(names))


class _Calendars:
    """The sessions of each market, looked up once for the whole list."""

    def __init__(self, conn, now):
        self.conn, self.now = conn, now
        self._sessions: Dict[str, Tuple[Optional[np.ndarray], tuple]] = {}
        self._last: Dict[str, Optional[pd.Timestamp]] = {}

    def sessions(self, market: str) -> Tuple[Optional[np.ndarray], tuple]:
        """(every session there was, None when nothing is known about them; what the answer depends on)."""
        if market not in self._sessions:
            begins, days = table_begins(market), ()
            if begins is not None:
                # Before the holiday table begins the days on which the market's index has a volume say it.
                text = self.conn.execute(
                    "SELECT GROUP_CONCAT(date) FROM (SELECT date FROM daily_bars WHERE symbol=? AND adjust='' AND date<? AND volume>0 ORDER BY date)",
                    (SESSION_INDEX[market], begins.strftime("%Y-%m-%d"))).fetchone()[0]
                days = tuple(text.split(",")) if text else ()
            today = _aware(self.now).date().isoformat()
            depends = (market, today, len(days), days[:1], days[-1:])
            self._sessions[market] = (_kept_calendar(depends, lambda: None if begins is None else expected_sessions(
                market, "1900-01-01", today, pd.DatetimeIndex(days) if days else None)), depends)
        return self._sessions[market]

    def last_session(self, market: str) -> Optional[pd.Timestamp]:
        if market not in self._last:
            self._last[market] = last_settled_session(market, DataStore.last_complete_day(self.now, market), self.now)
        return self._last[market]


#: Of an index, in what is known about an instrument: the owner asked for it by its code.
WANTED = "wanted"


class _Shape(NamedTuple):
    """What is known about a series once its days were read."""
    rows: int
    first: str
    last: str
    expected: Optional[int]
    missing: Optional[int]
    halted: Optional[int]
    gaps: Tuple[Tuple[str, str, int], ...]


_lock = threading.Lock()
_shapes: "OrderedDict[tuple, Any]" = OrderedDict()               # what it was worked out from -> _Shape, or (rows, first, last) of an old series
SHAPES_KEPT = 5000
_calendars: "OrderedDict[tuple, Optional[np.ndarray]]" = OrderedDict()


def _kept_calendar(depends: tuple, work: Callable[[], Optional[pd.DatetimeIndex]]) -> Optional[np.ndarray]:
    with _lock:
        if depends in _calendars:
            return _calendars[depends]
    found = work()
    days = None if found is None else found.to_numpy().astype("datetime64[D]")
    with _lock:
        _calendars[depends] = days
        while len(_calendars) > 12:
            _calendars.popitem(last=False)
    return days


def kept(key: tuple, about: Overview, work: Callable[[], Any]) -> Any:
    """``work()``, once for each state of a series: key[1:3] is (symbol, adjust), and every download, import or deletion changes its stamp.
    Bars nobody recorded a download of are read anew each time."""
    stamp = about.stamps.get(key[1:3])
    if stamp is None:
        return work()
    key = (*key, stamp)
    with _lock:
        if key in _shapes:
            _shapes.move_to_end(key)
            return _shapes[key]
    found = work()
    with _lock:
        _shapes[key] = found
        while len(_shapes) > SHAPES_KEPT:
            _shapes.popitem(last=False)
    return found


def file_of(store: DataStore) -> tuple:
    found = os.stat(store.db_path)
    return (str(store.db_path), found.st_dev, found.st_ino)


def catalogue(store: DataStore, runs: Optional[Mapping[str, int]] = None, now=None) -> List[Dict[str, Any]]:
    """One entry per instrument with stored bars, in the order of the tickers (``Catalog.items``). ``runs``: how many saved runs
    used a ticker. An instrument with only an imported adjusted series is listed with that one."""
    if store.absent:
        return []
    now = _aware(now)
    with store.connect() as conn:
        about, calendars, chosen = store.overview(conn), _Calendars(conn, now), chosen_series(store, conn)
        chosen = {ticker: found for ticker, found in chosen.items() if found[0].kind != INDEX or _his_index(about, found[1], ticker, runs or {})}
        names = instruments.names_of([sym for sym, _, _ in chosen.values()], about.facts, _directory(store))
        return [_item(store, conn, about, calendars, *chosen[ticker], names.get(ticker), (runs or {}).get(ticker, 0)) for ticker in sorted(chosen)]


def _his_index(about: Overview, key: str, ticker: str, runs: Mapping[str, int]) -> bool:
    """The owner asked for this index by its code, tested it, or imported it. The others are there because the program compares runs with them or
    takes the days of an exchange from them: it brings them up to date when it needs them, so they would stand in the list as old."""
    return bool(about.facts.get(ticker, {}).get(WANTED) or runs.get(ticker) or IMPORT in about.sources.get((key, ""), ()))


def chosen_series(store: DataStore, conn) -> Dict[str, Tuple[Symbol, str, str]]:
    """{ticker: (its Symbol, key, adjust)}: the stored series that stands for an instrument. The traded prices of the ticker's own key; an older
    spelling of it, or an imported adjusted series, when it has none."""
    spelled: Dict[str, Tuple[Symbol, List[tuple]]] = {}
    for key, adjust in store.series(conn):
        if adjust in OLD_NAMES.values():
            continue
        try:
            sym = resolve(key)
        except SymbolError:
            continue
        spelled.setdefault(sym.ticker, (sym, []))[1].append((adjust != "", key != sym.ticker, key, adjust))
    chosen = {}
    for ticker, (sym, held) in spelled.items():
        best = min(held)[:2]
        same = [(key, adjust) for *rank, key, adjust in held if tuple(rank) == best]
        chosen[ticker] = (sym, *(same[0] if len(same) == 1 else max(same, key=lambda one: store.span(conn, *one)[0])))
    return chosen


def _item(store: DataStore, conn, about: Overview, calendars: _Calendars, sym: Symbol, key: str, adjust: str, name: Optional[str],
          runs: int) -> Dict[str, Any]:
    done = about.checks.get(sym.ticker, {}) if not adjust else {}
    sessions, depends = calendars.sessions(sym.market)

    def shape() -> _Shape:
        # The other source's days only matter for sessions without a bar; they are read when there are some.
        def compared() -> Optional[checks.Comparison]:
            row = conn.execute("SELECT data FROM data_checks WHERE symbol=? AND id='comparison'", (sym.ticker,)).fetchone() if "comparison" in done else None
            return checks.Comparison.from_dict(json.loads(row[0])) if row else None
        return _shape(np.array(store.days(conn, key, adjust), dtype="datetime64[D]"), sessions, compared)
    # Sessions only come to be known before the holiday table begins; the day of today changes nothing about a stored range.
    known = kept((file_of(store), key, adjust, depends[:1] + depends[2:], done.get("comparison")), about, shape)
    session = calendars.last_session(sym.market)
    # An imported adjusted series cannot be checked: the checks are those of the traded prices.
    states = {name: status for name, (status, _) in done.items() if name in checks.TITLES or name == imports.ID}
    if states.get("events") == "ok" and about.rules.get(sym.ticker, "") != read_by(sym.market, sym.code):
        states["events"] = "warn"                # quality() says it in words
    first, last = known.first, known.last
    asked = about.asked.get(sym.ticker) if sym.adjustable and not adjust else ("", "9", "")
    status = checks.overall(states)
    return {
        "ticker": sym.ticker, "name": name, "market": sym.market, "kind": sym.kind, "first": first, "last": last, "bars": known.rows,
        "adjust": adjust or "none", "expected": known.expected, "missing": known.missing, "halted": known.halted,
        "up_to_date": None if session is None else last >= session.strftime("%Y-%m-%d"),
        "status": status, "problems": sum(state in ("bad", "warn") for state in states.values()),
        "events": None if asked is None else sum(first < day <= last for day in about.events.get(sym.ticker, ())) if sym.adjustable else 0,
        "unasked": asked is None or asked[0] > first or asked[1] < last,
        "word": _word(asked, first, last, status, states, "comparison" in done) if sym.adjustable and not adjust else None,
        "source": source_name("+".join(about.sources.get((key, adjust), ["unknown"]))),
        "fetched_at": about.stamps[(key, adjust)][2] or None if (key, adjust) in about.stamps else None, "runs": runs,
        "gaps": [{"from": begin, "to": end, "days": days} for begin, end, days in known.gaps], "choose": states.get(imports.ID) == "bad",
        "keep": "import" if CHOICE in done else None}


def _word(asked: Optional[Tuple[str, str, str]], first: str, last: str, status: str, states: Mapping[str, str], compared: bool) -> Optional[str]:
    """What a row of the list says when nothing is wrong and nothing is known to be right either; None when ``status`` says it."""
    if asked is None:
        return msg("还没有问过分红")
    if asked[0] > first or asked[1] < last:
        return msg("有些日子没有问过分红")
    if status != "unknown" or states.get("second_source") != "unknown":
        return None
    return msg("只核对了一部分") if compared else msg("价格只有一处来源")


def unasked_note(items: Iterable[Mapping[str, Any]]) -> Optional[Dict[str, Any]]:
    """The line above the list for the stocks whose dividends nobody was asked for, or not for all of the stored days (``unasked`` of an item):
    {text, count}; None without any."""
    count = sum(item["unasked"] for item in items)
    return {"text": msg("{count} 只股票还没有问过（或没有问全）分红和拆股，它们的收益不含分红。", count=count), "count": count} if count else None


def _shape(days: np.ndarray, sessions: Optional[np.ndarray], compared: Callable[[], Optional[checks.Comparison]]) -> _Shape:
    first, last = str(days[0]), str(days[-1])
    expected = sessions[np.searchsorted(sessions, days[0]):np.searchsorted(sessions, days[-1], side="right")] if sessions is not None else None
    if expected is None or not len(expected):
        return _Shape(len(days), first, last, None, None, None, ())
    lacking = np.setdiff1d(expected, days, assume_unique=True) if not np.array_equal(expected, days) else expected[:0]
    halts = checks.confirmed_halts(pd.DatetimeIndex(lacking), compared()) if len(lacking) else ()
    if len(halts):
        lacking = np.setdiff1d(lacking, halts.to_numpy().astype("datetime64[D]"), assume_unique=True)
    return _Shape(len(days), first, last, len(expected), len(lacking), len(halts), _gaps(expected, lacking))


def demo_item(market: MarketData, name: Optional[str]) -> Dict[str, Any]:
    """The entry of an invented instrument: nothing is stored, nothing is missing, nothing was checked."""
    first, last = (day.strftime("%Y-%m-%d") for day in (market.raw.index[0], market.raw.index[-1]))
    return {"ticker": market.ticker, "name": name, "market": resolve_market(market.ticker), "kind": "stock", "first": first, "last": last,
            "bars": len(market.raw), "adjust": "none", "expected": None, "missing": None, "halted": None, "up_to_date": None, "status": "unknown", "problems": 0,
            "events": 0, "unasked": False, "word": None, "source": msg("演示行情（虚构）"), "fetched_at": None, "runs": 0, "gaps": [], "choose": False, "keep": None}


def resolve_market(ticker: str) -> str:
    """CN, HK or US of a ticker with its exchange, also of the demo's."""
    return {"SHA": "CN", "SHE": "CN", "BJS": "CN", "HKG": "HK"}.get(ticker.split(":", 1)[0], "US")


def old_items(store: DataStore, stored: Optional[Set[str]] = None) -> List[Dict[str, Any]]:
    """Series that earlier versions downloaded under another meaning (adjusted by the vendor, or split-adjusted US prices called traded ones):
    [{ticker, name, first, last, rows, stored}]. Nothing reads them; the owner may download the instrument again, and delete them.
    ``stored``: the tickers that have traded prices again."""
    if store.absent:
        return []
    found: Dict[str, Dict[str, Any]] = {}
    symbols: Dict[str, Symbol] = {}
    with store.connect() as conn:
        about = store.overview(conn)
        for key, adjust in store.series(conn):
            if adjust not in OLD_NAMES.values():
                continue
            try:
                sym = resolve(key)
                ticker = symbols.setdefault(sym.ticker, sym).ticker
            except SymbolError:
                ticker = key
            rows, first, last = kept((file_of(store), key, adjust), about, lambda: tuple(store.span(conn, key, adjust)))
            row = found.setdefault(ticker, {"ticker": ticker, "name": None, "first": first, "last": last, "rows": 0, "stored": ticker in (stored or ())})
            row.update(first=min(row["first"], first), last=max(row["last"], last), rows=row["rows"] + rows)
        names = instruments.names_of(symbols.values(), about.facts, _directory(store))
    return [{**found[ticker], "name": names.get(ticker)} for ticker in sorted(found)]


def old_note(old: Sequence[Mapping[str, Any]]) -> Optional[Dict[str, Any]]:
    """The line above the list, for its two buttons: {text, again: how many have to be downloaded again, rows: of the old bars}; None without
    old bars."""
    if not old:
        return None
    again, rows = sum(not item["stored"] for item in old), sum(item["rows"] for item in old)
    if again:
        text = msg("{count} 只股票是旧版本存的，价格口径不同，要重新下载才能用。", count=again)
    else:
        text = msg("{count} 只股票的旧行情已经用不到了，可以删除。", count=len(old))
    return {"text": text, "again": again, "rows": rows}


def _gaps(expected: np.ndarray, lacking: np.ndarray) -> Tuple[Tuple[str, str, int], ...]:
    """Stretches of missing sessions, the longest first: (first day, last day, how many)."""
    if not len(lacking):
        return ()
    at = np.searchsorted(expected, lacking)
    stretches = [(str(part[0]), str(part[-1]), len(part)) for part in np.split(lacking, np.flatnonzero(np.diff(at) != 1) + 1)]
    return tuple(sorted(stretches, key=lambda part: (-part[2], part[0]))[:GAPS_SHOWN])


def _directory(store: DataStore) -> Path:
    return Path(store.db_path).parent


def series(store: DataStore, ticker: str, start: Optional[str] = None, end: Optional[str] = None, now=None,
           asked: Sequence[lines.Asked] = ()) -> Dict[str, Any]:
    """The stored bars of an instrument as they were traded, with the growth factor F(t) (前复权 is price * factor / the last factor,
    后复权 is price * factor), the share factor S(t), the events and the lines asked for (``DataSeries``). By default the last 10 years;
    ``dates`` is [] when nothing is stored, or only an adjusted series the owner imported: ``adjusted_only`` names it and ``note`` says so.
    Lines are worked out on every stored bar, whatever is shown."""
    sym = resolve(ticker)
    empty = _series(sym.ticker, None, sym.currency, pd.DataFrame(), (), None)
    if store.absent:
        return empty
    empty["name"] = instruments.facts(sym.ticker, known=store.load_facts(sym.ticker), directory=_directory(store)).name
    available = BarRepository(store=store, loader=object(), now=lambda: _aware(now)).available(sym)
    held = available.get("")
    if held is None:
        only = next((adjust for adjust in ("qfq", "hfq") if adjust in available), None)
        note = {"qfq": msg("只有自己导入的前复权价格；图和回测的“真实价格”需要不复权的行情。"),
                "hfq": msg("只有自己导入的后复权价格；图和回测的“真实价格”需要不复权的行情。")}.get(only)
        return {**empty, "adjusted_only": only, "note": note}
    last = min(end or held["last"], held["last"])
    first = max(start or (pd.Timestamp(last) - pd.DateOffset(years=SERIES_YEARS)).strftime("%Y-%m-%d"), held["first"])
    whole = store.load_daily(held["store_key"], held["first"], held["last"], "")
    stored = store.load_actions(sym.ticker) if sym.adjustable else None
    shown = whole.loc[first:last].index[-SERIES_MOST:]
    provisional = bool(len(shown)) and bool(store.provisional_dates(held["store_key"], "", shown[-1], shown[-1]))
    known = stored is not None and bool(len(shown)) and stored["start"] <= shown[0].strftime("%Y-%m-%d") and stored["end"] >= shown[-1].strftime("%Y-%m-%d")
    return {**_series(sym.ticker, empty["name"], sym.currency, whole, stored["actions"] if stored else (), "+".join(held["sources"]), provisional,
                      shown, asked), "stored": {"first": held["first"], "last": held["last"]}, "events_known": known}


def series_of(market: MarketData, currency: str, start: Optional[str] = None, end: Optional[str] = None,
              asked: Sequence[lines.Asked] = ()) -> Dict[str, Any]:
    """The same answer for bars that lie in no store: the demo's."""
    shown = market.raw.loc[start:end].index[-SERIES_MOST:]
    return {**_series(market.ticker, market.facts.name, currency, market.raw, market.actions, None, shown=shown, asked=asked), "events_known": True}


def halted_days(bars: pd.DataFrame) -> pd.Series:
    """Days without trading that a source fills with the old price: volume 0 and one price, in a series that has volume."""
    prices = bars[["open", "high", "low", "close"]]
    flat = prices.eq(prices["close"], axis=0).all(axis=1) & (bars["volume"] == 0)
    return flat & bool((bars["volume"] > 0).any())


def _series(ticker: str, name: Optional[str], currency: str, bars: pd.DataFrame, actions: Iterable[CorporateAction], source: Optional[str],
            provisional: bool = False, shown: Optional[pd.DatetimeIndex] = None, asked: Sequence[lines.Asked] = ()) -> Dict[str, Any]:
    """``bars``: all there are, ``shown``: the days of the answer (all). Prices with 4 places, the factors with 8 and 1 on the first
    day shown; a halted day has no prices and keeps the factor of the day before."""
    columns = ("open", "high", "low", "close", "volume")
    out = {"ticker": ticker, "name": name, "currency": currency, "stored": None, "dates": [], **{name: [] for name in columns}, "factor": [],
           "share_factor": [], "events": [], "source": source_name(source) if source else None, "provisional_last": provisional, "indicators": [],
           "adjusted_only": None, "note": None, "events_known": False}
    shown = bars.index if shown is None else shown
    if bars.empty or not len(shown):
        return out
    halted = halted_days(bars)
    traded = bars[~halted]
    known = [action for action in actions if traded.index[0].strftime("%Y-%m-%d") < action.ex_date <= traded.index[-1].strftime("%Y-%m-%d")]
    growth, shares = growth_factors(traded, known)
    first, last = (day.strftime("%Y-%m-%d") for day in (shown[0], shown[-1]))
    before, step = 0.0, -1
    for action in known:
        at = int(traded.index.searchsorted(pd.Timestamp(action.ex_date)))
        before = float(traded["close"].iloc[at - 1]) if at != step else before          # a second event in one gap starts from the reference price
        factor, step = action.price_factor(before), at
        before *= factor
        if first < action.ex_date <= last:
            out["events"].append({
                "date": action.ex_date, "kind": _kind(action.kinds), "text": describe(action, currency), "cash_per_share": action.cash,
                "share_ratio": action.share_ratio, "price_factor": round(factor, 8), "paid_on": action.pay_date, "checked": action.checked,
                "child": spin_offs.handed_out(ticker, action)})
    rows, quiet = bars.loc[shown], halted.loc[shown].to_numpy()

    def numbers(column: str) -> List[Optional[float]]:
        places = 0 if column == "volume" else 4
        return [None if idle or math.isnan(value) else round(value, places) for value, idle in zip(rows[column].tolist(), quiet)]

    def daily(factor: pd.Series) -> List[float]:
        found = factor.reindex(bars.index).ffill().bfill().loc[shown]
        return (found / found.iloc[0]).round(8).tolist()
    out.update(dates=shown.strftime("%Y-%m-%d").tolist(), factor=daily(growth), share_factor=daily(shares), **{name: numbers(name) for name in columns},
               indicators=lines.drawn(asked, traded, growth, shares, shown))
    return out


def _kind(kinds: Iterable[str]) -> str:
    """One word for an event of several parts: the one that moves the price most."""
    return next((kind for kind in ("split", "spin_off", "rights", "in_kind", "bonus", "cash", "unpaid") if kind in tuple(kinds)), "cash")


def quality(store: DataStore, ticker: str, now=None) -> Dict[str, Any]:
    """The checks of the whole stored series (``DataQuality``), worked out from what is stored. ``checked_at``: when it was last
    compared with its sources; None when it never was."""
    sym = resolve(ticker)
    market = None if store.absent else BarRepository(store=store, loader=object(), now=lambda: _aware(now)).stored_market(sym, now)
    if market is None:
        return {"ticker": sym.ticker, "status": "unknown", "checked_at": None, "checks": [], "second_source": None, "imported": None}
    rows = store.load_checks(sym.ticker).get(sym.ticker, {})
    return quality_of(market, max((row["checked_at"] for name, row in rows.items() if name in checks.TITLES), default=None))


def quality_of(market: MarketData, checked_at: Optional[str] = None) -> Dict[str, Any]:
    """The checks a MarketData carries, as the data page reads them (the demo's: one that says it is not checked)."""
    answer = {"ticker": market.ticker, "status": checks.overall({check.id: check.status for check in market.checks}), "checked_at": checked_at,
              "checks": [_plain(check) for check in market.checks], "second_source": None,
              "imported": next(({**check.detail, "status": check.status, "text": check.text} for check in market.checks if check.id == imports.ID), None)}
    found = next((check.detail for check in market.checks if check.id == "second_source" and check.detail.get("compared")), None)
    if found is not None:
        field = msg("每日涨跌（%）") if found["compare"] == "steps" else msg("收盘价")
        shown = found["differences"][-DIFFERENCES_SHOWN:]
        answer["second_source"] = {
            "name": found["source"], "days": found["compared"], "first": found["first"], "last": found["last"],
            "same": round(found["same"] / found["compared"], 6), "differences": [{**row, "field": field} for row in shown],
            "more": found["compared"] - found["same"] - len(shown),
            "traded": found["days"], "lacking": found["lacking"], "partly": bool(found.get("partly"))}
    return answer


def _plain(check: DataCheck) -> Dict[str, Any]:
    """A check without its detail, except what the page shows of it: every remark about the events, and every jump with whether he may call it real."""
    out = {name: value for name, value in check.to_dict().items() if name != "detail"}
    if check.id == "events":
        out["notes"] = check.detail.get("remarks", [])
    if check.id == "moves":
        out["days"] = check.detail.get("days", [])
    return out


def adjusted_preview(store: DataStore, ticker: str, mode: str) -> pd.DataFrame:
    """The whole stored series in ``mode`` ("qfq", "hfq" or ""), worked out from the traded prices and the stored events; empty when
    nothing is stored. An imported series of that adjustment is returned as it is when there are no traded prices."""
    sym = resolve(ticker)
    repo = BarRepository(store=store, loader=object())
    held = repo.available(sym)
    if "" not in held:
        found = held.get(mode)
        return store.load_daily(found["store_key"], found["first"], found["last"], mode) if found else pd.DataFrame()
    bars = store.load_daily(held[""]["store_key"], held[""]["first"], held[""]["last"], "")
    stored = store.load_actions(sym.ticker) if sym.adjustable else None
    traded = bars[bars["volume"] > 0] if (bars["volume"] > 0).any() else bars
    return adjust_frame(traded, stored["actions"] if stored else (), mode)
