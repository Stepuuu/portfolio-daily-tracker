"""Multi-stock custom allocation using only synthetic histories and the ordinary API."""
import pytest

from backtesting.portfolio import own_code
from backtesting.run_spec import UserError
from tests.backtesting.portfolio.test_service import BASE, TOP, client, made, three  # noqa: F401
from tests.backtesting.test_search import service  # noqa: F401
from tests.backtesting.test_service import frames, loader, svc  # noqa: F401
from tests.backtesting.portfolio.own import stock, weekdays

SOURCE = """def weights(closes, top=2, lookback=20):
    if len(closes) <= lookback:
        return None
    gain = closes.iloc[-1] / closes.iloc[-1 - lookback] - 1
    return {ticker: 1 / top for ticker in gain.nlargest(top).index}
"""
CODE = {**TOP, "method": {"kind": "code", "source": SOURCE, "params": {"top": 2}, "lookback": 20}}


def test_gate_before_download_or_execution(client, monkeypatch):
    monkeypatch.delenv("TRACKER_ALLOW_CUSTOM_STRATEGIES", raising=False)
    for path in ("runs", "preflight"):
        assert client.post(f"{BASE}/{path}", json=CODE).status_code == 403
    monkeypatch.setenv("TRACKER_ALLOW_CUSTOM_STRATEGIES", "1")
    monkeypatch.setenv("TRACKER_DEMO_MODE", "1")
    assert client.post(f"{BASE}/runs", json=CODE).status_code == 403


def test_weights_in_the_child_match_the_builtin_rank(client, monkeypatch):
    monkeypatch.setenv("TRACKER_ALLOW_CUSTOM_STRATEGIES", "1")
    preflight = client.post(f"{BASE}/preflight", json=CODE).json()
    assert any(note["id"] == "estimate" for note in preflight["notes"])
    expected = made(client, {**TOP, "method": {**TOP["method"], "skip_falling": False}})["result"]
    result = made(client, CODE)["result"]
    assert result["fills"] == expected["fills"]
    assert result["now"]["weights"] == expected["now"]["weights"]
    assert result["code_check"]["checked"] == 5
    assert all(row["status"] == "ok" for row in result["trust"]["checks"] if row["id"] in {"books", "rules", "repeat"})


def test_score_through_routes_uses_cap_and_leaves_cash(client):
    spec = {"kind": "score", "trend": 0, "count": 2, "lookback": 20, "skip_falling": False, "cap": 0.2}
    result = made(client, {**TOP, "method": spec, "schedule": {"every": "day"}})["result"]
    assert sorted(result["now"]["weights"].values()) == [0.2, 0.2]
    assert result["now"]["next"]
    assert all(row["status"] == "ok" for row in result["trust"]["checks"] if row["id"] in {"books", "rules"})
    assert client.post(f"{BASE}/runs", json={**TOP, "method": {**spec, "cap": 2}}).status_code == 422


@pytest.mark.parametrize("answer", ["{'BAD': 0.5}", "dict.fromkeys(closes, 0.9)", "{closes.columns[0]: -0.1}",
                                    "{closes.columns[0]: float('nan')}"])
def test_bad_weights_cannot_reach_account(answer, monkeypatch):
    monkeypatch.setenv("TRACKER_ALLOW_CUSTOM_STRATEGIES", "1")
    days = weekdays("2025-05-05", 10)
    stocks = [stock(t, dict.fromkeys(days, 20)) for t in ("SHA:600001", "SHE:000001")]
    with pytest.raises(UserError):
        own_code.decisions({"source": "def weights(closes):\n    return " + answer}, stocks, days, set(days))


def test_retained_history_and_previous_weights_are_private_copies(monkeypatch):
    monkeypatch.setenv("TRACKER_ALLOW_CUSTOM_STRATEGIES", "1")
    days = weekdays("2025-05-05", 10)
    stocks = [stock(t, dict.fromkeys(days, 20)) for t in ("SHA:600001", "SHE:000001")]
    source = """saved = []
def weights(closes, held, turnover):
    assert all(len(x) == length and x.index[-1] == end for x, length, end in saved)
    saved.append((closes, len(closes), closes.index[-1]))
    assert closes.iloc[0, 0] == 20 and turnover.index.equals(closes.index)
    closes.iloc[0, 0] = 77
    print(len(closes))
    return {closes.columns[0]: held[closes.columns[0]] + 0.05}
"""
    by_day, details = own_code.decisions({"source": source}, stocks, days, set(days))
    assert by_day[days[-1]]["SHA:600001"] == pytest.approx(0.5)
    assert details["logs"] == [str(i) for i in range(1, 11)]


def test_none_means_keep_the_current_holdings_not_sell_everything(client, monkeypatch):
    monkeypatch.setenv("TRACKER_ALLOW_CUSTOM_STRATEGIES", "1")
    source = """def weights(closes, held):
    return None if any(held.values()) else {closes.columns[0]: 0.5}
"""
    run = made(client, {**CODE, "method": {"kind": "code", "source": source}})
    assert run["result"]["now"]["unchanged"] is True
    answer = client.post(f"{BASE}/runs/{run['id']}/now", json={"held": {"600519": 500}}).json()
    assert sum(row["target"] for row in answer["rows"]) == 500
    assert all(row["change"] == 0 for row in answer["rows"])


def test_reordered_replay_catches_a_hidden_counter(monkeypatch):
    monkeypatch.setenv("TRACKER_ALLOW_CUSTOM_STRATEGIES", "1")
    days = weekdays("2025-05-05", 10)
    stocks = [stock(t, dict.fromkeys(days, 20)) for t in ("SHA:600001", "SHE:000001")]
    source = """calls = []
def weights(closes):
    calls.append(1)
    return {closes.columns[0]: len(calls) / 100}
"""
    with pytest.raises(UserError, match="重算不一致"):
        own_code.decisions({"source": source}, stocks, days, set(days))


def test_skip_the_first_decisions_rebases_all_lines_together(client, monkeypatch):
    monkeypatch.setenv("TRACKER_ALLOW_CUSTOM_STRATEGIES", "1")
    source = """def weights(closes):
    if closes.index[-1].year < 2026:
        return None
    return {closes.columns[0]: 0.5}
"""
    result = made(client, {**CODE, "method": {"kind": "code", "source": source}})["result"]
    series = result["series"]
    assert series["dates"][0] == result["rebalances"][0]["date"]
    assert series["dates"][0].startswith("2026-01")
    assert series["equity"][0] == series["hold"][0] == series["stock"][0] == series["capital"]
    assert any(note["id"] == "warmup" and series["dates"][0] in note["text"] for note in result["notes"])
