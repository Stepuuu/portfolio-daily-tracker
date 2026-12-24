"""Code-and-name lists of mainland listings, read from the exchanges' and Sina's public pages.

The name index (``core.market.search.SymbolIndex``) asks these first and akshare second: akshare's
stock list fails as a whole when one of its three exchange sites does (seen in December 2026), and its
ETF list pages through Eastmoney, whose rate limit the quotes and the backtest share.

* stocks: the 上交所 main board and 科创板 lists and the 深交所 list. Both exchanges must answer;
  half a list is an error. 北交所 is left out (the ledger cannot hold it).
* ETFs: Sina's list of both exchanges, one request.

Each request is tried over the direct route and, when the environment names a proxy, through it: which
of the two reaches a site differs between hosts and between sites.
"""
from __future__ import annotations

import io
import json
import logging
import urllib.request
from typing import Callable, List, Optional, Sequence, Tuple

import httpx

from core.provider_errors import log_failure
from core.texts import msg

from .http import ProxyUnavailable, open_client

logger = logging.getLogger(__name__)

AGENT = {'User-Agent': 'Mozilla/5.0'}
TIMEOUT = httpx.Timeout(20.0, connect=6.0)
SSE_URL = 'https://query.sse.com.cn/sseQuery/commonQuery.do'
SZSE_URL = 'https://www.szse.cn/api/report/ShowReport'
SINA_URL = ('https://vip.stock.finance.sina.com.cn/quotes_service/api/jsonp.php/IO/'
            'Market_Center.getHQNodeDataSimple')
# 上交所: 1 is the main board's A shares, 8 the 科创板.
SSE_BOARDS = {'1': 'sse', '8': 'sse_star'}
# Fewer than this from one exchange is a changed or partial answer, not its list.
MIN_ROWS = {'sse': 1000, 'sse_star': 300, 'szse': 1000, 'etf': 300}


class ListError(Exception):
    """A list could not be read; the message is shown to the user."""


def _routes(direct_first: bool) -> Sequence[bool]:
    """The values of ``use_env_proxy`` to try, in order."""
    proxies = urllib.request.getproxies()
    if not any(proxies.get(key) for key in ('https', 'http', 'all')):
        return (False,)
    return (False, True) if direct_first else (True, False)


def _get(url: str, params: dict, *, headers: Optional[dict] = None, direct_first: bool = True,
         transport: Optional[httpx.BaseTransport] = None) -> bytes:
    failure = msg('数据源连接失败')
    for use_env_proxy in _routes(direct_first):
        try:
            with open_client(timeout=TIMEOUT, headers={**AGENT, **(headers or {})}, transport=transport,
                             use_env_proxy=use_env_proxy) as client:
                response = client.get(url, params=params)
                response.raise_for_status()
                return response.content
        except (httpx.HTTPError, ProxyUnavailable) as exc:
            failure = log_failure(logger, 'name list', exc)
    raise ListError(msg('数据源请求失败（{failure}）', failure=failure))


def _checked(rows: List[Tuple[str, str]], key: str, label: str) -> List[Tuple[str, str]]:
    if len(rows) < MIN_ROWS[key]:
        raise ListError(msg('{label}只返回了 {count} 条，少于正常数量', label=label, count=len(rows)))
    return rows


def _sse(transport=None) -> List[Tuple[str, str]]:
    rows: List[Tuple[str, str]] = []
    for board, key in SSE_BOARDS.items():
        content = _get(SSE_URL, {
            'STOCK_TYPE': board, 'REG_PROVINCE': '', 'CSRC_CODE': '', 'STOCK_CODE': '',
            'sqlId': 'COMMON_SSE_CP_GPJCTPZ_GPLB_GP_L', 'COMPANY_STATUS': '2,4,5,7,8', 'type': 'inParams',
            'isPagination': 'true', 'pageHelp.cacheSize': '1', 'pageHelp.beginPage': '1', 'pageHelp.pageNo': '1',
            'pageHelp.endPage': '1', 'pageHelp.pageSize': '10000'},
            headers={'Referer': 'https://www.sse.com.cn/'}, transport=transport)
        try:
            found = json.loads(content)['result']
            listed = [(row['A_STOCK_CODE'], row['SEC_NAME_CN']) for row in found]
        except (ValueError, KeyError, TypeError):
            raise ListError(msg('上交所股票列表的格式已变化')) from None
        rows += _checked(listed, key, msg('上交所科创板列表') if key == 'sse_star' else msg('上交所主板列表'))
    return rows


def _szse(transport=None) -> List[Tuple[str, str]]:
    import pandas
    content = _get(SZSE_URL, {'SHOWTYPE': 'xlsx', 'CATALOGID': '1110', 'TABKEY': 'tab1', 'random': '0.5'},
                   direct_first=False, transport=transport)
    try:
        frame = pandas.read_excel(io.BytesIO(content), dtype=str)
        rows = list(zip(frame['A股代码'].tolist(), frame['A股简称'].tolist()))
    except Exception:   # not a workbook, or other columns
        raise ListError(msg('深交所股票列表的格式已变化')) from None
    return _checked(rows, 'szse', msg('深交所股票列表'))


def stocks(transport: Optional[httpx.BaseTransport] = None) -> List[Tuple[str, str]]:
    """``[(code, name)]`` of the 上交所 and 深交所 A shares, as the exchanges write them."""
    return _sse(transport) + _szse(transport)


def etfs(transport: Optional[httpx.BaseTransport] = None) -> List[Tuple[str, str]]:
    """``[(code, name)]`` of the listed ETFs, as Sina writes them."""
    content = _get(SINA_URL, {'page': '1', 'num': '5000', 'sort': 'symbol', 'asc': '0', 'node': 'etf_hq_fund'},
                   transport=transport)
    try:
        text = content.decode('gbk')
        found = json.loads(text[text.index('(') + 1:text.rindex(')')])
        rows = [(row['symbol'][-6:], row['name']) for row in found]
    except (ValueError, KeyError, TypeError):
        raise ListError(msg('新浪 ETF 列表的格式已变化')) from None
    return _checked(rows, 'etf', msg('新浪 ETF 列表'))


FETCHERS: dict[str, Callable[[], List[Tuple[str, str]]]] = {'a_stock': stocks, 'etf': etfs}
