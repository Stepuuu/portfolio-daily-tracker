"""tools/verify_prices.py: what counts as a failure of the table that was checked by hand (offline)."""
import importlib.util
from pathlib import Path
from types import SimpleNamespace

import pytest

SPEC = importlib.util.spec_from_file_location("verify_prices", Path(__file__).resolve().parents[2] / "tools" / "verify_prices.py")
tool = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(tool)


def found(ticker, got, same=True):
    market = SimpleNamespace(actions=[], checks=[], raw=[], coverage=SimpleNamespace(source="tencent"))
    return {"ticker": ticker, "got": got, "misses": tool.misses(ticker, got), "same": same, "market": market, "took": 0.1}


@pytest.fixture
def known(monkeypatch):
    """Nothing is known to be wrong now. These two were, before the table of spin-offs."""
    monkeypatch.setattr(tool, "KNOWN_WRONG", {"US:GE": ((0, 1, 2), "GE Vernova 2024-04-02"), "US:T": ((1, 2), "Warner Bros. Discovery 2022-04-11")})


def test_a_ticker_known_to_be_wrong_is_named_with_its_reason_and_is_no_failure(known):
    results = [found("US:GE", (187.4, 289.8, 55.5)), found("US:T", (71.4, 30.5, 2.9)), found("SHA:600519", tool.EXPECTED["SHA:600519"])]
    assert [tool.verdict(item) for item in results] == ["known", "known", "ok"] and tool.exit_code(results) == 0
    said = tool.remarks(results)
    assert "GE Vernova 2024-04-02" in said[0] and "Warner Bros. Discovery 2022-04-11" in said[1] and len(said) == 2
    assert " known " in tool.line(results[0])


@pytest.mark.parametrize("wrong", [
    found("SHA:600519", (2.5, -15.5, 400.0)), found("US:T", (60.0, 30.5, 2.9)), found("US:AAPL", (81.4, None, 1183.5)),
    {"ticker": "US:GE", "error": "ActionsUnavailable: no answer"}, found("SHA:600519", tool.EXPECTED["SHA:600519"], same=False)])
def test_everything_else_is_one(known, wrong):
    """Also another period of a ticker on the list: AT&T is wrong over five and ten years, not over three."""
    assert tool.exit_code([wrong]) == 1


def test_a_spin_off_may_be_two_percent_beside_the_outside_figure_and_no_more():
    """The outside figure takes the value off the close of the day before."""
    assert tool.misses("US:GE", (260.4, 517.7, 155.8)) == [] and tool.KNOWN_WRONG == {}
    assert tool.misses("US:GE", (187.4, 289.8, 55.5)) == [0, 1, 2], "the shares left out"
    assert tool.misses("US:GE", (268.0, 525.6, 159.6)) == [0] and tool.misses("US:AAPL", (82.5, 96.4, 1183.5)) == [0]


def test_one_that_has_become_right_is_said(known):
    results = [found("US:GE", tool.EXPECTED["US:GE"])]
    assert tool.verdict(results[0]) == "ok" and tool.exit_code(results) == 0 and "Take it out" in tool.remarks(results)[0]


def test_every_reason_belongs_to_a_ticker_of_the_table():
    for ticker, (periods, why) in tool.KNOWN_WRONG.items():
        assert ticker in tool.EXPECTED and set(periods) <= {0, 1, 2} and why


def test_the_cash_that_was_paid_is_the_expected_return():
    """000651 holds its own shares: the exchange's reference price would give 172.6 % over ten years."""
    assert tool.misses("SHE:000651", (50.9, 49.0, 175.2)) == [] and tool.EXPECTED["SHE:000651"] == (50.9, 49.0, 175.2)
