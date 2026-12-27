"""Jumps that a split nobody lists makes, real crashes, and the days the owner confirmed (rulings 31 and 32; offline).

The openings, closes (times the close before) and volumes (times the usual one) of the named days are those of Sina's traded prices; the rest
is a calm stock."""
import numpy as np
import pandas as pd
import pytest

from backtesting.contracts import InstrumentFacts
from backtesting.data import checks
from backtesting.data.actions import TENCENT, Note
from backtesting.data.symbols import resolve

DAYS = pd.bdate_range("2020-06-01", periods=80, name="date")
AT = 60


def stock(opened, closed, shares=1.0, before=100.0, days=DAYS):
    """A calm stock that opens at ``opened`` and closes at ``closed`` times the close before on day AT; ``shares``: times the usual volume."""
    noise = np.random.default_rng(1).normal(0, 0.012, len(days))
    close = before * np.exp(np.cumsum(noise) - np.cumsum(noise)[AT - 1])
    close[AT:] = close[AT:] / close[AT] * close[AT - 1] * closed
    frame = pd.DataFrame({"open": close * 0.999, "close": close}, index=days)
    frame.iloc[AT, 0] = close[AT - 1] * opened
    frame["high"], frame["low"] = frame.max(axis=1) * 1.001, frame.min(axis=1) * 0.999
    volume = np.full(len(days), 1e6)
    volume[AT] *= shares
    return frame.assign(volume=volume, amount=volume * close)


def moves(frame, ticker="US:TEST", **more):
    return checks.moves(resolve(ticker), InstrumentFacts(), frame, frame["close"].shift(1), [], **more)


SPLITS = [("TSLA 2020-08-31, 5:1", 0.2009, 0.2251, 8.31), ("AAPL 2020-08-31, 4:1", 0.2556, 0.2585, 4.81), ("NVDA 2024-06-10, 10:1", 0.0996, 0.1007, 7.31),
          ("NVDA 2021-07-20, 4:1", 0.2493, 0.2478, 4.16), ("UVXY 2021-05-26, 1:10", 9.7922, 9.3203, 0.15), ("UVXY 2012-03-08, 1:6", 5.6254, 5.4677, 5.36),
          ("2:1", 0.5, 0.49, 2.0), ("1:4", 4.05, 4.3, 0.3)]


@pytest.mark.parametrize("name, opened, closed, shares", SPLITS, ids=[row[0] for row in SPLITS])
def test_a_split_no_list_has_is_refused_also_when_the_two_sources_agree(name, opened, closed, shares):
    """n2-1: open and close of TSLA lie on both sides of 5:1, and the page called the day a real move because Tencent has the same prices."""
    frame = stock(opened, closed, shares)
    same = checks.Comparison(TENCENT, "level", "2020-06-01", "2020-12-31", 80, 80, [], 0, [], [])
    for found in (None, same):
        said = moves(frame, found=found)
        assert said.status == "bad" and "可能漏了一次拆合股" in said.text and "应该是真实" not in said.text
        assert f"从 {DAYS[AT]:%Y-%m-%d} 之后开始回测" in said.text


CRASHES = [("GME 2021-01-27", 2.3978, 2.3484, 6.26), ("GME 2021-01-28", 0.7626, 0.5571, 1.76), ("SNAP 2022-05-24", 0.6449, 0.5692, 8.96),
           ("CVNA 2022-12-07", 0.6617, 0.5708, 6.92), ("SAVA 2024-11-25", 0.1518, 0.162, 59.11), ("MRNA 2020-11-16", 1.1222, 1.0958, 12.13)]


@pytest.mark.parametrize("name, opened, closed, shares", CRASHES, ids=[row[0] for row in CRASHES])
def test_a_real_crash_is_no_split(name, opened, closed, shares):
    assert moves(stock(opened, closed, shares)).status in ("ok", "warn"), name


@pytest.mark.parametrize("ratio", [2, 3, 4, 5, 8, 10, 15, 20, 25])
def test_planted_splits_are_found(ratio):
    """The day's own move is up to 6 % beside the ratio, as on the calm stocks of the stored prices."""
    rng, found = np.random.default_rng(ratio), {"split": 0, "merger": 0}
    for _ in range(60):
        opened, closed = np.exp(rng.normal(0, 0.012, 2).cumsum())
        found["split"] += moves(stock(opened / ratio, closed / ratio, ratio)).status == "bad"
        found["merger"] += moves(stock(opened * ratio, closed * ratio, 1 / ratio)).status == "bad"
    assert min(found.values()) >= 57, found


def test_a_fall_of_a_third_names_the_split_it_can_be():
    said = moves(stock(0.665, 0.67, 1.5))
    assert said.status == "warn" and "每 2 股变 3 股" in said.text
    assert "漏了一次拆股" in moves(stock(0.63, 0.624, 1.5)).text, "eight for five, HKG:01093 on 2020-10-15"
    assert "每 2 股变 3 股" not in moves(stock(0.665, 0.67, 9.0)).text, "nine times the usual shares are news"


def test_the_jump_over_a_long_halt_is_said_and_not_refused():
    """03333 came back on 2023-08-28 after 17 months at 0.35, before it 1.65 (n2-6): the second day of a run cannot be refused for that."""
    days = DAYS[:AT].append(DAYS[AT:] + pd.Timedelta(days=500)).rename("date")
    said = moves(stock(0.21, 0.2121, 30.0, days=days), "HKG:03333")
    assert said.status == "warn" and "停牌一个月以上" in said.text and f"{days[AT]:%Y-%m-%d}" in said.text


def test_the_owner_can_say_that_a_move_was_real():
    """US:SVXY on 2018-02-06: 0.163 at the open and 0.170 at the close, with 5.5 times the usual shares, and no split in any list."""
    frame, day = stock(0.1629, 0.1704, 5.54), f"{DAYS[AT]:%Y-%m-%d}"
    refused = moves(frame)
    assert refused.status == "bad" and "确认" in refused.text
    row, = refused.detail["days"]
    assert (row["date"], row["confirmed"], row["can_confirm"]) == (day, False, True) and row["change"] == pytest.approx(-0.8296)
    told = moves(frame, real=[day, "2019-01-02"])
    assert told.status == "warn" and "你确认过" in told.text and "可能漏了" not in told.text
    assert told.detail["days"] == [{**row, "confirmed": True, "can_confirm": False}]
    other = moves(frame, real=["2020-08-21"])
    assert other.status == "bad", "another day confirms nothing"


def test_a_mainland_day_outside_the_limits_that_the_second_source_denies_can_be_confirmed_too():
    frame = stock(0.7, 0.72)
    day = f"{DAYS[AT]:%Y-%m-%d}"
    other = checks.Comparison(TENCENT, "level", "2020-06-01", "2020-12-31", 79, 80, [(day, 72.0, 95.0)], 1, [], [])
    refused = moves(frame, "SHA:600000", found=other)
    assert refused.status == "bad" and refused.detail["days"][0]["can_confirm"] and f"从 {day} 之后开始回测" in refused.text
    assert moves(frame, "SHA:600000", found=other, real=[day]).status == "warn"
    assert moves(frame, "SHA:600000", found=other._replace(own=[("2020-06-01", "2020-12-31")])).status == "warn", "our bars are its own: nobody denied the day"


# -- the check of the events --------------------------------------------------------------------------------------

def test_what_was_not_counted_comes_first_with_its_number_and_sum():
    """f1-5: of fifteen remarks on HSBC the page showed three harmless ones; ten dividends that were missing were named nowhere."""
    notes = [Note("table", "整理的表"), Note("info", "同一笔"), Note("unchecked", "一处来源", "2024-01-05")] + [
        Note("left_out", f"没有计入 {at}", f"2024-02-{at:02d}", 1.1, "HKD") for at in range(1, 12)]
    said = checks.events([], notes, ("sina",))
    assert said.status == "warn" and "有 12 处要留意" in said.text and "其中 11 次没有计入，共每股 12.1 港元" in said.text and "还有 9 处" in said.text
    assert [row["kind"] for row in said.detail["remarks"]] == ["missing"] * 11 + ["remark"] * 3 and len(said.detail["notes"]) == 14
    assert said.detail["remarks"][0] == {"date": "2024-02-01", "text": "没有计入 1", "kind": "missing"} and said.detail["not_counted"]["count"] == 11
    unknown = checks.events([], [Note("left_out", "实物", "2024-02-01", currency="HKD")], ("sina",))
    assert "其中 1 次没有计入。" in unknown.text and unknown.detail["not_counted"]["sum"] is None
    refused = checks.events([], notes + [Note("no_amount", "分不清", "2024-03-04")], ("sina",))
    assert refused.status == "bad" and refused.detail["remarks"][0]["text"] == "分不清" and "从 2024-03-04 之后开始回测" in refused.text


def test_nobody_asked_is_no_ok():
    said = checks.events([], asked=None)
    assert said.status == "unknown" and "不含分红" in said.text and "更新" in said.text
