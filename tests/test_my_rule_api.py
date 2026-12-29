"""我的规则: the answers of /api/my-rule for an invented owner, against the example the page and the evening run are built on, and what the
choice of a rule, a stop and an answer do. Everything is worked out by the program: the trades, the prices and the clock are given."""
import json
import os
import re
from datetime import datetime
from decimal import Decimal
from pathlib import Path

import pytest

from core import proposals
from core.my_rule import cases, look, service, store, words
from core.my_rule.service import LeftOut
from core.rule_check import service as check
from tests.fakes import opening
from tests.my_rule_owner import (A, BANK, ELECTRON, FOOD, LONG, LOW, MEDICINE, POWER, PRE, STUDY, V1, V2, Owner, above, below, bought, example, flat,
                                 rule, sold, stock)

FIXTURES = Path(__file__).parents[1] / 'dashboard' / 'frontend' / 'tests' / 'fixtures'
EXAMPLES = json.loads((FIXTURES / 'myRule.json').read_text('utf8'))
STATE, WHY = EXAMPLES['GET /api/my-rule'], EXAMPLES['GET /api/my-rule/why']
FIRST, CHANGE = EXAMPLES['GET /api/my-rule/preview (first)'], EXAMPLES['GET /api/my-rule/preview (change)']


def same(answer):
    return json.loads(json.dumps(answer, ensure_ascii=False))


@pytest.fixture
def owner(tmp_path, monkeypatch):
    one = Owner(tmp_path, monkeypatch, example())
    yield one
    one.close()


def asked(state, name):
    return next(request for request in state['requests'] if request['name'] == name)


def without_new_fields(state):
    """The state as the example has it. Three fields came later: the text of the rule, the request behind ``asks_sale``, and ``sold_part``."""
    state = same(state)
    for version in (state['rule'], state['next']):
        if version is not None:
            del version['rule']
    sales = [item.pop('sale') for item in state['news']]
    for request in (*state['requests'], *state['quiet'], *filter(None, sales)):
        del request['sold_part']
    return state


def live(owner, day):
    """The two weeks of the example, with his answers on their days."""
    owner.chooses(V1, '2026-03-01 20:14:05')
    owner.lives_until('2026-03-10')
    owner.answers(asked(owner.state(), '示例电子')['id'], 'hard', '2026-03-10 21:00')
    owner.lives_until('2026-03-12')
    owner.answers(asked(owner.state(), '示例银行')['id'], 'fear', '2026-03-12 21:00')
    owner.lives_until('2026-03-13')
    if day > '2026-03-13':
        owner.chooses(V2, '2026-03-13 21:02:40')
        owner.lives_until('2026-03-24')
        owner.answers(look.subject('buy', 'b2'), 'fear', '2026-03-24 21:00')
        owner.lives_until(day)


def test_the_evening_of_the_example_is_the_example_to_the_letter(owner):
    live(owner, '2026-03-13')
    state = owner.state()
    assert without_new_fields(state) == STATE
    [news], [request] = state['news'], state['requests']
    assert news['sale']['id'] == 'ask:f755e75e0588b435' and news['sale']['bought_by_rule'] is False and news['sale']['due_on'] == '2026-03-16'
    assert news['sale']['wait'] == 'next' and news['sale']['because'] == ['收盘价小于 9.5']
    assert request['sold_part'] is True and news['sale']['sold_part'] is False
    assert state['rule']['rule']['exits'] == V1['exits']


def test_the_reasons_beside_the_report_are_those_of_the_example(owner):
    live(owner, '2026-03-25')
    assert same(owner.why()) == WHY
    assert set(owner.why(STUDY)) == {'SHE:309999|b1|1', 'SHE:309999|b2', 'SHA:609997|d1|1', 'SHA:609997|d1', 'SHA:609998|c1|1'}


# -- the choice ------------------------------------------------------------------------------------------

OWN = 'custom:s_1a2b3c4d'
NOTHING = LeftOut()


def writes(owner, spec, at='2026-03-13T20:00:00+08:00'):
    """The rule as the editor leaves it in his library."""
    folder = owner.tmp / 'strategies'
    folder.mkdir(exist_ok=True)
    path = folder / 's_1a2b3c4d.rule.json'
    path.write_text(json.dumps(spec, ensure_ascii=False), 'utf8')
    os.utime(path, (datetime.fromisoformat(at).timestamp(),) * 2)
    return path


def shown(owner, rule_id=OWN, out=NOTHING):
    return same(service.preview(rule_id, out, owner.clock))


def codes(preview):
    return [item['code'] for item in preview['warnings']]


def test_the_dialog_of_a_change_is_the_example_to_the_letter(owner):
    live(owner, '2026-03-13')
    writes(owner, V2)
    preview = shown(owner.at('2026-03-13 21:02:40'))
    assert re.fullmatch('1:[0-9a-f]{16}', preview.pop('token'))
    assert preview == {key: value for key, value in CHANGE.items() if key != 'token'}


def sixty_sessions():
    """The days before the rule of the first example: one stock rises a little, the other fell and came back."""
    from backtesting.data.sessions import expected_sessions
    import pandas as pd
    days = [day.strftime('%Y-%m-%d') for day in expected_sessions('CN', pd.Timestamp('2025-11-01'), pd.Timestamp('2026-02-27'))][-61:]
    return {MEDICINE: flat(days, [round(9.6 + .3 * at / 60, 2) for at in range(61)]),
            BANK: flat(days, [round(10.9 - 1.3 * min(at, 40) / 40 + .3 * max(at - 40, 0) / 20, 2) for at in range(61)])}


@pytest.fixture
def beginner(tmp_path, monkeypatch):
    """Two holdings and no rule yet, on the evening of Sunday 1 March."""
    rows = sixty_sessions()
    one = Owner(tmp_path, monkeypatch, [
        stock(BANK, '示例银行', rows[BANK] + A, bought('a1', BANK, LONG, '2026-02-24', 1000, 9.90)),
        stock(MEDICINE, '示例医药', rows[MEDICINE] + A, bought('e1', MEDICINE, LONG, '2026-02-25', 800, 9.90))], '2026-03-01 20:14:05')
    yield one
    one.close()


def test_the_dialog_of_the_first_rule_is_the_example_to_the_letter(beginner):
    preview = shown(beginner, 'ready:stop_8')
    assert re.fullmatch('0:[0-9a-f]{16}', preview.pop('token'))
    assert preview == {key: value for key, value in FIRST.items() if key != 'token'}


def test_before_the_first_rule_there_is_nothing_and_no_file(beginner):
    state = same(beginner.state())
    assert set(state) == set(STATE) and (state['rule'], state['next'], state['versions'], state['requests'], state['asks']) == (None, None, [], [], [])
    assert not (beginner.portfolio / 'desk.sqlite3').exists() and beginner.asked_for == [], 'nothing is loaded either'
    with pytest.raises(service.Unknown):
        beginner.why()


def test_a_condition_that_is_true_already_and_a_stock_nobody_can_judge_are_said_in_their_row(beginner):
    beginner.stock(MEDICINE).rows[:] = []
    writes(beginner, rule(None, below(10)))
    rows = {row['ticker']: row for row in shown(beginner)['holdings']}
    assert (rows[BANK]['state'], rows[BANK]['text'], rows[BANK]['stop']) == ('condition', '按最近的收盘价，第一个晚上就会要求卖。', None)
    assert (rows[MEDICINE]['state'], rows[MEDICINE]['text'], rows[MEDICINE]['price'], rows[MEDICINE]['under']) == ('unknown', '还没有存过它的行情', None, True)


def test_during_the_session_the_price_is_the_last_one_there_is(beginner):
    rows = shown(beginner.at('2026-03-04 10:15'), 'ready:stop_8_trail_12')['holdings']
    assert [(row['price'], row['day'], row['settled']) for row in rows] == [('10.2', '2026-03-04', False)] * 2
    assert {row['stop'] for row in rows} == {'9.38'}, 'the higher one of the two lines'


def test_what_is_left_out_is_not_taken_over(beginner):
    preview = shown(beginner, 'ready:stop_8', LeftOut(tickers=(BANK,)))
    assert {row['ticker']: (row['under'], row['price']) for row in preview['holdings']} == {BANK: (False, None), MEDICINE: (True, '9.9')}
    assert preview['would_ask'] == {'sessions': 60, 'of': 1, 'asked': 0}


def test_choosing_makes_a_copy_that_outlives_the_file(beginner):
    path = writes(beginner, V1)
    preview = shown(beginner)
    state = service.choose(OWN, LeftOut(tickers=(MEDICINE,)), shown(beginner, out=LeftOut(tickers=(MEDICINE,)))['token'], beginner.clock)
    assert state['rule'] is None and state['next']['starts'] == preview['starts'], 'it begins on Monday'
    assert (state['next']['left_out'], state['holdings']) == ({'accounts': [], 'tickers': [MEDICINE]}, {'under': 1, 'left_out': 1})
    path.unlink()
    [version] = store.versions()
    assert (version.origin, version.source, len(version.source_sha256), version.rule['exits']) == ('own', OWN, 64, V1['exits'])
    state = beginner.at('2026-03-02 10:00').state()
    assert (state['rule']['sentence'], state['next']) == ('收盘价大于 10.1 时买入；收盘价小于 9.5 时卖出。', None)
    assert [row['id'] for row in check.rules()['rules']][0] == 'mine' and check.rules()['default'] == 'mine'
    # What it leaves alone can still be changed, without the file.
    token = service.preview('mine', NOTHING, beginner.clock)['token']
    assert service.choose('mine', NOTHING, token, beginner.clock)['next']['left_out'] == {'accounts': [], 'tickers': []}
    assert [(one.origin, one.source, one.name) for one in store.versions()] == [('own', OWN, '跌破就走')] * 2


def test_the_token_names_all_that_he_saw(beginner):
    path = writes(beginner, V1)
    token = shown(beginner)['token']

    def refused(rule_id=OWN, out=NOTHING):
        with pytest.raises(service.Conflict) as error:
            service.choose(rule_id, out, token, beginner.clock)
        return error.value.reason == words.CHANGED
    assert refused(out=LeftOut(accounts=(LONG,))) and refused('ready:stop_8')
    writes(beginner, {**V1, 'name': '另一个名字'})
    assert shown(beginner)['token'] == token, 'the name asks for nothing'
    writes(beginner, V2)
    assert refused(), 'its text was changed meanwhile'
    writes(beginner, V1)
    beginner.at('2026-03-02 08:59:59')
    assert shown(beginner)['token'] == token
    beginner.at('2026-03-02 09:15:01')
    assert refused(), 'a dialog left open over a quarter past nine'
    assert store.versions() == [] and path.exists()
    beginner.at('2026-03-01 20:30')
    service.choose(OWN, NOTHING, token, beginner.clock)
    assert refused(), 'a second click on the same dialog'
    with pytest.raises(service.Refused, match='一样'):
        service.choose(OWN, NOTHING, shown(beginner)['token'], beginner.clock)
    assert shown(beginner)['same'] is True and len(store.versions()) == 1
    writes(beginner, V2)
    assert codes(shown(beginner)) == [], 'the first one has not begun yet: there is nothing to say about changing it'
    assert shown(beginner)['first_evening'] == {'names': [], 'unknown': 0, 'text': '按最近的收盘价，第一个晚上还不会要求卖哪只。'}


def test_while_the_next_version_waits_the_one_before_is_in_force(owner):
    live(owner, '2026-03-13')
    owner.chooses(V2, '2026-03-13 21:02:40')
    at = lambda moment: [version and version['id'] for version in (lambda state: (state['rule'], state['next']))(owner.at(moment).state())]      # noqa: E731
    assert at('2026-03-13 21:03') == at('2026-03-13 21:45') == at('2026-03-15 12:00') == [1, 2]
    assert at('2026-03-16 09:20') == [2, None]
    assert [(version['id'], version['stopped']) for version in owner.state()['versions']] == [(2, False), (1, False)]


# -- the warnings ----------------------------------------------------------------------------------------

def test_leaving_a_stock_out_while_its_sale_is_asked_for(owner):
    live(owner, '2026-03-13')
    preview = shown(owner, 'mine', LeftOut(tickers=(BANK,)))
    assert (preview['same'], preview['old']['id'], codes(preview)) == (False, 1, ['out']), 'the rule stays, so nothing is said of changing it'
    assert preview['warnings'][0]['text'] == '示例银行 正要求卖；不归规则管以后不再提醒，记录还在。'
    assert preview['first_evening'] is None, 'no rule changes'
    assert shown(owner, 'mine')['same'] is True and codes(shown(owner, 'mine')) == []
    owner.stock(BANK).more['problem'] = check.Problem('no_bar', {'day': '2026-03-10'})
    owner.books(BANK)
    [bank] = [row for row in shown(owner, 'mine')['holdings'] if row['ticker'] == BANK]
    assert (bank['price'], bank['state'], bank['text']) == (None, 'unknown', '2026-03-10 没有日线，那天的买卖没法核对')
    assert codes(shown(owner, 'mine', LeftOut(tickers=(BANK,)))) == ['out'], 'the request is still shown, so it is still said'
    writes(owner, V2)
    [asks] = [item['text'] for item in shown(owner)['warnings'] if item['code'] == 'asks']
    assert '示例银行' in asks and '示例能源' in asks


def test_a_stop_while_a_sale_is_asked_for_is_remembered_for_thirty_days(owner):
    live(owner, '2026-03-13')
    token = shown(owner, 'mine')['token']
    state = service.stop(token, owner.at('2026-03-13 21:00').clock)
    assert (state['rule'], state['next'], state['requests'], state['versions'][0]) == (None, None, [], {
        'id': 2, 'name': '跌破就走', 'sentence': STATE['rule']['sentence'], 'starts': {'a_share': '2026-03-16', 'hk': '2026-03-16', 'us': '2026-03-13'},
        'confirmed_at': '2026-03-13T21:00:00+08:00', 'stopped': True})
    assert state['spans'] == [{'from': '2026-03-02', 'until': '2026-03-13'}]
    for again in (token, '1', '2'):
        with pytest.raises(service.Conflict):
            service.stop(again, owner.clock)
    preview = shown(owner.at('2026-03-18 20:00'), 'mine')
    assert (preview['first'], preview['old'], preview['same'], codes(preview)) == (True, None, False, ['restart'])
    assert preview['warnings'][0]['text'] == '停用时要求卖的 示例能源、示例银行 不再提醒，记录还在；新的从接手价重新算。'
    assert (shown(owner, 'ready:stop_8')['warnings'], shown(owner, 'ready:stop_8')['first']) == (preview['warnings'], True), 'also of another rule'
    assert {row['price'] for row in preview['holdings']} == {'9.1'}, 'taken over anew'
    [before] = shown(owner.at('2026-04-20 20:00'), 'mine')['warnings']
    assert (before['code'], before['text']) == ('before', '以前那段的记录还在，新的从接手价重新算。'), 'not that former trades do not count'


def test_a_wider_rule_a_rule_without_and_one_that_changes_often(owner):
    owner.chooses(rule(stop_pct=8, trailing_pct=12), '2026-03-01 20:00')
    owner.chooses(rule(stop_pct=7, trailing_pct=12), '2026-03-04 20:00')
    owner.chooses(rule(stop_pct=8, trailing_pct=12), '2026-03-05 20:00')
    owner.at('2026-03-05 21:00')
    writes(owner, rule(stop_pct=12))
    told = {item['text'] for item in shown(owner)['warnings'] if item['code'] in ('wider', 'again')}
    assert told == {'止损从 8% 放宽到 12%：只影响尚未触发的持仓。', '新规则不看从最高价回落多少（现在是 12%）。', '30 天里已经换过 2 次，每条都用得不久。'}
    writes(owner, rule(trailing_pct=15))
    assert {item['text'] for item in shown(owner)['warnings'] if item['code'] == 'wider'} == {
        '新规则没有止损（现在是 8%）。', '回落从 12% 放宽到 15%：只影响尚未触发的持仓。'}
    writes(owner, rule(stop_pct=5, trailing_pct=10))
    assert 'wider' not in codes(shown(owner))


def test_the_three_kinds_of_few(owner, monkeypatch):
    live(owner, '2026-03-13')
    writes(owner, V2)

    def few(*found):
        monkeypatch.setattr(service.cases, 'of', lambda stocks: list(found))
        return [item['text'] for item in shown(owner)['warnings'] if item['code'] == 'few']
    one = lambda number, money, version=1: cases.Case(True, ('sale', number), f'2026-03-{number + 1:02}', money and Decimal(money), money is None, 'CNY', version)      # noqa: E731
    assert few() == ['现在这条规则才用了 10 个交易日，还没有照它卖过，看不出好坏。']
    assert few(one(1, None), one(2, None)) == ['照现在这条规则卖过 2 次，都还不到 20 个交易日，看不出好坏。']
    assert few(one(1, None), one(2, '5')) == ['照现在这条规则卖过、有结果的才 1 次，看不出好坏。']
    assert few(*(one(number, '5', version=7) for number in range(12))) == ['现在这条规则才用了 10 个交易日，还没有照它卖过，看不出好坏。'], 'of the present version'
    assert few(*(one(number, '5') for number in range(10))) == []


def test_without_a_rate_the_sum_of_what_he_is_short_of_is_left_out(owner):
    live(owner, '2026-03-13')
    writes(owner, V2)
    owner.source.rates.clear()
    found = [cases.Case(False, ('late', 1), '2026-03-09', Decimal(-10), False, 'USD', 1)]
    owner.monkeypatch.setattr(service.cases, 'of', lambda stocks: found)
    assert [item['text'] for item in shown(owner)['warnings'] if item['code'] == 'discipline'] == ['已经有结果的里面，1 次没按规则，少拿了；这说的不是规则好坏。']


def test_the_dialog_always_says_what_the_first_evening_would_ask_for(owner):
    """Also of the shares that go on from before: 1,000 of the bank were taken over at 9.9 and stand at 9.1, 8.1% below."""
    owner.chooses(rule(stop_pct=30), '2026-03-01 20:00')
    owner.corrects(BANK, bought('a1', BANK, LONG, '2026-02-27', 1000, 9.90))
    owner.lives_until('2026-03-13')
    owner.at('2026-03-13 21:00')
    writes(owner, rule(stop_pct=20))
    assert shown(owner)['first_evening'] == {'names': [], 'unknown': 0, 'text': '按最近的收盘价，第一个晚上还不会要求卖哪只。'}
    writes(owner, rule(stop_pct=8))
    tight = shown(owner)
    assert tight['first_evening'] == {'names': ['示例银行'], 'unknown': 0, 'text': '按最近的收盘价，第一个晚上会要求卖 1 只：示例银行。'}
    [bank] = [row for row in tight['holdings'] if row['ticker'] == BANK]
    assert (bank['price'], bank['state'], bank['text']) == (None, 'condition', '按最近的收盘价，第一个晚上就会要求卖。')
    assert tight['rule']['levels'] == ['stop'], 'what goes on counting from before is told of these alone'
    assert shown(owner, OWN, LeftOut(tickers=(BANK,)))['first_evening']['names'] == []


def test_the_list_is_called_after_the_rule_in_force_and_not_after_the_one_that_waits(owner):
    """The figures below it are still those of the old one."""
    def called():
        [mine] = [row for row in check.rules()['rules'] if row['kind'] == 'mine']
        return mine['name'], mine['sentence']
    owner.chooses(rule(stop_pct=8), '2026-03-01 20:00', name='亏 8% 就走')
    assert called() == ('亏 8% 就走', '亏 8% 止损。'), 'the first one waits: there is no other'
    owner.lives_until('2026-03-04')
    owner.at('2026-03-04 21:00')
    writes(owner, {**rule(stop_pct=10), 'name': '亏 8% 就走'})
    service.choose(OWN, NOTHING, shown(owner)['token'], owner.clock)
    assert called() == ('亏 8% 就走', '亏 8% 止损。')
    owner.at('2026-03-05 10:00')
    assert called() == ('亏 10% 就走', '亏 10% 止损。')


def test_a_copy_of_a_ready_made_rule_is_called_by_its_new_number(beginner):
    folder = beginner.tmp / 'strategies'
    writes(beginner, {**rule(stop_pct=5), 'name': '亏 8% 就走'})
    assert folder.exists() and shown(beginner)['rule']['name'] == '亏 5% 就走'
    state = same(service.choose(OWN, NOTHING, shown(beginner)['token'], beginner.clock))
    assert state['next']['name'] == '亏 5% 就走' and [row['name'] for row in check.rules()['rules'] if row['kind'] in ('mine', 'own')] == ['亏 5% 就走'] * 2


# -- answers ---------------------------------------------------------------------------------------------

def test_an_answer_is_about_what_is_shown_now(owner):
    live(owner, '2026-03-13')
    request, news = owner.state()['requests'][0]['id'], owner.state()['news'][0]['id']
    assert [one['code'] for one in owner.answers(request, 'news')] == ['fear', 'news'], 'the last one counts, all are shown'
    assert owner.answers(news, 'forgot', '2026-03-14 09:00') == [{'code': 'forgot', 'label': '忘了看规则', 'on': '2026-03-14'}]
    kept = store.answers()[request][-1]
    assert kept.about == {'ticker': BANK, 'account': LONG, 'day': '2026-03-06', 'shares': '600', 'to': '2026-03-13', 'close': '9.1'}
    for subject, code, error in ((news, 'hard', service.Refused), (request, 'x', service.Refused), ('ask:0000000000000000', 'fear', service.Unknown),
                                 ('stock:1', None, service.Unknown), ('nonsense', 'fear', service.Unknown)):
        with pytest.raises(error):
            owner.answers(subject, code)
    old = look.subject('sale', 's4')
    assert owner.answers(old, 'fear')[0]['label'] == '怕赚的又没了', 'also about a row of the report that no evening shows any more'


# -- the report --------------------------------------------------------------------------------------------

def report(owner, **question):
    return same(check.check('mine', **question))


def test_the_report_of_my_rule_holds_what_the_evening_and_the_reasons_say(owner):
    live(owner, '2026-03-25')
    answer, state, why = report(owner), owner.state(), owner.why()
    assert answer['total']['departed_cny'] == '-484.48', 'the owner of the design on 25 March'
    assert answer['rule'] == {'id': 'mine', 'kind': 'mine', 'name': '跌破就走', 'sentence': CHANGE['rule']['sentence'], 'saved_at': '2026-03-02', 'judges_entry': True,
                              'entry_reason': None, 'until': None, 'spans': [{'from': '2026-03-02', 'until': None}]}
    assert answer['counts']['before_rule'] == 0
    ids = {row['id']: row for row in (*answer['rows'], *answer['bought'])}
    assert set(why) <= set(ids)
    for request in state['requests'] + state['quiet']:
        own = [ids[name] for name, told in why.items() if told['subject'] == request['id'] and name in ids and 'status' in ids[name] and ids[name]['status'] in ('missed', 'due')]
        assert sum(Decimal(row['shares']['actual']) for row in own) == Decimal(request['shares']) and {row['rule']['decided'] for row in own} == {request['decided']}
    said = [*state['requests'], *(item for item in state['news'] if item['asks_sale'])]
    assert set(state['asks']) == {item['name'] for item in said}
    taken = next(row for row in answer['rows'] if row['id'] == f'{BANK}|a1|1')
    assert taken['buy'] == {'event_id': 'a1', 'day': '2026-02-27', 'quantity': '1000', 'price': None, 'taken': {'day': '2026-02-27', 'price': '9.9'}}
    assert report(owner, account=STUDY)['total']['departed_cny'] is not None and report(owner, range_key='1y')['rows'] == answer['rows']


def test_before_the_first_close_the_report_says_what_is_waited_for(beginner):
    service.choose('ready:stop_8', NOTHING, shown(beginner, 'ready:stop_8')['token'], beginner.clock)
    early = report(beginner)
    assert (early['stocks'], early['not_judged'], early['waiting']) == ([], [], {'stocks': 2, 'starts': {'a_share': '2026-03-02'}})
    assert early['rule']['spans'] == [{'from': '2026-03-02', 'until': None}]
    beginner.lives_until('2026-03-02')
    later = report(beginner)
    assert len(later['stocks']) == 2 and later['waiting'] == {'stocks': 0, 'starts': {}}
    assert 'waiting' not in same(check.check('ready:stop_8')), 'only his standing rule begins some day'


def test_the_second_look_comes_from_memory(owner):
    live(owner, '2026-03-25')
    owner.state()
    owner.asked_for.clear()
    owner.state(), owner.why(), report(owner), report(owner, account=LONG)
    assert owner.asked_for == []


def test_the_page_and_the_state_name_the_same_first_day_with_stocks_of_two_markets(tmp_path, monkeypatch):
    """Chosen on a Wednesday evening it counts from that night in New York, and from Thursday in Shanghai."""
    owner = Owner(tmp_path, monkeypatch, [stock(BANK, '示例银行', LOW, bought('a', BANK, LONG, '2026-03-03', 1000, 10.10)),
                                          stock('NASDAQ:DEMOA', '示例美股', LOW, bought('b', 'NASDAQ:DEMOA', LONG, '2026-03-03', 10, 10.10))])
    owner.chooses(rule(stop_pct=30), '2026-03-04 20:00')
    owner.lives_until('2026-03-13')
    assert owner.state()['spans'] == report(owner)['rule']['spans'] == [{'from': '2026-03-04', 'until': None}]


def test_an_owner_who_stopped_and_began_again(tmp_path, monkeypatch):
    """The design's L18: the old request stands in the report, the second stretch counts from the close before it, and no id is there twice."""
    owner = Owner(tmp_path, monkeypatch, [stock(BANK, '示例银行', LOW, bought('a', BANK, LONG, '2026-03-03', 1000, 10.10))])
    owner.chooses(rule(stop_pct=8), '2026-03-01 20:00')
    owner.lives_until('2026-03-10')
    owner.chooses(None, '2026-03-10 20:00')
    owner.lives_until('2026-03-11')
    owner.chooses(rule(stop_pct=8), '2026-03-11 20:00')
    owner.lives_until('2026-03-13')
    state, answer = owner.state(), report(owner)
    assert state['requests'] == [] and state['holdings']['under'] == 1
    [first] = [row for row in answer['rows'] if row['rule']['decided']]
    assert (first['id'], first['status'], first['rule']['decided'], first['rule']['level'], first['difference']) == (f'{BANK}|a|1', 'missed', '2026-03-09', '9.29', '-189.90')
    assert answer['rule']['until'] is None and answer['rule']['spans'] == state['spans'] == [{'from': '2026-03-02', 'until': '2026-03-10'}, {'from': '2026-03-12', 'until': None}]
    assert first['ended'] is not None, 'it stands among the rows with its days, and not with what the rule asks for now'
    owner.at('2026-04-08 20:00')
    owner.stock(BANK).rows[:] = PRE + A + flat(('2026-03-16', '2026-03-17', '2026-03-18', '2026-03-19'), (8.1, 8.0, 7.9, 7.8))
    check.forget()
    rows = report(owner)['rows']
    ids = [row['id'] for row in rows]
    assert ids == [f'{BANK}|a|1', f'{BANK}|a|1|2026-03-12'] and set(owner.why()) == set(ids)
    assert [row['ended'] for row in rows] == [{'day': '2026-03-10', 'close': '9.1', 'from': '2026-03-02', 'until': '2026-03-10', 'stopped': True}, None], 'the first is valued where the rule ended, not at the last close'
    assert rows[0]['actual']['price'] == '9.1' and rows[1]['actual']['price'] == '7.8'
    owner.chooses(None, '2026-04-08 21:00')
    listed = check.rules()
    assert listed['rules'][0]['until'] == '2026-04-08' and listed['default'] != 'mine'
    owner.close()


# -- before a purchase, the proposal, the routes ----------------------------------------------------------

def books(owner, *events):
    from core.ledger import Ledger
    ledger = Ledger(owner.portfolio / 'ledger.sqlite3')
    return ledger.propose([opening(STUDY, cash={'CNY': '900000'}, date='2026-02-20'),
                           *({'kind': 'buy', 'account': STUDY, 'currency': 'CNY', 'fee': '5', **event} for event in events)])['id']


def test_a_booking_without_a_purchase_or_without_a_rule_has_no_line(owner):
    empty = {'lines': [], 'more': 0, 'missing': [], 'update': None}
    number = books(owner, {'date': '2026-03-13', 'ticker': POWER, 'quantity': '500', 'price': '9.10'})
    assert service.purchase(number, owner.clock) == empty
    owner.chooses(V1, '2026-03-01 20:14:05')
    owner.at('2026-03-13 11:00')
    assert service.purchase(books(owner), owner.clock) == empty
    with pytest.raises(service.Unknown):
        service.purchase('x', owner.clock)


def lines(owner, *events):
    """What is said of purchases {date, ticker, price, …} of 100 shares."""
    return service.purchase(books(owner, *({'quantity': '100', **event} for event in events)), owner.clock)


def says(owner, ticker, day, price, name='示例能源', **event):
    found = lines(owner, {'ticker': ticker, 'date': day, 'price': price, 'name': name, **event})
    assert found['missing'] == [] and found['more'] == 0
    return [(one['code'], one['to'], one['text']) for one in found['lines']]


def test_the_line_before_a_purchase_is_that_of_the_example(owner):
    owner.chooses(V1, '2026-03-01 20:14:05')
    owner.corrects(POWER)                        # it is not booked yet, and he never had this stock
    owner.stocks.append(stock('SHA:609990', 'SHA:609990', LOW))
    owner.at('2026-03-13 11:00')
    assert same(lines(owner, {'ticker': POWER, 'date': '2026-03-13', 'price': '9.10', 'quantity': '500', 'name': '示例能源'})) == EXAMPLES['GET /api/my-rule/purchase']
    assert says(owner, POWER, '2026-02-27', '9.90') == [], 'before the rule'
    [(_, _, text)] = says(owner, 'SHA:609990', '2026-03-13', '9.10', 'SHA:609990')
    assert text.startswith('按你的规则，现在不会买609990：'), 'a stock without a name is its number'


def test_what_the_rule_says_to_a_purchase(owner):
    owner.chooses(V1, '2026-03-01 20:14:05')
    owner.at('2026-03-06 11:00')
    assert says(owner, FOOD, '2026-03-06', '9.80', '示例食品') == [], 'the buy condition was true two closes ago: he only follows it in two steps'
    owner.at('2026-03-13 11:00')
    assert says(owner, BANK, '2026-03-13', '9.10', '示例银行', account=STUDY)[0][0] == 'no_signal', 'the request is in the other account'
    owner.at('2026-03-24 11:00')
    owner.corrects(ELECTRON, *owner.stock(ELECTRON).trades[::2])
    assert says(owner, ELECTRON, '2026-03-24', '11.00', '示例电子') == [('late', '2026-03-23', '规则 3 月 18 日就买了示例电子，现在买已经晚了 4 个交易日。')]


def test_a_purchase_while_the_rule_still_holds_some(tmp_path, monkeypatch):
    rows = PRE + flat([day for day, *_ in A[:7]], (10.2, 10.2, 10.3, 10.3, 10.4, 10.3, 10.3))
    owner = Owner(tmp_path, monkeypatch, [stock(BANK, '示例银行', rows, bought('a', BANK, STUDY, '2026-03-03', 1000, 10.20))])
    owner.chooses(V1, '2026-03-01 20:00')
    owner.at('2026-03-11 11:00')
    assert says(owner, BANK, '2026-03-11', '10.30', '示例银行') == [('adding', '2026-03-10', '按你的规则，现在不会再买示例银行：规则手里还有货。')]
    owner.close()


def test_a_purchase_while_its_sale_is_asked_for(tmp_path, monkeypatch):
    owner = Owner(tmp_path, monkeypatch, [stock(BANK, '示例银行', LOW, bought('a', BANK, STUDY, '2026-03-04', 1000, 10.20))])
    owner.chooses(rule(None, below(9.5)), '2026-03-01 20:00')
    owner.at('2026-03-13 11:00')
    assert says(owner, BANK, '2026-03-13', '9.10', '示例银行') == [('asks_sale', '2026-03-12', '你的规则正要求卖示例银行，从 3 月 6 日收盘起。')]
    owner.books(BANK, sold('s', BANK, STUDY, '2026-03-09', 1000, 9.35))
    assert says(owner, BANK, '2026-03-13', '9.10', '示例银行') == [
        ('exit_true', '2026-03-12', '示例银行到 3 月 12 日收盘已经满足卖出条件（收盘价小于 9.5）。现在买进来，规则下一个收盘就可能要求卖。')]
    owner.chooses({**rule(above(8.0), below(9.5)), 'cooldown_days': 10}, '2026-03-02 08:00')
    assert says(owner.at('2026-03-13 11:00'), BANK, '2026-03-13', '9.10', '示例银行') == [
        ('cooldown', '2026-03-12', '按你的规则，现在不会买示例银行：规则 3 月 9 日刚卖出，要隔 10 个交易日。')]
    owner.close()


def test_a_purchase_of_a_day_whose_close_is_known_has_the_verdict_of_the_report(owner):
    owner.chooses(V1, '2026-03-01 20:14:05')
    owner.corrects(POWER)
    owner.at('2026-03-16 20:00')
    assert says(owner, POWER, '2026-03-13', '9.10') == [('no_signal', '2026-03-16', '你的规则没有要求买示例能源：那几天买入条件都不成立。')]
    assert says(owner, POWER, '2026-03-04', '10.20') == [], 'the rule asked for it'


def test_at_most_three_lines_and_what_has_no_prices(owner):
    owner.chooses(V1, '2026-03-01 20:14:05', out=(MEDICINE,))
    owner.corrects(POWER)
    owner.stocks.append(stock('SHA:609990', '示例地产', []))
    owner.at('2026-03-13 11:00')
    of = lambda ticker, day='2026-03-13', price='9.10': {'ticker': ticker, 'date': day, 'price': price}      # noqa: E731
    found = lines(owner, *(of(POWER) for _ in range(5)), of(MEDICINE), of('SHA:609990'))
    assert (len(found['lines']), found['more'], found['missing']) == (3, 2, ['SHA:609990'])
    assert found['update']['tickers'] == ['SHA:609990'] and found['update']['start'] <= '2026-02-20'


def test_a_draft_of_the_assistant_becomes_the_rule_with_one_click(beginner):
    from core.my_rule import proposal
    draft = proposals.propose('my_rule', {'name': '亏 8% 就卖', 'rule': {'version': 2, 'entry': {'rule': 'always'}, 'stop_pct': 8}}, 'agent:chat')
    assert draft['summary'] == '以后就按这条规则：亏 8% 止损。从下一个交易日起，拿着的 2 只从接手价算起。按最近的收盘价，第一个晚上还不会要求卖哪只。'
    assert store.versions() == [] and proposal.validate(draft['payload']) == draft['payload'], 'nothing is written, and its own output is taken again'
    beginner.at('2026-03-02 12:00')
    assert proposals.confirm(draft['id'])['result'] == {'version_id': 1}
    [version] = store.versions()
    assert (version.origin, version.source, version.name, version.starts['a_share']) == ('assistant', None, '亏 8% 就卖', '2026-03-03'), 'from the click on'
    again = proposals.propose('my_rule', {'rule': {'version': 2, 'entry': {'rule': 'always'}, 'stop_pct': 8}}, 'agent:chat')
    assert again['payload']['name'] == '助手起草的规则' and again['summary'].startswith('换成这条规则：亏 8% 止损。从下一个交易日起；')
    with pytest.raises(proposals.ProposalError, match='一样'):
        proposals.confirm(again['id'])
    for wrong in ({}, {'rule': 'x'}, {'rule': {'version': 2, 'entry': {'rule': 'always'}, 'exits': []}}, {'name': 'x' * 61, 'rule': draft['payload']['rule']},
                  {'name': 5, 'rule': draft['payload']['rule']}):
        with pytest.raises(proposals.ProposalError):
            proposals.propose('my_rule', wrong, 'agent:chat')


def test_a_draft_beside_open_requests_says_that_they_stay(owner):
    live(owner, '2026-03-13')
    draft = proposals.propose('my_rule', {'name': 'x', 'rule': V2}, 'agent:chat')
    assert '示例能源、示例银行 已经要求卖，换了规则也还在。' in draft['summary'] and '第一个晚上不会多要求卖哪只' in draft['summary'] and len(draft['summary']) <= 500


@pytest.fixture
def client(owner):
    from fastapi.testclient import TestClient
    from backend.main import app
    return TestClient(app, base_url='http://localhost', raise_server_exceptions=False)


def test_the_routes(client, owner):
    assert client.get('/api/my-rule').json()['rule'] is None and client.get('/api/my-rule/why').status_code == 404
    writes(owner, V1)
    asked_ = {'rule': OWN, 'out_tickers': f' {FOOD.lower()} ,', 'out_accounts': ''}
    preview = client.get('/api/my-rule/preview', params=asked_).json()
    body = {'rule': OWN, 'left_out': {'accounts': [], 'tickers': [FOOD]}, 'token': preview['token']}
    wrong = client.post('/api/my-rule', json={**body, 'token': '0:0'})
    assert (wrong.status_code, wrong.json()['detail']) == (409, words.CHANGED)
    chosen = client.post('/api/my-rule', json=body)
    assert chosen.status_code == 201 and set(chosen.json()) == set(STATE) and chosen.json()['next']['left_out'] == {'accounts': [], 'tickers': [FOOD]}
    assert client.post('/api/my-rule', json={**body, 'token': client.get('/api/my-rule/preview', params=asked_).json()['token']}).status_code == 422
    for rule_id, status in (('custom:gone', 404), ('template:hold', 422), ('ready:stop_8', 200)):
        assert client.get('/api/my-rule/preview', params={'rule': rule_id}).status_code == status
    owner.lives_until('2026-03-10')
    [request] = [one for one in client.get('/api/my-rule').json()['requests'] if one['name'] == '示例电子']
    assert client.post('/api/my-rule/answers', json={'subject': request['id'], 'code': 'hard'}).json() == {'answers': [{'code': 'hard', 'label': '下不了手', 'on': '2026-03-10'}]}
    assert client.post('/api/my-rule/answers', json={'subject': request['id'], 'code': None}).json() == {'answers': []}
    assert client.post('/api/my-rule/answers', json={'subject': request['id'], 'code': 'forgotten'}).status_code == 422
    assert client.post('/api/my-rule/answers', json={'subject': 'ask:0', 'code': 'hard'}).status_code == 404
    assert client.get('/api/my-rule/purchase', params={'proposal': 'x'}).status_code == 404
    assert client.post('/api/my-rule/stop', json={'token': '9:0'}).status_code == 409 and client.post('/api/my-rule/stop', json={'token': '1'}).json()['rule'] is None


def test_the_routes_that_look_back(client, owner):
    assert client.get('/api/my-rule/reflection').status_code == client.get('/api/my-rule/compare?rule=ready:stop_8').status_code == 404
    live(owner, '2026-03-25')
    told = client.get('/api/my-rule/reflection').json()
    assert told == EXAMPLES['GET /api/my-rule/reflection'] and set(client.get('/api/my-rule/compare?rule=ready:stop_8').json()) == set(EXAMPLES['GET /api/my-rule/compare'])
    assert set(client.get('/api/my-rule/earlier?rule=ready:stop_8').json()) == set(EXAMPLES['GET /api/my-rule/earlier'])
    one = client.get('/api/my-rule/reflection', params={'account': STUDY, 'range': '3m', 'skip': f'{ELECTRON.lower()},'}).json()
    assert {case['account'] for case in one['cases']} == {STUDY} and ELECTRON not in {case['ticker'] for case in one['cases']}
    for path, status in (('/reflection?account=x', 404), ('/reflection?range=x', 422), ('/compare?rule=mine', 422), ('/compare?rule=custom:gone', 404), ('/compare?rule=template:hold', 422),
                         ('/earlier?rule=custom:gone', 404), ('/compare', 422)):
        assert client.get('/api/my-rule' + path).status_code == status, path


def test_records_that_cannot_be_read_are_said_with_their_reason(client, owner):
    owner.chooses(V1, '2026-03-01 20:14:05')

    def unreadable(today, directory=None):
        raise service.trade_review.ReviewUnavailable('账本正在写入')
    owner.monkeypatch.setattr(service.trade_review, 'load_records', unreadable)
    for path in ('', '/preview?rule=ready:stop_8', '/why', '/reflection', '/compare?rule=ready:stop_8', '/earlier?rule=ready:stop_8'):
        answer = client.get('/api/my-rule' + path)
        assert (answer.status_code, answer.json()['detail']) == (503, '账本正在写入')


HAN = re.compile('[\u3400-\u9fff]')


def test_an_english_page_gets_english_and_only_what_people_wrote_stays(client, owner):
    live(owner, '2026-03-13')
    writes(owner, V2)
    written = {'示例能源', '示例银行', '示例电子', '示例食品', '示例医药', LONG, STUDY, '跌破就走'}

    def left(value):
        if isinstance(value, str):
            for name in written:
                value = value.replace(name, '')
            return [value] if HAN.search(value) else []
        if isinstance(value, dict):                      # the Chinese of a reason stands beside its English
            value = [item for key, item in value.items() if not key.endswith('_original')]
        return [text for item in (value if isinstance(value, list) else ()) for text in left(item)]
    english_page = {'X-Tracker-Language': 'en'}
    for path in ('', '/why', '/preview?rule=' + OWN, '/preview?rule=ready:below_low_10', '/reflection', '/compare?rule=ready:stop_8', '/earlier?rule=ready:stop_8'):
        said = client.get('/api/my-rule' + path, headers=english_page).json()
        assert left(said) == [] and not re.search('[{}|]', ' '.join(item['text'] for item in said.get('warnings', []))), path
    owner.stock(BANK).more['problem'] = check.Problem('no_bar', {'day': '2026-03-10'})
    owner.books(BANK)
    owner.run('2026-03-16')
    state = client.get('/api/my-rule', headers=english_page).json()
    kept = next(one for one in state['requests'] if one['name'] == '示例银行')
    assert kept['problem'] and left(state) == [], 'a request that is told from what was stored has its English too'


# -- on a real ledger and stored bars: nothing is stood in ------------------------------------------------

STORED = 'SHA:600000'


@pytest.fixture
def real(tmp_path, monkeypatch):
    """An owner with 1,000 shares from the opening of his ledger and 200 bought in March; no prices are stored yet, and there is no network."""
    import socket
    from core.market.runtime import set_market_runtime
    from tests.fakes import FakeClock, ScriptedSource, build_ledger, fake_runtime, position, trade
    for name in ('portfolio', 'backtest', 'strategies'):
        monkeypatch.setenv({'portfolio': 'PORTFOLIO_DIR', 'backtest': 'TRACKER_BACKTEST_DIR', 'strategies': 'TRACKER_STRATEGY_DIR'}[name], str(tmp_path / name))
    for name in ('TRACKER_DEMO_MODE', 'TRACKER_QUOTE_SOURCE'):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.chdir(tmp_path)
    (tmp_path / 'portfolio').mkdir()

    def no_network(*args, **kwargs):
        raise AssertionError('my rule goes to the network')
    for name in ('connect', 'connect_ex'):
        monkeypatch.setattr(socket.socket, name, no_network)
    monkeypatch.setattr(socket, 'getaddrinfo', no_network)
    build_ledger(tmp_path / 'portfolio', [
        opening(LONG, cash={'CNY': '100000'}, positions=[position(STORED, '1000', '9.0', '浦发银行')], date='2026-02-20', contributed_cny='100000'),
        trade('buy', STORED, '200', '10.1', fee='5', account=LONG, date='2026-03-03')])
    clock = FakeClock('2026-03-01 20:00')
    runtime = fake_runtime(clock, ScriptedSource())
    set_market_runtime(runtime)
    check.forget()
    runtime.tmp, runtime.at = tmp_path, clock.set
    yield runtime
    check.forget()
    set_market_runtime(None)


def files(folder):
    return {path: path.read_bytes() for path in folder.rglob('*') if path.is_file()}


def test_from_a_real_ledger_and_stored_bars(real):
    from tests.test_rule_check_api import keep
    clock = real.clock
    service.choose('ready:stop_8', NOTHING, service.preview('ready:stop_8', NOTHING, clock)['token'], clock)
    real.at('2026-03-09 17:30')
    state = same(service.state(clock))
    assert state['holdings'] == {'under': 1, 'left_out': 0} and state['requests'] == []
    assert [(one['ticker'], one['reason'], one['last_day'], one['new']) for one in state['unwatched']] == [(STORED, '还没有存过它的行情', None, True)]
    assert state['update'] == {'tickers': [STORED], 'start': state['update']['start']} and state['update']['start'] < '2026-02-20'
    booking = books_buy(real, '2026-03-10', '9.0')
    asked_ = service.purchase(booking, clock)
    assert (asked_['lines'], asked_['missing'], asked_['update']['tickers']) == ([], [STORED], [STORED]) and asked_['update']['start'] == state['update']['start']
    days = [row for row in LOW if row[0] <= '2026-03-09']
    keep(STORED, days, begin=state['update']['start'], at='2026-03-09T17:00:00+08:00')
    before = files(real.tmp)
    state = same(service.state(clock))
    # The 1,000 count from the close of 27 February, 9.9 (line 9.10); the 200 from what he paid, 10.1 (line 9.29), which was reached on 9 March.
    [request] = state['requests']
    assert (request['shares'], request['decided'], request['price'], request['name']) == ('200', '2026-03-09', '9.29', '浦发银行')
    assert (state['unwatched'], state['update'], state['closes']) == ([], None, [{'market': 'a_share', 'to': '2026-03-09', 'expected': '2026-03-09'}])
    service.why(None, clock), service.preview('mine', NOTHING, clock), service.purchase(booking, clock)
    assert files(real.tmp) == before, 'a reading leaves every file as it was'
    real.at('2026-03-10 17:30')
    assert service.state(clock)['update'] == {'tickers': [STORED], 'start': None}, 'the last close is missing'


def test_a_halt_is_told_from_a_close_that_may_be_late(real):
    """The newest session without a bar may only be late; one before it is a halt once the source was asked a day after its close."""
    from tests.test_rule_check_api import keep
    clock, rows = real.clock, [row for row in LOW if row[0] <= '2026-03-06']
    writes(real, rule(None, below(9.5)))
    service.choose(OWN, NOTHING, service.preview(OWN, NOTHING, clock)['token'], clock)
    told = {}
    for day in ('2026-03-09', '2026-03-10', '2026-03-11'):
        keep(STORED, rows, begin='2026-01-05', end=day, at=f'{day}T17:00:00+08:00')
        real.at(f'{day} 17:30')
        check.forget()
        state = same(service.state(clock))
        told[day] = (state['requests'][0]['wait'], state['requests'][0]['due_on'], [note['text'] for note in state['notes']], state['update'] is not None)
    halted = ('halt', None, ['浦发银行 3 月 9 日没有成交价，可能停牌，有了再看。'], True)
    assert told == {'2026-03-09': ('missing', '2026-03-09', [], True), '2026-03-10': halted, '2026-03-11': halted}


def books_buy(real, day, price):
    from core.ledger import Ledger
    from tests.fakes import trade
    return Ledger(real.tmp / 'portfolio' / 'ledger.sqlite3').propose([trade('buy', STORED, '100', price, fee='5', account=LONG, date=day)])['id']


# -- the demos -------------------------------------------------------------------------------------------

from tests.test_rule_check_api import desk, made, shown as demo      # noqa: E402,F401  (fixtures: what ``make demo`` and ``make tour`` write)


def test_the_demos_answer(demo):
    """With a rule since six weeks ago, unless the demo has one of its own: every reading is 200, and nothing is written or fetched."""
    from datetime import timedelta
    from core.my_rule import starts
    from core.market.runtime import get_market_runtime
    clock = get_market_runtime().clock
    if not store.versions():
        assert demo.get('/api/my-rule').json()['rule'] is None
        began = clock.now() - timedelta(days=42)
        [spec] = [spec for key, _, spec in check.words.ready_rules() if key == 'below_sma_20']
        store.add_version(confirmed_at=began, starts=starts.starts_at(began, clock), origin='ready', name='跌破 20 日均线就走', rule=spec, source='ready:below_sma_20')
    before = files(demo.folder)
    answers = {path: demo.get('/api/my-rule' + path) for path in ('', '/why', '/preview?rule=mine', '/preview?rule=ready:stop_8_trail_12', '/reflection',
                                                                  '/compare?rule=ready:stop_8_trail_12', '/earlier?rule=ready:stop_8_trail_12')}
    report_ = demo.get('/api/rule-check', params={'rule': 'mine'})
    assert {path: answer.status_code for path, answer in answers.items()} == dict.fromkeys(answers, 200) and report_.status_code == 200
    state, why, report_ = answers[''].json(), answers['/why'].json(), report_.json()
    assert state['holdings']['under'] >= 1 and state['closes'] and state['update'] is None and [one for one in state['notes'] if one['code'] == 'no_price'] == []
    assert state['requests'] or state['quiet'], 'a rule that sells below its average has asked for something in six weeks'
    assert set(why) <= {row['id'] for row in (*report_['rows'], *report_['bought'])} and report_['total']['departed_cny'] is not None
    said = {one['reason'] for one in (*state['unwatched'], *report_['not_judged'])}
    assert not [reason for reason in said if '两种算法' in reason or 'Two ways' in reason or '这次没有算成' in reason or 'not been worked out' in reason]
    assert files(demo.folder) == before
