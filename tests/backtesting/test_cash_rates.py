"""broker/cash_rates.json: what idle cash can earn, and cash_rate(currency, day)."""
import hashlib
import json
from datetime import date

import pytest

from backtesting.broker import cash_rates, fees
from backtesting.broker.cash_rates import cash_rate

DATA = json.loads(cash_rates.RATES_FILE.read_text(encoding="utf-8"))


@pytest.mark.parametrize("currency,day,rate", [
    # the first day of a row and the day before it
    ("CNY", "2005-06-14", 0.0212), ("CNY", "2005-06-15", 0.0142), ("CNY", "2005-09-14", 0.0142), ("CNY", "2005-09-15", 0.0116),
    ("CNY", "2006-02-28", 0.0116), ("CNY", "2006-03-01", 0.0168), ("CNY", "2006-05-15", 0.0168), ("CNY", "2006-05-16", 0.0178),
    ("USD", "2005-01-03", 0.0232), ("USD", "2005-01-26", 0.0232), ("USD", "2005-01-27", 0.0244),
    ("HKD", "2005-01-04", 0.0007), ("HKD", "2005-01-05", 0.0022),
])
def test_a_row_holds_from_its_first_day_on(currency, day, rate):
    assert cash_rate(currency, day) == rate


@pytest.mark.parametrize("currency,day,published", [
    # figures of the sources' daily series, looked up apart from the table
    ("USD", "2008-12-10", 0.0), ("USD", "2023-10-06", 0.0563), ("USD", "2016-01-28", 0.0035), ("USD", "2025-01-24", 0.0435),
    ("USD", "2026-12-22", 0.0445), ("HKD", "2007-01-30", 0.038), ("HKD", "2019-01-22", 0.0127), ("HKD", "2025-01-17", 0.0359),
    ("HKD", "2023-11-27", 0.052), ("HKD", "2026-11-30", 0.0295), ("HKD", "2007-12-07", 0.0),
    ("CNY", "2009-03-12", 0.008871), ("CNY", "2014-01-07", 0.042503), ("CNY", "2018-01-29", 0.035101), ("CNY", "2026-12-25", 0.010499),
])
def test_the_table_is_within_a_tenth_of_a_point_of_the_published_figure(currency, day, published):
    assert abs(cash_rate(currency, day) - published) < 0.001


def test_the_ends_of_the_table_and_the_kinds_of_a_day():
    assert cash_rate("CNY", "2005-01-04") == cash_rate("CNY", "1999-12-30") == 0.0212
    for currency, part in DATA["currencies"].items():
        assert cash_rate(currency, "2035-12-31") == float(part["rows"][-1]["rate"])
    import pandas as pd
    assert cash_rate("USD", date(2005, 1, 27)) == cash_rate("USD", pd.Timestamp("2005-01-27 15:00")) == 0.0244


def test_what_it_refuses():
    for currency in ("EUR", "cny", None):
        with pytest.raises(ValueError):
            cash_rate(currency, "2024-01-02")
    for day in (None, "", "soon"):
        with pytest.raises(ValueError):
            cash_rate("USD", day)


def test_the_file_names_its_sources_and_has_no_jump_it_could_have_shown():
    assert DATA["version"] and DATA["known"] and DATA["method"]
    assert set(DATA["currencies"]) == {"CNY", "HKD", "USD"}
    for currency, part in DATA["currencies"].items():
        assert "https://" in part["source"] and part["name"]
        days = [row["from"] for row in part["rows"]]
        assert days == sorted(set(days)) and all(date.fromisoformat(day) for day in days)
        assert days[0] <= "2005-03-15" and days[-1] <= part["checked_to"] and part["checked_to"] >= "2026-11-30"
        rates = [float(row["rate"]) for row in part["rows"]]
        assert all(0 <= rate < 0.07 for rate in rates)
        assert all(abs(one - two) >= 0.001 - 1e-12 for one, two in zip(rates, rates[1:]))      # a row only where something changed


@pytest.mark.parametrize("currency,rows,digest", [("CNY", 372, "c1032f7d90fada5d"), ("HKD", 599, "bd2e5647d03750d1"), ("USD", 344, "c47328ad405de74c")])
def test_the_rows_are_those_made_from_the_sources(currency, rows, digest):
    """They were made by a script from the daily series. Whoever renews them writes the new digest here; a slip of the keyboard
    in one of the rows fails."""
    found = [[row["from"], row["rate"]] for row in DATA["currencies"][currency]["rows"]]
    assert (len(found), hashlib.sha256(json.dumps(found).encode()).hexdigest()[:16]) == (rows, digest)


def test_the_engine_finds_it_beside_the_fees():
    assert fees.cash_rate is cash_rate
