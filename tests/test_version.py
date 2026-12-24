"""One version: the backend, the web application, its lock file and the changelog agree."""
import json
from pathlib import Path
import re

from core.version import VERSION

ROOT = Path(__file__).resolve().parents[1]


def test_every_place_that_states_the_version_states_the_same():
    package = json.loads((ROOT / 'dashboard/frontend/package.json').read_text(encoding='utf-8'))
    lock = json.loads((ROOT / 'dashboard/frontend/package-lock.json').read_text(encoding='utf-8'))
    newest = re.search(r'^## (\d+\.\d+\.\d+)\b', (ROOT / 'CHANGELOG.md').read_text(encoding='utf-8'), re.M).group(1)
    assert {package['version'], lock['version'], lock['packages']['']['version'], newest} == {VERSION}


def test_the_version_is_written_only_once_in_the_backend():
    stated = [path.relative_to(ROOT).as_posix() for path in (ROOT / 'dashboard').rglob('*.py')
              if 'node_modules' not in path.parts and re.search(r"""(?<!ENGINE_)version["']?\s*[=:]\s*["']\d+\.\d+\.\d+["']""", path.read_text(encoding='utf-8'), re.I)]
    assert stated == ['dashboard/core/version.py']
