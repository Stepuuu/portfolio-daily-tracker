"""The engine against the shared examples (golden/ledger.json): every number of every case, money to the cent and below."""
import pandas as pd
import pytest

from backtesting.broker.simulated import SimulatedBroker
from backtesting.contracts import MarketData
from backtesting.data.feed import DataFeed, SessionBar
from backtesting.engine import BacktestEngine
from backtesting.strategies.base import Order
from tests.backtesting.golden import golden, ledgers, market_data
from tests.backtesting.real_runs import FREE, Script, event, free, play, rates, table

DATA = golden()


def near(value):
    return pytest.approx(value, abs=1.1e-6)


def run_case(case):
    given, ids, plan = case["input"], {}, {}
    for order in given["orders"]:
        def send(strategy, order=order):
            what = {"quantity": order["quantity"], "price": order["level"] or 0.0, "order_type": order["type"]}
            sent = strategy.buy(**what, stop_pct=order["stop_pct"]) if order["side"] == "buy" else strategy.sell(**what)
            ids[sent.order_id] = order["id"]
        before = plan.get(order["decided_on"])
        plan[order["decided_on"]] = (lambda s, before=before, send=send: (before(s), send(s))) if before else send
    fees = {name: DATA["fees"][given["fees"]][name] for name in ("transfer_fee", "stamp_duty")}
    config = free(slippage_pct=given["slippage_pct"], cash_rate=given["cash_rate"], dividend_tax=given["dividend_tax"], rights=given["rights"],
                  reinvest_dividends=given["reinvest_dividends"], fee_schedule=rates(**fees))
    return play(market_data(case), plan, capital=given["capital"], config=config, symbol=given["symbol"]), ids


@pytest.mark.parametrize("case", ledgers(), ids=lambda case: case["id"])
def test_the_account_of_every_example(case):
    result, ids = run_case(case)
    record, expected, symbol = result.record(), case["expected"], case["input"]["symbol"]

    assert [row["date"] for row in record["equity"]] == [row["date"] for row in expected["equity"]] == record["dates"]
    marks = {}
    for row, wanted in zip(record["equity"], expected["equity"]):
        assert row["shares"].get(symbol, 0) == wanted["shares"], row["date"]
        marks[row["date"]] = row["mark"].get(symbol)
        assert marks[row["date"]] is None or marks[row["date"]] == near(wanted["mark"])
        assert [row["cash"], row["receivable"], row["total"]] == [near(wanted[name]) for name in ("cash", "receivable", "total")], row["date"]

    made = [fill for fill in record["fills"] if fill["phase"] != "end"]
    assert [(fill["date"], ids.get(fill["order_id"], fill["order_id"]) if fill["reason"] == "signal" else fill["reason"], fill["side"],
             fill["quantity"]) for fill in made] == \
        [(row["date"], row["order_id"] if row["reason"] == "signal" else row["reason"], row["side"], row["quantity"]) for row in expected["fills"]]
    for fill, wanted in zip(made, expected["fills"]):
        assert [fill["price"], sum(fill["fees"].values()), fill["dividend_tax"]] == [near(wanted[name]) for name in ("price", "fees", "dividend_tax")]
        assert fill["reason"] == wanted["reason"]
        exits = [order for order in record["orders"] if order["attached_to"] == fill["order_id"] and order["type"] == "stop"]
        assert ([order["level"] for order in exits] or [None]) == [near(wanted["stop_level"]) if wanted["stop_level"] else None]

    assert len(record["events"]) == len(expected["events"])
    for row, wanted in zip(record["events"], expected["events"]):
        assert (row["date"], row["ex_date"], row["due"]) == (wanted["date"], wanted["ex_date"], wanted["due"])
        assert [row[name] for name in ("shares_before", "shares_after", "rights_offered", "rights_taken")] == \
            [wanted[name] for name in ("shares_before", "shares_after", "rights_offered", "rights_taken")]
        assert row["price_factor"] == pytest.approx(wanted["price_factor"], abs=1e-9)
        assert [row[name] for name in ("dividend", "fraction_cash", "rights_paid", "value_lost")] == \
            [near(wanted[name]) for name in ("dividend", "fraction_cash", "rights_paid", "value_lost")]
        working = {ids[order["id"]]: change for order in record["orders"] if order["id"] in ids for change in order["changes"]
                   if change["cause"] == "event" and change["date"] == row["date"]}
        for order in wanted["orders"]:
            if order["id"] in working:
                assert working[order["id"]]["quantity"] == order["quantity"]
                assert working[order["id"]]["level"] == (near(order["level"]) if order["level"] else None)
        if wanted["stop_level"]:
            stops = [change["level"] for order in record["orders"] if order["type"] == "stop" for change in order["changes"]
                     if change["date"] == row["date"]]
            assert stops == [near(wanted["stop_level"])]

    closed = [trip for trip in result._broker.ledger.trips if not trip.marked]
    assert len(closed) == len(expected["round_trips"])
    for trip, wanted in zip(closed, expected["round_trips"]):
        assert trip.closed == wanted["closed"]
        assert [float(value) for value in (trip.paid, trip.pnl, trip.dividends, trip.fractions, trip.tax)] == \
            [near(wanted[name]) for name in ("cost", "pnl", "dividends", "fraction_cash", "dividend_tax")]
        assert float(trip.pnl) / float(trip.paid) == pytest.approx(wanted["return"], abs=1e-6)
    # The file lists what never filled; the broker also logs a sale that a halt delayed (filled_late).
    lost = [row for row in record["unfilled"] if row["outcome"] != "filled_late"]
    assert [(ids[row["order_id"]], row["date"], row["reason"]) for row in lost] == \
        [(row["order_id"], row["date"], row["reason"]) for row in expected["unfilled"]]
    assert sum(earned for _, earned in record["interest"]) == near(expected["interest"])


@pytest.mark.parametrize("row", DATA["prices"], ids=lambda row: row["id"])
def test_fill_prices(row):
    limits = row["limit_up"] is not None
    symbol = "600000" if limits else "US:TEST"
    broker = SimulatedBroker(1_000_000, free(slippage_pct=row["slippage_pct"], lot_size=100))
    broker.use_real_prices(symbol)
    if row["side"] == "sell":
        broker.ledger.buy(symbol, "2024-05-31", 100, 10.0, 0.0)
        broker.ledger.marks[symbol] = 10.0
    kind = row["type"]
    broker.submit_order(Order("a", symbol, row["side"], kind, 100, row["level"] or 0.0, timestamp=pd.Timestamp("2024-06-03")))
    # P15 is a sale on an ex-date: the limits come from the reference price 9.00.
    reference = DATA["ex_date_limits"]["reference"] if limits else row["open"]
    bar = SessionBar(symbol, pd.Timestamp("2024-06-04"), row["open"], row["high"], row["low"], row["open"], 1e9, reference, reference, 1.0)
    trades, _ = broker.process_bars({symbol: bar})[symbol]
    assert [trade.price for trade in trades] == ([] if row["price"] is None else [row["price"]])
    if limits:
        assert broker.terms(symbol).limits("2024-06-04", reference, None) == (row["limit_up"], row["limit_down"])


@pytest.mark.parametrize("row", DATA["entry_day"], ids=lambda row: row["id"])
def test_exits_from_the_fill(row):
    symbol = "600000" if row["market"] == "CN" else "US:TEST"
    bars = [100, tuple(row["bar"]), tuple(row["next_bar"] or [row["bar"][3]] * 4)]
    result = play(table(bars), {"2024-06-03": lambda s: s.buy(
        quantity=100, price=row["level"] or 0.0, order_type=row["type"],
        **{name: row[name] for name in ("stop_pct", "target_pct", "trailing_pct")})}, symbol=symbol, config=free())
    bought, *sold = [fill for fill in result.record()["fills"] if fill["phase"] != "end"]
    assert (bought["date"], bought["price"], bought["ambiguous"]) == ("2024-06-04", row["fill"], row["ambiguous"])
    if row["exit_day"] is None:
        assert [fill for fill in sold if fill["date"] == "2024-06-04"] == []
        return
    (exit_,) = sold
    assert (exit_["date"], exit_["price"], exit_["reason"]) == ({"same": "2024-06-04", "next": "2024-06-05"}[row["exit_day"]], row["exit"], row["reason"])


def as_of_feed():
    shown, given = DATA["as_of"], DATA["as_of"]["event"]
    bars = table(list(zip(shown["close"], shown["high"], shown["low"], shown["close"], shown["volume"])))
    engine = BacktestEngine(1000.0, free(), use_cache=False, loader=object())
    ex_date = str(bars.index[given["before_bar"] - 1].date())
    engine.add_data("US:TEST", "", "", adjust="real", df=bars, warmup=0, actions=[event(ex_date, cash=given["cash"], share_ratio=given["share_ratio"])])
    return engine._data_feeds["US:TEST"]


def test_what_is_seen_from_each_day():
    feed = as_of_feed()
    whole = feed.whole_table()
    assert whole["factor"].tolist() == [near(value) for value in DATA["as_of"]["F"]]
    assert whole["share_factor"].tolist() == DATA["as_of"]["S"]
    feed.add_indicator("sma3", whole["close"].rolling(3).mean(), True)
    feed.add_indicator("volume3", whole["volume"].rolling(3).mean(), False, share_like=True)
    feed.add_indicator("change", (whole["close"] / whole["close"].shift(1) - 1) * 100, False)
    feed.add_indicator("highest", whole["close"].shift(1).rolling(2).max(), True)
    for bar in range(1, 6):
        feed.advance()
        seen = DATA["as_of"]["seen_at_bar"].get(str(bar))
        if seen is None:
            continue
        assert [feed.close(n) for n in range(bar)][::-1] == [near(value) for value in seen["close"]]
        assert feed.get_window(9)["close"].tolist() == feed.get_series("close").tolist() == [near(value) for value in seen["close"]]
        assert feed.get_window(9)["volume"].tolist() == [near(value) for value in seen["volume"]]
        assert [feed.volume(n) for n in range(bar)][::-1] == [near(value) for value in seen["volume"]]
        assert feed.indicator("sma3") == feed.helper("sma", 3) == near(seen["sma3"])
        assert (None if feed.indicator("sma3", 1) != feed.indicator("sma3", 1) else feed.indicator("sma3", 1)) == \
            (seen["sma3_offset_1"] if seen["sma3_offset_1"] is None else near(seen["sma3_offset_1"]))
        assert feed.helper("ema", 2) == near(seen["ema2"]) and feed.helper("atr", 2) == near(seen["atr2"])
        assert feed.indicator("change") == pytest.approx(seen["change_pct_1"], abs=1e-4)
        assert feed.indicator("volume3") == near(seen["volume_sma3"]) and feed.indicator("highest") == near(seen["highest_close_2"])
        assert feed.current_bar.close == DATA["as_of"]["close"][bar - 1], "today's price is the traded one, exactly"


def test_the_plan_made_at_the_close_before_the_window():
    case = DATA["base"]
    before, first = case["last_bar_before"], case["first_session"]
    bars = table([(before["close"],) * 4, (first["open"], first["close"], first["open"], first["close"])], dates=[before["date"], first["date"]])
    sent = []
    result = play(bars, {before["date"]: lambda s: sent.append(s.buy(pct_cash=1.0, not_before=first["date"]))}, capital=case["capital"],
                  start=first["date"], symbol="600000", first_decision="before_start")
    record = result.record()
    assert record["base_date"] == case["base_date"] and record["dates"] == [first["date"]] and record["warmup_rows"] == 1
    assert record["orders"][0]["quantity"] == case["planned_shares"]
    assert [[row["date"], row["total"]] for row in record["equity"]] == case["equity"]
    assert record["equity"][-1]["shares"] == {"600000": case["shares"]} and record["equity"][-1]["cash"] == case["cash"]
    assert [row[1] for row in result._broker.equity_curve][0] == case["capital"]


def test_the_case_of_a_market_given_or_made_of_its_bars_is_the_same():
    assert isinstance(market_data(ledgers()[0]), MarketData) and isinstance(as_of_feed(), DataFeed) and FREE.version and Script
