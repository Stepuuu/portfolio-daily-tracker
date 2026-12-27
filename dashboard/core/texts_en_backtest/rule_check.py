"""The English of 按规则对账: core/rule_check/words.py, core/rule_check/service.py."""

ENGLISH = {
    # core/rule_check/words.py: the rules
    '这条规则从来不要求卖出，没有可以核对的': 'This rule never asks for a sale, so there is nothing to check',
    '这条规则没有买入条件，只核对卖出': 'This rule has no buy condition, so only sales are checked',
    '没有这条规则，可能已经删掉了': 'There is no such rule; it may have been deleted',
    # why there is no sum
    '这段时间没有买入': 'There are no purchases in this period',
    '股票都去掉了': 'Every stock is left out',
    '买入都在最近一个收盘价之后，要等收盘价出来': 'Every purchase came after the last close; they wait for the next one',
    '没有一批持股能核对，原因在最下面': 'No holding could be checked; the reasons are at the bottom of the page',
    '算在买入里': 'With the purchases',
    # why a stock is not judged
    '还没有存过它的行情': 'Its prices have not been stored yet',
    '这类代码没有行情可用': 'There is no source of prices for this kind of code',
    '行情核对没有通过：{text}': 'Its prices did not pass their check: {text}',
    '买卖加起来和持股数量对不上，差得比送股零头多':
        'The trades do not add up to the shares held, and the gap is larger than the fractions bonus shares leave',
    '{day} 有一笔一样的买卖分在两个账户，像是转户，现在还核对不了转过户的股票':
        'On {day} the same trade stands as a sale in one account and a purchase in another, which looks like shares moved between '
        'accounts; stocks that were moved cannot be checked yet',
    '{day} 没有日线，那天的买卖没法核对': 'There are no prices of {day}, so the trades of that day cannot be checked',
    '{day} 的成交价 {price} 不在当天最低 {low} 到最高 {high} 之间，可能是日期或价格记错了':
        'The price {price} booked on {day} is not between the low {low} and the high {high} of that day; the date or the price may be wrong',
    '行情里 {day} 起 1 股变 {ratio} 股，账本里没有记': 'In the prices 1 share became {ratio} from {day} on; the ledger has no entry for it',
    '账本在 {day} 记了 1 股变 {ratio} 股，行情里没有这次拆分': 'The ledger says that 1 share became {ratio} on {day}; the prices show no such split',
    '账本在 {booked_day} 记的是 1 股变 {booked} 股，行情里 {day} 是 1 股变 {ratio} 股':
        'The ledger says that 1 share became {booked} on {booked_day}; in the prices 1 share became {ratio} on {day}',
    '{day} 有配股，不知道你有没有参加': 'There was a rights issue on {day}, and it is not known whether you took part',
    '第一次买入之前只有 {have} 天行情，这条规则要看 {need} 天':
        'There are prices of only {have} {have:day|days} before the first purchase; this rule needs {need}',
    '这条规则要看 {need} 天行情，还差 {lacks} 天': 'This rule reads {need} days of prices; {lacks} {lacks:day is|days are} still missing',
    '两种算法的结果对不上，先不给出': 'Two ways of working it out disagree, so no figure is given',
    '这只股票这次没有算成，其他股票不受影响': 'This stock could not be worked out this time; the others are not affected',
    '一次最多核对 {most} 只股票，先看最近买卖过的': 'At most {most} stocks are checked at once, those traded last first',
    # why shares of the beginning are not judged
    '账本开始时就有的，不知道哪天、多少钱买的；这条规则的{what}要从买入那天算起':
        'Held when the ledger began, so the day and the price of the purchase are not known; these parts of the rule count from it: {what}',
    '账本开始时就有的，不知道哪天买的；{day} 收盘（账本开始那天）卖出条件已经成立，说不出规则是哪天要求卖的':
        'Held when the ledger began, so the day of the purchase is not known; at the close of {day}, the day the ledger began, a sell '
        'condition was already true, so it cannot be said on which day the rule asked for the sale',
    '止损': 'Stop-loss',
    '止盈': 'Target',
    '回落': 'Fall from the high',
    '最长持有': 'Longest holding time',
    # why the rule asked for a sale
    '止损 {pct}%': 'Stop {pct}%',
    '止盈 {pct}%': 'Target {pct}%',
    '从最高点回落 {pct}%': '{pct}% below the highest price',
    '持有满 {days} 个交易日': 'Held for {days} trading {days:day|days}',
}
