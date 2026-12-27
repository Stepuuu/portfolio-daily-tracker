"""When always holding could not buy enough, every verdict is about the price itself, dividends in it, and says so (DECISIONS 18)."""
import pytest

from backtesting.analyzer import trust
from core.texts import english
from tests.backtesting.test_search import search, service  # noqa: F401  (fixture)
from tests.backtesting.test_service import frames, loader, run, svc, wave  # noqa: F401  (fixtures)
from tests.backtesting.test_trust import line, panel

NOTE = "成交太少（每天最多买当天成交量的 10%），20 个交易日后只有 1% 的钱买成了股票。所以不和它比，改和价格（含分红）比。"


def judged(own, held, alone, usable=False, **more):
    """The panel for a method that earned ``own``, beside an account of holding (``held``) and the price by itself (``alone``)."""
    core = panel()                                                    # the rest of the panel does not matter here
    assert core["verdict"]
    rows = {"strategy": line(total_return=own), "hold": line(total_return=held, max_drawdown=-0.01, usable=usable, **({} if usable else {"note": NOTE})),
            "stock": line(total_return=alone, max_drawdown=-0.5), "same_exposure": line(total_return=0.02)}
    from tests.backtesting.test_trust import CHECKED, GOOD
    return trust.build_trust(core=rows, bought=True, data=CHECKED, events=0, report=GOOD, built_in=True, repeats=None, sign="¥", **more)


def test_a_method_far_behind_the_price_is_not_called_better_than_holding():
    """03110 of the review: +35.1 % against a holding of +3.7 % that had bought next to nothing, while the price made +144.7 %."""
    out = judged(0.351, 0.037, 1.447)
    assert "比价格（含分红）少 109.6 个百分点" in out["text"] and "一直持有多" not in out["text"] and out["title"] == "没有跑赢持有，但比同样仓位好"
    assert "109.6 points less than “Price with dividends”" in english(out["text"])
    out = judged(0.351, 0.037, 1.447, usable=True)
    assert "比一直持有多 31.4 个百分点" in out["text"]
    out = judged(0.01, 0.037, 1.447)
    assert out["title"] == "没有跑赢持有" and "最深跌得少 30.0 个百分点" in out["text"]           # -20 % against the -50 % of the price


def test_who_only_holds_and_could_not_buy_enough_is_told_why():
    out = judged(0.037, 0.037, 1.447, single=True)
    assert out["title"] == "就是一直持有" and out["text"].endswith("做了 4 项检查，4 项没有做。") and NOTE in out["text"]


@pytest.fixture
def thin(frames):                                                                              # noqa: F811
    bars = frames["SHA:600519"].copy()
    bars["volume"], bars["amount"] = 3_000.0, bars["close"] * 3_000.0
    frames["SHA:600519"] = bars
    return bars


def test_a_run_and_a_search_on_a_thin_stock_say_what_they_compare_with(service, thin):           # noqa: F811
    task = run(service, ticker="600519", preset="ma_trend", period="3y", capital=5_000_000, benchmark="none")
    result = task.result
    assert result, task.error
    alone = result["core"]["stock"]["total_return"]
    assert result["core"]["hold"]["usable"] is False and "比价格（含分红）" in result["trust"]["text"]
    one = search(service, preset="ma_trend", grid={}, capital=5_000_000)["tickers"][0]
    assert one["whole"]["hold_return"] == pytest.approx(alone, abs=1e-6) and one["whole"]["hold_note"] == result["core"]["hold"]["note"]
    assert "价格（含分红）是" in one["verdict"]["text"] and "一直持有是" not in one["verdict"]["text"]
    many = search(service, preset="ma_trend", grid={"period": [10, 20, 60]}, capital=5_000_000)["tickers"][0]
    assert many["test"]["hold_note"] and "价格（含分红）是" in many["verdict"]["text"]


def test_where_holding_bought_everything_nothing_changes(service):                               # noqa: F811
    one = search(service, preset="ma_trend", grid={})["tickers"][0]
    assert one["whole"]["hold_note"] is None and "一直持有是" in one["verdict"]["text"]
