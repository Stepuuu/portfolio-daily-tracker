"""What makes a figure another than it seems is said beside it: income that is not in the price of a money market fund, and what a sentence of the caveats claims."""
import pytest

from backtesting.analyzer import caveats, trust
from backtesting.contracts import DataCheck
from backtesting.data.actions import Actions, Note
from core.texts import english, msg
from tests.backtesting.test_run_checks import finished
from tests.backtesting.test_search import search, service  # noqa: F401  (fixture)
from tests.backtesting.test_service import frames, loader, svc, wave  # noqa: F401  (fixtures)

FUND = msg("这是货币基金：收益每天按份额发给持有人，不在价格里，所以这里算出的收益接近 0%，不是它真实的收益。")


@pytest.fixture
def fund(frames, loader, monkeypatch):                                                          # noqa: F811
    """A fund at par with a halted day, whose events come with the note of the data layer."""
    flat = wave()
    flat[["open", "high", "low", "close"]], flat["amount"] = 100.0, flat["volume"] * 100.0
    frames["SHA:511990"] = flat.drop(flat.index[-100])
    monkeypatch.setattr(loader, "get_actions", lambda symbol, start, end: Actions([], notes=[Note("blind", FUND)], answered=("sina", "eastmoney")), raising=False)


def test_the_return_of_a_money_fund_is_not_shown_without_its_sentence(service, fund):           # noqa: F811
    result = finished(service, {"ticker": "511990", "preset": "ma_trend", "save": False, "benchmark": "none", "period": "3y"}).result
    assert result["trust"]["text"].startswith(FUND) and english(result["trust"]["text"]).startswith("This is a money market fund")
    data = next(check for check in result["trust"]["checks"] if check["id"] == "data")
    assert data["status"] == "warn" and "这是货币基金" in data["evidence"][0]["text"], "before the halted day"
    assert [row["text"] for row in result["caveats"] if row["code"] == "money_fund"] == [FUND]
    row = search(service, preset="ma_trend", grid={"period": [10, 20]}, tickers=["511990"])["tickers"][0]
    assert row["error"] is None and row["note"] == FUND and row["fix"] is None


def test_an_ordinary_stock_gets_no_such_sentence(service):                                       # noqa: F811
    result = finished(service, {"ticker": "600519", "preset": "ma_trend", "save": False, "benchmark": "none", "period": "3y"}).result
    assert "货币基金" not in str(result["trust"]) + str(result["caveats"])
    assert caveats.money_fund_note([DataCheck("events", "ok", "", ""), {"id": "sessions"}]) is None


def test_the_doubt_that_explains_the_figure_speaks_first():
    rows = [DataCheck("sessions", "warn", "交易日", "2024-03-04 停牌", count=1, dates=["2024-03-04"]),
            DataCheck("events", "warn", "分红拆股", "没有分红，有 1 处要留意。" + FUND, count=1, detail={"notes": [FUND]})]
    assert "有 2 处疑问，数字可能受影响：没有分红，有 1 处要留意。这是货币基金" in trust.data_check(rows, 700, 0)["text"]


def test_a_lot_that_costs_as_much_as_there_is_is_told_to_the_cent():
    said = lambda cost, budget: caveats.lot_caveats([{"reason": "lot_unaffordable", "lot": 100, "lot_cost": cost, "budget": budget}], [], None)[0]["text"]       # noqa: E731
    assert "约 152,440.12）超过该信号可用的资金（约 152,440.00）" in said(152_440.12, 152_440) and "约 160,000）超过该信号可用的资金（约 95,000）" in said(160_000, 95_000)


def test_who_waits_and_for_how_long():
    text = caveats.unfilled_caveats([{"reason": "limit_up", "outcome": "expired"}])[0]["text"]
    assert "按条件买入的只等 1 天" in text and "一直持有会等到能买为止" in text and "1 day" in english(text) and english(text).isascii()


def test_the_days_of_the_sentence_are_those_of_the_broker():
    from backtesting.broker.simulated import BrokerConfig
    assert (BrokerConfig().buy_expiry_bars, BrokerConfig().sell_retry_bars) == (1, 20)


def test_interest_that_nobody_pays_is_told_before_the_figure_it_made(service):                   # noqa: F811
    """50 % a year on the idle cash made 5,458 points of a return, and the page said nothing."""
    run = lambda **settings: finished(service, {"ticker": "600519", "preset": "ma_trend", "save": False, "benchmark": "none", "period": "3y", **settings}).result  # noqa: E731
    result = run(cash_rate=0.5)
    said = [row["text"] for row in result["caveats"] if row["code"] == "interest_above_market"]
    assert len(said) == 1 and said[0].startswith("现金按你设的每年 50% 计息，当时的市场利率最高约") and said[0].endswith("那不是方法赚的。")
    assert result["trust"]["text"].startswith(said[0]) and english(result["trust"]["text"]).startswith(english(said[0]))
    usual = run()
    assert "计息" not in usual["trust"]["text"] and not [row for row in usual["caveats"] if row["code"] == "interest_above_market"]
