"""Shared examples of the account rules: ``ledger.json`` (its own ``about`` says how to read it) and how to load them.

    from tests.backtesting.golden import golden, ledger, ledgers, market_data

    for case in ledgers():                        # 19 cases: {"id", "why", "input", "expected"}
        market = market_data(case)                # a contracts.MarketData with the bars, events and sessions of the case

ENGINE and PROOF compare with the same file; test_golden.py works every number out again with exact fractions."""
import json
from pathlib import Path
from typing import Any, Dict, List

import pandas as pd

from backtesting.contracts import CorporateAction, InstrumentFacts, MarketData

PATH = Path(__file__).resolve().parents[3] / "dashboard" / "backtesting" / "golden_ledgers.json"          # the program checks itself with them too (backtesting/selfcheck.py)


def golden() -> Dict[str, Any]:
    """The whole file, read anew: a test may change what it gets."""
    data = json.loads(PATH.read_text("utf8"))
    assert data["format"] == 1
    return data


def ledgers() -> List[Dict[str, Any]]:
    return golden()["ledgers"]


def ledger(case_id: str) -> Dict[str, Any]:
    """One case by its id (L4_split_in_halt) or the part before the first underscore (L4)."""
    return next(case for case in ledgers() if case_id in (case["id"], case["id"].split("_")[0]))


def bars(case: Dict[str, Any]) -> pd.DataFrame:
    """The raw bars of a case: open, high, low, close, volume on the days that have one."""
    rows = case["input"]["bars"]
    return pd.DataFrame(list(rows.values()), columns=["open", "high", "low", "close", "volume"], index=pd.DatetimeIndex(list(rows)),
                        dtype=float)


def actions(case: Dict[str, Any]) -> List[CorporateAction]:
    return [CorporateAction(**action) for action in case["input"]["actions"]]


def market_data(case: Dict[str, Any]) -> MarketData:
    given = case["input"]
    return MarketData.build(given["symbol"], bars(case), actions(case), sessions=given["sessions"], tick=given["tick"],
                            facts=InstrumentFacts(lot=given["lot"], lot_source="rule"))
