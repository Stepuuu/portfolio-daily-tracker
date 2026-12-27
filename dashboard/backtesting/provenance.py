"""Where the numbers of a run come from: the strategy that ran and the code it reaches, as fingerprints for its manifest.

A rerun compares them (``compare_dependencies``) and says what is no longer the same."""
from __future__ import annotations

import hashlib
import inspect
import json
import math
import sys
import types
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from core.texts import msg


def jsonable(value):
    if isinstance(value, dict):
        return {str(k): jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [jsonable(v) for v in value]
    if isinstance(value, float) and not math.isfinite(value):
        return None
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    if hasattr(value, "item") and not isinstance(value, (bytes, bytearray)):
        try:                               # numpy scalars
            return jsonable(value.item())
        except (TypeError, ValueError):
            pass
    return str(value)


# Set by the custom strategy loader (backend/api/backtest.py) on each class of a
# custom file: the exact text it executed.
STRATEGY_SOURCE_ATTR = "__strategy_source__"


def strategy_source(cls) -> Tuple[Optional[str], bool]:
    """(source text, custom): a custom class's file as executed, else its module's source."""
    text = cls.__dict__.get(STRATEGY_SOURCE_ATTR) if hasattr(cls, "__dict__") else None
    if isinstance(text, str):
        return text, True
    module = sys.modules.get(getattr(cls, "__module__", "") or "")
    try:
        return (inspect.getsource(module), False) if module is not None else (None, False)
    except (OSError, TypeError):
        return None, False


def canonical_json(value) -> str:
    return json.dumps(jsonable(value), sort_keys=True, separators=(",", ":"), ensure_ascii=False)


# The packages whose code a strategy's signals depend on (indicator helpers, the
# strategy base class, the rule engine): fingerprinted per run (signal_dependencies).
SIGNAL_PACKAGES = ("backtesting.factors", "backtesting.strategies")


def _signal_module(name) -> bool:
    return isinstance(name, str) and any(name == package or name.startswith(package + ".")
                                         for package in SIGNAL_PACKAGES)


def _namespace_of(cls) -> Dict[str, Any]:
    """The globals of the module that defines `cls` (a custom file's namespace is not in
    sys.modules under a reliable name: a method's __globals__ is)."""
    for value in vars(cls).values():
        function = getattr(value, "__func__", value)
        namespace = getattr(function, "__globals__", None)
        if isinstance(function, types.FunctionType) and isinstance(namespace, dict):
            return namespace
    module = sys.modules.get(getattr(cls, "__module__", "") or "")
    return vars(module) if module is not None else {}


def _file_sha256(module) -> Optional[str]:
    try:
        with open(module.__file__, "rb") as handle:
            return hashlib.sha256(handle.read()).hexdigest()
    except (AttributeError, TypeError, OSError):
        return None


def signal_dependencies(cls) -> Dict[str, Optional[str]]:
    """{module name: sha256 of its source file (null: not readable)} for every module under
    SIGNAL_PACKAGES that the strategy's code reaches: the modules of its base classes,
    and every such module its own module's namespace holds (a module, or a class or
    function defined there), followed through those modules' namespaces in turn. A
    package is followed through what its __init__ binds other than submodules (which
    of those are attributes depends on what happened to be imported); a reference to
    the backtesting package itself counts as both packages. The class's own module is
    source_sha256, not listed here."""
    own = getattr(cls, "__module__", None)
    found: Dict[str, Optional[str]] = {}
    pending: List[Tuple[Dict[str, Any], bool]] = []

    def note(name) -> None:
        if not _signal_module(name) or name == own or name in found:
            return
        module = sys.modules.get(name)
        found[name] = _file_sha256(module) if module is not None else None
        if module is not None:
            pending.append((vars(module), hasattr(module, "__path__")))

    def scan(namespace: Dict[str, Any], package: bool = False) -> None:
        for value in list(namespace.values()):
            if isinstance(value, types.ModuleType):
                if package:
                    continue
                name = getattr(value, "__name__", None)
                if name == "backtesting":
                    for signal_package in SIGNAL_PACKAGES:
                        note(signal_package)
                note(name)
            elif isinstance(value, (type, types.FunctionType)):
                note(getattr(value, "__module__", None))

    for base in getattr(cls, "__mro__", ())[1:]:
        note(base.__module__)
    scan(_namespace_of(cls))
    while pending:
        scan(*pending.pop())
    return {name: found[name] for name in sorted(found)}


# Where the Python installation keeps its own modules: a module elsewhere (this project, or a
# file on the user's path) is code a custom strategy may import and change (local_dependencies).
_INSTALLED = ("site-packages", "dist-packages")


def _stdlib_dirs() -> List[Path]:
    import sysconfig
    found = []
    for key in ("stdlib", "platstdlib"):
        try:
            found.append(Path(sysconfig.get_paths()[key]).resolve())
        except (KeyError, OSError, RuntimeError, TypeError):
            continue
    return found


def _own_code_path(path) -> bool:
    """A source file outside the standard library and the installed packages."""
    try:
        path = Path(path).resolve()
    except (TypeError, OSError, RuntimeError):
        return False
    if set(_INSTALLED) & set(path.parts):
        return False
    for folder in _stdlib_dirs():
        try:
            path.relative_to(folder)
            return False
        except ValueError:
            continue
    return True


def _own_code_module(module) -> bool:
    """A module with a source file outside the standard library and the installed packages."""
    file = getattr(module, "__file__", None)
    return isinstance(file, str) and _own_code_path(file)


def _imports_of(source: str, package: Optional[str]) -> List[str]:
    """The modules a source text imports anywhere in it (also inside functions): `import a.b`
    gives a.b; `from a.b import c` gives a.b, and a.b.c when that is a module. A relative
    import is resolved against `package`; without one it stays its dotted text (no file can
    be told for it)."""
    import ast
    import importlib.util
    try:
        tree = ast.parse(source)
    except (SyntaxError, ValueError, TypeError):
        return []
    names: List[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names += [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            base = node.module or ""
            if node.level:
                relative = "." * node.level + base
                try:
                    base = importlib.util.resolve_name(relative, package) if package else ""
                except (ImportError, ValueError):
                    base = ""
                if not base:
                    names.append(relative)
                    continue
            names.append(base)
            names += [f"{base}.{alias.name}" for alias in node.names
                      if alias.name != "*" and f"{base}.{alias.name}" in sys.modules]
    return names


def _unimported_file(name: str) -> Tuple[bool, Optional[str]]:
    """(found, source file) of a module that is not imported, without importing anything:
    (False, None) when it cannot be found (or its package is not imported either)."""
    import importlib.util
    parent = name.rpartition(".")[0]
    if parent and parent not in sys.modules:
        return False, None
    try:
        spec = importlib.util.find_spec(name)
    except Exception:
        return False, None
    if spec is None:
        return False, None
    return True, (spec.origin if spec.has_location else None)


def _hash_file(path: str) -> Optional[str]:
    try:
        with open(path, "rb") as handle:
            return hashlib.sha256(handle.read()).hexdigest()
    except (OSError, TypeError):
        return None


def module_sha256(name: str) -> Optional[str]:
    """The fingerprint of a module of the application, without importing it."""
    return _hash_file(str(Path(__file__).resolve().parents[1].joinpath(*name.split(".")).with_suffix(".py")))


def local_dependencies(cls, exclude=()) -> Dict[str, Optional[str]]:
    """{module name: sha256 of its source file} of the modules outside SIGNAL_PACKAGES, the
    standard library and the installed packages (this project's own, or a file on the user's
    path) that a custom strategy's file reaches: a module (or a class or function
    defined in one) its namespace holds, followed through those modules' namespaces in turn
    (a package through what its __init__ binds other than submodules, as in
    signal_dependencies), and every module the file's own source imports anywhere, also by
    name (`from helper import ALLOCATION` leaves only the value in the namespace; such a
    module of SIGNAL_PACKAGES not in `exclude`, the dependencies, is listed here too). A module that cannot be resolved to a file (a relative import, a module that
    cannot be found) is listed with null: a rerun cannot verify it. A constant changed in a
    helper the file imports changes the strategy; the class's own module is source_sha256."""
    own = getattr(cls, "__module__", None)
    exclude = set(exclude or ())
    found: Dict[str, Optional[str]] = {}
    pending: List[Tuple[Dict[str, Any], bool]] = []

    def note(module, imported: bool = False) -> None:
        name = getattr(module, "__name__", None)
        if (not isinstance(name, str) or name == own or name in found or name == "backtesting"
                or (_signal_module(name) and (not imported or name in exclude)) or not _own_code_module(module)):
            return
        found[name] = _file_sha256(module)
        pending.append((vars(module), hasattr(module, "__path__")))

    def scan(namespace: Dict[str, Any], package: bool = False) -> None:
        for value in list(namespace.values()):
            if isinstance(value, types.ModuleType):
                if not package:
                    note(value)
            elif isinstance(value, (type, types.FunctionType)):
                module = sys.modules.get(getattr(value, "__module__", None) or "")
                if module is not None:
                    note(module)

    def imported(name: str) -> None:
        if name.startswith("."):
            found.setdefault(name, None)           # a relative import without a package
            return
        if name in found or name == own or name == "backtesting" or name in exclude:
            return
        module = sys.modules.get(name)
        if module is not None:
            note(module, imported=True)
            return
        located, path = _unimported_file(name)
        if not located:
            found[name] = None                     # imported where it never ran, and not to be found
        elif path is not None and _own_code_path(path):
            found[name] = _hash_file(path)

    scan(_namespace_of(cls))
    custom = cls.__dict__.get(STRATEGY_SOURCE_ATTR) if hasattr(cls, "__dict__") else None
    for name in _imports_of(custom, None) if isinstance(custom, str) else []:
        imported(name)
    while pending:
        scan(*pending.pop())
    return {name: found[name] for name in sorted(found)}


def compare_dependencies(saved, now: Dict[str, Optional[str]]) -> Tuple[List[str], List[str]]:
    """(changed, unknown) between a saved definition's dependencies and today's: the
    modules whose source differs (or that were added or removed), as Chinese fragments,
    and what could not be compared."""
    if not isinstance(saved, dict):
        return [], [msg("它依赖的指标和策略代码（backtesting/factors、backtesting/strategies 下的模块）")]
    changed, unknown = [], []
    for name in sorted(set(saved) | set(now)):
        path = name.replace(".", "/") + ".py"
        before, after = saved.get(name), now.get(name)
        if name not in saved:
            changed.append(msg("新增 {path}", path=path))
        elif name not in now:
            changed.append(msg("不再使用 {path}", path=path))
        elif before is None or after is None:
            unknown.append(path)
        elif before != after:
            changed.append(f"{path} {before[:8]} → {after[:8]}")
    return changed, unknown


def strategy_definition(cls, kwargs: Dict[str, Any], info: Dict[str, Any]) -> Dict[str, Any]:
    """What the strategy of a run is, for the manifest and for reruns.

    version          2 (1: without dependencies)
    kind, id         preset / strategy and its id
    class, module    the strategy class that ran
    kwargs           what engine.add_strategy received
    parameters       the strategy's parameters at the start of the run: the class
                     defaults overlaid with kwargs (what the strategy reads)
    resolved_params  the user-facing parameters after defaults (a preset's resolved
                     numbers; for a Python strategy the same as parameters)
    rule_spec        a preset run by RuleStrategy: the normalised rule spec it ran
    source           a custom strategy: the text of its file as executed (else null)
    source_sha256    sha256 of the UTF-8 source of the class's module (a custom file,
                     a built-in strategy, or strategies/rules.py for a preset); null
                     when the source cannot be read
    sha256           sha256 of canonical_json({class, parameters, source_sha256})
                     (sorted keys, no spaces, UTF-8)
    dependencies     {module: sha256 of its source file} of the modules under
                     backtesting/factors and backtesting/strategies the strategy's code
                     reaches (signal_dependencies), e.g. the RSI and SMA helpers a rule
                     reads; a rerun compares them (strategy_changed, or
                     strategy_unverified when the saved record has none)
    dependencies_sha256  sha256 of canonical_json(dependencies)
    local_modules    a custom strategy: {module: sha256 of its source file} of the modules
                     outside those packages, the standard library and the installed packages
                     (the project's own, a file on the user's path) that its file reaches
                     or imports, also by name (local_dependencies); null for a module that
                     cannot be resolved to a file. Compared by a rerun like dependencies (a
                     record saved without them, or a null, is strategy_unverified); null
                     for other strategies
    """
    source, custom = strategy_source(cls)
    parameters = jsonable({**(getattr(cls, "parameters", None) or {}), **kwargs})
    rule = kwargs.get("spec") if cls.__name__ == "RuleStrategy" and isinstance(kwargs.get("spec"), dict) else None
    if info.get("kind") == "preset" and rule is not None and isinstance(rule.get("params"), dict):
        resolved = rule["params"]
    else:
        resolved = parameters
    source_sha = hashlib.sha256(source.encode("utf-8")).hexdigest() if source is not None else None
    core = {"class": cls.__name__, "parameters": parameters, "source_sha256": source_sha}
    dependencies = signal_dependencies(cls)
    return jsonable({
        "version": 2, "kind": info.get("kind"), "id": info.get("id"), "class": cls.__name__,
        "module": getattr(cls, "__module__", None), "kwargs": kwargs, "parameters": parameters,
        "resolved_params": resolved, "rule_spec": rule, "source": source if custom else None,
        "source_sha256": source_sha, "sha256": hashlib.sha256(canonical_json(core).encode("utf-8")).hexdigest(),
        "dependencies": dependencies,
        "dependencies_sha256": hashlib.sha256(canonical_json(dependencies).encode("utf-8")).hexdigest(),
        "local_modules": local_dependencies(cls, exclude=dependencies) if custom else None,
    })
