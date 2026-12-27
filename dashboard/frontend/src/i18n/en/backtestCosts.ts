// 点差和冲击, the cost that knows the size of an order: its setting, the cost tab and the lines of a trade, for one stock.
export default {
  // The setting
  '买卖的代价': 'Cost of trading',
  '按单子大小估（往高里估的）': 'By order size (a high estimate)',
  '固定比例': 'A fixed rate',
  'cost|不计': 'None',
  '估多少': 'How much of it',
  '一半': 'Half',
  '照估计': 'As estimated',
  '两倍': 'Twice',
  '点差是买价和卖价之间的差，冲击是单子把价格推开的部分：股票越小、单子越大，付得越多。这是往高里估的；一笔超过 300 万时可能反而估低了。': 'The spread is the gap between the buying and the selling price; the impact is how far the order itself pushes the price. The smaller the stock and the larger the order, the more is paid. The estimate is on the high side; for an order above 3 million it may be too low instead.',
  '固定比例，{rate}': 'A fixed rate, {rate}',

  // The tab
  '点差和冲击是估计，另外记在费用旁边，成交价就是当天真的有过的价格。': 'Spread and impact are estimates, booked beside the fees; the fill prices are prices that really traded that day.',
  '这次没有算点差和冲击，真实的结果会差一些。': 'Spread and impact were not counted in this run; a real result would be somewhat worse.',
  '点差和冲击不计、一半和两倍，把同一次回测各重跑一遍。真实的代价事先不知道，这里看结果有多怕它。': 'The same backtest run again without spread and impact, with half and with twice of them. The real cost is not known in advance; this shows how much the result fears it.',
  '代价不同时的收益': 'Return by cost of trading',
  '没有按别的代价重跑过。': 'It was not run with other costs.',
  '正在按不同的代价重跑。': 'Rerunning with other costs.',

  // A trade
  '点差和冲击': 'Spread + impact',
  '点差 {spread} + 冲击 {impact} = {sum}（{share}）': 'Spread {spread} + impact {impact} = {sum} ({share})',
  '{amount} 元': '¥{amount}',
  '{amount} 港元': 'HK${amount}',
  '{amount} 美元': '${amount}',

  // The table of results
  '从第一天前的收盘到最后一天的收盘，本金一共变化多少。含分红，扣了费用、税和买卖的代价。最后还拿着的股票按收盘价算，再扣掉卖出要付的费用和税。': 'How much the capital changed from the close before the first day to the last close. Dividends included; fees, taxes and the cost of trading taken off. Shares still held at the end count at the last close, less the fees and tax of selling them.',
  '买卖一共花掉的钱：佣金、印花税等费用，买卖的代价（估计），和分红要交的税。收益里已经扣掉。': 'Everything trading took: commission, stamp duty and other fees, the estimated cost of trading, and the tax on dividends. The return already has it taken off.',
}
