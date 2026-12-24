// Chart geometry for every time series and bar list: axis ticks, date ticks, line and area paths, the point
// under a pointer, bar lengths. Pure TypeScript (no React, no `@/` imports) so node tests can load it.
//
// Everything here is pixels and axis marks, never a figure: the numbers a chart prints come from the page
// (`display`), as the backend sent them. Rounding in this file is therefore about pixels and tick positions.

export type Point = number | null

const finite = (value: unknown): value is number => typeof value === 'number' && Number.isFinite(value)

/** One decimal of a pixel: enough for a smooth line, short enough for a path. */
const px = (value: number) => String(Math.round(value * 10) / 10) // exact-ok: pixels

/** A pixel position in the middle of a device pixel, so a 1 px line is drawn crisp. */
export const crisp = (value: number) => Math.round(value - 0.5) + 0.5 // exact-ok: pixels

// ---------------------------------------------------------------------------------------------
// The value axis

export interface ValueAxis {
  /** The values at the bottom and the top of the plot. */
  min: number
  max: number
  /** Round values inside [min, max], rising: one gridline each. */
  ticks: number[]
}

const STEPS = [1, 2, 2.5, 4, 5, 10]

/** `k * step` without binary dust (0.30000000000000004 → 0.3). */
const clean = (value: number) => Number(value.toPrecision(12)) + 0 // exact-ok: an axis mark; + 0 turns -0 into 0

function ticksWithin(min: number, max: number, step: number): number[] {
  const slack = step * 1e-9
  const out: number[] = []
  for (let k = Math.ceil((min - slack) / step); k * step <= max + slack; k += 1) out.push(clean(k * step)) // exact-ok: axis marks
  return out
}

/** Round steps from fine to coarse around `range / 4`. */
function stepsFor(range: number): number[] {
  const base = 10 ** Math.floor(Math.log10(range / 4)) // exact-ok: the decade of the axis step
  return [...STEPS, ...STEPS.map((step) => step * 10), 100].map((step) => clean(step * base))
}

/**
 * The value axis for these values: a little air above and below, and 3 or 4 round ticks. When no round step
 * puts three ticks inside, the axis grows on the nearer side to the next one. Values that are all the same
 * sit in the middle of a small range. `label` drops a step so fine that two ticks would read the same.
 * Null without any value.
 */
export function valueAxis(
  values: Point[], options: { include?: number[]; pad?: number; label?: (value: number) => string } = {},
): ValueAxis | null {
  const all = [...values, ...(options.include ?? [])].filter(finite)
  if (!all.length) return null
  let min = Infinity
  let max = -Infinity
  for (const value of all) {
    if (value < min) min = value
    if (value > max) max = value
  }
  const size = Math.max(Math.abs(min), Math.abs(max))
  // All zero: there is no scale to read, only the line at 0.
  if (size === 0) return { min: -1, max: 1, ticks: [0] }
  if (max - min <= size * 1e-9) {
    const half = size * 0.02
    min -= half
    max += half
  } else {
    const air = (max - min) * (options.pad ?? 0.06)
    min -= air
    max += air
  }
  const range = max - min
  let fallback: ValueAxis | null = null
  for (const step of stepsFor(range)) {
    let ticks = ticksWithin(min, max, step)
    if (ticks.length > 4) continue
    let lo = min
    let hi = max
    while (ticks.length < 3) {
      const below = clean((ticks[0] ?? Math.ceil(min / step) * step) - step) // exact-ok: the next axis mark
      const above = clean((ticks[ticks.length - 1] ?? below) + step)
      if (lo - below <= above - hi) lo = below
      else hi = above
      ticks = ticksWithin(lo, hi, step)
    }
    const axis = { min: lo, max: hi, ticks }
    const label = options.label
    if (!label || new Set(ticks.map(label)).size === ticks.length) return axis
    fallback ??= axis
  }
  return fallback
}

/**
 * Axis labels with the same number of decimals ("1", "0.98" → "1.00", "0.98"), among those with the same unit.
 * A label without a number, and a plain 0, stay as they are.
 */
export function evenLabels(labels: string[]): string[] {
  const parts = labels.map((label) => /^(\D*[\d,]+)(?:\.(\d+))?(\D*)$/.exec(label))
  const places = new Map<string, number>()
  for (const part of parts) if (part) places.set(part[3], Math.max(places.get(part[3]) ?? 0, part[2]?.length ?? 0))
  return labels.map((label, index) => {
    const part = parts[index]
    const wanted = part ? places.get(part[3])! : 0
    if (!part || !wanted || label === '0') return label
    return `${part[1]}.${(part[2] ?? '').padEnd(wanted, '0')}${part[3]}`
  })
}

/** About how many pixels a 12 px label takes: Chinese characters are square, digits a little over half, % nearly square. */
export const labelWidth = (text: string) =>
  [...text].reduce((sum, char) => sum + (char.charCodeAt(0) > 0x2e7f ? 12 : char === '%' ? 11 : 7), 0) // exact-ok: pixels

export interface PlacedTick extends DateTick {
  anchor: 'start' | 'middle' | 'end'
  /** Where the label is anchored. */
  x: number
}

/** The date labels in their places, without those that would touch another: the first one gives way when it had to be
 * pushed in from the edge, as the rest are evenly spaced, else the later one. `width` includes the room right of the
 * plot, `single` is a chart of one day. */
export function placedTicks(ticks: DateTick[], x: Scale, width: number, single = false): PlacedTick[] {
  const placed: PlacedTick[] = []
  let free = -Infinity
  for (const tick of ticks) {
    const at = x(tick.index)
    const wide = labelWidth(tick.label)
    const anchor = !single && at < wide / 2 ? 'start' : at + wide / 2 > width ? 'end' : 'middle'
    const left = anchor === 'start' ? 0 : anchor === 'end' ? width - wide : at - wide / 2
    if (left < free) {
      if (placed.length !== 1 || placed[0].anchor !== 'start') continue
      placed.pop()
    }
    free = left + wide + 3 // labelWidth is already a little generous
    placed.push({ ...tick, anchor, x: anchor === 'start' ? 0 : anchor === 'end' ? width : at })
  }
  return placed
}

/** Where the word beside the ring of the live value stands: the distance from the ring to the text's base line. */
export const LIVE_NAME = { over: -9, under: 17 } as const
/** What the word takes over and under its base line, with a little air to the plot's edge. */
const WORD = { over: 12, under: 7 }

/**
 * Whether the word beside the live ring stands over it: on the side away from the line that comes from `end`, unless it
 * would leave the plot there (`top` to `floor`). All in pixels from the top.
 */
export function liveNameOver({ live, end, top, floor }: { live: number; end: number; top: number; floor: number }): boolean {
  const over = live + LIVE_NAME.over - WORD.over >= top
  const under = live + LIVE_NAME.under + WORD.under <= floor
  return live <= end ? over || !under : over && !under
}

/** Pixels from the top for a value, in a plot `height` pixels high. */
export function yScale(axis: Pick<ValueAxis, 'min' | 'max'>, height: number): (value: number) => number {
  const range = axis.max - axis.min || 1
  return (value) => (1 - (value - axis.min) / range) * height
}

// ---------------------------------------------------------------------------------------------
// The date axis: one step per trading day

export interface AxisOptions {
  /** Candles and columns: each day has a slot and sits in its middle. Lines run from edge to edge. */
  band?: boolean
}

/** Pixels from the left for the day at `index`; a single day sits in the middle. */
export function xScale(count: number, width: number, { band = false }: AxisOptions = {}): (index: number) => number {
  if (band) return (index) => ((index + 0.5) / Math.max(1, count)) * width
  if (count < 2) return () => width / 2
  return (index) => (index / (count - 1)) * width
}

/** The day nearest to a horizontal position; positions outside the plot give the first or last day. */
export function indexAt(count: number, width: number, offsetX: number, { band = false }: AxisOptions = {}): number {
  if (count < 2 || width <= 0) return 0
  const at = band ? Math.floor((offsetX / width) * count) : Math.round((offsetX / width) * (count - 1)) // exact-ok: an index
  return Math.max(0, Math.min(count - 1, at))
}

export interface DateTick {
  index: number
  label: string
}

const DATE = /^(\d{4})-(\d{2})-(\d{2})/

/** Months since year 0, for aligning month ticks to the calendar; null for something that is not a date. */
function monthOf(date: string): number | null {
  const match = DATE.exec(date)
  return match ? Number(match[1]) * 12 + Number(match[2]) - 1 : null // exact-ok: calendar arithmetic
}

/**
 * Three to six date marks: the first day of a month ("2026-03"), every 1, 2, 3, 6, 12 or 24 months, or evenly
 * spaced days ("03-12") when the period is too short for months. `max` is how many labels fit (at most 6).
 */
export function dateTicks(dates: string[], max = 6): DateTick[] {
  const count = dates.length
  if (!count) return []
  const limit = Math.max(1, Math.min(6, max))
  if (count === 1 || limit === 1) return [{ index: 0, label: dates[0] }]
  const starts: { index: number; month: number }[] = []
  let previous = monthOf(dates[0])
  for (let index = 1; index < count; index += 1) {
    const month = monthOf(dates[index])
    if (month !== null && month !== previous) starts.push({ index, month })
    previous = month
  }
  // The first day counts as the start of its month only when it is one (weekends and holidays allowed for).
  const firstMonth = monthOf(dates[0])
  if (firstMonth !== null && Number(DATE.exec(dates[0])![3]) <= 5) starts.unshift({ index: 0, month: firstMonth }) // exact-ok: a day of the month
  for (const step of [1, 2, 3, 6, 12, 24, 60]) {
    const ticks = starts.filter((start) => start.month % step === 0)
    if (ticks.length > limit) continue
    if (ticks.length < Math.min(3, limit)) break
    return ticks.map(({ index }) => ({ index, label: dates[index].slice(0, 7) }))
  }
  // Too short for months: days, evenly spaced, the first and the last included.
  const wanted = Math.min(limit, count)
  const lastMonth = monthOf(dates[count - 1])
  const long = firstMonth !== null && lastMonth !== null && lastMonth - firstMonth > 9
  return Array.from({ length: wanted }, (_, k) => {
    const index = Math.round((k * (count - 1)) / (wanted - 1)) // exact-ok: an index
    // Steps that are no dates (a parameter: "5", "20") are named as they are.
    const text = firstMonth === null ? dates[index] : long ? dates[index].slice(0, 7) : dates[index].slice(5)
    return { index, label: text }
  }).filter((tick, k, all) => k === 0 || (tick.index !== all[k - 1].index && tick.label !== all[k - 1].label))
}

// ---------------------------------------------------------------------------------------------
// Paths

type Scale = (value: number) => number

/** Consecutive days with a value, as [first, last] index pairs. */
export function runs(values: Point[]): [number, number][] {
  const out: [number, number][] = []
  let start = -1
  for (let index = 0; index <= values.length; index += 1) {
    const has = index < values.length && finite(values[index])
    if (has && start < 0) start = index
    if (!has && start >= 0) {
      out.push([start, index - 1])
      start = -1
    }
  }
  return out
}

/** The line through the values; a missing day breaks it (nothing is drawn across the gap). */
export function linePath(values: Point[], x: Scale, y: Scale): string {
  let path = ''
  for (const [from, to] of runs(values)) {
    for (let index = from; index <= to; index += 1) {
      path += `${index === from ? 'M' : 'L'}${px(x(index))} ${px(y(values[index] as number))}`
    }
  }
  return path
}

/** Days with a value and none on either side: a line cannot show them, so they are drawn as dots. */
export function loneDays(values: Point[]): number[] {
  return runs(values).filter(([from, to]) => from === to).map(([from]) => from)
}

/** The area between the values and a horizontal base line, one closed shape per unbroken stretch. */
export function areaPath(values: Point[], x: Scale, y: Scale, base: number): string {
  let path = ''
  for (const [from, to] of runs(values)) {
    if (from === to) continue
    path += `M${px(x(from))} ${px(base)}`
    for (let index = from; index <= to; index += 1) path += `L${px(x(index))} ${px(y(values[index] as number))}`
    path += `L${px(x(to))} ${px(base)}Z`
  }
  return path
}

/** Like `areaPath` for something held from one day to the next (a quantity): level steps, half a day either side. */
export function stepAreaPath(values: Point[], width: number, y: Scale, base: number): string {
  const count = values.length
  const x = xScale(count, width)
  const half = count > 1 ? width / (count - 1) / 2 : width / 2
  const edge = (value: number) => px(Math.max(0, Math.min(width, value)))
  let path = ''
  for (const [from, to] of runs(values)) {
    path += `M${edge(x(from) - half)} ${px(base)}`
    for (let index = from; index <= to; index += 1) {
      const level = px(y(values[index] as number))
      path += `L${edge(x(index) - half)} ${level}L${edge(x(index) + half)} ${level}`
    }
    path += `L${edge(x(to) + half)} ${px(base)}Z`
  }
  return path
}

/** The day with the lowest value below 0, or null when none is. */
export function deepestDay(values: Point[]): number | null {
  let deepest: number | null = null
  values.forEach((value, index) => {
    if (finite(value) && value < 0 && (deepest === null || value < (values[deepest] as number))) deepest = index
  })
  return deepest
}

export interface Drawdown {
  /** The filled area hanging from 0, and its lower edge. */
  area: string
  line: string
  /** The deepest day and its value. */
  index: number
  value: number
}

/**
 * A drawdown strip: the area between 0 (the top) and each day's value (0 or negative), the deepest day at the
 * bottom. Null when nothing fell below its high point, so there is nothing to draw.
 */
export function drawdownArea(values: Point[], width: number, height: number): Drawdown | null {
  const index = deepestDay(values)
  if (index === null || width <= 0) return null
  const deepest = values[index] as number
  const capped = values.map((value) => (finite(value) ? Math.min(0, value) : null))
  const x = xScale(values.length, width)
  const y = (value: number) => (value / deepest) * height
  return { area: areaPath(capped, x, y, 0), line: linePath(capped, x, y), index, value: deepest }
}

/** Neighbouring marked days joined into stretches ([3, 4, 5, 9] → [[3, 5], [9, 9]]). */
export function stretches(indexes: number[]): [number, number][] {
  const out: [number, number][] = []
  for (const index of [...new Set(indexes)].sort((a, b) => a - b)) {
    const last = out[out.length - 1]
    if (last && index === last[1] + 1) last[1] = index
    else out.push([index, index])
  }
  return out
}

// ---------------------------------------------------------------------------------------------
// Bars and cells

/**
 * Bar lengths as fractions of the space for them. 'signed': of the largest size, whichever its sign (each side
 * of the middle axis has that space). 'share': of the sum of the positive sizes, so the parts of a whole keep
 * their share when one item is negative; a negative or missing size has no bar (null). `max` replaces the largest
 * size or the sum, for several lists on one scale; nothing grows past 1.
 */
export function barFractions(sizes: Point[], mode: 'signed' | 'share', max?: number): Point[] {
  const own = mode === 'signed'
    ? Math.max(0, ...sizes.filter(finite).map(Math.abs))
    : sizes.reduce<number>((sum, size) => (finite(size) && size > 0 ? sum + size : sum), 0) // exact-ok: bar lengths, not a figure
  const full = finite(max) && max > 0 ? max : own
  return sizes.map((size) => {
    if (!finite(size) || (mode === 'share' && size < 0)) return null
    return full > 0 ? Math.min(1, Math.abs(size) / full) : 0
  })
}

export type HeatStep = 0 | 1 | 2 | 3 | 4

/** How strongly a month is shaded, by the size of its return: 0 none, then under 1%, 3%, 6%, and above. */
export function heatStep(ratio: number | null): HeatStep {
  if (!finite(ratio) || ratio === 0) return 0
  const size = Math.abs(ratio)
  return size < 0.01 ? 1 : size < 0.03 ? 2 : size < 0.06 ? 3 : 4
}

/** For a strip of figures: the column count, of those allowed, that leaves the fewest empty cells; the widest on a tie. */
export function stripColumns(cells: number, allowed: number[]): number {
  let best = allowed[0]
  let hole = Infinity
  for (const columns of allowed) {
    const empty = (columns - (cells % columns)) % columns
    if (empty < hole || (empty === hole && columns > best)) {
      best = columns
      hole = empty
    }
  }
  return best
}
