"""我的规则 in ``make demo`` (``seed``): a rule since the twelfth trading day before the demo is made, one sale it asks for that was not done,
and two answers: why it was not, and why something else was sold before the rule asked. In ``make tour`` (``seed_tour``) the same rule without a
stop looks after two of the stocks of one account, and asks for both. ``ask`` publishes the notification of such an evening.

The rule sells after a number of days. The demo's prices are other ones on every day it is made, so a rule about prices would ask for nothing on
one day and for everything on the next. One of the two accounts is left out of it.

Written without the calculation, whose packages (pandas) the generator of the demo does not need: ``tests/test_my_rule_demo.py`` compares what
is written here with what the calculation finds. No evening has run in the demo, so nothing is marked as said, and the requests are new."""
from __future__ import annotations

import hashlib
import json
from datetime import date, datetime, time
from typing import Callable, Collection, Mapping, Sequence

from core.market.calendar import SHANGHAI, SessionClock
from core.texts import english, msg

DAYS = 10                                # the rule asks on the tenth day it is in force: the third trading day before the demo is made
RULE = {'version': 2, 'entry': {'rule': 'always'}, 'exits': [], 'position_pct': 100.0, 'stop_pct': 12.0, 'target_pct': None, 'trailing_pct': None,
        'max_hold_days': DAYS, 'entry_date': None, 'cooldown_days': None}
NAME = msg('最多拿 10 天，亏 12% 就走')
KEPT, SOLD = 'SHA:DEMO', 'SHE:DEMOZ'
TOUR_NAME = msg('最多拿 10 天')
TOUR_KEPT = ('SHA:LX6101', 'SHA:LX5101')         # neither bought nor sold since the rule began


def seed(ledger, day: Mapping[int, date], say: Callable) -> None:
    """``ledger``: with the trades of ``core.demo_seed``, whose ``history_days`` ``day`` is; ``say`` puts its names into the demo's language.
    Inside ``PORTFOLIO_DIR``."""
    from core.demo_seed import LONG_ACCOUNT, RESEARCH_ACCOUNT
    from core.my_rule import store
    account = say(LONG_ACCOUNT)
    _choose(day[12], NAME if account == LONG_ACCOUNT else english(NAME), RULE, accounts_out=[say(RESEARCH_ACCOUNT)])
    sale = next(event for event in ledger.history() if event['kind'] == 'sell' and event['ticker'] == SOLD)
    decided = day[13 - DAYS].isoformat()
    store.add_answer(_subject('sale', sale['id']), 'sale', 'on_purpose', _about(SOLD, account, sale['date'], sale['quantity'], day[5]), _at(day[5], 20, 15))
    store.add_answer(_subject('ask', account, KEPT, decided), 'ask', 'fear', _about(KEPT, account, decided, '1000', day[1]), _at(day[1], 21, 10))


def seed_tour(day: date, others: Sequence[str], held: Collection[str], language: str) -> None:
    """``day``: the twelfth trading day back; ``others``: the accounts the rule leaves alone; ``held``: the stocks of the other one."""
    _choose(day, TOUR_NAME if language == 'zh' else english(TOUR_NAME), {**RULE, 'stop_pct': None}, accounts_out=others,
            tickers_out=[ticker for ticker in held if ticker not in TOUR_KEPT])


def _choose(day: date, name: str, rule: Mapping, **out) -> None:
    from core import desk_store
    from core.my_rule import starts, store
    chosen = _at(day, 8, 40)
    with desk_store.pinned_now(chosen):
        store.add_version(confirmed_at=chosen, starts=starts.starts_at(chosen, SessionClock(lambda: chosen)), origin='own', name=name, rule=rule, **out)


def ask(evening: date, names: Mapping[str, str]) -> None:
    """The notification of 17:30 on an evening on which the rule asks for these stocks (``{ticker: name}``) as it did the evening before."""
    from core.my_rule import evening as run
    from core.routines import evening_notice
    asked = [{'id': ticker, 'ticker': ticker, 'name': name, 'new': False, 'again': None, 'woken': None, 'added': None} for ticker, name in names.items()]
    told = run.notice({'news': [], 'requests': asked, 'asks': [*names.values()]}, evening.isoformat())
    evening_notice.publish(evening_notice.RULE, evening.isoformat(), evening_notice.Words(told.level, told.title, told.lines, told.href), told.names,
                           data={'kind': run.KIND})


def _subject(kind: str, *parts: str) -> str:
    """As ``core.my_rule.look.subject``, which comes with the calculation."""
    return f"{kind}:{hashlib.sha256(json.dumps(list(parts), ensure_ascii=False, separators=(',', ':')).encode()).hexdigest()[:16]}"


def _about(ticker: str, account: str, day: str, shares: str, to: date) -> dict:
    return {'ticker': ticker, 'account': account, 'day': day, 'shares': shares, 'to': to.isoformat(), 'close': None}


def _at(day: date, hour: int, minute: int) -> datetime:
    return datetime.combine(day, time(hour, minute), tzinfo=SHANGHAI)
