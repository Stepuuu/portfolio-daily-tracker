// What the pages 测策略 and 一次结果 work out from the answers of the service: the lines of the chart read at the ends of months, trades in
// the order asked for, what changed since the run before, the settings by group, source code in coloured pieces, and which lines a
// method draws before it has run. No figure of the result is made here: totals, rates and statistics are the service's.
// Pure TypeScript (no `@/` imports, no JSX) so node tests can load it.
import { fmtMoney, fmtNumber, fmtPct } from '../../lib/format.ts'
import { t, tc } from '../../lib/i18n.ts'
import { decSub } from '../ledger/decimal.ts'
import type { CoreRow, CostModel, IndicatorId, LibraryItem, LogLine, RuleNode, RuleSpec, RunResult3, Series, Setting, SpanKey, Trade } from './contract.ts'
import type { Unfilled } from './types.ts'
import { inKind } from './bars3.ts'
import { EMPTY_FORM3, defaultMethod3, methodOf, oneName, paramText, prefill3, withNumber, type Form3, type Period3, type Prefill3 } from './form3.ts'
import type { EntryLink } from './model.ts'
import { decimalText, sourceText } from './result.ts'

// -------------------------------------------------------------------------------------------------
// What a result is compared with, and what has to be known to read it

/** What a strategy is measured against: holding; where that account could not buy what its capital pays, the stock by itself. */
export const comparedWith = ({ hold, stock }: RunResult3['core']): CoreRow | null => (hold && hold.usable !== false ? hold : stock ?? hold)

/** Whether that is the price by itself: the account that holds could not be filled. */
const byPrice = (core: RunResult3['core']): boolean => core.hold?.usable === false && Boolean(core.stock)

/** Its name in the text of the page and in tables. One name for one figure: 价格（含分红） is the price with its dividends; without them, or when nobody
 *  knows them, the row of the service is called 价格（不含分红） and so is everything here. */
export const comparedName = (core: RunResult3['core']): string => (byPrice(core) ? core.stock!.label : t('一直持有'))

/** Day by day, scaled to the capital and in cents: the account that always holds, or the price with its dividends, as the service counts core.stock. */
export function comparedValues({ core, series }: Pick<RunResult3, 'core' | 'series'>): Series['hold'] {
  if (!byPrice(core)) return series.hold
  const begin = Math.max(0, series.window - 1)
  let last: number | null = null
  const worth = series.dates.map((_, at) => {
    const close = series.close[at]
    if (close !== null) last = close * series.factor[at]
    return last
  })
  const first = worth.slice(begin).find((value) => value !== null)
  return worth.map((value, at) => (at < begin || !first ? null : Math.round(100 * series.capital * ((value ?? first) / first)) / 100)) // exact-ok: an amount of money, in cents
}

/** What the lines of the chart are called, in its panes and in its table. */
export const comparedLabels = (core: RunResult3['core']): { hold?: string; held?: string; fall?: string; money?: string; price?: string; index?: string } => ({
  hold: comparedWith(core)?.label, price: core.stock?.label, index: core.index?.label,
  ...(byPrice(core) && { held: core.stock!.label, fall: t('价格的回撤'), money: t('同样本金按{price}', { price: core.stock!.label }) }),
})

/** The lines of the chart, beside the row the figures are compared with. The same object while nothing has to be put in its place. */
export function comparedSeries({ core, series }: Pick<RunResult3, 'core' | 'series'>): Series {
  const hold = comparedValues({ core, series })
  if (hold === series.hold || !hold) return series
  let top = 0
  return { ...series, hold, hold_drawdown: hold.map((value) => { if (value === null) return null; top = Math.max(top, value); return value / top - 1 }) }
}

/** The check 笔数 says this one already. */
const CHECKED = ['few_trades']

/** Sentences that belong beside the figures: why holding could not be filled, and what the service warns of. The rest is in 假设与数据. */
export function notesOf({ core, caveats }: Pick<RunResult3, 'core' | 'caveats'>): string[] {
  const why = core.hold?.usable === false ? core.hold.note : null
  return [...(why ? [why] : []), ...(caveats ?? []).filter(({ code, level }) => level === 'warning' && !CHECKED.includes(code)).map(({ text }) => text)]
}

/** What the account got beside its trades: money that companies paid, and what other companies' shares (a spin-off) were booked at. The service
 *  has one sum for both, but nobody thinks of a fifth of the price as a dividend. */
export function received({ costs, events }: Pick<RunResult3, 'costs' | 'events'>): { dividends: number; shares: number } {
  const cents = (value: number) => Math.round(100 * value) / 100 // exact-ok: a sum of amounts that are whole cents
  const shares = cents((events ?? []).filter(inKind).reduce((sum, event) => sum + event.received, 0))
  return { dividends: Math.max(0, cents(costs.dividends - shares)), shares } // exact-ok: the rest of the same sum
}

/**
 * The numbers of a method for a title. One, or two of the same kind, stand as everybody writes them (双均线 10/30, 8%/20%); more of them are named,
 * because "8/20/10" says of none what it is, and only those that somebody changed: a title has no room for four. A rule goes by its name alone: its
 * numbers are the rule.
 */
export function titleNumbers(settings: (Pick<Setting, 'group' | 'label' | 'value' | 'text'> & { key?: string; default?: boolean })[]): string {
  const own = settings.filter(({ group, value, key }) => group === 'strategy' && !key?.startsWith('/') && (typeof value === 'number' || (typeof value === 'string' && value !== '')))
  const percent = ({ text }: { text: string }) => text.endsWith('%')
  const bare = (item: (typeof own)[number]) => (percent(item) ? item.text : String(item.value))
  if (own.length <= 1) return own.map(bare).join('')
  if (own.length === 2 && own.every(({ value }) => typeof value === 'number') && percent(own[0]) === percent(own[1])) return own.map(bare).join('/')
  return (own.length > 2 ? own.filter((item) => !item.default) : own).slice(0, 3).map(({ label, text }) => withNumber(label, text)).join(t('，'))
}

// -------------------------------------------------------------------------------------------------
// Months

export type MonthLine = 'strategy' | 'hold' | 'ahead'

export interface MonthCell3 {
  month: number
  /** null: the line has no value there. */
  value: number | null
  /** Its first and last day in the run. */
  from: string
  to: string
  /** The run begins or ends inside it. */
  partial: boolean
}

export interface YearCells { year: number; months: MonthCell3[] }

const weekdayAfter = (day: string): string => {
  const date = new Date(Date.parse(`${day}T00:00:00Z`))
  do date.setUTCDate(date.getUTCDate() + 1)
  while (date.getUTCDay() % 6 === 0)
  return date.toISOString().slice(0, 7)
}

/**
 * What a line did month by month, newest year first: its last value of a month against that of the month before, the first month
 * against the capital. `ahead` is the strategy less what it is compared with (`hold`), in points.
 */
export function monthsOf(series: Pick<Series, 'dates' | 'window' | 'capital' | 'equity' | 'hold'>, line: MonthLine): YearCells[] {
  const { dates, window, capital, equity, hold } = series
  const first = Math.max(0, window)
  if (first >= dates.length) return []
  const base = first - 1
  const change = (values: (number | null)[], from: number, to: number): number | null => {
    const start = from < 0 || from <= base ? capital : values[from]
    const end = values[to]
    return start === null || end === null || end === undefined || !start ? null : end / start - 1
  }
  const years = new Map<number, MonthCell3[]>()
  let from = base
  for (let at = first; at < dates.length; at += 1) {
    const month = dates[at].slice(0, 7)
    if (at + 1 < dates.length && dates[at + 1].slice(0, 7) === month) continue
    const [own, held] = [change(equity, from, at), change(hold, from, at)]
    const value = line === 'strategy' ? own : line === 'hold' ? held : own === null || held === null ? null : own - held
    const starts = from === base && (base < 0 || dates[base].slice(0, 7) === month)
    const ends = at === dates.length - 1 && weekdayAfter(dates[at]) === month
    const [year, number] = month.split('-').map((part) => parseInt(part, 10))
    years.set(year, [...years.get(year) ?? [], { month: number, value, from: dates[from + 1], to: dates[at], partial: starts || ends }])
    from = at
  }
  return [...years].map(([year, months]) => ({ year, months })).reverse()
}

/** One share less another, in the digits both have. */
export const less = (a: number | null | undefined, b: number | null | undefined): number | null => {
  const text = decSub(decimalText(a), decimalText(b))
  return text === null ? null : Number(text) // exact-ok: an exact difference, to be shown
}

// -------------------------------------------------------------------------------------------------
// Trades

export type TradeKey = 'no' | 'buy_date' | 'sell_date' | 'days' | 'return' | 'pnl' | 'mae' | 'mfe' | 'dividends' | 'fees' | 'slippage' | 'exit_reason_zh'
export interface Order { key: TradeKey; down: boolean }

/** Sorted by one column; a trade without a value there comes last either way, equal ones by their number. */
export function sortTrades(trades: Trade[], { key, down }: Order): Trade[] {
  const side = down ? -1 : 1
  return [...trades].sort((a, b) => {
    const [x, y] = [a[key], b[key]]
    if (x === y) return side * (a.no - b.no)
    if (x === null) return 1
    if (y === null) return -1
    return side * (typeof x === 'string' ? x.localeCompare(String(y)) : x - (y as number))
  })
}

/** A click on a column: the other way round, or, on another column, its telling end first (the newest, the largest). */
export const nextOrder = (order: Order, key: TradeKey): Order => (order.key === key ? { key, down: !order.down } : { key, down: key !== 'exit_reason_zh' && key !== 'mae' })

export type Bin = RunResult3['trade_stats']['bins'][number]

/** The closed trades of one column of the histogram; the last column has its upper edge too. */
export function tradesIn(trades: Trade[], bins: Bin[], at: number): Trade[] {
  const bin = bins[at]
  if (!bin) return []
  return trades.filter((trade) => !trade.open && trade.return >= bin.from && (trade.return < bin.to || (at === bins.length - 1 && trade.return === bin.to)))
}

/** The orders that were not filled, newest first. */
export const unfilledRows = (unfilled: Unfilled[]): Unfilled[] =>
  [...unfilled].sort((a, b) => (b.date ?? b.signal_date ?? '').localeCompare(a.date ?? a.signal_date ?? ''))

// -------------------------------------------------------------------------------------------------
// 买卖的代价

/** What the trades of a run cost beside the fees, and how many times of it. */
export const costModelOf = ({ settings, manifest }: Pick<RunResult3, 'settings' | 'manifest'>): { model: CostModel; times: number } => {
  const said = <T,>(key: string): T | null => manifest?.spec?.[key] ?? settings.find((item) => item.key === key)?.value ?? null
  return { model: said<CostModel>('cost_model') ?? 'fixed', times: said<number>('cost_times') ?? 1 }
}

const AMOUNT: Record<string, (amount: string) => string> = {
  CNY: (amount) => t('{amount} 元', { amount }), HKD: (amount) => t('{amount} 港元', { amount }), USD: (amount) => t('{amount} 美元', { amount }),
}

/** 点差 50.00 元 + 冲击 63.20 元 = 113.20 元（0.11%）: the two estimates of one fill, or of all of a trade, and their share of the money that changed hands. */
export function costSentence(spread: number, impact: number, traded: number, currency: string): string {
  const money = (value: number) => AMOUNT[currency]?.(fmtNumber(value, { digits: 2, exact: true })) ?? fmtMoney(value, currency, { digits: 2, exact: true })
  const sum = Math.round(100 * (spread + impact)) / 100 // exact-ok: a sum of two amounts that are whole cents
  const share = traded > 0 ? fmtPct(sum / traded, { ratio: true, digits: 2 }) : '—' // exact-ok: a share read at a glance
  return t('点差 {spread} + 冲击 {impact} = {sum}（{share}）', { spread: money(spread), impact: money(impact), sum: money(sum), share })
}

/** The same for a trade of the table; null where nothing of the kind was booked. What is only valued at the end pays neither. */
export function tradeCost(trade: Trade, currency: string): string | null {
  const { spread_cost: spread, impact_cost: impact, open, buy_price, buy_quantity, sell_price, sell_quantity } = trade
  if (spread === undefined || impact === undefined) return null
  return costSentence(spread, impact, buy_price * buy_quantity + (open ? 0 : sell_price * sell_quantity), currency)
}

/**
 * The settings with 买卖的代价 in one line, whatever the run was made with: a run from before the models, or a script's, has only its slippage and
 * reads 固定比例，每边 0.05%. `paid`: what that slippage came to. What a new form sends by itself is nobody's choice, though the request names it.
 */
export function costInOneLine(run: Pick<RunResult3, 'settings' | 'manifest'>, paid: string | null = null): Setting[] {
  const { settings } = run
  const [model, slip] = ['cost_model', 'slippage_pct'].map((key) => settings.find((item) => item.key === key))
  if (model && model.value !== 'fixed') {
    const usual = model.value === EMPTY_FORM3.costModel && String(costModelOf(run).times) === EMPTY_FORM3.costTimes
    return settings.filter((item) => item !== slip).map((item) => (item === model ? { ...item, default: item.default || usual } : item))
  }
  if (!slip) return settings
  const line: Setting = { ...slip, key: 'cost_model', value: 'fixed', label: t('买卖的代价'), text: t('固定比例，{rate}', { rate: paid || slip.text }) }
  return settings.filter((item) => item !== model).map((item) => (item === slip ? line : item))
}

// -------------------------------------------------------------------------------------------------
// Settings

export const GROUPS3: { id: Setting['group']; title: string }[] = [
  { id: 'strategy', title: tc('group', '方法') }, { id: 'period', title: tc('group', '时间') }, { id: 'account', title: tc('group', '账户') },
  { id: 'price', title: tc('group', '价格') }, { id: 'cost', title: tc('group', '费用') },
]

export const settingGroups = (settings: Setting[]): { id: Setting['group']; title: string; items: Setting[] }[] =>
  GROUPS3.map((group) => ({ ...group, items: settings.filter((item) => item.group === group.id) })).filter(({ items }) => items.length > 0)

export interface Change { label: string; from: string; to: string }

/** The settings that differ from the run before, in their order, with the stock and the method where those changed. */
export function changesSince(now: RunResult3, before: RunResult3): Change[] {
  const out: Change[] = []
  const stock = ({ facts }: RunResult3) => facts.name ?? facts.ticker
  if (now.facts.ticker !== before.facts.ticker) out.push({ label: t('股票'), from: stock(before), to: stock(now) })
  const method = ({ facts }: RunResult3) => facts.strategy?.name ?? ''
  const same = method(now) === method(before)
  if (!same) out.push({ label: t('方法'), from: method(before), to: method(now) })
  else if (now.source_sha256 !== before.source_sha256) out.push({ label: tc('view', '代码'), from: t('旧版本'), to: t('新版本') })
  const old = new Map(costInOneLine(before).map((item) => [item.key, item]))
  for (const { key, label, text, group, default: usual } of costInOneLine(now)) {
    if (!same && group === 'strategy') continue
    const was = old.get(key)
    // What nobody chose either time follows from the rest: it is not what was changed. Only the costs of a new run are others than they once were.
    if (was && was.text !== text && (key === 'cost_model' || !(was.default && usual))) out.push({ label, from: was.text, to: text })
  }
  return out
}

/** Days of a period, for the stored bars asked for: the chart before a run shows what the run will use. */
export function periodStart(form: Pick<Form3, 'period' | 'start' | 'end'>, today: string): { start?: string; end?: string } {
  if (form.period === 'custom') return { start: form.start || undefined, end: form.end || undefined }
  const years = parseInt(form.period, 10)
  const [year, month, day] = today.split('-')
  return { start: `${parseInt(year, 10) - years}-${month}-${month === '02' && day === '29' ? '28' : day}` }
}

/** The span of GET /data/stats that belongs to a period of the bar; null when it has none of its own. */
export const spanOf = (period: Period3): SpanKey | null => (period === 'custom' ? null : period)

// -------------------------------------------------------------------------------------------------
// Before a run: the method's lines on the stored bars

/**
 * The `lines` of GET /data/series for a method, from its own parameters: what it looks at can be seen before it has run, and moves when a
 * number is changed. '' for a method whose lines are not known here (own code draws its lines in the result).
 */
export function linesFor(item: LibraryItem | null, params: Record<string, string>): string {
  if (!item) return ''
  const value = (key: string): string | null => {
    const param = item.params.find((entry) => entry.key === key)
    const text = param ? paramText(param, params) : ''
    return /^\d+$/.test(text) && text !== '0' ? text : null
  }
  const line = (id: string, ...keys: string[]): string[] => {
    const numbers = keys.map(value)
    return numbers.every((number) => number !== null) ? [[id, ...numbers].join(':')] : []
  }
  if (item.id === 'ma_trend') return line('sma', 'period').join()
  if (item.id === 'rsi_rebound') return 'rsi:14'
  if (/sma_cross|dual_ma/i.test(item.id)) return ['fast', 'fast_period', 'short_period', 'slow', 'slow_period', 'long_period'].flatMap((key) => line('sma', key)).join()
  return ''
}

/** The pane each indicator is drawn in, as the service groups their lines (strategies/indicators.py); those over the price have none. */
const PANE_OF: Partial<Record<IndicatorId, string>> = {
  rsi: 'rsi', macd_dif: 'macd', macd_dea: 'macd', macd_hist: 'macd', atr: 'atr', kdj_k: 'kdj', kdj_d: 'kdj', change_pct: 'change', volatility: 'volatility',
  volume: 'volume', volume_sma: 'volume', amount: 'amount',
}
/** In money or shares: on adjusted prices the rule compares other numbers than the traded ones of the chart. */
const AS_TRADED = new Set(['macd', 'atr', 'volume'])

/** The numbers a rule compares the indicators of a pane with: 30 and 70 for the RSI. */
export function ruleLevels(rule: Pick<RuleSpec, 'entry' | 'exits'>, real = true): { group: string; value: number }[] {
  const found = (node: RuleNode | RuleSpec['entry']): { group: string; value: number }[] => {
    if ('all' in node) return node.all.flatMap(found)
    if ('any' in node) return node.any.flatMap(found)
    if (node.rule !== 'compare' || typeof node.right !== 'number') return []
    const group = PANE_OF[node.left?.indicator]
    const value = node.right / (node.left?.times || 1)
    return group && (real || value === 0 || !AS_TRADED.has(group)) ? [{ group, value }] : []
  }
  return [rule.entry, ...(rule.exits ?? [])].flatMap(found)
}

/** Those of a run, from the rule it was made with; none for own code, whose rule nobody can read. */
export const levelsOf = ({ source, price_mode }: Pick<RunResult3, 'source' | 'price_mode'>): { group: string; value: number }[] =>
  (source?.kind === 'rule' ? ruleLevels(source.rule, price_mode === 'real') : [])

/** Those of a ready-made method before it has run, from its numbers as they stand in the bar: they move with them. */
export function levelsFor(item: LibraryItem | null, params: Record<string, string>): { group: string; value: number }[] {
  if (item?.id !== 'rsi_rebound') return []
  return ['buy_below', 'sell_above'].flatMap((key) => {
    const param = item.params.find((entry) => entry.key === key)
    const text = param ? paramText(param, params).trim() : ''
    return /^\d+(\.\d+)?$/.test(text) ? [{ group: 'rsi', value: parseFloat(text) }] : [] // exact-ok: a place on the axis, as typed
  })
}

// -------------------------------------------------------------------------------------------------
// Code

export type CodePart = { text: string; kind: 'plain' | 'word' | 'text' | 'note' | 'number' }

const PYTHON = new RegExp([
  '(?<note>#.*)',
  '(?<text>[rbfuRBFU]{0,2}(?:"""|\'\'\'|"(?:[^"\\\\]|\\\\.)*"?|\'(?:[^\'\\\\]|\\\\.)*\'?))',
  '(?<word>\\b(?:False|None|True|and|as|assert|async|await|break|class|continue|def|del|elif|else|except|finally|for|from|global|if|import|in|is|lambda|nonlocal|not|or|pass|raise|return|try|while|with|yield|self)\\b)',
  '(?<number>\\b\\d[\\d_]*(?:\\.\\d+)?(?:[eE][+-]?\\d+)?\\b)',
].join('|'), 'g')

/** The lines of a Python file in pieces to colour. A text over several lines is followed to its end; nothing is lost or changed. */
export function codeLines(code: string): CodePart[][] {
  let within: string | null = null
  return code.replace(/\r\n?/g, '\n').split('\n').map((line) => {
    const parts: CodePart[] = []
    const add = (text: string, kind: CodePart['kind']) => { if (text) parts.push({ text, kind }) }
    let from = 0
    while (from < line.length || within) {
      if (within) {
        const end = line.indexOf(within, from)
        add(line.slice(from, end < 0 ? line.length : end + 3), 'text')
        if (end < 0) return parts
        from = end + 3
        within = null
        continue
      }
      PYTHON.lastIndex = from
      const match = PYTHON.exec(line)
      if (!match) break
      add(line.slice(from, match.index), 'plain')
      const kind = (['note', 'text', 'word', 'number'] as const).find((name) => match.groups![name] !== undefined)!
      add(match[0], kind)
      from = match.index + match[0].length
      const mark = kind === 'text' ? match[0].slice(-3) : ''
      if ((mark === '"""' || mark === "'''") && /^[a-z]{0,2}("""|''')$/i.test(match[0])) within = mark
    }
    add(line.slice(from), 'plain')
    return parts
  })
}

// -------------------------------------------------------------------------------------------------
// Log

/** The lines that hold every word typed, or only the warnings. */
export function logsWith(lines: LogLine[], words: string, warnings: boolean): LogLine[] {
  const wanted = words.trim().toLowerCase().split(/\s+/).filter(Boolean)
  return lines.filter((line) => (!warnings || line.level === 'warn') && wanted.every((word) => `${line.date ?? ''} ${line.text}`.toLowerCase().includes(word)))
}

/** How long the run was, in years. */
export function yearsLong({ dates, window }: Pick<Series, 'dates' | 'window'>): number {
  const [first, last] = [dates[Math.max(0, window - 1)], dates[dates.length - 1]]
  return (Date.parse(last) - Date.parse(first)) / 86_400_000 / 365.25
}

// -------------------------------------------------------------------------------------------------
// Stocks and links

/** Whether two stocks are traded in one market, and so in one currency; Shanghai and Shenzhen are one. */
export const sameMarket = (one: string, other: string): boolean => market(one) === market(other)
const market = (ticker: string) => oneName(ticker).split(':')[0].replace('SHE', 'SHA')

/**
 * The bar after a link: what the link says, and for the rest what was there: a link about a stock only keeps the method and its numbers, the
 * period, and in the same market the capital. A capital in another currency is not carried along.
 */
export function formFromLink(link: EntryLink, library: LibraryItem[], old: Form3): Prefill3 {
  const near = !link.ticker || !old.ticker || sameMarket(link.ticker, old.ticker)
  const last = methodOf(library, old.method)
  const usable = last !== null && last.problem === null
  const filled = prefill3(link, library, {
    ...EMPTY_FORM3, ticker: old.ticker, name: old.name, method: usable ? old.method : defaultMethod3(library), capital: near ? old.capital : '',
    period: old.period === 'custom' ? EMPTY_FORM3.period : old.period,
  })
  if (link.strategy || link.preset || !usable) return filled
  return { ...filled, form: { ...filled.form, params: { ...old.params, ...filled.form.params } } }
}

const PROVIDERS: [RegExp, string][] = [
  [/^tencent/, t('腾讯财经')], [/^sina/, t('新浪财经')], [/^eastmoney/, t('东方财富')], [/^yahoo/, t('雅虎财经')], [/^csindex/, t('中证指数公司')], [/^hkex/, t('港交所')], [/^import/, t('自己导入的 CSV')],
]
/** Who the prices are from, not the name of the address they were read at ("tencent.newfqkline"); a series can be of two ("import+tencent.newfqkline"). */
export function providerText(source: string | null | undefined): string {
  const names = (source ?? '').split('+').map((part) => PROVIDERS.find(([name]) => name.test(part))?.[1] ?? sourceText(part || null))
  return [...new Set(names)].join(t('、'))
}
