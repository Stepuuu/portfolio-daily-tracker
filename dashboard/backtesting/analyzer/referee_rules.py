"""The market's rules and the account's arithmetic, written a second time for the referee (referee.py).

Nothing here comes from the engine, the broker or the shared helpers of contracts.py: an error made there would otherwise be
made here too and nobody would see it. Shared on purpose are facts only: the dated fee rows of ``broker/fee_schedules.json``, the
dated interest rates of ``broker/cash_rates.json``, the exchanges' lists of ``broker/instrument_lists.json``, and what the data layer
knows about an instrument (InstrumentFacts).

All numbers are Decimals made of the shortest text of a float, so 0.1 is 0.1. ``referee.check`` sets the precision."""
from __future__ import annotations

import calendar
import json
import re
from datetime import date
from decimal import ROUND_CEILING, ROUND_FLOOR, Decimal
from functools import lru_cache
from pathlib import Path
from typing import Any, Callable, Dict, List, Mapping, NamedTuple, Optional, Sequence, Tuple, Union

BROKER_FILES = Path(__file__).resolve().parents[1] / "broker"

ZERO, ONE, HALF, CENT = Decimal(0), Decimal(1), Decimal("0.5"), Decimal("0.01")
SAME = Decimal("1e-9")               # two prices this close (relative) are one price
NOISE = Decimal("1e-13")             # what an amount carries from products of floats (relative)


def number(value: Any) -> Decimal:
    """The number as it is written: 9.3 is 9.3 and not its binary neighbour."""
    if isinstance(value, Decimal):
        return value
    return Decimal(value) if isinstance(value, int) else Decimal(repr(float(value)))


def down(value: Decimal, step: Decimal) -> Decimal:
    """The highest multiple of ``step`` that is not above ``value``; one that is as good as reached counts."""
    count = value / step
    return (count + abs(count) * SAME).to_integral_value(rounding=ROUND_FLOOR) * step


def up(value: Decimal, step: Decimal) -> Decimal:
    count = value / step
    return (count - abs(count) * SAME).to_integral_value(rounding=ROUND_CEILING) * step


def half_up(value: Decimal, step: Decimal = CENT) -> Decimal:
    count = value / step
    return (count + HALF + abs(count) * NOISE).to_integral_value(rounding=ROUND_FLOOR) * step


def grown(shares: int, ratio: Decimal) -> Tuple[int, Decimal]:
    """(whole shares, the fraction left over) of ``shares`` times 1 + ``ratio``."""
    exact = shares * (ONE + ratio)
    nearest = exact.to_integral_value()
    whole = nearest if abs(nearest - exact) <= SAME * max(ONE, exact) else exact.to_integral_value(rounding=ROUND_FLOOR)
    return int(whole), max(exact - whole, ZERO)


# ------------------------------------------------------------------ #
#  The instrument, read from its ticker
# ------------------------------------------------------------------ #

CN, HK, US = "a_share", "hk", "us"
CURRENCIES = {CN: "CNY", HK: "HKD", US: "USD"}
_MARKETS = {"SHA": CN, "SHE": CN, "BJ": CN, "IDX": CN, "ETF": CN, "LOF": CN, "REIT": CN, "HKG": HK,
            "US": US, "NASDAQ": US, "NYSE": US, "AMEX": US, "ARCA": US, "BATS": US}


class Listing(NamedTuple):
    market: str
    exchange: str
    code: str
    kind: str                        # stock, fund or index


def with_exchange(ticker: str) -> str:
    """600000 and 600000.SH as SHA:600000: a run of a table of bars may have the bare code."""
    text = ticker.upper().strip()
    code, _, suffix = text.partition(".")
    if ":" in text or not re.fullmatch(r"\d{5,6}", code):
        return text
    known = {"SH": "SHA", "SS": "SHA", "SZ": "SHE", "BJ": "BJ", "HK": "HKG"}.get(suffix)
    first = "HKG" if len(code) == 5 else "SHA" if code[0] in "569" and not code.startswith("920") else "BJ" if code[0] in "489" else "SHE"
    return f"{known or first}:{code}"


def listing(ticker: str, market: str = "auto") -> Listing:
    """What the exchange's code says. ``market`` other than "auto" is the account's own setting and wins. ValueError for a
    ticker of no known exchange."""
    exchange, _, code = with_exchange(ticker).partition(":")
    if exchange not in _MARKETS or not code:
        raise ValueError(f"no market for {ticker!r}")
    fund = exchange in ("ETF", "LOF", "REIT") or exchange == "SHA" and code[:1] == "5" or \
        exchange == "SHE" and code[:2] in ("15", "16", "18")
    return Listing(_MARKETS[exchange] if market in ("auto", "", None) else market, exchange, code,
                   "index" if exchange == "IDX" else "fund" if fund else "stock")


#: What Shanghai's code segments say by themselves, for when the lists are not there.
_SEGMENTS = {
    "fund20": (("587500", "587999"), ("588000", "588299"), ("588700", "589999")),
    "debt_or_gold": (("511000", "511999"), ("518000", "518999"), ("551000", "551999")),
    "cross_border": (("510900", "510900"), ("513000", "513999"), ("520500", "520999"), ("526000", "526999"))}


@lru_cache(maxsize=1)
def instrument_lists() -> Dict[Tuple[str, str], List[Tuple[str, str]]]:
    """{(class, exchange): [(first code, last code)]} of broker/instrument_lists.json; {} when it is not there."""
    try:
        data = json.loads((BROKER_FILES / "instrument_lists.json").read_text("utf8"))
    except FileNotFoundError:
        return {}
    out: Dict[Tuple[str, str], List[Tuple[str, str]]] = {}
    for part in data["lists"]:
        for code in part["codes"]:
            first, _, last = code.partition("-")
            out.setdefault((part["class"], part["exchange"]), []).append((first, last or first))
    return out


def in_list(item: Listing, name: str) -> bool:
    """Whether the instrument is in a class of the lists: fund20, debt_or_gold, cross_border, commodity_futures, hk_etf, hk_reit, hk_part_b."""
    exchange = {"SHA": "SSE", "SHE": "SZSE", "HKG": "HKEX"}.get(item.exchange) or ("SSE" if item.code[:1] == "5" else "SZSE")
    code = item.code.zfill(5) if exchange == "HKEX" else item.code
    spans = instrument_lists().get((name, exchange), []) or (_SEGMENTS.get(name, ()) if exchange == "SSE" else ())
    return any(len(first) == len(code) and first <= code <= last for first, last in spans)


def limit_class(item: Listing, stated: Optional[str] = None) -> str:
    """The daily limit that applies, by the code and what is ``stated``: main chinext star bse fund fund20 st none. Only the main board
    has another limit for its ST shares."""
    if item.market != CN or item.kind == "index" or stated == "none":
        return "none"
    if item.kind == "fund":
        return stated if stated in ("fund", "fund20") else "fund20" if in_list(item, "fund20") else "fund"
    board = "bse" if item.exchange == "BJ" or re.match(r"[48]|920", item.code) else \
        "star" if item.exchange == "SHA" and item.code[:3] in ("688", "689") else \
        "chinext" if item.exchange == "SHE" and item.code[:3] in ("300", "301", "302") else "main"
    if stated == "st":
        return "st" if board == "main" else board
    return stated if stated in ("main", "chinext", "star", "bse") else board


#: Mainland funds that can be sold on the day of their purchase, and since when.
_SAME_DAY = (("debt_or_gold", ""), ("cross_border", "2015-01-19"), ("commodity_futures", "2020-01-20"))


def sold_same_day(item: Listing, day: str, stated: Optional[bool] = None) -> bool:
    """Whether shares bought on ``day`` can be sold on it: everywhere but on the mainland, and there for funds of bonds, money, gold,
    commodities and foreign shares."""
    if item.market != CN or item.kind == "index":
        return True
    since = next((start for name, start in _SAME_DAY if item.kind == "fund" and in_list(item, name)), None)
    if since is not None and day < since:
        return False
    return since is not None if stated is None else stated


# ------------------------------------------------------------------ #
#  Dated rows
# ------------------------------------------------------------------ #

def in_force(rows: Sequence[Tuple[str, Any]], day: str) -> Any:
    """The value of the last row that began on or before ``day``; the first row's for an earlier day."""
    found = rows[0][1]                                     # (the limits of the main board and of funds have a row before their first)
    for start, value in rows:
        if start <= day:
            found = value
    return found


LIMITS = {
    "main": [("", None), ("1996-12-16", Decimal("0.10"))],
    "fund": [("", None), ("1996-12-16", Decimal("0.10"))],
    "st": [("1998-04-22", Decimal("0.05")), ("2026-07-06", Decimal("0.10"))],
    "chinext": [("2009-10-30", Decimal("0.10")), ("2020-08-24", Decimal("0.20"))],
    "star": [("2019-07-22", Decimal("0.20"))],
    "fund20": [("", None), ("1996-12-16", Decimal("0.10")), ("2020-08-24", Decimal("0.20"))],
    "bse": [("2021-11-15", Decimal("0.30"))],
}
#: New shares trade without a limit, or with one from the issue price, on their first days: class: [(listed on or after, number of days)].
FREE_DAYS = {
    "main": [("", 1), ("2023-04-10", 5)], "chinext": [("", 1), ("2020-08-24", 5)], "star": [("2019-07-22", 5)], "bse": [("2021-11-15", 1)]}

def _spread(*tops_and_ticks: str) -> List[Tuple[Decimal, Decimal]]:
    """A spread table from "highest price of the band / tick", the last band without an end."""
    return [(Decimal(top or "1e12"), Decimal(tick)) for top, _, tick in (text.partition("/") for text in tops_and_ticks)]


#: Hong Kong's spread tables by the day they began: shares and trusts, then exchange-traded funds since they have their own.
_HK_SHARES = [
    ("", _spread("0.25/0.001", "0.5/0.005", "2/0.01", "5/0.025", "30/0.05", "50/0.1", "100/0.25", "200/0.5", "1000/1", "/2.5")),
    ("2005-07-04", _spread("0.25/0.001", "0.5/0.005", "2/0.01", "5/0.025", "100/0.05", "200/0.1", "500/0.2", "1000/0.5", "2000/1", "5000/2", "/5")),
    ("2006-07-24", _spread("0.25/0.001", "0.5/0.005", "10/0.01", "20/0.02", "100/0.05", "200/0.1", "500/0.2", "1000/0.5", "2000/1", "5000/2", "/5")),
    ("2025-08-04", _spread("0.25/0.001", "0.5/0.005", "20/0.01", "50/0.02", "100/0.05", "200/0.1", "500/0.2", "1000/0.5", "2000/1", "5000/2", "/5")),
    ("2026-08-03", _spread("0.25/0.001", "10/0.005", "20/0.01", "50/0.02", "100/0.05", "200/0.1", "500/0.2", "1000/0.5", "2000/1", "5000/2", "/5"))]
_HK_FUNDS = [*(row for row in _HK_SHARES if row[0] < "2020-06-01"), ("2020-06-01", _spread(
    "1/0.001", "5/0.002", "10/0.005", "20/0.01", "100/0.02", "200/0.05", "500/0.1", "1000/0.2", "2000/0.5", "/1"))]


def tick_of(item: Listing, day: str, price: Decimal) -> Decimal:
    """The smallest step of a price near ``price``. A price that ends a band of Hong Kong's tables belongs to that band."""
    if item.market == HK:
        if in_list(item, "hk_part_b"):
            return Decimal("0.05")
        rows = in_force(_HK_FUNDS if in_list(item, "hk_etf") else _HK_SHARES, day)
        return next(tick for top, tick in rows if price <= top)
    if item.market == US:
        return Decimal("0.0001") if price < 1 and day >= "2006-01-31" else CENT
    return Decimal("0.001") if item.kind == "fund" else CENT


# ------------------------------------------------------------------ #
#  Lots
# ------------------------------------------------------------------ #

class Lots(NamedTuple):
    """Purchases are ``least`` shares, then steps of ``step``."""
    least: int
    step: int

    def buy(self, shares: Union[int, Decimal]) -> int:
        """The largest purchase of at most ``shares``."""
        whole = int(number(shares).to_integral_value(rounding=ROUND_FLOOR))
        return 0 if whole < self.least else self.least + (whole - self.least) // self.step * self.step

    def can_sell(self, shares: int, held: int) -> bool:
        """Everything; or whole trading units; or, with fixed lots, the odd shares all at once, alone or with whole lots."""
        if not 0 < shares <= held:
            return False
        if shares == held:
            return True
        if self.least == self.step:
            return shares % self.step in (0, held % self.step)
        return shares >= self.least

    def part_of_sale(self, most: Decimal, held: int, wanted: int) -> int:
        """The largest sale of at most ``most`` whose rest (of ``wanted``) can still be sold; 0 when there is none."""
        room = min(wanted, int(most.to_integral_value(rounding=ROUND_FLOOR)))
        if self.least == self.step:
            whole = room // self.step * self.step
            odd = held % self.step
            tries = {whole, whole - self.step, whole + odd, whole + odd - self.step}
        else:
            tries = {room, min(room, wanted - self.least)}
        return max((part for part in tries if part <= room and self.can_sell(part, held)
                    and (part == wanted or self.can_sell(wanted - part, held - part))), default=0)

    def after_event(self, shares: int, held: int) -> int:
        """A sale of ``shares`` as the largest legal one of at most that many out of ``held``."""
        if shares >= held:
            return held
        if self.least != self.step:
            return shares if shares >= self.least else 0
        whole, odd = shares // self.step * self.step, held % self.step
        with_odd = (shares - odd) // self.step * self.step + odd if odd and shares >= odd else 0
        return max(whole, with_odd)


def lots_of(item: Listing, stated: Optional[int]) -> Lots:
    """``stated`` is the board lot of a Hong Kong stock; the mainland's lots follow from the code."""
    if item.market == HK:
        return Lots(stated or 100, stated or 100)
    if item.market == US:
        return Lots(1, 1)
    kind = limit_class(item) if item.kind == "stock" else ""
    return Lots(200, 1) if kind == "star" else Lots(100, 1) if kind == "bse" else Lots(100, 100)


# ------------------------------------------------------------------ #
#  Fees, dividend tax and interest
# ------------------------------------------------------------------ #

_ROUNDING: Dict[str, Callable[[Decimal], Decimal]] = {
    "cent_half_up": half_up, "cent_up": lambda value: up(value, CENT), "dollar_up": lambda value: up(value, ONE)}

#: Hong Kong's exchange-traded funds and real estate trusts are free of stamp duty, since when: for a table that does not say it.
_STAMP_FREE = {"hk_etf": "2015-02-13", "hk_reit": "2024-12-21"}


@lru_cache(maxsize=1)
def fee_table() -> Dict[str, Any]:
    return json.loads((BROKER_FILES / "fee_schedules.json").read_text("utf8"))


class Fees:
    """The costs of one fill: commission of the account, taxes and levies of the dated table, each rounded by itself."""

    def __init__(self, item: Listing, config: Mapping[str, Any], table: Optional[Mapping[str, Any]], stamp_exempt: Optional[bool]):
        table = table if table is not None else fee_table()
        usual = (table.get("commission_defaults") or {}).get(item.market) or {"rate": "0", "min": "0"}
        asked = {"buy": config.get("commission_buy"), "sell": config.get("commission_sell")}
        self.rates = {side: number(usual["rate"] if isinstance(usual["rate"], (int, float)) else Decimal(usual["rate"]))
                      if value is None else number(value) for side, value in asked.items()}
        least = config.get("min_commission")
        self.least = half_up(Decimal(str(usual["min"])) if least is None else number(least))
        kind = item.kind if item.market == CN or item.kind == "index" else "stock"
        self.parts: List[Tuple[str, Tuple[str, ...], List[Tuple[str, Decimal]], Callable[[Decimal], Decimal]]] = []
        for name, part in ((table.get("markets") or {}).get(item.market) or {}).get("components", {}).items():
            rows = sorted((row["from"], Decimal(str(row["rate"]))) for row in part["rows"])
            if name == "stamp_duty" and item.market == HK and stamp_exempt is not False:
                group = next((name for name in _STAMP_FREE if in_list(item, name)), "hk_etf" if stamp_exempt else None)
                stated = (part.get("exemptions") or {}).get(group)
                free = stated["from"] if stated else _STAMP_FREE.get(group)
                rows = [row for row in rows if row[0] < free] + [(free, ZERO)] if free else rows
            if kind in part["applies_to"]:
                self.parts.append((name, tuple(part["sides"]), rows, _ROUNDING[part.get("rounding", "cent_half_up")]))

    def of(self, side: str, shares: int, price: Decimal, day: str) -> Dict[str, Decimal]:
        """{name: amount}, without the parts that are 0."""
        amount = shares * price
        out = {"commission": max(half_up(amount * self.rates[side]), self.least)}
        for name, sides, rows, rounded in self.parts:
            if side in sides:
                out[name] = rounded(amount * in_force(rows, day))
        return {name: value for name, value in out.items() if value}

    def total(self, side: str, shares: int, price: Decimal, day: str) -> Decimal:
        return sum(self.of(side, shares, price, day).values(), ZERO)


def months_later(day: str, months: int) -> str:
    """The same day ``months`` later, or the last one of a shorter month."""
    start = date.fromisoformat(day)
    year, month = divmod(start.year * 12 + start.month - 1 + months, 12)
    return date(year, month + 1, min(start.day, calendar.monthrange(year, month + 1)[1])).isoformat()


def flat_tax_rate(recorded: str) -> Decimal:
    """Mainland stocks, by the record date: until the end of 2012 every private holder got the dividend less this share, however long
    he had held (20 %, since 2005-06-13 half of it)."""
    return Decimal("0.2") if recorded < "2005-06-13" else Decimal("0.1") if recorded < "2013-01-01" else ZERO


def holding_tax_rate(bought: str, sold: str, recorded: str) -> Decimal:
    """Mainland stocks, dividends recorded since 2013: 20 % when the shares are sold within a calendar month of their purchase, 10 %
    within a year, then nothing (5 % for those recorded until 2015-09-07)."""
    if sold <= months_later(bought, 1):
        return Decimal("0.2")
    if sold <= months_later(bought, 12):
        return Decimal("0.1")
    return Decimal("0.05") if "2013-01-01" <= recorded <= "2015-09-07" else ZERO


CashRates = Union[Mapping[str, Sequence[Tuple[str, Any]]], Callable[[str, str], float], None]


@lru_cache(maxsize=1)
def cash_table() -> Optional[Dict[str, List[Tuple[str, Decimal]]]]:
    """{currency: [(from, yearly rate)]} of broker/cash_rates.json; None when it is not there."""
    try:
        data = json.loads((BROKER_FILES / "cash_rates.json").read_text("utf8"))
    except FileNotFoundError:
        return None
    found = data.get("currencies", data)
    return {name: sorted((row["from"], Decimal(str(row["rate"]))) for row in (part["rows"] if isinstance(part, Mapping) else part))
            for name, part in found.items() if isinstance(part, (Mapping, list)) and (part.get("rows") if isinstance(part, Mapping) else part)}


def cash_rate(setting: Any, currency: str, day: str, table: CashRates = None) -> Optional[Decimal]:
    """The yearly rate that idle cash earns from the close of ``day``; None when the table of the market's rates is not known."""
    if setting != "market":
        return number(setting or 0)
    if callable(table):
        return number(table(currency, day))
    rows = (table if table is not None else cash_table() or {}).get(currency)
    return number(in_force([(start, rate) for start, rate in rows], day)) if rows else None
