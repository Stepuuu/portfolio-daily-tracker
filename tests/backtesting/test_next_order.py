"""What the last close decided for the next session, in one line (page_result.next_order): on runs of the engine."""
import pytest

from backtesting import page_result
from core.texts import english
from tests.backtesting.real_runs import days, play, table

PRICES = [10, 10.2, 10.4, 10.6, 10.8]
DAYS = days(5)
ADVICE = "这是照规则算出来的，不是买卖建议。"


def asked(plan, rows=PRICES, **options):
    return page_result.next_order(play(table(rows), plan, **options).record())


def test_a_purchase_and_a_sale_of_the_last_close_are_told():
    bought = asked({DAYS[-1]: lambda strategy: strategy.buy(quantity=300)})
    assert bought == {"day": DAYS[-1], "side": "buy", "text": f"按 {DAYS[-1]} 的收盘，这个方法下一个交易日要开盘买入 300 股。{ADVICE}"}
    assert english(bought["text"]) == (f"After the close of {DAYS[-1]} this method will buy 300 shares at the open on the next trading day. "
                                       "That is what its rules say, not advice to trade.")
    sold = asked({DAYS[0]: lambda strategy: strategy.buy(quantity=300), DAYS[-1]: lambda strategy: strategy.sell()})
    assert sold["side"] == "sell" and "下一个交易日要开盘卖出 300 股。" in sold["text"]


def test_nothing_is_said_when_the_last_close_decided_nothing():
    assert asked({}) is None
    assert asked({DAYS[0]: lambda strategy: strategy.buy(quantity=300)}) is None
    assert asked({DAYS[0]: lambda strategy: strategy.buy(quantity=300, stop_pct=50, target_pct=90)}) is None, "exits wait for a price, not for the next session"


def test_an_order_that_waits_for_a_price_says_which():
    assert "要限价 9.500 买入 100 股。" in asked({DAYS[-1]: lambda strategy: strategy.buy(quantity=100, price=9.5, order_type="limit")})["text"]


def test_only_what_is_left_of_an_order_is_told():
    """A tenth of a day's volume: 100 of the 250 shares are sold on the last day, the rest waits for the next one."""
    rows = [(10, 10, 10, 10, 1e6)] * 4 + [(10, 10, 10, 10, 1000)]
    left = asked({DAYS[0]: lambda strategy: strategy.buy(quantity=250), DAYS[3]: lambda strategy: strategy.sell(quantity=250)}, rows)
    assert left["side"] == "sell" and "开盘卖出 150 股" in left["text"]


@pytest.mark.parametrize("mode", ["hfq"])
def test_no_level_is_named_on_a_scale_nobody_trades_on(mode):
    result = play(table(PRICES), {DAYS[-1]: lambda strategy: strategy.buy(quantity=100, price=9.5, order_type="limit")})
    record = {**result.record(), "price_mode": mode}
    assert "9.5" not in page_result.next_order(record)["text"]


def test_the_page_tells_no_order_of_a_period_that_ended_before_the_stored_days_do(tmp_path, monkeypatch):
    """601318 over 2023-10-09 to 2024-04-23, prices stored to 2026-12-25: 下一个交易日 was a day of 2024."""
    from backtesting.data.store import DataStore
    store = DataStore(str(tmp_path / "bars.db"))
    monkeypatch.setattr(page_result, "open_store", lambda: store)
    order = {"day": DAYS[-1], "side": "buy", "text": "…"}
    result = {"facts": {"ticker": "SHA:600000"}, "next_order": order}
    assert page_result.page_view(result)["next_order"] == order, "nothing is stored, nobody can tell"
    bars = lambda count: table([(10, 10, 10, 10, 1000)] * count).assign(amount=1e4).rename_axis("date")                 # noqa: E731
    store.save_daily("SHA:600000", bars(5), "")
    assert page_result.page_view(result)["next_order"] == order, "the run ends on the last stored day"
    store.save_daily("SHA:600000", bars(6), "")
    assert page_result.page_view(result)["next_order"] is None
    assert result["next_order"] == order, "the record keeps what the run said"
    assert page_result.page_view({**result, "next_order": None})["next_order"] is None and "next_order" not in page_result.page_view({"facts": {}})
