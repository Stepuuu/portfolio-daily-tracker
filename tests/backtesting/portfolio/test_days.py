"""The days of an account and its evenings of decision (portfolio/calendar.py), against the calendars of three markets."""
from datetime import date, timedelta

import pandas as pd
import pytest

from backtesting.contracts import MarketData
from backtesting.portfolio.calendar import account_days, base_day, decision_days, next_decision, open_after
from backtesting.portfolio.contracts import Holding
from tests.backtesting.portfolio.cases import END, MONTH_ENDS, PUBLIC, START, holdings, reference


def stock(days, ticker="SHA:600000", place="CN", sessions=None):
    frame = pd.DataFrame({name: 10.0 for name in ("open", "high", "low", "close")}, index=pd.DatetimeIndex(days)).assign(volume=1e6)
    return Holding(ticker, ticker, {"CN": "CNY", "HK": "HKD", "US": "USD"}[place], place, MarketData.build(ticker, frame, sessions=sessions))


def test_a_market_counts_from_the_first_bar_of_its_first_stock_on():
    six = holdings()
    days = account_days(six)
    assert days == sorted(set().union(*PUBLIC["sessions"].values()))
    later = holdings(["605992"])                                                    # listed on 2023-11-06, in a halt its sessions go on
    assert account_days(later) == [day for day in PUBLIC["sessions"]["CN"] if day >= "2023-11-06"]
    assert account_days(later + holdings(["ZZZA"], first={"ZZZA": "2024-01-03"})) == sorted(
        {day for day in PUBLIC["sessions"]["CN"] if day >= "2023-11-06"} | {day for day in PUBLIC["sessions"]["US"] if day >= "2024-01-03"})


def test_the_base_day_is_the_last_day_with_a_bar_before_the_period():
    six = holdings()
    assert base_day(six, "2023-07-01") == "2023-06-30" == START
    mainland = holdings(["519901", "605991"])
    assert base_day(mainland, "2023-10-05") == "2023-09-28", "a holiday lies between"
    assert base_day(holdings(["519901", "ZZZA"]), "2023-10-05") == "2023-10-04", "New York was open"
    assert base_day(mainland, "2020-01-01") == mainland[0].market.raw.index[0].strftime("%Y-%m-%d"), "no day before: the first bar"
    halted = stock(["2024-03-01", "2024-03-11"], sessions=["2024-03-01", "2024-03-04", "2024-03-05", "2024-03-11"])
    assert base_day([halted], "2024-03-06") == "2024-03-01", "a session on which nothing traded has no price"


def test_month_ends_are_those_of_the_public_set():
    days = [day for day in account_days(holdings()) if START <= day <= END]
    after = open_after(holdings())
    assert decision_days(days, "month", after) == {day for day in MONTH_ENDS if day <= END}
    assert END not in decision_days(days, "month", after), "28 June 2024 was still a session"
    assert decision_days(days[:-3] + ["2024-06-28"], "month", after) >= {"2024-06-28"}


def test_every_period_and_the_end_of_the_data():
    days = [day for day in PUBLIC["sessions"]["CN"] if "2023-08-02" <= day <= "2024-04-30"]
    after = open_after(holdings(["519901"]))
    quarters = decision_days(days, "quarter", after)
    assert quarters == {"2023-08-02", "2023-09-28", "2023-12-29", "2024-03-29"}, "30 April ends a month, no quarter; the base day is always one"
    assert "2024-04-30" in decision_days(days, "month", after) and "2024-04-30" in decision_days(days[:-1] + ["2024-04-30"], "month", after)
    weeks = decision_days(days, "week", after)
    assert {"2023-08-04", "2023-09-28", "2024-02-08"} <= weeks and "2024-04-30" in weeks, "1 to 5 May are holidays"
    assert "2024-04-29" not in decision_days(days[:-1], "week", after), "the calendar has a session on the 30th"
    assert decision_days(days, "once", after) == {days[0]} and decision_days(days, "day", after) == set(days)
    for one, other in zip(sorted(weeks), sorted(weeks)[1:]):
        assert date.fromisoformat(one).isocalendar()[:2] != date.fromisoformat(other).isocalendar()[:2] or one == days[0]
    with pytest.raises(ValueError):
        decision_days(days, "year", after)
    assert decision_days(days, "month", lambda day: None) >= {"2024-04-30"}, "nothing is known of later sessions"


def test_another_market_that_is_still_open_makes_the_end():
    mixed = open_after(holdings(["519901", "ZZZA"]))
    assert open_after(holdings(["519901"]))("2023-09-28") == "2023-10-09" and mixed("2023-09-28") == "2023-09-29"
    days = [day for day in PUBLIC["sessions"]["CN"] if "2023-09-01" <= day <= "2023-09-28"]
    assert "2023-09-28" in decision_days(days, "month", open_after(holdings(["519901"])))
    assert "2023-09-28" not in decision_days(days, "month", mixed)


def test_before_the_calendars_begin_only_weekends_are_known():
    after = open_after(holdings(["519901"]))
    assert after("2015-09-25") == "2015-09-28"
    assert after("2015-09-30") == "2015-10-01", "a holiday it does not know: too early a day, never too late a one"


def test_the_next_evening_of_decision():
    after = open_after(holdings(["519901"]))
    assert next_decision("2023-09-12", "month", after) == "2023-09-28"
    assert next_decision("2023-09-28", "month", after) == "2023-10-31"
    assert next_decision("2023-09-28", "week", after) == "2023-10-13"
    assert next_decision("2023-09-28", "quarter", after) == "2023-12-29"
    assert next_decision("2023-09-28", "once", after) is None and next_decision("2023-09-28", "day", after) is None
    day = date(2024, 1, 1)
    ends = decision_days(PUBLIC["sessions"]["CN"], "month", after)
    while day < date(2024, 5, 1):
        found = next_decision(day.isoformat(), "month", after)
        assert found == min(end for end in ends if end > day.isoformat())
        day += timedelta(days=1)


@pytest.mark.skipif(reference() is None, reason="PDT_REFERENCE is not set")
def test_the_days_of_the_golden_cases():
    data = reference()
    for case in data["cases"]:
        if case["id"] in "abf":
            stocks = holdings(case["stocks"], data)
            days = [day for day in account_days(stocks) if case["start"] <= day <= case["end"]]
            assert decision_days(days, "month", open_after(stocks)) == set(case["decide"]["days"]), case["id"]
