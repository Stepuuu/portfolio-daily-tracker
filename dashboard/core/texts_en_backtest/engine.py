"""The English of the texts of the engine: backtesting/engine.py, broker/simulated.py, ledger.py, data/feed.py, cleaner.py,
strategies/base.py, rules.py."""

ENGLISH = {
    # backtesting/engine.py
    '{symbol}：{days} 全天只有一个价，正好是 5% 的涨跌停价，按 ST 股封死处理，当天不成交。行情里没有哪天是 ST 的记录，别的日子按 10% 的涨跌停算。':
        '{symbol}: on {days} there was one price all day, exactly the 5% limit. It is taken for a locked day of an ST share, with no fills. '
        'The prices do not say on which days it was ST; every other day has the 10% limit.',
    '{symbol} 有 {days} 个交易日（{first}~{last}）仍持有但没有当日行情（停牌、休市或数据缺失）：这些天按它此前最后一个收盘价估值，净值没有反映它在这些天的涨跌。':
        '{symbol} was held on {days} trading {days:day|days} ({first} to {last}) without prices (suspended, '
        'market closed or data missing): these days are valued at the last close before them, and the net value '
        'does not show its moves on these days.',
    '{symbol}：行情只到 {last}，而 {last_session} 已经收盘，取到的数据里没有这一天的日 K 线（数据源可能还没发布，也可能停牌）；结果截至 '
    '{last}，不含之后的交易日，稍后再运行会重新下载。':
        '{symbol}: the prices go only to {last}, although {last_session} has closed; the data received lacks the '
        'daily bar of that day (the source may not have published it yet, or the stock was suspended). The result '
        'ends on {last} without the later trading days; a later run downloads the prices again.',
    '{symbol}：{days} 的 K 线来自本地缓存里更早的一次下载，本次下载没有这些日期，无法核对复权锚点；数据在 {seams} 处由两次下载拼接而成，锚点不同就会在拼接处出现假的涨跌，结果可能失真。':
        '{symbol}: the daily bars of {days} come from an earlier download in the local cache. This download lacks '
        'these dates, so the base of the price adjustment cannot be checked. At {seams} the data joins two '
        'downloads; if their base differs, there is a false price move at the join and the result may be '
        'distorted.',
    '{symbol}：{days} 的 K 线是当天收盘前取得或存入的临时数据，不是当天最终的 K 线，没有用于回测，也没能重新下载；这些交易日没有行情，结果按缺少这些天计算。':
        '{symbol}: the daily bars of {days} were taken or stored before the close of the day and are not final. '
        'They were not used and could not be downloaded again; the result is worked out without prices on these '
        'trading days.',
    '{symbol}：本地缓存里 {day} 之前的 K 线来自另一次下载，没有和回测区间所在的那段数据核对过（复权锚点可能不同，中间也可能缺 K '
    '线），拼在一起可能出现假的涨跌，所以没有用作预热，也没能重新下载连贯的历史；预热期只用了 {day} 起的数据。':
        '{symbol}: the daily bars before {day} in the local cache come from another download and were never '
        'checked against the data of this period (the base of the price adjustment may differ, and bars may be '
        'missing in between). Joined, they could show false price moves, so they were not used for the warm-up, '
        'and a continuous history could not be downloaded again. The warm-up uses only the data from {day} on.',
    '{symbol}：请求区间包含今天，今天的日 K 线要等收盘后才是最终数据，没有用于回测，也没有存入缓存；结果截至最后一个已收盘的交易日 {last}。':
        '{symbol}: the period includes today, whose daily bar is final only after the close. It was neither used '
        'in the backtest nor stored in the cache; the result ends on the last trading day that has closed, {last}.',
    '{exc} (未启用本地缓存)': '{exc} (the local cache is not in use)',
    '（无）': '(none)',
    '{symbol} 在 {date} 配股：可以认购 {offered} 股，实际认购 {taken} 股；没有认购的部分在除权后损失约 {lost} 元。':
        '{symbol} offered rights on {date}: {offered} shares could be subscribed and {taken} were; the part not '
        'taken lost about {lost} when the price adjusted.',
    '策略里自己记住的价格在 {date} 除权后没有跟着调整，请用 stop_pct，或写 on_corporate_action。':
        'A price the strategy remembers itself was not adjusted on the ex-date {date}. Use stop_pct, or write '
        'on_corporate_action.',
    '{symbol}：之前的行情不够长，指标 {name} 到 {day} 收盘才有第一个数值，在这之前用到它的条件不会成立；收益从 '
    '{base} 收盘起算。可以把开始日期往后推，或把“提前读的天数”加大。':
        '{symbol}: there are too few prices before the period. The indicator {name} has its first value at the close of {day}; '
        'until then no condition that uses it is true. Returns count from the close of {base}. Start later, or have more days '
        'read before the start.',
    '{symbol}：没有取到 {start} 之前的行情，不知道那时有没有成交，所以 {day} 收盘后才做第一次决定。联网再运行一次，结果可能不同。':
        '{symbol}: the prices before {start} could not be fetched, so it is not known whether it was traded then; the first decision is made '
        'after the close of {day}. Run it once more online: the result may be another one.',
    '{symbol}：{last} 以后停牌，到 {base} 还没有复牌。第一次决定用 {last} 的收盘价；收益、利息和指数都从 {base} 收盘起算。':
        '{symbol}: trading was suspended after {last} and had not resumed by {base}. The first decision uses the close of {last}; return, '
        'interest and index are counted from the close of {base}.',
    '{symbol}：{start} 之前没有行情，所以 {day} 收盘后才做第一次决定，最早下一个交易日成交。':
        '{symbol}: there are no prices before {start}, so the first decision is made at the close of {day} and trades on the next session at the '
        'earliest.',
    '{symbol}：指标 {name} 在这段行情里一直没有数值（周期比行情还长，或者算不出来），用到它的条件不会成立。':
        '{symbol}: the indicator {name} never has a value on these prices (its period is longer than the data, or '
        'it cannot be worked out), so no condition that uses it is true.',
    # backtesting/engine.py: orders of a strategy
    '委托没有发出：{side} {symbol}，数量 {quantity}，价格 {price}，类型 {kind}。请检查这些数。':
        'The order was not sent: {side} {symbol}, quantity {quantity}, price {price}, type {kind}. Check these '
        'numbers.',
    'not_before 要写成日期，收到的是 {value}。': 'not_before must be a date; it was {value}.',
    '请写成 not_before="2024-06-05" 这样的年-月-日。': 'Write it as year-month-day: not_before="2024-06-05".',
    '下单时 {name} 不是一个数：{value}。': 'In the order, {name} is not a number: {value}.',
    '常见的原因是指标还没有数值，或者除以了 0。请先检查这个数，再下单。':
        'Usually an indicator has no value yet, or something was divided by 0. Check the number before you order.',
    '买多少只能写一种：quantity、pct_cash、weight 里选一个。': 'Say how much to buy in one way only: quantity, pct_cash or weight.',
    '例如 buy(weight=0.5) 是用一半的总资产买入。': 'buy(weight=0.5), for example, buys with half of the whole account.',
    'weight 要在 0 和 1 之间，收到的是 {value}。': 'weight must be between 0 and 1; it was {value}.',
    '0.5 是一半的总资产，1 是全部。': '0.5 is half of the account, 1 all of it.',
    '{name} 是百分之几，要大于 0、小于 100，收到的是 {value}。': '{name} is a percentage above 0 and below 100; it was {value}.',
    '8 是 8%。不要写成负数。': '8 is 8%. Do not write a negative number.',
    '卖出的 reason 只能是 "signal" 或 "max_hold"，收到的是 {value}。': 'The reason of a sale can only be "signal" or "max_hold"; it was {value}.',
    '想记下别的原因，请用 self.log("...")。': 'To note another reason, use self.log("...").',
    # data/feed.py: what a strategy may read
    '策略拿不到今天之后的数据（self.data.{name}）。': 'A strategy cannot get data from after today (self.data.{name}).',
    '要用指标请写 self.I.sma(20) 或 self.sma(20)，要用最近的行情请写 self.data.history(60)。':
        'For an indicator write self.I.sma(20) or self.sma(20), for recent prices self.data.history(60).',
    '策略不能改行情（self.data.{name}）。': 'A strategy cannot change the prices (self.data.{name}).',
    '要存自己的数值请写 self.{name} = ...。': 'To keep a value of your own, write self.{name} = ...',
    # run_record.py
    '除权除息的记录不能改（event.{name}）。': 'The record of a corporate action cannot be changed (event.{name}).',
    '要调整自己记住的价格，请写 self.{name} *= price_factor 这样的语句。':
        'To adjust a price you remember, write something like self.{name} *= price_factor.',
    # broker/ledger.py
    '账目对不上：{symbols} 的持股和成交、送转记录不一致，这次结果不能用。':
        'The books do not balance: the shares of {symbols} differ from the fills and the bonus shares on record. '
        'This result cannot be used.',
    '账目对不上：现金应为 {expected}，实际是 {cash}，这次结果不能用。':
        'The books do not balance: the cash should be {expected} and is {cash}. This result cannot be used.',
}
