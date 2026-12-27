"""What is stored of the standing rule (core/my_rule/store.py): versions and answers are only added to, readings create nothing."""
import sqlite3
from dataclasses import replace
from datetime import datetime

import pytest

from core import desk_store
from core.market.calendar import SHANGHAI
from core.my_rule import store
from core.my_rule.store import Told

RULE = {'version': 2, 'entry': {'rule': 'always'}, 'exits': [], 'stop_pct': 8}
STARTS = {'a_share': '2026-03-02', 'hk': '2026-03-02', 'us': '2026-03-02'}
SUNDAY = datetime(2026, 3, 1, 20, 14, 5, tzinfo=SHANGHAI)


@pytest.fixture(autouse=True)
def folder(tmp_path, monkeypatch):
    monkeypatch.setenv('PORTFOLIO_DIR', str(tmp_path))
    return tmp_path


def added(**more):
    return store.add_version(**{'confirmed_at': SUNDAY, 'starts': STARTS, 'origin': 'ready', 'name': '亏 8% 就走', 'rule': RULE, 'source': 'ready:stop_8', **more})


def test_reading_before_anything_is_stored_creates_no_file(folder):
    assert (store.versions(), store.told(), store.answers()) == ([], {}, {})
    assert list(folder.iterdir()) == []


def test_a_version_is_a_copy_with_all_that_he_confirmed():
    number = added(accounts_out=['研究账户'], tickers_out=['HKG:00700'], warnings=[{'code': 'few', 'text': '…'}])
    added(rule=None, origin='stop', name=None, source=None)
    first, stopped = store.versions()
    assert (first.id, first.confirmed_at, first.name, first.rule, first.origin, first.source) == (
        number, '2026-03-01T20:14:05+08:00', '亏 8% 就走', RULE, 'ready', 'ready:stop_8')
    assert (first.starts, first.accounts_out, first.tickers_out, first.warnings) == (STARTS, ('研究账户',), ('HKG:00700',), ({'code': 'few', 'text': '…'},))
    assert stopped.stopped and stopped.name is None and not first.stopped


def test_a_choice_made_against_an_older_version_is_refused():
    first = added(after=0)
    with pytest.raises(store.Changed):
        added(after=0)
    assert added(after=first) == first + 1
    with pytest.raises(ValueError):
        added(rule=None)
    with pytest.raises(ValueError):
        added(confirmed_at=datetime(2026, 3, 1, 20))


def test_versions_and_answers_can_neither_be_changed_nor_deleted():
    added()
    store.add_answer('ask:1', 'ask', 'fear', {'ticker': 'SHA:600519'})
    for table in ('my_rule_versions', 'my_rule_answers'):
        for statement in (f'DELETE FROM {table}', f"UPDATE {table} SET {'name' if table.endswith('versions') else 'code'} = 'x'"):
            with pytest.raises(sqlite3.DatabaseError, match='only added to'):
                with desk_store.transaction() as db:
                    db.execute(statement)
    assert len(store.versions()) == 1 and store.answers()['ask:1'][0].code == 'fear'


def test_every_answer_is_kept_in_its_order_with_what_he_saw():
    about = {'ticker': 'SHA:609999', 'account': '长期账户', 'day': '2026-03-06', 'shares': '600', 'to': '2026-03-10', 'close': '9.1'}
    for code in ('hard', None, 'fear'):
        store.add_answer('ask:1', 'ask', code, about, SUNDAY)
    store.add_answer('buy:2', 'buy', 'news', {})
    found = store.answers()
    assert [(one.code, one.said_at) for one in found['ask:1']] == [(code, '2026-03-01T20:14:05+08:00') for code in ('hard', None, 'fear')]
    assert found['ask:1'][0].about == about and set(store.answers(['buy:2'])) == {'buy:2'}
    for subject, kind in (('ask:1', 'buy'), ('stock:1', 'stock')):
        with pytest.raises(ValueError):
            store.add_answer(subject, kind, 'fear', {})


def test_what_the_evenings_said_is_written_with_the_run_or_not_at_all():
    added()
    row = Told('ask:1', '长期账户', 'SHA:609999', '2026-03-06', '2026-03-06', '2026-03-06', 1, {'shares': '600'})
    with desk_store.transaction() as db:
        store.put_told(db, [row, replace(row, subject='buy:2', version_id=None, last_said={})])
    assert store.told() == {'ask:1': row, 'buy:2': replace(row, subject='buy:2', version_id=None, last_said={})}
    later = replace(row, last_on='2026-03-09', decided='2026-03-05', rested_on='2026-03-09')
    with pytest.raises(RuntimeError):
        with desk_store.transaction() as db:
            store.put_told(db, [later])
            raise RuntimeError('the run broke off')
    assert store.told()['ask:1'] == row
    with desk_store.transaction() as db:
        store.put_told(db, [later])
    assert store.told()['ask:1'] == later and later.kind == 'ask'
