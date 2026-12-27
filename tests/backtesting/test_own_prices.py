"""What the owner imported is his: no download writes over it, the two are compared, and when they do not belong together he chooses (offline)."""
import pandas as pd
import pytest

from backtesting.contracts import BarsUnavailableError, CorporateAction
from backtesting.data import imports, sources
from backtesting.data.catalogue import catalogue
from backtesting.service import refuse_wrong_data
from backtesting.run_spec import UserError
from tests.backtesting.test_data_routes import client, finished, ok, refused, send, world  # noqa: F401  (fixtures)
from tests.fake_market import DAYS, END, EX_DATE, START, TICKER, rows_of

BASE = "/api/backtest/data"


def file_of(closes, volume=10_000_007, **changed):
    """A CSV as a broker's program writes it: flat days, with a volume that marks each row as his."""
    rows = [f"{day},{changed.get(day, close)},{changed.get(day, close)},{changed.get(day, close)},{changed.get(day, close)},{volume}" for day, close in closes.items()]
    return ("date,open,high,low,close,volume\n" + "\n".join(rows)).encode()


def another(day):
    """The prices of another instrument: apart by something else each day."""
    return 0.9 if int(day[-2:]) % 2 else 1.15


def his(world, first=START, last=END, factor=None):  # noqa: F811
    """The closes of the days as they were traded, or times ``factor(day)``."""
    return {day: round(close * (factor(day) if factor else 1), 2) for day, close in world.closes.items() if first <= day <= last}


def quality(client):  # noqa: F811
    return ok(client.get(f"{BASE}/quality/{TICKER}"))


def stored(world):  # noqa: F811
    return world.store.load_daily(TICKER, "1990-01-01", "2030-01-01", "")


# -- nothing of his is written over --------------------------------------------------------------------------

@pytest.mark.parametrize("reach", ["the last days are lacking", "earlier ones too", "a hole in the middle"])
def test_a_run_fetches_the_missing_days_and_leaves_his_alone(client, world, reach):  # noqa: F811
    first, last = {"the last days are lacking": (START, "2024-06-20"), "earlier ones too": ("2024-03-01", "2024-06-20"), "a hole in the middle": (START, END)}[reach]
    mine = his(world, first, last)
    if reach == "a hole in the middle":
        mine = {day: close for day, close in mine.items() if not "2024-05-06" <= day <= "2024-05-17"}
    ok(send(client, file_of(mine), symbol=TICKER))
    world.load()
    rows = stored(world)
    assert (rows["volume"].loc[list(mine)] == 10_000_007).all(), "each row he put in is there as he put it in"
    others = rows.index.difference(pd.DatetimeIndex(list(mine)))
    assert (rows["volume"].loc[others] == 10_000_000).all() and world.store.imported_days(TICKER) == list(mine)
    if reach != "a hole in the middle":
        assert len(others) > 0
        check = quality(client)["imported"]
        assert (check["status"], check["choose"], check["days"], check["keep"]) == ("ok", False, len(mine), None) and "没有被改动" in check["text"]
    # Nor by the next ones.
    world.later(days=2)
    world.load(end="2024-07-03")
    assert (stored(world)["volume"].loc[list(mine)] == 10_000_007).all()


def test_the_list_names_both_sources(client, world):  # noqa: F811
    ok(send(client, file_of(his(world, last="2024-06-20")), symbol=TICKER))
    world.load()
    assert catalogue(world.store, now=world.moment)[0]["source"] in ("腾讯财经、自己导入的 CSV", "自己导入的 CSV、腾讯财经")
    assert ok(client.get(f"{BASE}/series/{TICKER}"))["source"] in ("腾讯财经、自己导入的 CSV", "自己导入的 CSV、腾讯财经")


def test_an_update_compares_even_when_no_day_is_missing(client, world):  # noqa: F811
    ok(send(client, file_of(his(world)), symbol=TICKER))
    before = quality(client)["imported"]
    assert (before["status"], before["choose"]) == ("unknown", False) and "还没有和下载的价格比过" in before["text"]
    world.market.asked.clear()
    assert world.load().coverage.cached and quality(client)["imported"]["status"] == "ok" and world.market.asked
    assert next(check for check in quality(client)["checks"] if check["id"] == "second_source")["status"] == "ok", "with the second source too"
    world.market.asked.clear()
    world.load()
    assert not [row for row in world.market.asked if row[0] in ("tencent", "sina")], "once is enough"


# -- the two do not belong together ---------------------------------------------------------------------------

def test_prices_of_another_kind_are_not_mixed(client, world):  # noqa: F811
    """The checker's case: his prices are divided by a later split, and the dividends of the days are not. A download was stored after them, and the stock was half one, half the other."""
    ok(send(client, file_of(his(world, last="2024-05-31", factor=lambda day: 0.1)), symbol=TICKER))
    assert len(stored(world)) == len(his(world, last="2024-05-31"))
    job = finished(client, client.post(f"{BASE}/update", json={"tickers": [TICKER]}).json())
    assert job["items"][0]["status"] == "failed" and "选一份" in job["items"][0]["message"]
    assert str(stored(world).index[-1].date()) == "2024-05-31", "nothing was added"
    said = quality(client)["imported"]
    assert (said["status"], said["choose"], said["keep"], said["can_keep"]) == ("bad", True, None, False) and "的 0.1 倍" in said["text"] and "例如 2024-05-31" in said["text"]
    assert ok(client.get(f"{BASE}/catalog"))["items"][0]["choose"] is True
    with pytest.raises(UserError, match="打开这只股票就能选") as refusal:
        refuse_wrong_data(world.load(end="2024-05-31"))
    assert refusal.value.code == "data"


def test_he_keeps_his_own(client, world):  # noqa: F811
    mine = his(world, last="2024-05-31", factor=another)
    ok(send(client, file_of(mine), symbol=TICKER))
    finished(client, client.post(f"{BASE}/update", json={"tickers": [TICKER]}).json())
    answer = ok(client.post(f"{BASE}/imported", json={"ticker": "600000", "keep": "import"}))
    assert answer == {"ticker": TICKER, "keep": "import", "job": None}
    said = quality(client)["imported"]
    assert (said["status"], said["choose"], said["keep"]) == ("warn", False, "import") and "你选了只用导入的" in said["text"]
    world.market.asked.clear()
    market = world.load(end="2024-05-31")
    refuse_wrong_data(market)
    assert market.raw["close"].iloc[0] == mine[START] and not [row for row in world.market.asked if row[0] == "tencent"], "nothing is downloaded beside it"
    longer = world.load()
    assert str(longer.raw.index[-1].date()) == "2024-05-31" and any("只用自己导入的价格" in text for text in longer.coverage.warnings)
    job = finished(client, client.post(f"{BASE}/update", json={"tickers": [TICKER], "again": True}).json())
    assert job["items"][0]["status"] == "done" and "只用自己导入的价格" in job["items"][0]["message"] and list(stored(world)["close"]) == list(mine.values())


def test_he_takes_the_downloaded_ones(client, world):  # noqa: F811
    ok(send(client, file_of(his(world, last="2024-05-31", factor=another)), symbol=TICKER))
    finished(client, client.post(f"{BASE}/update", json={"tickers": [TICKER]}).json())
    answer = ok(client.post(f"{BASE}/imported", json={"ticker": TICKER, "keep": "download"}))
    job = finished(client, answer["job"])
    assert job["items"][0]["status"] == "done" and world.store.imported_days(TICKER) == []
    rows = stored(world)
    assert (rows["volume"] == 10_000_000).all() and rows["close"].loc[START] == world.closes[START]
    said = quality(client)
    assert said["imported"] is None and said["status"] == "ok" and "imported" not in {check["id"] for check in said["checks"]}
    assert refused(client.post(f"{BASE}/imported", json={"ticker": TICKER, "keep": "download"}), 404)


def test_a_new_file_is_a_new_question(client, world):  # noqa: F811
    ok(send(client, file_of(his(world, last="2024-05-31", factor=another)), symbol=TICKER))
    finished(client, client.post(f"{BASE}/update", json={"tickers": [TICKER]}).json())
    ok(client.post(f"{BASE}/imported", json={"ticker": TICKER, "keep": "import"}))
    ok(client.delete(f"{BASE}/cache/{TICKER}"))
    ok(send(client, file_of(his(world)), symbol=TICKER))
    assert quality(client)["imported"]["keep"] is None
    world.load()
    assert quality(client)["imported"]["status"] == "ok"


@pytest.mark.parametrize("body", [None, [], {}, {"ticker": TICKER}, {"ticker": TICKER, "keep": "both"}, {"ticker": 5, "keep": "import"},
                                  {"ticker": TICKER, "keep": "import", "more": 1}])
def test_a_choice_that_makes_no_sense(client, body):  # noqa: F811
    assert 400 <= client.post(f"{BASE}/imported", json=body).status_code < 500


def test_a_few_wrong_days_are_named_and_his_are_used(client, world):  # noqa: F811
    mine = {**his(world), "2024-05-07": 25.0, "2024-05-08": 25.0}
    ok(send(client, file_of(mine), symbol=TICKER))
    market = world.load()
    said = quality(client)["imported"]
    assert (said["status"], said["choose"]) == ("warn", False) and "有 2 天" in said["text"] and "2024-05-08 你的收盘价是 25" in said["text"]
    assert market.raw["close"].loc["2024-05-08"] == 25.0


@pytest.mark.parametrize("silent, status", [("", "bad"), ("sina_us", "unknown")])
def test_his_us_prices_are_held_against_sinas_from_their_first_day(client, world, monkeypatch, silent, status):  # noqa: F811
    """Tencent's bars of a US stock have holes and wrong prices before 2018: alone they say nothing about his. The days asked for come after his."""
    monkeypatch.setattr(sources, "YAHOO_ASKED", False)
    days = [str(day.date()) for day in pd.bdate_range("2017-02-01", "2017-05-31") if str(day.date()) not in ("2017-02-20", "2017-04-14", "2017-05-29")]
    closes = {day: 50 + at % 7 / 4 for at, day in enumerate(days)}
    world.market.us["TEST"], world.market.exchanges["TEST"] = list(closes.items()), "OQ"
    world.market.tencent["usTEST.OQ"] = rows_of(days, close=list(closes.values()), volume=1e6)
    world.market.silent.add(silent)
    ok(send(client, file_of({day: round(close / 2, 2) for day, close in list(closes.items())[:-5]}), symbol="US:TEST"))
    if status == "bad":
        with pytest.raises(BarsUnavailableError, match="不是一回事"):
            world.load(days[-5], days[-1], ticker="US:TEST")
    else:
        assert len(world.load(days[-5], days[-1], ticker="US:TEST").raw) == 5
    said = world.repo.imported_check("US:TEST")
    assert said.status == status and said.detail["choose"] is (status == "bad")


def test_a_download_of_two_sources_beside_his_bars(world):  # noqa: F811
    """The years before a move to another exchange are Tencent's; his own days in them stay his, and those between them are Tencent's too."""
    store, days = world.store, DAYS[:30]
    bars = pd.DataFrame({name: 10.0 for name in ("open", "high", "low", "close")}, index=pd.DatetimeIndex(days, name="date")).assign(volume=1e6)
    his_own = bars.iloc[[4, 5, 9]]
    store.save_daily("US:TEST", his_own, "", fetched_at="2024-07-01T09:00:00")
    for at in (4, 9):
        store.record_coverage("US:TEST", "", days[at], days[5 if at == 4 else 9], fetched_at="2024-07-01T09:00:00")
    store.save_daily("US:TEST", bars, "", fetched_at="2024-07-01T20:00:00", over_import=False)
    store.record_download("US:TEST", "", days[0], days[-1], fetched_at="2024-07-01T20:00:00", source="sina.us_daily", earlier=(days[14], "tencent.newfqkline"))
    assert store.imported_days("US:TEST") == [days[4], days[5], days[9]]
    of = lambda house: {day for day in days for first, last in store.days_from("US:TEST", "", house) if first <= day <= last}        # noqa: E731
    assert of("tencent") == set(days[:15]) - {days[4], days[5], days[9]} and of("sina") == set(days[15:])


# -- adjusted prices called traded ones -----------------------------------------------------------------------

def earlier(day):
    """The factor of forward-adjusted prices before the dividend of 2.00."""
    return (20.32 - 2) / 20.32 if day < EX_DATE else 1.0


def test_adjusted_prices_called_traded_ones_are_found(client, world):  # noqa: F811
    """They do not fall on the ex-date, so the dividend would be counted twice."""
    ok(send(client, file_of(his(world, factor=earlier)), symbol=TICKER))
    with pytest.raises(UserError, match="复权价"):
        refuse_wrong_data(world.load())
    said = quality(client)["imported"]
    assert (said["choose"], said["can_keep"]) == (True, False) and "分红和拆股会算两遍" in said["text"] and "2024-01-02 到 2024-04-09" in said["text"]
    assert "复权方式选前复权" in refused(client.post(f"{BASE}/imported", json={"ticker": TICKER, "keep": "import"}), 409)
    world.repo.choose(TICKER, "import")                                    # whatever was chosen, no run counts a dividend twice
    with pytest.raises(UserError, match="复权价"):
        refuse_wrong_data(world.load())
    finished(client, ok(client.post(f"{BASE}/imported", json={"ticker": TICKER, "keep": "download"}))["job"])
    refuse_wrong_data(world.load())


def test_one_known_dividend_does_not_refuse_a_file(client, world):  # noqa: F811
    """One night proves nothing: the file is taken, and the first run asks what the prices were (test_imports_judged: beside stored prices it is refused)."""
    world.load()
    ok(client.delete(f"{BASE}/cache/{TICKER}"))
    world.store.save_actions(TICKER, "2023-06-01", END, [CorporateAction(EX_DATE, cash=2.0, checked=True)], fetched_at=world.moment)
    assert ok(send(client, file_of(his(world, factor=earlier)), symbol=TICKER))["check"]["status"] == "unknown"
    with pytest.raises(UserError, match="复权价"):
        refuse_wrong_data(world.load())
    ok(client.delete(f"{BASE}/cache/{TICKER}"))
    assert ok(send(client, file_of(his(world)), symbol=TICKER))["rows_imported"] == len(his(world)), "the traded ones are taken"


def made(closes, opens=None, first="2015-01-05"):
    index = pd.bdate_range(first, periods=len(closes), name="date")
    close = pd.Series(closes, index=index)
    return pd.DataFrame({"open": opens if opens is not None else close.shift(1).fillna(close.iloc[0]), "close": close, "volume": 1000.0})


def test_what_can_be_told_from_the_nights():
    import numpy as np
    rng = np.random.default_rng(5)
    nights, days = rng.normal(0, 0.006, 2500), rng.normal(0, 0.012, 2500)
    index = pd.bdate_range("2015-01-05", periods=2500)
    at = list(range(200, 2500, 245))
    dividends = [CorporateAction(str(index[day].date()), cash=0.5) for day in at]

    def prices(traded):
        closes, opens, price = [], [], 30.0
        for day in range(2500):
            opened = (price - (0.5 if traded and day in at else 0)) * np.exp(nights[day])
            price = opened * np.exp(days[day])
            opens.append(opened), closes.append(price)
        return made(closes, opens)
    assert imports.looks_adjusted(prices(True), dividends).adjusted is False
    found = imports.looks_adjusted(prices(False), dividends)
    assert found.adjusted is True and len(found.days) >= len(at) - 1
    small = [CorporateAction(dividends[0].ex_date, cash=0.1)]
    assert imports.looks_adjusted(prices(False), small).adjusted is None, "one small dividend is lost in the usual nights"
    assert imports.looks_adjusted(prices(False), []).adjusted is None
    split = [CorporateAction(str(index[1000].date()), share_ratio=1.0)]
    assert imports.looks_adjusted(prices(True), split) .adjusted is None, "one night alone never decides, however large the event"


@pytest.mark.parametrize("name", ["SHA_600519", "SHA_600030", "SHE_000651", "SHA_510500", "HKG_00700", "HKG_00293"])
def test_real_dividends(world, name):  # noqa: F811
    """The saved answers of the sources, cut to the days around the events: traded prices are never taken for adjusted ones, adjusted ones never
    for traded ones."""
    saved = world.market.replay(name)
    world.moment = pd.Timestamp(saved["end"] + " 20:00", tz="Asia/Shanghai").to_pydatetime() + pd.Timedelta(days=3)
    market = world.load(ticker=saved["ticker"], start="1995-01-01", end=saved["end"])
    assert market.actions
    traded, adjusted = market.raw, market.frame("qfq")
    assert imports.looks_adjusted(traded, market.actions).adjusted is not True
    assert imports.looks_adjusted(adjusted, market.actions).adjusted is not False
    if name in ("SHE_000651", "SHA_600030"):
        assert imports.looks_adjusted(adjusted, market.actions).adjusted is True
    if name.startswith(("SHE_000651", "SHA_600030")):
        assert imports.looks_adjusted(traded, market.actions).adjusted is False


# -- without a network ---------------------------------------------------------------------------------------

def test_an_imported_stock_without_a_network_has_a_way_on(client, world):  # noqa: F811
    from backtesting.contracts import ActionsUnavailable
    from backtesting.service import BacktestService
    ok(send(client, file_of(his(world)), symbol=TICKER))
    world.market.silent |= {"tencent", "sina", "eastmoney", "yahoo"}
    with pytest.raises(ActionsUnavailable) as failure:
        world.load()
    plan = type("Plan", (), {"said": staticmethod(lambda text: text), "run_id": "r"})
    told = BacktestService._failure(plan, failure.value)["error"]
    assert told["code"] == "data" and told["fix"] == {"label": "先不算分红和拆股", "set": {"adjust": "none"}}
    assert BacktestService._failure(plan, BarsUnavailableError("x"))["error"]["fix"] is None


def test_the_old_download_says_that_he_chose_his_own(client, world):  # noqa: F811
    """The source was not asked: "it did not answer" was no answer."""
    ok(send(client, file_of(his(world, last="2024-05-31", factor=another)), symbol=TICKER))
    finished(client, client.post(f"{BASE}/update", json={"tickers": [TICKER]}).json())
    ok(client.post(f"{BASE}/imported", json={"ticker": TICKER, "keep": "import"}))
    answer = ok(client.post(f"{BASE}/download", json={"symbol": TICKER, "start_date": START, "end_date": END}))
    assert answer["rows_saved"] == 0 and "只用自己导入的价格" in answer["adjustments"][0]["error"]
