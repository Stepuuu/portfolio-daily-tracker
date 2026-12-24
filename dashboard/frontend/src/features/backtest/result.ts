// What the result view says: every figure is the service's or 不可用 with the reason the service gave, in the
// run's own currency; caveats all shown, warnings first; comparisons that may be missing; the assumptions
// and data behind the run. Pure TypeScript so node tests can load it.
//
// Figures the engine works out (returns, amounts, averages, ratios) are shown with a few places and keep their
// full value one tap away (`Shown`, LongValue). What it records about a trade (the fill price, each fee, the
// quantity) keeps every digit.
//
// Colours follow the product rule: a gain is up (red), a loss is down (green), and a drawdown is a loss.
// Status (completed, failed, a caveat's level) is never gain/loss: neutral or warn (amber).
import { decShift, decSub } from '../ledger/decimal.ts'
import { FEE_NAMES, UNITS, worded } from './words.ts'
import { percentChange } from '../market/decimal.ts'
import {
  UNAVAILABLE, fmtAmount, fmtCost, fmtLong, fmtMoney, fmtNumber, fmtPct, fmtPrice, fmtQty, fmtRatio, longLine, toneOf, type Shown,
} from '../../lib/format.ts'
import type {
  CacheDetail, Caveat, Coverage, DownloadAnswer, LegacyInfo, EndMark, EndMarkPosition, Facts, Fill, HistoryRow, MonthlyReturn, RoundTrip, RunResult, RunSnapshot, RunStatus,
  Unfilled,
} from './types.ts'
import type { PriceData, PriceMarker } from './chart.ts'
import { language, t, tc } from '../../lib/i18n.ts'

export type Tone = 'up' | 'down' | 'flat'

const finite = (value: unknown): value is number => typeof value === 'number' && Number.isFinite(value)

// -------------------------------------------------------------------------------------------------
// Figures

// The *Figure forms carry the full value for LongValue, the *Text forms are their text (chart readouts, labels).

/** A ratio as a signed percent: 0.182345 → "+18.23%", the full value kept; null → 不可用. */
export function pctFigure(value: unknown, options: { signed?: boolean } = {}): Shown {
  return finite(value) ? fmtRatio(value, { signed: options.signed ?? true }) : { text: UNAVAILABLE }
}

export function pctText(value: unknown, options: { signed?: boolean } = {}): string {
  return pctFigure(value, options).text
}

/** An amount the engine works out (a profit, an ending value), in the run's currency ("¥", "HK$", "$"). */
export function moneyFigure(value: unknown, currency: string, options: { signed?: boolean } = {}): Shown {
  return finite(value) ? fmtAmount(value, currency, options) : { text: UNAVAILABLE }
}

/** An amount recorded with a trade (a fee): every digit; a longer one is shortened with its full value kept. */
export function recordedMoney(value: unknown, currency: string): Shown {
  return finite(value) ? fmtLong(value, (v) => fmtMoney(v, currency, { exact: true, digits: 2 })) : { text: UNAVAILABLE }
}

/** A ratio such as the Sharpe ratio, two places, the full value kept. */
export function ratioFigure(value: unknown): Shown {
  if (!finite(value)) return { text: UNAVAILABLE }
  const text = fmtNumber(value, { digits: 2 }) // exact-ok: the full value stays in `full`
  const full = fmtNumber(value, { exact: true, digits: 2 })
  return full === text ? { text } : { text, full, label: t('{text}，完整值 {full}', { text, full }) }
}

/** The service's number as plain decimal text (no exponent), for exact arithmetic on it; null when it is none. */
export const decimalText = (value: unknown): string | null =>
  (finite(value) ? fmtNumber(value, { exact: true, digits: 0 }).replace(/,/g, '') : null)

/** `a` − `b` of two of the service's ratios, exactly (points of return, as a ratio); null when one is missing. */
export const ratioGap = (a: unknown, b: unknown): string | null => decSub(decimalText(a), decimalText(b))

/** A difference of two returns as a signed percent. */
export const gapFigure = (gap: string | null): Shown => (gap === null ? { text: UNAVAILABLE } : fmtRatio(gap, { signed: true }))

/** The same difference in percentage points, "+12.34": what names it says 百分点, so it is not read as a return. */
export function pointsFigure(gap: string | null): Shown {
  const { text, full } = gapFigure(gap)
  const bare = (figure: string) => figure.replace(/%$/, '')
  return { text: bare(text), ...(full === undefined ? {} : { full: bare(full) }) }
}

/** An amount without its currency, for a row that names it. */
export function bareMoney(value: unknown): Shown {
  const shown = moneyFigure(value, '')
  return { ...shown, text: shown.text.trim(), ...(shown.full ? { full: shown.full.trim() } : {}) }
}

export function moneyText(value: unknown, currency: string, options: { signed?: boolean } = {}): string {
  return moneyFigure(value, currency, options).text
}

/** Direction of a gain or loss figure; null and zero are flat. */
export function gainTone(value: unknown): Tone {
  return finite(value) ? toneOf(value) : 'flat'
}

/** A drawdown is a loss: down (green) whenever it is not zero, whatever sign the figure has. */
export function drawdownTone(value: unknown): Tone {
  return finite(value) && value !== 0 ? 'down' : 'flat'
}

type MetricKind = 'pct' | 'pct_unsigned' | 'drawdown' | 'money' | 'balance' | 'ratio' | 'count' | 'days' | 'bars'

export interface MetricSpec {
  key: string
  label: string
  kind: MetricKind
  /** Coloured by sign (gains and losses only). */
  tone?: boolean
}

// The order of 更多指标. The service explains each one in metric_notes.
export const METRICS: MetricSpec[] = [
  { key: 'total_return', label: t('总收益'), kind: 'pct', tone: true },
  { key: 'annualized_return', label: t('年化收益'), kind: 'pct', tone: true },
  { key: 'benchmark_return', label: t('一直持有的收益'), kind: 'pct', tone: true },
  { key: 'alpha', label: t('比一直持有多赚'), kind: 'pct', tone: true },
  { key: 'max_drawdown', label: t('最大回撤'), kind: 'drawdown' },
  { key: 'max_drawdown_duration', label: t('最长回撤期'), kind: 'bars' },
  { key: 'volatility', label: t('年化波动率'), kind: 'pct_unsigned' },
  { key: 'downside_deviation', label: t('下行波动'), kind: 'pct_unsigned' },
  { key: 'var_95', label: t('单日风险值（95%）'), kind: 'pct', tone: true },
  { key: 'sharpe_ratio', label: t('夏普比率'), kind: 'ratio' },
  { key: 'sortino_ratio', label: t('索提诺比率'), kind: 'ratio' },
  { key: 'calmar_ratio', label: t('卡玛比率'), kind: 'ratio' },
  { key: 'win_rate', label: t('胜率'), kind: 'pct_unsigned' },
  { key: 'payoff_ratio', label: tc('metric', '盈亏比'), kind: 'ratio' },
  { key: 'profit_factor', label: t('利润因子'), kind: 'ratio' },
  { key: 'avg_profit', label: t('平均每笔盈利'), kind: 'money', tone: true },
  { key: 'avg_loss', label: t('平均每笔亏损'), kind: 'money', tone: true },
  { key: 'max_single_profit', label: t('最大单笔盈利'), kind: 'money', tone: true },
  { key: 'max_single_loss', label: t('最大单笔亏损'), kind: 'money', tone: true },
  { key: 'end_mark_pnl', label: t('期末持仓的浮动盈亏'), kind: 'money', tone: true },
  { key: 'avg_holding_days', label: t('平均持有'), kind: 'days' },
  { key: 'closed_trades', label: t('完成的交易'), kind: 'count' },
  { key: 'total_trades', label: t('交易笔数（含期末仍持有）'), kind: 'count' },
  { key: 'winning_trades', label: t('盈利笔数'), kind: 'count' },
  { key: 'losing_trades', label: t('亏损笔数'), kind: 'count' },
  { key: 'breakeven_trades', label: t('持平笔数'), kind: 'count' },
  { key: 'final_value', label: t('期末资产'), kind: 'balance' },
]

export interface MetricView {
  key: string
  label: string
  /** null: 不可用 (see `reason`). */
  value: Shown | null
  tone: Tone
  reason: string | null
  note: string | null
}

function metricValue(kind: MetricKind, value: number, currency: string): Shown {
  switch (kind) {
    case 'pct':
    case 'drawdown':
      return pctFigure(value)
    case 'pct_unsigned':
      return pctFigure(value, { signed: false })
    case 'money':
      return moneyFigure(value, currency, { signed: true })
    case 'balance':
      return moneyFigure(value, currency)
    case 'ratio':
      return ratioFigure(value)
    case 'days': {
      const shown = ratioFigure(value)
      return longLine((pick) => t('{days} 天', { days: pick(shown).replace(/\.0+$/, '') }))
    }
    case 'bars':
      return { text: t('{days} 个交易日', { days: fmtQty(value) }) }
    case 'count':
      return { text: t('{trades} 笔', { trades: fmtQty(value) }) }
  }
}

/** One metric as shown; a missing or non-numeric value is 不可用 with the service's reason. */
export function metricView(result: Pick<RunResult, 'metrics' | 'metric_notes' | 'facts'>, spec: MetricSpec): MetricView {
  const raw = result.metrics?.[spec.key]
  const reasons = (result.metrics?.undefined ?? {}) as Record<string, string>
  const currency = result.facts?.currency ?? 'CNY'
  const ok = finite(raw)
  return {
    key: spec.key,
    label: spec.label,
    value: ok ? metricValue(spec.kind, raw, currency) : null,
    tone: !ok ? 'flat' : spec.kind === 'drawdown' ? drawdownTone(raw) : spec.tone ? gainTone(raw) : 'flat',
    reason: ok ? null : reasons[spec.key] ?? (raw === undefined ? t('这次结果没有这个指标') : t('这个指标没有定义')),
    note: result.metric_notes?.[spec.key] ?? null,
  }
}

/** 更多指标: the known metrics in order, then any other numeric metric under its own key. */
export function allMetrics(result: Pick<RunResult, 'metrics' | 'metric_notes' | 'facts'>): MetricView[] {
  const known = new Set(METRICS.map((spec) => spec.key))
  const extra = Object.keys(result.metrics ?? {})
    .filter((key) => key !== 'undefined' && !known.has(key) && (finite(result.metrics[key]) || result.metrics[key] === null))
    .map((key): MetricSpec => ({ key, label: key, kind: 'ratio' }))
  return [...METRICS, ...extra]
    .filter((spec) => spec.key in (result.metrics ?? {}))
    .map((spec) => metricView(result, spec))
}

export interface KeyFigure {
  key: string
  label: string
  value: Shown | null
  tone: Tone
  reason: string | null
  /** One quiet line under the figure. */
  note?: string
}

/** What holding the same stock earned, from the facts or the comparison's own part; null when it is unknown. */
export function sameStockReturn(result: Partial<Pick<RunResult, 'facts' | 'benchmark'>>): number | null {
  const value = finite(result.facts?.same_stock_return) ? result.facts!.same_stock_return : result.benchmark?.same_stock?.total_return
  return finite(value) ? value : null
}

/**
 * The strip a result opens with: did it earn more than holding the stock, how far it fell on the way, and on how
 * many trades that rests. Every value is the service's figure or 不可用; 差距 is one subtraction of two of them.
 */
export function keyFigures(result: Pick<RunResult, 'facts' | 'metrics'> & Partial<Pick<RunResult, 'benchmark'>>): KeyFigure[] {
  const facts = result.facts
  const reasons = (result.metrics?.undefined ?? {}) as Record<string, string>
  const currency = facts.currency
  const figure = (key: string, label: string, value: unknown, show: (v: number) => Shown, tone: Tone, reason?: string | null): KeyFigure => ({
    key, label, value: finite(value) ? show(value) : null, tone: finite(value) ? tone : 'flat',
    reason: finite(value) ? null : reason ?? reasons[key] ?? t('没有这个数字'),
  })
  const same = sameStockReturn(result)
  const sameReason = facts.same_stock_reason || result.benchmark?.same_stock?.reason || t('服务没有给出原因')
  const gap = finite(facts.total_return) && same !== null ? ratioGap(facts.total_return, same) : null
  const total = figure('total_return', t('总收益'), facts.total_return, (v) => pctFigure(v), gainTone(facts.total_return))
  total.note = [
    finite(facts.annualized_return) ? t('年化 {value}', { value: pctText(facts.annualized_return) }) : null,
    finite(facts.final_value) ? t('期末资产 {value}', { value: moneyText(facts.final_value, currency) }) : null,
  ].filter(Boolean).join(' · ') || undefined
  const drawdown = figure('max_drawdown', t('最大回撤'), facts.max_drawdown, (v) => pctFigure(v), drawdownTone(facts.max_drawdown))
  if (facts.max_drawdown_peak && facts.max_drawdown_trough) drawdown.note = `${facts.max_drawdown_peak} → ${facts.max_drawdown_trough}`
  const trades = figure('closed_trades', t('完成交易'), facts.closed_trades, (v) => ({ text: t('{trades} 笔', { trades: fmtQty(v) }) }), 'flat')
  if (finite(facts.closed_trades) && finite(facts.winning_trades)) trades.note = t('盈利 {trades} 笔', { trades: fmtQty(facts.winning_trades) })
  return [
    total,
    { ...figure('same_stock_return', t('一直持有'), same, (v) => pctFigure(v), gainTone(same), sameReason), note: same === null ? undefined : t('同一只，同样本金和费用') },
    {
      key: 'gap', label: t('差距'), value: gap === null ? null : pointsFigure(gap), tone: gap === null ? 'flat' : toneOf(gap),
      reason: gap === null ? t('缺少可以比较的收益') : null, note: gap === null ? undefined : t('百分点，总收益减去一直持有'),
    },
    drawdown,
    trades,
    { ...figure('fees_total', tc('total', '费用'), facts.fees_total, (v) => moneyFigure(v, currency), 'flat', t('没有费用记录')), note: finite(facts.fees_total) ? t('佣金、税费，不含滑点') : undefined },
  ]
}

// -------------------------------------------------------------------------------------------------
// Comparisons

export interface Comparison {
  key: 'strategy' | 'same_stock' | 'index'
  label: string
  value: Shown | null
  tone: Tone
  /** Why there is no value (shown with 不可用). */
  reason: string | null
}

/** 这个方法 vs 一直持有 (same stock, same costs) vs the index; each may be 不可用 with the service's reason. */
export function comparisons(result: Pick<RunResult, 'facts' | 'benchmark' | 'metrics'>): Comparison[] {
  const facts = result.facts
  const same = sameStockReturn(result)
  const index = finite(facts.index_return) ? facts.index_return : result.benchmark?.index?.total_return
  const reasons = (result.metrics?.undefined ?? {}) as Record<string, string>
  const indexLabel = facts.index_name || result.benchmark?.index?.name || facts.index_ticker || t('大盘指数')
  return [
    {
      key: 'strategy', label: facts.strategy?.name ? t('这个方法（{name}）', { name: facts.strategy.name }) : t('这个方法'),
      value: finite(facts.total_return) ? pctFigure(facts.total_return) : null, tone: gainTone(facts.total_return),
      reason: finite(facts.total_return) ? null : reasons.total_return ?? t('没有算出收益'),
    },
    {
      key: 'same_stock', label: t('一直持有（同一只股票）'),
      value: finite(same) ? pctFigure(same) : null, tone: gainTone(same),
      reason: finite(same) ? null : facts.same_stock_reason || result.benchmark?.same_stock?.reason || t('服务没有给出原因'),
    },
    {
      key: 'index', label: indexLabel,
      value: finite(index) ? pctFigure(index) : null, tone: gainTone(index),
      reason: finite(index) ? null
        : facts.index_reason || (facts.index_ticker || result.benchmark?.index ? t('服务没有给出原因') : t('这次没有选择对比指数')),
    },
  ]
}

// -------------------------------------------------------------------------------------------------
// Caveats

/** Every caveat the service sent, warnings first, none dropped (two with one code both stay). */
export function orderedCaveats(caveats: Caveat[] | null | undefined): Caveat[] {
  const list = (caveats ?? []).filter((item) => item && typeof item.text === 'string')
  return [...list.filter((item) => item.level === 'warning'), ...list.filter((item) => item.level !== 'warning')]
}

export const caveatTone = (caveat: Pick<Caveat, 'level'>): 'warn' | 'info' => (caveat.level === 'warning' ? 'warn' : 'info')

// Plain words for what a rerun found (the service's own sentence is shown under it).
export const RERUN_WORDS: Record<string, string> = {
  data_changed: t('行情数据和保存时不一样'),
  data_unverified: t('无法核对行情数据是否和保存时一样'),
  strategy_changed: t('策略和保存时不一样'),
  strategy_unverified: t('无法核对策略是否和保存时一样'),
  settings_changed: t('费用或交易规则和保存时不一样'),
  settings_unverified: t('无法核对费用和交易规则是否和保存时一样'),
  runtime_changed: t('运行环境的版本变了，数字可能有极小的差别'),
  engine_changed: t('回测程序的版本变了'),
  legacy_fees_translated: t('旧版记录的卖出佣金含印花税，按旧含义计算'),
}

/** true / false / null as 相同 / 不同 / 无法核对. */
export function triState(value: boolean | null | undefined): { text: string; tone: 'neutral' | 'warn' } {
  if (value === true) return { text: t('相同'), tone: 'neutral' }
  if (value === false) return { text: t('不同'), tone: 'warn' }
  return { text: t('无法核对'), tone: 'warn' }
}

/** The rerun's caveats in plain words, with the service's sentence. */
export function rerunFindings(result: Pick<RunResult, 'caveats'>): { code: string; title: string; text: string; tone: 'warn' | 'info' }[] {
  return orderedCaveats(result.caveats)
    .filter((item) => item.code in RERUN_WORDS)
    .map((item) => ({ code: item.code, title: RERUN_WORDS[item.code], text: item.text, tone: caveatTone(item) }))
}

// -------------------------------------------------------------------------------------------------
// Tables

const EXIT_REASON: Record<string, string> = {
  signal: t('信号'), stop: t('止损'), target: t('止盈'), trailing: t('回落'), max_hold: t('到期'), end_mark: t('期末估值'),
}

/**
 * The round trips as two lists: those completed by a sale, and what was still held after the last bar
 * (the end mark: valued at the last close, not sold). Only the first are 完整交易; their count is the
 * facts' closed_trades.
 */
export function splitRoundTrips<T extends Pick<RoundTrip, 'end_mark' | 'exit_reason'>>(trips: T[] | null | undefined): { closed: T[]; held: T[] } {
  const closed: T[] = []
  const held: T[] = []
  for (const trip of trips ?? []) (trip.end_mark || trip.exit_reason === 'end_mark' ? held : closed).push(trip)
  return { closed, held }
}

export function exitReason(trip: Pick<RoundTrip, 'exit_reason' | 'exit_reason_zh'>): string {
  return worded(trip.exit_reason_zh, EXIT_REASON[trip.exit_reason ?? '']) ?? (trip.exit_reason || UNAVAILABLE)
}

/** Why a fill was made: signal, stop, target … */
export function fillReason(fill: Pick<Fill, 'reason' | 'reason_zh'>): string | null {
  return language() === 'en' ? worded(fill.reason_zh, EXIT_REASON[fill.reason ?? '']) : fill.reason_zh ?? null
}

const UNFILLED_REASON: Record<string, string> = {
  lot_unaffordable: t('一手超过可用资金'), insufficient_cash: t('资金不足'), limit_up: t('涨停买不进'), limit_down: t('跌停卖不出'),
  suspended: t('停牌或缺少当日行情'), t_plus_one: t('T+1 当日不能卖出'), volume_cap: t('超过当日成交量的 10%'),
  limit_queue: t('涨跌停排队只成交一部分'), below_min_lot: t('数量不足一手'), no_position: t('没有可卖持仓'),
  price_not_reached: t('限价未触及'), lot_rounding: t('数量不是整手'), end_of_data: t('数据结束时仍未成交'),
}

const OUTCOME: Record<string, string> = {
  not_submitted: t('没有下单'), expired: t('过期作废'), partial: t('只成交一部分，其余取消'), filled_late: t('之后才成交'),
  open_at_end: t('期末仍未成交'), rejected: t('被拒绝'), cancelled: t('已取消'), blocked: t('没能成交'),
}

/** Why an order did not fill: the service's words, else ours, else its code; never blank. */
export function unfilledReason(entry: Pick<Unfilled, 'reason' | 'reason_zh'>): string {
  return worded(entry.reason_zh, UNFILLED_REASON[entry.reason ?? '']) ?? (entry.reason || t('服务没有给出原因'))
}

export function unfilledOutcome(entry: Pick<Unfilled, 'outcome'>): string {
  return entry.outcome ? OUTCOME[entry.outcome] ?? entry.outcome : UNAVAILABLE
}

// -------------------------------------------------------------------------------------------------
// The end mark: what is still held after the last bar is valued at the last close, not sold.

const BLOCKED: Record<string, string> = {
  suspended: t('最后一天停牌或没有行情'), limit_down: t('最后一天一字跌停'), t_plus_one: t('最后一天买入，A 股 T+1 当天不能卖出'),
}

/** The end mark of a result: facts.end_mark (and where earlier versions put it). */
export function endMarkOf(result: Partial<Pick<RunResult, 'end_mark' | 'assumptions' | 'facts'>>): EndMark | null {
  const candidates = [result.facts?.end_mark, result.end_mark, (result.assumptions as Record<string, unknown> | undefined)?.end_mark]
  for (const item of candidates) {
    if (item && typeof item === 'object' && Array.isArray((item as EndMark).positions)) return item as EndMark
  }
  return null
}

type Blockable = Pick<EndMarkPosition, 'blocked' | 'blocked_quantity' | 'blocked_zh' | 'quantity'>

/**
 * Why an end-marked position could not really have been sold: the service's sentence (blocked_zh), or
 * ours; null when nothing blocked it.
 */
export function blockedText(position: Blockable | null | undefined): string | null {
  if (!position?.blocked) return null
  const reason = BLOCKED[position.blocked]
  if (position.blocked_zh && !(reason && language() === 'en')) return position.blocked_zh
  const part = finite(position.blocked_quantity) && finite(position.quantity) && position.blocked_quantity > 0
    && position.blocked_quantity < position.quantity ? t('（其中 {shares} 股）', { shares: fmtQty(position.blocked_quantity) }) : ''
  return t('实际卖不出：{reason}{part}', { reason: reason ?? position.blocked, part })
}

/** The end-mark position of `symbol` (or the only one). */
export function endMarkPosition(endMark: EndMark | null, symbol?: string | null): EndMarkPosition | null {
  if (!endMark?.positions?.length) return null
  return endMark.positions.find((item) => item.symbol === symbol) ?? (endMark.positions.length === 1 ? endMark.positions[0] : null)
}

/** Why a fill or round trip that is an end mark could not be sold: its own fields, else the facts'. */
export function rowBlocked(row: Blockable & { symbol?: string | null }, endMark: EndMark | null): string | null {
  return blockedText(row) ?? blockedText(endMarkPosition(endMark, row.symbol))
}

/** A fill as listed: an end mark is 期末估值, a valuation, never shown as an ordinary sale. */
export function fillKind(fill: Pick<Fill, 'direction' | 'reason' | 'symbol' | 'end_mark' | 'blocked' | 'blocked_quantity' | 'blocked_zh' | 'quantity'>, endMark: EndMark | null): { text: string; mark: boolean; blocked: string | null } {
  if (fill.end_mark || fill.reason === 'end_mark') return { text: t('期末估值（没有卖出）'), mark: true, blocked: rowBlocked(fill, endMark) }
  return { text: directionText(fill.direction), mark: false, blocked: null }
}

/**
 * The AI reading as plain text: markdown markers (headings, emphasis, code ticks) are taken out, never
 * rendered, so the model's text stays text.
 */
export function plainReading(text: string | null | undefined): string {
  return String(text ?? '')
    .replace(/^\s{0,3}#{1,6}\s+/gm, '')
    .replace(/\*\*([^*\n]+)\*\*/g, '$1')
    .replace(/__([^_\n]+)__/g, '$1')
    .replace(/(^|[^*])\*([^*\n]+)\*(?!\*)/g, '$1$2')
    .replace(/`([^`\n]+)`/g, '$1')
    // Emoji pictographs (a cross mark, a red circle) are not the page's language and show as boxes without an emoji font.
    .replace(/[\p{Extended_Pictographic}\u{1F1E6}-\u{1F1FF}][\u{FE0F}\u{200D}\p{Extended_Pictographic}]*\s?/gu, '')
    .replace(/\n{3,}/g, '\n\n')
    .trim()
}

export const directionText = (direction: string | null | undefined) => (direction === 'buy' ? t('买入') : direction === 'sell' ? t('卖出') : direction ?? UNAVAILABLE)

/** With a capital letter, where a line begins with a word written small. */
const capital = (text: string) => text.charAt(0).toUpperCase() + text.slice(1)

/** A fill's fees as charged, by name: "佣金 ¥5.00 · 印花税 ¥8.40". */
export function feeFigure(fill: Pick<Fill, 'fees' | 'commission'>, currency: string): Shown {
  const parts = Object.entries(fill.fees ?? {}).filter(([, value]) => finite(value))
  if (!parts.length) {
    return finite(fill.commission) ? longLine((pick) => capital(`${FEE_NAMES.commission} ${pick(recordedMoney(fill.commission, currency))}`)) : { text: UNAVAILABLE }
  }
  return longLine((pick) => capital(parts.map(([name, value]) => `${FEE_NAMES[name] ?? name} ${pick(recordedMoney(value, currency))}`).join(' · ')))
}

export function feeParts(fill: Pick<Fill, 'fees' | 'commission'>, currency: string): string {
  return feeFigure(fill, currency).text
}

/** Kind for price digits: A-share ETFs have three. */
export function priceKind(facts: Pick<Facts, 'kind'>): 'stock' | 'etf' {
  return facts.kind === 'etf' ? 'etf' : 'stock'
}

/** An average the engine works out over a trade's fills. */
export function averageFigure(value: unknown, facts: Pick<Facts, 'currency' | 'kind'>): Shown {
  return finite(value) ? fmtCost(value, facts.currency, priceKind(facts)) : { text: UNAVAILABLE }
}

/** A recorded price (a fill, a close): every digit. */
export function priceFigure(value: unknown, facts: Pick<Facts, 'currency' | 'kind'>): Shown {
  return finite(value) ? fmtLong(value, (v) => fmtPrice(v, facts.currency, priceKind(facts), { exact: true })) : { text: UNAVAILABLE }
}

export function priceText(value: unknown, facts: Pick<Facts, 'currency' | 'kind'>): string {
  return priceFigure(value, facts).text
}

// -------------------------------------------------------------------------------------------------
// The price chart and the monthly table

const MARKER_TITLE: Record<PriceMarker['kind'], string> = { buy: t('买入'), sell: t('卖出'), end_mark: t('期末估值（没有卖出）'), unfilled: t('没有成交') }

/** What a marker says on hover or focus: date and kind, then price, quantity and why. */
export function markerLines(marker: PriceMarker, facts: Pick<Facts, 'currency' | 'kind'>, endMark: EndMark | null): { title: string; lines: string[] } {
  if (marker.kind === 'unfilled') {
    const entry = marker.unfilled ?? {}
    const signal = typeof entry.signal_date === 'string' && entry.signal_date !== marker.date ? t('信号日 {date}', { date: entry.signal_date }) : null
    return {
      title: t('{date} · {side}没有成交', { date: marker.date, side: directionText(entry.direction) }),
      lines: [
        typeof entry.quantity === 'number' ? t('{quantity} 股', { quantity: fmtQty(entry.quantity) }) : null,
        t('原因：{reason}', { reason: unfilledReason(entry) }),
        entry.outcome ? t('结果：{outcome}', { outcome: unfilledOutcome(entry) }) : null,
        signal,
        t('画在当天收盘价 {price}', { price: priceText(marker.value, facts) }),
      ].filter((line): line is string => Boolean(line)),
    }
  }
  const fill = marker.fill!
  const price = priceText(fill.price, facts)
  const lines = [
    marker.kind === 'end_mark' ? t('按最后收盘价 {price}', { price }) : t('成交价 {price}', { price }),
    t('{quantity} 股', { quantity: fmtQty(fill.quantity) }),
  ]
  if (marker.kind === 'end_mark') {
    lines.push(t('数据结束时仍持有，只是估值，没有真的卖出'))
    const blocked = rowBlocked(fill, endMark)
    if (blocked) lines.push(blocked)
  } else if (marker.kind === 'sell') {
    if (fill.reason_zh || fill.reason) lines.push(t('原因：{reason}', { reason: fillReason(fill) ?? fill.reason }))
    if (finite(fill.pnl)) lines.push(t('盈亏 {amount}', { amount: moneyText(fill.pnl, facts.currency, { signed: true }) }))
  }
  return { title: `${marker.date} · ${MARKER_TITLE[marker.kind]}`, lines }
}

/** Counts of what the price chart shows, for its summary and the line under it. */
export function markerCounts(data: Pick<PriceData, 'markers' | 'undrawn'>): { buy: number; sell: number; endMark: number; unfilled: number; undrawn: number } {
  const count = (kind: PriceMarker['kind']) => data.markers.filter((marker) => marker.kind === kind).length
  return { buy: count('buy'), sell: count('sell'), endMark: count('end_mark'), unfilled: count('unfilled'), undrawn: data.undrawn }
}

/** The price chart in words: span, first and last close, and how many of each marker. */
export function priceSummary(data: PriceData, facts: Pick<Facts, 'currency' | 'kind' | 'ticker' | 'adjust'>): string {
  const count = data.dates.length
  const closes = data.closes
  const first = closes.find(finite)
  const last = [...closes].reverse().find(finite)
  const n = markerCounts(data)
  const parts = [t('买入 {count} 次', { count: n.buy }), t('卖出 {count} 次', { count: n.sell })]
  if (n.endMark) parts.push(t('期末估值 {count} 次（没有卖出）', { count: n.endMark }))
  if (n.unfilled) parts.push(t('没有完全成交的委托 {count} 个', { count: n.unfilled }))
  if (n.undrawn) parts.push(t('{count} 个日期不在价格数据里，没有画出', { count: n.undrawn }))
  return t('价格走势：{ticker} {first} 至 {last} 的收盘价（{adjust}，和成交价同一口径），从 {from} 到 {to}；{marks}。左右方向键逐个查看买卖点。', {
    ticker: facts.ticker, first: data.dates[0] ?? '', last: data.dates[count - 1] ?? '', adjust: adjustInline(facts.adjust),
    from: priceText(first, facts), to: priceText(last, facts), marks: parts.join(t('，')),
  })
}

export interface MonthlyRow {
  year: number
  /** Twelve months: a figure, null (in the run, no figure: 不可用), undefined (outside the run). */
  months: (number | null | undefined)[]
}

/** The monthly returns as a year × month grid, oldest year first; months outside the run are undefined. */
export function monthlyRows(entries: MonthlyReturn[] | null | undefined): MonthlyRow[] {
  const valid = (entries ?? []).filter((entry) => Number.isInteger(entry?.year) && Number.isInteger(entry?.month) && entry.month >= 1 && entry.month <= 12)
  if (!valid.length) return []
  const key = (year: number, month: number) => year * 12 + month - 1
  const keys = valid.map((entry) => key(entry.year, entry.month))
  const first = Math.min(...keys)
  const last = Math.max(...keys)
  const byKey = new Map(valid.map((entry) => [key(entry.year, entry.month), finite(entry.return) ? entry.return : null]))
  const rows: MonthlyRow[] = []
  // exact-ok: whole years from a month count, not a figure
  for (let year = Math.floor(first / 12); year <= Math.floor(last / 12); year += 1) {
    const months = Array.from({ length: 12 }, (_, index) => {
      const at = key(year, index + 1)
      if (at < first || at > last) return undefined
      return byKey.has(at) ? byKey.get(at)! : null
    })
    rows.push({ year, months })
  }
  return rows
}

export interface MonthCell { month: number; ratio: string | null; partial: boolean }
export interface YearRow { year: number; months: MonthCell[]; total: string | null }

const lastOfMonth = (day: string) => {
  const [year, month] = day.split('-').map(Number)
  return `${day.slice(0, 7)}-${String(new Date(Date.UTC(year, month, 0)).getUTCDate()).padStart(2, '0')}`
}

/**
 * The monthly returns for the heatmap, newest year first. A month is marked as not whole when the run starts
 * inside it or ends before its last day. A year's total is the change of the service's net value over the days
 * of that year in the run (the first year against the capital): exact decimals, not months added up.
 */
export function heatmapYears(result: Partial<Pick<RunResult, 'monthly_returns' | 'equity' | 'facts'>>): YearRow[] {
  const period = result.facts?.period
  const first = period?.first_date ?? result.equity?.[0]?.date ?? null
  const last = period?.last_date ?? result.equity?.[result.equity.length - 1]?.date ?? null
  const from = period?.requested_start ?? first
  const until = period?.requested_end ?? last
  const starts = first && from && from > `${first.slice(0, 7)}-01` ? first.slice(0, 7) : null
  const ends = last && until && until < lastOfMonth(last) ? last.slice(0, 7) : null
  const close = new Map<number, number>()
  for (const row of result.equity ?? []) if (finite(row?.net_value) && typeof row.date === 'string') close.set(Number(row.date.slice(0, 4)), row.net_value) // exact-ok: a calendar year
  return monthlyRows(result.monthly_returns).map(({ year, months }) => {
    const before = close.get(year - 1) ?? (first?.startsWith(String(year)) ? 1 : undefined)
    return {
      year,
      months: months.flatMap((value, index): MonthCell[] => {
        if (value === undefined) return []
        const key = `${year}-${String(index + 1).padStart(2, '0')}`
        return [{ month: index + 1, ratio: decimalText(value), partial: key === starts || key === ends }]
      }),
      total: decShift(percentChange(decimalText(before), decimalText(close.get(year)), 6), -2),
    }
  }).reverse()
}

// -------------------------------------------------------------------------------------------------
// Assumptions and data

const ADJUST: Record<string, string> = { qfq: t('前复权'), hfq: t('后复权'), '': t('不复权'), none: t('不复权') }

const ADJUST_INLINE: Record<string, string> = {
  qfq: tc('inline', '前复权'), hfq: tc('inline', '后复权'), '': tc('inline', '不复权'), none: tc('inline', '不复权'),
}

/** The adjustment as a label, or where a line begins with it. */
export const adjustText = (adjust: string | null | undefined) => ADJUST[adjust ?? 'qfq'] ?? String(adjust)

/** The same within a sentence. */
export const adjustInline = (adjust: string | null | undefined) => ADJUST_INLINE[adjust ?? 'qfq'] ?? String(adjust)

/** A run's adjustment as a fact: 不可用 when the result does not say (a record saved by an older version). */
export const adjustFact = (adjust: string | null | undefined) => (adjust === null || adjust === undefined ? UNAVAILABLE : adjustText(adjust))

export function sourceText(source: string | null | undefined): string {
  if (!source) return UNAVAILABLE
  if (source.startsWith('demo')) return t('演示数据（程序生成，不是真实行情）')
  if (source === 'import') return t('CSV 导入')
  if (source === 'unknown') return t('来源未记录（旧缓存）')
  return source
}

export function lotText(lot: Facts['lot']): string {
  if (!lot || !finite(lot.minimum)) return UNAVAILABLE
  const override = finite(lot.override) ? t('（你设置的）') : ''
  if (lot.assumed) return t('每手按 {minimum} 股（按市场假设，请核对）{override}', { minimum: lot.minimum, override })
  if (lot.minimum === 1 && lot.step === 1) return t('按 1 股交易{override}', { override })
  if (lot.step === 1) return t('最少 {minimum} 股，之后 1 股递增{override}', { minimum: lot.minimum, override })
  return t('每手 {minimum} 股{override}', { minimum: lot.minimum, override })
}

/** A fee or slippage rate as it was set: "0.025%", every digit. */
export const rateText = (value: unknown): string => (finite(value) ? fmtPct(value, { ratio: true, exact: true, digits: 2 }) : UNAVAILABLE)

/** The commission the run used, as a sentence: what was set, or the market default it fell back to. */
export function commissionText(facts: Pick<Facts, 'commission' | 'currency'>): string {
  const c = facts.commission
  if (!c) return UNAVAILABLE
  const unit = UNITS[facts.currency] ?? facts.currency
  const rate = (value: number | null | undefined) => (finite(value) ? rateText(value) : null)
  const fallback = rate(c.default_rate)
  const minimum = finite(c.min) ? c.min : c.default_min
  // Every figure taken from the market's defaults: say it once; otherwise mark the defaulted ones.
  const allDefault = !finite(c.buy) && !finite(c.sell) && !finite(c.min)
  const mark = allDefault ? '' : t('（默认）')
  const buy = rate(c.buy) ?? (fallback ? `${fallback}${mark}` : UNAVAILABLE)
  const sell = rate(c.sell) ?? (fallback ? `${fallback}${mark}` : UNAVAILABLE)
  const minText = finite(minimum) ? `${fmtNumber(minimum, { exact: true, digits: 0 })} ${unit}${finite(c.min) ? '' : mark}` : UNAVAILABLE
  const source = !c.defaulted ? '' : allDefault ? t('（都是市场默认，不是你券商的费率）') : t('；标“默认”的是市场默认，不是你券商的费率')
  const included = (c.sell_rate_includes ?? []).length
    ? t('；卖出佣金率已含{list}', { list: (c.sell_rate_includes ?? []).map((name) => FEE_NAMES[name] ?? name).join(t('、')) }) : ''
  return t('买入 {buy}，卖出 {sell}，每笔最低 {minimum}{source}{included}', { buy, sell, minimum: minText, source, included })
}

function days(list: string[] | undefined): string {
  const items = list ?? []
  const shown = items.slice(0, 5).join(t('、'))
  return items.length > 5 ? t('{list} 等 {count} 天', { list: shown, count: items.length }) : shown
}

/** What is wrong with one coverage's bars, in words (empty when nothing is). */
export function coverageProblems(item: Coverage): string[] {
  const out: string[] = []
  if (item.splice_seams?.length) out.push(t('在 {days} 从一次下载换到另一次，两段的复权基准可能不同', { days: days(item.splice_seams) }))
  if (item.unverified?.length) out.push(t('{days} 的 K 线来自更早的下载，没有和这次下载核对', { days: days(item.unverified) }))
  if (item.dropped_provisional?.length) out.push(t('去掉了收盘前存下的临时 K 线 {days}，没能重新下载', { days: days(item.dropped_provisional) }))
  if (item.ends_early) out.push(t('数据到 {last}，比最近收盘日 {close} 早', { last: item.last ?? UNAVAILABLE, close: item.last_session ?? UNAVAILABLE }))
  return out
}

export interface CoverageView {
  ticker: string
  /** Problems of these bars in words: a splice of two downloads, dropped provisional bars. */
  problems: string[]
  /** Facts about these bars that are not problems (today's bar left out before the close). */
  notes: string[]
  role: string
  adjust: string
  source: string
  range: string
  rows: string
  complete: string
  completeTone: 'neutral' | 'warn'
  fetchedAt: string
  sha: string | null
}

/** manifest.coverage as rows: the traded bars (with warm-up) and the index bars. */
export function coverageRows(result: Pick<RunResult, 'manifest' | 'facts'>): CoverageView[] {
  return (result.manifest?.coverage ?? []).map((item: Coverage, index) => ({
    ticker: item.ticker,
    problems: coverageProblems(item),
    notes: item.provisional_last_bar ? [t('今天还没收盘，今天的 K 线不在数据里，数据到上一个交易日')] : [],
    role: item.ticker === result.facts.ticker || index === 0 ? t('交易标的（含预热）') : t('对比指数'),
    adjust: adjustText(item.adjust),
    source: sourceText(item.source),
    range: item.first && item.last ? t('{first} 至 {last}', { first: item.first, last: item.last }) : UNAVAILABLE,
    rows: finite(item.rows) ? t('{bars} 根', { bars: fmtQty(item.rows) }) : UNAVAILABLE,
    complete: item.offline ? t('离线：只用了本地已有部分') : item.complete === true ? t('完整') : item.complete === false ? t('不完整') : UNAVAILABLE,
    completeTone: item.offline || item.complete === false || coverageProblems(item).length ? 'warn' : 'neutral',
    fetchedAt: item.fetched_at ? item.fetched_at.replace('T', ' ') : UNAVAILABLE,
    sha: item.sha256 ?? null,
  }))
}

// -------------------------------------------------------------------------------------------------
// Progress and status

export interface Step {
  id: string
  label: string
  state: 'done' | 'active' | 'pending' | 'stopped'
  detail: string | null
}

const DEFAULT_STAGES = [{ id: 'prepare_data', label: t('准备数据') }, { id: 'simulate', label: t('模拟交易') }, { id: 'stats', label: t('统计') }]

/** The run's stages with where it is: 准备数据（本地缓存 / 正在下载）→ 模拟交易 45% → 统计. */
export function progressSteps(snapshot: Pick<RunSnapshot, 'status' | 'stage' | 'stage_detail' | 'progress' | 'stages'>): Step[] {
  const stages = snapshot.stages?.length ? snapshot.stages : DEFAULT_STAGES
  if (snapshot.status === 'completed') return stages.map((stage): Step => ({ ...stage, state: 'done', detail: null }))
  const current = stages.findIndex((stage) => stage.id === snapshot.stage)
  const stopped = snapshot.status === 'failed' || snapshot.status === 'cancelled'
  return stages.map((stage, index): Step => {
    if (current === -1) return { ...stage, state: index === 0 && !stopped ? 'active' : 'pending', detail: null }
    if (index < current) return { ...stage, state: 'done', detail: null }
    if (index > current) return { ...stage, state: 'pending', detail: null }
    const detail = stage.id === 'simulate' && finite(snapshot.progress)
      ? fmtPct(snapshot.progress, { ratio: true, digits: 0 }) // exact-ok: a progress bar, not a result
      : snapshot.stage_detail
    return { ...stage, state: stopped ? 'stopped' : 'active', detail: detail ?? null }
  })
}

/** A run's status as a chip: never red or green (a status is not a gain or a loss). */
export function statusChip(status: RunStatus | string): { text: string; tone: 'neutral' | 'accent' | 'warn' } {
  switch (status) {
    case 'queued': return { text: t('排队中'), tone: 'neutral' }
    case 'running': return { text: t('进行中'), tone: 'accent' }
    case 'completed': return { text: t('已完成'), tone: 'neutral' }
    case 'failed': return { text: t('失败'), tone: 'warn' }
    case 'cancelled': return { text: t('已取消'), tone: 'warn' }
    default: return { text: String(status), tone: 'neutral' }
  }
}

export const isFinished = (status: string | undefined) => status === 'completed' || status === 'failed' || status === 'cancelled'

// -------------------------------------------------------------------------------------------------
// History

export interface HistoryView {
  id: string
  instrument: string
  strategy: string
  period: string
  result: string | null
  resultTone: Tone
  date: string
  headline: string | null
  currency: string
  /** Why 重跑 is off for this row (a record saved by an older version), null when it can be rerun. */
  rerunBlocked: string | null
}

// -------------------------------------------------------------------------------------------------
// 数据: where each cached instrument's bars came from (GET /data/cache symbol_details)

export interface CacheProvenance {
  source: string
  fetchedAt: string
  complete: { text: string; tone: 'neutral' | 'warn' }
  /** One line per price adjustment: its dates, bars, completeness and download time. */
  adjustments: { adjust: string; text: string; tone: 'neutral' | 'warn' }[]
}

const completeness = (value: boolean | null | undefined): CacheProvenance['complete'] =>
  value === true ? { text: t('完整'), tone: 'neutral' } : value === false ? { text: t('不完整'), tone: 'warn' } : { text: UNAVAILABLE, tone: 'neutral' }

/** A time as the service wrote it, without the ISO "T". */
const servedTime = (value: string | null | undefined) => (value ? value.replace('T', ' ') : UNAVAILABLE)

/** An instrument's source, download time and completeness as the cache records them; 不可用 only when null. */
export function cacheProvenance(detail: CacheDetail | null | undefined): CacheProvenance {
  return {
    source: detail?.source || UNAVAILABLE,
    fetchedAt: servedTime(detail?.fetched_at),
    complete: completeness(detail?.complete),
    adjustments: (detail?.adjustments ?? []).map((item) => {
      const complete = completeness(item.complete)
      return {
        adjust: item.adjust,
        tone: complete.tone,
        text: [
          `${adjustText(item.adjust)} ${t('{first} 至 {last}', { first: item.first ?? UNAVAILABLE, last: item.last ?? UNAVAILABLE })}`,
          typeof item.rows === 'number' ? t('{bars} 根', { bars: fmtQty(item.rows) }) : t('K 线数不可用'),
          complete.text === UNAVAILABLE ? t('完整性不可用') : complete.text,
          item.fetched_at ? t('下载于 {time}', { time: servedTime(item.fetched_at) }) : t('下载时间不可用'),
        ].join(' · '),
      }
    }),
  }
}

export interface DownloadReport {
  tone: 'neutral' | 'warn'
  lines: { text: string; tone: 'neutral' | 'warn' }[]
}

/**
 * What 更新到今天 did, per adjustment as the service reports it: how far the cache now reaches and whether
 * that is the last settled close; a failed adjustment with the service's reason and what the cache still
 * holds. An answer without the per-adjustment list gives its count only.
 */
export function downloadReport(answer: DownloadAnswer): DownloadReport {
  const entries = answer.adjustments
  if (!entries?.length) {
    return { tone: 'neutral', lines: [{ text: t('保存 {bars} 根 K 线（没有逐项的复权方式）', { bars: fmtQty(answer.rows_saved) }), tone: 'neutral' }] }
  }
  const lines = entries.map((entry): DownloadReport['lines'][number] => {
    const label = worded(entry.label, adjustText(entry.adjust))
    const last = entry.last ?? UNAVAILABLE
    if (!entry.ok) return { text: t('{label} 没有更新：{error}；缓存仍到 {last}', { label, error: entry.error ?? UNAVAILABLE, last }), tone: 'warn' }
    if (entry.up_to_date === true) return { text: t('{label} 到 {last}（最新）', { label, last }), tone: 'neutral' }
    if (entry.up_to_date === false) return { text: t('{label} 到 {last}，比最近收盘日 {close} 早', { label, last, close: entry.last_session ?? UNAVAILABLE }), tone: 'warn' }
    return { text: t('{label} 到 {last}（是否最新：不可用）', { label, last }), tone: 'neutral' }
  })
  return { tone: lines.some((line) => line.tone === 'warn') ? 'warn' : 'neutral', lines }
}

/** Saved runs asked for at a time (GET /history pages by limit and offset). */
export const HISTORY_PAGE = 100

/** The offset of the next page of 历史, or undefined when the last page was not full (nothing more). */
export function nextHistoryOffset(pages: { runs: unknown[] }[], pageSize: number = HISTORY_PAGE): number | undefined {
  const last = pages[pages.length - 1]
  if (!last || last.runs.length < pageSize) return undefined
  return pages.reduce((count, page) => count + page.runs.length, 0)
}

/** Every loaded row, each run once (a run deleted between two pages moves the next one up). */
export function historyRows<T extends { run_id: string }>(pages: { runs: T[] }[] | null | undefined): T[] {
  const seen = new Set<string>()
  const rows: T[] = []
  for (const page of pages ?? []) {
    for (const row of page.runs) {
      if (seen.has(row.run_id)) continue
      seen.add(row.run_id)
      rows.push(row)
    }
  }
  return rows
}

/** One saved run as listed in 历史: headline, period, strategy, result and date. */
export function historyView(row: HistoryRow): HistoryView {
  return {
    id: row.run_id,
    instrument: row.ticker || row.symbol || UNAVAILABLE,
    strategy: row.strategy_name || row.preset || UNAVAILABLE,
    // The bars the run used; the requested range only for a record without them.
    period: row.first_date && row.last_date ? t('{first} 至 {last}', { first: row.first_date, last: row.last_date })
      : row.start_date && row.end_date ? t('{first} 至 {last}', { first: row.start_date, last: row.end_date }) : UNAVAILABLE,
    result: finite(row.total_return) ? pctText(row.total_return) : null,
    resultTone: gainTone(row.total_return),
    date: row.run_date ? row.run_date.slice(0, 16).replace('T', ' ') : UNAVAILABLE,
    headline: row.headline_zh || null,
    currency: row.currency || 'CNY',
    // Every run of this version records its engine; a record without one was saved by v3.2.1 or earlier.
    rerunBlocked: row.engine_version ? null : LEGACY_RERUN,
  }
}

export const LEGACY_RERUN = t('这条记录是旧版本保存的，缺少复现所需的设置（运行清单），无法重跑')

export interface LegacyView {
  savedBy: string
  note: string
  parts: { key: string; label: string }[]
  /** The keys of the parts it lacks. */
  missing: string[]
  /** 「不可用：旧版本没有保存…」 for a part it lacks, null for one it has. */
  unavailable: (key: string) => string | null
}

/** A result read from a record saved by an older version: what it lacks, named as the service names it. */
export function legacyView(result: { legacy?: LegacyInfo | null }): LegacyView | null {
  const legacy = result.legacy
  if (!legacy) return null
  const parts = (legacy.unavailable ?? []).map((item) => ({ key: item.key, label: item.label_zh }))
  return {
    savedBy: legacy.saved_by,
    note: legacy.note_zh,
    parts,
    missing: parts.map((part) => part.key),
    unavailable: (key) => {
      const part = parts.find((item) => item.key === key)
      return part ? t('不可用：旧版本没有保存{part}', { part: part.label }) : null
    },
  }
}
