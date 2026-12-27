"""Real mode, sentence by sentence: what happens in which order within a session, and to orders over halts and ex-dates. Every number is worked out by
hand. The shared examples (test_real_golden.py) cover the arithmetic of single events."""
import pytest

from backtesting.contracts import InstrumentFacts, StrategyError
from backtesting.engine import BacktestEngine
from tests.backtesting.real_runs import Script, days, event, fills, free, play, rates, table, totals

D = days(40)                      # 2024-06-03 is a Monday
CN = "600000"


def rows(result, name):
    return [row[name] for row in result.record()["equity"]]


# ------------------------------------------------------------------ #
#  0. Before the open
# ------------------------------------------------------------------ #

def test_interest_is_earned_by_calendar_days_on_the_cash_of_the_close_before():
    # 36.5 % a year is 0.1 % a day. Friday 06-07 to Monday 06-10 are three days. Bought at Tuesday's open: Tuesday still earns on all the cash.
    result = play(table([10] * 8), {D[4]: lambda s: s.buy(quantity=5000)}, capital=100_000, config=free(cash_rate=0.365))
    interest = dict(result.record()["interest"])
    assert interest[D[1]] == pytest.approx(100.0) and D[0] not in interest
    cash = rows(result, "cash")
    assert interest[D[5]] == pytest.approx(cash[4] * 0.003) and cash[5] == pytest.approx(cash[4] * 1.003 - 50_000)
    assert interest[D[6]] == pytest.approx(cash[5] * 0.001)
    assert result.record()["final_value"] == pytest.approx(100_000 + sum(interest.values()))


def test_an_event_counts_the_shares_held_at_the_close_before():
    # Bought at the open of the ex-date: no dividend. Sold at the open of the ex-date: the dividend is still one's own.
    late = play(table([10, 9, 9, 9]), {D[0]: lambda s: s.buy(quantity=100)}, actions=[event(D[1], cash=1.0)])
    assert late.record()["events"][0]["shares_before"] == 0 and totals(late)[-1] == 100_000
    early = play(table([10, 10, 9, 9]), {D[0]: lambda s: s.buy(quantity=100), D[1]: lambda s: s.sell()}, actions=[event(D[2], cash=1.0)])
    assert early.record()["events"][0]["dividend"] == 100.0 and fills(early)[-1] == (D[2], "sell", 100, 9.0, "signal")
    assert totals(early)[-1] == 100_000


def test_events_of_a_halt_are_booked_on_their_day_and_change_neither_the_value_nor_the_count_twice():
    # 10 for 10 on Wednesday, 1.00 in cash on Thursday, no bar until Friday: 20 -> 10 -> 9.
    bars = table([20, 20, 9.5], dates=[D[0], D[1], D[4]])
    result = play(bars, {D[0]: lambda s: s.buy(quantity=100)}, sessions=D[:5], symbol=CN, actions=[event(D[2], share_ratio=1.0), event(D[3], cash=1.0)])
    record = result.record()
    assert [row["date"] for row in record["events"]] == [D[2], D[3]]
    assert [row["shares"].get(CN, 0) for row in record["equity"]] == [0, 100, 200, 200, 200]
    assert [row["mark"].get(CN) for row in record["equity"]] == [None, 20, 10, 9, 9.5]
    assert totals(result) == [100_000] * 4 + [100_100]


def test_an_ex_date_on_a_closed_day_is_booked_at_the_next_session():
    result = play(table([10] * 5 + [9] * 2), {D[0]: lambda s: s.buy(quantity=100)}, actions=[event("2024-06-08", cash=1.0)])      # a Saturday
    row, = result.record()["events"]
    assert (row["ex_date"], row["date"]) == ("2024-06-08", D[5]) and totals(result) == [100_000] * 7


def test_every_level_moves_with_the_price_and_quantities_with_the_shares():
    # Bought at 100, the high of the day 110. 1 : 1 split: levels halve; the level of the trailing line is 99 -> 49.5.
    bars = table([100, (100, 110, 100, 108), (54, 55, 53.9, 54.5), (54, 54, 49.4, 50)])
    plan = {D[0]: lambda s: s.buy(quantity=100, trailing_pct=10, stop_pct=20, target_pct=30),
            D[1]: lambda s: (s.buy(quantity=7, price=60.0, order_type="limit"), s.set_target(150.0, quantity=40))}
    result = play(bars, plan, actions=[event(D[2], share_ratio=1.0)])
    orders = {order["type"] if order["side"] == "sell" else order["type"] + " buy": order for order in result.record()["orders"]}
    assert [(change["date"], change["level"], change["cause"]) for change in orders["trailing"]["changes"]] == [
        (D[1], pytest.approx(99.0), "trail"), (D[2], pytest.approx(49.5), "event")]
    assert [change["level"] for change in orders["stop"]["changes"]][0] == 40.0
    assert orders["target"]["changes"][0] == {"date": D[2], "quantity": 80, "level": 75.0, "cause": "event"}
    assert orders["limit buy"]["changes"] == [{"date": D[2], "quantity": 14, "level": 30.0, "cause": "event"}]
    assert fills(result)[-1] == (D[3], "sell", 200, 49.5, "trailing")


def test_rights_are_paid_before_the_orders_of_that_morning():
    # 100 shares at 10, 300 left in cash. 3 rights shares per 10 at 5.00 cost 150, so the buy of 100 at 1.80 no longer fits.
    bars = table([10, 10, 8.85, 8.85])
    result = play(bars, {D[0]: lambda s: s.buy(quantity=100), D[1]: lambda s: s.buy(quantity=30)}, capital=1300, symbol="US:TEST",
                  actions=[event(D[2], rights_ratio=0.3, rights_price=5.0)])
    row, = result.record()["events"]
    assert (row["rights_offered"], row["rights_taken"], row["rights_paid"], row["shares_after"]) == (30, 30, 150.0, 130)
    assert [fill[:4] for fill in fills(result)] == [(D[1], "buy", 100, 10.0), (D[2], "buy", 16, 8.85)]        # 150 / 8.85
    assert rows(result, "cash")[-1] == pytest.approx(300 - 150 - 16 * 8.85)


def test_rights_that_are_not_taken_say_what_was_lost():
    result = play(table([10, 10, 9, 9]), {D[0]: lambda s: s.buy(quantity=100)}, config=free(rights="skip"),
                  actions=[event(D[2], rights_ratio=0.5, rights_price=7.0)])
    row, = result.record()["events"]                                   # (10 + 0.5 x 7) / 1.5 = 9.00; 50 shares x 2.00
    assert (row["rights_taken"], row["value_lost"]) == (0, 100.0)
    warning, = [item for item in result.caveats if item["code"] == "rights_not_taken"]
    assert warning["level"] == "warning" and "100.00" in str(warning["text"]) and D[2] in str(warning["text"])


# ------------------------------------------------------------------ #
#  2. Matching
# ------------------------------------------------------------------ #

def test_at_the_open_every_sale_comes_before_every_purchase():
    # Sent in the wrong order: the purchase first. It is paid with what the sale brings at the same open.
    plan = {D[0]: lambda s: s.buy(pct_cash=1.0), D[2]: lambda s: (s.buy(quantity=9), s.sell(quantity=9))}
    result = play(table([10, 10, 10, 10, 10]), plan, capital=100)
    assert [fill[1:3] for fill in fills(result)] == [("buy", 10), ("sell", 9), ("buy", 9)]
    same = play(table([10, 10, 10, (12, 12, 12, 12), 12]), {D[0]: lambda s: s.buy(pct_cash=1.0), D[2]: lambda s: (
        s.buy(quantity=8), s.set_target(11.0))}, capital=100)
    assert [(fill[1], fill[3], fill[4]) for fill in fills(same)] == [("buy", 10.0, "signal"), ("sell", 12.0, "target"), ("buy", 12.0, "signal")]


def test_a_sale_inside_the_bar_does_not_pay_for_a_purchase_at_its_open():
    plan = {D[0]: lambda s: s.buy(pct_cash=1.0), D[2]: lambda s: (s.set_target(11.0), s.buy(quantity=5))}
    result = play(table([10, 10, 10, (10, 11.5, 10, 11), 11]), plan, capital=100)
    assert [fill[1:4] for fill in fills(result)] == [("buy", 10, 10.0), ("sell", 10, 11.0)]
    assert [(row["reason"], row["outcome"]) for row in result.record()["unfilled"]] == [("insufficient_cash", "expired")]


def test_a_dividend_can_be_spent_on_the_day_after_it_was_paid():
    # Paid on Thursday: owed since Wednesday, cash at Thursday's close, so it buys on Friday and not at Thursday's open.
    plan = {D[0]: lambda s: s.buy(quantity=10), D[2]: lambda s: s.buy(quantity=1), D[3]: lambda s: s.buy(quantity=1)}
    result = play(table([10, 10, 5, 5, 5, 5]), plan, capital=100, actions=[event(D[2], cash=5.0, pay_date=D[3])])
    assert rows(result, "receivable") == [0, 0, 50, 0, 0, 0] and rows(result, "cash") == [100, 0, 0, 50, 45, 45]
    assert [fill[0] for fill in fills(result)] == [D[1], D[4]] and totals(result) == [100] * 6


def test_a_limit_price_is_never_passed_and_a_board_without_sellers_fills_nothing():
    # 10.00 -> limit 11.00. Tuesday opens at the limit and never leaves it; Wednesday (from 11.00: 12.10) opens at 12.09, slippage would ask 12.2109.
    bars = table([10, (11, 11, 11, 11), (12.09, 12.10, 11.5, 12)])
    result = play(bars, {D[0]: lambda s: s.buy(quantity=100, not_before=D[1])}, symbol=CN, config=free(slippage_pct=0.01))
    assert fills(result) == [(D[2], "buy", 100, 12.10, "signal")]
    row, = result.record()["unfilled"]
    assert (row["reason"], row["outcome"], row["filled_date"]) == ("limit_up", "filled_late", D[2])


def test_the_limits_of_an_ex_date_start_from_the_reference_price():
    # 10.00 less 1.00: the limits are 9.90 and 8.10. At 8.10 all day nobody buys; from 10.00 it would be an ordinary day.
    result = play(table([10, 10, (8.1, 8.1, 8.1, 8.1), 8.2]), {D[0]: lambda s: s.buy(quantity=100), D[1]: lambda s: s.sell()}, symbol=CN,
                  actions=[event(D[2], cash=1.0)])
    assert fills(result)[-1] == (D[3], "sell", 100, 8.2, "signal")
    assert [row["reason"] for row in result.record()["unfilled"]] == ["limit_down"]


# ------------------------------------------------------------------ #
#  Protection from the fill
# ------------------------------------------------------------------ #

def test_in_a_t_plus_one_market_protection_begins_with_the_next_session():
    # The day of the purchase touches the stop (92) and that is not remembered: nothing sells at the next open, 97; the day after next does.
    bars = table([100, (100, 100, 91, 96), (97, 98, 95, 97), (96, 96, 91.5, 92)])
    result = play(bars, {D[0]: lambda s: s.buy(quantity=100, stop_pct=8)}, symbol=CN)
    assert fills(result) == [(D[1], "buy", 100, 100.0, "signal"), (D[3], "sell", 100, 92.0, "stop")]


def test_a_fund_that_can_be_sold_on_the_same_day_is_protected_on_it():
    bars = table([10, (10, 10, 9.1, 9.6), 9.6])
    result = play(bars, {D[0]: lambda s: s.buy(quantity=100, stop_pct=8)}, symbol="518880", facts=InstrumentFacts(same_day_resale=True))
    assert fills(result)[1] == (D[1], "sell", 100, 9.2, "stop")


def test_the_latest_purchase_protects_the_whole_position():
    # Two purchases of one morning, in a T+1 market: the exits of the second one are left.
    plan = {D[0]: lambda s: (s.buy(quantity=100, stop_pct=5), s.buy(quantity=100, stop_pct=20))}
    result = play(table([100, 100, (99, 99, 94, 94), (85, 85, 79, 80), 80]), plan, symbol=CN, config=free(enforce_price_limits=False))
    assert fills(result)[-1] == (D[3], "sell", 200, 80.0, "stop")
    assert [(order["pct"], order["status"], order["reason"]) for order in result.record()["orders"] if order["type"] == "stop"] == [
        (5.0, "cancelled", "replaced"), (20.0, "filled", None)]


def test_a_stop_that_cannot_sell_everything_goes_on_at_the_next_opens():
    # 10 % of 1,000 shares can be sold on Wednesday, the rest at Thursday's open. The trailing line of the same purchase ends with it.
    bars = table([100, 100, (99, 99, 90, 91, 1_000), (89, 90, 88, 89), 89])
    result = play(bars, {D[0]: lambda s: s.buy(quantity=300, stop_pct=8, trailing_pct=9)})
    assert fills(result)[1:] == [(D[2], "sell", 100, 92.0, "stop"), (D[3], "sell", 200, 89.0, "stop")]
    status = {order["id"]: (order["status"], order["reason"]) for order in result.record()["orders"]}
    assert status == {"o00001": ("filled", None), "o00001-stop": ("partial", "volume_cap"), "o00001-trailing": ("cancelled", "replaced"),
                      "o00001-stop-rest": ("filled", None)}


def test_of_two_lines_the_price_meets_the_higher_first():
    result = play(table([100, 100, (99, 99, 80, 81), 81]), {D[0]: lambda s: s.buy(quantity=100, stop_pct=8, trailing_pct=5)})
    assert fills(result)[-1] == (D[2], "sell", 100, 95.0, "trailing")


# ------------------------------------------------------------------ #
#  3. to 6. Value, callbacks, equity, on_bar
# ------------------------------------------------------------------ #

def test_callbacks_come_after_the_close_events_first():
    plan = {D[0]: lambda s: s.buy(quantity=100), D[1]: lambda s: s.sell()}
    result = play(table([10, 10, 9, 9]), plan, actions=[event(D[2], cash=1.0)])
    assert [item[0] for item in result._strategy.seen] == ["bar", "order", "order", "trade", "bar", "order", "event", "order", "trade", "bar", "bar"]
    assert ("event", D[2], pytest.approx(0.9)) in result._strategy.seen


def test_an_order_sent_from_an_event_works_from_the_next_session():
    class SellsOnEvents(Script):
        def on_corporate_action(self, event_, price_factor):
            assert self.get_position().quantity == 200 and event_.shares_after == 200 and self.data.close() == 5.2
            with pytest.raises(StrategyError):
                event_.shares_after = 1
            self.close_position()

    result = play(table([10, 10, (5.1, 5.3, 5, 5.2), 5.4]), {D[0]: lambda s: s.buy(quantity=100)}, strategy=SellsOnEvents,
                  actions=[event(D[2], share_ratio=1.0)])
    assert fills(result)[-1] == (D[3], "sell", 200, 5.4, "signal")


def test_halted_sessions_have_a_row_and_no_on_bar():
    bars = table([10, 10, 11], dates=[D[0], D[1], D[4]])
    result = play(bars, {D[0]: lambda s: s.buy(quantity=100)}, sessions=D[:5])
    assert [row["date"] for row in result.record()["equity"]] == D[:5] == result.record()["dates"]
    assert [item[1] for item in result._strategy.seen if item[0] == "bar"] == [D[0], D[1], D[4]]
    assert result.record()["stale"] == [{"symbol": "US:TEST", "days": 2, "first": D[2], "last": D[3]}]


# ------------------------------------------------------------------ #
#  Halts, sales that wait, dated entries
# ------------------------------------------------------------------ #

@pytest.mark.parametrize("mode", ["real", "qfq"])
def test_a_purchase_dies_on_the_first_halted_session(mode):
    bars = table([10, 10, 10], dates=[D[0], D[4], D[5]])
    result = play(bars, {D[0]: lambda s: s.buy(quantity=100)}, sessions=D[:6], mode=mode, actions=() if mode == "real" else [event(D[5], cash=0.0)])
    assert fills(result) == []
    row, = result.record()["unfilled"]
    assert (row["reason"], row["outcome"], row["halted_sessions"]) == ("suspended", "expired", 3)


@pytest.mark.parametrize("mode", ["real", "qfq"])
def test_a_sale_waits_through_a_long_halt(mode):
    # 25 halted sessions, more than the 20 bars a sale keeps trying: they do not count.
    bars = table([10, 10, 9, 9], dates=[D[0], D[1], D[27], D[28]])
    result = play(bars, {D[0]: lambda s: s.buy(quantity=100), D[1]: lambda s: s.sell()}, sessions=D[:29], symbol="US:TEST", mode=mode,
                  actions=[event(D[28], cash=0.0)])
    assert fills(result)[-1] == (D[27], "sell", 100, 9.0, "signal")
    row, = result.record()["unfilled"]
    assert (row["outcome"], row["halted_sessions"], row["bars_waited"]) == ("filled_late", 25, 0)


def test_a_dated_entry_waits_for_a_day_on_which_it_can_buy_and_is_sized_the_close_before():
    # The date is a halted day; the first bar after it is a one-price limit-up; the next open buys, sized with that day's close: 100,000 / 11.
    bars = table([10, 10, (11, 11, 11, 11), (11.2, 11.5, 11, 11.3), 11.3], dates=[D[0], D[1], D[4], D[5], D[6]])
    result = play(bars, {D[0]: lambda s: s.buy(pct_cash=1.0, not_before=D[2])}, sessions=D[:7], symbol=CN)
    order, = result.record()["orders"]
    assert order["quantity"] == 10_000 and order["not_before"] == D[2] and order["status"] == "partial"
    assert order["changes"] == [{"date": D[4], "quantity": 9000, "level": None, "cause": "size"}]
    assert fills(result) == [(D[5], "buy", 8900, 11.2, "signal")]                    # 9,000 x 11.20 is more than there is
    row, = result.record()["unfilled"]
    assert row["reasons"] == ["suspended", "limit_up"] and row["outcome"] == "filled_late"


def test_a_dated_entry_smaller_than_a_lot_goes_on_waiting():
    result = play(table([10, 10, 10, 9, 9]), {D[0]: lambda s: s.buy(pct_cash=1.0, not_before=D[1])}, capital=950, symbol=CN)
    order, = result.record()["orders"]
    assert order["changes"] == [{"date": D[0], "quantity": 0, "level": None, "cause": "size"}, {"date": D[3], "quantity": 100, "level": None, "cause": "size"}]
    assert fills(result) == [(D[4], "buy", 100, 9.0, "signal")]
    assert [(row["reason"], row["outcome"]) for row in result.record()["unfilled"]] == [("lot_unaffordable", "filled_late")]


def test_a_day_on_which_only_the_other_market_is_open_is_neither_a_session_nor_a_halt():
    """A Hong Kong or US stock over a mainland holiday: its purchase waits for its own next session."""
    engine = BacktestEngine(100_000, free(), use_cache=False, loader=object())
    engine.add_data("US:TEST", "", "", adjust="real", df=table([10] * 6), warmup=0)
    away = table([5, 5, 5, 5], dates=[D[0], D[1], D[4], D[5]])                           # 06-05 and 06-06 are holidays there
    engine.add_data(CN, "", "", adjust="real", df=away, warmup=0, is_primary=False, sessions=[D[0], D[1], D[4], D[5]])
    engine.add_strategy(Script, plan={D[1]: lambda s: s.buy(CN, quantity=100)})
    result = engine.run()
    assert fills(result) == [(D[4], "buy", 100, 5.0, "signal")] and result.record()["unfilled"] == []


# ------------------------------------------------------------------ #
#  Dividend tax and reinvested dividends
# ------------------------------------------------------------------ #

LONG = days(320, "2024-01-02")


@pytest.mark.parametrize("sold, tax", [(20, 20.0), (23, 20.0), (24, 10.0), (200, 10.0), (263, 10.0), (264, 0.0)])
def test_the_tax_of_a_dividend_follows_the_calendar(sold, tax):
    # Bought on 2024-01-03 (bar 1): up to 02-03 a fifth (bar 23 is 02-02), up to 2025-01-03 (bar 263) a tenth, nothing after. 100 shares x 1.00.
    bars = table([10] * 2 + [9] * 318, dates=LONG)
    sale = LONG[sold]
    result = play(bars, {LONG[0]: lambda s: s.buy(quantity=100), LONG[sold - 1]: lambda s: s.sell()}, symbol=CN, config=free(dividend_tax="rule"),
                  actions=[event(LONG[2], cash=1.0)])
    fill = [row for row in result.record()["fills"] if row["side"] == "sell"][0]
    assert (fill["date"], fill["dividend_tax"]) == (sale, tax)


def test_the_end_valuation_pays_the_tax_and_funds_pay_none():
    for symbol, tax in ((CN, 20.0), ("510300", 0.0)):
        result = play(table([10, 10, 9, 9]), {D[0]: lambda s: s.buy(quantity=100)}, symbol=symbol, config=free(dividend_tax="rule"), actions=[event(D[2], cash=1.0)])
        assert result.record()["fills"][-1]["dividend_tax"] == tax and result.record()["final_value"] == 100_000 - tax
        assert totals(result)[-1] == 100_000, "the last row is before the end valuation"


def test_five_percent_for_long_holdings_between_2013_and_2015():
    old = days(300, "2013-06-03")
    result = play(table([10] * 2 + [9] * 298, dates=old), {old[0]: lambda s: s.buy(quantity=1000)}, symbol=CN, config=free(dividend_tax="rule"),
                  actions=[event(old[2], cash=1.0)])
    assert result.record()["fills"][-1]["dividend_tax"] == 50.0


def test_elsewhere_a_flat_share_of_the_dividend_never_arrives():
    result = play(table([10, 10, 9, 9]), {D[0]: lambda s: s.buy(quantity=100), D[2]: lambda s: s.sell(quantity=40)}, symbol="US:TEST",
                  config=free(dividend_tax="rule", dividend_tax_rate=0.1), actions=[event(D[2], cash=1.0, pay_date=D[3])])
    record = result.record()
    assert record["events"][0]["dividend"] == 100.0 and [row["dividend_tax"] for row in record["fills"]] == [0.0, 0.0, 0.0]
    assert rows(result, "receivable") == [0, 0, 90, 0] and totals(result) == [100_000, 100_000, 99_990, 99_990]
    trip, = result._broker.ledger.trips
    assert (float(trip.dividends), float(trip.tax), float(trip.pnl)) == (100.0, 10.0, -10.0)


def test_dividends_are_reinvested_in_whole_lots_and_the_rest_is_carried():
    # 1,000 shares x 0.95 = 950 on Wednesday: one lot of 9.00 at Thursday's open, 50 are left; with 1,100 x 0.80 = 880 more, 930 buy one lot of 8.
    result = play(table([10, 10, 9, 9, 8, 8]), {D[0]: lambda s: s.buy(quantity=1000, stop_pct=50)}, capital=10_000, symbol=CN,
                  config=free(reinvest_dividends=True), actions=[event(D[2], cash=0.95), event(D[4], cash=0.8)])
    assert fills(result)[1:] == [(D[3], "buy", 100, 9.0, "reinvest"), (D[5], "buy", 100, 8.0, "reinvest")]
    assert rows(result, "cash")[-1] == pytest.approx(950 - 900 + 880 - 800)
    orders = result.record()["orders"]
    assert [(order["type"], order["quantity"], order["decided_on"]) for order in orders if order["type"] == "reinvest"] == [
        ("reinvest", None, D[2]), ("reinvest", None, D[4])]
    assert len([order for order in orders if order["type"] == "stop"]) == 1, "it does not move the stop"
    assert result.record()["unfilled"] == []


def test_nothing_is_reinvested_after_the_position_was_sold():
    result = play(table([10, 10, 9, 9, 9]), {D[0]: lambda s: s.buy(quantity=1000), D[1]: lambda s: s.sell()}, config=free(reinvest_dividends=True),
                  actions=[event(D[2], cash=1.0, pay_date=D[3])])
    assert [fill[1] for fill in fills(result)] == ["buy", "sell"] and totals(result)[-1] == 100_000


def test_fees_and_tax_are_part_of_the_profit_of_a_trade():
    # Bought 1,000 at 10 (fee 1), 0.5 dividend taxed a fifth, sold at 10.2 (fee 1.02 + 5.10 stamp duty).
    result = play(table([10, 10, 10, 10.2]), {D[0]: lambda s: s.buy(quantity=1000), D[2]: lambda s: s.sell()}, symbol=CN,
                  config=free(dividend_tax="rule", fee_schedule=rates(0.0001, 0.0005)), actions=[event(D[2], cash=0.5)])
    trip, = result._broker.ledger.trips
    assert float(trip.paid) == 10_001.0 and float(trip.pnl) == pytest.approx(10_200 - 6.12 + 500 - 100 - 10_001)
    assert result.record()["final_value"] == pytest.approx(100_000 + float(trip.pnl))


def test_a_new_position_does_not_take_over_the_dividend_of_the_old_one():
    # Sold and bought again at the open on which the dividend would be reinvested.
    plan = {D[0]: lambda s: s.buy(quantity=1000), D[2]: lambda s: (s.close_position(), s.buy(quantity=100))}
    result = play(table([10, 10, 9, 9, 9]), plan, config=free(reinvest_dividends=True), actions=[event(D[2], cash=1.0)])
    assert [fill[1:3] for fill in fills(result)] == [("buy", 1000), ("sell", 1000), ("buy", 100)]
    order, = [row for row in result.record()["orders"] if row["type"] == "reinvest"]
    assert (order["status"], order["reason"]) == ("cancelled", "position_closed")


# ------------------------------------------------------------------ #
#  Several sales with a limit
# ------------------------------------------------------------------ #

@pytest.mark.parametrize("mode", ["real", "qfq"])
@pytest.mark.parametrize("levels", [(11.5, 11.0), (11.0, 11.5)], ids=["older higher", "older lower"])
def test_a_sale_that_still_waits_ends_with_the_position_and_sells_nothing_of_the_next(mode, levels):
    """self.sell(limit=...) at another price every evening. 601088 on adjusted prices: the sale of 11-15 was passed over when that of 11-16 sold everything, and
    sold what was bought afterwards. The result was called unusable, and was 10 % too good."""
    bars = table([10, 10, (10, 10.2, 9.9, 10), (10, 11.2, 9.9, 10), 10, 10, (10, 12, 9.9, 10), 10])
    plan = {D[0]: lambda s: s.buy(quantity=1000), D[1]: lambda s: s.sell(price=levels[0], order_type="limit"), D[2]: lambda s: s.sell(price=levels[1], order_type="limit"),
            D[4]: lambda s: s.buy(quantity=1000)}
    result = play(bars, plan, mode=mode, actions=() if mode == "real" else [event(D[7], cash=0.0)])
    assert [fill[:4] for fill in fills(result)] == [(D[1], "buy", 1000, 10.0), (D[3], "sell", 1000, 11.0), (D[5], "buy", 1000, 10.0)]
    waiting = next(row for row in result.record()["orders"] if row["level"] == 11.5)
    assert (waiting["status"], waiting["reason"]) == ("cancelled", "position_closed")


@pytest.mark.parametrize("mode", ["real", "qfq"])
def test_the_price_passes_the_lower_of_two_sales_and_the_higher_of_two_purchases_first(mode):
    bars = table([10, 10, (10, 11.2, 8.8, 10), 10])
    plan = {D[0]: lambda s: s.buy(quantity=1000), D[1]: lambda s: (s.sell(quantity=600, price=11.0, order_type="limit"),
                                                                          s.sell(quantity=400, price=10.5, order_type="limit"))}
    result = play(bars, plan, mode=mode, actions=() if mode == "real" else [event(D[3], cash=0.0)])
    assert [fill[2:4] for fill in fills(result) if fill[1] == "sell"] == [(400, 10.5), (600, 11.0)]
    plan = {D[1]: lambda s: (s.buy(quantity=9000, price=9.0, order_type="limit"), s.buy(quantity=9000, price=9.5, order_type="limit"))}
    result = play(bars, plan, mode=mode, actions=() if mode == "real" else [event(D[3], cash=0.0)])
    assert [fill[2:4] for fill in fills(result) if fill[1] == "buy"] == [(9000, 9.5), (1611, 9.0)], "the money goes to the one the price passes first"


@pytest.mark.parametrize("mode", ["real", "qfq"])
def test_selling_everything_withdraws_the_sales_that_wait_for_a_limit(mode):
    """KO, 2024 and 2025: a sale with a limit waited, and close() did nothing on 124 of 137 evenings. +15.9 % was shown in place of +1.1 %."""
    plan = {D[0]: lambda s: s.buy(quantity=1000), D[1]: lambda s: s.sell(price=12.0, order_type="limit"), D[2]: lambda s: s.close_position()}
    result = play(table([10, 10, 10, 9, 13]), plan, mode=mode, actions=() if mode == "real" else [event(D[4], cash=0.0)])
    assert [fill[:4] for fill in fills(result)] == [(D[1], "buy", 1000, 10.0), (D[3], "sell", 1000, 9.0)]
    waiting = next(row for row in result.record()["orders"] if row["type"] == "limit")
    assert (waiting["status"], waiting["reason"]) == ("cancelled", "cancelled")


def test_selling_everything_again_sends_no_second_order():
    # Locked at the lower limit on the third day: the sale of the evening before goes on.
    rows_ = [10, 10, (9, 9, 9, 9), (8.6, 8.8, 8.5, 8.6), 8.6]
    plan = {D[0]: lambda s: s.buy(quantity=1000), D[1]: lambda s: s.close_position(), D[2]: lambda s: s.close_position()}
    result = play(table(rows_), plan, symbol="SHA:600000")
    assert [fill[:4] for fill in fills(result)] == [(D[1], "buy", 1000, 10.0), (D[3], "sell", 1000, 8.6)]
    assert len([row for row in result.record()["orders"] if row["side"] == "sell"]) == 1


@pytest.mark.parametrize("mode", ["real", "qfq", "hfq", ""])
def test_a_stop_of_the_code_protects_what_is_bought_again_inside_the_same_bar(mode):
    """KO, 2020-03-23: sold at the open, bought at 37.99 inside the bar, and the low was below the stop. On adjusted prices the stop was passed over, and the
    referee called every such run unusable."""
    plan = {D[0]: lambda s: s.buy(quantity=1000), D[1]: lambda s: (s.set_stop(9.0), s.sell(quantity=1000), s.buy(quantity=1000, price=9.5, order_type="limit"))}
    result = play(table([10, 10, (10, 10, 8.9, 9.2), 9.2]), plan, mode=mode, actions=() if mode == "real" else [event(D[3], cash=0.0)])
    assert [fill[:4] for fill in fills(result)][1:] == [(D[2], "sell", 1000, 10.0), (D[2], "buy", 1000, 9.5), (D[2], "sell", 1000, 9.0)]


@pytest.mark.parametrize("mode", ["real", "qfq", "hfq", ""])
def test_a_sale_at_a_level_like_the_open_ends_before_the_purchase_at_that_open(mode):
    plan = {D[0]: lambda s: s.buy(quantity=1000), D[1]: lambda s: s.sell(price=10.5, order_type="limit"), D[2]: lambda s: (s.sell(quantity=1000), s.buy(quantity=1000))}
    result = play(table([10, 10, (10, 10.2, 9.9, 10.1), (10.5, 10.5, 10.3, 10.4), (10.4, 10.8, 10.3, 10.6)]), plan, mode=mode,
                  actions=() if mode == "real" else [event(D[4], cash=0.0)])
    assert [fill[:4] for fill in fills(result)][1:] == [(D[3], "sell", 1000, 10.5), (D[3], "buy", 1000, 10.5)]
