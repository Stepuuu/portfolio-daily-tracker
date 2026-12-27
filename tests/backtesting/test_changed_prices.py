"""Prices that are others than before: a download that contradicts what was confirmed, corrections of a source, copied bars on halted days, a long
halt before the start, and what the records say of all that (offline)."""
import pandas as pd
import pytest

from backtesting.contracts import BarsUnavailableError
from backtesting.data import checks, sources
from backtesting.data.catalogue import quality
from backtesting.summary import data_caveats
from core.market.polite import pause_of
from tests.backtesting.test_data_routes import client, finished, ok, world  # noqa: F401  (fixtures)
from tests.fake_market import DAYS, END, START, SYMBOL, TICKER, rows_of, wave

BASE = "/api/backtest/data"


def closes(world):  # noqa: F811
    return world.store.load_daily(TICKER, "1990-01-01", "2030-01-01", "")["close"]


def another_stock(world, first="2023-06-01"):  # noqa: F811
    """Tencent answers with the prices of somebody else."""
    world.market.tencent[SYMBOL] = rows_of([day for day in DAYS if day >= first], close=[60 + index * 0.1 for index, day in enumerate(DAYS) if day >= first], volume=100_000)


# -- A4: a comparison belongs to its prices -----------------------------------------------------------------------

def test_other_prices_do_not_take_the_place_of_confirmed_ones(client, world):  # noqa: F811
    """The checker's case: the second source has confirmed the prices; later the first source sends another stock's, and the second is silent."""
    world.load(start="2024-03-01")
    assert world.check("second_source", world.load(start="2024-03-01")).status == "ok"
    before = closes(world)
    another_stock(world)
    world.market.silent.add("sina")
    world.later(minutes=30)
    job = finished(client, client.post(f"{BASE}/update", json={"tickers": [TICKER], "start": "2023-06-01"}).json())
    said = job["items"][0]
    assert said["status"] == "failed" and "腾讯财经这次给的收盘价和已经存的有" in said["message"] and "删掉这只股票" in said["message"]
    pd.testing.assert_series_equal(closes(world), before)
    market = world.load(start=START)                      # a run gets what is there, and says that it is not all
    assert market.coverage.offline and market.raw["close"].max() < 30
    assert "没有通过核对，没有采用" in data_caveats(market.coverage.to_dict(), adjust="real")[0]["text"]
    assert quality(world.store, TICKER, world.moment)["status"] == "ok", "what is stored is still what was compared"


@pytest.mark.parametrize("silent", [False, True])
def test_a_correction_is_taken_when_another_source_has_it_too(world, silent):  # noqa: F811
    world.load()
    changed = {day: round(world.closes[day] * 0.97, 2) for day in DAYS if "2024-02-01" <= day <= "2024-03-29"}
    world.fill(tencent=changed, sina=changed)
    if silent:
        world.market.silent.add("sina")
    world.later(days=2)
    try:
        world.load(end="2024-07-02")
    finally:
        assert (closes(world).loc["2024-02-01"] == changed["2024-02-01"]) is not silent


def test_a_source_does_not_confirm_its_own_prices_of_before(world, monkeypatch):  # noqa: F811
    """The first days were Tencent's, because Sina was silent; the rest is Sina's. Each stretch is held against the source it does not come from."""
    monkeypatch.setattr(sources, "YAHOO_ASKED", False)
    days = [str(day.date()) for day in pd.bdate_range("2024-02-20", "2024-06-14") if str(day.date()) not in ("2024-03-29", "2024-05-27")]
    closes = [40 + at % 7 / 4 for at in range(len(days))]
    world.market.us["TEST"], world.market.exchanges["TEST"] = list(zip(days, closes)), "OQ"
    world.market.tencent["usTEST.OQ"] = rows_of(days, close=closes, volume=1e6)
    world.market.silent.add("sina_us")
    assert world.check("second_source", world.load(days[0], days[29], ticker="US:TEST")).status == "unknown"
    world.market.silent.clear()
    world.load(days[30], days[-1], ticker="US:TEST")
    said = next(check for check in quality(world.store, "US:TEST", world.moment)["checks"] if check["id"] == "second_source")
    assert said["status"] == "ok" and f"{days[0]} 到 {days[-1]} 的收盘价都和另一处来源（新浪财经、腾讯财经）一致，共比了 82 天" in said["text"], said["text"]


def test_a_few_corrected_days_need_nobody_else_but_are_compared_anew(world):  # noqa: F811
    world.load()
    changed = {"2024-05-06": round(world.closes["2024-05-06"] + 0.31, 2)}
    world.fill(tencent=changed)
    world.market.silent.add("sina")
    world.later(days=2)
    market = world.load(end="2024-07-02")
    assert closes(world).loc["2024-05-06"] == changed["2024-05-06"]
    said = world.check("second_source", market)
    assert said.status == "unknown" and "还没有" in said.text, "the comparison of before was about other prices"
    world.market.silent.clear()
    pause_of("DataLoader second source CN").reset()
    world.later(minutes=30)
    said = world.check("second_source", world.load(end="2024-07-02"))
    assert said.status == "warn" and "2024-05-06" in said.dates, "asked again, it says what it finds"


def test_prices_nobody_confirmed_are_not_exchanged_for_another_stock_s(world):  # noqa: F811
    world.market.silent.add("sina")
    world.load(start="2024-03-01")
    before = closes(world)
    another_stock(world)
    world.later(days=2)
    assert world.load(start="2023-06-01", end="2024-07-02").coverage.offline
    pd.testing.assert_series_equal(closes(world), before)


def test_new_prices_can_be_had_all_the_same(client, world):  # noqa: F811
    """Nobody confirms them, and he wants them: 重新下载. The second source still has to agree when it answers."""
    world.load()
    changed = {day: round(close * 0.9, 2) for day, close in world.closes.items()}
    world.fill(tencent=changed)
    asked = {"tickers": [TICKER], "again": True}
    job = finished(client, client.post(f"{BASE}/update", json=asked).json())
    assert job["items"][0]["status"] == "failed" and "相差超过 1%" in job["items"][0]["message"], "Sina has the others"
    world.market.silent.add("sina")
    job = finished(client, client.post(f"{BASE}/update", json=asked).json())
    assert job["items"][0]["status"] == "done" and closes(world).loc[START] == changed[START]


# -- A14: a source corrects its prices ----------------------------------------------------------------------------

def on(day):
    return pd.Timestamp(day, tz="Asia/Shanghai").to_pydatetime()


THURSDAY, FRIDAY = "2024-07-04 16:00", "2024-07-05 14:00"           # no bar is due in between


def test_an_update_looks_again_at_a_series_that_is_up_to_date(client, world):  # noqa: F811
    world.moment = on(THURSDAY)
    world.load(end="2024-07-04")
    world.later(hours=1)
    changed = {day: round(world.closes[day] * 0.97, 2) for day in DAYS if "2024-02-01" <= day <= "2024-03-29"}
    world.fill(tencent=changed, sina=changed)
    world.market.asked.clear()
    first = finished(client, client.post(f"{BASE}/update", json={"tickers": [TICKER]}).json())["items"][0]
    assert first["message"] == "已经是最新的。" and not [row for row in world.market.asked if row[0] == "tencent"], "it was fetched an hour ago"
    world.moment = on(FRIDAY)
    second = finished(client, client.post(f"{BASE}/update", json={"tickers": [TICKER]}).json())["items"][0]
    assert second["status"] == "done" and f"有 {len(changed)} 天的收盘价，来源后来改过" in second["message"]
    assert closes(world).loc["2024-02-01"] == changed["2024-02-01"]


def test_without_an_answer_the_stored_prices_are_enough(client, world):  # noqa: F811
    world.moment = on(THURSDAY)
    world.load(end="2024-07-04")
    world.moment = on(FRIDAY)
    world.market.silent |= {"tencent", "eastmoney"}
    said = finished(client, client.post(f"{BASE}/update", json={"tickers": [TICKER]}).json())["items"][0]
    assert said["status"] == "done" and said["message"] == "今天的行情要收盘以后才有。", said


# -- N5: a copied bar on a halted day --------------------------------------------------------------------------------

@pytest.mark.parametrize("first", [START, "2024-05-06"])
def test_a_bar_that_repeats_the_day_before_is_a_halt(world, first):  # noqa: F811
    """002647 was halted on 2025-03-12; Sina repeats the bar of the day before, in all five figures. It was filled in after a long download, and
    refused the run after a short one."""
    day, before = "2024-05-16", "2024-05-15"
    world.fill(tencent={day: None})
    copied = [dict(row) for row in world.market.bars[SYMBOL]]
    was = next(row for row in copied if row["day"] == before)
    was.update(volume=13_331_700)
    next(row for row in copied if row["day"] == day).update({name: was[name] for name in ("open", "high", "low", "close", "volume")})
    world.market.bars[SYMBOL] = copied
    market = world.load(start=first)
    assert pd.Timestamp(day) not in market.raw.index and pd.Timestamp(day) in market.sessions
    said = {check.id: check for check in market.checks}
    assert said["sessions"].status == "ok" and "停牌" in said["sessions"].text and said["half_days"].status == "ok"


def test_a_day_that_really_traded_is_still_taken_from_the_other_source(world):  # noqa: F811
    world.fill(tencent={"2024-05-16": None})
    market = world.load()
    assert pd.Timestamp("2024-05-16") in market.raw.index and world.check("half_days", market).status == "warn"


# -- N10: a start right after a long halt -------------------------------------------------------------------------------

@pytest.mark.parametrize("halt, start", [(("2024-01-02", "2024-05-15"), "2024-05-16"), (("2024-01-02", "2024-05-15"), "2024-05-01")])
def test_the_last_bar_before_a_long_halt_is_found(world, halt, start):  # noqa: F811
    """600807 was halted for five months before the start: without a bar before it, the first day became the decision day, a day too late."""
    lost = {day: None for day in DAYS if halt[0] <= day <= halt[1]}
    world.fill(tencent=lost, sina=lost)
    market = world.load(start=start, warmup_bars=5)
    before = market.raw.index[market.raw.index < start]
    assert len(before) == 5 and str(before[-1].date()) == "2023-12-29"
    world.market.asked.clear()
    assert len(world.load(start=start, warmup_bars=5).raw) == len(market.raw) and not [row for row in world.market.asked if row[0] == "tencent"], "asked once"


def test_nothing_before_a_listing_is_looked_for_twice(world, monkeypatch):  # noqa: F811
    unlisted = {day: None for day in DAYS if day < "2024-03-04"}
    world.fill(tencent=unlisted, sina=unlisted)
    market = world.load(start="2024-03-04", warmup_bars=5)
    assert str(market.raw.index[0].date()) == "2024-03-04" and world.store.load_facts(TICKER)["listed"] == "2024-03-04"
    from backtesting.data.loader import DataLoader
    downloads, real = [], DataLoader.get_daily
    monkeypatch.setattr(DataLoader, "get_daily", lambda self, *asked: downloads.append(asked) or real(self, *asked))
    world.load(start="2024-03-04", warmup_bars=5)
    assert downloads == []
    world.load(start="2024-02-01", warmup_bars=20)
    assert len(downloads) == 1, "for the days before, and no further back"


# -- days nobody has asked for ----------------------------------------------------------------------------------------------

def test_several_short_runs_do_not_spoil_a_stock(client, world):  # noqa: F811
    """The days between them were never downloaded. They are no missing days, and what the price did over them is no jump."""
    world.closes = {day: close * (1.6 if day >= "2024-04-01" else 1) for day, close in world.closes.items()}
    world.fill()
    world.market.sina[SYMBOL] = {"2024-04-10": world.closes["2024-04-09"] / (world.closes["2024-04-09"] - 2)}
    world.load(start="2024-01-15", end="2024-02-05")
    world.load(start="2024-05-20", end="2024-06-20")
    said = quality(world.store, TICKER, world.moment)
    rows = {check["id"]: check for check in said["checks"]}
    assert said["status"] == "warn" and rows["sessions"]["status"] == "warn" and "还没有下载过" in rows["sessions"]["text"] and "更新" in rows["sessions"]["text"]
    assert rows["moves"]["status"] == "ok"
    item = ok(client.get(f"{BASE}/catalog"))["items"][0]
    assert item["status"] == "warn" and item["missing"] > 40
    finished(client, client.post(f"{BASE}/update", json={"tickers": [TICKER]}).json())
    assert ok(client.get(f"{BASE}/catalog"))["items"][0]["missing"] == 0


def test_a_day_that_a_download_did_not_bring_is_still_missing(world):  # noqa: F811
    lost = {day: None for day in DAYS if "2024-05-06" <= day <= "2024-05-17"}
    world.fill(tencent=lost)
    world.load(start="2024-01-15", end="2024-02-05")
    world.load(start="2024-04-15")
    sessions = next(check for check in quality(world.store, TICKER, world.moment)["checks"] if check["id"] == "sessions")
    assert sessions["status"] in ("bad", "warn") and sessions["dates"][0] == "2024-05-06"
    assert checks.TITLES["sessions"] == sessions["title"] and wave(START)


def test_a_download_without_an_answer_says_so(client, world):  # noqa: F811
    world.market.silent |= {"tencent", "eastmoney"}
    with pytest.raises(BarsUnavailableError, match="还没有存下"):
        world.load(end=END)


def test_the_first_update_beside_a_contradicting_import_gives_the_reason(client, world):  # noqa: F811
    """st-5: the days of the exchange were asked for after the refusal, and forgot it: "the source did not answer", although it did."""
    from tests.backtesting.test_own_prices import another, file_of, his
    from tests.backtesting.test_data_routes import send
    world.market.tencent["sh000300"] = rows_of([str(day.date()) for day in pd.bdate_range("2013-01-01", "2024-06-28")], close=4000.0, volume=1e6)
    ok(send(client, file_of({**{str(day.date()): 20.0 for day in pd.bdate_range("2013-01-07", "2013-03-29")}, **his(world, factor=another)}), symbol=TICKER))
    for press in (1, 2):
        said = finished(client, client.post(f"{BASE}/update", json={"tickers": [TICKER]}).json())["items"][0]
        assert said["status"] == "failed" and "你导入的价格和下载的不是一回事" in said["message"], (press, said["message"])
