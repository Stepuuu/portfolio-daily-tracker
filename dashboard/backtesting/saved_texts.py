"""Texts of the backtest that are plain Chinese where they come from, as texts that can be translated (core/texts.py).

A run keeps beside its saved result how each of its texts was made (history.save_run), so it opens in English as it was
written. Two kinds are left, and are told here from the Chinese alone:

- what was saved without that: the headline and the names in the columns of the history list, and whole results saved by
  earlier versions. The templates of the functions that write such texts are looked for in them;
- the names and descriptions of the built-in example strategies. Their files are part of the fingerprint of every saved
  run (service.strategy_definition): a changed text there would report a changed strategy at the next rerun.

A text that no template fits, or only in part, stays as it is: a name someone chose, a sentence that is worded otherwise
today.
"""
from __future__ import annotations

import re
from collections.abc import Mapping
from functools import lru_cache
from types import CodeType, FunctionType
from typing import Any, Dict, Iterator, List, Optional, Tuple

from core.texts import Msg, _pattern, msg, unpacked
from core.texts_en import ENGLISH

EXAMPLE_STRATEGIES = (
    msg("SMA金叉策略"), msg("SMA 双均线金叉策略"),
    msg("RSI均值回归策略"), msg("RSI 均值回归策略"),
    msg("双均线ATR止损策略"), msg("双均线 + ATR 止损策略"),
)
_CHINESE = re.compile("[\u3000-\u303f\u3400-\u9fff\uff00-\uffef]")
#: Where a result has such texts, and the parts of it that have none (long tables, and what identifies the run).
_FIELDS = frozenset({"headline_zh", "market_label", "span_label", "same_stock_reason", "index_name", "index_reason",
                     "reason", "text", "reason_zh", "exit_reason_zh", "blocked_zh", "line_zh", "metric_notes",
                     "undefined"})
_WITHOUT = frozenset({"equity", "curve", "prices", "monthly_returns", "manifest", "params"})


def strategy_text(text: Any, preset: Optional[str] = None) -> Any:
    """The name (or description) of a preset or of an example strategy; any other as it is."""
    known = EXAMPLE_STRATEGIES
    if preset:
        from backtesting.service import load_presets          # the presets are optional
        known = [item["name"] for key, item in getattr(load_presets(), "PRESETS", {}).items() if key == preset]
    return next((name for name in known if name == text), text)


def told(text: Any) -> Any:
    """``text`` (a label, a sentence or several) as the ``msg`` it was made with, or itself."""
    if not isinstance(text, str) or isinstance(text, Msg):
        return text
    made = _told(text)
    return text if made is None else made


@lru_cache(maxsize=4096)
def _told(text: str) -> Optional[str]:
    """None unless all of the Chinese in ``text`` is told."""
    if not _CHINESE.search(text):
        return text
    labels, templates = _known()
    if text in labels:
        return labels[text]
    # Apart first: a slot of a template takes in whatever comes after it, also the next item of a list.
    for between, parts in _apart(text):
        said = [_told(part) for part in parts]
        if None not in said:
            return between.join(said)
    for template, pattern in templates:
        match = pattern.fullmatch(text)
        values = {name: _told(value) for name, value in match.groupdict().items()} if match else {}
        if match and None not in values.values():
            return unpacked({"key": template, "values": values})
    first, _, rest = text.partition(" ")                            # “沪深300 +3.1%”
    said = [_told(first), _told(rest)] if rest else [None]
    return None if None in said else msg(" ").join(said)


def _apart(text: str) -> Iterator[Tuple[Msg, List[str]]]:
    """The ways in which ``text`` may be several texts put together."""
    sentences = [part for part in re.split("(?<=。)", text) if part]
    if len(sentences) > 1:
        yield msg(""), sentences
    elif text.endswith("。"):
        yield msg("。"), [text[:-1], ""]
    for between in (msg("；"), msg("，"), msg("、")):
        parts = re.split(f"{between}(?![^（]*）)", text)          # not within brackets
        # A date alone in a list of sentences is no item of it: it belongs to the sentence next to it.
        if len(parts) > 1 and (between == "、" or len({bool(_CHINESE.search(part)) for part in parts}) == 1):
            yield between, parts


def _templates_in(code: CodeType) -> Iterator[str]:
    for constant in code.co_consts:
        if isinstance(constant, CodeType):
            yield from _templates_in(constant)
        elif isinstance(constant, str) and constant in ENGLISH and _CHINESE.search(constant):
            yield constant


@lru_cache(maxsize=1)
def _known() -> Tuple[Dict[str, Msg], List[Tuple[str, re.Pattern]]]:
    """The labels a result is made with, and the templates of its sentences, the longest text first."""
    from backtesting import service, summary
    from backtesting.analyzer import caveats
    from backtesting.analyzer.stats import BacktestStats
    from backtesting.broker import fees, market_rules
    from backtesting.engine import BacktestResult
    labels = [text for table in (summary.MARKET_LABELS, summary.EXIT_REASON_ZH, summary.CURRENCY_UNITS, summary.FEE_NAMES,
                                 summary.METRIC_NOTES, summary.DATA_RULES, service.INDEX_NAMES, service.SETTING_LABELS,
                                 service.UNFILLED_REASON_ZH, caveats.REASON_TEXT) for text in table.values()]
    labels += [text for _, text in fees.NOT_MODELLED.values()] + [fees.HK_PLATFORM_FEES, market_rules.HK_LOT_NOTE]
    labels += [item["name"] for item in getattr(service.load_presets(), "PRESETS", {}).values()]
    made_by = [value for module in (summary, caveats) for value in vars(module).values()
               if isinstance(value, FunctionType) and value.__module__ == module.__name__]
    made_by += [fees.not_modelled_hk, BacktestResult._loading_caveats, BacktestResult._stale_caveats,
                BacktestStats._compute_returns, BacktestStats._compute_risk, BacktestStats._compute_ratios,
                BacktestStats._compute_trade_stats, service.same_stock_benchmark, service.with_executable_benchmark,
                service.assumptions_line, service.dated_rate_text, service.compare_dependencies, service.settings_caveats,
                service.BacktestService.build_result, service.BacktestService._index_benchmark,
                service.BacktestService._replay_strategy, service.BacktestService.plan_rerun]
    found = dict.fromkeys([*service.FEE_RATES.values(), *(text for made in made_by for text in _templates_in(made.__code__))])
    longest = sorted(map(str, found), key=lambda template: len(re.sub(r"\{\w+\}", "", template)), reverse=True)
    return ({text.plain(): text for text in labels if isinstance(text, Msg)},
            [(template, re.compile(_pattern(template), re.DOTALL)) for template in longest])


def told_result(result: Dict[str, Any]) -> Dict[str, Any]:
    """A RunResult saved by a version that did not keep how its texts were made."""
    def walk(value: Any, field: str) -> Any:
        if isinstance(value, Mapping):
            within = field in ("metric_notes", "undefined")
            return {key: item if key in _WITHOUT else walk(item, field if within else key) for key, item in value.items()}
        if isinstance(value, list):
            return [walk(item, field) for item in value]
        return told(value) if field in _FIELDS else value

    out = walk(result, "")
    strategy = (out.get("facts") or {}).get("strategy")
    if isinstance(strategy, dict):
        strategy["name"] = strategy_text(strategy.get("name"),
                                         strategy.get("id") if strategy.get("kind") == "preset" else None)
    index = (out.get("benchmark") or {}).get("index")
    if isinstance(index, dict):
        index["name"] = told(index.get("name"))
    return out
