"""Agent tool for 按规则对账: one saved rule laid over the booked trades, as the page shows it (``core.rule_check.service``).

``check_trades_by_rule(rule?, range?, account?)``    without ``rule`` the list of rules; else the sums, the first departures and what
                                                     could not be judged

It reads only: prices that are missing are named, and the page fetches them when the owner opens it. The names of rules, stocks and accounts
and every reason (it may quote one of them) reach the model as untrusted_text; ids, numbers, days and the conditions of a rule stay plain.
"""
from __future__ import annotations

import asyncio
from typing import Any, Dict, List, Optional

from core import agent_tools, trade_review
from core.tools import Tool, ToolParameter, ToolParameterType

from ._envelope import FREE_TEXT_KEYS, UNTRUSTED_NOTE, error, fence, fit, guarded, now_iso

SOURCE = '按规则对账（本机计算）'
MAX_CHARS = 14000
MOST_DEPARTURES = 20
MOST_NOT_JUDGED = 10
MOST_DOUBTS = 10
WORDS = {'missed': '规则要求卖，他没卖', 'late': '规则要求卖，他卖晚了', 'early': '规则没有要求卖，他卖早了'}
WHY = {'late': '买得比规则晚', 'no_signal': '那几天买入条件都不成立', 'adding': '规则手里还有货，不会再买', 'cooldown': '规则刚卖出，还在间隔期',
       'sold_since': '条件成立那天（last_signal）规则手里还有货，后来才卖出'}
UNITS = {'difference_cny': 'CNY，实际减去从头到尾照做：说他比照做多拿还是少拿，只用 total 里的这个数，负数是少拿',
         'departed_cny': 'CNY，只是其中 bought、missed、late、early 四部分；不含 brief（规则卖出后很快又买回，他一直拿着）、on_time（按时卖，只差在日子和价格）和 due（刚要求卖）',
         'price': '价格，币种见 currency；sold 为 false 时是给他那些股票估值用的价',
         'departed/difference': '价格同币种的金额，币种见 currency', 'shares': '股'}
PROGRAM = '这是程序算好的结果，只能解释，不能重新计算或补充数字。'
READY = '这是现成的规则，不是用户当时给自己定的，只能当参照。'
SKIPPED = '页面上去掉的股票，这里没有去掉。'
NO_ADVICE = '不要据此建议买卖。'
BEHIND = 'stocks_behind 里的股票缺行情，这里不会去取：用户打开“交易复盘 › 按规则对账”时会自动取好再算。'


def _found(rule: str, rules: List[Dict[str, Any]]) -> Any:
    """The id that is meant, or the text that says why it is not clear."""
    named = [item['id'] for item in rules if item['name'] == rule]
    if any(item['id'] == rule for item in rules) or not named:
        return rule, None
    if len(named) == 1:
        return named[0], None
    return None, f'有 {len(named)} 条规则叫这个名字，请改用 id：' + '、'.join(named)


def _listing(rules: Dict[str, Any]) -> Dict[str, Any]:
    items = [{key: rule[key] for key in ('id', 'kind', 'name', 'sentence', 'saved_at', 'reason')} for rule in rules['rules']]
    return {'source': SOURCE, 'fetched_at': now_iso(), 'rules': fence(items), 'default': rules['default'],
            'notes': ['用其中一条的 id 再调用一次，就得到对账结果；reason 不是 null 的不能用。'], 'untrusted_note': UNTRUSTED_NOTE}


def _sale(row: Dict[str, Any]) -> Dict[str, Any]:
    told = {'what': WORDS[row['status']], **{key: row[key] for key in ('ticker', 'name', 'account', 'currency', 'day', 'sessions')},
            'he': {'sold': row['actual']['day'] is not None, 'day': row['actual']['day'], 'shares': row['shares']['actual'], 'price': row['actual']['price']},
            'rule': {key: row['rule'][key] for key in ('decided', 'day', 'price', 'because')}}
    if row['again'] is not None:
        told['back'] = {'who': {'own': '他又买回', 'rule': '规则又买回'}[row['again']['by']], 'day': row['again']['day'], 'price': row['again']['price']}
    return {**told, **{key: row[key] for key in ('difference', 'difference_cny', 'before_rule', 'estimated')}}


def _purchase(row: Dict[str, Any]) -> Dict[str, Any]:
    told = {'what': WHY[row['why']], **{key: row[key] for key in ('ticker', 'name', 'account', 'currency', 'day', 'price', 'shares', 'last_signal', 'sessions')}}
    if row['rule'] is not None:
        told['rule'] = {key: row['rule'][key] for key in ('signal', 'day', 'price', 'because')}
    return {**told, 'difference': row['result'], 'difference_cny': row['result_cny'], 'before_rule': row['before_rule'], 'estimated': row['estimated']}


def _told(answer: Dict[str, Any]) -> Dict[str, Any]:
    """The answer of the page, short enough for the model."""
    sales = [row for row in answer['rows'] if row['counted'] and row['status'] in WORDS]
    departures = [*map(_sale, sales), *map(_purchase, answer['bought'])]
    saved_at, behind = answer['rule']['saved_at'], [stock['ticker'] for stock in answer['quotes']['behind']]
    doubts = [{'ticker': stock['ticker'], 'reason': stock['doubt']} for stock in answer['stocks'] if stock['doubt'] and not stock['skipped']]
    # A reason may quote an account that stands nowhere else in the result.
    told = fence({
        'rule': {key: answer['rule'][key] for key in ('id', 'kind', 'name', 'sentence', 'saved_at')}, 'account': answer['account'], 'total': answer['total'],
        'departures': departures[:MOST_DEPARTURES],
        'not_judged': [{key: row[key] for key in ('ticker', 'name', 'account', 'quantity', 'reason')} for row in answer['not_judged'][:MOST_NOT_JUDGED]],
        **({'prices_in_doubt': doubts[:MOST_DOUBTS]} if doubts else {})},
        keys=FREE_TEXT_KEYS | {'reason'})
    notes = [PROGRAM, READY if saved_at is None else f'规则是 {saved_at} 存下的，之前的买卖是往回看。', SKIPPED, NO_ADVICE]
    payload = {'source': SOURCE, 'fetched_at': now_iso(), 'data_date': answer['to'], 'range': answer['range'], 'from': answer['from'], **told,
               'units': UNITS, 'counts': answer['counts'], 'purchases': answer['purchases'], 'departures_available': len(departures),
               'not_judged_available': len(answer['not_judged']), 'stocks_behind': behind, 'notes': [*notes, BEHIND] if behind else notes,
               'untrusted_note': UNTRUSTED_NOTE}
    return fit(payload, 'departures', MAX_CHARS)


def _check(rule: Optional[str], range_key: str, account: Optional[str]) -> Dict[str, Any]:
    from core.rule_check import service              # the calculation is loaded with the first question
    rules = service.rules()
    if not rule:
        return _listing(rules)
    if range_key not in trade_review.RANGES:
        return error(SOURCE, 'range 只能是 ' + '、'.join(trade_review.RANGES))
    rule_id, unclear = _found(rule, rules['rules'])
    if unclear:
        return error(SOURCE, unclear)
    try:
        return _told(service.check(rule_id, range_key, account))
    except service.RuleUnknown:
        return error(SOURCE, '没有这条规则；不带 rule 调用一次，可以看到全部规则和它们的 id')
    except trade_review.UnknownAccount:
        return error(SOURCE, '没有这个账户；不带 account 就是全部账户')
    except (service.RuleUnusable, trade_review.ReviewUnavailable) as exc:
        return error(SOURCE, exc.reason)


@agent_tools.register
def rule_tools(runtime):
    @guarded(SOURCE)
    async def check_trades_by_rule(rule: Optional[str] = None, range: str = 'all', account: Optional[str] = None) -> dict:
        return await asyncio.to_thread(_check, rule or None, range or 'all', account or None)

    return Tool(
        name='check_trades_by_rule',
        description=('用一条已存的买卖规则核对用户自己的买卖：哪些卖出和买入没按规则做，到现在比照做多拿还是少拿了多少，哪些没法核对。'
                     '不带 rule 时列出全部规则和 id。结果由程序算好，和“交易复盘 › 按规则对账”页面相同；只读，不会下载行情，也不是买卖建议。'),
        parameters=[
            ToolParameter('rule', ToolParameterType.STRING, '规则的 id（如 custom:s_1a2b3c4d、template:sma），或者只有一条规则用的名字；不填则列出规则', required=False),
            ToolParameter('range', ToolParameterType.STRING, '按买入日期选：3m、6m、ytd、1y 或 all（默认）', required=False, enum=list(trade_review.RANGES)),
            ToolParameter('account', ToolParameterType.STRING, '只看这个账户；不填是全部账户', required=False)],
        function=check_trades_by_rule)
