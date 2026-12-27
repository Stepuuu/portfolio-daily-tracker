"""The engine and the independent simulator (independent.py) on the same random markets, day by day.

    python -m tests.backtesting.compare_real 3000 48        # runs, processes; prints every difference

test_independent.py runs a few hundred of them."""
import sys
from collections import Counter

import pandas as pd

from backtesting.broker.simulated import BrokerConfig
from backtesting.contracts import CorporateAction, InstrumentFacts, validate_record
from backtesting.engine import BacktestEngine
from backtesting.strategies.base import Strategy
from tests.backtesting.independent import random_world, simulate
from tests.backtesting.real_runs import rates


class Planned(Strategy):
    """Does what the plan of a random world says."""

    name = "Planned"
    parameters = {"plan": None}

    def on_init(self):
        self.plan = self.parameters.pop("plan")

    def on_bar(self):
        for what, name, given in self.plan.get(str(self.data.current_bar.date)[:10], ()):
            if what == "buy":
                size = dict([given["size"]])
                self.buy(name, size.get("shares"), given.get("level", 0.0), given["kind"], size.get("cash"), weight=size.get("account"),
                         **{key: given.get(key) for key in ("stop_pct", "target_pct", "trailing_pct", "not_before")})
            elif what == "sell":
                self.sell(name, given["shares"], given["level"] or 0.0, given["kind"], reason=given["reason"])
            elif what == "close":
                self.close_position(name, reason=given["reason"])
            elif what == "stop":
                self.set_stop(given["level"], name, given["shares"])
            elif what == "target":
                self.set_target(given["level"], name, given["shares"])
            else:
                for order in self.get_pending_orders(name):
                    self.cancel_order(order)


def config_of(world) -> BrokerConfig:
    given = world["settings"]
    return BrokerConfig(
        commission_buy=given["commission"], commission_sell=given["commission"], min_commission=given["min_commission"],
        slippage_pct=given["slippage"], sell_retry_bars=given["sell_retry_bars"], dividend_tax=given["dividend_tax"],
        dividend_tax_rate=given["dividend_tax_rate"], reinvest_dividends=given["reinvest"], rights=given["rights"], cash_rate=given["cash_rate"],
        fee_schedule=rates(given["transfer_fee"], given["stamp_duty"]))


def run_engine(world):
    engine = BacktestEngine(world["capital"], config_of(world), use_cache=False, loader=object())
    for number, (name, stock) in enumerate(world["stocks"].items()):
        frame = pd.DataFrame(list(stock["bars"].values()), columns=["open", "high", "low", "close", "volume"], dtype=float,
                             index=pd.DatetimeIndex(list(stock["bars"])))
        actions = [CorporateAction(**{key: value for key, value in action.items() if value is not None}) for action in stock["actions"]]
        engine.add_data(name, "", "", adjust="real", df=frame, warmup=0, is_primary=number == 0, actions=actions, sessions=stock["sessions"],
                        facts=InstrumentFacts(same_day_resale=True) if stock["kind"] == "gold_fund" else None)
    engine.add_strategy(Planned, plan=world["plan"])
    result = engine.run()
    validate_record(result.record())
    return result


def differences(world, limit=3):
    """Texts, first difference first; [] when both agree on every fill, every event, the account of every day and every trade."""
    result, other = run_engine(world), simulate(world)
    record, out = result.record(), []
    near = lambda a, b: abs(float(a) - float(b)) <= max(1e-6, 1e-9 * abs(float(b)))               # noqa: E731

    ours = [(row["date"], row["symbol"], row["side"], row["quantity"], row["price"], row["basis"], sum(row["fees"].values()), row["dividend_tax"],
             row["phase"], row["reason"], row["ambiguous"]) for row in record["fills"]]
    theirs = [(row["date"], row["symbol"], row["side"], row["quantity"], row["price"], row["basis"], row["fees"], row["tax"], row["phase"],
               row["reason"], row["ambiguous"]) for row in other.fills]
    for a, b in zip(ours, theirs):
        if any(x != y if isinstance(x, (str, bool)) else not near(x, y) for x, y in zip(a, b)):
            out.append(("fill", a[0], f"engine {a} other {tuple(y if isinstance(y, (str, bool)) else float(y) for y in b)}"))
            break
    if len(ours) != len(theirs):
        longer, name = (ours, "engine") if len(ours) > len(theirs) else (theirs, "other")
        row = longer[min(len(ours), len(theirs))]
        out.append(("fills", row[0], f"only {name} has {tuple(y if isinstance(y, (str, bool)) else float(y) for y in row)}"))
    for a, b in zip(record["events"], other.events):
        pairs = [(a["price_factor"], b["factor"]), (a["shares_before"], b["before"]), (a["shares_after"], b["after"]), (a["dividend"], b["dividend"]),
                 (a["fraction_cash"], b["fraction"]), (a["rights_offered"], b["offered"]), (a["rights_taken"], b["taken"]), (a["value_lost"], b["lost"])]
        if (a["date"], a["symbol"], a["due"]) != (b["date"], b["symbol"], b["due"]) or not all(near(x, y) for x, y in pairs):
            out.append(("event", a["date"], f"engine {a} other { {key: value if isinstance(value, str) else float(value) for key, value in b.items()} }"))
            break
    if len(record["events"]) != len(other.events):
        out.append(("events", "", f"{len(record['events'])} and {len(other.events)}"))
    for a, b in zip(record["equity"], other.equity):
        if a["date"] != b["date"] or a["shares"] != b["shares"] or not all(near(a[key], b[key]) for key in ("cash", "receivable", "total")) \
                or not all(near(a["mark"][name], b["mark"][name]) for name in b["mark"]):
            out.append(("day", a["date"], f"engine {a} other { {key: float(b[key]) for key in ('cash', 'receivable', 'total')} } {b['shares']}"))
            break
    if len(record["equity"]) != len(other.equity):
        out.append(("days", "", f"{len(record['equity'])} and {len(other.equity)}"))
    trips = [(trip.symbol, trip.closed, float(trip.pnl)) for trip in result._broker.ledger.trips]
    others = [(trip["symbol"], trip["closed"], float(trip["got"] + trip["dividends"] - trip["tax"] - trip["paid"])) for trip in other.trips]
    if not out and (len(trips) != len(others) or any(a[:2] != b[:2] and a[1] != record["dates"][-1] or not near(a[2], b[2]) for a, b in zip(trips, others))):
        out.append(("trades", "", f"{trips} {others}"))
    if not out and not near(record["final_value"], other.final):
        out.append(("end", "", f"{record['final_value']} {float(other.final)}"))
    return sorted(out, key=lambda item: item[1] or "9")[:limit], result, other


def check(seed):
    try:
        found, result, other = differences(random_world(seed))
        record = result.record()
        seen = Counter(row["reason"] for row in record["fills"])
        seen.update(f"event {'held' if row['shares_before'] else 'empty'}" for row in record["events"])
        seen.update(f"lost {row['reason']} {row['outcome']}" for row in record["unfilled"])
        seen.update(days=len(record["dates"]), ambiguous=sum(row["ambiguous"] for row in record["fills"]),
                    taxed=sum(row["dividend_tax"] > 0 for row in record["fills"]), halts=len(record["dates"]) - len(record["bar_dates"]))
        return seed, found, seen
    except Exception as exc:                  # noqa: BLE001 - a crash is a difference
        import traceback
        return seed, [("crash", "", "".join(traceback.format_exception(type(exc), exc, exc.__traceback__)[-3:]))], Counter()


if __name__ == "__main__":
    import logging
    from concurrent.futures import ProcessPoolExecutor
    logging.disable(logging.CRITICAL)
    count, workers = int(sys.argv[1]), int(sys.argv[2])
    first = int(sys.argv[3]) if len(sys.argv) > 3 else 0
    total, wrong = Counter(), 0
    with ProcessPoolExecutor(workers) as pool:
        for seed, found, seen in pool.map(check, range(first, first + count), chunksize=8):
            total.update(seen)
            wrong += bool(found)
            if found and wrong <= 12:
                print(seed, *found[0][:2], found[0][2][:900])
    print(f"{count} runs, {wrong} with a difference")
    print(dict(total.most_common()))
