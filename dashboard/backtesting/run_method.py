"""What a run runs: a preset, a rule, a strategy that comes with the application, or Python somebody wrote.

    method = preset_method(presets, "ma_trend", {"period": 30})
    method = rule_method(rule, params, info)                    a rule, saved or not
    method = class_method(cls, params, info)                    a strategy class of the application; it runs in this process
    method = code_method(source, class_name, params, info)      Python somebody wrote; only the static check reads it here, a process
                                                                of its own runs it

A ``Method`` says how it runs (``cls`` and ``kwargs``, or ``code``), how it is recorded (``info``, ``definition``), its parameters and
their values, and the price mode it needs (DECISIONS 7): traded prices, unless it keeps a price from one day to the next and does not
say what becomes of it on an ex-date."""
from __future__ import annotations

import functools
import hashlib
import inspect
import json
import logging
import math
import re
import sys
from dataclasses import dataclass, field
from datetime import date
from typing import Any, Dict, List, Mapping, Optional, Tuple

from backtesting.provenance import canonical_json, jsonable, strategy_definition, strategy_source
from backtesting.run_spec import MAX_WARMUP, UserError, parse_day
from backtesting.saved_texts import strategy_text
from backtesting.simulation import Traits
from core.texts import msg

logger = logging.getLogger(__name__)

DEFAULT_WARMUP = 60
PRESETS_MISSING = msg("预设方法尚未安装（缺少 backtesting/presets.py），请改用策略 id 或升级")
CODE = "code"                                    # definition["kind"] of Python somebody wrote


@dataclass
class Method:
    info: Dict[str, Any]                         # {kind, id, name, class, params} of the record; kind: preset or strategy
    definition: Dict[str, Any]
    cls: Optional[type] = None                   # runs in this process
    kwargs: Dict[str, Any] = field(default_factory=dict)
    code: Optional[str] = None                   # Python that runs in a process of its own
    class_name: Optional[str] = None
    rule: Optional[Dict[str, Any]] = None        # the rule it runs (presets too)
    form: List[Dict[str, Any]] = field(default_factory=list)       # Param rows
    values: Dict[str, Any] = field(default_factory=dict)           # what every parameter is
    sha256: Optional[str] = None                 # of the text of a person's own strategy
    file_id: Optional[str] = None
    draft: bool = False                          # not the saved text of a file
    problem: Optional[Dict[str, Any]] = None     # it cannot run, and why (contracts.Problem)
    traits: Traits = field(default_factory=Traits)
    mode: str = "real"
    warmup: int = 1

    @property
    def built_in(self) -> bool:
        """The application's own: its tests stand for the look-ahead dates and the second run."""
        return self.code is None

    @property
    def single(self) -> bool:
        """It buys once by design and never sells."""
        from backtesting.strategies.rules import holds_to_end
        return self.rule is not None and holds_to_end(self.rule)

    @property
    def typed_days(self) -> int:
        """How many different dates stand in the code that somebody wrote."""
        return _read(self.code)[0] if self.code is not None else 0

    @property
    def twice(self) -> Tuple[str, ...]:
        """What stands in the code and never runs, because the same name stands there again: sentences."""
        return _read(self.code)[1] if self.code is not None else ()

    @property
    def source(self) -> Optional[Dict[str, Any]]:
        """SourceBody of the pages contract: the rule or the text that ran."""
        if self.code is not None:
            return {"kind": "code", "code": self.code}
        if self.rule is None and self.cls is not None and self.cls.__module__.startswith("backtesting.strategies.examples."):
            text = strategy_source(self.cls)[0]
            return {"kind": "code", "code": text} if text else None
        # The name as it is shown: a preset's has its English.
        return {"kind": "rule", "rule": {**self.rule, "name": self.info["name"]}} if self.rule is not None else None


@functools.lru_cache(maxsize=256)
def _read(code: str) -> Tuple[int, Tuple[str, ...]]:
    from backtesting.strategies import static_check
    report = static_check.check(code)
    return report.typed_days, tuple(report.twice)


# ------------------------------------------------------------------ #
#  Warm-up
# ------------------------------------------------------------------ #

_LOOKBACK_KEY = re.compile(r"(period|window|days|lookback|length)$", re.IGNORECASE)


def _longest(values: Any, key: str = "", every: bool = False) -> int:
    """The longest look-back among parameters: whole numbers under a name like period or days; ``every``: any whole number."""
    if isinstance(values, Mapping):
        return max((_longest(value, str(name), every) for name, value in values.items()), default=0)
    if isinstance(values, (list, tuple)):
        return max((_longest(value, key, every) for value in values), default=0)
    if isinstance(values, bool) or not isinstance(values, (int, float)) or not math.isfinite(float(values)):
        return 0
    return int(values) if _LOOKBACK_KEY.search(key) or every and float(values).is_integer() and values <= MAX_WARMUP else 0


def _padded(longest: int) -> int:
    return int(min(MAX_WARMUP, max(DEFAULT_WARMUP, math.ceil(longest * 1.2) + 5)))


def auto_warmup(strategy_cls, kwargs: Dict[str, Any]) -> int:
    """Bars to load before the start. A strategy's own ``warmup_bars``; for a rule what its indicators need, at least 60 when it has any
    and 0 when it has none; else 1.2 times the longest parameter that is a number of days (+5), at least 60. The bar before the start, on
    which the first decision is made, is always loaded besides."""
    declared = getattr(strategy_cls, "warmup_bars", None)
    if isinstance(declared, int) and not isinstance(declared, bool) and declared >= 0:
        return min(declared, MAX_WARMUP)
    needs = getattr(strategy_cls, "needs_warmup", None)
    if callable(needs):
        from backtesting.strategies import spec as rule_spec
        try:
            if not needs(kwargs):
                return 0
            if isinstance(kwargs.get("spec"), dict):
                return min(max(rule_spec.warmup_bars(rule_spec.normalize_spec(kwargs["spec"])), DEFAULT_WARMUP), MAX_WARMUP)
        except ValueError:
            pass                       # an invalid spec is refused when the strategy starts
    return _padded(_longest({**(getattr(strategy_cls, "parameters", None) or {}), **kwargs}))


# ------------------------------------------------------------------ #
#  Presets and rules
# ------------------------------------------------------------------ #

def load_presets():
    """The presets module, or None when this build does not have it."""
    import importlib
    try:
        return importlib.import_module("backtesting.presets")
    except ModuleNotFoundError as exc:
        if exc.name in ("backtesting.presets", "backtesting.strategies.rules", "backtesting.strategies.spec"):
            return None
        raise


def preset_call(function, preset: str, params: Dict[str, Any]):
    """function(preset, params) of the presets module. A ValueError is the request's fault
    (the module's Chinese message, 422); anything else is a defect of this server: logged
    with its traceback and answered as a 500 with a fixed text."""
    try:
        return function(preset, dict(params))
    except ValueError as exc:
        # Wrong in itself, or because of what was put in: the module says which only in its words.
        known = any(item["id"] == preset for item in described(load_presets()))
        raise UserError(str(exc), 422, [{"field": "params" if known else "preset", "message": str(exc)}]) from None
    except Exception:
        logger.exception("[Backtest] preset %r failed while building", preset)
        raise UserError(msg("预设方法内部出错，详情见服务端日志"), 500) from None


def described(module) -> List[Dict[str, Any]]:
    try:
        return list(module.describe())
    except Exception:
        return []


def preset_method(module, preset: str, params: Dict[str, Any]) -> Method:
    if module is None:
        raise UserError(PRESETS_MISSING, 503)
    cls, kwargs = preset_call(module.build, preset, params)
    item = next((item for item in described(module) if item["id"] == preset), {})
    # The resolved spec: what build() made (RuleStrategy's spec), else spec() once.
    resolved = kwargs.get("spec") if isinstance(kwargs, dict) and isinstance(kwargs.get("spec"), dict) else None
    spec_fn = getattr(module, "spec", None)
    if resolved is None and callable(spec_fn):
        resolved = preset_call(spec_fn, preset, params)
    info = {"kind": "preset", "id": preset, "name": item.get("name", preset), "class": cls.__name__,
            "params": jsonable(dict(params)), "resolved": jsonable(resolved) if resolved else None}
    given = resolved.get("params") if isinstance(resolved, dict) and isinstance(resolved.get("params"), dict) else dict(params)
    return _in_process(cls, dict(kwargs), info, form=list(item.get("params") or ()), values=given)


def rule_method(rule: Mapping[str, Any], params: Mapping[str, Any], info: Mapping[str, Any]) -> Method:
    """``info``: {id, name, file_id, draft, sha256} of its file; the name None: the rule's own; sha256 None: that of the text it would
    be saved as (strategies/library.py)."""
    from backtesting.strategies import static_check
    from backtesting.strategies.rules import RuleStrategy
    from backtesting.strategies.spec import RuleError, check_spec, compact_spec, rule_params, with_params
    spec, problems = check_spec(rule)
    if spec is None:
        wrong = next(problem for problem in problems if problem["level"] == "error")
        raise UserError(wrong["message"], errors=[{"field": "rule", "message": wrong["message"]}], problem=wrong, code="strategy")
    sha256 = info.get("sha256") or static_check.source_sha256(json.dumps(compact_spec(spec), ensure_ascii=False, indent=2, allow_nan=False) + "\n")
    if params:
        try:
            spec = with_params(spec, params)
        except RuleError as error:
            raise UserError(str(error), errors=[{"field": "params", "message": str(error)}]) from None
    form = rule_params(spec)
    name = info.get("name") or spec.get("name") or msg("没有名字的规则")
    return _in_process(RuleStrategy, {"spec": spec}, {
        "kind": "strategy", "id": info.get("id"), "name": name, "class": RuleStrategy.__name__, "params": jsonable(dict(params))},
        form=form, values={param["key"]: param["default"] for param in form}, file_id=info.get("file_id"), draft=bool(info.get("draft")),
        sha256=sha256)


def _in_process(cls: type, kwargs: Dict[str, Any], info: Dict[str, Any], *, form, values, file_id=None, draft=False, sha256=None) -> Method:
    from backtesting.strategies.rules import RuleStrategy
    rule = kwargs.get("spec") if issubclass(cls, RuleStrategy) and isinstance(kwargs.get("spec"), dict) else None
    report = None if rule is not None else _static(cls)
    return Method(
        info=info, definition=strategy_definition(cls, kwargs, info), cls=cls, kwargs=kwargs, rule=rule, form=form, values=values, file_id=file_id,
        draft=draft, sha256=sha256, mode="real" if rule is not None or report is None else report.price_mode, warmup=auto_warmup(cls, kwargs),
        traits=Traits(False, False, False) if rule is not None or report is None else Traits(report.remembers_prices, report.defines_on_corporate_action, False))


@functools.lru_cache(maxsize=64)
def _static(cls: type):
    """The static check of the file a class comes from; None when it cannot be read (a class of a preset without a source)."""
    from backtesting.strategies import static_check
    try:
        text = strategy_source(cls)[0] or inspect.getsource(sys.modules[cls.__module__])
    except (OSError, TypeError, KeyError):
        return None
    return static_check.check(text, cls.__name__)


# ------------------------------------------------------------------ #
#  Classes of the application
# ------------------------------------------------------------------ #

def class_method(cls: type, params: Dict[str, Any], info: Mapping[str, Any], *, strict: bool = True) -> Method:
    """``info``: {id}. ``strict``: refuse a parameter it does not have (the old routes passed any on)."""
    from backtesting.strategies import listing
    name = str(info["id"])
    try:
        kwargs = listing.to_class(name, check_strategy_params(cls, params, strict=strict))
    except ValueError as exc:
        raise UserError(exc.args[0], field="params") from None
    values = {**(getattr(cls, "parameters", None) or {}), **kwargs}
    return _in_process(cls, kwargs, {
        "kind": "strategy", "id": info["id"], "name": strategy_text(getattr(cls, "name", cls.__name__)), "class": cls.__name__,
        "params": listing.to_people(name, jsonable(kwargs))}, form=example_params(name), values=listing.to_people(name, values))


def example_params(strategy_id: str) -> List[Dict[str, Any]]:
    """The Param rows of a strategy that comes with the application, as the library lists them; [] for any other."""
    from backtesting.strategies import listing
    return listing.params_of(strategy=strategy_id) or [] if not strategy_id.startswith("custom:") else []


def check_strategy_params(cls, params: Dict[str, Any], *, strict: bool) -> Dict[str, Any]:
    """Params for a Python strategy: numeric defaults need finite numbers; unknown keys
    are refused when strict (the new routes) and passed through for legacy callers."""
    defaults = dict(getattr(cls, "parameters", None) or {})
    out = {}
    for key, value in params.items():
        if key not in defaults:
            if strict:
                known = msg("、").join(defaults) or msg("无")
                raise UserError(msg("策略 {name} 没有参数 {key}；可用参数：{known}", name=cls.__name__, key=key,
                                    known=known), field="params")
            out[key] = value
            continue
        default = defaults[key]
        if isinstance(default, (int, float)) and not isinstance(default, bool):
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(float(value)):
                raise UserError(msg("参数 {key} 必须是有限的数字，收到 {value}", key=key, value=f"{value!r}"), field="params")
            if isinstance(default, int) and float(value).is_integer():
                value = int(value)
        elif isinstance(default, bool) and not isinstance(value, bool):
            raise UserError(msg("参数 {key} 必须是 true 或 false，收到 {value}", key=key, value=f"{value!r}"), field="params")
        out[key] = value
    return out


def preset_entry_day(info: Dict[str, Any]) -> Optional[date]:
    """The buy date of a preset or a rule as it was normalised, else None.

    The original input ("2024-1-2", "2024-01-02T10:00:00") is never parsed again."""
    if info.get("kind") != "preset":
        return None
    resolved = info.get("resolved")
    value = resolved.get("entry_date") if isinstance(resolved, dict) else (info.get("params") or {}).get("entry_date")
    if value is None or value == "":
        return None
    try:
        return parse_day(value)
    except ValueError as exc:
        raise UserError(msg("买入日期：{exc}", exc=exc), field="params") from None


# ------------------------------------------------------------------ #
#  Python somebody wrote
# ------------------------------------------------------------------ #

def code_method(source: str, class_name: Optional[str], params: Mapping[str, Any], info: Mapping[str, Any]) -> Method:
    """``info``: {id, name, file_id, draft}. A mistake that can be seen without running it is ``problem``; the run then ends with it."""
    from backtesting.strategies import static_check
    report = static_check.check(source, class_name)
    problem = next(iter(static_check.errors(report.problems)), None)
    form = list(report.params or ())
    known = {param["key"] for param in form}
    unknown = [key for key in params if key not in known]
    if unknown and problem is None and report.params is not None:
        raise UserError(msg("策略 {name} 没有参数 {key}；可用参数：{known}", name=info.get("name") or report.name or report.classes[0], key=unknown[0],
                            known=msg("、").join(sorted(known)) or msg("无")), errors=[{"field": "params", "message": msg("没有参数 {key}", key=unknown[0])}])
    values = {**{param["key"]: param["default"] for param in form}, **params}
    cls = class_name or (report.classes[0] if report.classes else None)
    name = info.get("name") or report.name or (cls if cls and cls != "position" else None) or msg("没有名字的代码")
    row = {"kind": "strategy", "id": info.get("id"), "name": strategy_text(name), "class": cls or "", "params": jsonable(dict(params))}
    core = {"class": row["class"], "parameters": jsonable(values), "source_sha256": report.sha256}
    definition = jsonable({
        "version": 3, "kind": CODE, "id": row["id"], "class": row["class"], "module": None, "kwargs": dict(params), "parameters": values,
        "resolved_params": values, "rule_spec": None, "source": source, "source_sha256": report.sha256,
        "sha256": hashlib.sha256(canonical_json(core).encode("utf-8")).hexdigest(), "dependencies": _child_code(), "dependencies_sha256": None,
        "local_modules": None, "imports": report.imports})
    definition["dependencies_sha256"] = hashlib.sha256(canonical_json(definition["dependencies"]).encode("utf-8")).hexdigest()
    return Method(
        info=row, definition=definition, code=source, class_name=class_name, form=form, values=values, sha256=report.sha256, file_id=info.get("file_id"),
        draft=bool(info.get("draft")), problem=problem, traits=Traits(report.remembers_prices, report.defines_on_corporate_action, False),
        mode=report.price_mode, warmup=_padded(_longest(values, every=True)))


@functools.lru_cache(maxsize=1)
def _child_code() -> Dict[str, str]:
    """The code of the application an own strategy reaches: what it writes against, and the indicators."""
    from backtesting import provenance
    names = ("backtesting.strategies.authoring", "backtesting.strategies.columns", "backtesting.strategies.indicators", "backtesting.strategies.base")
    return {name: found for name in names if (found := provenance.module_sha256(name))}
