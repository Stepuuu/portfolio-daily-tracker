"""我的规则: from which session a version counts, and which versions a stock in an account is under (design 3.1).

    starts_at(moment, clock)                         {a_share, hk, us}: the first session after the one whose prices are current
    stretches(versions, market, account, ticker)     the versions in force without a gap, each such run a ``Stretch``
    spans(versions, markets)                         the same for the rule as a whole: from when to when it was in use
    courses(versions, market, ticker, accounts)      the same with the accounts that share one and the ids of its versions

A change counts from the next session and never backwards: today only when he confirms before the first price of the day."""
from __future__ import annotations

from datetime import date, datetime, timedelta
from functools import lru_cache
from typing import Any, Dict, Iterable, List, Mapping, NamedTuple, Optional, Sequence, Tuple

from core.market.calendar import SessionClock
from core.market.instruments import CN, HK, US
from core.my_rule.store import Version
from core.portfolio_days import identity_of
from core.rule_check.model import Step, Stretch

#: The markets by the names of the trading rules, as the versions have them.
MARKETS = {'a_share': CN, 'hk': HK, 'us': US}


def starts_at(moment: datetime, clock: SessionClock) -> Dict[str, str]:
    return {word: following(clock, market, clock.session_of(market, moment)).isoformat() for word, market in MARKETS.items()}


def following(clock: SessionClock, market: str, day: date) -> date:
    """The first trading day after ``day``."""
    for _ in range(60):                      # longer than any closure
        day += timedelta(days=1)
        if clock.is_trading_day(market, day):
            return day
    raise RuntimeError('no trading day found; the holiday table is implausible')


def asks(spec: Mapping[str, Any]) -> Dict[str, Any]:
    """The part of a rule that is laid over trades: not its names, and not how much it buys."""
    return {key: value for key, value in spec.items() if key not in ('version', 'name', 'preset', 'params', 'position_pct')}


class Course(NamedTuple):
    """One stretch, the accounts that are in it together, and the version that each of its steps is."""
    stretch: Stretch
    accounts: Tuple[str, ...]
    versions: Tuple[int, ...]

    @property
    def first(self) -> str:
        return self.stretch.steps[0].first


def begun(versions: Sequence[Version], market: str) -> List[Version]:
    """Without those a later one replaced before their first session: in this market they never were."""
    out: List[Version] = []
    for version in versions:
        while out and out[-1].starts[market] >= version.starts[market]:
            out.pop()
        out.append(version)
    return out


def in_force(versions: Sequence[Version], clock: SessionClock) -> List[Version]:
    """Those the markets are under now, the oldest first: two while a change has begun in one market and not in another. Without a stop."""
    now = {word: clock.session_of(market).isoformat() for word, market in MARKETS.items()}
    current = [next((version for version in reversed(begun(versions, word)) if version.starts[word] <= now[word]), None) for word in now]
    found = {version.id: version for version in current if version is not None and not version.stopped}
    return [found[number] for number in sorted(found)]


def under(version: Optional[Version], account: str, ticker: str) -> bool:
    """The version has a rule, and leaves neither the account nor the stock out."""
    return (version is not None and not version.stopped and account not in version.accounts_out
            and identity_of(ticker) not in map(identity_of, version.tickers_out))


def stretches(versions: Sequence[Version], market: str, account: str, ticker: str) -> List[Stretch]:
    return [stretch for stretch, _ in _stretches(versions, market, account, ticker)]


def _stretches(versions: Sequence[Version], market: str, account: str, ticker: str) -> List[Tuple[Stretch, Tuple[int, ...]]]:
    out: List[Tuple[Stretch, Tuple[int, ...]]] = []
    steps: List[Step] = []
    ids: List[int] = []
    for version in begun(versions, market):
        first = version.starts[market]
        if not under(version, account, ticker):
            if steps:
                out.append((Stretch(tuple(steps), evening_before(MARKETS[market], first)), tuple(ids)))
            steps, ids = [], []
        elif not steps or asks(steps[-1].rule) != asks(version.rule):       # else only what is left out has changed
            steps.append(Step(first, version.rule))
            ids.append(version.id)
    return [*out, (Stretch(tuple(steps)), tuple(ids))] if steps else out


@lru_cache(maxsize=512)
def evening_before(market: str, day: str) -> str:
    """The last session before ``day``, by the exchange's own calendar."""
    return _calendar().previous_trading_day(market, date.fromisoformat(day)).isoformat()


@lru_cache(maxsize=1)
def _calendar() -> SessionClock:
    return SessionClock()


def courses(versions: Sequence[Version], market: str, ticker: str, accounts: Iterable[str]) -> List[Course]:
    """Every stretch once, the earliest first."""
    found: Dict[tuple, List[str]] = {}
    known: Dict[tuple, Tuple[Stretch, Tuple[int, ...]]] = {}
    for account in dict.fromkeys(accounts):
        for stretch, ids in _stretches(versions, market, account, ticker):
            key = (stretch.steps[0].first, ids, stretch.until)
            known[key] = stretch, ids
            found.setdefault(key, []).append(account)
    return [Course(known[key][0], tuple(found[key]), known[key][1]) for key in sorted(found, key=lambda key: key[:2])]


def spans(versions: Sequence[Version], markets: Iterable[str] = ()) -> Tuple[Tuple[str, Optional[str]], ...]:
    """(first session, last one) of each time a rule was in use without a stop; None: it still is. ``markets``: those of his stocks, over
    which the days are taken; without any, all."""
    his = set(markets)
    words = [word for word in MARKETS if word in his] or list(MARKETS)
    held = {version.id for word in words for version in begun(versions, word)}
    out: List[Tuple[str, Optional[str]]] = []
    running = False
    for version in versions:
        if version.id not in held or version.stopped != running:
            continue
        if running:
            out[-1] = out[-1][0], max(evening_before(MARKETS[word], version.starts[word]) for word in words)
        else:
            out.append((min(version.starts[word] for word in words), None))
        running = not running
    return tuple(out)


def stopped_after(versions: Sequence[Version], market: str, last: str) -> bool:
    """The rule itself ended with the session ``last``; else only the stock, or its account, was left out from then on."""
    return next((version.stopped for version in begun(versions, market) if version.starts[market] > last), False)


def until_now(course: Course, last: str) -> Optional[Course]:
    """The course as far as a close is known: without versions that begin after ``last``, and not yet at its end on the evening before
    another version, or none, takes over. None: it has not begun."""
    steps = tuple(step for step in course.stretch.steps if step.first <= last)
    if not steps:
        return None
    until = course.stretch.until
    return Course(Stretch(steps, until if until is not None and until < last else None), course.accounts, course.versions[:len(steps)])
