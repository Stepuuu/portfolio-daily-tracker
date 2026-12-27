"""Days of which the owner said that the price really moved like that (ruling 32): kept with the stock, the day and the change, shown, taken back; and what
the loader found out about repeated bars reaches the checks."""
import pytest

from backtesting.data.catalogue import catalogue, quality
from backtesting.run_spec import UserError
from backtesting.service import refuse_wrong_data
from core.lab_data import cached_records
from tests.backtesting.test_data_routes import client, finished, ok, refused, world  # noqa: F401  (fixtures)
from tests.fake_market import TICKER

BASE = "/api/backtest/data"
START, END, DAY = "2024-01-02", "2024-06-28", "2024-05-06"


@pytest.fixture
def jumped(world):  # noqa: F811
    """A mainland stock 30 % higher from one day on, at both sources: outside the limit, and one source has another price on that day."""
    for day in world.closes:
        if day >= DAY:
            world.closes[day] = round(world.closes[day] * 1.3, 2)
    world.fill(sina={DAY: world.closes[DAY] + 0.05})
    world.load(START, END)
    return world


def moves(answer):
    return next(check for check in answer["checks"] if check["id"] == "moves")


def say(client, real=True, day=DAY, ticker=TICKER):  # noqa: F811
    return client.post(f"{BASE}/real-move", json={"ticker": ticker, "day": day, "real": real})


def test_a_day_is_confirmed_and_a_run_is_made(client, jumped):  # noqa: F811
    with pytest.raises(UserError, match=DAY):
        refuse_wrong_data(jumped.load(START, END))
    found = moves(ok(client.get(f"{BASE}/quality/{TICKER}")))
    assert found["status"] == "bad" and [(row["date"], row["can_confirm"], row["confirmed"]) for row in found["days"]] == [(DAY, True, False)]
    assert found["days"][0]["change"] == pytest.approx(0.3, abs=0.01)
    answer = moves(ok(say(client)))
    assert answer["status"] == "warn" and answer["days"][0]["confirmed"] is True and "你确认过" in answer["text"]
    refuse_wrong_data(jumped.load(START, END))
    assert len(cached_records([TICKER], START, END, "qfq", jumped.store.db_path)), "the workbench too"
    assert catalogue(jumped.store, now=jumped.moment)[0]["status"] == "warn"


def test_he_takes_it_back(client, jumped):  # noqa: F811
    ok(say(client)), ok(say(client))
    assert moves(ok(say(client, real=False)))["status"] == "bad"
    with pytest.raises(UserError, match=DAY):
        refuse_wrong_data(jumped.load(START, END))
    assert "没有确认过" in refused(say(client, real=False), 422)


def test_it_was_about_that_change(client, jumped):  # noqa: F811
    """The price of the day becomes another one: he has said nothing about that."""
    ok(say(client))
    jumped.closes[DAY] = round(jumped.closes[DAY] * 1.05, 2)
    jumped.fill(sina={DAY: jumped.closes[DAY] + 0.05})
    job = finished(client, client.post(f"{BASE}/update", json={"tickers": [TICKER], "again": True}).json())
    assert job["items"][0]["status"] == "done", job
    assert moves(quality(jumped.store, TICKER, jumped.moment))["status"] == "bad"


def test_it_stays_through_an_update(client, jumped):  # noqa: F811
    ok(say(client))
    jumped.later(days=2)
    finished(client, client.post(f"{BASE}/update", json={"tickers": [TICKER], "again": True}).json())
    assert moves(ok(client.get(f"{BASE}/quality/{TICKER}")))["days"][0]["confirmed"] is True


def test_a_day_nobody_doubts(client, jumped):  # noqa: F811
    assert "没有要确认的" in refused(say(client, day="2024-05-07"), 422) and "没有要确认的" in refused(say(client, day="2030-01-01"), 422)
    refused(say(client, ticker="SHA:600519"), 422)


@pytest.mark.parametrize("body", [None, [], {"ticker": TICKER}, {"ticker": TICKER, "day": DAY, "real": 1}, {"ticker": TICKER, "day": 5, "real": True},
                                  {"ticker": TICKER, "day": DAY, "real": True, "more": 1}])
def test_a_body_that_makes_no_sense(client, body):  # noqa: F811
    refused(client.post(f"{BASE}/real-move", json=body), 422)


def test_repeated_bars_are_kept_and_said(client, world, monkeypatch):  # noqa: F811
    """What e's loader says of a download: a day whose bar only repeated an earlier one is no missing day."""
    real = type(world.repo.loader).get_daily

    def repeating(self, *args, **kwargs):
        frame = real(self, *args, **kwargs)
        out = frame.drop(frame.index[frame.index == DAY])
        out.attrs = {**frame.attrs, "repeated": {"taken": ["2024-05-08"], "left_out": [DAY], "source": "tencent"}}
        return out
    monkeypatch.setattr(type(world.repo.loader), "get_daily", repeating)
    world.market.silent.add("sina")
    world.load(START, END)
    found = {check["id"]: check for check in ok(client.get(f"{BASE}/quality/{TICKER}"))["checks"]}
    assert found["half_days"]["status"] == "warn" and DAY in found["half_days"]["text"] and "2024-05-08" in found["half_days"]["text"]
    assert found["sessions"]["status"] == "ok", "it is said once"
    before = world.load("2024-05-09", END)
    assert next(check for check in before.checks if check.id == "half_days").status != "warn", "of the days of a run only"
