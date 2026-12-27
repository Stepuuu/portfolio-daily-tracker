#!/usr/bin/env python3
"""Checks of the backtester's referee and of its verdicts that are too long for the test suite. Everything is made up from seeds: no data, no network.

    python tools/backtest_proof.py referee  [first] [count]     random correct runs of the test desk: none may be accused
    python tools/backtest_proof.py damage   [first] [count]     random errors in such runs: which ones the referee does not notice
    python tools/backtest_proof.py engine   [first] [count]     random written rules on the real engine: accounts, fills and orders agree
    python tools/backtest_proof.py search   [first] [count]     searches on series without an edge: how often one is called ahead (at most 5 %)

A part of each runs in the suite (tests/backtesting/test_referee*.py, test_sweep_verdict.py). Options: --workers N. The exit code is 1 when
something is wrong; the seeds are printed, so that a case can be made again."""
import argparse
import logging
import os
import sys
import traceback
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "dashboard"), str(ROOT)]
SHOWN = 5
SEARCHES = 200


def _referee(seed):
    from backtesting.analyzer import referee
    from tests.backtesting.random_records import random_case
    from tests.backtesting.records import schedule
    market, rules, record = random_case(seed)
    report = referee.check(record, market, schedule=schedule(rules))
    return Counter(runs=1, fills=report.fills, orders=report.compared_orders), [(seed, record["price_mode"], report.problems[0])] if report.problems else []


def _damage(seed):
    from tests.backtesting.damage import WITHOUT_EFFECT, unnoticed
    tried, missed = unnoticed(seed)
    bad = [item for item in missed if item[0] not in WITHOUT_EFFECT]
    return Counter(runs=1, damages=sum(tried.values()), unnoticed_without_effect=len(missed) - len(bad)), bad


def _engine(seed):
    from backtesting.analyzer import referee
    from tests.backtesting.random_rules import random_run
    market, spec, record = random_run(seed)
    report = referee.check(record, market)
    return Counter(runs=1, fills=report.fills, closes=report.signals or 0), [(seed, record["price_mode"], report.problems[0], spec)] if report.problems else []


def _search(seed):
    from tests.backtesting.no_edge import verdicts
    out, bad = Counter(), []
    for sharpe in (0.0, 0.5, 1.0):
        found = verdicts(seed, SEARCHES, sharpe)
        out.update({f"searches at {sharpe}": SEARCHES, f"ahead at {sharpe}": found["ahead"]})
    return out, bad


JOBS = {"referee": (_referee, 5000), "damage": (_damage, 2000), "engine": (_engine, 2000), "search": (_search, 20)}


def _one(job):
    name, seed = job
    logging.disable(logging.CRITICAL)
    try:
        return JOBS[name][0](seed)
    except Exception as wrong:                             # a crash is a finding too
        return Counter(runs=1, crashes=1), [(seed, "".join(traceback.format_exception_only(type(wrong), wrong)).strip(), traceback.format_exc()[-900:])]


def main():
    given = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    given.add_argument("what", choices=JOBS)
    given.add_argument("first", nargs="?", type=int, default=0)
    given.add_argument("count", nargs="?", type=int)
    given.add_argument("--workers", type=int, default=min(os.cpu_count() or 1, 32))
    asked = given.parse_args()
    if asked.what == "engine":
        from tests.backtesting.random_rules import ready
        if not ready():
            sys.exit("the engine and the rules of version 3 are not here")
    seeds = range(asked.first, asked.first + (asked.count or JOBS[asked.what][1]))
    total, wrong = Counter(), []
    with ProcessPoolExecutor(asked.workers) as pool:
        for counted, bad in pool.map(_one, [(asked.what, seed) for seed in seeds], chunksize=4):
            total += counted
            wrong += bad
    print(", ".join(f"{name}: {number:,}" for name, number in sorted(total.items())))
    if asked.what == "damage":
        print("not noticed:", ", ".join(f"{name} {number}" for name, number in Counter(item[0] for item in wrong).most_common()))
    for item in wrong[:SHOWN]:
        print("  ", *item)
    if asked.what == "search":
        shares = {name: total[f"ahead at {name}"] / total[f"searches at {name}"] for name in ("0.0", "0.5", "1.0")}
        print("called ahead:", ", ".join(f"{share:.1%} (stock with a Sharpe ratio of {name})" for name, share in shares.items()))
        wrong += [name for name, share in shares.items() if share > 0.05]
    print(f"{len(wrong)} wrong")
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(main())
