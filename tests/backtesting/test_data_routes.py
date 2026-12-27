"""The routes of the data page: lines, figures, comparison, updates in the background, export and import (backend/api/backtest_data.py), offline."""
import json
import math
import time

import numpy as np
import pandas as pd
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.api import backtest, backtest_data
from backtesting import storage
from backtesting.analyzer import measures
from backtesting.broker.cash_rates import cash_rate
from backtesting.contracts import CorporateAction, MarketData
from backtesting.data import csv_import, holding, lines, store as stores, updates as updates_module
from backtesting.data.store import DataStore
from backtesting.strategies import indicators
from tests.backtesting.shapes import answers_like
from tests.fake_market import DAYS, END, EX_DATE, START, SYMBOL, TICKER, World, rows_of

BASE = "/api/backtest/data"


@pytest.fixture
def world(monkeypatch, tmp_path):
    monkeypatch.setenv("TRACKER_BACKTEST_DIR", str(tmp_path / "bt"))
    monkeypatch.delenv("TRACKER_DEMO_MODE", raising=False)
    found = World(monkeypatch, tmp_path)
    found.store = DataStore(storage.bars_db_path())
    monkeypatch.setattr(backtest_data, "_clock", lambda: found.moment)
    monkeypatch.setattr(backtest_data, "_repository", lambda: found.repo)
    monkeypatch.setattr(backtest_data, "_UPDATES", None)
    return found


@pytest.fixture
def client(world):
    app = FastAPI()
    app.include_router(backtest.router)
    return TestClient(app)


def ok(answer):
    assert answer.status_code == 200, answer.text
    return answer.json()


def refused(answer, status):
    assert answer.status_code == status, answer.text
    return answer.json()["detail"]


# -- the list, one instrument, its checks ------------------------------------------------------------------------------------------

def test_the_answers_have_the_shapes_of_the_contract(client, world):
    world.load()
    for route, path in (("GET /data/catalog", "/catalog"), ("GET /data/series/{ticker}", f"/series/{TICKER}?lines=sma:5"),
                        ("GET /data/stats/{ticker}", f"/stats/{TICKER}"), ("GET /data/quality/{ticker}", f"/quality/{TICKER}")):
        answers_like(route, ok(client.get(BASE + path)))


def test_nothing_stored_is_an_empty_answer_not_an_error(client, world):
    assert ok(client.get(f"{BASE}/catalog")) == {"kept": True, "items": [], "old": [], "old_note": None, "unasked_note": None}
    empty = ok(client.get(f"{BASE}/series/600000?lines=sma:20"))
    assert empty["dates"] == [] and empty["stored"] is None and empty["indicators"] == [] and empty["ticker"] == TICKER
    assert ok(client.get(f"{BASE}/stats/600000")) == {"ticker": TICKER, "currency": "CNY", "last": None, "spans": [], "yearly": [],
                                                       "dividends_12m": None, "dividend_yield": None, "dividends": False, "dividends_note": None,
                                                       "notes": [], "problem": None}
    assert ok(client.get(f"{BASE}/quality/600000"))["checked_at"] is None
    assert ok(client.get(f"{BASE}/compare?tickers=600000,600519"))["missing"] == [TICKER, "SHA:600519"]
    assert "先更新" in refused(client.get(f"{BASE}/export/600000.csv"), 404)
    assert "代码" in refused(client.get(f"{BASE}/series/$$$"), 422)


def test_a_line_is_what_a_strategy_saw_on_each_day(client, world):
    """Worked out on every stored bar and in the prices of each day, whatever part is shown."""
    market = world.load()
    table = market.raw["close"] * market.factors
    seen = (indicators.sma(table, 20) / market.factors).loc["2024-04-01":"2024-04-30"]
    answer = ok(client.get(f"{BASE}/series/{TICKER}?start=2024-04-01&end=2024-04-30&lines=sma:20,boll:10:1.5,macd,volume_sma:5"))
    rows = {row["key"]: row for row in answer["indicators"]}
    assert list(rows) == ["sma_20", "boll_upper_10_1.5", "boll_mid_10_1.5", "boll_lower_10_1.5", "macd_dif_12_26_9", "macd_dea_12_26_9",
                          "macd_hist_12_26_9", "volume_sma_5"]
    np.testing.assert_allclose(rows["sma_20"]["values"], seen, atol=1e-4)
    assert (rows["sma_20"]["pane"], rows["sma_20"]["scale"], rows["volume_sma_5"]["scale"]) == ("price", "price", "none")
    assert answer["dates"][0] == "2024-04-01" and answer["factor"][0] == answer["share_factor"][0] == 1
    before, after = answer["dates"].index("2024-04-09"), answer["dates"].index(EX_DATE)
    assert answer["factor"][after] > answer["factor"][before] == 1
    (event,) = answer["events"]
    assert event["price_factor"] == pytest.approx(1 / answer["factor"][after], abs=1e-7) and event["checked"] is True


def test_a_halted_day_has_no_prices_and_no_line(client, world):
    world.load()
    day = "2024-05-15"
    with world.store.connect() as conn:
        conn.execute("UPDATE daily_bars SET open=10, high=10, low=10, close=10, volume=0, amount=0 WHERE symbol=? AND date=?", (TICKER, day))
    answer = ok(client.get(f"{BASE}/series/{TICKER}?lines=sma:3"))
    at = answer["dates"].index(day)
    assert [answer[name][at] for name in ("open", "high", "low", "close", "volume")] == [None] * 5 and answer["factor"][at] == answer["factor"][at - 1]
    line = answer["indicators"][0]["values"]
    assert line[at] is None and line[at + 1] is not None, "the day after counts the days that were traded"


@pytest.mark.parametrize("asked, said", [
    ("sma:20,ema:20,rsi,atr,kdj,macd", "一次最多画 5 种"), ("ma:20", "不认识指标 ma"), ("sma:x", "要写数字"), ("sma:2.5", "要写数字"), ("sma:0", "在 1 到 1000 之间"),
    ("sma:5:6", "最多有 1 个数字"), ("boll:20:99", "在 0.1 到 10 之间"), ("sma:nan", "要写数字")])
def test_a_line_that_cannot_be_drawn_says_why(client, asked, said):
    answer = client.get(f"{BASE}/series/{TICKER}", params={"lines": asked})
    assert said in refused(answer, 422) and answer.json()["errors"][0]["field"] == "lines"


def test_numbers_left_out_are_the_usual_ones_and_a_double_line_is_drawn_once():
    assert [item.key(args) for item, args in lines.parse(" SMA , sma:20, rsi:7 ")] == ["sma_20", "rsi_7"]
    assert lines.parse("") == [] and {id_ for names in lines.NAMES.values() for id_ in names} <= set(indicators.INDICATORS)


# -- what holding was like --------------------------------------------------------------------------------------------------------------

def made(closes, first="2016-01-04", actions=(), **more):
    index = pd.bdate_range(first, periods=len(closes))
    frame = pd.DataFrame({name: closes for name in ("open", "high", "low", "close")}, index=index, dtype=float).assign(volume=1000.0)
    return MarketData.build("SHA:600000", frame, actions, **more)


class Asked:
    actions = {"count": 1, "sources": ["x"], "checked": True}


def test_the_figures_of_holding_are_those_of_the_core_table():
    closes = 10 * np.exp(np.cumsum(np.random.default_rng(3).normal(0.0004, 0.015, 2900)))
    market = made(closes)
    held = holding.Held(market, "x", "CNY")
    answer = holding.stats("SHA:600000", held)
    assert [row["key"] for row in answer["spans"]] == ["1y", "3y", "5y", "10y", "all"]
    last = market.raw.index[-1]
    for row, years in zip(answer["spans"], (1, 3, 5, 10)):
        base = market.raw.loc[:last - pd.DateOffset(years=years)].index[-1]
        assert row["start"] == base.strftime("%Y-%m-%d")
        assert row["total_return"] == pytest.approx(closes[-1] / market.raw["close"].loc[base] - 1, abs=1e-6)
        part = market.raw["close"].loc[base:]
        assert row["max_drawdown"] == pytest.approx(float((part / part.cummax() - 1).min()), abs=1e-6)
        rate = measures.riskless(part.index.strftime("%Y-%m-%d").tolist(), lambda day: cash_rate("CNY", day))
        excess = part.pct_change().iloc[1:] - rate
        assert row["sharpe"] == pytest.approx(excess.mean() / excess.std(ddof=1) * math.sqrt(252), abs=1e-3)
    years = {row["year"]: row for row in answer["yearly"]}
    assert years[2020]["total_return"] == pytest.approx(market.raw.loc["2020"]["close"].iloc[-1] / market.raw.loc["2019"]["close"].iloc[-1] - 1, abs=1e-6)
    assert years[2016]["partial"] is True and years[2020]["partial"] is False


def test_only_spans_that_are_covered_in_full_are_shown():
    assert [row["key"] for row in holding.stats("x", holding.Held(made([10.0] * 300), None, "CNY"))["spans"]] == ["1y", "all"]
    assert [row["key"] for row in holding.stats("x", holding.Held(made([10.0] * 100), None, "CNY"))["spans"]] == ["all"]
    one = holding.stats("x", holding.Held(made([10.0]), None, "CNY"))
    assert one["spans"] == [] and one["last"] == "2016-01-04", "one day is no span"


def test_dividends_of_a_year_are_per_share_of_today():
    """2 yuan a share, then ten shares for each old one, then 0.1 yuan: 2 / 10 + 0.1 for a share of today. A spin-off is no dividend."""
    closes = [100.0] * 260 + [10.0] * 40
    index = pd.bdate_range("2016-01-04", periods=300).strftime("%Y-%m-%d")
    actions = [CorporateAction(index[200], cash=2.0, kinds="cash"), CorporateAction(index[260], share_ratio=9.0, kinds="split"),
               CorporateAction(index[280], cash=0.1, kinds="cash"), CorporateAction(index[290], cash=1.0, kinds="spin_off"),
               CorporateAction(index[5], cash=5.0, kinds="cash")]
    market = made(closes, actions=actions, coverage=Asked())
    answer = holding.stats("x", holding.Held(market, None, "CNY"))
    assert answer["dividends_12m"] == pytest.approx(0.3) and answer["dividend_yield"] == pytest.approx(0.03)
    assert holding.stats("x", holding.Held(made(closes, actions=actions), None, "CNY"))["dividends_12m"] is None, "nobody was asked: not 0"


def test_several_beside_each_other_start_at_one_on_a_common_day():
    rng = np.random.default_rng(5)
    steps = rng.normal(0, 0.01, 400)
    one, two = made(10 * np.exp(np.cumsum(steps))), made(20 * np.exp(np.cumsum(-steps)), first="2016-03-07")
    index = made([3.0] * 400, first="2016-01-04")
    answer = holding.compare([holding.Held(one, "甲", "CNY"), holding.Held(two, "乙", "HKD"), holding.Held(index, "指数", "CNY", "index")])
    assert answer["dates"][0] == "2016-03-07" and [row["values"][0] for row in answer["lines"]] == [1, 1, 1]
    assert answer["dates"][-1] == one.raw.index[-1].strftime("%Y-%m-%d"), "it ends on the last day all of them have"
    assert answer["correlation"][0][0] == 1 and answer["correlation"][0][1] == answer["correlation"][1][0] and answer["correlation"][0][2] is None
    said = " ".join(answer["warnings"])
    assert "只能从 2016-03-07 开始比：乙" in said and "只能比到" in said and "货币" in said and "指数 是价格指数" in said
    short = holding.compare([holding.Held(one, "甲", "CNY"), holding.Held(two, "乙", "CNY")], "2016-03-07", "2016-05-20")
    assert short["correlation"] == [[None, None], [None, None]] and len(short["dates"]) == 55 and short["warnings"] == []
    mirrored = holding.compare([holding.Held(one, "甲", "CNY"), holding.Held(made(one.raw["close"].to_numpy()), "同", "CNY")])
    assert mirrored["correlation"][0][1] == 1.0


def test_two_that_never_traded_on_the_same_day():
    answer = holding.compare([holding.Held(made([1.0] * 5), "甲", "CNY"), holding.Held(made([1.0] * 5, first="2020-01-06"), "乙", "CNY")])
    assert answer["dates"] == [] and "没有共同的交易日" in answer["warnings"][0]


def test_the_comparison_route(client, world):
    world.load()
    world.market.tencent["sh600519"] = rows_of(DAYS, close=20.0)
    world.load(ticker="SHA:600519")
    answer = ok(client.get(f"{BASE}/compare?tickers=600000,600519,000001&start=2024-02-01"))
    answers_like("GET /data/compare", answer)
    assert [row["ticker"] for row in answer["lines"]] == [TICKER, "SHA:600519"] and answer["missing"] == ["SHE:000001"]
    assert answer["dates"][0] == "2024-02-01"
    assert "2 到 6 只" in refused(client.get(f"{BASE}/compare?tickers=600000"), 422)
    assert "看不懂" in refused(client.get(f"{BASE}/compare?tickers=600000,600519&start=1.2.2024"), 422)
    assert "不能晚于" in refused(client.get(f"{BASE}/compare?tickers=600000,600519&start=2024-03-01&end=2024-02-01"), 422)


# -- updates ----------------------------------------------------------------------------------------------------------------------------

def finished(client, job, timeout=20):
    backtest_data.updates().wait(job["id"], timeout)
    return ok(client.get(f"{BASE}/update/{job['id']}"))


def test_an_update_goes_on_in_the_background_and_says_what_came(client, world):
    world.load(end="2024-05-31")
    started = client.post(f"{BASE}/update", json={"tickers": ["600000"]})
    assert started.status_code == 202, started.text
    answers_like("POST /data/update", started.json())
    done = finished(client, started.json())
    assert done["status"] == "done" and (done["done"], done["total"]) == (1, 1)
    (item,) = done["items"]
    assert (item["ticker"], item["status"], item["added"], item["last"]) == (TICKER, "done", len([day for day in DAYS if "2024-05-31" < day <= "2024-07-01"]), "2024-07-01")
    again = finished(client, client.post(f"{BASE}/update", json={"tickers": "all"}).json())
    assert again["items"][0]["message"] == "已经是最新的。" and again["items"][0]["added"] == 0
    assert ok(client.get(f"{BASE}/update"))["job"]["id"] == again["id"]


def test_an_update_can_fetch_what_lies_before(client, world):
    world.load(start="2024-03-01")
    done = finished(client, client.post(f"{BASE}/update", json={"tickers": [TICKER], "start": "2023-06-01"}).json())
    assert done["items"][0]["status"] == "done" and world.store.get_date_range(TICKER, "")[0] == "2023-06-01"


def test_what_failed_says_so_and_leaves_the_rest(client, world):
    world.load(end="2024-05-31")
    world.market.silent.update({"tencent", "sina", "eastmoney"})
    done = finished(client, client.post(f"{BASE}/update", json={"tickers": [TICKER, "SHA:600519"]}).json())
    assert [item["status"] for item in done["items"]] == ["failed", "failed"] and done["status"] == "done" and done["done"] == 2
    assert "没有更新；已经存的行情没有变" in done["items"][0]["message"] and "先看看代码对不对" in done["items"][1]["message"]
    assert world.store.get_date_range(TICKER, "")[1] == "2024-05-31"


def test_an_error_of_ours_is_told_in_fixed_words(client, world, monkeypatch):
    monkeypatch.setattr(backtest_data, "_repository", lambda: 1 / 0)
    done = finished(client, client.post(f"{BASE}/update", json={"tickers": [TICKER]}).json())
    assert done["items"][0]["status"] == "failed" and "division" not in done["items"][0]["message"]


def test_a_cancelled_update_begins_nothing_more(monkeypatch):
    import threading
    gate, begun = threading.Event(), []

    def update(self, ticker, start, again):
        begun.append(ticker)
        gate.wait(10)
        return {"status": "done", "added": 1, "last": "2024-01-02", "message": None}
    monkeypatch.setattr(updates_module.UpdateService, "_update", update)
    service = updates_module.UpdateService()
    job = service.start([f"SHA:60000{n}" for n in range(8)])
    deadline = time.time() + 5
    while len(begun) < updates_module.WORKERS and time.time() < deadline:
        time.sleep(0.01)
    assert len(begun) == updates_module.WORKERS, "a few at a time"
    other = service.start(["SHE:000001"])
    answer = service.cancel(job["id"])
    assert answer["status"] == "running" and [item["message"] for item in answer["items"]].count("已取消，没有更新。") == 5
    gate.set()
    ended = service.wait(job["id"], 5)
    assert ended["status"] == "cancelled" and (ended["done"], ended["total"]) == (3, 8) and sorted(begun)[:1] == ["SHA:600000"]
    assert service.wait(other["id"], 5)["status"] == "done", "another job goes on"
    assert service.cancel("x") is None and service.cancel(job["id"])["status"] == "cancelled"


@pytest.mark.parametrize("body, said", [
    ({}, "请写上要更新的代码"), ({"tickers": []}, "请写上要更新的代码"), ({"tickers": [1]}, "请写上要更新的代码"), ({"tickers": ["???"]}, "代码"),
    ({"tickers": "600000"}, "请写上要更新的代码"), ({"tickers": "all"}, "还没有存过行情"), ({"tickers": ["600000"], "start": "soon"}, "看不懂"),
    ({"tickers": ["600000"], "start": "2030-01-01"}, "今天之间"), ({"ticker": "600000"}, "请求体要写成"), ([], "请求体要写成")])
def test_an_update_that_cannot_begin_says_why(client, body, said):
    assert said in refused(client.post(f"{BASE}/update", json=body), 422)


def test_an_update_nobody_knows(client):
    assert "没有找到这次更新" in refused(client.get(f"{BASE}/update/x"), 404)
    assert "没有找到这次更新" in refused(client.post(f"{BASE}/update/x/cancel"), 404)
    assert ok(client.get(f"{BASE}/update")) == {"job": None}


# -- export and import --------------------------------------------------------------------------------------------------------------------

def send(client, content, symbol="600000", adjust="none", **more):
    content = content if isinstance(content, bytes) else content.encode("utf-8")
    return client.post(f"{BASE}/import-csv", data={"symbol": symbol, "adjust": adjust, **more}, files={"file": ("bars.csv", content, "text/csv")})


def test_an_exported_file_can_be_imported_again(client, world):
    market = world.load()
    answer = client.get(f"{BASE}/export/{TICKER}.csv")
    assert answer.status_code == 200 and 'filename="SHA-600000.csv"' in answer.headers["content-disposition"]
    head, first = answer.text.split("\n")[:2]
    assert head == "date,open,high,low,close,volume,amount,turnover,growth_factor,share_factor" and first.startswith(START)
    taken = ok(send(client, answer.content, "600519"))
    assert taken["rows_imported"] == len(market.raw) and taken["ignored_columns"] == ["growth_factor", "share_factor"]
    assert (taken["ticker"], taken["first"], taken["last"]) == ("SHA:600519", START, END)
    copied = world.store.load_daily("SHA:600519", START, END, "")
    np.testing.assert_allclose(copied[["open", "high", "low", "close", "volume"]], market.raw[["open", "high", "low", "close", "volume"]])
    part = client.get(f"{BASE}/export/{TICKER}.csv?start=2024-03-01&end=2024-03-08").text.strip().split("\n")
    assert len(part) == 7


HEAD = "date,open,high,low,close,volume\n"
ROW = "2024-01-02,10,11,9,10.5,1000\n"


@pytest.mark.parametrize("content", [
    HEAD + ROW, "日期,开盘,最高,最低,收盘,成交量\n2024/1/2,10,11,9,10.5,1000\n".encode("gbk"), "日期\t开盘价\t最高价\t最低价\t收盘价\t成交量（手）\n2024年1月2日\t10\t11\t9\t10.5\t10\n",
    "Date;Open;High;Low;Close;Volume\n20240102;10;11;9;10.5;\"1,000\"\n", ("\ufeff" + HEAD + "2024-01-02 00:00:00,10,11,9,10.5,1000\n").encode("utf-16"),
    "\n\n" + HEAD + "\n2024.01.02,10,11,9,10.5,1000\n\n"], ids=["plain", "gbk", "lots", "semicolons", "utf16", "empty lines"])
def test_files_people_really_have(content):
    content = content if isinstance(content, bytes) else content.encode("utf-8")
    found = csv_import.read_bars(content)
    assert found.frame.index.tolist() == [pd.Timestamp("2024-01-02")]
    assert found.frame.iloc[0][["open", "high", "low", "close", "volume"]].tolist() == [10, 11, 9, 10.5, 1000]


@pytest.mark.parametrize("content, said", [
    (b"", "文件是空的"), (b"PK\x03\x04xx", "Excel"), (HEAD, "只有列名"), (ROW, "第一行要写列名"), ("date,open\n2024-01-02,1\n", "缺少必要列: 最高价（high）、最低价（low）"),
    ("date,open,open,high,low,close,volume\n" + ROW, "重复列名: open"), ("日期,date,open,high,low,close,volume\n" + ROW, "重复列名: date"),
    (HEAD + "01/02/2024,10,11,9,10,1000\n", "第 2 行：日期 01/02/2024 看不懂"), (HEAD + "2024-02-30,10,11,9,10,1000\n", "日期 2024-02-30 看不懂"),
    (HEAD + "2024-01-06,10,11,9,10,1000\n", "是星期六，没有交易"), (HEAD + "2031-01-06,10,11,9,10,1000\n", "还没有到"),
    (HEAD + "2024-01-02,10,11,9,abc,1000\n", "收盘价 abc 不是数字"), (HEAD + "2024-01-02,10,11,9,,1000\n", "没有收盘价"), (HEAD + "2024-01-02,10,11,9,10,\n", "没有成交量"),
    (HEAD + "2024-01-02,10,11,0,10,1000\n", "最低价是 0，价格要大于 0"), (HEAD + "2024-01-02,10,9,11,10,1000\n", "最高价 9 低于最低价 11"),
    (HEAD + "2024-01-02,10,11,9,12,1000\n", "收盘价 12 不在最低价 9 和最高价 11 之间"), (HEAD + "2024-01-02,10,11,9,10,-5\n", "成交量是负数"),
    (HEAD + "2024-01-02,10,11\n", "只有 3 格"), (HEAD + ROW + ROW + "2024-01-03,10,11,9,10,1\n2024-01-04,10,11,9,10,1\n", "第 3 行：2024-01-02 重复了，第 2 行已经有这一天"),
    (HEAD + "".join(f"2024-01-02 09:{n:02d}:00,10,11,9,10,1\n" for n in range(30, 40)), "分钟行情"), (HEAD + "2024-01-02,x,11,9,10,1\n" * 5, "另外还有 2 处"),
    ("date,open,high,low,close,volume,amount\n2024-01-02,10,11,9,10,100000,10000\n", "大了 100 倍")])
def test_every_mistake_in_a_file_has_its_answer(client, world, content, said):
    answer = send(client, content)
    assert said in refused(answer, 400), answer.text
    assert world.store.get_available_symbols() == [], "nothing was stored"


@pytest.mark.parametrize("name, turnover, unit, said", [("volume", 100, "shares", "按“手”写的"), ("成交量(手)", 1, "lots", "已经是股数"), ("volume", 100, "", 100000), ("成交量(手)", 1, "", 1000)])
def test_lots_are_told_by_the_turnover_and_a_person_who_says_otherwise_is_asked(client, world, name, turnover, unit, said):
    content = f"date,open,high,low,close,{name},amount\n2024-01-02,10,11,9,10,1000,{turnover * 10000}\n"
    answer = send(client, content, "600519", volume_unit=unit)
    if isinstance(said, str):
        assert said in refused(answer, 400), answer.text
        return
    assert answer.status_code == 200, answer.text
    assert world.store.load_daily("SHA:600519", "2024-01-01", "2024-01-31", "")["volume"].tolist() == [said]



def test_the_mistakes_come_with_their_lines(client):

    errors = send(client, HEAD + ROW + "2024-01-03,10,9,11,10,1\n2024-01-04,x,11,9,10,1\n").json()["errors"]
    assert [error["line"] for error in errors] == [3, 4] and "最高价" in errors[0]["message"]


def test_a_file_that_contradicts_the_stored_prices_is_not_written_over_them(client, world):
    market = world.load()
    adjusted = market.frame("qfq")[["open", "high", "low", "close", "volume"]]
    assert "复权价" in refused(send(client, adjusted.to_csv()), 409)
    another = market.raw[["open", "high", "low", "close"]].mul([1.1 if at % 3 else 0.9 for at in range(len(market.raw))], axis=0).assign(volume=1e6)
    said = refused(send(client, another.to_csv()), 409)
    assert "对不上" in said and "先删除已存的行情" in said
    assert ok(send(client, adjusted.to_csv(), adjust="qfq"))["rows_imported"] == len(adjusted), "as what it is, it is taken"
    corrected = market.raw[["open", "high", "low", "close", "volume"]].copy()
    corrected.iloc[-1, :4] += 0.5
    assert ok(send(client, corrected.to_csv()))["rows_imported"] == len(corrected), "a correction here and there is taken"
    assert "代码" in refused(send(client, HEAD + ROW, symbol="???"), 422) and "复权方式" in refused(send(client, HEAD + ROW, adjust="xyz"), 400)


def test_deleting_an_instrument_takes_every_spelling(client, world):
    market = world.load()
    world.store.save_daily("600000", market.raw[["open", "high", "low", "close", "volume"]], "")
    assert ok(client.delete(f"{BASE}/cache/{TICKER}"))["deleted_rows"] == 2 * len(market.raw)
    assert ok(client.get(f"{BASE}/catalog"))["items"] == []


def test_series_of_earlier_versions_are_listed_and_can_be_deleted(client, world):
    world.load()
    with world.store.connect() as conn:
        conn.execute("INSERT INTO daily_bars (symbol, date, open, high, low, close, volume, adjust) VALUES ('600519', '2020-01-02', 1, 1, 1, 1, 1, 'old_qfq')")
        conn.execute("INSERT INTO daily_bars (symbol, date, open, high, low, close, volume, adjust) VALUES ('SHA:600519', '2020-01-03', 1, 1, 1, 1, 1, 'old_hfq')")
    old = ok(client.get(f"{BASE}/catalog"))["old"]
    assert [(row["ticker"], row["first"], row["last"], row["rows"]) for row in old] == [("SHA:600519", "2020-01-02", "2020-01-03", 2)]
    assert ok(client.delete(f"{BASE}/old?ticker=SHA:600519"))["deleted_rows"] == 2 and ok(client.get(f"{BASE}/catalog"))["old"] == []


# -- older routes ----------------------------------------------------------------------------------------------------------------------------

def test_the_old_preview_works_an_adjustment_out(client, world):
    market = world.load()
    for adjust, mode in (("none", ""), ("qfq", "qfq"), ("hfq", "hfq")):
        answer = ok(client.get(f"{BASE}/preview/600000", params={"adjust": adjust, "limit": 3}))
        assert answer["total_rows"] == len(market.raw) and [row["close"] for row in answer["data"]] == pytest.approx(market.frame(mode)["close"].iloc[::-1][:3].tolist())
    assert ok(client.get(f"{BASE}/preview/600000"))["adjust"] == "" and json.dumps(answer, allow_nan=False)


def test_looking_at_stored_data_writes_nothing_and_asks_nobody(client, world, tmp_path):
    world.load()
    world.market.asked.clear()
    look = lambda: {str(path): path.read_bytes() for path in tmp_path.rglob("*") if path.is_file()}          # noqa: E731
    before = look()
    for path in ("/catalog", f"/series/{TICKER}?lines=sma:20,macd,kdj", f"/stats/{TICKER}", f"/quality/{TICKER}", f"/compare?tickers={TICKER},SHA:600519",
                 f"/export/{TICKER}.csv", "/update", "/cache", "/symbols", "/preview/600000?adjust=qfq"):
        assert client.get(BASE + path).status_code == 200, path
    assert look() == before and world.market.asked == []


# -- the demo -----------------------------------------------------------------------------------------------------------------------------------

def test_the_demo_answers_from_made_up_bars(client, tmp_path, monkeypatch):
    from core.demo_seed import write_fake_quotes
    portfolio = tmp_path / "portfolio"
    portfolio.mkdir()
    write_fake_quotes(portfolio, {"date": "2026-08-28", "groups": {"A": {"positions": [
        {"name": "示例宽基", "ticker": "SHA:DEMO", "quantity": 1000, "cost_price": 50}, {"name": "示例研究", "ticker": "NASDAQ:DEMO", "quantity": 1, "cost_price": 5}]}}},
        {"SHA:DEMO": 61.2, "NASDAQ:DEMO": 9.0}, {"CNY": 1, "USD": 7})
    monkeypatch.setenv("PORTFOLIO_DIR", str(portfolio))
    monkeypatch.setenv("TRACKER_DEMO_MODE", "1")
    monkeypatch.setattr(stores, "DataStore", lambda *args, **more: pytest.fail("the demo keeps no bars"))
    listed = ok(client.get(f"{BASE}/catalog"))
    answers_like("GET /data/catalog", listed)
    assert listed["kept"] is False and [(row["ticker"], row["name"], row["market"], row["status"]) for row in listed["items"]] == [
        ("NASDAQ:DEMO", "示例研究", "US", "unknown"), ("SHA:DEMO", "示例宽基", "CN", "unknown")]
    shown = ok(client.get(f"{BASE}/series/SHA:DEMO?lines=sma:20"))
    answers_like("GET /data/series/{ticker}", shown)
    assert shown["name"] == "示例宽基" and shown["dates"][-1] == "2024-06-28" and shown["indicators"][0]["values"][0] is None
    assert [row["key"] for row in ok(client.get(f"{BASE}/stats/NASDAQ:DEMO"))["spans"]] == ["1y", "3y", "5y", "all"]
    assert ok(client.get(f"{BASE}/quality/SHA:DEMO"))["checks"][0]["id"] == "demo"
    assert len(ok(client.get(f"{BASE}/compare?tickers=SHA:DEMO,NASDAQ:DEMO"))["lines"]) == 2
    assert client.get(f"{BASE}/export/SHA:DEMO.csv").text.count("\n") > 2000
    assert "SHA:DEMO" in refused(client.get(f"{BASE}/series/600519"), 404)
    assert not (portfolio / "backtest_demo").exists()
