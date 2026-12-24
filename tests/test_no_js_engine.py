"""No path of the application starts a JavaScript engine (``core.js_engine_guard`` says why).

Three nets: the akshare functions the code names are followed, call by call, inside the installed akshare; the engine is
replaced in every process that imports ``core``; and the index routes answer with Eastmoney refusing while the engine is a
trap."""
import ast
import inspect
from pathlib import Path
import subprocess
import sys
import types

import httpx
import pytest
from fastapi.testclient import TestClient

from core import js_engine_guard

ROOT = Path(__file__).resolve().parents[1]
ENGINES = {'py_mini_racer', 'mini_racer', 'execjs', 'js2py', 'quickjs', 'dukpy'}


@pytest.fixture(scope='module')
def akshare():
    return pytest.importorskip('akshare')


def used_functions(akshare):
    """Every akshare function the code names: as an attribute (``ak.name``) or as a text (``getattr(ak, 'name')``)."""
    found = {}
    for folder in ('dashboard', 'engine', 'openclaw', 'scripts'):
        for path in (ROOT / folder).rglob('*.py'):
            if 'node_modules' in path.parts:
                continue
            for node in ast.walk(ast.parse(path.read_text(encoding='utf-8'))):
                name = node.attr if isinstance(node, ast.Attribute) else node.value if isinstance(node, ast.Constant) else None
                function = getattr(akshare, name, None) if isinstance(name, str) and name.isidentifier() else None
                if inspect.isfunction(inspect.unwrap(function)) if callable(function) else False:
                    found.setdefault(name, path.relative_to(ROOT).as_posix())
    return found


def engine_paths(function):
    """How ``function`` reaches a JavaScript engine: ``[(name, name, ..., engine)]``, following every akshare function, class
    and module it names, in nested functions too."""
    paths, seen, todo = [], set(), [(function, (function.__name__,))]
    while todo:
        found, path = todo.pop()
        found = inspect.unwrap(found)
        if inspect.isclass(found):
            todo += [(getattr(member, '__func__', member), (*path, name)) for name, member in vars(found).items() if callable(member)]
            continue
        code = getattr(found, '__code__', None)
        if code is None or code in seen:
            continue
        seen.add(code)
        names, codes = set(), [code]
        while codes:
            inner = codes.pop()
            names |= set(inner.co_names)
            codes += [constant for constant in inner.co_consts if isinstance(constant, types.CodeType)]
        known = found.__globals__
        modules = [known[name] for name in names if isinstance(known.get(name), types.ModuleType)]
        for name in names:
            if name.partition('.')[0] in ENGINES or name == 'MiniRacer':
                paths.append((*path, name))
                continue
            for value in [known.get(name)] + [getattr(module, name, None) for module in modules]:
                home = getattr(value, '__name__' if isinstance(value, types.ModuleType) else '__module__', None) or ''
                if home.partition('.')[0] in ENGINES:
                    paths.append((*path, name))
                elif callable(value) and home.partition('.')[0] == 'akshare':
                    todo.append((value, (*path, name)))
    return paths


def test_no_akshare_function_in_use_reaches_a_javascript_engine(akshare):
    used = used_functions(akshare)
    assert {'stock_zh_a_hist_tx', 'fund_etf_hist_em', 'stock_info_a_code_name', 'stock_news_em', 'stock_zh_a_spot_em'} <= set(used), (
        'the search must find what is certainly used')
    reached = {name: engine_paths(getattr(akshare, name)) for name in used}
    assert not {f'{used[name]}: {name}': paths for name, paths in reached.items() if paths}


def test_the_search_finds_an_engine_where_there_is_one(akshare):
    """Sina's index bars start it themselves, 同花顺's lists through a helper."""
    known = [name for name in ('index_zh_daily_sina', 'stock_cyq_em', 'stock_board_concept_index_ths') if hasattr(akshare, name)]
    assert known and all(engine_paths(getattr(akshare, name)) for name in known)


def test_a_process_with_the_application_cannot_start_the_engine(akshare):
    """In a process of its own: importing akshare works, starting the engine is an ordinary error, the library stays out."""
    script = ('import core, akshare, py_mini_racer\n'
              'for name in ("MiniRacer", "StrictMiniRacer", "mini_racer", "init_mini_racer"):\n'
              '    try:\n'
              '        getattr(py_mini_racer, name)()\n'
              '    except core.js_engine_guard.JavaScriptRefused:\n'
              '        print("refused")\n'
              'print(any("mini_racer" in str(getattr(module, "__file__", "")) for module in list(__import__("sys").modules.values())))\n')
    done = subprocess.run([sys.executable, '-c', script], cwd=ROOT / 'dashboard', capture_output=True, text=True, timeout=120)
    assert done.stdout.split() == ['refused'] * 4 + ['False'], done.stderr[-2000:]


def test_an_engine_that_is_loaded_already_is_disarmed(monkeypatch):
    loaded = types.ModuleType('py_mini_racer')
    imported = loaded.MiniRacer = type('MiniRacer', (), {})              # what ``from py_mini_racer import MiniRacer`` keeps
    monkeypatch.setitem(sys.modules, 'py_mini_racer', loaded)
    js_engine_guard.install()
    for engine in (loaded.MiniRacer, imported):
        with pytest.raises(js_engine_guard.JavaScriptRefused):
            engine()


# -- the index, with Eastmoney refusing ------------------------------------------------------------------

@pytest.fixture
def world(tmp_path, monkeypatch):
    """The real loader and routes; Eastmoney drops every connection, Tencent answers, the engine is a trap."""
    from backtesting.data import loader
    from core.market import closes, tencent_bars
    from core.market.bars import set_bar_source
    from core.market.runtime import set_market_runtime
    from tests.test_portfolio_days import group, held, row, write_history, write_snapshot
    from tests.test_tencent_bars import Server, row as bar, weekdays
    state = types.SimpleNamespace(engine=[], eastmoney=0)

    class Trap:
        def __init__(self, *args, **kwargs):
            state.engine.append('started')
            raise AssertionError('the JavaScript engine was started')
    trap = types.ModuleType('py_mini_racer')
    trap.MiniRacer = Trap
    monkeypatch.setitem(sys.modules, 'py_mini_racer', trap)

    def refused(*args, **kwargs):
        state.eastmoney += 1
        raise ConnectionError('Remote end closed connection without response')
    monkeypatch.setattr('requests.sessions.Session.request', refused)
    server, real = Server([bar(day) for day in weekdays('2025-01-01', '2026-12-23')]), tencent_bars.open_client
    monkeypatch.setattr(tencent_bars, 'open_client', lambda **options: real(**{**options, 'transport': server.transport}))
    portfolio, work = tmp_path / 'portfolio', tmp_path / 'work'
    portfolio.mkdir(), work.mkdir()
    days = ('2026-12-01', '2026-12-02', '2026-12-03')
    write_history(portfolio, *(row(day, 1000 + number, 1000) for number, day in enumerate(days)))
    for day in days:
        write_snapshot(portfolio, day, {'Main': group(held('SHA:T60001', 100, 10))})
    for name in ('TRACKER_DEMO_MODE', 'TRACKER_QUOTE_SOURCE', 'TRACKER_LAB_ONLY', 'TRACKER_EXTENSIONS'):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv('PORTFOLIO_DIR', str(portfolio))
    monkeypatch.chdir(work)
    import backend.main as main
    closes.forget(), set_bar_source(None), set_market_runtime(None), loader.EASTMONEY_PAUSE.reset()
    state.client = TestClient(main.app, base_url='http://127.0.0.1')
    yield state
    closes.forget(), set_bar_source(None), set_market_runtime(None), loader.EASTMONEY_PAUSE.reset()


def test_the_index_routes_answer_without_eastmoney_and_without_an_engine(world, akshare):
    line = world.client.get('/api/tracker/benchmark', params={'ticker': 'IDX:000300'}).json()
    assert line['reason'] is None and line['source'] == '腾讯财经' and line['demo'] is False
    assert [point['session'] for point in line['points']] == ['2026-12-01', '2026-12-02', '2026-12-03']
    page = world.client.get('/api/market/bars', params={'ticker': 'IDX:399006', 'days': 60})
    assert page.status_code == 200, page.text
    assert page.json()['source'].endswith('（腾讯财经）') and len(page.json()['bars']) == 60
    assert world.eastmoney and world.engine == []
