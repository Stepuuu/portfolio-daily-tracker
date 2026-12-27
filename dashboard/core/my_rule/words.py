"""我的规则: the sentences of the answers of ``/api/my-rule`` and of a proposal. The notification has its own (``evening``), the blocks of
the page too (frontend ``features/myRule/rule.ts``). Dates are written 3 月 6 日, of another year than this one 2025 年 12 月 30 日, and
never 今天: what is made in the evening may be read next morning."""
from __future__ import annotations

import re
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

from core.texts import Msg, msg

_HARD, _FEAR, _NEWS = 'hard', 'fear', 'news'
SAW_NEWS = msg('看到一条消息')
#: What he can answer, by what it is about, in the order of the buttons.
OPTIONS: Dict[str, Tuple[Tuple[str, str], ...]] = {
    'ask': ((_HARD, msg('下不了手')), (_FEAR, msg('怕卖完又涨')), (_NEWS, SAW_NEWS), ('blocked', msg('没法卖')), ('forgot', msg('忘了')),
            ('on_purpose', msg('想好了，这次不按规则'))),
    'sale': ((_HARD, msg('拿着不踏实')), (_FEAR, msg('怕赚的又没了')), (_NEWS, SAW_NEWS), ('on_purpose', msg('想好了才卖'))),
    'buy': ((_FEAR, msg('怕错过')), (_NEWS, SAW_NEWS), ('forgot', msg('忘了看规则')), ('on_purpose', msg('想好了才买')))}

MONTHS = (msg('1 月'), msg('2 月'), msg('3 月'), msg('4 月'), msg('5 月'), msg('6 月'),
          msg('7 月'), msg('8 月'), msg('9 月'), msg('10 月'), msg('11 月'), msg('12 月'))

#: Why a question gets no answer.
NO_RULE_YET = msg('还没有定过规则')
NOT_IN_FORCE = msg('现在没有在用的规则')
CHANGED = msg('规则、不归它管的，或者开始的日子刚刚变了，请重新看一遍再定')
SAME = msg('和现在的规则一样，没有要改的')
NOTHING_ASKED = msg('现在没有这一条，可能已经卖了，或者账本更正过')
NO_SUCH_CODE = msg('这一条没有这个选项')
NO_PROPOSAL = msg('没有这份待确认的记账')


def options(kind: str, *, late: bool = False, waiting: bool = False) -> List[Dict[str, str]]:
    """``late``: he has sold, too late; only then he can have forgotten it. ``waiting``: the shares could not be sold yet, so nothing was
    kept against the rule."""
    return [{'code': code, 'label': label} for code, label in OPTIONS[kind]
            if (kind != 'ask' or code != 'forgot' or late) and (not waiting or code == 'on_purpose')]


def label(kind: str, code: str) -> str:
    return dict(OPTIONS[kind]).get(code, code)


def day(text: str, today: str) -> str:
    """``today`` decides whether the year is said."""
    year, month, number = text.split('-')
    told = msg('{month} {day} 日', month=MONTHS[int(month) - 1], day=int(number))
    return told if year == today[:4] else msg('{year} 年 {day}', year=year, day=told)


def listed(names: Sequence[str]) -> str:
    return msg('、').join(names)


def condition(told: str) -> str:
    """收盘价小于 9.5 of 卖出条件 1：收盘价小于 9.5."""
    if isinstance(told, Msg):
        return told.values['text'] if told.key == '{name}：{text}' else told
    return re.sub(r'^(买入|卖出)条件 \d+：', '', told)


def conditions(told: Sequence[str]) -> str:
    return msg('，').join(map(condition, told))


# -- said once -------------------------------------------------------------------------------------------

def back(name: str, bought: str, price: str, decided: str) -> str:
    return msg('{name}：规则 {day}开盘 {price} 又买回，{decided}的要求到此为止。', name=name, day=bought, price=price, decided=decided)


def corrected(name: str, decided: str) -> str:
    return msg('{name}：账本或行情更正以后，{decided}的要求不成立了。', name=name, decided=decided)


def not_true(name: str, decided: str, close: str, reason: str, line: Optional[str]) -> str:
    """``line``: the price of the stop, the target or the trailing line in the shares of today."""
    if reason == 'stop' and line is not None:
        return msg('{name}收盘 {close}，回到止损价 {line} 上面了，先不提醒；再跌破会再说。', name=name, close=close, line=line)
    if reason == 'trailing' and line is not None:
        return msg('{name}收盘 {close}，回到回落线 {line} 上面了，先不提醒；再跌破会再说。', name=name, close=close, line=line)
    if reason == 'target' and line is not None:
        return msg('{name}收盘 {close}，又低于止盈价 {line} 了，先不提醒；再到会再说。', name=name, close=close, line=line)
    return msg('{name}收盘 {close}，{decided}的卖出条件不成立了，先不提醒；再成立会再说。', name=name, close=close, decided=decided)


def no_price(name: str, on: str) -> str:
    return msg('{name} {day}没有成交价，可能停牌，有了再看。', name=name, day=on)


# -- before a choice -------------------------------------------------------------------------------------

#: Of a stock in the table of the dialog.
TRUE_ALREADY = msg('按最近的收盘价，第一个晚上就会要求卖。')


def first_evening(names: Sequence[str], unknown: int, more: bool, known: bool = True) -> str:
    """Of the stocks he holds. ``unknown``: how many nobody can say it of; without ``known`` that are all. ``more``: the present rule asks for
    some already."""
    if not known:
        return msg('行情还不够，说不了第一个晚上会要求卖哪些。')
    values = {'count': len(names), 'names': listed(names)}
    if more:
        told = msg('按最近的收盘价，第一个晚上会多要求卖 {count} 只：{names}。', **values) if names else msg('按最近的收盘价，第一个晚上不会多要求卖哪只。')
    else:
        told = msg('按最近的收盘价，第一个晚上会要求卖 {count} 只：{names}。', **values) if names else msg('按最近的收盘价，第一个晚上还不会要求卖哪只。')
    return told + msg('有 {count} 只还说不准。', count=unknown) if unknown else told


def warn_asks(names: Sequence[str]) -> str:
    return msg('{names} 已经要求卖，换了规则也还在。', names=listed(names))


#: A second beginning after a stop.
WARN_BEFORE = msg('以前那段的记录还在，新的从接手价重新算。')


def warn_restart(names: Sequence[str]) -> str:
    return msg('停用时要求卖的 {names} 不再提醒，记录还在；新的从接手价重新算。', names=listed(names))


def warn_few(sessions: int, followed: int, settled: int) -> str:
    """``sessions``: for how long the present rule has been in force."""
    if not followed:
        return msg('现在这条规则才用了 {days} 个交易日，还没有照它卖过，看不出好坏。', days=sessions)
    if not settled:
        return msg('照现在这条规则卖过 {count} 次，都还不到 20 个交易日，看不出好坏。', count=followed)
    return msg('照现在这条规则卖过、有结果的才 {count} 次，看不出好坏。', count=settled)


def warn_discipline(count: int, cny: Optional[str]) -> str:
    """``cny`` None: there is no rate for one of the currencies."""
    if cny is None:
        return msg('已经有结果的里面，{count} 次没按规则，少拿了；这说的不是规则好坏。', count=count)
    return msg('已经有结果的里面，{count} 次没按规则，少拿了 ¥{cny}；这说的不是规则好坏。', count=count, cny=cny)


def warn_wider(which: str, old: str, new: Optional[str]) -> str:
    """``which``: stop, trailing. ``new`` None: the new rule has none."""
    if which == 'stop':
        return msg('新规则没有止损（现在是 {old}%）。', old=old) if new is None else \
            msg('止损从 {old}% 放宽到 {new}%：只对还没到线的股票有用。', old=old, new=new)
    return msg('新规则不看从最高价回落多少（现在是 {old}%）。', old=old) if new is None else \
        msg('回落从 {old}% 放宽到 {new}%：只对还没到线的股票有用。', old=old, new=new)


def warn_again(count: int) -> str:
    return msg('30 天里已经换过 {count} 次，每条都用得不久。', count=count)


def warn_out(name: str) -> str:
    return msg('{name} 正要求卖；不归规则管以后不再提醒，记录还在。', name=name)


# -- before a purchase -----------------------------------------------------------------------------------

def purchase(code: str, values: Mapping[str, Any]) -> str:
    """The line under the preview of a booking. ``values``: name; to, day (dates in words); count; because. ``past_…``: of a day whose close is known."""
    return {
        'no_signal': msg('按你的规则，现在不会买{name}：到 {to}收盘，最近 3 个交易日买入条件都不成立（{because}）。'),
        'adding': msg('按你的规则，现在不会再买{name}：规则手里还有货。'),
        'cooldown': msg('按你的规则，现在不会买{name}：规则 {day}刚卖出，要隔 {count} 个交易日。'),
        'sells_first': msg('按你的规则，现在不会买{name}：规则 {day}开盘卖出，要隔 {count} 个交易日。'),
        'sold_since': msg('按你的规则，现在不会买{name}：买入条件上一次成立是 {day}，那时规则手里还有货，后来才卖出。') if values['day'] else
        msg('按你的规则，现在不会买{name}：规则手里本来就有货，后来卖出了，买入条件没有再成立过。'),
        'late': msg('规则 {day}就买了{name}，现在买已经晚了 {count} 个交易日。'),
        'asks_sale': msg('你的规则正要求卖{name}，从 {day}收盘起。'),
        'exit_true': msg('{name}到 {to}收盘已经满足卖出条件（{because}）。现在买进来，规则下一个收盘就可能要求卖。'),
        'past_no_signal': msg('你的规则没有要求买{name}：那几天买入条件都不成立。'),
        'past_adding': msg('你的规则没有要求买{name}：那时规则手里还有货。'),
        'past_cooldown': msg('你的规则没有要求买{name}：那时规则刚卖出，还在隔着。'),
        'past_sold_since': msg('你的规则没有要求买{name}：买入条件上一次成立是 {day}，那时规则手里还有货，后来才卖出。') if values['day'] else
        msg('你的规则没有要求买{name}：规则手里本来就有货，后来卖出了，买入条件没有再成立过。'),
        'past_late': msg('规则 {day}就买了{name}，这一笔晚了 {count} 个交易日。')}[code].format(**values)


# -- a proposal ------------------------------------------------------------------------------------------

def proposal(sentence: str, holding: int, first: bool) -> str:
    """What he confirms: the sentence the program makes of the rule, not the one of the assistant."""
    if first:
        return msg('以后就按这条规则：{sentence}从下一个交易日起，拿着的 {count} 只从接手价算起。', sentence=sentence, count=holding)
    return msg('换成这条规则：{sentence}从下一个交易日起；以前的不会重算，手里的股票还从原来的买入价或接手价算。', sentence=sentence)
