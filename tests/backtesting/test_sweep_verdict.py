"""What a search says about its best row (analyzer/sweep_stats.py): luck and the rising stock must both be ruled out before "ahead"."""
import json
import math

import numpy as np
import pytest

from backtesting.analyzer import measures, robust, sweep_stats
from core.texts import english
from tests.backtesting.no_edge import verdicts


@pytest.mark.parametrize("sharpe", [0.0, 0.5, 1.0])
@pytest.mark.parametrize("seed", [1, 2, 3])
def test_a_search_among_useless_settings_is_not_called_ahead(sharpe, seed):
    """200 series on which nothing can beat holding the same amount: at most one in twenty may be called ahead."""
    found = verdicts(seed, 200, sharpe)
    assert sum(found.values()) == 200 and found["ahead"] <= 10, found


def test_a_real_edge_is_still_found():
    """Nearly half of them: the word asks for as much as the title of a run, so beating always holding and a range of the Sharpe ratio above 0 too."""
    assert verdicts(1, 100, 0.3, trend=0.3)["ahead"] >= 40


# ------------------------------------------------------------------ the parts of the verdict

def row(train=0.5, own=0.10, same=0.05, trades=20, active=None, around=(0.4, 1.8), **more):
    test = {"total_return": own, "same_exposure_return": same, "closed_trades": trades, "fills": 2 * trades, "sharpe": 1.0}
    first = {"total_return": train, "sharpe": train, "closed_trades": 20, "fills": 40}
    return {"params": {"train": train}, "train": first, "test": {**test, **more}, "active": active, "around": around}


def lucky(mean, seed=0, count=600):
    """Active returns with exactly this daily Sharpe ratio."""
    noise = np.random.default_rng(seed).standard_normal(count)
    return ((noise - noise.mean()) / noise.std(ddof=1) + mean) * 0.01


def search(*rows, tries=None, hold=0.05):
    return sweep_stats.summarise(list(rows), {"from": "a"}, {"hold_return": hold}, "sharpe", tries)


def test_ahead_needs_the_whole_range_and_the_unseen_part():
    strong = search(row(active=lucky(0.15)))["verdict"]
    assert strong["code"] == "ahead" and strong["deflated_sharpe"] > 0.95 and strong["tries"] == 1 and strong["same_exposure_return"] == 0.05
    assert search(row(active=lucky(0.03)))["verdict"]["code"] == "no_evidence"
    assert search(row(active=lucky(0.15), own=0.05))["verdict"]["code"] == "behind"                 # not more than the same exposure
    assert search(row(active=lucky(0.15), own=0.10, same=0.20), hold=0.01)["verdict"]["code"] == "behind"
    # The word is the one of the title of a run (analyzer/ahead.py): not without beating always holding, nor while the range of the Sharpe ratio reaches 0.
    assert search(row(active=lucky(0.15), own=0.06), hold=0.30)["verdict"]["code"] == "no_evidence"
    for around in ((-0.01, 1.8), (0.0, 1.8), None):
        assert search(row(active=lucky(0.15), around=around))["verdict"]["code"] == "no_evidence"
    assert "around" not in search(row(active=lucky(0.15)))["rows"][0]


def test_every_further_try_raises_the_bar():
    chances = [search(row(active=lucky(0.09)), tries=tries)["verdict"]["deflated_sharpe"] for tries in (None, 1, 5, 50, 1000)]
    assert chances[0] == chances[1] and chances == sorted(chances, reverse=True) and chances[1] > 0.95 > chances[2]
    assert search(row(active=lucky(0.09)), row(0.2, active=lucky(0.01, 1)), tries=1)["verdict"]["tries"] == 2       # never fewer than the grid


def test_the_spread_of_the_grid_counts_from_five_settings_on():
    best, others = lucky(0.10), [lucky(value, seed) for seed, value in enumerate((-0.05, 0.0, 0.02, 0.05), 1)]
    rows = [row(0.5, active=best), *(row(0.4 - at / 10, active=part) for at, part in enumerate(others))]
    ratios = [0.10, -0.05, 0.0, 0.02, 0.05]
    luck = sweep_stats.luck_of(rows, rows[0])
    assert luck.chance == pytest.approx(robust.probability(best, robust.expected_best(5, np.var(ratios, ddof=1))))
    assert sweep_stats.luck_of(rows[:4], rows[0]).chance == pytest.approx(robust.probability(best, robust.expected_best(4, 1 / 599)))
    assert luck.sharpe == pytest.approx(0.10 * math.sqrt(252))


def test_few_trades_are_counted_over_the_whole_range():
    few = search(row(active=lucky(0.15), trades=1) | {"train": {"total_return": 0.1, "sharpe": 1.0, "closed_trades": 8, "fills": 16}})["verdict"]
    assert few["code"] == "few_trades" and "9 笔" in few["text"]
    assert search(row(active=lucky(0.15), trades=0))["verdict"]["code"] == "no_trades"


def test_without_daily_returns_nothing_is_called_ahead():
    for more in ({}, {"own": 0.9}):
        said = search(row(active=None, **more), hold=0.01)["verdict"]
        assert said["code"] == "unknown" and "还不能算证据" in said["text"] and "deflated_sharpe" not in said
    assert search(row(active=lucky(0.15)), row(0.1, active=None), hold=0.01)["verdict"]["code"] == "unknown"        # one row without them
    old = {"train": row()["train"], "test": {"total_return": 0.4, "closed_trades": 9, "fills": 18, "sharpe": 1.0}}
    assert search(old, hold=0.1)["verdict"]["code"] == "unknown"
    assert search(old, hold=0.5)["verdict"]["code"] == "behind"


def test_too_few_days_say_nothing():
    said = search(row(active=lucky(0.15, count=40)))["verdict"]
    assert said["code"] == "unknown" and said["deflated_sharpe"] is None


def test_the_daily_returns_stay_out_of_the_answer():
    out = search(row(0.1, active=lucky(0.05)), row(0.5, active=lucky(0.15, 1)))
    assert [item["params"]["train"] for item in out["rows"]] == [0.5, 0.1] and all("active" not in item for item in out["rows"])
    assert [(item["train_rank"], item["test_rank"]) for item in out["rows"]] == [(1, 2), (2, 1)]
    json.dumps(out)


def test_the_words():
    ahead = search(row(own=0.223, same=0.04, active=lucky(0.15)), hold=0.2)["verdict"]["text"]
    assert ahead == ("样本外收益 +22.3%，每天保持同样仓位是 +4.0%，一直持有是 +20.0%。试了 1 组，扣除碰巧挑中的成分后，它比同样仓位的持有更好的把握是 99%；"
                     "这只是一段历史，不代表以后也会这样。")
    below = search(row(own=0.123, same=0.04, active=lucky(0.15)), hold=0.2)["verdict"]["text"]
    assert below == "样本外收益 +12.3%，每天保持同样仓位是 +4.0%，一直持有是 +20.0%：比同样仓位的持有好，但没有跑赢一直持有，不能算领先。"
    wide = search(row(own=0.223, same=0.04, active=lucky(0.15), around=(-0.3, 1.6)), hold=0.2)["verdict"]["text"]
    assert wide.endswith("数字更高，但夏普大约在 -0.3 到 1.6 之间，分不清是不是运气。")
    not_yet = search(row(own=0.223, same=0.04, active=lucky(0.066)), hold=0.2)["verdict"]
    assert 0.94 < not_yet["deflated_sharpe"] < 0.95 and "把握是 94%，要到 95% 才算数" in not_yet["text"]                 # never rounded up to the bar
    for text in (ahead, below, wide, not_yet["text"], search(row(active=lucky(0.15), own=0.01))["verdict"]["text"], search(row(active=lucky(0.1), trades=0))["verdict"]["text"]):
        assert english(text) != text and english(text).isascii(), english(text)


# ------------------------------------------------------------------ the rolling choice

def test_walking_forward_uses_only_what_came_before():
    """Setting 1 is good at first, setting 2 later: the change is followed one round late, never early."""
    noise = lambda seed: np.random.default_rng(seed).standard_normal(400) * 0.001                   # noqa: E731
    first, second = noise(1), noise(2)
    first[:200] += 0.01
    second[200:] += 0.01
    out = sweep_stats.walk_forward([first, second], choose=100, test=50)
    assert [(pick["first"], pick["last"], pick["index"]) for pick in out["picks"]] == [
        (100, 149, 0), (150, 199, 0), (200, 249, 0), (250, 299, pytest.approx(out["picks"][3]["index"])), (300, 349, 1), (350, 399, 1)]
    joined = np.concatenate([[first, second][pick["index"]][pick["first"]:pick["last"] + 1] for pick in out["picks"]])
    assert out["returns"] == pytest.approx(joined.tolist()) and len(out["returns"]) == 300
    changed = [first.copy(), second.copy()]
    changed[1][250:] = 9.9                                 # what comes later changes no earlier choice
    again = sweep_stats.walk_forward(changed, choose=100, test=50)
    assert again["picks"][:4] == out["picks"][:4] and again["returns"][:150] == out["returns"][:150]


def test_walking_forward_ends_with_the_days_and_needs_one_round():
    table = [[0.01, -0.01] * 30, [0.02, 0.01] * 30]
    out = sweep_stats.walk_forward(table, choose=40, test=15)
    assert [(pick["first"], pick["last"]) for pick in out["picks"]] == [(40, 54), (55, 59)] and len(out["returns"]) == 20
    assert sweep_stats.walk_forward(table, choose=60, test=15) == {"returns": [], "picks": []}
    assert sweep_stats.walk_forward([[0.0] * 50], choose=40, test=15)["picks"][0]["index"] == 0    # nothing varies: the first


def test_active_returns_need_the_same_days():
    class Line:
        def __init__(self, dates, returns):
            self.dates, self.returns = dates, np.array(returns)
    assert sweep_stats.active_returns(Line(["a", "b"], [0.02, 0.0]), Line(["a", "b"], [0.01, 0.01])) == pytest.approx([0.01, -0.01])
    with pytest.raises(ValueError):
        sweep_stats.active_returns(Line(["a", "b"], [0.02, 0.0]), Line(["a", "c"], [0.01, 0.01]))
    assert measures.Curve                                    # the lines of a run are made there
