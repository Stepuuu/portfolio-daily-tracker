// The drawing of a comparison on its canvas (lightweight-charts): the net value of two to five runs from one height, and how far each is
// under its own highest. The same settings as the chart of a result (shared/chartEngine.ts), so that both feel alike: a plain wheel
// scrolls the page, ⌘ or Ctrl with it zooms, the oldest years are never cut off without a word.
import {
  ColorType, CrosshairMode, LineSeries, LineStyle, PriceScaleMode, createChart,
  type IChartApi, type IPriceLine, type ISeriesApi, type LineWidth, type Logical, type Time,
} from 'lightweight-charts'
import { dayTimes, linePoints, type View } from '../shared/chartData.ts'
import { clearMarks, fromZero, nameDates } from '../shared/chartAxes.ts'
import type { ChartWords } from '../shared/chartEngine.ts'
import { chartColors, labelStrip, type LineLook, type Tokens } from '../shared/chartTheme.ts'

export interface OverlayScene {
  dates: string[]
  net: (number | null)[][]
  fall: (number | null)[][]
  looks: LineLook[]
  /** Pixels at the upper edge that the lines leave free. */
  clear: number
  /** Pixels of the two panes. */
  heights: [number, number]
  log: boolean
}

export interface OverlayEngine {
  draw: (scene: OverlayScene) => void
  theme: (tokens: Tokens) => void
  show: (view: View) => void
  cursor: (index: number | null) => void
  zoom: (factor: number, around?: number) => void
  destroy: () => void
}

const STYLES = { solid: LineStyle.Solid, dotted: LineStyle.Dotted, dashed: LineStyle.Dashed }
const percent = (values: (number | null)[]) => values.map((value) => (value === null ? null : value * 100))

export function createOverlay(host: HTMLElement, tokens: Tokens, words: ChartWords, onCursor: (index: number | null) => void, onView: (view: View, plotWidth: number) => void): OverlayEngine {
  let palette = tokens
  let places = new Map<number, number>()
  let times: number[] = []
  let count = 0
  let lines: { series: ISeriesApi<'Line'>; look: LineLook }[] = []
  let start: IPriceLine | null = null
  let quiet = false
  let returns = fromZero(false)
  const chart: IChartApi = createChart(host, {
    autoSize: true,
    layout: { fontSize: 12, fontFamily: getComputedStyle(host).fontFamily, attributionLogo: false, panes: { enableResize: false } },
    grid: { vertLines: { visible: false } },
    crosshair: { mode: CrosshairMode.Normal },
    rightPriceScale: { borderVisible: false, minimumWidth: 64, entireTextOnly: true },
    timeScale: {
      borderVisible: false, minBarSpacing: 0.05, fixLeftEdge: true, minimumHeight: 28, lockVisibleTimeRangeOnResize: true, rightOffset: 0, allowBoldLabels: false, tickMarkMaxCharacterLength: 6,
    },
    handleScale: { mouseWheel: false, axisPressedMouseMove: { time: true, price: false } },
    handleScroll: { mouseWheel: false, vertTouchDrag: false },
    localization: { timeFormatter: (time: Time) => words.day(places.get(time as number) ?? -1) },
  })
  const scale = chart.timeScale()
  const names = nameDates(chart, (time) => places.get(time) ?? -1, words.tick)

  const paint = () => {
    const colors = chartColors(palette)
    chart.applyOptions({
      layout: { background: { type: ColorType.Solid, color: colors.surface }, textColor: colors.faint, panes: { separatorColor: colors.grid, separatorHoverColor: colors.grid } },
      grid: { horzLines: { color: colors.grid } },
      crosshair: {
        vertLine: { color: colors.crosshair, style: LineStyle.Dashed, width: 1, labelBackgroundColor: colors.tag },
        horzLine: { color: colors.crosshair, style: LineStyle.Dashed, width: 1, labelBackgroundColor: colors.tag },
      },
    })
    for (const { series, look } of lines) series.applyOptions({ color: palette[look.token] })
    start?.applyOptions({ color: colors.start })
  }

  const view = (): View | null => {
    const range = scale.getVisibleLogicalRange()
    return range && count ? { from: Math.max(0, range.from), to: Math.min(count - 1, range.to) } : null
  }
  const inside = (index: number) => Math.max(0, Math.min(count - 1, Math.round(index))) // exact-ok: a day's number

  const engine: OverlayEngine = {
    draw: ({ dates, net, fall, looks, heights, clear, log }) => {
      for (const pane of [...chart.panes()].reverse()) for (const series of pane.getSeries()) chart.removeSeries(series)
      times = dayTimes(dates)
      places = new Map(times.map((time, index) => [time, index]))
      count = dates.length
      const add = (pane: number, look: LineLook, values: (number | null)[], format: Record<string, unknown>, extra: Record<string, unknown> = {}) => {
        const series = chart.addSeries(LineSeries, {
          lineWidth: (pane ? 1 : look.width) as LineWidth, lineStyle: STYLES[look.style], priceLineVisible: false, lastValueVisible: false, crosshairMarkerVisible: false,
          priceFormat: { type: 'custom', minMove: 0.01, ...format } as never, ...extra,
        }, pane)
        series.setData(linePoints(times, values) as never)
        return { series, look }
      }
      returns = fromZero(log)
      const money = { formatter: returns.said(words.net), tickmarksFormatter: clearMarks(chart, () => lines.slice(0, net.length).map(({ series }) => series), returns.said(words.netMark)) }
      const depth = { formatter: words.percent, tickmarksFormatter: (values: number[]) => values.map(words.percentMark) }
      // The first run is drawn last, over the others.
      const order = net.map((_, index) => index).reverse()
      lines = [
        ...order.map((index) => add(0, looks[index], returns.line(percent(net[index])), money, { lastValueVisible: true })),
        ...order.map((index) => add(1, looks[index], percent(fall[index]), depth)),
      ]
      start = lines[0]?.series.createPriceLine({ price: returns.at(100), color: chartColors(palette).start, lineWidth: 1, lineStyle: LineStyle.Dotted, axisLabelVisible: false, title: '' }) ?? null
      lines[0]?.series.priceScale().applyOptions({ scaleMargins: { top: Math.min(0.4, clear / heights[0]), bottom: 0.05 }, mode: log ? PriceScaleMode.Logarithmic : PriceScaleMode.Normal })
      lines[lines.length - 1]?.series.priceScale().applyOptions({ scaleMargins: { top: 0.06, bottom: labelStrip(heights[1]) }, tickMarkDensity: 1.6 })
      chart.panes().forEach((pane, at) => pane.setStretchFactor(heights[at] ?? 1))
      paint()
      react()
    },
    theme: (next) => { palette = next; paint() },
    show: ({ from, to }) => scale.setVisibleLogicalRange({ from: from as Logical, to: (to + Math.max(0.5, (to - from) * 0.008)) as Logical }),
    cursor: (index) => {
      if (index === null || !lines.length) return chart.clearCrosshairPosition()
      const now = view()
      if (now && (index < now.from || index > now.to)) {
        const length = now.to - now.from
        const from = Math.max(0, index < now.from ? index - length * 0.1 : index - length * 0.9)
        engine.show({ from, to: from + length })
      }
      quiet = true
      chart.setCrosshairPosition(returns.at(100), times[index] as Time, lines[0].series)
      quiet = false
    },
    zoom: (factor, around) => {
      const range = scale.getVisibleLogicalRange()
      if (!range) return
      const middle = around ?? (range.from + range.to) / 2
      const [from, to] = [middle - (middle - range.from) / factor, middle + (range.to - middle) / factor]
      if (to - from >= 5) scale.setVisibleLogicalRange({ from: Math.max(-0.5, from) as Logical, to: Math.min(count + 20, to) as Logical })
    },
    destroy: () => {
      names.stop()
      host.removeEventListener('wheel', onWheel)
      chart.remove()
    },
  }

  function onWheel(event: WheelEvent) {
    const sideways = Math.abs(event.deltaX) > Math.abs(event.deltaY)
    if (!event.ctrlKey && !event.metaKey && !sideways && !event.shiftKey) return
    event.preventDefault()
    const range = scale.getVisibleLogicalRange()
    if (!range) return
    if (event.ctrlKey || event.metaKey) {
      engine.zoom(Math.exp(-event.deltaY * 0.0022), scale.coordinateToLogical(event.clientX - host.getBoundingClientRect().left) ?? undefined)
      return
    }
    const push = ((sideways ? event.deltaX : event.deltaY) * (range.to - range.from)) / Math.max(1, scale.width())
    const step = Math.max(-0.5 - range.from, Math.min(count + 5 - range.to, push))
    scale.setVisibleLogicalRange({ from: (range.from + step) as Logical, to: (range.to + step) as Logical })
  }
  host.addEventListener('wheel', onWheel, { passive: false })

  function react() {
    const now = view()
    if (!now) return
    names.moved()
    onView(now, scale.width())
  }
  chart.subscribeCrosshairMove((param) => {
    if (!quiet) onCursor(param.point && param.logical !== undefined ? inside(param.logical) : null)
  })
  chart.subscribeClick((param) => { if (param.logical !== undefined) onCursor(inside(param.logical)) })
  scale.subscribeVisibleLogicalRangeChange(react)
  scale.subscribeSizeChange(react)
  return engine
}
