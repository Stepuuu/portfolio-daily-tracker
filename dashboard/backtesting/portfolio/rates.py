"""Yuan for one unit of a foreign currency on a day, for accounts with stocks of several currencies.

    Rates().on("USD", "2026-12-24")      Decimal; a day without a rate has the last one before it
    load(until)                          the rates for a run that ends on ``until``, with newer ones when they are needed and to be had

``fx_rates.json`` has every working day since 2005, from the reference rates of the European Central Bank: yuan for a euro divided by dollars
(Hong Kong dollars) for a euro, to four places. The bank publishes them around 16:00 in Frankfurt, after the Chinese close, and says itself
that they are for information and no rates of a deal. Newer ones are kept beside the databases of the backtester, in a file of the same form."""
from __future__ import annotations

import csv
import io
import json
import logging
import os
import tempfile
import threading
from bisect import bisect_right
from datetime import date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from functools import lru_cache
from pathlib import Path
from typing import Any, Callable, Dict, List, Mapping, Optional

from core.provider_errors import log_failure
from core.texts import msg

logger = logging.getLogger(__name__)

SHIPPED = Path(__file__).with_name("fx_rates.json")
KEPT_FILE = "fx_rates.json"                  # in storage.backtest_dir()
CURRENCIES = ("USD", "HKD")
OLDEST = 10                                  # calendar days from the last rate to a day that needs one: the longest holidays are shorter
RETRY = timedelta(hours=1)                   # after a request without an answer
ADDRESS = "https://data-api.ecb.europa.eu/service/data/EXR/D.CNY+USD+HKD.EUR.SP00.A"

SOURCE = msg("汇率由欧洲中央银行每天公布的参考汇率换算。")

Table = Dict[str, List[Any]]                 # {"dates": [...], "USD": [...], "HKD": [...]}, one rate per date

_lock = threading.Lock()
_failed: Dict[str, datetime] = {}            # file -> when a request had no answer


class RateMissing(ValueError):
    """No rate for a day that needs one. The message is for the page."""

    def __init__(self, currency: str, day: str) -> None:
        self.currency, self.day = currency, day
        super().__init__(msg("没有 {day} 的汇率，暂时不能把不同货币的股票放在一起测。请稍后再试，或者只选一种货币的股票。", day=day))


@lru_cache(maxsize=1)
def _shipped() -> Table:
    return json.loads(SHIPPED.read_text(encoding="utf-8"))


class Rates:
    def __init__(self, table: Optional[Mapping[str, List[Any]]] = None) -> None:
        table = _shipped() if table is None else table
        self.dates: List[str] = table["dates"]
        self._of = {currency: table[currency] for currency in CURRENCIES}

    def on(self, currency: str, day: str) -> Decimal:
        """CNY for one unit. RateMissing before the first rate, and when the last one lies more than OLDEST days before ``day``."""
        if currency == "CNY":
            return Decimal(1)
        if currency not in self._of:
            raise ValueError(f"no rates are kept for {currency}")
        at = bisect_right(self.dates, day) - 1
        if at < 0 or self.dates[at] != day and (date.fromisoformat(day) - date.fromisoformat(self.dates[at])).days > OLDEST:
            raise RateMissing(currency, day)
        return Decimal(str(self._of[currency][at]))


def from_ecb(after: str) -> Table:
    """Asks the bank for the rates of the days after ``after``. No new ones: empty lists. Raises when there is no answer that can be read."""
    import httpx
    from core.market.http import open_client
    first = (date.fromisoformat(after) + timedelta(days=1)).isoformat()
    failure: Optional[Exception] = None
    for through_env in (True, False):                              # which way reaches the bank differs between hosts
        try:
            with open_client(timeout=httpx.Timeout(15.0, connect=6.0), headers={"User-Agent": "Mozilla/5.0", "Accept": "text/csv"},
                             use_env_proxy=through_env) as client:
                answer = client.get(ADDRESS, params={"startPeriod": first, "format": "csvdata"})
            if answer.status_code == 404:                          # its way of saying that there is nothing in that period
                return read_csv("", after)
            answer.raise_for_status()
            return read_csv(answer.text, after)
        except httpx.HTTPError as exc:
            failure = exc
    raise failure


def read_csv(text: str, after: str = "") -> Table:
    """The bank's table (a line per currency and day: units for one euro) as yuan for one unit. Only days with all three currencies."""
    if text.strip() and not {"CURRENCY", "TIME_PERIOD", "OBS_VALUE"} <= set(next(csv.reader(io.StringIO(text)))):
        raise ValueError("the table of rates has other columns")
    days: Dict[str, Dict[str, Decimal]] = {}
    for row in csv.DictReader(io.StringIO(text)):
        try:
            value = Decimal(row["OBS_VALUE"])
        except InvalidOperation:                                   # a day without a rate
            continue
        if value.is_finite() and value > 0 and row["TIME_PERIOD"] > after:
            days.setdefault(date.fromisoformat(row["TIME_PERIOD"]).isoformat(), {})[row["CURRENCY"]] = value
    whole = [day for day in sorted(days) if {"CNY", *CURRENCIES} <= set(days[day])]
    crossed = lambda day, currency: float((days[day]["CNY"] / days[day][currency]).quantize(Decimal("0.0001"), ROUND_HALF_UP))       # noqa: E731
    return {"dates": whole, **{currency: [crossed(day, currency) for day in whole] for currency in CURRENCIES}}


def _kept(path: Path) -> Dict[str, Any]:
    """What the file of newer rates has: the table and ``asked``, the day of the last answer. Empty without a readable one."""
    try:
        found = json.loads(path.read_text(encoding="utf-8"))
        table = {name: list(found[name]) for name in ("dates", *CURRENCIES)}
        if len({len(rows) for rows in table.values()}) == 1 and table["dates"] == sorted(table["dates"]) \
                and all(float(rate) > 0 for currency in CURRENCIES for rate in table[currency]):
            return {**table, "asked": str(found["asked"])}
        logger.warning("[rates] %s is damaged", path)
    except FileNotFoundError:
        pass
    except (OSError, ValueError, KeyError, TypeError):
        logger.warning("[rates] %s cannot be read", path)
    return {"dates": [], **{currency: [] for currency in CURRENCIES}, "asked": ""}


def _joined(first: Mapping[str, List[Any]], later: Mapping[str, List[Any]]) -> Table:
    """The rows of ``later`` that begin after the last one of ``first`` behind it."""
    start = bisect_right(later["dates"], first["dates"][-1]) if first["dates"] else 0
    return {name: first[name] + later[name][start:] for name in ("dates", *CURRENCIES)}


def _write(path: Path, content: Mapping[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, name = tempfile.mkstemp(dir=path.parent, prefix=KEPT_FILE, suffix=".tmp")
    with os.fdopen(handle, "w", encoding="utf-8") as file:
        json.dump(content, file)
    os.replace(name, path)


def load(until: Optional[str] = None, *, directory: Any = None, fetch: Callable[[str], Table] = from_ecb,
         now: Optional[datetime] = None) -> Rates:
    """The shipped rates and the newer ones that were kept.

    ``until``: the last day of a run with several currencies. When the newest rate lies before it, the bank is asked for newer ones, once a
    day at most, and never in the demo; after a request without an answer an hour later at the earliest. The old ones stay when nothing comes:
    ``Rates.on`` refuses the days that lie too far behind them."""
    from backtesting.storage import backtest_dir, demo_mode
    path, now = (Path(directory) if directory is not None else backtest_dir()) / KEPT_FILE, now or datetime.now()
    with _lock:                                                    # two runs at once ask once
        kept = _kept(path)
        table = _joined(_shipped(), kept)
        today, failed = now.date().isoformat(), _failed.get(str(path))
        if until is None or table["dates"][-1] >= until or kept["asked"] == today or demo_mode() \
                or failed is not None and timedelta(0) <= now - failed < RETRY:
            return Rates(table)
        try:
            table = _joined(table, fetch(table["dates"][-1]))
        except Exception as exc:                                   # noqa: BLE001 (whatever it was, the old rates stay)
            log_failure(logger, "[rates] exchange rates", exc)
            _failed[str(path)] = now
            return Rates(table)
        start = len(_shipped()["dates"])
        try:
            _write(path, {**{name: rows[start:] for name, rows in table.items()}, "asked": today})
        except OSError as exc:
            log_failure(logger, "[rates] keeping the exchange rates", exc)
        return Rates(table)
