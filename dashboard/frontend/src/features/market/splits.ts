// Prices across a split. A source that answers unadjusted bars shows a 1-to-2 split as a fall of half: averages, the
// change of the period, the highest price and the owner's average cost (which the ledger has already divided) would
// all be wrong. When the ledger holds the split, the prices before it are divided by its ratio, so that the whole
// chart is in today's shares. Volumes stay as they were traded. Pure TypeScript so node tests can load it.
import type { Bar, BarsPayload } from './candles.ts'

/** A split as the ledger has it: new shares per old share. */
export interface Split { date: string; ratio: string }

export interface SplitBars {
  bars: Bar[]
  /** The splits the earlier prices were divided for, with the first day at the new price; the newest last. */
  applied: Split[]
}

/** The ledger's day may be the day the shares arrived: the price's own day is looked for this many bars around it. */
const AROUND = 5

/** Whether the bars are as traded, so that a split shows as a jump. */
export const isUnadjusted = (payload: Pick<BarsPayload, 'adjust'>) => !payload.adjust || payload.adjust === 'none' || payload.adjust === 'raw'

/** The opening of bar `at` against the close before it is nearer to the split's ratio than to no split at all. */
function jumps(bars: Bar[], at: number, ratio: number): boolean {
  const before = bars[at - 1]?.close
  const open = bars[at]?.open
  if (!before || !open) return false
  return Math.abs(Math.log(before / open / ratio)) < Math.abs(Math.log(ratio)) / 2
}

/** The first bar at the new price; the number of bars when all of them are older; null when no jump shows the split. */
function firstAfter(bars: Bar[], date: string, ratio: number): number | null {
  const next = bars.findIndex((bar) => bar.date >= date)
  const day = next < 0 ? bars.length : next
  for (let away = 0; away <= AROUND; away += 1) {
    for (const at of away ? [day - away, day + away] : [day]) if (at > 0 && at < bars.length && jumps(bars, at, ratio)) return at
  }
  return next < 0 ? bars.length : null
}

/** Several accounts book the same split once each: it divides the prices once. */
export function splitAdjusted(bars: Bar[], splits: Split[]): SplitBars {
  const found = new Map<number, Split & { factor: number }>()
  for (const { date, ratio } of splits) {
    const factor = Number(ratio) // exact-ok: prices of a drawing, rounded where they are printed
    if (!Number.isFinite(factor) || factor <= 0 || factor === 1) continue
    const at = firstAfter(bars, date, factor)
    if (at !== null && at > 0 && !found.has(at)) found.set(at, { date: bars[at]?.date ?? date, ratio, factor })
  }
  if (!found.size) return { bars, applied: [] }
  const order = [...found.entries()].sort((a, b) => a[0] - b[0])
  const price = (value: number | null, by: number) => (value === null ? null : Math.round((value / by) * 1e6) / 1e6) // exact-ok: prices of a drawing
  return {
    applied: order.map(([, { date, ratio }]) => ({ date, ratio })),
    bars: bars.map((bar, index) => {
      const by = order.reduce((product, [at, { factor }]) => (index < at ? product * factor : product), 1)
      return by === 1 ? bar : { ...bar, open: price(bar.open, by), high: price(bar.high, by), low: price(bar.low, by), close: price(bar.close, by) }
    }),
  }
}
