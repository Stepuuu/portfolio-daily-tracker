"""The sums the pages contract promises of every finished run: ``addsUp`` of frontend/tests/backtest3Contract.test.mjs for the service's own
results. ``adds_up(result)`` takes a RunResult3 (GET /runs/{id}?view=page) and raises AssertionError with the first sum that does not hold.

Where the test of the pages knows that its invented market has fees and a comparison with holding, this one does not: fees may be 0 (US), and
holding may be impossible (one lot costs more than the capital)."""
import math

ARRAYS = ("open", "high", "low", "close", "volume", "factor", "share_factor", "equity", "hold", "drawdown", "hold_drawdown", "position")


def near(one, other, within, what):
    assert one is not None and other is not None and abs(one - other) <= within, f"{what}: {one} and {other}"


def known(values):
    return [value for value in values if value is not None]


def adds_up(run, name="run"):
    series, trades, costs, core, events = (run[key] for key in ("series", "trades", "costs", "core", "events"))
    dates, window, capital = series["dates"], series["window"], series["capital"]
    base = max(0, window - 1)
    cents = 0.0201 if run["price_mode"] == "real" else 0.02 + 0.006 * len(trades)     # adjusted prices are no whole cents
    for key in ARRAYS:
        assert len(series[key]) == len(dates), f"{name}: {key}"
    for key in ("same_exposure", "index"):
        assert series[key] is None or len(series[key]) == len(dates), f"{name}: {key}"
    assert all(len(line["values"]) == len(dates) for line in series["indicators"]) and len(series["indicators"]) <= 8, name
    assert dates == sorted(set(dates)), f"{name}: days in order, each once"
    for at, day in enumerate(dates):
        opened, high, low, close = (series[key][at] for key in ("open", "high", "low", "close"))
        if close is None:
            assert (opened, high, low) == (None, None, None), f"{name} {day}: a halt has no prices"
        else:
            assert low <= min(opened, close) and high >= max(opened, close), f"{name} {day}: {(opened, high, low, close)}"
    for key in ("equity", "hold", "same_exposure"):
        if not series[key] or key != "equity" and not known(series[key]):
            continue
        assert not known(series[key][:base]), f"{name}: {key} before the base"
        if window:
            near(series[key][base], capital, 0.005, f"{name}: {key} at the base")
    assert (series["factor"][0], series["share_factor"][0]) == (1, 1), name
    growth, shares = series["factor"][base], series["share_factor"][base]
    listed = {}
    for event in events:
        listed.setdefault(event["date"], []).append(event)
        assert event["date"] in dates, f"{name}: the event of {event['date']} is on a day of the period"
    for at in range(base, len(dates)):
        for event in listed.get(dates[at], []) if at > base else []:
            growth, shares = growth / event["price_factor"], shares * (1 + event["share_ratio"])
        near(series["factor"][at], growth, 2e-7 * growth, f"{name} {dates[at]}: factor")
        near(series["share_factor"][at], shares, 2e-7 * shares, f"{name} {dates[at]}: share factor")
    top = capital
    for at, day in enumerate(dates):
        value = series["equity"][at]
        if value is None:
            continue
        top = max(top, value)
        near(series["drawdown"][at], value / top - 1, 2e-6, f"{name} {day}: drawdown")
        assert 0 <= series["position"][at] <= 1.000001, f"{name} {day}: position"

    running = 0.0
    for at, trade in enumerate(trades):
        label = f"{name}, trade {trade['no']}"
        assert trade["no"] == at + 1, label
        near(trade["return"], trade["pnl"] / trade["cost"], 1e-6 + 0.01 / trade["cost"], f"{label}: return")
        assert trade["open"] == (trade["sell_date"] is None), label
        assert not trade["signal_date"] or trade["signal_date"] < trade["buy_date"], f"{label}: decided before it was bought"
        assert trade["buy_date"] in dates and (trade["open"] or trade["sell_date"] in dates), f"{label}: on days of the period"
        if at:
            assert trades[at - 1]["sell_date"] <= trade["buy_date"], f"{label}: after the one before"
        assert trade["mae"] is None or trade["mae"] <= 0, label
        assert trade["mfe"] is None or trade["mfe"] >= 0, label
        if trade["open"]:
            assert trade["running_total"] is None, label
            continue
        running += trade["pnl"]
        near(trade["running_total"], running, cents, f"{label}: running total")
        if trade["fills"] == 2 and run["price_mode"] == "real":
            between = [event for event in events if trade["buy_date"] < event["date"] <= trade["sell_date"]]
            added = [event for event in between if event["shares_added"]]
            near(trade["sell_quantity"], trade["buy_quantity"] + sum(event["shares_added"] for event in added), 0, f"{label}: shares")
            if not any(event["kind"] == "rights" or "配股" in event["text"] for event in added):
                grown = math.prod(1 + event["share_ratio"] for event in between)
                near(trade["sell_quantity"], trade["buy_quantity"] * grown, sum(1 + abs(event["share_ratio"]) for event in between) * grown + 1, f"{label}: bonus")
                sold, bought = trade["sell_price"] * trade["sell_quantity"], trade["buy_price"] * trade["buy_quantity"]
                near(trade["pnl"], sold - bought - trade["fees"] + trade["dividends"] - trade["dividend_tax"], 0.02 + 1e-4 * trade["sell_quantity"], f"{label}: profit")
    left = [trade for trade in trades if trade["open"]]
    assert len(left) <= 1 and all(trade is trades[-1] for trade in left), f"{name}: at most the last trade is open"
    final = core["strategy"]["final_value"]
    for key, row in (("equity", "strategy"), ("hold", "hold"), ("same_exposure", "same_exposure")):
        if core[row] is not None and series[key] and known(series[key]):           # the end of a line is the figure in the table
            near(core[row]["final_value"], known(series[key])[-1], 0.0051, f"{name}: final value of {key}")
    assert bool(series["end_note"]) or not left and core["hold"] is None, f"{name}: a line that ends with shares says what its end is"
    near(capital + sum(trade["pnl"] for trade in trades) + costs["interest"], final, cents, f"{name}: capital, profits and interest make the final value")
    if core["strategy"]["total_return"] is not None:
        near(core["strategy"]["total_return"], final / capital - 1, 2e-6 + 0.01 / capital, f"{name}: total return")
    if run["era"] == "current" and core["hold"] is not None:
        near(core["hold"]["total_return"], core["hold"]["final_value"] / capital - 1, 2e-6 + 0.01 / capital, f"{name}: return of holding")
    if core["strategy"]["max_drawdown"] is not None:
        near(core["strategy"]["max_drawdown"], min(known(series["drawdown"])), 2e-6, f"{name}: deepest fall")

    near(costs["total"], sum(costs[key] for key in ("commission", "stamp_duty", "other_fees", "dividend_tax", "slippage")), 1e-6, f"{name}: costs")
    if "parts" in costs:                          # not in the records of earlier versions
        near(costs["total"], sum(part["amount"] for part in costs["parts"]), 1e-6, f"{name}: the parts of the costs")
        assert [part["amount"] for part in costs["parts"]] == sorted((part["amount"] for part in costs["parts"]), reverse=True), name
        assert all(part["amount"] == costs[part["key"]] and part["label"] and f"{part['amount']:,.2f}" in costs["text"] for part in costs["parts"]), name
        near(core["strategy"]["costs"], costs["total"], 1e-6, f"{name}: costs in the table")
    near(core["strategy"]["fees"], costs["commission"] + costs["stamp_duty"] + costs["other_fees"], 0.005, f"{name}: fees")
    near(sum(trade["fees"] for trade in trades), core["strategy"]["fees"], cents, f"{name}: fees of the trades")
    near(sum(trade["dividends"] for trade in trades), costs["dividends"], cents, f"{name}: dividends of the trades")
    near(sum(trade["slippage"] for trade in trades), costs["slippage"], 0.02 + 0.006 * len(trades), f"{name}: slippage of the trades")
    closed = [trade for trade in trades if not trade["open"]]
    assert core["strategy"]["closed_trades"] == len(closed), f"{name}: closed trades"
    decided = [trade for trade in closed if trade["pnl"]]
    if decided and core["strategy"]["win_rate"] is not None:
        near(core["strategy"]["win_rate"], sum(trade["pnl"] > 0 for trade in decided) / len(decided), 1e-6, f"{name}: win rate")
    for row in core.values():
        for key, reason in (row or {"missing": {}})["missing"].items():
            assert row[key] is None and reason, f"{name}: {row['label']} {key}"
        for key, value in (row or {}).items():
            assert value is not None or key in row["missing"], f"{name}: {row['label']} {key} is null without a reason"
