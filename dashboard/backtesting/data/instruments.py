"""What is known about an instrument beyond its code: name, lot, stamp duty, same-day resale, the class of its daily limit.

A fact wins over the rules of broker/market_rules.py, which know every board, and the funds the exchanges list, with their dates. So
only what is certain is stated here, and the rest is None: a guess ("fund", so 10 %) would hide what those lists know.

``facts(ticker)`` only reads: rules written here, the names the application already has, and the board lots of the Hong Kong stocks
that were asked for. ``refresh_hk_lot`` asks for one, in Tencent's quote; the repository calls it when it downloads bars of a Hong
Kong stock, and when a run may ask and no lot of the stock is kept (``lot_missing``). (HKEX's own list of all securities is not downloaded: its terms do not allow programs.)
"""
from __future__ import annotations

import json
import logging
import os
import re
import tempfile
import threading
import time
from dataclasses import replace
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Optional

from backtesting.contracts import InstrumentFacts
from backtesting.data import sources
from backtesting.data.symbols import ETF, INDEX, Symbol, SymbolError, benchmark_name, is_benchmark, resolve
from core.market.tencent_bars import plain_name
from core.provider_errors import log_failure

logger = logging.getLogger(__name__)

HK_LOTS_FILE = "hk_lots.json"
LOT_KEPT = timedelta(days=30)
RETRY_SECONDS = 3600.0
ASSUMED_HK_LOT = 100

# Shanghai's code segments (the exchange's guide No. 4, revision of 2026-08-31).
SAME_DAY_RESALE = re.compile(r"511|513|518|551|526|520[5-9]")          # bonds and money, cross-border, commodities
WIDE_FUNDS = re.compile(r"587[5-9]|588[0-2]|588[7-9]|589")             # funds of STAR stocks only: 20 % a day

_lock, _writing = threading.Lock(), threading.Lock()
_read: Dict[str, tuple] = {}             # file -> (its signature, its content)
_tried: Dict[tuple, float] = {}


def _directory(directory=None) -> Path:
    from backtesting.storage import backtest_dir
    return Path(directory) if directory is not None else backtest_dir()


def hk_lots(directory=None) -> Mapping[str, Any]:
    """{code: {"lot", "name", "as_of", "fetched_at"}} of the stocks that were asked for; {} without a readable file."""
    path = _directory(directory) / HK_LOTS_FILE
    try:
        about = path.stat()
    except OSError:
        return {}
    stamp = (about.st_mtime_ns, about.st_ino, about.st_size)       # two writes can have one time; each makes a new file
    with _lock:
        if _read.get(str(path), (None,))[0] == stamp:
            return _read[str(path)][1]
    try:
        content = {code: {"lot": int(row["lot"]), "name": str(row["name"]), "as_of": str(row["as_of"]), "fetched_at": str(row["fetched_at"])}
                   for code, row in json.loads(path.read_text(encoding="utf-8")).items()
                   if int(row["lot"]) > 0 and datetime.fromisoformat(row["fetched_at"])}
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        logger.warning("[instruments] %s cannot be read", path)
        return {}
    with _lock:
        _read[str(path)] = (stamp, content)
    return content


def lot_missing(ticker, directory=None) -> bool:
    """A Hong Kong stock whose board lot nobody has been told yet: its lot is assumed to be ASSUMED_HK_LOT until ``refresh_hk_lot`` got it."""
    try:
        sym = resolve(ticker)
    except SymbolError:
        return False
    return sym.market == "HK" and sym.kind != INDEX and sym.code not in hk_lots(directory)


def refresh_hk_lot(code: str, directory=None, now: Optional[datetime] = None) -> bool:
    """Ask for the board lot of ``code`` when none is kept or it is older than LOT_KEPT. False when it is still old: the old one
    stays, and it is asked for again after RETRY_SECONDS at the earliest."""
    now = now if now is not None else datetime.now().astimezone()
    now = now if now.tzinfo is not None else now.astimezone()
    kept, path = hk_lots(directory).get(code), _directory(directory) / HK_LOTS_FILE
    if kept is not None:
        fetched = datetime.fromisoformat(kept["fetched_at"])
        if timedelta(0) <= now - (fetched if fetched.tzinfo else fetched.astimezone()) < LOT_KEPT:
            return True
    with _lock:
        last = _tried.get((str(path), code))
        if last is not None and time.monotonic() - last < RETRY_SECONDS:
            return False
        _tried[(str(path), code)] = time.monotonic()
    try:
        found = sources.hk_lot(code)
    except Exception as exc:             # noqa: BLE001 (a lot of 100 is assumed then, and said)
        log_failure(logger, f"[instruments] the board lot of {code}", exc)
        return False
    if found is None:
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    with _writing:                       # two stocks downloaded at the same time both stay
        with _lock:
            _read.pop(str(path), None)
        content = {**hk_lots(directory), code: {**found._asdict(), "fetched_at": now.isoformat(timespec="seconds")}}
        handle, name = tempfile.mkstemp(dir=path.parent, prefix=HK_LOTS_FILE, suffix=".tmp")
        with os.fdopen(handle, "w", encoding="utf-8") as file:
            json.dump(content, file, ensure_ascii=False)
        os.replace(name, path)
        with _lock:
            _read.pop(str(path), None)
    with _lock:
        _tried.pop((str(path), code), None)
    return True


def tidy_name(name: Optional[str]) -> Optional[str]:
    """A name as people write it (tencent_bars.plain_name: 万科A of 万  科Ａ); None without one. Lists and stores filled earlier have both."""
    return plain_name(str(name)) or None if name else None


def _names(symbols: Iterable[Symbol]) -> Dict[str, str]:
    """The names the application's own lists have, all looked up at once; no request."""
    from core.market import names
    from core.market.closes import index_name
    out: Dict[str, str] = {}
    asked: Dict[str, List[str]] = {}
    for sym in symbols:
        if is_benchmark(sym):
            out[sym.ticker] = benchmark_name(sym.ticker)
        elif sym.kind == INDEX:
            name = index_name(sym.ticker)
            if name != sym.ticker:
                out[sym.ticker] = name
        else:
            asked[sym.ticker] = [sym.ticker] if sym.market != "US" else [f"{exchange}:{sym.code}" for exchange in ("NASDAQ", "NYSE", "AMEX")]
    found = names.listed([ticker for tickers in asked.values() for ticker in tickers])
    for ticker, tickers in asked.items():
        name = tidy_name(next((found[one] for one in tickers if found.get(one)), None))
        if name:
            out[ticker] = name
    return out


def names_of(symbols: Iterable[Symbol], known: Optional[Mapping[str, Mapping[str, Any]]] = None, directory=None) -> Dict[str, str]:
    """{ticker: name} of many instruments, each as ``facts`` has it. ``known``: {ticker: what the store learned from the data}."""
    symbols = list(symbols)
    out, lots = _names(symbols), hk_lots(directory)
    for sym in symbols:
        name = out.get(sym.ticker) or tidy_name((known or {}).get(sym.ticker, {}).get("name"))
        if not name and sym.market == "HK" and sym.kind != INDEX and sym.code in lots:
            name = tidy_name(lots[sym.code]["name"])
        if name:
            out[sym.ticker] = name
    return out


def facts(ticker, *, known: Optional[Mapping[str, Any]] = None, directory=None) -> InstrumentFacts:
    """What is known about ``ticker``. ``known``: what the store learned from the data (``listed``, ``limit_class``, a ``name`` for
    when the application has none); ``directory``: where the lots are kept. Never a request and never an error: what is not known
    is None."""
    try:
        sym = resolve(ticker)
    except SymbolError:
        return _of_the_demo(str(ticker))
    out = InstrumentFacts(name=_names([sym]).get(sym.ticker))
    if sym.kind == INDEX:
        return replace(out, limit_class="none")
    if sym.market == "US":
        out = replace(out, lot=1, same_day_resale=True, limit_class="none")
    elif sym.market == "HK":
        out = replace(out, same_day_resale=True, limit_class="none", lot=ASSUMED_HK_LOT, lot_source="assumed")
        row = hk_lots(directory).get(sym.code)
        if row:
            out = replace(out, name=out.name or tidy_name((known or {}).get("name") or row["name"]), lot=row["lot"], lot_source="exchange",
                          lot_as_of=row["as_of"])
    elif sym.kind == ETF:
        shanghai = sym.exchange == "SHA"         # Shenzhen has no such segments for its funds
        out = replace(out, lot=100, same_day_resale=True if shanghai and SAME_DAY_RESALE.match(sym.code) else None,
                      limit_class="fund20" if shanghai and WIDE_FUNDS.match(sym.code) else None)
    elif not sym.code.startswith(("688", "689")):        # STAR: at least 200 shares, then any number; that is not one lot
        out = replace(out, lot=100)
    learned = {name: tidy_name(value) if name == "name" else value for name, value in (known or {}).items()
               if name in ("listed", "limit_class") and value or name == "name" and value and not out.name}
    return replace(out, **learned) if learned else out


def _of_the_demo(ticker: str) -> InstrumentFacts:
    """An invented ticker of the demo (SHA:DEMO, HKG:DEMO, NASDAQ:DEMO): the rules of its market, nothing about itself."""
    exchange = ticker.split(":", 1)[0].upper()
    if exchange in ("SHA", "SHE"):
        return InstrumentFacts(lot=100)
    if exchange == "HKG":
        return InstrumentFacts(lot=ASSUMED_HK_LOT, lot_source="assumed", same_day_resale=True, limit_class="none")
    return InstrumentFacts(lot=1, same_day_resale=True, limit_class="none")


def forget() -> None:
    """Drop what is kept in memory (tests)."""
    with _lock:
        _read.clear()
        _tried.clear()
