"""Download the acceptance tickers and compare their total returns with a table that was checked by hand.

    python tools/verify_prices.py                      # all of them, into a store that is thrown away
    python tools/verify_prices.py SHA:600519 US:GE     # some
    python tools/verify_prices.py --store DIR          # keep the store, and use what it holds

It asks the network (Tencent, Sina, Eastmoney) through the same code as a backtest, ``BarRepository.load_market``, never the
owner's own price store. The tests do not run it: they replay saved answers (tests/backtesting/test_answers.py).

The return is what a holder got from one close to another with every dividend, split, rights issue and spin-off put back into the
share: the traded price times the growth factor. It starts at the first bar on or after 2023-12-25, 2021-12-27 and 2016-12-26 (or at
the listing) and ends on 2026-12-25 for the mainland and on 2026-12-24 for Hong Kong and the US. Allowed: 0.5 points over three
years, 1 point over five, 1.5 % of the final value over ten; 2 % of the final value for a stock with a spin-off (SPUN_OFF).

Some tickers are known to be wrong (``KNOWN_WRONG`` says which, over which periods and why). They are shown as "known" with the reason and
do not count as a failure. The exit code is 1 when anything else misses, also another period of such a ticker.
"""
from __future__ import annotations

import argparse
import logging
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "dashboard"))

STARTS = ("2023-12-25", "2021-12-27", "2016-12-26")
ENDS = {"CN": "2026-12-25", "HK": "2026-12-24", "US": "2026-12-24"}
#: ticker: percent over 3, 5 and 10 years; None: listed later than the start of the shorter period.
EXPECTED = {
    "SHA:600519": (2.5, -15.5, 492.6), "SHE:000001": (59.7, -11.1, 79.3), "SHE:000651": (50.9, 49.0, 175.2),
    "SHE:300750": (40.7, -30.5, 1015.7), "SHA:601088": (93.7, 218.1, 595.9), "SHA:601398": (117.2, 154.1, 240.2),
    "SHA:600036": (86.7, 14.7, 269.6), "SHA:601012": (-52.8, -81.7, 164.7), "SHA:600030": (35.8, 16.3, 106.3),
    "SHA:688981": (117.9, 119.2, 39.3), "SHA:510300": (24.8, -12.1, 40.3), "SHA:510500": (24.8, -5.5, 17.4),
    "SHA:512480": (84.3, 13.7, None), "SHA:513100": (86.3, 110.9, 503.0), "SHE:159915": (23.7, -30.8, 17.0),
    "SHE:159995": (72.2, -1.7, 53.6), "SHA:512890": (38.0, 56.8, 149.25), "HKG:00700": (29.6, -10.0, 123.9),
    "HKG:09988": (18.8, -21.7, -52.6), "HKG:00005": (140.1, 260.4, 234.9), "HKG:00293": (125.4, 184.3, 116.5),
    "HKG:02800": (50.7, 16.4, 46.2), "US:AAPL": (81.4, 96.4, 1183.5), "US:NVDA": (189.1, 361.0, 4828.2),
    "US:SPY": (61.2, 65.8, 282.1), "US:GE": (260.1, 525.6, 159.6), "US:T": (71.5, 72.9, 36.3), "US:MMM": (122.1, 50.2, 72.4),
}
#: ticker: (the periods it misses, why).
KNOWN_WRONG = {}
LIMITS = (0.5, 1.0, None)
#: These gave shares of another company away. EXPECTED takes their value off the close before, as Yahoo does; a backtest divides by the part
#: both companies say (contracts.CorporateAction.spun_part), which is nearer to what a holder made that day (test_spin_offs.py). The two
#: differ by the part times the day's move: for GE, T and MMM 1.0 to 1.5 % in ten years.
SPUN_OFF, SPUN_OFF_WITHIN = ("US:GE", "US:T", "US:MMM"), 0.02        # ... of the final value, over every period


def limit_of(period: int, wanted: float, ticker: str = "") -> float:
    usual = LIMITS[period] or 1.5 * (1 + wanted / 100)
    return max(usual, SPUN_OFF_WITHIN * (100 + wanted)) if ticker in SPUN_OFF else usual


def misses(ticker: str, got) -> list:
    """The periods that are outside the limits; None among ``got``: no bar at all."""
    return [period for period, wanted in enumerate(EXPECTED[ticker]) if wanted is not None
            and (got[period] is None or abs(got[period] - wanted) > limit_of(period, wanted, ticker))]


def verdict(found: dict) -> str:
    """ok, known (it misses only where KNOWN_WRONG says), MISS, or ERROR."""
    if "error" in found:
        return "ERROR"
    known, _ = KNOWN_WRONG.get(found["ticker"], ((), ""))
    return "ok" if not found["misses"] else "known" if set(found["misses"]) <= set(known) else "MISS"


def exit_code(results) -> int:
    """1 when something is wrong that is not known: a ticker without an answer, another miss, or a store that gives other data back."""
    return int(any(verdict(found) in ("ERROR", "MISS") or not found["same"] for found in results))


def remarks(results) -> list:
    """A sentence for every ticker of KNOWN_WRONG: why it misses, or that it does not any more."""
    out = []
    for found in results:
        if found["ticker"] in KNOWN_WRONG and "error" not in found:
            why = KNOWN_WRONG[found["ticker"]][1]
            out.append(f"{found['ticker']}: known to be wrong, {why}." if found["misses"] else
                       f"{found['ticker']}: right now, although it is listed as known to be wrong ({why}). Take it out of KNOWN_WRONG.")
    return out


def returns(market) -> list:
    grown = market.raw["close"] * market.factors
    out = []
    for start in STARTS:
        inside = grown[grown.index >= start]
        out.append(100 * (float(grown.iloc[-1] / inside.iloc[0]) - 1) if len(inside) else None)
    return out


def check(repo, ticker: str) -> dict:
    from backtesting.data.symbols import resolve
    end, began = ENDS[resolve(ticker).market], time.monotonic()
    try:
        market = repo.load_market(ticker, STARTS[-1], end)
        took = time.monotonic() - began
        again = repo.load_market(ticker, STARTS[-1], end)
    except Exception as exc:                     # noqa: BLE001 (one ticker's failure is a line of the table)
        return {"ticker": ticker, "error": f"{type(exc).__name__}: {exc}"}
    got = returns(market)
    return {"ticker": ticker, "got": got, "misses": misses(ticker, got), "market": market, "took": took,
            "same": again.coverage.cached and again.coverage.sha256 == market.coverage.sha256}


def number(value) -> str:
    return "-" if value is None else f"{value:.1f}"


def line(found: dict) -> str:
    if "error" in found:
        return f"{found['ticker']:<11} {found['error']}"
    market, wanted = found["market"], EXPECTED[found["ticker"]]
    unsure = sum(not action.checked for action in market.actions)
    checks = ", ".join(f"{item.id} {item.status}" for item in market.checks if item.status not in ("ok", "unknown")) or "ok"
    cells = " ".join(f"{number(got):>7} ({number(want)})".ljust(18) for got, want in zip(found["got"], wanted))
    return (f"{found['ticker']:<11} {cells} {verdict(found):<5} {len(market.raw):>5} {len(market.actions):>3}/{unsure:<2} "
            f"{market.coverage.source:<20} {found['took']:>5.1f}s {'same' if found['same'] else 'DIFFERENT':<5} {checks}")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    parser.add_argument("tickers", nargs="*", metavar="TICKER", help="default: all of the table")
    parser.add_argument("--store", type=Path, help="keep the downloaded prices in this directory (default: thrown away)")
    parser.add_argument("--at-once", type=int, default=3, help="tickers at the same time (default 3; each asks about five hosts)")
    asked = parser.parse_args(argv)
    from backtesting.data.loader import DataLoader
    from backtesting.data.repository import BarRepository
    from backtesting.data.store import DataStore
    from backtesting.data.symbols import resolve
    tickers = [resolve(ticker).ticker for ticker in asked.tickers] or list(EXPECTED)
    unknown = [ticker for ticker in tickers if ticker not in EXPECTED]
    if unknown:
        parser.error(f"not in the table: {', '.join(unknown)}")
    logging.disable(logging.ERROR)
    with tempfile.TemporaryDirectory(prefix="verify-prices-") as scratch:
        folder = asked.store or Path(scratch)
        folder.mkdir(parents=True, exist_ok=True)
        store = DataStore(str(folder / "bars.db"))
        clock = lambda: datetime.now(ZoneInfo("Asia/Shanghai"))        # noqa: E731
        print(f"{'':<11} {'3 years':<18} {'5 years':<18} {'10 years':<18} {'':<5} {'bars':>5} events source{'':<16} first  again checks")
        results = []
        with ThreadPoolExecutor(max(asked.at_once, 1)) as pool:
            for found in pool.map(lambda ticker: check(BarRepository(store=store, loader=DataLoader(now=clock), now=clock), ticker), tickers):
                print(line(found), flush=True)
                results.append(found)
    count = [verdict(found) for found in results].count
    print(f"{count('ok')} of {len(results)} within the limits, {count('known')} known to be wrong, {count('MISS') + count('ERROR')} not expected. "
          "Expected values in brackets; events: all / with one source only; again: the same data, read back from the store.")
    print("\n".join(remarks(results)))
    return exit_code(results)


if __name__ == "__main__":
    sys.exit(main())
