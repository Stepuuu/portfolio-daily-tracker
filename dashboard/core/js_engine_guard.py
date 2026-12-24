"""No process of the application starts a JavaScript engine.

akshare decodes some answers (Sina's daily bars, 同花顺, 巨潮) by running the site's own program in V8, through
``py_mini_racer``. That library is native code: started from several worker threads it has ended the backend with a
segmentation fault, and with it the booking, the alerts and the site. No ``except`` catches that.

``install()`` puts a stand-in in the place of ``py_mini_racer`` before akshare is imported. ``import py_mini_racer`` works,
as akshare does it at the top of many modules; starting an engine raises ``JavaScriptRefused``, an ordinary error that the
callers handle like a source that does not answer. ``core/__init__.py`` installs it, so it holds for every process that
imports ``core``, extensions included. The functions the application itself uses need no engine
(``tests/test_no_js_engine.py`` follows their calls inside akshare); this is for the one somebody adds later.
"""
import sys
import types

ENGINE = 'py_mini_racer'
REFUSED = '这个数据接口要运行网页脚本，应用不启动脚本引擎（它会使整个进程崩溃），请换用别的数据源'
STARTS = ('MiniRacer', 'StrictMiniRacer', 'mini_racer', 'init_mini_racer')       # what starts V8 in py_mini_racer 0.14


class JavaScriptRefused(RuntimeError):
    """Something asked for a JavaScript engine."""


class _Refused:
    def __init__(self, *args, **kwargs):
        raise JavaScriptRefused(REFUSED)


def install() -> None:
    """Let nobody start the engine. A package that is loaded already is changed in place, its class too: a module that did
    ``from py_mini_racer import MiniRacer`` keeps that."""
    module = sys.modules.get(ENGINE)
    if module is None:
        module = types.ModuleType(ENGINE, __doc__)
        sys.modules[ENGINE] = module
    for name in STARTS:
        if isinstance(getattr(module, name, None), type):
            getattr(module, name).__init__ = _Refused.__init__
        setattr(module, name, _Refused)
