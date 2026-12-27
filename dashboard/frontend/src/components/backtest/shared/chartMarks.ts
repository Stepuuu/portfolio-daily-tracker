// The marks on the price pane and the shaded days on every pane, painted by us: the library's own markers are arrows with a stem, which
// pile up into a wall as soon as a method trades often. Triangles, hollow triangles for orders that were not filled, diamonds for
// dividends and splits on the lower edge; the trade being looked at is larger. Where many fall on a few pixels, those without room are a
// short thin line each, and all of them lie under the price.
import type { IChartApi, IPanePrimitive, IPrimitivePaneRenderer, ISeriesApi, Logical, SeriesType, Time } from 'lightweight-charts'
import { inOrder, isChosen, type Mark } from './chartData.ts'

type Target = Parameters<IPrimitivePaneRenderer['draw']>[0]

export interface MarkColors { accent: string; warn: string; event: string; surface: string }

export interface MarkState {
  marks: Mark[]
  colors: MarkColors
  /** Half size: there are too many for the room. */
  small: boolean
  /** Those that are a short line instead of a triangle. */
  ticks: ReadonlySet<Mark>
  selected: number | null
}

const HALF = { normal: 4.5, small: 2.75, selected: 6 }
const GAP = 5
/** A short line: its height, and how much of its colour it has. */
const TICK = { height: 5, strength: 0.55 }

function triangle(ctx: CanvasRenderingContext2D, x: number, y: number, half: number, up: boolean) {
  const tip = up ? y : y + half * 1.6
  const foot = up ? y + half * 1.6 : y
  ctx.beginPath()
  ctx.moveTo(x, tip)
  ctx.lineTo(x + half, foot)
  ctx.lineTo(x - half, foot)
  ctx.closePath()
}

/** The marks of the price pane. `price` is on the scale the candles are drawn on. */
export class MarksPrimitive implements IPanePrimitive<Time> {
  private readonly chart: IChartApi
  private readonly series: ISeriesApi<SeriesType>
  private state: MarkState
  private redraw: (() => void) | null = null
  private readonly views: { zOrder: () => 'top' | 'bottom'; renderer: () => IPrimitivePaneRenderer }[]

  constructor(chart: IChartApi, series: ISeriesApi<SeriesType>, state: MarkState) {
    this.chart = chart
    this.series = series
    this.state = state
    this.views = (['bottom', 'top'] as const).map((layer) => ({ zOrder: () => layer, renderer: () => ({ draw: (target) => this.draw(target, layer) }) }))
  }

  /** Many marks lie under the price; few of them, dividends and the trade that is looked at lie over it. */
  private layerOf(mark: Mark): 'top' | 'bottom' {
    const { small, ticks, selected } = this.state
    return mark.kind !== 'event' && !isChosen(mark, selected) && (small || ticks.has(mark)) ? 'bottom' : 'top'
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

  set(changes: Partial<MarkState>) {
    this.state = { ...this.state, ...changes }
    this.redraw?.()
  }

  private draw(target: Target, layer: 'top' | 'bottom') {
    const { marks, colors, small, ticks, selected } = this.state
    const time = this.chart.timeScale()
    target.useMediaCoordinateSpace(({ context: ctx, mediaSize }) => {
      ctx.save()
      ctx.lineJoin = 'round'
      // The selected trade last, so that no neighbour covers it.
      for (const mark of inOrder(marks, selected)) {
        if (this.layerOf(mark) !== layer) continue
        const x = time.logicalToCoordinate(mark.index as Logical)
        if (x === null || x < -8 || x > mediaSize.width + 8) continue
        const chosen = isChosen(mark, selected)
        if (mark.kind === 'event') {
          const y = mediaSize.height - 7
          ctx.beginPath()
          ctx.moveTo(x, y - 4)
          ctx.lineTo(x + 3.5, y)
          ctx.lineTo(x, y + 4)
          ctx.lineTo(x - 3.5, y)
          ctx.closePath()
          ctx.fillStyle = colors.event
          ctx.strokeStyle = colors.surface
          ctx.lineWidth = 2
          ctx.stroke()
          ctx.fill()
          continue
        }
        const at = mark.price === null ? null : this.series.priceToCoordinate(mark.price)
        if (at === null) continue
        const half = chosen ? HALF.selected : small ? HALF.small : HALF.normal
        const below = mark.side === 'below'
        if (!chosen && ticks.has(mark)) {
          ctx.fillStyle = mark.kind === 'missed' ? colors.warn : colors.accent
          ctx.globalAlpha = TICK.strength
          ctx.fillRect(x - 0.5, below ? at + GAP : at - GAP - TICK.height, 1, TICK.height)
          ctx.globalAlpha = 1
          continue
        }
        triangle(ctx, x, below ? at + GAP : at - GAP - half * 1.6, half, below)
        if (mark.kind === 'missed') {
          ctx.fillStyle = colors.surface
          ctx.strokeStyle = colors.warn
          ctx.lineWidth = 1.25
          ctx.fill()
          ctx.stroke()
          continue
        }
        // A thin edge in the colour of the ground keeps neighbours and candles apart.
        ctx.strokeStyle = colors.surface
        ctx.lineWidth = small && !chosen ? 1 : 2
        ctx.stroke()
        ctx.fillStyle = colors.accent
        ctx.fill()
      }
      ctx.restore()
    })
  }
}

export interface Band { from: number; to: number; color: string }

/** Shaded days: the trade that is selected, and the days before the run that only feed the method's lines. */
export class BandPrimitive implements IPanePrimitive<Time> {
  private readonly chart: IChartApi
  private bands: Band[] = []
  private redraw: (() => void) | null = null
  private readonly views: { zOrder: () => 'bottom'; renderer: () => IPrimitivePaneRenderer }[]

  constructor(chart: IChartApi) {
    this.chart = chart
    this.views = [{ zOrder: () => 'bottom', renderer: () => ({ draw: (target) => this.draw(target) }) }]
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

  set(bands: Band[]) {
    this.bands = bands
    this.redraw?.()
  }

  private draw(target: Target) {
    const time = this.chart.timeScale()
    target.useMediaCoordinateSpace(({ context: ctx, mediaSize }) => {
      for (const { from, to, color } of this.bands) {
        const [left, right] = [time.logicalToCoordinate(from as Logical), time.logicalToCoordinate(to as Logical)]
        if (left === null || right === null || right < 0 || left > mediaSize.width) continue
        ctx.fillStyle = color
        ctx.fillRect(left, 0, Math.max(1, right - left), mediaSize.height)
      }
    })
  }
}
