"""我的规则, evening by evening: what is asked for, on which evenings it is said, what is said once, and what a correction, a halt or a
withheld stock does to it (core/my_rule/look.py through the state of core/my_rule/service.py). The cases L4 to L17 are those of the design."""
from datetime import date, timedelta
from decimal import Decimal

import pytest

from core.my_rule import look, store
from core.my_rule.look import subject
from core.rule_check.model import Problem
from tests.my_rule_owner import (A, BACK_DOWN, BANK, ELECTRON, FALL, HIGH, LONG, LOW, PRE, STUDY, UP, V1, Owner, above, below, bought, rule, sold,
                                 stock)

R1 = rule(None, below(9.5))
STOP = rule(stop_pct=8)
ALWAYS_IN, LATER_IN = rule(above(8.5), below(8.0)), rule(above(9.05), below(8.0))
SUNDAY = '2026-03-01 20:00'
HELD = bought('a', BANK, LONG, '2026-03-03', 1000, 10.10)
FALLING = PRE + A + FALL


@pytest.fixture
def desk(tmp_path, monkeypatch):
    """``desk(rows, *trades, **more)``: an owner of one stock."""
    made = []

    def owner(rows, *trades, **more):
        made.append(Owner(tmp_path, monkeypatch, [stock(BANK, '示例银行', rows, *trades, **more)], SUNDAY))
        return made[0]
    yield owner
    for one in made:
        one.close()


def evenings(owner, last, first='2026-03-02', answers=None):
    """{day: state} of a run on every weekday. ``answers``: {day: code} to the one request, after the run of that day."""
    out, day = {}, date.fromisoformat(first)
    while day.isoformat() <= last:
        if day.weekday() < 5:
            now = day.isoformat()
            out[now] = owner.run(now)
            if answers and now in answers:
                [request] = [*out[now]['requests'], *out[now]['quiet']]
                owner.answers(request['id'], answers[now], f'{now} 21:00')
        day += timedelta(days=1)
    return out


def said(states):
    return [day for day, state in states.items() if state['requests']]


def once(states):
    return {day: [(note['code'], note['text']) for note in state['notes']] for day, state in states.items() if state['notes']}


# -- on which evenings a request is said -----------------------------------------------------------------

def test_l4_a_change_does_not_wipe_a_request_out_and_it_rests_when_its_reason_is_gone(desk):
    owner = desk(HIGH, HELD)
    owner.chooses(R1)
    states = evenings(owner, '2026-03-10')
    owner.chooses(ALWAYS_IN, '2026-03-10 20:00')
    states.update(evenings(owner, '2026-03-20', '2026-03-11'))
    assert said(states) == ['2026-03-06', '2026-03-09', '2026-03-10', '2026-03-11', '2026-03-12', '2026-03-13']
    assert once(states) == {'2026-03-16': [('not_true', '示例银行收盘 9.8，3 月 6 日的卖出条件不成立了，先不提醒；再成立会再说。')]}, 'without a reproach'
    first, later = states['2026-03-06']['requests'][0], states['2026-03-13']['requests'][0]
    assert (first['day'], first['wait'], first['due_on'], first['sessions'], first['new'], first['old_rule']) == (None, 'next', '2026-03-09', None, True, None)
    assert (later['day'], later['price'], later['sessions'], later['in_time'], later['still'], later['new']) == ('2026-03-09', '9.35', 4, False, True, False)
    assert (later['version'], later['old_rule']) == (1, '2026-03-11') and first['id'] == later['id']
    for day in ('2026-03-16', '2026-03-20'):
        [request] = states[day]['quiet']
        assert (request['id'], request['why'], request['still']) == (first['id'], 'not_true', False)
    told = store.told()[first['id']]
    assert (told.first_on, told.last_on, told.rested_on, told.ended) == ('2026-03-06', '2026-03-13', '2026-03-16', None)


def test_l4b_the_rule_buys_back_and_it_is_over(desk):
    owner = desk(HIGH, HELD)
    owner.chooses(R1)
    evenings(owner, '2026-03-10')
    owner.chooses(LATER_IN, '2026-03-10 20:00')
    states = evenings(owner, '2026-03-17', '2026-03-11')
    assert said(states) == ['2026-03-11', '2026-03-12', '2026-03-13']
    assert once(states) == {'2026-03-16': [('back', '示例银行：规则 3 月 16 日开盘 9.3 又买回，3 月 6 日的要求到此为止。')]}
    [told] = [row for row in store.told().values() if row.kind == 'ask']
    assert (told.ended, told.ended_on) == ('back', '2026-03-16')


def test_l6_it_rests_and_then_the_rule_is_back(desk):
    owner = desk(HIGH, HELD)
    owner.chooses(V1)
    states = evenings(owner, '2026-03-19')
    assert said(states)[-1] == '2026-03-13' and [day for day, state in states.items() if state['quiet']] == ['2026-03-16', '2026-03-17']
    assert {day: [code for code, _ in notes] for day, notes in once(states).items()} == {'2026-03-16': ['not_true'], '2026-03-18': ['back']}
    [note] = states['2026-03-18']['notes']
    assert (note['decided'], note['day'], note['price']) == ('2026-03-06', '2026-03-18', '10.35')


def test_a_request_that_rested_and_is_true_again_stands_out_for_one_evening(desk):
    """The page had said 再成立会再说: then it is news, and not one of those he knows."""
    owner = desk(PRE + A + UP + BACK_DOWN, HELD)
    owner.chooses(R1)
    states = evenings(owner, '2026-03-26')
    [first], [awake] = states['2026-03-06']['requests'], states['2026-03-26']['requests']
    assert (awake['id'], awake['new'], awake['again']) == (first['id'], False, None) and awake['woken'] == {'on': '2026-03-26', 'day': '2026-03-26'}
    assert all(request['woken'] is None for day, state in states.items() for request in (*state['requests'], *state['quiet']) if day < '2026-03-26')
    assert owner.at('2026-03-27 08:00').state()['requests'][0]['woken'] == awake['woken'], 'the next morning as well'
    assert owner.run('2026-03-27')['requests'][0]['woken'] is None


@pytest.mark.parametrize('rows, spec, answers, silent, again', [
    pytest.param(FALLING, STOP, {'2026-03-10': 'on_purpose'}, ['2026-03-11', '2026-03-12', '2026-03-13', '2026-03-16'], ('2026-03-17', 'fallen', '8.8'), id='L14'),
    pytest.param(FALLING, STOP, {'2026-03-10': 'on_purpose', '2026-03-17': 'on_purpose'}, ['2026-03-11', '2026-03-12', '2026-03-13', '2026-03-16', '2026-03-18'],
                 ('2026-03-19', 'fallen', '10.8'), id='L14b'),
    pytest.param(PRE + A + UP + BACK_DOWN, R1, {'2026-03-10': 'on_purpose'},
                 ['2026-03-11', '2026-03-12', '2026-03-13', *(day for day, *_ in UP)], ('2026-03-26', 'true_again', None), id='L15'),
    pytest.param(LOW, R1, {'2026-03-10': 'on_purpose'}, ['2026-03-11', '2026-03-12', '2026-03-13', *(day for day, *_ in UP), '2026-03-26', '2026-03-27', '2026-03-30',
                                                         '2026-03-31', '2026-04-01', '2026-04-02', '2026-04-03', '2026-04-06', '2026-04-07'],
                 ('2026-04-08', 'later', None), id='L16')])
def test_a_dismissed_request_speaks_again(desk, rows, spec, answers, silent, again):
    owner = desk(rows, HELD)
    owner.chooses(spec)
    day, kind, pct = again
    states = evenings(owner, day, answers=answers)
    assert [one for one, state in states.items() if state['quiet']] == silent
    assert all(state['quiet'][0]['why'] == 'on_purpose' for one, state in states.items() if one in silent), 'once dismissed, nothing is said of its condition either'
    [request] = states[day]['requests']
    assert request['again'] == {'on': max(answers), 'kind': kind, 'pct': pct} and request['new'] is False
    assert [note for state in states.values() for note in state['notes']] == []


def test_taking_the_dismissal_back_brings_it_back(desk):
    owner = desk(LOW, HELD)
    owner.chooses(R1)
    evenings(owner, '2026-03-11', answers={'2026-03-10': 'on_purpose'})
    [request] = owner.state()['quiet']
    assert [one['code'] for one in request['answers']] == ['on_purpose']
    assert owner.answers(request['id'], None) == []
    [request] = owner.state()['requests']
    assert (request['answers'], request['again']) == ([], None)
    assert len(store.answers()[request['id']]) == 2, 'both are kept'


def test_the_other_reasons_silence_nothing(desk):
    owner = desk(LOW, HELD)
    owner.chooses(R1)
    states = evenings(owner, '2026-03-13', answers={'2026-03-10': 'hard'})
    assert said(states)[-1] == '2026-03-13'
    assert states['2026-03-13']['requests'][0]['answers'] == [{'code': 'hard', 'label': '下不了手', 'on': '2026-03-10'}]


# -- what cannot be sold ---------------------------------------------------------------------------------

LIMIT_DOWN = [*A[1:4], ('2026-03-06', 8.82, 8.82, 8.82, 8.82), ('2026-03-09', 7.94, 7.94, 7.94, 7.94), ('2026-03-10', 7.6, 7.9, 7.4, 7.8)]


def test_l7_locked_at_the_down_limit(desk):
    owner = desk(PRE + A[:1] + LIMIT_DOWN, bought('a', BANK, LONG, '2026-03-04', 1000, 10.00))
    owner.chooses(STOP)
    states = evenings(owner, '2026-03-10')
    for day in ('2026-03-06', '2026-03-09'):
        [request] = states[day]['requests']
        assert (request['wait'], request['day'], request['due_on'], request['in_time']) == ('limit', None, None, True)
        assert [one['code'] for one in request['options']] == ['on_purpose'], 'he has kept nothing against the rule'
    [request] = states['2026-03-10']['requests']
    assert (request['wait'], request['day'], request['price'], request['sessions']) == (None, '2026-03-10', '7.6', 0)
    assert request['level'] == {'pct': '8', 'from': 'buy', 'price': '10', 'line': '9.2', 'now': '9.2'} and request['reason'] == 'stop' and request['because'] == ['止损 8%']


def test_l8_a_halt_is_named_once_and_the_request_waits_for_the_day_it_trades_again(desk):
    days = [row[0] for row in LOW]
    owner = desk([row for row in LOW if row[0] not in ('2026-03-09', '2026-03-10')], HELD, sessions=days)
    owner.chooses(R1)
    states = evenings(owner, '2026-03-12')
    assert [states[day]['requests'][0]['wait'] for day in ('2026-03-06', '2026-03-09', '2026-03-10', '2026-03-11')] == ['next', 'halt', 'halt', None]
    assert once(states) == {'2026-03-09': [('no_price', '示例银行 3 月 9 日没有成交价，可能停牌，有了再看。')]}
    assert states['2026-03-10']['closes'] == [{'market': 'a_share', 'to': '2026-03-06', 'expected': '2026-03-10'}] and states['2026-03-10']['update'] is None
    [told] = [row for row in store.told().values() if row.kind == 'stock']
    assert (told.decided, told.first_on, told.ended, told.ended_on) == ('2026-03-09', '2026-03-09', 'again', '2026-03-11')


def test_prices_that_were_not_fetched_yet_are_no_halt(desk):
    owner = desk(LOW, HELD)
    owner.chooses(R1)
    evenings(owner, '2026-03-06')
    owner.behind = {BANK: '2026-03-06'}
    state = owner.run('2026-03-09')
    assert state['update'] == {'tickers': [BANK], 'start': None} and state['notes'] == []
    assert state['requests'][0]['wait'] == 'missing', 'that open is over, and nobody knows its price yet'
    assert state.last_days == {state['requests'][0]['id']: '2026-03-06'}


def test_what_he_sold_today_is_taken_off_before_the_close_is_known(desk):
    owner = desk(LOW, HELD)
    owner.chooses(R1)
    evenings(owner, '2026-03-09')
    owner.books(BANK, sold('s', BANK, LONG, '2026-03-10', 400, 9.10))
    [request] = owner.at('2026-03-10 11:00').state()['requests']
    assert (request['shares'], request['later_sale'], request['sold_part']) == ('600', True, True)
    owner.books(BANK, sold('t', BANK, LONG, '2026-03-10', 600, 9.10))
    state = owner.state()
    assert (state['requests'], state['quiet'], state['notes'], state.over) == ([], [], [], {}), 'gone without a word, and not over before the close'
    state = owner.run('2026-03-10')
    assert state['notes'] == [] and list(state.over.values()) == ['sold']


DAYS = [row[0] for row in A + UP]


def path(*prices):
    """From 2 March on: a close, or (open, high, low, close)."""
    return PRE + [(day, *(price if isinstance(price, tuple) else (price, price + .05, price - .05, price))) for day, price in zip(DAYS, prices)]


def test_a_sale_before_the_close_is_known_ends_the_request_it_followed(desk):
    """He ignores an old request and does what the new one asks. The old one keeps all its shares, as it does once the close is there."""
    owner = desk(path(9.9, 9.0, 8.9, 8.8, 8.8, 9.6, 9.8, 9.8, 8.9, 8.9), bought('a', BANK, LONG, '2026-02-27', 1000, 9.90), bought('b', BANK, LONG, '2026-03-10', 300, 9.80))
    owner.chooses(STOP)
    shown = lambda state: [(one['decided'], one['shares']) for one in state['requests']]      # noqa: E731
    assert shown(evenings(owner, '2026-03-12')['2026-03-12']) == [('2026-03-12', '300'), ('2026-03-03', '1000')]
    owner.books(BANK, sold('s', BANK, LONG, '2026-03-13', 300, 8.90))
    assert shown(owner.at('2026-03-13 10:00').state()) == [('2026-03-03', '1000')] == shown(owner.run('2026-03-13'))


def test_after_two_changes_an_old_request_stays_as_long_as_its_reason_does(desk):
    """The second change goes by the purchase the rule in force made last: none since the request, whatever the version before it would do."""
    owner = desk(path(10, 10, 9.4, 9.3, 9.2, 9.1, 9.0, 9.1, 9.2, 9.2), HELD)
    owner.chooses(rule(None, below(9.5)))
    states = evenings(owner, '2026-03-05')
    owner.chooses(rule(above(10.1), below(9.5)), '2026-03-05 20:00')
    states.update(evenings(owner, '2026-03-09', '2026-03-06'))
    owner.chooses(rule(above(8.5), below(9.5)), '2026-03-09 20:00')
    states.update(evenings(owner, '2026-03-13', '2026-03-10'))
    assert {request['decided'] for state in states.values() for request in state['requests']} == {'2026-03-04'} and once(states) == {}
    assert said(states) == [day for day in states if day >= '2026-03-04']


def test_a_dismissed_request_says_nothing_of_a_later_one(desk):
    """A purchase nobody asked for is to be sold; he says 想好了. The rule then buys such shares itself and asks anew: that is another request."""
    owner = desk(path(9.0, 9.0, 9.0, 9.0, 9.0, 9.6, 9.8, 10.3, 9.4, 9.3), bought('a', BANK, LONG, '2026-03-04', 1000, 9.00))
    owner.chooses(V1)
    states = evenings(owner, '2026-03-04')
    [first] = [news['sale'] for news in states['2026-03-04']['news']]
    owner.answers(first['id'], 'on_purpose', '2026-03-05 21:00')
    states = evenings(owner, '2026-03-13', '2026-03-05')
    assert [request['decided'] for request in states['2026-03-11']['quiet']] == ['2026-03-04']
    [request] = states['2026-03-12']['requests']
    assert (request['decided'], request['new'], request['answers']) == ('2026-03-12', True, []) and request['id'] != first['id']
    assert said(states) == ['2026-03-12', '2026-03-13']


def test_shares_that_are_not_due_on_one_day_are_told_apart(desk):
    owner = desk(path(10.0, 10.2, 10.6, 10.5, (10.4, 10.4, 10.1, 10.2), 10.3, 10.3), bought('a', BANK, LONG, '2026-02-27', 600, 9.90), bought('b', BANK, LONG, '2026-03-04', 300, 10.60))
    owner.chooses(rule(stop_pct=4, max_hold_days=5))
    states = evenings(owner, '2026-03-10')
    [first], [then] = states['2026-03-06']['requests'], states['2026-03-10']['requests']
    assert first['shares'] == '900' and first['parts'] == [{'day': '2026-03-06', 'sessions': 0, 'shares': '300'}, {'day': None, 'sessions': None, 'shares': '600'}]
    assert [(part['day'], part['shares']) for part in then['parts']] == [('2026-03-06', '300'), ('2026-03-09', '600')]


def test_what_a_request_says_of_now(desk):
    """The last close, how far it is from the line, and the line in the shares of today after a split."""
    from backtesting.contracts import CorporateAction
    split = CorporateAction.from_dict({'ex_date': '2026-03-09', 'cash': 0.0, 'share_ratio': 1.0, 'rights_ratio': 0.0, 'rights_price': 0.0, 'reference_factor': None,
                                       'pay_date': None, 'record_date': None, 'kinds': ['split'], 'sources': ['test', 'other'], 'checked': True, 'note': ''})
    owner = desk(path(9.9, 9.0, 8.9, 8.8, 8.9, 4.5, 4.5), bought('a', BANK, LONG, '2026-02-27', 1000, 9.90), splits=[('2026-03-09', 2)], actions=[split])
    owner.chooses(STOP)
    states = evenings(owner, '2026-03-09')
    [before], [after] = states['2026-03-06']['requests'], states['2026-03-09']['requests']
    assert (before['now'], before['splits']) == ({'day': '2026-03-06', 'close': '8.9', 'pct': '-2.2'}, []) and before['level']['line'] == before['level']['now']
    assert (after['splits'], after['shares']) == ([{'day': '2026-03-09', 'ratio': '2'}], '2000')
    assert after['level']['line'] == '9.1' and after['level']['now'] == '4.55' and after['now'] == {'day': '2026-03-09', 'close': '4.5', 'pct': '-1.1'}


def test_shares_bought_after_the_request_are_said_once_and_are_not_part_of_it(desk):
    owner = desk(LOW, HELD, bought('b', BANK, LONG, '2026-03-10', 300, 9.10))
    owner.chooses(STOP)
    states = evenings(owner, '2026-03-12')
    told = {day: [(one['shares'], one['added']) for one in state['requests']] for day, state in states.items() if day >= '2026-03-09'}
    assert told == {'2026-03-09': [('1000', None)], '2026-03-10': [('1000', {'day': '2026-03-10', 'shares': '300', 'new': True})],
                    '2026-03-11': [('1000', {'day': '2026-03-10', 'shares': '300', 'new': False})], '2026-03-12': [('1000', {'day': '2026-03-10', 'shares': '300', 'new': False})]}


# -- corrections -----------------------------------------------------------------------------------------

NEVER_IN = rule(above(12), below(9.5))


@pytest.mark.parametrize('spec', [V1, NEVER_IN], ids=['the rule bought too', 'the rule never buys'])
def test_a_part_that_was_sold_after_the_decision_is_said(desk, spec):
    owner = desk(LOW, bought('a', BANK, LONG, '2026-03-04', 1000, 10.20), sold('s', BANK, LONG, '2026-03-09', 400, 9.35))
    owner.chooses(spec)
    states = evenings(owner, '2026-03-10')
    [first], [then] = states['2026-03-06']['requests'], states['2026-03-10']['requests']
    assert (first['shares'], first['sold_part'], first['bought_by_rule']) == ('1000', False, spec is V1)
    assert (then['id'], then['shares'], then['sold_part'], then['later_sale']) == (first['id'], '600', True, False)


def test_a_part_that_was_sold_before_the_decision_is_no_part_of_it(desk):
    owner = desk(LOW, bought('a', BANK, LONG, '2026-03-04', 1000, 10.20), sold('s', BANK, LONG, '2026-03-05', 400, 10.00))
    owner.chooses(V1)
    [request] = evenings(owner, '2026-03-09')['2026-03-09']['requests']
    assert (request['shares'], request['sold_part']) == ('600', False)


def test_a_request_he_followed_is_over_without_a_word_also_when_he_holds_others(desk):
    owner = desk(HIGH, bought('a', BANK, LONG, '2026-03-04', 1000, 10.20), sold('s', BANK, LONG, '2026-03-16', 1000, 9.40),
                 bought('b', BANK, LONG, '2026-03-17', 500, 10.00))
    owner.chooses(NEVER_IN)
    states = evenings(owner, '2026-03-18')
    [told] = [row for row in store.told().values() if row.kind == 'ask']
    assert (told.ended, told.decided) == ('sold', '2026-03-06')
    assert states['2026-03-18']['requests'] == states['2026-03-18']['quiet'] == [] and all(state['notes'] == [] for state in states.values())


def test_l17_a_corrected_price_moves_the_day_and_leaves_the_name_and_the_answers(desk):
    owner = desk(LOW, HELD)
    owner.chooses(STOP)
    before = evenings(owner, '2026-03-10', answers={'2026-03-10': 'fear'})['2026-03-10']['requests'][0]
    assert (before['decided'], before['price']) == ('2026-03-09', '9.29')
    owner.corrects(BANK, bought('a', BANK, LONG, '2026-03-03', 1000, 10.30))
    [after] = owner.run('2026-03-11')['requests']
    assert (after['decided'], after['price'], after['id'], after['new']) == ('2026-03-06', '9.47', before['id'], False)
    assert [one['code'] for one in after['answers']] == ['fear'] and store.told()[after['id']].decided == '2026-03-06'
    [again] = owner.run('2026-03-12')['requests']
    assert again['id'] == before['id'] and [row.kind for row in store.told().values()] == ['ask']
    assert {row['subject'] for row in owner.why().values()} == {before['id']}


def test_a_correction_that_leaves_nothing_to_ask_for_is_said_once(desk):
    owner = desk(LOW, HELD)
    owner.chooses(STOP)
    evenings(owner, '2026-03-10')
    owner.corrects(BANK, bought('a', BANK, LONG, '2026-03-10', 1000, 9.10))
    states = evenings(owner, '2026-03-12', '2026-03-11')
    assert once(states) == {'2026-03-11': [('corrected', '示例银行：账本或行情更正以后，3 月 9 日的要求不成立了。')]}
    assert owner.at('2026-03-11 22:00') and list(store.told().values())[0].ended == 'corrected'


def test_a_reading_after_the_evening_still_shows_what_it_said_once(desk):
    owner = desk(HIGH, HELD)
    owner.chooses(R1)
    evenings(owner, '2026-03-10')
    owner.chooses(LATER_IN, '2026-03-10 20:00')
    states = evenings(owner, '2026-03-16', '2026-03-11')
    assert owner.at('2026-03-17 08:00').state()['notes'] == states['2026-03-16']['notes'] != []
    assert owner.run('2026-03-17')['notes'] == [] and owner.state()['notes'] == []


def test_a_withheld_stock_keeps_its_request_as_it_was_said_with_the_reason(desk):
    owner = desk(LOW, HELD)
    owner.chooses(R1)
    before = evenings(owner, '2026-03-10')['2026-03-10']['requests'][0]
    one = owner.stock(BANK)
    one.more['problem'] = Problem('records', {'text': '买卖加起来比持股多 100 股'})
    owner.books(BANK, sold('s', BANK, LONG, '2026-03-11', 400, 9.00))
    states = evenings(owner, '2026-03-12', '2026-03-11')
    for day, state in states.items():
        [request] = state['requests']
        assert set(request) == set(before)
        assert (request['id'], request['problem'], request['shares'], request['sessions']) == (before['id'], '买卖加起来比持股多 100 股', '600', before['sessions'])
        assert state['notes'] == []
        [stopped] = state['unwatched']
        assert (stopped['name'], stopped['account'], stopped['reason'], stopped['new']) == ('示例银行', LONG, '买卖加起来比持股多 100 股', day == '2026-03-11')
    owner.answers(before['id'], 'on_purpose')
    assert [request['why'] for request in owner.state()['quiet']] == ['on_purpose']
    owner.answers(before['id'], None)
    del one.more['problem']
    owner.books(BANK)
    state = owner.run('2026-03-13')
    [request] = state['requests']
    assert (request['id'], request['problem'], request['shares'], state['unwatched']) == (before['id'], None, '600', [])
    assert {row.kind: row.ended for row in store.told().values()} == {'ask': None, 'stock': 'again'}


# -- one request -----------------------------------------------------------------------------------------

def test_purchases_with_different_reasons_on_one_day_are_one_request(desk):
    owner = desk(LOW, HELD, bought('b', BANK, LONG, '2026-03-05', 300, 9.75))
    owner.chooses(rule(None, below(9.5), stop_pct=5))
    [request] = evenings(owner, '2026-03-06')['2026-03-06']['requests']
    assert (request['shares'], request['reason'], request['price'], request['because']) == ('1300', 'stop', '9.59', ['止损 5%', '收盘价小于 9.5'])
    assert request['id'] == subject('ask', LONG, BANK, '2026-03-06')


def test_two_accounts_are_two_requests(desk):
    owner = desk(LOW, HELD, bought('b', BANK, STUDY, '2026-03-04', 200, 10.20))
    owner.chooses(R1)
    state = evenings(owner, '2026-03-06')['2026-03-06']
    assert [(one['account'], one['shares']) for one in state['requests']] == [(STUDY, '200'), (LONG, '1000')] and state['asks'] == ['示例银行']
    assert state['holdings'] == {'under': 1, 'left_out': 0}


# -- departures of the day -------------------------------------------------------------------------------

def test_a_departure_is_asked_about_once_whatever_day_it_is_of(desk):
    owner = desk(HIGH)
    owner.chooses(V1)
    evenings(owner, '2026-03-12')
    owner.books(BANK, bought('late', BANK, LONG, '2026-03-02', 100, 10.00))
    state = owner.run('2026-03-13')
    [news] = state['news']
    assert (news['kind'], news['code'], news['day'], news['event_id'], news['sessions'], news['sale']) == ('buy', 'no_signal', '2026-03-02', 'late', None, None)
    assert owner.at('2026-03-16 08:00').state()['news'] == state['news'], 'the next morning it still stands there'
    assert owner.run('2026-03-16')['news'] == [] and owner.state()['news'] == []


def test_at_most_three_are_asked_about_and_every_one_is_written_down(desk):
    owner = desk(LOW)
    owner.chooses(rule(above(99), below(1)))
    evenings(owner, '2026-03-09')
    owner.books(BANK, *(bought(f'x{day}', BANK, LONG, f'2026-03-0{day}', 100, price) for day, price in ((2, 10), (3, 10.2), (4, 10.3), (5, 9.8), (6, 9.5))))
    state = owner.run('2026-03-10')
    assert [one['day'] for one in state['news']] == ['2026-03-06', '2026-03-05', '2026-03-04'] and state['news_more'] == 2
    assert len([row for row in store.told().values() if row.kind == 'buy']) == 5
    assert owner.run('2026-03-11')['news_more'] == 0 and owner.state()['news'] == []


def test_what_came_before_the_rule_is_never_asked_about(desk):
    owner = desk(LOW)
    owner.chooses(V1)
    evenings(owner, '2026-03-09')
    owner.books(BANK, bought('old', BANK, LONG, '2026-02-24', 500, 9.90), sold('sold', BANK, LONG, '2026-02-26', 200, 9.90))
    state = owner.run('2026-03-10')
    assert (state['news'], state['news_more']) == ([], 0) and state['holdings']['under'] == 1


def test_a_sale_too_early(desk):
    owner = desk(LOW, HELD, sold('s', BANK, LONG, '2026-03-04', 400, 10.20))
    owner.chooses(V1)
    [news] = evenings(owner, '2026-03-04')['2026-03-04']['news']
    assert (news['id'], news['kind'], news['code'], news['shares'], news['price'], news['rule_day'], news['last_signal']) == (
        subject('sale', 's'), 'sale', 'early', '400', '10.2', None, None)
    assert [one['code'] for one in news['options']] == ['hard', 'fear', 'news', 'on_purpose']


# -- out of the rule -------------------------------------------------------------------------------------

@pytest.mark.parametrize('out', [None, (BANK,), (LONG,)])
def test_stopping_or_leaving_out_ends_it_at_once_and_without_a_word(desk, out):
    owner = desk(LOW, HELD)
    owner.chooses(R1)
    [request] = evenings(owner, '2026-03-09')['2026-03-09']['requests']
    owner.chooses(None if out is None else R1, '2026-03-09 20:00', out=out or ())
    state = owner.state()
    assert (state['requests'], state['quiet'], state['news'], state['notes'], state['asks']) == ([], [], [], [], [])
    owner.run('2026-03-10')
    assert store.told()[request['id']].ended == 'out' and owner.state()['requests'] == []
    assert owner.why()[f'{BANK}|a|1']['subject'] == request['id'], 'the report still has it, and his answers'


def test_what_he_did_before_a_stop_is_not_asked_about_under_the_next_rule(desk):
    """Booked only after the stop, no evening had said it. It stands in the report, as all of that stretch does."""
    owner = desk(LOW, HELD)
    owner.chooses(V1)
    evenings(owner, '2026-03-03')
    owner.chooses(None, '2026-03-04 20:00')
    owner.books(BANK, sold('s', BANK, LONG, '2026-03-04', 400, 10.20))
    owner.chooses(V1, '2026-03-05 20:00')
    assert owner.run('2026-03-06')['news'] == []
    assert subject('sale', 's') in {row['subject'] for row in owner.why().values()}, 'the report has it with its reasons'


# -- the pure parts --------------------------------------------------------------------------------------

def test_the_name_of_a_request_is_the_one_of_the_example():
    assert subject('ask', LONG, BANK, '2026-03-06') == 'ask:29ecd37b093cede1' and subject('ask', STUDY, ELECTRON, '2026-03-06') == 'ask:d0cd15a0d28f2228'
    assert subject('buy', 'd1') == 'buy:903020c452b302a0' and subject('sale', 's4') == 'sale:8c8379ed1a15f6e3'


def test_a_name_that_moved_to_another_day_is_not_given_again():
    moved = store.Told(subject('ask', LONG, BANK, '2026-03-09'), LONG, BANK, '2026-03-06', '2026-03-09', '2026-03-10', 1)
    told = {moved.subject: moved}
    assert look.subject_of(BANK, LONG, '2026-03-06', told) == moved.subject
    fresh = look.subject_of(BANK, LONG, '2026-03-09', told)
    assert fresh != moved.subject and fresh.startswith('ask:') and look.subject_of(BANK, LONG, '2026-03-09', {}) == moved.subject


def test_the_table_of_the_evenings_can_be_made_of_the_plain_answer():
    """The evening run is tested with the example alone: without the attributes of ``State`` the rows follow from what stands in it."""
    import json
    from pathlib import Path
    state = json.loads((Path(__file__).parents[1] / 'dashboard/frontend/tests/fixtures/myRule.json').read_text('utf8'))['GET /api/my-rule']
    rows = {row.subject: row for row in look.to_tell(state, {}, '2026-03-13')}
    assert set(rows) == {'ask:29ecd37b093cede1', 'buy:903020c452b302a0'}
    assert rows['ask:29ecd37b093cede1'].last_said['shares'] == '600' and Decimal(rows['ask:29ecd37b093cede1'].last_said['price']) == Decimal('9.35')
