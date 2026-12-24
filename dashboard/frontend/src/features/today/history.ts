// The saved days (`GET /api/tracker/performance`) as Today's hero shows them: the curve of the net assets, the
// point where they stand now, and one quiet line with this month, this year and the current drawdown. The
// server works every figure out; numbers appear here only to place marks on the chart. Pure TypeScript.
import { fmtAmount, fmtRatio, type Shown } from '../../lib/format.ts'
import type { PerformancePayload, PerformancePoint, PeriodResult } from '../performance/types.ts'
import { monthWord, t } from '../../lib/i18n.ts'

export type CurveRange = '1m' | '3m' | '1y' | 'all'

export const CURVE_RANGES: { value: CurveRange; label: string }[] = [
  { value: '1m', label: t('1月') }, { value: '3m', label: t('3月') }, { value: '1y', label: t('1年') }, { value: 'all', label: t('全部') },
]

/** A line needs two saved days. */
export const MIN_DAYS = 2

export interface Curve {
  dates: string[]
  values: number[]
  valueText: string[]
  contributed: number[]
  contributedText: string[]
  /** The day's result, for the readout; null on the first row. */
  dayText: (string | null)[]
}

const mark = (value: string) => Number(value) // exact-ok: where a point is drawn; the text comes from the string

export function curveOf(points: PerformancePoint[]): Curve {
  return {
    dates: points.map((point) => point.date),
    values: points.map((point) => mark(point.value)),
    valueText: points.map((point) => fmtAmount(point.value, 'CNY').text),
    contributed: points.map((point) => mark(point.contributed)),
    contributedText: points.map((point) => fmtAmount(point.contributed, 'CNY').text),
    dayText: points.map((point) => (point.pnl === null ? null : fmtAmount(point.pnl, 'CNY', { signed: true }).text)),
  }
}

/** The curve's position for a decimal string. */
export const chartPosition = mark

export interface RecordFigure {
  /** 本月, 今年, 当前回撤; an earlier month or year is named ("11月", "2025年"). */
  label: string
  /** A percentage. */
  value: Shown | null
  /** The amount behind it, or how long it has lasted. */
  detail: string | null
  /** Why there is no value. */
  reason: string | null
  /** The signed result takes the up/down colour. */
  signed: boolean
}

export interface RecordLine {
  /** The last saved day (its real date). */
  date: string
  figures: RecordFigure[]
}

function period(label: string, result: PeriodResult | undefined): RecordFigure {
  return {
    label,
    value: result?.return ? fmtRatio(result.return, { signed: true }) : null,
    detail: result?.pnl ? fmtAmount(result.pnl, 'CNY', { signed: true }).text : null,
    reason: result ? null : t('这段时间没有记录'),
    signed: true,
  }
}

/**
 * This month, this year and the current drawdown, all from the request for the whole history: they never
 * change with the range of the curve. `today` is the page's date (Beijing). Null without two saved days.
 */
export function recordLine(payload: PerformancePayload | undefined, today: string | null): RecordLine | null {
  const last = payload?.points[payload.points.length - 1]
  if (!payload || !last || payload.points.length < MIN_DAYS) return null
  const [year, month] = last.date.split('-')
  const inYear = (item: { year: number }) => String(item.year) === year
  const inMonth = (item: { month: number }) => String(item.month).padStart(2, '0') === month
  const drop = payload.current_drawdown
  return {
    date: last.source_date,
    figures: [
      period(today?.slice(0, 7) === last.date.slice(0, 7) ? t('本月') : t('{month}月', { month: monthWord(month) }),
        payload.months.find((item) => inYear(item) && inMonth(item))),
      period(today?.slice(0, 4) === year ? t('今年') : t('{year}年', { year }), payload.years.find(inYear)),
      {
        label: t('当前回撤'),
        value: drop.value === null ? null : fmtRatio(drop.value),
        detail: drop.value !== null && drop.peak_date && drop.days_since_peak ? t('自 {peak_date} 高点，{days_since_peak} 天', { peak_date: drop.peak_date, days_since_peak: drop.days_since_peak }) : null,
        reason: drop.reason,
        signed: true,
      },
    ],
  }
}

/** Whole days from one date to a later one; null when either is not a date. */
export function daysBetween(from: string, to: string | null): number | null {
  const days = (Date.parse(`${to ?? ''}T00:00:00Z`) - Date.parse(`${from}T00:00:00Z`)) / 86_400_000
  return Number.isFinite(days) ? days : null
}
