// What every chart on a canvas writes beside itself (lightweight-charts): the dates under it and the values at its right edge. The library
// names a date that an edge cuts in half, a single day between two months where there is no room for the next one ("12-15" after
// 9月), and a value that then stands half behind the label of a line's last value. Those are left out here, in one place for all charts.
import type { IChartApi, ISeriesApi, MismatchDirection, SeriesType, Time } from 'lightweight-charts'

/** Half the width of a date. */
const HALF = 18
/** From this many bars on the axis is named by months and years only. */
const MONTHS_FROM = 130
/** The library gives the kind of a mark as a number: 0 a year, 1 a month, from 2 on a day. */
const WEIGHTS = ['year', 'month', 'day'] as const
export type Weight = (typeof WEIGHTS)[number]

/** Whether the date of a bar is named, with the bars that stand whole between the edges. */
export const named = (index: number, weight: Weight, [from, to]: [number, number]): boolean =>
  index >= from && index <= to && !(weight === 'day' && to - from > MONTHS_FROM)

/**
 * Names the dates of a chart. The library keeps a name until it is told anew, so `moved` is called whenever other bars are in view and the names
 * are told once the chart stands still.
 */
export function nameDates(chart: IChartApi, indexOf: (time: number) => number, tick: (index: number, weight: Weight) => string): { moved: () => void; stop: () => void } {
  const scale = chart.timeScale()
  let whole: [number, number] = [-Infinity, Infinity]
  let still = 0
  const tell = () => chart.applyOptions({
    timeScale: {
      tickMarkFormatter: (time: Time, type: number) => {
        const [index, weight] = [indexOf(time as number), WEIGHTS[Math.min(type, 2)]]
        return named(index, weight, whole) ? tick(index, weight) : ''
      },
    },
  })
  const read = () => {
    const next: [number, number] = [scale.coordinateToLogical(HALF) ?? -Infinity, scale.coordinateToLogical(scale.width() - HALF) ?? Infinity]
    if (next[0] === whole[0] && next[1] === whole[1]) return
    whole = next
    tell()
  }
  tell()
  return { moved: () => { window.clearTimeout(still); still = window.setTimeout(read, 80) }, stop: () => window.clearTimeout(still) }
}

/**
 * Lines of a pane that begin at 100, drawn as returns from 0: the library puts its marks at round numbers of what it is given, and 500 of a net value
 * is +400 %. A logarithmic scale has no 0, there they stay as they are.
 */
export const fromZero = (log: boolean, base = 100) => {
  const less = log ? 0 : base
  return {
    at: (value: number) => value - less,
    line: (values: (number | null)[]) => (less ? values.map((value) => (value === null ? null : value - less)) : values),
    said: (words: (value: number) => string) => (value: number) => words(value + less),
  }
}

/** The bar at a place, or the one before it. */
const LEFT = -1 as MismatchDirection

/** A value of the axis closer than this to the label of a last value would look out from under it. */
const COVERED = 15

/** The marks of an axis whose series show their last value: those behind such a label are left empty; their line of the grid stays. `own`: values
 *  that have a label of their own there. */
export function clearMarks(chart: IChartApi, series: () => ISeriesApi<SeriesType>[], mark: (value: number) => string, own: number[] = []): (values: number[]) => string[] {
  return (values) => {
    const labels = series().flatMap((one, place) => {
      if (place === 0 && own.length) return own.map((value) => one.priceToCoordinate(value)).filter((at) => at !== null)
      if (!one.options().lastValueVisible) return []
      const point = one.dataByIndex(chart.timeScale().getVisibleLogicalRange()?.to ?? Infinity, LEFT) as { value?: number; close?: number } | null
      const value = point?.value ?? point?.close
      const at = value === undefined ? null : one.priceToCoordinate(value)
      return at === null ? [] : [at]
    })
    return values.map((value) => {
      const at = labels.length ? series()[0].priceToCoordinate(value) : null
      return at !== null && labels.some((label) => Math.abs(label - at) < COVERED) ? '' : mark(value)
    })
  }
}

/**
 * The stretch that was asked for. It stands until somebody moves the chart by hand: the chart may have no width yet when it is asked, is drawn
 * again with other lines, and changes its width when the numbers at its edge get longer; the library then keeps the width of a day and
 * would lose the first days of "全部".
 */
export interface Wish<View> { set: (view: View) => void; take: (now: View | null) => View | null; drop: () => void }
export function wishFor<View extends { from: number; to: number }>(): Wish<View> {
  let wanted: View | null = null
  return { set: (view) => { wanted = view }, take: (now) => wanted ?? now, drop: () => { wanted = null } }
}
