"""The instrument a person means by what was typed: a code in any form ``symbols.resolve`` knows, or a name.

    find("700")    HKG:00700
    find("茅台")   SHA:600519, when the application has the name 贵州茅台 somewhere
    find("平安")   SymbolError that names 平安银行 and 中国平安: several fit
    offers("苹果", 10)   the rows a search field of the backtest shows

Names are looked up in what is stored already: the names that came with downloaded prices, those remembered from earlier searches, the
lists of the mainland exchanges, and a few companies that everybody calls by their Chinese name. Never a request, and the ledger is not
read."""
from __future__ import annotations

import logging
import re
import unicodedata
from pathlib import Path
from typing import Any, Callable, Dict, Iterator, List, Mapping, Optional, Sequence, Tuple

from backtesting import storage
from backtesting.data.symbols import EXAMPLES, INDEX, Symbol, SymbolError, resolve
from core.texts import msg

logger = logging.getLogger(__name__)

MOST_NAMED = 4                                   # how many are named when several fit
LONGEST = 40
#: No list with Chinese names of Hong Kong and US stocks is stored; these are asked for most.
KNOWN = (
    ("HKG:00700", "腾讯控股"), ("HKG:09988", "阿里巴巴-W"), ("HKG:03690", "美团-W"), ("HKG:01810", "小米集团-W"), ("HKG:09618", "京东集团-SW"),
    ("HKG:09999", "网易-S"), ("HKG:01024", "快手-W"), ("HKG:00388", "香港交易所"), ("HKG:00005", "汇丰控股"), ("HKG:01299", "友邦保险"),
    ("SHA:600519", "贵州茅台"), ("SHE:300750", "宁德时代"), ("SHE:002594", "比亚迪"), ("US:AAPL", "苹果"), ("US:MSFT", "微软"), ("US:NVDA", "英伟达"), ("US:TSLA", "特斯拉"), ("US:AMZN", "亚马逊"),
    ("US:GOOGL", "谷歌"), ("US:TSM", "台积电"), ("US:KO", "可口可乐"), ("US:BRK.B", "伯克希尔"), ("US:BABA", "阿里巴巴"), ("US:PDD", "拼多多"),
)

#: The pages show this one as an example. Several funds are called so: a row to choose from, never the answer to the name alone.
OFFERED = (("SHA:510300", "沪深300ETF"),)

Row = Tuple[str, str]


def find(text) -> Symbol:
    """The one instrument that ``text`` names; SymbolError with what to type otherwise."""
    try:
        return resolve(text)
    except SymbolError:
        wanted = _plain(text) if isinstance(text, str) else ""
        if not 2 <= len(wanted) <= LONGEST or not re.search(r"[^\W\d_]{2}", wanted) or ":" in wanted or re.fullmatch(r"[a-z0-9.\-]+", wanted):
            raise
    fitting: Dict[str, Tuple[bool, str]] = {}                # ticker -> (the whole name, not a part of it; the name)
    for source in (_known, _with_prices, _remembered, _listed):
        for ticker, name in _rows(source, wanted):
            own = _plain(name)
            if wanted in own:
                whole = wanted in (own, re.sub(r"-[a-z]{1,2}$", "", own))
                if ticker not in fitting or whole and not fitting[ticker][0]:
                    fitting[ticker] = (whole, name)
    chosen = [ticker for ticker, (whole, _) in fitting.items() if whole] or list(fitting)
    if len(chosen) == 1:
        return resolve(chosen[0])
    said = " ".join(text.split())
    if not chosen:
        raise SymbolError(msg("没有找到“{text}”。写全代码，例如 {examples}。", text=said, examples=EXAMPLES))
    names = msg("、").join(f"{fitting[ticker][1]} {ticker.split(':', 1)[1]}" for ticker in sorted(chosen, key=lambda ticker: len(fitting[ticker][1]))[:MOST_NAMED])
    raise SymbolError(msg("“{text}”对得上好几只：{names}。写全名或代码。", text=said, names=names))


def offers(text, limit: int, rest: Sequence[Mapping[str, Any]] = ()) -> List[Dict[str, Any]]:
    """The rows of GET /api/instruments/search for a field of the backtest: the code that was typed, then the stored instruments and the well-known ones
    whose code or shown name fits, then ``rest``, the rows of the application's own search. All of them under the tickers the backtest stores them by:
    a US stock is US:AAPL whichever exchange lists it, so nobody is asked for the exchange. Without a text: what is stored. Nothing is asked of
    anybody."""
    wanted = _plain(text) if isinstance(text, str) else ""
    mine = {_quote_key(row.get("ticker")): row for row in rest if row.get("ticker")}
    out: Dict[str, Dict[str, Any]] = {}

    def add(symbol: Symbol, name: Optional[str], found_by: str, row: Mapping[str, Any]) -> None:
        if symbol.ticker not in out:
            row = row or mine.get(_quote_key(symbol.ticker), {})
            out[symbol.ticker] = {
                "ticker": symbol.ticker, "name": name or row.get("name"), "exchange": symbol.exchange, "currency": symbol.currency, "kind": symbol.kind, "supported": True,
                "reason": None, "needs_confirmation": False, "in_holdings": bool(row.get("in_holdings")), "in_watchlist": bool(row.get("in_watchlist")),
                "matched_by": found_by}
    stored = _stored_names()
    names = {**dict(OFFERED + KNOWN), **{ticker: name or dict(KNOWN).get(ticker) for ticker, name in stored.items()}}
    try:
        typed = resolve(text)
    except SymbolError:
        typed = None
    if typed is not None and (typed.ticker in names or typed.market == "US" and re.fullmatch(r"[A-Za-z:.\-]+", text.strip())):
        add(typed, names.get(typed.ticker), "stored" if typed.ticker in stored else "known" if typed.ticker in names else "input", {})
    fitting = sorted((rank, ticker not in stored, ticker) for ticker, name in names.items()
                     if (rank := _fits(wanted, ticker, name)) is not None and (wanted or ticker in stored))
    for _, _, ticker in fitting:
        add(resolve(ticker), names[ticker], "stored" if ticker in stored else "known", {})
    others = []
    for row in rest:
        try:
            symbol = resolve(row["ticker"]) if row.get("ticker") and row.get("supported") else None
        except SymbolError as exc:
            row, symbol = {**row, "supported": False, "reason": exc.args[0], "needs_confirmation": False}, None
        if symbol is None:
            others.append(dict(row))
        elif symbol.market == "US":
            add(symbol, row.get("name"), row["matched_by"], row)
        elif symbol.ticker not in out:
            out[symbol.ticker] = {**row, "ticker": symbol.ticker}
    return [*out.values(), *others][:limit]


def _quote_key(ticker: Optional[str]) -> Optional[str]:
    """One key for the spellings of a listing: HKG:0700 and HKG:00700, NASDAQ:AAPL and US:AAPL."""
    try:
        return resolve(ticker).ticker if ticker else None
    except SymbolError:
        return ticker


def _fits(wanted: str, ticker: str, name: Optional[str]) -> Optional[int]:
    """0 the whole name or code, 1 its beginning, 2 a part of the name; None when it does not fit."""
    code, own = ticker.split(":", 1)[1].casefold(), _plain(name or "")
    if not wanted or wanted in (own, code, ticker.casefold(), re.sub(r"-[a-z]{1,2}$", "", own)) or wanted.isdigit() and code.isdigit() \
            and len(code) == 5 and int(wanted) == int(code):
        return 0
    if own.startswith(wanted) or code.startswith(wanted):
        return 1
    return 2 if wanted in own else None


def _stored_names() -> Dict[str, Optional[str]]:
    """{ticker: the name the program shows, None without one} of the instruments with stored prices."""
    from backtesting.data import instruments
    from backtesting.data.catalogue import chosen_series
    from backtesting.data.store import DataStore
    try:
        with storage.for_reading():
            store = DataStore(storage.bars_db_path())
        if getattr(store, "absent", False):
            return {}
        with store.connect() as conn:
            about, chosen = store.overview(conn), chosen_series(store, conn)
        symbols = [symbol for symbol, _, _ in chosen.values() if symbol.kind != INDEX]
        names = instruments.names_of(symbols, about.facts, Path(store.db_path).parent)
        return {symbol.ticker: names.get(symbol.ticker) for symbol in symbols}
    except Exception:                            # a search is never an error because of a file
        logger.warning("[find] the stored names cannot be read", exc_info=True)
        return {}


def _plain(text: str) -> str:
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", text)).casefold()


def _rows(source: Callable[[str], Iterator[Row]], wanted: str) -> List[Row]:
    """The rows of one source with the tickers as this module writes them; none when it cannot be read."""
    out = []
    try:
        for ticker, name in source(wanted):
            try:
                symbol = resolve(ticker)
            except SymbolError:                  # Beijing, a B-share: nothing that can be tested
                continue
            if name and symbol.kind != INDEX:
                out.append((symbol.ticker, name))
    except Exception:
        logger.warning("[find] the names of %s cannot be read", source.__name__, exc_info=True)
    return out


def _known(wanted: str) -> Iterator[Row]:
    yield from KNOWN


def _with_prices(wanted: str) -> Iterator[Row]:
    from backtesting.data.store import DataStore
    with storage.for_reading():
        store = DataStore(storage.bars_db_path())
    if not getattr(store, "absent", False):
        yield from store.names().items()


def _remembered(wanted: str) -> Iterator[Row]:
    from core.importers import aliases
    for row in aliases.entries():
        yield row["ticker"], row["name"] or ""


def _listed(wanted: str) -> Iterator[Row]:
    from core.market.search import get_symbol_index
    for row in get_symbol_index().find(wanted):
        yield row["code"], row["name"]
