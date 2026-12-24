"""Daily bars of the mainland's indices from Tencent (``web.ifzq.gtimg.cn``): who answers when Eastmoney does not.

A plain JSON answer, read here with the standard library. The source before it was Sina's, which sends its bars as a
program: akshare runs it in V8 (``py_mini_racer``), and a fault in there ends the whole process, the booking and the alerts
included (``core.js_engine_guard``). Do not go back to it.

``GET /appstock/app/newfqkline/get?param=sh000300,day,<from>,<to>,<count>,`` answers, oldest first::

    {"code": 0, "msg": "", "data": {"sh000300": {"day": [
        ["2026-12-23", "3948.95", "3929.45", "3964.73", "3915.95", "144927674.00", {}, "0.44", "36602343.95", ...], ...]}}}

Observed on 2026-12-24 for the eight mainland indices of ``instruments.INDICES``, over their whole history:

* The order is date, open, **close**, high, low, volume, (nothing), turnover in percent, amount.
* ``count`` is at most 2000 (2001 is ``"param error"``). The rows are the last ``count`` ones up to ``to``: ``from`` does not
  cut them. A longer span is read page by page, each ending the day before the last one's first row.
* The volume is in lots of 100 shares (手) and the amount in units of 10,000 yuan. For the CSI 300 a unit of volume is 2,526
  yuan (1,376 to 7,951 for the eight), which can only be the price of a lot; Eastmoney's index volume has the same unit.
  ``index_bars`` returns shares and yuan.
* ``fqkline/get`` on the same host has the same bars without the amount, but its lows of 2015-03-27 equal the highs, for every
  index, and some highs of 2010 lie a rounding below the open. Here no bar contradicts itself.

Reached as Tencent's quotes are (``sources_tencent``): directly, or through the environment's proxy with
``TRACKER_TENCENT_PROXY=1``.
"""
from __future__ import annotations

import json
import math
import os
from datetime import date, timedelta
from typing import List, Optional, Tuple

import httpx

from .http import open_client
from .tencent import HEADERS

KLINE_URL = 'https://web.ifzq.gtimg.cn/appstock/app/newfqkline/get'
ROWS = 2000                              # the most one request may ask for
PAGES = 30                               # more than the oldest index needs, even if the limit fell to 640 rows
MAX_BYTES = 4 * 1024 * 1024              # 2000 rows are about 0.25 MB
TIMEOUT = httpx.Timeout(4.0, connect=2.0)
LOT, AMOUNT_UNIT = 100, 10_000

Bar = Tuple[str, float, float, float, float, float, Optional[float]]     # day, open, high, low, close, shares, yuan


def symbol_of(code: str) -> str:
    """Tencent's symbol of a mainland index: ``000300`` -> ``sh000300``, ``399006`` -> ``sz399006``."""
    return ('sz' if code.startswith('399') else 'sh') + code


def index_bars(code: str, start: str, end: str, *, transport: Optional[httpx.BaseTransport] = None) -> List[Bar]:
    """The bars of ``[start, end]`` (``YYYY-MM-DD``), oldest first; ``[]`` when there are none. ``ValueError`` for an answer
    that cannot be used, ``httpx.HTTPError`` when there is none."""
    symbol, first, until = symbol_of(code), date.fromisoformat(start), date.fromisoformat(end)
    if first > until:
        return []
    bars: List[Bar] = []
    with open_client(timeout=TIMEOUT, headers=HEADERS, transport=transport,
                     use_env_proxy=os.environ.get('TRACKER_TENCENT_PROXY') == '1') as client:
        for _ in range(PAGES):
            # There are fewer sessions than weekdays: a short span is a short answer.
            count = min(ROWS, (until - first).days * 5 // 7 + 10)
            page = _page(client, symbol, first, until, count)
            bars[:0] = [bar for bar in page if bar[0] >= start]
            # Not "fewer rows than asked for": a limit that was lowered would then cut the beginning off unseen.
            if not page or page[0][0] <= start:
                return bars
            until = date.fromisoformat(page[0][0]) - timedelta(days=1)
            if until < first:
                return bars
    raise ValueError('the bars do not end')


def _page(client: httpx.Client, symbol: str, first: date, until: date, count: int) -> List[Bar]:
    content = bytearray()
    with client.stream('GET', KLINE_URL, params={'param': f'{symbol},day,{first},{until},{count},'}) as response:
        response.raise_for_status()
        for part in response.iter_bytes():
            content += part
            if len(content) > MAX_BYTES:
                raise ValueError('the answer is too long')
    answer = json.loads(content)
    data = answer.get('data') if isinstance(answer, dict) else None
    rows = data[symbol].get('day') if isinstance(data, dict) and isinstance(data.get(symbol), dict) else None
    if not isinstance(rows, list):
        raise ValueError('no bars in the answer')
    try:
        bars = [_bar(row) for row in rows]
    except TypeError:
        raise ValueError('a bar is incomplete') from None
    days = [bar[0] for bar in bars]
    if any(later <= day for day, later in zip(days, days[1:])) or days and days[-1] > until.isoformat():
        raise ValueError('the bars are not in order')
    return bars


def _bar(row) -> Bar:
    """One row, checked: nothing is repaired, an answer with a bar that cannot be is not used at all."""
    if not isinstance(row, list) or len(row) < 6:
        raise ValueError('a bar is incomplete')
    day = date.fromisoformat(row[0]).isoformat()
    opened, close, high, low, volume = (float(value) for value in row[1:6])
    if not all(map(math.isfinite, (opened, close, high, low, volume))) or volume < 0:
        raise ValueError(f'the bar of {day} is not a number')
    if not 0 < low <= min(opened, close) <= max(opened, close) <= high:
        raise ValueError(f'the bar of {day} contradicts itself')
    try:
        amount = float(row[8]) * AMOUNT_UNIT
    except (IndexError, TypeError, ValueError):
        amount = None
    return day, opened, high, low, close, volume * LOT, amount if amount is not None and math.isfinite(amount) and amount >= 0 else None
