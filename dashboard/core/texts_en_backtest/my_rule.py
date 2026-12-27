"""English of the standing rule (core/my_rule)."""
ENGLISH = {
    # core/rule_check/words.py: the ready-made rules that only sell, and the standing rule on that page
    '亏 {pct}% 就走': 'Down {pct}%, out',
    '亏 {pct}% 就走，赚了也别全还回去': 'Down {pct}%, out, and do not give a gain back',
    '跌破 {days} 日均线就走': 'Below the {days}-day average, out',
    '跌破前 {days} 日最低价就走': 'Below the low of the last {days} days, out',
    '我的规则从 {day} 起算，到现在还没有可以核对的': 'My rule counts from {day} on; there is nothing to check yet',
    # core/my_rule/words.py: what he can answer
    '看到一条消息': 'I saw some news',
    '下不了手': 'I could not bring myself to sell',
    '怕卖完又涨': 'I feared it would rise once I had sold',
    '没法卖': 'It could not be sold',
    '忘了': 'I forgot',
    '想好了，这次不按规则': 'I have thought it over: not by the rule this time',
    '拿着不踏实': 'Holding it made me uneasy',
    '怕赚的又没了': 'I feared the gain would be gone again',
    '想好了才卖': 'I had thought it over before I sold',
    '怕错过': 'I feared missing out',
    '忘了看规则': 'I forgot to look at the rule',
    '想好了才买': 'I had thought it over before I bought',
    # why a question gets no answer
    '还没有定过规则': 'No rule has been set yet',
    '现在没有在用的规则': 'No rule is in force now',
    '规则、不归它管的，或者开始的日子刚刚变了，请重新看一遍再定':
        'The rule, what it leaves out or the day it begins has just changed; look at it again before you decide',
    '和现在的规则一样，没有要改的': 'This is the same as the present rule; there is nothing to change',
    '现在没有这一条，可能已经卖了，或者账本更正过': 'This one is not open now; it may have been sold, or the ledger was corrected',
    '这一条没有这个选项': 'This one has no such option',
    '没有这份待确认的记账': 'There is no such booking to confirm',
    # days
    '{month} {day} 日': '{month} {day}',
    '{year} 年 {day}': '{day}, {year}',
    '1 月': 'Jan', '2 月': 'Feb', '3 月': 'Mar', '4 月': 'Apr', '5 月': 'May', '6 月': 'Jun',
    '7 月': 'Jul', '8 月': 'Aug', '9 月': 'Sep', '10 月': 'Oct', '11 月': 'Nov', '12 月': 'Dec',
    # said once
    '{name}：规则 {day}开盘 {price} 又买回，{decided}的要求到此为止。':
        '{name}: the rule bought it back at the open of {day} at {price}; its request of {decided} ends here.',
    '{name}：账本或行情更正以后，{decided}的要求不成立了。': '{name}: after a correction of the ledger or the prices, the request of {decided} no longer stands.',
    '{name}收盘 {close}，回到止损价 {line} 上面了，先不提醒；再跌破会再说。':
        '{name} closed at {close}, back above the stop of {line}. No reminder for now; there will be one if it falls below again.',
    '{name}收盘 {close}，回到回落线 {line} 上面了，先不提醒；再跌破会再说。':
        '{name} closed at {close}, back above the trailing line of {line}. No reminder for now; there will be one if it falls below again.',
    '{name}收盘 {close}，又低于止盈价 {line} 了，先不提醒；再到会再说。':
        '{name} closed at {close}, below the target of {line} again. No reminder for now; there will be one when it is reached again.',
    '{name}收盘 {close}，{decided}的卖出条件不成立了，先不提醒；再成立会再说。':
        '{name} closed at {close}; the sell condition of {decided} is no longer true. No reminder for now; there will be one when it is true again.',
    '{name} {day}没有成交价，可能停牌，有了再看。': '{name} had no price on {day}; it may be halted. It is looked at again when there is one.',
    # before a choice
    '按最近的收盘价，第一个晚上就会要求卖。': 'At the last close it would be asked for on the first evening.',
    '按最近的收盘价，第一个晚上会要求卖 {count} 只：{names}。':
        'At the last closes, the first evening would ask for the sale of {count} {count:stock|stocks}: {names}.',
    '按最近的收盘价，第一个晚上会多要求卖 {count} 只：{names}。':
        'At the last closes, the first evening would ask for the sale of {count} more {count:stock|stocks}: {names}.',
    '按最近的收盘价，第一个晚上不会多要求卖哪只。': 'At the last closes, the first evening would not ask for another sale.',
    '行情还不够，说不了第一个晚上会要求卖哪些。': 'There are too few prices yet to say what the first evening would ask to sell.',
    '按最近的收盘价，第一个晚上还不会要求卖哪只。': 'At the last closes, the first evening would not ask for a sale.',
    '有 {count} 只还说不准。': 'For {count} {count:stock|stocks} it cannot be said yet.',
    '{names} 已经要求卖，换了规则也还在。': 'The sale of {names} is asked for already; that stays when the rule changes.',
    '以前那段的记录还在，新的从接手价重新算。': 'The record of the time before stays; the new one counts anew from the takeover price.',
    '停用时要求卖的 {names} 不再提醒，记录还在；新的从接手价重新算。':
        'What was asked for when the rule was stopped ({names}) is not said again; its record stays, and the new rule counts anew from the takeover price.',
    '现在这条规则才用了 {days} 个交易日，还没有照它卖过，看不出好坏。':
        'The present rule has been in use for {days} trading {days:day|days} and no sale followed it yet; whether it is any good cannot be seen.',
    '照现在这条规则卖过 {count} 次，都还不到 20 个交易日，看不出好坏。':
        '{count} {count:sale|sales} followed the present rule, all less than 20 trading days ago; whether it is any good cannot be seen.',
    '照现在这条规则卖过、有结果的才 {count} 次，看不出好坏。':
        'Only {count} {count:sale|sales} by the present rule {count:has|have} a result; whether it is any good cannot be seen.',
    '已经有结果的里面，{count} 次没按规则，少拿了；这说的不是规则好坏。': 'Of what has a result, {count} {count:time|times} the rule was not followed, with less money in the end. That says nothing about the rule.',
    '已经有结果的里面，{count} 次没按规则，少拿了 ¥{cny}；这说的不是规则好坏。':
        'Of what has a result, {count} {count:time|times} the rule was not followed, ¥{cny} less in all. That says nothing about the rule.',
    '新规则没有止损（现在是 {old}%）。': 'The new rule has no stop (it is {old}% now).',
    '止损从 {old}% 放宽到 {new}%：只对还没到线的股票有用。': 'The stop goes from {old}% to {new}%: that matters only for stocks that have not reached it.',
    '新规则不看从最高价回落多少（现在是 {old}%）。': 'The new rule does not look at the fall from the highest price (it is {old}% now).',
    '回落从 {old}% 放宽到 {new}%：只对还没到线的股票有用。':
        'The fall from the highest price goes from {old}% to {new}%: that matters only for stocks that have not reached it.',
    '30 天里已经换过 {count} 次，每条都用得不久。': 'The rule was changed {count} {count:time|times} within 30 days; none was in use for long.',
    '{name} 正要求卖；不归规则管以后不再提醒，记录还在。': 'The sale of {name} is asked for now. Once it is left out there is no reminder; the record stays.',
    # before a purchase
    '按你的规则，现在不会买{name}：到 {to}收盘，最近 3 个交易日买入条件都不成立（{because}）。':
        'By your rule, {name} would not be bought now: up to the close of {to}, its buy condition was not true in the last 3 trading days ({because}).',
    '按你的规则，现在不会再买{name}：规则手里还有货。': 'By your rule, no more of {name} would be bought now: the rule still holds some.',
    '按你的规则，现在不会买{name}：规则 {day}刚卖出，要隔 {count} 个交易日。':
        'By your rule, {name} would not be bought now: the rule sold it on {day} and waits {count} trading {count:day|days}.',
    '按你的规则，现在不会买{name}：规则 {day}开盘卖出，要隔 {count} 个交易日。':
        'By your rule, {name} would not be bought now: the rule sells it at the open of {day} and waits {count} trading {count:day|days}.',
    '按你的规则，现在不会买{name}：买入条件上一次成立是 {day}，那时规则手里还有货，后来才卖出。':
        'By your rule, {name} would not be bought now: its buy condition was last true on {day}, when the rule still held some; it sold them later.',
    '按你的规则，现在不会买{name}：规则手里本来就有货，后来卖出了，买入条件没有再成立过。':
        'By your rule, {name} would not be bought now: the rule held some from the beginning and sold them; its buy condition has not been true since.',
    '规则 {day}就买了{name}，现在买已经晚了 {count} 个交易日。': 'The rule bought {name} on {day}; buying now is {count} trading {count:day|days} late.',
    '你的规则正要求卖{name}，从 {day}收盘起。': 'Your rule has been asking for the sale of {name} since the close of {day}.',
    '{name}到 {to}收盘已经满足卖出条件（{because}）。现在买进来，规则下一个收盘就可能要求卖。':
        'At the close of {to}, the sell condition of {name} was already true ({because}). If you buy now, the rule may ask for a sale at the next close.',
    '你的规则没有要求买{name}：那几天买入条件都不成立。': 'Your rule did not ask to buy {name}: its buy condition was not true on those days.',
    '你的规则没有要求买{name}：那时规则手里还有货。': 'Your rule did not ask to buy {name}: it still held some then.',
    '你的规则没有要求买{name}：那时规则刚卖出，还在隔着。': 'Your rule did not ask to buy {name}: it had just sold it and was still waiting.',
    '规则 {day}就买了{name}，这一笔晚了 {count} 个交易日。': 'The rule bought {name} on {day}; this one was {count} trading {count:day|days} late.',
    '你的规则没有要求买{name}：买入条件上一次成立是 {day}，那时规则手里还有货，后来才卖出。':
        'Your rule did not ask to buy {name}: its buy condition was last true on {day}, when the rule still held some; it sold them later.',
    '你的规则没有要求买{name}：规则手里本来就有货，后来卖出了，买入条件没有再成立过。':
        'Your rule did not ask to buy {name}: the rule held some from the beginning and sold them; its buy condition has not been true since.',
    # a proposal
    '助手起草的规则': 'Rule drafted by the assistant',
    '给这条规则起个名字': 'Give the rule a name',
    '名字最多 {count} 个字': 'A name has at most {count} characters',
    '以后就按这条规则：{sentence}从下一个交易日起，拿着的 {count} 只从接手价算起。':
        'From now on by this rule: {sentence} It begins with the next trading day; the {count} {count:stock|stocks} you hold count from the takeover price.',
    '换成这条规则：{sentence}从下一个交易日起；以前的不会重算，手里的股票还从原来的买入价或接手价算。':
        'Change to this rule: {sentence} It begins with the next trading day. Nothing earlier is worked out again, and the shares you hold still count '
        'from their purchase price, or from the takeover price.',
}
