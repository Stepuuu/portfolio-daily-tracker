"""Always holding: what every method is compared with (DECISIONS 18), and the ready-made method of the same name.

The account buys with everything at the first open that sells any, on the opens after it what a tenth of the volume left over, and keeps
the shares. When it could not really hold the stock it says so, and the stock by itself takes its place."""
import copy
from types import SimpleNamespace

import pytest

from backtesting import presets
from backtesting.analyzer import measures, referee
from backtesting.contracts import CorporateAction, InstrumentFacts, MarketData
from backtesting.simulation import SAME_STOCK_SPEC, Simulation
from backtesting.strategies.rules import RuleStrategy
from backtesting.strategies.spec import normalize_spec, to_python
from tests.backtesting.real_runs import FREE, days, fills, free, play, rates, table

CN, FUND = "SHA:600000", "SHA:513660"
NO_FEES = FREE.data if hasattr(FREE, "data") else {"markets": {}}


def market(rows, ticker=CN, actions=(), sessions=None, facts=None, volume=1_000_000, dates=None):
    return MarketData.build(ticker, table(rows, dates=dates, volume=volume), list(actions), sessions=sessions, facts=facts)


def holding(data, capital=100_000, spec=SAME_STOCK_SPEC, config=None, mode="real", start=""):
    """(the run of always holding from the second bar on, its Simulation). The second program has read it and agrees."""
    config = config or free()
    result = play(data, strategy=RuleStrategy, spec=normalize_spec(dict(spec)), capital=capital, config=config, symbol=data.ticker, mode=mode,
                  first_decision="before_start", warmup=1, start=start)
    record = result.record()
    schedule = getattr(config.fee_schedule, "data", None) or {"markets": {}}
    report = referee.check(record, data, schedule=schedule)
    assert report.ok, report.problems[:3]
    return result, Simulation(record, data, "CNY")


def bought(result):
    return [(day, quantity, price) for day, side, quantity, price, _ in fills(result) if side == "buy"]


D = days(60)


# ------------------------------------------------------------------ the purchase

def test_what_one_day_does_not_sell_is_bought_on_the_days_after():
    """100,000 at 10.00 is 10,000 shares; a tenth of 40,000 traded is 4,000 a day. Before, the 6,000 left over were never bought."""
    result, run = holding(market([10, 10, 9.95, 9.9, 9.8, 12], volume=40_000))
    assert bought(result) == [(D[1], 4000, 10.0), (D[2], 4000, 9.95), (D[3], 2000, 9.9)]
    [order] = result.record()["orders"]
    assert (order["type"], order["quantity"], order["pct"], order["not_before"], order["status"], order["changes"]) == ("hold", None, 100.0, D[1], "filled", [])
    assert result.record()["final_value"] == pytest.approx(100_000 - 40_000 - 39_800 - 19_800 + 10_000 * 12)
    [late] = result.unfilled
    assert (late["reasons"], late["outcome"], late["quantity"], late["filled_quantity"], late["filled_date"]) == (["volume_cap"], "filled_late", 10_000, 10_000, D[3])


def test_the_first_fill_decides_how_many_shares_it_is():
    """At 10 the money is 10,000 shares. Cheaper later opens do not make them more, dearer ones end it when no lot can be paid any more."""
    cheaper, run = holding(market([10, 10, 5, 5, 5], volume=50_000))
    assert bought(cheaper) == [(D[1], 5000, 10.0), (D[2], 5000, 5.0)] and run.record["equity"][-1]["cash"] == 25_000
    dearer, run = holding(market([10, 10, 10.9, 11.9, 11.9], volume=50_000))
    assert bought(dearer) == [(D[1], 5000, 10.0), (D[2], 4500, 10.9)]                      # 50,000 pay 4,587 shares, 45 lots; 950 are left
    [order] = dearer.record()["orders"]
    assert (order["status"], order["reason"]) == ("partial", "insufficient_cash") and measures.holding_state(run.record) == {"usable": True}


def test_it_is_sized_at_the_open_it_fills_at_with_the_fees():
    """The open is 9.50 and not the 10.00 of the close before: 105 lots cost 99,750 and 24.94 of commission; 106 would be too much."""
    result, _ = holding(market([10, (9.5, 9.6, 9.4, 9.5), 9.5]), config=free(commission_buy=0.00025, fee_schedule=rates(transfer_fee=0.00001)))
    assert bought(result) == [(D[1], 10_500, 9.5)]
    assert result.record()["fills"][0]["fees"] == {"commission": 24.94, "transfer_fee": 1.0}


def test_shares_still_to_be_bought_grow_with_a_split():
    split = CorporateAction(D[2], share_ratio=1.0)
    result, run = holding(market([10, 10, 5, 5, 5, 5], volume=40_000, actions=[split]))
    # 4,000 of 10,000 on the first day; the split makes them 8,000 and the 6,000 missing ones 12,000.
    assert bought(result) == [(D[1], 4000, 10.0), (D[2], 4000, 5.0), (D[3], 4000, 5.0), (D[4], 4000, 5.0)]
    assert run.record["equity"][-1]["shares"] == {CN: 20_000}


@pytest.mark.parametrize("rows, sessions, first", [
    ([10, 11, 12.1, (12.5, 12.9, 12.4, 12.8), 13], None, D[3]),                            # two days locked at the upper limit: nobody can buy
    ([10, 10.2, 10.3], [D[0], "2024-06-04", "2024-06-05", "2024-06-06", "2024-06-07"], None)])                      # halted at the start
def test_days_on_which_nobody_can_buy_are_waited_for(rows, sessions, first):
    dates = [D[0], "2024-06-06", "2024-06-07"] if sessions else None
    result, run = holding(market(rows, sessions=sessions, dates=dates))
    assert [day for day, *_ in bought(result)] == [first or "2024-06-06"]
    assert [row["reasons"] for row in run.record["unfilled"]] == ([] if sessions else [["limit_up"]])     # the run begins at the end of the halt
    assert measures.holding_state(run.record) == {"usable": True}                          # it held from the first day it could


def test_a_locked_day_in_the_middle_is_waited_for_too():
    result, _ = holding(market([10, 10, 11, (11.5, 11.6, 11.4, 11.5), 11.5], volume=50_000))
    assert [(day, quantity) for day, quantity, _ in bought(result)] == [(D[1], 5000), (D[3], 4300)]


def test_a_new_listing_is_held_from_its_second_day():
    """Nobody knows the first close before it is there: the listing day is the base, the days locked after it are waited for."""
    data = MarketData.build(CN, table([(12, 14.4, 12, 14.4), 15.84, 17.42, (18, 19, 17.9, 18.5), 18], start="2022-06-06"), listed="2022-06-06")
    result, run = holding(data)
    assert [day for day, *_ in bought(result)] == ["2022-06-09"] and measures.holding_state(run.record) == {"usable": True}
    # Since 2023 the first five days have no limit: nothing is locked, and the second day sells.
    data = MarketData.build(CN, table([(12, 14.4, 12, 14.4), 15.84, 17.42, (18, 19, 17.9, 18.5), 18]), listed=D[0])
    assert [day for day, *_ in bought(holding(data)[0])] == [D[1]]


def test_who_sells_does_not_go_on_buying():
    data = market([10, 10, 10, 10, 10, 10], volume=30_000)
    sent = {D[0]: lambda s: s.buy(weight=1.0, not_before=D[1]), D[2]: lambda s: s.close_position()}
    result = play(data, sent, symbol=CN)
    assert fills(result) == [(D[1], "buy", 3000, 10.0, "signal"), (D[2], "buy", 3000, 10.0, "signal"), (D[3], "sell", 3000, 10.0, "signal"),
                             (D[4], "sell", 3000, 10.0, "signal")]
    order = result.record()["orders"][0]
    assert (order["status"], order["reason"], order["changes"]) == ("partial", "cancelled", [{"date": D[2], "quantity": None, "level": None, "cause": "strategy"}])
    assert referee.check(result.record(), data, schedule={"markets": {}}).ok
    # A stop that is reached ends it as well, also when the purchase of that morning left it no volume to sell into.
    falling = market([10, 10, (10, 10, 9.4, 9.4), 9.5, 9.5, 9.5], volume=30_000)
    result = play(falling, {D[0]: lambda s: s.buy(weight=1.0, not_before=D[1]), D[1]: lambda s: s.set_stop(9.5)}, symbol=CN)
    assert [row[:3] for row in fills(result)] == [(D[1], "buy", 3000), (D[2], "buy", 3000), (D[3], "sell", 3000), (D[4], "sell", 3000)]
    assert result.record()["orders"][0]["reason"] == "position_closed" and referee.check(result.record(), falling, schedule={"markets": {}}).ok


def test_an_entry_with_exits_of_its_own_or_of_a_number_of_shares_stays_one_purchase():
    data = market([10, 10, 10, 10], volume=30_000)
    for more in ({"weight": 1.0, "stop_pct": 8}, {"quantity": 5000}):
        result = play(data, {D[0]: lambda s: s.buy(not_before=D[1], **more)}, symbol=CN)
        assert bought(result) == [(D[1], 3000, 10.0)] and result.record()["orders"][0]["type"] == "market"


@pytest.mark.parametrize("mode", ["real", "qfq", "hfq", ""])
def test_the_ready_made_method_is_the_same_thing_in_every_price_mode(mode):
    actions = [CorporateAction(D[8], cash=0.3, share_ratio=0.2)] if mode != "" else []
    rows = [10, 10, 10.1, 10.2, 10, 10.3, 10.1, 10.2, 8.3, 8.4, 8.2]
    data = market(rows, volume=20_000, actions=actions)
    own, _ = holding(data, spec=presets.spec("buy_and_hold", {}), mode=mode)
    same, _ = holding(data, mode=mode)
    assert fills(own) == fills(same) and len(bought(own)) > 3 and own.record()["final_value"] == same.record()["final_value"]


def test_the_code_of_a_rule_buys_the_same():
    from tests.backtesting.test_spec_code import compiled
    data = market([10, 10, 10.1, 10.2, 10, 10.3], volume=30_000)
    spec = normalize_spec(dict(SAME_STOCK_SPEC))
    rule, _ = holding(data)
    code = play(data, strategy=compiled(to_python(spec)), capital=100_000, symbol=CN, first_decision="before_start", warmup=1)
    assert fills(code) == fills(rule) and len(bought(rule)) == 4


# ------------------------------------------------------------------ whether it held the stock

def said(run):
    state = measures.holding_state(run.record)
    assert state["usable"] is False
    return state["note"]


def test_a_lot_that_cost_more_than_the_capital_until_late():
    """Moutai with 125,000: the first lot could be paid years after the start, and what followed says nothing about holding."""
    data = market([1500] + [1500 - 5 * at for at in range(1, 40)], volume=3_000_000)
    result, run = holding(data, capital=140_000)
    assert bought(result) == [(D[20], 100, 1400.0)] and result.unfilled[0]["possible_since"] == D[1]
    assert D[1] in said(run) and D[20] in said(run) and "超过了本金" in said(run)


def test_too_little_traded_for_a_single_lot():
    data = market([(10, 10, 10, 10, 900)] * 5 + [(10, 10, 10, 10, 1e6)] * 3)
    result, run = holding(data)
    assert bought(result) == [(D[5], 10_000, 10.0)] and "成交太少" in said(run) and D[1] in said(run)


def test_too_little_traded_to_get_in_within_a_month():
    result, run = holding(market([10] * 60, volume=3_000))
    assert len(bought(result)) == 34 and said(run).startswith("成交太少（每天最多买当天成交量的 10%），20 个交易日后只有 60% 的钱")
    # 24 days with 500 a day are enough: at the close of the 20th nine tenths and more are in the stock.
    result, run = holding(market([10] * 60, volume=5_000))
    assert len(bought(result)) == 20 and measures.holding_state(run.record) == {"usable": True}


def test_money_that_makes_no_further_lot():
    result, run = holding(market([590] * 30), capital=100_000)
    assert bought(result) == [(D[1], 100, 590.0)] and said(run).startswith("一手太贵，本金凑不成整手，20 个交易日后只有 59% 的钱")


def test_a_run_shorter_than_twenty_sessions_is_judged_at_its_end():
    _, run = holding(market([10] * 6, volume=10_000))
    assert "5 个交易日后只有 50% 的钱" in said(run)


def test_the_stock_by_itself_has_its_dividends_and_no_costs():
    data = market([10, 10, 9.5, 10, 12], actions=[CorporateAction(D[2], cash=0.5)])
    _, run = holding(data)
    # 0.50 paid out of 10.00 and put back in at 9.50: 12 / 10 x 10 / 9.5.
    assert run.stock.total == pytest.approx(1.2 * 10 / 9.5 - 1) and run.stock.values[0] == 100_000
    for mode in ("qfq", "hfq", ""):                      # its name says "with dividends" beside every run
        assert holding(data, mode=mode)[1].stock.total == pytest.approx(1.2 * 10 / 9.5 - 1)


# ------------------------------------------------------------------ what a method is compared with

def compared_with(hold, total=0.10):
    base = SimpleNamespace(total=total, record=None)
    return Simulation(hold.record, hold.market, "CNY", make_hold=lambda run: (hold, None)), base


def test_the_stock_by_itself_takes_the_place_of_an_account_that_did_not_hold():
    _, full = holding(market([10, 10, 11, 12]))
    run, _ = compared_with(full)
    assert run.held == {"usable": True} and run.compared == full.total == pytest.approx(0.2)
    _, empty = holding(market([590] * 29 + [708]), capital=100_000)                        # 100 of 169 possible shares: +11.8 % where the stock made 20
    run, _ = compared_with(empty)
    assert run.held["usable"] is False and empty.total == pytest.approx(0.118) and run.compared == pytest.approx(0.2)
    nothing = Simulation(full.record, full.market, "CNY", make_hold=lambda run: (None, "买不进"))
    assert nothing.held == {"usable": False} and nothing.compared == pytest.approx(0.2)


def test_the_years_and_the_rolling_year_are_set_against_the_same_row():
    from backtesting.page_result import page_parts
    rows = [590] * 30 + [590 + at for at in range(300)]
    _, empty = holding(market(rows, dates=days(330)))
    run, _ = compared_with(empty)
    parts = page_parts(run, label="x")
    assert parts["compared_with"] == "stock" and parts["core"]["hold"]["usable"] is False
    grown = 1.0
    for year in parts["yearly"]:
        grown *= 1 + year["hold"]
    assert grown - 1 == pytest.approx(parts["core"]["stock"]["total_return"], abs=1e-5) and grown - 1 == pytest.approx(889 / 590 - 1, abs=1e-5)
    line = [value for value in parts["rolling"]["hold"] if value is not None]
    assert line[-1] == pytest.approx(run.stock.values[-1] / run.stock.values[-253] - 1, abs=1e-5)
    _, full = holding(market([10] * 30 + [10 + at / 100 for at in range(300)], dates=days(330)))
    assert page_parts(compared_with(full)[0], label="x")["compared_with"] == "hold"


def test_the_row_that_counts():
    hold, stock = {"total_return": 0.1, "usable": True}, {"total_return": 0.3}
    assert measures.compared({"hold": hold, "stock": stock}) is hold
    assert measures.compared({"hold": {**hold, "usable": False}, "stock": stock}) is stock
    assert measures.compared({"hold": None, "stock": stock}) is stock and measures.compared({"hold": None}) is None
    assert measures.compared({"hold": {"total_return": 0.1}}) == {"total_return": 0.1}     # a result saved before


# ------------------------------------------------------------------ the second program

def test_the_second_program_misses_every_purchase_that_is_not_there():
    """The fault itself, put into a record: an account that stops after its first day, one that buys too much, one that goes on after a sale."""
    data = market([10, 10, 9.95, 9.9, 9.8, 12], volume=40_000)
    result, _ = holding(data)
    record = result.record()

    def problems(change):
        damaged = copy.deepcopy(record)
        change(damaged)
        for number, fill in enumerate(damaged["fills"], 1):
            fill["no"] = number
        return {problem["code"] for problem in referee.check(damaged, data, schedule={"markets": {}}).problems}

    assert problems(lambda record: None) == set()
    assert "missed_fill" in problems(lambda record: record["fills"].__delitem__(slice(1, 3)))
    assert "quantity" in problems(lambda record: record["fills"][2].update(quantity=1900))
    more = {**record["fills"][2], "date": D[4], "price": 9.8, "basis": 9.8, "quantity": 100}
    assert "dead_order" in problems(lambda record: record["fills"].insert(3, more))
    assert "signal_size" in problems(lambda record: record["orders"][0].update(pct=50.0))


@pytest.mark.parametrize("lot, capital, count", [(500, 1_000_000, 15), (400, 100_000, 1)])
def test_a_hong_kong_fund_that_is_traded_little(lot, capital, count):
    """03110 of the review in small: a million in a fund of which a day sells a tenth of 40,000 shares."""
    data = market([17] * 40, ticker="HKG:03110", volume=40_000, facts=InstrumentFacts(lot=lot, lot_source="exchange", same_day_resale=True))
    result, run = holding(data, capital=capital)
    assert len(bought(result)) >= min(count, 1) and measures.holding_state(run.record)["usable"]
    assert sum(quantity for _, quantity, _ in bought(result)) == capital // (17 * lot) * lot
