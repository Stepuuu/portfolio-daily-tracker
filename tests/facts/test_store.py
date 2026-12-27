"""``core.facts.store``: what is kept, what may never change, and what the readers give back."""
import json
import os
import random
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import date, datetime, timedelta, timezone

import pytest

from core import desk_store
from core.facts import store
from core.facts.model import (BOARD_NOTICE_TYPE, SOURCE_DAYS, SOURCE_FIGURES, SOURCE_NOTICES, Figure, Notice, ResultsDay)

BANK, HK, US = 'SHA:600036', 'HKG:00291', 'NASDAQ:NVDA'
TABLES = ('facts_events', 'facts_figures', 'facts_days', 'facts_pages', 'facts_cover', 'facts_said')
FULL_YEAR = '001001001001001'
EVENING = datetime(2026, 12, 26, 13, 40, tzinfo=timezone.utc)


@pytest.fixture(autouse=True)
def desk(tmp_path, monkeypatch):
    monkeypatch.setenv('PORTFOLIO_DIR', str(tmp_path / 'portfolio'))
    return tmp_path / 'portfolio'


def notice(number=1, at='2026-12-25T19:32:00+08:00', key=BANK, title='关于某事项的公告', codes=('001',), kind='Q', level=2, on=None, **more):
    return Notice(key, SOURCE_NOTICES, f'AN{number}', title, codes, more.pop('form', None), at, on or at[:10], None, kind, level, **more)


def figure(value='100', growth='17.2', grade='untouched', metric='revenue', end='2026-06-30', touched='2026-08-29', key=BANK, **more):
    return Figure(key, metric, '2026-01-01', end, value, '80', growth, 'CNY', None, '2026-08-29', grade, SOURCE_FIGURES, None, touched, **more)


def booked(day, period='2026-12-31', source_id='', key=BANK, sure='booked'):
    return ResultsDay(key, period, day, sure, SOURCE_DAYS, source_id)


def board(number, at, day=None, key=HK):
    """A board meeting notice, and its day when the text was read."""
    store.save_notices([notice(number, at, key=key, title='董事会会议日期', codes=(BOARD_NOTICE_TYPE,), kind='N', level=0)])
    if day:
        store.save_day(ResultsDay(key, None, day, 'announced', SOURCE_NOTICES, f'AN{number}'))


def content(table=None):
    with desk_store.connect() as db:
        return [tuple(row) for name in ([table] if table else TABLES) for row in db.execute(f'SELECT * FROM {name} ORDER BY 1, 2')]


def fill():
    """One row in every table."""
    store.save_notices([notice()])
    store.save_figures([figure()])
    store.save_day(booked('2027-03-27'))
    store.save_page('AN1', 1, 3, '正文')
    store.save_cover(BANK, SOURCE_NOTICES, first='2023-12-26', last='2026-12-25', ok=True)
    store.say_us_days('长期账户', 'new_york')


# -- the file ---------------------------------------------------------------------------------------------------------------------

EMPTY = [(store.notices, (BANK,), []), (store.page_of, (BANK, 1, None, 50), ([], 0, False)), (store.seen_after, (EVENING, [BANK]), []),
         (store.figures, (BANK,), []), (store.next_day, (BANK, '2027-01-28'), (None, None, None)), (store.page, ('AN1', 1), None),
         (store.covers, (), {}), (store.covers, ([BANK],), {}), (store.us_days, (), {})]


@pytest.mark.parametrize('bytes_there', [None, b''], ids=['no file', 'an empty file'])
def test_a_reader_never_creates_or_changes_the_file(desk, bytes_there):
    if bytes_there is not None:
        desk.mkdir()
        (desk / 'desk.sqlite3').write_bytes(bytes_there)
    for reader, arguments, answer in EMPTY:
        assert reader(*arguments) == answer, reader.__name__
    assert store.relabel(lambda *a, **k: ('R', 1), 2) == 0, 'nothing to work out anew: nothing is written'
    assert store.save_notices([]) == [] and store.save_figures([]) == 0
    assert (list(desk.iterdir()) if desk.exists() else []) == ([] if bytes_there is None else [desk / 'desk.sqlite3'])
    assert bytes_there is None or (desk / 'desk.sqlite3').read_bytes() == bytes_there


def test_a_file_without_these_tables_gets_them_at_the_start_and_keeps_its_own(desk):
    with desk_store.transaction() as db:
        db.execute('CREATE TABLE older (text TEXT)')
        db.execute("INSERT INTO older VALUES ('his')")
    assert store.notices(BANK) == [] and desk_store.schema_version('facts') == 0
    assert desk_store.migrate_registered()['facts'] == len(store.MIGRATIONS) == 1
    with desk_store.connect() as db:
        assert db.execute('SELECT text FROM older').fetchone()[0] == 'his'
        assert {row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")} >= set(TABLES)
    assert store.save_notices([notice()])


def test_the_backup_has_all_of_it(tmp_path, monkeypatch):
    fill()
    assert desk_store.backup(tmp_path / 'copy.sqlite3')
    before = content()
    assert len(before) == len(TABLES)
    other = tmp_path / 'restored'
    other.mkdir()
    os.replace(tmp_path / 'copy.sqlite3', other / 'desk.sqlite3')
    monkeypatch.setenv('PORTFOLIO_DIR', str(other))
    assert content() == before
    assert store.save_notices([notice(), notice(2)])[0].source_id == 'AN2', 'a restored copy goes on where it was'


# -- what may never change --------------------------------------------------------------------------------------------------------

MAY_CHANGE = {'facts_events': {'kind', 'level', 'rules'},
              'facts_cover': {'first_day', 'last_day', 'checked_at', 'last_ok', 'problem', 'waiting'}}


@pytest.mark.parametrize('table', TABLES)
def test_no_row_is_deleted_and_no_column_of_a_source_is_changed(table):
    fill()
    before = content()
    with desk_store.connect() as db:
        columns = [row['name'] for row in db.execute(f'PRAGMA table_info({table})')]
    refused = set()
    for sql in [f'DELETE FROM {table}', *(f'UPDATE {table} SET {column}={column}' for column in columns)]:
        try:
            with desk_store.transaction() as db:
                db.execute(sql)
        except sqlite3.IntegrityError as problem:
            assert 'never' in str(problem)
            refused.add(sql.split()[-1].split('=')[0])
    assert refused == {table, *columns} - MAY_CHANGE.get(table, set())
    assert content() == before


# -- announcements ----------------------------------------------------------------------------------------------------------------

def test_a_known_announcement_changes_nothing():
    with desk_store.pinned_now(EVENING):
        [first] = store.save_notices([notice(kind='F', level=1)])
    assert (first.id, first.kind, first.level, first.seen_at) == (1, 'F', 1, '2026-12-26T13:40:00+00:00')
    before = content()
    again = notice(kind='Q', level=2, title='另一个标题', at='2026-12-26T09:00:00+08:00')
    assert store.save_notices([again, again]) == [] and content() == before
    assert store.notices(BANK) == [first]


def test_only_the_new_ones_come_back_once_each_and_in_the_order_given():
    store.save_notices([notice(1)])
    new = store.save_notices([notice(3), notice(1), notice(2), notice(3)])
    assert [row.source_id for row in new] == ['AN3', 'AN2'] and len({row.id for row in new}) == 2


def test_an_announcement_of_two_listings_is_one_row_for_each():
    assert len(store.save_notices([notice(key='SHA:601328'), notice(key='HKG:03328')])) == 2
    assert [store.notices(key)[0].source_id for key in ('SHA:601328', 'HKG:03328')] == ['AN1', 'AN1']


def test_everything_the_source_gave_comes_back_unchanged():
    row = Notice(US, SOURCE_NOTICES, 'AN9', '  8-K：<b>“Current report”</b>, items 2.02 and 9.01\n', ('8-K', '8-K 2.02'), '8-K 2.02',
                 '2026-11-19T05:21:07+08:00', '2026-11-19', '2026-11-18', 'R', 1)
    [stored] = store.save_notices([row])
    assert store.notices(US) == [stored] == [replace(row, id=stored.id, seen_at=stored.seen_at)]


def test_times_of_other_zones_are_kept_as_beijings_and_ordered_as_moments():
    store.save_notices([notice(1, '2026-11-18T16:21:00-05:00', key=US, on='2026-11-19'), notice(2, '2026-11-19T04:00:00+08:00', key=US),
                        notice(3, '2026-11-18T21:30:00+00:00', key=US, on='2026-11-19'),
                        replace(notice(4, key=US), published_at=None, published_on='2026-11-19')])
    rows = store.notices(US)
    assert [(row.source_id, row.published_at) for row in rows] == [
        ('AN4', None), ('AN2', '2026-11-19T04:00:00+08:00'), ('AN1', '2026-11-19T05:21:00+08:00'), ('AN3', '2026-11-19T05:30:00+08:00')]
    assert [row.source_id for row in store.page_of(US, 2, None, 9)[0]] == ['AN3', 'AN1', 'AN2', 'AN4']


@pytest.mark.parametrize('wrong', [
    {'key': 'HKG:291'}, {'key': '600036'}, {'key': ''}, {'key': 'CN:RETAIL'}, {'published_at': '2026-12-25T19:32:00'}, {'published_at': 'soon'},
    {'published_on': '20261225'}, {'published_on': '2026-02-30'}, {'published_on': None}, {'formal_on': 'x'}])
def test_a_row_nobody_would_find_again_or_understand_is_refused_with_all_beside_it(wrong):
    with pytest.raises((ValueError, TypeError)):
        store.save_notices([notice(1), replace(notice(2), **wrong)])
    assert store.notices(BANK) == []


def test_a_failure_in_the_middle_stores_nothing():
    fill()
    before = content()
    with pytest.raises(sqlite3.IntegrityError):
        store.save_notices([notice(2), replace(notice(3), title=None)])
    with pytest.raises(sqlite3.IntegrityError):
        store.save_figures([figure('101'), figure(None, None)])
    assert content() == before


def test_since_a_day_and_one_level():
    store.save_notices([notice(1, '2026-12-01T20:00:00+08:00', level=1), notice(2, '2026-12-02T08:00:00+08:00', level=3),
                        notice(3, '2026-12-03T08:00:00+08:00', level=1)])
    ask = lambda *a, **k: [row.source_id for row in store.notices(BANK, *a, **k)]
    assert ask() == ['AN1', 'AN2', 'AN3'] and ask('2026-12-02') == ask(date(2026, 12, 2)) == ['AN2', 'AN3']
    assert ask(level=1) == ['AN1', 'AN3'] and ask('2026-12-02', 1) == ['AN3'] and ask(level=0) == [] and ask('2026-12-04') == []


def test_seen_after_is_later_than_the_moment_and_only_for_the_listings_asked():
    for minute, row in enumerate([notice(1, '2026-12-26T20:00:00+08:00'), notice(2, '2026-12-25T18:00:00+08:00'), notice(3, key=HK)]):
        with desk_store.pinned_now(EVENING + timedelta(minutes=minute)):
            store.save_notices([row])
    ask = lambda moment, keys=(BANK, HK): [row.source_id for row in store.seen_after(moment, keys)]
    assert ask(EVENING - timedelta(seconds=1)) == ['AN2', 'AN3', 'AN1'], 'the oldest publication first'
    assert ask(EVENING) == ['AN2', 'AN3'], 'what was seen at the moment itself is not later'
    assert ask('2026-12-26T21:41:00+08:00') == ask('2026-12-26T08:41:00-05:00') == ['AN3'], 'the same moment in any zone'
    assert ask(EVENING - timedelta(hours=1), [HK, HK]) == ['AN3'] and ask(EVENING - timedelta(hours=1), []) == []
    with pytest.raises(ValueError):
        store.seen_after('2026-12-26T21:41:00', [BANK])


# -- pages of a list --------------------------------------------------------------------------------------------------------------

def test_no_page_repeats_or_loses_a_row_also_inside_a_group_of_one_time():
    """The source stamps up to 36 announcements of a company with one time."""
    dice = random.Random(3)
    rows, moment = [], datetime(2026, 1, 5, 18, 0, tzinfo=store.BEIJING)
    while len(rows) < 260:
        for _ in range(dice.choice([1, 1, 1, 2, 5, 36])):
            row = notice(len(rows), moment.isoformat(), level=dice.choice([0, 1, 2, 3, 3]))
            rows.append(replace(row, published_at=None) if dice.random() < 0.1 else row)
        moment += timedelta(hours=dice.choice([1, 5, 24]))
    dice.shuffle(rows)
    for start in range(0, len(rows), 40):
        store.save_notices(rows[start:start + 40])
    store.save_notices([replace(row, key=HK) for row in rows[:50]])
    everything = store.notices(BANK)
    assert len(everything) == len(rows)
    for level, levels in ((1, {1}), (2, {2}), (0, {0, 3})):
        want = [row for row in reversed(everything) if row.level in levels]
        for limit in (1, 7, 50, 500):
            got, after, more = [], None, True
            while more:
                page, total, more = store.page_of(BANK, level, after, limit)
                assert total == len(want) and len(page) == min(limit, len(want) - len(got))
                got += page
                after = page[-1].id
            assert got == want, (level, limit)


def test_after_must_be_an_announcement_of_this_listing():
    [other], [mine] = store.save_notices([notice(1, key=HK)]), store.save_notices([notice(1, level=1)])
    assert store.page_of(BANK, 2, mine.id, 5) == ([], 0, False), 'its place counts, also when its level is another'
    for after in (other.id, 999, 0):
        with pytest.raises(ValueError):
            store.page_of(BANK, 1, after, 5)
    for level, limit in ((3, 5), (None, 5), (1, 0), (1, -1)):
        with pytest.raises(ValueError):
            store.page_of(BANK, level, None, limit)


# -- the rules of the titles change -----------------------------------------------------------------------------------------------

def test_new_title_rules_write_kind_and_level_anew_and_nothing_else():
    store.save_notices([notice(1, title='甲'), notice(2, title='乙'), notice(3, title='丙'),
                        notice(4, key=US, title='丁', codes=('8-K', '8-K 2.02'), form='8-K 2.02')])
    before, asked = {row.id: row for key in (BANK, US) for row in store.notices(key)}, []

    def classify(title, codes, market, form=None):
        asked.append((title, codes, market, form))
        return {'甲': ('W', 1), '乙': ('Q', 2), '丙': None, '丁': ('R', 1)}[title]
    assert store.relabel(classify, 1) == 0 and asked == [], 'these rows are of version 1'
    assert store.relabel(classify, 2) == 3
    assert asked == [('甲', ('001',), 'CN', None), ('乙', ('001',), 'CN', None), ('丙', ('001',), 'CN', None),
                     ('丁', ('8-K', '8-K 2.02'), 'US', '8-K 2.02')]
    after = {row.id: row for key in (BANK, US) for row in store.notices(key)}
    assert [(row.kind, row.level) for row in after.values()] == [('W', 1), ('Q', 2), ('N', 0), ('R', 1)]
    assert {number: replace(row, kind='Q', level=2) for number, row in after.items()} == before
    store.save_notices([notice(5, title='乙')])
    assert store.relabel(classify, 2) == 0 and len(asked) == 4, 'what came after is of the new version'
    assert store.relabel(lambda *a, **k: ('Q', 2), 1) == 3, 'an older program puts its own labels back'
    assert {row['rules'] for row in store._read('SELECT rules FROM facts_events')} == {1}


# -- figures ----------------------------------------------------------------------------------------------------------------------

def test_two_versions_of_a_figure_stand_side_by_side():
    """G6: stored untouched as +17.2 %, touched by the source two days later."""
    assert store.save_figures([figure()]) == 1
    before = store.figures(BANK)
    assert store.save_figures([figure(), figure(touched='2026-10-30')]) == 0, 'the same numbers are the same version'
    assert store.figures(BANK) == before
    assert store.save_figures([figure('104', '21.9', 'later', touched='2026-08-31'), figure()]) == 1
    assert store.save_figures([figure('100', '17.2', 'later', touched='2026-10-30')]) == 1, 'touched, with the first numbers'
    assert [(row.grade, row.value, row.growth, row.touched_on) for row in store.figures(BANK)] == [
        ('untouched', '100', '17.2', '2026-08-29'), ('later', '104', '21.9', '2026-08-31'), ('later', '100', '17.2', '2026-10-30')]


def test_a_figure_is_one_number_of_one_report():
    rows = [figure(), figure(metric='profit'), figure(end='2025-06-30'), figure(key=HK), figure(growth=None), figure(value=None)]
    assert store.save_figures(rows) == 6 and store.save_figures(rows) == 0
    assert len(store.figures(BANK)) == 5 and len(store.figures(HK)) == 1 and store.figures(US) == []
    stored = store.figures(HK)[0]
    assert replace(stored, id=None, seen_at=None) == rows[3] and stored.seen_at


def test_numbers_are_compared_as_numbers_and_kept_as_given():
    assert store.save_figures([figure('100.50', '+5.10'), figure('100.5', '5.1'), figure('1.005E2', '5.1')]) == 1
    [row] = store.figures(BANK)
    assert (row.value, row.growth) == ('100.50', '+5.10')
    assert store.save_figures([figure('17761364917.53'), figure('17761364917.54')]) == 2, 'no rounding'


@pytest.mark.parametrize('wrong', [{'value': 17.2}, {'value': 'NaN'}, {'growth': '12 %'}, {'growth': ''}, {'last_year': 'Infinity'}, {'last_year': '1,000'},
                                   {'period_end': '2026'}, {'touched_on': None}, {'key': 'HKG:291'}, {'published_at': '2026-08-28 20:14'}])
def test_a_figure_that_is_no_number_or_has_no_day_is_refused(wrong):
    with pytest.raises((ValueError, TypeError)):
        store.save_figures([figure('1'), replace(figure('2'), **wrong)])
    assert store.figures(BANK) == []


def test_a_macro_series_has_a_key_of_its_own():
    assert store.save_figures([figure(key='CN:RETAIL', metric='value')]) == 1 and len(store.figures('CN:RETAIL')) == 1


# -- results days -----------------------------------------------------------------------------------------------------------------

def test_a_booked_day_and_the_one_it_was_before():
    assert store.save_day(booked('2027-03-27')) and not store.save_day(booked('2027-03-27'))
    day, before, unread = store.next_day(BANK, '2027-01-28')
    assert (day.day, day.period_end, day.sure, before, unread) == ('2027-03-27', '2026-12-31', 'booked', None, None)
    assert store.save_day(booked('2027-04-15', source_id='change1'))
    assert [(day.day, before) for day, before, _ in [store.next_day(BANK, '2027-01-28')]] == [('2027-04-15', '2027-03-27')]
    assert store.save_day(booked('2027-04-20', source_id='change2'))
    assert store.next_day(BANK, date(2027, 1, 28))[:2] == (replace(booked('2027-04-20', source_id='change2'), seen_at=store.next_day(BANK, '2027-01-28')[0].seen_at),
                                                          '2027-03-27'), '原来约 names the first booking'
    assert store.save_day(booked('2027-03-27', source_id='change3')), 'back to the first day: a version of its own'
    assert [(day.day, before) for day, before, _ in [store.next_day(BANK, '2027-01-28')]] == [('2027-03-27', None)]


def test_a_booked_day_counts_up_to_the_day_itself_and_until_the_report_is_out():
    store.save_day(booked('2027-03-27'))
    ask = lambda today: (store.next_day(BANK, today)[0] or booked('-')).day
    assert ask('2027-03-27') == '2027-03-27' and ask('2027-03-28') == '-'
    store.save_day(booked('2027-03-27', sure='published'))
    assert ask('2027-03-27') == ask('2027-01-01') == '-'


def test_a_report_that_came_out_the_evening_before_is_not_announced_again_for_today():
    store.save_day(booked('2027-03-27'))
    store.save_day(booked('2027-04-28', '2027-03-31'))
    ask = lambda: store.next_day(BANK, '2027-03-27')[0].day
    report = notice(2, '2027-03-26T20:14:00+08:00', title='2026年年度报告', codes=(FULL_YEAR,), kind='R', level=1)
    store.save_notices([replace(report, source_id='AN3', kind='R', level=2), replace(report, source_id='AN4', codes=('001001001002001',)),
                        replace(report, source_id='AN5', published_at='2027-03-16T20:00:00+08:00', published_on='2027-03-16')])
    assert ask() == '2027-03-27', 'the summary, another report, and a corrected report of last year ten days ago are not it'
    store.save_notices([report])
    assert ask() == '2027-04-28', 'both of one evening stay apart: the first quarter is still to come'


def test_an_annual_report_of_last_year_corrected_in_january_does_not_take_the_booked_day_away():
    store.save_day(booked('2027-01-07'))
    store.save_notices([notice(2, '2026-12-30T20:00:00+08:00', codes=(FULL_YEAR,), kind='R', level=1)])
    assert store.next_day(BANK, '2027-01-04')[0].day == '2027-01-07', 'published before the period had ended'


def test_a_board_notice_is_unread_until_its_text_gave_a_day():
    board(1, '2027-01-20T17:00:00+08:00')
    assert store.next_day(HK, '2027-01-28')[:2] == (None, None) and store.next_day(HK, '2027-01-28')[2].source_id == 'AN1'
    store.save_day(ResultsDay(HK, None, '2027-02-03', 'announced', SOURCE_NOTICES, 'AN1'))
    day, before, unread = store.next_day(HK, '2027-01-28')
    assert (day.day, day.sure, day.source_id, before, unread) == ('2027-02-03', 'announced', 'AN1', None, None)
    assert store.next_day(HK, '2027-02-03')[0].day == '2027-02-03' and store.next_day(HK, '2027-02-04') == (None, None, None)
    store.save_notices([notice(2, '2027-02-03T12:19:00+08:00', key=HK, title='中期业绩公告', kind='R', level=1)])
    assert store.next_day(HK, '2027-02-03') == (None, None, None), 'the results are out'


def test_a_notice_whose_day_was_never_read_ends_with_the_results_or_after_120_days():
    board(1, '2025-12-23T18:39:00+08:00')
    assert store.next_day(HK, '2026-03-18')[2], '85 days to the results: as long as the longest in the lists tried, nearly'
    assert store.next_day(HK, '2026-04-22')[2] and not store.next_day(HK, '2026-04-23')[2]
    store.save_notices([notice(2, '2026-03-18T16:31:00+08:00', key=HK, kind='R', level=2)])
    assert store.next_day(HK, '2026-03-19')[2], 'only results at level 1 are the results'
    store.save_notices([notice(3, '2026-03-18T16:31:00+08:00', key=HK, kind='R', level=1)])
    assert store.next_day(HK, '2026-03-19') == (None, None, None)
    board(4, '2026-03-23T17:45:00+08:00')
    assert store.next_day(HK, '2026-03-24')[2].source_id == 'AN4', 'the next one is a new one'


def test_the_newest_board_notice_counts_and_one_not_read_yet_says_so():
    board(1, '2027-03-10T17:00:00+08:00', '2027-03-26')
    board(2, '2027-03-18T19:00:00+08:00')
    assert store.next_day(HK, '2027-03-19')[0] is None and store.next_day(HK, '2027-03-19')[2].source_id == 'AN2'
    store.save_day(ResultsDay(HK, None, '2027-04-16', 'announced', SOURCE_NOTICES, 'AN2'))
    day, before, unread = store.next_day(HK, '2027-03-19')
    assert (day.day, before, unread) == ('2027-04-16', '2027-03-26', None)


def test_the_day_of_an_earlier_meeting_is_not_the_day_before_the_change():
    board(1, '2026-11-02T17:00:00+08:00', '2026-11-18')
    board(2, '2027-03-10T17:00:00+08:00', '2027-03-26')
    assert store.next_day(HK, '2027-03-19')[1] is None


def test_texts_read_in_another_order_than_they_came_out_change_nothing():
    for number, at in ((2, '2027-03-18T19:00:00+08:00'), (1, '2027-03-10T17:00:00+08:00')):
        board(number, at)
    for number, day in ((2, '2027-04-16'), (1, '2027-03-26')):
        store.save_day(ResultsDay(HK, None, day, 'announced', SOURCE_NOTICES, f'AN{number}'))
    assert store.next_day(HK, '2027-03-19')[0].day == '2027-04-16'


def test_a_day_whose_notice_is_not_stored_counts_too():
    with desk_store.pinned_now(EVENING):
        store.save_day(ResultsDay(HK, None, '2027-02-03', 'announced', SOURCE_NOTICES, 'AN7'))
    assert store.next_day(HK, '2027-01-28')[0].day == '2027-02-03'
    board(8, '2027-01-20T17:00:00+08:00')
    assert store.next_day(HK, '2027-01-28')[2].source_id == 'AN8', 'its place is the day it was seen: this one is newer'


def test_a_day_has_a_known_certainty_and_a_listing():
    with pytest.raises(sqlite3.IntegrityError):
        store.save_day(booked('2027-03-27', sure='perhaps'))
    for wrong in (booked('2027-3-27'), booked('2027-03-27', key='600036'), booked('2027-03-27', period='2026')):
        with pytest.raises(ValueError):
            store.save_day(wrong)


# -- texts ------------------------------------------------------------------------------------------------------------------------

def test_a_text_is_kept_as_it_was_read_first():
    text = '董事会会议将于二零二七年二月三日举行\n' * 400
    store.save_page('AN1', 1, 2, text)
    store.save_page('AN1', 1, 2, '另一份')
    store.save_page('AN1', 2, None, '')
    assert store.page('AN1', 1) == text and store.page('AN1', 2) == '' and store.page('AN1', 3) is None and store.page('AN2', 1) is None
    assert len(content('facts_pages')[0][4]) < len(text.encode()) / 20


# -- how far the lists are complete -----------------------------------------------------------------------------------------------

def cover(**attempt):
    store.save_cover(BANK, SOURCE_NOTICES, **attempt)
    row = store.covers()[BANK, SOURCE_NOTICES]
    return row.first_day, row.last_day


def test_the_last_day_moves_only_after_a_complete_answer_and_only_forward():
    with desk_store.pinned_now(EVENING):
        assert cover(ok=False, first='2023-12-26', last='2026-12-26', problem='数据源连接失败') == (None, None)
    row = store.covers()[BANK, SOURCE_NOTICES]
    assert (row.checked_at, row.last_ok, row.problem) == ('2026-12-26T13:40:00+00:00', None, '数据源连接失败')
    with desk_store.pinned_now(EVENING + timedelta(hours=1)):
        assert cover(ok=True, first='2023-12-26', last='2026-12-26', waiting=2) == ('2023-12-26', '2026-12-26')
    row = store.covers()[BANK, SOURCE_NOTICES]
    assert (row.last_ok, row.problem, row.waiting) == (row.checked_at, None, 2)
    with desk_store.pinned_now(EVENING + timedelta(hours=9)):
        assert cover(ok=False, last='2026-12-27', problem='数据源返回的数据无法解析') == ('2023-12-26', '2026-12-26')
    row = store.covers()[BANK, SOURCE_NOTICES]
    assert (row.last_ok, row.checked_at, row.waiting) == ('2026-12-26T14:40:00+00:00', '2026-12-26T22:40:00+00:00', 0)
    assert cover(ok=True, first='2026-12-20', last='2026-12-24') == ('2023-12-26', '2026-12-26'), 'an older answer moves nothing back'
    assert cover(ok=True, last='2026-12-28') == ('2023-12-26', '2026-12-28')
    assert cover(ok=True) == ('2023-12-26', '2026-12-28'), 'a list without days: only the moment'


def test_a_list_is_never_called_complete_over_a_hole():
    assert cover(ok=True, first='2026-06-01', last='2026-08-01') == ('2026-06-01', '2026-08-01')
    assert cover(ok=True, first='2026-08-02', last='2026-08-20') == ('2026-06-01', '2026-08-20'), 'the next day joins'
    assert cover(ok=True, first='2026-08-22', last='2026-10-01') == ('2026-08-22', '2026-10-01'), 'the 21st is missing: it begins anew'
    assert cover(ok=True, first='2026-01-01', last='2026-08-20') == ('2026-08-22', '2026-10-01'), 'older days that do not reach it'
    assert cover(ok=True, first='2026-01-01', last='2026-08-21') == ('2026-01-01', '2026-10-01'), 'filled backwards'
    with pytest.raises(ValueError):
        cover(ok=True, first='2026-08-21', last='2026-08-20')


def test_whatever_the_order_of_the_answers_every_day_called_complete_was_in_one():
    dice, start = random.Random(5), date(2026, 1, 1)
    day = lambda number: (start + timedelta(days=number)).isoformat()
    for case in range(30):
        complete, key, reached = set(), f'NYSE:C{case}', None
        for _ in range(12):
            first = dice.randrange(60)
            last, ok = first + dice.randrange(15), dice.random() < 0.7
            store.save_cover(key, SOURCE_NOTICES, first=day(first), last=day(last), ok=ok, problem=None if ok else 'x')
            complete |= set(range(first, last + 1)) if ok else set()
            row = store.covers([key])[key, SOURCE_NOTICES]
            if not complete:
                assert (row.first_day, row.last_day) == (None, None)
                continue
            begins, ends = ((date.fromisoformat(value) - start).days for value in (row.first_day, row.last_day))
            assert set(range(begins, ends + 1)) <= complete, 'no day is claimed that no complete answer had'
            assert ends == max(complete) and (reached is None or ends >= reached)
            reached = ends


def test_covers_of_some_listings_and_sources():
    for key, source in ((BANK, SOURCE_NOTICES), (BANK, SOURCE_FIGURES), (HK, SOURCE_NOTICES)):
        store.save_cover(key, source, last='2026-12-26', ok=True)
    assert set(store.covers()) == {(BANK, SOURCE_NOTICES), (BANK, SOURCE_FIGURES), (HK, SOURCE_NOTICES)}
    assert set(store.covers([HK, US])) == {(HK, SOURCE_NOTICES)} and store.covers([]) == {} and store.covers([US]) == {}


# -- his answer -------------------------------------------------------------------------------------------------------------------

def test_his_last_answer_counts_and_the_ones_before_stay():
    store.say_us_days('长期账户', 'new_york')
    store.say_us_days('短线账户', 'shanghai')
    store.say_us_days('长期账户', 'shanghai')
    assert store.us_days() == {'长期账户': 'shanghai', '短线账户': 'shanghai'} and len(content('facts_said')) == 3
    with pytest.raises(ValueError):
        store.say_us_days('长期账户', 'utc')


# -- several at once --------------------------------------------------------------------------------------------------------------

def test_two_runs_at_the_same_time_store_every_announcement_once():
    rows = [notice(number) for number in range(40)]
    with ThreadPoolExecutor(4) as pool:
        new = list(pool.map(store.save_notices, [rows, rows[::-1], rows[10:], rows[:30]]))
    assert sorted(row.source_id for part in new for row in part) == sorted(row.source_id for row in rows)
    assert len(store.notices(BANK)) == 40


def test_the_schema_is_that_of_the_design():
    fill()
    with desk_store.connect() as db:
        tables = {name: [row['name'] for row in db.execute(f'PRAGMA table_info({name})')] for name in TABLES}
        assert json.loads(db.execute('SELECT codes FROM facts_events').fetchone()[0]) == ['001']
    assert tables == {
        'facts_events': 'id key source source_id title codes form published_at published_on formal_on seen_at kind level rules'.split(),
        'facts_figures': 'id key metric period_start period_end value last_year growth unit published_at published_on seen_at grade source source_id touched_on reader'.split(),
        'facts_days': 'id key period_end day sure source source_id seen_at'.split(), 'facts_pages': 'source_id page pages seen_at body'.split(),
        'facts_cover': 'key source first_day last_day checked_at last_ok problem waiting'.split(), 'facts_said': 'id account us_days said_at'.split()}
