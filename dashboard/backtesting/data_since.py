"""Whether the stored bars of a run are still those it was made with (``data_changed`` of a snapshot, of a row of the records, of a search).
Reads only what is stored, and downloads nothing."""
from __future__ import annotations

import json
import logging
import os
import threading
import time
from collections import OrderedDict
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence, Tuple

import pandas as pd

from backtesting import storage
from backtesting.contracts import MarketData
from backtesting.data.repository import BarsUnavailableError, Unchecked, market_sha256
from backtesting.data.symbols import resolve
from backtesting.reruns import DATA_HASH_VERSION
from backtesting.simulation import open_store, read

logger = logging.getLogger(__name__)

MOST_DAYS = 50
_PRICES = ("open", "high", "low", "close")
#: How long the list of records waits for what is not known yet; the rest is worked out beside it, and there the next time.
LONGEST = 0.4
KNOWN_MOST = 4000


def signature() -> Tuple:
    """Changes whenever something is written into the file of the bars."""
    out = []
    with storage.for_reading():
        file = open_store().db_path
    for path in (file, f"{file}-wal"):
        try:
            found = os.stat(path)
            out.append((found.st_mtime_ns, found.st_size))
        except OSError:
            out.append(None)
    return tuple(out)


def _market(ticker: str, adjust: str, start: str, end: str, warmup: int, now=None) -> Optional[MarketData]:
    """The stored bars and events a run would read today, with their fingerprint and without checks; None when nothing is stored."""
    with storage.for_reading():
        store = open_store()
    if getattr(store, "absent", False):
        return None
    return read(Unchecked(store=store, loader=object(), now=now), resolve(ticker), adjust, start, end, max(warmup, 1), download=False)


def _window(market: MarketData, start: str) -> str:
    """The fingerprint without the bars before ``start``."""
    first = pd.Timestamp(start)
    return market_sha256(market.raw[market.raw.index >= first], [action for action in market.actions if action.ex_date >= start],
                         market.sessions[market.sessions >= first], mode="real")


def bars_of(ticker: str, adjust: str, start: str, end: str, warmup: int, now=None) -> Optional[Dict[str, Any]]:
    """What tells later whether the stored bars and events of a period are still these (``still``); None when they cannot be read. ``end``: a day
    that has its bar, so that later days change nothing."""
    try:
        market = _market(ticker, adjust, start, end, warmup, now)
    except Exception:
        logger.info("[Backtest] the stored bars of %s have no fingerprint", ticker, exc_info=True)
        return None
    if market is None or market.coverage is None or not market.coverage.sha256:
        return None
    return {"adjust": adjust, "start": start, "end": end, "warmup": warmup, "sha256": market.coverage.sha256, "version": DATA_HASH_VERSION,
            "warmup_rows": market.coverage.warmup_rows, "window": _window(market, start)}


def still(ticker: str, was: Optional[Mapping[str, Any]], now=None) -> bool:
    """Whether the bars ``was`` speaks of are stored unchanged; also True when nobody can tell. When fewer bars lie before the period than at
    that time (it was deleted, and downloaded for a shorter average), the period itself is compared."""
    if not was or not was.get("sha256") or was.get("version") != DATA_HASH_VERSION:
        return True
    found = bars_of(ticker, was["adjust"], was["start"], was["end"], was["warmup"], now)
    if found is None or found["sha256"] == was["sha256"]:
        return True
    return bool(was.get("window")) and found["warmup_rows"] != was["warmup_rows"] and found["window"] == was["window"]


def _made_with(manifest: Mapping[str, Any]) -> Optional[Tuple[Mapping[str, Any], Mapping[str, Any]]]:
    """(the settings of a run, the coverage of its bars) when its bars can be compared with today's."""
    spec, coverage = manifest.get("spec") or {}, next(iter(manifest.get("coverage") or []), {})
    if manifest.get("demo") or manifest.get("data_hash_version") != DATA_HASH_VERSION or not coverage.get("sha256") or not spec.get("period"):
        return None
    return spec, coverage


def _now_stored(spec: Mapping[str, Any], now=None) -> Optional[MarketData]:
    period = spec["period"]
    try:
        market = _market(spec["ticker"], spec["adjust"], period["start"], period["end"], spec["warmup"], now)
    except BarsUnavailableError:
        return None
    except Exception:
        logger.exception("[Backtest] the stored bars of %s could not be compared", spec.get("ticker"))
        return None
    return market if market is not None and market.coverage is not None else None


def changed(result: Mapping[str, Any], now=None) -> Optional[Dict[str, Any]]:
    """{days, dates} when the stored bars or events of the run's period are others now; None: they are the same, or nobody can tell."""
    made = _made_with(result.get("manifest") or {}) if result.get("era") == "current" else None
    if made is None:
        return None
    market = _now_stored(made[0], now)
    if market is None or market.coverage.sha256 == made[1]["sha256"]:
        return None
    dates = _other_days(result["series"], market)
    if not dates and market.coverage.warmup_rows != made[1].get("warmup_rows"):
        return None                              # only the days before the period are fewer or more than then
    return {"days": len(dates) or None, "dates": dates[:MOST_DAYS]}


def _other_days(series: Mapping[str, Any], market: MarketData) -> List[str]:
    """The days of the run whose bar, dividend or split is another one now. Days before its period that are not stored any more say nothing."""
    index = pd.DatetimeIndex(series["dates"])
    bars = market.raw.reindex(index)
    other = pd.Series(False, index=index)
    for name in _PRICES:
        was, now = pd.Series(series[name], index=index, dtype=float), bars[name].astype(float).round(4)
        other |= ~((was - now).abs() < 1e-6) & ~(was.isna() & now.isna())
    was, now = pd.Series(series["factor"], index=index, dtype=float), market.factors.reindex(index).ffill().astype(float)
    steps = (was / was.shift(1)) / (now / now.shift(1))
    other |= (steps - 1).abs() > 2e-6
    known = index >= market.raw.index[0]
    known[max(series["window"] - 1, 0):] = True
    return [day.strftime("%Y-%m-%d") for day in index[other.to_numpy() & known]]


# ------------------------------------------------------------------ #
#  Many runs: the list of records
# ------------------------------------------------------------------ #

_lock = threading.Lock()
_known: "OrderedDict[tuple, Optional[bool]]" = OrderedDict()       # (run, state of its stored bars) -> whether they are others now
_worker: Optional[threading.Thread] = None


def _states(tickers: Sequence[str]) -> Dict[str, tuple]:
    """{ticker: what changes whenever its bars or events are written}; {} when nothing is stored."""
    with storage.for_reading():
        store = open_store()
    if getattr(store, "absent", False):
        return {}
    return store.stamps({ticker: resolve(ticker).store_keys for ticker in tickers})


def of_records(manifests: Mapping[str, str], result_of: Callable[[str], Optional[Mapping[str, Any]]], now=None) -> Dict[str, Optional[bool]]:
    """{run id: whether the stored bars or events of its period are others now}; None: nobody can tell, or it is not worked out yet.
    ``manifests``: {run id: its manifest as JSON}; ``result_of`` opens a whole record, which is needed for few of them."""
    made: Dict[str, Tuple[Mapping[str, Any], Mapping[str, Any]]] = {}
    for run_id, text in manifests.items():
        try:
            found = _made_with(json.loads(text or "{}"))
            if found is not None and resolve(found[0]["ticker"]):
                made[run_id] = found
        except (ValueError, KeyError, TypeError, AttributeError):
            continue
    out: Dict[str, Optional[bool]] = dict.fromkeys(manifests)
    if not made:
        return out
    try:
        states = _states(sorted({spec["ticker"] for spec, _ in made.values()}))
    except Exception:
        logger.warning("[Backtest] the stored bars could not be looked at", exc_info=True)
        return out
    open_ = []
    with _lock:
        for run_id, (spec, coverage) in made.items():
            state = states.get(spec["ticker"])
            if state is None:                    # nothing of it is stored any more
                continue
            if (run_id, state) in _known:
                _known.move_to_end((run_id, state))
                out[run_id] = _known[(run_id, state)]
            else:
                open_.append((run_id, state, spec, coverage))
    until, worked = time.monotonic() + LONGEST, {}
    for at, row in enumerate(open_):
        if time.monotonic() > until:
            _go_on(open_[at:], result_of, now)
            break
        out[row[0]] = _look(row, result_of, now, worked)
    return out


def _look(row: tuple, result_of: Callable[[str], Optional[Mapping[str, Any]]], now, worked: Dict[tuple, Optional[MarketData]]) -> Optional[bool]:
    run_id, state, spec, coverage = row
    period = spec["period"]
    key = (spec["ticker"], spec["adjust"], period["start"], period["end"], spec["warmup"])
    if key not in worked:
        market = _now_stored(spec, now)
        worked[key] = None if market is None else (market.coverage.sha256, market.coverage.warmup_rows)
    found = worked[key]
    if found is None:
        answer: Optional[bool] = None
    elif found[0] == coverage["sha256"]:
        answer = False
    elif found[1] == coverage.get("warmup_rows"):
        answer = True
    else:                                        # other bars before the period: the days themselves are compared
        try:
            result = result_of(run_id)
            answer = changed(result, now) is not None if result else None
        except Exception:
            logger.warning("[Backtest] run %s could not be compared", run_id, exc_info=True)
            answer = None
    with _lock:
        _known[(run_id, state)] = answer
        while len(_known) > KNOWN_MOST:
            _known.popitem(last=False)
    return answer


def _go_on(rows: List[tuple], result_of: Callable[[str], Optional[Mapping[str, Any]]], now) -> None:
    """The rest of a long list in a thread of its own, one at a time."""
    global _worker

    def work() -> None:
        worked: Dict[tuple, Any] = {}
        for row in rows:
            _look(row, result_of, now, worked)
    with _lock:
        if _worker is None or not _worker.is_alive():
            _worker = threading.Thread(target=work, daemon=True, name="backtest-since")
            _worker.start()
