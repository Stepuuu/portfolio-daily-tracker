"""The name shown for a security whose ledger record has none.

The ledger keeps the ticker as the name when a trade was booked without one, and a confirmed event is
never rewritten. The places that show holdings therefore fill the name in when they show it:

* ``listed(tickers)`` reads what is stored here: remembered choices and the cached exchange lists
  (``core.market.search``). No network, and it never writes.
* ``look_up(tickers)`` asks Tencent's quotes for the rest, for the Feishu card, whose new products are
  not in a list yet (Hong Kong, New York, a listing of today). One short request; what it finds is kept
  for the life of the process, and a failure is not repeated for ``RETRY_SECONDS``.

A name found here is for display. It must not enter what a day's report is compared by
(``portfolio_snapshot._fingerprint``, ``holdings_digest``): a name that is found one time and not the next
would make the same holdings look changed. ``TRACKER_NAME_LOOKUP=0`` turns the request off (tests).
"""
from __future__ import annotations

import logging
import os
import re
import threading
import time
from types import MappingProxyType
from typing import Dict, Iterable, Mapping, Optional

from core import desk_store
from core.isolated_call import IsolatedCalls

logger = logging.getLogger(__name__)

READ_SECONDS = 0.5
REQUEST_SECONDS = 1.0     # each connect and each read
TOTAL_SECONDS = 1.5       # the whole request, name resolution and a slow answer included
RETRY_SECONDS = 60.0
MAX_NAME = 80
# What an exchange puts before a name for a day or a few: a new listing (N, C), ex-dividend and ex-rights days.
TEMPORARY = re.compile(r'(?:N|C|XD|XR|DR)[\u4e00-\u9fff]')

_lock = threading.Lock()
_found: Dict[str, str] = {}
_tried: Dict[str, float] = {}
_requests = IsolatedCalls('security-names', max_threads=1, write_off_after=60.0, max_written_off=3)


def recorded(position: Mapping, ticker: Optional[str] = None) -> str:
    """The position's own name, or ``''`` when it has none (the ledger then holds the ticker)."""
    name, code = position.get('name'), str(ticker or position.get('ticker') or '')
    name = name.strip() if isinstance(name, str) else ''
    return '' if name.upper() == code.upper() else name


def lasting(name: Optional[str], ticker: str) -> str:
    """``name`` when it may be recorded with a trade, else ``''``: a booked name is never rewritten, so the
    mark a mainland exchange puts before a name for some days, or a text too long to be a name, is not kept."""
    name = (name or '').strip()
    if len(name) > MAX_NAME or (ticker.startswith(('SHA:', 'SHE:')) and TEMPORARY.match(name)):
        return ''
    return name


def _right_exchange(ticker: str) -> bool:
    """False for a mainland code written with the other exchange: its name would be another company's."""
    from core.market.search import classify_a_share
    exchange, code = ticker.split(':', 1)
    if exchange not in ('SHA', 'SHE') or not re.fullmatch(r'\d{6}', code):
        return True
    return classify_a_share(code).ticker in (None, ticker)


def listed(tickers: Iterable[str]) -> Dict[str, str]:
    """``{ticker: name}`` for the tickers the local store knows. Never raises, writes or uses the network."""
    wanted = sorted({ticker for ticker in tickers if isinstance(ticker, str) and ':' in ticker})
    if not wanted:
        return {}
    from core.importers import aliases
    from core.market.search import get_symbol_index, identity_key
    result: Dict[str, str] = {}
    try:
        with desk_store.read_deadline(READ_SECONDS):
            chosen = {identity_key(row['ticker']): row['name'] for row in aliases.entries() if row.get('name')}
            codes = {ticker: ticker.split(':', 1)[1] for ticker in wanted
                     if ticker.startswith(('SHA:', 'SHE:')) and _right_exchange(ticker)}
            names = get_symbol_index().names(codes.values())
    except Exception as exc:   # a locked or damaged store: the ticker is shown instead
        logger.warning('the stored names could not be read: %s', type(exc).__name__)
        return {}
    for ticker in wanted:
        name = chosen.get(identity_key(ticker)) or names.get(codes.get(ticker, ''))
        if name:
            result[ticker] = name
    return result


def _requests_allowed() -> bool:
    return (os.environ.get('TRACKER_NAME_LOOKUP', '').strip() != '0'
            and os.environ.get('TRACKER_DEMO_MODE') != '1'
            and os.environ.get('TRACKER_QUOTE_SOURCE', '').strip().lower() != 'fake')


def look_up(tickers: Iterable[str], source=None) -> Dict[str, str]:
    """``listed`` names, then Tencent's for the rest. Never raises."""
    wanted = {ticker for ticker in tickers if isinstance(ticker, str) and ':' in ticker and _right_exchange(ticker)}
    result = listed(wanted)
    with _lock:
        result.update({ticker: _found[ticker] for ticker in wanted - set(result) if ticker in _found})
        now = time.monotonic()
        rest = [ticker for ticker in sorted(wanted - set(result))
                if ticker not in _tried or now - _tried[ticker] >= RETRY_SECONDS]
        _tried.update({ticker: now for ticker in rest})
    if not rest or (source is None and not _requests_allowed()):
        return result
    try:
        if source is None:
            if any(ticker.startswith(('SHA:', 'SHE:')) for ticker in rest):
                from core.market.search import get_symbol_index
                get_symbol_index().ensure_fresh()   # in the background, for the next time
            from core.market.sources_tencent import TencentSource
            source = TencentSource(timeout=REQUEST_SECONDS,
                                   use_env_proxy=os.environ.get('TRACKER_TENCENT_PROXY') == '1')
        quotes = _requests.call(lambda: source.fetch(rest), TOTAL_SECONDS)
    except Exception as exc:
        logger.warning('names could not be looked up: %s', type(exc).__name__)
        return result
    found = {}
    for ticker in rest:
        quote = quotes.get(ticker)
        name = (getattr(quote, 'name', None) or '').strip()
        if name and len(name) <= MAX_NAME and name.upper() != ticker.upper():
            found[ticker] = name
    with _lock:
        _found.update(found)
    return {**result, **found}


def forget() -> None:
    """Drop what this process looked up (tests)."""
    with _lock:
        _found.clear()
        _tried.clear()


def name_accounts(*states: Optional[Mapping]) -> None:
    """Fill the names missing in ledger states (``{'accounts': {name: {'positions': {ticker: …}}}}``) in place.

    For the copy a response is made from; the stored events are not touched."""
    missing: Dict[str, list] = {}
    for state in states:
        for account in ((state or {}).get('accounts') or {}).values():
            for ticker, position in (account.get('positions') or {}).items():
                if not recorded(position, ticker):
                    missing.setdefault(ticker, []).append(position)
    _fill(missing)


def name_groups(groups: Optional[Mapping]) -> None:
    """The same for the snapshot's shape: ``{group: {'positions': [{'ticker', 'name', …}]}}``."""
    missing: Dict[str, list] = {}
    for group in (groups or {}).values():
        for position in (group.get('positions') or []) if isinstance(group, Mapping) else []:
            if isinstance(position, dict) and isinstance(position.get('ticker'), str) and not recorded(position):
                missing.setdefault(position['ticker'], []).append(position)
    _fill(missing)


def name_rows(rows: Iterable[dict], known: Mapping[str, Optional[str]] = MappingProxyType({})) -> None:
    """The same for the rows of an answer, each with a ``ticker`` and a ``name``. ``known``: names the caller has at hand
    anyway (its quotes'), for what is not stored here. A row nobody has a name for keeps what it says."""
    missing: Dict[str, list] = {}
    for row in rows:
        if isinstance(row.get('ticker'), str) and not recorded(row):
            missing.setdefault(row['ticker'], []).append(row)
    _fill(missing, known)


def _fill(missing: Mapping[str, list], known: Mapping[str, Optional[str]] = MappingProxyType({})) -> None:
    if missing:
        found = listed(missing)
        for ticker, positions in missing.items():
            name = found.get(ticker) or lasting(known.get(ticker), ticker)
            if name and name.upper() != ticker.upper():
                for position in positions:
                    position['name'] = name
