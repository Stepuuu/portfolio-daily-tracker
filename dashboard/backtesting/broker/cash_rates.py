"""What cash can earn without risk: cash_rates.json, yearly rates of short government paper by date.

    cash_rate("CNY", "2024-01-02")  ->  0.0206...

``cash_rate(currency, P)`` is the rate from the close of session P until the next
session T: interest = cash x rate x calendar days from P to T / 365. The figure is
that of P itself, so nothing after the close of P is used. A day before the first
row has the first row's rate, a day after the last row the last one's; the file
names its sources, how the rows were made and the last day that was read.
"""
from __future__ import annotations

import json
from bisect import bisect_right
from functools import lru_cache
from pathlib import Path
from typing import Dict, List, Tuple

RATES_FILE = Path(__file__).with_name("cash_rates.json")


@lru_cache(maxsize=1)
def cash_table() -> dict:
    """The parsed file."""
    return json.loads(RATES_FILE.read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def _rows() -> Dict[str, Tuple[List[str], List[float]]]:
    return {currency: ([row["from"] for row in part["rows"]], [float(row["rate"]) for row in part["rows"]])
            for currency, part in cash_table()["currencies"].items()}


def cash_rate(currency: str, day) -> float:
    """Yearly rate (0.02 = 2%) in `currency` (CNY, HKD, USD) from the close of `day` on. ValueError for another currency or
    a day that is none."""
    from .fees import _to_date

    rows, when = _rows().get(currency), _to_date(day)
    if rows is None:
        raise ValueError(f"no cash rates for {currency!r}; there are {', '.join(_rows())}")
    if when is None:
        raise ValueError(f"cash_rate needs a day, got {day!r}")
    starts, rates = rows
    return rates[max(bisect_right(starts, when.isoformat()) - 1, 0)]
