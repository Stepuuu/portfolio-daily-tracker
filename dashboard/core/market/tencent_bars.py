"""Daily bars from Tencent (``web.ifzq.gtimg.cn``): traded prices of mainland stocks and funds, Hong Kong and US stocks, with the
text of what was paid out on each ex-date, and the mainland's indices, for which it answers when Eastmoney does not.

A plain JSON answer, read here with the standard library. The source before it was Sina's, which sends its bars as a
program: akshare runs it in V8 (``py_mini_racer``), and a fault in there ends the whole process, the booking and the alerts
included (``core.js_engine_guard``). Do not go back to it.

``GET /appstock/app/newfqkline/get?param=sh600519,day,<from>,<to>,<count>,<""|qfq>`` answers, oldest first::

    {"code": 0, "msg": "", "data": {"sh600519": {"day": [
        ["2026-12-18", "1466.00", "1448.00", "1470.00", "1441.10", "35122.00",
         {"cqr": "2026-12-18", "djr": "2026-12-17", "FHcontent": "10派256元"}, "0.28", "510022.41", ...], ...]}}}

``proxy.finance.qq.com/ifzqgtimg`` gives the same answers and is asked when the first address does not.

Observed on 2026-12-24 to 26 for the eight mainland indices of ``instruments.INDICES`` and about 60 stocks and funds, over their
whole history:

* The order is date, open, **close**, high, low, volume, (event), turnover in percent, amount. An amount or a turnover of 0
  means that it is not known (US before 2022-05-26; the turnover of Hong Kong and US stocks always).
* ``count`` is at most 2000 for raw bars and 640 for ``qfq``; more is ``"param error"``: code 0 and a list instead of an object.
  The rows are the last ``count`` ones up to ``to``: ``from`` does not cut them. A longer span is read page by page, each
  ending the day before the last one's first row. The page before the listing is ``"day": []``; an unknown code gives the same.
* The volume is in lots of 100 for mainland stocks, funds and indices, but in shares for the codes 688 and 689, Hong Kong and
  the US. The amount is in units of 10,000 for the mainland and Hong Kong, in dollars for the US.
* Asked for ``qfq`` it answers under ``qfqday``; for Hong Kong, the US and money-market funds raw prices come under ``day``
  instead, without an error. Its qfq prices subtract the dividends: they are good for finding events, never for a return.
* A US code needs its exchange: ``usAAPL.OQ``, ``usGE.N``, ``usSPY.AM``. ``usAAPL`` answers one bar of 2011 and no error, but
  names the right code beside it (``us_symbol``).
* Hong Kong rows with volume 0 are days without a trade: halts, and the storms of 2023-07-17, 2023-09-01 and 2023-09-08, when
  the exchange was closed.
* US rows before 2018 have holes and a few bars that contradict themselves.
* ``fqkline/get`` on the same host has the same bars without the amount, but its lows of 2015-03-27 equal the highs, for every
  index, and some highs of 2010 lie a rounding below the open. Here no bar of an index contradicts itself.

Reached as Tencent's quotes are (``sources_tencent``): directly, or through the environment's proxy with
``TRACKER_TENCENT_PROXY=1``.
"""
from __future__ import annotations

import json
import logging
import math
import os
import re
import threading
import unicodedata
from datetime import date, timedelta
from typing import Dict, List, NamedTuple, Optional, Tuple
from urllib.parse import urlsplit

import httpx

from . import polite
from .http import open_client

logger = logging.getLogger(__name__)

KLINE_URL = 'https://web.ifzq.gtimg.cn/appstock/app/newfqkline/get'
SECOND_URL = 'https://proxy.finance.qq.com/ifzqgtimg/appstock/app/newfqkline/get'      # the same answers from another host
ROWS = 2000                              # the most one request may ask for
QFQ_ROWS = 640
PAGES = 30                               # more than the oldest index needs, even if the limit fell to 640 rows
MAX_BYTES = 4 * 1024 * 1024              # 2000 rows are about 0.25 MB
TIMEOUT = httpx.Timeout(4.0, connect=2.0)
LOT, AMOUNT_UNIT = 100, 10_000

Bar = Tuple[str, float, float, float, float, float, Optional[float]]     # day, open, high, low, close, shares, yuan


class Row(NamedTuple):
    """One bar in shares and whole currency units. ``amount`` and ``turnover`` (percent) are None when not known."""
    day: str
    open: float
    high: float
    low: float
    close: float
    volume: float
    amount: Optional[float]
    turnover: Optional[float]
    event: Dict[str, str]                # what was paid out or changed on an ex-date, as Tencent words it; {} on other days


class History(NamedTuple):
    rows: List[Row]                      # oldest first, inside the days asked for
    whole: bool                          # nothing exists before the first row: it is the first day of trading
    skipped: Tuple[str, ...]             # days whose row contradicted itself (only with ``lenient``)
    name: str = ''                       # what Tencent calls the instrument, '' when it does not say


def symbol_of(code: str) -> str:
    """Tencent's symbol of a mainland index: ``000300`` -> ``sh000300``, ``399006`` -> ``sz399006``."""
    return ('sz' if code.startswith('399') else 'sh') + code


def index_bars(code: str, start: str, end: str, *, transport: Optional[httpx.BaseTransport] = None) -> List[Bar]:
    """The bars of ``[start, end]`` (``YYYY-MM-DD``), oldest first; ``[]`` when there are none. ``ValueError`` for an answer
    that cannot be used, ``httpx.HTTPError`` when there is none."""
    history = daily_rows(symbol_of(code), start, end, lot=LOT, unit=AMOUNT_UNIT, transport=transport)
    return [(*row[:6], row.amount) for row in history.rows]


def daily_rows(symbol: str, start: str, end: str, *, adjust: str = '', lot: int = 1, unit: int = 1, lenient: bool = False,
               widen: bool = False, transport: Optional[httpx.BaseTransport] = None) -> History:
    """The rows of ``[start, end]`` of a Tencent symbol (``sh600519``, ``hk00700``, ``usAAPL.OQ``).

    ``lot``: shares in one unit of volume; ``unit``: money in one unit of amount. ``adjust='qfq'`` asks for Tencent's adjusted
    prices. ``lenient`` leaves out a row that contradicts itself or comes twice; otherwise it spoils the answer (``ValueError``).
    ``widen``: a bar whose high and low do not hold its open and close is made to hold them (for an index, which nobody trades).
    ``ValueError`` for an answer that cannot be used, ``httpx.HTTPError`` when there is none."""
    first, until = date.fromisoformat(start), date.fromisoformat(end)
    if first > until:
        return History([], False, ())
    most, rows, skipped, name = QFQ_ROWS if adjust else ROWS, [], [], ''
    with open_client(timeout=TIMEOUT, headers=polite.HEADERS, transport=transport,
                     use_env_proxy=os.environ.get('TRACKER_TENCENT_PROXY') == '1') as client:
        for _ in range(PAGES):
            # There are fewer sessions than weekdays: a short span is a short answer.
            count = min(most, (until - first).days * 5 // 7 + 10)
            table, called = _table(client, symbol, first, until, count, adjust)
            name = name or called
            days = _days(table, until, lenient)
            page = [_row(row, lot, unit, lenient, widen) for row in table]
            skipped += [day for day, row in zip(days, page) if row is None and day >= start]
            rows[:0] = [row for row in page if row is not None and row.day >= start]
            # Not "fewer rows than asked for": a limit that was lowered would then cut the beginning off unseen.
            until = date.fromisoformat(days[0]) - timedelta(days=1) if days else until
            if not days or days[0] <= start or until < first:
                return History(_once(rows) if lenient else rows, not days, tuple(sorted(skipped)), name)
    raise ValueError('the bars do not end')


def _once(rows: List[Row]) -> List[Row]:
    """A day that comes twice counts once, as it was given last."""
    return [row for row, later in zip(rows, rows[1:] + [None]) if later is None or later.day != row.day]


def _read(client: httpx.Client, param: str, addresses: Tuple[str, ...] = (KLINE_URL, SECOND_URL)) -> dict:
    """``data`` of the answer, from the first of the addresses that gives one. A refusal (``polite.REFUSALS``) ends it."""
    failure: Optional[Exception] = None
    for url in addresses:
        content = bytearray()
        try:
            with polite.turn(urlsplit(url).netloc), client.stream('GET', url, params={'param': param}) as response:
                response.raise_for_status()
                for part in response.iter_bytes():
                    content += part
                    if len(content) > MAX_BYTES:
                        raise ValueError('the answer is too long')
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code in polite.REFUSALS:
                raise
            failure = failure or exc
            continue
        except httpx.HTTPError as exc:
            failure = failure or exc
            continue
        answer = json.loads(content)
        data = answer.get('data') if isinstance(answer, dict) else None
        if not isinstance(data, dict):           # "param error" is code 0 and a list
            raise ValueError('no bars in the answer')
        return data
    raise failure


def _table(client: httpx.Client, symbol: str, first: date, until: date, count: int, adjust: str) -> Tuple[list, str]:
    """(the rows of one page, what the instrument is called)."""
    param = f'{symbol},day,{first},{until},{count},{adjust}'
    data = _read(client, param)
    rows, name = _rows_of(data, symbol, adjust), _name_of(data, symbol)
    if rows:
        return rows, name
    # Nothing before this day: the beginning of the listing. One wrong empty answer would cut years off without a word, so the
    # other address is asked too.
    try:
        return _rows_of(_read(client, param, (SECOND_URL,)), symbol, adjust), name
    except httpx.HTTPError:
        return rows, name


def _name_of(data: dict, symbol: str) -> str:
    try:
        name = data[symbol]['qt'][symbol][1]
    except (KeyError, IndexError, TypeError):
        return ''
    return plain_name(name) if isinstance(name, str) else ''


def plain_name(name: str) -> str:
    """``万  科Ａ`` as people write it: 万科A. The exchanges pad short names to a fixed width and use wide letters; blanks between Latin
    words stay."""
    text = re.sub(r'\s+', ' ', unicodedata.normalize('NFKC', name)).strip()
    return re.sub(r'(?<=[\u3400-\u9fff]) | (?=[\u3400-\u9fff])', '', text)


def _rows_of(data: dict, symbol: str, adjust: str) -> list:
    found = data.get(symbol)
    if not isinstance(found, dict):
        raise ValueError('no bars in the answer')
    rows = found.get(f'{adjust}day')
    if rows is None and adjust and isinstance(found.get('day'), list):
        if found['day']:
            raise ValueError(f'{symbol} has no {adjust} prices')      # raw ones came instead, without a word
        return []
    if not isinstance(rows, list):
        raise ValueError('no bars in the answer')
    return rows


def _days(rows: list, until: date, lenient: bool) -> List[str]:
    try:
        days = [date.fromisoformat(row[0]).isoformat() for row in rows]
    except (TypeError, IndexError):
        raise ValueError('a bar is incomplete') from None
    pairs = list(zip(days, days[1:]))
    if any(later < day if lenient else later <= day for day, later in pairs) or days and days[-1] > until.isoformat():
        raise ValueError('the bars are not in order')
    return days


def _row(row, lot: int, unit: int, lenient: bool, widen: bool = False) -> Optional[Row]:
    """One row, checked: nothing is repaired, an answer with a bar that cannot be is not used at all. None: left out."""
    if not isinstance(row, list) or len(row) < 6:
        raise ValueError('a bar is incomplete')
    try:
        day = date.fromisoformat(row[0]).isoformat()
        opened, close, high, low, volume = (float(value) for value in row[1:6])
    except TypeError:
        raise ValueError('a bar is incomplete') from None
    if widen:
        high, low = max(opened, close, high), min(opened, close, low)
    wrong = None
    if not all(map(math.isfinite, (opened, close, high, low, volume))) or volume < 0:
        wrong = f'the bar of {day} is not a number'
    elif not 0 < low <= min(opened, close) <= max(opened, close) <= high:
        wrong = f'the bar of {day} contradicts itself'
    if wrong:
        if not lenient:
            raise ValueError(wrong)
        logger.info('[Tencent] left out: %s', wrong)
        return None
    event = row[6] if len(row) > 6 and isinstance(row[6], dict) else {}
    return Row(day, opened, high, low, close, volume * lot, _known(row, 8, unit), _known(row, 7, 1), event)


def _known(row: list, at: int, unit: int) -> Optional[float]:
    """The number at ``at``; None when it is missing or 0, which is how Tencent writes "not known"."""
    try:
        value = float(row[at]) * unit
    except (IndexError, TypeError, ValueError):
        return None
    return value if math.isfinite(value) and value > 0 else None


_US_NAME = re.compile(r'([A-Z][A-Z0-9.]*)\.([A-Z]{1,3})')
_us_symbols: Dict[str, str] = {}
_us_lock = threading.Lock()


def us_symbol(code: str, *, transport: Optional[httpx.BaseTransport] = None) -> str:
    """Tencent's symbol of a US stock with its exchange: ``AAPL`` -> ``usAAPL.OQ``, ``BRK.B`` -> ``usBRK.B.N``. Asked once per
    code and process. ``ValueError`` when Tencent does not know the code."""
    with _us_lock:
        if code in _us_symbols:
            return _us_symbols[code]
    plain = f'us{code}'
    with open_client(timeout=TIMEOUT, headers=polite.HEADERS, transport=transport,
                     use_env_proxy=os.environ.get('TRACKER_TENCENT_PROXY') == '1') as client:
        data = _read(client, f'{plain},day,,,1,')
    try:
        name = str(data[plain]['qt'][plain][2]).strip()
    except (KeyError, IndexError, TypeError):
        name = ''
    match = _US_NAME.fullmatch(name)
    if match is None or match[1] != code:
        raise ValueError(f'Tencent does not know {code}')
    with _us_lock:
        _us_symbols[code] = f'us{name}'
    return f'us{name}'


def forget() -> None:
    """Drop the exchanges of US codes kept in memory (tests)."""
    with _us_lock:
        _us_symbols.clear()
