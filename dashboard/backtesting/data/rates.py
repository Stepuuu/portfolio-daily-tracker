"""Hong Kong dollars for one unit of another currency: good enough to tell whether two amounts are the same one. An amount
nobody states in Hong Kong dollars is converted with them too, and the check of the events says so.

The US dollar has been tied to 7.75 to 7.85 since 1983. The other currencies come from ``hkd_rates.json``, the average of each month; a later
month than the last one takes the last one, an earlier one the first.
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any, Mapping, Optional

TABLE = Path(__file__).with_name("hkd_rates.json")
USD = 7.8


@lru_cache(maxsize=1)
def _table() -> Mapping[str, Any]:
    return json.loads(TABLE.read_text(encoding="utf-8"))


def _month(text: str) -> int:
    return int(text[:4]) * 12 + int(text[5:7])


def hkd(currency: str, day: str) -> Optional[float]:
    """What one unit of ``currency`` was worth in Hong Kong dollars in the month of ``day``; None for a currency nobody keeps here."""
    if currency == "HKD":
        return 1.0
    if currency == "USD":
        return USD
    table = _table()
    row = table["rates"].get(currency)
    return None if row is None else row[min(max(_month(day) - _month(table["first"]), 0), len(row) - 1)]
