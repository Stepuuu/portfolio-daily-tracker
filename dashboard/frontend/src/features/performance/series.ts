// The daily rows as a chart: the lines, the drawdown strip, the marks, and what the readout says about a day. Numbers
// are made here only to place marks; every text is the API's string, formatted. Pure TypeScript.
import { fmtAmount, fmtNumber, fmtRatio, ratioPercent } from '../../lib/format.ts'
import { t } from '../../lib/i18n.ts'
import { decPositive, decSign, decSub } from '../ledger/decimal.ts'
import type { BenchmarkPayload, PerformancePayload, PerformancePoint } from './types.ts'

/** A decimal string as a chart position; null stays a gap. */
// exact-ok: geometry only; what is printed comes from the string itself
const place = (value: string | null | undefined): number | null => (value === null || value === undefined ? null : Number(value))
/** An index that starts at 1 as the return since the start: "0.9787" → -0.0213. */
const sinceStart = (index: string | null | undefined): number | null => (index === null || index === undefined ? null : Number(index) - 1) // exact-ok: geometry only

/** "0.9786981812" → "-0.0213018188", exactly: the index less one. */
export const returnOf = (index: string | null): string | null => decSub(index, '1')

export const ratioText = (ratio: string | null, signed = true): string => fmtRatio(ratio, { signed }).text
export const amountText = (amount: string | null, signed = false): string => fmtAmount(amount, 'CNY', { signed }).text

/** Percentage points, without a unit: "-0.0313830936" → "-3.14". */
export const pointsText = (ratio: string | null): string => fmtNumber(ratioPercent(ratio), { signed: true })

export interface Drawn {
  values: (number | null)[]
  display: string[]
}

export interface PerformanceSeries {
  dates: string[]
  returns: Drawn
  drawdown: Drawn
  value: Drawn
  contributed: Drawn
}

export function performanceSeries(points: PerformancePoint[]): PerformanceSeries {
  const drawn = (values: (number | null)[], display: string[]): Drawn => ({ values, display })
  return {
    dates: points.map((point) => point.date),
    returns: drawn(points.map((point) => sinceStart(point.index)), points.map((point) => ratioText(returnOf(point.index)))),
    drawdown: drawn(points.map((point) => place(point.drawdown)), points.map((point) => ratioText(point.drawdown, false))),
    value: drawn(points.map((point) => place(point.value)), points.map((point) => amountText(point.value))),
    contributed: drawn(points.map((point) => place(point.contributed)), points.map((point) => amountText(point.contributed))),
  }
}

/**
 * The index on the portfolio's own days (by `source_date`); null when the two do not start on the same day, as while
 * one of them still shows the period before.
 */
export function benchmarkSeries(benchmark: BenchmarkPayload | undefined, points: PerformancePoint[]): Drawn | null {
  if (!benchmark?.points.length || !points.length || benchmark.points[0].source_date !== points[0].source_date) return null
  const byDay = new Map(benchmark.points.map((point) => [point.source_date, point.index]))
  const index = points.map((point) => byDay.get(point.source_date) ?? null)
  return { values: index.map(sinceStart), display: index.map((value) => ratioText(returnOf(value))) }
}

export interface DayMark {
  index: number
  kind: 'flow' | 'estimated'
  label: string
}

/** "入金 ¥60,000.00", "出金 ¥20,000.00"; null without a flow. */
export function flowText(flow: string | null): string | null {
  if (!decSign(flow)) return null
  const amount = amountText(flow!.replace(/^-/, ''))
  return decPositive(flow) ? t('入金 {amount}', { amount }) : t('出金 {amount}', { amount })
}

/** Days with money in or out, and days that rest on an estimate. */
export function dayMarks(points: PerformancePoint[]): DayMark[] {
  return points.flatMap((point, index): DayMark[] => {
    const flow = flowText(point.flow)
    return [
      ...(flow ? [{ index, kind: 'flow' as const, label: flow }] : []),
      ...(point.estimated ? [{ index, kind: 'estimated' as const, label: t('含估算') }] : []),
    ]
  })
}

export interface DayDetail {
  label: string
  value: string
  tone?: 'auto' | 'flat'
}

/** What a day's readout says under the lines. The base row has no result of its own. */
export function dayDetails(point: PerformancePoint, base: boolean): DayDetail[] {
  if (base) return [{ label: t('区间起点'), value: t('从这一天收盘算起') }]
  return [
    { label: t('当日收益率'), value: ratioText(point.return), tone: 'auto' },
    { label: t('当日盈亏'), value: amountText(point.pnl, true), tone: 'auto' },
    ...(point.source_date !== point.date ? [{ label: t('记录日期'), value: point.source_date }] : []),
    ...(point.sessions > 1 ? [{ label: t('含交易日'), value: t('{count} 天', { count: point.sessions }) }] : []),
  ]
}

/** One line on what the daily records of the period lack or had to have worked out again; empty when nothing. */
export function qualityNotes({ quality, range, account, first_date: first }: PerformancePayload): string[] {
  const inside = (days: string[]) => days.filter((day) => (!range.from || day >= range.from) && (!range.to || day <= range.to))
  const list = (days: string[]) => (days.length > 3 ? t('{list} 等', { list: days.slice(0, 3).join(t('、')) }) : days.join(t('、')))
  const missing = inside(quality.missing_sessions)
  const recomputed = inside(quality.recomputed_flow_days)
  const estimated = inside(quality.estimated_days)
  return [
    account === null && quality.source === 'snapshots' && first !== null && t('没有读到每日汇总，走势只来自 {day} 起的持仓快照', { day: first }),
    missing.length > 0 && t('缺 {count} 个交易日的记录（{days}），那几天的结果并在后一条里', { count: missing.length, days: list(missing) }),
    recomputed.length > 0 && t('{count} 天记下的资金进出有误，已按累计净投入重算', { count: recomputed.length }),
    estimated.length > 0 && t('{count} 天含估算', { count: estimated.length }),
    ...(quality.notes ?? []),
  ].filter((note): note is string => Boolean(note))
}

// ---------------------------------------------------------------------------------------------
// The daily records

/** The rows of the period, newest first. The base row belongs to the time before it, unless it is the first record. */
/** The months ("2026-12") whose days are all estimates, two or more: said once for the month instead of on every day. */
export function estimatedMonths(rows: Pick<PerformancePoint, 'date' | 'estimated'>[]): Set<string> {
  const days = new Map<string, boolean[]>()
  for (const { date, estimated } of rows) days.set(date.slice(0, 7), [...(days.get(date.slice(0, 7)) ?? []), estimated === true])
  return new Set([...days].filter(([, marks]) => marks.length > 1 && marks.every(Boolean)).map(([month]) => month))
}

export function dailyRecords({ points, first_date: first }: PerformancePayload): PerformancePoint[] {
  const own = points.length && points[0].source_date !== first && points[0].date !== first ? points.slice(1) : points
  return [...own].reverse()
}

/**
 * Whether all of a month's records are among the rows, so that the month's own figures (from the whole history) belong
 * on its row. Only the period's first month can begin before the period.
 */
export function wholeMonth(month: string, { range, first_date: first }: PerformancePayload): boolean {
  const start = `${month}-01`
  return !range.from || range.from <= start || (first !== null && first >= start)
}

/** Whether the period ends with the newest record there is (`months` is the whole history). */
export function endsNow({ range, as_of: last, months }: PerformancePayload): boolean {
  const newest = months.reduce((latest, { year, month }) => Math.max(latest, year * 12 + month), 0)
  return range.key !== 'custom' || (last !== null && parseInt(last, 10) * 12 + parseInt(last.slice(5), 10) === newest)
}

/** Whether the debt of a row is above zero (null: not known). */
export const hasDebt = (debt: string | null): boolean => decPositive(debt)
