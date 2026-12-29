"""The words for a growth and the evidence of a number (``core.facts.state``): the settled examples. No network, no clock."""
from datetime import date

import pytest

from core.facts.model import LATER, PROFIT, REVENUE, SOURCE_FIGURES, TEXT, UNTOUCHED, Figure
from core.facts.state import evidence, growth


@pytest.mark.parametrize('last_year, now, expected', [
    ('-50', '10', (None, 'turned_profit')), ('20', '-5', (None, 'turned_loss')), ('0', '-5', (None, 'turned_loss')),
    ('-50', '-80', (None, 'still_loss_more')), ('-50', '-20', (None, 'still_loss_less')), ('0', '7', (None, 'no_base')),
    ('1', '12', (None, 'over_ten')), ('10', '0', ('-100.0', None)), ('100', '95.5', ('-4.5', None)), ('100', '99.97', ('0.0', None))])
def test_the_words_for_a_profit(last_year, now, expected):
    assert growth(now, last_year, None, PROFIT) == expected


def test_a_revenue_has_a_percentage_or_nothing_to_compare_with():
    assert growth('5', '-3', '-266.67', REVENUE) == growth('5', '0', None, REVENUE) == (None, 'no_base')
    assert growth('110', '100', '10.04', REVENUE) == ('10.0', None), 'what is printed comes before what can be worked out'
    assert growth('110', '100', None, REVENUE) == ('10.0', None)
    assert growth(None, None, '17.25', REVENUE) == ('17.3', None) and growth(None, None, '-17.25', REVENUE) == ('-17.3', None)
    assert growth(None, None, '-0.03', REVENUE) == ('0.0', None), 'no minus nought'
    assert growth('1', None, None, REVENUE) == (None, None)
    assert growth('1', None, '999.94', REVENUE) == ('999.9', None) and growth('1', None, '999.95', REVENUE) == (None, 'over_ten')


def test_a_loss_without_last_years_number_says_nothing():
    assert growth('-5', None, '-125.04', PROFIT) == (None, None) and growth('5', None, '12.3', PROFIT) == ('12.3', None)


def row(grade, value, printed, touched, published='2026-08-29'):
    return Figure('SHA:600001', REVENUE, '2026-01-01', '2026-06-30', value, None, printed, 'CNY', None, published, grade, SOURCE_FIGURES, None, touched)


KEPT, SAME = row(UNTOUCHED, '100', '17.2', '2026-08-29'), row(LATER, '100', '17.2', '2026-10-30')
WRONG, NEXT = row(LATER, '104', '21.9', '2026-08-31'), row(LATER, '98', '14.0', '2027-08-28')
TODAY_G5 = row(LATER, '16432092877.04', '19.47', '2026-04-29', '2025-04-30')
PAGE_G5 = row(TEXT, '17761364917.53', '29.13', '2025-04-30', '2025-04-30')


@pytest.mark.parametrize('rows, today, next_on, expected', [
    ([KEPT], '2026-09-01', None, (UNTOUCHED, '17.2', True, None)),
    ([KEPT], '2026-09-12', None, (UNTOUCHED, '17.2', True, None)),
    ([KEPT], '2026-09-13', None, (UNTOUCHED, '17.2', False, None)),
    ([KEPT, WRONG], '2026-09-01', None, (LATER, '21.9', False, None)),
    ([KEPT, WRONG, row(TEXT, '104', '21.9', '2026-08-31')], '2026-09-05', None, (TEXT, '21.9', False, None)),
    ([KEPT, SAME], '2026-11-01', None, (UNTOUCHED, '17.2', False, None)),
    ([KEPT, NEXT], '2027-09-01', '2027-08-28', (UNTOUCHED, '17.2', False, '14.0')),
    ([KEPT, row(LATER, '98', '14.0', '2027-05-21')], '2027-06-01', '2027-05-21', (UNTOUCHED, '17.2', False, '14.0')),
    ([KEPT, row(LATER, '104', '21.9', '2027-07-15')], '2027-08-01', None, (LATER, '21.9', False, None)),
    ([KEPT, row(LATER, '104', '21.9', '2027-07-15')], '2027-09-01', '2027-08-28', (LATER, '21.9', False, None)),
    ([NEXT], '2027-09-01', None, (LATER, '14.0', False, None)),
    # A public case: printed +29.13 %, the source's row today +19.47 %.
    ([TODAY_G5, PAGE_G5], '2026-12-26', None, (TEXT, '29.13', False, '19.47')),
    ([TODAY_G5, PAGE_G5, TODAY_G5], '2026-12-26', None, (TEXT, '29.13', False, '19.47')),
    ([TODAY_G5], '2026-12-26', None, (LATER, '19.47', False, None)),
    # The source puts itself right on the day of publication: its last word of that day is what it held for published.
    ([row(UNTOUCHED, '10', '1.2', '2026-08-29'), KEPT], '2026-09-13', None, (UNTOUCHED, '17.2', False, None)),
    # The company publishes the report again: nobody knows any more which number stood in the first one.
    ([KEPT, row(UNTOUCHED, '104', '21.9', '2026-09-20')], '2026-10-13', None, (LATER, '21.9', False, None)),
    ([KEPT, row(LATER, '100.00', '17.20', '2026-10-30')], '2026-11-01', None, (UNTOUCHED, '17.2', False, None)),
    ([KEPT, row(LATER, '99.9', '17.12', '2027-08-28')], '2027-09-01', '2027-08-28', (UNTOUCHED, '17.2', False, None)),
])
def test_which_version_was_the_first_published(rows, today, next_on, expected):
    found = evidence(rows, date.fromisoformat(today), next_on)
    assert (found.grade, found.row.growth, found.fresh, found.now and found.now.growth) == expected
