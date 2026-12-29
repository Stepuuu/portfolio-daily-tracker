"""我的规则 in ``make demo`` (``seed``): a rule since the twelfth trading day before the demo is made, one sale it asks for that was not done,
and two answers: why it was not, and why something else was sold before the rule asked. In ``make tour`` (``seed_tour``) a rule of the same kind has
looked after four stocks of one account for three months, so that there is something to look back on: one was sold in time in two parts, two sales
came too early, two too late, and three stocks he still holds. ``ask`` publishes the notification of such an evening.

The rule sells after a number of days. The demo's prices are other ones on every day it is made, so a rule about prices would ask for nothing on
one day and for everything on the next. One of the two accounts is left out of it.

Written without the calculation, whose packages (pandas) the generator of the demo does not need: ``tests/test_my_rule_demo.py`` compares what
is written here with what the calculation finds. In the small demo no evening has run, so nothing is marked as said, and the request is new; in the
large one the evenings since the rule began have."""
from __future__ import annotations

import hashlib
import json
from datetime import date, datetime, time
from decimal import Decimal
from typing import Callable, Collection, List, Mapping, Optional, Sequence

from core.market.calendar import SHANGHAI, SessionClock
from core.texts import english, msg, texts_of

DAYS = 10                                # the rule asks on the tenth day it is in force: the third trading day before the demo is made
RULE = {'version': 2, 'entry': {'rule': 'always'}, 'exits': [], 'position_pct': 100.0, 'stop_pct': 12.0, 'target_pct': None, 'trailing_pct': None,
        'max_hold_days': DAYS, 'entry_date': None, 'cooldown_days': None}
NAME = msg('最多拿 10 天，亏 12% 就走')
KEPT, SOLD = 'SHA:DEMO', 'SHE:DEMOZ'
TOUR_NAME = msg('最多拿 40 天')
TOUR_DAYS = 40                           # it asks for everything he held when it began at the close of the 23rd trading day before the demo is made
TOUR_SOLD, TOUR_LEFT, TOUR_KEPT = 'SHE:LX3004', 'SHE:LX3002', ('SHA:LX6101', 'SHA:LX5101')     # sold in time; dismissed; still asked for
TOUR_UNDER = (TOUR_SOLD, TOUR_LEFT, *TOUR_KEPT)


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


def seed_tour(ledger, day: Mapping[int, date], close: Callable[[str, date], str], account: str, others: Sequence[str], left_out: Collection[str],
              language: str) -> None:
    """``day``: ``{k: the k-th trading day back}`` from the one on which the rule begins; ``close(ticker, day)``: its price; ``others``: the accounts
    the rule leaves alone, as it does the listings ``left_out``; ``ledger``: with the trades of the large demo. Inside ``PORTFOLIO_DIR``."""
    from core import desk_store
    from core.my_rule import store
    begun, back = max(day), {on.isoformat(): number for number, on in day.items()}
    asked = begun - TOUR_DAYS + 1
    rule = {**RULE, 'stop_pct': None, 'max_hold_days': TOUR_DAYS}
    _choose(day[begun], TOUR_NAME if language == 'zh' else english(TOUR_NAME), rule, accounts_out=others, tickers_out=left_out)
    history = [event for event in ledger.history() if event.get('account') == account]
    begins = {held['ticker']: held for event in history if event['kind'] == 'opening' for held in event['positions']}

    def of(kind: str, ticker: str) -> List[dict]:
        return [event for event in history if (event['kind'], event.get('ticker')) == (kind, ticker) and event['date'] in back]

    def told(ticker: str, decided: int, last: int, shares: Decimal, *, sold_part: bool = False, ended: Optional[int] = None):
        """The request as the evening of ``last`` said it, and with it all since that of ``decided``."""
        later = [buy for buy in of('buy', ticker) if last <= back[buy['date']] < decided]
        sessions = decided - 1 - last
        shown = {
            'id': _subject('ask', account, ticker, day[decided].isoformat()), 'ticker': ticker, 'name': begins[ticker]['name'], 'account': account,
            'shares': _plain(shares), 'sold_part': sold_part, 'decided': day[decided].isoformat(), 'day': day[decided - 1].isoformat(), 'price': None,
            'wait': None, 'due_on': None, 'reason': 'max_hold', 'because': [msg('持有满 {days} 个交易日', days=TOUR_DAYS)], 'seen': [], 'level': None,
            'close': close(ticker, day[decided]), 'sessions': sessions, 'in_time': sessions < 3, 'still': True, 'parts': [],
            'now': {'day': day[last].isoformat(), 'close': close(ticker, day[last]), 'pct': None}, 'splits': [],
            'added': {'day': later[-1]['date'], 'shares': _plain(sum(Decimal(buy['quantity']) for buy in later)), 'new': False} if later else None,
            'bought_by_rule': True, 'version': 1, 'old_rule': None, 'woken': None}
        return store.Told(shown['id'], account, ticker, shown['decided'], shown['decided'], day[last].isoformat(), 1, {**shown, 'texts': texts_of(shown)},
                          ended='sold' if ended else None, ended_on=day[ended].isoformat() if ended else None)

    rows, early = [], [sale for sale in of('sell', TOUR_KEPT[1]) if back[sale['date']] >= asked]
    for sale in early:
        rows.append(store.Told(_subject('sale', sale['id']), account, sale['ticker'], sale['date'], sale['date'], sale['date']))
    aside = asked - 8                        # the evening on which he said that he had thought about it
    gone = min(back[sale['date']] for sale in of('sell', TOUR_SOLD))
    for ticker, last in ((TOUR_SOLD, gone + 1), (TOUR_LEFT, aside), *((ticker, 1) for ticker in TOUR_KEPT)):
        sales = [sale for sale in of('sell', ticker) if last <= back[sale['date']]]
        left = Decimal(begins[ticker]['quantity']) - sum(Decimal(sale['quantity']) for sale in sales)
        rows.append(told(ticker, asked, last, left, sold_part=any(back[sale['date']] < asked for sale in sales), ended=gone if ticker == TOUR_SOLD else None))
    [second] = [buy for buy in of('buy', TOUR_KEPT[0]) if back[buy['date']] > TOUR_DAYS]
    rows.append(told(TOUR_KEPT[0], back[second['date']] - TOUR_DAYS, 1, Decimal(second['quantity'])))
    with desk_store.transaction() as db:
        store.put_told(db, rows)
    for sale, code in zip(early, ('fear', 'on_purpose')):
        on = date.fromisoformat(sale['date'])
        store.add_answer(_subject('sale', sale['id']), 'sale', code, _about(sale['ticker'], account, sale['date'], sale['quantity'], on), _at(on, 21, 5))
    for ticker, code, on in ((TOUR_KEPT[0], 'hard', asked - 2), (TOUR_KEPT[1], 'fear', asked - 1), (TOUR_LEFT, 'on_purpose', aside)):
        decided = day[asked].isoformat()
        store.add_answer(_subject('ask', account, ticker, decided), 'ask', code, _about(ticker, account, decided, None, day[on]), _at(day[on], 21, 30))


def _plain(shares: Decimal) -> str:
    return format(shares.normalize(), 'f')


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


def _about(ticker: str, account: str, day: str, shares: Optional[str], to: date) -> dict:
    return {'ticker': ticker, 'account': account, 'day': day, 'shares': shares, 'to': to.isoformat(), 'close': None}


def _at(day: date, hour: int, minute: int) -> datetime:
    return datetime.combine(day, time(hour, minute), tzinfo=SHANGHAI)
