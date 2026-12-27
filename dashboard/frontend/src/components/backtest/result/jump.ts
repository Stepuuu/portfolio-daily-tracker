// From a row of the details to its days on the chart, and back. The chart is above the details, so the page moves to it when it is not in
// view, and remembers where it came from.
import { useRef, useState } from 'react'
import type { Stretch } from '../shared/LinkedChart'

export interface Jump {
  /** Marks a trade by its number, or takes the mark away. */
  trade: (no: number | null) => void
  /** Shades a stretch of days: a month, a fall, the day of a dividend. */
  days: (stretch: Stretch) => void
}

/** Between the bar that stays in view and the chart. */
const GAP = 12

function moveTo(top: number, page: HTMLElement) {
  const still = window.matchMedia('(prefers-reduced-motion: reduce)').matches
  page.scrollTo({ top, behavior: still ? 'auto' : 'smooth' })
}

/** Brings the chart into view; `back` returns to the row, while there is a way back. */
export function useChartInView(): { show: () => void; back: (() => void) | null } {
  const from = useRef(0)
  const [away, setAway] = useState(false)
  const page = () => document.getElementById('main')
  const show = () => {
    const main = page()
    const chart = document.querySelector<HTMLElement>('[data-linked-chart]')
    // Its own controls, with what the page adds to them, come along.
    const whole = chart?.parentElement
    if (!main || !chart || !whole) return
    const [area, place] = [main.getBoundingClientRect(), whole.getBoundingClientRect()]
    const under = area.top + (main.querySelector('[role=toolbar]')?.clientHeight ?? 0) + GAP
    // Most of the price is in view: nothing moves.
    if (place.top >= under - GAP && chart.getBoundingClientRect().top + Math.min(300, chart.clientHeight) <= area.bottom) return
    from.current = main.scrollTop
    setAway(true)
    moveTo(Math.max(0, main.scrollTop + place.top - under), main)
  }
  const back = () => {
    const main = page()
    setAway(false)
    if (main) moveTo(from.current, main)
  }
  return { show, back: away ? back : null }
}
