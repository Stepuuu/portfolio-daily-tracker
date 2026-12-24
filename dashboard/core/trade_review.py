"""交易复盘: did the owner's own buying and selling help? Read-only; nothing here writes, and the answer is never a guess.

``load_records(today)``
    Every trade of every account, once: from ``core.portfolio_days.quantity_changes`` (the ledger's own entries from its
    opening on, differences between daily snapshots before it, marked as estimates), with the splits, the dividends and
    the realised result of each ledger sale. Raises ``ReviewUnavailable`` when the records exist and cannot be read.

``summarize(records, range_key, account, quotes, rates, ...)`` -> ``GET /api/trades/summary``, CNY
    All stocks. What the stock positions made since the start of the range, against leaving that day's shares alone:

        untouched   = q0 * splits * P_now * fx_now  -  q0 * P0 * fx0
        a purchase  = q * (P_now * fx_now - p * fx) - fee * fx         (q in today's shares: later splits applied)
        a sale      = q * (p * fx - P_now * fx_now) - fee * fx
        dividends   = what those shares left alone would have been paid
        actual      = untouched + the trades' effects + dividends

    A dividend booked on a day is for the shares held before it. The part of a purchase's shares is in that purchase's
    effect and what a sale's shares were no longer paid in that sale's, so that a price that falls by the dividend moves
    neither. The start is, account by account, the last snapshot before the range, or the account's first one. Shares bought are
    compared with leaving the money as cash. Every part is rounded to the cent where it is made, and the sums are sums of
    the rounded parts, so what is shown adds up.

``review(records, ticker, account, closes=...)`` -> ``GET /api/trades/review``, the stock's own currency
    One stock, day by day at its closes. ``actual_pnl`` is the shares' value plus what sales and dividends brought, less
    what purchases cost and what the first day's shares were worth. ``kept_pnl`` (一直没卖) never sells: a sale opens a gap,
    a later purchase in the same account first refills the oldest gap and is left out, and only the rest counts as new
    buying with its share of the fee. Dividends that were received are in both, so

        sell_effect = actual_pnl - kept_pnl = the sum of the sales' effects, to the cent.

    A sale's effect: the part bought back is quantity * (sale price - buy-back price), the part not bought back is
    quantity * (sale price - latest close), less the sale's fee and the matched purchases' share of theirs.
    ``index_pnl`` puts the same money into the market's index on the same days, account by account, never below zero units.

    Everything is worked out in shares and prices of the last day (``_factors``): a split then changes nothing on the way,
    neither in an open gap nor in a series that is already split-adjusted.

When a figure cannot be trusted the comparison is withheld with its reason: a quantity nobody can explain, shares that do
not add up to what is held now, a trade price outside its day's low and high or snapshot prices outside theirs (a wrong
adjustment, a split the ledger does not have, a wrong date), a jump in the prices the ledger does not explain, a missing
price or rate. The trades and the realised results are still listed.

The ledger's trades are held to their own session. Snapshot prices are only evidence that the bars are the right ones (no
figure of ``review`` is made of them but the estimated trades), so a few odd ones do not withhold. All accounts that held the
stock are judged together (``_judge``):

* A price that fits the session before or after is a timing offset: the snapshot was made before the day's close was
  known, or late under the old date. Up to ``OFFSET_DAYS`` days, or one checked day in ``OFFSET_PART`` if that is more, are
  let pass and counted in a caveat. On real records they are 1 or 2 in 100, on the days when the snapshot ran at another
  time, so a stock held for a few weeks can have three and one held for a year a few more; more than one in ten is no slip.
  They must not outnumber what does confirm the bars: the days whose price fits and the ledger's trades.
* An odd price is no slip when ``SAME_RUN`` checked days in a row, it among them, differ from their closes by the same ratio (two
  are enough at the very beginning, where an adjustment may end soon after). That is a wrong adjustment, however well it fits
  a neighbour, and also when the other days' ranges are wide enough to hold theirs: a 2% dividend does not leave the range of
  a lively day.
* One price that fits none of the three among at least ``LONE_DAYS`` checked days is named in a warning. It must not be the
  first one (what lies before an unrecorded split begins with it), the last (nothing after it says that it was a slip) nor
  of a day with a trade.

An estimated trade is priced from a snapshot and follows the first two rules. The start is valued at its day's real close,
so an offset there changes nothing. ``summarize`` has no bars: its start is the snapshot's own price, as in 收益与回撤, and
one price far away from both its neighbours is not taken for a split (``_jump``).
"""
from __future__ import annotations

import logging
import threading
from calendar import monthrange
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as Late
from dataclasses import dataclass, field, replace
from datetime import date, timedelta
from decimal import Decimal, localcontext
from typing import Callable, Dict, List, Mapping, Optional, Sequence, Tuple

from core import portfolio_days
from core.ledger import LedgerError, LedgerUnavailable, replay, replay_as_of, read_confirmed
from core.market.calendar import SessionClock, snapshot_session
from core.market.instruments import InstrumentError, parse
from core.market.quotes import FxRate, LiveQuote
from core.market.today import effective_events, exact, moment, money, plain
from core.market.valuation import booking_problem, quantized, quote_estimate, rate_estimate
from core.portfolio_days import Change, Holding, RecordsUnreadable, Snapshot, identity_of
from core.texts import msg

logger = logging.getLogger(__name__)

ZERO, ONE, CENT = Decimal(0), Decimal(1), Decimal('0.01')
DIGITS = 60                              # working precision: products of ledger figures stay exact
LEDGER_SECONDS = 5.0

RANGES = ('3m', '6m', 'ytd', '1y', 'all')
THIN_TRADES = 10                         # fewer trades than this say little
FEW_SELLS = 3
SHORT_DAYS = 20
SOLD_JUMP = Decimal('2.5')               # a sold listing whose price moved more since its last trade may have been split
NEAR_JUMP = Decimal('1.8')               # ... and a price that moved more than this within NEAR_DAYS
NEAR_DAYS = 10
RATE_DAYS = 92                           # a trade is converted at a rate from at most this many days away, and marked after NEAR_DAYS
RANGE_MARGIN = Decimal('0.01')           # how far a price may lie outside its day's low and high
OFFSET_DAYS, OFFSET_PART = 3, 10         # days with a neighbouring session's price: at most 3, or one checked day in 10
LONE_DAYS = 20                           # checked days that outweigh a single price nobody can place
SAME_RUN, SAME_RATIO = 3, Decimal('0.005')    # days in a row off by the same ratio (within this) are a wrong adjustment
SPLIT_MARGIN = Decimal('0.15')           # how closely the bars must show a recorded split
SPLIT_SEARCH = 5                         # bars around the recorded day
INDEX_WAIT = 12.0                        # seconds the index may take longer than the stock

INDEX_OF = {'CN': 'IDX:000300', 'HK': 'IDX:HSI', 'US': 'IDX:SPX'}

SPLIT_SUSPECTED = msg('可能有拆分，待核对')
QUANTITY_DIFFERS = msg('买卖记录加起来和现在的持股数量对不上，待核对')
CORRECTED_START = msg('起点那天的持仓后来在账本里更正过，数量对不上，待核对')
ACCOUNT_ENDED = msg('账户「{account}」在 {day} 之后没有记录，不知道后来的情况')
NO_START_PRICE = msg('起点 {day} 的快照没有这只股票的价格')
NO_START_RATE = msg('起点 {day} 的快照没有 {currency} 汇率')
NO_SNAPSHOT_START = msg('还没有每日快照，不知道期初那天的价格')
EARLY_TRADES = msg('第一份快照之前就有买卖，不知道期初那天的价格')
NO_TRADE_RATE = msg('{day} 的成交没有那几天的 {currency} 汇率')
FAR_RATE, FAR_RATE_SHORT = msg('{day} 的成交按 {other} 的汇率折算'), msg('有成交按别的日子的汇率折算')
UNSURE_DAY = msg('快照的现金或持仓和账本对不上，有成交算在哪一天无法确定')
UNTIL_NOW = '9999-12-31'
UNVERIFIED_NOW = msg('现价或汇率未经核实')
NO_QUOTE = msg('没有可用的现价：{reason}')
NO_RATE = msg('没有可用的 {currency} 汇率')
NOTHING_COMPARABLE = msg('没有一只股票可以比较，原因见各股票')
NO_STOCKS = msg('这段时间没有股票持仓，也没有买卖')
NO_RECORDS = msg('还没有账本记录或每日快照')

NO_TRADES = msg('你的记录里没有这只股票')
NO_BAR = msg('{day} 没有日线，无法核对那天的成交价')
OUTSIDE = msg('{day} 的{what} {price} 不在当天日线的 {low} 至 {high} 之内')
OUTSIDE_MORE = msg('，这样的快照有 {count} 天')
OUTSIDE_WHY = msg('。可能是日期或价格记错、日线的复权口径不同，或账本少了一次拆分，先不给出比较')
GAP = msg('{day} 的日线有跳空，账本没有对应的拆分记录，先不给出比较')
SPLIT_UNSEEN = msg('账本在 {day} 记了 1 股变 {ratio} 股，那几天的日线没有相应的变化，先不给出比较')
NO_START_BAR = msg('{day} 及之前没有日线，不知道起点那天的价格')
NOT_READ_BEFORE = msg('{day} 之前的日线这次没有取到，请稍后重试')
WAITING = msg('成交日的收盘价还没有，暂不计入比较')
FIRST_WAITING = msg('第一次买入在 {day}，那天的收盘价还没有')
SPLIT_BETWEEN = msg('卖出和买回之间有拆分，买回部分按卖出时的股数和价格折算')
INDEX_LATE = msg('指数日线还在读取，稍后再看')

FIRST_BUY, HELD_IN_SNAPSHOT, HELD_AT_OPENING = msg('第一次买入'), msg('第一份持仓快照里已经有'), msg('账本期初已经有')


class ReviewUnavailable(RuntimeError):
    """The records exist but cannot be read now; ``reason`` is a fixed text to show."""

    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


class UnknownAccount(ValueError):
    """No record names this account; ``reason`` is a fixed text to show."""

    def __init__(self, account: str):
        self.reason = msg('没有名为「{account}」的账户', account=account[:40])
        super().__init__(self.reason)


# -- the records -----------------------------------------------------------------------------------------

@dataclass(frozen=True)
class Step:
    """A trade, a split or a change nobody can explain."""
    change: Change
    day: str                             # the exchange's own day; the snapshot's when that is not known

    @property
    def trade(self) -> bool:
        return self.change.kind == 'trade'


@dataclass(frozen=True)
class Line:
    """One listing in one account, from the account's first record until now."""
    account: str
    key: str                             # the listing (``portfolio_days.identity_of``)
    ticker: str
    name: str
    currency: str
    days: Tuple[Snapshot, ...]           # the account's snapshots, oldest first
    opened: Optional[str]                # the ledger's opening day, when no snapshot of the account is older
    opening: Decimal                     # shares held at that opening
    steps: Tuple[Step, ...]              # in the order they happened
    corrected: bool                      # a wrong entry reached a snapshot and was removed
    now: Optional[Decimal]               # shares held now; None when the account's records end early
    dividends: Tuple[Tuple[str, Decimal], ...]      # (day, amount), by day whenever they were booked

    def holding(self, snapshot: Snapshot) -> Optional[Holding]:
        return snapshot.accounts[self.account].positions.get(self.key)


@dataclass(frozen=True)
class Records:
    today: str
    lines: Tuple[Line, ...]
    accounts: Tuple[str, ...]
    openings: Mapping[str, str]          # account -> the ledger's opening day
    first_days: Mapping[str, str]        # account -> its first snapshot
    sales: Mapping[str, Mapping]         # ledger sale by event id: cost_price, realized
    respelled: Mapping[str, str]         # a listing's old, wrong key -> its key


_lock = threading.Lock()
_kept: Optional[Tuple[tuple, Records]] = None


def load_records(today: str, directory=None) -> Records:
    """What the ledger and the snapshots say up to ``today`` (``YYYY-MM-DD``, Shanghai). Kept until one of them changes."""
    global _kept
    try:
        signature = portfolio_days.snapshots_signature(directory)
        ledger = read_confirmed(directory, timeout=LEDGER_SECONDS)
        key = (str(portfolio_days.portfolio_directory() if directory is None else directory), today, signature,
               None if ledger is None else (ledger.revision, ledger.identity))
        with _lock:
            if _kept is not None and _kept[0] == key:
                return _kept[1]
        snapshots = portfolio_days.load_snapshots(directory)
    except RecordsUnreadable as exc:
        raise ReviewUnavailable(portfolio_days.UNREADABLE.format(what=msg('每日快照'))) from exc
    except LedgerUnavailable as exc:
        raise ReviewUnavailable(msg('{reason}，请稍后重试', reason=exc.reason)) from exc
    if snapshots.unread:                 # a day that is missing now would turn into a trade on the wrong day
        raise ReviewUnavailable(msg('{unread} 等 {count} 天的快照这次没有读出来，请稍后重试', unread=snapshots.unread[0],
                                    count=len(snapshots.unread)))
    # A record dated later than today has not happened yet.
    events = [event for event in (ledger.history() if ledger is not None else []) if event['date'] <= today]
    try:
        found = _records(today, snapshots, events, portfolio_days.shared_changes(snapshots, events, ledger, directory))
    except LedgerError as exc:
        logger.warning('the ledger does not replay: %s', type(exc).__name__)
        raise ReviewUnavailable(msg('账本的记录无法重放，请先在流水页检查')) from exc
    named = {line.key: line.name for line in found.lines if line.name != line.ticker}      # another account may have the name
    found = replace(found, lines=tuple(replace(line, name=named.get(line.key, line.name)) if line.name == line.ticker else line
                                       for line in found.lines))
    with _lock:
        _kept = (key, found)
    return found


def _sales(events: Sequence[Mapping]) -> Dict[str, Mapping]:
    """Each ledger sale's average cost and realised result, as the ledger itself works them out."""
    found: List[dict] = []
    try:
        replay(events, sales=found)
    except LedgerError:
        # An entry put right only after a later one was booked: without the reversed entries the ledger always replays.
        found = []
        replay(effective_events(events), sales=found)
    return {sale['event_id']: sale for sale in found}


def _records(today: str, snapshots: Mapping[str, Snapshot], events: Sequence[dict], quantity_changes: Sequence[Change]) -> Records:
    state = replay_as_of(events, today)['accounts'] if events else {}
    standing = effective_events(events)
    openings = {event['account']: event for event in standing if event['kind'] == 'opening'}
    days: Dict[str, List[Snapshot]] = {}
    respelled: Dict[str, str] = {}
    for snapshot in snapshots.values():
        for account, group in snapshot.accounts.items():
            days.setdefault(account, []).append(snapshot)
            for key, holding in group.positions.items():
                if identity_of(holding.ticker) != key:
                    respelled[identity_of(holding.ticker)] = key
    latest = max(snapshots, default=None)

    def listing(ticker: str) -> str:
        key = identity_of(ticker)
        return respelled.get(key, key)

    steps: Dict[Tuple[str, str], List[Change]] = {}
    corrected = set()
    for change in quantity_changes:
        if change.kind == 'correction':  # never a trade: the entry and its removal cancel out
            corrected.add((change.account, change.identity))
        else:
            steps.setdefault((change.account, change.identity), []).append(change)
    dividends: Dict[Tuple[str, str], List[Tuple[str, Decimal]]] = {}
    for event in standing:
        if event['kind'] == 'dividend' and event.get('ticker'):
            dividends.setdefault((event['account'], listing(event['ticker'])), []).append((event['date'], Decimal(event['amount'])))

    lines = []
    accounts = tuple(dict.fromkeys([*state, *days]))
    for account in accounts:
        own = tuple(days.get(account, ()))
        opening = openings.get(account)
        opened = opening['date'] if opening is not None and (not own or own[0].date >= opening['date']) else None
        start: Dict[str, Decimal] = {}
        for position in (opening or {}).get('positions') or []:
            start[listing(position['ticker'])] = start.get(listing(position['ticker']), ZERO) + Decimal(position['quantity'])
        booked: Dict[str, List[Mapping]] = {}
        for position in state.get(account, {}).get('positions', {}).values():
            booked.setdefault(listing(position['ticker']), []).append(position)
        ended = account not in state and (not own or own[-1].date != latest)
        keys = dict.fromkeys([key for snapshot in own for key in snapshot.accounts[account].positions]
                             + list(start) + list(booked) + [key for name, key in steps if name == account]
                             + [key for name, key in dividends if name == account])
        for key in keys:
            changes = steps.get((account, key), [])
            last = next((snapshot.accounts[account].positions[key] for snapshot in reversed(own)
                         if key in snapshot.accounts[account].positions), None)
            if account in state:
                now = sum((Decimal(position['quantity']) for position in booked.get(key, [])), ZERO)
            elif ended:
                now = None
            else:
                held = own[-1].accounts[account].positions.get(key)
                now = held.quantity if held is not None else ZERO
            position = booked.get(key, [None])[0]
            spelled = [position['ticker'] if position else None, last.ticker if last else None,
                       changes[-1].ticker if changes else None]
            ticker = next((text for text in spelled if text and identity_of(text) == key), key)
            names = [last.name if last else None, position['name'] if position else None, *(change.name for change in reversed(changes))]
            lines.append(Line(
                account=account, key=key, ticker=ticker,
                name=next((name for name in names if name and identity_of(name) != key), ticker),
                currency=last.currency if last else position['currency'] if position else changes[-1].currency if changes else _currency(key),
                days=own, opened=opened, opening=start.get(key, ZERO) if opened is not None else ZERO,
                steps=_in_order(changes), corrected=(account, key) in corrected, now=now,
                dividends=tuple(sorted(dividends.get((account, key), ()), key=lambda entry: entry[0]))))
    return Records(
        today=today, lines=tuple(lines), accounts=accounts, openings={name: event['date'] for name, event in openings.items()},
        first_days={name: own[0].date for name, own in days.items()}, sales=_sales(events), respelled=respelled)


def _in_order(changes: Sequence[Change]) -> Tuple[Step, ...]:
    """By the day they happened, not the day a snapshot first showed them; one day's in the ledger's order."""
    return tuple(sorted((Step(change, change.session or change.date) for change in changes), key=lambda step: step.day))


def _currency(ticker: str) -> str:
    try:
        return parse(ticker).currency
    except InstrumentError:
        return 'CNY'


def _market(ticker: str, currency: str) -> str:
    try:
        return parse(ticker).market
    except InstrumentError:
        return {'HKD': 'HK', 'USD': 'US'}.get(currency, 'CN')


def _of(records: Records, account: Optional[str]) -> List[Line]:
    if account is None:
        return list(records.lines)
    if account not in records.accounts:
        raise UnknownAccount(account)
    return [line for line in records.lines if line.account == account]


# -- shares across splits --------------------------------------------------------------------------------

def _factors(steps: Sequence[Step]) -> Tuple[List[Decimal], Decimal]:
    """``(for each step, how many shares one of its shares is after all later splits; the same for the start)``."""
    out, factor = [], ONE
    for step in reversed(steps):
        out.append(factor)
        if step.change.kind == 'split':
            factor *= step.change.ratio
    return out[::-1], factor


def _unexplained(line: Line, quantity: Decimal, steps: Sequence[Step]) -> Optional[str]:
    """Why the steps from ``quantity`` shares on are not the whole story, or ``None``."""
    unmatched = next((step for step in steps if step.change.kind == 'unmatched'), None)
    if unmatched is not None:
        return msg('{day}：{reason}', day=unmatched.day, reason=unmatched.change.reason)
    if line.now is None:
        return ACCOUNT_ENDED.format(account=line.account, day=line.days[-1].date)
    factors, whole = _factors(steps)
    quantity *= whole
    for step, factor in zip(steps, factors):
        if step.trade:
            quantity += step.change.delta * factor
            if quantity < -_slack(quantity):
                return QUANTITY_DIFFERS
    if abs(quantity - line.now) > _slack(line.now):
        return CORRECTED_START if line.corrected else QUANTITY_DIFFERS
    return None


def _slack(quantity: Decimal) -> Decimal:
    return max(abs(quantity), ONE) * portfolio_days.QUANTITY_TOLERANCE


def cents(value: Decimal) -> Decimal:
    return quantized(value, CENT)


# -- every stock, in CNY -----------------------------------------------------------------------------------

def range_start(range_key: str, today: str) -> Optional[str]:
    """The first day of the range; ``None`` for the whole history. It counts back from today as 收益与回撤 does
    (``performance.span_of``): three months to 23 December begin on 24 September, and the comparison starts from the last
    snapshot before that."""
    day = date.fromisoformat(today)
    if range_key == 'ytd':
        return date(day.year, 1, 1).isoformat()
    months = {'3m': 3, '6m': 6, '1y': 12}.get(range_key)
    if months is None:
        return None
    index = day.year * 12 + day.month - 1 - months
    year, month = index // 12, index % 12 + 1
    same = date(year, month, min(day.day, monthrange(year, month)[1]))
    return (same + timedelta(days=1)).isoformat()


@dataclass(frozen=True)
class _Start:
    """What a line held when the comparison begins, and what happened since."""
    day: str
    quantity: Decimal
    price: Optional[Decimal]
    rate: Optional[Decimal]
    estimated: bool
    steps: Tuple[Step, ...]
    since: str                           # dividends dated after this day belong to the comparison
    reason: Optional[str] = None


def _start(line: Line, since: Optional[str]) -> _Start:
    earlier = [snapshot for snapshot in line.days if since is not None and snapshot.date < since]
    base = earlier[-1] if earlier else line.days[0] if line.days else None
    from_opening = line.opened is not None and not earlier
    before = [step for step in line.steps if base is not None and not step.change.pending and step.change.date <= base.date]
    if from_opening and (base is None or before):
        # The ledger is older than the snapshots: no price is known for the day of the opening.
        reason = None if not line.opening else NO_SNAPSHOT_START if base is None else EARLY_TRADES
        return _Start(line.opened, line.opening, None, None, False, line.steps, '', reason)
    held = line.holding(base)
    steps = tuple(step for step in line.steps if step.change.pending or step.change.date > base.date)
    if held is None:
        return _Start(base.date, ZERO, None, None, False, steps, base.date)
    rate = ONE if held.currency == 'CNY' else held.fx_rate
    reason = (NO_START_PRICE.format(day=base.date) if held.price is None
              else NO_START_RATE.format(day=base.date, currency=held.currency) if rate is None else None)
    return _Start(base.date, held.quantity, held.price, rate, held.price_estimated, steps, base.date, reason)


@dataclass(frozen=True)
class _Now:
    price: Optional[Decimal]
    rate: Optional[Decimal]
    estimated: Optional[str]             # why the price or the rate is not a verified one
    reason: Optional[str]                # why there is none


def _now(line: Line, quotes: Mapping[str, LiveQuote], rates: Mapping[str, FxRate]) -> _Now:
    entry = rates.get(line.currency)
    rate = ONE if line.currency == 'CNY' else entry.rate if entry is not None and entry.rate is not None and entry.rate > 0 else None
    quote = quotes.get(line.ticker.strip().upper())
    problem = booking_problem(line.ticker, line.currency, quote)
    if problem:
        return _Now(None, rate, None, problem)
    if quote is None or not quote.usable or quote.price <= 0:
        return _Now(None, rate, None, NO_QUOTE.format(reason=(quote.reason if quote is not None else None) or msg('没有行情')))
    marked = quote_estimate(quote)
    if line.currency == 'CNY':
        return _Now(quote.price, ONE, marked[1] if marked else None, None)
    if rate is None:
        return _Now(quote.price, None, None, NO_RATE.format(currency=line.currency))
    marked = marked or rate_estimate(entry)
    return _Now(quote.price, rate, marked[1] if marked else None, None)


def _jump(line: Line, start: _Start, factors: Sequence[Decimal], price_now: Decimal) -> Optional[str]:
    """A move between two known prices that no ordinary trading explains: a split the records do not have, or a price
    typed wrong. Snapshots give a price for every day held, so a held listing's split shows from one day to the next.
    A single snapshot price that the days around it do not confirm is neither (``_without_lone``)."""
    seen: List[Tuple[str, int, Decimal]] = []
    splits = [step.change for step in start.steps if step.change.kind == 'split']
    for snapshot in line.days:
        held = line.holding(snapshot)
        if snapshot.date < start.day or held is None or held.price is None:
            continue
        price = held.price
        for split in splits:
            if split.pending or split.date > snapshot.date:
                price /= split.ratio
        seen.append((snapshot.date, 1, price))
    for step, factor in zip(start.steps, factors):
        if step.trade and step.change.price:
            seen.append((step.day, 0, step.change.price / factor))
    seen.sort(key=lambda entry: entry[:2])
    at = _first_jump(seen)
    if at is not None:
        reason = msg('{seen} 到 {seen2} 的价格相差太大，{split_suspected}', seen=seen[at - 1][0], seen2=seen[at][0],
                     split_suspected=SPLIT_SUSPECTED)
        seen = _without_lone(seen, at, price_now if line.now else None)
        if _first_jump(seen) is not None:
            return reason
    if not seen:
        return None
    if line.now:
        return SPLIT_SUSPECTED if _apart(seen[-1][2], price_now) > NEAR_JUMP else None
    last = next((step.change.price / factor for step, factor in reversed(list(zip(start.steps, factors))) if step.trade), seen[-1][2])
    return SPLIT_SUSPECTED if _apart(last, price_now) > SOLD_JUMP else None


def _apart(one: Decimal, other: Decimal) -> Decimal:
    return max(one, other) / min(one, other)


_Seen = List[Tuple[str, int, Decimal]]   # a known price: (day, 1 of a snapshot and 0 of a trade, price in shares of now)


def _first_jump(seen: _Seen) -> Optional[int]:
    """The position of the first price too far from the one before it."""
    for position, ((day, _, before), (later, _, after)) in enumerate(zip(seen, seen[1:]), 1):
        near = (date.fromisoformat(later) - date.fromisoformat(day)).days <= NEAR_DAYS
        if _apart(before, after) > (NEAR_JUMP if near else SOLD_JUMP):
            return position
    return None


def _without_lone(seen: _Seen, at: int, price_now: Optional[Decimal]) -> _Seen:
    """``seen`` without the price at ``at`` when that is a single wrong one: from a snapshot, among ``LONE_DAYS`` of them, on
    a day without a trade, and the next known price is back where the one before it was. After a split it would not be."""
    day, of_snapshot, _ = seen[at]
    following = seen[at + 1][2] if at + 1 < len(seen) else price_now
    lone = (of_snapshot and following is not None and _apart(seen[at - 1][2], following) <= NEAR_JUMP
            and sum(kind for _, kind, _ in seen) >= LONE_DAYS and not any(other == day and not kind for other, kind, _ in seen))
    return seen[:at] + seen[at + 1:] if lone else seen


@dataclass
class _Compared:
    line: Line
    start: _Start
    reason: Optional[str] = None
    estimated: Optional[str] = None      # why the figures are an estimate, in words that are the same for every listing
    detail: Optional[str] = None         # ... with the day and what the source said
    untouched: Decimal = ZERO
    dividends: Decimal = ZERO
    effects: Dict[int, Decimal] = field(default_factory=dict)      # by position in ``start.steps``


def _compare(line: Line, since: Optional[str], now: _Now) -> _Compared:
    start = _start(line, since)
    out = _Compared(line, start)
    out.reason = _unexplained(line, start.quantity, start.steps) or start.reason
    # Sold before the range and only a dividend since: nothing here has a price.
    priced = bool(start.quantity) or any(step.trade for step in start.steps)
    guessed = [step for step in start.steps if step.change.estimated]
    if guessed:
        out.estimated = msg('{count} 笔成交按每日快照估算', count=len(guessed))
    elif start.quantity and start.estimated:
        out.estimated = msg('起点 {day} 的价格是估算', day=start.day)
    elif any(step.change.unsure_in(start.since, UNTIL_NOW) for step in line.steps):
        out.estimated = UNSURE_DAY
    elif priced and now.estimated:
        out.estimated, out.detail = UNVERIFIED_NOW, msg('{unverified_now}：{estimated}', unverified_now=UNVERIFIED_NOW,
                                                        estimated=now.estimated)
    factors, whole = _factors(start.steps)
    rates = {}
    for step in start.steps:
        if step.trade and out.reason is None:
            rates[step.change], far = _trade_rate(line, step)
            if rates[step.change] is None:
                out.reason = NO_TRADE_RATE.format(day=step.day, currency=line.currency)
            if far and not out.estimated:
                out.estimated, out.detail = FAR_RATE_SHORT, far
    booked = [(day, _rate_on(line, day, now.rate), amount) for day, amount in line.dividends if day > start.since]
    if priced:
        out.reason = out.reason or now.reason
        if out.reason is None:
            out.reason = _jump(line, start, factors, now.price)
    elif out.reason is None:
        out.reason = booking_problem(line.ticker, line.currency, None)
    if out.reason is None and any(rate is None for _, rate, _ in booked):
        out.reason = NO_RATE.format(currency=line.currency)
    if out.reason is not None:
        return out
    worth = now.price * now.rate if priced else ZERO
    if start.quantity:
        out.untouched = cents(start.quantity * whole * worth - start.quantity * start.price * start.rate)
    for position, (step, factor) in enumerate(zip(start.steps, factors)):
        if not step.trade:
            continue
        change, rate = step.change, rates[step.change]
        # ``delta`` is negative for a sale, which turns the difference round.
        out.effects[position] = cents(change.delta * factor * worth - change.delta * change.price * rate - change.fee * rate)
    for day, rate, amount in booked:
        paid = cents(amount * rate)
        held, traded = _paid_for(start, factors, whole, day)
        for position, shares in traded:
            part = cents(amount * rate * shares / held)
            out.effects[position] += part
            paid -= part
        out.dividends += paid                # what is left is the start's, so that the parts still add up to what was paid
    return out


def _paid_for(start: _Start, factors: Sequence[Decimal], whole: Decimal, day: str) -> Tuple[Decimal, List[Tuple[int, Decimal]]]:
    """The shares a dividend booked on ``day`` was paid for, in today's shares: ``(all of them, [(step, the shares it added
    or took away)])``. Those held before that day; the money may come after the last share was sold, and then it is for the
    last ones held. ``(0, [])`` when the records hold none: the dividend is then no trade's."""
    traded = [(position, step.change.delta * factor) for position, (step, factor) in enumerate(zip(start.steps, factors))
              if step.trade and step.day < day]
    while True:
        held = start.quantity * whole + sum((shares for _, shares in traded), ZERO)
        if held > _slack(held):
            return held, traded
        if not traded:
            return ZERO, []
        traded.pop()


def _trade_rate(line: Line, step: Step) -> Tuple[Optional[Decimal], Optional[str]]:
    """``(CNY per unit, a note when the rate is another day's)``. The rate is the one of the snapshot that first shows the
    trade, or of the last one for a trade no snapshot shows yet: that may be weeks away, and for trades booked before the
    first snapshot months."""
    if line.currency == 'CNY':
        return ONE, None
    change = step.change
    other = change.prev_date if change.pending else change.date if change.prev_date else line.days[0].date
    apart = abs((date.fromisoformat(step.day) - date.fromisoformat(other)).days) if other else None
    if change.fx is None or apart is None or apart > RATE_DAYS:
        return None, None
    return change.fx, FAR_RATE.format(day=step.day, other=other) if apart > NEAR_DAYS else None


def _rate_on(line: Line, day: str, latest: Optional[Decimal]) -> Optional[Decimal]:
    """CNY per unit for money received on ``day``: the rate of the first snapshot that contains it, else today's."""
    if line.currency == 'CNY':
        return ONE
    return next((snapshot.fx[line.currency] for snapshot in line.days
                 if snapshot.date >= day and snapshot.fx.get(line.currency) is not None), latest)


def tickers_of(records: Records, account: Optional[str], range_key: str) -> Tuple[List[str], bool]:
    """The listings the overview needs a price of now, and whether it needs currency rates."""
    lines = [line for line, start in _concerned(records, account, range_start(range_key, records.today))]
    return list(dict.fromkeys(line.ticker for line in lines)), any(line.currency != 'CNY' for line in lines)


def _concerned(records: Records, account: Optional[str], since: Optional[str]) -> List[Tuple[Line, _Start]]:
    found = [(line, _start(line, since)) for line in _of(records, account)]
    return [(line, start) for line, start in found
            if start.quantity or start.steps or any(day > start.since for day, _ in line.dividends)]


def summarize(records: Records, range_key: str, account: Optional[str], quotes: Mapping[str, LiveQuote],
              rates: Mapping[str, FxRate]) -> dict:
    """The ``GET /api/trades/summary`` payload."""
    with localcontext() as context:
        context.prec = DIGITS
        return _summarize(records, range_key, account, quotes, rates)


def _summarize(records, range_key, account, quotes, rates) -> dict:
    since = range_start(range_key, records.today)
    compared: Dict[str, List[_Compared]] = {}
    for line, _ in _concerned(records, account, since):
        compared.setdefault(line.key, []).append(_compare(line, since, _now(line, quotes, rates)))
    rows, sells = [], []
    totals = {'untouched': ZERO, 'buys': ZERO, 'sells': ZERO, 'dividends': ZERO}
    for parts in compared.values():
        row, booked = _row(parts, records)
        rows.append(row)
        sells += booked
        if row['withheld_reason'] is None:
            for part in parts:
                totals['untouched'] += part.untouched
                totals['dividends'] += part.dividends
                for position, effect in part.effects.items():
                    totals['buys' if part.start.steps[position].change.delta > 0 else 'sells'] += effect
    rows.sort(key=lambda row: (row['withheld_reason'] is not None, -Decimal(row['effect_cny'] or 0), row['ticker']))
    sells.sort(key=lambda sell: (sell['date'], sell['ticker'], sell['account']), reverse=True)
    names = [account] if account is not None else records.accounts
    starts = [part.start.day for parts in compared.values() for part in parts]
    everything = [records.first_days[name] for name in names if name in records.first_days]
    opened = [records.openings[name] for name in names if name in records.openings]
    trades = [step for parts in compared.values() for part in parts for step in part.start.steps if step.trade]
    counted = [row for row in rows if row['withheld_reason'] is None]
    # ``trades`` and ``sells`` are all of them, as the rows are; what is said about the comparison counts only its own.
    own = [step for parts in compared.values() if all(part.reason is None for part in parts)
           for part in parts for step in part.start.steps if step.trade]
    effect = totals['buys'] + totals['sells']
    shown = {'actual_cny': totals['untouched'] + effect + totals['dividends'], 'untouched_cny': totals['untouched'], 'effect_cny': effect,
             'buys_effect_cny': totals['buys'], 'sells_effect_cny': totals['sells'], 'dividends_cny': totals['dividends']}
    used = [quotes.get(line.line.ticker.strip().upper()) for parts in compared.values() for line in parts if line.reason is None]
    times = [quote.quote_time for quote in used if quote is not None and quote.quote_time is not None]
    return {
        'from': min(starts, default=None), 'to': records.today if records.accounts else None,
        'ledger_from': min(opened, default=None), 'history_from': min(everything, default=None),
        'price_time': moment(max(times, default=None)), 'accounts': list(records.accounts),
        'total': {**{key: money(value) if counted else None for key, value in shown.items()},
                  'trades': len(trades), 'sells': sum(step.change.delta < 0 for step in trades),
                  'estimated_trades': sum(step.change.estimated for step in own),
                  'sample': 'thin' if len(own) < THIN_TRADES else 'ok',
                  'reason': None if counted else NOTHING_COMPARABLE if rows else NO_STOCKS},
        'rows': rows, 'withheld': len(rows) - len(counted), 'sells': sells, 'realized': _realized(sells),
        'reason': None if records.accounts else NO_RECORDS}


def _row(parts: Sequence[_Compared], records: Records) -> Tuple[dict, List[dict]]:
    line = next((part.line for part in parts if part.line.now), parts[0].line)
    withheld = next((part for part in parts if part.reason is not None), None)
    trades = [(part, position, step.change) for part in parts for position, step in enumerate(part.start.steps) if step.trade]
    effect = sum((value for part in parts for value in part.effects.values()), ZERO)
    untouched, dividends = sum((part.untouched for part in parts), ZERO), sum((part.dividends for part in parts), ZERO)
    figures = {'actual_cny': untouched + effect + dividends, 'untouched_cny': untouched, 'effect_cny': effect, 'dividends_cny': dividends}
    estimated, detail = next(((part.estimated, part.detail or part.estimated) for part in parts if part.estimated), (None, None))
    row = {
        'ticker': line.ticker, 'name': line.name, 'currency': line.currency, 'market': _market(line.key, line.currency),
        'still_held': any(part.line.now for part in parts),
        'buys': sum(change.delta > 0 for _, _, change in trades), 'sells': sum(change.delta < 0 for _, _, change in trades),
        **{key: None if withheld else money(value) for key, value in figures.items()},
        'estimated': estimated is not None, 'estimated_reason': estimated, 'estimated_detail': detail,
        'withheld_reason': withheld.reason if withheld else None}
    sells = [_sale(part.line, step, records, None if withheld else part.effects[position])
             for part in parts for position, step in enumerate(part.start.steps) if step.trade and step.change.delta < 0]
    return row, sells


def _booked(line: Line, step: Step, records: Records) -> Tuple[Optional[Decimal], Optional[Decimal]]:
    """``(average cost, realised result)`` of a sale: the ledger's own, or by the snapshot before it."""
    change = step.change
    if change.source == 'ledger':
        sale = records.sales.get(change.event_id)
        return (sale['cost_price'], sale['realized']) if sale is not None else (None, None)
    before = next((snapshot for snapshot in line.days if snapshot.date == change.prev_date), None)
    held = line.holding(before) if before is not None else None
    if held is None or held.cost_price <= 0:
        return None, None
    return held.cost_price, -change.delta * (change.price - held.cost_price) - change.fee


def _sale(line: Line, step: Step, records: Records, effect: Optional[Decimal]) -> dict:
    change = step.change
    cost, realized = _booked(line, step, records)
    return {'event_id': change.event_id, 'date': step.day, 'account': line.account, 'ticker': line.ticker, 'name': line.name,
            'currency': line.currency, 'quantity': exact(-change.delta), 'price': exact(change.price), 'cost_price': exact(cost),
            'fee': None if change.estimated else exact(change.fee), 'realized': exact(realized), 'effect': money(effect),
            'estimated': change.estimated}


def _realized(sells: Sequence[Mapping]) -> Dict[str, dict]:
    """The ledger's sales, each currency by itself: never a sum across currencies."""
    found: Dict[str, List[Decimal]] = {}
    for sell in sells:
        if not sell['estimated'] and sell['realized'] is not None:
            found.setdefault(sell['currency'], []).append(Decimal(sell['realized']))
    out = {}
    for currency in sorted(found):
        values = found[currency]
        gains, losses = [value for value in values if value > 0], [value for value in values if value < 0]
        gain = sum(gains, ZERO) / len(gains) if gains else None
        loss = sum(losses, ZERO) / len(losses) if losses else None
        out[currency] = {'amount': exact(sum(values, ZERO)), 'sells': len(values), 'wins': len(gains), 'avg_gain': money(gain),
                         'avg_loss': money(loss), 'payoff': plain(-gain / loss, 4) if gains and losses else None}
    return out


# -- one stock, in its own currency -------------------------------------------------------------------------

@dataclass(frozen=True)
class _Origin:
    """Where a line's comparison begins."""
    day: str
    quantity: Decimal                    # shares held at that day's close; 0 when it begins with a purchase
    why: str
    steps: Tuple[Step, ...]


def _origin(line: Line, clock: SessionClock) -> Optional[_Origin]:
    """The first day held, or the first purchase; ``None`` when the account never had the stock."""
    if line.opened is not None:
        day, quantity, why, steps = line.opened, line.opening, HELD_AT_OPENING, line.steps
    elif line.days:
        first = line.days[0]
        held = line.holding(first)
        day, quantity, why = first.date, held.quantity if held is not None else ZERO, HELD_IN_SNAPSHOT
        steps = tuple(step for step in line.steps if step.change.pending or step.change.date > first.date)
    else:
        return None
    if quantity:
        try:
            day = snapshot_session(clock, _market(line.key, line.currency), day).isoformat()
        except RuntimeError:
            pass                         # a year without a calendar: the day itself
        return _Origin(day, quantity, why, steps)
    if not steps:
        return None
    return _Origin(steps[0].day, ZERO, FIRST_BUY, steps)


@dataclass(frozen=True)
class _Bar:
    day: str
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal


class _Withheld(Exception):
    """The comparison cannot be trusted; the text says why. ``step``: the trade it was found at."""

    def __init__(self, reason: str, step: Optional[Step] = None):
        super().__init__(reason)
        self.reason, self.step = reason, step


@dataclass
class _Gap:
    """Shares sold and not bought again yet, in shares of the last day."""
    step: Step
    open: Decimal


@dataclass
class _SaleResult:
    quantity: Decimal                    # shares of the last day
    price: Decimal
    fee: Decimal
    factor: Decimal
    back: Decimal = ZERO                 # bought again
    paid: Decimal = ZERO                 # for those
    fees: Decimal = ZERO                 # the matched purchases' share of their fees
    split_since: bool = False            # a split while some of it was not bought again
    split_between: bool = False          # ... and then some of it was


@dataclass
class _Track:
    """One account's days: ``actual``, ``kept``, ``quantity`` and ``index`` by bar from ``first`` on."""
    first: int
    actual: List[Decimal]
    kept: List[Decimal]
    quantity: List[Decimal]
    index: Optional[List[Decimal]]
    sales: Dict[Step, _SaleResult]
    capped: bool


@dataclass(frozen=True)
class _Odd:
    """A snapshot's price outside its day's low and high."""
    price: Decimal
    ratio: Decimal                       # to that day's close, both in shares of the last day
    scale: Decimal                       # what turns the bar's prices into the snapshot's


@dataclass
class _Checked:
    """How one account's prices fit the bars, by the exchange's day."""
    busy: set                                                      # the first day, and every day with a trade
    ratios: Dict[str, Decimal] = field(default_factory=dict)       # every checked snapshot price, to its day's close
    outside: Dict[str, _Odd] = field(default_factory=dict)         # those that do not fit their own day
    offset: Dict[str, None] = field(default_factory=dict)          # ... but the session before or after
    unplaced: Dict[str, None] = field(default_factory=dict)        # ... nor one of these
    trades: int = 0                                                # estimated trades at an offset price
    booked: int = 0                                                # the ledger's trades, all within their days


@dataclass(frozen=True)
class _Snapshots:
    """The odd snapshot prices that were let pass."""
    offset: int
    trades: int
    lone: Optional[Tuple[str, Decimal]]


Prices = Callable[..., object]           # core.market.closes.daily_closes


def _bars(closes) -> List[_Bar]:
    def number(value) -> Decimal:
        return Decimal(repr(float(value)))
    return [_Bar(row.Index.strftime('%Y-%m-%d'), number(row.open), number(row.high), number(row.low), number(row.close))
            for row in closes.frame.itertuples()]


def _split_bars(bars: Sequence[_Bar], splits: Sequence[Step], adjusted: bool) -> List[Decimal]:
    """For every bar, how many shares of the last day one share of that day is. In unadjusted prices the split must be
    seen on its day, or within ``SPLIT_SEARCH`` bars of it (the shares were booked a little later)."""
    factors = [ONE] * len(bars)
    for step in splits:
        ratio = step.change.ratio
        due = next(position for position, bar in enumerate(bars) if bar.day >= step.day)

        def shown(position: int) -> bool:
            if not 0 < position < len(bars):
                return False
            before, bar = bars[position - 1].close, bars[position]
            return any(abs(before / price / ratio - 1) <= SPLIT_MARGIN for price in (bar.open, bar.close))
        if due > 0 and not adjusted and not shown(due):
            nearby = [due + sign * distance for distance in range(1, SPLIT_SEARCH + 1) for sign in (-1, 1)]
            due = next((position for position in nearby if shown(position)), None)
            if due is None:
                raise _Withheld(SPLIT_UNSEEN.format(day=step.day, ratio=exact(ratio)))
        for position in range(due):
            factors[position] *= ratio
    return factors


def _check(price: Decimal, bar: _Bar, factor: Decimal) -> bool:
    return bar.low / factor * (1 - RANGE_MARGIN) <= price <= bar.high / factor * (1 + RANGE_MARGIN)


def _look_at_prices(line: Line, origin: _Origin, steps: Sequence[Step], bars: Sequence[_Bar], units: Sequence[Decimal],
                    factors: Sequence[Decimal], adjusted: bool, clock: SessionClock) -> _Checked:
    """How one account's prices fit the bars. A ledger's trade outside its own day's low and high withholds at once; what the
    snapshots' prices say is judged for all accounts together (``_judge``). ``units`` turns a price of a day into one of the
    last day; the bars' own unit is that already when they are split-adjusted."""
    at = {bar.day: position for position, bar in enumerate(bars)}
    own = [ONE if adjusted else unit for unit in units]
    out = _Checked(busy={origin.day})

    def fits(price: Decimal, position: int, *per: int) -> bool:
        """The price lies in that session's range, quoted in the shares of one of the days ``per`` (a split may lie between)."""
        return 0 <= position < len(bars) and any(_check(price / units[day], bars[position], own[position]) for day in {position, *per})

    def beside(price: Decimal, position: int) -> bool:
        return fits(price, position - 1, position) or fits(price, position + 1, position)

    def odd(price: Decimal, position: int) -> _Odd:
        return _Odd(price, price / units[position] / (bars[position].close / own[position]), units[position] / own[position])
    for step, factor in zip(steps, factors):
        if not step.trade:
            continue
        out.busy.add(step.day)
        price, position = step.change.price, at.get(step.day)
        if position is not None and _check(price / factor, bars[position], own[position]):
            if not step.change.estimated:
                out.booked += 1
            continue
        # An estimated trade has a snapshot's price; the opening's cost, which stands in where there is none, is no such price.
        if step.change.estimated and step.change.reason != portfolio_days.OPENING_PRICE:
            after = next((index for index, bar in enumerate(bars) if bar.day > step.day), len(bars))
            if fits(price, after - 1) or fits(price, after) if position is None else beside(price, position):
                out.offset[step.day] = None
                out.trades += 1
                if position is not None:
                    out.outside[step.day] = odd(price, position)
                continue
        if position is None:
            raise _Withheld(NO_BAR.format(day=step.day), step)
        raise _outside(bars[position], msg('估算成交价') if step.change.estimated else msg('成交价'), price, factor / own[position], step)
    market = _market(line.key, line.currency)
    for snapshot in line.days:
        held = line.holding(snapshot)
        if held is None or held.price is None or held.price_estimated:
            continue
        try:
            session = snapshot_session(clock, market, snapshot.date).isoformat()
        except RuntimeError:
            continue
        position = at.get(session)
        if position is None or session < origin.day:
            continue
        found = odd(held.price, position)
        inside = fits(held.price, position)
        if session not in out.ratios or not inside:
            out.ratios[session] = found.ratio
        if inside:
            continue
        out.outside[session] = found
        (out.offset if beside(held.price, position) else out.unplaced)[session] = None
    return out


def _outside(bar: _Bar, what: str, price: Decimal, scale: Decimal, step: Optional[Step] = None, more: str = '') -> _Withheld:
    return _Withheld(OUTSIDE.format(day=bar.day, what=what, price=plain(price, 4), low=plain(bar.low * scale, 4),
                                    high=plain(bar.high * scale, 4)) + more + OUTSIDE_WHY, step)


def _judge(checks: Sequence[_Checked], bars: Sequence[_Bar]) -> _Snapshots:
    """What the snapshots' odd prices mean, for all accounts together: they hold one stock and are compared with the same
    bars. Withholds but for the few the module docstring allows."""
    ratios: Dict[str, Decimal] = {}
    outside: Dict[str, _Odd] = {}
    for check in checks:
        for day, ratio in check.ratios.items():
            if day not in ratios or day in check.outside:
                ratios[day] = ratio
        outside.update(check.outside)
    checked = sorted(ratios)
    unplaced = sorted({day for check in checks for day in check.unplaced})
    offset = sorted({day for check in checks for day in check.offset if day not in unplaced})
    at = {bar.day: bar for bar in bars}

    def refuse(days: Sequence[str]) -> None:
        odd = outside.get(days[0])
        if odd is None:                              # an estimated trade on a day without a bar
            raise _Withheld(NO_BAR.format(day=days[0]))
        raise _outside(at[days[0]], msg('快照价格'), odd.price, odd.scale, more=OUTSIDE_MORE.format(count=len(days)) if len(days) > 1 else '')
    if unplaced:
        busy = {checked[0], checked[-1]}.union(*(check.busy for check in checks))
        if len(unplaced) > 1 or unplaced[0] in busy or len(checked) < LONE_DAYS:
            refuse(unplaced)
    run: List[str] = []                              # checked days in a row off by one ratio
    for day in checked:
        run.append(day)
        while _apart(max(ratios[entry] for entry in run), min(ratios[entry] for entry in run)) > 1 + SAME_RATIO:
            run.pop(0)
        odd_ones = [entry for entry in run if entry in outside]
        if odd_ones and (len(run) >= SAME_RUN or len(run) > 1 and run[0] == checked[0]):
            refuse(odd_ones)
    confirmed = sum(day not in outside for day in checked) + sum(check.booked for check in checks)
    if len(offset) > max(OFFSET_DAYS, len(checked) // OFFSET_PART) or len(offset) > confirmed:
        refuse(offset)
    return _Snapshots(len(offset), sum(check.trades for check in checks), (unplaced[0], outside[unplaced[0]].price) if unplaced else None)


def _check_gaps(closes, bars: Sequence[_Bar], units: Sequence[Decimal], origin: _Origin, ticker: str) -> None:
    """A jump that is left once the recorded splits are taken out is a split nobody recorded, or cannot be told from one."""
    gaps = closes.gaps
    if not closes.split_adjusted and any(unit != ONE for unit in units):
        from backtesting.data.quality import scan_corporate_action_gaps
        frame = closes.frame.copy()
        for name in ('open', 'high', 'low', 'close'):
            frame[name] = [float(getattr(bar, name) / unit) for bar, unit in zip(bars, units)]
        gaps = [event.date for event in scan_corporate_action_gaps(frame, symbol=ticker)]
    unexplained = next((day for day in gaps if day > origin.day), None)
    if unexplained is not None:
        raise _Withheld(GAP.format(day=unexplained))


def _follow(line: Line, origin: _Origin, steps: Sequence[Step], bars: Sequence[_Bar], units: Sequence[Decimal],
            factors: Sequence[Decimal], whole: Decimal, adjusted: bool, levels: Optional[Sequence[Optional[Decimal]]]) -> _Track:
    """One account through the days, in shares and prices of the last day."""
    first = max((position for position, bar in enumerate(bars) if bar.day <= origin.day), default=None)
    if first is None:
        raise _Withheld(NO_START_BAR.format(day=origin.day))
    prices = [bar.close if adjusted else bar.close / unit for bar, unit in zip(bars, units)]
    quantity = kept = origin.quantity * whole
    cash = kept_cash = -quantity * prices[first]
    level = levels[first] if levels is not None else None
    index_units, index_cash = (quantity * prices[first] / level, cash) if level else (ZERO, cash)
    indexed = levels is not None and all(level is not None for level in levels[first:])
    gaps: List[_Gap] = []
    track = _Track(first, [], [], [], [] if indexed else None, {}, False)
    todo = list(zip(steps, factors))
    dividends = [entry for entry in line.dividends if entry[0] > origin.day]
    for position in range(first, len(bars)):
        day, price = bars[position].day, prices[position]
        while todo and todo[0][0].day <= day:
            step, factor = todo.pop(0)
            if not step.trade:
                for gap in gaps:
                    track.sales[gap.step].split_since = True
                continue
            change = step.change
            size, paid = abs(change.delta) * factor, change.price / factor
            if change.delta > 0:
                left = size
                while left > 0 and gaps:
                    gap = gaps[0]
                    part = min(left, gap.open)
                    sale = track.sales[gap.step]
                    sale.back += part
                    sale.paid += part * paid
                    sale.fees += change.fee * part / size
                    sale.split_between = sale.split_between or sale.split_since
                    gap.open -= part
                    left -= part
                    if gap.open <= _slack(size):
                        gaps.pop(0)
                quantity += size
                cash -= size * paid + change.fee
                kept += left
                kept_cash -= left * paid + change.fee * left / size
                moved = size * paid + change.fee
            else:
                quantity -= size
                cash += size * paid - change.fee
                track.sales[step] = _SaleResult(size, paid, change.fee, factor)
                gaps.append(_Gap(step, size))
                moved = change.fee - size * paid
            if indexed:
                if moved < 0 and -moved > index_units * levels[position]:
                    moved, track.capped = -index_units * levels[position], True
                index_units += moved / levels[position]
                index_cash -= moved
        while dividends and dividends[0][0] <= day:
            _, amount = dividends.pop(0)
            cash += amount
            kept_cash += amount
        track.actual.append(quantity * price + cash)
        track.kept.append(kept * price + kept_cash)
        track.quantity.append(quantity if adjusted else quantity / units[position])
        if indexed:
            track.index.append(index_units * levels[position] + index_cash)
    return track


def _levels(index, bars: Sequence[_Bar]) -> Optional[List[Optional[Decimal]]]:
    """The index on every bar's day: its last close up to that day, nothing after its last one."""
    if index is None or index.frame is None:
        return None
    out = []
    for bar in bars:
        found = index.on(bar.day) if bar.day <= index.last_date else None
        out.append(found[1] if found else None)
    return out


_workers = ThreadPoolExecutor(max_workers=2, thread_name_prefix='trade-review-index')


def review(records: Records, ticker: str, account: Optional[str] = None, *, closes: Optional[Prices] = None) -> dict:
    """The ``GET /api/trades/review`` payload. It may wait for a price provider."""
    with localcontext() as context:
        context.prec = DIGITS
        return _review(records, ticker, account, closes)


def _review(records: Records, ticker: str, account: Optional[str], closes: Optional[Prices]) -> dict:
    from core.market.closes import daily_closes, index_name
    ask = closes or daily_closes
    clock = SessionClock()
    key = identity_of(ticker)
    key = records.respelled.get(key, key)
    found = [(line, _origin(line, clock)) for line in _of(records, account) if line.key == key]
    lines = [(line, origin) for line, origin in found if origin is not None]
    if not lines:
        return _payload(ticker, None, None, None, reason=NO_TRADES)
    lead = next((line for line, _ in lines if line.now), lines[0][0])
    _, origin = min(lines, key=lambda pair: pair[1].day)
    trades = sorted(((line, step) for line, own in lines for step in own.steps if step.trade), key=lambda pair: pair[1].day)
    out = _payload(lead.ticker, lead, origin.day, origin.why)
    out['trades'] = [_trade(line, step, records) for line, step in trades]
    fees = [step.change.fee for _, step in trades if not step.change.estimated]
    booked = [value for value in (_booked(line, step, records)[1] for line, step in trades
                                  if step.change.delta < 0 and not step.change.estimated) if value is not None]
    out['summary'].update(fees=None if trades and not fees else money(sum(fees, ZERO)), dividends=money(_dividends(lines, records.today)),
                          realized=exact(sum(booked, ZERO)) if booked else None)
    caveats = _Caveats(out['caveats'])
    caveats.about_trades(trades, lines, origin)

    unexplained = next((reason for reason in (booking_problem(lead.ticker, lead.currency, None),
                                              *(_unexplained(line, own.quantity, own.steps) for line, own in lines)) if reason), None)
    if unexplained:
        out['reason'] = unexplained
        return out
    begin = (date.fromisoformat(origin.day) - timedelta(days=20)).isoformat()
    index_ticker = INDEX_OF[_market(lead.key, lead.currency)]
    index_call = _workers.submit(ask, index_ticker, begin, records.today)
    prices = ask(lead.key, begin, records.today)
    out.update(source=prices.source, demo=prices.demo, fetched_at=prices.fetched_at)
    if prices.frame is None:
        out['reason'] = prices.reason
        return out
    out['to'] = prices.last_date
    if prices.missing_before is not None and prices.missing_before > origin.day:
        out['reason'] = NOT_READ_BEFORE.format(day=prices.missing_before)
        return out
    if origin.day > prices.last_date:
        out['reason'] = FIRST_WAITING.format(day=origin.day)
        return out
    try:
        index = index_call.result(INDEX_WAIT)
        problem = index.reason
    except Late:
        index, problem = None, INDEX_LATE
    bars = _bars(prices)
    levels = _levels(index, bars)
    out['index'] = {'ticker': index_ticker, 'name': index_name(index_ticker)}
    try:
        scaled = [(line, own, _scaled(own, bars, prices)) for line, own in lines if own.day <= prices.last_date]
        snapshots = _judge([_look_at_prices(line, own, scale.steps, bars, scale.units, scale.factors, prices.split_adjusted, clock)
                            for line, own, scale in scaled], bars)
        tracks = [(line, own, _account_track(line, own, bars, prices, levels, scale)) for line, own, scale in scaled]
    except _Withheld as exc:
        out['reason'] = exc.reason
        for entry, (_, step) in zip(out['trades'], trades):
            if step is exc.step:
                entry['reason'] = msg('这笔成交和日线对不上')
        return out
    _add_up(out, tracks, trades, bars, prices, origin.day)
    out['summary']['dividends'] = money(_dividends(lines, prices.last_date))
    caveats.about_snapshots(snapshots)
    caveats.about_prices(prices, bars, tracks, index_ok=out['summary']['index_pnl'] is not None, problem=problem)
    return out


def _dividends(lines, last: str) -> Decimal:
    return sum((amount for line, own in lines for day, amount in line.dividends if own.day < day <= last), ZERO)


@dataclass(frozen=True)
class _Scale:
    """What turns one account's shares and prices, and the bars', into those of the last day."""
    steps: Tuple[Step, ...]              # up to the last close: later trades and splits are not in the prices yet
    units: List[Decimal]                 # by bar (``_split_bars``)
    factors: List[Decimal]               # by step (``_factors``)
    whole: Decimal                       # for the start


def _scaled(origin: _Origin, bars: Sequence[_Bar], prices) -> _Scale:
    steps = tuple(step for step in origin.steps if step.day <= prices.last_date)
    units = _split_bars(bars, [step for step in steps if step.change.kind == 'split'], prices.split_adjusted)
    return _Scale(steps, units, *_factors(steps))


def _account_track(line: Line, origin: _Origin, bars: Sequence[_Bar], prices, levels, scale: _Scale) -> _Track:
    _check_gaps(prices, bars, scale.units, origin, line.key)
    return _follow(line, origin, scale.steps, bars, scale.units, scale.factors, scale.whole, prices.split_adjusted, levels)


def _add_up(out: dict, tracks, trades, bars: Sequence[_Bar], prices, since: str) -> None:
    """The accounts' days added up, and each sale's effect. A listing suspended on the first day is valued at the close
    before it; its line starts with the first bar after."""
    first = next((position for position, bar in enumerate(bars) if bar.day >= since), len(bars) - 1)
    with_index = all(track.index is not None for _, _, track in tracks)
    points = []
    for position in range(first, len(bars)):
        here = [(track, position - track.first) for _, _, track in tracks if position >= track.first]
        points.append({
            'date': bars[position].day, 'close': exact(bars[position].close),
            'quantity': exact(sum((track.quantity[at] for track, at in here), ZERO)),
            'actual_pnl': money(sum((track.actual[at] for track, at in here), ZERO)),
            'kept_pnl': money(sum((track.kept[at] for track, at in here), ZERO)),
            'index_pnl': money(sum((track.index[at] for track, at in here), ZERO)) if with_index else None})
    effects = {}
    for _, _, track in tracks:
        for step, sale in track.sales.items():
            effects[step.change] = _effect(sale, bars[-1].close)       # the last bar is in shares of the last day either way
    total = ZERO
    for entry, (_, step) in zip(out['trades'], trades):
        if step.day > prices.last_date:
            entry['reason'] = WAITING
        elif step.change in effects:
            result = effects[step.change]
            total += result.pop('total')
            entry.update(result)
    # The last day's figures are made of the rounded effects, so that they add up as they are shown.
    actual = Decimal(points[-1]['actual_pnl'])
    points[-1]['kept_pnl'] = money(actual - total)
    out['points'] = points
    out['summary'].update(actual_pnl=money(actual), kept_pnl=money(actual - total), sell_effect=money(total),
                          index_pnl=points[-1]['index_pnl'])


def _effect(sale: _SaleResult, latest: Decimal) -> dict:
    """What a sale brought against keeping the shares, in the sale's own shares and prices."""
    left = sale.quantity - sale.back
    if left <= _slack(sale.quantity):
        left = ZERO
    back = cents(sale.back * sale.price - sale.paid - sale.fees - sale.fee * (sale.quantity - left) / sale.quantity) if sale.back else ZERO
    rest = cents(left * (sale.price - latest) - sale.fee * left / sale.quantity) if left else ZERO
    out = {'bought_back': None, 'not_bought_back': None, 'effect': money(back + rest), 'total': back + rest}
    if sale.back:
        out['bought_back'] = {'quantity': exact(_round(sale.back / sale.factor)), 'price': plain(sale.paid / sale.back * sale.factor, 6),
                              'effect': money(back)}
        if sale.split_between and sale.factor != ONE:
            out['reason'] = SPLIT_BETWEEN
    if left:
        out['not_bought_back'] = {'quantity': exact(_round(left / sale.factor)), 'effect': money(rest)}
    return out


def _round(quantity: Decimal) -> Decimal:
    """A number of shares without the noise of a division (100 shares, not 99.999…)."""
    return quantized(quantity, Decimal('1e-8'))


def _payload(ticker: str, line: Optional[Line], since: Optional[str], why: Optional[str], reason: Optional[str] = None) -> dict:
    return {'ticker': line.ticker if line else ticker, 'name': line.name if line else ticker,
            'currency': line.currency if line else _currency(ticker), 'from': since, 'start_reason': why, 'to': None, 'source': None,
            'demo': False, 'fetched_at': None, 'points': [], 'trades': [],
            'summary': {'actual_pnl': None, 'kept_pnl': None, 'sell_effect': None, 'index_pnl': None, 'fees': None, 'dividends': None,
                        'realized': None},
            'index': None, 'caveats': [], 'reason': reason}


def _trade(line: Line, step: Step, records: Records) -> dict:
    change = step.change
    cost, realized = _booked(line, step, records) if change.delta < 0 else (None, None)
    return {'event_id': change.event_id, 'date': step.day, 'account': line.account, 'side': 'buy' if change.delta > 0 else 'sell',
            'quantity': exact(abs(change.delta)), 'price': exact(change.price), 'fee': None if change.estimated else exact(change.fee),
            'estimated': change.estimated, 'bought_back': None, 'not_bought_back': None, 'effect': None, 'reason': change.reason,
            'estimated_reason': change.reason if change.estimated else None, 'cost_price': exact(cost), 'realized': exact(realized)}


class _Caveats:
    """What the reader must know, as data: ``{code, level, text}``."""

    def __init__(self, entries: List[dict]):
        self.entries = entries

    def add(self, code: str, level: str, text: str) -> None:
        self.entries.append({'code': code, 'level': level, 'text': text})

    def about_trades(self, trades, lines, origin: _Origin) -> None:
        guessed = sum(step.change.estimated for _, step in trades)
        sells = sum(step.change.delta < 0 for _, step in trades)
        if guessed:
            self.add('estimated_trades', 'warn', msg('{guessed} 笔成交来自账本之前的每日快照：按快照价估算，没有手续费，日期可能差一个交易日',
                                                     guessed=guessed))
        held = [own for _, own in lines if own.quantity]
        if held:
            self.add('start_held', 'info', msg('{day} 时已经持有，之前何时买入、花了多少没有记录，所以从当天收盘价算起，和持仓页的总盈亏不会相等', day=origin.day))
        if 0 < sells < FEW_SELLS:
            self.add('few_sells', 'warn', msg('只有 {sells} 次卖出，样本太少，只供回看', sells=sells))
        if sells:
            self.add('missed_dividends', 'info', msg('假如没卖，卖掉的股份还会收到的分红没有计入「一直没卖」'))

    def about_snapshots(self, found: _Snapshots) -> None:
        """The snapshot prices that were let pass."""
        if found.offset:
            used = msg('其中 {trades} 笔估算成交用的是这样的价格', trades=found.trades) if found.trades else msg('不影响买卖价格')
            self.add('snapshot_offset', 'info', msg('有 {offset} 天的旧快照价格来自前后一个交易日，{used}', offset=found.offset,
                                                    used=used))
        if found.lone is not None:
            day, price = found.lone
            self.add('snapshot_price_off', 'warn', msg('{day} 的快照价格 {price} 和当天及前后一个交易日的日线都对不上，没有用它计算', day=day,
                                                       price=plain(price, 4)))

    def about_prices(self, prices, bars, tracks, *, index_ok: bool, problem: Optional[str]) -> None:
        first = min(track.first for _, _, track in tracks)
        if len(bars) - first < SHORT_DAYS:
            self.add('short_period', 'warn', msg('只有 {count} 个交易日，时间太短，结果随时会变', count=len(bars) - first))
        late = sum(step.trade and step.day > prices.last_date for _, own, _ in tracks for step in own.steps)
        if late:
            self.add('waiting', 'info', msg('{late} 笔成交在 {last_date} 之后，等当天收盘价有了再计入', late=late,
                                            last_date=prices.last_date))
        if index_ok:
            self.add('index_excludes_dividends', 'info', msg('指数为价格指数，不含股息'))
            if any(track.capped for _, _, track in tracks):
                self.add('index_capped', 'info', msg('有的卖出金额超过了指数部分当时的市值，超出的部分没有从指数里取出'))
        else:
            self.add('index_missing', 'warn', msg('没有指数的比较：{problem}', problem=problem or msg('指数日线比股票的少几天')))
        if prices.demo:
            self.add('demo_prices', 'info', msg('演示数据：日线为虚构'))
        elif prices.note:
            self.add('prices_note', 'info', prices.note)
