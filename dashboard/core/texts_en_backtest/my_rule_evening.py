"""English of the evening run and the notification of the standing rule (core/my_rule/evening.py)."""
ENGLISH = {
    '我的规则': 'My rule',
    '最多拿 10 天，亏 12% 就走': 'Hold 10 days at most, out at a loss of 12%',      # the rules of the demos
    '最多拿 40 天': 'Hold 40 days at most',
    # the notification
    '\n': '\n',
    '{name}：{what}': '{name}: {what}',
    '还有 {count} 只，点开看全部。': '{count} more; open this to see all of them.',
    '另外，{what}': 'Also: {what}',
    '还有 {count} 只之前就要求卖：{names}。': 'Asked for before, {count} more: {names}.',
    '都是之前就要求卖的，还没有卖：{names}。': 'Asked for before and not sold yet: {names}.',
    '之前就要求卖的，还没有卖。': 'Asked for before and not sold yet.',
    '{name}：{day}又买的不在里面，从买入价另算。': '{name}: what you bought on {day} is not part of this; it counts from its own purchase price.',
    # what made the rule ask
    '{day}{what}': '{day}: {what}',
    '{day}到了止损价（止损 {pct}%）': '{day}: the stop was reached (stop {pct}%)',
    '{day}到了止盈价（止盈 {pct}%）': '{day}: the target was reached (target {pct}%)',
    '{day}从最高价回落了 {pct}%': '{day}: {pct}% below the highest price',
    '{day}买入，规则没有要求买，现在就满足卖出条件。':
        'Bought on {day}; the rule did not ask for it, and its sell condition is already true.',
    '{day}规则要求卖，还没有了结，现在核对不了。': 'The rule asked for a sale on {day}; it is still open and cannot be checked now.',
    # when it is to be sold
    '{what}，已经过了 {count} 个交易日。': '{what}. {count} trading {count:day has|days have} passed since it was to be sold.',
    '{what}，最早该卖的一部分已经过了 {count} 个交易日。': '{what}. {count} trading {count:day has|days have} passed since the first part of it was to be sold.',
    '{day}收盘又到了止损价（止损 {pct}%）。': 'on {day} it closed at the stop or below again (stop {pct}%).',
    '{day}收盘又到了止盈价（止盈 {pct}%）。': 'on {day} it closed at the target or above again (target {pct}%).',
    '{day}收盘又从最高价回落了 {pct}%。': 'on {day} it closed {pct}% below its highest price again.',
    '{day}卖出条件又成立了：{what}。': 'on {day} the sell condition was met again: {what}.',
    '{what}。按规则，{parts}。': '{what}. By the rule {parts}.',
    '一部分当天就该卖': 'some were to be sold that same day',
    '一部分 {day}开盘该卖': 'some were to be sold at the open of {day}',
    '一部分下一个交易日开盘卖': 'some are to be sold at the next open',
    '一部分等能卖的那天开盘卖': 'some at the open of the first day on which they can be',
    '{what}。{when}': '{what}. {when}',
    '按规则，下一个交易日开盘卖。': 'By the rule, it is to be sold at the next open.',
    '一字跌停，那天卖不掉。能卖的那天开盘卖。': 'It was locked at the down limit and could not be sold that day. It is to be sold at the first open at which it can be.',
    '停牌，卖不掉。复牌那天开盘卖。': 'It is halted and cannot be sold. It is to be sold at the open when trading resumes.',
    '{day}的收盘价还没有，可能停牌。能卖的那天开盘卖。': 'There is no close of {day} yet; it may be halted. It is to be sold at the first open at which it can be.',
    '按规则，当天就该卖。': 'By the rule, it was to be sold that day.',
    '按规则，{day}开盘该卖。': 'By the rule, it was to be sold at the open of {day}.',
    # why it speaks again
    '从你 {day}说这次不按规则起，{since}。': 'Since you said on {day} that you would not follow the rule this time, {since}.',
    '又跌了 {pct}%': 'it has fallen another {pct}%',
    '卖出条件又成立了': 'its sell condition has become true again',
    '过了 {count} 个交易日，卖出条件还成立': '{count} trading days have passed and its sell condition is still true',
    # the month before
    '{month}的回看好了': 'Looking back on {month}',
    '照做 {followed} 次，没照做 {departed} 次。': '{followed} {followed:time|times} by the rule, {departed} {departed:time|times} not.',
    # days
    '{month} {day} 日': '{month} {day}',
    '{year} 年 {day}': '{day}, {year}',
    '1 月': 'Jan', '2 月': 'Feb', '3 月': 'Mar', '4 月': 'Apr', '5 月': 'May', '6 月': 'Jun',
    '7 月': 'Jul', '8 月': 'Aug', '9 月': 'Sep', '10 月': 'Oct', '11 月': 'Nov', '12 月': 'Dec',
    # what a run came to
    '现在没有在用的规则': 'No rule is in force now',
    '规则正要求卖 {count} 只': 'The rule asks for the sale of {count} {count:stock|stocks}',
    '规则现在没有要求卖的': 'The rule asks for no sale now',
    '{summary}；{count} 只还没有最近一个交易日的收盘价': '{summary}; {count} {count:stock has|stocks have} no close of the last session yet',
    '{summary}；{time} 再看': '{summary}; the next look is at {time}',
    '规则还没有开始': 'The rule has not begun yet',
    '那天晚上没有再看，后来到的收盘价算在下一次里': 'There was no later look that evening; closes that came late count in the next run',
}
