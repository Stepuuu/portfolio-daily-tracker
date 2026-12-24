"""``--language en`` of the demo generators: the same invented portfolio, with English names and notes.

The Chinese demo stays the default and stays as it was; the English one holds no Chinese but what the application itself
wrote (notifications, briefs, the notes of a plan's own rules), which an English page translates when it shows it.
"""
import json
import re
import sqlite3
import sys
from datetime import date
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'engine' / 'scripts'), str(ROOT / 'dashboard')]

import create_demo as small                  # noqa: E402
import create_large_demo as large            # noqa: E402
from core import demo_seed, demo_words       # noqa: E402

TODAY = date(2026, 11, 17)
CHINESE = re.compile('[\u3000-\u303f\u3400-\u9fff\uff00-\uffef]')
#: What a person wrote, by table: (columns that must be English).
WRITTEN = {
    'ledger.sqlite3': {'events': ('payload',)},
    'desk.sqlite3': {'watchlist': ('note', 'name'), 'plans': ('account', 'thesis', 'invalidation'), 'proposals': ('payload',)},
}


def written(directory):
    """Every text the generator's owner "wrote", as ``place: text``."""
    found = []
    for path in [directory / 'config.json', directory / 'fake_quotes.json', *sorted((directory / 'holdings').glob('*.json'))]:
        found.append(f'{path.name}: {path.read_text(encoding="utf-8")}')
    for file, tables in WRITTEN.items():
        with sqlite3.connect(directory / file) as db:
            names = {row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            for table, columns in tables.items():
                if table not in names:
                    continue
                have = [row[1] for row in db.execute(f'PRAGMA table_info("{table}")')]
                assert set(columns) <= set(have), (table, have)
                for row in db.execute(f'SELECT {", ".join(columns)} FROM "{table}"'):
                    found += [f'{table}: {value}' for value in row if value]
    return found


@pytest.fixture(scope='module')
def demos(tmp_path_factory):
    out = tmp_path_factory.mktemp('demos')
    for language in demo_words.LANGUAGES:
        small.create_demo(out / language, ledger=True, today=TODAY, language=language)
    return out


def test_the_english_demo_has_no_chinese_that_a_person_wrote(demos):
    assert [text[:120] for text in written(demos / 'en') if CHINESE.search(text)] == []
    with sqlite3.connect(demos / 'en' / 'desk.sqlite3') as db:
        own = [row[0] for row in db.execute("SELECT note FROM alert_rules WHERE source='manual'")]
    assert own and not [note for note in own if CHINESE.search(note)]


def test_only_the_words_differ(demos):
    """Accounts, quantities, prices and dates are those of the Chinese demo."""
    for path in sorted((demos / 'zh').rglob('*.json')):
        other = json.loads((demos / 'en' / path.relative_to(demos / 'zh')).read_text(encoding='utf-8'))
        assert demo_words.english(json.loads(path.read_text(encoding='utf-8'))) == {k: v for k, v in other.items() if k != 'language'}, path.name


def test_the_large_demo_in_english(tmp_path):
    made = large.create_large_demo(tmp_path / 'tour', TODAY, 'en')
    assert made['rows'] == large.ROWS and large.LONG == '长持账户', 'the module speaks Chinese again afterwards'
    assert [text[:120] for text in written(tmp_path / 'tour') if CHINESE.search(text)] == []
    assert json.loads((tmp_path / 'tour' / 'demo.json').read_text(encoding='utf-8'))['language'] == 'en'
    assert set(json.loads((tmp_path / 'tour' / 'config.json').read_text(encoding='utf-8'))['groups']) == {'Core holdings', 'Swing trades'}


def test_every_word_is_used_and_english():
    sources = ''.join(Path(module.__file__).read_text(encoding='utf-8') for module in (small, large, demo_seed))
    assert [text for text in demo_words.ENGLISH if text != demo_words.NOTE and text not in sources] == []
    assert [text for text in demo_words.ENGLISH.values() if CHINESE.search(text)] == []
    with pytest.raises(ValueError):
        demo_words.words('fr')


def test_a_refresh_keeps_the_language_it_was_made_in(tmp_path):
    demo = tmp_path / 'demo'
    options = {'ledger': True, 'today': TODAY}
    assert small.refresh_demo(demo, **options, language='en') == 'created'
    assert small.foreign_content(demo) is None
    assert small.refresh_demo(demo, **options, language='en') == 'kept'
    assert small.refresh_demo(demo, **options) == 'rebuilt', 'asked for in Chinese'
    assert set(json.loads((demo / 'config.json').read_text(encoding='utf-8'))['groups']) == small.DEMO_ACCOUNTS
    assert 'language' not in json.loads((demo / 'demo.json').read_text(encoding='utf-8'))


def test_a_refresh_refuses_an_english_demo_with_something_of_ones_own(demos, tmp_path):
    import shutil
    demo = tmp_path / 'demo'
    shutil.copytree(demos / 'en', demo)
    with sqlite3.connect(demo / 'desk.sqlite3') as db:
        db.execute("UPDATE watchlist SET note='mine'")
    with pytest.raises(small.NotOnlyTheDemo):
        small.refresh_demo(demo, ledger=True, today=TODAY)
    assert (demo / 'desk.sqlite3').is_file()
