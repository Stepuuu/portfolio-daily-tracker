"""Every relative link, anchor and picture in the documents exists, and the documents kept in two languages have the
same sections in the same order."""
import re
from pathlib import Path
from urllib.parse import unquote

import pytest

ROOT = Path(__file__).resolve().parents[1]
SKIPPED = {'node_modules', '.venv', 'venv', '.demo', '.runtime', '.git'}
FENCE = re.compile(r'^(```|~~~).*?^\1[^\S\n]*$', re.M | re.S)
LINK = re.compile(r'(?<!\\)\]\(\s*<?([^)\s>]+)>?(?:\s+"[^"]*")?\s*\)|\b(?:src|srcset|href)="([^"]+)"')
PAIRS = [('README.md', 'README_CN.md'), ('docs/FULL_GUIDE.md', 'docs/FULL_GUIDE_CN.md'),
         ('docs/CONFIGURATION.md', 'docs/CONFIGURATION_CN.md'), ('docs/LIMITATIONS.md', 'docs/LIMITATIONS_CN.md')]


def documents():
    return sorted(path for path in ROOT.rglob('*.md') if not SKIPPED & set(path.relative_to(ROOT).parts))


def prose(path):
    """The text without fenced blocks, whose ``#`` lines are comments and whose brackets are not links."""
    return FENCE.sub('', path.read_text(encoding='utf-8'))


def headings(path):
    return [(len(marks), text.strip()) for marks, text in re.findall(r'^(#{1,6})\s+(.+?)\s*#*$', prose(path), re.M)]


def anchors(path):
    """GitHub's: lower case, punctuation dropped, spaces to hyphens, and a number after a name used before."""
    seen, found = {}, set()
    for _, text in headings(path):
        text = re.sub(r'\[([^\]]*)\]\([^)]*\)', r'\1', text).replace('`', '').replace('*', '')
        name = re.sub(r'[^\w\- ]', '', text.lower()).replace(' ', '-')
        count = seen[name] = seen.get(name, -1) + 1
        found.add(f'{name}-{count}' if count else name)
    return found | set(re.findall(r'<a (?:id|name)="([^"]+)"', prose(path)))


def broken(path):
    for match in LINK.finditer(re.sub(r'`[^`\n]*`', '', prose(path))):
        link = match.group(1) or match.group(2)
        if re.match(r'[a-z][a-z0-9+.-]*:', link):
            continue
        name, _, anchor = unquote(link).partition('#')
        target = (path.parent / name).resolve() if name else path
        if not target.exists():
            yield f'{path.relative_to(ROOT)}: {link}: no such file'
        elif anchor and target.suffix == '.md' and anchor not in anchors(target):
            yield f'{path.relative_to(ROOT)}: {link}: no such heading'


def test_every_link_and_picture_exists():
    files = documents()
    assert ROOT / 'README.md' in files and len(files) > 15
    assert [problem for path in files for problem in broken(path)] == []


@pytest.mark.parametrize('english, chinese', PAIRS)
def test_both_languages_have_the_same_sections(english, chinese):
    assert [level for level, _ in headings(ROOT / english)] == [level for level, _ in headings(ROOT / chinese)]


def test_a_missing_heading_and_a_missing_file_are_found(tmp_path, monkeypatch):
    monkeypatch.setitem(globals(), 'ROOT', tmp_path)
    (tmp_path / 'a.md').write_text('# One, two: `three`\n```\n# not a heading\n[x](nowhere.md)\n```\n[a](#one-two-three) '
                                   '[b](#not-a-heading) [c](gone.md) ![d](gone.png) [e](https://example.com/#x)\n')
    assert list(broken(tmp_path / 'a.md')) == ['a.md: #not-a-heading: no such heading', 'a.md: gone.md: no such file',
                                               'a.md: gone.png: no such file']
