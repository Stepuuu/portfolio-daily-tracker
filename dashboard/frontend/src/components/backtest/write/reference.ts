// Everything a strategy can use, once: what the editor completes, what 说明 lists and searches, and what a rule's indicators mean. The indicators
// and their numbers come from the service; the names of the language are written down here, and a test holds them against the Python files
// (strategies/authoring.py, columns.py, write.py), so neither side can have one the other lacks. Every example runs (the browser smoke tries them).
// Pure TypeScript so node tests can load it.
import type { IndicatorId, Library } from '../../../features/backtest/contract.ts'
import { INDICATOR_GROUPS } from '../../../features/backtest/rules3.ts'
import { t } from '../../../lib/i18n.ts'
import type { Form } from './codeText.ts'

export type GroupId = 'forms' | 'data' | 'indicators' | 'signals' | 'orders' | 'account' | 'params' | 'notes' | 'recipes'
/** What stands before the dot: "" for a name of its own; `buy(` and `sell(`: a part between the brackets. */
export type Owner = '' | 'bars' | 'column' | 'self' | 'self.data' | 'self.I' | 'self.position' | 'self.p' | 'buy(' | 'sell(' | 'def'

export interface Entry {
  id: string
  group: GroupId
  form: Form
  owner: Owner
  /** What is typed after the dot. */
  word: string
  /** As one writes it: "sma(bars.close, 20)". */
  shown: string
  label: string
  says: string
  /** What 插入 puts into the code; whole lines begin a line of their own. */
  example: string
  /** The example is one or more whole lines. */
  lines?: boolean
}

export const GROUPS: { id: GroupId; label: string }[] = [
  { id: 'recipes', label: t('常用写法') }, { id: 'data', label: t('行情') }, { id: 'indicators', label: t('指标') }, { id: 'signals', label: t('买卖条件') },
  { id: 'orders', label: t('下单') }, { id: 'account', label: t('持仓和账户') }, { id: 'params', label: t('参数') }, { id: 'notes', label: t('日志和画线') },
  { id: 'forms', label: t('两种写法') },
]

/** What each indicator says, for somebody who has not met it. */
export const INDICATOR_SAYS: Record<IndicatorId, string> = {
  close: t('当天最后的成交价。'), open: t('当天第一笔成交价。'), high: t('当天最高的成交价。'), low: t('当天最低的成交价。'),
  volume: t('当天成交了多少股。'), amount: t('当天成交了多少钱。'),
  sma: t('最近几天收盘价的平均。天数越多，线越平，转弯越慢。'),
  ema: t('也是平均，越近的日子分量越重，所以比均线转得快。'),
  rsi: t('最近几天里，涨的力度占多少，在 0 到 100 之间。很多人把低于 30 看成跌得多，高于 70 看成涨得多。'),
  macd_dif: t('快、慢两条指数均线的差。大于 0 说明近期比前一段强。'),
  macd_dea: t('DIF 的平均线，转得比 DIF 慢。DIF 上穿它，常被看成转强。'),
  macd_hist: t('DIF 减 DEA。很多看盘软件会再乘 2，这里没有乘。'),
  boll_upper: t('均线加上几倍标准差。价格不常在它上面。'), boll_mid: t('布林带中间的线，就是均线。'), boll_lower: t('均线减去几倍标准差。价格不常在它下面。'),
  atr: t('平均一天波动多大，单位和价格一样。'),
  highest_close: t('今天以前几天里最高的收盘价，不含今天。收盘价超过它，就是创新高。'), lowest_close: t('今天以前几天里最低的收盘价，不含今天。'),
  highest: t('今天以前几天里的最高价，不含今天。'), lowest: t('今天以前几天里的最低价，不含今天。'),
  volume_sma: t('最近几天成交量的平均，用来看今天是不是放量。'),
  change_pct: t('比几天前涨跌了百分之几：5 就是涨了 5%。'), volatility: t('最近几天涨跌的起伏，折成一年，单位是 %。'),
  kdj_k: t('收盘价在最近几天高低之间的位置，在 0 到 100 之间，再平滑一次。'), kdj_d: t('K 的平均线，转得比 K 慢。'),
}

type Row = [group: GroupId, owner: Owner, word: string, shown: string, label: string, says: string, example: string, lines?: boolean]

const ago = t('括号里写几天前：1 是前一天。')

const CALENDAR = t('按交易所的日历算，节假日前后也对。不算用到了以后的数据。')

/** The function form: whole columns, one value for each day. */
const FUNCTION: Row[] = [
  ['forms', 'def', 'position', 'def position(bars):', t('函数写法'), t('返回每天收盘时想要的仓位：True 或 1 是满仓，0.5 是半仓，False 或 0 是空仓。第二天开盘成交。'),
    'def position(bars):\n    return bars.close > sma(bars.close, 20)\n', true],
  ['data', 'bars', 'close', 'bars.close', t('收盘价'), t('整列的收盘价，每天一个。已经按分红和拆股折算，跨过除权日也能比较。'), 'bars.close'],
  ['data', 'bars', 'open', 'bars.open', t('开盘价'), t('整列的开盘价，折算过。'), 'bars.open'],
  ['data', 'bars', 'high', 'bars.high', t('最高价'), t('整列的最高价，折算过。'), 'bars.high'],
  ['data', 'bars', 'low', 'bars.low', t('最低价'), t('整列的最低价，折算过。'), 'bars.low'],
  ['data', 'bars', 'volume', 'bars.volume', t('成交量'), t('整列的成交量，单位是股。'), 'bars.volume'],
  ['data', 'bars', 'amount', 'bars.amount', t('成交额'), t('整列的成交额，单位是钱。'), 'bars.amount'],
  ['data', 'bars', 'real_close', 'bars.real_close', t('当天真实的收盘价'), t('当天真正成交的价格，没有折算。和固定的价格比较时用它。'), 'bars.real_close > 1000'],
  ['data', 'bars', 'real_open', 'bars.real_open', t('当天真实的开盘价'), t('没有折算过的开盘价。'), 'bars.real_open'],
  ['data', 'bars', 'real_high', 'bars.real_high', t('当天真实的最高价'), t('没有折算过的最高价。'), 'bars.real_high'],
  ['data', 'bars', 'real_low', 'bars.real_low', t('当天真实的最低价'), t('没有折算过的最低价。'), 'bars.real_low'],
  ['data', 'bars', 'dates', 'bars.dates', t('日期'), t('每一天的日期。'), 'bars.dates.month == 12'],
  ['data', 'bars', 'last_of_month', 'bars.last_of_month', t('每月最后一个交易日'), CALENDAR, 'bars.last_of_month'],
  ['data', 'bars', 'last_of_week', 'bars.last_of_week', t('每周最后一个交易日'), CALENDAR, 'bars.last_of_week'],
  ['data', 'bars', 'first_of_month', 'bars.first_of_month', t('每月第一个交易日'), CALENDAR, 'bars.first_of_month'],
  ['data', 'column', 'shift', '.shift(1)', t('前几天的值'), t('整列往后挪几天：1 是前一天的值。不能写负数，那是以后的数据。'), 'bars.close.shift(1)'],
  ['data', 'column', 'rolling', '.rolling(20).mean()', t('最近几天的平均、最大、最小'), t('括号里是天数，后面写 mean()、max()、min()、sum() 或 std()。'), 'bars.close.rolling(20).max()'],
  ['data', 'column', 'pct_change', '.pct_change(1)', t('比几天前变了多少'), t('0.05 是涨 5%。要百分数写 change_pct(bars.close, 1)。'), 'bars.close.pct_change(5)'],
  ['data', 'column', 'diff', '.diff(1)', t('比几天前多了多少'), t('今天的值减去几天前的值。'), 'bars.close.diff(1)'],
  ['signals', '', 'cross_above', 'cross_above(a, b)', t('上穿'), t('今天在上面、昨天还不在上面，只在那一天成立。b 也可以是一个数字。'), 'cross_above(bars.close, sma(bars.close, 20))'],
  ['signals', '', 'cross_below', 'cross_below(a, b)', t('下穿'), t('今天在下面、昨天还不在下面，只在那一天成立。'), 'cross_below(bars.close, sma(bars.close, 20))'],
  ['signals', '', 'hold', 'hold(enter, leave)', t('买入以后拿到卖出条件成立'), t('第一个条件成立时买入，一直拿到第二个条件成立。买入和卖出的条件不一样时用它。'),
    'hold(bars.close > highest(bars.high, 20), bars.close < lowest(bars.low, 10))'],
  ['recipes', '', '', 'A & B', t('两个条件都要成立'), t('中间写 &，每个条件加括号。只要一个成立就写 |。'), '(bars.close > sma(bars.close, 20)) & (bars.volume > 1.5 * sma(bars.volume, 20))'],
  ['recipes', '', '', '0.5 * (…)', t('只用一半的钱'), t('条件前面乘上比例，成立时就是半仓。'), '0.5 * (bars.close > sma(bars.close, 60))'],
  ['recipes', '', '', t('分两档仓位'), t('越强仓位越重'), t('两个条件各占一半：一个成立是半仓，都成立是满仓。'), '0.5 * (bars.close > sma(bars.close, 20)) + 0.5 * (bars.close > sma(bars.close, 60))'],
  ['recipes', '', '', 'volatility(…) < 30', t('波动大时不进场'), t('年化波动率低于 30% 才持有。'), '(bars.close > sma(bars.close, 60)) & (volatility(bars.close, 20) < 30)'],
]

/** The class form: one day at a time. */
const CLASS: Row[] = [
  ['forms', 'def', 'init', 'def init(self):', t('类写法：准备指标'), t('开始时运行一次，把要用的指标算好。这里还没有行情，不能判断买卖。'), '    def init(self):\n        self.ma = self.I.sma(20)\n', true],
  ['forms', 'def', 'next', 'def next(self):', t('类写法：每天判断'), t('每天收盘后运行一次，决定买卖，第二天开盘成交。止损止盈在盘中触发。'),
    '    def next(self):\n        if self.data.close > self.ma:\n            self.buy()\n        elif self.data.close < self.ma:\n            self.close()\n', true],
  ['data', 'self.data', 'close', 'self.data.close', t('收盘价'), t('今天的收盘价。{ago}', { ago }), 'self.data.close'],
  ['data', 'self.data', 'open', 'self.data.open', t('开盘价'), t('今天的开盘价。{ago}', { ago }), 'self.data.open(1)'],
  ['data', 'self.data', 'high', 'self.data.high', t('最高价'), t('今天的最高价。{ago}', { ago }), 'self.data.high(1)'],
  ['data', 'self.data', 'low', 'self.data.low', t('最低价'), t('今天的最低价。{ago}', { ago }), 'self.data.low(1)'],
  ['data', 'self.data', 'volume', 'self.data.volume', t('成交量'), t('今天成交的股数。{ago}', { ago }), 'self.data.volume > 2 * self.data.volume(1)'],
  ['data', 'self.data', 'amount', 'self.data.amount', t('成交额'), t('今天成交的钱数。{ago}', { ago }), 'self.data.amount'],
  ['data', 'self.data', 'prev_close', 'self.data.prev_close', t('昨收'), t('昨天的收盘价；除权那天是交易所公布的参考价。'), 'self.data.prev_close'],
  ['data', 'self.data', 'pct_change', 'self.data.pct_change', t('今天的涨跌幅'), t('今天比昨收涨跌了百分之几。'), 'self.data.pct_change'],
  ['data', 'self.data', 'change', 'self.data.change', t('今天的涨跌额'), t('今天的收盘价减去昨收。'), 'self.data.change'],
  ['data', 'self.data', 'turnover', 'self.data.turnover', t('换手率'), t('今天的换手率，有的来源没有。'), 'self.data.turnover'],
  ['data', 'self.data', 'vwap', 'self.data.vwap', t('均价'), t('今天成交的平均价格。'), 'self.data.vwap'],
  ['data', 'self.data', 'history', 'self.data.history(60)', t('最近几天的整张表'), t('最近 60 天的行情，今天在最后一行，价格都折算到今天。'), 'self.data.history(60)["close"].max()'],
  ['data', 'self.data', 'date', 'self.data.date', t('今天的日期'), t('回测走到的那一天，写成 "2024-03-07"。self.today 是一样的。'), 'self.data.date'],
  ['data', 'self.data', 'last_of_month', 'self.data.last_of_month', t('每月最后一个交易日'), CALENDAR, 'self.data.last_of_month'],
  ['data', 'self.data', 'last_of_week', 'self.data.last_of_week', t('每周最后一个交易日'), CALENDAR, 'self.data.last_of_week'],
  ['data', 'self.data', 'first_of_month', 'self.data.first_of_month', t('每月第一个交易日'), CALENDAR, 'self.data.first_of_month'],
  ['signals', '', 'cross_above', 'cross_above(a, b)', t('上穿'), t('今天在上面、昨天还不在上面，只在那一天成立。b 也可以是一个数字。'), 'cross_above(self.data.close, self.ma)'],
  ['signals', '', 'cross_below', 'cross_below(a, b)', t('下穿'), t('今天在下面、昨天还不在下面，只在那一天成立。'), 'cross_below(self.data.close, self.ma)'],
  ['orders', 'self', 'buy', 'self.buy()', t('买入'), t('第二天开盘买入，默认用全部资金。已经持有时不会重复买。'), 'self.buy(stop_pct=8)'],
  ['orders', 'self', 'close', 'self.close()', t('全部卖出'), t('第二天开盘全部卖出，还在等的限价卖单一起撤掉。没有持仓时什么也不做。'), 'self.close()'],
  ['orders', 'self', 'sell', 'self.sell(0.5)', t('卖出一部分'), t('括号里是卖出多少（0 到 1）：0.5 是一半，向下取到整手。'), 'self.sell(0.5)'],
  ['orders', 'self', 'set_stop', 'self.set_stop(…)', t('把止损移到一个价格'), t('价格跌到这里就卖出。要按百分比，写在买入里更简单：self.buy(stop_pct=8)。'), 'self.set_stop(self.data.close * 0.95)'],
  ['orders', 'self', 'set_target', 'self.set_target(…)', t('把止盈移到一个价格'), t('价格涨到这里就卖出。'), 'self.set_target(self.data.close * 1.2)'],
  ['orders', 'buy(', 'weight', 'weight=0.5', t('用总资产的多少'), t('0 到 1：0.5 是一半。'), 'self.buy(weight=0.5)'],
  ['orders', 'buy(', 'stop_pct', 'stop_pct=8', t('止损'), t('比买入价跌 8% 就卖出，盘中触发。'), 'self.buy(stop_pct=8)'],
  ['orders', 'buy(', 'target_pct', 'target_pct=20', t('止盈'), t('比买入价涨 20% 就卖出，盘中触发。'), 'self.buy(target_pct=20)'],
  ['orders', 'buy(', 'trailing_pct', 'trailing_pct=10', t('从高点回落多少卖出'), t('从买入后的最高价回落 10% 就卖出。'), 'self.buy(trailing_pct=10)'],
  ['orders', 'buy(', 'quantity', 'quantity=200', t('买多少股'), t('按股数买，代替比例。A 股一手 100 股。'), 'self.buy(quantity=200)'],
  ['orders', 'buy(', 'amount', 'amount=20000', t('买多少钱'), t('按金额买，代替比例。'), 'self.buy(amount=20000)'],
  ['orders', 'buy(', 'limit', 'limit=…', t('限价'), t('不高于这个价格才买，只在第二天有效。'), 'self.buy(limit=self.data.close * 0.99)'],
  ['orders', 'buy(', 'not_before', 'not_before="2024-03-01"', t('从哪天起买'), t('等到这一天以后第一个能成交的交易日。'), 'self.buy(not_before="2024-03-01")'],
  ['orders', 'buy(', 'add', 'add=True', t('加仓'), t('已经持有时也买。不写的话，一直成立的条件只买一次。'), 'self.buy(weight=0.3, add=True)'],
  ['orders', 'sell(', 'part', 'part=0.5', t('卖出多少'), t('0.5 是一半，1 是全部。'), 'self.sell(part=0.5)'],
  ['orders', 'sell(', 'quantity', 'quantity=200', t('卖多少股'), t('按股数卖。'), 'self.sell(quantity=200)'],
  ['orders', 'sell(', 'limit', 'limit=…', t('限价'), t('不低于这个价格才卖，最多等 20 个有交易的日子。'), 'self.sell(limit=self.data.close * 1.02)'],
  ['orders', 'sell(', 'reason', 'reason="max_hold"', t('卖出原因'), t('写在成交记录里：signal 是信号，max_hold 是到期。'), 'self.sell(reason="max_hold")'],
  ['account', 'self', 'position', 'self.position', t('现在的持仓'), t('有持仓时成立：if self.position。'), 'if self.position:\n    self.log(self.position.days)\n', true],
  ['account', 'self.position', 'quantity', 'self.position.quantity', t('持有多少股'), t('没有持仓时是 0。'), 'self.position.quantity'],
  ['account', 'self.position', 'days', 'self.position.days', t('拿了几个交易日'), t('买入成交那天是 0。'), 'self.position.days >= 20'],
  ['account', 'self.position', 'avg_cost', 'self.position.avg_cost', t('平均成本'), t('含买入费用，除权时自动调整。'), 'self.position.avg_cost'],
  ['account', 'self.position', 'profit_pct', 'self.position.profit_pct', t('浮动盈亏'), t('比成本高或低百分之几：5 是赚 5%。'), 'self.position.profit_pct > 5'],
  ['account', 'self.position', 'weight', 'self.position.weight', t('占总资产多少'), t('0 到 1。'), 'self.position.weight'],
  ['account', 'self.position', 'value', 'self.position.value', t('市值'), t('按今天的收盘价算。'), 'self.position.value'],
  ['account', 'self.position', 'close', 'self.position.close()', t('全部卖出'), t('和 self.close() 一样。'), 'self.position.close()'],
  ['account', 'self', 'cash', 'self.cash', t('可用的现金'), t('现在能用来买的钱。'), 'self.cash'],
  ['account', 'self', 'equity', 'self.equity', t('总资产'), t('现金、股票市值和在路上的分红。'), 'self.equity'],
  ['account', 'self', 'today', 'self.today', t('今天的日期'), t('回测走到的那一天，写成 "2024-03-07"。'), 'self.today[:7]'],
  ['account', 'self', 'bought', 'self.bought', t('有没有买过'), t('这次回测里买过至少一次就成立。'), 'if not self.bought:\n    self.buy()\n', true],
  ['account', 'self', 'bars_since_exit', 'self.bars_since_exit', t('卖出以后过了几天'), t('从上一次清仓算起的交易日数，还没有卖过时很大。'), 'self.bars_since_exit >= 5'],
  ['params', 'self', 'p', 'self.p', t('参数的值'), t('self.p.days 和 self.days 是一样的。'), 'self.p.days'],
  ['notes', 'self', 'log', 'self.log("…")', t('写一行日志'), t('带着日期出现在下面的“日志”里。可以一次写几样东西。'), 'self.log("收盘", self.data.close)'], // zh-ok: a text of the example
  ['notes', 'self', 'plot', 'self.plot("名字", x)', t('在图上画一条线'), t('每天画一个点，连成一条线，用来看自己算的数。'), 'self.plot("ratio", self.data.close / self.ma)'], // zh-ok: a text of the example
  ['data', 'self', 'data', 'self.data', t('行情'), t('到今天为止的行情，后面加点选一项。'), 'self.data.close'],
  ['indicators', 'self', 'I', 'self.I', t('指标'), t('在 init 里写，后面加点选一个指标。'), 'self.ma = self.I.sma(20)'],
  ['recipes', '', '', 'self.buy(stop_pct=8, …)', t('止损和止盈一起设'), t('买入时写好，盘中自动触发；同一天两个都碰到，按先止损算。'), 'self.buy(stop_pct=8, target_pct=20)'],
  ['recipes', '', '', 'self.position.days >= 20', t('拿满几天就卖'), t('不看涨跌，到期就走。'), 'if self.position.days >= 20:\n    self.close("max_hold")\n', true],
  ['recipes', '', '', t('每月只看一次'), t('每个月第一个交易日判断'), t('月份变了才往下走，其他日子不动。'),
    'if self.today[:7] == str(self.data.history(2).index[0])[:7]:\n    return\n', true],
  ['recipes', '', '', t('分批买'), t('先买一部分，涨了再加'), t('先用三成资金，赚到 5% 再加三成。'),
    'if not self.position:\n    self.buy(weight=0.3)\nelif self.position.weight < 0.5 and self.position.profit_pct > 5:\n    self.buy(weight=0.3, add=True)\n', true],
]

/** In both forms. */
const BOTH: Row[] = [
  ['params', '', 'Param', 'Param(20, 5, 120, "天数")', t('可以调的数字'), t('依次是默认值、最小、最大、名字。写了它，这个数字就出现在页面上方，也能拿去找参数。'), ''], // zh-ok: a text of the example
]

/** The columns one can average over, and what an indicator is made of when none is named. */
const FUNCTION_CALLS: Partial<Record<IndicatorId, string>> = {
  highest: 'highest(bars.high, {args})', lowest: 'lowest(bars.low, {args})', highest_close: 'highest(bars.close, {args})', lowest_close: 'lowest(bars.close, {args})',
  volume_sma: 'sma(bars.volume, {args})', atr: 'atr(bars, {args})',
}
/** Several lines at once. */
export const FAMILIES: { name: string; members: IndicatorId[]; label: string; says: string; function: string; class: string }[] = [
  { name: 'macd', members: ['macd_dif', 'macd_dea', 'macd_hist'], label: 'MACD', says: t('一次给出三条线：DIF、DEA 和两者的差。'),
    function: 'dif, dea, hist = macd(bars.close, {args})', class: 'self.dif, self.dea, self.hist = self.I.macd({args})' },
  { name: 'boll', members: ['boll_upper', 'boll_mid', 'boll_lower'], label: t('布林带'), says: t('一次给出三条线：上轨、中轨、下轨。'),
    function: 'upper, middle, lower = boll(bars.close, {args})', class: 'self.upper, self.middle, self.lower = self.I.boll({args})' },
  { name: 'kdj', members: ['kdj_k', 'kdj_d'], label: 'KDJ', says: t('一次给出两条线：K 和 D。'), function: 'k, d = kdj(bars, {args})', class: 'self.k, self.d = self.I.kdj({args})' },
]

const PRICES = new Set<IndicatorId>(['close', 'open', 'high', 'low', 'volume', 'amount'])

function indicatorEntries(given: Library['indicators'], form: Form): Entry[] {
  // In the order of the list one picks from: 最高价 stands before 最高收盘价 there.
  const order: string[] = INDICATOR_GROUPS.flatMap(({ ids }) => ids)
  const place = (id: string) => (order.includes(id) ? order.indexOf(id) : order.length)
  const listed = [...given].sort((a, b) => place(a.id) - place(b.id))
  const out: Entry[] = []
  const add = (word: string, shown: string, label: string, says: string, example: string, lines = false) =>
    out.push({ id: `${form}:indicators:${word}`, group: 'indicators', form, owner: form === 'class' ? 'self.I' : '', word, shown, label, says, example, lines })
  const family = (id: IndicatorId) => FAMILIES.find(({ members }) => members.includes(id))
  const seen = new Set<string>()
  for (const { id, label, args } of listed) {
    if (PRICES.has(id)) continue
    const numbers = args.map((arg) => String(arg.default)).join(', ')
    const many = family(id)
    if (many && !seen.has(many.name)) {
      seen.add(many.name)
      const call = many[form].replace('{args}', numbers)
      add(many.name, call.split(' = ')[1], many.label, many.says, `${call}\n`, true)
    }
    if (form === 'function') {
      if (many) continue
      const call = (FUNCTION_CALLS[id] ?? `${id}(bars.close, {args})`).replace('{args}', numbers)
      const word = call.split('(')[0]
      // highest_close is highest() of another column: listed, completed once.
      out.push({ id: `function:indicators:${id}`, group: 'indicators', form, owner: '', word: seen.has(word) ? '' : word, shown: call, label, says: INDICATOR_SAYS[id] ?? '', example: call })
      seen.add(word)
    } else add(id, `self.I.${id}(${numbers})`, label, INDICATOR_SAYS[id] ?? '', `self.${id} = self.I.${id}(${numbers})\n`, true)
  }
  return out
}

/** Every entry of one form, in the order of the groups. */
export function reference(listed: Library['indicators'], form: Form): Entry[] {
  const row = ([group, owner, word, shown, label, says, example, lines]: Row, index: number): Entry => ({
    id: `${form}:${owner}:${word || index}`, group, form, owner, word, shown, label, says, lines,
    example: example || `days${form === 'class' ? ' = ' : '='}Param(20, 5, 120, "${t('天数')}")`,
  })
  const own = [...(form === 'function' ? FUNCTION : CLASS), ...BOTH].map(row)
  const other = (form === 'function' ? CLASS : FUNCTION).filter(([group]) => group === 'forms').map((item, index) => ({ ...row(item, 1000 + index), id: `other:${item[2]}` }))
  const all = [...own, ...indicatorEntries(listed, form), ...other]
  return GROUPS.flatMap(({ id }) => all.filter(({ group }) => group === id))
}

/** What stands beside a rule: the indicators alone, by the names the form gives them. */
export const ruleReference = (listed: Library['indicators']): { id: IndicatorId; label: string; says: string }[] =>
  listed.filter(({ id }) => INDICATOR_SAYS[id]).map(({ id, label }) => ({ id, label, says: INDICATOR_SAYS[id] }))

/** Entries that hold every word of the search, in their name, their label or their text. */
export function searched<T extends { label: string; says: string; shown?: string; word?: string }>(entries: T[], query: string): T[] {
  const words = query.trim().toLowerCase().split(/\s+/).filter(Boolean)
  if (!words.length) return entries
  const found = entries.map((entry) => {
    const name = `${entry.word ?? ''} ${entry.label} ${entry.shown ?? ''}`.toLowerCase()
    const all = `${name} ${entry.says.toLowerCase()}`
    return { entry, rank: words.every((word) => name.includes(word)) ? 0 : words.every((word) => all.includes(word)) ? 1 : 2 }
  })
  return found.filter(({ rank }) => rank < 2).sort((a, b) => a.rank - b.rank).map(({ entry }) => entry) // exact-ok: an order
}

/** The entry of the word at a place of the code, for the help that follows the cursor. */
export function entryAt(entries: Entry[], before: string, after: string): Entry | null {
  const word = `${/[\w.]*$/.exec(before)?.[0] ?? ''}${/^\w*/.exec(after)?.[0] ?? ''}`
  const last = word.split('.').pop()
  if (!last) return null
  const owner = word.slice(0, -last.length - 1)
  return entries.find((entry) => entry.word === last && entry.owner === owner)
    ?? entries.find((entry) => entry.word === last && (owner === '' ? entry.owner === '' || entry.owner === 'def' : entry.owner === 'column')) ?? null
}
