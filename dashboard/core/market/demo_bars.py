"""Demo mode only: invented daily bars that agree with everything else the demo shows.

``demo_bars(ticker, start=None, end=None)`` -> ``DataFrame`` (``open``, ``high``, ``low``, ``close``, ``volume`` in
shares, ``amount``; one row per trading day of the listing's market, oldest first). Unadjusted, like the prices of the
demo's snapshots and ledger: a split shows as a gap. An unknown ticker gives an empty frame.

The shape is ``backtesting.demo.synthetic_bars`` (seeded by the ticker, so a day looks the same whatever range is
asked for), moved so that the series passes through every price the demo already shows:

* the price of each daily snapshot is the close of the session that snapshot booked (``snapshot_session``; the later
  snapshot decides where two booked one session, and a price marked as an estimate is left out);
* every trade's price lies inside its day's low and high; on a day without a snapshot price the close is near it;
* an open that is made up is one the exchange takes (Hong Kong's price steps depend on the price): a rule that trades at the open pays
  what the chart shows;
* the scripted quote (``fake_quotes.json``) is the last bar, on the session the quote belongs to, with the quote's own
  open, high, low and volume where it has them; its ``prev_close`` is the close of the session before. With a clock
  that runs on, that last session moves with it. A quote scripted as unavailable (a suspension) ends the series on the
  session before; a listing without a quote runs to the last session that is over.

Three invented indices exist too (``INDICES``): their levels are not those of the real ones, and whatever shows them
must say so (``core.market.closes`` calls them 虚构). Backtests keep ``synthetic_bars`` as it is. Nothing here writes or
uses the network.
"""
from __future__ import annotations

import logging
import math
import threading
from collections import OrderedDict
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

from core import portfolio_days
from core.ledger import LedgerUnavailable, portfolio_directory, read_confirmed
from core.texts import msg

from .calendar import SessionClock, snapshot_session
from .instruments import InstrumentError, parse
from .sources_fake import FakeQuoteSource

logger = logging.getLogger(__name__)

SOURCE = msg('演示数据（虚构）')
COLUMNS = ('open', 'high', 'low', 'close', 'volume', 'amount')
# ticker -> the invented level it is given on INDEX_DAY. Not the real indices' levels.
INDICES = {'IDX:000300': 3000.0, 'IDX:HSI': 15000.0, 'IDX:SPX': 2500.0,
           'IDX:000001': 2000.0, 'IDX:399006': 1500.0, 'IDX:IXIC': 9000.0}
INDEX_DAY = date(2025, 10, 9)
INDEX_CALM = 0.5                 # an index moves less than the single stock ``synthetic_bars`` draws
NEAR = 0.004                     # how far the close may lie from a trade's price when nothing else fixes it
LOT = 100
_KEPT = 64                       # series kept in memory
_LEDGER_SECONDS = 5


@dataclass(frozen=True)
class _Listing:
    """What the demo's files say about one listing: prices are raw, days are the exchange's sessions."""
    closes: Tuple[Tuple[date, Decimal], ...]
    trades: Tuple[Tuple[date, Decimal], ...]
    splits: Tuple[Tuple[date, Decimal], ...]       # (first day at the new price, new shares per old share)


_lock = threading.Lock()
_listings: 'OrderedDict[str, tuple]' = OrderedDict()     # directory -> (signature, {identity: _Listing})
_series: 'OrderedDict[tuple, tuple]' = OrderedDict()     # (directory, identity) -> (what it was made of, frame)


def demo_bars(ticker: str, start=None, end=None, directory=None) -> pd.DataFrame:
    """The invented daily bars of ``ticker`` in ``[start, end]`` (see the module docstring). ``directory`` defaults
    to the portfolio directory."""
    root = Path(directory) if directory is not None else portfolio_directory()
    try:
        instrument = parse(ticker)
    except InstrumentError:
        return _empty()
    source = FakeQuoteSource(root)
    clock = SessionClock(source.now)
    if instrument.kind == 'index':
        frame = _index(f'IDX:{instrument.code}', _last_over(clock, instrument.market), instrument.market)
    else:
        frame = _stock(root, instrument, source, clock)
    low = pd.Timestamp(start) if start is not None else None
    high = pd.Timestamp(end) if end is not None else None
    return frame.loc[low:high].copy()


def _empty() -> pd.DataFrame:
    return pd.DataFrame({column: pd.Series(dtype=float) for column in COLUMNS}, index=pd.DatetimeIndex([], name='date'))


def _last_over(clock: SessionClock, market: str) -> date:
    """The market's last session whose close is final."""
    day, now = clock.session_of(market), clock.now()
    while clock.close_settled(market, day) > now:
        day = clock.previous_trading_day(market, day)
    return day


# -- what the demo's files say -----------------------------------------------------------------------

def _signature(root: Path) -> tuple:
    files = []
    for name in ('ledger.sqlite3', 'ledger.sqlite3-wal'):
        try:
            status = (root / name).stat()
            files.append((status.st_mtime_ns, status.st_size))
        except OSError:
            files.append(None)
    return portfolio_days.snapshots_signature(root), tuple(files)


def _known(root: Path) -> Tuple[tuple, Dict[str, _Listing]]:
    key, signature = str(root.absolute()), _signature(root)
    with _lock:
        cached = _listings.get(key)
        if cached is not None and cached[0] == signature:
            return cached
    snapshots = portfolio_days.load_snapshots(root)
    if snapshots.unread:
        signature = None                         # asked again next time
    try:
        ledger = read_confirmed(root, timeout=_LEDGER_SECONDS)
        events = ledger.history() if ledger is not None else []
    except LedgerUnavailable as exc:
        logger.warning('demo bars without the ledger: %s', type(exc).__name__)
        events, signature = [], None              # asked again next time
    clock = SessionClock()
    closes: Dict[str, Dict[date, Decimal]] = {}
    booked: Dict[Tuple[str, str], date] = {}
    for day, snapshot in snapshots.items():
        for account in snapshot.accounts.values():
            for identity, holding in account.positions.items():
                if holding.price is None or holding.price_estimated:
                    continue                       # an estimated price is an earlier day's
                market = parse(identity).market
                if (market, day) not in booked:
                    booked[market, day] = snapshot_session(clock, market, day)
                closes.setdefault(identity, {})[booked[market, day]] = holding.price
    trades: Dict[str, List[Tuple[date, Decimal]]] = {}
    splits: Dict[str, Dict[date, Decimal]] = {}
    for change in portfolio_days.quantity_changes(snapshots, events):
        if change.session is None:
            continue
        session = date.fromisoformat(change.session)
        if change.kind == 'split':
            if change.ratio and (change.source == 'ledger' or session not in splits.get(change.identity, {})):
                splits.setdefault(change.identity, {})[session] = change.ratio
        elif change.source == 'ledger' and change.kind != 'correction' and change.price is not None and change.price > 0:
            trades.setdefault(change.identity, []).append((session, change.price))
    known = {identity: _Listing(tuple(sorted(closes.get(identity, {}).items())), tuple(trades.get(identity, ())),
                                tuple(sorted(splits.get(identity, {}).items())))
             for identity in {*closes, *trades, *splits}}
    result = (signature, known)
    with _lock:
        _listings[key] = result
        _listings.move_to_end(key)
        while len(_listings) > 4:
            _listings.popitem(last=False)
    return result


# -- the series --------------------------------------------------------------------------------------

def _stock(root: Path, instrument, source: FakeQuoteSource, clock: SessionClock) -> pd.DataFrame:
    identity = portfolio_days.identity_of(instrument.ticker)
    signature, known = _known(root)
    listing = known.get(identity, _Listing((), (), ()))
    quote = source.fetch([instrument.ticker])[instrument.ticker]
    closes = dict(listing.closes)
    price = quote.price if quote.usable else None
    if price is not None:
        last = clock.session_of(instrument.market, quote.quote_time or clock.now())
    elif quote.prev_close is not None:
        last = clock.previous_trading_day(instrument.market, clock.session_of(instrument.market))
        price = quote.prev_close
    elif closes or listing.trades:
        last = _last_over(clock, instrument.market)
    else:
        return _empty()
    day = (quote.open, quote.high, quote.low, quote.volume) if quote.usable else (None,) * 4
    previous = quote.prev_close if quote.usable else None
    made_of = (signature, price, previous, day, last)
    key = (str(root.absolute()), identity)
    with _lock:
        cached = _series.get(key)
        if cached is not None and cached[0] == made_of and signature is not None:
            _series.move_to_end(key)
            return cached[1]
    if price is not None:
        closes[last] = price
        if previous is not None:
            closes[clock.previous_trading_day(instrument.market, last)] = previous
    frame = _through(identity, instrument.market, last, closes, listing.trades, dict(listing.splits), day)
    with _lock:
        _series[key] = (made_of, frame)
        _series.move_to_end(key)
        while len(_series) > _KEPT:
            _series.popitem(last=False)
    return frame


def _shape(ticker: str, market: str, last: date) -> pd.DataFrame:
    """``synthetic_bars`` on the market's own trading days up to ``last``."""
    from backtesting.demo import EPOCH, synthetic_bars      # imported here: pulls in the backtest package
    frame, clock = synthetic_bars(ticker, EPOCH, last), SessionClock()
    return frame.loc[[clock.is_trading_day(market, stamp.date()) for stamp in frame.index]]


def _places(prices) -> int:
    """Decimals of the listing's prices: what its known prices need, at least two."""
    return min(max([2, *(-price.normalize().as_tuple().exponent for price in prices)]), 4)


def _on_a_step(identity: str, market: str, days: pd.DatetimeIndex, prices: np.ndarray, places: int) -> np.ndarray:
    """Made-up prices as the exchange takes them: ``places`` decimals, in Hong Kong the step of each price on its day."""
    if market != 'HK':
        return np.round(prices, places)
    from backtesting.broker.market_rules import tick_size      # imported here: pulls in the backtest package
    from backtesting.contracts import nearest_tick
    return np.array([nearest_tick(price, tick_size(identity, day, price, market='hk')) for day, price in zip(days, np.round(prices, 4).tolist())])


def _through(identity: str, market: str, last: date, closes: Dict[date, Decimal], trades, splits: Dict[date, Decimal],
             day: tuple) -> pd.DataFrame:
    base = _shape(identity, market, last)
    index = {stamp.date(): position for position, stamp in enumerate(base.index)}
    fixed = {index[when]: price for when, price in closes.items() if when in index}
    traded: Dict[int, List[Decimal]] = {}
    for when, price in trades:
        if when in index:
            traded.setdefault(index[when], []).append(price)
    if not len(base) or not (fixed or traded):
        return _empty()
    opened, high, low, close = (base[name].to_numpy(dtype=float) for name in ('open', 'high', 'low', 'close'))
    before = np.concatenate([[opened[0]], close[:-1]])
    gap, up, down = opened / before, high / np.maximum(opened, close), low / np.minimum(opened, close)

    # A split divides the price from its day on. The walk runs through prices as if every split had already
    # happened; ``factor`` turns them back into the day's own.
    factor = np.ones(len(base))
    for when, ratio in splits.items():
        if when in index:
            factor[:index[when]] *= float(ratio)

    marks = {position: float(price) for position, price in fixed.items()}
    for position, prices in traded.items():
        if position not in marks:
            marks[position] = float(prices[-1]) * (1 + float(np.clip(gap[position] - 1, -NEAR, NEAR)))
    at = np.array(sorted(marks))
    wanted = np.array([math.log(marks[position] / factor[position]) for position in at])
    walk = np.log(close)
    adjusted = np.exp(walk + np.interp(np.arange(len(base)), at, wanted - walk[at]))

    places = _places([*fixed.values(), *(price for prices in traded.values() for price in prices)])
    close = np.round(adjusted * factor, places)
    for position, price in fixed.items():
        close[position] = float(price)
    before = np.concatenate([[adjusted[0]], adjusted[:-1]]) * factor
    opened = _on_a_step(identity, market, base.index, before * gap, places)
    if day[0] is not None:
        opened[-1] = float(day[0])
    top, bottom = np.maximum(opened, close), np.minimum(opened, close)       # a step can have more decimals than ``places``
    high = np.maximum(np.round(top * up, places), top)
    low = np.minimum(np.round(bottom * down, places), bottom)
    if day[1] is not None:
        high[-1] = float(day[1])
    if day[2] is not None:
        low[-1] = float(day[2])
    high, low = np.maximum.reduce([high, opened, close]), np.minimum.reduce([low, opened, close])
    for position, prices in traded.items():
        high[position] = max(high[position], *map(float, prices))
        low[position] = min(low[position], *map(float, prices))

    volume = base['volume'].to_numpy(dtype=float) / factor
    if day[3] is not None and day[3] > 0:
        volume = volume * (float(day[3]) / volume[-1])
    volume = np.maximum(np.round(volume / LOT), 1) * LOT
    if day[3] is not None and day[3] > 0:
        volume[-1] = float(day[3])
    return _frame(base.index, opened, high, low, close, volume)


def _frame(index, opened, high, low, close, volume) -> pd.DataFrame:
    return pd.DataFrame({'open': opened, 'high': high, 'low': low, 'close': close, 'volume': volume,
                         'amount': np.round(volume * close, 2)}, index=pd.DatetimeIndex(index, name='date'))


def _index(ticker: str, last: date, market: str) -> pd.DataFrame:
    """An invented index: a calmer walk at an invented level."""
    level = INDICES.get(ticker)
    if level is None:
        return _empty()
    key = ('', ticker)
    with _lock:
        cached = _series.get(key)
        if cached is not None and cached[0] == last:
            _series.move_to_end(key)
            return cached[1]
    base = _shape(ticker, market, last)
    prices = np.log(base[['open', 'high', 'low', 'close']].to_numpy(dtype=float)) * INDEX_CALM
    start = base.index.searchsorted(pd.Timestamp(INDEX_DAY))
    prices = np.round(np.exp(prices - prices[min(start, len(prices) - 1), 3]) * level, 2)
    frame = _frame(base.index, prices[:, 0], prices[:, 1], prices[:, 2], prices[:, 3], base['volume'].to_numpy(dtype=float) * 1000)
    with _lock:
        _series[key] = (last, frame)
        _series.move_to_end(key)
    return frame
