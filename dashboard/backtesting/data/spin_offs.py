"""Spin-offs from the companies' own notices: what one old share gave up, by ex-date.

No source the program may ask shows a spin-off, and without it the day looks like a fall. ``us_spin_offs.json`` and ``hk_spin_offs.json`` were
put together by hand. A row states the shares of the new company for each old one, its price and where both were read. ``basis``: "notice" when
the company states the price (Form 8937, a tax sheet), "traded" when the ratio and the day are the company's and the price is that of the first
day of trading. ``value`` counts per share as held BEFORE a split of the same day, in dollars of the market; ``part`` is what it was of the value
of both companies, from the prices of both at one time (absent when only the new company's was found: actions.py then takes the middle of the
parent's day). The tables are not complete: ``companies`` and ``read_on`` say what the one of the US covers; of Hong Kong there are single rows.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Dict, List, Mapping, Optional, Tuple

from backtesting.contracts import CorporateAction
from core.texts import msg

TABLES = {"US": Path(__file__).with_name("us_spin_offs.json"), "HK": Path(__file__).with_name("hk_spin_offs.json")}
MARKETS = {"US": "US", "HKG": "HK"}                              # by the first part of a ticker


@dataclass(frozen=True)
class SpinOff:
    """What the holder of one share got on ``day``: shares of ``children`` worth ``value``, and ``cash`` beside them, in dollars of the market."""
    day: str
    children: Tuple[str, ...]
    value: float
    cash: float = 0.0
    stated: bool = True                  # the company states the price, not only the number of shares
    part: Optional[float] = None         # value / (value + the price of the old share without it), both of the same time


@lru_cache(maxsize=4)
def _table(market: str) -> Tuple[str, Mapping[str, Mapping[str, SpinOff]]]:
    if market not in TABLES:
        return "", {}
    content = json.loads(TABLES[market].read_text(encoding="utf-8"))
    rows: Dict[Tuple[str, str], List[dict]] = {}
    for row in content["rows"]:
        rows.setdefault((row["ticker"], row["ex_date"]), []).append(row)
    out: Dict[str, Dict[str, SpinOff]] = {}
    for (ticker, day), found in rows.items():
        out.setdefault(ticker, {})[day] = SpinOff(day, tuple(row["child"] for row in found), round(sum(row["value"] for row in found), 6),
                                                  sum(row.get("also_cash", 0.0) for row in found), all(row["basis"] == "notice" for row in found),
                                                  round(sum(row["part"] for row in found), 6) if all("part" in row for row in found) else None)
    return content["read"], out


def of(code: str, market: str = "US") -> Mapping[str, SpinOff]:
    """{ex-date: SpinOff} of a stock of the US or Hong Kong (``HK``); {} when the table has none, and for every other market."""
    return _table(market)[1].get(code, {})


def handed_out(ticker: str, action: CorporateAction) -> Optional[str]:
    """The company, or companies, a spin-off of ``US:GE`` handed out, when the table has it; None for every other event."""
    place, _, code = ticker.partition(":")
    given = of(code, MARKETS.get(place, "")).get(action.ex_date) if "spin_off" in action.kinds else None
    return msg("、").join(given.children) if given else None


def companies() -> int:
    """How many US companies the table has."""
    return len(_table("US")[1])


def read_on() -> str:
    """The day the notices of the US companies were read."""
    return _table("US")[0]
