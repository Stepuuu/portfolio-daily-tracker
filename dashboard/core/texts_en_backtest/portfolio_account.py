"""English of several stocks in one account: the account, its days, the exchange rates and the methods (backtesting/portfolio)."""
ENGLISH = {
    # portfolio/engine.py
    '一手太贵：一手 {lot}，分到 {share}': 'One lot is too dear: a lot costs {lot}, its share is {share}',
    '跌停，卖不掉': 'At the lower price limit, could not be sold',
    '涨停，买不到': 'At the upper price limit, could not be bought',
    '停牌': 'Trading halted',
    '钱不够，还在等卖出的钱': 'Not enough cash, still waiting for the money of a sale',
    '钱不够': 'Not enough cash',
    '当天成交太少，只成交了一部分': 'Too little traded that day, only a part was filled',
    '还没上市': 'Not listed yet',
    '卖得的钱不够付费用，账户里也没有钱可以垫': 'The sale brings less than its fees, and there is no cash to pay the rest',
    '最后一天按收盘价算，没有扣卖出的费用和税。': 'The last day is valued at the close; the fees and taxes of a sale are not taken off.',
    '{name} {date} 才上市，在那以前它的份额留作现金。': '{name} was listed only on {date}; until then its share stays in cash.',
    '换汇按当天的参考汇率再扣 {cost}%。真实的换汇有额度，钱在市场之间转也要时间，这里没有算。':
        'Money is exchanged at the reference rate of the day less {cost}%. In reality there are quotas for changing money, and moving it '
        'between markets takes time; neither is counted here.',

    # portfolio/rates.py
    '汇率由欧洲中央银行每天公布的参考汇率换算。': 'Exchange rates are worked out from the daily reference rates of the European Central Bank.',
    '没有 {day} 的汇率，暂时不能把不同货币的股票放在一起测。请稍后再试，或者只选一种货币的股票。':
        'There is no exchange rate for {day}, so stocks in different currencies cannot be tested together for now. Please try again later, '
        'or choose stocks of one currency only.',
}
