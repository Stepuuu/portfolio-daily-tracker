"""Performance of the portfolio, for 收益与回撤. Mounted at ``/api/tracker``, beside ``portfolio_tracker``'s routes. Read-only.

``GET /performance``    returns, drawdown, months and years, and what is invested and borrowed
``GET /benchmark``      an index over the same days
``GET /contribution``   which holdings the result came from; one day's is asked for with ``from`` = ``to`` = that day

All three take ``range`` (``1m`` ``3m`` ``6m`` ``ytd`` ``1y`` ``all``, the default) or ``from`` / ``to`` (inclusive days,
which win), and ``account``. The shapes are in ``dashboard/frontend/src/features/performance/types.ts`` with one answer of
each in ``dashboard/frontend/tests/fixtures/performance.json``; what the figures mean is in ``core/performance.py``.

Nothing is kept between requests but what the readers of ``core.portfolio_days`` keep by file signature: the day's row is
written again in the evening. Records or a ledger that exist but cannot be read are a 503 with the reason, never a
shorter history. An index provider that does not answer is a 200 with a ``reason``.
"""
from typing import Dict, List, Literal, Optional, Tuple

from fastapi import APIRouter, Depends, HTTPException, Query

from core import performance as figures
from core import portfolio_days
from core.ledger import LedgerError, LedgerUnavailable, read_confirmed, valid_date
from core.market import closes, names
from core.market.runtime import get_market_runtime
from core.texts import msg

router = APIRouter()

LEDGER_WAIT_SECONDS = 5.0
OPENING_WAIT_SECONDS = 1.0               # only for a note: the returns do not wait for a busy ledger
RECORDS_UNREADABLE = msg('每日记录或持仓快照这次没有读出来（磁盘读取失败），请稍后重试')


class Asked:
    """The range and the account of a request, and the rows they are about."""

    def __init__(self, range: Literal['1m', '3m', '6m', 'ytd', '1y', 'all'] = 'all',
                 start: Optional[str] = Query(None, alias='from', description='YYYY-MM-DD，含当日'),
                 end: Optional[str] = Query(None, alias='to', description='YYYY-MM-DD，含当日'),
                 account: Optional[str] = Query(None, max_length=200)):
        for day in (start, end):
            if day is not None:
                try:
                    valid_date(day)
                except LedgerError:
                    raise HTTPException(422, msg('日期必须为有效的 YYYY-MM-DD')) from None
        if start is not None and end is not None and start > end:
            raise HTTPException(422, msg('开始日期不能晚于结束日期'))
        self.clock = get_market_runtime().clock             # the demo's own day, like the other pages'
        self.days = {'key': range, 'start': start, 'end': end, 'clock': self.clock}
        self.account = account or None

    def read(self) -> Tuple[portfolio_days.History, portfolio_days.Snapshots, List[portfolio_days.DayRow], List[Dict[str, str]]]:
        """``(history, snapshots, the rows, the weekend rows among them)``."""
        try:
            history, snapshots = portfolio_days.load_history(), portfolio_days.load_snapshots()
        except portfolio_days.RecordsUnreadable:           # the log names the file
            raise HTTPException(503, RECORDS_UNREADABLE) from None
        if self.account is None:
            return history, snapshots, history.rows, history.moved
        if snapshots.unread:                                 # they are this history's only source: it would be shorter
            raise HTTPException(503, RECORDS_UNREADABLE)
        rows = figures.account_rows(snapshots, self.account)
        if not rows:
            raise HTTPException(404, msg('每日快照里没有这个账户：{account}', account=self.account))
        return history, snapshots, rows, [{'from': row.source_date, 'to': row.date} for row in rows if row.source_date != row.date]


@router.get('/performance')
def performance(asked: Asked = Depends()):
    history, snapshots, rows, moved = asked.read()
    payload = figures.performance(rows, snapshots, account=asked.account, moved=moved, generated_at=history.last_row_generated_at,
                                  source=history.source if asked.account is None else 'snapshots', openings=_openings(), **asked.days)
    exposure = payload['exposure']
    names.name_rows(row['largest'] for row in [exposure['total'], *exposure['accounts']] if row['largest'])
    return payload


@router.get('/benchmark')
def benchmark(ticker: Literal['IDX:000300', 'IDX:HSI', 'IDX:SPX'], asked: Asked = Depends()):
    _, snapshots, rows, _ = asked.read()
    days = figures.benchmark_days(rows, ticker, **asked.days)
    bars = closes.daily_closes(ticker, *days) if days is not None else None
    return figures.benchmark(rows, bars, ticker=ticker, name=closes.index_name(ticker),
                             snapshots=snapshots if asked.account is None else None, **asked.days)


@router.get('/contribution')
def contribution(asked: Asked = Depends()):
    _, snapshots, rows, _ = asked.read()
    changes, events = _changes(snapshots)
    payload = figures.contribution(rows, snapshots, changes, events, account=asked.account, **asked.days)
    if snapshots.unread and payload['total'] is not None:
        # A day of this range that has a snapshot the disk did not give must not be shown as one without holdings.
        first = max((row.source_date for row in rows if row.date < payload['from']), default=payload['from'])
        if any(first <= day <= payload['to'] for day in snapshots.unread):
            raise HTTPException(503, RECORDS_UNREADABLE)
    names.name_rows(payload['rows'])
    return payload


# -- helpers ---------------------------------------------------------------------------------------

def _openings() -> List[dict]:
    """The ledger's opening events; none when it cannot be read now (it stops only the contribution)."""
    try:
        ledger = read_confirmed(timeout=OPENING_WAIT_SECONDS)
    except LedgerUnavailable:
        return []
    events = ledger.history() if ledger is not None else []
    undone = {event['target_id'] for event in events if event['kind'] == 'reverse'}
    return [event for event in events if event['kind'] == 'opening' and event['id'] not in undone]


def _changes(snapshots: portfolio_days.Snapshots):
    """``(quantity changes of all the snapshots, the ledger's events)``."""
    try:
        ledger = read_confirmed(timeout=LEDGER_WAIT_SECONDS)
    except LedgerUnavailable as exc:
        raise HTTPException(503, exc.reason) from None
    events = ledger.history() if ledger is not None else []
    return portfolio_days.shared_changes(snapshots, events, ledger), events
