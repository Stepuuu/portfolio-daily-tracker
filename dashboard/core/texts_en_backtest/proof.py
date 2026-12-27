"""The English of the texts of the statistics and checks: backtesting/analyzer."""

ENGLISH = {
    # backtesting/analyzer/caveats.py
    '现金按你设的每年 {rate} 计息，当时的市场利率最高约 {usual}：下面的收益里都有这样的利息，那不是方法赚的。':
        'The cash earned the {rate} a year that you set, while the market paid about {usual} at most: all returns below contain such interest, which no '
        'method earned.',
    '一手超过可用资金': 'one lot costs more than the cash available',
    '资金不足': 'not enough cash',
    '涨停买不进': 'could not be bought at the upper price limit',
    '跌停卖不出': 'could not be sold at the lower price limit',
    '停牌或缺少当日行情': 'suspended, or no prices that day',
    'T+1 当日不能卖出': 'T+1: cannot be sold on the day of purchase',
    '超过当日成交量的 10%': "more than 10% of the day's volume",
    '涨跌停排队只成交一部分': 'filled only in part in the queue at the price limit',
    '数量不足一手': 'less than one lot',
    '没有可卖持仓': 'nothing held that can be sold',
    '限价未触及': 'limit price not reached',
    '数量不是整手': 'not a whole number of lots',
    '数据结束时仍未成交': 'still not filled when the data ended',
    '持仓已被同一根K线上更早的卖出卖完': 'the holding was already sold by an earlier sale on the same daily bar',
    '卖出数量不符合整手规则（不足一手的零股须一次性全部卖出，不能卖零碎股数）':
        'the quantity to sell does not fit the lot rule (an odd lot has to be sold in full at once, not in parts)',
    '期末仍持有 {symbols}，按最后一个交易日（{date}）的收盘价估值并扣除卖出费用，未计滑点；这笔估值盈亏 {pnl} 已计入总收益，但不计入胜率等交易统计。':
        'Still held at the end: {symbols}, valued at the close of the last trading day ({date}) less the fees of '
        'a sale, without slippage. This valued profit or loss of {pnl} counts in the total return, but not in the '
        'trade statistics such as the win rate.',
    '最后还拿着{symbols}：按 {date} 的收盘价算，扣掉卖出要付的费用。这笔 {pnl} 算在总收益里，不算在胜率里。':
        'Still held at the end: {symbols}, at the close of {date} less the cost of selling. This {pnl} counts in the return, '
        'not in the win rate.',
    '当日停牌或没有行情': 'was suspended or had no prices that day',
    'A股': 'A-shares',
    '当日一字跌停': 'was locked at the lower price limit all that day',
    '有 {quantity} 股是当日买入（A 股 T+1，当天不能卖出）':
        'had {quantity} shares bought that day (A-shares are T+1: they cannot be sold on the day of purchase)',
    '，': ', ',
    '{reason} {count} 次': '{reason} ({count} {count:time|times})',
    '有 {count} 个交易信号没有按时全部成交（{reasons}）：{outcomes}。买入信号未成交只保留 1 个交易日，卖出最多重试 20 个交易日；结果按实际能成交的情况计算，明细见未成交记录。':
        '{count} trading {count:signal was|signals were} not filled in full on time: {outcomes}. Reasons: '
        '{reasons}. A buy signal that is not filled is kept for only 1 trading day, a sale is tried again for up '
        'to 20 trading days. The result counts what could really be filled; the details are in the list of orders '
        'not filled in full.',
    '有 {count} 个委托没有按时全部成交（{reasons}）：{outcomes}。按条件买入的只等 1 天，按日期买入和一直持有会等到能买为止；卖不出的最多再试 20 天。每一个都列在“交易”里。':
        '{count} {count:order was|orders were} not filled in full on time: {outcomes}. Reasons: {reasons}. One to buy that follows from a '
        'condition waits 1 day; one with a date and always holding wait until they can buy. One to sell is tried again for up to 20 days. Each is '
        'listed under Trades.',
    '只有 {closed_trades} 笔完整交易（少于 {few_trades} 笔）：胜率、盈亏比、利润因子等交易统计偶然性很大，不足以判断这个方法好不好。':
        'Only {closed_trades} completed {closed_trades:trade|trades} (fewer than {few_trades}): the trade '
        'statistics, such as the win rate, the average win to average loss and the profit factor, depend largely '
        'on chance and are not enough to judge this method.',
    '当日买入（A 股 T+1，当天不能卖出）': 'was bought that day (A-shares are T+1: they cannot be sold on the day of purchase)',
    '有 {count} 个交易日的成交早于费率表收录的起始日期（最早 {first}，{markets}）：这些成交的税费按最早收录的费率估算（早期费率简化），与当时实际费率可能不同。':
        'The fills of {count} trading {count:day|days} are older than the fee table (the earliest on {first}, '
        '{markets}): their taxes and fees are estimated with the earliest rates in the table (the early rates are '
        'simplified) and may differ from the real rates of that time.',
    '有 {count} 次买入信号没有下单：一手（{lot} 股，约 {lot_cost}）超过该信号可用的资金（约 {budget}）。交易少或为零是资金不够一手，不是没有信号；可提高本金或仓位比例，或核对每手股数。':
        '{count} buy {count:signal|signals} placed no order: one lot ({lot} shares, about {lot_cost}) costs more '
        'than the cash available for the signal (about {budget}). Few trades or none here mean that the cash is '
        'not enough for one lot, not that there were no signals. Raise the capital or the position size, or check '
        'the lot size.',
    '{symbols}：{note}。': '{symbols}: {note}.',
    '。明细见未成交记录（carried_by 为转成的市价卖单）。':
        '. The details are in the list of orders not filled in full (carried_by is the market sell order it '
        'became).',
    '。每一个都列在“交易”里。': '. Each is listed under Trades.',
    '；': '; ',
    '{symbols} '
    '用的是不复权价格：分红、送转、拆合股都没有计入，除权日的价格下跳被当成亏损，分红现金也没有到账，收益被低估或扭曲。疑似除权日扫描只能发现大幅跳空，发现不了现金分红，没有发现不代表结果可靠；要得到可靠的收益请改用前复权。':
        '{symbols}: the prices are unadjusted. Dividends, bonus shares and splits are not counted: the price drop '
        'on an ex-date is taken for a loss and the cash of a dividend is never received, so the return is '
        'understated or distorted. The scan for ex-dates only finds large gaps and never cash dividends, so '
        'finding none does not make the result reliable. For a reliable return use forward-adjusted prices.',
    '{symbols} 用的是不复权价格：分红、送转、拆合股都没有计入，除权日的价格下跳被当成亏损，分红现金也没有到账，收益被低估或扭曲。疑似除'
    '权日扫描只能发现大幅跳空，发现不了现金分红，没有发现不代表结果可靠；要得到可靠的收益，请把价格改成“真实价格”。':
        '{symbols}: the prices are unadjusted. Dividends, bonus shares and splits are not counted: the price drop on an ex-date '
        'is taken for a loss and the cash of a dividend is never received, so the return is understated or distorted. The scan '
        'for ex-dates only finds large gaps and never cash dividends, so finding none does not make the result reliable. For a '
        'reliable return choose real prices.',
    '{symbols} 是价格指数，不含成分股分红：按它计算的收益低于跟踪该指数的全收益投资。':
        '{symbols}: this is a price index without the dividends of its members, so a return worked out from it is '
        'lower than that of a total-return investment that tracks the index.',
    '有 {count} 个止损触发后当天没能全部卖出（{reasons}）：止损一旦触发就不再撤回，未卖出的部分转为市价卖单，从下一个交易日起按开盘价卖出（与普通卖单一样最多重试 {retry} '
    '个交易日），成交价可能明显低于止损价':
        'After {count} stop-loss {count:trigger|triggers} not everything could be sold the same day. Reasons: '
        '{reasons}. A stop-loss that has triggered is not withdrawn: the rest becomes a market sell order, filled '
        'at the open from the next trading day on (tried again for up to {retry} trading days, like any sale), '
        'and the fill price can be well below the stop price',
    '{symbol} 只有 {bars} 根K线，不超过预热期需要的 {needed} 根，策略一次也没有运行。':
        '{symbol} has only {bars} daily {bars:bar|bars}, not more than the {needed} the warm-up needs, so the '
        'strategy never ran.',
    '{symbol}只有 {bars} 天行情，不超过要提前读的 {needed} 天，策略一次也没有运行。':
        '{symbol} has prices of only {bars} {bars:day|days}, not more than the {needed} to be read before the start, so the '
        'strategy never ran.',
    '其中{detail}，实际无法按这个价格卖出，结果可能偏乐观。':
        'Of these, {detail}: it could not really be sold at this price, so the result may look better than it is.',
    '{market}费用没有完全建模：{text}': '{market}: the fees are not modeled in full. {text}',
    '{missed} 个最终没有成交': '{missed} never filled',
    '{late} 个推迟成交': '{late} filled late',
    '{partial} 个只成交了一部分': '{partial} filled only in part',
    '；其中 {missed} 个最终仍未卖出，之后这部分持仓没有止损保护':
        '; {missed} of them {missed:was|were} never sold, and that part of the holding had no stop-loss from then '
        'on',
    '{symbol} 开始日 {requested_start} 之前只有 {available} 根K线，少于预热期需要的 {needed} 根：策略从 {first_date} '
    '指标形成后才开始运行，此前不交易，也不计入收益和风险统计。':
        '{symbol} has only {available} daily {available:bar|bars} before the start date {requested_start}, fewer '
        'than the {needed} the warm-up needs: the strategy runs only from {first_date}, when its indicators are '
        'formed. Before that it does not trade, and those days do not count in the return and risk figures.',
    '{symbol}在开始日 {requested_start} 之前只有 {available} 天行情，少于要提前读的 {needed} '
    '天：策略从 {first_date} 才开始运行，此前不交易，也不计入收益和风险统计。':
        '{symbol} has prices of only {available} {available:day|days} before the start {requested_start}, fewer than the '
        '{needed} to be read first: the strategy runs from {first_date} on. Before that it does not trade, and those days do '
        'not count in the return and risk figures.',
    # backtesting/analyzer/stats.py
    '日收益只有 {count} 个, 少于 {least} 个, 不计算':
        'Only {count} daily {count:return|returns}, fewer than {least}: not worked out',
    '没有基准价格序列 (少于 2 个价格), 不计算基准收益':
        'No prices to compare with (fewer than 2): the return of the comparison is not worked out',
    '没有基准价格序列, 超额收益没有定义': 'No prices to compare with: the excess return is not defined',
    '没有盈利或亏损的完整交易, 胜率没有定义': 'No completed trade with a profit or a loss: the win rate is not defined',
    '没有盈利的完整交易': 'No completed trade with a profit',
    '没有亏损的完整交易': 'No completed trade with a loss',
    '需要至少一笔盈利和一笔亏损的完整交易, 盈亏比没有定义':
        'At least one completed trade with a profit and one with a loss are needed: the average win to average '
        'loss is not defined',
    '没有成交, 平均持仓天数没有定义': 'No fills: the average holding time is not defined',
    '没有与买入配对的卖出, 平均持仓天数没有定义': 'No sale that matches a purchase: the average holding time is not defined',
    '没有净值记录': 'No net values recorded',
    '{days} 个日历日的收益 {total_return} 折算成年化后超出可表示的范围, 年化收益没有意义':
        'The return of {total_return} in {days} calendar {days:day|days} is beyond any number when annualized: an '
        'annualized return means nothing here',
    '测算期不足一个日历日, 无法年化': 'The period is shorter than one calendar day and cannot be annualized',
    '少于 2 个净值点, 没有日收益': 'Fewer than 2 net values: there are no daily returns',
    '日超额收益的标准差为 0 (每天收益相同), 夏普比率没有定义, 不是 0':
        'The standard deviation of the daily excess returns is 0 (the same return every day): the Sharpe ratio is '
        'not defined, which is not the same as 0',
    '没有一天的收益低于无风险收益 (下行偏差为 0), 索提诺比率没有定义, 不是 0':
        'No day returned less than the risk-free rate (the downside deviation is 0): the Sortino ratio is not '
        'defined, which is not the same as 0',
    '期间没有回撤 (最大回撤为 0), 卡玛比率没有定义, 不是 0':
        'No drawdown in the period (the largest drawdown is 0): the Calmar ratio is not defined, which is not the '
        'same as 0',
    '没有亏损的完整交易 (总亏损为 0), 利润因子没有定义':
        'No completed trade with a loss (the losses add up to 0): the profit factor is not defined',
    '没有盈利或亏损的完整交易, 利润因子没有定义': 'No completed trade with a profit or a loss: the profit factor is not defined',
    # backtesting/analyzer/sweep_stats.py
    '样本外收益 {own}，同期{price} {hold}': 'Out of sample it returned {own}, “{price}” over the same time {hold}',
    '{compared}，没有跑赢{price}。': '{compared}: it did not beat “{price}”.',
    '样本外收益 {own}，同期一直持有 {hold}': 'Out of sample it returned {own}, holding the stock over the same time {hold}',
    '不可用': 'Unavailable',
    '另外，它在训练期只完成 {trades} 笔交易（少于 {few} 笔），排到第一本身就可能是碰巧。':
        'Also, it completed only {trades} {trades:trade|trades} in the training period (fewer than {few}), so its '
        'first place may itself be by chance.',
    '训练期没有一组参数交易过，挑不出参数：排第一只是因为在搜索范围里列在最前，样本外的结果也说明不了它好不好。':
        'No set of parameters traded in the training period, so none can be picked: the first one is first only '
        'because it was listed first in the search, and the out-of-sample result does not tell whether it is any '
        'good.',
    '样本外一次都没有交易，无法检验这组参数。':
        'There was no trade at all out of sample, so this set of parameters cannot be checked.',
    '样本外缺少可比较的收益，无法判断。': 'There is no return to compare out of sample, so nothing can be said.',
    '样本外只完成 {trades} 笔交易（少于 {few} 笔）':
        'Only {trades} {trades:trade was|trades were} completed out of sample (fewer than {few})',
    '样本外买入后到最后还没有卖出，没有一笔完整交易':
        'Out of sample it bought and had not sold by the end, so there is no completed trade',
    '{done}，结果多半是运气，说明不了这组参数好不好。{compared}。':
        '{done}: the result is probably luck and does not tell whether this set of parameters is any good. '
        '{compared}.',
    '{compared}；训练期第一的参数在样本外只排第 {rank}/{count}，很可能是碰巧挑中的。':
        '{compared}. The best parameters of the training period were only number {rank} of {count} out of sample, '
        'so they were probably picked by chance.',
    '{compared}，没有跑赢一直持有。': '{compared}: it did not do better than holding.',
    # backtesting/analyzer/measures.py and robust.py
    '不到一年，折算成每年的收益会夸大，所以不算。': 'Less than a year: a return per year would exaggerate, so there is none.',
    '每天保持 {share} 仓位': '{share} invested every day',
    '价格涨跌（含分红）': 'Price with dividends',
    '一直持有（没买够）': 'Always holding (partly)',
    '最早 {possible} 就能买，但一手超过了本金，到 {bought} 才买进。':
        'It could be bought from {possible} on, but one lot cost more than the capital; the first purchase was on {bought}. ',
    '最早 {possible} 就能买，但成交太少，一手都买不进，到 {bought} 才买进。':
        'It could be bought from {possible} on, but so little was traded that not even one lot could be filled; the first purchase was on {bought}. ',
    '成交太少（每天最多买当天成交量的 10%），{count} 个交易日后只有 {share} 的钱买成了股票。':
        'So little is traded (at most 10% of the volume of a day is bought) that after {count} trading days only {share} of the money was in the stock. ',
    '一手太贵，本金凑不成整手，{count} 个交易日后只有 {share} 的钱买成了股票。':
        'One lot costs too much for the capital to fill whole lots: after {count} trading days only {share} of the money was in the stock. ',
    '{why}所以不和它比，改和{price}比。': '{why}So the method is compared with “{price}” instead.',
    '少于 2 个日收益。': 'Fewer than 2 daily returns.',
    '只是一条对照线，没有账户。': 'A line to compare with, without an account.',
    '只是一条对照线，没有买卖。': 'A line to compare with, without trades.',
    '还没有完成一笔有盈亏的交易。': 'No trade with a profit or a loss has been completed yet.',
    '扣除无风险利息后每天的收益都一样，算不出来。':
        'After the risk-free interest every day returned the same, so it cannot be worked out.',
    '一直持有只买一次，不做随机对照。': 'Holding buys once: no comparison with random entries.',
    '这段时间没有跑赢无风险利息，再多数据也说明不了它赚钱。':
        'It earned no more than the risk-free interest in this period: more data like this would never show a profit.',
    '交易少于 {least} 笔，不做随机对照。': 'Fewer than {least} trades: no comparison with random entries.',
    '持有的日子几乎占满整段时间，没有别的日子可以随机挑。':
        'It was invested for nearly all of the period, so there are no other days to choose from at random.',
    # backtesting/analyzer/trades.py
    '每边 {rate}，至少一个最小报价单位；这次实际平均 {paid}': '{rate} per side, and at least one tick; in this run it was {paid} on the average',
    '每边 {rate}；这次实际平均 {paid}': '{rate} per side; in this run it was {paid} on the average',
    '{said}。成交价不会超出当天的最高价和最低价，所以可以更少': '{said}. A fill never goes beyond the high or the low of its day, so it can be less',
    # backtesting/analyzer/trust.py
    '算不出每天保持同样仓位的收益，少了这个对照': 'the same exposure held every day cannot be worked out, so one comparison is missing',
    '同一个开盘的几笔成交，先后次序和规则不一样（先卖后买）': 'the fills of one opening came in another order than the rules say (sales before purchases)',
    '成交的方向和委托的不一样': 'the fill has another side than its order',
    '开盘成交还是盘中成交，和按当天行情算出来的不一样': 'whether it filled at the open or during the day differs from what the prices of the day say',
    '算滑点以前的价格是 {got}，按规则应该是 {expected}': 'the price before slippage is {got}, by the rules it should be {expected}',
    '记下的卖出原因和委托的不一样': 'the recorded reason of the sale is not that of its order',
    '止损和止盈同一天都到了价，先后没有按规则算': 'the stop and the target were both reached on one day, and their order is not the one of the rules',
    '交易所规定买入要是 {step} 股的整数倍，每手 {lot} 股凑出来的单子有的实际上下不了。':
        'The exchange takes purchases in steps of {step} shares only: some orders made of lots of {lot} could not really be placed.',
    '把前复权价格全部乘以 {times}（回到开始那天真实的价位）重跑，下单就变了：规则里拿价格和固定的数比，而前复权的价位是后来的拆股和分红算出来的，当时没有人知道。结果不能用；请把价格改成“真实价格”，或者只比较涨跌幅。':
        'Rerun with all forward-adjusted prices multiplied by {times}, which puts them where they really stood on the first day, the orders change: the '
        'rule compares prices with a fixed number, and the level of adjusted prices comes from later splits and dividends, which nobody knew. Do not use '
        'this result; set the prices to “Traded prices”, or compare changes in percent only.',
    '把前复权价格全部乘以 {times}（回到开始那天真实的价位）重跑，下单就变了：代码里有固定的价格，或者把价格四舍五入到分、用固定的股数算金额，而前复权的价位是后来的拆股和分红算出来的，当时没有人知道。结果不能用；请把价格改成“真实价格”，或者只比较涨跌幅。':
        'Rerun with all forward-adjusted prices multiplied by {times}, which puts them where they really stood on the first day, the orders change: the '
        'code has a fixed price in it, or rounds prices to a cent, or works out money from a fixed number of shares, and the level of adjusted '
        'prices comes from later splits and dividends, which nobody knew. Do not use this result; set the prices to “Traded prices”, or compare changes in percent only.',
    '把前复权价格全部乘以 {times} 重跑，下单一样；规则里只能写当天和以前的数据，别的没有单独再跑。':
        'Rerun with all forward-adjusted prices multiplied by {times}, the orders are the same. A rule can only name data of the day and before, so '
        'nothing else was rerun.',
    '正在换一个价位重跑，看规则里有没有固定的价格。': 'Rerunning at another price level, to see whether the rule has a fixed price in it.',
    '把 {date} 之后的日子整段删掉，那天以前的下单会变；换成大涨、大跌的行情，下单都不变。所以代码没有用到后来的价格，只是问了下一个交易日是哪天。交易所的日历事先就知道，这个结果可以看。'
    '写成 bars.last_of_month（每月最后一个交易日）、bars.last_of_week 或 bars.first_of_month，这一项就能完全通过。':
        'With the days after {date} removed, orders before it change; with prices that jump or crash instead, none does. So the code used no later price: '
        'it only asked which day the next session is. The exchange’s calendar is known beforehand, and this result can be used. Written with '
        'bars.last_of_month (the last session of a month), bars.last_of_week or bars.first_of_month, this check passes completely.',
    '{why}，这里查不出来。': '{why}; that cannot be found here.',
    '只买了一次，看不出是不是运气': 'Bought only once: luck cannot be told apart',
    '日期是写进代码的': 'The dates are written into the code',
    '数据': 'Data',
    '账目': 'Books',
    '成交': 'Fills',
    '未来数据': 'Future data',
    '可重复': 'Repeat',
    '笔数': 'Trades',
    '样本外': 'Out of sample',
    '试了几次': 'Tries',
    '还没到账的分红': 'dividends not paid yet',
    '净值': 'net value',
    '持股': 'shares held',
    '持股的估值价格': 'value of a share',
    '期末净值': 'final value',
    '分红和拆股': 'dividends and splits',
    '停牌天数': 'days of the halt',
    '交易日': 'trading days',
    '{days} 个交易日里 {halted} 天停牌（两处来源都没有成交），其余都有行情；':
        'Trading was suspended on {halted} of {days} trading days (no trade at either source), with prices for all the others.',
    '{days} 个交易日都有行情；': 'Prices for all {days} trading days.',
    '{there}其中 {count} 天和第二处来源核对过价格（{first} 到 {last}）；':
        '{there} The prices of {count} of them ({first} to {last}) were compared with a second source.',
    '行情只有一个来源，没有核对过。': 'Prices come from one source only and were not cross-checked.',
    '行情有 {count} 处疑问，数字可能受影响：{first}。':
        '{count} doubtful {count:point|points} in the prices may affect the figures: {first}.',
    '行情有 {count} 处疑问，数字可能受影响：{first}':
        '{count} doubtful {count:point|points} in the prices may affect the figures: {first}',
    '行情有 {count} 处错误，结果不能用：{first}': '{count} {count:error|errors} in the prices, do not use this result: {first}',
    '缺 {count} 个交易日的行情，结果不能用。':
        'Prices for {count} trading {count:day|days} are missing. Do not use this result.',
    '用另一套程序重算了 {days} 天的现金、持股和净值，最大相差 {max}。':
        'A second program recomputed cash, shares and net value for {days} days. Largest difference: {max}.',
    '两套程序对不上：{date} 的{what}，一个是 {ours}，一个是 {theirs}。结果不能用。':
        'The two programs disagree on {date}: {what} {ours} against {theirs}. Do not use this result.',
    '运行的记录和设定或行情对不上（{what}）。结果不能用。':
        'The record of the run does not fit its settings or prices ({what}). Do not use this result.',
    '{what}：{ours} 和 {theirs}': '{what}: {ours} against {theirs}',
    '还有没核对到的：{what}': ' Not checked: {what}',
    '没有这个币种的利率表，利息没有核对。': 'There is no table of interest rates for this currency, so the interest was not checked.',
    '分几次买入后遇到合股，股息税没有核对。':
        'Shares bought at several times were merged in a reverse split, so the dividend tax was not checked.',
    '账户里有几种货币，没有核对。': 'The account holds several currencies, which was not checked.',
    '有的交易日价格超出了按规则算出的涨跌停价，那几天的涨跌停没有核对。':
        'On some days the prices went beyond the limits that the rules give, so the limits of those days were not checked.',
    '有的撤单没有写明日期，没有核对。': 'Some withdrawn orders do not say when, so they were not checked.',
    '港股基金的报价单位没有核对。': 'The price steps of Hong Kong funds were not checked.',
    '买卖条件没有用另一套程序重算。': 'The conditions to buy and sell were not worked out by the second program.',
    '{fills} 笔成交都在当天最高价和最低价之间，{rules}。':
        '{fills} {fills:fill lies|fills lie} between the high and the low of the day and {fills:follows|follow} {rules}.',
    '另有 {count} 次想买卖却没有成交，或没有当天全部成交。':
        ' On {count} more {count:occasion|occasions} an order did not fill, or not in full that day.',
    '{date} 的一笔成交不合规则：{what}。结果不能用。': 'A fill on {date} breaks a rule: {what}. Do not use this result.',
    '成交价 {got} 不在当天最低价和最高价之间': "the price {got} is outside that day's range",
    '成交价 {got} 超出当天的涨跌停价': "the price {got} is beyond that day's price limits",
    '当天一直封在涨跌停价，不可能成交': 'the stock stood at its price limit all day, so nothing could be filled',
    '当天停牌，不可能成交': 'the stock was suspended that day, so nothing could be filled',
    '卖出了当天买入的股票': 'shares were sold on the day they were bought',
    '{got} 股不符合整手规则': '{got} shares do not fit the lot rule',
    '成交价 {got} 不在报价单位上': 'the price {got} is not on a price step',
    '成交 {got} 股，超过当天成交量允许的 {expected} 股': "{got} shares are more than the {expected} that the day's volume allows",
    '卖出 {got} 股，但只持有 {expected} 股': '{got} shares were sold, but only {expected} were held',
    '买入花的钱超过当时的现金': 'the purchase cost more than the cash there was',
    '下单当天或更早就成交了': 'it was filled on the day of the order or before',
    '已经失效的委托又成交了': 'the order was no longer valid',
    '委托到了价却没有成交': 'the price was reached, but the order was not filled',
    '没有到价，委托却成交了': 'the price was not reached, but the order was filled',
    '成交价是 {got}，按规则应该是 {expected}': 'the price was {got}, the rules give {expected}',
    '成交 {got} 股，按规则应该是 {expected} 股': '{got} shares were filled, the rules give {expected}',
    '条件满足了，却没有下单': 'the conditions were met, but no order was sent',
    '条件没有满足，却下了单': 'an order was sent although the conditions were not met',
    '下单 {got} 股，按规则应该是 {expected} 股': 'the order was for {got} shares, the rules give {expected}',
    '和另一套程序算出的不一样（{code}）': 'it differs from what the second program finds ({code})',
    '检查没有做完，没有结论。': 'The check did not finish, so there is no answer.',
    '规则里只能写当天和以前的数据，所以没有单独再跑。': 'A rule can only use the day and what came before, so it was not run again.',
    '同样的行情两次下单就不一样，看不出有没有用到未来数据。':
        'Two runs on the same prices already sent different orders, so a use of future data could not be told.',
    '换掉 {date} 之后的行情，之前的下单就变了：策略用到了当时还不知道的数据。结果不能用。':
        'With other prices after {date}, earlier orders change: the strategy uses data nobody had yet. Do not use '
        'this result.',
    '正在换掉后面的行情重跑（{done}/{total}）。': 'Rerunning with other prices after some dates ({done} of {total}).',
    '换掉 {date} 之后的行情，代码里算的一列数在那天以前就变了，下单没有变：这一列用到了后面的行情。请改成只用当天和以前的。':
        'With other prices after {date}, a column worked out in the code changes before that day, though no order does: '
        'the column uses later prices. Let it use only the day and what came before.',
    '在 {count} 个日期把之后的行情换成大涨、大跌，再整段删掉，各重跑一次，之前的下单都一样；':
        'At {count} {count:date|dates} the later prices were exchanged for a sharp rise, for a sharp fall, and removed; '
        'every earlier order was the same; ',
    '又把 {days} 天逐一当成最后一天重算，结果也一样；': 'worked out again with each of {days} {days:day|days} as the last one known, nothing changed; ',
    '把前复权价格全部乘以 {times} 重跑，下单也一样；': 'with all forward-adjusted prices multiplied by {times} the orders were the same; ',
    '没有发现用到未来数据。照着走势图写进代码的日期和价格，这里查不出来。':
        'no use of future data was found. Dates and prices that were read off the chart and written into the code cannot be found this way.',
    '想要的仓位从 {before} 变成 {after}': 'the position wanted changes from {before} to {after}',
    '{count} 股': '{count} {count:share|shares}',
    '全部': 'all shares',
    '买入{shares}': 'buy {shares}',
    '卖出{shares}': 'sell {shares}',
    '原来有这个委托，换掉之后的行情就没有了：{order}': 'sent before, no longer sent with other prices after that day: {order}',
    '原来没有这个委托，换掉之后的行情才有：{order}': 'not sent before, sent with other prices after that day: {order}',
    '原来有这个委托，换了价位就没有了：{order}': 'sent before, no longer sent at another price level: {order}',
    '原来没有这个委托，换了价位才有：{order}': 'not sent before, sent at another price level: {order}',
    '正在用同样的行情再跑一次。': 'Running once more on the same prices.',
    '同样的行情再跑一次，下单完全一样。': 'A second run on the same prices sent the same orders.',
    '同样的行情再跑一次，下单不一样，可能用了随机数或当前时间。':
        'A second run on the same prices sent different orders. It may use random numbers or the current time.',
    '一直持有只买一次，不看笔数。': 'Holding buys once, so the number of trades says nothing.',
    '{count} 个委托写明的结果和另一套程序的判断不一样；成交和金额都对得上。':
        '{count} {count:order says|orders say} something else about {count:its|their} outcome than the second program finds; '
        'the fills and the amounts agree.',
    '委托 {order} 写的是：{got}': 'Order {order} says: {got}',
    '全部成交': 'filled',
    '部分成交': 'filled in part',
    '过期': 'expired',
    '撤销': 'withdrawn',
    '被拒': 'rejected',
    '到最后还在等': 'still waiting at the end',
    '只完成 {count} 笔交易，看不出这个方法好不好。':
        'Only {count} completed {count:trade|trades}: too few to judge the method.',
    '只完成 {count} 笔交易，真实胜率大约在 {low} 到 {high} 之间，很粗略。':
        'Only {count} completed trades. The true win rate is roughly between {low} and {high}.',
    '完成 {count} 笔交易，真实胜率大约在 {low} 到 {high} 之间。':
        '{count} completed trades. The true win rate is roughly between {low} and {high}.',
    '一直没有卖出，看不出这个方法的买卖好不好。': 'Nothing was ever sold, so nothing can be said about its timing.',
    '还没有一笔从买入到全部卖出的交易，看不出这个方法好不好。': 'No trade was closed completely: too little to judge the method.',
    '没有留出一段没见过的数据来检验。': 'No unseen period was kept for a test.',
    '搜索留出了 {span} 来检验，但这组参数不是训练期选出的第一名，那一段对它就不算没见过。':
        'The search kept {span} for a test, but this setting was not the one its first part had picked, so for this one the period '
        'does not count as unseen.',
    '搜索留出了 {span} 来检验，但这组参数在那一段没有可比的结果，多半是没有买入。':
        'The search kept {span} for a test, but this setting has no result there to compare, most likely because it bought nothing.',
    '在挑选时没见过的 {span} 里，比同样仓位多 {points} 个百分点。':
        'On the unseen {span}: {points} points ahead of the same exposure.',
    '后面没有跑赢': 'It did not keep ahead',
    '但在挑选时没见过的 {span} 里，比同样仓位少 {points} 个百分点。': 'But on the unseen {span} it was {points} points behind the same exposure. ',
    '这只股票在别的时间段还试过 {count} 次。': 'On other stretches of time this stock was tried {count} more {count:time|times}. ',
    '在挑选时没见过的 {span} 里，比同样仓位少 {points} 个百分点。':
        'On the unseen {span}: {points} points behind the same exposure.',
    '这只股票的这段时间，第 {count} 次试': 'Try number {count} on this stock and period',
    '这只股票的这段时间，已经试过 {count} 次（换设定、换起止日期都算）':
        '{count} tries on this stock and period (another setting and another start or end count alike)',
    '{here}；同样的设定还在另外 {stocks} 只股票上试过。':
        '{here}; the same setting was tried on {stocks} other {stocks:stock|stocks} too.',
    '试得越多，越容易碰巧挑到好看的。': ' The more you try, the easier a lucky one looks good.',
    '这是旧版本的结果，没有做过这项检查。': 'A result of an earlier version: this was not checked.',
    '做了 {done} 项检查，{open} 项没有做。': ' {done} {done:check|checks} made, {open} not made.',
    '不能用': 'Do not use',
    '旧算法，收益不可靠': 'Old method, returns unreliable',
    '当时用的是数据商改过的价格，分红没有算对。请重新运行。':
        'It used prices adjusted by the data vendor, with the dividends counted wrongly. Run it again.',
    '还在检查': 'Still checking',
    '数字已经算好，还在检查有没有用到未来数据（{done}/{total}），先别下结论。':
        'The figures are ready, the test for future data is running ({done} of {total}). Wait before you conclude.',
    '没有交易': 'No trades',
    '这段时间一次都没有买入。': 'Nothing was bought in this period.',
    '就是一直持有': 'This is holding',
    '这个方法买入后一直拿着，和对照的持有是同一回事。':
        'The method buys once and keeps the shares, the same as the holding it is compared with.',
    '看不出好坏': 'Cannot tell',
    '只完成 {count} 笔交易': 'only {count} completed {count:trade|trades}',
    '还没有一笔从买入到全部卖出的交易': 'no trade closed completely',
    '一直没有卖出': 'nothing ever sold',
    '{few}：{halves}。': 'With {few}: {halves}.',
    '比一直持有多 {points} 个百分点': '{points} points ahead of holding',
    '比一直持有少 {points} 个百分点': '{points} points behind holding',
    '比{price}多 {points} 个百分点': '{points} points more than “{price}”',
    '比{price}少 {points} 个百分点': '{points} points less than “{price}”',
    '和{price}一样': 'the same as “{price}”',
    '和一直持有一样': 'the same as holding',
    '没有可以比较的持有': 'no holding to compare with',
    '同样仓位': 'the same exposure',
    '同样仓位（平均 {share}）': 'the same exposure ({share} on average)',
    '比{average}多 {points} 个百分点': '{points} points ahead of {average}',
    '比{average}少 {points} 个百分点': '{points} points behind {average}',
    '和{average}一样': 'the same as {average}',
    '{hold}，但{same}': '{hold}, but {same}',
    '{hold}，{same}': '{hold}, {same}',
    '{halves}；{more}。': '{halves}; {more}.',
    '没有对照': 'Nothing to compare with',
    '缺少一直持有的收益，没法和它比较；{halves}。': 'The return of holding is missing, so there is no comparison with it; {halves}.',
    '缺少一直持有的收益，没法比较。': 'The return of holding is missing, so there is no comparison.',
    '没有跑赢持有': 'Behind holding',
    '没有跑赢持有，但比同样仓位好': 'Behind holding, but ahead of the same exposure',
    '最深跌得少 {points} 个百分点': 'its deepest fall was {points} points smaller',
    '最深跌得多 {points} 个百分点': 'its deepest fall was {points} points larger',
    '最深跌得一样多': 'its deepest fall was the same',
    '多赚的不是靠买卖时机': 'The gain is not from timing',
    '分不清是不是运气': 'Could be luck',
    '时间太短，算不出夏普的范围，分不清是不是运气': 'too short for a range of the Sharpe ratio, so it could be luck',
    '夏普大约在 {low} 到 {high} 之间，分不清是不是运气': 'the Sharpe ratio is roughly between {low} and {high}, so it could be luck',
    '算不出比同样仓位好的把握，分不清是不是运气': 'the chance that it beats the same exposure cannot be worked out, so it could be luck',
    '比同样仓位好的把握是 {chance}，要到 95% 才算数':
        'the chance that it beats the same exposure is {chance}; it has to reach 95%',
    '试过 {tries} 次': '{tries} {tries:try|tries}',
    '试过 {tries} 次、另外 {stocks} 只股票': '{tries} {tries:try|tries} and {stocks} other {stocks:stock|stocks}',
    '{among}，扣除碰巧的成分后，比同样仓位好的把握是 {chance}，要到 95% 才算数':
        'after {among}, less what luck explains, the chance that it beats the same exposure is {chance}; it has to reach 95%',
    '还没查完有没有用到未来数据': 'Not yet checked for future data',
    '{halves}；代码有没有用到未来数据没有查完，这个结果先别当真。':
        '{halves}; whether the code uses future data was not checked to the end, so do not rely on this yet.',
    '可能用到了未来数据': 'Future data may have been used',
    '{halves}；代码可能用到了后来的行情或价位，这个结果先别当真。':
        '{halves}; the code may use later prices or a price level that came later, so do not rely on this yet.',
    '把前复权价格全部乘以 {times} 重跑，有几次下单变了：代码里有和价位有关的数，例如把价格四舍五入到分。前复权的价位是后来的拆股和分红算出来的；请把价格改成“真实价格”再看。':
        'Rerun with all forward-adjusted prices multiplied by {times}, a few orders change: something in the code depends '
        'on the level of the prices, for example prices rounded to cents. That level comes from later splits and '
        'dividends; set the prices to “Traded prices” and look again.',
    '有几次下单会随前复权的价位改变，请换成“真实价格”再测一遍。':
        ' A few orders change with the level of the forward-adjusted prices; run it again with “Traded prices”.',
    '亏得比持有少': 'Lost less than holding',
    '{halves}；还是亏了 {points}%，不能算好。': '{halves}; it still lost {points}%, which is not good.',
    '这段历史里领先': 'Ahead in this period',
    '只说明过去，不代表以后': 'this is about the past only',
    '只有 1 个日收益, 波动率没有定义': 'There is only 1 daily return: the volatility is not defined',
    # backtesting/analyzer/caveats.py, dividend tax
    '{symbols}的分红 {amount} 没有扣股息税：这次的设定是不算。实际持有不到一年就卖出要补扣，收益会低一些。':
        'No tax was taken from the dividends of {symbols} ({amount}): this run is set that way. Really selling within a year of '
        'the purchase costs tax, so the return would be a little lower.',
    '{symbols}的分红 {amount} 没有扣股息税：每个人的税率不同，在“设定”里填上税率就会扣。':
        'No tax was taken from the dividends of {symbols} ({amount}): the rate differs from person to person. Enter yours in '
        'the settings of the backtest and it is taken.',
    '{symbols}在 {dates} 送转股：送股按每股 1 元面值计的股息税没有计算，转增股本来就不扣。':
        '{symbols} gave free shares on {dates}: the dividend tax on shares paid out of profit (on a face value of 1 yuan each) '
        'is not taken into account; there is none on shares made from reserves.',
    '现金按你设的每年 {rate} 计息，当时的市场利率最高约 {usual}：总收益里光利息就有 {points} 个百分点，那不是方法赚的。':
        'Cash earns {rate} a year as you set it, while the market paid {usual} at most: interest alone makes {points} points of '
        'the total return, and no method earned that. ',
    # backtesting/analyzer/robust.py
    '每天的收益和同样仓位没有差别，算不出它比同样仓位好的把握。':
        'Its daily returns do not differ from those of the same exposure, so there is no chance to work out that it is better.',
    # backtesting/analyzer/sweep_stats.py, with daily returns
    '{compared}。数字更高，但{why}。': '{compared}. The figure is higher, but {why}.',
    '{compared}。数字更高，但算不出比同样仓位好的把握，分不清是不是运气。':
        '{compared}. The figure is higher, but how sure it is that this beats the same exposure cannot be worked out: it may be luck.',
    '{compared}：比同样仓位的持有好，但没有跑赢{price}，不能算领先。':
        '{compared}: better than the same exposure, but it did not beat “{price}”, so it is not ahead.',
    '{compared}：比同样仓位的持有好，但没有跑赢一直持有，不能算领先。':
        '{compared}: better than the same exposure, but it did not beat always holding, so it is not ahead.',
    # backtesting/analyzer/ahead.py
    '代码里写了 {count} 个日期，如果是看着走势图挑的，这个结果说明不了什么':
        '{count} dates are written into the code; if they were picked from the chart, this result says nothing',
    '样本外收益 {own}，每天保持同样仓位是 {same}，{price}是 {hold}':
        'Out of sample it returned {own}, the same exposure held every day {same}, “{price}” {hold}',
    '样本外收益 {own}，每天保持同样仓位是 {same}，一直持有是 {hold}':
        'Out of sample it returned {own}, the same exposure held every day {same}, holding {hold}',
    '试了 {tries} 组': '{tries} {tries:set of parameters was|sets of parameters were} tried',
    '试了 {tries} 组，这一组还在另外 {stocks} 只股票上试过':
        '{tries} {tries:set of parameters was|sets of parameters were} tried, this one on {stocks} other {stocks:stock|stocks} too',
    '{compared}：亏得比同样仓位的持有少，但还是亏了钱，不能算更好。':
        '{compared}: it lost less than the same exposure, but it still lost money, which is not better.',
    '{compared}。{tried}，扣除碰巧挑中的成分后，它比同样仓位的持有更好的把握是 {chance}；这只是一段历史，不代表以后也会这样。':
        '{compared}. {tried}; after what luck in picking explains, the chance that it is '
        'better than the same exposure is {chance}. This is only one stretch of history and does not mean that it will '
        'go on like this.',
    '{compared}，数字更高，但没有扣除碰巧挑中的成分，还不能算证据。':
        '{compared}. The figure is higher, but what luck in picking explains was not taken off, so it is no evidence yet.',
    '整段时间只完成 {trades} 笔交易（少于 {few} 笔），看不出这组参数好不好。{compared}。':
        'Only {trades} {trades:trade was|trades were} completed in the whole period (fewer than {few}), too few to tell '
        'whether this set of parameters is any good. {compared}.',
    '{compared}，没有跑赢同样仓位的持有。': '{compared}: it did not do better than the same exposure.',
    '没有证据说明它比同样仓位的持有更好：{tried}，扣除碰巧挑中的成分后，把握是 {chance}，要到 95% 才算数。{compared}。':
        'No evidence that it is better than the same exposure: {tried}, and after what luck in '
        'picking explains the chance is {chance}; it has to reach 95%. {compared}.',
    '{events} 次分红和拆股，两处来源一致。': ' Two sources agree on {events} {events:dividend or split|dividends and splits}.',
    '{events} 次分红和拆股，每次都有两处来源一致，或者写在公司公告里。':
        ' {events} {events:dividend or split|dividends and splits}, each with two sources that agree or a notice of the company.',
    '这段时间没有分红和拆股。': ' No dividends or splits in this time.',
    '也符合当天的涨跌停、停牌、T+1 和整手规则': "that day's price limits, halts, T+1 and lot rules",
    '也符合停牌、每手股数和报价单位的规则': 'the rules for halts, lots and price steps',
    '也符合停牌和成交量的限制': 'the limits set by halts and volume',
    '也符合当天的涨跌停、停牌和 T+1 规则': "that day's price limits, halts and T+1",
    '也符合停牌和报价单位的规则': 'the rules for halts and price steps',
    '{fills} 笔成交都在当天最高价和最低价之间，{rules}；每手按你设的 {lot} 股算。':
        '{fills} {fills:fill lies|fills lie} between the high and the low of the day and follow {rules}; a lot is the {lot} {lot:share|shares} you typed.',
    '交易所规定一手 {least} 股，买得比这少的单子实际上下不了。':
        ' The exchange takes no purchase below {least} shares, so the smaller ones could not really be made.',
    '没有成交。': 'There was no fill.',
    '规则里没有随机数，也不看现在几点，所以没有再跑一次。': 'A rule has no random numbers and no clock, so it was not run a second time.',
    '程序自带的方法，这次没有单独再跑；自动测试换掉后面的行情检查过它。':
        "A method of the application: not run again. The program's own tests exchanged the later prices to check it.",
    '程序自带的方法，这次没有单独再跑；自动测试跑过两遍检查过它。':
        "A method of the application: not run again. The program's own tests ran it twice to check it.",
    '最后一天收盘后还有 {count} 个委托在等，要到下一个交易日才能成交，没有算进来。':
        '{count} {count:order was|orders were} still waiting after the last close. They could only fill on the next trading day '
        'and are not counted.',
}
