"""DataLoader's events, second source and memory, with stand-ins for the addresses (offline)."""
import threading
import time

import pandas as pd
import pytest

from backtesting.contracts import ActionsUnavailable
from backtesting.data import loader as loader_module
from backtesting.data.loader import DataLoader
from tests.fake_market import END, EX_DATE, START, SYMBOL, TICKER, World, rows_of, yahoo_answer


@pytest.fixture
def world(monkeypatch, tmp_path):
    return World(monkeypatch, tmp_path)


def loader(world):
    return DataLoader(now=lambda: world.moment)


def times(world, source):
    return sum(name == source for name, *_ in world.market.asked)


# -- how often anybody is asked --------------------------------------------------------------------------

def test_a_chart_asks_for_the_events_once_in_a_day(world):
    first = loader(world).get_actions(TICKER, START, END)
    assert [action.ex_date for action in first] == [EX_DATE] and times(world, "sina") == 1
    world.market.asked.clear()
    world.moment += pd.Timedelta(hours=23)
    again = loader(world).get_actions(TICKER, "2024-03-01", END)
    assert again == first and times(world, "sina") == times(world, "eastmoney") == 0, "a shorter window is answered from memory too"
    world.moment += pd.Timedelta(hours=2)
    loader(world).get_actions(TICKER, START, END)
    assert times(world, "sina") == 1


def test_an_answer_with_a_silent_source_is_kept_for_ten_minutes_only(world):
    world.market.silent.add("sina")
    found = loader(world).get_actions(TICKER, START, END)
    assert not found[0].checked and "sina" in found.silent
    world.market.silent.clear()
    world.moment += pd.Timedelta(minutes=9)
    assert not loader(world).get_actions(TICKER, START, END)[0].checked
    world.moment += pd.Timedelta(minutes=2)
    assert loader(world).get_actions(TICKER, START, END)[0].checked


def test_a_longer_window_than_the_remembered_one_is_asked_anew(world):
    assert loader(world).get_actions(TICKER, "2024-05-06", END) == []
    assert [action.ex_date for action in loader(world).get_actions(TICKER, START, END)] == [EX_DATE]


def test_bars_events_and_comparison_of_one_loader_need_each_answer_once(world):
    one = loader(world)
    one.get_daily(TICKER, START, END, "qfq")
    one.get_actions(TICKER, START, END)
    one.get_second_source(TICKER, START, END)
    assert times(world, "tencent") == 1 and len(world.market.asked) == len(set(world.market.asked)), world.market.asked


def test_threads_that_want_the_same_answer_wait_for_one_request(world):
    one, calls, release = loader(world), [], threading.Event()

    def work():
        calls.append(1)
        release.wait(5)
        return 7
    answers = []
    threads = [threading.Thread(target=lambda: answers.append(one._once(("x",), work))) for _ in range(5)]
    for thread in threads:
        thread.start()
    time.sleep(0.05)
    release.set()
    for thread in threads:
        thread.join(5)
    assert answers == [7] * 5 and len(calls) == 1


def test_a_failure_is_not_remembered(world):
    one, answers = loader(world), iter([ValueError("no"), 3])

    def work():
        answer = next(answers)
        if isinstance(answer, Exception):
            raise answer
        return answer
    with pytest.raises(ValueError):
        one._once(("x",), work)
    assert one._once(("x",), work) == 3


# -- when it is not known what was paid --------------------------------------------------------------------

def test_a_mainland_stock_needs_a_second_source_only_to_check(world):
    world.market.silent |= {"sina", "eastmoney"}
    found = loader(world).get_actions(TICKER, START, END)
    assert found[0].cash == 2.0 and not found[0].checked and set(found.silent) == {"sina", "eastmoney"} and found.notes[0].kind == "unchecked"


def test_a_rights_issue_nobody_states_the_price_of_is_refused_only_when_nobody_answers(world):
    world.market.tencent[SYMBOL] = [row[:6] + [{"cqr": EX_DATE} if row[0] == EX_DATE else {}] + row[7:] for row in world.market.tencent[SYMBOL]]
    world.market.silent |= {"sina", "eastmoney"}
    with pytest.raises(ActionsUnavailable):
        loader(world).get_actions(TICKER, START, END)


def test_hong_kong_needs_one_more_source_than_tencents_words(world):
    """They lack some events and state many a dividend in dollars only."""
    days = [str(day.date()) for day in pd.bdate_range("2024-05-02", "2024-05-31")]
    closes = [100.0 if day < "2024-05-20" else 97.0 for day in days]
    event = {"2024-05-20": {"cqr": "2024-05-20", "FHcontent": "末期息3港元"}}
    world.market.tencent["hk00005"] = rows_of(days, close=closes, volume=1e6, events=event)
    world.market.silent |= {"sina", "eastmoney", "yahoo"}
    with pytest.raises(ActionsUnavailable, match="新浪财经、东方财富都没有回答"):
        loader(world).get_actions("HKG:00005", "2024-05-02", "2024-05-31")
    world.market.silent.remove("sina")
    world.market.sina["hk00005"] = {"2024-05-20": {"c": 3.0}}
    found = loader(world).get_actions("HKG:00005", "2024-05-02", "2024-05-31")
    assert found[0].cash == 3.0 and found[0].checked and set(found.silent) == {"eastmoney", "yahoo"}


def test_a_us_stock_without_any_source_of_events_is_refused(world):
    days = [str(day.date()) for day in pd.bdate_range("2024-05-01", "2024-05-24")]
    world.market.exchanges["TEST"] = "OQ"
    world.market.tencent["usTEST.OQ"] = rows_of(days, close=10.0, volume=1e6, amount=1e7)
    world.market.silent |= {"sina", "eastmoney", "yahoo"}
    bars = loader(world).get_daily("US:TEST", "2024-05-01", "2024-05-24", "")
    assert len(bars) == len(days) and bars.attrs["source"] == "tencent.newfqkline", "the prices are there"
    with pytest.raises(ActionsUnavailable, match="没有取到 US:TEST 的分红和拆合股"):
        loader(world).get_actions("US:TEST", "2024-05-01", "2024-05-24")


# -- United States: two sources of one series ---------------------------------------------------------------

def test_days_yahoo_lacks_come_from_tencent_and_unknown_amounts_are_estimated(world):
    days = [str(day.date()) for day in pd.bdate_range("2024-05-01", "2024-05-24")]
    world.market.exchanges["TEST"] = "OQ"
    world.market.yahoo["TEST"] = yahoo_answer("TEST", [(day, 10.0, 10.0, 10.0, 10.0, 1e6) for day in days if day != "2024-05-08"])
    world.market.tencent["usTEST.OQ"] = rows_of([day for day in days if day != "2024-05-09"], close=10.0, volume=1e6, amount=1.01e7)
    bars = loader(world).get_daily("US:TEST", "2024-05-01", "2024-05-24", "")
    assert len(bars) == len(days) and bars["close"][pd.Timestamp("2024-05-08")] == 10.0
    assert bars["amount"][pd.Timestamp("2024-05-08")] == 1.01e7 and bars["amount"][pd.Timestamp("2024-05-09")] == 1e7
    other = loader(world).get_second_source("US:TEST", "2024-05-01", "2024-05-24")
    assert other.attrs == {"source": "tencent", "compare": "level"} and len(other) == len(days) - 1


def test_there_is_nothing_to_compare_when_the_bars_are_the_second_sources(world):
    days = [str(day.date()) for day in pd.bdate_range("2024-05-01", "2024-05-24")]
    world.market.exchanges["TEST"] = "OQ"
    world.market.tencent["usTEST.OQ"] = rows_of(days, close=10.0, volume=1e6, amount=1e7)
    world.market.silent.add("yahoo")
    assert loader(world).get_second_source("US:TEST", "2024-05-01", "2024-05-24") is None
    assert loader(world).get_second_source("IDX:000300", "2024-05-01", "2024-05-24") is None


# -- the adjusted table of a loader ---------------------------------------------------------------------------

def test_an_adjusted_answer_is_the_traded_one_with_the_events_in_it(world):
    traded = loader(world).get_daily(TICKER, START, END, "")
    qfq = loader(world).get_daily(TICKER, START, END, "qfq")
    hfq = loader(world).get_daily(TICKER, START, END, "hfq")
    before = traded["close"][pd.Timestamp("2024-04-09")]
    assert qfq["close"][pd.Timestamp("2024-04-09")] == pytest.approx(before - 2) and qfq["close"].iloc[-1] == traded["close"].iloc[-1]
    assert hfq["close"].iloc[0] == traded["close"].iloc[0] and hfq["close"].iloc[-1] == pytest.approx(traded["close"].iloc[-1] * before / (before - 2))


def test_an_adjusted_answer_without_the_events_is_refused_and_never_the_traded_prices(world, monkeypatch):
    monkeypatch.setattr(DataLoader, "get_actions", lambda *_: (_ for _ in ()).throw(ActionsUnavailable("nobody")))
    with pytest.raises(ActionsUnavailable):
        loader(world).get_daily(TICKER, START, END, "qfq")
    assert len(loader(world).get_daily(TICKER, START, END, ""))


@pytest.mark.parametrize("answer", [["nonsense"], [["2024-01-02", "x", "1", "1", "1", "1", {}]], [["2024-01-02", "1", "-1", "1", "1", "1", {}]], None])
def test_nonsense_of_tencent_is_an_error_and_not_a_bar(world, answer):
    world.market.tencent[SYMBOL] = answer
    with pytest.raises(Exception):
        loader(world).get_daily(TICKER, START, END, "")


def test_a_board_lot_is_asked_for_hong_kong_shares_only(world, monkeypatch):
    asked = []
    monkeypatch.setattr(loader_module.instruments, "refresh_hk_lot", lambda code, directory, now: asked.append((code, directory)))
    loader(world).refresh_facts("SHA:600519", "here")
    loader(world).refresh_facts("HKG:00700", "here")
    loader(world).refresh_facts("IDX:HSI", "here")
    assert asked == [("00700", "here")]
