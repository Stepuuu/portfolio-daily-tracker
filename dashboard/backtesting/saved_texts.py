"""Texts of the backtest that are plain Chinese where they come from, as texts that can be translated (core/texts.py).

A run keeps beside its saved result how each of its texts was made (history.save_run), so it opens in English as it was
written. Two kinds are left, and are told here from the Chinese alone:

- what was saved without that: the headline and the names in the columns of the history list, and whole results saved by
  earlier versions. The templates of the functions that write such texts are looked for in them;
- the names and descriptions of the built-in example strategies. Their files are part of the fingerprint of every saved
  run (service.strategy_definition): a changed text there would report a changed strategy at the next rerun.

A text that no template fits, or only in part, stays as it is: a name someone chose. A sentence that is worded otherwise
today is found in RETIRED.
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
# Sentences and labels that saved runs contain and that today's code no longer writes: whoever rewords or drops one moves
# the old msg(...) here, below the name of his part, and leaves its English in core/texts_en_backtest/<part>.py. Without it
# an old run shows this sentence in Chinese on an English page. (Kept apart by the comments, additions do not collide.)
RETIRED: Tuple[Msg, ...] = (
    # data

    # rules
    msg("港股每手股数因股票而异（100 至数千股），默认按 100 股，请按实际每手股数设置"),
    msg("经手费和证管费不单独计算（通常已含在券商佣金里，若你的佣金不含请调高佣金率）；2015-08-01 之前沪市按股数收取的过户费没有建模，按 2015 年起的费率估算。"),
    msg("中央结算交收费和券商平台费没有计入，可把它们算进佣金。"),
    msg("卖出时的 FINRA 交易活动费（TAF，每笔最多几美元）没有计入；费率表最后一行之后的 SEC 费率假定不变（SEC 每个财年至少调整一次）。"),
    msg("港股 ETF 自 2015-02-13 起免征印花税，这里没有建模：代码无法区分港股 ETF 和股票，所有港股都按股票收取买卖各约 0.1% 的印花税，交易 ETF "
        "时成本被高估、收益被低估；中央结算交收费和券商平台费也没有计入，可把它们算进佣金。"),
    msg("{symbols} 的代码在港股 ETF（含杠杆及反向产品）的代码段内：港股 ETF 自 2015-02-13 起免征印花税，这里没有建模，仍按股票收取买卖各约 0.1% "
        "的印花税，成本被高估、收益被低估；"),

    # engine

    # author

    # proof
    msg("有 {count} 个交易信号没有按时全部成交（{reasons}）：{outcomes}。买入信号未成交只保留 1 个交易日，卖出最多重试 20 个交易日；结果按实际能成交的情况计算，明细见未成交记录。"),
    msg("。明细见未成交记录（carried_by 为转成的市价卖单）。"),
    msg("{symbol} 只有 {bars} 根K线，不超过预热期需要的 {needed} 根，策略一次也没有运行。"),
    msg("{symbol} 开始日 {requested_start} 之前只有 {available} 根K线，少于预热期需要的 {needed} 根：策略从 {first_date} 指标形成后才开始运行，此前不交易，也不计入收益和风险统计。"),
    msg("期末仍持有 {symbols}，按最后一个交易日（{date}）的收盘价估值并扣除卖出费用，未计滑点；这笔估值盈亏 {pnl} 已计入总收益，但不计入胜率等交易统计。"),
    msg("{symbols} 用的是不复权价格：分红、送转、拆合股都没有计入，除权日的价格下跳被当成亏损，分红现金也没有到账，收益被低估或扭曲。疑似除权日扫描只能发现大幅跳空，发现不了现金分红，"
        "没有发现不代表结果可靠；要得到可靠的收益请改用前复权。"),
    msg("{market}费用没有完全建模：{text}"),
    msg("{days} 个日历日的收益 {total_return} 折算成年化后超出可表示的范围, 年化收益没有意义"), msg("测算期不足一个日历日, 无法年化"),
    msg("把总收益按实际日历天数折算成每年的复合收益；不足一年时偶然性很大。"), msg("年化收益除以最大回撤的绝对值。"),
    msg("回测区间只有 {days} 天，不足一年；折算成年化会放大偶然性，摘要里没有给出年化收益（指标表里仍有）。"),
    msg("*规则分析 (未使用 LLM)*\n"), msg("利润因子小于 1：全部亏损多于全部盈利"),

    # service
    msg("信号"), msg("回落"), msg("到期"), msg("期末估值"), msg("价格涨跌（含分红）"),
    msg("同一只股票按同样的本金、费用、滑点、整手和次日开盘成交一直持有的收益；买不进时不可用。"),
    msg("不复权价格在 {days} 出现疑似除权或拆合股的跳空，回测把它当成了真实涨跌，结果可能严重失真；建议改用前复权。"),
    msg("参数是在这同一段历史上看的结果，没有在别的时间段或别的股票上检验；在同一段历史上反复调参，结果会越来越好看，但不代表未来。"),
    msg("佣金按{market}默认 0 估算（多数美股券商零佣金），与你券商的实际收费可能不同，可在高级设置里修改。"),
    msg("佣金按{market}默认 {rate}%（每笔最低 {least} {unit}）估算，与你券商的实际费率可能不同，可在高级设置里修改。"),
    msg("这条记录保存时没有记下设置的解析结果，这次按现在的规则解析：{settings}无法与保存时核对，即使行情相同，结果也可能不同。"),
    msg("{fees}，滑点 {slippage}%，次日开盘成交，前复权，{compare}"), msg("{fees}，滑点 {slippage}%，次日开盘成交，后复权，{compare}"),
    msg("{fees}，滑点 {slippage}%，次日开盘成交，不复权，{compare}"),
    msg("每承担一份波动换来多少超额收益（无风险利率按 3%）；少于 60 个交易日不计算。"), msg("这个方法的总收益减去一直持有的收益。"),
)
_CHINESE = re.compile("[\u3000-\u303f\u3400-\u9fff\uff00-\uffef]")
#: Where a result has such texts, and the parts of it that have none (long tables, and what identifies the run).
_FIELDS = frozenset({"headline_zh", "market_label", "span_label", "same_stock_reason", "index_name", "index_reason",
                     "reason", "text", "reason_zh", "exit_reason_zh", "blocked_zh", "line_zh", "metric_notes",
                     "undefined"})
_WITHOUT = frozenset({"equity", "curve", "prices", "monthly_returns", "manifest", "params"})


def strategy_text(text: Any, preset: Optional[str] = None) -> Any:
    """The name (or description) of a preset or of an example strategy; any other as it is. ``preset``: the id of the method, when it is known."""
    known = EXAMPLE_STRATEGIES
    if preset:
        from backtesting.run_method import load_presets       # the presets are optional
        presets = getattr(load_presets(), "PRESETS", {})
        known = [presets[preset]["name"]] if preset in presets else () if str(preset).startswith("custom:") else EXAMPLE_STRATEGIES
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
    from backtesting import index_line, provenance, reruns, run_costs, run_method, run_plan, run_result, summary
    from backtesting.analyzer import caveats
    from backtesting.analyzer.stats import BacktestStats
    from backtesting.broker import fees, market_rules
    from backtesting.engine import BacktestResult
    from backtesting.service import BacktestService
    labels = [text for table in (summary.MARKET_LABELS, summary.EXIT_REASON_ZH, summary.CURRENCY_UNITS, summary.FEE_NAMES,
                                 summary.METRIC_NOTES, summary.DATA_RULES, index_line.INDEX_NAMES, reruns.SETTING_LABELS,
                                 run_result.UNFILLED_REASON_ZH, caveats.REASON_TEXT, run_costs.MODEL_TEXT, run_costs.TIMES_TEXT) for text in table.values()]
    labels += [text for _, text in fees.NOT_MODELLED.values()] + [fees.HK_PLATFORM_FEES, market_rules.HK_LOT_NOTE]
    labels += [item["name"] for item in getattr(run_method.load_presets(), "PRESETS", {}).values()]
    made_by = [value for module in (summary, caveats) for value in vars(module).values()
               if isinstance(value, FunctionType) and value.__module__ == module.__name__]
    made_by += [fees.not_modelled_hk, BacktestResult._loading_caveats, BacktestResult._stale_caveats,
                BacktestStats._compute_returns, BacktestStats._compute_risk, BacktestStats._compute_ratios,
                BacktestStats._compute_trade_stats, run_result.never_bought, run_result.with_executable_benchmark,
                run_costs.assumptions_line, run_costs.dated_rate_text, provenance.compare_dependencies, reruns.settings_caveats,
                BacktestService._hold, BacktestService._index, index_line._listed, index_line._refused, index_line.IndexReader.line,
                run_plan.Planner._replay_strategy, run_plan.Planner._replay_code, run_plan.Planner.plan_rerun]
    found = dict.fromkeys([*RETIRED, *run_costs.FEE_RATES.values(),
                           *(text for made in made_by for text in _templates_in(made.__code__))])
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
