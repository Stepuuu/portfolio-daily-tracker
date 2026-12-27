// A whole run of the backtest, made from invented prices: for the gallery (/__ui/backtest), its tests and its pictures. Too large to
// keep as a file (ten years are half a megabyte), so it is made where it is needed, the same for the same seed.
//
// The method is a crossing of two averages, filled at the next open with slippage (or with the costs that know the size of an order:
// a plain version of broker/trade_costs.py, without the price limit), whole lots, dated fees, dividends, a bonus
// issue and the holding-period tax. Every figure of the result comes from that one simulation, so what the contract promises holds:
// the trades add up to the final value, the lines start at the capital, the statistics are those of the lines. It is a stand-in for
// the engine in pictures and tests of the pages, never a source of results.
import type {
  CoreRow, CostModel, Costs, LogLine, RunEvent, RunResult3, RunSnapshot3, Series, Setting, Status, Trade, Trust,
} from '../../features/backtest/contract.ts'
import type { Unfilled } from '../../features/backtest/types.ts'

export interface RunOptions {
  years: number
  seed?: number
  capital?: number
  fast?: number
  slow?: number
  /** Yearly drift of the invented stock. */
  drift?: number
  /** Adds an RSI in a pane of its own. */
  rsi?: boolean
  runId?: string
  costModel?: CostModel
  costTimes?: number
}

const LAST_DAY = '2026-12-24'
const WARMUP = 35
const LOT = 100

const places = (digits: number) => (value: number) => {
  const scale = 10 ** digits
  return Math.round((value + Number.EPSILON * Math.sign(value)) * scale) / scale
}
const cents = places(2)
const price4 = places(4)
const ratio6 = places(6)
const factor8 = places(8)

/** A small seeded generator: the same numbers on every machine. */
function random(seed: number) {
  let state = seed >>> 0
  const next = () => {
    state = (state + 0x6d2b79f5) >>> 0
    let mixed = Math.imul(state ^ (state >>> 15), 1 | state)
    mixed = (mixed + Math.imul(mixed ^ (mixed >>> 7), 61 | mixed)) ^ mixed
    return ((mixed ^ (mixed >>> 14)) >>> 0) / 4294967296
  }
  return { next, normal: () => Math.sqrt(-2 * Math.log(1 - next())) * Math.cos(2 * Math.PI * next()) }
}

const dayText = (time: number) => new Date(time).toISOString().slice(0, 10)
const DAY = 86_400_000
const daysBetween = (from: string, to: string) => Math.round((Date.parse(to) - Date.parse(from)) / DAY)

/** Weekdays without the first weeks of October and May and a week around the lunar new year, about 243 a year. */
function sessionsUntil(last: string, first: string): string[] {
  const out: string[] = []
  for (let time = Date.parse(first); time <= Date.parse(last); time += DAY) {
    const date = new Date(time)
    const [month, day] = [date.getUTCMonth() + 1, date.getUTCDate()]
    if (date.getUTCDay() % 6 === 0) continue
    if ((month === 10 && day <= 7) || (month === 5 && day <= 3) || (month === 1 && day === 1) || (month === 2 && day >= 8 && day <= 14)) continue
    out.push(dayText(time))
  }
  return out
}

interface Bar { open: number; high: number; low: number; close: number; volume: number }
interface Action { date: string; cash: number; ratio: number; factor: number }
interface Market {
  dates: string[]
  bars: (Bar | null)[]
  actions: Map<number, Action>
  /** F and S per day. */
  growth: number[]
  shares: number[]
  fast: (number | null)[]
  slow: (number | null)[]
  /** What the method wants at each close; null while an average has no value or on a halt. */
  wants: (boolean | null)[]
  window: number
}

/** The invented stock: a random walk with a yearly dividend, one bonus issue and one halt on the morning after a signal. */
function market(options: Required<Pick<RunOptions, 'years' | 'seed' | 'fast' | 'slow' | 'drift'>>): Market {
  const { years, seed, fast, slow, drift } = options
  const draw = random(seed)
  const [endYear, rest] = [Number(LAST_DAY.slice(0, 4)), LAST_DAY.slice(4)]
  const start = `${endYear - years}${rest}`
  const all = sessionsUntil(LAST_DAY, `${endYear - years - 1}${rest}`)
  const window = WARMUP
  const dates = all.slice(all.findIndex((day) => day > start) - WARMUP)

  const bars: (Bar | null)[] = []
  const actions = new Map<number, Action>()
  const growth: number[] = []
  const shares: number[] = []
  const averages: { fast: (number | null)[]; slow: (number | null)[] } = { fast: [], slow: [] }
  const wants: (boolean | null)[] = []
  let close = 1180
  let mood = 0
  let halted = 0
  let signals = 0
  const mean = (at: number, length: number): number | null => {
    const known: number[] = []
    for (let index = at; index >= 0 && known.length < length; index -= 1) {
      const bar = bars[index]
      if (bar) known.push(bar.close * growth[index])
    }
    return known.length === length ? known.reduce((sum, value) => sum + value, 0) / length / growth[at] : null
  }
  dates.forEach((day, index) => {
    // The first session on or after 24 June pays a dividend; in the third year there is a bonus issue too.
    const turns = day.slice(5) >= '06-24' && index > 0 && dates[index - 1].slice(5) < '06-24'
    let reference = close
    if (turns) {
      const cash = cents(close * (0.013 + draw.next() * 0.006))
      const ratio = years > 5 && Number(day.slice(0, 4)) === endYear - years + 3 ? 0.1 : 0
      const factor = (close - cash) / (1 + ratio) / close
      actions.set(index, { date: day, cash, ratio, factor })
      reference = close * factor
    }
    const action = actions.get(index)
    growth.push((growth[index - 1] ?? 1) / (action?.factor ?? 1))
    shares.push((shares[index - 1] ?? 1) * (1 + (action?.ratio ?? 0)))
    // A mood that drifts slowly makes trends long enough for a crossing of averages to be of some use.
    mood = mood * 0.985 + draw.normal() * 0.00026
    const gap = draw.normal() * 0.004
    const move = draw.normal() * 0.0125
    const spread = [Math.abs(draw.normal()) * 0.005, Math.abs(draw.normal()) * 0.005]
    const busy = Math.exp(14.8 + draw.normal() * 0.28 + Math.abs(move) * 14)
    if (halted > 0) {
      halted -= 1
      close = reference
      bars.push(null)
    } else {
      const open = cents(reference * (1 + gap))
      const last = cents(Math.min(reference * 1.0999, Math.max(reference * 0.9001, open * (1 + mood + drift / 243 + move))))
      const [top, bottom] = [Math.max(open, last), Math.min(open, last)]
      bars.push({
        open, close: last, high: cents(Math.min(reference * 1.1, top * (1 + spread[0]))), low: cents(Math.max(reference * 0.9, bottom * (1 - spread[1]))),
        volume: Math.round(busy / 100) * 100,
      })
      close = last
    }
    averages.fast.push(mean(index, fast))
    averages.slow.push(mean(index, slow))
    const [quick, calm] = [averages.fast[index], averages.slow[index]]
    const want = bars[index] && quick !== null && calm !== null ? quick > calm : null
    if (index >= window && want && wants[index - 1] === false) {
      signals += 1
      if (signals === 4) halted = 3
    }
    wants.push(want)
  })
  return { dates, bars, actions, growth, shares, fast: averages.fast, slow: averages.slow, wants, window }
}

interface Ledger {
  equity: number[]
  /** What is left when the shares still held are valued at the last close, less the fees and the dividend tax of selling them. */
  final: number
  position: number[]
  trades: Trade[]
  unfilled: Unfilled[]
  logs: LogLine[]
  received: Map<number, { held: number; cash: number; added: number }>
  /** `slippage` holds `spread` and `impact` too. */
  costs: { commission: number; stamp: number; other: number; tax: number; slippage: number; spread: number; impact: number; dividends: number }
  /** The largest order as a share of what is usually traded in a day. */
  largest: number
}

interface Charge { model: CostModel; times: number }
/** Per side, with the model 'fixed'. */
const SLIPPAGE = 0.0005

const stampRate = (day: string) => (day < '2023-08-28' ? 0.001 : 0.0005)
const transferRate = (day: string) => (day < '2022-04-29' ? 0.00002 : 0.00001)

function feesOf(value: number, day: string, side: 'buy' | 'sell') {
  const commission = Math.max(5, cents(value * 0.00025))
  const other = cents(value * transferRate(day))
  const stamp = side === 'sell' ? cents(value * stampRate(day)) : 0
  return { commission, other, stamp, total: cents(commission + other + stamp) }
}

const monthsLater = (day: string, months: number) => {
  const date = new Date(Date.parse(day))
  date.setUTCMonth(date.getUTCMonth() + months)
  return dayText(date.getTime())
}

type OpenTrade = Trade & { from: number; growthAtBuy: number; perShare: { quantity: number; cash: number } }

/** The account of the method (`wants`), or of the holder who buys at the first open and never sells. */
function account(data: Market, capital: number, { model, times }: Charge, hold = false): Ledger {
  const { dates, bars, actions, growth, window } = data
  const base = window - 1
  let cash = capital
  let held = 0
  let open: OpenTrade | null = null
  const out: Ledger = {
    equity: [], final: 0, position: [], trades: [], unfilled: [], logs: [], received: new Map(),
    costs: { commission: 0, stamp: 0, other: 0, tax: 0, slippage: 0, spread: 0, impact: 0, dividends: 0 }, largest: 0,
  }
  const slippage = model === 'fixed' ? SLIPPAGE * times : 0
  /** 点差 and 冲击 of an order, from the 20 traded days before it. */
  const extra = (quantity: number, price: number, index: number): { spread: number; impact: number; share: number } => {
    if (model !== 'size') return { spread: 0, impact: 0, share: 0 }
    const seen: number[] = []
    for (let at = index - 1; at >= 0 && seen.length < 21; at -= 1) if (bars[at]) seen.push(at)
    const moves = seen.slice(0, -1).map((at, place) => (bars[at]!.close * growth[at]) / (bars[seen[place + 1]]!.close * growth[seen[place + 1]]) - 1)
    const usual = median(seen.slice(0, 20).map((at) => bars[at]!.close * bars[at]!.volume))
    const share = (quantity * price) / usual
    const [half, push] = [Math.max(0.01 / price / 2, 0.0001), Math.sqrt(mean(moves.map((move) => move ** 2))) * Math.sqrt(share)].map((rate) => ratio6(rate * times))
    const spread = cents(quantity * price * half)
    return { spread, impact: cents(cents(quantity * price * (half + push)) - spread), share }
  }
  let running = 0
  let mark = bars[base]?.close ?? 0
  let order: { side: 'buy' | 'sell'; signal: string } | null = null
  const book = (fees: ReturnType<typeof feesOf>, slip: number, paid?: ReturnType<typeof extra>) => {
    if (paid) {
      out.costs.spread += paid.spread
      out.costs.impact += paid.impact
      out.largest = Math.max(out.largest, paid.share)
    }
    out.costs.commission += fees.commission
    out.costs.stamp += fees.stamp
    out.costs.other += fees.other
    out.costs.slippage += slip
  }
  const reach = (trade: OpenTrade, index: number, bar: Bar, last?: number) => {
    const rebased = growth[index] / trade.growthAtBuy
    trade.mae = ratio6(Math.min(trade.mae ?? 0, ((last ?? bar.low) * rebased) / trade.buy_price - 1))
    trade.mfe = ratio6(Math.max(trade.mfe ?? 0, ((last ?? bar.high) * rebased) / trade.buy_price - 1))
  }
  /** By how long the shares were held, on every dividend of the trade. */
  const taxOf = (trade: OpenTrade, day: string) => {
    const rate = day <= monthsLater(trade.buy_date, 1) ? 0.2 : day <= monthsLater(trade.buy_date, 12) ? 0.1 : 0
    return cents(trade.perShare.quantity * trade.perShare.cash * rate)
  }
  const finish = (trade: OpenTrade): Trade => {
    const { from: _from, growthAtBuy: _growth, perShare: _perShare, ...plain } = trade
    return plain
  }
  dates.forEach((day, index) => {
    if (index < base) return
    const action = actions.get(index)
    if (action && held > 0 && index > base) {
      const dividend = cents(held * action.cash)
      const exact = held * (1 + action.ratio)
      const whole = Math.floor(exact + 1e-9)
      const fraction = cents((exact - whole) * mark * action.factor)
      cash = cents(cash + dividend + fraction)
      out.costs.dividends += dividend + fraction
      out.received.set(index, { held, cash: cents(dividend + fraction), added: whole - held })
      if (open) {
        open.dividends = cents(open.dividends + dividend + fraction)
        open.perShare.cash += action.cash
      }
      held = whole
    }
    if (action) mark *= action.factor
    const bar = bars[index]
    if (order && index > base) {
      const { side, signal } = order
      if (!bar) {
        if (side === 'buy') {
          out.unfilled.push({ date: day, signal_date: signal, direction: 'buy', reason: 'suspended', reason_zh: '停牌', outcome: 'expired' })
          out.logs.push({ date: day, level: 'warn', text: '停牌，买入委托作废', line: null })
          order = null
        }
      } else {
        const raw = side === 'buy' ? bar.open * (1 + slippage) : bar.open * (1 - slippage)
        const tick = side === 'buy' ? Math.ceil(raw * 100 - 1e-7) / 100 : Math.floor(raw * 100 + 1e-7) / 100
        const fill = cents(Math.min(bar.high, Math.max(bar.low, tick)))
        if (side === 'buy') {
          let quantity = Math.floor(cash / fill / LOT) * LOT
          const paidFor = (count: number) => { const { spread, impact } = extra(count, fill, index); return cents(count * fill) + feesOf(count * fill, day, 'buy').total + spread + impact }
          while (quantity > 0 && paidFor(quantity) > cash) quantity -= LOT
          if (quantity > 0) {
            const value = cents(quantity * fill)
            const fees = feesOf(value, day, 'buy')
            const paid = extra(quantity, fill, index)
            const more = cents(paid.spread + paid.impact)
            const slip = cents(Math.abs(fill - bar.open) * quantity + more)
            cash = cents(cash - value - fees.total - more)
            held = quantity
            book(fees, slip, paid)
            open = {
              no: out.trades.length + 1, signal_date: signal, buy_date: day, buy_price: fill, buy_quantity: quantity, sell_date: null, sell_price: fill,
              sell_quantity: quantity, open: true, fills: 1, days: 0, cost: cents(value + fees.total + more), pnl: 0, return: 0, dividends: 0, dividend_tax: 0,
              fees: fees.total, slippage: slip, ...(model === 'size' && { spread_cost: paid.spread, impact_cost: paid.impact }), mae: 0, mfe: 0, ambiguous: false, exit_reason: 'end_mark', exit_reason_zh: '还拿着', running_total: null,
              from: index, growthAtBuy: growth[index], perShare: { quantity, cash: 0 },
            }
          }
        } else if (open) {
          const value = cents(held * fill)
          const fees = feesOf(value, day, 'sell')
          const paid = extra(held, fill, index)
          const more = cents(paid.spread + paid.impact)
          const slip = cents(Math.abs(fill - bar.open) * held + more)
          const tax = taxOf(open, day)
          cash = cents(cash + value - fees.total - more - tax)
          book(fees, slip, paid)
          out.costs.tax += tax
          reach(open, index, bar, bar.open)
          const pnl = cents(value - fees.total - more + open.dividends - tax - open.cost)
          running = cents(running + pnl)
          Object.assign(open, {
            sell_date: day, sell_price: fill, sell_quantity: held, open: false, fills: 2, days: index - open.from, pnl, return: ratio6(pnl / open.cost),
            dividend_tax: tax, fees: cents(open.fees + fees.total), slippage: cents(open.slippage + slip), exit_reason: 'signal', exit_reason_zh: '信号',
            running_total: running, ...(model === 'size' && { spread_cost: cents(open.spread_cost! + paid.spread), impact_cost: cents(open.impact_cost! + paid.impact) }),
          })
          out.trades.push(finish(open))
          open = null
          held = 0
        }
        order = null
      }
    }
    if (bar) {
      mark = bar.close
      if (open) reach(open, index, bar)
    }
    const value = cents(held * mark)
    out.equity.push(cents(cash + value))
    out.position.push(ratio6(value / (cash + value)))
    if (index === dates.length - 1) return
    if (hold) {
      if (index === base) order = { side: 'buy', signal: day }
      return
    }
    const want = data.wants[index]
    if (want === null || order) return
    if (want && held === 0) {
      order = { side: 'buy', signal: day }
      out.logs.push({ date: day, level: 'info', text: '快线在慢线上方，准备买入', line: 14 })
    } else if (!want && held > 0) {
      order = { side: 'sell', signal: day }
      out.logs.push({ date: day, level: 'info', text: '快线跌破慢线，准备卖出', line: 17 })
    }
  })
  // Set inside the loop above, which the compiler does not follow.
  const left = open as OpenTrade | null
  out.final = out.equity[out.equity.length - 1]
  if (left) {
    const day = dates[dates.length - 1]
    const value = cents(held * mark)
    const fees = feesOf(value, day, 'sell')
    const tax = taxOf(left, day)
    const pnl = cents(value - fees.total + left.dividends - tax - left.cost)
    book(fees, 0)
    out.costs.tax += tax
    out.final = cents(out.final - fees.total - tax)
    out.equity[out.equity.length - 1] = out.final
    Object.assign(left, {
      sell_price: price4(mark), sell_quantity: held, days: dates.length - 1 - left.from, pnl, return: ratio6(pnl / left.cost), dividend_tax: tax, fees: cents(left.fees + fees.total),
    })
    out.trades.push(finish(left))
  }
  return out
}

const PART_NAMES = { commission: '佣金', stamp_duty: '印花税', other_fees: '过户费等', slippage: '滑点（估计）', spread: '点差（估计）', impact: '冲击（估计）', dividend_tax: '股息税' }

/** What a cost is made of, largest first, and the same in one sentence. */
function partsOf(amounts: Partial<Record<keyof typeof PART_NAMES, number>>): Pick<Costs, 'parts' | 'text'> {
  const parts = (Object.keys(PART_NAMES) as (keyof typeof PART_NAMES)[]).map((key) => ({ key, label: PART_NAMES[key], amount: cents(amounts[key] ?? 0) }))
    .filter(({ amount }) => amount > 0).sort((a, b) => b.amount - a.amount)
  return { parts, text: parts.length ? `${parts.map(({ label, amount }) => `${label} ¥${amount.toLocaleString('en-US')}`).join('，')}。` : '没有买卖，没有成本。' }
}

const mean = (values: number[]) => (values.length ? values.reduce((sum, value) => sum + value, 0) / values.length : 0)
const deviation = (values: number[]) => {
  const middle = mean(values)
  return Math.sqrt(values.reduce((sum, value) => sum + (value - middle) ** 2, 0) / Math.max(1, values.length - 1))
}
const median = (values: number[]) => {
  const sorted = [...values].sort((a, b) => a - b)
  const middle = Math.floor(sorted.length / 2)
  return sorted.length % 2 ? sorted[middle] : (sorted[middle - 1] + sorted[middle]) / 2
}

function falls(line: number[]): number[] {
  let peak = -Infinity
  return line.map((value) => {
    peak = Math.max(peak, value)
    return ratio6(value / peak - 1)
  })
}

const RF = 0.015
const riskFree = (dates: string[], at: number) => (RF * daysBetween(dates[at - 1], dates[at])) / 365

function wilson(won: number, count: number): [number, number] {
  const z = 1.959964
  const share = won / count
  const middle = share + (z * z) / (2 * count)
  const reach = z * Math.sqrt((share * (1 - share)) / count + (z * z) / (4 * count * count))
  return [ratio6((middle - reach) / (1 + (z * z) / count)), ratio6((middle + reach) / (1 + (z * z) / count))]
}

const EMPTY_ROW: Omit<CoreRow, 'label'> = {
  total_return: null, annualized_return: null, max_drawdown: null, volatility: null, sharpe: null, sharpe_low: null, sharpe_high: null, exposure: null,
  closed_trades: null, win_rate: null, win_low: null, win_high: null, fees: null, slippage: null, costs: null, dividends: null, final_value: null, missing: {},
}

/** The figures of one line; `dates` and `line` start at the base day. `final`: what is left of an account at the end (Ledger). */
function row(label: string, dates: string[], line: number[], rest: Partial<CoreRow>, final = line[line.length - 1]): CoreRow {
  const daily = line.slice(1).map((value, index) => value / line[index] - 1)
  const excess = daily.map((value, index) => value - riskFree(dates, index + 1))
  const perDay = mean(excess) / deviation(excess)
  const reach = 1.959964 * Math.sqrt((1 + perDay ** 2 / 2) / daily.length)
  const total = final / line[0] - 1
  const days = daysBetween(dates[0], dates[dates.length - 1])
  const year = Math.sqrt(252)
  return {
    ...EMPTY_ROW, label, total_return: ratio6(total), annualized_return: ratio6((1 + total) ** (365 / days) - 1),
    max_drawdown: Math.min(...falls(line)), volatility: ratio6(deviation(daily) * year), sharpe: ratio6(perDay * year),
    sharpe_low: ratio6((perDay - reach) * year), sharpe_high: ratio6((perDay + reach) * year), final_value: final, ...rest,
  }
}

const points = (value: number) => Math.abs(value * 100).toFixed(2)
const CHECK_TITLES = { data: '数据', books: '账目', rules: '成交', lookahead: '未来数据', repeat: '可重复', sample: '笔数', out_of_sample: '样本外', tries: '尝试' } as const

/** The panel as the service words it (review-pages, part 10): the first title that fits, and how many checks were made. */
export function trustOf(core: RunResult3['core'], facts: { days: number; events: number; fills: number; blocked: number; tries: number }, running?: [number, number]): Trust {
  const { strategy, hold, same_exposure: same } = core
  const count = strategy.closed_trades ?? 0
  const share = (value: number | null) => `${((value ?? 0) * 100).toFixed(0)}%`
  const check = (id: keyof typeof CHECK_TITLES, status: Status, text: string, evidence: Trust['checks'][0]['evidence'] = []) => ({ id, status, title: CHECK_TITLES[id], text, evidence })
  const checks = [
    check('data', 'ok', `${facts.days} 个交易日都有行情；${facts.events} 次分红送股，两处来源一致。`),
    check('books', 'ok', `用另一套程序重算了 ${facts.days} 天的现金、持股和净值，最大相差 ¥0.00。`),
    check('rules', 'ok', `${facts.fills} 笔成交都在当天最高价和最低价之间，符合当天的涨跌停、停牌、T+1 和整手规则；${facts.blocked} 个委托没有成交。`),
    running ? check('lookahead', 'running', `正在截断行情重跑（${running[0]}/${running[1]}）。`)
      : check('lookahead', 'ok', '在 12 个日期截掉后面的行情重跑，截断前的下单都一样，没有发现用到未来数据。'),
    check('repeat', 'ok', '同样的行情再跑一次，下单完全一样。'),
    count < 10 ? check('sample', 'warn', `只完成 ${count} 笔交易，看不出这个方法好不好。`)
      : count < 30 ? check('sample', 'warn', `只完成 ${count} 笔交易，真实胜率大约在 ${share(strategy.win_low)} 到 ${share(strategy.win_high)} 之间，很粗略。`)
        : check('sample', 'ok', `完成 ${count} 笔交易，真实胜率大约在 ${share(strategy.win_low)} 到 ${share(strategy.win_high)} 之间。`),
    check('out_of_sample', 'skipped', '没有留出一段没见过的数据来检验。'),
    facts.tries < 4 ? check('tries', 'ok', `这只股票的这段时间，第 ${facts.tries} 次试。`)
      : check('tries', 'warn', `这只股票的这段时间，已经试过 ${facts.tries} 种设定。试得越多，越容易碰巧挑到好看的。`),
  ]
  const gap = (strategy.total_return ?? 0) - (hold?.total_return ?? 0)
  const less = (strategy.max_drawdown ?? 0) - (hold?.max_drawdown ?? 0)
  const overSame = (strategy.total_return ?? 0) - (same?.total_return ?? 0)
  const [title, text] = running ? ['还在检查', `数字已经算好，还在检查有没有用到未来数据（${running[0]}/${running[1]}），先别下结论。`]
    : count === 0 ? ['没有交易', '这段时间一次都没有买入。']
      : count < 10 ? ['看不出好坏', `只完成 ${count} 笔交易。这段历史里比一直持有${gap >= 0 ? '多' : '少'} ${points(gap)} 个百分点。`]
        : gap <= 0 ? ['没有跑赢持有', `比一直持有少 ${points(gap)} 个百分点，最深跌得${less >= 0 ? '少' : '多'} ${points(less)} 个百分点。`]
          : overSame <= 0 ? ['多出来的不是择时', `比一直持有多 ${points(gap)} 个百分点，但和同样的平均仓位比，少 ${points(overSame)} 个百分点。`]
            : (strategy.sharpe_low ?? 0) <= 0
              ? ['分不清是不是运气', `这段历史里比一直持有多 ${points(gap)} 个百分点；夏普大约在 ${(strategy.sharpe_low ?? 0).toFixed(1)} 到 ${(strategy.sharpe_high ?? 0).toFixed(1)} 之间。`]
              : ['这段历史里领先', `比一直持有多 ${points(gap)} 个百分点。只说明过去，不代表以后。`]
  const open = checks.filter(({ status }) => status === 'skipped').length
  return {
    verdict: running ? 'running' : checks.some(({ status }) => status === 'warn') ? 'warn' : 'ok',
    title, text: `${text}做了 ${checks.length - open - (running ? 1 : 0)} 项检查，${open} 项没有做。`, checks,
  }
}

/** From which capital on the method only equals holding, as the service works it out (trade_costs.py, `largest`) and says it. */
function sizeText(capital: number, free: number, usual: number, goal: number, { spread, impact }: Ledger['costs']): string | null {
  const [aim, high, low] = [goal, free, usual].map((value) => Math.log(1 + value))
  if (high <= aim) return '不算点差和冲击，它也没有跑赢一直持有。'
  if (high <= low || impact <= 0) return null
  const pushed = ((high - low) * impact) / (spread + impact)
  const left = high - aim - (high - low - pushed)
  return left > 0 ? `按这段时间估算，本金到 ${MONEY(Number((capital * (left / pushed) ** 2).toPrecision(2)))} 左右，比一直持有多赚的部分就被成本吃光了。只能看个大概。` : '不算点差和冲击，它也没有跑赢一直持有。'
}

const MONEY = (value: number) => `¥${value.toLocaleString('en-US')}`

/** One complete, consistent result; about 70 ms for ten years. */
export function makeRun(options: RunOptions): RunResult3 {
  const { years, seed = 7, capital = 500_000, fast = 10, slow = 30, drift = 0.03, rsi = false, runId = `demo${years}y${seed}`, costModel: model = 'fixed', costTimes = 1 } = options
  const charge: Charge = { model, times: costTimes }
  const data = market({ years, seed, fast, slow, drift })
  const { dates, bars, actions, growth, shares, window } = data
  const base = window - 1
  const method = account(data, capital, charge)
  const holder = account(data, capital, charge, true)
  const lined = dates.slice(base)
  const days = lined.length - 1

  const position = method.position.slice(1)
  const exposure = mean(position)
  const stock = lined.map((_, index) => (bars[base + index]?.close ?? NaN) * growth[base + index])
  stock.forEach((value, index) => { if (Number.isNaN(value)) stock[index] = stock[index - 1] })
  const share = random(seed + 1000)
  let sameValue = capital
  let indexValue = capital
  const same = [capital]
  const index: (number | null)[] = [capital]
  const known = [capital]
  for (let at = 1; at <= days; at += 1) {
    const move = stock[at] / stock[at - 1] - 1
    sameValue *= 1 + exposure * move + (1 - exposure) * riskFree(lined, at)
    indexValue *= 1 + 0.42 * move + 0.0001 + share.normal() * 0.0085
    same.push(cents(sameValue))
    index.push(cents(indexValue))
    known.push(cents(indexValue))
  }

  const closed = method.trades.filter((trade) => !trade.open)
  const won = closed.filter((trade) => trade.pnl > 0)
  const [winLow, winHigh] = closed.length ? wilson(won.length, closed.length) : [null, null]
  const sum = (values: number[]) => cents(values.reduce((total, value) => total + value, 0))
  const { commission, stamp, other, tax, slippage, dividends } = method.costs
  const noTrades = '一直持有只买一次，不算笔数'
  const core: RunResult3['core'] = {
    strategy: row('这个策略', lined, method.equity, {
      exposure: ratio6(exposure), closed_trades: closed.length, win_rate: closed.length ? ratio6(won.length / closed.length) : null, win_low: winLow, win_high: winHigh,
      fees: sum([commission, stamp, other]), slippage: cents(slippage), dividends: cents(dividends), costs: sum([commission, stamp, other, tax, slippage]),
      missing: closed.length ? {} : { win_rate: '没有完成的交易' },
    }, method.final),
    hold: row('一直持有', lined, holder.equity, {
      exposure: ratio6(mean(holder.position.slice(1))), closed_trades: 0, fees: sum([holder.costs.commission, holder.costs.stamp, holder.costs.other]),
      slippage: cents(holder.costs.slippage), dividends: cents(holder.costs.dividends), missing: { win_rate: noTrades },
      costs: sum([holder.costs.commission, holder.costs.stamp, holder.costs.other, holder.costs.tax, holder.costs.slippage]),
    }, holder.final),
    same_exposure: row(`每天保持 ${(exposure * 100).toFixed(0)}% 仓位`, lined, same, {
      exposure: ratio6(exposure), missing: { closed_trades: '这是一条对照线，没有买卖', win_rate: '这是一条对照线，没有买卖', fees: '不算费用', costs: '不算费用' },
    }),
    index: row('沪深300（含分红）', lined, known, {
      exposure: 1, missing: { closed_trades: '指数没有买卖', win_rate: '指数没有买卖', fees: '不算费用', costs: '不算费用' },
    }),
  }

  const pad = <T,>(line: T[]): (T | null)[] => [...Array.from({ length: base }, () => null), ...line]
  const spread = (key: 'open' | 'high' | 'low' | 'close' | 'volume') => bars.map((bar) => bar?.[key] ?? null)
  const strength = (() => {
    let [up, down] = [0, 0]
    let last: number | null = null
    return bars.map((bar, at) => {
      if (!bar) return null
      const value = bar.close * growth[at]
      const move = last === null ? 0 : value - last
      last = value
      up = (up * 13 + Math.max(0, move)) / 14
      down = (down * 13 + Math.max(0, -move)) / 14
      return at < 14 || up + down === 0 ? null : Number(((up / (up + down)) * 100).toPrecision(6))
    })
  })()
  const rounded = (line: (number | null)[]) => line.map((value) => (value === null ? null : price4(value)))
  const series: Series = {
    dates, window, capital, open: spread('open'), high: spread('high'), low: spread('low'), close: spread('close'), volume: spread('volume'),
    factor: growth.map(factor8), share_factor: shares.map(factor8), equity: pad(method.equity), hold: pad(holder.equity), same_exposure: pad(same), index: pad(index),
    drawdown: pad(falls(method.equity)), hold_drawdown: pad(falls(holder.equity)), position: pad(method.position),
    indicators: [
      { key: 'sma_fast', label: `SMA ${fast}`, pane: 'price', group: 'price', scale: 'price', values: rounded(data.fast) },
      { key: 'sma_slow', label: `SMA ${slow}`, pane: 'price', group: 'price', scale: 'price', values: rounded(data.slow) },
      ...(rsi ? [{ key: 'rsi', label: 'RSI 14', pane: 'own' as const, group: 'rsi', scale: 'none' as const, values: strength }] : []),
    ],
    indicators_dropped: 0, end_note: method.trades.some(({ open }) => open) ? '最后一天还拿着股票：净值按收盘价算，已经扣掉卖出要付的费用和税。' : null,
  }

  const events: RunEvent[] = [...actions].filter(([at]) => at > base).map(([at, { date, cash, ratio, factor }]) => {
    const got = method.received.get(at)
    return {
      date, kind: ratio ? 'bonus' : 'cash', text: ratio ? `每股分红 ${cash} 元，每 10 股送 ${ratio * 10} 股` : `每股分红 ${cash} 元`,
      cash_per_share: cash, share_ratio: ratio, price_factor: factor8(factor), shares_held: got?.held ?? 0, received: got?.cash ?? 0,
      shares_added: got?.added ?? 0, paid_on: date,
    }
  })

  const returns = closed.map((trade) => trade.return)
  const wins = returns.filter((value) => value > 0)
  const losses = returns.filter((value) => value <= 0)
  const sorted = [...closed].sort((a, b) => b.pnl - a.pnl)
  const { final } = method
  const without = (count: number) => (closed.length > count ? ratio6((final - sum(sorted.slice(0, count).map((trade) => trade.pnl))) / capital - 1) : null)
  const edges = Array.from({ length: 11 }, (_, at) => ratio6(-0.15 + at * 0.05))
  const bins = edges.map((from) => ({ from, to: ratio6(from + 0.05), count: returns.filter((value) => value >= from && value < from + 0.05).length }))
    .filter((bin) => bin.count > 0)

  const yearOf = (day: string) => Number(day.slice(0, 4))
  const yearly = [...new Set(lined.slice(1).map(yearOf))].map((year) => {
    const at = lined.map((day, place) => (yearOf(day) === year && place > 0 ? place : -1)).filter((place) => place >= 0)
    const [from, to] = [at[0] - 1, at[at.length - 1]]
    const gain = (line: number[]) => ratio6(line[to] / line[from] - 1)
    return {
      year, partial: lined[from].slice(5) < '12-15' || lined[to].slice(5) < '12-25', strategy: gain(method.equity), hold: gain(holder.equity), index: gain(known),
      max_drawdown: Math.min(...falls(method.equity.slice(from, to + 1))), trades: closed.filter((trade) => yearOf(trade.sell_date ?? '') === year).length,
    }
  })

  const drawdowns = deepest(lined, method.equity)
  const weekly = lined.map((_, at) => at).filter((at) => at >= 252 && (at - 252) % 5 === 0)
  const rolling = weekly.length ? {
    dates: weekly.map((at) => lined[at]), strategy: weekly.map((at) => ratio6(method.equity[at] / method.equity[at - 252] - 1)),
    hold: weekly.map((at) => ratio6(holder.equity[at] / holder.equity[at - 252] - 1)),
    sharpe: weekly.map((at) => row('', lined.slice(at - 252, at + 1), method.equity.slice(at - 252, at + 1), {}).sharpe),
  } : null

  const total = sum([commission, stamp, other, tax, slippage])
  const gross = final - capital + total
  const bySlippage = model === 'none' ? null : (model === 'size' ? [0, 0.5, 1, 2] : [0, 1, 2, 3]).map((times) => {
    return { times, total_return: ratio6(account(data, capital, { model, times }).final / capital - 1) }
  })
  const goal = core.hold!.total_return ?? 0
  const costs: Costs = {
    commission: cents(commission), stamp_duty: cents(stamp), other_fees: cents(other), dividend_tax: cents(tax), slippage: cents(slippage), total,
    dividends: cents(dividends), interest: 0, share_of_gross: gross > 0 ? ratio6(total / gross) : null, by_slippage: bySlippage, break_even_slippage: null,
    ...partsOf({ commission, stamp_duty: stamp, other_fees: other, dividend_tax: tax, ...(model === 'size' ? { spread: method.costs.spread, impact: method.costs.impact } : { slippage }) }),
    ...(model === 'size' && {
      break_even_text: sizeText(capital, bySlippage![0].total_return, core.strategy.total_return!, goal, method.costs),
      notes: method.largest > 0.01 ? [`最大的一笔占平时一天成交额的 ${(method.largest * 100).toFixed(1)}%。超过 1% 的单子，真实成交可能差得多，最好分几天买卖。`] : [],
    }),
  }
  const settings: Setting[] = [
    { key: 'fast', label: '快线', value: fast, text: `${fast} 日`, default: fast === 10, group: 'strategy' },
    { key: 'slow', label: '慢线', value: slow, text: `${slow} 日`, default: slow === 30, group: 'strategy' },
    { key: 'period', label: '区间', value: `${years}y`, text: `${lined[1]} 至 ${lined[days]}`, default: years === 3, group: 'period' },
    { key: 'warmup', label: '预热', value: WARMUP, text: `${WARMUP} 个交易日`, default: true, group: 'period' },
    { key: 'capital', label: '本金', value: capital, text: MONEY(capital), default: capital === 100_000, group: 'account' },
    { key: 'cash_rate', label: '闲置现金利息', value: 0, text: '不计息', default: true, group: 'account' },
    { key: 'commission_buy', label: '买入佣金', value: 0.00025, text: '0.025%，每笔最低 ¥5', default: true, group: 'cost' },
    { key: 'commission_sell', label: '卖出佣金', value: 0.00025, text: '0.025%，每笔最低 ¥5', default: true, group: 'cost' },
    model === 'fixed' ? { key: 'slippage_pct', label: '滑点', value: SLIPPAGE, text: '每边 0.05%', default: true, group: 'cost' }
      : { key: 'cost_model', label: '买卖的代价', value: model, text: model === 'size' ? `按单子大小估（往高里估的）${costTimes === 1 ? '' : costTimes === 2 ? '，两倍' : costTimes === 0.5 ? '，一半' : `，${costTimes} 倍`}` : '不计', default: model === 'size' && costTimes === 1, group: 'cost' },
    { key: 'dividend_tax', label: '股息税', value: 'rule', text: '按持有时间', default: true, group: 'cost' },
    { key: 'adjust', label: '价格', value: 'real', text: '真实价格', default: true, group: 'price' },
  ]
  const fills = method.trades.reduce((count, trade) => count + trade.fills, 0)
  const trust = trustOf(core, { days, events: events.length, fills, blocked: method.unfilled.length, tries: 6 })
  return {
    schema: 3, era: 'current', price_mode: 'real', currency: 'CNY', run_id: runId, created_at: '2026-12-26T00:04:49+08:00',
    facts: {
      ticker: 'SHA:600519', name: '贵州茅台', currency: 'CNY', market: 'CN', market_label: 'A股', capital, final_value: final,
      total_return: core.strategy.total_return, first_date: lined[1], last_date: lined[days], strategy: { kind: 'strategy', id: 'sma_cross', name: '双均线', params: { fast, slow } },
      period: { preset: `${years}y`, first_date: lined[1], last_date: lined[days] },
    },
    headline_zh: '', caveats: [], metrics: {}, round_trips: [], fills: [], unfilled: method.unfilled,
    manifest: { engine_version: model === 'fixed' ? '3.0.0' : '3.1.0', spec: { ticker: 'SHA:600519', strategy: { kind: 'strategy', id: 'sma_cross', params: { fast, slow } }, period: { preset: `${years}y` }, capital, ...(model !== 'fixed' && { cost_model: model, cost_times: costTimes }) } },
    settings, trust, core, series, events, trades: method.trades,
    trade_stats: {
      average: returns.length ? ratio6(mean(returns)) : null, median: returns.length ? ratio6(median(returns)) : null,
      average_win: wins.length ? ratio6(mean(wins)) : null, average_loss: losses.length ? ratio6(mean(losses)) : null,
      payoff: wins.length && losses.length ? ratio6(mean(wins) / Math.abs(mean(losses))) : null,
      profit_factor: losses.length ? ratio6(sum(won.map(({ pnl }) => pnl)) / Math.abs(sum(closed.filter(({ pnl }) => pnl <= 0).map(({ pnl }) => pnl)))) : null,
      average_days: closed.length ? ratio6(mean(closed.map((trade) => trade.days))) : null, without_best_1: without(1), without_best_3: without(3), bins,
    },
    yearly, drawdowns, rolling, costs,
    robust: { random_entry: closed.length >= 10 ? { draws: 1000, percentile: 0.713, median_return: 0.0412 } : null, psr: 0.842, dsr: 0.516, tries: 6, min_years: 9.4, missing: {} },
    logs: method.logs, logs_dropped: 0, conditions: [], source: null, file_id: null, source_sha256: null,
  }
}

/** The five deepest falls that do not overlap: from the high before to the low, and the day the high was reached again. */
function deepest(dates: string[], line: number[]): RunResult3['drawdowns'] {
  const out: RunResult3['drawdowns'] = []
  let [peak, low] = [0, 0]
  const close = (at: number | null) => {
    if (low > peak) {
      out.push({
        peak: dates[peak], trough: dates[low], recovered: at === null ? null : dates[at], depth: ratio6(line[low] / line[peak] - 1),
        days_down: low - peak, days_back: at === null ? null : at - low,
      })
    }
  }
  line.forEach((value, at) => {
    if (value >= line[peak]) {
      close(at)
      peak = at
      low = at
    } else if (value < line[low]) low = at
  })
  close(null)
  return out.sort((a, b) => a.depth - b.depth).slice(0, 5)
}

/** The answer of GET /runs/{id}?view=page for a finished run. */
export function snapshotOf(result: RunResult3, changes: Partial<RunSnapshot3> = {}): RunSnapshot3 {
  return {
    run_id: result.run_id, kind: 'run', status: 'completed', stage: 'done', stage_label: '完成', stage_detail: null, progress: null, stages: [],
    created_at: '2026-12-26T00:04:49+08:00', finished_at: '2026-12-26T00:04:50+08:00', saved_to_history: true,
    reflection: { status: 'none', result: null, message: null }, error: null, problem: null, logs: [], checks: null, result, ...changes,
  }
}

/** The same run while the later checks are still being made. */
export function stillChecking(result: RunResult3, done: number, total: number): RunResult3 {
  const fills = result.trades.reduce((count, trade) => count + trade.fills, 0)
  const days = result.series.dates.length - result.series.window
  return {
    ...result, trust: trustOf(result.core, { days, events: result.events.length, fills, blocked: result.unfilled.length, tries: 6 }, [done, total]),
    costs: { ...result.costs, by_slippage: null, break_even_slippage: null }, robust: null,
  }
}

/** A run that never bought: the conditions say why. */
export function withoutTrades(result: RunResult3): RunResult3 {
  const { series, core } = result
  const flat = series.equity.map((value) => (value === null ? null : series.capital))
  const zero = series.equity.map((value) => (value === null ? null : 0))
  const none = '一次都没有买入'
  const strategy: CoreRow = {
    ...EMPTY_ROW, label: core.strategy.label, closed_trades: 0, exposure: 0, fees: 0, slippage: 0, costs: 0, dividends: 0, final_value: series.capital,
    missing: { total_return: none, annualized_return: none, max_drawdown: none, volatility: none, sharpe: none, win_rate: none },
  }
  const next: RunResult3 = {
    ...result, series: { ...series, equity: flat, drawdown: zero, position: zero, end_note: null }, trades: [], unfilled: [], drawdowns: [], rolling: null, robust: null,
    core: { ...core, strategy, same_exposure: null },
    events: result.events.map((event) => ({ ...event, shares_held: 0, received: 0, shares_added: 0 })),
    costs: { ...result.costs, commission: 0, stamp_duty: 0, other_fees: 0, dividend_tax: 0, slippage: 0, total: 0, dividends: 0, share_of_gross: null, by_slippage: null, parts: [], text: '没有买卖，没有成本。' },
    conditions: [{ label: '收盘价上穿 20 日均线', true_days: 12, days: 726 }, { label: '成交量大于 20 日均量的 1.5 倍', true_days: 0, days: 726 }],
    logs: [],
  }
  return { ...next, trust: trustOf(next.core, { days: series.dates.length - series.window, events: result.events.length, fills: 0, blocked: 0, tries: 1 }) }
}

/** An older record as the service translates it: vendor-adjusted prices, no checks, no lines beyond the daily tables. */
export function legacyRun(result: RunResult3): RunResult3 {
  const { core, series } = result
  const unknown = '旧记录里没有这一项'
  const only = (line: CoreRow): CoreRow => ({
    ...EMPTY_ROW, label: line.label, total_return: line.total_return, max_drawdown: line.max_drawdown,
    missing: Object.fromEntries(['annualized_return', 'volatility', 'sharpe', 'exposure', 'closed_trades', 'win_rate', 'fees', 'costs'].map((key) => [key, unknown])),
  })
  return {
    ...result, era: 'legacy', price_mode: 'qfq', robust: null, rolling: null, events: [],
    core: { strategy: only(core.strategy), hold: core.hold && only(core.hold), same_exposure: null, index: null },
    series: { ...series, factor: series.factor.map(() => 1), same_exposure: null, index: null, indicators: [], end_note: null },
    trust: {
      verdict: 'bad', title: '旧算法，收益不可靠', text: '当时用的是数据商调整过的价格。请重新运行。',
      checks: result.trust.checks.map((check) => ({ ...check, status: check.id === 'data' ? 'warn' : 'skipped', text: '旧记录，当时没有这项检查。', evidence: [] })),
    },
  }
}
