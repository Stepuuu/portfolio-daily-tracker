"""The cost model "size" in real engine runs: the settled examples, every place where an order pays, adjusted prices, and the second program."""
import copy

import pytest

from backtesting import selfcheck, simulation
from backtesting.analyzer import referee, trades
from backtesting.broker import BrokerConfig
from backtesting.contracts import MarketData
from backtesting.strategies.rules import RuleStrategy
from tests.backtesting.real_runs import days, event, fills, free, play, table

NO_FEES = {"version": "test: nothing", "markets": {}}
SHARE = "SHA:600000"


def calm(count=22, last=10.0, amount=1e8):
    """Bars of one price a day that moves 2 % up or down every day and stands at ``last`` in the end; 100 million are traded a day."""
    closes = [last]
    for at in range(count - 1):
        closes.insert(0, closes[0] / (1.02 if at % 2 else 0.98))
    frame = table(closes, volume=1e7)
    return frame.assign(amount=amount)


def then(frame, *rows, amount=1e8):
    """``frame`` and more days."""
    whole = [tuple(row) for row in frame[["open", "high", "low", "close", "volume"]].to_numpy()] + [
        ((row,) * 4 if not isinstance(row, tuple) else row) + (1e7,) for row in rows]
    return table(whole).assign(amount=amount)


def ran(frame, plan, *, capital=5_000_000.0, symbol=SHARE, mode="real", actions=(), **options):
    """(record, its fills without the end valuation) of a run without fees, after the second program has found nothing."""
    market = MarketData.build(symbol, frame, list(actions))
    result = play(market, plan, capital=capital, symbol=symbol, mode=mode, config=free(**{"cost_model": "size", **options}))
    record = result.record()
    report = referee.check(record, market, schedule=NO_FEES)
    assert report.ok, report.problems[:3]
    return record, [fill for fill in record["fills"] if fill["phase"] != "end"]


def paid(fill):
    return fill["spread_cost"], fill["impact_cost"]


BEFORE = days(30)


@pytest.mark.parametrize("shares, open_, spread, impact", [
    (10_000, 10.00, 50.00, 63.20), (100_000, 10.00, 500.00, 2000.00),
    (10_000, (10.99, 11.00, 10.90, 10.95), 50.00, 49.90),          # one tick below the limit: no price beyond it is paid
    (10_000, (11.00, 11.00, 10.90, 10.95), 0.0, 0.0)])
def test_a_purchase_at_the_open(shares, open_, spread, impact):
    record, [fill] = ran(then(calm(), open_, 10.0), {BEFORE[21]: lambda s: s.buy(quantity=shares)})
    price = open_[0] if isinstance(open_, tuple) else open_
    assert fill["price"] == fill["basis"] == price and paid(fill) == (spread, impact)
    first = record["equity"][0]["total"]
    assert first == 5_000_000 and record["equity"][-1]["cash"] == round(5_000_000 - shares * price - spread - impact, 2)


def test_two_halves_on_one_day_cost_what_the_whole_order_costs():
    def twice(strategy):
        strategy.buy(quantity=50_000)
        strategy.buy(quantity=50_000)
    _, both = ran(then(calm(), 10.0, 10.0), {BEFORE[21]: twice})
    assert [round(sum(paid(fill)), 2) for fill in both] == [957.00, 1543.00]


def test_a_stop_pays_at_its_level():
    frame = then(calm(), (9.6, 9.7, 9.1, 9.5), 9.5)
    _, [_, sale] = ran(frame, {BEFORE[5]: lambda s: s.buy(quantity=10_000), BEFORE[21]: lambda s: s.sell(quantity=10_000, price=9.2, order_type="stop")})
    assert (sale["price"], sale["basis"], sale["reason"]) == (9.2, 9.2, "stop") and round(sum(paid(sale)), 2) == 105.80


def test_a_stock_that_is_not_known_yet():
    _, [fill] = ran(table([10.0] * 4, volume=1e7), {BEFORE[0]: lambda s: s.buy(quantity=10_000)})
    assert paid(fill) == (50.0, 100.0)


def test_a_limit_order_a_target_and_the_end_valuation_pay_nothing():
    frame = then(calm(), (10.0, 10.1, 9.8, 10.0), (10.0, 10.6, 10.0, 10.5), 10.5, 10.5)

    def begin(strategy):
        strategy.buy(quantity=10_000, price=9.9, order_type="limit")

    def leave(strategy):
        strategy.sell(quantity=5_000, price=10.5, order_type="target")
    record, both = ran(frame, {BEFORE[21]: begin, BEFORE[22]: leave})
    assert [paid(fill) for fill in both] == [(0.0, 0.0)] * 2 and [fill["price"] for fill in both] == [9.9, 10.5]
    assert paid(record["fills"][-1]) == (0.0, 0.0) and record["fills"][-1]["phase"] == "end"


def test_what_the_cash_pays_is_found_with_the_cost_included():
    record, [fill] = ran(then(calm(), 10.0, 10.0), {BEFORE[21]: lambda s: s.buy(pct_cash=1.0)}, capital=1_000_000.0)
    assert fill["quantity"] == 99_700 and record["equity"][-1]["cash"] == round(3000 - sum(paid(fill)), 2) >= 0
    one_lot_more = 99_800 * 10 * (1 + 0.0005 + 0.02 * (99_800 * 10 / 1e8) ** 0.5)
    assert one_lot_more > 1_000_000


def test_a_reinvested_dividend_pays_and_its_money_is_used_with_the_cost():
    frame = then(calm(), 10.0, *[9.8] * 7)
    dividends = [event(BEFORE[23], cash=0.2, pay_date=BEFORE[23]), event(BEFORE[26], cash=0.1981, pay_date=BEFORE[26])]
    record, all_of_them = ran(frame, {BEFORE[5]: lambda s: s.buy(quantity=100_000)}, actions=dividends, reinvest_dividends=True, dividend_tax="none")
    first, second = (fill for fill in all_of_them if fill["reason"] == "reinvest")
    assert first["quantity"] == 2_000 and 0 < sum(paid(first)) <= 400
    left = 20_000 - 19_600 + 102_000 * 0.1981                      # 2,100 shares and their cost would be paid if the first purchase had been free
    assert left - sum(paid(first)) < 2_100 * 9.8 + sum(paid(second)) < left and second["quantity"] == 2_000


def test_the_profit_and_the_tables_have_the_cost_in():
    frame = then(calm(), 10.0, 10.0, 11.0, 11.0)
    plan = {BEFORE[21]: lambda s: s.buy(quantity=10_000), BEFORE[23]: lambda s: s.close_position()}
    market = MarketData.build(SHARE, frame, [])
    result = play(market, plan, capital=1_000_000.0, symbol=SHARE, config=free(cost_model="size"))
    record = result.record()
    buy, sale = (fill for fill in record["fills"])
    [trip] = trades.trades_of(record, market)
    beside = sum(paid(buy)) + sum(paid(sale))
    assert trip["pnl"] == round(10_000 - beside, 2) == round(record["final_value"] - 1_000_000, 2) and trip["cost"] == round(100_000 + sum(paid(buy)), 2)
    assert trip["slippage"] == round(beside, 2) == round(trip["spread_cost"] + trip["impact_cost"], 2) and trip["fees"] == 0
    assert abs(trades.unexplained(record, [trip])) < 0.01
    assert result.round_trips[0]["pnl"] == trip["pnl"] and result.round_trips[0]["return_pct"] == trip["return"]
    assert [trade.pnl for trade in simulation._trades(record)][-1] == pytest.approx(trip["pnl"])
    costs = trades.costs(record, currency="CNY", market=market)
    assert costs["slippage"] == costs["total"] == trip["slippage"] and {part["key"] for part in costs["parts"]} == {"spread", "impact"}
    assert costs["slippage_text"] is None and costs["slippage_paid"] == pytest.approx(beside / (100_000 + 110_000), abs=1e-6)


def test_without_any_cost_the_price_is_the_open_itself():
    frame = then(calm(), (10.004, 10.01, 9.99, 10.0), 10.0)
    record, [fill] = ran(frame, {BEFORE[21]: lambda s: s.buy(quantity=10_000)}, cost_model="none", slippage_pct=0.01)
    assert fill["price"] == fill["basis"] == 10.004 and "spread_cost" not in fill


@pytest.mark.parametrize("mode", ["qfq", "hfq"])
def test_adjusted_prices_pay_the_same_part_of_the_money(mode):
    """A split two for one after the purchase: its adjusted price is half (qfq) or the traded one (hfq); tick, limit and turnover are those of the day."""
    frame = then(calm(), 10.0, 5.0, 5.0)
    split = [event(BEFORE[23], share_ratio=1.0)]
    real = ran(frame, {BEFORE[21]: lambda s: s.buy(quantity=10_000)}, actions=split)[1][0]
    shares = 20_000 if mode == "qfq" else 10_000
    other = ran(frame, {BEFORE[21]: lambda s: s.buy(quantity=shares)}, actions=split, mode=mode)[1][0]
    assert other["price"] == (5.0 if mode == "qfq" else 10.0) and paid(other) == paid(real) == (50.0, 63.2)


def test_the_model_needs_the_traded_bars():
    from backtesting.broker.simulated import SimulatedBroker
    broker = SimulatedBroker(100_000, free(cost_model="size"))
    with pytest.raises(ValueError, match="traded bars"):
        broker.affordable_quantity(SHARE, 10.0, 50_000, "2024-06-03")
    assert SimulatedBroker(100_000, free()).affordable_quantity(SHARE, 10.0, 50_000, "2024-06-03") == 5_000


def test_two_currencies_in_one_account_are_said():
    from backtesting.engine import BacktestEngine
    from tests.backtesting.real_runs import Script
    said = []
    for other in ("US:TEST", "SHE:000001"):
        engine = BacktestEngine(100_000.0, free(), use_cache=False, loader=object(), first_decision="first_bar")
        for symbol in (SHARE, other):
            engine.add_data(symbol, "", "", adjust="real", df=table([10.0] * 5), actions=[])
        engine.add_strategy(Script, plan=None)
        said.append([item["text"] for item in engine.run().caveats if item["code"] == "mixed_currencies"])
    assert said == [["这些股票的货币不一样，金额是直接加在一起的，结果不能用。"], []]


# -- the second program ------------------------------------------------------------------------------------------------------------------------

def _planted(change):
    frame = then(calm(), 10.0, 10.0, 10.0)
    market = MarketData.build(SHARE, frame, [])
    record = play(market, {BEFORE[21]: lambda s: s.buy(quantity=10_000)}, symbol=SHARE, config=free(cost_model="size"), capital=1_000_000.0).record()
    wrong = copy.deepcopy(record)
    change(wrong)
    return referee.check(wrong, market, schedule=NO_FEES).problems


@pytest.mark.parametrize("name, by", [("impact_cost", -30.0), ("spread_cost", 1.0), ("impact_cost", 0.2)])
def test_a_wrong_cost_is_found_also_when_the_account_adds_up(name, by):
    def change(record, books=True):
        record["fills"][0][name] = round(record["fills"][0][name] + by, 2)
        for row in record["equity"]:
            if row["date"] >= record["fills"][0]["date"]:
                row["cash"], row["total"] = round(row["cash"] - by, 2), round(row["total"] - by, 2)
        record["final_value"] = round(record["final_value"] - by, 2)
    found = _planted(change)
    assert {(row["code"], row["field"]) for row in found if row["code"] == "fees"} == {("fees", name)}
    assert _planted(lambda record: None) == []


def test_a_cost_that_the_model_does_not_have_is_found():
    market = MarketData.build(SHARE, then(calm(), 10.0, 10.0), [])
    for model in ("fixed", "none"):
        record = play(market, {BEFORE[21]: lambda s: s.buy(quantity=10_000)}, symbol=SHARE, config=free(cost_model=model), capital=1_000_000.0).record()
        assert referee.check(record, market, schedule=NO_FEES).ok
        for fill in record["fills"]:
            fill.update(spread_cost=0.0, impact_cost=0.0)
        assert {row["field"] for row in referee.check(record, market, schedule=NO_FEES).problems} == {"spread_cost", "impact_cost"}


@pytest.mark.parametrize("model", ["fixed", "size", "none"])
def test_the_two_programs_agree_on_random_runs(model):
    orders = 0
    for seed in range(12):
        _, record, report = selfcheck.comparison(seed, model)
        assert report.ok, (seed, report.problems[:2])
        orders += sum("impact_cost" in fill for fill in record["fills"])
        assert record["config"].get("cost_model", "fixed") == model
    assert (orders > 0) == (model == "size")


def test_the_self_check_has_both_models():
    assert {selfcheck.comparison(seed)[1]["config"].get("cost_model", "fixed") for seed in (0, 1)} == {"fixed", "size"}


def test_the_level_of_the_prices_changes_no_order_of_a_rule():
    """The test at other prices has an account without costs; with the cost by size a dearer price would be another tick, and so another order."""
    from backtesting.analyzer import lookahead
    assert lookahead.PLAIN["cost_model"] == "none"
    market = MarketData.build(SHARE, then(calm(80), 10.0, 5.0, 5.1, 5.0), [event(days(90)[81], share_ratio=1.0)])
    close = {"indicator": "close"}
    spec = {"version": 2, "entry": {"rule": "compare", "left": close, "op": ">", "right": {"indicator": "sma", "period": 3}},
            "exits": [{"rule": "compare", "left": close, "op": "<", "right": {"indicator": "sma", "period": 3}}], "position_pct": 95}

    def run(data, capital, **settings):
        config = BrokerConfig(cost_model="size")
        for name, value in settings.items():
            setattr(config, name, value)
        return play(data, strategy=RuleStrategy, spec=spec, capital=capital, mode="qfq", symbol=SHARE, config=config).record()
    row = lookahead.level_changes(run, market, str(market.raw.index[10].date()), 100_000.0)
    assert row["orders"] > 5 and not row["changed"]
