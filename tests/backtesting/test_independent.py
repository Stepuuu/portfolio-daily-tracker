"""The engine against the independent simulator (independent.py) on random markets: every fill, event, day and trade. More of them:
``python -m tests.backtesting.compare_real 6000 48``."""
import pytest

from tests.backtesting.compare_real import check, run_engine
from tests.backtesting.independent import random_world

PER_TEST = 40


@pytest.mark.parametrize("part", range(10))
def test_both_simulators_agree_on_every_day(part):
    wrong = [(seed, found) for seed, found, _ in map(check, range(part * PER_TEST, (part + 1) * PER_TEST)) if found]
    assert wrong == []


@pytest.mark.parametrize("part", range(4))
def test_the_referee_finds_nothing_in_the_records(part):
    """The third implementation of the rules, analyzer/referee.py, reads the RunRecord of the same runs."""
    referee = pytest.importorskip("backtesting.analyzer.referee")
    for seed in range(30_000 + part * PER_TEST, 30_000 + (part + 1) * PER_TEST):
        world = random_world(seed)
        result = run_engine(world)
        report = referee.check(result.record(), dict(result.markets), schedule=result._broker.config.fee_schedule.data)
        assert report.of(referee.BOOKS) == [], seed
        assert [problem for problem in report.problems if problem["code"] not in ("wrong_reason", "status")] == [], seed


def test_the_random_markets_have_everything_in_them():
    """An agreement on markets without events, halts or stops would say nothing."""
    seen = {}
    for seed in range(60):
        for key, count in check(seed)[2].items():
            seen[key] = seen.get(key, 0) + count
    for key in ("event held", "event empty", "halts", "taxed", "stop", "target", "trailing", "max_hold", "end_mark", "lost t_plus_one filled_late",
                "lost volume_cap filled_late", "lost suspended expired", "lost limit_up expired", "lost limit_down filled_late"):
        assert seen.get(key, 0) > 0, key
    assert random_world(3) == random_world(3), "the same seed is the same market"
