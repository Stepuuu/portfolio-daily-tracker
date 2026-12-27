"""Events that only a company's own notice tells: tables put together by hand, one row for one event, each with the notice it was read in.

``reorganisations.json``    mainland companies whose capital reserve became new shares under a plan approved by a court. No list of dividends has
                            them, and the exchange's reference price does not say who got the shares: mostly creditors and investors, in some
                            plans also the small holders. A row states what an ordinary holder got for one share. 0 is a statement too; null:
                            the notice says that such holders got shares and not how many for one share.
``other_events.json``       a repayment of capital together with a merger of the shares, a split no list has, a dividend that was announced
                            under a condition and never paid.

The tables are not complete: ``count`` and ``read_on`` say what the first one covers. A row is never a guess: what no notice states stays out.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, Mapping, Optional

HERE = Path(__file__).parent
MARKETS = {"US": "US", "HK": "HKG"}


@dataclass(frozen=True)
class Reorganisation:
    """What the holder of one share outside the special groups got on ``day``."""
    day: str
    shares: Optional[float]              # new ones; None: some, and the notice does not say how many
    cash: float = 0.0                    # yuan
    reference: Optional[float] = None    # the exchange's reference price of the day, when the notice states it


@dataclass(frozen=True)
class Event:
    """An event of one share held before ``day``, in the currency of the quote."""
    day: str
    cash: float = 0.0
    shares: float = 0.0                  # new shares per share, negative for a merger of shares
    not_paid: float = 0.0                # a dividend that a source lists and that the company did not pay


@lru_cache(maxsize=2)
def _content(name: str) -> Mapping[str, Any]:
    return json.loads((HERE / name).read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def _reorganisations() -> Mapping[str, Mapping[str, Reorganisation]]:
    out: Dict[str, Dict[str, Reorganisation]] = {}
    for row in _content("reorganisations.json")["rows"]:
        out.setdefault(row["code"], {})[row["ex_date"]] = Reorganisation(row["ex_date"], row["shares"], row.get("cash", 0.0), row.get("reference"))
    return out


def reorganisations(code: str) -> Mapping[str, Reorganisation]:
    """{ex-date: Reorganisation} of a mainland stock; {} when the table has none."""
    return _reorganisations().get(code, {})


def others(market: str, code: str) -> Mapping[str, Event]:
    """{ex-date: Event} of a stock of Hong Kong or the US (``HK``, ``US``); {} when the table has none."""
    ticker = f"{MARKETS.get(market)}:{code}"
    return {row["ex_date"]: Event(row["ex_date"], row.get("cash", 0.0), row.get("shares", 0.0), row.get("not_paid", 0.0))
            for row in _content("other_events.json")["rows"] if row["ticker"] == ticker}


def count() -> int:
    """How many reorganisations the table has."""
    return sum(len(rows) for rows in _reorganisations().values())


def read_on() -> str:
    """The day until which notices of reorganisations were looked for."""
    return _content("reorganisations.json")["read"]
