// Panes of any lines over one time axis (lightweight-charts), for the stored bars of a stock with as many indicators as are switched on,
// for several stocks on one scale and for a rolling choice beside holding. The chart of a result has its own engine (shared/chartEngine.ts),
// which knows trades and net values; this one is told what to draw, pane by pane, and knows days by their index.
// The library's settings are those of that engine, for the reasons given there.
import {
  CandlestickSeries, ColorType, CrosshairMode, HistogramSeries, LineSeries, LineStyle, PriceScaleMode, createChart,
  type IChartApi, type ISeriesApi, type LineWidth, type Logical, type SeriesType, type Time,
} from 'lightweight-charts'
import { dayTimes, drawsCandles, linePoints, volumeBucket, type View } from '../shared/chartData.ts'
import { clearMarks, fromZero, nameDates, wishFor, type Weight } from '../shared/chartAxes.ts'
import { BandPrimitive, type Band } from '../shared/chartMarks.ts'
import { chartColors, type LineLook, type Tokens } from '../shared/chartTheme.ts'
import { addVolume, type VolumeSeries } from '../shared/chartVolume.ts'
import { DayMarksPrimitive, type DayMark } from './dayMarks.ts'

type Line = (number | null)[]

export interface DrawnLine {
  key: string
  values: Line
  look: LineLook
  /** Drawn as columns from zero. */
  columns?: boolean
}

export interface DrawnPane {
  id: string
  /** Pixels. */
  height: number
  lines: DrawnLine[]
  candles?: { open: Line; high: Line; low: Line; close: Line }
  /** Columns from the bottom, days sharing one where there is no room for each. */
  volume?: Line
  /** Dotted lines at values people read the pane by. */
  guides?: number[]
  log?: boolean
  /** The value under the crosshair and at the end of a line, and a mark of the axis ('' for none). */
  value: (value: number) => string
  mark: (value: number) => string
  /** Lines that begin at this value are drawn from 0, as returns, so that the axis has round marks; `value` and `mark` still get the value itself. */
  zero?: number
  /** Room over and under what is drawn, as shares of the height. */
  margins: { top: number; bottom: number }
}

export interface TimeScene {
  dates: string[]
  panes: DrawnPane[]
  /** On the lower edge of the first pane: what was paid, and the days in question. */
  marks: DayMark[]
  /** Shaded bars, on every pane. */
  bands: { from: number; to: number }[]
  day: (index: number) => string
  tick: (index: number, weight: Weight) => string
}

export interface TimeEvents {
  onCursor: (index: number | null) => void
  onView: (view: View, plotWidth: number) => void
}

export interface TimeEngine {
  draw: (scene: TimeScene) => void
  theme: (tokens: Tokens) => void
  /** A line brought forward: the others are thin; null for all alike. */
  stress: (key: string | null) => void
  show: (view: View) => void
  view: () => View | null
  cursor: (index: number | null) => void
  zoom: (factor: number, around?: number) => void
  dayAt: (x: number) => number
  xOf: (index: number) => number | null
  plotWidth: () => number
  hold: (held: boolean) => void
  destroy: () => void
}

const STYLES = { solid: LineStyle.Solid, dotted: LineStyle.Dotted, dashed: LineStyle.Dashed }
/** Free room after the last bar, so that it does not touch the axis. */
const RIGHT = 10
/** A single candle is no wider than this, however few there are. */
const WIDEST = 24


type AnySeries = ISeriesApi<SeriesType>
const zeroOf = ({ zero = 0, log = false }: DrawnPane) => fromZero(log, zero)

export function createTimeEngine(host: HTMLElement, tokens: Tokens, events: TimeEvents): TimeEngine {
  let palette = tokens
  let colors = chartColors(tokens)
  let scene: TimeScene | null = null
  let times: number[] = []
  let places = new Map<number, number>()
  let drawn: { series: AnySeries; line: DrawnLine; pane: number }[] = []
  let guides: { series: AnySeries; lines: ReturnType<AnySeries['createPriceLine']>[] }[] = []
  let bars: { candles: ISeriesApi<'Candlestick'>; closes: ISeriesApi<'Line'>; shown: boolean | null } | null = null
  let volumes: { series: VolumeSeries; values: Line; bucket: number } | null = null
  let anchor: AnySeries | null = null
  let marks: DayMarksPrimitive | null = null
  let bands: BandPrimitive[] = []
  let stressed: string | null = null
  const wish = wishFor<View>()

  const chart: IChartApi = createChart(host, {
    autoSize: true,
    layout: { fontSize: 12, fontFamily: getComputedStyle(host).fontFamily, attributionLogo: false, panes: { enableResize: false } },
    grid: { vertLines: { visible: false } },
    crosshair: { mode: CrosshairMode.Normal },
    rightPriceScale: { borderVisible: false, minimumWidth: 64, entireTextOnly: true },
    timeScale: { borderVisible: false, minBarSpacing: 0.05, fixLeftEdge: true, minimumHeight: 28, lockVisibleTimeRangeOnResize: true, rightOffset: 0, allowBoldLabels: false, tickMarkMaxCharacterLength: 6 },
    handleScale: { mouseWheel: false, axisPressedMouseMove: { time: true, price: false } },
    handleScroll: { mouseWheel: false, vertTouchDrag: false },
    localization: { timeFormatter: (time: Time) => scene?.day(places.get(time as number) ?? -1) ?? '' },
  })
  const timeScale = chart.timeScale()
  const plotWidth = () => timeScale.width()
  const names = nameDates(chart, (time) => places.get(time) ?? -1, (index, weight) => scene?.tick(index, weight) ?? '')

  const colorOf = (line: DrawnLine) => (line.columns ? colors.volume : palette[line.look.token])
  const widthOf = (line: DrawnLine) => (stressed === null ? line.look.width : line.key === stressed ? 2 : 1) as LineWidth

  const paint = () => {
    chart.applyOptions({
      layout: { background: { type: ColorType.Solid, color: colors.surface }, textColor: colors.faint, panes: { separatorColor: colors.grid, separatorHoverColor: colors.grid } },
      grid: { horzLines: { color: colors.grid } },
      crosshair: {
        vertLine: { color: colors.crosshair, style: LineStyle.Dashed, width: 1, labelBackgroundColor: colors.tag },
        horzLine: { color: colors.crosshair, style: LineStyle.Dashed, width: 1, labelBackgroundColor: colors.tag },
      },
    })
    for (const { series, line } of drawn) series.applyOptions(line.columns ? { color: colorOf(line) } : { color: colorOf(line), lineWidth: widthOf(line) })
    for (const { lines } of guides) for (const line of lines) line.applyOptions({ color: colors.crosshair })
    bars?.candles.applyOptions({ upColor: colors.up, downColor: colors.down, wickUpColor: colors.up, wickDownColor: colors.down })
    bars?.closes.applyOptions({ color: colors.close })
    volumes?.series.paint(colors)
    marks?.set({ colors })
    for (const band of bands) band.set((scene?.bands ?? []).map((item): Band => ({ ...item, color: colors.band })))
  }

  const clear = () => {
    // The first pane stays when its series are taken away, with what was attached to it: old marks would lie beside the new ones, on other days.
    const [first] = chart.panes()
    if (bands[0]) first.detachPrimitive(bands[0])
    if (marks) first.detachPrimitive(marks)
    for (const pane of [...chart.panes()].reverse()) for (const series of pane.getSeries()) chart.removeSeries(series)
    drawn = []
    guides = []
    bars = null
    volumes = null
    anchor = null
    marks = null
    bands = []
  }

  const draw = (next: TimeScene) => {
    const kept = scene && scene.dates.length === next.dates.length && scene.dates[0] === next.dates[0] ? wish.take(engine.view()) : null
    clear()
    scene = next
    times = dayTimes(next.dates)
    places = new Map(times.map((time, index) => [time, index]))
    const quietLine = { priceLineVisible: false, lastValueVisible: false, crosshairMarkerVisible: false }
    next.panes.forEach((pane, at) => {
      const from = zeroOf(pane)
      const priceFormat = { type: 'custom' as const, minMove: 0.0001, formatter: from.said(pane.value), tickmarksFormatter: clearMarks(chart, () => (pane.candles && bars ? [bars.closes, bars.candles] : []), from.said(pane.mark)) }
      let main: AnySeries | null = null
      if (pane.volume) {
        const series = addVolume(chart, { priceLineVisible: false, lastValueVisible: false, priceFormat }, at)
        volumes = { series, values: pane.volume, bucket: 0 }
        main = series.columns
      }
      if (pane.candles) {
        const { open, high, low, close } = pane.candles
        const candles = chart.addSeries(CandlestickSeries, { priceLineVisible: false, borderVisible: false, priceFormat }, at)
        const closes = chart.addSeries(LineSeries, { ...quietLine, lineWidth: 1.5 as LineWidth, priceFormat }, at)
        candles.setData(times.map((time, index) => {
          const [o, h, l, c] = [open[index], high[index], low[index], close[index]]
          return o === null || h === null || l === null || c === null ? { time } : { time, open: o, high: h, low: l, close: c }
        }) as Parameters<typeof candles.setData>[0])
        closes.setData(linePoints(times, close) as Parameters<typeof closes.setData>[0])
        bars = { candles, closes, shown: null }
        main = closes
      }
      for (const line of pane.lines) {
        const series: AnySeries = line.columns
          ? chart.addSeries(HistogramSeries, { priceLineVisible: false, lastValueVisible: false, priceFormat }, at)
          : chart.addSeries(LineSeries, { ...quietLine, lineStyle: STYLES[line.look.style], priceFormat }, at)
        series.setData(linePoints(times, from.line(line.values)) as Parameters<typeof series.setData>[0])
        drawn.push({ series, line, pane: at })
        main ??= series
      }
      if (!main) return
      anchor ??= main
      if (pane.guides?.length) {
        const host = main
        guides.push({ series: host, lines: pane.guides.map((price) => host.createPriceLine({ price: from.at(price), color: colors.crosshair, lineWidth: 1, lineStyle: LineStyle.Dotted, axisLabelVisible: false, title: '' })) })
      }
      chart.priceScale('right', at).applyOptions({ scaleMargins: pane.margins, mode: pane.log ? PriceScaleMode.Logarithmic : PriceScaleMode.Normal })
    })
    marks = new DayMarksPrimitive(chart, next.marks, colors)
    chart.panes().forEach((pane, at) => {
      pane.setStretchFactor(next.panes[at]?.height ?? 1)
      const band = new BandPrimitive(chart)
      pane.attachPrimitive(band)
      bands.push(band)
      if (at === 0) pane.attachPrimitive(marks!)
    })
    paint()
    if (kept) engine.show(kept)
    react()
  }

  /** Candles or a line of closes, and the columns of the volume, follow the room a bar has. */
  const react = () => {
    if (!scene) return
    const view = engine.view()
    const width = plotWidth()
    if (!view || !width) return
    const perDay = width / Math.max(1, view.to - view.from)
    if (bars) {
      const shown = drawsCandles(perDay)
      if (shown !== bars.shown) {
        bars.shown = shown
        bars.candles.applyOptions({ visible: shown, lastValueVisible: shown })
        bars.closes.applyOptions({ visible: !shown, lastValueVisible: !shown })
        for (const { series, line, pane } of drawn) if (pane === 0 && !line.columns) series.applyOptions({ lineWidth: (shown ? line.look.width : 1) as LineWidth })
      }
    }
    if (volumes) {
      const size = volumeBucket(perDay)
      if (size !== volumes.bucket) {
        volumes.bucket = size
        volumes.series.show(times, volumes.values, size)
      }
    }
    names.moved()
    events.onView(view, width)
  }

  const inside = (index: number) => Math.max(0, Math.min(times.length - 1, Math.round(index))) // exact-ok: a day's number

  /** The crosshair stands where the page put it, not where the mouse is. */
  let placed = false

  const engine: TimeEngine = {
    draw,
    theme: (next) => {
      palette = next
      colors = chartColors(next)
      paint()
    },
    stress: (key) => {
      if (stressed === key) return
      stressed = key
      for (const { series, line } of drawn) if (!line.columns) series.applyOptions({ lineWidth: widthOf(line) })
    },
    show: ({ from, to }) => {
      wish.set({ from, to })
      const width = plotWidth()
      const count = Math.max(1, to - from)
      // Few bars keep a width of their own at the right, instead of candles as broad as a hand.
      const least = width > 0 ? width / WIDEST : 0
      const start = count < least ? to - least : from
      const room = width > 0 ? (RIGHT * (to - start)) / width : 0
      chart.applyOptions({ timeScale: { fixLeftEdge: start >= 0 } })
      timeScale.setVisibleLogicalRange({ from: start as Logical, to: (to + Math.max(0.5, room)) as Logical })
    },
    view: () => {
      const range = timeScale.getVisibleLogicalRange()
      if (!range || !times.length) return null
      const width = plotWidth()
      const room = width > 0 ? (RIGHT * (range.to - range.from)) / width : 0
      return { from: Math.max(0, range.from), to: Math.min(times.length - 1, range.to - Math.min(Math.max(0.5, room), Math.max(0, range.to - (times.length - 1)))) }
    },
    cursor: (index) => {
      if (index === null || !scene || !anchor) {
        placed = false
        chart.clearCrosshairPosition()
        return
      }
      const view = engine.view()
      if (view && (index < view.from || index > view.to)) {
        const length = view.to - view.from
        const from = index < view.from ? index - length * 0.1 : index - length * 0.9
        engine.show({ from: Math.max(0, from), to: Math.max(0, from) + length })
      }
      placed = true
      const values = scene.panes[0].candles?.close ?? scene.panes[0].lines[0]?.values ?? []
      const value = values[index] ?? values.find((item) => item !== null) ?? 0
      chart.setCrosshairPosition(zeroOf(scene.panes[0]).at(value), times[index] as Time, anchor)
    },
    zoom: (factor, around) => {
      wish.drop()
      const range = timeScale.getVisibleLogicalRange()
      if (!range) return
      const middle = around ?? (range.from + range.to) / 2
      const [from, to] = [middle - (middle - range.from) / factor, middle + (range.to - middle) / factor]
      if (to - from < 5) return
      timeScale.setVisibleLogicalRange({ from: Math.max(-0.5, from) as Logical, to: Math.min(times.length + 20, to) as Logical })
    },
    dayAt: (x) => inside(timeScale.coordinateToLogical(x) ?? (x <= 0 ? 0 : times.length - 1)),
    xOf: (index) => timeScale.logicalToCoordinate(index as Logical),
    plotWidth,
    hold: (held) => chart.applyOptions({ handleScroll: { mouseWheel: false, vertTouchDrag: false, pressedMouseMove: !held, horzTouchDrag: !held } }),
    destroy: () => {
      names.stop()
      host.removeEventListener('wheel', onWheel)
      host.removeEventListener('pointerdown', wish.drop)
      chart.remove()
    },
  }

  /** ⌘ or Ctrl with the wheel zooms, a sideways push moves the days; a plain wheel scrolls the page, as everywhere. */
  function onWheel(event: WheelEvent) {
    const sideways = Math.abs(event.deltaX) > Math.abs(event.deltaY)
    if (!event.ctrlKey && !event.metaKey && !sideways && !event.shiftKey) return
    event.preventDefault()
    wish.drop()
    const range = timeScale.getVisibleLogicalRange()
    if (!range) return
    if (event.ctrlKey || event.metaKey) {
      const x = event.clientX - host.getBoundingClientRect().left
      engine.zoom(Math.exp(-event.deltaY * 0.0022), timeScale.coordinateToLogical(x) ?? undefined)
      return
    }
    const push = ((sideways ? event.deltaX : event.deltaY) * (range.to - range.from)) / Math.max(1, plotWidth())
    const step = Math.max(-0.5 - range.from, Math.min(times.length + 5 - range.to, push))
    timeScale.setVisibleLogicalRange({ from: (range.from + step) as Logical, to: (range.to + step) as Logical })
  }
  host.addEventListener('wheel', onWheel, { passive: false })
  host.addEventListener('pointerdown', wish.drop)

  chart.subscribeCrosshairMove((param) => {
    if (param.sourceEvent) placed = false
    if (!param.point) events.onCursor(null)
    // A day set from outside is known already, and moves with the days until it is set again. Under a mouse that rests the days may move too.
    else if (!placed && param.logical !== undefined) events.onCursor(inside(param.logical))
  })
  chart.subscribeClick((param) => { if (param.logical !== undefined) events.onCursor(inside(param.logical)) })
  timeScale.subscribeVisibleLogicalRangeChange(react)
  timeScale.subscribeSizeChange(() => {
    const wanted = wish.take(null)
    if (wanted) engine.show(wanted)
    react()
  })
  return engine
}
