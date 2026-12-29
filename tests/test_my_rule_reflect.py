"""回看 (core/my_rule/reflect.py, review.py): what he did as the rule asked and what he did not, of the invented owner on three days, against the
rows of 按规则对账; every sentence with 9 and 10 cases, 4 and 5 days; and the rule from before a change that runs along."""
import json
from decimal import Decimal
from pathlib import Path

import pytest

from core.my_rule import look, reflect, review, service, words
from core.my_rule.cases import Case
from core.rule_check import service as check
from core.texts import english
from tests.my_rule_owner import (A, BANK, ELECTRON, FALL, FOOD, HIGH, LONG, LOW, MEDICINE, PRE, STUDY, TAIL, UP, V1, V2, Owner, above, below, bought, example, flat,
                                 rule, sold, stock)

EXAMPLES = json.loads((Path(__file__).parents[1] / 'dashboard/frontend/tests/fixtures/myRule.json').read_text('utf8'))
EXAMPLE = EXAMPLES['GET /api/my-rule/reflection']
ZERO = Decimal(0)
DEPARTED = ('missed', 'late', 'early', 'bought')


def same(answer):
    return json.loads(json.dumps(answer, ensure_ascii=False))


@pytest.fixture
def make(tmp_path, monkeypatch):
    made = []

    def owner(stocks, **more):
        made.append(Owner(tmp_path, monkeypatch, stocks, **more))
        return made[-1]
    yield owner
    for one in made:
        one.close()


@pytest.fixture
def owner(make):
    one = make(example())
    one.chooses(V1, '2026-03-01 20:14:05')
    one.chooses(V2, '2026-03-13 21:02:40')
    return one


def back(owner, day, **question):
    return same(review.reflection(owner.at(f'{day} 20:00').clock, **question))


def report(**question):
    return check.check('mine', question.get('range_key', 'all'), question.get('account'), question.get('skip', ()))


def fits(answer, page):
    """What must hold between the two answers (loop design, 8), and that every case leads to its rows, whose amounts it comes to."""
    followed, departed, parts = answer['followed'], answer['departed'], page['total']['parts']
    assert departed['cny'] == page['total']['departed_cny'] and departed['count'] == sum(parts[name]['count'] for name in DEPARTED)
    assert followed['count'] == sum(followed[name]['count'] for name in ('better', 'worse', 'open')) + followed['even']
    assert departed['count'] == sum(departed[name]['count'] for name in ('more', 'less', 'open')) + departed['even']
    if departed['cny'] is not None:
        assert sum((Decimal(departed[name]['cny']) for name in ('more', 'less', 'open')), ZERO) == Decimal(departed['cny'])
    rows = {row['id']: row for row in (*page['rows'], *page['bought'])}
    for case in answer['cases']:
        found = [rows[name] for name in case['rows']]
        assert {(row['ticker'], row['account']) for row in found} == {(case['ticker'], case['account'])}
        if not case['followed']:
            assert Decimal(case['cny']) == sum(Decimal(row['result_cny'] if 'result_cny' in row else row['difference_cny']) for row in found)
    for followed_, cell in ((True, followed), (False, departed)):
        for state in ('better', 'worse', 'more', 'less', 'open', 'even'):
            own = [case for case in answer['cases'] if case['followed'] == followed_ and case['state'] == state]
            wanted = cell.get(state)
            if wanted is not None:
                assert len(own) == (wanted if state == 'even' else wanted['count']), state
            if state != 'even' and wanted and wanted['cny'] is not None:
                assert sum((Decimal(case['cny']) for case in own), ZERO) == Decimal(wanted['cny'])


# -- the invented owner ----------------------------------------------------------------------------------

def test_the_panel_of_the_example_is_the_example_to_the_letter(make):
    from tests.test_my_rule_api import live
    one = make(example())
    live(one, '2026-03-25')
    assert same(review.reflection(one.clock)) == EXAMPLE
    fits(EXAMPLE, report())
    assert (EXAMPLE['departed']['more'], EXAMPLE['departed']['less'], EXAMPLE['departed']['open'], EXAMPLE['departed']['cny']) == (
        {'count': 1, 'cny': '679.65'}, {'count': 2, 'cny': '-999.83'}, {'count': 2, 'cny': '-164.30'}, '-484.48')


@pytest.mark.parametrize('day, followed, departed, cny', [
    ('2026-03-13', (0, 0, 2), (1, 1, 2), '165.53'), ('2026-03-25', (0, 0, 2), (1, 2, 2), '-484.48'), ('2026-04-08', (1, 1, 0), (1, 2, 2), '-1034.19')])
def test_the_owner_on_three_days(owner, day, followed, departed, cny):
    answer = back(owner, day)
    fits(answer, report())
    assert tuple(answer['followed'][name]['count'] for name in ('better', 'worse', 'open')) == followed
    assert tuple(answer['departed'][name]['count'] for name in ('more', 'less', 'open')) == departed and answer['departed']['cny'] == cny
    if day == '2026-04-08':
        assert (answer['followed']['better']['cny'], answer['followed']['worse']['cny']) == ('199.89', '-1699.13')
        assert {case['until'] for case in answer['cases'] if case['followed']} == {'2026-04-08'}


@pytest.mark.parametrize('question', [{'account': LONG}, {'account': STUDY}, {'skip': (ELECTRON, BANK)}, {'range_key': '3m'}, {'account': STUDY, 'skip': (FOOD,)}])
def test_the_same_question_as_the_page_has_the_same_rows(owner, question):
    answer, page = back(owner, '2026-04-08', **question), report(**question)
    fits(answer, page)
    assert {name for case in answer['cases'] for name in case['rows']} <= {row['id'] for row in (*page['rows'], *page['bought'])}


def test_added_up_by_hand_for_a_rule_that_was_stopped_once(make):
    """1,000 held through a request, the rule stopped, begun again and obeyed: the first stretch counts to its end, the second from its own beginning."""
    rows = PRE + A + flat([day for day, *_ in UP], [9.1, 9.8, 9.9, 9.9, 9.4, 9.3, 9.2, 9.2]) + flat(TAIL, (9.0, 8.9, 8.8, 8.8, 8.7, 8.7, 8.6, 8.6, 8.6))
    one = make([stock(BANK, '示例银行', rows, bought('a1', BANK, LONG, '2026-02-27', 1000, 9.90))])
    one.chooses(rule(None, below(9.5)), '2026-03-01 20:00')
    one.chooses(None, '2026-03-10 20:00')
    one.chooses(rule(None, below(9.5)), '2026-03-16 20:00')
    one.books(BANK, sold('s1', BANK, LONG, '2026-03-23', 1000, 9.3))
    answer = back(one, '2026-04-08')
    page = report()
    fits(answer, page)
    kinds = {(case['followed'], case['what'], case['day'], case['state']) for case in answer['cases']}
    assert (False, 'missed', '2026-03-06', 'open') in kinds, 'stopping does not wipe it out'
    assert (True, 'on_time', '2026-03-23', 'open') in kinds
    by_hand = [row for row in page['rows'] if row['counted'] and row['status'] == 'missed']
    assert len(by_hand) == 1 and answer['departed']['cny'] == by_hand[0]['difference_cny']
    # 1,000 taken over at 9.9; the rule sells at the open of 9 March (9.35), he holds to the end of the stretch (close of 10 March, 9.1).
    assert Decimal(by_hand[0]['difference_cny']) == Decimal(by_hand[0]['actual']['net']) - Decimal(by_hand[0]['rule']['net'])
    assert (by_hand[0]['ended']['day'], by_hand[0]['ended']['close']) == ('2026-03-10', '9.1')
    assert (answer['since'], answer['until'], answer['shadow']) == ('2026-03-02', None, None), 'begun again is not a change'


def test_a_sale_in_time_says_in_its_row_what_holding_on_would_have_come_to(owner):
    back(owner, '2026-04-08')
    [row] = [row for row in report()['rows'] if row['id'].startswith(f'{FOOD}|')]
    assert row['status'] == 'on_time' and row['held_on'] == {'until': '2026-04-08', 'net': row['held_on']['net'], 'difference': '-1699.13', 'difference_cny': '-1699.13'}
    assert Decimal(row['actual']['net']) - Decimal(row['held_on']['net']) == Decimal('-1699.13')
    back(owner, '2026-03-25')
    [row] = [row for row in report()['rows'] if row['id'].startswith(f'{FOOD}|')]
    assert row['held_on'] is None, 'less than twenty sessions ago'
    assert 'held_on' not in check.check('ready:stop_8')['rows'][0], 'only the standing rule is looked back on'


def test_the_part_of_a_purchase_nobody_asked_for_that_is_sold_as_asked(make):
    """500 bought on 13 March without a signal, sold on the 16th as asked: one case in each row, both leading to the purchase."""
    one = make([stock(BANK, '示例银行', LOW + flat(('2026-04-09', '2026-04-10', '2026-04-13', '2026-04-14'), [8.5] * 4), bought('a1', BANK, LONG, '2026-03-13', 500, 9.10), sold('s1', BANK, LONG, '2026-03-16', 500, 9.10))])
    one.chooses(V1, '2026-03-01 20:00')
    answer = back(one, '2026-03-25')
    fits(answer, report())
    assert [(case['followed'], case['what'], case['rows']) for case in answer['cases']] == [(True, 'on_time', [f'{BANK}|a1']), (False, 'bought', [f'{BANK}|a1'])]
    assert answer['departed']['less'] == {'count': 1, 'cny': '-12.38'}
    answer = back(one, '2026-04-14')
    [done] = [case for case in answer['cases'] if case['followed']]
    assert done['state'] == 'better' and Decimal(done['cny']) > 0, 'it fell on'


# -- before there is anything ----------------------------------------------------------------------------

def test_without_a_rule_and_before_anything_was_asked(make):
    one = make([stock(BANK, '示例银行', HIGH, bought('a1', BANK, LONG, '2026-02-27', 1000, 9.90))])
    with pytest.raises(service.Unknown):
        review.reflection(one.clock)
    one.chooses(rule(None, below(9.5)), '2026-03-01 20:00')
    answer = back(one, '2026-03-05')
    assert (answer['say'], answer['cases'], answer['shadow']) == ([{'code': 'none', 'text': '从 3 月 2 日起，规则还没有要求过你卖。'}], [], None)
    assert back(one, '2026-03-05', range_key='3m')['say'] == []
    answer = back(one, '2026-03-06')
    assert (answer['say'], answer['followed']['count'], answer['departed']['count']) == ([], 0, 0), 'it has asked, and there are three sessions to do it in'
    assert back(one, '2026-03-12')['say'][0]['code'] == 'few'
    one.stock(BANK).more['problem'] = check.Problem('no_bar', {'day': '2026-03-10'})
    one.books(BANK)
    answer = back(one, '2026-03-12')
    assert (answer['say'], answer['cases']) == ([], []) and answer['reason'], 'nobody knows whether it has asked'


def test_a_rule_that_is_stopped_keeps_its_record(owner):
    owner.chooses(None, '2026-03-25 20:30')
    answer = back(owner, '2026-04-08')
    fits(answer, report())
    assert answer['until'] == '2026-03-25' and answer['shadow'] is None and answer['departed']['count'] == 5


# -- the sentences ---------------------------------------------------------------------------------------

def done(followed, money, days=10, cny=True):
    """Cases with this money (None: open) on so many days."""
    out = []
    for number, value in enumerate(money):
        case = Case(followed, (followed, number), f'2026-03-{number % days + 1:02}', value and Decimal(value), value is None, 'CNY', 1)
        names = reflect.FOLLOWED if followed else reflect.DEPARTED
        state = 'open' if value is None else names[(Decimal(value) > 0) - (Decimal(value) < 0) + 1]
        out.append(reflect.Done(case, None if value is None or not cny else Decimal(value), state))
    return out


def said(*cases, asked=True):
    return [(item['code'], str(item['text'])) for item in reflect.say([one for group in cases for one in group], '3 月 2 日', asked)]


MIXED = ['100', '-90'] * 5


def test_every_sentence():
    few = '次数太少，看不出是规则的问题还是纪律的问题，先看下面每一次。'
    assert said(done(True, ['5'] * 9), done(False, ['-5', None])) == [('few', f'到现在有结果的 10 次：照做 9 次，没照做 1 次；还有 1 次没定。{few}')]
    assert said(done(True, ['5']), done(False, ['-5'] * 9)) == [('few', f'到现在有结果的 10 次：照做 1 次，没照做 9 次。{few}')], 'nothing is open'
    assert said(done(False, ['-5'] * 12, days=4))[0][0] == 'few', 'twelve cases on four days are four events'
    assert said(done(True, ['5'] * 10, days=5)) == [
        ('all_kept', '规则要求的，你都照做了。'),
        ('followed_more', '照做的 10 次，加起来比再拿 20 个交易日多 ¥50.00，不像是碰巧。到现在规则的卖出有用。只说明过去。')]
    assert said(done(True, ['-1500'] * 10), done(False, ['3', None])) == [
        ('departed_few', '没照做的只有 1 次有结果，说明不了什么。'),
        ('followed_less', '照做的 10 次，加起来比再拿 20 个交易日少 ¥15,000.00。这些卖出可能集中在同一段行情里，20 天的结果也看不出止损能挡住多大的损失。请先用另一段行情比较。')]
    assert said(done(True, MIXED), done(False, MIXED)) == [
        ('departed_mixed', '没照做的 10 次，加起来比照做多拿 ¥50.00。有好有坏，可能只是碰巧。'), ('followed_mixed', '照做的 10 次，卖了以后有涨有跌，看不出规则卖得好不好。')]
    assert said(done(False, ['90', '-100'] * 5))[0] == ('departed_mixed', '没照做的 10 次，加起来比照做少拿 ¥50.00。有好有坏，可能只是碰巧。')
    assert said(done(True, ['1', None]), done(False, ['-20'] * 10 + [None])) == [
        ('departed_less', '没照做的 10 次，加起来比照做少拿 ¥200.00，不像是碰巧。这是没守规则少拿的，不是规则亏的。'),
        ('followed_few', '照做的只有 1 次有结果，还不能说规则好不好。')], 'what is open is in no sum'
    assert said(done(False, ['20'] * 10))[0] == (
        'departed_more', '没照做的 10 次，加起来比照做多拿 ¥200.00。这些买卖可能集中在同一段行情里。改规则前，先用没用过的行情比较。')
    assert said(done(False, ['20'] * 10, cny=False)) == [('no_rate', '有的股票没有汇率，合计先不给出。')]
    assert said(done(False, ['20'] * 3, cny=False))[0][0] == 'few', 'the counts can be told without a rate'
    assert said() == [] and said(asked=False) == [('none', '从 3 月 2 日起，规则还没有要求过你卖。')]
    for cases in ((done(True, ['5'] * 10), done(False, ['-5'] * 10)), (done(True, MIXED), done(False, MIXED)), (done(True, ['-5'] * 10),), (done(False, ['5', None]),)):
        for item in reflect.say([one for group in cases for one in group], '1 March', True):
            text = english(item['text'])
            assert not any('　' <= letter <= '鿿' for letter in text) and '{' not in text, text


def test_a_case_of_nothing_is_neither_better_nor_worse():
    table = reflect.table(done(False, ['0', '5', '-5', None]) + done(True, ['0']), '0.00')
    assert (table['departed']['even'], table['departed']['more']['count'], table['followed']['even'], table['followed']['count']) == (1, 1, 1, 1)


def test_without_a_rate_the_counts_stay(make):
    one = make([stock('NASDAQ:DEMOA', '示例软件', [(*row,) for row in LOW], bought('a1', 'NASDAQ:DEMOA', LONG, '2026-02-27', 100, 9.90))])
    one.chooses(rule(None, below(9.5)), '2026-03-01 20:00')
    one.source.rates.clear()
    answer = back(one, '2026-03-26')
    assert answer['departed']['count'] == 1 and answer['departed']['open'] == {'count': 1, 'cny': None} and answer['departed']['cny'] is None
    assert answer['reason'] and answer['say'][0]['code'] == 'few'


# -- what he said ----------------------------------------------------------------------------------------

def test_one_answer_counts_each_case_the_reason_opens(owner):
    """400 of 1,000 sold in time, 200 later, 400 still held: two departures of one request, about which he said one thing."""
    owner.lives_until('2026-03-12')
    [request] = [one for one in owner.state()['requests'] if one['ticker'] == BANK]
    owner.answers(request['id'], 'fear', '2026-03-12 21:00')
    owner.books(BANK, sold('s9', BANK, LONG, '2026-03-13', 200, 9.10))
    answer = back(owner, '2026-03-25')
    fits(answer, report())
    bank = [case for case in answer['cases'] if case['ticker'] == BANK and not case['followed']]
    assert {case['what'] for case in bank} == {'late', 'missed'} and {case['answer']['code'] for case in bank} == {'fear'}
    assert [(item['code'], item['count']) for item in answer['reasons']] == [('fear', 2)]
    owner.answers(request['id'], None)
    assert back(owner, '2026-03-25')['reasons'] == [], 'taken back'


def test_a_row_tells_what_the_evenings_said_and_when(make):
    owner = make(example())
    owner.chooses(V1, '2026-03-01 20:14:05')
    owner.lives_until('2026-03-13')
    why = same(owner.why())
    held, sold_, bought_ = why[f'{BANK}|a1|2'], why[f'{FOOD}|c1|1'], why[f'{MEDICINE}|e1|1']
    assert (held['told']['first_on'], held['told']['last_on'], held['told']['said']['decided'], held['told']['said']['shares']) == ('2026-03-06', '2026-03-13', '2026-03-06', '600')
    assert (sold_['told']['first_on'], sold_['told']['last_on'], sold_['options'], sold_['answers']) == ('2026-03-06', '2026-03-09', [], []), 'sold in time: nothing to ask'
    assert bought_['told'] == {'first_on': '2026-03-04', 'last_on': '2026-03-04', 'said': None}
    assert look.subject('sale', 's4') == bought_['subject']


# -- the rule from before the change ---------------------------------------------------------------------

def test_the_rule_from_before_a_change_runs_along(make):
    """Held through the fall: the first rule asks on 6 March, the second, chosen on the 5th, only at a loss of 20 %."""
    one = make([stock(BANK, '示例银行', PRE + A + FALL, bought('a1', BANK, LONG, '2026-02-27', 1000, 9.90)),
                stock(ELECTRON, '示例电子', HIGH, bought('b1', ELECTRON, STUDY, '2026-03-12', 100, 9.0))])
    one.chooses(rule(None, below(9.5)), '2026-03-01 20:00')
    assert back(one, '2026-03-04')['shadow'] is None, 'nothing was changed'
    one.chooses(rule(stop_pct=20), '2026-03-05 20:00')
    assert back(one, '2026-03-05')['shadow'] is None, 'the new one has not seen a close yet'
    shadow = back(one, '2026-03-13')['shadow']
    assert (shadow['version'], shadow['sentence'], shadow['since']) == (1, '收盘价小于 9.5 时卖出。', '2026-03-06')
    assert shadow['different'] == {'sales': 2, 'purchases': 0}
    assert shadow['text'] == ['改了以后，两条规则做得不一样的只有 2 次（卖出 2 次，买入 0 次），看不出高低。']
    assert back(one, '2026-03-13', account=LONG)['shadow']['different'] == back(one, '2026-03-13', skip=(ELECTRON,))['shadow']['different'] == {'sales': 1, 'purchases': 0}
    # The next change ends it: from then on the one before that runs along.
    one.chooses(rule(stop_pct=20), '2026-03-17 20:00', out=(ELECTRON,))
    assert back(one, '2026-03-19')['shadow']['version'] == 1, 'what is left out is no change of the rule'
    one.chooses(rule(stop_pct=30), '2026-03-19 20:30')
    shadow = back(one, '2026-03-23')['shadow']
    assert (shadow['version'], shadow['since'], shadow['sentence']) == (3, '2026-03-20', '亏 20% 止损。')
    assert shadow['text'] == ['原来那条规则还在旁边跟着算：改了以后到现在，两条规则做的都一样。'] or shadow['different']['sales']
    assert one.state()['asks'] == [name for name in one.state()['asks'] if name != '示例电子'], 'it never asks for anything'


def test_after_a_year_and_after_a_stop_it_runs_no_more(make):
    one = make([stock(BANK, '示例银行', HIGH, bought('a1', BANK, LONG, '2026-02-27', 1000, 9.90))])
    one.chooses(rule(stop_pct=8), '2026-03-01 20:00')
    one.chooses(rule(stop_pct=12), '2026-03-05 20:00')
    assert back(one, '2026-03-25')['shadow']['version'] == 1
    assert back(one, '2027-03-08')['shadow'] is None
    one.at('2026-03-25 20:00')
    one.chooses(None, '2026-03-25 20:30')
    assert back(one, '2026-03-26')['shadow'] is None
    one.chooses(rule(stop_pct=5), '2026-03-27 20:30')
    assert back(one, '2026-04-08')['shadow'] is None, 'after a stop another rule begins, it does not take over'


# -- a month ---------------------------------------------------------------------------------------------

def test_a_case_belongs_to_the_month_of_its_day(owner):
    owner.at('2026-04-01 17:30')
    assert service.month(owner.clock, '2026-03') == {'followed': 2, 'departed': 5} and service.month(owner.clock, '2026-02') is None


def test_same_day_purchase_and_sale_are_separate_cases(make):
    from backend.api import my_rule
    from core.agent_tools import my_rule_tools

    ticker = 'HKG:09999'
    one = make([stock(ticker, '示例公司', LOW, bought('a1', ticker, LONG, '2026-03-13', 500, 9.10),
                      sold('s1', ticker, LONG, '2026-03-13', 500, 9.10))])
    one.chooses(V1, '2026-03-01 20:00')
    one.at('2026-03-25 20:00')
    answer = my_rule.reflection()
    fits(answer, report())
    assert {case['what'] for case in answer['cases']} == {'bought', 'on_time'}
    assert my_rule_tools._read()['looking_back']['departed'] == answer['departed']
