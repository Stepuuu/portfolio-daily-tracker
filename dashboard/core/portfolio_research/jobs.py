"""Local portfolio research, a durable queue and one opt-in Beijing-time schedule per desk.

Only the worker does network I/O. All readers work against an absent or read-only store.
The selection is frozen on enqueue, including local weights (never a cash amount or a quantity).
"""
from __future__ import annotations

import asyncio
from contextlib import suppress
from datetime import datetime, timedelta
from decimal import Decimal
import hashlib
import json
import logging
import re
import uuid
from zoneinfo import ZoneInfo

from core import desk_store, portfolio_days
from core.ledger import LedgerError, LedgerUnavailable, read_confirmed
from core.market import names
from core.market.instruments import InstrumentError, parse, quote_key

logger = logging.getLogger(__name__)
ZONE = ZoneInfo('Asia/Shanghai')
NAME = 'portfolio_research'
MAX_STOCKS = 50
MAX_PENDING = 5
LEASE = 120
TIME_LIMIT = 900
SCHEMA = [[
    """CREATE TABLE portfolio_research_runs (
        id TEXT PRIMARY KEY, request_id TEXT UNIQUE, digest TEXT NOT NULL, trigger TEXT NOT NULL,
        selection TEXT NOT NULL, status TEXT NOT NULL, stage TEXT NOT NULL, created_at TEXT NOT NULL,
        lease_until REAL, finished_at TEXT, result TEXT, error TEXT)""",
    "CREATE INDEX portfolio_research_queue ON portfolio_research_runs(status,created_at)",
    """CREATE TABLE portfolio_research_schedule (
        id INTEGER PRIMARY KEY CHECK (id=1), settings TEXT NOT NULL, next_at TEXT)""",
]]
desk_store.register_schema(NAME, SCHEMA)
DEFAULT = dict(enabled=False, time='18:00', weekdays=[1, 2, 3, 4, 5], mode='manual', language='zh',
               account=None, tickers=[], question='', next_run_at=None)


class Refused(ValueError):
    """Safe details for the caller. Never include upstream exceptions or request bodies here."""

    def __init__(self, zh, en, status=422):
        super().__init__(zh)
        self.zh, self.en, self.status = zh, en, status


def now():
    return datetime.now(ZONE)


def _encoded(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False, separators=(',', ':'))


def _weight(value, total):
    if total is not None and total > 0:
        return float(round(value / total * 100, 6))
    return None


def portfolio():
    """Current booked quantities at the latest snapshot's prices, falling back to snapshots before ledger adoption."""
    today = now().date().isoformat()
    try:
        ledger = read_confirmed(timeout=10)
        snapshots = portfolio_days.load_snapshots()
        day = max((key for key in snapshots if key <= today), default=None)
        if any(key <= today and (day is None or key >= day) for key in snapshots.unread):
            raise Refused('最近的持仓快照暂时读不到。', 'Cannot read the latest snapshot.', 503)
        snapshot = snapshots.get(day)
        state = ledger.state(today) if ledger is not None else None
    except (LedgerError, LedgerUnavailable, portfolio_days.RecordsUnreadable) as exc:
        raise Refused('持仓暂时读不到，请稍后再试。', 'Holdings are temporarily unavailable.', 503) from exc

    accounts = snapshot.accounts if snapshot else {}
    booked = state['accounts'] if state else {}
    account_names = sorted(booked if ledger is not None else accounts)
    positions = []
    total = Decimal(0)
    subtotals = {}
    for account in account_names:
        prior = accounts[account].positions if account in accounts else {}
        if ledger is not None:
            entries = [(p['ticker'], p.get('name'), Decimal(p['quantity'])) for p in booked[account]['positions'].values()]
        else:
            entries = [(p.ticker, p.name, p.quantity) for p in prior.values()]
        subtotal = Decimal(0)
        for ticker, name, quantity in entries:
            if quantity <= 0:
                continue
            previous = prior.get(portfolio_days.identity_of(ticker))
            label = name if name and name != ticker else (previous.name if previous else ticker)
            value = None
            if previous and previous.quantity > 0 and previous.market_value_cny > 0:
                value = previous.market_value_cny * quantity / previous.quantity
            subtotal = subtotal + value if subtotal is not None and value is not None else None
            positions.append({'account': account, 'ticker': quote_key(ticker), 'name': label, 'value': value})
        subtotals[account] = subtotal
        total = total + subtotal if total is not None and subtotal is not None else None
    for row in positions:
        value = row.pop('value')
        row.update(weight_pct=_weight(value, total), account_weight_pct=_weight(value, subtotals[row['account']]))
    names.name_rows(positions)
    as_of = max(filter(None, (day, state['date'] if state else None)), default=None)
    return dict(as_of=as_of, price_date=day, accounts=account_names, holdings=positions)


def _select(spec, data, scheduled=False):
    account = spec['account']
    if account is not None and account not in data['accounts']:
        raise Refused('找不到该账户，请重新选择。', 'Choose an existing account.')
    chosen = set(spec['tickers'])
    grouped = {}
    for item in data['holdings']:
        if account is not None and item['account'] != account:
            continue
        ticker = item['ticker']
        if chosen and ticker not in chosen:
            continue
        weight = item['weight_pct'] if account is None else item['account_weight_pct']
        if ticker not in grouped:
            grouped[ticker] = dict(ticker=ticker, name=item['name'], weight_pct=weight)
        else:
            prior = grouped[ticker]['weight_pct']
            grouped[ticker]['weight_pct'] = None if weight is None or prior is None else round(prior + weight, 6)
    if not scheduled and chosen.difference(grouped):
        raise Refused('所选证券不在该账户的当前持仓中。', 'Choose only current holdings in the selected account.')
    if not grouped:
        raise Refused('所选范围内没有在持证券。', 'No current holdings in the selection.')
    if len(grouped) > MAX_STOCKS:
        raise Refused('每次最多研判 50 只证券，请缩小范围。', 'Select up to 50 securities.')
    holdings = sorted(grouped.values(), key=lambda item: (-(item['weight_pct'] or 0), item['ticker']))
    question = spec['question']
    if spec['mode'] == 'agent':
        for name in sorted(data['accounts'], key=len, reverse=True):
            if name:
                question = re.sub(re.escape(name), '[…]', question, flags=re.IGNORECASE)
    return {**spec, 'question': question, 'holdings': holdings, 'tickers': [row['ticker'] for row in holdings],
            'as_of': data['as_of'], 'price_date': data['price_date']}


def canonical(ticker):
    try:
        instrument = parse(ticker)
    except InstrumentError:
        instrument = None
    if not instrument or instrument.kind != 'equity' or instrument.symbol_problem:
        raise Refused('证券代码无效，请从持仓中选择。', 'Invalid ticker. Choose a holding.')
    return instrument.quote_key


def _public(row, detail=True):
    run = {k: row[k] for k in ('id', 'trigger', 'created_at', 'finished_at', 'stage', 'status', 'error')}
    run.update(json.loads(row['selection']))
    if detail:
        run['result'] = json.loads(row['result']) if row['result'] else None
    return run


def history():
    if not desk_store.ready(NAME, SCHEMA):
        return []
    with desk_store.connect() as db:
        return [_public(row, False) for row in db.execute(
            'SELECT id,trigger,created_at,finished_at,stage,status,error,selection FROM portfolio_research_runs ORDER BY rowid DESC LIMIT 50')]


def latest_completed(ticker=None):
    """Most recently finished non-empty report (optionally containing one listing)."""
    if not desk_store.ready(NAME, SCHEMA):
        return None
    wanted = canonical(ticker) if ticker else None
    with desk_store.connect() as db:
        for row in db.execute("SELECT * FROM portfolio_research_runs WHERE status='completed' ORDER BY finished_at DESC, rowid DESC"):
            run = _public(row)
            if run['result']['status'] != 'unavailable' and (wanted is None or wanted in run['tickers']):
                return run
    return None


def _get(db, identifier):
    row = db.execute('SELECT * FROM portfolio_research_runs WHERE id=?', (identifier,)).fetchone()
    if row is None:
        raise Refused('找不到这份研判。', 'Research run not found.', 404)
    return _public(row)


def get(identifier):
    if not desk_store.ready(NAME, SCHEMA):
        raise Refused('找不到这份研判。', 'Research run not found.', 404)
    with desk_store.connect() as db:
        return _get(db, identifier)


def _existing(db, key, digest):
    if key:
        row = db.execute('SELECT * FROM portfolio_research_runs WHERE request_id=?', (key,)).fetchone()
        if row:
            if row['digest'] != digest:
                raise Refused('同一请求已用于另一项研判。', 'Request ID reused for another selection.', 409)
            return _public(row)
    return None


def _insert(db, selection, key, digest, trigger, error=None):
    identifier = uuid.uuid4().hex
    status = 'failed' if error else 'queued'
    stamp = now().isoformat()
    db.execute('''INSERT INTO portfolio_research_runs
                  (id,request_id,digest,trigger,selection,status,stage,created_at,finished_at,error)
                  VALUES (?,?,?,?,?,?,?,?,?,?)''',
               (identifier, key, digest, trigger, _encoded(selection), status, status, stamp, stamp if error else None, error))
    return _get(db, identifier)


def submit(spec, request_id=None):
    digest = hashlib.sha256(_encoded(spec).encode()).hexdigest()
    key = 'manual:' + request_id if request_id else None
    if key and desk_store.ready(NAME, SCHEMA):
        with desk_store.connect() as db:
            existing = _existing(db, key, digest)
            if existing:
                return existing
    selection = _select(spec, portfolio())
    desk_store.ensure_schema(NAME, SCHEMA)
    with desk_store.transaction() as db:
        existing = _existing(db, key, digest)
        if existing:
            return existing
        if db.execute("SELECT count(*) FROM portfolio_research_runs WHERE status='queued'").fetchone()[0] >= MAX_PENDING:
            raise Refused('研判排队中，请等之前的任务完成。', 'The queue is full. Wait for a run to finish.', 429)
        return _insert(db, selection, key, digest, 'manual')


def cancel(identifier):
    if not desk_store.ready(NAME, SCHEMA):
        raise Refused('找不到这份研判。', 'Research run not found.', 404)
    with desk_store.transaction() as db:
        db.execute("""UPDATE portfolio_research_runs SET status='cancelled',stage='cancelled',finished_at=?,lease_until=NULL
                      WHERE id=? AND status IN ('queued','running')""", (now().isoformat(), identifier))
        return _get(db, identifier)


def schedule():
    if desk_store.ready(NAME, SCHEMA):
        with desk_store.connect() as db:
            row = db.execute('SELECT * FROM portfolio_research_schedule WHERE id=1').fetchone()
            if row:
                return {**json.loads(row['settings']), 'next_run_at': row['next_at']}
    return {**DEFAULT, 'weekdays': list(DEFAULT['weekdays']), 'tickers': []}


def _next(spec, after):
    if not spec['enabled']:
        return None
    hour, minute = map(int, spec['time'].split(':'))
    start = after.astimezone(ZONE).replace(hour=hour, minute=minute, second=0, microsecond=0)
    for n in range(8):
        slot = start + timedelta(days=n)
        if slot > after and slot.isoweekday() in spec['weekdays']:
            return slot.isoformat()
    raise Refused('请选择运行日期。', 'Choose one or more weekdays.')


def configure(spec):
    if spec['enabled']:
        _select(spec, portfolio())
    due = _next(spec, now())
    desk_store.ensure_schema(NAME, SCHEMA)
    with desk_store.transaction() as db:
        db.execute('INSERT OR REPLACE INTO portfolio_research_schedule(id,settings,next_at) VALUES(1,?,?)',
                   (_encoded(spec), due))
    return {**spec, 'next_run_at': due}


def schedule_due():
    """Advance and enqueue together. A service restart never replays a backlog of past slots."""
    config = schedule()
    due = config.pop('next_run_at')
    at = now()
    if not due or at < datetime.fromisoformat(due):
        return
    spec = {k: v for k, v in config.items() if k not in ('enabled', 'time', 'weekdays')}
    failure = None
    try:
        selection = _select(spec, portfolio(), scheduled=True)
    except Refused as exc:
        selection = {**spec, 'holdings': []}
        failure = exc.en if spec['language'] == 'en' else exc.zh
    with desk_store.transaction() as db:
        updated = db.execute('UPDATE portfolio_research_schedule SET next_at=? WHERE id=1 AND next_at=? AND settings=?',
                             (_next(config, at), due, _encoded(config)))
        if updated.rowcount:
            _insert(db, selection, 'schedule:' + due, '', 'schedule', failure)


def _claim():
    if not desk_store.ready(NAME, SCHEMA):
        return None
    moment = now()
    with desk_store.connect() as db:
        if not db.execute("""SELECT 1 FROM portfolio_research_runs WHERE status='queued'
                             OR (status='running' AND lease_until<=?) LIMIT 1""", (moment.timestamp(),)).fetchone():
            return None
    with desk_store.transaction() as db:
        # Never repeat a possibly billed model call if another worker vanished.
        db.execute("""UPDATE portfolio_research_runs SET status='failed',stage='failed',finished_at=?, lease_until=NULL,
                      error='任务中断，请重新运行。 / Run interrupted. Start a new run.'
                      WHERE status='running' AND lease_until<=?""", (moment.isoformat(), moment.timestamp()))
        if db.execute("SELECT 1 FROM portfolio_research_runs WHERE status='running' LIMIT 1").fetchone():
            return None
        row = db.execute("SELECT id FROM portfolio_research_runs WHERE status='queued' ORDER BY rowid LIMIT 1").fetchone()
        if row is None:
            return None
        db.execute("""UPDATE portfolio_research_runs SET status='running',stage='collect',lease_until=? WHERE id=?""",
                   (moment.timestamp() + LEASE, row['id']))
        return _get(db, row['id'])


def _progress(identifier, stage):
    with desk_store.transaction() as db:
        return db.execute("""UPDATE portfolio_research_runs SET stage=?,lease_until=?
                             WHERE id=? AND status='running'""",
                          (stage, now().timestamp() + LEASE, identifier)).rowcount == 1


def _finish(identifier, result=None, error=None):
    status = 'failed' if error else 'completed'
    with desk_store.transaction() as db:
        db.execute("""UPDATE portfolio_research_runs SET stage=?,status=?,result=?,error=?,finished_at=?,lease_until=NULL
                      WHERE id=? AND status='running'""",
                   (status, status, _encoded(result) if result else None, error, now().isoformat(), identifier))


async def _fresh_evidence(tickers, language):
    """Keep available evidence when a source is unavailable. Limit calls across the portfolio."""
    from core import financials
    from core.portfolio_research import evidence

    warnings = []
    english = language == 'en'

    async def feeds():
        try:
            warnings.extend(await asyncio.to_thread(evidence.refresh, tickers))
        except Exception as exc:
            logger.warning('research source refresh: %s', type(exc).__name__)
            warnings.append('Could not refresh public sources.' if english else '部分公开信息未能刷新。')

    limit = asyncio.Semaphore(2)

    async def statements(ticker):
        async with limit:
            try:
                current = await asyncio.to_thread(financials.read, ticker)
                if current.get('status') == 'fund' or (current.get('fetched_at') and current.get('stale') is False):
                    return
                updated = await asyncio.to_thread(financials.refresh, ticker)
                if updated.get('stale') or updated.get('status') == 'empty':
                    warnings.append(f'{ticker}: financial update unavailable.' if english else f'{ticker} 未拿到新的完整财报。')
            except Exception as exc:
                logger.warning('research statement refresh: %s', type(exc).__name__)
                warnings.append(f'{ticker}: financial update unavailable.' if english else f'{ticker} 财报未能刷新。')

    try:
        await asyncio.wait_for(asyncio.gather(feeds(), *(statements(t) for t in tickers)), timeout=90)
    except asyncio.TimeoutError:
        warnings.append('Refresh timed out. Using cached evidence.' if english else '刷新超时，使用已缓存的资料。')
    data = await asyncio.to_thread(evidence.collect, tickers)
    data['warnings'] = list(dict.fromkeys([*warnings, *data.get('warnings', [])]))
    return data


async def _run(job, provider):
    from core.portfolio_research import runner

    async def progress(stage):
        if not await asyncio.to_thread(_progress, job['id'], stage):
            raise asyncio.CancelledError

    evidence = await _fresh_evidence(job['tickers'], job['language'])
    # Never include account names, quantities, balances or local weights in an inference request.
    return await runner.run(holdings=[{'ticker': t} for t in job['tickers']], question=job['question'],
                            provider=provider if job['mode'] == 'agent' else None, progress=progress,
                            mode=job['mode'], evidence=evidence, language=job['language'])


async def execute(job, provider):
    """Cancellation also wins when a result races the user's request."""
    task = asyncio.create_task(_run(job, provider))
    identifier = job['id']
    english = job['language'] == 'en'
    failed = 'Research failed. Please retry.' if english else '研判未完成，请重试。'
    try:
        loop = asyncio.get_running_loop()
        beat = loop.time()
        deadline = beat + TIME_LIMIT
        while not task.done():
            await asyncio.wait([task], timeout=2)
            if task.done():
                break
            if loop.time() >= deadline:
                raise asyncio.TimeoutError
            current = await asyncio.to_thread(get, identifier)
            if current['status'] != 'running':
                return
            if loop.time() - beat > LEASE / 3:
                await asyncio.to_thread(_progress, identifier, current['stage'])
                beat = loop.time()
        if task.cancelled():
            # A user's cancellation can race with a progress update. Do not cancel the queue itself.
            await asyncio.to_thread(_finish, identifier, error=failed)
        else:
            await asyncio.to_thread(_finish, identifier, task.result())
    except asyncio.CancelledError:
        await asyncio.to_thread(_finish, identifier, error='Run interrupted.' if english else '研判中断，请重新运行。')
        raise
    except Exception as exc:
        logger.warning('portfolio research run ended: %s', type(exc).__name__)
        await asyncio.to_thread(_finish, identifier, error=failed)
    finally:
        if not task.done():
            task.cancel()
            with suppress(asyncio.CancelledError, Exception):
                await task


async def worker(wake, provider):
    """Wake promptly after a request; poll for persisted schedules and work from other processes."""
    while True:
        wake.clear()
        try:
            await asyncio.to_thread(schedule_due)
            job = await asyncio.to_thread(_claim)
            if job:
                await execute(job, provider())
                continue
        except Exception as exc:
            logger.warning('portfolio research queue: %s', type(exc).__name__)
        with suppress(asyncio.TimeoutError):
            await asyncio.wait_for(wake.wait(), timeout=20)
