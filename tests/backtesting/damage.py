"""One random error put into a correct run record: which value, and what it becomes. For measuring what the referee does not notice."""
import random
from collections import Counter

from tests.backtesting.random_records import random_case
from tests.backtesting.records import copy_of, schedule

_FILL = ("quantity", "price", "basis", "dividend_tax", "phase", "ambiguous", "reason")
_EVENT = ("price_factor", "shares_before", "shares_after", "dividend", "fraction_cash", "due", "rights_offered", "rights_taken", "rights_paid", "value_lost",
          "cash_per_share", "share_ratio")
_ORDER = ("level", "quantity", "status", "type", "side", "decided_on", "reason")
_WORDS = {
    "fills.reason": ("signal", "stop", "target", "trailing", "max_hold", "reinvest"),
    "orders.reason": ("limit_up", "volume_cap", "suspended", "insufficient_cash", "position_closed"),
    "orders.status": ("filled", "partial", "expired", "cancelled", "rejected", "open_at_end"), "orders.type": ("market", "limit", "stop", "target", "hold"),
    "orders.side": ("buy", "sell"), "fills.phase": ("open", "inside")}
#: Values an account does not depend on when nothing came of the order, or the same: what it asked for, how it was sent, how its end is called.
WITHOUT_EFFECT = ("orders.quantity", "orders.level", "orders.type", "orders.side", "orders.decided_on", "orders.status", "orders.reason", "orders.changes.level",
                  "orders.changes.quantity", "orders.pct", "orders.not_before", "fills.reason", "end_marks.blocked")


def places(record):
    """Every value of the record that says something about the account, as a path."""
    levels = {order["id"]: {order["level"], *(change["level"] for change in order["changes"])} for order in record["orders"]}
    for at, fill in enumerate(record["fills"]):
        # A bar that opens exactly at the level of the order: "at the open" and "inside" are the same fill.
        yield from (("fills", at, name) for name in _FILL if name != "phase" or fill["basis"] not in levels.get(fill["order_id"], ()))
        yield from (("fills", at, "fees", name) for name in fill["fees"])
    for at, row in enumerate(record["equity"]):
        yield from (("equity", at, name) for name in ("cash", "receivable", "total"))
        yield from (("equity", at, name, symbol) for symbol in row["shares"] for name in ("shares", "mark"))
    for at, event in enumerate(record["events"]):
        yield from (("events", at, name) for name in _EVENT if name != "due" or event["dividend"] or event["fraction_cash"])      # nothing paid: any day is right
    yield from (("interest", at, 1) for at in range(len(record["interest"])))
    for at, order in enumerate(record["orders"]):
        yield from (("orders", at, name) for name in (*_ORDER, *(("pct", "not_before") if order["type"] == "hold" else ())) if order[name] is not None)
        yield from (("orders", at, "changes", number, name) for number, change in enumerate(order["changes"]) for name in ("level", "quantity")
                    if change[name] is not None)
    yield from (("end_marks", at, name) for at in range(len(record["end_marks"])) for name in ("quantity", "price", "blocked", "blocked_quantity"))
    yield from (("stale", at, "days") for at in range(len(record["stale"])))
    yield from (("final_value",), ("capital",))


def name_of(path):
    return ".".join(part for part in map(str, path) if not part.isdigit() and ":" not in part)


def damaged(record, path, dice):
    """(a copy with another value there, the old value, the new one)."""
    out = copy_of(record)
    row = out
    for part in path[:-1]:
        row = row[part]
    old, name = row[path[-1]], name_of(path)
    last = path[-1]
    if name in _WORDS:
        new = dice.choice([word for word in _WORDS[name] if word != old])
    elif last == "ambiguous":
        new = not old
    elif last == "blocked":
        new = "suspended" if old != "suspended" else None
    elif last in ("due", "decided_on", "not_before"):
        new = dice.choice([day for day in record["dates"] if day != old] or [old])
    elif last == "pct":
        new = old - 7.0
    elif isinstance(old, int):
        new = old + dice.choice([-100, 100, 1, -1])
    elif last in ("price", "basis", "level") or "mark" in path:
        new = round(old + dice.choice([-0.01, 0.01]), 6)
    elif last in ("price_factor", "cash_per_share", "share_ratio"):
        new = old + 1e-4
    elif path[0] == "interest":
        new = old * 1.05 + 0.03
    else:
        new = round(old + dice.choice([-0.05, 0.05, 1, -1]), 4)
    row[path[-1]] = new
    return out, old, new


def unnoticed(seed, each=25):
    """(Counter of the values damaged, [(name, seed, path, old, new)] of those the referee did not notice) for one random real-price run."""
    from backtesting.analyzer import referee
    market, rules, record = random_case(seed, mode="real")
    dice, tried, missed = random.Random(seed), Counter(), []
    every = list(places(record))
    for path in dice.sample(every, min(each, len(every))):
        wrong, old, new = damaged(record, path, dice)
        if old != new:
            tried[name_of(path)] += 1
            if referee.check(wrong, market, schedule=schedule(rules)).ok:
                missed.append((name_of(path), seed, path, old, new))
    return tried, missed
