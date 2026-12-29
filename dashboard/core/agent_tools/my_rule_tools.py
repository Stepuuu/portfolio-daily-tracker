"""Agent tools for 我的规则: what the standing rule asks for now, and a rule drafted from a sentence of the user's.

``read_my_rule()``                   the rule in force, the sales it asks for, what was done otherwise lately, as the page shows it
                                     (``core.my_rule.service.state``), and the counts and sentences of 回看 (``core.my_rule.review.reflection``);
                                     reads only and fetches no prices
``propose_my_rule(rule, name)``      a rule of the strategy editor as a proposal of kind ``my_rule``; it counts only once the user has confirmed it

The names of the rule, of stocks and accounts, and every sentence that may quote one of them, reach the model as untrusted_text; ids are left
out, numbers, days and the conditions of the rule stay plain. Nothing here recommends a trade.
"""
from __future__ import annotations

import asyncio
import json
from typing import Any, Dict, Iterator, List, Mapping, Optional

from core import agent_tools, proposals
from core.tools import Tool, ToolParameter, ToolParameterType

from ._envelope import UNTRUSTED_NOTE, error, fence, fit, guarded, not_proposed, now_iso, proposal_response
from .rule_tools import WHY, WORDS

SOURCE = '我的规则（本机计算）'
PROPOSED_BY = 'agent:chat'
MAX_CHARS = 14000
MOST_VERSIONS = 5
DEPARTED = {**WHY, 'early': WORDS['early']}
PROGRAM = '这是程序算好的结果，只能解释。规则是用户自己定的，不要据此建议买卖，也不要替用户下“没纪律”之类的结论。'
NO_RULE = '还没有在用的规则。用户可以在“交易复盘 › 按规则对账”里选一条；用户说出想要的规则时，也可以用 propose_my_rule 起草，用户确认后才生效。'
BEHIND = 'prices_behind 里的股票还没有最近一个交易日的收盘价，结果按已有的收盘价算；这里不会去取行情。'
UNITS = {'in_use': '规则用过的日子，第一个和最后一个交易日；until 为 null 是现在还在用', 'requests': '规则要求卖、他还拿着的；resting 是先不提醒的：still 为 false 是卖出条件现在不成立，answers 里最后一句是“想好了，这次不按规则”的是他自己说这次不按规则',
         'kind': 'signal 卖出条件，stop 止损，target 止盈，trailing 从最高价回落，max_hold 拿满了天数',
         'decided': '规则作出决定的那个收盘日；close 是那天的收盘价',
         'to_sell': '按规则该卖的那天和价格；day 为 null 是还没到，wait：next 下一个交易日开盘，limit 一字跌停卖不掉，halt 停牌，missing 那天的收盘价还没有、可能停牌。'
                    'parts 不空时不是同一天该卖，每天多少股在里面',
         'sessions': '该卖那天以后过了几个交易日',
         'level': 'pct 是规则的百分数，price 是它从哪个价格算起（from：buy 买入价，taken 接手价，high 最高价），line 是到了的那个价，after_splits 是它合现在的价格',
         'woken': '条件曾经不成立、先不提醒，用 day 那天的收盘价看又成立了',
         'price_now': 'close 是最近一个收盘价，pct 是它比 level 的 line 高（负数是低）百分之几',
         'bought_since': '规则要求卖以后又买的，不在 shares 里，从买入价另算',
         'bought_by_rule': 'false：这批买入规则本来就没有要求',
         'looking_back': '定下规则以来：followed 照做了的（卖了以后和再拿 20 个交易日比），departed 没照做的（和照做比）；more 多拿，less 少拿，better 卖了以后更低，worse 卖了以后更高，'
                         'even 一样，open 还没定；cny 是人民币差额。结论只有 said 里的话，次数太少时不要自己下结论',
         'price': '价格，按这只股票自己的币种', 'shares': '股，不含已经卖掉的；sold_part 为 true 是要求卖的已经卖了一部分'}


# -- reading ---------------------------------------------------------------------------------------------

def _rule(version: Optional[Mapping]) -> Optional[Dict[str, Any]]:
    if version is None:
        return None
    left = version['left_out']
    return {**{key: version[key] for key in ('name', 'sentence', 'starts', 'confirmed_at', 'judges_entry')},
            'left_out': {'accounts': [{'account': name} for name in left['accounts']], 'tickers': left['tickers']}}


def _answers(item: Mapping) -> List[Dict[str, str]]:
    return [{'said': answer['label'], 'on': answer['on']} for answer in item['answers']]


def _request(item: Mapping) -> Dict[str, Any]:
    level, now, added = item['level'], item['now'], item['added']
    return {**{key: item[key] for key in ('ticker', 'name', 'account', 'shares')}, 'kind': item['reason'],
            **{key: item[key] for key in ('because', 'decided', 'close', 'seen')},
            'level': level and {**{key: level[key] for key in ('pct', 'from', 'price', 'line')}, 'after_splits': level['now']},
            'to_sell': {key: item[key] for key in ('day', 'price', 'wait', 'due_on', 'parts')},
            'price_now': now and {key: now[key] for key in ('day', 'close', 'pct')},
            'bought_since': added and {key: added[key] for key in ('day', 'shares')},
            **{key: item.get(key) for key in ('sessions', 'still', 'new', 'sold_part', 'bought_by_rule', 'old_rule', 'again', 'woken', 'problem')}, 'answers': _answers(item)}


def _departure(item: Mapping) -> Dict[str, Any]:
    return {'what': DEPARTED[item['code']], **{key: item[key] for key in ('ticker', 'name', 'account', 'day', 'shares', 'price', 'rule_day', 'last_signal', 'sessions')},
            'sell_condition_true_now': item['asks_sale'], 'answers': _answers(item)}


def _looking_back(clock: Any) -> Optional[Dict[str, Any]]:
    """回看 as the page has it, without its single cases; None before the first rule and while there is no case."""
    from core.my_rule import review
    try:
        found = review.reflection(clock)
    except LookupError:                      # no rule yet
        return None
    if not found['cases']:
        return None
    return {**{key: found[key] for key in ('since', 'to', 'followed', 'departed')}, 'said': [line['text'] for line in found['say']],
            'reasons': [{'said': reason['label'], 'count': reason['count']} for reason in found['reasons']],
            'rule_before_the_change': ''.join(found['shadow']['text']) if found['shadow'] else None}


def _read() -> Dict[str, Any]:
    from core.market.runtime import get_market_runtime          # the calculation is loaded with the first question
    from core.my_rule import service
    from core.trade_review import ReviewUnavailable
    clock = get_market_runtime().clock
    try:
        state = service.state(clock)
        looking_back = _looking_back(clock)
    except ReviewUnavailable as exc:
        return error(SOURCE, exc.reason)
    rule, behind = state['rule'], (state['update'] or {'tickers': []})['tickers']
    told = fence({
        'rule': _rule(rule), 'next': _rule(state['next']), 'in_use': state['spans'],
        'earlier_rules': [{key: version[key] for key in ('name', 'sentence', 'starts', 'stopped')} for version in state['versions'][:MOST_VERSIONS]],
        'requests': [*map(_request, state['requests']), *(_request(item['sale']) for item in state['news'] if item.get('sale'))],
        'resting': [_request(item) for item in state['quiet']],
        'departures': [_departure(item) for item in state['news']],
        'happened': [{'text': item['text']} for item in state['notes']],
        'cannot_be_watched': [{key: item[key] for key in ('ticker', 'name', 'account', 'reason', 'last_day')} for item in state['unwatched']]})
    payload = {'source': SOURCE, 'fetched_at': now_iso(), 'data_date': max((close['to'] for close in state['closes'] if close['to']), default=None),
               **told, 'looking_back': looking_back, 'requests_available': len(told['requests']), 'holdings': state['holdings'], 'closes': state['closes'], 'checked_at': state['checked_at'],
               'prices_behind': behind, 'units': UNITS, 'notes': [PROGRAM, *([] if rule else [NO_RULE]), *([BEHIND] if behind else [])],
               'untrusted_note': UNTRUSTED_NOTE}
    for rows in ('earlier_rules', 'happened', 'cannot_be_watched', 'resting', 'departures', 'requests'):        # the requests go last
        fit(payload, rows, MAX_CHARS)
    return payload


# -- proposing -------------------------------------------------------------------------------------------

def _words(content: Any) -> Iterator[str]:
    """The strings the model wrote into the rule: a message about it may repeat one."""
    if isinstance(content, str):
        yield content
    elif isinstance(content, dict):
        for name, inner in content.items():
            yield str(name)
            yield from _words(inner)
    elif isinstance(content, list):
        for inner in content:
            yield from _words(inner)


def _problems(found: List[Mapping], given: List[str]) -> List[Dict[str, Any]]:
    """What is wrong with the rule and where. A text that repeats words of the model's is fenced, as a refusal is (``not_proposed``)."""
    def shown(text: Any) -> Any:
        return not_proposed(ValueError(text), given)['error'] if text else None
    return [{'where': shown(item['path']), 'message': shown(item['message']), 'hint': shown(item.get('hint'))} for item in found]


def _propose(rule: Any, name: str) -> Dict[str, Any]:
    from backtesting.strategies.spec import check_spec
    from core.my_rule import proposal as kind        # registers it
    if isinstance(rule, str):                # some models write an object as text
        try:
            rule = json.loads(rule)
        except ValueError:
            pass
    given = [word for word in (*_words(rule), name) if word not in FORMAT]       # not the words of the format itself
    spec, found = check_spec(rule)
    if spec is None:
        return {**error(SOURCE, '这条规则写得不对，还没有提出；按 problems 改好再提一次'), 'problems': _problems(found, given), 'status': 'not_proposed'}
    try:
        proposal = proposals.propose(kind.KIND, {'name': name, 'rule': rule}, PROPOSED_BY)
    except proposals.ProposalError as exc:
        return not_proposed(exc, given)
    told = proposal_response(proposal, message='还没有生效。请用户在页面上的“待确认”里看过那一句话再确认；确认以前规则没有任何变化。'
                                               'summary 是程序按规则写出来的，请照它转述，不要换成自己的说法。')
    return {**told, 'warnings': _problems(found, given)} if found else told


FORMAT = ('规则，JSON 对象：{"version":2,"entry":买入,"exits":[卖出条件,…],"stop_pct":亏百分之几止损,"target_pct":赚百分之几止盈,'
          '"trailing_pct":从买入后最高价回落百分之几卖出,"max_hold_days":最多拿几个交易日,"cooldown_days":卖出后隔几个交易日才再买}，用不到的不写。'
          '只管卖出的规则，买入写 {"rule":"always"}；要管买入就写条件。'
          '条件：{"rule":"compare","left":指标,"op":">"、"<"、">="、"<="、"cross_above" 或 "cross_below","right":指标或数字}，'
          '也可以是 {"all":[条件,…]} 或 {"any":[条件,…]}；exits 里任一条成立就卖。'
          '指标：{"indicator":"close"}、{"indicator":"sma","period":20}；常用的还有 ema、rsi、highest、lowest、highest_close、lowest_close（之前 N 天，不含当天）、'
          'volume、volume_sma、change_pct（都用 period）、macd_dif、macd_dea。'
          '例：亏 8% 就走 {"version":2,"entry":{"rule":"always"},"exits":[],"stop_pct":8}；跌破 20 日均线就走 '
          '{"version":2,"entry":{"rule":"always"},"exits":[{"rule":"compare","left":{"indicator":"close"},"op":"<","right":{"indicator":"sma","period":20}}]}')


@agent_tools.register
def my_rule_tools(runtime):
    @guarded(SOURCE)
    async def read_my_rule() -> dict:
        return await asyncio.to_thread(_read)

    @guarded(SOURCE)
    async def propose_my_rule(rule: Any, name: str) -> dict:
        return await asyncio.to_thread(_propose, rule, name)

    return [
        Tool(name='read_my_rule',
             description=('读取“我的规则”：用户自己定的那条买卖规则、它现在要求卖而用户还拿着的股票、最近没按规则做的买卖，用户当时说的原因，以及回看里照做和没照做各几次、结果怎样。'
                          '由程序按最近的收盘价算好，和页面相同；只读，不会下载行情，也不是买卖建议。历史上的差额用 check_trades_by_rule 查。'),
             parameters=[], function=read_my_rule),
        Tool(name='propose_my_rule',
             description=('把用户说的一句话写成规则，提出（不是执行）作为“我的规则”，以后每天收盘后替用户看着。用户在页面上确认后，从下一个交易日起才生效。'
                          '只在用户明确想定规则或换规则时使用；百分数、天数和价格只能用用户说过的，没说清楚先问，不要自己挑数字。不得声称已经生效。'),
             parameters=[ToolParameter('rule', ToolParameterType.OBJECT, FORMAT),
                         ToolParameter('name', ToolParameterType.STRING, '规则的名字，用户自己的说法，几个字，例如“亏 8% 就走”')],
             function=propose_my_rule)]
