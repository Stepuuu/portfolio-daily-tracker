"""US stocks: spin-offs from the table of the companies' notices, bars from Sina beside Tencent, moves to another exchange (offline)."""
import json
from datetime import date

import pandas as pd
import pytest

from backtesting.data import actions as events
from backtesting.data import sources, spin_offs
from backtesting.data.actions import COMPANY, Text
from backtesting.data.sources import UsDividend
from backtesting.data.spin_offs import SpinOff
from tests.fake_market import World, rows_of

DAY = "2024-01-04"
DAYS = [str(day.date()) for day in pd.bdate_range("2024-01-01", "2024-01-12")]


def raw(before, after, day=DAY):
    prices = [before if each < day else after for each in DAYS]
    return pd.DataFrame({name: prices for name in ("open", "high", "low", "close")}, index=pd.DatetimeIndex(DAYS, name="date"), dtype=float).assign(volume=1e6)


def booked(bars, given, splits=None, table=None, texts=None):
    return events.us(bars, None, splits or {}, table or {}, texts or {}, {DAY: given})


# -- the table --------------------------------------------------------------------------------------------------

def test_the_rows_of_the_table_are_whole():
    rows = json.loads(spin_offs.TABLES["US"].read_text(encoding="utf-8"))["rows"]
    assert len(rows) > 200 and spin_offs.companies() == len({row["ticker"] for row in rows})
    assert len({(row["ticker"], row["ex_date"], row["child"]) for row in rows}) == len(rows), "nothing twice"
    for row in rows + json.loads(spin_offs.TABLES["HK"].read_text(encoding="utf-8"))["rows"]:
        assert date.fromisoformat(row["ex_date"]).weekday() < 5 and row["basis"] in ("notice", "traded") and row["source"].startswith("http"), row
        assert row["value"] == pytest.approx(row["price"] * float(row["new"]) / float(row["old"]), rel=2e-3) and row["value"] > 0, row
        assert 0 < row.get("part", 0.5) < 1, row
    assert {"GE", "T", "MMM", "IBM", "WDC"} <= {row["ticker"] for row in rows}
    days = {}
    for row in rows:
        days.setdefault((row["ticker"], row["ex_date"]), []).append("part" in row)
    assert all(len(set(known)) == 1 for known in days.values()), "of all companies of one day or of none"


def test_two_companies_of_one_day_count_together():
    found = spin_offs.of("RTX")["2020-04-03"]
    assert len(found.children) == 2 and found.value == pytest.approx(15.19 + 45.55 / 2) and spin_offs.of("NOBODY") == {}


# -- booking ----------------------------------------------------------------------------------------------------

def test_the_shares_count_as_cash_of_their_value():
    found = booked(raw(100.0, 80.0), SpinOff(DAY, ("NEWCO",), 20.0))
    assert [(item.ex_date, item.cash, item.kinds, item.sources, item.checked) for item in found] == [(DAY, 20.0, ("spin_off",), (COMPANY,), True)]
    assert [note.kind for note in found.notes] == ["spin_off", "table"] and "NEWCO" in found.notes[0].text and "取自公司公告" in found.notes[0].text
    assert "第一天的成交价" in booked(raw(100.0, 80.0), SpinOff(DAY, ("NEWCO",), 20.0, stated=False)).notes[0].text


def test_the_price_steps_by_the_part_both_companies_say_and_not_by_the_value():
    """The parent opens 10 % higher that day, and so did the new company: the holder made 10 %, and not 88 / (100 - 20) - 1."""
    for given in (SpinOff(DAY, ("NEWCO",), 22.0, part=0.2), SpinOff(DAY, ("NEWCO",), 22.0)):
        [action] = booked(raw(100.0, 88.0), given)
        assert (action.cash, action.spun, action.spun_part) == (22.0, 22.0, 0.2) and 88.0 / (100.0 * action.price_factor(100.0)) == pytest.approx(1.1)


#: ticker, first day apart, the parent's close before, its open, high, low and close that day, the new company's close (as traded; Sina).
FIRST_DAYS = [
    ("GE", "2019-02-26", 10.82, (10.79, 10.9, 10.53, 10.66), 73.96), ("GE", "2023-01-04", 84.98, (68.41, 70.2, 66.75, 70.2), 60.49),
    ("GE", "2024-04-02", 175.36, (140.53, 144.52, 133.99, 136.47), 140.0), ("T", "2022-04-11", 24.14, (18.89, 19.77, 18.85, 19.63), 24.78),
    ("MMM", "2024-04-01", 106.07, (91.05, 94.34, 88.23, 94.02), 69.1), ("DHR", "2023-10-02", 248.1, (219.02, 221.66, 208.96, 213.74), 85.12),
    ("IBM", "2021-11-04", 127.13, (123.05, 123.34, 119.9, 120.85), 26.38), ("DELL", "2021-11-02", 111.51, (56.66, 57.34, 53.01, 54.61), 134.87),
    ("EXC", "2022-02-02", 57.83, (41.06, 43.09, 40.8, 42.86), 53.01), ("MRK", "2021-06-03", 75.87, (73.22, 74.0, 72.9, 73.91), 37.0),
    ("CTVA", "2026-10-01", 77.65, (14.44, 14.44, 11.84, 12.57), 68.26), ("BDX", "2022-04-01", 266.0, (260.55, 263.7, 258.14, 262.5), 30.5)]


def test_the_day_of_real_spin_offs_is_what_a_holder_of_both_companies_made():
    rows = {(row["ticker"], row["ex_date"]): row for row in json.loads(spin_offs.TABLES["US"].read_text(encoding="utf-8"))["rows"]}
    ours, naive = [], []
    for ticker, day, before, (opened, high, low, close), child in FIRST_DAYS:
        days = pd.DatetimeIndex([pd.Timestamp(day) - pd.offsets.BDay(1), pd.Timestamp(day)], name="date")
        bars = pd.DataFrame({"open": [before, opened], "high": [before, high], "low": [before, low], "close": [before, close]}, index=days).assign(volume=1e6)
        [action] = events.us(bars, None, {}, {}, {}, spin_offs.of(ticker))
        row = rows[ticker, day]
        made = (close + child * float(row["new"]) / float(row["old"])) / before - 1
        ours.append(abs(close / before / action.price_factor(before) - 1 - made))
        naive.append(abs(close / (before - action.cash) - 1 - made))
    assert max(ours) < 0.03 and sum(ours) < 0.08, ours
    assert max(naive) > 0.25 and sum(naive) > 4 * sum(ours), "the value taken off the close before: Corteva would have made 34 % instead of 4 %"


def test_prices_that_lost_it_long_ago_do_not_lose_it_again():
    """Tencent has taken some old spin-offs out of all prices before them."""
    found = booked(raw(100.0, 101.0), SpinOff(DAY, ("NEWCO",), 20.0))
    assert list(found) == [] and found.notes[0].kind == "unchecked" and "没有相应的落差" in found.notes[0].text
    assert booked(raw(100.0, 101.0), SpinOff(DAY, ("NEWCO",), 2.0))[0].cash == 2.0, "a small one cannot be seen and is taken as announced"


@pytest.mark.parametrize("told", [{"table": {DAY: UsDividend(20.6, 0.0, None)}}, {"table": {DAY: UsDividend(0.0, 19.0, None)}},
                                  {"texts": {DAY: Text(cash=20.0)}}, {"table": {DAY: UsDividend(20.6, 0.0, None)}, "texts": {DAY: Text(cash=20.6)}}])
def test_a_source_that_writes_the_shares_down_as_a_dividend_is_not_added(told):
    found = booked(raw(100.0, 80.0), SpinOff(DAY, ("NEWCO",), 20.0), **told)
    assert [(item.cash, item.kinds) for item in found] == [(20.0, ("spin_off",))]


def test_a_real_dividend_of_the_day_is_added():
    found = booked(raw(100.0, 79.5), SpinOff(DAY, ("NEWCO",), 20.0), table={DAY: UsDividend(0.5, 0.0, None)}, texts={DAY: Text(cash=0.5)})
    assert found[0].cash == 20.5 and set(found[0].kinds) == {"cash", "spin_off"}
    paid = booked(raw(100.0, 70.0), SpinOff(DAY, ("NEWCO",), 20.0, cash=10.0), table={DAY: UsDividend(0.0, 10.0, None)})
    assert paid[0].cash == 30.0, "cash of the same notice"
    assert booked(raw(100.0, 70.0), SpinOff(DAY, ("NEWCO",), 20.0, cash=10.0))[0].cash == 30.0, "also when no source has it"


def test_the_value_counts_per_share_before_a_split_of_the_day():
    """Honeywell, 2026-06-29: one share for two, and a new company. (100 - 40) x 2 = 120."""
    found = booked(raw(100.0, 120.0), SpinOff(DAY, ("NEWCO",), 40.0), splits={DAY: -0.5}, texts={DAY: Text(shares=-0.5)})
    assert found[0].cash == 40.0 and found[0].share_ratio == -0.5 and 100.0 * found[0].price_factor(100.0) == pytest.approx(120.0)


def test_a_split_that_is_not_in_the_price_is_not_booked():
    """DuPont, 2019-06-03: one share for three and a new company, 64.59 before and 65.67 after."""
    kept = raw(64.59, 65.67)
    found = booked(kept, SpinOff(DAY, ("NEWCO",), 8.717), splits={DAY: -2 / 3}, texts={DAY: Text(shares=-2 / 3)})
    assert list(found) == [] and found.notes[0].kind == "no_amount" and "不是当时的成交价" in found.notes[0].text
    assert len(events.us(raw(100.0, 101.0), None, {DAY: 1.0}, {}, {DAY: Text(shares=1.0)}, {})) == 0
    split = events.us(raw(100.0, 52.0), None, {DAY: 1.0}, {}, {DAY: Text(shares=1.0)}, {})
    assert [item.share_ratio for item in split] == [1.0], "it is in the price"
    small = events.us(raw(100.0, 101.0), None, {DAY: 0.05}, {}, {DAY: Text(shares=0.05)}, {})
    assert [item.share_ratio for item in small] == [0.05], "too small to be seen beside the day's own move"


# -- bars -------------------------------------------------------------------------------------------------------

def test_sinas_bars_are_read_and_a_bar_that_is_none_is_left_out(monkeypatch):
    rows = [{"d": "2024-01-03", "o": "10", "h": "11", "l": "9", "c": "10.5", "v": "1000", "a": "10300"},
            {"d": "2024-01-02", "o": "10", "h": "9.95", "l": "9", "c": "9.9", "v": "1000", "a": "0"},
            {"d": "2024-01-04", "o": "10", "h": "8", "l": "7", "c": "7.5", "v": "1000"}]
    monkeypatch.setattr(sources, "read", lambda source, url, params=None: (200, json.dumps(rows).encode()))
    bars = sources.sina_us_bars("TEST")
    assert [str(day.date()) for day in bars.index] == ["2024-01-02", "2024-01-03"] and bars["high"].tolist() == [10.0, 11.0]
    assert pd.isna(bars["amount"].iloc[0]) and bars["amount"].iloc[1] == 10300
    monkeypatch.setattr(sources, "read", lambda *_: (200, b"null"))
    assert sources.sina_us_bars("TEST") is None


@pytest.fixture
def world(monkeypatch, tmp_path):
    world = World(monkeypatch, tmp_path)
    monkeypatch.setattr(sources, "YAHOO_ASKED", False)
    world.market.exchanges["TEST"] = "OQ"
    return world


SPAN = [str(day.date()) for day in pd.bdate_range("2024-05-01", "2024-06-14") if str(day.date()) != "2024-05-27"]
LONG = [str(day.date()) for day in pd.bdate_range("2023-10-02", "2024-06-14")]


def everywhere(world, days, price=10.0):
    world.market.us["TEST"] = [(day, price) for day in days]
    world.market.tencent["usTEST.OQ"] = rows_of(days, close=price, volume=1e6, amount=price * 1e6)


def test_sina_comes_first_and_tencent_is_compared(world):
    everywhere(world, LONG)
    del world.market.us["TEST"][60]
    market = world.load(LONG[0], LONG[-1], ticker="US:TEST")
    assert market.coverage.source == "sina.us_daily" and len(market.raw) == len(LONG), "the day Sina lacks is Tencent's"
    said = world.check("second_source", market)
    assert said.status == "ok" and "腾讯财经" in said.text and LONG[60] in world.check("half_days", market).text


def test_everything_is_tencents_when_sina_is_silent_and_sina_is_asked_again_later(world):
    everywhere(world, SPAN)
    world.market.silent.add("sina_us")
    market = world.load(SPAN[0], SPAN[-1], ticker="US:TEST")
    said = world.check("second_source", market)
    assert market.coverage.source == "tencent.newfqkline" and said.status == "unknown" and "新浪财经" in said.text
    world.market.silent.clear()
    world.market.us["TEST"][5] = (SPAN[5], 13.0)
    world.later(hours=1)
    late = world.load(SPAN[0], SPAN[-1], ticker="US:TEST")
    said = world.check("second_source", late)
    assert late.coverage.source == "tencent.newfqkline" and said.status != "unknown"
    assert "新浪财经" in said.text and SPAN[5] in said.text, "Tencent's bars are compared with Sina's, not with Tencent's own"


def test_a_stock_only_tencent_knows_is_not_called_checked(world):
    world.market.tencent["usTEST.OQ"] = rows_of(SPAN, close=10.0, volume=1e6, amount=1e7)
    said = world.check("second_source", world.load(SPAN[0], SPAN[-1], ticker="US:TEST"))
    assert said.status == "unknown" and "没有回答" not in said.text


def test_the_years_before_a_move_come_from_the_old_exchange_and_confirm_nothing(world):
    """Honeywell: New York until 2021, Nasdaq since; Tencent's Nasdaq code begins with the thin trade before a spin-off."""
    old, new = SPAN[:15], SPAN[15:]
    world.market.us["TEST"] = [(day, 12.0) for day in new]
    world.market.tencent["usTEST.N"] = rows_of(old, close=12.0, volume=1e6, amount=1.2e7)
    world.market.tencent["usTEST.OQ"] = rows_of(new[-6:], close=[30.0, 30.0, 12.0, 12.0, 12.0, 12.0], volume=[1e4, 1e4, 1e6, 1e6, 1e6, 1e6], amount=1.2e7)
    market = world.load(SPAN[0], SPAN[-1], ticker="US:TEST")
    assert len(market.raw) == len(SPAN) and set(market.raw["close"]) == {12.0} and market.listed is None
    said = world.check("second_source", market)
    assert said.status == "unknown" and said.detail["partly"], said.text                    # four days of 32: no tick
    assert said.detail["compared"] == 4 and new[-4] in said.text and SPAN[0] not in said.text, said.text
    assert set(market.coverage.source.split("+")) == {"sina.us_daily", "tencent.newfqkline"}


def test_only_the_time_before_the_move_is_tencents_alone(world):
    old, new = SPAN[:15], SPAN[15:]
    world.market.us["TEST"] = [(day, 12.0) for day in new]
    world.market.tencent["usTEST.N"] = rows_of(old, close=12.0, volume=1e6, amount=1.2e7)
    market = world.load(old[0], old[-1], ticker="US:TEST")
    assert market.coverage.source == "tencent.newfqkline" and world.check("second_source", market).status == "unknown"


def test_a_new_listing_begins_on_its_first_day_when_tencent_can_say_so(world):
    everywhere(world, SPAN[15:], 12.0)
    market = world.load(SPAN[0], SPAN[-1], ticker="US:TEST")
    assert market.listed == SPAN[15] and len(market.raw) == len(SPAN) - 15


def test_sinas_bars_are_enough_when_tencent_is_silent(world):
    """Whether it was listed that day or came from another exchange is then not known."""
    world.market.us["TEST"] = [(day, 12.0) for day in SPAN[15:]]
    world.market.silent.add("tencent")
    bars = world.repo.loader.get_daily("US:TEST", SPAN[0], SPAN[-1], "")
    assert len(bars) == len(SPAN) - 15 and "listed" not in bars.attrs
