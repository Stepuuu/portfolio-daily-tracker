"""The review of the owner's own trades, for 交易复盘. Mounted at ``/api/trades``. Read-only.

``GET /summary?range=3m|6m|ytd|1y|all&account=``
    Every stock together, CNY: what the stock positions made since the start of the range against leaving that day's
    shares alone, stock by stock and sale by sale, and the realised result by currency.
``GET /review?ticker=&account=``
    One stock in its own currency, day by day: the actual result, 一直没卖 and the same money in the market's index.

The shapes are in ``dashboard/frontend/src/features/trades/types.ts``, an answer of each in
``dashboard/frontend/tests/fixtures/trades.json``, the rules in ``core/trade_review.py``. Figures are decimal strings;
``null`` is unknown, never zero, with a reason. A price provider that fails is no error: the trades and the realised
results are listed with a ``reason`` for the rest. 503 (with a text to show) is only for records that exist and cannot be
read just now, 404 for an account nobody recorded, 422 for a ticker that is not ``EXCH:CODE``.

A listing the ledger holds without a name gets the stored one here, or its quote's, for display only: nothing is written and
the records the comparison is made of do not change.
"""
from typing import Literal, Optional

from fastapi import APIRouter, HTTPException

from core import trade_review
from core.market import names
from core.market.instruments import InstrumentError, parse
from core.market.runtime import get_market_runtime
from core.texts import msg

router = APIRouter()


def _records(runtime):
    try:
        return trade_review.load_records(runtime.clock.local_date().isoformat())
    except trade_review.ReviewUnavailable as exc:
        raise HTTPException(503, exc.reason) from None


@router.get('/summary')
def trade_summary(range: Literal['3m', '6m', 'ytd', '1y', 'all'] = 'all', account: Optional[str] = None):
    # A plain ``def``: it reads files and waits for quotes, in a worker thread.
    runtime = get_market_runtime()
    records = _records(runtime)
    try:
        tickers, foreign = trade_review.tickers_of(records, account or None, range)
        quotes = runtime.quotes.get(tickers) if tickers else {}
        payload = trade_review.summarize(records, range, account or None, quotes, runtime.quotes.fx() if foreign else {})
    except trade_review.UnknownAccount as exc:
        raise HTTPException(404, exc.reason) from None
    names.name_rows([*payload['rows'], *payload['sells']], {ticker: quote.name for ticker, quote in quotes.items()})
    return payload


@router.get('/review')
def stock_review(ticker: str, account: Optional[str] = None):
    try:
        wanted = parse(ticker).ticker
    except InstrumentError:
        raise HTTPException(422, msg('代码写法不对，例如 SHA:600519、HKG:00700 或 NASDAQ:AAPL')) from None
    try:
        payload = trade_review.review(_records(get_market_runtime()), wanted, account or None)
    except trade_review.UnknownAccount as exc:
        raise HTTPException(404, exc.reason) from None
    names.name_rows([payload])
    return payload
