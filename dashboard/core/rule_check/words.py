"""按规则对账: the sentences of the answers: why something is not judged, what a rule asked for, why there is no sum.

The calculation gives codes and numbers (``core.rule_check.model``), these are their words. What the figures mean in a sentence is
said by the page (frontend ``features/trades/rule.ts``)."""
from __future__ import annotations

import re
from functools import lru_cache
from typing import Any, Dict, Iterable, List, Mapping, Sequence, Tuple

import pandas as pd

from backtesting.strategies.indicators import INDICATORS
from backtesting.strategies.spec import _operand_text, args_of, describe, normalize_spec, rule_conditions, single_entry
from backtesting.strategies.spec import conditions as conditions_of
from core.market.today import plain
from core.rule_check.model import Asked, Problem
from core.texts import Msg, english, msg

#: A rule that never sells cannot be followed; one without an entry condition has nothing to say about purchases.
NEVER_SELLS = msg('这条规则从来不要求卖出，没有可以核对的')
SELLS_ONLY = msg('这条规则没有买入条件，只核对卖出')
NO_RULE = msg('没有这条规则，可能已经删掉了')

#: Why there is no sum.
NO_PURCHASES = msg('这段时间没有买入')
ALL_SKIPPED = msg('股票都去掉了')
ALL_LATER = msg('买入都在最近一个收盘价之后，要等收盘价出来')
NOTHING_JUDGED = msg('没有一批持股能核对，原因在最下面')

NOTHING_YET = msg('我的规则从 {day} 起算，到现在还没有可以核对的')

#: Of a standing rule: it reads more bars from before its first session than there are.
SHORT_FOR_RULE = msg('这条规则要看 {need} 天行情，还差 {lacks} 天')

#: Of a row whose money is in the purchase nobody asked for.
IN_PURCHASES = msg('算在买入里')

_LEVELS = {'stop': msg('止损'), 'target': msg('止盈'), 'trailing': msg('回落'), 'max_hold': msg('最长持有')}
_PROBLEMS = {
    'no_quotes': msg('还没有存过它的行情'),
    'unsupported': msg('这类代码没有行情可用'),
    'quality': msg('行情核对没有通过：{text}'),
    'records': msg('买卖加起来和持股数量对不上，差得比送股零头多'),
    'moved': msg('{day} 有一笔一样的买卖分在两个账户，像是转户，现在还核对不了转过户的股票'),
    'no_bar': msg('{day} 没有日线，那天的买卖没法核对'),
    'outside': msg('{day} 的成交价 {price} 不在当天最低 {low} 到最高 {high} 之间，可能是日期或价格记错了'),
    'split_unbooked': msg('行情里 {day} 起 1 股变 {ratio} 股，账本里没有记'),
    'split_other': msg('账本在 {booked_day} 记的是 1 股变 {booked} 股，行情里 {day} 是 1 股变 {ratio} 股'),
    'split_unseen': msg('账本在 {day} 记了 1 股变 {ratio} 股，行情里没有这次拆分'),
    'rights': msg('{day} 有配股，不知道你有没有参加'),
    'short_history': msg('第一次买入之前只有 {have} 天行情，这条规则要看 {need} 天'),
    'two_ways': msg('两种算法的结果对不上，先不给出'),
    'failed': msg('这只股票这次没有算成，其他股票不受影响'),
    'most': msg('一次最多核对 {most} 只股票，先看最近买卖过的'),
    'opening_levels': msg('账本开始时就有的，不知道哪天、多少钱买的；这条规则的{what}要从买入那天算起'),
    'opening_true': msg('账本开始时就有的，不知道哪天买的；{day} 收盘（账本开始那天）卖出条件已经成立，说不出规则是哪天要求卖的'),
}


def problem(found: Problem) -> str:
    """Why a stock, or the shares of a beginning, are not judged."""
    values = dict(found.values)
    if found.code == 'records' and values.get('text'):
        return values['text']                    # the sentence of 和不动比 about the same records
    if found.code == 'short_history' and 'lacks' in values:
        return SHORT_FOR_RULE.format(**values)
    if found.code == 'opening_levels':
        values = {'what': msg('、').join(_LEVELS[name] for name in values['levels'].split(','))}
    return _PROBLEMS[found.code].format(**values)


def never_sells(rule: Mapping) -> bool:
    """The rule has no exit condition, no level and no longest holding time."""
    return not rule['exits'] and not any(rule[name] for name in ('stop_pct', 'target_pct', 'trailing_pct', 'max_hold_days'))


def judges_entry(rule: Mapping) -> bool:
    return not single_entry(rule)


def sentence(rule: Mapping) -> str:
    """The rule in words. One that only sells says nothing about buying: 亏 8% 止损。"""
    if judges_entry(rule) or never_sells(rule):
        return describe(rule)
    clauses, end = describe({**rule, 'position_pct': 100}).parts
    return Msg(''.join(clauses.parts[2:]), parts=clauses.parts[2:]) + end           # the first one is the purchase, the second the mark after it


def _sells(*exits: Mapping, **levels: float) -> Dict[str, Any]:
    return normalize_spec({'version': 2, 'entry': {'rule': 'always'}, 'exits': list(exits), 'position_pct': 100, **levels})


def _under(indicator: str, period: int) -> Dict[str, Any]:
    return {'rule': 'compare', 'left': {'indicator': 'close'}, 'op': '<', 'right': {'indicator': indicator, 'period': period}}


def ready_rules() -> List[Tuple[str, str, Dict[str, Any]]]:
    """(id, name, rule) of those that only sell. Their numbers are the usual ones, no recommendation."""
    found = [('stop_8', _sells(stop_pct=8)), ('stop_8_trail_12', _sells(stop_pct=8, trailing_pct=12)),
             ('below_sma_20', _sells(_under('sma', 20))), ('below_low_10', _sells(_under('lowest', 10)))]
    return [(key, made_name(rule), rule) for key, rule in found]


#: The names the program gives by itself. One of them on a rule goes with its numbers; a name he typed stays what it is.
STOP_NAME, TRAIL_NAME = msg('亏 {pct}% 就走'), msg('亏 {pct}% 就走，赚了也别全还回去')
AVERAGE_NAME, LOW_NAME = msg('跌破 {days} 日均线就走'), msg('跌破前 {days} 日最低价就走')
#: What the copy of a standing rule is called in the library of the editor.
COPY_NAME = msg('我的规则')
_MADE = (STOP_NAME, TRAIL_NAME, AVERAGE_NAME, LOW_NAME, COPY_NAME)


def made_name(rule: Mapping) -> str:
    """The name of a rule that has none of his: that of the ready-made kind with its own numbers, else the rule itself in words."""
    levels = {name for name in ('stop_pct', 'target_pct', 'trailing_pct', 'max_hold_days') if rule[name]}
    if not judges_entry(rule):
        pct = f"{rule['stop_pct']:g}" if rule['stop_pct'] else ''
        if not rule['exits'] and levels == {'stop_pct'}:
            return STOP_NAME.format(pct=pct)
        if not rule['exits'] and levels == {'stop_pct', 'trailing_pct'}:
            return TRAIL_NAME.format(pct=pct)
        if len(rule['exits']) == 1 and not levels:
            right = rule['exits'][0].get('right')
            days = right.get('period') if isinstance(right, Mapping) else None
            for kind, name in (('sma', AVERAGE_NAME), ('lowest', LOW_NAME)):
                if days and rule['exits'] == _sells(_under(kind, days))['exits']:
                    return name.format(days=days)
    return sentence(rule).parts[0]


def name_of(kept: str, rule: Mapping) -> str:
    """What a rule is called that was kept under a name. One the program made is for the numbers it had then (亏 8% 就走), and copies are
    counted (亏 8% 就走 2): when the rule asks for something else now, so does its name."""
    made = made_name(rule)
    if kept in (made, english(made)):
        return made
    return made if any(re.fullmatch(rf'{pattern}(?: \d+)?', kept) for pattern in _made_names()) else kept


@lru_cache(maxsize=1)
def _made_names() -> Tuple[str, ...]:
    return tuple(re.sub(r'\\\{\w+\\\}', r'[\\d.]+', re.escape(text)) for name in _MADE for text in (name.key, english(name)))


def conditions(rule: Mapping) -> List[str]:
    """Every condition of a rule by name, at the places of ``spec.conditions``: 卖出条件 2：收盘价小于 9.5, or without a number where there is
    only one."""
    bar = pd.DataFrame({name: [1.0] for name in ('open', 'high', 'low', 'close', 'volume', 'amount')})
    labels = [row['label'] for row in rule_conditions(bar, rule)]
    sides = [path.startswith('/entry') for path, *_ in conditions_of(rule)]
    return [label if sides.count(side) > 1 else label.values['text'] for label, side in zip(labels, sides)]      # of msg('{name}：{text}')


def entry_conditions(rule: Mapping) -> List[str]:
    return [label for label, (path, *_) in zip(conditions(rule), conditions_of(rule)) if path.startswith('/entry')]


def named(places: Iterable[int], labels: Sequence[str]) -> List[str]:
    return [labels[place] for place in places]


def seen(asked: Asked, rule: Mapping) -> List[Dict[str, str]]:
    """The values the exit conditions read, each named as the condition names it: 20 日均线 and not SMA 20."""
    names = {}
    for _, _, item in conditions_of(rule):
        for side in (item['left'], item['right']):
            if isinstance(side, dict):
                itself = {key: value for key, value in side.items() if key not in ('offset', 'times')}
                names[INDICATORS[side['indicator']].name(args_of(side))] = _operand_text(itself)
    return [{'label': names.get(label, label), 'value': plain(value, 3)} for label, value in asked.seen]


def because(asked: Asked, rule: Mapping, labels: Sequence[str]) -> List[str]:
    """What made the rule ask for this sale."""
    if asked.reason == 'signal':
        return named(asked.conditions, labels)
    if asked.reason == 'max_hold':
        return [msg('持有满 {days} 个交易日', days=rule['max_hold_days'])]
    pct = f"{rule[asked.reason + '_pct']:g}"
    return [{'stop': msg('止损 {pct}%', pct=pct), 'target': msg('止盈 {pct}%', pct=pct),
             'trailing': msg('从最高点回落 {pct}%', pct=pct)}[asked.reason]]
