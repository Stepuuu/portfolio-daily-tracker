"""What he did as the rule asked and what he did not (core/my_rule/cases.py): the invented owner of the design on three days, and when so many
cases say something."""
import random
from decimal import Decimal

import pytest

from core.my_rule import cases, service
from core.my_rule.cases import Case, clear, enough
from tests.my_rule_owner import BANK, ELECTRON, FOOD, MEDICINE, POWER, V1, V2, Owner, example

ZERO = Decimal(0)


@pytest.fixture
def owner(tmp_path, monkeypatch):
    one = Owner(tmp_path, monkeypatch, example())
    one.chooses(V1, '2026-03-01 20:14:05')
    one.chooses(V2, '2026-03-13 21:02:40')
    yield one
    one.close()


def on(owner, day):
    owner.at(f'{day} 20:00')
    found = cases.of(service._Desk(owner.clock).stocks)
    return {(one.followed, one.key[1], one.key[-1] if one.key[0] != 'missed' else 'missed'): one for one in found}


def departed(found):
    return {key[1:]: (str(one.money), one.open) for key, one in found.items() if not key[0]}


FINAL = {(MEDICINE, 's4'): ('679.65', False), (ELECTRON, 's2'): ('-349.82', False)}


@pytest.mark.parametrize('day, wanted, whole', [
    ('2026-03-13', {**FINAL, (BANK, 'missed'): ('-151.92', True), (POWER, 'd1'): ('-12.38', True)}, '165.53'),
    ('2026-03-25', {**FINAL, (BANK, 'missed'): ('-151.92', True), (POWER, 'd1'): ('-12.38', True), (ELECTRON, 'b2'): ('-650.01', False)}, '-484.48'),
    ('2026-04-08', {**FINAL, (BANK, 'missed'): ('-451.77', True), (POWER, 'd1'): ('-262.24', True), (ELECTRON, 'b2'): ('-650.01', False)}, '-1034.19')])
def test_what_he_did_not_do_on_three_days(owner, day, wanted, whole):
    found = on(owner, day)
    assert departed(found) == wanted
    assert str(sum((one.money for key, one in found.items() if not key[0]), ZERO)) == whole
    from core.rule_check import service as check
    assert check.check('mine')['total']['departed_cny'] == whole, 'the same as the page'


@pytest.mark.parametrize('day', ['2026-03-13', '2026-03-25'])
def test_a_sale_in_time_has_no_result_for_twenty_sessions(owner, day):
    followed = {key[1:]: one for key, one in on(owner, day).items() if key[0]}
    assert set(followed) == {(BANK, 's1'), (FOOD, 's3')} and all(one.open and one.money is None and one.day == '2026-03-10' for one in followed.values())
    assert {one.version for one in followed.values()} == {1}


def test_after_twenty_sessions_the_sales_in_time_have_their_result(owner):
    followed = {key[1:]: (one.money and str(one.money), one.open) for key, one in on(owner, '2026-04-08').items() if key[0]}
    assert followed == {(BANK, 's1'): ('199.89', False), (FOOD, 's3'): ('-1699.13', False)}


# -- how many say something ------------------------------------------------------------------------------

def many(money, days=10):
    return [Case(True, ('sale', number), f'2026-03-{number % days + 1:02}', None if value is None else Decimal(value), value is None, 'CNY', 1)
            for number, value in enumerate(money)]


def test_ten_settled_cases_on_five_days():
    assert enough(many(['1'] * 10)) and not enough(many(['1'] * 9)) and not enough(many(['1'] * 9 + [None]))
    assert enough(many(['1'] * 10, days=5)) and not enough(many(['1'] * 10, days=4)), 'one crash with six sales is one event'


def test_clear_looks_at_days_and_not_at_cases():
    assert clear(many(['1'] * 10)) and clear(many(['-1'] * 10)) and not clear(many(['1', '-1'] * 5))
    assert not clear(many(['100'] + ['0'] * 9)), 'all of it on one day'
    assert not clear(many(['1'] * 9))


def test_by_luck_alone_it_is_clear_in_few_of_a_hundred():
    dice = random.Random(20261226)
    for count, days in ((10, 10), (30, 10), (40, 5)):
        hits = sum(clear(many([str(round(dice.gauss(0, 100), 2)) for _ in range(count)], days)) for _ in range(3000))
        assert hits <= 150, (count, days, hits)


def test_one_sale_of_two_purchases_is_one_case_and_open_as_long_as_a_part_is():
    parts = [Case(True, ('sale', 1), '2026-03-10', Decimal(5), False, 'CNY', 1), Case(True, ('sale', 1), '2026-03-10', None, True, 'CNY', 1)]
    assert cases._one(parts) == Case(True, ('sale', 1), '2026-03-10', None, True, 'CNY', 1)
    assert cases._one([parts[0], parts[0]]).money == 10
