"""How the portfolio did: returns, drawdown, borrowing, and which holdings the result came from.

Pure functions over ``core.portfolio_days`` and the confirmed ledger's events: nothing here reads a file, asks the
network or knows about HTTP (``backend/api/performance.py`` does). Every number is a ``Decimal`` and leaves as a decimal
string: money in CNY to the cent, ratios (not percent) to ten places. ``None`` means the figure cannot be worked out,
and a reason (``core.texts.msg``) stands next to it; it is never 0. ``docs/ACCOUNTING.md`` has the definitions in prose.

Returns (``performance``)
    V is a day's net assets (borrowed cash is negative), C the contributed capital. A day's flow is the change of C,
    never the flow stored in ``history.csv`` and never a ledger date. ``pnl = V - V' - flow`` and ``return = pnl / V'``,
    unknown when V' is not positive: the chain is broken there, and what is linked past it is unknown too. Flows count
    as arriving at the end of their day, which is an approximation.

    An account that enters or leaves the records brings or takes its net assets, not its contributed capital: the profit
    or loss it made elsewhere is no result of that day (``_moved_with_accounts``, where both days have a snapshot).
    A period's result is the sum of its days' results. ``quality.notes`` names those days, a ledger opened with another
    contributed capital than the snapshots had, returns on next to nothing, and days on which much money came or went.

    ``index`` is 1 on the base row and grows by ``1 + return``. The base row is the last one before the range starts, or
    the first row of all. ``drawdown`` compares with the highest index since the base row; ``current_drawdown`` always
    with the highest of the whole history, so it is the same for every range.

    ``1m`` to ``1y`` and ``ytd`` count from today in Shanghai, as the trade review's do: in January ``ytd`` has no row
    until the year's first one is saved.

    A range is made of the days on the axis (``DayRow.date``), as months are, so a month asked for by its first and last
    day has the result its month cell shows. A weekend day asked for on its own means that week's Friday, where its row
    stands: the ``source_date`` of any row finds that row.

Contribution (``contribution``)
    Between two consecutive snapshots of an account, per listing: the change of its market value, minus what was paid
    for it (``portfolio_days.quantity_changes``, at the day's rate, fees included), plus the dividends booked to it. What
    is left after the fund, the exchange-rate move of the cash, and fees and interest is ``unexplained``: it is always
    returned, so that the parts always add up to the range's result.

    A row that rests on an estimate says why in ``estimated_reason``: fixed sentences joined by ``；`` in a fixed order,
    without times, codes or quantities, so that rows with one cause have one text. ``estimated_detail`` has those.

    A snapshot priced from the session before or after moves a listing's result from one day to the next; over a range it
    cancels out, and nothing is withheld for it.

Benchmark (``benchmark``)
    For each row the close of the index's session that the day's snapshot books (``calendar.snapshot_session``): a
    Saturday row takes New York's Friday. It ends with the last bar and is never carried further.
"""
from __future__ import annotations

import calendar as months_of_the_year
from bisect import bisect_left, bisect_right
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal, localcontext
from functools import wraps
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

from core import portfolio_days
from core.market.calendar import CN, SessionClock, snapshot_session
from core.market.instruments import HK, US, InstrumentError, parse
from core.portfolio_days import AccountDay, Change, DayRow, Holding, Snapshot
from core.texts import msg

ZERO, ONE = Decimal(0), Decimal(1)
CENT, RATIO = Decimal('0.01'), Decimal('1e-10')
WORKING_DIGITS = 34

RANGES = ('1m', '3m', '6m', 'ytd', '1y', 'all')
_MONTHS_BACK = {'1m': 1, '3m': 3, '6m': 6, '1y': 12}
BENCHMARKS = ('IDX:000300', 'IDX:HSI', 'IDX:SPX')

SESSIONS_A_YEAR = 252
RISK_FREE = Decimal('0.02')              # a year, for the Sharpe ratio
MIN_RECORDS = 20                         # daily rows (the base row included) for volatility and Sharpe
MIN_DAYS = 90                            # calendar days before a result is turned into a yearly rate
DAYS_A_YEAR = Decimal('365.25')
EXTREME_DAYS = 5                         # best and worst days listed
FLOW_TOLERANCE = ONE                     # CNY by which a stored flow may differ from the change of the capital
FUND_JUMP = Decimal('0.03')              # before the ledger, a larger change of the fund is a purchase or a sale

NO_ROWS = msg('这段时间没有每日记录')
NO_ROWS_YET = msg('今年还没有每日记录')
ONE_ROW = msg('只有一天的记录，没有前一天可以比较')
CHAIN_BROKEN = msg('{day} 的前一日净资产不大于 0，当天的收益率算不出来，之后的累计收益率也接不上')
NOT_ANNUAL = msg('区间不足 {days} 天，不折算成年化', days=MIN_DAYS)
NOT_WEIGHTED = msg('区间不足 {days} 天，不计算资金加权收益率', days=MIN_DAYS)
NO_CAPITAL = msg('累计净投入不大于 0，比例没有意义')
LOST_ALL = msg('累计收益率不高于 -100%，不能折算成年化')
FEW_RECORDS = msg('每日记录不足 {count} 个，不计算', count=MIN_RECORDS)
NO_RETURNS = msg('区间内没有可用的每日收益率')
NO_VARIATION = msg('每日收益率没有波动，不计算')
NO_GAIN, NO_LOSS = msg('区间内没有上涨的日子'), msg('区间内没有下跌的日子')
WEIGHTED_BASE = msg('期初或期末净资产不大于 0，算不出资金加权收益率')
WEIGHTED_SOLUTIONS = msg('按这段时间的出入金，资金加权收益率没有唯一的解')

NO_SNAPSHOT = msg('这段时间没有持仓快照')
NET_NOT_POSITIVE = msg('净资产不大于 0，算不出杠杆')
NO_RATE = msg('快照里没有 {currency} 的汇率，融资负债算不出来')
NET_CASH_ONLY = msg('这一天的快照只有现金合计，没有分币种，融资负债不确定')
AT_LEAST = msg('，至少 ¥{amount}')
NOTHING_INVESTED = msg('没有持仓，也没有基金')

NO_HOLDINGS_BEFORE = msg('这一天以前没有持仓记录')
NO_SNAPSHOT_THEN = msg('{day} 没有持仓快照，到下一次快照为止的盈亏分不到每只股票')
NO_HOLDINGS = msg('这段时间没有持仓快照，分不出每只股票的贡献')
TRADES_ESTIMATED = msg('账本开始记账以前的买卖按快照价估算，不含手续费')
START_ESTIMATED, END_ESTIMATED = msg('区间起点的价格或汇率是估算：{reason}'), msg('区间终点的价格或汇率是估算：{reason}')
NO_PRICE = msg('有一笔买卖缺少价格或汇率，那天的盈亏没有算进来')
UNMATCHED = msg('有数量变化和账本的买卖对不上，待核对')
UNSURE_DAY = msg('快照的现金或持仓和账本对不上，有买卖算在哪一天无法确定')
# The first or the last day of the range, by ``Holding.estimates``: words that are the same for every row and every day.
ENDS_ESTIMATED = {
    'seen': msg('区间起止日的价格取自保存快照时的行情，没有核对收盘价'), 'carried': msg('区间起止日没有新的成交价，沿用更早的价格'),
    'price': msg('区间起止日的价格未经核实'), 'rate': msg('区间起止日的汇率未经核实')}
CAUSES = (TRADES_ESTIMATED, *ENDS_ESTIMATED.values(), UNMATCHED)        # in the order they are listed; others follow

ACCOUNT_ENTERED = msg('{day} 起有账户「{account}」的记录：它当时的净资产 ¥{amount} 算作转入，不算那天的盈亏')
ACCOUNT_LEFT = msg('{day} 起没有账户「{account}」的记录：它最后的净资产 ¥{amount} 算作转出，不算那天的盈亏')
OPENED_DIFFERENTLY = msg('账本在 {day} 开账时，账户「{account}」的累计净投入从 ¥{before} 变为 ¥{after}，差额算作资金进出：如果当时没有转入或转出，那天的收益率不是真实的盈亏')
SMALL_BASE = msg('{days} 的前一日净资产不到累计净投入的 5%：这样算出的收益率没有参考意义，平均涨跌、盈亏比和波动率也受它影响')
BELOW_NOTHING = msg('{days} 的净资产变成负数，当天的收益率低于 -100%')
SMALL_SHARE = Decimal('0.05')            # of the contributed capital: net assets below it are next to nothing
LARGE_FLOW = msg('{days} 转入或转出的资金超过前一日净资产的 30%：当天的收益率按资金收盘后才进出计算，如果这笔钱当天就参与了买卖，算出的收益率会偏大或偏小')
LARGE_SHARE = Decimal('0.3')             # of the net assets of the day before: a day of 2% can be off by 0.6 points and more

BENCHMARK_LATE = msg('指数日线从 {day} 开始，没有区间起点当天的点位')

Rows = Sequence[DayRow]


def _exact(function):
    """Run in one decimal context, whatever the caller's thread has set."""
    @wraps(function)
    def run(*args, **kwargs):
        with localcontext() as context:
            context.prec = WORKING_DIGITS
            return function(*args, **kwargs)
    return run


def cents(value: Decimal) -> Decimal:
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


def money(value: Optional[Decimal]) -> Optional[str]:
    """CNY to the cent; nothing is ``'0'``."""
    if value is None:
        return None
    value = cents(value)
    return '0' if value == 0 else format(value, 'f')


def ratio(value: Optional[Decimal]) -> Optional[str]:
    """A ratio to ten places, without trailing zeros."""
    if value is None:
        return None
    value = value.quantize(RATIO, rounding=ROUND_HALF_UP)
    return '0' if value == 0 else format(value.normalize(), 'f')


def _metric(value: Optional[str], reason: str) -> Dict[str, Optional[str]]:
    return {'value': value, 'reason': reason if value is None else None}


# -- the days and the range ------------------------------------------------------------------------

@dataclass(frozen=True)
class Day:
    """One row and what happened since the row before it. The first row has no ``flow``, ``pnl`` or ``change``."""
    date: str
    source_date: str
    value: Decimal                       # to the cent, so that every difference of two rows is exact to the cent
    contributed: Decimal
    stored_flow: Optional[Decimal]
    flow: Optional[Decimal] = None
    pnl: Optional[Decimal] = None
    change: Optional[Decimal] = None     # the day's return
    missing: Tuple[str, ...] = ()        # mainland sessions since the row before that have no row
    accounts: Tuple[str, ...] = ()       # what is to be said about accounts that entered or left the records


@dataclass(frozen=True)
class Span:
    """A range over the days: ``days[base]`` is the starting point, ``days[base + 1:last + 1]`` have a result."""
    key: str
    start: str
    end: str
    base: int
    last: int


def account_rows(snapshots: Mapping[str, Snapshot], account: str) -> List[DayRow]:
    """One account's own daily rows. Only the snapshots have them, so they start later than ``history.csv``."""
    found = {day: (held.total_value, held.cost_basis, None) for day, snapshot in snapshots.items()
             if (held := snapshot.accounts.get(account)) is not None}
    return portfolio_days.on_the_axis(found).rows       # the same rule for weekend rows as the whole history


def account_names(snapshots: Mapping[str, Snapshot]) -> List[str]:
    """Every account there ever was, the present ones first."""
    return list(dict.fromkeys(name for day in sorted(snapshots, reverse=True) for name in snapshots[day].accounts))


def _missing_sessions(clock: SessionClock, after: str, until: str) -> Tuple[str, ...]:
    """The mainland's trading days between two rows. A year the calendar does not know has none: a holiday there would
    look like a missing day."""
    found, day, last = [], date.fromisoformat(after) + timedelta(days=1), date.fromisoformat(until)
    while day < last:
        if clock.is_trading_day(CN, day) and clock.confidence(CN, day) == 'calendar':
            found.append(day.isoformat())
        day += timedelta(days=1)
    return tuple(found)


def _moved_with_accounts(before: Day, row: DayRow, snapshots: Mapping[str, Snapshot], days: Sequence[str]) -> Tuple[Decimal, Tuple[str, ...]]:
    """``(what to add to the change of the contributed capital, the notes)`` for the accounts that entered or left the
    records between two rows: they come and go with their net assets. Nothing where a row has no snapshot, or one that
    is not about the same money."""
    ends = [snapshots.get(before.source_date), snapshots.get(row.source_date)]
    if None in ends:
        return ZERO, ()
    kept = [snapshots[day] for day in days[bisect_left(days, before.source_date):bisect_right(days, row.source_date)]]
    if len(kept) < 2 or all(old.accounts.keys() == new.accounts.keys() for old, new in zip(kept, kept[1:])):
        return ZERO, ()
    if any(abs(sum((held.cost_basis for held in end.accounts.values()), ZERO) - paid) > FLOW_TOLERANCE
           for end, paid in zip(ends, (before.contributed, row.contributed))):
        return ZERO, ()
    more, notes = ZERO, []
    for old, new in zip(kept, kept[1:]):
        for name in [name for name in new.accounts if name not in old.accounts] + [name for name in old.accounts if name not in new.accounts]:
            entered = name in new.accounts
            held = (new if entered else old).accounts[name]
            profit = cents(held.total_value) - cents(held.cost_basis)
            more += profit if entered else -profit
            if held.total_value or held.cost_basis:
                notes.append((ACCOUNT_ENTERED if entered else ACCOUNT_LEFT).format(
                    day=new.date, account=name, amount=_written_amount(held.total_value)))
    return more, tuple(notes)


def _written_amount(value: Decimal) -> str:
    return f'{cents(value):,.2f}'


@_exact
def days_of(rows: Rows, clock: Optional[SessionClock] = None, snapshots: Optional[Mapping[str, Snapshot]] = None) -> List[Day]:
    """The rows with their flow, result and return. Rows before any money came in are left out: they have no result,
    and their zero would break the chain for good. ``snapshots``: only for the rows of all accounts together."""
    clock = clock or SessionClock()
    snapshots = snapshots or {}
    recorded = sorted(snapshots)
    found: List[Day] = []
    for row in rows:
        value, contributed = cents(row.value), cents(row.contributed)
        if not found:
            if value or contributed:
                found.append(Day(row.date, row.source_date, value, contributed, row.stored_flow))
            continue
        before = found[-1]
        more, notes = _moved_with_accounts(before, row, snapshots, recorded)
        flow = contributed - before.contributed + more
        pnl = value - before.value - flow
        found.append(Day(row.date, row.source_date, value, contributed, row.stored_flow, flow, pnl,
                         pnl / before.value if before.value > 0 else None, _missing_sessions(clock, before.date, row.date), notes))
    return found


def _made(days: Sequence[Day]) -> Decimal:
    """The result from the first of ``days`` (the base row) to the last."""
    return sum((day.pnl for day in days[1:]), ZERO)


def _months_before(day: date, months: int) -> date:
    position = day.year * 12 + day.month - 1 - months
    year, month = position // 12, position % 12 + 1
    return date(year, month, min(day.day, months_of_the_year.monthrange(year, month)[1]))


def _axis(start: date, end: date) -> Tuple[date, date]:
    """The days asked for as days of the axis: a range starting on a weekend starts on Monday, one ending there ends on
    Friday, and a weekend asked for on its own is that Friday, where its row stands."""
    first = start + timedelta(days=7 - start.weekday()) if start.weekday() > 4 else start
    last = end - timedelta(days=end.weekday() - 4) if end.weekday() > 4 else end
    return (first, last) if first <= last else (last, last)


def span_of(days: Sequence[Day], key: str = 'all', start: Optional[str] = None, end: Optional[str] = None, *,
            today: date) -> Optional[Span]:
    """The rows of a range, or ``None`` when it has none. ``start`` / ``end`` (inclusive days) win over ``key``, which
    counts back from ``today`` (Shanghai's)."""
    if not days:
        return None
    dates = [day.date for day in days]
    if start is not None or end is not None:
        key, asked = 'custom', (start or dates[0], end or days[-1].source_date)
    else:
        if key == 'ytd':
            since = date(today.year, 1, 1)
        elif key in _MONTHS_BACK:
            since = _months_before(today, _MONTHS_BACK[key]) + timedelta(days=1)
        else:
            since = date.fromisoformat(dates[0])
        asked = (since.isoformat(), days[-1].source_date)
    if asked[0] > asked[1]:                              # it starts after the last row
        return None
    first, until = (day.isoformat() for day in _axis(*(date.fromisoformat(day) for day in asked)))
    inside, last = bisect_left(dates, first), bisect_right(dates, until) - 1
    if inside > last:
        return None
    return Span(key, max(asked[0], dates[0]), min(asked[1], days[-1].source_date),
                max(inside - 1, 0), last)


def _nothing(days: Sequence[Day], key: str, start: Optional[str], end: Optional[str]) -> str:
    """Why a range has no row."""
    return NO_ROWS_YET if days and key == 'ytd' and start is None and end is None else NO_ROWS


# -- linked returns --------------------------------------------------------------------------------

@dataclass(frozen=True)
class Link:
    index: Optional[Decimal]             # 1 on the base row
    drawdown: Optional[Decimal]


def _linked(days: Sequence[Day]) -> List[Link]:
    """The index and the drawdown over ``days``, the first of which is the base row."""
    index: Optional[Decimal] = ONE
    high = ONE
    links = [Link(ONE, ZERO)]
    for day in days[1:]:
        index = index * (1 + day.change) if index is not None and day.change is not None else None
        if index is None:
            links.append(Link(None, None))
            continue
        high = max(high, index)
        links.append(Link(index, index / high - 1 if high > 0 else ZERO))
    return links


def _break(days: Sequence[Day]) -> Optional[str]:
    """Why the chain over ``days`` is broken, or ``None``."""
    day = next((day for day in days[1:] if day.change is None), None)
    return CHAIN_BROKEN.format(day=day.date) if day is not None else None


def _deepest(days: Sequence[Day], links: Sequence[Link]) -> Tuple[Decimal, Dict[str, Optional[str]]]:
    """The largest drawdown and its days: the last day at the high before it, its lowest day, the day it was made up."""
    depth = min(link.drawdown for link in links)
    if depth == 0:
        return depth, {'peak_date': None, 'trough_date': None, 'recovered_date': None}
    trough = next(position for position, link in enumerate(links) if link.drawdown == depth)
    high = max(link.index for link in links[:trough])
    peak = max(position for position in range(trough) if links[position].index == high)
    back = next((position for position in range(trough + 1, len(links)) if links[position].index >= high), None)
    return depth, {'peak_date': days[peak].date, 'trough_date': days[trough].date,
                   'recovered_date': days[back].date if back is not None else None}


def _current_drawdown(days: Sequence[Day]) -> Dict[str, Any]:
    """Against the highest point of the whole history, whatever the range."""
    if len(days) < 2:
        return {**_metric(None, ONE_ROW if days else NO_ROWS), 'peak_date': None, 'days_since_peak': None}
    broken = _break(days)
    if broken:
        return {**_metric(None, broken), 'peak_date': None, 'days_since_peak': None}
    links = _linked(days)
    high = max(link.index for link in links)
    peak = days[max(position for position, link in enumerate(links) if link.index == high)]
    since = date.fromisoformat(days[-1].source_date) - date.fromisoformat(peak.source_date)
    return {**_metric(ratio(links[-1].drawdown), ''), 'peak_date': peak.date, 'days_since_peak': since.days}


# -- the figures of a range ------------------------------------------------------------------------

def _product(changes: Iterable[Optional[Decimal]]) -> Optional[Decimal]:
    total = ONE
    for change in changes:
        if change is None:
            return None
        total *= 1 + change
    return total


def _periods(days: Sequence[Day], length: int, today: date, clock: SessionClock) -> List[Dict[str, Any]]:
    """Results by month (``length`` 7) or by year (4), over all days. A period is ``partial`` when it holds the first row
    (nothing is known before it), when it is still running, or when the rows stop before its last session."""
    if not days:
        return []
    groups: Dict[str, List[Day]] = {}
    for day in days:
        groups.setdefault(day.date[:length], []).append(day)
    first, last = days[0].date[:length], days[-1].date[:length]
    unfinished = {first, today.isoformat()[:length]}
    if any(day[:length] == last for day in _missing_sessions(clock, days[-1].date, f'{int(last[:4]) + 1}-01-01')):
        unfinished.add(last)
    found = []
    for period, members in groups.items():
        known = [day for day in members if day.pnl is not None]
        linked = _product(day.change for day in known) if known else None
        found.append({'year': int(period[:4]), **({'month': int(period[5:7])} if length == 7 else {}),
                      'pnl': money(sum(day.pnl for day in known)) if known else None,
                      'return': ratio(linked - 1) if linked is not None else None, 'partial': period in unfinished})
    return found


def _calendar_days(days: Sequence[Day]) -> int:
    return (date.fromisoformat(days[-1].source_date) - date.fromisoformat(days[0].source_date)).days


def _money_weighted(days: Sequence[Day]) -> Tuple[Optional[Decimal], str]:
    """The yearly rate at which the base value and the later flows would have grown to the final value: the root of
    ``-V_base - sum(F / (1+r)^t) + V_end / (1+r)^T`` with t in years of 365 days, by bisection."""
    length = _calendar_days(days)
    if length < MIN_DAYS:
        return None, NOT_WEIGHTED
    base, end = days[0], days[-1]
    if base.value <= 0 or end.value <= 0:
        return None, WEIGHTED_BASE
    start = date.fromisoformat(base.source_date)
    paid: Dict[int, Decimal] = {0: -base.value}
    for day in days[1:]:
        if day.flow:
            at = (date.fromisoformat(day.source_date) - start).days
            paid[at] = paid.get(at, ZERO) - day.flow
    paid[length] = paid.get(length, ZERO) + end.value

    with localcontext() as context:
        context.prec = 24

        def worth(power: Decimal) -> Decimal:            # ``power`` is ln(1 + r)
            return sum((amount * (-power * at / 365).exp() for at, amount in paid.items()), ZERO)
        # From a loss of 99% a year to a hundredfold gain. Several roots are possible with flows in both directions.
        step = Decimal('0.1')
        grid = [step * position for position in range(-46, 47)]
        values = [worth(power) for power in grid]
        brackets = [(grid[i], grid[i + 1]) for i in range(len(grid) - 1) if (values[i] > 0) != (values[i + 1] > 0)]
        if len(brackets) != 1:
            return None, WEIGHTED_SOLUTIONS
        low, high = brackets[0]
        above = worth(low) > 0
        while high - low > Decimal('1e-14'):
            middle = (low + high) / 2
            if (worth(middle) > 0) == above:
                low = middle
            else:
                high = middle
        return ((low + high) / 2).exp() - 1, ''


def _summary(days: Sequence[Day], links: Sequence[Link]) -> Dict[str, Dict[str, Optional[str]]]:
    """The range's figures; ``days[0]`` is the base row and there is at least one more."""
    base, end = days[0], days[-1]
    broken = _break(days)
    twr = links[-1].index - 1 if broken is None else None
    length = _calendar_days(days)
    annualized, why = None, broken or ''
    if length < MIN_DAYS:
        why = NOT_ANNUAL
    elif twr is not None:
        annualized, why = ((1 + twr) ** (DAYS_A_YEAR / length) - 1, '') if twr > -1 else (None, LOST_ALL)
    simple = (end.value - end.contributed) / end.contributed if end.contributed > 0 else None

    changes = [day.change for day in days[1:] if day.change is not None]
    deviation = sharpe = None
    unsteady = FEW_RECORDS if len(changes) + 1 < MIN_RECORDS else NO_VARIATION
    if len(changes) + 1 >= MIN_RECORDS:
        mean = sum(changes) / len(changes)
        deviation = (sum((change - mean) ** 2 for change in changes) / (len(changes) - 1)).sqrt()
        if deviation > 0:
            sharpe = (mean - RISK_FREE / SESSIONS_A_YEAR) / deviation * Decimal(SESSIONS_A_YEAR).sqrt()
    gains, losses = [change for change in changes if change > 0], [change for change in changes if change < 0]
    gain = sum(gains) / len(gains) if gains else None
    loss = sum(losses) / len(losses) if losses else None
    weighted, unweighted = _money_weighted(days)
    return {
        'pnl': _metric(money(_made(days)), ''),
        'twr': _metric(ratio(twr), broken or ''),
        'annualized': _metric(ratio(annualized), why),
        'simple_return': _metric(ratio(simple), NO_CAPITAL),
        'money_weighted': _metric(ratio(weighted), unweighted),
        'max_drawdown': _metric(ratio(_deepest(days, links)[0]) if broken is None else None, broken or ''),
        'volatility': _metric(ratio(deviation * Decimal(SESSIONS_A_YEAR).sqrt()) if deviation is not None else None, unsteady),
        'sharpe': _metric(ratio(sharpe), unsteady),
        'win_rate': _metric(ratio(Decimal(len(gains)) / len(changes)) if changes else None, NO_RETURNS),
        'avg_gain': _metric(ratio(gain), NO_GAIN if changes else NO_RETURNS),
        'avg_loss': _metric(ratio(loss), NO_LOSS if changes else NO_RETURNS),
        'payoff': _metric(ratio(gain / -loss) if gain is not None and loss is not None else None,
                          NO_RETURNS if not changes else NO_GAIN if gain is None else NO_LOSS),
    }


SUMMARY = ('pnl', 'twr', 'annualized', 'simple_return', 'money_weighted', 'max_drawdown', 'volatility', 'sharpe',
           'win_rate', 'avg_gain', 'avg_loss', 'payoff')


@_exact
def performance(rows: Rows, snapshots: Mapping[str, Snapshot], *, key: str = 'all', start: Optional[str] = None,
                end: Optional[str] = None, account: Optional[str] = None, moved: Sequence[Mapping[str, str]] = (),
                generated_at: Optional[str] = None, source: str = 'history.csv', clock: Optional[SessionClock] = None,
                openings: Sequence[Mapping[str, Any]] = ()) -> Dict[str, Any]:
    """The answer of ``GET /api/tracker/performance``. ``rows`` are the whole history's (``load_history().rows``) or one
    account's (``account_rows``); ``generated_at`` is the last row's time when its snapshot is not in ``snapshots``;
    ``source`` says where the rows come from (``History.source``); ``openings`` are the ledger's opening events."""
    clock = clock or SessionClock()
    days = days_of(rows, clock, snapshots if account is None else None)
    span = span_of(days, key, start, end, today=clock.local_date(CN))
    inside = days[span.base:span.last + 1] if span else []
    links = _linked(inside) if inside else []
    results = inside[1:]
    estimated = {day.date: snapshots[day.source_date].estimated if day.source_date in snapshots else None for day in inside}
    known = [day for day in results if day.change is not None]
    order = sorted(known, key=lambda day: (day.change, day.date))
    last = inside[-1] if inside else None
    written = snapshots[last.source_date].generated_at if last is not None and last.source_date in snapshots else None
    first_inside = (inside[0] if inside[0].date >= span.start else inside[1]).source_date if inside else ''

    def extreme(picked: Iterable[Day]) -> List[Dict[str, str]]:
        return [{'date': day.date, 'source_date': day.source_date, 'return': ratio(day.change), 'pnl': money(day.pnl)}
                for day in picked]
    return {
        'as_of': last.date if last else None,
        'generated_at': written or (generated_at if last is not None and last is days[-1] else None),
        'first_date': days[0].date if days else None,
        'observations': len(inside),
        'account': account,
        'accounts': account_names(snapshots),
        'account_history_from': days[0].date if account is not None and days else None,
        'range': {'key': span.key if span else 'custom' if start or end else key,
                  'from': span.start if span else start, 'to': span.end if span else end,
                  'base_date': inside[0].date if inside else None},
        'quality': {
            'source': source,
            'missing_sessions': [missed for day in results for missed in day.missing],
            'recomputed_flow_days': [day.date for day in results
                                     if day.stored_flow is not None and abs(day.stored_flow - day.flow) > FLOW_TOLERANCE
                                     and not day.accounts],
            'estimated_days': [day.date for day in inside if estimated[day.date]],
            'moved_rows': [dict(entry) for entry in moved if any(day.source_date == entry['from'] for day in inside)],
            'notes': _notes(inside, snapshots, openings, account),
        },
        'points': [{
            'date': day.date, 'source_date': day.source_date, 'value': money(day.value), 'contributed': money(day.contributed),
            'flow': money(day.flow) if position else None, 'pnl': money(day.pnl) if position else None,
            'return': ratio(day.change) if position else None, 'index': ratio(link.index), 'drawdown': ratio(link.drawdown),
            'estimated': estimated[day.date], 'sessions': 1 + len(day.missing) if position else 1,
        } for position, (day, link) in enumerate(zip(inside, links))],
        'months': _periods(days, 7, clock.local_date(CN), clock),
        'years': _periods(days, 4, clock.local_date(CN), clock),
        'summary': _summary(inside, links) if results else {
            name: _metric(None, ONE_ROW if inside else _nothing(days, key, start, end)) for name in SUMMARY},
        'drawdown': _deepest(inside, links)[1] if results and _break(inside) is None else {
            'peak_date': None, 'trough_date': None, 'recovered_date': None},
        'current_drawdown': _current_drawdown(days),
        'win_days': sum(day.change > 0 for day in known),
        'return_days': len(known),
        'best_days': extreme(day for day in reversed(order[-EXTREME_DAYS:]) if day.change > 0),
        'worst_days': extreme(day for day in order[:EXTREME_DAYS] if day.change < 0),
        'exposure': exposure(snapshots, first_inside, last.source_date) if last else exposure({}, '', ''),
    }


def _notes(inside: Sequence[Day], snapshots: Mapping[str, Snapshot], openings: Sequence[Mapping[str, Any]],
           account: Optional[str]) -> List[str]:
    """What has to be known about single days of the range before their return is believed, oldest first."""
    found = [(day.source_date, note) for day in inside[1:] for note in day.accounts]
    pairs = [(before, day) for before, day in zip(inside, inside[1:]) if day.change is not None]
    small = [day.date for before, day in pairs if before.value < SMALL_SHARE * before.contributed]
    capital = []                                         # the openings that changed the contributed capital
    for event in openings:
        name, opened = event['account'], event['date']
        if account is not None and name != account or not inside or not inside[0].source_date < opened <= inside[-1].source_date:
            continue
        last = max((day for day, snapshot in snapshots.items() if day < opened and name in snapshot.accounts), default=None)
        if last is None:
            continue
        known, paid = snapshots[last].accounts[name].cost_basis, Decimal(event.get('contributed_cny') or 0)
        if abs(paid - known) > FLOW_TOLERANCE:
            capital.append(opened)
            found.append((opened, OPENED_DIFFERENTLY.format(day=opened, account=name, before=_written_amount(known), after=_written_amount(paid))))
    # Not the days whose flow or return one of the other notes explains already.
    large = [day.date for before, day in pairs if abs(day.flow) > LARGE_SHARE * before.value and not day.accounts
             and day.date not in small and not any(before.source_date < opened <= day.source_date for opened in capital)]
    for text, days in ((SMALL_BASE, small), (BELOW_NOTHING, [day.date for _, day in pairs if day.change < -1]), (LARGE_FLOW, large)):
        if days:
            named = msg('、').join(days[:3])
            found.append((days[0], text.format(days=msg('{days} 等 {count} 天', days=named, count=len(days)) if len(days) > 3 else named)))
    return [note for _, note in sorted(found, key=lambda entry: entry[0])]


# -- invested and borrowed -------------------------------------------------------------------------

def margin_debt(held: AccountDay, rates: Mapping[str, Decimal]) -> Tuple[Optional[Decimal], Optional[str]]:
    """``(the negative cash balances in CNY as a positive amount, None)``, or ``(None, reason)`` without a rate, or
    when only the net cash was recorded: a balance in another currency may be borrowed whatever the net is."""
    if held.cash_values_cny is not None:
        return sum((-value for value in held.cash_values_cny.values() if value < 0), ZERO), None
    if not held.by_currency:
        return None, NET_CASH_ONLY
    debt = ZERO
    for currency, balance in held.cash_balances.items():
        if balance < 0:
            if currency not in rates:
                return None, NO_RATE.format(currency=currency)
            debt -= balance * rates[currency]
    return debt, None


def _exposure(account: Optional[str], held: Sequence[AccountDay], rates: Mapping[str, Decimal]) -> Dict[str, Any]:
    """One account, or several together. A listing that several accounts hold is one holding of the total."""
    def total(figure) -> Decimal:
        return sum((cents(figure(day)) for day in held), ZERO)
    net, contributed, cash = total(lambda day: day.total_value), total(lambda day: day.cost_basis), total(lambda day: day.cash_cny)
    gross = total(lambda day: day.fund + sum((holding.market_value_cny for holding in day.positions.values()), ZERO))
    debts = [margin_debt(day, rates) for day in held]
    unknown = next((reason for debt, reason in debts if debt is None), None)
    # What is borrowed is at least what the net cash is below zero.
    lowest = sum((cents(debt if debt is not None else max(-day.cash_cny, ZERO)) for day, (debt, _) in zip(held, debts)), ZERO)
    if unknown is not None and lowest:
        unknown += AT_LEAST.format(amount=_written_amount(lowest))
    sizes: Dict[str, Decimal] = {}
    shown = {}
    for day in held:
        for key, holding in day.positions.items():
            sizes[key] = sizes.get(key, ZERO) + holding.market_value_cny
            shown.setdefault(key, holding)
    largest = sorted(sizes, key=lambda key: (-sizes[key], key))[:3]
    weighed = bool(largest) and gross > 0
    reasons = [unknown, NET_NOT_POSITIVE if net <= 0 else None, NOTHING_INVESTED if not gross else None,
               NO_CAPITAL if contributed <= 0 else None]
    return {
        'account': account, 'net': money(net), 'contributed': money(contributed), 'pnl': money(net - contributed),
        'return': ratio((net - contributed) / contributed) if contributed > 0 else None,
        'gross': money(gross), 'cash': money(cash),
        'margin_debt': money(sum((cents(debt) for debt, _ in debts), ZERO)) if unknown is None else None,
        'leverage': ratio(gross / net) if net > 0 else None,
        'largest': {'ticker': shown[largest[0]].ticker, 'name': shown[largest[0]].name,
                    'weight': ratio(sizes[largest[0]] / gross)} if weighed else None,
        'top3_weight': ratio(sum(sizes[key] for key in largest) / gross) if weighed else None,
        'reason': msg('；').join(filter(None, reasons)) or None,
    }


@_exact
def exposure(snapshots: Mapping[str, Snapshot], first: str, last: str) -> Dict[str, Any]:
    """Every account and all of them together, on the last snapshot in ``[first, last]`` (real days)."""
    day = max((day for day in snapshots if first <= day <= last), default=None)
    if day is None:
        nothing = dict.fromkeys(('account', 'net', 'contributed', 'pnl', 'return', 'gross', 'cash', 'margin_debt', 'leverage',
                                 'largest', 'top3_weight'))
        return {'as_of': None, 'total': {**nothing, 'reason': NO_SNAPSHOT}, 'accounts': []}
    held, rates = snapshots[day].accounts, snapshots[day].fx
    return {'as_of': day, 'total': _exposure(None, list(held.values()), rates),
            'accounts': [_exposure(name, [account], rates) for name, account in held.items()]}


# -- where the result came from --------------------------------------------------------------------

@dataclass
class _Row:
    """One listing in one account over the range."""
    account: str
    key: str
    ticker: str
    name: str
    currency: str
    pnl: Decimal = ZERO
    dividend: Decimal = ZERO
    reasons: Dict[str, Dict[str, None]] = field(default_factory=dict)        # why it is an estimate: cause -> in detail

    def because(self, cause: str, detail: Optional[str] = None) -> None:
        self.reasons.setdefault(cause, {})[detail or cause] = None

    def why(self) -> Tuple[Optional[str], Optional[str]]:
        """``(estimated_reason, estimated_detail)``."""
        causes = sorted(self.reasons, key=lambda cause: CAUSES.index(cause) if cause in CAUSES else len(CAUSES))
        said = msg('；')
        return said.join(causes) or None, said.join(dict.fromkeys(detail for cause in causes for detail in self.reasons[cause])) or None


@dataclass
class _Parts:
    """The result of the covered days, in its parts."""
    rows: Dict[Tuple[str, str], _Row]
    fund: Decimal = ZERO
    fund_estimated: bool = False
    cash_fx: Decimal = ZERO
    dividends_fees: Decimal = ZERO


def _market(ticker: str, currency: str) -> str:
    try:
        return parse(ticker).market
    except InstrumentError:
        return {'HKD': HK, 'USD': US}.get(currency, CN)


def _standing(events: Sequence[Mapping]) -> List[Mapping]:
    """The events without the reversed ones and their reversals."""
    reversed_ids = {event.get('target_id') for event in events if event.get('kind') == 'reverse'}
    return [event for event in events if event.get('kind') != 'reverse' and event.get('id') not in reversed_ids]


def _written(snapshots: Mapping[str, Snapshot]) -> Dict[Tuple[str, str], Tuple[str, Holding]]:
    """``{(account, a listing as any day wrote it): (its key, its latest holding)}``, to find what a dividend belongs to:
    a respelled listing has its newest key on every day, the ledger may have the old one."""
    found = {}
    for day in sorted(snapshots):
        for name, account in snapshots[day].accounts.items():
            for key, holding in account.positions.items():
                found[name, key] = key, holding
                if holding.ticker != key:
                    found[name, portfolio_days.identity_of(holding.ticker)] = key, holding
    return found


class _Interval:
    """What one account did between two of its consecutive snapshots."""

    def __init__(self, account: str, before: Snapshot, after: Snapshot, changes: Sequence[Change], events: Sequence[Mapping],
                 opened: Optional[str], written: Mapping[Tuple[str, str], Tuple[str, Holding]]):
        self.account, self.before, self.after = account, before, after
        self.held, self.now = before.accounts[account], after.accounts[account]
        self.changes = changes
        self.events = [event for event in events if before.date < event['date'] <= after.date]
        self.opened, self.written = opened, written

    def rate(self, currency: str) -> Optional[Decimal]:
        """CNY per unit on the later day: what the cash booked in between is worth there."""
        return ONE if currency == 'CNY' else self.after.fx.get(currency)

    def add_to(self, parts: _Parts) -> None:
        self._listings(parts)
        self._cash(parts)
        self._fund(parts)

    def _row(self, parts: _Parts, key: str, ticker: str, name: str, currency: str) -> _Row:
        row = parts.rows.get((self.account, key))
        if row is None:
            row = parts.rows[self.account, key] = _Row(self.account, key, ticker, name, currency)
        else:
            row.ticker, row.name = ticker, name          # as it is written now
        return row

    def _listings(self, parts: _Parts) -> None:
        paid: Dict[str, List[Change]] = {}
        for change in self.changes:
            paid.setdefault(change.identity, []).append(change)
        for key in dict.fromkeys([*self.held.positions, *self.now.positions, *paid]):
            old, new, changes = self.held.positions.get(key), self.now.positions.get(key), paid.get(key, [])
            shown = new or old or changes[-1]
            row = self._row(parts, key, shown.ticker, shown.name, shown.currency)
            moved = (new.market_value_cny if new else ZERO) - (old.market_value_cny if old else ZERO)
            cost = ZERO
            for change in changes:
                if change.estimated and change.kind == 'trade':
                    row.because(TRADES_ESTIMATED)
                elif change.kind == 'unmatched':
                    known = change.reason in (portfolio_days.SPLIT_UNCLEAR, portfolio_days.NO_PRICE)      # no ledger to compare with
                    row.because(change.reason if known else UNMATCHED, change.reason)
                elif change.estimated:
                    row.because(change.reason or NO_PRICE)
                if change.kind == 'split':
                    continue
                if change.fx is None or change.price is None:
                    row.because(NO_PRICE)
                    cost = None                          # the interval has no result for this listing
                    break
                cost += (change.delta * change.price + change.fee) * change.fx
            row.pnl += moved - cost if cost is not None else ZERO

    def _cash(self, parts: _Parts) -> None:
        for currency, balance in self.held.cash_balances.items():
            old, new = self.before.fx.get(currency), self.rate(currency)
            if currency != 'CNY' and old is not None and new is not None:
                parts.cash_fx += balance * (new - old)
        for event in self.events:
            kind, currency = event['kind'], event.get('currency', 'CNY')
            rate, amount = self.rate(currency), Decimal(event.get('amount') or 0)
            if rate is None:
                continue                                 # stays in what cannot be explained
            if kind == 'dividend' and event.get('ticker'):
                listing = portfolio_days.identity_of(event['ticker'])
                key, held = self.written.get((self.account, listing), (listing, None))
                row = parts.rows.get((self.account, key)) or self._row(
                    parts, key, held.ticker if held else event['ticker'],
                    held.name if held else event.get('name') or event['ticker'], held.currency if held else currency)
                row.pnl += amount * rate
                row.dividend += amount * rate
            elif kind in ('dividend', 'interest'):
                parts.dividends_fees += amount * rate
            elif kind == 'fee':
                parts.dividends_fees -= amount * rate
            elif kind in ('fund_buy', 'fund_sell'):
                parts.dividends_fees -= Decimal(event.get('fee') or 0)
            elif kind == 'fx':
                # What was given and what was received, both at the day's rate.
                received = self.rate(event['to_currency'])
                if received is not None:
                    parts.cash_fx += Decimal(event['received_amount']) * received - amount * rate
            elif currency != 'CNY' and event.get('fx_rate') and kind in ('deposit', 'withdrawal', 'transfer'):
                # The contributed capital counted this money at the rate of the entry, the snapshot at the day's.
                coming = kind == 'deposit' or kind == 'transfer' and event.get('to_account') == self.account
                parts.cash_fx += (amount if coming else -amount) * (rate - Decimal(event['fx_rate']))

    def _fund(self, parts: _Parts) -> None:
        moved = self.now.fund - self.held.fund
        for event in self.events:
            if event['kind'] in ('fund_buy', 'fund_sell'):
                moved -= Decimal(event['amount']) * (1 if event['kind'] == 'fund_buy' else -1)
        # Nothing was written down before the ledger: a jump there is money moved in or out, not a result.
        unrecorded = self.opened is None or self.before.date < self.opened
        if moved and unrecorded and (self.held.fund <= 0 or abs(moved / self.held.fund) > FUND_JUMP):
            parts.fund_estimated = True
            return
        parts.fund += moved


@_exact
def contribution(rows: Rows, snapshots: Mapping[str, Snapshot], changes: Sequence[Change], events: Sequence[Mapping] = (), *,
                 key: str = 'all', start: Optional[str] = None, end: Optional[str] = None, account: Optional[str] = None,
                 clock: Optional[SessionClock] = None) -> Dict[str, Any]:
    """The answer of ``GET /api/tracker/contribution``. ``changes`` are ``quantity_changes`` of all the snapshots (not of
    the range's alone) and ``events`` the confirmed ledger's."""
    clock = clock or SessionClock()
    days = days_of(rows, clock, snapshots if account is None else None)
    span = span_of(days, key, start, end, today=clock.local_date(CN))
    inside = days[span.base:span.last + 1] if span else []
    parts, covered, first, last = _Parts({}), [], None, None
    if len(inside) > 1:
        covered = [day for day in sorted(snapshots) if inside[0].source_date <= day <= inside[-1].source_date
                   and (account is None or account in snapshots[day].accounts)]
        if len(covered) > 1:
            first, last = covered[0], covered[-1]
            _collect(parts, snapshots, covered, changes, events, account)
    total = _made(inside) if len(inside) > 1 else None
    uncovered = _uncovered(inside, snapshots, first, account, total) if total is not None else None

    now = max(snapshots, default=None)
    listed = []
    for (name, key_), row in parts.rows.items():
        for day, text in ((first, START_ESTIMATED), (last, END_ESTIMATED)):
            holding = snapshots[day].accounts[name].positions.get(key_) if name in snapshots[day].accounts else None
            for kind in holding.estimates if holding is not None else ():
                row.because(ENDS_ESTIMATED[kind], text.format(reason=portfolio_days.worded(holding.estimated_reason)))
        held = snapshots[now].accounts.get(name)
        reason, detail = row.why()
        listed.append((cents(row.pnl), {
            'key': f'{name}|{row.ticker}', 'ticker': row.ticker, 'name': row.name, 'account': name,
            'market': _market(row.ticker, row.currency), 'currency': row.currency, 'pnl': money(row.pnl),
            'dividend': money(row.dividend), 'still_held': held is not None and key_ in held.positions,
            'estimated': reason is not None, 'estimated_reason': reason, 'estimated_detail': detail}))
    listed.sort(key=lambda entry: (-entry[0], entry[1]['key']))

    def added(field: str) -> List[Dict[str, Optional[str]]]:
        sums: Dict[str, Decimal] = {}
        for pnl, row in listed:
            sums[row[field]] = sums.get(row[field], ZERO) + pnl
        order = {name: position for position, name in enumerate(account_names(snapshots) if field == 'account' else (CN, HK, US))}
        return [{field: name, 'pnl': money(sums[name])} for name in sorted(sums, key=lambda name: order.get(name, len(order)))]
    cash_fx, dividends_fees, fund = cents(parts.cash_fx), cents(parts.dividends_fees), cents(parts.fund)
    # The rounded parts make the total: what is left over is said, not spread.
    left = (total or ZERO) - (uncovered[0] if uncovered else ZERO) - sum((pnl for pnl, _ in listed), ZERO)
    other = left - fund
    return {
        'from': span.start if span else start, 'to': span.end if span else end, 'total': money(total),
        'covered_from': first,
        'uncovered': {'amount': money(uncovered[0]), 'until': uncovered[1], 'reason': uncovered[2]} if uncovered else None,
        'rows': [row for _, row in listed],
        'fund': {'pnl': money(fund), 'estimated': parts.fund_estimated},
        'other': {'total': money(other), 'cash_fx': money(cash_fx), 'dividends_fees': money(dividends_fees),
                  'unexplained': money(other - cash_fx - dividends_fees)},
        'by_account': added('account'), 'by_market': added('market'), 'includes_fx': True,
        'reason': (_nothing(days, key, start, end) if not inside else ONE_ROW) if total is None else NO_HOLDINGS if first is None else None,
    }


def _collect(parts: _Parts, snapshots: Mapping[str, Snapshot], covered: Sequence[str], changes: Sequence[Change],
             events: Sequence[Mapping], account: Optional[str]) -> None:
    """Add up every account between its consecutive snapshots of ``covered``."""
    standing = _standing(events)
    booked: Dict[str, List[Mapping]] = {}
    for event in standing:
        for name in dict.fromkeys((event.get('account'), event.get('to_account'))):
            if name is not None:
                booked.setdefault(name, []).append(event)
    opened = {event['account']: event['date'] for event in standing if event['kind'] == 'opening'}
    moved: Dict[Tuple[str, str, str], List[Change]] = {}
    for change in changes:
        if change.prev_date is not None and not change.pending:
            moved.setdefault((change.account, change.prev_date, change.date), []).append(change)
    written = _written(snapshots)
    for name in [account] if account is not None else account_names(snapshots):
        kept = [snapshots[day] for day in covered if name in snapshots[day].accounts]
        for before, after in zip(kept, kept[1:]):
            if account is None and covered[bisect_left(covered, before.date) + 1] != after.date:
                continue                                 # it left the records and came back with its net assets
            _Interval(name, before, after, moved.get((name, before.date, after.date), ()), booked.get(name, ()),
                      opened.get(name), written).add_to(parts)
        for change in changes:
            if change.account == name and kept and change.unsure_in(kept[0].date, kept[-1].date):
                row = parts.rows.setdefault((name, change.identity), _Row(name, change.identity, change.ticker, change.name, change.currency))
                row.because(UNSURE_DAY)


def _uncovered(inside: Sequence[Day], snapshots: Mapping[str, Snapshot], first: Optional[str], account: Optional[str],
               total: Decimal) -> Optional[Tuple[Decimal, str, str]]:
    """``(amount, until, reason)`` of the result before the range's first snapshot, or ``None``. Days at the end without a
    snapshot (a damaged file) are no part of it: their result stays in what cannot be explained."""
    base = inside[0]
    if first is None:
        return total, inside[-1].source_date, NO_HOLDINGS
    if first == base.source_date:
        return None
    then = next((day for day in inside if day.source_date == first), None)
    if then is not None:
        value, contributed = then.value, then.contributed
    else:                                                # a snapshot without its row
        held = [snapshots[first].accounts[account]] if account is not None else snapshots[first].accounts.values()
        value, contributed = (sum((cents(getattr(part, name)) for part in held), ZERO) for name in ('total_value', 'cost_basis'))
    earlier = any(day < base.source_date and (account is None or account in snapshots[day].accounts) for day in snapshots)
    return ((value - contributed) - (base.value - base.contributed), first,
            NO_SNAPSHOT_THEN.format(day=base.source_date) if earlier else NO_HOLDINGS_BEFORE)


# -- the market next to it -------------------------------------------------------------------------

@_exact
def benchmark(rows: Rows, closes, *, ticker: str, name: str, key: str = 'all', start: Optional[str] = None,
              end: Optional[str] = None, clock: Optional[SessionClock] = None,
              snapshots: Optional[Mapping[str, Snapshot]] = None) -> Dict[str, Any]:
    """The answer of ``GET /api/tracker/benchmark``. ``closes`` is ``closes.daily_closes`` over ``benchmark_days``;
    ``snapshots`` belong to the rows of all accounts together (``days_of``)."""
    clock = clock or SessionClock()
    days = days_of(rows, clock, snapshots)
    span = span_of(days, key, start, end, today=clock.local_date(CN))
    inside = days[span.base:span.last + 1] if span else []
    instrument = parse(ticker)
    points, reason, complete = [], None, False
    if not inside:
        reason = _nothing(days, key, start, end)
    elif closes.frame is None:
        reason = closes.reason
    else:
        sessions = [snapshot_session(clock, instrument.market, day.source_date).isoformat() for day in inside]
        base = closes.on(sessions[0]) if sessions[0] <= closes.last_date else None
        if base is None:
            started = closes.frame.index[0].strftime('%Y-%m-%d')
            reason = BENCHMARK_LATE.format(day=started) if started > sessions[0] else msg('指数日线只到 {day}，早于区间起点', day=closes.last_date)
        else:
            for day, session in zip(inside, sessions):
                if session > closes.last_date:
                    break
                shown, close = closes.on(session)
                points.append({'date': day.date, 'source_date': day.source_date, 'session': shown, 'index': ratio(close / base[1])})
            complete = len(points) == len(inside)
    result = portfolio = None
    if len(points) > 1:
        same_days = inside[:len(points)]
        result = Decimal(points[-1]['index']) - 1
        linked = _linked(same_days)[-1].index
        portfolio = linked - 1 if linked is not None else None
    return {
        'ticker': instrument.ticker, 'name': name, 'currency': instrument.currency, 'source': closes.source if closes else None,
        'demo': bool(closes and closes.demo), 'fetched_at': closes.fetched_at if closes else None, 'complete': complete,
        'points': points, 'return': ratio(result), 'portfolio_return': ratio(portfolio),
        'excess': ratio(Decimal(ratio(portfolio)) - Decimal(ratio(result))) if result is not None and portfolio is not None else None,
        'reason': reason,
    }


def benchmark_days(rows: Rows, ticker: str, *, key: str = 'all', start: Optional[str] = None, end: Optional[str] = None,
                   clock: Optional[SessionClock] = None) -> Optional[Tuple[str, str]]:
    """The days whose bars ``benchmark`` needs, or ``None`` without rows. It starts two weeks early, so that a session
    without a bar still finds the one before it."""
    clock = clock or SessionClock()
    days = days_of(rows, clock)
    span = span_of(days, key, start, end, today=clock.local_date(CN))
    if span is None:
        return None
    market = parse(ticker).market
    first, last = (snapshot_session(clock, market, days[position].source_date) for position in (span.base, span.last))
    return (first - timedelta(days=14)).isoformat(), last.isoformat()
