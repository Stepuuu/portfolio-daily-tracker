"""What an imported file is, told from two prices of the same days (ruling 40; A9, f3-2, s1-7). Traded prices were refused because of one ex-date on
which the stock rose; adjusted ones of a stock with small dividends passed as "the closes agree"; volumes in lots of 100 shares were taken for shares."""
import numpy as np
import pandas as pd
import pytest

from backtesting.contracts import CorporateAction, adjust_frame
from backtesting.data import checks, imports
from tests.backtesting.test_data_routes import client, finished, ok, refused, send, world  # noqa: F401  (fixtures)
from tests.backtesting.test_own_prices import another, file_of, his, quality, stored
from tests.fake_market import END, EX_DATE, START, TICKER

BASE = "/api/backtest/data"
COLUMNS = ["open", "high", "low", "close", "volume"]


def walk(events, days=600, seed=3, price=60.0, first="2021-01-04"):
    """Traded prices to the cent: they open lower by each event."""
    rng, index = np.random.default_rng(seed), pd.bdate_range(first, periods=days, name="date")
    by_day, closes, opens = {}, [], []
    for event in events:
        by_day.setdefault(event.ex_date, []).append(event)
    for day in index:
        for event in by_day.get(str(day.date()), ()):
            price *= event.price_factor(price)
        opened = price * np.exp(rng.normal(0, 0.006))
        price = opened * np.exp(rng.normal(0, 0.012))
        opens.append(round(opened, 2)), closes.append(round(price, 2))
        price = closes[-1]
    frame = pd.DataFrame({"open": opens, "close": closes}, index=index)
    return frame.assign(high=frame.max(axis=1), low=frame.min(axis=1), volume=1e6)[COLUMNS]


def at(day, days=600):
    return str(pd.bdate_range("2021-01-04", periods=days)[day].date())


SMALL = [CorporateAction(at(60 + 63 * n), cash=0.3) for n in range(8)]                       # half a percent, four times a year, as KO
EVENTS = [CorporateAction(at(100), cash=1.5), CorporateAction(at(300), cash=2.0, share_ratio=0.5), CorporateAction(at(500), cash=1.2)]


def beside(bars, other, events):
    other = other.copy()
    other.attrs = {"source": "tencent.newfqkline", "compare": "level"}
    return imports.judge(bars, checks.compare(bars, other, checks.HALF_CENT, most=None), events)


def taken_off(raw, events):
    """As 通达信 writes adjusted prices: the dividend is taken off as an amount, then the price is divided by the new shares."""
    out = raw.copy()
    for event in events:
        before = out.index < event.ex_date
        out.loc[before, COLUMNS[:4]] = (out.loc[before, COLUMNS[:4]] - event.cash) / (1 + event.share_ratio)
    return out.round(2)


@pytest.mark.parametrize("events", [SMALL, SMALL[:1], EVENTS, EVENTS[1:2]], ids=["small ones", "one small one", "with a split", "the split alone"])
def test_adjusted_prices_are_found_however_small_the_dividends_are(events):
    raw = walk(events)
    assert beside(raw, raw, events).kind == "traded"
    for bars in (adjust_frame(raw, events, "qfq").round(2), adjust_frame(raw, events, "hfq").round(2), taken_off(raw, events)):
        found = beside(bars[COLUMNS], raw, events)
        assert found.kind == "adjusted", "whichever way it was adjusted"
        assert beside(bars[COLUMNS], raw, []).kind in ("adjusted", "scaled", "other") and beside(bars[COLUMNS], raw, []).kind != "traded"


@pytest.mark.parametrize("events", [SMALL, EVENTS])
@pytest.mark.parametrize("which", ["the first half", "the second half"])
def test_a_file_of_which_half_is_adjusted(events, which):
    raw, half = walk(events), at(280)
    adjusted = adjust_frame(raw, events, "qfq").round(2)[COLUMNS]
    first, second = (adjusted, raw) if which == "the first half" else (raw, adjusted)
    found = beside(pd.concat([first[first.index < half], second[second.index >= half]]), raw, events)
    assert found.kind == "mixed"
    assert found.last < half if which == "the first half" else found.first >= half, "and it is said which days"


def test_mistakes_and_other_prices_are_not_called_adjusted():
    raw, rng = walk(EVENTS), np.random.default_rng(8)
    few = raw.copy()
    few.iloc[[50, 51, 200], 3] *= 1.05
    assert beside(few, raw, EVENTS).kind == "other"
    noise = raw.assign(close=(raw["close"] * np.exp(rng.normal(0, 0.003, len(raw)))).round(2))
    assert beside(noise, raw, EVENTS).kind == "other" and beside(walk(EVENTS, seed=9), raw, EVENTS).kind == "other"
    penny = raw.assign(close=(raw["close"] / 200).round(2))
    moved = penny.assign(close=(penny["close"] + rng.integers(-1, 2, len(raw)) / 100).round(2))
    assert beside(moved, penny, []).kind == "other", "a cent up or down of a price of 30 cents is no ratio"


def test_prices_of_a_later_split_are_told_apart():
    """The file ends before the split it was divided by."""
    raw, split = walk(EVENTS[:1]), CorporateAction("2024-06-03", share_ratio=9.0)
    tenth = raw.assign(**{name: (raw[name] / 10).round(3) for name in COLUMNS[:4]})
    assert beside(tenth, raw, [*EVENTS[:1], split]).kind == "adjusted" and beside(tenth, raw, EVENTS[:1]).kind == "scaled"
    assert beside(tenth, raw, EVENTS[:1]).ratio == pytest.approx(0.1, rel=0.001)


def test_one_ex_date_alone_never_decides():
    """600519 on 2026-06-26: it opened higher than the close before, and a file of its true prices was refused."""
    raw, event = walk(SMALL[:1]), CorporateAction(at(60), cash=6.0)
    assert imports.looks_adjusted(raw, [event]).adjusted is None
    many = [CorporateAction(at(60 + 63 * n), cash=3.0) for n in range(8)]
    assert imports.looks_adjusted(walk([]), many).adjusted is True and imports.looks_adjusted(walk(many), many).adjusted is False


def test_a_dividend_larger_than_an_adjusted_price_is_no_error():
    raw = walk([], price=2.0)
    assert imports.looks_adjusted(raw, [CorporateAction(at(60), cash=50.0), CorporateAction(at(200), cash=50.0)]).adjusted is True


# -- closes a cent off (st-1) ---------------------------------------------------------------------------------

def off(raw, places, by):
    out = raw.copy()
    out.iloc[places, out.columns.get_loc("close")] = (out["close"].iloc[places] + by).round(2)
    return out


@pytest.mark.parametrize("price", [5.0, 12.0, 45.0, 200.0])
@pytest.mark.parametrize("count", [1, 3, 5, 10, 25])
@pytest.mark.parametrize("which", ["up", "up and down", "one after the other", "one or two cents"])
def test_closes_a_cent_off_are_still_traded_prices(price, count, which):
    """600036 with the one close of 2022-03-17 at 44.52 for 44.51 was "adjusted by a fixed ratio" and refused: a level of half a cent fits both."""
    events = [CorporateAction(at(100), cash=round(price * 0.03, 2)), CorporateAction(at(300), cash=round(price * 0.01, 2), share_ratio=0.5), CorporateAction(at(450), cash=round(price * 0.02, 2))]
    raw, rng = walk(events, days=500, price=price), np.random.default_rng(count)
    places = np.arange(200, 200 + count) if which == "one after the other" else np.sort(rng.choice(500, count, replace=False))
    by = {"up and down": rng.choice([-0.01, 0.01], count), "one or two cents": rng.choice([-0.02, -0.01, 0.01, 0.02], count)}.get(which, 0.01)
    bars = off(raw, places, by)
    assert beside(bars, raw, events).kind in ("traded", "other") and beside(bars, raw, []).kind in ("traded", "other")
    found = checks.compare(bars, as_download(raw.copy()), checks.HALF_CENT, most=None)
    assert imports.not_traded(bars, found, events) is None and imports.check(bars, events, found).status == "warn"


def as_download(frame):
    frame.attrs = {"source": "tencent", "compare": "level"}
    return frame


def test_a_dividend_of_a_cent_is_still_seen():
    """On all days before it the adjusted close is a cent lower: that is no rounding."""
    event = [CorporateAction(at(200), cash=0.01)]
    raw = walk(event, price=5.0)
    for bars, way in ((adjust_frame(raw, event, "qfq").round(2), "qfq"), (adjust_frame(raw, event, "hfq").round(2), "hfq")):
        found = beside(bars[COLUMNS], raw, event)
        assert (found.kind, found.way) == ("adjusted", way)


@pytest.mark.parametrize("way, mode", [("qfq", "前复权"), ("hfq", "后复权")])
def test_the_advice_names_the_way_the_file_is_adjusted(way, mode):
    raw = walk(EVENTS)
    bars = adjust_frame(raw, EVENTS, way).round(2)[COLUMNS]
    found = checks.compare(bars, as_download(raw.copy()), checks.HALF_CENT, most=None)
    assert f"复权方式就选{mode}。" in imports.not_traded(bars, found, EVENTS) and imports.check(bars, EVENTS, found).text.endswith(f"复权方式选{mode}。")


@pytest.mark.parametrize("unit", [100, 1000, 10000])
def test_the_unit_of_a_volume_is_recognised(unit):
    raw = walk([])
    his = raw.assign(volume=(raw["volume"] / unit * 0.98).round(2))
    assert imports.volume_factor(his, raw) == unit and imports.volume_factor(raw, raw) is None
    assert imports.volume_factor(raw.assign(volume=raw["volume"] / 3), raw) is None, "nobody counts in threes"


# -- through the routes ----------------------------------------------------------------------------------------

def test_its_own_export_is_imported_again(client, world):  # noqa: F811
    """On the ex-date the stock opens higher than the day before (f3-2): the prices are the stored ones, so nothing is asked of that night."""
    world.closes[EX_DATE] = 21.5
    world.market.tencent["sh600000"] = [row for row in world.market.tencent["sh600000"] if row[0] != EX_DATE] + [[EX_DATE, "21.4", "21.5", "21.5", "21.4", "100000", {}, "1", "1"]]
    world.market.tencent["sh600000"].sort(key=lambda row: row[0])
    world.load(START, END)
    answer = ok(send(client, file_of(his(world, first="2024-03-01")), symbol=TICKER))
    assert answer["check"]["status"] == "ok" and "收盘价一致" in answer["check"]["text"] and answer["rows_imported"] == len(his(world, first="2024-03-01"))


def test_adjusted_prices_are_refused_beside_stored_ones(client, world):  # noqa: F811
    world.load(START, END)
    factor = lambda day: (20.32 - 2) / 20.32 if day < EX_DATE else 1.0                           # noqa: E731
    before = stored(world)
    said = refused(send(client, file_of(his(world, factor=factor)), symbol=TICKER), 409)
    assert "复权价" in said and "差的是分红或拆股" in said and "复权方式就选前复权。" in said and stored(world).equals(before)
    half = lambda day: factor(day) if day < "2024-02-01" else 1.0                                # noqa: E731
    said = refused(send(client, file_of(his(world, factor=half)), symbol=TICKER), 409)
    assert "两种混在一起" in said and "选前复权" not in said


def with_a_cent(world, client, days=("2024-02-06", "2024-05-08")):  # noqa: F811
    closes = his(world)
    return send(client, file_of({day: round(close + 0.01 * (day in days), 2) for day, close in closes.items()}), symbol=TICKER)


def test_a_file_with_two_closes_a_cent_off_is_taken_and_run_on(client, world):  # noqa: F811
    from backtesting.service import refuse_wrong_data
    world.load(START, END)
    answer = ok(with_a_cent(world, client))
    assert answer["check"]["status"] == "warn" and "有 2 天和下载的不同，都没有超过 1%" in answer["check"]["text"]
    refuse_wrong_data(world.load(START, END))
    assert not quality(client)["imported"]["choose"]


def test_the_same_file_in_an_empty_store(client, world):  # noqa: F811
    """Nothing to compare with at the import; the run downloads, compares, and goes on."""
    from backtesting.service import refuse_wrong_data
    assert ok(with_a_cent(world, client))["check"]["status"] == "unknown"
    refuse_wrong_data(world.load(START, "2024-07-01"))
    said = quality(client)["imported"]
    assert (said["choose"], said["status"]) == (False, "warn") and "2 天和下载的不同" in said["text"]


def test_a_file_of_another_stock_is_called_that_and_the_download_is_the_advice(client, world):  # noqa: F811
    """pg-7: the main button kept the wrong prices."""
    ok(send(client, file_of(his(world, factor=lambda day: 1.9 * another(day))), symbol=TICKER))
    finished(client, client.post(f"{BASE}/update", json={"tickers": [TICKER]}).json())
    said = quality(client)["imported"]
    assert said["choose"] and said["can_keep"] and (said["advice"], said["other_stock"]) == ("download", True)
    assert said["text"].startswith("多半是另一只股票的文件") and "建议换成下载的" in said["text"]


def test_volumes_in_lots_have_no_tick_beside_them(client, world):  # noqa: F811
    """pg-6: the check of the unit called them right, from the days of the download."""
    world.load(START, END)
    ok(lots(world, client))
    scale = next(check for check in quality(client)["checks"] if check["id"] == "scale")
    assert scale["status"] == "unknown" and ("不是股数" in scale["text"] or "没有成交额" in scale["text"])
    ok(client.post(f"{BASE}/imported/volume", json={"ticker": TICKER}))
    assert next(check for check in quality(client)["checks"] if check["id"] == "scale")["status"] in ("ok", "unknown")


def lots(world, client, **sent):  # noqa: F811
    return send(client, file_of(his(world), volume=100_000), symbol=TICKER, **sent)


def test_volumes_in_lots_are_said_and_converted(client, world):  # noqa: F811
    """The downloaded ones are 10,000,000 shares a day."""
    world.load(START, END)
    answer = ok(lots(world, client))
    assert answer["check"]["status"] == "warn" and answer["check"]["detail"]["volume"]["factor"] == 100 and "一手 100 股" in answer["check"]["text"]
    said = quality(client)["imported"]
    assert said["volume"]["factor"] == 100 and not said["choose"], "a run may be made: he was told"
    done = ok(client.post(f"{BASE}/imported/volume", json={"ticker": TICKER}))
    assert done["days"] == len(his(world)) and (done["imported"]["status"], done["imported"]["volume"]) == ("ok", None)
    assert set(stored(world)["volume"].loc[START:END]) == {10_000_000}
    assert "不用换算" in refused(client.post(f"{BASE}/imported/volume", json={"ticker": TICKER}), 409)
    assert set(stored(world)["volume"].loc[START:END]) == {10_000_000}


def test_he_may_say_the_unit_himself(client, world):  # noqa: F811
    world.load(START, END)
    assert ok(lots(world, client, volume_unit="lots"))["check"]["status"] == "ok" and set(stored(world)["volume"].loc[START:END]) == {10_000_000}
    assert "shares" in refused(lots(world, client, volume_unit="tons"), 400)


@pytest.mark.parametrize("body, status", [(None, 422), ({}, 422), ({"ticker": 5}, 422), ({"ticker": "SHA:600519"}, 404)])
def test_a_wrong_question_about_volumes(client, world, body, status):  # noqa: F811
    refused(client.post(f"{BASE}/imported/volume", json=body), status)


def test_he_kept_adjusted_prices_before_the_dividends_were_known(client, world):  # noqa: F811
    """Whatever he chose, no run counts a dividend twice once they are known."""
    from backtesting.run_spec import UserError
    from backtesting.service import refuse_wrong_data
    ok(send(client, file_of(his(world, factor=lambda day: 0.995 if day < EX_DATE else 1.0)), symbol=TICKER))
    assert quality(client)["imported"]["status"] == "unknown"
    with pytest.raises(UserError, match="复权价"):
        refuse_wrong_data(world.load())
    said = quality(client)["imported"]
    assert (said["choose"], said["can_keep"]) == (True, False) and "2024-01-02" in said["text"]
    assert ok(client.get(f"{BASE}/catalog"))["items"][0]["choose"] is True
