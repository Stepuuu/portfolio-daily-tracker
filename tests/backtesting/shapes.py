"""Compares an answer of the service with the example of its route in the pages' fixture (frontend tests/fixtures/backtest3.json)."""
import json
from pathlib import Path

EXAMPLES = json.loads((Path(__file__).resolve().parents[2] / "dashboard" / "frontend" / "tests" / "fixtures" / "backtest3.json").read_text("utf8"))


def example(route):
    return EXAMPLES[route]


def differences(want, got, path=""):
    """What an answer lacks, or has of another type. Null fits everything; more keys than the example's are allowed; a list is compared by
    its first entries; an empty dictionary in the example says nothing about the keys."""
    if want is None or got is None:
        return []
    if isinstance(want, bool) or isinstance(got, bool):
        return [] if isinstance(want, bool) and isinstance(got, bool) else [f"{path}: {type(want).__name__} / {type(got).__name__}"]
    if isinstance(want, (int, float)) and isinstance(got, (int, float)):
        return []
    if isinstance(want, str) and isinstance(got, str):              # a text that can be translated is a string too
        return []
    if type(want) is not type(got):
        return [f"{path}: {type(want).__name__} / {type(got).__name__}"]
    if isinstance(want, dict):
        found = [f"{path}.{key}: missing" for key in want if key not in got]
        return found + [row for key in want if key in got for row in differences(want[key], got[key], f"{path}.{key}")]
    if isinstance(want, list) and want and got:
        return differences(want[0], got[0], f"{path}[0]")
    return []


def answers_like(route, got):
    json.dumps(got, allow_nan=False)
    assert differences(example(route), got) == []
