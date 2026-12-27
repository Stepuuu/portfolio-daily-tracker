"""The workbench reads the same stored prices as the backtest, and refuses the same ones with the same words (f2-4). It worked an adjustment out of an
ex-date that no source could explain, 20.00 to 12.00 in one night, without a word, where a run is refused."""
import pandas as pd
import pytest

from backtesting.data.actions import Note
from backtesting.data.store import DataStore
from backtesting.run_spec import UserError
from backtesting.service import refuse_wrong_data
from core.lab_data import cached_records
from tests.backtesting.test_data_routes import client, world  # noqa: F401  (fixtures)
from tests.fake_market import END, EX_DATE, START, TICKER


def of_the_run(world, start=START, end=END):  # noqa: F811
    with pytest.raises(UserError) as refusal:
        refuse_wrong_data(world.repo.load_market(TICKER, start, end, allow_download=False))
    return refusal.value.message


def unexplained(world):  # noqa: F811
    """What the store holds when a source marks an ex-date and nobody says what happened."""
    world.load()
    stored = world.store.load_actions(TICKER)
    note = Note("no_amount", f"{EX_DATE} 有除权但没有说明。", EX_DATE)
    world.store.save_actions(TICKER, stored["start"], stored["end"], [], fetched_at=world.moment, notes=[note.to_dict()], rules=stored["rules"],
                             whole=stored["whole"])


@pytest.mark.parametrize("adjust", ["qfq", "hfq", ""])
def test_a_day_nobody_can_explain_is_refused_in_both(world, adjust):  # noqa: F811
    unexplained(world)
    said = of_the_run(world)
    with pytest.raises(ValueError) as refusal:
        cached_records([TICKER], START, END, adjust, world.store.db_path)
    assert str(refusal.value) == said and "没有回测" in said


def test_only_the_days_that_are_asked_for_count(world):  # noqa: F811
    unexplained(world)
    after = str((pd.Timestamp(EX_DATE) + pd.Timedelta(days=5)).date())
    refuse_wrong_data(world.repo.load_market(TICKER, after, END, allow_download=False))
    assert len(cached_records([TICKER], after, END, "qfq", world.store.db_path))


def test_an_imported_adjusted_series_with_a_hole(world, tmp_path):  # noqa: F811
    world.load()
    frame = world.repo.load_market(TICKER, START, END).frame("qfq")[["open", "high", "low", "close", "volume"]]
    world.store.save_daily(TICKER, frame.drop(frame.index[20:40]), "qfq")
    world.store.record_coverage(TICKER, "qfq", START, END)
    with pytest.raises(UserError) as refusal:
        refuse_wrong_data(world.repo.imported_market(TICKER, START, END, "qfq"))
    with pytest.raises(ValueError) as same:
        cached_records([TICKER], START, END, "qfq", world.store.db_path)
    assert str(same.value) == refusal.value.message


def test_good_prices_are_read_as_before(world):  # noqa: F811
    market = world.load()
    with pytest.raises(ValueError, match="缺少"):
        cached_records(["SHA:600519"], START, END, "qfq", world.store.db_path)
    for adjust in ("qfq", "hfq", ""):
        assert [row["close"] for row in cached_records([TICKER], START, END, adjust, world.store.db_path)] == \
            pytest.approx((market.frame(adjust) if adjust else market.raw)["close"].tolist())


def test_nothing_is_written(world):  # noqa: F811
    unexplained(world)
    before = open(world.store.db_path, "rb").read()
    with pytest.raises(ValueError):
        cached_records([TICKER], START, END, "qfq", world.store.db_path)
    assert open(world.store.db_path, "rb").read() == before and isinstance(world.store, DataStore)
