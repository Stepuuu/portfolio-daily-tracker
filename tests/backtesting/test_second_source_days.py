"""How many of a run's days were held against a second source. A tick stood for days nobody had looked at: those of a stored period that was
extended while the source was silent (f2-5), and those it does not have (f2-7, A4)."""
import pandas as pd
import pytest

from backtesting.data import sources
from backtesting.data.symbols import resolve
from tests.fake_market import SYMBOL, TICKER, World, a_event, rows_of

DAYS = [str(day.date()) for day in pd.bdate_range("2017-06-01", "2024-12-31")]
WRONG = [day for day in DAYS if "2019-09-02" <= day <= "2019-10-25"]
SHORT, LONG = ("2021-01-04", "2024-12-31"), ("2019-01-04", "2024-12-31")


@pytest.fixture
def world(monkeypatch, tmp_path):
    w = World(monkeypatch, tmp_path)
    w.moment = pd.Timestamp("2025-06-02 20:00", tz="Asia/Shanghai").to_pydatetime()
    w.closes = {day: 20.0 for day in DAYS}
    fill(w)
    return w


def fill(w, wrong=(), lacks=()):
    """What the first source says (8 % too high on ``wrong``) and what the second one has (nothing on ``lacks``)."""
    closes = {day: 21.6 if day in set(wrong) else 20.0 for day in DAYS}
    w.market.tencent[SYMBOL] = rows_of(DAYS, close=list(closes.values()), volume=100_000, events=a_event("2030-01-02", ""),
                                       amount=[close * 1000 for close in closes.values()])
    w.market.sina[SYMBOL] = {}
    w.market.bars[SYMBOL] = [{"day": day, "open": 20.0, "high": 20.0, "low": 20.0, "close": 20.0, "volume": 10_000_000} for day in DAYS if day not in set(lacks)]


def silent(w, yes):
    w.market.silent.clear()
    w.market.silent |= {"sina"} if yes else set()
    w.repo._second_pause(resolve(TICKER)).reset()


def test_days_added_while_the_source_was_silent_have_no_tick_and_are_asked_for_again(world):
    fill(world, WRONG)
    assert world.check("second_source", world.load(*SHORT)).status == "ok"
    silent(world, True)
    check = world.check("second_source", world.load(*LONG))
    assert check.status == "unknown" and check.detail["partly"] and check.detail["unasked"] == 521, check.text
    assert world.check("second_source", world.load(*SHORT)).status == "ok"                           # what was compared stays compared
    silent(world, False)
    world.later(hours=1)
    check = world.check("second_source", world.load(*LONG))
    assert (check.status, check.count) == ("warn", len(WRONG)), check.text
    asked = len(world.market.asked)
    world.later(days=2)
    world.load(*LONG)
    assert len(world.market.asked) == asked


@pytest.mark.parametrize("lacks, status", [(0, "ok"), (3, "ok"), (60, "ok"), (700, "unknown")])
def test_the_days_the_source_does_not_have_are_said(world, lacks, status):
    run = [day for day in DAYS if day >= "2021-01-04"]
    fill(world, lacks=run[-lacks:] if lacks else ())
    market = world.load(*SHORT)
    check = world.check("second_source", market)
    assert (check.status, check.detail["lacking"], check.detail["compared"]) == (status, lacks, len(run) - lacks)
    assert (f"另外 {lacks} 天新浪财经没有" in check.text) == (lacks > 0) and f"共比了 {len(run) - lacks} 天" in check.text


def test_a_source_that_begins_later_gets_a_tick_for_most_of_the_days_and_none_for_a_third(world):
    """Sina has the last 1,970 sessions of a mainland stock (A4)."""
    fill(world, lacks=[day for day in DAYS if day < "2020-06-01"])
    most, third = world.load("2019-06-03", "2024-12-31"), world.load("2017-06-01", "2021-12-31")
    check = world.check("second_source", most)
    assert check.status == "ok" and check.text.startswith("2020-06-01 到 2024-12-31 的收盘价都和新浪财经一致") and "另外 260 天新浪财经没有" in check.text
    check = world.check("second_source", third)
    assert check.status == "unknown" and check.text.startswith("只核对了一部分：1197 天里比了 415 天。")


def test_a_comparison_of_an_earlier_version_is_made_again_once(world):
    """It did not keep for which days it had asked, so nothing is claimed for the others until it is asked again."""
    world.load(*LONG)
    rows = world.store.load_checks(TICKER)[TICKER]["comparison"]
    old = {name: value for name, value in rows["data"].items() if name not in ("asked", "own")}
    world.store.save_check(TICKER, "comparison", "ok", old, rows["checked_at"])
    world.later(hours=1)
    asked = len(world.market.asked)
    assert world.check("second_source", world.load(*LONG)).status == "ok" and len(world.market.asked) > asked
    asked = len(world.market.asked)
    world.later(hours=1)
    world.load(*LONG)
    assert len(world.market.asked) == asked


def test_the_owner_s_older_bars_are_compared_too(world):
    """Rows he imports beside downloaded ones are days the second source was never asked for."""
    world.load(*SHORT)
    earlier = pd.DataFrame({name: 20.0 for name in ("open", "high", "low", "close")}, index=pd.DatetimeIndex([day for day in DAYS if "2020-01-01" <= day < "2021-01-04"], name="date"))
    world.store.save_daily(TICKER, earlier.assign(volume=1e7), "", fetched_at=world.moment)
    world.store.record_coverage(TICKER, "", "2020-01-02", "2021-01-01", world.moment.isoformat(), source="import")
    world.later(hours=1)
    check = world.check("second_source", world.load("2020-01-02", "2024-12-31"))
    assert check.status == "ok" and check.detail["unasked"] == 0 and check.detail["compared"] > 1200, check.text


# -- each stretch against the source it does not come from (st-2) --------------------------------------------------

US, US_DAYS = "US:TEST", [str(day.date()) for day in pd.bdate_range("2021-01-04", "2024-12-31")]
OLD, FROM = ("2022-06-01", "2024-12-31"), "2021-01-04"


@pytest.fixture
def abroad(world, monkeypatch):
    """A US stock at Sina, whose bars are the ones that are stored, and at Tencent, 8 % higher there on a month of the older years."""
    monkeypatch.setattr(sources, "YAHOO_ASKED", False)
    closes = {day: 40 + at % 7 / 4 for at, day in enumerate(US_DAYS)}
    theirs = {day: round(close * (1.08 if day.startswith("2021-09") else 1), 2) for day, close in closes.items()}
    world.market.us["TEST"], world.market.exchanges["TEST"] = list(closes.items()), "OQ"
    world.market.tencent["usTEST.OQ"] = rows_of(US_DAYS, close=list(theirs.values()), volume=1e6)
    return world


def sina_silent(w, yes):
    w.market.silent.clear()
    w.market.silent |= {"sina_us"} if yes else set()
    w.repo._second_pause(resolve(US)).reset()


def second(w, start, end=OLD[1]):
    return w.check("second_source", w.load(start, end, ticker=US))


def test_years_added_while_sina_was_silent_are_held_against_sina_by_the_next_run(abroad):
    """The checker's case: KO, three years, then ten with Sina silent. No later run compared the added years, and the page promised it."""
    assert second(abroad, OLD[0]).status == "ok"
    sina_silent(abroad, True)
    check = second(abroad, FROM)
    days = [day for day in US_DAYS if day < OLD[0]]
    assert check.status == "unknown" and "没有给出价格" not in check.text, check.text
    sina_silent(abroad, False)
    abroad.later(hours=1)
    check = second(abroad, FROM)
    wrong = [day for day in days if day.startswith("2021-09")]
    assert (check.status, check.count) == ("warn", len(wrong)) and check.detail["unasked"] == 0, check.text
    asked = len(abroad.market.asked)
    abroad.later(days=2)
    assert second(abroad, FROM).status == "warn" and len(abroad.market.asked) == asked, "once is enough"


def test_while_sina_stays_silent_it_is_asked_again_and_nobody_else_is_blamed(abroad):
    sina_silent(abroad, True)
    check = second(abroad, FROM)
    assert check.status == "unknown" and "新浪财经没有给出价格" in check.text and "腾讯" not in check.text, "the prices are Tencent's"
    abroad.later(hours=1)
    asked = len(abroad.market.asked)
    assert second(abroad, FROM).status == "unknown" and len(abroad.market.asked) > asked


def test_the_days_only_the_silent_source_can_confirm_wait_and_the_others_are_compared(abroad):
    """The old stretch is Tencent's; the new one Sina's, and only Tencent answers for it now."""
    sina_silent(abroad, True)
    second(abroad, FROM, "2022-05-31")
    sina_silent(abroad, False)
    abroad.load(OLD[0], OLD[1], ticker=US)
    rows = abroad.store.load_checks(US)[US]
    assert rows["comparison"]["data"]["source"] == "sina+tencent" and not rows["comparison"]["data"]["waiting"]
    abroad.store.save_check(US, "comparison", "ok", {**rows["comparison"]["data"], "waiting": [[FROM, "2022-05-31"]]}, rows["comparison"]["checked_at"])
    check = second(abroad, FROM)
    assert check.status in ("unknown", "warn") and check.detail["unasked"] == len([day for day in US_DAYS if day <= "2022-05-31"]) and "还没有核对" in check.text


# -- the days of the run (ruling 58) -------------------------------------------------------------------------------

@pytest.mark.parametrize("warmup", [1, 20, 250])
def test_the_warm_up_is_not_counted(world, warmup):
    """510050: the same ten years had a tick with a mean of 20 days and none with one of 250, because Sina lacks the oldest days."""
    first = [day for day in DAYS if day >= "2020-01-02"]
    fill(world, lacks=[day for day in DAYS if day < "2021-01-04"])
    check = world.check("second_source", world.load("2020-01-02", "2024-12-31", warmup_bars=warmup))
    assert check.detail["days"] == len(first) + 1 and check.status == "ok", (check.detail["days"], check.text)
