"""Two rules on his own trades (core/rule_check/course.two_rules, core/my_rule/compare.py, review.compare): what they do differently, by both counts
and by purchase, and every sentence under old and new."""
import json
from dataclasses import replace
from decimal import Decimal
from pathlib import Path

import pytest

from core.my_rule import compare, review, service
from core.rule_check import service as check
from core.rule_check.course import Apart, two_rules
from core.rule_check.follow import RuleOnStock
from core.rule_check.judge import check_stock
from core.texts import english
from tests.my_rule_owner import BANK, ELECTRON, LONG, LOW, PRE, V1, V2, A, Owner, above, below, bought, example, rule, sold, stock
from tests.rule_check.owners import a_rule, cases, profiles
from tests.test_my_rule_api import OWN, same, writes

EXAMPLES = json.loads((Path(__file__).parents[1] / 'dashboard/frontend/tests/fixtures/myRule.json').read_text('utf8'))
EXAMPLE = EXAMPLES['GET /api/my-rule/compare']
ZERO = Decimal(0)


@pytest.fixture
def owner(tmp_path, monkeypatch):
    one = Owner(tmp_path, monkeypatch, example())
    one.chooses(V1, '2026-03-01 20:14:05')
    one.at('2026-03-25 20:00')
    yield one
    one.close()


# -- the example -----------------------------------------------------------------------------------------

def test_the_panel_of_the_example_is_the_example_to_the_letter(owner):
    writes(owner, V2)
    answer = same(review.compare(OWN, owner.clock))
    assert answer == EXAMPLE
    assert (answer['old']['own_cny'], answer['new']['own_cny'], answer['more_cny'], answer['different'], answer['days'], answer['clear']) == (
        '297.30', '411.25', '113.95', {'sales': 4, 'purchases': 0}, 1, False)


def test_the_figures_are_those_of_the_page_with_the_same_rule(owner):
    writes(owner, V2)
    answer, page = review.compare(OWN, owner.clock), check.check(OWN)
    assert Decimal(answer['new']['own_cny']) == -Decimal(page['total']['difference_cny'])
    assert answer['new']['not_bought'] == page['purchases']['not_asked']


def test_a_rule_thought_up_after_his_losing_purchases(owner):
    """The same sale, but it buys above 10.35 only: six purchases different, no judgement, and no amount in a sentence."""
    owner.chooses(rule(None, below(9.5)))
    writes(owner, rule(above(10.35), below(9.5)))
    answer = same(review.compare(OWN, owner.clock))
    assert (answer['different'], answer['more_cny'], answer['days'], answer['clear']) == ({'sales': 0, 'purchases': 6}, '3260.88', 4, False)
    assert answer['text'] == ['两条规则做得不一样的只有 6 次（卖出 0 次，买入 6 次），看不出高低。', '这些买卖你改规则的时候已经知道了，在它们上面好看不算数。']


def test_a_rule_that_only_sells_is_tried_on_assumed_purchases(owner):
    answer = review.compare('ready:stop_8', owner.clock)
    assert answer['new']['not_bought'] is None and answer['old']['not_bought'] == 3
    assert answer['earlier']['kind'] == 'months' and answer['earlier']['start'] is None and len(answer['earlier']['tickers']) == 5


def test_who_can_be_compared(owner):
    for rule_id, error in (('mine', service.Refused), ('custom:gone', check.RuleUnknown), ('template:hold', check.RuleUnusable)):
        with pytest.raises(error):
            review.compare(rule_id, owner.clock)
    owner.chooses(None, '2026-03-25 20:30')
    with pytest.raises(service.Unknown, match='现在没有在用的规则'):
        review.compare('ready:stop_8', owner.clock)


def test_a_stock_one_of_the_two_cannot_judge_is_in_neither_sum(owner):
    writes(owner, V2)
    whole = review.compare(OWN, owner.clock)
    owner.stock(ELECTRON).more['problem'] = check.Problem('no_bar', {'day': '2026-03-10'})
    owner.books(ELECTRON)
    answer = same(review.compare(OWN, owner.clock))
    assert (answer['stocks'], [(one['name'], one['reason']) for one in answer['left']]) == (4, [('示例电子', '2026-03-10 没有日线，那天的买卖没法核对')])
    page = check.check(OWN, skip=[ELECTRON])
    assert Decimal(answer['new']['own_cny']) == -Decimal(page['total']['difference_cny']) and answer['more_cny'] != whole['more_cny']
    assert ELECTRON not in answer['earlier']['tickers']


def test_shares_from_before_the_records_one_rule_cannot_follow_are_in_neither_sum(tmp_path, monkeypatch):
    """A stop counts from a price nobody knows, a condition does not: the beginning is left aside for both, the purchase after it counts."""
    beginning = replace(bought('x', BANK, LONG, '2026-02-27', 1000, 9.90), id=f'beginning:{LONG}', price=None, fee=None)
    one = Owner(tmp_path, monkeypatch, [stock(BANK, '示例银行', LOW, beginning, bought('a2', BANK, LONG, '2026-03-05', 100, 9.8))])
    one.chooses(rule(None, below(9.5)), '2026-03-01 20:00')
    one.at('2026-03-25 20:00')
    answer = same(review.compare('ready:stop_8', one.clock))
    one.close()
    assert answer['stocks'] == 1 and [item['ticker'] for item in answer['left']] == [BANK] and '止损' in answer['left'][0]['reason']
    row = next(row for row in check_rows(rule(None, below(9.5)), one) if row['id'].split('|')[1] == 'a2')
    assert Decimal(answer['old']['own_cny']) == -Decimal(row['difference_cny'])


def check_rows(spec, owner):
    from backtesting.strategies.spec import normalize_spec
    from core.market.runtime import set_market_runtime
    set_market_runtime(owner.runtime)
    try:
        return check.check_rule(check.Rule('x', 'own', 'x', normalize_spec(spec)))['rows']
    finally:
        owner.close()


def test_without_a_rate_there_is_no_amount(tmp_path, monkeypatch):
    one = Owner(tmp_path, monkeypatch, [stock('NASDAQ:DEMOA', '示例软件', LOW, bought('a1', 'NASDAQ:DEMOA', LONG, '2026-02-27', 100, 9.90))])
    one.chooses(rule(None, below(9.5)), '2026-03-01 20:00')
    one.at('2026-03-26 20:00')
    one.source.rates.clear()
    answer = review.compare('ready:stop_8', one.clock)
    one.close()
    assert (answer['old']['own_cny'], answer['new']['own_cny'], answer['more_cny'], answer['clear']) == (None, None, None, False)
    assert answer['different']['sales'] == 1


def test_how_often_he_tried(owner):
    """Different writings of the file since he last chose a rule; a new name, or how much it buys, asks for nothing else."""
    from backtesting.strategies import library
    kept = library.open_library()
    made = kept.create('试试', {'kind': 'rule', 'rule': rule(stop_pct=5)})
    file, sha = made['id'], made['sha256']
    for change in ({'stop_pct': 6}, {'stop_pct': 7}, {'stop_pct': 7, 'position_pct': 50}):
        sha = kept.save(file, {'kind': 'rule', 'rule': rule(**change)}, sha)['sha256']
    answer = review.compare(file, owner.clock)
    assert answer['tries'] == 3 and len(answer['text']) == 2
    kept.save(file, {'kind': 'rule', 'rule': rule(stop_pct=9)}, sha)
    answer = review.compare(file, owner.clock)
    assert answer['tries'] == 4 and answer['text'][-1] == '从上次定规则到现在，你存过 4 种写法。试得越多，越容易碰巧挑到好看的。'
    owner.chooses(rule(stop_pct=9), '2027-03-01 20:00')
    assert review.compare(file, owner.clock)['tries'] == 1, 'what was tried before the last choice is over'


# -- by both counts and by purchase ----------------------------------------------------------------------

def money_of(result):
    return sum((row.difference for row in result.rows if row.counted), ZERO) + sum((row.result for row in result.bought), ZERO)


@pytest.mark.parametrize('seed', range(4))
def test_on_random_owners_the_money_is_that_of_the_purchases_and_nothing_different_is_no_money(seed):
    import random
    dice, seen, unlike = random.Random(f'two {seed}'), 0, 0
    for stock_, paper in cases(f'two rules {seed}', 4, 2, 10):
        other = a_rule(dice, stock_.beyond) if dice.random() < .7 else {**stock_.course, 'stop_pct': dice.choice([5, 8, 15])}
        old, new = (check_stock(stock_.beyond, one, paper, profiles()) for one in (stock_.course, other))
        if old.problem is not None or new.problem is not None or old.refused or new.refused:
            continue
        apart = two_rules(old, new)
        assert sum((more for _, more in apart.money), ZERO) == money_of(old) - money_of(new)
        if not apart.sales and not apart.purchases:
            assert money_of(old) == money_of(new) and not apart.money
        assert (two_rules(new, old).sales, two_rules(new, old).purchases) == (apart.sales, apart.purchases) and two_rules(old, old) == Apart(
            asked=(apart.asked[0],) * 2, not_bought=(apart.not_bought[0],) * 2)
        seen, unlike = seen + 1, unlike + bool(apart.sales or apart.purchases)
    assert seen > 40 and unlike > 20


def test_what_the_rule_buys_back_by_itself_counts(tmp_path, monkeypatch):
    """He holds on, both rules sell on one day and at one price, and only one of them comes back: that is a difference, with its money."""
    from tests.my_rule_owner import HIGH
    one = Owner(tmp_path, monkeypatch, [stock(BANK, '示例银行', HIGH, bought('a1', BANK, LONG, '2026-03-04', 1000, 10.20))])
    one.chooses(V1, '2026-03-01 20:00')
    one.at('2026-03-25 20:00')
    answer = review.compare(writes_id(one, {**V1, 'entry': above(20)}), one.clock)
    one.close()
    assert answer['different']['purchases'] >= 1 and Decimal(answer['more_cny']) != 0


def writes_id(owner, spec):
    writes(owner, spec)
    return OWN


# -- the sentences ---------------------------------------------------------------------------------------

def found(count, amounts, days=10):
    dated = tuple((f'2026-03-{number % days + 1:02}', Decimal(value)) for number, value in enumerate(amounts))
    return compare.Difference(count, 0, dated, sum((amount for _, amount in dated), ZERO))


KNEW = '这些买卖你改规则的时候已经知道了，在它们上面好看不算数。'


def test_every_sentence_of_old_and_new():
    say = lambda one, tries=1: [str(text) for text in compare.sentences(one, one.more, tries)]      # noqa: E731
    assert say(found(0, [])) == ['两条规则在你的买卖上做的都一样。']
    assert say(found(9, ['50'] * 9)) == ['两条规则做得不一样的只有 9 次（卖出 9 次，买入 0 次），看不出高低。', KNEW], 'no amount under ten'
    assert say(found(10, ['50', '-45'] * 5)) == ['两条规则有 10 次做得不一样，有好有坏，看不出高低。', KNEW]
    assert say(found(10, ['50'] * 10)) == ['两条规则有 10 次做得不一样，照新的做，比照现在的多拿 ¥500.00。', KNEW]
    assert say(found(12, ['-500'] * 12)) == ['两条规则有 12 次做得不一样，照新的做，比照现在的少拿 ¥6,000.00。', KNEW]
    assert say(found(12, ['-500'] * 12, days=4))[0] == '两条规则有 12 次做得不一样，有好有坏，看不出高低。', 'on four days it may be chance'
    assert say(found(10, ['50'] * 9))[0] == '两条规则有 10 次做得不一样，有好有坏，看不出高低。', 'two differences of one purchase are one amount'
    assert say(found(0, []), 4)[1:] == ['从上次定规则到现在，你存过 4 种写法。试得越多，越容易碰巧挑到好看的。'] and len(say(found(0, []), 3)) == 1
    assert compare.since_the_change(found(12, ['-500'] * 12)) == '改了以后，两条规则有 12 次做得不一样，照新的做，比照现在的少拿 ¥6,000.00。'
    for one in (found(0, []), found(9, ['1'] * 9), found(10, ['50', '-45'] * 5), found(10, ['50'] * 10), found(10, ['-50'] * 10)):
        for text in (*compare.sentences(one, one.more, 5), compare.since_the_change(one)):
            assert not any('　' <= letter <= '鿿' for letter in english(text)) and '{' not in english(text), english(text)
