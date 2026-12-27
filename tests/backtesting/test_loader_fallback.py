"""When a source of the bars does not answer: Tencent before Eastmoney (an index: the other way round), renamed akshare functions,
the pause after a dropped connection, Yahoo's unpriced day (offline)."""
import sys
import threading
import time
from types import SimpleNamespace

import pandas as pd
import pytest

from backtesting.data import loader
from backtesting.data.loader import DataLoader, EastmoneyPause
from backtesting.data.quality import DataQualityError
from backtesting.data.repository import BarRepository
from backtesting.data.store import DataStore
from core.market.tencent_bars import History, Row
from core.provider_errors import ERR_CONNECTION, ERR_PARSE, classify
from tests.fake_market import FakeMarket, clock, rows_of, yahoo_answer

DATES = ["2024-01-30", "2024-01-31"]


@pytest.fixture(autouse=True)
def eastmoney_answers_again():
    """The pause after a dropped connection belongs to the process: no test inherits it from another."""
    DataLoader.eastmoney_pause.reset()
    yield
    DataLoader.eastmoney_pause.reset()


def em(**_):
    return pd.DataFrame({"日期": DATES, "开盘": [10.0, 10.1], "收盘": [10.0, 10.1], "最高": [10.2, 10.3],
                         "最低": [9.9, 10.0], "成交量": [100, 100], "成交额": [1e5, 1e5]})


def plain(extra_day=None, **columns):
    days = DATES + ([extra_day] if extra_day else [])
    n = len(days)
    return pd.DataFrame({"date": days, "open": [10.0] * n, "close": [10.1] * n, "high": [10.2] * n, "low": [9.9] * n,
                         "volume": [10_000.0] * n, **columns})


def banned(*_, **__):
    raise ConnectionError("push2 disconnected")


def index_bars(*_):
    """What ``core.market.tencent_bars.index_bars`` answers: day, open, high, low, close, shares, yuan."""
    return [(day, 10.0, 10.2, 9.9, 10.1, 10_000.0, 1e5) for day in DATES]


def history(*_, **__):
    """What ``core.market.tencent_bars.daily_rows`` answers."""
    return History([Row(day, 10.0, 10.2, 9.9, 10.1, 10_000.0, 1e5, 0.5, {}) for day in DATES], False, ())


def use(monkeypatch, yahoo=None, tencent_index=None, tencent=None, **functions):
    monkeypatch.setitem(sys.modules, "akshare", SimpleNamespace(**functions))
    monkeypatch.setitem(sys.modules, "yfinance", SimpleNamespace(download=yahoo or banned))
    monkeypatch.setattr(loader.tencent_bars, "index_bars", tencent_index or banned)
    monkeypatch.setattr(loader.tencent_bars, "daily_rows", tencent or banned)


class OfYahoo(DataLoader):
    """An index through yfinance: no run asks it any more, but ``core.market.closes`` reads the closes of shares by the same function."""

    def _fetch_index_abroad(self, sym, start_date, end_date):
        return loader._Fetched(loader._no_idle_days(self._fetch_yahoo_daily("^GSPC", start_date, end_date, "")), "yfinance")


def yahoo_frame(closes):
    index = pd.DatetimeIndex(pd.to_datetime(["2024-01-29", "2024-01-30", "2024-01-31"]), name="Date")
    return pd.DataFrame({key: closes for key in ("Open", "High", "Low", "Close")} | {"Volume": [5.0e7] * 3}, index=index)


def test_a_renamed_akshare_function_is_called_and_keeps_its_source_id(monkeypatch):
    use(monkeypatch, stock_zh_a_hist_em=em)
    frame = DataLoader().get_daily("SHA:600519", "2024-01-01", "2024-01-31", adjust="")
    assert frame.attrs["source"] == "akshare.stock_zh_a_hist" and frame["volume"].tolist() == [10_000.0, 10_000.0]


@pytest.mark.parametrize("ticker,tencent", [("SHA:600519", "sh600519"), ("SHE:000001", "sz000001"), ("SHA:510300", "sh510300"),
                                            ("HKG:00700", "hk00700")])
def test_tencent_is_asked_first_for_traded_prices_and_eastmoney_when_it_fails(monkeypatch, ticker, tencent):
    calls = []

    def tx(symbol, start, end, **options):
        calls.append((symbol, start, end, options["adjust"]))
        return history()

    east = {name: lambda name=name, **asked: calls.append((name, asked["adjust"])) or em()
            for name in ("stock_zh_a_hist", "fund_etf_hist_em", "stock_hk_hist")}
    use(monkeypatch, tencent=tx, **east)
    frame = DataLoader().get_daily(ticker, "2024-01-01", "2024-01-31", adjust="")
    assert calls == [(tencent, "2024-01-01", "2024-01-31", "")] and frame.attrs["source"] == "tencent.newfqkline"
    assert frame["volume"].tolist() == [10_000.0, 10_000.0]

    calls.clear()
    use(monkeypatch, **east)
    frame = DataLoader().get_daily(ticker, "2024-01-01", "2024-01-31", adjust="")
    assert len(calls) == 1 and calls[0][1] == "" and frame.attrs["source"] == f"akshare.{calls[0][0]}"


@pytest.mark.parametrize("adjust", ["", "qfq"])
@pytest.mark.parametrize("ticker", ["IDX:000300", "IDX:399006"])
def test_tencent_answers_for_mainland_indices(monkeypatch, ticker, adjust):
    calls = []
    use(monkeypatch, index_zh_a_hist=banned, tencent_index=lambda *asked: calls.append(asked) or index_bars())
    frame = DataLoader().get_daily(ticker, "2024-01-01", "2024-01-31", adjust=adjust)
    assert calls == [(ticker[4:], "2024-01-01", "2024-01-31")]
    assert frame.attrs["source"] == "tencent.newfqkline" and frame.attrs["volume_unit"] == "shares"
    assert frame.iloc[0][["open", "high", "low", "close", "volume", "amount"]].tolist() == [10.0, 10.2, 9.9, 10.1, 10_000.0, 1e5]


SPX = [("2016-11-23", 2204.72), ("2016-11-24", 2204.72), ("2016-11-25", 2213.35)]            # Sina has a bar of Thanksgiving


def sina_bars(rows=SPX):
    return pd.DataFrame({name: [close for _, close in rows] for name in ("open", "high", "low", "close")} | {"volume": 1e9, "amount": None},
                        index=pd.DatetimeIndex([day for day, _ in rows], name="date"))


@pytest.mark.parametrize("ticker, first, second", [
    ("IDX:SPX", ("tencent", "us.INX"), ("sina", ".INX")), ("IDX:IXIC", ("sina", ".IXIC"), ("tencent", "us.IXIC")),
    ("IDX:DJIA", ("sina", ".DJI"), ("tencent", "us.DJI")), ("IDX:HSI", ("tencent", "hkHSI"), None), ("IDX:HSTECH", ("tencent", "hkHSTECH"), None)])
def test_an_index_of_hong_kong_or_the_us_comes_from_tencent_or_sina_and_never_from_yahoo(monkeypatch, ticker, first, second):
    asked, silent = [], set()

    def tencent(symbol, start, end, **options):
        asked.append(("tencent", symbol))
        assert options == {"lenient": True, "widen": True} and (start, end) == ("2016-11-01", "2016-11-30")
        if "tencent" in silent:
            raise ConnectionError("tencent is silent")
        return History([Row(day, *[close] * 4, 1e9, None, None, {}) for day, close in SPX], False, ())

    def sina(symbol):
        asked.append(("sina", symbol))
        if "sina" in silent:
            raise ConnectionError("sina is silent")
        return sina_bars()
    use(monkeypatch, yahoo=lambda *_, **__: pytest.fail("Yahoo was asked"), tencent=tencent)
    monkeypatch.setattr(loader.sources, "sina_us_bars", sina)
    names = {"tencent": "tencent.newfqkline", "sina": "sina.us_daily"}

    def got():
        frame = DataLoader().get_daily(ticker, "2016-11-01", "2016-11-30")
        assert frame["close"].iloc[[0, -1]].tolist() == [2204.72, 2213.35]
        assert len(frame) == (2 if ticker in ("IDX:SPX", "IDX:IXIC", "IDX:DJIA") else 3), "a bar of a day the US was closed is none"
        return frame.attrs["source"]
    assert got() == names[first[0]] and asked == [first]
    silent.add(first[0])
    asked.clear()
    if second is None:
        with pytest.raises(ConnectionError, match="is silent"):
            got()
        return
    assert got() == names[second[0]] and asked == [first, second]


def test_an_index_nobody_has_is_the_first_sources_error(monkeypatch):
    use(monkeypatch, index_zh_a_hist=banned, tencent_index=lambda *_: [])
    with pytest.raises(ConnectionError, match="push2"):
        DataLoader().get_daily("IDX:000300", "2024-01-01", "2024-01-31")


def test_a_tencent_that_never_answers_is_given_up_in_time(monkeypatch):
    release, began = threading.Event(), time.monotonic()
    monkeypatch.setattr(loader, "TENCENT_LIMIT", 0.2)
    use(monkeypatch, index_zh_a_hist=banned, tencent_index=lambda *_: release.wait(20))
    try:
        with pytest.raises(ConnectionError, match="push2"):
            DataLoader().get_daily("IDX:000300", "2024-01-01", "2024-01-31")
        assert time.monotonic() - began < 5
        assert loader.EASTMONEY_LIMIT + 8.0 < 20.0, "both together end before the comparison index's caller stops waiting"
    finally:
        release.set()


def test_bars_cached_under_the_old_source_are_still_read(monkeypatch, tmp_path):
    """Until 2026-12-24 the second source of an index was Sina's: what it brought stays usable, under its own name."""
    store = DataStore(str(tmp_path / "bars.sqlite"))
    old = DataLoader()._standardize(plain())
    store.save_daily("IDX:000300", old, adjust="", fetched_at="2024-02-02T18:00:00+08:00")
    store.record_download("IDX:000300", "", "2024-01-30", "2024-01-31", "2024-02-02T18:00:00+08:00", source="akshare.index_zh_daily_sina")
    use(monkeypatch)                                                  # nobody answers
    repo = BarRepository(store=store, now=lambda: pd.Timestamp("2024-03-01 18:00"))
    frame, provenance = repo.load("IDX:000300", "2024-01-30", "2024-01-31")
    assert provenance.cached and provenance.source == "akshare.index_zh_daily_sina" and len(frame) == 2


@pytest.mark.parametrize("adjust", ["", "qfq", "hfq"])
def test_yahoo_never_stands_in_for_the_prices_of_hong_kong(monkeypatch, adjust):
    """Yahoo's prices are divided by later splits and lowered for shares in kind: they are not the traded ones."""
    calls = []
    use(monkeypatch, stock_hk_hist=banned, yahoo=lambda code, **_: calls.append(code) or yahoo_frame([300.0] * 3))
    with pytest.raises(ConnectionError, match="push2"):
        DataLoader().get_daily("HKG:00700", "2024-01-01", "2024-01-31", adjust=adjust)
    assert calls == []


def test_the_first_error_is_reported_when_both_fail(monkeypatch):
    def refused(*_, **__):
        raise ConnectionError("tencent refused")
    use(monkeypatch, tencent=refused, stock_zh_a_hist=banned)
    with pytest.raises(ConnectionError, match="tencent refused"):
        DataLoader().get_daily("SHA:600519", "2024-01-01", "2024-01-31")


@pytest.mark.parametrize("silent, source", [(None, "tencent.newfqkline"), ("tencent", "akshare.stock_zh_a_hist")])
def test_the_cache_records_the_provider_that_answered(monkeypatch, tmp_path, silent, source):
    use(monkeypatch, tencent=None if silent else history, stock_zh_a_hist=em)
    repo = BarRepository(store=DataStore(str(tmp_path / "bars.sqlite")), now=lambda: pd.Timestamp("2024-03-01 18:00"))
    _, first = repo.load("SHA:600519", "2024-01-30", "2024-01-31", adjust="")
    _, second = repo.load("SHA:600519", "2024-01-30", "2024-01-31", adjust="")
    assert first.source == second.source == source and second.cached


def test_yahoos_latest_day_without_prices_is_left_out_but_a_hole_is_refused(monkeypatch):
    nan = float("nan")
    use(monkeypatch, yahoo=lambda code, **_: yahoo_frame([190.0, 191.0, nan]))
    assert [str(day.date()) for day in OfYahoo().get_daily("IDX:SPX", "2024-01-01", "2024-01-31").index] == ["2024-01-29", "2024-01-30"]
    use(monkeypatch, yahoo=lambda code, **_: yahoo_frame([190.0, nan, 191.0]))
    with pytest.raises(DataQualityError):
        OfYahoo().get_daily("IDX:SPX", "2024-01-01", "2024-01-31")


@pytest.mark.parametrize("missing", ["Open", "High", "Low", "Close"])
def test_yahoos_latest_day_with_only_some_prices_has_no_bar_yet(monkeypatch, missing):
    nan = float("nan")
    partial, hole = yahoo_frame([190.0] * 3), yahoo_frame([190.0] * 3)
    partial.loc[partial.index[-1], missing] = nan
    hole.loc[hole.index[1], missing] = nan
    use(monkeypatch, yahoo=lambda code, **_: partial.copy())
    assert [str(day.date()) for day in OfYahoo().get_daily("IDX:SPX", "2024-01-01", "2024-01-31").index] == ["2024-01-29", "2024-01-30"]
    use(monkeypatch, yahoo=lambda code, **_: hole.copy())
    with pytest.raises(DataQualityError):                            # a price missing on an earlier day is bad data
        OfYahoo().get_daily("IDX:SPX", "2024-01-01", "2024-01-31")
    partial.loc[partial.index[1], missing] = nan
    use(monkeypatch, yahoo=lambda code, **_: partial.copy())
    with pytest.raises(DataQualityError):                            # only the latest day may be unfinished
        OfYahoo().get_daily("IDX:SPX", "2024-01-01", "2024-01-31")
    with pytest.raises(ValueError, match=r"没有 \^GSPC"):
        use(monkeypatch, yahoo=lambda code, **_: partial.iloc[-1:].copy())
        OfYahoo().get_daily("IDX:SPX", "2024-01-01", "2024-01-31")


@pytest.mark.parametrize("missing", range(1, 5), ids=["open", "high", "low", "close"])
def test_a_stocks_latest_day_with_only_some_prices_has_no_bar_yet_and_an_earlier_one_comes_from_tencent(monkeypatch, missing):
    market = FakeMarket(monkeypatch)
    days = ["2024-01-29", "2024-01-30", "2024-01-31"]
    rows = [[day, 190.0, 192.0, 189.0, 191.0, 5e7] for day in days]
    rows[2][missing] = None
    market.exchanges["TEST"] = "OQ"
    market.yahoo["TEST"] = yahoo_answer("TEST", rows)
    asked = lambda: DataLoader(now=clock("2024-02-01 09:00")).get_daily("TEST", "2024-01-01", "2024-01-31", adjust="")        # noqa: E731
    assert [str(day.date()) for day in asked().index] == days[:2]
    rows[1][missing] = None                                           # a hole: nothing is made up,
    market.yahoo["TEST"] = yahoo_answer("TEST", rows)
    assert [str(day.date()) for day in asked().index] == days[:1]
    market.tencent["usTEST.OQ"] = rows_of(days[:2], close=190.5)      # and Tencent's bar stands in when there is one
    assert asked()["close"].tolist() == [191.0, 190.5]


# -- the pause after a dropped connection ------------------------------------------------------------

class Eastmoney:
    """Eastmoney and its fallbacks; ``up`` says whether Eastmoney answers, ``asked`` who was asked, in order."""

    def __init__(self, monkeypatch):
        self.asked, self.up, self.error, self.others_up = [], False, ConnectionError("push2 disconnected"), True
        self.now = 1000.0
        monkeypatch.setattr(DataLoader, "eastmoney_pause", EastmoneyPause(clock=lambda: self.now))
        names = ("stock_zh_a_hist", "fund_etf_hist_em", "index_zh_a_hist", "stock_hk_hist")
        use(monkeypatch, yahoo=self.fallback("yahoo", lambda: yahoo_frame([300.0] * 3)),
            tencent=self.fallback("tencent", history), tencent_index=self.fallback("tencent index", index_bars),
            **{name: self.eastmoney for name in names})

    def eastmoney(self, **_):
        self.asked.append("eastmoney")
        if not self.up:
            raise self.error
        return em()

    def fallback(self, name, answer):
        def call(*_, **__):
            self.asked.append(name)
            if not self.others_up:
                raise ValueError(f"{name} has nothing")
            return answer()
        return call

    def ask(self, ticker="IDX:000300", adjust=""):
        self.asked.clear()
        try:
            return DataLoader().get_daily(ticker, "2024-01-01", "2024-01-31", adjust=adjust).attrs["source"]
        finally:
            self.last = tuple(self.asked)


@pytest.fixture
def eastmoney(monkeypatch):
    return Eastmoney(monkeypatch)


def test_after_a_dropped_connection_eastmoney_is_left_alone_for_thirty_seconds(eastmoney):
    assert eastmoney.ask() == "tencent.newfqkline" and eastmoney.last == ("eastmoney", "tencent index")
    eastmoney.now += 29
    for ticker, other in (("IDX:000300", "tencent index"), ("IDX:399006", "tencent index"), ("SHA:600519", "tencent"), ("SHA:510300", "tencent"),
                          ("HKG:00700", "tencent")):
        eastmoney.ask(ticker)
        assert eastmoney.last == (other,), "one server for all of Eastmoney's daily bars, so one pause"
    eastmoney.now += 1
    eastmoney.up = True
    assert eastmoney.ask() == "akshare.index_zh_a_hist" and eastmoney.last == ("eastmoney",)


def test_a_stock_nobody_else_has_is_asked_for_at_eastmoney_during_the_pause_too(eastmoney):
    eastmoney.ask()
    eastmoney.others_up = False
    for ticker in ("SHA:600519", "HKG:00700"):
        with pytest.raises(ValueError, match="tencent has nothing"):
            eastmoney.ask(ticker)
        assert eastmoney.last == ("tencent", "eastmoney")
    eastmoney.up = True
    assert eastmoney.ask("HKG:00700") == "akshare.stock_hk_hist"
    assert eastmoney.ask() == "akshare.index_zh_a_hist", "it answers again: the pause is over for everybody"


def test_the_pause_doubles_up_to_ten_minutes_and_an_answer_ends_it(eastmoney):
    for seconds in (30, 60, 120, 240, 480, 600, 600):
        eastmoney.ask()
        assert eastmoney.last == ("eastmoney", "tencent index")
        eastmoney.now += seconds - 1
        eastmoney.ask()
        assert eastmoney.last == ("tencent index",), seconds
        eastmoney.now += 1
    eastmoney.up = True
    eastmoney.ask()
    eastmoney.up = False
    eastmoney.ask()
    eastmoney.now += 30
    eastmoney.ask()
    assert eastmoney.last == ("eastmoney", "tencent index"), "after an answer it starts from thirty seconds again"


def test_requests_that_were_dropped_together_count_once():
    now = [0.0]
    pause = EastmoneyPause(clock=lambda: now[0])
    for _ in range(6):
        pause.dropped()
    now[0] = 29.9
    assert pause.active
    now[0] = 30.0
    assert not pause.active
    pause.dropped()
    now[0] = 89.0
    assert pause.active
    pause.reset()
    assert not pause.active


def test_an_answer_that_cannot_be_used_does_not_start_a_pause(eastmoney):
    eastmoney.error = ValueError("no rows")
    eastmoney.ask()
    eastmoney.ask()
    assert eastmoney.last == ("eastmoney", "tencent index")


def test_when_the_fallback_fails_too_eastmoney_is_asked_after_all_and_its_error_reported(eastmoney):
    eastmoney.ask()
    eastmoney.others_up = False
    with pytest.raises(ConnectionError, match="push2"):
        eastmoney.ask()
    assert eastmoney.last == ("tencent index", "eastmoney")
    eastmoney.up = True
    assert eastmoney.ask() == "akshare.index_zh_a_hist"


def test_an_eastmoney_that_accepts_and_never_answers_is_left_in_time_for_the_fallback(eastmoney, monkeypatch):
    release, began = threading.Event(), time.monotonic()
    monkeypatch.setattr(loader, "EASTMONEY_LIMIT", 0.2)
    monkeypatch.setattr(eastmoney, "up", True)
    akshare = sys.modules["akshare"]
    for name in ("index_zh_a_hist", "stock_hk_hist"):
        monkeypatch.setattr(akshare, name, lambda **_: eastmoney.asked.append("eastmoney") or release.wait(20))
    try:
        assert eastmoney.ask() == "tencent.newfqkline" and eastmoney.last == ("eastmoney", "tencent index")
        assert DataLoader.eastmoney_pause.active, "the pause begins now, not when the request finally ends"
        assert eastmoney.ask() == "tencent.newfqkline" and eastmoney.last == ("tencent index",)
        eastmoney.others_up = False
        with pytest.raises(ValueError, match="tencent has nothing"):
            eastmoney.ask("HKG:00700")                           # nobody else has these prices
        assert eastmoney.last == ("tencent", "eastmoney") and time.monotonic() - began < 5
    finally:
        release.set()


# -- a mainland index ----------------------------------------------------------------------------------

class Kline:
    """push2his: one answer per request; ``asked`` is what was requested."""

    def __init__(self, monkeypatch, lines=("2024-01-30,10,10.1,10.2,9.9,100,100000,1,2,0.2,0.5",)):
        self.asked, self.lines = [], lines
        monkeypatch.setattr("requests.get", self.get)

    def get(self, url, params=None, timeout=None):
        self.asked.append((url, params, timeout))
        return SimpleNamespace(raise_for_status=lambda: None, json=lambda: {"data": {"klines": list(self.lines)} if self.lines else None})


def whole_list(**_):
    raise AssertionError("akshare reads Eastmoney's whole list of indices first")


@pytest.mark.parametrize("ticker, secid", [("IDX:000001", "1.000001"), ("IDX:000300", "1.000300"), ("IDX:399006", "0.399006")])
def test_an_index_is_one_request_and_not_the_list_of_all_indices(monkeypatch, ticker, secid):
    kline = Kline(monkeypatch)
    use(monkeypatch, index_zh_hist_em=whole_list)
    frame = DataLoader().get_daily(ticker, "2024-01-01", "2024-01-31")
    (url, params, timeout), = kline.asked
    assert url == loader.EASTMONEY_KLINE and timeout and (params["secid"], params["beg"], params["end"], params["fqt"]) == (
        secid, "20240101", "20240131", "0")
    row = frame.iloc[0]
    assert [row[name] for name in ("open", "close", "high", "low", "volume", "amount", "pct_change")] == [10, 10.1, 10.2, 9.9, 10_000, 100_000, 2]
    assert frame.attrs["source"] == "akshare.index_zh_a_hist"


def test_three_indices_at_once_are_three_requests(monkeypatch):
    kline = Kline(monkeypatch)
    use(monkeypatch, index_zh_hist_em=whole_list)
    threads = [threading.Thread(target=DataLoader().get_daily, args=(ticker, "2024-01-01", "2024-01-31"))
               for ticker in ("IDX:000001", "IDX:000300", "IDX:399006")]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(10)
    assert len(kline.asked) == 3


def test_an_index_without_rows_comes_from_tencent(monkeypatch):
    kline = Kline(monkeypatch, lines=())
    use(monkeypatch, index_zh_hist_em=whole_list, tencent_index=index_bars)
    assert DataLoader().get_daily("IDX:000300", "2024-01-01", "2024-01-31").attrs["source"] == "tencent.newfqkline"
    assert len(kline.asked) == 1 and not DataLoader.eastmoney_pause.active


# -- what counts as no answer --------------------------------------------------------------------------

def test_a_page_instead_of_json_is_an_answer_and_no_failed_connection(eastmoney):
    import requests
    eastmoney.error = requests.exceptions.JSONDecodeError("Expecting value", "<html>", 0)
    assert isinstance(eastmoney.error, OSError) and classify(eastmoney.error) == ERR_PARSE
    assert classify(requests.exceptions.ConnectionError()) == ERR_CONNECTION
    eastmoney.ask()
    eastmoney.ask()
    assert eastmoney.last == ("eastmoney", "tencent index")


# -- yfinance's own memory -----------------------------------------------------------------------------

def test_a_recent_range_is_never_answered_from_yfinances_memory(monkeypatch):
    """Like yfinance 1.8: a range whose end lies in the past is kept for as long as the process lives."""
    kept, now = {}, ["2024-02-01T14:00:00+08:00"]
    listed = [2]                                      # sessions Yahoo has: the last one comes later

    def download(symbol, start, end, **_):
        frame = yahoo_frame([10.0, 10.1, 10.2]).iloc[:listed[0]]
        if pd.Timestamp(end) <= pd.Timestamp(now[0]).tz_localize(None):
            return kept.setdefault((symbol, start, end), frame).copy()
        return frame.copy()
    use(monkeypatch, yahoo=download)

    def last(end="2024-01-31"):
        loader_ = OfYahoo(now=lambda: pd.Timestamp(now[0]).to_pydatetime())
        return str(loader_.get_daily("IDX:SPX", "2024-01-01", end).index[-1].date())
    assert last() == "2024-01-30"
    listed[0] = 3
    assert last() == "2024-01-31" and last("2024-01-30") == "2024-01-30", "and nothing past the range"


def test_a_loader_with_other_provider_calls_has_a_pause_of_its_own(eastmoney):
    class Other(DataLoader):
        pass

    eastmoney.ask()
    assert DataLoader().eastmoney_pause is DataLoader().eastmoney_pause and DataLoader().eastmoney_pause.active
    assert not Other().eastmoney_pause.active


def test_yahoo_is_not_part_of_the_pause(monkeypatch, eastmoney):
    eastmoney.others_up = False
    with pytest.raises(ValueError):
        eastmoney.ask("IDX:SPX")
    eastmoney.up = True
    eastmoney.ask()
    assert eastmoney.last == ("eastmoney",)
