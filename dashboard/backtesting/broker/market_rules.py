"""Market rules the simulated broker needs, chosen from the instrument (and the date).

Pure functions; the only file read is instrument_lists.json, once: the code
segments and fund lists of the exchanges. The dated numbers stand in tables here,
each row with the notice it comes from. ``facts`` (contracts.InstrumentFacts) is
what is known about an instrument beyond its code; a stated fact wins over the
code, None leaves the decision to the code and the lists.

Every rule is derived from the canonical instrument,
never from the symbol text as typed: ``listing()`` resolves the symbol once
through ``data.symbols.resolve()`` (cached per symbol text), so SH600519,
SH:600519, SSE:600519, 600519.SH and SHA:600519 get the same lots, limits,
T+1 and fees, and so do 0700, 0700.HK, HKEX:00700 and HKG:00700.

A-share forms that resolve() does not route yet keep their board rules from
the text: BSE codes (4xxxxx, 8xxxxx, 920xxx, BJ:, .BJ), LOFs, listed REITs and
closed-end funds (LOF:, REIT:, SSE 50x/52x, SZSE 16x/18x), and US symbols
written with another US exchange prefix (ARCA:, BATS:). Any other symbol that
does not resolve raises ``SymbolError``: there is no fallback to US rules. An
explicitly configured market (BrokerConfig.market) still wins over the symbol.
The demo's invented tickers (SHA:DEMO, HKG:DEMO, NASDAQ:DEMO ...) are stocks of
their exchange and never go through resolve().

Not modelled, because neither the code nor the date tells it: the first day of a
delisting period or after a re-listing (no limit), whether a share was ST or had
not finished the 2005 share reform (5%; only its locked days are found, see
st_limits), and the 30% first day of listed REITs.
"""
from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from backtesting.contracts import InstrumentFacts
from backtesting.data import symbols as _symbols
from backtesting.data.symbols import SymbolError
from core.texts import msg

A_SHARE, HK, US = "a_share", "hk", "us"
STOCK, FUND, INDEX = "stock", "fund", "index"

_US_PREFIXES = ("NASDAQ:", "NYSE:", "AMEX:", "ARCA:", "BATS:", "US:")
_A_PREFIXES = ("SHA:", "SHE:", "BJ:", "ETF:", "LOF:", "REIT:", "IDX:")
_A_SUFFIXES = (".SS", ".SZ", ".SH", ".BJ")
_EXCHANGES = {"SHA": "SSE", "SHE": "SZSE", "HKG": "HKEX", "US": "US"}
_MARKETS = {"CN": A_SHARE, "HK": HK, "US": US}
_KINDS = {_symbols.ETF: FUND, _symbols.INDEX: INDEX}
_DEMO = re.compile(r"(SHA|SHE|HKG|NASDAQ|NYSE|US):(DEMO[A-Z0-9]*)")      # the demo portfolio's invented tickers
_DEMO_MARKETS = {"SHA": A_SHARE, "SHE": A_SHARE, "HKG": HK}


@dataclass(frozen=True)
class Listing:
    """The instrument behind a symbol, as far as the trading rules need it."""
    ticker: str      # canonical ticker (SHA:600519), or the upper-cased text of a form resolve() does not route
    market: str      # a_share / hk / us
    exchange: str    # SSE / SZSE / BSE / HKEX / US; "" when not known
    code: str        # 600519 / 00700 / AAPL / 000300
    kind: str        # stock / fund / index


def listing(symbol) -> Listing:
    """The canonical instrument of `symbol` (see the module docstring).

    Raises SymbolError when the symbol cannot be resolved to a market.
    """
    if isinstance(symbol, _symbols.Symbol):
        symbol = symbol.ticker
    return _listing(str(symbol).strip())


@lru_cache(maxsize=4096)
def _listing(text: str) -> Listing:
    demo = _DEMO.fullmatch(text.upper())
    if demo:
        exchange, code = demo.groups()
        market = _DEMO_MARKETS.get(exchange, US)
        return Listing(f"US:{code}" if market == US else f"{exchange}:{code}", market, _EXCHANGES.get(exchange, "US"), code, STOCK)
    try:
        sym = _symbols.resolve(text)
    except SymbolError as exc:
        found = _unrouted_listing(text)
        if found is None:
            raise SymbolError(
                msg("无法确定 {text} 属于哪个市场, 不能套用整手、涨跌停、T+1 和费用规则 ({exc})", text=f"{text!r}", exc=exc)) from None
        return found
    return Listing(sym.ticker, _MARKETS[sym.market], _EXCHANGES.get(sym.exchange, ""), sym.code,
                   _KINDS.get(sym.kind, STOCK))


def _unrouted_listing(text: str) -> Optional[Listing]:
    """Listing of an A-share BSE/fund form or a US exchange prefix that resolve() rejects, else None."""
    value = text.upper()
    if value.startswith(_US_PREFIXES):
        code = value.split(":", 1)[1].strip()
        return Listing(value, US, "US", code, STOCK) if re.fullmatch(r"[A-Z][A-Z0-9.\-]{0,11}", code) else None
    if not re.fullmatch(r"(?:(?:SHA|SHE|BJ|LOF|REIT):)?\d{6}(?:\.(?:SS|SH|SZ|BJ))?", value):
        return None
    if value.startswith(("SHA:", "SHE:")) and value.endswith(_A_SUFFIXES):
        return None
    code, exchange = _digits(value), _text_exchange(value)
    if exchange == "BSE" or (exchange == "" and (code.startswith(("4", "8")) or code.startswith("920"))):
        return Listing(value, A_SHARE, "BSE", code, STOCK)
    if _text_is_fund(value, code, exchange):
        return Listing(value, A_SHARE, exchange, code, FUND)
    if exchange in ("", "SZSE") and code.startswith("302"):
        return Listing(value, A_SHARE, "SZSE", code, STOCK)     # ChiNext, in use since 2025-02-17 (302132)
    return None                     # index ranges, B shares, codes on the wrong exchange: not guessed


def _info(symbol, market: str = "auto") -> Listing:
    """listing(symbol); with an explicit market, an unresolvable symbol is taken as a stock of that market."""
    if market in ("auto", "", None):
        return listing(symbol)
    try:
        return listing(symbol)
    except SymbolError:
        text = str(symbol).strip().upper()
        return Listing(text, market, "", _digits(text), STOCK)


def listing_key(symbol, market: str = "auto") -> str:
    """One key per listed instrument, whatever form the symbol was written in:
    600000, SHA:600000 and 600000.SH all give SHA:600000 (the canonical ticker; the
    upper-cased text for a form resolve() does not route)."""
    return _info(symbol, market).ticker


def market_for(symbol: str, configured: str = "auto") -> str:
    """a_share / hk / us. An explicit configured market wins over the symbol."""
    if configured != "auto":
        return configured
    return listing(symbol).market


def _digits(symbol: str) -> str:
    return "".join(re.findall(r"\d", str(symbol)))


def _text_exchange(value: str) -> str:
    """SSE / SZSE / BSE when the text names one, else ''."""
    if value.startswith("SHA:") or value.endswith((".SS", ".SH")):
        return "SSE"
    if value.startswith("SHE:") or value.endswith(".SZ"):
        return "SZSE"
    if value.startswith("BJ:") or value.endswith(".BJ"):
        return "BSE"
    return ""


def _text_is_fund(value: str, code: str, exchange: str) -> bool:
    """Exchange-traded fund code (ETF, LOF, listed REIT, closed-end fund) on SSE/SZSE.

    - symbols written with the ETF:, LOF: or REIT: prefixes;
    - SSE codes starting with 5 (50x closed-end funds and LOFs, 501/502 LOFs,
      508 public REITs, 51x/52x/56x ETFs, 588/589 STAR-market ETFs), unless the
      symbol names another exchange (SHE:, .SZ, BJ:);
    - SZSE codes starting with 15, 16 or 18 (159 ETFs, 16x LOFs, 180 public
      REITs, 184 closed-end funds), unless the symbol names SSE (SHA:, .SS, .SH),
      where 15x/16x/18x are bond codes.
    """
    if value.startswith(("ETF:", "LOF:", "REIT:")):
        return True
    if len(code) != 6:
        return False
    if exchange not in ("SZSE", "BSE") and code.startswith("5"):
        return True
    if exchange not in ("SSE", "BSE") and code.startswith(("15", "16", "18")):
        return True
    return False


def _exchange(symbol, market: str = "auto") -> str:
    """SSE / SZSE / BSE of an A-share instrument, else ''."""
    exchange = _info(symbol, market).exchange
    return exchange if exchange in ("SSE", "SZSE", "BSE") else ""


def is_a_share_fund(symbol: str, market: str = "auto") -> bool:
    """Exchange-traded fund (ETF, LOF, listed REIT, closed-end fund) on SSE/SZSE."""
    info = _info(symbol, market)
    return info.market == A_SHARE and info.kind == FUND


def instrument_kind(symbol: str, market: str = "") -> str:
    """stock / fund / index. Indices of every market are told apart; among
    tradable instruments only A-share funds are: HK and US ETFs resolve as
    stocks (hk_class tells the Hong Kong ones, for stamp duty and ticks)."""
    info = _info(symbol, market or "auto")
    if info.kind == INDEX:
        return INDEX
    market = market or info.market
    if market != A_SHARE:
        return STOCK
    return FUND if info.kind == FUND else STOCK


def price_tick(symbol: str, market: str = "auto") -> Decimal:
    """Quote tick of an SSE/SZSE instrument: 0.001 for funds, 0.01 otherwise.

    Fund rules as in _text_is_fund (per the SSE and SZSE fund trading rules).
    Everything else, including all stocks and BSE codes, uses 0.01. Not covered:
    bonds, convertible bonds and repos (their 0.001 tick and different limit rules
    are not modelled) and B shares (not accepted).
    """
    return Decimal("0.001") if is_a_share_fund(symbol, market) else Decimal("0.01")


# HK minimum spreads: (from, ((prices up to and including, tick), ...)), the last band has no upper end.
# Shares and REITs (part A of the spread table, second schedule of the Rules of the Exchange):
#   before 2005-07-04, from 2005-07-04 (phase 1) and from 2006-07-24 (phase 2A): HKEX consultation paper of June 2024,
#     appendix I; the day of phase 2A also in https://www.hkex.com.hk/News/News-Release/2006/0607182news?sc_lang=en;
#     the day of phase 1 was read in a search summary of HKEX's annual report 2005 only, but the prices paid confirm it;
#   2025-08-04 and 2026-08-03: https://www.hkex.com.hk/Services/Trading/Securities/Overview/Trading-Mechanism/Reduction-of-Minimum-Spreads
#     and the present schedule https://www.hkex.com.hk/-/media/HKEX-Market/Services/Rules-and-Forms-and-Fees/Rules/SEHK/Securities/Rules/Sch_2_eng.pdf
# Exchange-traded funds, leveraged and inverse products (part D): circular ETP/004/20 of 2020-05-18, from 2020-06-01, not
#   touched by the changes of 2025 and 2026; part A before.
# Funds of bonds and money market paper that HKEX's list puts under part B (hk_part_b of instrument_lists.json): 0.05 at every
#   price. No day of a change was found: the prices of eight of them are on it since their listing, the oldest since 2005.
# Checked on 2026-12-25 with 4,960 real prices of the two weeks before and after each change: all lie on these ticks, and
#   after each change there are prices that the ticks before it did not allow.
def _bands(text: str) -> Tuple[Tuple[Decimal, Decimal], ...]:
    return tuple((Decimal(top), Decimal(tick)) for top, tick in (band.split(":") for band in text.split()))


HK_SPREADS = [
    (date(1986, 4, 2), _bands("0.25:0.001 0.5:0.005 2:0.01 5:0.025 30:0.05 50:0.1 100:0.25 200:0.5 1000:1 Infinity:2.5")),
    (date(2005, 7, 4), _bands("0.25:0.001 0.5:0.005 2:0.01 5:0.025 100:0.05 200:0.1 500:0.2 1000:0.5 2000:1 5000:2 Infinity:5")),
    (date(2006, 7, 24), _bands("0.25:0.001 0.5:0.005 10:0.01 20:0.02 100:0.05 200:0.1 500:0.2 1000:0.5 2000:1 5000:2 Infinity:5")),
    (date(2025, 8, 4), _bands("0.25:0.001 0.5:0.005 20:0.01 50:0.02 100:0.05 200:0.1 500:0.2 1000:0.5 2000:1 5000:2 Infinity:5")),
    (date(2026, 8, 3), _bands("0.25:0.001 10:0.005 20:0.01 50:0.02 100:0.05 200:0.1 500:0.2 1000:0.5 2000:1 5000:2 Infinity:5")),
]
HK_FUND_SPREADS = [
    *(row for row in HK_SPREADS if row[0] < date(2020, 6, 1)),
    (date(2020, 6, 1), _bands("1:0.001 5:0.002 10:0.005 20:0.01 100:0.02 200:0.05 500:0.1 1000:0.2 2000:0.5 Infinity:1")),
]
HK_PART_B_TICK = Decimal("0.05")
# US: a cent; below one dollar 0.0001 (Rule 612 of Regulation NMS, in force since 2006-01-31,
# https://www.sec.gov/divisions/marketreg/subpenny612faq.htm). The rule is about quotes: a trade can print between two
# ticks. Quotes of half a cent for some shares above one dollar are put off to November 2027 (SEC release 34-105656).
US_CENT = Decimal("0.01")
US_BELOW_A_DOLLAR = [(date(1900, 1, 1), US_CENT), (date(2006, 1, 31), Decimal("0.0001"))]


def tick_size(symbol: str, day, price, facts: Optional[InstrumentFacts] = None, *, market: str = "auto") -> float:
    """The smallest step of a price near `price` on `day`: mainland funds 0.001 and the rest 0.01 (articles 3.3.11 of the SSE
    and SZSE rules, 3.3.10 of the BSE's), Hong Kong and the US by the dated tables above.

    A price that ends a band (exactly 20.00) belongs to that band. An unknown day has the latest rule. ValueError without a
    price where the tick depends on it. `facts` is taken like everywhere here, but nothing in it decides a tick today."""
    where = market_for(symbol, market)
    if where == A_SHARE:
        return float(price_tick(symbol, market))
    value = _price(price)
    if value is None:
        raise ValueError(f"the tick of {symbol} depends on the price, which must be above 0, got {price!r}")
    when = _as_date(day)
    if where == US:
        return float(US_CENT if value >= 1 else in_force(US_BELOW_A_DOLLAR, when))
    group = listed_as(_info(symbol, market), HK_PART_B, HK_ETF)
    if group == HK_PART_B:
        return float(HK_PART_B_TICK)
    rows = HK_FUND_SPREADS if group == HK_ETF else HK_SPREADS
    bands = in_force(rows, when) or rows[0][1]
    return float(next(tick for top, tick in bands if value <= top))


def _price(value) -> Optional[Decimal]:
    """The price as it is written (9.3, not its binary neighbour); None when it is missing, not finite or not above 0."""
    if value is None:
        return None
    number = value if isinstance(value, Decimal) else Decimal(repr(float(value)))
    return number if number.is_finite() and number > 0 else None


# ------------------------------------------------------------------ #
#  The exchanges' lists and dated rows
# ------------------------------------------------------------------ #

LISTS_FILE = Path(__file__).with_name("instrument_lists.json")
DEBT_OR_GOLD, COMMODITY_FUTURES, CROSS_BORDER = "debt_or_gold", "commodity_futures", "cross_border"
HK_ETF, HK_REIT, HK_PART_B = "hk_etf", "hk_reit", "hk_part_b"


@lru_cache(maxsize=1)
def _lists() -> Dict[Tuple[str, str], Tuple[frozenset, tuple]]:
    """{(class, exchange): (single codes, ((first, last), ...))} of instrument_lists.json."""
    found: Dict[Tuple[str, str], Tuple[set, list]] = {}
    for row in json.loads(LISTS_FILE.read_text(encoding="utf-8"))["lists"]:
        single, spans = found.setdefault((row["class"], row["exchange"]), (set(), []))
        for code in row["codes"]:
            first, _, last = code.partition("-")
            spans.append((first, last)) if last else single.add(first)
    return {key: (frozenset(single), tuple(spans)) for key, (single, spans) in found.items()}


def listed_as(info: Listing, *classes: str) -> Optional[str]:
    """The first of `classes` whose list of the instrument's own exchange holds its code, or None.
    A fund written without an exchange (LOF:162411) is looked up by its code: 5xxxxx is Shanghai's, the rest Shenzhen's."""
    exchange = info.exchange or ("SSE" if info.code.startswith("5") else "SZSE" if info.kind == FUND else "")
    for name in classes:
        single, spans = _lists().get((name, exchange), (frozenset(), ()))
        if info.code in single or any(len(info.code) == len(first) and first <= info.code <= last for first, last in spans):
            return name
    return None


def hk_class(symbol: str, market: str = "auto") -> Optional[str]:
    """hk_etf (exchange-traded funds, leveraged and inverse products), hk_reit, or None for any other security."""
    info = _info(symbol, market)
    return listed_as(info, HK_ETF, HK_REIT) if info.market == HK else None


def in_force(rows: Sequence[Tuple[date, Any]], day: Optional[date]) -> Any:
    """The value of the last of the dated `rows` that starts on or before `day`: the latest for an unknown day, None before the first."""
    if day is None:
        return rows[-1][1]
    return next((value for start, value in reversed(rows) if start <= day), None)


# ------------------------------------------------------------------ #
#  A-share boards
# ------------------------------------------------------------------ #

MAIN, CHINEXT, STAR, BSE = "main", "chinext", "star", "bse"
FUND20, ST, NO_LIMIT = "fund20", "st", "none"         # further limit classes (contracts.LIMIT_CLASSES)


def a_share_board(symbol: str, market: str = "auto") -> str:
    """main / chinext / star / bse for an A-share stock code.

    STAR: SSE 688xxx/689xxx. ChiNext: SZSE 300xxx/301xxx/302xxx. BSE: 4xxxxx, 8xxxxx
    (codes moved from the NEEQ select tier) and 920xxx (new BSE codes), or any
    symbol written BJ: / .BJ. Everything else is treated as a main-board code.
    """
    info = _info(symbol, market)
    digits = info.code if info.code.isdigit() else _digits(info.ticker)
    exchange = info.exchange if info.exchange in ("SSE", "SZSE", "BSE") else ""
    if exchange == "BSE":
        return BSE
    if len(digits) != 6:
        return MAIN
    if exchange == "" and (digits.startswith(("4", "8")) or digits.startswith("920")):
        return BSE
    if exchange in ("", "SSE") and digits.startswith(("688", "689")):
        return STAR
    if exchange in ("", "SZSE") and digits.startswith(("300", "301", "302")):
        return CHINEXT
    return MAIN


# ------------------------------------------------------------------ #
#  Lots
# ------------------------------------------------------------------ #

_EPS = 1e-9


@dataclass(frozen=True)
class LotRule:
    """Buy quantities: `minimum`, then steps of `step` shares.

    Sell quantities (valid_sell) follow the exchange rule that a balance smaller
    than the trading unit is sold in one order (余额不足 100 股的部分应当一次性申报
    卖出: article 3.3.8 of the SSE, SZSE and BSE trading rules; STAR 200: SSE 6.7):

    - board lot (minimum == step: A-share main board, ChiNext, funds, HK's
      assumed lot, an explicit lot_size): whole lots; or the entire odd
      remainder (position mod lot), alone or together with whole lots; or the
      whole position. Selling part of the odd remainder is not allowed.
    - minimum then single shares (STAR 200+1, BSE 100+1): at least `minimum`
      shares in steps of `step`; a balance below `minimum` only as the whole
      position.
    - US (1+1): any whole number of shares.

    Never a fraction of a share, except the whole position. Not modelled: the
    HK odd-lot market (an odd lot is sold with the rest or alone, like A-shares).
    """
    minimum: int
    step: int
    assumed: bool = False
    note: str = ""

    def round_buy(self, quantity) -> int:
        wanted = int(math.floor(float(quantity) + _EPS))
        if wanted < self.minimum:
            return 0
        return self.minimum + (wanted - self.minimum) // self.step * self.step

    def _odd(self, position) -> int:
        """The part of `position` that only sells in one order with the rest of it."""
        held = int(math.floor(float(position) + _EPS))
        if self.minimum == self.step:
            return held % self.step
        return held if held < self.minimum else 0

    def valid_sell(self, quantity, position) -> bool:
        """Is selling `quantity` out of `position` allowed (see the class docstring)?"""
        q, held = float(quantity), float(position)
        if not q > _EPS or q > held + _EPS:
            return False
        if abs(q - held) <= _EPS:
            return True                                   # the whole position
        if abs(q - round(q)) > _EPS:
            return False                                  # no fractional shares
        whole = int(round(q))
        if whole >= self.minimum and (whole - self.minimum) % self.step == 0:
            return True                                   # whole trading units
        odd = self._odd(position)
        if self.minimum == self.step and odd and whole >= odd:
            return (whole - odd) % self.step == 0         # the entire odd remainder (+ whole lots)
        return False

    def round_sell(self, quantity, position):
        """Largest valid sell of at most `quantity` out of `position` (0 if none). A quantity below 0 is a purchase beside that
        position: whole lots of it, below 0 as well."""
        if float(quantity) < 0:
            return -self.round_buy(-float(quantity))
        if float(quantity) >= float(position) - _EPS:
            return position
        candidates = [self.round_buy(quantity)]
        odd = self._odd(position)
        if self.minimum == self.step and odd and float(quantity) + _EPS >= odd:
            candidates.append(odd + int(math.floor((float(quantity) - odd) / self.step + _EPS)) * self.step)
        valid = [q for q in candidates if q > 0 and self.valid_sell(q, position)]
        return max(valid, default=0)

    def partial_sell(self, cap, position, wanted):
        """Largest fill of at most `cap` for a valid sell of `wanted` out of
        `position` that leaves a valid rest (wanted - fill out of position - fill)."""
        if float(cap) >= float(wanted) - _EPS:
            return wanted
        candidates = {self.round_sell(cap, position), self.round_buy(cap)}
        if self.minimum > self.step:
            candidates.add(self.round_buy(min(float(cap), float(wanted) - self.minimum)))
        fits = [q for q in candidates
                if q > 0 and self.valid_sell(q, position) and self.valid_sell(float(wanted) - q, float(position) - q)]
        return max(fits, default=0)


HK_LOT_NOTE = msg("港股每手股数因股票而异（100 至数千股），没有查到，先按 100 股，请填上实际的每手股数")


def lot_rule(symbol: str, market: str = "auto", override: Optional[int] = None,
             facts: Optional[InstrumentFacts] = None) -> LotRule:
    """Lot rule of a symbol. An explicit override is one fixed lot size.

    - A-share main board, ChiNext, funds: 100 shares (article 3.3.8 of the SSE and
      SZSE trading rules; the versions of 2026-07-06 keep it).
    - STAR (688/689): at least 200 shares, then 1-share steps (SSE article 6.7).
    - BSE: at least 100 shares, then 1-share steps (BSE article 3.3.8).
    - HK: the exchange sets a lot per stock. facts.lot when it is stated, else 100,
      assumed and flagged. It is one number, true on facts.lot_as_of: issuers change
      lots, and from 2026-11-16 on HKEX moves all of them to eight standard sizes
      (HKEX board lot conclusions of June 2026), so earlier and later lots can differ.
    - US: single shares.

    facts.lot counts for Hong Kong only: 200 stated for a STAR stock is its minimum,
    not its step.
    """
    if override is not None:
        return LotRule(int(override), int(override))
    market = market_for(symbol, market)
    if market == US:
        return LotRule(1, 1)
    if market == HK:
        if facts is None or facts.lot is None or facts.lot_source == "assumed":
            lot = facts.lot if facts is not None and facts.lot else 100
            return LotRule(lot, lot, assumed=True, note=HK_LOT_NOTE)
        note = msg("每手 {lot} 股，来自腾讯财经 {day} 的报价；每手股数会调整，更早或更晚的日期可能不同", lot=facts.lot,
                   day=facts.lot_as_of) if facts.lot_as_of else ""
        return LotRule(facts.lot, facts.lot, note=note)
    if instrument_kind(symbol, market) == STOCK:
        board = a_share_board(symbol, market)
        if board == STAR:
            return LotRule(200, 1)
        if board == BSE:
            return LotRule(100, 1)
    return LotRule(100, 100)


# ------------------------------------------------------------------ #
#  Daily price limits
# ------------------------------------------------------------------ #

# (effective from, daily limit as a fraction of the previous close), per limit class.
#   main board, funds: 10% since 1996-12-16 (SSE and SZSE; the present text is article 3.3.13 of both trading rules);
#   ST and *ST of the main board: 5% (SZSE trading rules of 2012, 3.3.15; since the first ST shares of April 1998, start not
#     looked up), 10% from 2026-07-06, last day of the old rule 2026-07-03
#     (https://www.sse.com.cn/aboutus/mediacenter/hotandd/c/c_20260424_10816474.shtml; SZSE rules of 2026, 10.9);
#   ChiNext: 10% from its opening on 2009-10-30, 20% from 2020-08-24, ST shares included (SZSE special rules for ChiNext,
#     Shenzhengshang 2020 No. 515, 2.1; the day: http://www.szse.cn/aboutus/trends/news/t20200814_580660.html);
#   STAR: 20% from its opening on 2019-07-22, ST shares included (SSE rules 6.6);
#   funds of 20%-limit shares only (instrument_lists.json): 20% from 2020-08-24 (the same special rules, 2.9; SSE rules 6.6);
#   BSE: 30% from its opening on 2021-11-15 (BSE rules 3.3.11, https://www.bse.cn/jygl_list/200028217.html); the NEEQ select
#     tier the 8xxxxx/4xxxxx codes came from had 30% from 2020-07-27 (not looked up).
LIMIT_TABLE = {
    MAIN: [(date(1996, 12, 16), 0.10)],
    FUND: [(date(1996, 12, 16), 0.10)],
    ST: [(date(1998, 4, 22), 0.05), (date(2026, 7, 6), 0.10)],
    CHINEXT: [(date(2009, 10, 30), 0.10), (date(2020, 8, 24), 0.20)],
    STAR: [(date(2019, 7, 22), 0.20)],
    FUND20: [(date(1996, 12, 16), 0.10), (date(2020, 8, 24), 0.20)],
    BSE: [(date(2021, 11, 15), 0.30)],
}

# (listed on or after, (days from the listing on with a rule of their own, the limits of those days: (up, down) as fractions
# of the ISSUE price, or None: no limit)), per board. It is the day of listing that counts: a share listed under the older
# rule keeps it. Funds have no such days.
#   main board and ChiNext, first day: no limit (SZSE trading rules of 2012, 3.3.17); then at most 144% and at least 64% of the
#     issue price: in Shanghai from 2013-12-13 (http://www.sse.com.cn/aboutus/mediacenter/hotandd/c/c_20150912_3988714.shtml,
#     renewed on 2014-06-13 as Shangzhengfa 2014 No. 37), in Shenzhen from 2014-06-13
#     (http://www.szse.cn/aboutus/trends/news/t20140613_518480.html). Before that Shenzhen halted a share instead: most of its
#     first days of January 2014 went above 144%, up to 146%;
#   first five days without a limit: STAR from its opening (SSE rules 6.6), ChiNext from 2020-08-24 (special rules 2.1), main
#     board from the first listing under the registration system (SSE notice Shangzhengfa 2023 No. 32), which was 2023-04-10
#     (https://www.csrc.gov.cn/shanghai/c105566/c7402810/content.shtml);
#   BSE: the first day (BSE rules 3.3.12).
SHENZHEN_MAIN = "main_szse"
NEW_LISTINGS = {
    MAIN: [(date(1996, 12, 16), (1, None)), (date(2013, 12, 13), (1, (0.44, 0.36))), (date(2023, 4, 10), (5, None))],
    SHENZHEN_MAIN: [(date(1996, 12, 16), (1, None)), (date(2014, 6, 13), (1, (0.44, 0.36))), (date(2023, 4, 10), (5, None))],
    CHINEXT: [(date(2009, 10, 30), (1, None)), (date(2014, 6, 13), (1, (0.44, 0.36))), (date(2020, 8, 24), (5, None))],
    STAR: [(date(2019, 7, 22), (5, None))],
    BSE: [(date(2021, 11, 15), (1, None))],
}
_NEW_DAYS = max(days for rows in NEW_LISTINGS.values() for _, (days, _) in rows)       # after them no rule asks for the listing

# Whether a stock was ST on a past day is not known: no source the backtester asks has the names of the past. What can be seen
# is a day with one price (open = high = low = close) that is exactly the 5% limit, the previous close x 1.05 or x 0.95 half up
# to the cent. Until 2026-07-03 a main-board share with such a day is taken for ST (or one that had not finished the reform of
# 2005, whose limit was 5% too) and that day for locked. The cent matters: 1.88 -> 1.97 is a limit day and 4.79%, 4.98 -> 5.23
# is one and 5.02%. An ST day with more than one price looks like any other and is treated like one of a 10% share.


def _as_date(value) -> Optional[date]:
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if hasattr(value, "to_pydatetime"):
        return value.to_pydatetime().date()
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


def limit_board(symbol: str, market: str = "auto", facts: Optional[InstrumentFacts] = None) -> Optional[str]:
    """Key of LIMIT_TABLE for the symbol, or None when no daily limit applies.

    facts.limit_class wins over the code; "st" only on the main board (ST shares of
    ChiNext, STAR and the BSE have the limit of their board). It is one word for all
    days: say "st" only for days on which the stock was one."""
    market = market_for(symbol, market)
    if market != A_SHARE:
        return None
    kind = instrument_kind(symbol, market)
    if kind == INDEX:
        return None
    stated = facts.limit_class if facts is not None else None
    if stated == NO_LIMIT:
        return None
    if kind == FUND:
        return stated if stated in (FUND, FUND20) else listed_as(_info(symbol, market), FUND20) or FUND
    board = a_share_board(symbol, market)
    if stated == ST:
        return ST if board == MAIN else board
    return stated if stated in (MAIN, CHINEXT, STAR, BSE) else board


def price_limit_pct(symbol: str, when=None, market: str = "auto", facts: Optional[InstrumentFacts] = None) -> Optional[float]:
    """Daily limit in force on `when` (the latest rule for an unknown date). None:
    no limit, as on the main board and for funds before 1996-12-16; a board's
    first rule before the board opened. The first days after a listing are not
    looked at: price_limits does."""
    board = limit_board(symbol, market, facts)
    if board is None:
        return None
    rows = LIMIT_TABLE[board]
    pct = in_force(rows, _as_date(when))
    if pct is None and board not in (MAIN, FUND, FUND20):
        return rows[0][1]
    return pct


def price_limits(symbol: str, day, reference, *, facts: Optional[InstrumentFacts] = None,
                 trading_day_no: Optional[int] = None, market: str = "auto") -> Optional[Tuple[float, float]]:
    """(highest, lowest) price allowed on `day`, on the tick; None when the day has no limit.

    reference       the previous close as the exchange shows it: on an ex-date the
                    reference price (SSE 4.3.3, SZSE 4.4.3). None, NaN or 0 (the first
                    bar of the data): nothing to start from, so None
    trading_day_no  1 on the day of listing, 2 on the next session ... None: not
                    known; then facts.listed tells it by the weekdays since then;
                    without either the day is an ordinary one
    On the first day of a main-board or ChiNext share listed from 2013-12-13 (Shenzhen
    2014-06-13) until the registration system, `reference` must be the ISSUE price
    (+44% / -36%).

    limit = reference x (1 +/- percentage), half up to the tick, at least one tick away
    from the reference and never below one tick (SSE 3.3.13, 3.3.17; SZSE 3.3.14, 3.3.19).
    """
    board, start = limit_board(symbol, market, facts), _price(reference)
    if board is None or start is None:
        return None
    when = _as_date(day)
    up = down = price_limit_pct(symbol, when, market, facts)
    if up is None:
        return None
    number = _day_of_listing(when, trading_day_no, facts)
    rows = NEW_LISTINGS.get(SHENZHEN_MAIN if board == MAIN and _info(symbol, market).exchange == "SZSE" else board)
    if number is not None and rows:
        days, first = in_force(rows, _listed_on(when, number, facts)) or (0, None)
        if number <= days:
            if first is None:
                return None
            up, down = first
    tick = price_tick(symbol, market)
    return _limit_price(start, up, tick), _limit_price(start, -down, tick)


def st_limits(symbol: str, day, reference, *, facts: Optional[InstrumentFacts] = None, market: str = "auto") -> Optional[Tuple[float, float]]:
    """(highest, lowest) price of `day` if the share was ST without anybody saying so; None when it cannot have been."""
    start = _price(reference)
    if start is None or not st_pattern_applies(symbol, day, market, facts):
        return None
    share, tick = in_force(LIMIT_TABLE[ST], _as_date(day)), price_tick(symbol, market)
    return _limit_price(start, share, tick), _limit_price(start, -share, tick)


def _limit_price(reference: Decimal, change: float, tick: Decimal) -> float:
    price = (reference * (1 + Decimal(str(change)))).quantize(tick, rounding=ROUND_HALF_UP)
    if abs(price - reference) < tick:
        price = (reference + (tick if change > 0 else -tick)).quantize(tick, rounding=ROUND_HALF_UP)
    return float(max(price, tick))


def _day_of_listing(when: Optional[date], stated: Optional[int], facts: Optional[InstrumentFacts]) -> Optional[int]:
    """Which trading day since the listing `when` is, or None when that is not known or too late to matter."""
    if stated is not None:
        if isinstance(stated, bool) or stated != int(stated) or stated < 1:
            raise ValueError(f"trading_day_no counts from 1, the day of listing, got {stated!r}")
        return int(stated) if stated <= _NEW_DAYS else None
    listed = _as_date(facts.listed) if facts is not None else None
    if listed is None or when is None or not listed <= when <= listed + timedelta(days=2 * _NEW_DAYS):
        return None
    number = sum((listed + timedelta(days=ahead)).weekday() < 5 for ahead in range((when - listed).days + 1))
    return max(number, 1) if number <= _NEW_DAYS else None


def _listed_on(when: Optional[date], number: int, facts: Optional[InstrumentFacts]) -> Optional[date]:
    """The day of listing: the stated one, else counted back over weekdays. That is exact around the three days on which a
    rule changed: no holiday follows any of them within five sessions."""
    listed = _as_date(facts.listed) if facts is not None else None
    if listed is not None or when is None:
        return listed
    while number > 1:
        when -= timedelta(days=1)
        number -= when.weekday() < 5
    return when


def st_pattern_applies(symbol: str, when=None, market: str = "auto", facts: Optional[InstrumentFacts] = None) -> bool:
    """True while an ST stock may hide behind the code: the main board until 2026-07-03, unless it is stated to be ST (then
    price_limits knows its 5%). ChiNext had no ST shares before its limit became 20%: the first were named in September 2020."""
    if limit_board(symbol, market, facts) != MAIN:
        return False
    hidden, usual = in_force(LIMIT_TABLE[ST], _as_date(when)), price_limit_pct(symbol, when, market, facts)
    return hidden is not None and usual is not None and hidden < usual


# ------------------------------------------------------------------ #
#  Dividend tax that is taken when the dividend is paid
# ------------------------------------------------------------------ #

# (first ex-date, share of the dividend) of mainland stocks for private investors, funds never. By the record date, which is the
# session before the ex-date:
#   20% of the whole dividend; from 2005-06-13 on half of it counted, 10% (Caishui 2005 No. 102);
#   record dates from 2013-01-01 on: nothing at payment here, the tax follows the time held and is taken with the sale
#     (Caishui 2012 No. 85, which ended No. 102 on that day, https://jiangsu.chinatax.gov.cn/art/2012/11/16/art_23636_3016.html).
#     2012-12-31 was a session and the next one 2013-01-04, so that day still paid what was recorded in 2012.
TAX_AT_PAYMENT = [(date(1990, 1, 1), 0.2), (date(2005, 6, 14), 0.1), (date(2013, 1, 5), 0.0)]


def withheld_at_payment(symbol: str, ex_date, market: str = "auto") -> float:
    """The share of a mainland stock's dividend that the company kept back whoever held it, by the ex-date; 0 for funds and other
    markets (Hong Kong and the US: BrokerConfig.dividend_tax_rate)."""
    market = market_for(symbol, market)
    if market != A_SHARE or instrument_kind(symbol, market) != STOCK:
        return 0.0
    return in_force(TAX_AT_PAYMENT, _as_date(ex_date)) or 0.0


# ------------------------------------------------------------------ #
#  Same-day resale
# ------------------------------------------------------------------ #

# (first day, class of instrument_lists.json) of the mainland funds that may be sold on the day of their purchase; shares and
# all other funds may not (articles 3.1.4 and 3.1.5 of the SSE and SZSE trading rules).
#   bonds, money market, gold: since their listing. Written into the rules with effect from 2013-12-09
#     (https://www.sse.com.cn/aboutus/mediacenter/hotandd/c/c_20150912_3988700.shtml); for gold the SSE's guideline of 2013
#     already said so (https://www.sse.com.cn/assortment/fund/etf/rules/c/c_20150911_3985192.shtml, article 3);
#   funds of foreign and Hong Kong shares: from 2015-01-19 (Shangzhengfa 2015 No. 6,
#     http://www.sse.com.cn/aboutus/mediacenter/hotandd/c/c_20150912_3988816.shtml; SZSE:
#     https://investor.szse.cn/knowledge/fund/other/t20150128_538862.html);
#   funds of commodity futures: from 2020-01-20 (Shangzhengfa 2020 No. 1,
#     http://www.sse.com.cn/lawandrules/sselawsrules2025/repeal/rules/c/c_20200107_10784910.shtml; all three are listed in
#     Shenzhen, whose own notice was not found).
SAME_DAY_RESALE = {DEBT_OR_GOLD: None, CROSS_BORDER: date(2015, 1, 19), COMMODITY_FUTURES: date(2020, 1, 20)}


def can_resell_same_day(symbol: str, facts: Optional[InstrumentFacts] = None, *, day=None, market: str = "auto") -> bool:
    """Whether shares bought on `day` can be sold that same day. Hong Kong and the US: always. The mainland: only the funds
    of SAME_DAY_RESALE, from the day their class got it. facts.same_day_resale wins over the lists, but not over a day on
    which the class did not have it yet. Without a day: the present rule."""
    if market_for(symbol, market) != A_SHARE:
        return True
    group = listed_as(_info(symbol, market), *SAME_DAY_RESALE)
    first, when = SAME_DAY_RESALE.get(group), _as_date(day)
    if first is not None and when is not None and when < first:
        return False
    if facts is not None and facts.same_day_resale is not None:
        return facts.same_day_resale
    return group is not None
