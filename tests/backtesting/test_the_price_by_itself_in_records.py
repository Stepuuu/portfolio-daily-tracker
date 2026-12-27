"""The lists of runs and the comparison of runs count the distance to what a run is judged against (DECISIONS 18)."""
import pytest

from backtesting import history, overlay
from tests.backtesting.test_service import frames, loader, run, svc  # noqa: F401  (fixtures)


@pytest.mark.parametrize("volume, usable", [(3_000.0, False), (1e9, True)])
def test_the_distance_is_to_the_price_when_holding_bought_too_little(svc, frames, volume, usable):       # noqa: F811
    bars = frames["SHA:600519"].copy()
    bars["volume"], bars["amount"] = volume, bars["close"] * volume
    frames["SHA:600519"] = bars
    task = run(svc, capital=5_000_000, benchmark="none")
    assert task.result, task.error
    core = task.result["core"]
    assert core["hold"]["usable"] is usable
    beyond = round(core["strategy"]["total_return"] - core["hold" if usable else "stock"]["total_return"], 6)
    assert history._row_columns(task.result)["excess"] == beyond
    assert overlay._run(task.result)["excess"] == beyond
