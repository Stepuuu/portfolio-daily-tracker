// Fictional series for the chart section of the gallery: the same on every load, no real prices. Geometry
// numbers and the strings a page would get from the backend are made here side by side.
export interface Day {
  date: string
  value: number
  contributed: number
  own: number
  index: number
  drawdown: number
}

/** A small repeatable generator (mulberry32). */
function random(seed: number): () => number {
  let state = seed
  return () => {
    state = (state + 0x6d2b79f5) | 0
    let t = Math.imul(state ^ (state >>> 15), 1 | state)
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296
  }
}

function weekdays(from: string, count: number): string[] {
  const out: string[] = []
  const day = new Date(`${from}T00:00:00Z`)
  while (out.length < count) {
    if (day.getUTCDay() % 6 !== 0) out.push(day.toISOString().slice(0, 10))
    day.setUTCDate(day.getUTCDate() + 1)
  }
  return out
}

/** Days on which the fictional owner paid money in or took some out. */
export const FLOWS: { index: number; amount: number }[] = [
  { index: 24, amount: 60000 }, { index: 88, amount: 45000 }, { index: 151, amount: -30000 }, { index: 197, amount: 80000 },
]

export const days: Day[] = (() => {
  const next = random(20261117)
  const dates = weekdays('2025-10-20', 282)
  let own = 1
  let index = 1
  let contributed = 520000
  let value = 520000
  let peak = 1
  return dates.map((date, i) => {
    if (i > 0) {
      const market = (next() - 0.485) * 0.018
      const season = i > 120 && i < 190 ? -0.0026 : i > 210 ? 0.0011 : 0.0004
      index *= 1 + market
      const move = market * 0.9 + (next() - 0.5) * 0.017 + season
      own *= 1 + move
      value *= 1 + move
      const flow = FLOWS.find((item) => item.index === i)?.amount ?? 0
      value += flow
      contributed += flow
      peak = Math.max(peak, own)
    }
    return { date, value, contributed, own: own - 1, index: index - 1, drawdown: own / peak - 1 }
  })
})()

export const RANGES = [
  { value: '1m', label: '1月' }, { value: '3m', label: '3月' }, { value: '6m', label: '6月' }, { value: 'all', label: '全部' },
]
export const RANGE_DAYS: Record<string, number> = { '1m': 22, '3m': 64, '6m': 128, all: days.length }

export const heatmap = [
  {
    year: 2026,
    months: [
      { month: 1, ratio: '0.0312' }, { month: 2, ratio: '-0.0085' }, { month: 3, ratio: '0.0714' }, { month: 4, ratio: '-0.0231' },
      { month: 5, ratio: '-0.0862' }, { month: 6, ratio: '-0.0477' }, { month: 7, ratio: '0.0049' }, { month: 8, ratio: '0.0268' },
      { month: 9, ratio: '0' }, { month: 10, ratio: null, title: '10-14 至 10-22 没有记录' }, { month: 11, ratio: '0.0193', partial: true, title: '截至 11-17' },
    ],
    total: '-0.0146',
  },
  {
    year: 2025,
    months: [{ month: 10, ratio: '-0.0121', partial: true, title: '从 10-20 开始记录' }, { month: 11, ratio: '0.0402' }, { month: 12, ratio: '0.0067' }],
    total: '0.0346',
  },
]
