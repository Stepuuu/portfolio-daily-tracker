"""Every row of broker/fee_schedules.json, on the last day of the old rate and the first day of the new one; Hong Kong's stamp
duty exemptions; and that the fee estimate of the bookkeeping (core/fees.py, a copy of its own) charges the same."""
from datetime import date, timedelta

import pytest

from backtesting.broker import market_rules
from backtesting.broker.fees import FeeSchedule, compute_fees, default_schedule
from backtesting.contracts import InstrumentFacts as Facts
from core import fees as booked

MILLION = {"quantity": 10_000, "price": 100.0}


def part(name, symbol, day, side="sell", **kwargs):
    return getattr(compute_fees(symbol, side, when=day, **MILLION, **kwargs), name)


@pytest.mark.parametrize("name,symbol,last_old,old,first_new,new", [
    # for a trade of 1,000,000
    ("stamp_duty", "600519", "2023-08-27", 1000.0, "2023-08-28", 500.0),
    ("transfer_fee", "600519", "2022-04-28", 20.0, "2022-04-29", 10.0),
    ("stamp_duty", "HKG:00700", "2021-07-31", 1000.0, "2021-08-01", 1300.0),
    ("stamp_duty", "HKG:00700", "2023-11-16", 1300.0, "2023-11-17", 1000.0),
    ("trading_fee", "HKG:00700", "2022-12-31", 50.0, "2023-01-01", 56.5),
    ("sfc_levy", "HKG:00700", "2006-11-30", 50.0, "2006-12-01", 40.0),
    ("sfc_levy", "HKG:00700", "2010-09-30", 40.0, "2010-10-01", 30.0),
    ("sfc_levy", "HKG:00700", "2014-10-31", 30.0, "2014-11-01", 27.0),
    ("afrc_levy", "HKG:00700", "2021-12-31", 0.0, "2022-01-01", 1.5),
    ("sec_fee", "AAPL", "2015-02-13", 22.1, "2015-02-14", 18.4),
    ("sec_fee", "AAPL", "2016-02-15", 18.4, "2016-02-16", 21.8),
    ("sec_fee", "AAPL", "2017-07-03", 21.8, "2017-07-04", 23.1),
    ("sec_fee", "AAPL", "2018-05-21", 23.1, "2018-05-22", 13.0),
    ("sec_fee", "AAPL", "2019-04-15", 13.0, "2019-04-16", 20.7),
    ("sec_fee", "AAPL", "2020-02-17", 20.7, "2020-02-18", 22.1),
    ("sec_fee", "AAPL", "2021-02-24", 22.1, "2021-02-25", 5.1),
    ("sec_fee", "AAPL", "2022-05-13", 5.1, "2022-05-14", 22.9),
    ("sec_fee", "AAPL", "2023-02-26", 22.9, "2023-02-27", 8.0),
    ("sec_fee", "AAPL", "2024-05-21", 8.0, "2024-05-22", 27.8),
    ("sec_fee", "AAPL", "2025-05-13", 27.8, "2025-05-14", 0.0),
    ("sec_fee", "AAPL", "2026-04-03", 0.0, "2026-04-04", 20.6),
])
def test_a_rate_changes_on_its_day(name, symbol, last_old, old, first_new, new):
    assert (part(name, symbol, last_old), part(name, symbol, first_new)) == (old, new)


@pytest.mark.parametrize("name,symbol,first,amount", [
    ("stamp_duty", "600519", "2008-09-19", 1000.0), ("transfer_fee", "600519", "2015-08-01", 20.0),
    ("stamp_duty", "HKG:00700", "2001-09-01", 1000.0), ("trading_fee", "HKG:00700", "2000-09-01", 50.0),
    ("sfc_levy", "HKG:00700", "2005-12-19", 50.0), ("afrc_levy", "HKG:00700", "2000-09-01", 0.0),
    ("sec_fee", "AAPL", "2014-03-18", 22.1),
])
def test_a_trade_before_the_first_row_uses_it_and_says_so(name, symbol, first, amount):
    before = (date.fromisoformat(first) - timedelta(days=1)).isoformat()
    for day, assumed in ((before, True), (first, False)):
        cost = compute_fees(symbol, "sell", when=day, **MILLION)
        assert getattr(cost, name) == amount and (name in cost.assumed_components) is assumed


def test_every_change_of_the_table_is_tested_here():
    """A row added to the table without a test fails here."""
    marks = {test: [mark for mark in test.pytestmark if mark.name == "parametrize"][0].args[1]
             for test in (test_a_rate_changes_on_its_day, test_a_trade_before_the_first_row_uses_it_and_says_so)}
    markets = {"600519": "a_share", "HKG:00700": "hk", "AAPL": "us"}
    tested = {(markets[row[1]], row[0], row[4]) for row in marks[test_a_rate_changes_on_its_day]}
    tested |= {(markets[row[1]], row[0], row[2]) for row in marks[test_a_trade_before_the_first_row_uses_it_and_says_so]}
    assert tested == {(market, name, row["from"]) for market, spec in default_schedule().data["markets"].items()
                      for name, component in spec["components"].items() for row in component["rows"]}


# ------------------------------------------------------------------ #
#  Hong Kong: who pays no stamp duty
# ------------------------------------------------------------------ #

@pytest.mark.parametrize("symbol,last_old,first_new", [
    ("HKG:02800", "2015-02-12", "2015-02-13"), ("HKG:82800", "2015-02-12", "2015-02-13"), ("HKG:07226", "2015-02-12", "2015-02-13"),
    ("HKG:00823", "2024-12-20", "2024-12-21"), ("HKG:87001", "2024-12-20", "2024-12-21"),
])
@pytest.mark.parametrize("side", ["buy", "sell"])
def test_funds_and_trusts_are_exempt_from_their_day_on(symbol, last_old, first_new, side):
    assert (part("stamp_duty", symbol, last_old, side), part("stamp_duty", symbol, first_new, side)) == (1000.0, 0.0)
    after = compute_fees(symbol, side, when=first_new, **MILLION)
    assert after.trading_fee > 0 and after.sfc_levy > 0                    # only the stamp duty
    assert after.total == pytest.approx(after.commission + after.trading_fee + after.sfc_levy + after.afrc_levy)


def test_a_stated_exemption_wins_over_the_code():
    exempt, charged = Facts(stamp_exempt=True), Facts(stamp_exempt=False)
    assert part("stamp_duty", "HKG:00700", "2015-02-13", facts=exempt) == 0.0
    assert part("stamp_duty", "HKG:00700", "2015-02-12", facts=exempt) == 1000.0          # since when: the day of the funds
    assert part("stamp_duty", "HKG:00823", "2024-12-20", facts=exempt) == 1000.0          # a trust has its own day
    assert part("stamp_duty", "HKG:02800", "2024-06-03", facts=charged) == 1000.0
    assert part("stamp_duty", "HKG:02800", "2024-06-03", facts=Facts()) == 0.0
    assert part("stamp_duty", "HKG:DEMO", "2024-06-03") == 1000.0
    assert part("stamp_duty", "HKG:DEMO", "2024-06-03", facts=exempt) == 0.0
    assert part("stamp_duty", "600519", "2024-06-03", facts=exempt) == 500.0               # a rule of Hong Kong only


def test_an_exempt_trade_before_the_stamp_duty_table_is_not_flagged_for_it():
    schedule = FeeSchedule({"version": "t", "markets": {"hk": {"components": {"stamp_duty": {
        "sides": ["buy"], "applies_to": ["stock"], "rounding": "dollar_up", "rows": [{"from": "2020-01-01", "rate": "0.001"}],
        "exemptions": {"hk_etf": {"from": "2015-02-13"}}}}}}})
    cost = compute_fees("HKG:02800", "buy", when="2016-01-04", schedule=schedule, **MILLION)
    assert (cost.stamp_duty, cost.assumed) == (0.0, False)
    del schedule.data["markets"]["hk"]["components"]["stamp_duty"]["exemptions"]           # a table without exemptions
    assert compute_fees("HKG:02800", "buy", when="2024-01-02", schedule=schedule, **MILLION).stamp_duty == 1000.0


# ------------------------------------------------------------------ #
#  The bookkeeping's own copy
# ------------------------------------------------------------------ #

PROFILE = {"a_share": {"commission_rate": "0.00025", "commission_min": "5", "waive_minimum": False}}


def test_the_bookkeeping_charges_the_same_on_every_day_a_rate_changes():
    schedule = default_schedule()
    tables = {"stamp_duty": booked.STAMP_DUTY_SELL, "transfer_fee": booked.TRANSFER_FEE}
    days = {start for table in tables.values() for start, _ in table}
    days |= {date.fromisoformat(row["from"]) for name in tables for row in schedule.components("a_share")[name]["rows"]}
    days |= {day - timedelta(days=1) for day in days} | {date(2026, 12, 24)}
    for name, table in tables.items():
        for day in sorted(day for day in days if day >= table[0][0]):
            assert schedule.rate("a_share", name, day) == (booked._rate_on(table, day), False), (name, day)
    compared = 0
    for day in sorted(day for day in days if day >= date(2015, 8, 1)):
        for ticker in ("SHA:600519", "SHE:300750", "SHA:688981", "SHA:510300", "SHE:159915"):
            for side in ("buy", "sell"):
                for quantity, price in ((100, "1680.55"), (300, "3.17")):
                    ours = compute_fees(ticker, side, quantity, price, day)
                    theirs = booked.estimate(PROFILE, ticker, side, quantity, price, day)
                    assert ours.total == float(theirs.total), (ticker, side, day)
                    compared += 1
    assert compared >= 100


def test_the_classes_with_an_exemption_are_the_lists_of_market_rules():
    exemptions = default_schedule().components("hk")["stamp_duty"]["exemptions"]
    assert set(exemptions) == {market_rules.HK_ETF, market_rules.HK_REIT}
    assert all("https://" in row["source"] for row in exemptions.values())
