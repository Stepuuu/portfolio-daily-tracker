"""What the sources of the backtest's data answer, read into plain figures: one function per address, nothing decided here.

    Sina            factor files (every ex-date of a stock or fund), plain daily bars of the mainland and of US stocks
    Eastmoney       tables of rights issues, changes of the capital, dividends of A shares, Hong Kong and US stocks, the dividend
                    page of a fund and the published income of a money market fund
    Yahoo           not asked (``YAHOO_ASKED``)
    CSI             the total return index of the CSI 300
    Tencent         the board lot in the quote of a Hong Kong stock

(Tencent's bars are ``core.market.tencent_bars``.) Which of them is believed for what is decided in ``actions.py``.

Every function returns what the source said, an empty result when it answered that there is nothing, and raises when it did not
answer (``httpx.HTTPError``) or answered something that is not what was asked for (``ValueError``). None: the source answered
that it does not know the instrument. The addresses are undocumented and can change any day; ``read`` is the one place that
goes to the network, so tests replace it with recorded answers.

Every request says that a program asks (``core.market.polite``), and a source that refuses is taken at its word: ``Refused``, no other
address and no other library. Reached directly, or through the environment's proxy with ``TRACKER_EASTMONEY_PROXY=1`` (Eastmoney).
Observed on 2026-12-26: median 0.2 s for Sina and Eastmoney's tables, 0.5 s for the fund page.
"""
from __future__ import annotations

import json
import logging
import math
import os
import re
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from fractions import Fraction
from typing import Any, Callable, Dict, List, Mapping, NamedTuple, Optional, Tuple
from zoneinfo import ZoneInfo

import httpx
import pandas as pd

from core.market import polite
from core.market.tencent_bars import plain_name

logger = logging.getLogger(__name__)

SINA, SINA_US, EASTMONEY, YAHOO, CSI, TENCENT = "sina", "sina_us", "eastmoney", "yahoo", "csindex", "tencent"
TIMEOUTS = {SINA: 6.0, SINA_US: 12.0, EASTMONEY: 6.0, YAHOO: 10.0, CSI: 6.0, TENCENT: 4.0}       # seconds for one whole answer
ROUNDED = 0.02                           # a US bar whose high lies further below its open or close is no bar
#: Yahoo's terms do not allow programs to collect its data, and its chart address refuses one that says what it is (429). What it
#: was used for is listed in ``loader.py``. The reader below stays until the owner has decided on another source.
YAHOO_ASKED = False


def read(source: str, url: str, params: Optional[Mapping[str, object]] = None) -> Tuple[int, bytes]:
    """``(status, body)`` of one GET, by the way this source is reached."""
    proxy, through = None, False
    if source == YAHOO:
        proxy, through = os.environ.get("TRACKER_YAHOO_PROXY") or None, True
    elif source == EASTMONEY:
        through = os.environ.get("TRACKER_EASTMONEY_PROXY") == "1"
    return polite.fetch(url, params=params, timeout=TIMEOUTS[source], proxy=proxy, use_env_proxy=through)


class Refused(ConnectionError):
    """The source answered with a status that is no answer (403, 429, 500 ...)."""


def _text(source: str, url: str, params: Optional[Mapping[str, object]] = None) -> Optional[str]:
    """The body as text; None for 404."""
    status, body = read(source, url, params)
    if status == 404:
        return None
    if status != 200:
        raise Refused(f"{source} answered with status {status}")
    return body.decode("utf-8", errors="replace")


def _number(value: Any) -> float:
    number = float(value)
    if not math.isfinite(number):
        raise ValueError(f"not a number: {value!r}")
    return number


def _day(value: Any) -> str:
    return date.fromisoformat(str(value).replace("/", "-")[:10]).isoformat()


def _some_day(value: Any) -> Optional[str]:
    """The first date in a text ("现金：2013-06-25, 送股：2013-06-26" is the day the cash came); None when there is none."""
    found = re.search(r"(\d{4})[-/](\d{1,2})[-/](\d{1,2})", str(value or ""))
    try:
        return date(*map(int, found.groups())).isoformat() if found else None
    except ValueError:
        return None


def _readable(rows: List[Dict[str, Any]], what: str, read: Callable[[Dict[str, Any]], None]) -> None:
    """``read`` for every row. One that cannot be read is left out and told in the log: the others are worth no less for it."""
    for row in rows:
        try:
            read(row)
        except (ValueError, TypeError) as exc:
            logger.warning("[sources] %s: a row was left out (%s): %s", what, exc, str(row)[:300])


# ------------------------------------------------------------------ #
#  Sina
# ------------------------------------------------------------------ #

SINA_FILES = "https://finance.sina.com.cn/"
SINA_BARS = "https://quotes.sina.cn/cn/api/json_v2.php/CN_MarketDataService.getKLineData"
SINA_BARS_MOST = 1970                    # sessions; 2000 answers "null"


def _factor_file(path: str) -> Optional[List[Dict[str, Any]]]:
    """The rows of one of Sina's factor files, oldest first; None when there is no file (404)."""
    text = _text(SINA, SINA_FILES + path)
    if text is None:
        return None
    match = re.search(r"\{.*\}", text.split("/*")[0], re.S)
    rows = json.loads(match[0]).get("data") if match else None
    if not isinstance(rows, list) or not rows:
        raise ValueError("Sina's factor file has no rows")
    out = [{**row, "d": _day(row["d"]), "f": _number(row["f"])} for row in rows]
    if any(row["f"] <= 0 for row in out):
        raise ValueError("Sina's factor file has a factor that is not above 0")
    return sorted(out, key=lambda row: row["d"])


def _pairs(rows: List[Dict[str, Any]]):
    return zip(rows, rows[1:])


def sina_stock(symbol: str) -> Optional[Dict[str, float]]:
    """Mainland stock ``sh600519``: {ex-date: the exchange's reference price / previous close}. None: no file."""
    rows = _factor_file(f"realstock/company/{symbol}/hfq.js")
    if rows is None:
        return None
    return {new["d"]: old["f"] / new["f"] for old, new in _pairs(rows) if abs(old["f"] / new["f"] - 1) > 1e-9}


def sina_fund(symbol: str) -> Optional[Dict[str, Tuple[float, float]]]:
    """Mainland fund ``sh510500``: {ex-date: (cash per unit held, new units per unit held)}. In these files ``f`` is always 1;
    ``s`` is what one first unit has become and ``u`` the cash paid so far per unit of the day. None: no file."""
    rows = _factor_file(f"realstock/company/{symbol}/hfq.js")
    if rows is None:
        return None
    if any("s" not in row or "u" not in row for row in rows):
        raise ValueError("Sina's factor file is not one of a fund")
    out = {}
    for old, new in _pairs(rows):
        cash, ratio = round(_number(new["u"]) - _number(old["u"]), 6), _number(new["s"]) / _number(old["s"]) - 1
        if cash < 0:
            raise ValueError("Sina's cash of a fund goes down")
        if cash or abs(ratio) > 1e-9:
            out[new["d"]] = (cash, ratio if abs(ratio) > 1e-9 else 0.0)
    return out


def sina_hk(code: str) -> Optional[Dict[str, Tuple[float, float]]]:
    """Hong Kong stock ``00700``: {ex-date: (HKD per share held, new shares per share held)}. The cash has the value of shares
    in kind in it; a rights issue is its ratio in the shares and minus ratio x price in the cash. None: funds and REITs."""
    rows = _factor_file(f"stock/hkstock/{code}/hfq.js")
    if rows is None:
        return None
    out = {}
    for old, new in _pairs(rows):
        out[new["d"]] = (round((_number(new["c"]) - _number(old["c"])) / old["f"], 6), new["f"] / old["f"] - 1)
    return out


def sina_us(code: str) -> Optional[Dict[str, float]]:
    """US stock ``AAPL``: {ex-date: new shares per share held}, 0 for a dividend. Only true splits have a ratio; spin-offs are not
    in the file. None when Sina does not know the code (it answers a file without a single event then, or 404)."""
    rows = _factor_file(f"us_stock/company/reinstatement/{code}_qfq.js")
    if rows is None or len(rows) < 2:
        return None
    return {new["d"]: new["f"] / old["f"] - 1 for old, new in _pairs(rows)}


def sina_bars(symbol: str) -> pd.DataFrame:
    """The last SINA_BARS_MOST sessions of a mainland stock or fund: traded prices, volume in shares."""
    text = _text(SINA, SINA_BARS, {"symbol": symbol, "scale": 240, "ma": "no", "datalen": SINA_BARS_MOST})
    rows = json.loads(text or "null")
    if rows is None:
        rows = []
    if not isinstance(rows, list):
        raise ValueError("no bars in Sina's answer")
    names = ["open", "high", "low", "close", "volume"]
    frame = pd.DataFrame([[_number(row[name]) for name in names] for row in rows], columns=names,
                         index=pd.DatetimeIndex([_day(row["day"]) for row in rows], name="date"), dtype=float)
    return frame[~frame.index.duplicated(keep="last")].sort_index()


SINA_US_BARS = "https://stock.finance.sina.com.cn/usstock/api/json_v2.php/US_MinKService.getDailyK"


def sina_us_bars(code: str) -> Optional[pd.DataFrame]:
    """All bars of a US stock or fund (``AAPL``, ``BRK.B``) as they were traded, volume in shares, amount in dollars (NaN where Sina has
    none); one answer of about 1 MB for forty years. None when Sina does not know the code. After a move to another exchange they begin
    on the day of the move."""
    rows = json.loads(_text(SINA_US, SINA_US_BARS, {"symbol": code}) or "null")
    if not rows:
        return None
    if not isinstance(rows, list):
        raise ValueError("no US bars in Sina's answer")
    names = {"o": "open", "h": "high", "l": "low", "c": "close", "v": "volume"}
    frame = pd.DataFrame([[_number(row[name]) for name in names] for row in rows], columns=list(names.values()),
                         index=pd.DatetimeIndex([_day(row["d"]) for row in rows], name="date"), dtype=float)
    amount = pd.to_numeric(pd.Series([row.get("a") for row in rows], index=frame.index, dtype=object), errors="coerce").astype(float)
    frame["amount"] = amount.where(amount > 0)
    frame = frame[~frame.index.duplicated(keep="last")].sort_index()
    # Some old rows have a high or low a few cents inside the open or close: the bar is widened to hold them.
    body = frame[["open", "close"]]
    high, low = body.max(axis=1), body.min(axis=1)
    slightly = (high <= frame["high"] * (1 + ROUNDED)) & (low >= frame["low"] * (1 - ROUNDED))
    frame["high"] = frame["high"].where(~slightly, frame["high"].combine(high, max))
    frame["low"] = frame["low"].where(~slightly, frame["low"].combine(low, min))
    return frame[slightly & (frame["low"] > 0)]


# ------------------------------------------------------------------ #
#  Eastmoney
# ------------------------------------------------------------------ #

EM_TABLES = "https://datacenter-web.eastmoney.com/api/data/v1/get"
EM_FUND = "https://fundf10.eastmoney.com/fhsp_{code}.html"
_EM_PAGE, _EM_PAGES, _EM_EMPTY = 500, 10, 9201        # 9201: 返回数据为空


def _table(report: str, where: str, columns: str = "ALL") -> List[Dict[str, Any]]:
    """All rows of an Eastmoney table; [] when it answers that there are none."""
    rows: List[Dict[str, Any]] = []
    for page in range(1, _EM_PAGES + 1):
        text = _text(EASTMONEY, EM_TABLES, {"reportName": report, "columns": columns, "filter": f"({where})", "pageSize": _EM_PAGE,
                                            "pageNumber": page, "source": "WEB", "client": "WEB"})
        answer = json.loads(text or "null")
        if not isinstance(answer, dict):
            raise ValueError("no table in Eastmoney's answer")
        result = answer.get("result")
        if result is None and answer.get("code") == _EM_EMPTY:
            return rows
        if not isinstance(result, dict) or not isinstance(result.get("data"), list):
            raise ValueError(f"Eastmoney's table answered code {answer.get('code')!r}")
        rows += result["data"]
        if page >= int(result.get("pages") or 1):
            return rows
    raise ValueError("Eastmoney's table does not end")


class Rights(NamedTuple):
    ratio: float                         # shares offered per share held
    price: float
    record: Optional[str]


def em_rights(code: str) -> Dict[str, Rights]:
    """Rights issues of a mainland stock by ex-date."""
    out: Dict[str, Rights] = {}

    def read_row(row: Dict[str, Any]) -> None:
        if row.get("EX_DIVIDEND_DATE") and row.get("PLACING_RATIO") and row.get("ISSUE_PRICE"):
            out[_day(row["EX_DIVIDEND_DATE"])] = Rights(_tenth(row["PLACING_RATIO"]), _number(row["ISSUE_PRICE"]), _some_day(row.get("EQUITY_RECORD_DATE")))
    _readable(_table("RPT_IPO_ALLOTMENT", f'SECURITY_CODE="{code}"'), f"rights of {code}", read_row)
    return out


def em_a_dividends(code: str) -> Dict[str, Tuple[float, float]]:
    """Dividends of a mainland stock: {ex-date: (cash per share, new shares per share)}, also those announced for a later day.
    The table lacks special dividends (600519 in 2022 and 2023, 300750 in 2024 and 2025): it never proves another source wrong."""
    out: Dict[str, Tuple[float, float]] = {}

    def read_row(row: Dict[str, Any]) -> None:
        if row.get("EX_DIVIDEND_DATE"):
            day = _day(row["EX_DIVIDEND_DATE"])
            cash, shares = out.get(day, (0.0, 0.0))
            out[day] = (_sum(cash, _tenth(row.get("PRETAX_BONUS_RMB") or 0)), _sum(shares, _tenth(row.get("BONUS_IT_RATIO") or 0)))
    _readable(_table("RPT_SHAREBONUS_DET", f'SECURITY_CODE="{code}"'), f"dividends of {code}", read_row)
    return out


class CapitalChange(NamedTuple):
    """One change of a company's share capital."""
    day: str                             # the ex-date, or the evening before it
    listed: Optional[str]                # the new shares are traded from this day on
    reason: str                          # 转增股上市, 送股上市, 配售A股上市 ...
    detail: str                          # 10转增5, 股权分置10送3; since 2012 mostly the reason once more
    growth: Optional[float]              # new A shares per A share before; None for the first row


_CAPITAL = "END_DATE,LISTING_DATE,CHANGE_REASON,CHANGE_REASON_EXPLAIN,TOTAL_SHARES,TOTAL_A_SHARES"


def em_capital(code: str) -> List[CapitalChange]:
    """Every change of the share capital of a mainland stock, oldest first. It tells what the lists of dividends do not: shares that a
    share reform gave the holders, and new shares that went to somebody else (a reorganisation: 转增股上市 without a dividend row)."""
    rows = sorted((row for row in _table("RPT_F10_EH_EQUITY", f'SECURITY_CODE="{code}"', _CAPITAL) if _some_day(row.get("END_DATE"))),
                  key=lambda row: row["END_DATE"])
    out, before = [], None
    for row in rows:
        # The A shares; the whole capital where they are not stated (a company without other shares, before 2005).
        now = {name: _number(row[name]) for name in ("TOTAL_A_SHARES", "TOTAL_SHARES") if row.get(name)}
        same = next((name for name in now if before and before.get(name)), None)
        out.append(CapitalChange(_day(row["END_DATE"]), _some_day(row.get("LISTING_DATE")),
                                 str(row.get("CHANGE_REASON") or ""), str(row.get("CHANGE_REASON_EXPLAIN") or ""),
                                 now[same] / before[same] - 1 if same else None))
        before = now or before
    return out


def _tenth(value: Any) -> float:
    """"Per ten shares" as per share, without the noise of a float: 2.56 / 10 is 0.256."""
    return float(Fraction(str(_number(value))) / 10)


def _sum(*values: float) -> float:
    return float(sum(Fraction(str(value)) for value in values))


class HkDividend(NamedTuple):
    cash: float                          # HKD per share, of the rows that state it in HKD
    shares: float                        # new shares per share held
    unread: Tuple[str, ...]              # rows without a usable figure
    pay: Optional[str]
    text: str
    foreign: Tuple[Tuple[str, float], ...] = ()      # (currency, per share) of the rows that state no HKD


#: How Hong Kong lists write a currency.
CURRENCIES = {"美元": "USD", "人民币": "CNY", "英镑": "GBP", "欧元": "EUR", "加拿大元": "CAD", "加元": "CAD", "加币": "CAD", "日元": "JPY", "日圆": "JPY",
              "澳元": "AUD", "澳币": "AUD", "新加坡元": "SGD", "坡元": "SGD"}
_ANY = "|".join(CURRENCIES)
#: Beside another currency first ("每股派港币0.5元(相当于人民币0.5元),每10股派送10股(相当于港币0.6336元)": the second is the dividend).
_HK_CASH = tuple(re.compile(pattern) for pattern in (
    r"相[当等][于於](?:计算值)?(?:每股)?派?港[币元]股?([\d.]+)", r"相[当等][于於](?:每股)?派?([\d.]+)港元", r"相当于([\d.]+)[(（]", r"派港[币元]([\d.]+)元"))
_HK_FOREIGN = re.compile(rf"派(?:({_ANY})([\d.]+)元|([\d.]+)({_ANY}))")
HK_SHARES = re.compile(r"每([\d.]+)股(?:派送|转增?|送)([\d.]+)股")


def em_hk(code: str) -> Dict[str, HkDividend]:
    """What a Hong Kong company paid, by ex-date; several rows of one day (final and special) are added up. A day the table has is in the answer
    also when its amount cannot be read (``unread``). A field that cannot be read costs that field, never the table."""
    found: Dict[str, Dict[str, Any]] = {}
    for row in _table("RPT_HKF10_MAIN_DIVBASIC", f'SECUCODE="{code}.HK"'):
        text, day = str(row.get("PLAN_EXPLAIN") or ""), _some_day(row.get("EX_DIVIDEND_DATE"))
        if day is None:
            if row.get("EX_DIVIDEND_DATE"):
                logger.warning("[sources] %s: a row without a readable ex-date: %s, %s", code, row["EX_DIVIDEND_DATE"], text)
            continue
        entry = found.setdefault(day, {"cash": [], "foreign": [], "shares": [], "unread": [], "pay": None, "texts": []})
        entry["texts"].append(text)
        shares = [float(Fraction(new) / Fraction(old)) for old, new in HK_SHARES.findall(text)]
        cash = next((match for match in (pattern.search(text) for pattern in _HK_CASH) if match), None)
        other = _HK_FOREIGN.search(text)
        entry["shares"] += shares
        if cash:
            entry["cash"].append(_number(cash[1]))
        elif other:
            entry["foreign"].append((CURRENCIES[other[1] or other[4]], _number(other[2] or other[3])))
        if not shares and not cash and not other:
            entry["unread"].append(text)
        entry["pay"] = max(filter(None, (entry["pay"], _some_day(row.get("DIVIDEND_DATE")))), default=None)
    return {day: HkDividend(_sum(0.0, *entry["cash"]), _sum(0.0, *entry["shares"]), tuple(entry["unread"]), entry["pay"],
                            "；".join(entry["texts"]), tuple(entry["foreign"])) for day, entry in found.items()}


class UsDividend(NamedTuple):
    cash: float                          # dollars per share as paid on that day
    special: float                       # "Special cash": a real extra payment, or the value of a spin-off on its day
    pay: Optional[str]


def em_us(code: str, exchange: str) -> Dict[str, UsDividend]:
    """Dividends of a US stock by ex-date, also announced ones. ``exchange``: O (Nasdaq), N (New York), A (Arca, American)."""
    out: Dict[str, UsDividend] = {}
    for row in _table("RPT_USF10_INFO_DIVIDEND", f'SECUCODE="{code}.{exchange}"'):
        amount = re.search(r"派([\d.]+)美元", str(row.get("PLAN_EXPLAIN") or ""))
        day = _some_day(row.get("EX_DIVIDEND_DATE"))
        if day is None or not amount:
            continue
        value = _number(amount[1])
        cash, special, pay = out.get(day, UsDividend(0.0, 0.0, None))
        if row.get("ASSIGN_TYPE") in (None, "", "Cash"):
            cash = _sum(cash, value)
        else:
            special = _sum(special, value)
        out[day] = UsDividend(cash, special, max(filter(None, (pay, _some_day(row.get("BONUS_PAY_DATE")))), default=None))
    return out


class FundPage(NamedTuple):
    dividends: Dict[str, Tuple[float, Optional[str], Optional[str]]]      # ex-date: cash per unit, record date, pay date
    splits: Dict[str, float]             # the day the units are converted (NOT the ex-date): new units per unit held


def em_fund(code: str) -> FundPage:
    """The dividends and splits on a fund's page at Eastmoney. ``ValueError`` when the page is not that page."""
    page = _text(EASTMONEY, EM_FUND.format(code=code))
    title = re.search(r"<title>([^<]*)", page or "")
    if page is None or title is None or f"({code})" not in title[1] or "分红送配" not in title[1]:
        raise ValueError("Eastmoney's fund page has changed")
    dividends, splits = {}, {}
    for line in re.findall(r"<tr[^>]*>(.*?)</tr>", page, re.S):
        cells = [re.sub(r"<[^>]+>|\s+", "", cell) for cell in re.findall(r"<td[^>]*>(.*?)</td>", line, re.S)]
        if len(cells) == 5:
            cash = re.fullmatch(r"每(\d*)份派现金([\d.]+)元", cells[3])
            if cash:
                dividends[_day(cells[2])] = (float(Fraction(cash[2]) / int(cash[1] or 1)), _maybe_day(cells[1]), _maybe_day(cells[4]))
        elif len(cells) == 4:
            ratio = re.fullmatch(r"([\d.]+):([\d.]+)", cells[3])
            if ratio and float(ratio[1]) and float(ratio[2]):
                splits[_day(cells[1])] = float(Fraction(ratio[2]) / Fraction(ratio[1]) - 1)
    return FundPage(dividends, splits)


EM_FUND_FIGURES = "https://fund.eastmoney.com/pingzhongdata/{code}.js"


def em_fund_income(code: str) -> pd.Series:
    """What a money market fund earned, by the day of its announcement: yuan per 10,000 units of 1 yuan (每万份收益). A weekend is in
    one figure. ``ValueError`` when the file has none: the fund is no money market fund, or the file has changed."""
    text = _text(EASTMONEY, EM_FUND_FIGURES.format(code=code))
    named = re.search(r'fS_code\s*=\s*"(\d{6})"', text or "")
    found = re.search(r"Data_millionCopiesIncome\s*=\s*(\[.*?\])\s*;", text or "", re.S)
    if named is None or named[1] != code or found is None:
        raise ValueError("no income in Eastmoney's file of the fund")
    rows = [(stamp, value) for stamp, value in json.loads(found[1]) if value is not None]
    if not rows:
        raise ValueError("no income in Eastmoney's file of the fund")
    zone = ZoneInfo("Asia/Shanghai")
    days = [datetime.fromtimestamp(stamp / 1000, timezone.utc).astimezone(zone).date().isoformat() for stamp, _ in rows]
    series = pd.Series([_number(value) for _, value in rows], index=pd.DatetimeIndex(days, name="date"), dtype=float, name="income")
    return series[~series.index.duplicated(keep="last")].sort_index()


def _maybe_day(text: str) -> Optional[str]:
    return text if re.fullmatch(r"\d{4}-\d{2}-\d{2}", text) else None


# ------------------------------------------------------------------ #
#  Yahoo
# ------------------------------------------------------------------ #

YAHOO_CHART = "https://query1.finance.yahoo.com/v8/finance/chart/"


@dataclass
class YahooChart:
    """What Yahoo says about one listing. Its prices are divided by every later "split", spin-offs included; its Hong Kong prices
    also by rights issues and shares in kind, without a word. ``actions.py`` undoes it."""
    bars: pd.DataFrame                   # open high low close volume by exchange day; NaN where Yahoo has none
    dividends: Dict[str, float] = field(default_factory=dict)
    splits: Dict[str, Tuple[int, int]] = field(default_factory=dict)         # (new, old): 4:1 is (4, 1); a spin-off (1253, 1000)
    listed: Optional[str] = None         # the first day of trading
    currency: Optional[str] = None


def yahoo_chart(symbol: str, first: str, now: datetime) -> YahooChart:
    """Daily bars of ``symbol`` (``AAPL``, ``0700.HK``) from ``first`` to the present day, with the events of that span.

    It always reaches to ``now``: a window that ends earlier would come back divided by a split that is not listed in it.
    ``Refused`` when it does not want to be asked, and without a request while ``YAHOO_ASKED`` is off."""
    if not YAHOO_ASKED:
        raise Refused("Yahoo is not asked: its terms do not allow programs")
    since = int(datetime.fromisoformat(first).replace(tzinfo=timezone.utc).timestamp()) - 3 * 86400
    params = {"period1": since, "period2": int(now.timestamp()) + 86400, "interval": "1d", "events": "div,splits"}
    text = _text(YAHOO, YAHOO_CHART + symbol, params)
    if text is None:
        raise ValueError(f"Yahoo does not know {symbol}")
    return _read_chart(json.loads(text), symbol)


def _read_chart(answer: Any, symbol: str) -> YahooChart:
    try:
        result = answer["chart"]["result"][0]
        meta, stamps = result["meta"], result.get("timestamp") or []
        quote = result["indicators"]["quote"][0] if stamps else {}
        zone = ZoneInfo(meta["exchangeTimezoneName"])
    except (KeyError, IndexError, TypeError):
        raise ValueError("no bars in Yahoo's answer") from None
    if str(meta.get("symbol", "")).upper() != symbol.upper():
        raise ValueError("Yahoo answered for another symbol")

    def day(stamp: Any) -> str:
        return (datetime(1970, 1, 1, tzinfo=timezone.utc) + timedelta(seconds=int(stamp))).astimezone(zone).date().isoformat()

    names = ("open", "high", "low", "close", "volume")
    columns = {name: pd.to_numeric(pd.Series(quote.get(name) or [None] * len(stamps), dtype=object), errors="coerce") for name in names}
    frame = pd.DataFrame(columns).astype(float)
    frame.index = pd.DatetimeIndex([day(stamp) for stamp in stamps], name="date")
    frame = frame[~frame.index.duplicated(keep="last")].sort_index()
    events = result.get("events") or {}
    dividends: Dict[str, float] = {}
    for item in (events.get("dividends") or {}).values():
        dividends[day(item["date"])] = dividends.get(day(item["date"]), 0.0) + _number(item["amount"])
    splits = {day(item["date"]): _ratio(item["numerator"], item["denominator"]) for item in (events.get("splits") or {}).values()}
    begin = meta.get("firstTradeDate")
    return YahooChart(frame, dividends, splits, day(begin) if isinstance(begin, (int, float)) else None, meta.get("currency"))


def _ratio(new: Any, old: Any) -> Tuple[int, int]:
    """Two whole numbers, as given when they are whole already (1253 and 1000 stay: they tell a spin-off from a split)."""
    first, second = Fraction(str(_number(new))), Fraction(str(_number(old)))
    if first <= 0 or second <= 0:
        raise ValueError("a split ratio that is not above 0")
    if first.denominator == second.denominator == 1:
        return int(first), int(second)
    value = (first / second).limit_denominator(100_000)
    return value.numerator, value.denominator


# ------------------------------------------------------------------ #
#  CSI, and the board lot in Tencent's quote
# ------------------------------------------------------------------ #

CSI_INDEX = "https://www.csindex.com.cn/csindex-home/perf/index-perf"
QUOTE = "https://qt.gtimg.cn/q=hk"


def csi_closes(code: str, first: str, last: str) -> pd.Series:
    """The closes of an index of China Securities Index Co. (``H00300``) by day. Its site answers one request in four only after
    many seconds and the next one at once, so a silent one is asked a second time."""
    params = {"indexCode": code, "startDate": first.replace("-", ""), "endDate": last.replace("-", "")}
    try:
        text = _text(CSI, CSI_INDEX, params)
    except httpx.TimeoutException:
        text = _text(CSI, CSI_INDEX, params)
    answer = json.loads(text or "null")
    rows = answer.get("data") if isinstance(answer, dict) else None
    if not isinstance(rows, list) or str(answer.get("code")) != "200":
        raise ValueError("no closes in CSI's answer")
    if any(str(row.get("indexCode")) != code for row in rows):
        raise ValueError("CSI answered for another index")
    closes = {f"{row['tradeDate'][:4]}-{row['tradeDate'][4:6]}-{row['tradeDate'][6:]}": _number(row["close"]) for row in rows}
    if any(close <= 0 for close in closes.values()):
        raise ValueError("CSI answered a close that is not above 0")
    return pd.Series(list(closes.values()), index=pd.DatetimeIndex(list(closes), name="date"), dtype=float, name="close").sort_index()


class HkLot(NamedTuple):
    lot: int
    name: str
    as_of: str                           # the day of the quote


def hk_lot(code: str) -> Optional[HkLot]:
    """The board lot of a Hong Kong security (``00005``) as Tencent's quote states it; None when Tencent does not know the code."""
    status, body = read(TENCENT, QUOTE + code)
    if status != 200:
        raise Refused(f"Tencent answered with status {status}")
    found = re.search(r'v_hk' + re.escape(code) + r'="([^"]*)"', body.decode("gb18030", errors="replace"))
    if found is None:
        return None
    fields = found[1].split("~")
    if len(fields) <= 60 or fields[0] != "100" or fields[2] != code:
        raise ValueError("Tencent answered for another security")
    lot, day = _number(fields[60]), re.match(r"(\d{4})/(\d{2})/(\d{2})", fields[30])
    if lot < 1 or lot != int(lot) or day is None:
        raise ValueError("no board lot in Tencent's quote")
    return HkLot(int(lot), plain_name(fields[1]), "-".join(day.groups()))
