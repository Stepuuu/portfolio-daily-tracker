"""What was tried counts, whatever it was called (history/attempts.py), and luck alone is not called ahead (robust.chance_of, the trust panel, searches)."""
import json
import math
import sqlite3
import sys

import numpy as np
import pytest

from backtesting import history, sandbox, sweep_stock
from backtesting.analyzer import robust
from backtesting.history.attempts import Tried, fingerprint, note_attempt, note_attempts, tried
from backtesting.storage import history_db_path
from core.texts import english
from tests.backtesting.no_edge import refined
from tests.backtesting.test_search import search
from tests.backtesting.test_run_checks import finished
from tests.backtesting.test_service import frames, loader, svc, wave  # noqa: F401  (fixtures)

FIVE, TEN = ("2020-01-02", "2024-12-31"), ("2015-01-02", "2024-12-31")


@pytest.fixture(autouse=True)
def own_history(tmp_path, monkeypatch):
    monkeypatch.setenv("TRACKER_BACKTEST_DIR", str(tmp_path / "bt"))


@pytest.fixture
def service(svc, frames):                                                                       # noqa: F811
    svc.strategy_resolver = None
    return svc


# ------------------------------------------------------------------ what is one try, and what another

def test_what_was_tried_on_half_of_a_longer_time_counts_for_it_and_the_other_way_round():
    note_attempts([("US:AAA", *FIVE, "ma", {"n": n}, 0.01 * n, 1258) for n in range(1, 49)])
    assert tried("US:AAA", *TEN, "ma", {"n": 7}).settings == 48, "ten years contain the five on which it was picked"
    note_attempt("US:AAA", *TEN, "ma", {"n": 7}, 0.05, 2516)
    known = tried("US:AAA", *TEN, "ma", {"n": 7})
    assert known.settings == 49, "over ten years it is one more try, not the first"
    assert tried("US:AAA", *FIVE).settings == 49 == history.attempts("US:AAA", *FIVE)
    assert tried("US:AAA", "2024-10-01", "2025-06-30").settings == 49, "three of nine months in common: what was picked for them shows there too"
    assert tried("US:AAA", "2024-12-01", "2025-06-30").settings == 1, "one of seven"
    assert tried("US:BBB", *TEN).settings == 1 and tried("US:AAA", "2025-01-01", "2026-01-01").settings == 1


def test_who_moves_the_beginning_has_tried_again():
    starts = [f"{2020 + month // 12}-{month % 12 + 1:02d}-01" for month in range(24)]
    for number, start in enumerate(starts):
        note_attempt("US:AAA", start, "2024-12-31", "ma", {"n": 20}, 0.01 + number / 1000, 1200 - 21 * number)
    counted = tried("US:AAA", *FIVE).settings
    assert 8 <= counted <= 16, "a month more or less is another try after a while: small steps add up"
    # The same setting as the days go by is not: near-equal stretches are one.
    for day in range(1, 29):
        note_attempt("US:BBB", f"2020-02-{day:02d}", f"2025-02-{day:02d}", "ma", {"n": 20}, 0.01 + day / 1e4, 1257)
    assert tried("US:BBB", "2020-02-28", "2025-02-28").settings == 1


def test_two_names_for_the_same_orders_are_one_try():
    note_attempt("US:AAA", *FIVE, "preset:ma", {"n": 20}, 0.0312345678901, 1258)
    note_attempt("US:AAA", *FIVE, "a text of my own", {}, 0.0312345678901, 1258)
    note_attempt("US:AAA", *FIVE, "the same with a remark", {}, 0.0312345678901, 1258)
    assert tried("US:AAA", *FIVE).settings == 1
    note_attempt("US:AAA", *FIVE, "another rule", {}, 0.0312345678902345, 1258)
    note_attempt("US:AAA", *FIVE, "a text that never bought", {})
    note_attempt("US:AAA", *FIVE, "another one that never bought", {})
    assert tried("US:AAA", *FIVE).settings == 3, "the same result to ten figures; nothing is known of the two without one, so they count"


def test_the_other_stocks_of_a_setting_are_counted():
    for number in range(30):
        note_attempt(f"US:A{number}", *FIVE, "ma", {"n": 20}, 0.01, 1258)
        note_attempt(f"US:A{number}", *FIVE, "ma", {"n": 30 + number}, 0.02, 1258)
    known = tried("US:A3", *TEN, "ma", {"n": 20.0})
    assert known[:2] == (2, 29) and known.count == 31
    assert tried("US:A3", "2010-01-01", "2014-12-31", "ma", {"n": 20}).stocks == 0, "at another time"


def test_tries_on_other_stretches_are_told_apart_and_not_counted(monkeypatch):
    """lu-6: who tried 30 settings on the years before has one try here, and the page can say that there were the others."""
    before = ("2010-01-01", "2014-12-31")
    made = [("US:AAA", *before, "ma", {"n": n}, 0.001 * n, 1258) for n in range(1, 31)] + [("US:AAA", *FIVE, "ma", {"n": 1}, 0.02, 1258), ("US:BBB", *before, "ma", {"n": 1}, 0.02, 1258)]
    note_attempts(made + made[:3])
    assert (tried("US:AAA", *FIVE).settings, tried("US:AAA", *FIVE).elsewhere) == (1, 30)
    assert (tried("US:AAA", *before).settings, tried("US:AAA", *before).elsewhere) == (30, 1)
    assert tried("US:BBB", *before).elsewhere == 0 == tried("US:CCC", *FIVE).elsewhere
    monkeypatch.setattr("backtesting.storage.demo_mode", lambda: True)
    monkeypatch.setattr(sys.modules["backtesting.history.attempts"], "_kept", {})
    note_attempts(made)
    assert (tried("US:AAA", *FIVE).settings, tried("US:AAA", *FIVE).elsewhere) == (1, 30), "the demo counts the same way"


def test_the_spread_is_counted_in_that_of_chance():
    dice = np.random.default_rng(4)
    for name, scale in (("US:LUCK", 1.0), ("US:FAR", 3.0)):
        note_attempts([(name, *FIVE, "x", number, scale * value / math.sqrt(1257), 1258) for number, value in enumerate(dice.standard_normal(400))])
    assert tried("US:LUCK", *FIVE).spread == pytest.approx(1, abs=0.15) and tried("US:FAR", *FIVE).spread == pytest.approx(9, abs=1.4)
    note_attempts([("US:FEW", *FIVE, "x", number, 0.01 * number, 1258) for number in range(4)])
    assert tried("US:FEW", *FIVE).spread is None, "four say nothing about a spread"


def test_neighbouring_settings_are_no_smaller_a_try():
    """The mistake that made 9 of 100 random walks "ahead": settings beside each other have nearly the same result, and that was taken for little luck."""
    active = np.random.default_rng(5).standard_normal(1258)
    active = (active - active.mean()) / active.std(ddof=1) + 0.055
    one, many = robust.chance_of(active, 1), robust.chance_of(active, 50, spread=0.001)
    assert one > 0.95 and many == robust.deflated(active, 50, 1 / 1257) < 0.6
    assert robust.chance_of(active, 50, spread=4) == robust.deflated(active, 50, 4 / 1257) < many
    assert robust.chance_of([], 3) is None is robust.chance_of([0.0] * 300, 3)


def test_a_table_of_an_earlier_version_gets_the_new_columns():
    path = history_db_path()
    history.BacktestHistoryStore()
    with sqlite3.connect(path) as conn:
        conn.execute("DROP TABLE run_attempts")
        conn.execute("CREATE TABLE run_attempts (ticker TEXT NOT NULL, start TEXT NOT NULL, end TEXT NOT NULL, strategy_sha256 TEXT NOT NULL, "
                     "params_sha256 TEXT NOT NULL, created_at TEXT NOT NULL, PRIMARY KEY (ticker, start, end, strategy_sha256, params_sha256)) WITHOUT ROWID")
        conn.execute("INSERT INTO run_attempts VALUES ('US:AAA', ?, ?, ?, ?, 'x')", (*FIVE, fingerprint("ma"), fingerprint({"n": 1})))
    assert tried("US:AAA", *FIVE).settings == 1, "read as it is"
    note_attempts([("US:AAA", *FIVE, "ma", {"n": n}, n / 100, 1258) for n in (1, 2, 3)])
    with sqlite3.connect(path) as conn:
        assert conn.execute("SELECT ratio, days FROM run_attempts ORDER BY ratio").fetchall() == [(0.01, 1258), (0.02, 1258), (0.03, 1258)]
    note_attempt("US:AAA", *FIVE, "ma", {"n": 1}, 0.5, 1258)
    assert tried("US:AAA", *FIVE).settings == 3, "what is known stays"


def test_the_demo_counts_in_memory(monkeypatch):
    monkeypatch.setattr("backtesting.storage.demo_mode", lambda: True)
    monkeypatch.setattr(sys.modules["backtesting.history.attempts"], "_kept", {})          # history.attempts is the function
    note_attempt("US:AAA", *FIVE, "ma", {"n": 1})
    note_attempts([("US:AAA", *FIVE, "ma", {"n": n}, n / 100, 1258) for n in range(1, 7)] + [("US:BBB", *FIVE, "ma", {"n": 1}, 0.2, 1258)])
    assert tried("US:AAA", *TEN, "ma", {"n": 1})[:2] == (6, 1) and tried("US:AAA", *TEN).spread > 0
    assert tried("US:CCC", *TEN) == Tried()


# ------------------------------------------------------------------ random walks

def judged(series_name):
    """``tried`` for no_edge.refined: written into the history and counted there."""
    def ask(number, first, lengths, ratios, days):
        stretch = (f"US:{series_name}{number}", TEN[0] if first == 0 else FIVE[0], TEN[1])
        note_attempts([(*stretch, "ma", {"n": length}, ratio, days) for length, ratio in zip(lengths, ratios)])
        known = tried(*stretch, "ma", {"n": lengths[0]})
        return known.settings, 0, known.spread                          # the stocks are different persons here
    return ask


@pytest.mark.parametrize("sharpe", [0.0, 0.7])
def test_searching_again_around_the_winner_finds_nothing_in_a_random_walk(sharpe):
    """The aim: a person who refines his search and then looks at the winner over a longer time is told "ahead" on at most one stock in a hundred."""
    assert refined(1, 300, sharpe, judged("W")) <= 3


def test_a_strong_trend_is_still_found_by_such_a_person():
    assert refined(1, 60, 0.3, judged("T"), trend=0.4) >= 30


# ------------------------------------------------------------------ through the application

def looked_at(service, **body):
    task = finished(service, {"ticker": "600519", "preset": "ma_trend", "save": False, "benchmark": "none", **body})
    checks = {check["id"]: check for check in task.result["trust"]["checks"]}
    return task.result, checks["tries"]


def test_the_picked_setting_over_a_longer_time_is_not_the_first_try(service, frames):                # noqa: F811
    frames["SHA:600519"] = wave(start="2015-01-02")
    found = search(service, preset="ma_trend", grid={"period": [10, 20, 30, 40, 50, 60]}, period="5y")["tickers"][0]
    best = found["rows"][0]["params"]
    result, check = looked_at(service, params={"period": best["period"]}, period="10y")
    assert (check["status"], check["remark"]) == ("ok", "many_tries") and "已经试过 7 次" in check["text"] and result["robust"]["tries"] == 7
    alone = search(service, preset="ma_trend", params={"period": best["period"]}, grid={}, period="10y")["tickers"][0]["verdict"]
    assert alone["tries"] == 7 and alone["deflated_sharpe"] == pytest.approx(result["robust"]["dsr"], abs=1e-3), "the page of the run has the same figure"


def test_a_copy_of_a_preset_as_own_code_is_no_new_try_and_a_changed_rule_is_one(service, monkeypatch):
    monkeypatch.setenv("TRACKER_ALLOW_CUSTOM_STRATEGIES", "1")
    code = "from backtesting.write import *\n\n\ndef position(bars):\n    # {}\n    return bars.close > sma(bars.close, {})\n"
    try:
        for text, count in ((code.format("one", 20), 1), (code.format("two", 20), 1), (code.format("two", 21), 2)):
            assert looked_at(service, preset=None, code=text, period="3y")[0]["robust"]["tries"] == count, text
    finally:
        sandbox.shutdown()


def test_in_a_list_every_stock_is_a_try(service, frames):                                             # noqa: F811
    names = ["600519", "000001", "601318", "600036", "000858"]
    for number, ticker in enumerate(("SHE:000001", "SHA:601318", "SHA:600036", "SHE:000858")):
        frames[ticker] = wave(seed=20 + number, base=12.0 + number)
    rows = search(service, preset="ma_trend", params={"period": 20}, tickers=names)["tickers"]
    assert [row["verdict"]["other_stocks"] for row in rows] == [4] * 5 and [row["verdict"]["tries"] for row in rows] == [1] * 5
    result, check = looked_at(service, params={"period": 20}, ticker="000858")
    assert "另外 4 只股票" in check["text"] and (check["status"], check["remark"]) == ("ok", "many_tries") and result["robust"]["other_stocks"] == 4
    assert result["robust"]["dsr"] == pytest.approx(rows[-1]["verdict"]["deflated_sharpe"], abs=1e-3), "the page of the run says the same"


@pytest.mark.parametrize("own, same, stocks, around, typed, code, said", [
    (0.9, 0.2, 0, (0.4, 1.9), 0, "ahead", "这段时间上试过 7 组设定，"), (0.9, 0.2, 29, (0.4, 1.9), 0, "no_evidence", "这一组还在另外 29 只股票上试过"),
    (-0.05, -0.2, 0, (0.4, 1.9), 0, "no_evidence", "还是亏了钱"), (0.12, 0.04, 0, (0.4, 1.9), 0, "no_evidence", "没有跑赢一直持有，不能算领先"),
    (0.9, 0.2, 0, (-0.1, 1.4), 0, "no_evidence", "夏普大约在 -0.1 到 1.4 之间，分不清是不是运气"), (0.9, 0.2, 0, None, 0, "no_evidence", "算不出夏普的范围"),
    (0.9, 0.2, 0, (0.4, 1.9), 6, "no_evidence", "代码里写了 6 个日期"), (0.9, 0.2, 0, (0.4, 1.9), 5, "ahead", "这段时间上试过 7 组设定，")])
def test_the_words_about_a_row_of_a_list(own, same, stocks, around, typed, code, said):
    active = np.random.default_rng(2).standard_normal(1000)
    active = (active - active.mean()) / active.std(ddof=1) + 0.115
    verdict = sweep_stock.verdict_of_one({"fills": 40, "closed_trades": 20, "total_return": own, "same_exposure_return": same}, 0.15, active, 7, stocks,
                                         around=around, typed=typed)
    assert verdict["code"] == code and said in verdict["text"] and verdict["other_stocks"] == stocks
    assert english(verdict["text"]).isascii()


def test_what_lost_money_where_it_was_not_picked_is_not_ahead():
    from tests.backtesting.test_sweep_verdict import lucky, row
    from tests.backtesting.test_sweep_verdict import search as judge
    said = judge(row(active=lucky(0.15), own=-0.01, same=-0.10))["verdict"]
    assert said["code"] == "no_evidence" and "还是亏了钱" in said["text"] and english(said["text"]).isascii()
    assert judge(row(active=lucky(0.15), own=0.01, same=-0.10), hold=-0.2)["verdict"]["code"] == "ahead"
    assert judge(row(active=lucky(0.15), own=0.01, same=-0.10), hold=0.2)["verdict"]["code"] == "no_evidence"


def test_the_run_of_a_search_does_not_say_that_somebody_chose_the_index(service):
    run = search(service, preset="ma_trend", grid={"period": [10, 20]})["tickers"][0]["best_run"]
    settings = {row["key"]: row for row in service.registry.get(run["run_id"]).result["settings"]}
    assert settings["benchmark"]["default"] is True, "nobody chose it"
    json.dumps(run)


def test_a_stock_without_prices_is_named_as_people_know_it(service):
    row = search(service, preset="ma_trend", grid={"period": [10, 20]}, tickers=["600999"])["tickers"][0]
    assert "没有取到行情" in row["error"] and "SHA:" not in row["error"] and "600999" in row["error"]

