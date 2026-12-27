"""The addresses the backtest's data comes from, answered from what a test puts in: no network.

``FakeMarket(monkeypatch)`` stands in for Tencent's bars (``core.market.tencent_bars``, at the level of its HTTP answers) and for
Sina, Eastmoney, Yahoo, CSI and Tencent's quotes (``backtesting.data.sources.read``). What a test does not say is answered as those hosts do for
an instrument without events. ``asked`` lists the requests, ``silent`` the hosts that do not answer.

    market = FakeMarket(monkeypatch)
    market.tencent["sh600000"] = rows_of(["2024-01-02", "2024-01-03"], close=10.0)
    market.sina["sh600000"] = {"2024-01-03": 1.05}          # ex-date -> factor so far
    market.silent.add("eastmoney")

``replay(name)`` puts in the answers saved in ``tests/backtesting/answers/<name>.json``: public prices, cut to the bars around the
events and at both ends of the periods of the acceptance table.

``World(monkeypatch, tmp_path)`` is one invented stock at every source, with a store and a clock.
"""
import json
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import httpx
import pandas as pd

from backtesting.data import loader as loader_module
from backtesting.data import sources
from backtesting.data.loader import DataLoader
from backtesting.data.repository import BarRepository
from backtesting.data.sessions import expected_sessions
from backtesting.data.store import DataStore
from core.market import tencent_bars

ANSWERS = Path(__file__).parent / "backtesting" / "answers"


def rows_of(days, close=10.0, volume=1000, amount=None, events=None, **prices):
    """Tencent's rows (date, open, close, high, low, volume, event, turnover, amount): flat prices, or lists of them."""
    days = [str(pd.Timestamp(day).date()) for day in days]
    at = lambda value, index: value[index] if isinstance(value, (list, tuple)) else value        # noqa: E731
    out = []
    for index, day in enumerate(days):
        last = at(close, index)
        opened, high, low = (at(prices.get(name), index) or last for name in ("open", "high", "low"))
        high, low = max(opened, last, high), min(opened, last, low)
        shares = at(volume, index)
        money = at(amount, index) if amount is not None else 0
        out.append([day, f"{opened:.3f}", f"{last:.3f}", f"{high:.3f}", f"{low:.3f}", f"{shares:.2f}", dict((events or {}).get(day, {})),
                    "0.50", f"{money:.4f}", "0.00", "0.00"])
    return out


def a_event(day, text, record=None):
    """The event object of a mainland row: ``a_event("2024-06-19", "10派308.76元")``."""
    return {day: {"cqr": day, "djr": record or "", "FHcontent": text}}


class FakeMarket:
    def __init__(self, monkeypatch):
        self.tencent = {}                # symbol -> rows; (symbol, "qfq") -> its adjusted ones
        self.names = {}                  # symbol -> what Tencent calls it
        self.exchanges = {}              # US code -> OQ, N, AM ...
        self.sina = {}                   # file symbol -> {day: f}, {day: {"f", "s", "u", "c"}} or a text; None: 404
        self.bars = {}                   # Sina's plain bars: symbol -> [{"day", "open", ...}]
        self.tables = {}                 # (report, code) -> rows of Eastmoney's table
        self.pages = {}                  # fund code -> HTML
        self.incomes = {}                # money market fund -> {day: income per 10,000 units}
        self.yahoo = {}                  # symbol -> the JSON answer
        self.csi = {}
        self.us = {}                     # Sina's bars of a US stock: code -> [(day, close)] or [(day, open, high, low, close, volume)]
        self.lots = {}                   # Hong Kong code -> board lot, in Tencent's quote
        self.silent, self.asked = set(), []
        monkeypatch.setattr(tencent_bars, "open_client", self._client)
        monkeypatch.setattr(sources, "read", self._read)
        monkeypatch.setattr(sources, "YAHOO_ASKED", True)        # what is done with its answers; the application does not ask it now (test_without_yahoo.py)
        tencent_bars.forget()
        self.indices = {}                # yfinance's download of an index: "^HSI" -> [(day, close)]
        for name, module in (("akshare", SimpleNamespace()), ("yfinance", SimpleNamespace(download=self._download, Ticker=self._ticker))):
            if not isinstance(sys.modules.get(name), SimpleNamespace):       # a test's own stand-in stays
                monkeypatch.setitem(sys.modules, name, module)

    # -- Tencent --------------------------------------------------------

    def _client(self, timeout=None, headers=None, transport=None, **_):
        return httpx.Client(transport=transport or httpx.MockTransport(self._answer), headers=headers)

    def _answer(self, request):
        symbol, _, first, until, count, adjust = request.url.params["param"].split(",")
        self.asked.append(("tencent", symbol, adjust))
        if "tencent" in self.silent:
            raise httpx.ConnectError("refused")
        code = symbol[2:]
        if symbol.startswith("us") and code in self.exchanges:
            return httpx.Response(200, json={"code": 0, "data": {symbol: {"day": [], "qt": {
                symbol: ["delay", self.names.get(symbol, code), f"{code}.{self.exchanges[code]}"]}}}})
        rows = self.tencent.get((symbol, adjust) if adjust else symbol)
        if rows is None and adjust and symbol in self.tencent:       # raw prices under "day", without a word
            rows, adjust = self.tencent[symbol], ""
        most = tencent_bars.QFQ_ROWS if adjust else tencent_bars.ROWS
        assert int(count) <= most, "Tencent refuses more rows"
        rows = [row for row in rows or [] if not until or row[0] <= until][-int(count):]
        quote = ["1", self.names.get(symbol, ""), code]
        return httpx.Response(200, json={"code": 0, "data": {symbol: {f"{adjust}day" if rows else "day": rows, "qt": {symbol: quote}}}})

    # -- yfinance -------------------------------------------------------

    def _download(self, symbol, start=None, end=None, **_):
        self.asked.append(("yfinance", symbol))
        if "yfinance" in self.silent or symbol not in self.indices:
            raise ConnectionError("refused")
        rows = [row for row in self.indices[symbol] if start <= row[0] < end]
        index = pd.DatetimeIndex([day for day, _ in rows], name="Date")
        return pd.DataFrame({name: [float(close) for _, close in rows] for name in ("Open", "High", "Low", "Close")}, index=index).assign(Volume=1e9)

    def _ticker(self, symbol):
        raise ConnectionError("refused")

    # -- everybody else ---------------------------------------------------

    def _read(self, source, url, params=None, referer=None):
        params = dict(params or {})
        name = params.get("reportName") or url.rstrip("/").rsplit("/", 1)[-1].split("?")[0]
        self.asked.append((source, name))
        if source in self.silent or (source, name) in self.silent:
            raise httpx.ConnectError("refused")
        status, body = getattr(self, f"_{source}")(url, params)
        return status, body.encode("utf-8") if isinstance(body, str) else body

    def _sina(self, url, params):
        if "getKLineData" in url:
            return 200, json.dumps(self.bars.get(params["symbol"]))
        parts = url.split("/")
        key = parts[-2] if parts[-1] == "hfq.js" else "us" + parts[-1][:-len("_qfq.js")]
        key = f"hk{key}" if "hkstock" in url else key
        found = self.sina.get(key, {} if not key.startswith("hk0") or key in self.tencent else None)
        if found is None:
            return 404, "not found"
        if isinstance(found, str):
            return 200, found
        fields = {"s": 1.0, "u": 0.0, "c": 0.0}
        rows = [{"d": "1900-01-01", "f": "1.0", **{name: str(value) for name, value in fields.items()}}]
        for day in sorted(found):
            value = found[day] if isinstance(found[day], dict) else {"f": found[day]}
            rows.append({**rows[-1], "d": day, **{name: str(number) for name, number in value.items()}})
        return 200, f"var {key}hfq=" + json.dumps({"total": len(rows), "data": rows[::-1]}) + "\n/* x */"

    def _eastmoney(self, url, params):
        if "pingzhongdata" in url:
            code = url.rsplit("/", 1)[1][:6]
            rows = [[int(pd.Timestamp(day, tz="Asia/Shanghai").timestamp() * 1000), value] for day, value in self.incomes.get(code, {}).items()]
            return (200, f'var fS_code = "{code}";var Data_millionCopiesIncome = {json.dumps(rows)};') if rows else (404, "not found")
        if "fhsp_" in url:
            code = url.rsplit("fhsp_", 1)[1][:6]
            return 200, self.pages.get(code) or fund_page(code)
        code = params["filter"].split('"')[1]
        rows = self.tables.get((params["reportName"], code), [])
        if not rows or int(params["pageNumber"]) > 1:
            return 200, json.dumps({"result": None, "success": False, "message": "返回数据为空", "code": 9201})
        return 200, json.dumps({"result": {"pages": 1, "data": rows}, "success": True, "code": 0})

    def _yahoo(self, url, params):
        symbol = url.rsplit("/", 1)[1]
        if symbol not in self.yahoo:
            return 404, "{}"
        return 200, json.dumps(self.yahoo[symbol])

    def _csindex(self, url, params):
        rows = [{"indexCode": params["indexCode"], "tradeDate": day.replace("-", ""), "close": close}
                for day, close in self.csi.items() if params["startDate"] <= day.replace("-", "") <= params["endDate"]]
        return 200, json.dumps({"code": "200", "data": rows})

    def _sina_us(self, url, params):
        rows = self.us.get(params["symbol"])
        if rows is None:
            return 200, "null"
        full = [row if len(row) > 2 else (row[0], row[1], row[1], row[1], row[1], 1e6) for row in rows]
        return 200, json.dumps([{"d": day, **{name: str(value) for name, value in zip("ohlcv", rest)}, "a": str(rest[3] * rest[4])} for day, *rest in full])

    def _tencent(self, url, params):
        code = url.rsplit("hk", 1)[1]
        if code not in self.lots:
            return 200, b'v_pv_none_match="1";'
        row = [""] * 78
        row[0], row[1], row[2], row[30], row[60] = "100", "NAME", code, "2026/12/24 16:08:12", str(self.lots[code])
        return 200, f'v_hk{code}="{"~".join(row)}";'.encode("gb18030")

    # -- saved answers ------------------------------------------------------

    def replay(self, name):
        """Put in ``answers/<name>.json``; what was saved, with its ``ticker`` and ``expected``."""
        saved = json.loads((ANSWERS / f"{name}.json").read_text(encoding="utf-8"))
        for field in ("tencent", "names", "exchanges", "sina", "pages", "yahoo"):
            getattr(self, field).update(saved.get(field, {}))
        for key, rows in saved.get("tables", {}).items():
            self.tables[tuple(key.split("|"))] = rows
        return saved


def fund_page(code, dividends=(), splits=()):
    """Eastmoney's page of a fund: dividends (record, ex-date, cash per unit, pay date), splits (day of conversion, new units per old)."""
    paid = "".join(f"<tr><td>{ex[:4]}年</td><td>{record}</td><td>{ex}</td><td>每份派现金{cash:.4f}元</td><td>{pay}</td></tr>"
                   for record, ex, cash, pay in dividends)
    changed = "".join(f"<tr><td>{day[:4]}年</td><td>{day}</td><td>份额折算</td><td>1:{ratio:.4f}</td></tr>" for day, ratio in splits)
    return f"<html><title>某基金({code})基金分红送配 _ 基金档案</title><table>{paid}</table><table>{changed}</table></html>"


def yahoo_answer(symbol, rows, zone="America/New_York", dividends=None, splits=None, listed=None, currency="USD"):
    """The chart address: ``rows`` are (day, open, high, low, close, volume); None is a missing price."""
    stamp = lambda day: int(pd.Timestamp(f"{day} 09:30", tz=zone).timestamp())             # noqa: E731
    names = ("open", "high", "low", "close", "volume")
    return {"chart": {"error": None, "result": [{
        "meta": {"symbol": symbol, "exchangeTimezoneName": zone, "currency": currency, "firstTradeDate": stamp(listed) if listed else None},
        "timestamp": [stamp(row[0]) for row in rows],
        "events": {"dividends": {str(stamp(day)): {"amount": amount, "date": stamp(day)} for day, amount in (dividends or {}).items()},
                   "splits": {str(stamp(day)): {"numerator": new, "denominator": old, "date": stamp(day), "splitRatio": f"{new}:{old}"}
                              for day, (new, old) in (splits or {}).items()}},
        "indicators": {"quote": [{name: [row[at] for row in rows] for at, name in enumerate(names, 1)}]}}]}}


def only_bars(monkeypatch, engine, get_daily):
    """The engine's loader answers with ``get_daily``, and knows of no dividend, no split and no second source."""
    monkeypatch.setattr(engine, "_loader", SimpleNamespace(get_daily=get_daily, get_actions=lambda *_: []))


def clock(text="2026-12-26 12:00"):
    """A loader's clock: a moment in Shanghai."""
    moment = pd.Timestamp(text, tz="Asia/Shanghai").to_pydatetime()
    return lambda: moment


__all__ = ["FakeMarket", "a_event", "clock", "date", "datetime", "fund_page", "only_bars", "rows_of", "timezone", "yahoo_answer"]


# -- one stock at every source --------------------------------------------------------------------------

TICKER, SYMBOL = "SHA:600000", "sh600000"
START, END = "2024-01-02", "2024-06-28"
DAYS = [str(day.date()) for day in expected_sessions("CN", "2023-06-01", "2024-07-31")]
EX_DATE = "2024-04-10"


def wave(day):
    return round(20 + 0.02 * (pd.Timestamp(day).day_of_year % 17), 2)


class World:
    """A stock that paid 2.00 a share on 2024-04-10 and falls by as much, the same at Tencent and at Sina."""

    def __init__(self, monkeypatch, tmp_path):
        self.market = FakeMarket(monkeypatch)
        self.moment = pd.Timestamp("2024-07-01 20:00", tz="Asia/Shanghai").to_pydatetime()
        self.store = DataStore(str(tmp_path / "bars.db"))
        self.closes = {day: wave(day) - (2 if day >= EX_DATE else 0) for day in DAYS}
        self.fill()

    def fill(self, tencent=None, sina=None):
        """What Tencent and Sina have: ``closes`` with some of them replaced; None leaves a day out."""
        rows = {day: close for day, close in {**self.closes, **(tencent or {})}.items() if close is not None}
        self.market.tencent[SYMBOL] = rows_of(list(rows), close=list(rows.values()), volume=100_000, events=a_event(EX_DATE, "10派20元"),
                                              amount=[close * 100_000 * 100 / 10_000 for close in rows.values()])
        base = wave("2024-04-09")
        self.market.sina[SYMBOL] = {EX_DATE: base / (base - 2)}
        rows = {day: close for day, close in {**self.closes, **(sina or {})}.items() if close is not None}
        self.market.bars[SYMBOL] = [{"day": day, "open": close, "high": close, "low": close, "close": close, "volume": 10_000_000} for day, close in rows.items()]

    @property
    def repo(self):
        """A new one each time, as each run has."""
        now = lambda: self.moment        # noqa: E731
        return BarRepository(store=self.store, loader=DataLoader(now=now), now=now)

    def load(self, start=START, end=END, **options):
        return self.repo.load_market(options.pop("ticker", TICKER), start, end, **options)

    def check(self, name, market=None):
        return next(check for check in (market or self.load()).checks if check.id == name)

    def later(self, **delta):
        self.moment += timedelta(**delta)
        loader_module.EVENTS_MEMORY.clear()
