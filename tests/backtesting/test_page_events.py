"""The list of events of a run: a spin-off names the company that was handed out."""
from types import SimpleNamespace

import pandas as pd
import pytest

from backtesting import page_result
from backtesting.contracts import CorporateAction
from backtesting.data import catalogue

SPUN = {"cash": 35.71, "spun": 35.71, "spun_part": 0.202633, "kinds": ("spin_off",), "sources": ("company",)}


def rows(ticker, *actions):
    """The rows of the page for these events, for somebody who held 10 shares."""
    booked = [{"ex_date": action.ex_date, "symbol": ticker, "dividend": action.cash * 10, "fraction_cash": 0.0, "shares_before": 10, "shares_after": 10} for action in actions]
    found = SimpleNamespace(record={"symbol": ticker, "events": booked, "dates": ["2016-01-04"]}, currency="USD")
    return page_result.run_events(found, [(action.ex_date, action, 0.8) for action in actions])


def test_a_spin_off_says_which_company_was_handed_out():
    shown, = rows("US:GE", CorporateAction("2024-04-02", **SPUN))
    assert (shown["kind"], shown["child"], shown["received"]) == ("spin_off", "GE Vernova", 357.1)


def test_two_companies_of_one_day_are_both_named():
    shown, = rows("US:HLT", CorporateAction("2017-01-04", **SPUN))
    assert shown["child"] == "Hilton Grand Vacations、Park Hotels & Resorts"


@pytest.mark.parametrize("ticker, action", [
    ("US:GE", CorporateAction("2024-04-02", cash=0.28, kinds=("cash",))),              # a dividend on the day of a spin-off
    ("US:GE", CorporateAction("2020-01-02", **SPUN)),                                  # one that the table does not have
    ("HKG:00700", CorporateAction("2024-04-02", **SPUN)),                              # the table is of US companies
])
def test_no_company_is_named_that_is_not_known(ticker, action):
    shown, = rows(ticker, action)
    assert shown["child"] is None


def test_the_page_of_a_stock_names_the_company_as_the_page_of_a_run_does():
    days = pd.DatetimeIndex(["2024-04-01", "2024-04-02", "2024-04-03"], name="date")
    bars = pd.DataFrame({name: [175.0, 140.0, 141.0] for name in ("open", "high", "low", "close")} | {"volume": 1e6}, index=days)
    actions = [CorporateAction("2024-04-02", **SPUN), CorporateAction("2024-04-03", cash=0.28, kinds=("cash",))]
    shown = catalogue._series("US:GE", "GE", "USD", bars, actions, "sina.us_daily")["events"]
    assert [(event["kind"], event["child"]) for event in shown] == [("spin_off", "GE Vernova"), ("cash", None)]
