"""What the data page shows: the list of what is stored, the bars of one instrument and its checks; also the demo's and the lab's (offline)."""
import json

import numpy as np
import pandas as pd
import pytest

from backtesting.contracts import CorporateAction
from backtesting.data.catalogue import adjusted_preview, catalogue, quality, quality_of, series, series_of, source_name
from backtesting.data.store import DataStore
from backtesting.demo import DemoDataError, demo_market
from backtesting.storage import for_reading
from core.lab_data import cached_records
from tests.fake_market import DAYS, END, EX_DATE, START, TICKER, World, rows_of, wave

ITEM = {"ticker", "name", "market", "kind", "first", "last", "bars", "adjust", "expected", "missing", "halted", "up_to_date", "status", "problems", "events", "source",
        "fetched_at", "runs", "gaps", "choose", "unasked", "word", "keep"}
SERIES = {"ticker", "name", "currency", "stored", "dates", "open", "high", "low", "close", "volume", "factor", "share_factor", "events", "source",
          "provisional_last", "indicators", "adjusted_only", "note", "events_known"}
EVENT = {"date", "kind", "text", "cash_per_share", "share_ratio", "price_factor", "paid_on", "checked", "child"}


@pytest.fixture
def world(monkeypatch, tmp_path):
    found = World(monkeypatch, tmp_path)
    found.path = tmp_path / "bars.db"
    return found


def plain(answer):
    """It must be JSON as it is: no numpy number, no NaN."""
    return json.loads(json.dumps(answer, allow_nan=False)) == json.loads(json.dumps(answer))


def test_a_downloaded_stock_in_the_list(world):
    world.load(end="2024-07-01")                 # a Monday evening
    (item,) = catalogue(world.store, {TICKER: 3}, world.moment)
    days = [day for day in DAYS if START <= day <= "2024-07-01"]
    assert set(item) == ITEM and plain(item)
    assert (item["ticker"], item["market"], item["kind"], item["first"], item["last"], item["bars"]) == (TICKER, "CN", "stock", START, "2024-07-01", len(days))
    assert (item["expected"], item["missing"], item["gaps"], item["up_to_date"]) == (len(days), 0, [], True)
    assert (item["status"], item["problems"], item["events"], item["source"], item["runs"], item["adjust"]) == ("ok", 0, 1, "腾讯财经", 3, "none")


def test_what_is_missing_is_a_list_of_stretches_the_longest_first(world):
    lost = ["2024-02-01", *[day for day in DAYS if "2024-03-04" <= day <= "2024-03-15"]]
    world.fill(tencent=dict.fromkeys(lost))
    world.market.silent.add("sina")
    world.load()
    (item,) = catalogue(world.store, now=world.moment)
    assert (item["missing"], item["halted"]) == (11, 0) and item["gaps"] == [{"from": "2024-03-04", "to": "2024-03-15", "days": 10}, {"from": "2024-02-01", "to": "2024-02-01", "days": 1}]


def test_a_halt_that_two_sources_have_is_not_missing(world):
    halt = [day for day in DAYS if "2024-03-04" <= day <= "2024-03-15"]
    world.fill(tencent=dict.fromkeys(halt), sina=dict.fromkeys(halt))
    world.load()
    (item,) = catalogue(world.store, now=world.moment)
    assert (item["missing"], item["halted"], item["gaps"], item["status"], item["problems"]) == (0, 10, [], "ok", 0)


def test_the_list_says_when_a_series_is_old_and_when_nobody_checked_it(world):
    world.market.silent.add("sina")
    world.market.tables[("RPT_SHAREBONUS_DET", "600000")] = [{"EX_DIVIDEND_DATE": EX_DATE, "PRETAX_BONUS_RMB": 20}]
    world.load()
    (item,) = catalogue(world.store, now=world.moment)
    assert item["status"] == "unknown" and item["problems"] == 0
    world.later(days=9)
    assert catalogue(world.store, now=world.moment)[0]["up_to_date"] is False


def test_an_imported_adjusted_series_is_listed_as_what_it_is(world):
    frame = pd.DataFrame(5.0, index=pd.bdate_range("2024-01-02", periods=5, name="date"), columns=["open", "high", "low", "close", "volume"])
    world.store.save_daily("SHA:510300", frame, "qfq")
    world.store.record_coverage("SHA:510300", "qfq", "2024-01-02", "2024-01-08")
    (item,) = catalogue(world.store, now=world.moment)
    assert (item["adjust"], item["status"], item["problems"], item["source"], item["kind"]) == ("qfq", "unknown", 0, "自己导入的 CSV", "etf")
    assert series(world.store, "SHA:510300", now=world.moment)["dates"] == [], "it holds no traded prices"
    assert adjusted_preview(world.store, "SHA:510300", "qfq")["close"].tolist() == [5.0] * 5 and adjusted_preview(world.store, "SHA:510300", "hfq").empty


def test_the_bars_of_one_instrument_with_the_factor_of_every_day(world):
    market = world.load()
    answer = series(world.store, TICKER, now=world.moment)
    assert set(answer) == SERIES and plain(answer) and answer["stored"] == {"first": START, "last": END} and answer["currency"] == "CNY"
    np.testing.assert_allclose(answer["factor"], market.factors, atol=1e-8)
    assert answer["close"] == market.raw["close"].round(4).tolist() and answer["volume"][0] == 10_000_000 and answer["source"] == "腾讯财经"
    (event,) = answer["events"]
    before = wave("2024-04-09")
    assert set(event) == EVENT and (event["date"], event["kind"], event["text"], event["cash_per_share"]) == (EX_DATE, "cash", "每股分红 2 元", 2.0)
    assert event["price_factor"] == pytest.approx((before - 2) / before, abs=1e-8)
    part = series(world.store, TICKER, "2024-05-01", "2024-05-31", world.moment)
    assert part["dates"][0] == "2024-05-06" and part["events"] == [] and set(part["factor"]) == {1.0}
    assert series(world.store, TICKER, "2030-01-01", now=world.moment)["dates"] == []


def test_a_stock_that_is_not_stored(world, tmp_path):
    assert series(world.store, "SHA:600519", now=world.moment)["stored"] is None and quality(world.store, "SHA:600519", world.moment)["status"] == "unknown"
    with for_reading():
        absent = DataStore(str(tmp_path / "none" / "bars.db"))
    assert catalogue(absent) == [] and series(absent, "SHA:600519")["dates"] == [] and quality(absent, "SHA:600519")["checks"] == []
    assert not (tmp_path / "none").exists(), "looking makes no file"


def test_the_checks_of_one_instrument_with_the_second_source(world):
    world.fill(sina={"2024-05-06": world.closes["2024-05-06"] + 0.3})
    world.load()
    answer = quality(world.store, TICKER, world.moment)
    assert plain(answer) and set(answer) == {"ticker", "status", "checked_at", "checks", "second_source", "imported"} and answer["status"] == "warn" and answer["checked_at"]
    assert {check["id"] for check in answer["checks"]} >= {"sessions", "moves", "events", "second_source", "scale", "fresh"}
    more = {"events": {"notes"}, "moves": {"days"}}
    assert all({"id", "status", "title", "text", "count", "dates"} | more.get(check["id"], set()) == set(check) for check in answer["checks"])
    second = answer["second_source"]
    days = len([day for day in DAYS if START <= day <= END])
    assert (second["name"], second["days"], second["same"], second["more"]) == ("新浪财经", days, round((days - 1) / days, 6), 0)
    assert second["differences"][0]["date"] == "2024-05-06" and second["differences"][0]["field"] == "收盘价"


def test_looking_neither_writes_nor_asks(world):
    world.load()
    world.market.asked.clear()
    before = world.path.read_bytes()
    with for_reading():
        store = DataStore(str(world.path))
        catalogue(store, now=world.moment), series(store, TICKER, now=world.moment), quality(store, TICKER, world.moment), adjusted_preview(store, TICKER, "qfq")
    assert world.path.read_bytes() == before and world.market.asked == []


def test_the_table_of_an_adjustment_is_worked_out(world):
    market = world.load()
    for mode in ("qfq", "hfq", ""):
        np.testing.assert_allclose(adjusted_preview(world.store, TICKER, mode)["close"], market.frame(mode)["close"])


def test_names_of_sources():
    assert source_name("import+tencent.newfqkline") == "自己导入的 CSV、腾讯财经" and source_name("akshare.stock_zh_a_hist+akshare.fund_etf_hist_em") == "东方财富"
    assert [source_name(name) for name in ("tencent.newfqkline", "yfinance.unsplit", "import", None, "my.own")] == ["腾讯财经", "雅虎财经", "自己导入的 CSV", "来源没有记录", "my.own"]


# -- the demo --------------------------------------------------------------------------------------------------

def test_a_day_on_which_the_holder_got_nothing_is_no_dividend(world):
    """600734: the exchange lowered the reference price for the shares the creditors got."""
    world.load()
    stored = world.store.load_actions(TICKER)
    unpaid = CorporateAction("2024-05-16", reference_factor=0.43, kinds=("unpaid",), sources=("sina",))
    world.store.save_actions(TICKER, stored["start"], stored["end"], [*stored["actions"], unpaid], fetched_at=stored["fetched_at"], rules=stored["rules"])
    paid, nothing = series(world.store, TICKER, now=world.moment)["events"]
    assert (paid["kind"], nothing["kind"], nothing["cash_per_share"], nothing["price_factor"]) == ("cash", "unpaid", 0, 1) and "没有收到" in nothing["text"]


def test_the_demo_has_the_same_shapes_from_invented_bars():
    now = pd.Timestamp("2026-12-24 20:00", tz="Asia/Shanghai").to_pydatetime()
    market = demo_market("sha:demo", "2024-01-02", "2024-12-31", warmup_bars=30, now=now)
    assert market.ticker == "SHA:DEMO" and market.raw.index[30] >= pd.Timestamp("2024-01-02") and market.actions == [] and market.facts.lot == 100
    assert [(check.id, check.status) for check in market.checks] == [("demo", "unknown")]
    answer = series_of(market, "CNY")
    assert set(answer) == SERIES and plain(answer) and len(answer["dates"]) == len(market.raw) and set(answer["factor"]) == {1.0} and answer["source"] is None
    checked = quality_of(market)
    assert checked["status"] == "unknown" and checked["checks"][0]["text"] == "演示数据，不核对" and checked["second_source"] is None
    for ticker, start in (("IDX:000300", "2024-01-02"), ("SHA:DEMO", "2026-12-24")):
        with pytest.raises(DemoDataError):
            demo_market(ticker, start, "2027-12-31", now=now)


# -- the lab ---------------------------------------------------------------------------------------------------

def test_the_lab_works_an_adjustment_out_of_the_traded_prices(world):
    market = world.load()
    records = cached_records([TICKER], START, END, "qfq", world.path)
    np.testing.assert_allclose([row["close"] for row in records], market.frame("qfq")["close"])
    assert [row["close"] for row in cached_records([TICKER], START, END, "", world.path)] == market.raw["close"].tolist()


def test_the_lab_refuses_an_adjustment_without_the_events(world):
    world.repo.load(TICKER, START, END, adjust="")
    with pytest.raises(ValueError, match="不能复权"):
        cached_records([TICKER], START, END, "qfq", world.path)
    assert len(cached_records([TICKER], START, END, "", world.path))


def test_the_lab_names_the_way_on_for_bars_of_an_earlier_version(world):
    """GET a stock whose rows were adjusted by the source: neither used, nor called missing."""
    from tests.backtesting.test_store_v3 import written_by_the_old_one
    written_by_the_old_one(str(world.path), [(TICKER, "qfq", "2024-01-02", "2024-05-31", "akshare.stock_zh_a_hist", 10.0), ("US:LRCX", "", "2024-01-02", "2024-05-31", "yfinance", 40.0)])
    before = world.path.read_bytes()
    for ticker, adjust in ((TICKER, "qfq"), (TICKER, ""), ("LRCX", "")):
        with pytest.raises(ValueError, match="是旧版本存的.*重新下载"):
            cached_records([ticker], "2024-01-02", "2024-05-31", adjust, world.path)
    with pytest.raises(ValueError, match="所选区间缺少"):
        cached_records(["SHA:600000" if TICKER != "SHA:600000" else "SHA:600519"], "2024-01-02", "2024-05-31", "", world.path)
    assert world.path.read_bytes() == before


# -- many stocks -----------------------------------------------------------------------------------------------

def many(store, count=40):
    """``count`` stocks with a year of bars each, a download recorded for each."""
    frame = pd.DataFrame(10.0, index=pd.DatetimeIndex([day for day in DAYS], name="date"), columns=["open", "high", "low", "close", "volume"])
    for number in range(count):
        ticker = f"SHE:{number + 1:06d}"
        store.save_daily(ticker, frame, "")
        store.record_download(ticker, "", DAYS[0], DAYS[-1], fetched_at="2024-08-02T20:00:00+08:00", source="tencent.newfqkline")


def test_the_list_is_read_with_one_connection_however_long_it_is(world, monkeypatch):
    """By the work, not by the clock: 606 connections for 200 stocks were the reason for seconds."""
    import sqlite3
    many(world.store)
    opened, real, read, asked = [], sqlite3.connect, [], []

    def note(sql):
        asked.append(sql)
        if "GROUP_CONCAT(date)" in sql and "'SHE:" in sql:
            read.append(sql)

    def connect(*args, **kwargs):
        opened.append(args[0])
        conn = real(*args, **kwargs)
        conn.set_trace_callback(note)
        return conn
    monkeypatch.setattr(sqlite3, "connect", connect)
    with for_reading():
        store = DataStore(str(world.path))
        first = catalogue(store, now=world.moment)
        about_bars = [path for path in opened if "bars.db" in str(path)]
        assert len(first) == 40 and len(about_bars) <= 3 and len(read) == 40
        opened.clear(), read.clear(), asked.clear()
        assert catalogue(DataStore(str(world.path)), now=world.moment) == first
        assert read == [], "the days are not read again until something changes"
        assert len(asked) <= 15, "and what is asked does not grow with the list: each question waits for its turn beside a run"
    world.store.save_daily("SHE:000001", pd.DataFrame(11.0, index=pd.DatetimeIndex(["2024-08-01"], name="date"), columns=["open", "high", "low", "close", "volume"]), "",
                           fetched_at="2024-08-01T20:00:00+08:00")
    world.store.record_download("SHE:000001", "", DAYS[0], "2024-08-01", fetched_at="2024-08-02T21:00:00+08:00", source="tencent.newfqkline")
    read.clear()
    again = {item["ticker"]: item for item in catalogue(world.store, now=world.moment)}
    assert again["SHE:000001"]["last"] == "2024-08-01" and again["SHE:000001"]["bars"] == len(DAYS) + 1 and len(read) == 1, "one was downloaded, one is read"


def test_the_list_forgets_what_was_deleted(world):
    many(world.store, 3)
    assert len(catalogue(world.store, now=world.moment)) == 3
    world.store.delete_symbol("SHE:000002")
    assert [item["ticker"] for item in catalogue(world.store, now=world.moment)] == ["SHE:000001", "SHE:000003"]


def test_names_of_the_lists_are_tidied():
    from backtesting.data.instruments import tidy_name
    assert [tidy_name(name) for name in ("万  科Ａ", "五 粮 液", "＊ST 国华", "Apple  Inc.", "沪深300 ETF", "", None)] == [
        "万科A", "五粮液", "*ST国华", "Apple Inc.", "沪深300 ETF", None, None]


# -- bars of an earlier version -------------------------------------------------------------------------------

def test_old_stocks_are_named_and_come_back_with_one_button(monkeypatch, tmp_path):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from backend.api import backtest, backtest_data
    from backtesting import storage
    from tests.backtesting.test_data_routes import finished
    from tests.backtesting.test_store_v3 import old_file
    monkeypatch.setenv("TRACKER_BACKTEST_DIR", str(tmp_path / "bt"))
    monkeypatch.delenv("TRACKER_DEMO_MODE", raising=False)
    (tmp_path / "bt").mkdir()
    old_file(storage.bars_db_path(), [(TICKER, "qfq", "2024-01-02", "2024-05-31", "akshare.stock_zh_a_hist", 10.0),
                                      ("US:LRCX", "", "2024-01-02", "2024-05-31", "yfinance", 40.0), ("SHE:000002", "", "2024-05-01", "2024-05-31", "import", 8.0)])
    world = World(monkeypatch, tmp_path)
    monkeypatch.setattr(backtest_data, "_clock", lambda: world.moment)
    monkeypatch.setattr(backtest_data, "_UPDATES", None)
    app = FastAPI()
    app.include_router(backtest.router)
    client = TestClient(app)
    before = client.get("/api/backtest/data/catalog").json()
    assert [item["ticker"] for item in before["items"]] == ["SHE:000002"] and [(row["ticker"], row["stored"]) for row in before["old"]] == [(TICKER, False), ("US:LRCX", False)]
    assert before["old_note"]["again"] == 2 and before["old_note"]["rows"] == 2 * 109 and before["old_note"]["text"].startswith("2 只股票是旧版本存的")
    world.store = DataStore(storage.bars_db_path())
    monkeypatch.setattr(backtest_data, "_repository", lambda: world.repo)
    world.market.exchanges["LRCX"] = "OQ"
    days = [str(day.date()) for day in pd.bdate_range("2023-06-01", "2024-06-28")]
    world.market.tencent["usLRCX.OQ"] = rows_of(days, close=400.0, volume=1e6, amount=4e8)
    job = client.post("/api/backtest/data/update", json={"tickers": "old"}).json()
    assert [item["ticker"] for item in job["items"]] == [TICKER, "US:LRCX"]
    done = finished(client, job)
    assert [item["status"] for item in done["items"]] == ["done", "done"], done
    after = client.get("/api/backtest/data/catalog").json()
    assert {item["ticker"] for item in after["items"]} == {TICKER, "US:LRCX", "SHE:000002"} and all(row["stored"] for row in after["old"])
    assert after["old_note"]["again"] == 0 and "可以删除" in after["old_note"]["text"]
    assert min(item["first"] for item in after["items"] if item["ticker"] == TICKER) <= "2023-06-01", "as many years as a new stock"
    assert client.post("/api/backtest/data/update", json={"tickers": "old"}).status_code == 422
    assert client.delete("/api/backtest/data/old").json()["deleted_rows"] == 2 * 109
    last = client.get("/api/backtest/data/catalog").json()
    assert last["old_note"] is None and last["old"] == [] and len(last["items"]) == 3


def test_an_update_of_all_takes_the_old_ones_too(monkeypatch, world, tmp_path):
    from backend.api import backtest_data
    from tests.backtesting.test_store_v3 import written_by_the_old_one
    monkeypatch.setattr(backtest_data, "_open_store", lambda: DataStore(str(world.path)))
    monkeypatch.setattr(backtest_data, "_clock", lambda: world.moment)
    begun = []
    monkeypatch.setattr(backtest_data, "updates", lambda: type("Updates", (), {"start": lambda self, *asked: begun.append(asked)})())
    written_by_the_old_one(str(world.path), [(TICKER, "qfq", "2024-01-02", "2024-05-31", "akshare.stock_zh_a_hist", 10.0)])
    backtest_data._begin_update({"tickers": "all"})
    assert begun == [([TICKER], None, False)], "also when there are only old ones"
    world.load()
    backtest_data._begin_update({"tickers": "all"})
    assert begun[1] == ([TICKER], None, False), "each once"


def test_a_stock_with_only_an_imported_adjusted_series_says_so(world):
    frame = pd.DataFrame(5.0, index=pd.bdate_range("2024-01-02", periods=5, name="date"), columns=["open", "high", "low", "close", "volume"])
    world.store.save_daily("SHA:510300", frame, "hfq")
    world.store.record_coverage("SHA:510300", "hfq", "2024-01-02", "2024-01-08")
    said = series(world.store, "SHA:510300", now=world.moment)
    assert (said["dates"], said["adjusted_only"]) == ([], "hfq") and "只有自己导入的后复权价格" in said["note"]
    assert series(world.store, "SHA:600519", now=world.moment)["note"] is None, "nothing at all is stored"
    world.load()
    assert series(world.store, TICKER, now=world.moment)["note"] is None
