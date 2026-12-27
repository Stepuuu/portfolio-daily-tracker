"""What must hold on any market, tried on a few hundred random ones: money and shares add up, nothing goes below zero, the unit of the prices does not
matter, and a split changes nothing."""
import random

import pytest

from backtesting.contracts import CorporateAction, round_money
from tests.backtesting.compare_real import run_engine
from tests.backtesting.independent import random_world
from tests.backtesting.real_runs import days, free, play, table, totals

PER_TEST = 25


def replay(record):
    """Cash, receivables and shares of every day from the fills, the events and the interest alone."""
    cash, owed, shares, interest = record["capital"], [], {}, dict(record["interest"])
    fills, events, out = list(record["fills"]), list(record["events"]), []
    for day in record["dates"]:
        cash += interest.get(day, 0.0)
        for event in [row for row in events if row["date"] == day]:
            assert shares.get(event["symbol"], 0) == event["shares_before"]
            shares[event["symbol"]] = event["shares_after"]
            cash -= event["rights_paid"]
            flat = record["config"]["dividend_tax_rate"] if event["symbol"].startswith("US:") else 0.1 if event["symbol"] == "600000" and event["ex_date"] < "2013-01-05" else 0.0
            flat = flat if record["config"]["dividend_tax"] == "rule" else 0.0
            owed.append((event["due"], event["dividend"] - round_money(event["dividend"], flat) + event["fraction_cash"]))
        for fill in [row for row in fills if row["date"] == day and row["phase"] != "end"]:
            sign = 1 if fill["side"] == "buy" else -1
            shares[fill["symbol"]] = shares.get(fill["symbol"], 0) + sign * fill["quantity"]
            cash -= sign * fill["quantity"] * fill["price"] + sum(fill["fees"].values()) + fill["dividend_tax"]
        cash += sum(amount for due, amount in owed if due <= day)
        owed = [(due, amount) for due, amount in owed if due > day]
        out.append((day, cash, sum(amount for _, amount in owed), {name: count for name, count in shares.items() if count}))
    return out


@pytest.mark.parametrize("part", range(8))
def test_cash_and_shares_change_only_through_fills_events_and_interest(part):
    for seed in range(10_000 + part * PER_TEST, 10_000 + (part + 1) * PER_TEST):
        result = run_engine(random_world(seed))
        record = result.record()
        for row, (day, cash, owed, shares) in zip(record["equity"], replay(record)):
            assert row["date"] == day and row["shares"] == shares, seed
            assert row["cash"] == pytest.approx(cash, abs=1e-4) and row["receivable"] == pytest.approx(owed, abs=1e-6), (seed, day)
            assert row["cash"] >= 0 and row["receivable"] >= 0 and all(count > 0 for count in row["shares"].values()), (seed, day)
            assert row["total"] == pytest.approx(row["cash"] + row["receivable"] + sum(count * row["mark"][name] for name, count in shares.items())), seed
        earned = sum(float(trip.pnl) for trip in result._broker.ledger.trips) + sum(amount for _, amount in record["interest"])
        assert record["final_value"] == pytest.approx(record["capital"] + earned, abs=0.02), seed


def test_every_fill_is_at_a_price_of_the_bar():
    for seed in range(20_000, 20_120):
        world = random_world(seed)
        for fill in run_engine(world).record()["fills"]:
            if fill["phase"] == "end":
                continue
            open_, high, low, _, volume = world["stocks"][fill["symbol"]]["bars"][fill["date"]]
            assert low <= fill["price"] <= high and fill["quantity"] <= volume * 0.1, (seed, fill)
            assert (fill["phase"] == "open") == (fill["basis"] == open_) or fill["phase"] == "inside", (seed, fill)


def even_market(dice, count=60):
    """Bars whose prices are even cents, so half of them is on a tick too."""
    price, rows = dice.choice([20.0, 64.0, 180.0]), []
    cents = lambda value: round(max(value, 1.0) * 50) / 50                       # noqa: E731
    for _ in range(count):
        open_, close = cents(price * (1 + dice.gauss(0, 0.01))), cents(price * (1 + dice.gauss(0, 0.02)))
        high, low = cents(max(open_, close) * (1 + abs(dice.gauss(0, 0.01)))), cents(min(open_, close) * (1 - abs(dice.gauss(0, 0.01))))
        rows.append((open_, max(high, open_, close), min(low, open_, close), close, 10_000_000))
        price = close
    return rows


def plan_of(dice, rows, dates, scale):
    """Orders in shares, with levels in even cents; ``scale(day)`` -> (price, shares) of that day as a multiple of the plain market."""
    plan = {}
    for at, day in enumerate(dates[:-1]):
        if dice.random() > 0.3:
            continue
        what, count, near = dice.choice(["buy", "buy", "limit", "close", "stop", "target"]), dice.choice([10, 37, 250]), dice.choice([0.94, 0.97, 0.99])
        price, shares = scale(day)
        close = rows[at][3]
        low, high = round(close * near * 50) / 50 * price, round(close / near * 50) / 50 * price
        plan[day] = {
            "buy": lambda s, n=count * shares: s.buy(quantity=n), "limit": lambda s, n=count * shares, p=low: s.buy(quantity=n, price=p, order_type="limit"),
            "close": lambda s: s.close_position(), "stop": lambda s, p=low: s.set_stop(p), "target": lambda s, p=high: s.set_target(p)}[what]
    return plan


@pytest.mark.parametrize("part", range(4))
def test_a_split_on_any_day_changes_nothing(part):
    """Lots of one share, no fees: the value of every day is the same with and without the split, to the last digit of a cent."""
    for seed in range(part * 50, (part + 1) * 50):
        dice = random.Random(seed)
        rows, dates = even_market(dice), days(60)
        split = dice.randrange(1, 59)
        state = dice.getstate()
        plain = play(table(rows), plan_of(dice, rows, dates, lambda day: (1, 1)), capital=1_000_000)
        dice.setstate(state)
        halved = [row if at < split else (*[price / 2 for price in row[:4]], row[4] * 2) for at, row in enumerate(rows)]
        after = play(table(halved), plan_of(dice, rows, dates, lambda day: (1, 1) if day < dates[split] else (0.5, 2)), capital=1_000_000,
                     actions=[CorporateAction(ex_date=dates[split], share_ratio=1.0)])
        assert totals(after) == pytest.approx(totals(plain), abs=1e-6), seed
        assert [(fill["date"], fill["side"], fill["quantity"] // (1 if fill["date"] < dates[split] else 2)) for fill in after.record()["fills"]] == \
            [(fill["date"], fill["side"], fill["quantity"]) for fill in plain.record()["fills"]], seed
        # The unit does not matter either: the same market in tenths, with ten times the money.
        dice.setstate(state)
        tenfold = [(*[round(price * 10, 1) for price in row[:4]], row[4]) for row in rows]
        scaled = play(table(tenfold), plan_of(dice, rows, dates, lambda day: (10, 1)), capital=10_000_000)
        assert [value / 10 for value in totals(scaled)] == pytest.approx(totals(plain), abs=1e-6), seed


def test_a_split_with_board_lots_differs_by_less_than_a_lot_of_every_purchase():
    for seed in range(60):
        dice = random.Random(seed)
        rows, dates = even_market(dice, 30), days(30)
        split = dice.randrange(2, 28)
        buy = {dates[split]: lambda s: s.buy(pct_cash=1.0)}
        plain = play(table(rows), buy, symbol="600000", config=free(enforce_price_limits=False), capital=1_000_000)
        halved = [row if at < split else (*[price / 2 for price in row[:4]], row[4] * 2) for at, row in enumerate(rows)]
        after = play(table(halved), buy, symbol="600000", config=free(enforce_price_limits=False), capital=1_000_000,
                     actions=[CorporateAction(ex_date=dates[split], share_ratio=1.0)])
        lot = 100 * max(row[1] for row in rows)
        assert abs(totals(after)[-1] - totals(plain)[-1]) < lot * 0.5, seed


def test_the_same_run_twice_gives_the_same_record():
    for seed in (1, 2, 5):
        assert run_engine(random_world(seed)).record() == run_engine(random_world(seed)).record()
