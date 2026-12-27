// What happened on a day, on the price pane: a dividend or a split as a diamond on the lower edge with what was paid beside it while there
// is room, and a day in question as an amber dot on the same edge.
import type { IChartApi, IPanePrimitive, IPrimitivePaneRenderer, Logical, Time } from 'lightweight-charts'

type Target = Parameters<IPrimitivePaneRenderer['draw']>[0]

export interface DayMark {
  index: number
  kind: 'event' | 'doubt'
  /** "¥28", "10送8"; empty for a day in question. */
  text: string
}

export interface DayMarkColors { warn: string; event: string; surface: string; text: string }

/** Pixels between two marks under which only the diamonds are drawn. */
const ROOM = 14

export class DayMarksPrimitive implements IPanePrimitive<Time> {
  private redraw: (() => void) | null = null
  private readonly views: { zOrder: () => 'top'; renderer: () => IPrimitivePaneRenderer }[]

  constructor(private readonly chart: IChartApi, private readonly marks: DayMark[], private colors: DayMarkColors) {
    this.views = [{ zOrder: () => 'top', renderer: () => ({ draw: (target) => this.draw(target) }) }]
  }

  attached({ requestUpdate }: { requestUpdate: () => void }) {
    this.redraw = requestUpdate
  }

  detached() {
    this.redraw = null
  }

  paneViews() {
    return this.views
  }

  set({ colors }: { colors: DayMarkColors }) {
    this.colors = colors
    this.redraw?.()
  }

  private draw(target: Target) {
    const time = this.chart.timeScale()
    const font = this.chart.options().layout.fontFamily
    target.useMediaCoordinateSpace(({ context: ctx, mediaSize }) => {
      const placed = this.marks.flatMap((mark) => {
        const x = time.logicalToCoordinate(mark.index as Logical)
        return x === null || x < -8 || x > mediaSize.width + 8 ? [] : [{ ...mark, x: x as number }]
      })
      ctx.save()
      ctx.font = `11px ${font}`
      ctx.textBaseline = 'middle'
      const events = placed.filter(({ kind }) => kind === 'event')
      const widths = events.map(({ text }) => ctx.measureText(text).width)
      const named = events.every(({ x }, at) => at + 1 === events.length || events[at + 1].x - x >= widths[at] + ROOM)
      const y = mediaSize.height - 8
      events.forEach(({ x, text }, at) => {
        ctx.beginPath()
        ctx.moveTo(x, y - 4)
        ctx.lineTo(x + 3.5, y)
        ctx.lineTo(x, y + 4)
        ctx.lineTo(x - 3.5, y)
        ctx.closePath()
        ctx.strokeStyle = this.colors.surface
        ctx.lineWidth = 3
        ctx.lineJoin = 'round'
        ctx.stroke()
        ctx.fillStyle = this.colors.event
        ctx.fill()
        if (!named) return
        // On the side where it stays inside the chart, with an edge of the ground so that a candle under it does not run into it.
        const left = x + 7 + widths[at] > mediaSize.width - 2
        const start = left ? x - 7 - widths[at] : x + 7
        ctx.strokeText(text, start, y)
        ctx.fillStyle = this.colors.text
        ctx.fillText(text, start, y)
      })
      for (const { x, kind } of placed) {
        if (kind !== 'doubt') continue
        ctx.beginPath()
        ctx.arc(x, y, 3.5, 0, 2 * Math.PI)
        ctx.strokeStyle = this.colors.surface
        ctx.lineWidth = 2
        ctx.stroke()
        ctx.fillStyle = this.colors.warn
        ctx.fill()
      }
      ctx.restore()
    })
  }
}
