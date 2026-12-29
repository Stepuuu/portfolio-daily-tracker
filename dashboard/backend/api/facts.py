"""买卖当时: his trades in one stock against what was published by then. Mounted at ``/api/facts``.

``GET /timeline?ticker=&account=``
    The trades, the growth of the company's reports, its important announcements, and for each trade what was out on that day.
``GET /events?ticker=&level=1|2|0&after=&limit=``
    The announcements of one level (0: all others), newest first; ``after`` is the ``id`` of the last row of the page before.
``GET /status``
    How far the lists were read, when the program looks next, and when each company publishes results.
``POST /us-days`` ``{account, days: new_york | shanghai}``
    Whose days the dates of this account's US trades are. The demo refuses it.

The shapes are those of ``dashboard/frontend/tests/fixtures/facts.json``, the work is in ``core/facts/timeline.py``. A GET writes nothing
and asks no source: what is missing is said in ``cover``. Titles are a third party's text, unchanged. 404 for an account nobody recorded,
422 for a ticker or a row that cannot be, 503 for records or a store that cannot be read just now."""
from typing import Callable, Literal, Optional

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from backend.api.desk_errors import desk_call
from core import trade_review
from core.facts import store, timeline as work
from core.market import names
from core.market.instruments import InstrumentError, parse
from core.market.runtime import get_market_runtime
from core.texts import msg

router = APIRouter()


class UsDays(BaseModel):
    account: str = Field(max_length=200)
    days: Literal['new_york', 'shanghai']


def _ticker(text: str) -> str:
    try:
        instrument = parse(text)
    except InstrumentError:
        raise HTTPException(422, msg('代码写法不对，例如 SHA:600519、HKG:00700 或 NASDAQ:AAPL')) from None
    if instrument.kind != 'equity':
        raise HTTPException(422, msg('只有股票和基金有这个页面，指数没有公司公告'))
    return instrument.ticker


def _answer(question: Callable):
    """``question(records, clock)`` with the errors of the records and the store as answers."""
    clock = get_market_runtime().clock
    try:
        return desk_call(lambda: question(trade_review.load_records(clock.local_date().isoformat()), clock))
    except trade_review.ReviewUnavailable as exc:
        raise HTTPException(503, exc.reason) from None
    except trade_review.UnknownAccount as exc:
        raise HTTPException(404, exc.reason) from None
    except work.UnknownNotice:
        raise HTTPException(422, msg('列表里没有这一条，请关掉再打开')) from None


# Plain ``def``: the work reads files and the store, in a worker thread.

@router.get('/timeline')
def timeline(ticker: str, account: Optional[str] = None):
    wanted = _ticker(ticker)
    payload = _answer(lambda records, clock: work.timeline(records, wanted, account or None, clock))
    names.name_rows([payload])
    return payload


@router.get('/events')
def events(ticker: str, level: int = Query(1, ge=0, le=2), after: Optional[str] = None, limit: int = Query(50, ge=1, le=200)):
    wanted = _ticker(ticker)
    payload = _answer(lambda records, clock: work.events(records, wanted, level, after or None, limit, clock))
    names.name_rows([payload])
    return payload


@router.get('/status')
def status():
    payload = _answer(work.status)
    names.name_rows(payload['stocks'])
    return payload


@router.post('/us-days')
def say_us_days(said: UsDays):
    def keep(records, _):
        if said.account not in records.accounts:
            raise trade_review.UnknownAccount(said.account)
        store.say_us_days(said.account, said.days)
        return {'account': said.account, 'days': said.days}
    return _answer(keep)
