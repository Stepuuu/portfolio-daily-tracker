"""English of the cost model that knows the size of an order (点差和冲击): settings, results and refusals for one stock."""
ENGLISH = {
    # run_costs.py, run_settings.py, run_spec.py
    '买卖的代价': 'Cost of trading',
    '按单子大小估（往高里估的）': 'Estimated from the size of the order (on the high side)',
    '固定比例': 'Fixed percentage',
    '一半': 'half',
    '两倍': 'double',
    '{times} 倍': '{times} times',
    '按单子大小估的时候不用填滑点。': 'With costs estimated from the size of the order there is no slippage to enter.',
    '{fees}，买卖的代价{model}，下一个交易日开盘成交，真实价格，{compare}': '{fees}, cost of trading: {model}, filled at the next open, real prices, {compare}',
    '{fees}，买卖的代价{model}，下一个交易日开盘成交，前复权，{compare}':
        '{fees}, cost of trading: {model}, filled at the next open, forward-adjusted prices, {compare}',
    '{fees}，买卖的代价{model}，下一个交易日开盘成交，后复权，{compare}':
        '{fees}, cost of trading: {model}, filled at the next open, backward-adjusted prices, {compare}',
    '{fees}，买卖的代价{model}，下一个交易日开盘成交，不复权，{compare}': '{fees}, cost of trading: {model}, filled at the next open, unadjusted prices, {compare}',
    # analyzer/trades.py, export.py
    '点差': 'Spread',
    '冲击': 'Market impact',
    '最大的一笔占平时一天成交额的 {share}。超过 1% 的单子，真实成交可能差得多，最好分几天买卖。':
        'The largest order is {share} of what is usually traded in a day. An order above 1% may really fill much worse; it is better spread over several days.',
    '止损单平均在止损价附近成交，但十次里大约有一次差 0.9% 以上（只量过三天，证据不多）。':
        'Stop orders fill near the stop price on average, but about one in ten is worse by 0.9% or more (measured on three days only, which is little evidence).',
    # checks.py
    '按这段时间估算，本金到 {amount} 左右，比一直持有多赚的部分就被成本吃光了。只能看个大概。':
        'Estimated from this period, with a capital of about {amount} the costs use up what it earns beyond holding. Only a rough figure.',
    '按这段时间估算，本金到 {amount} 左右，比{price}多赚的部分就被成本吃光了。只能看个大概。':
        'Estimated from this period, with a capital of about {amount} the costs use up what it earns beyond “{price}”. Only a rough figure.',
    '不算点差和冲击，它也没有跑赢一直持有。': 'Even without spread and market impact it does not beat holding.',
    '不算点差和冲击，它也没有跑赢{price}。': 'Even without spread and market impact it does not beat “{price}”.',
    '本金到 {amount} 还没有被吃光。': 'With a capital of {amount} it is not used up yet.',
    # engine.py
    '这些股票的货币不一样，金额是直接加在一起的，结果不能用。':
        'These stocks are in different currencies and their amounts were simply added up; the result cannot be used.',
    # sweep.py, sweep_stock.py
    '结果已扣除佣金、税费、点差和冲击。': 'Commission, taxes, spread and market impact are deducted.',
    '结果已扣除佣金和税费。': 'Commission and taxes are deducted.',
    '结果已扣除佣金、税费、点差和冲击；两段各自从全额本金、空仓开始。':
        'The results are after commission, taxes, fees, spread and market impact; each of the two parts starts with the full capital and no holding.',
    '结果已扣除佣金和税费；两段各自从全额本金、空仓开始。':
        'The results are after commission, taxes and fees; each of the two parts starts with the full capital and no holding.',
    '换一组数的那天，先按收盘价把手里的全部卖出，再用新的一组从现金开始；没有换就一直用下去。卖出和再买入的费用、税、点差和冲击都已经扣掉。':
        'On a day with other settings everything held is sold at the close first, and the new settings begin with cash; without a change it just goes on. The fees, the tax, '
        'the spread and the market impact of selling and of buying again are already taken off.',
    '换一组数的那天，先按收盘价把手里的全部卖出，再用新的一组从现金开始；没有换就一直用下去。卖出和再买入的费用和税都已经扣掉。':
        'On a day with other settings everything held is sold at the close first, and the new settings begin with cash; without a change it just goes on. The fees and the tax '
        'of selling and of buying again are already taken off.',
}
