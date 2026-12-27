// The linked chart on its canvas (lightweight-charts): one time axis with every pane under it, driven by LinkedChart.tsx. This file and
// the library are loaded together, when a chart is first shown. It knows days by their index and never reads a date.
//
// The library's defaults that had to go: `minBarSpacing` hides the oldest years of a long run without a word, the wheel keeps the page
// from scrolling, `setHeight` on one pane after another does not give the heights asked for, the first date is cut in half unless the
// left edge is fixed, and its logo covers the last pane (the line under the chart names it instead).
import {
  AreaSeries, CandlestickSeries, ColorType, CrosshairMode, LineSeries, LineStyle, LineType, PriceScaleMode, createChart,
  type AutoscaleInfo, type IChartApi, type IPriceLine, type ISeriesApi, type LineWidth, type Logical, type SeriesType, type Time,
} from 'lightweight-charts'
import {
  APART, asIndex, asPercent, candlePoints, crowded, dayTimes, drawsCandles, linePoints, marksOf, viewScale, volumeBucket, withoutRoom,
  type ChartInput, type Level, type Mark, type PriceView, type View,
} from './chartData.ts'
import { clearMarks, fromZero, nameDates, wishFor, type Weight } from './chartAxes.ts'
import { BandPrimitive, MarksPrimitive, type Band } from './chartMarks.ts'
import { addVolume, type VolumeSeries } from './chartVolume.ts'
import {
  HOLD_LINE, INDEX_LINE, OWN_LINE, PREVIOUS_LINE, chartColors, labelStrip, methodLine, type LineLook, type PaneId, type PaneSize, type Tokens,
} from './chartTheme.ts'
import type { RunEvent, Trade } from '../../../features/backtest/contract.ts'
import type { Unfilled } from '../../../features/backtest/types.ts'

export interface ChartWords {
  price: (value: number) => string
  /** A round mark of the price axis: empty at 0 and below, where no price is. */
  priceMark: (value: number) => string
  /** The same for an indicator, which may be negative. */
  mark: (value: number) => string
  /** An index with the capital at 100, as a return: 118.23 is +18.23 %. */
  net: (value: number) => string
  netMark: (value: number) => string
  percent: (value: number) => string
  percentMark: (value: number) => string
  number: (value: number) => string
  volume: (value: number) => string
  /** The label of a day under the crosshair, and a mark of the axis: the part of the date that is new there. */
  day: (index: number) => string
  tick: (index: number, weight: Weight) => string
}

export interface ChartScene {
  input: ChartInput
  panes: PaneSize[]
  /** The own indicators to draw in their pane (RSI, MACD …). */
  own: string | null
  /** The numbers the method compares its own indicators with: a thin line each. */
  levels: Level[]
  view: PriceView
  log: boolean
  trades: Trade[]
  events: Pick<RunEvent, 'date'>[]
  unfilled: Unfilled[]
  /** The run before this one, on the days of this one. */
  previous: (number | null)[] | null
}

export interface ChartEvents {
  /** The day under the crosshair; null when it left the chart. */
  onCursor: (index: number | null) => void
  onView: (view: View, plotWidth: number) => void
  onPick: (index: number, reach: number) => void
}

const STYLES = { solid: LineStyle.Solid, dotted: LineStyle.Dotted, dashed: LineStyle.Dashed }
/** Free room after the last day, so that its candle does not touch the axis. */
const RIGHT = 10

export interface ChartEngine {
  draw: (scene: ChartScene) => void
  theme: (tokens: Tokens) => void
  show: (view: View) => void
  view: () => View | null
  /** Puts the crosshair on a day (the keyboard), moving the days in view when it is outside. */
  cursor: (index: number | null) => void
  select: (trade: Trade | null, span: { from: number; to: number } | null) => void
  /** Zooms around a day by a factor above 1 (closer) or below it. */
  zoom: (factor: number, around?: number) => void
  /** The day at a distance from the left edge of the chart, held inside the data. */
  dayAt: (x: number) => number
  xOf: (index: number) => number | null
  plotWidth: () => number
  /** While a stretch is measured the chart must not move under the mouse. */
  hold: (held: boolean) => void
  destroy: () => void
}

type AnySeries = ISeriesApi<SeriesType>

export function createEngine(host: HTMLElement, tokens: Tokens, words: ChartWords, events: ChartEvents): ChartEngine {
  let colors = chartColors(tokens)
  let palette = tokens
  const font = getComputedStyle(host).fontFamily
  const chart: IChartApi = createChart(host, {
    autoSize: true,
    layout: { fontSize: 12, fontFamily: font, attributionLogo: false, panes: { enableResize: false } },
    grid: { vertLines: { visible: false } },
    crosshair: { mode: CrosshairMode.Normal },
    rightPriceScale: { borderVisible: false, minimumWidth: 64, entireTextOnly: true },
    timeScale: { borderVisible: false, minBarSpacing: 0.05, fixLeftEdge: true, minimumHeight: 28, lockVisibleTimeRangeOnResize: true, rightOffset: 0, allowBoldLabels: false, tickMarkMaxCharacterLength: 6 },
    handleScale: { mouseWheel: false, axisPressedMouseMove: { time: true, price: false } },
    handleScroll: { mouseWheel: false, vertTouchDrag: false },
    localization: { timeFormatter: (time: Time) => words.day(places.get(time as number) ?? -1) },
  })
  let scene: ChartScene | null = null
  let times: number[] = []
  /** The index of a day by its time: the library asks for the label of every mark it might draw. */
  let places = new Map<number, number>()
  let bucket = 0
  let candlesShown: boolean | null = null
  let lines: { series: AnySeries; look: LineLook }[] = []
  let parts: {
    candles: ISeriesApi<'Candlestick'>; closes: ISeriesApi<'Line'>; volume: VolumeSeries
    own?: AnySeries; levels: IPriceLine[]; net?: ISeriesApi<'Line'>; start?: IPriceLine; drawdown?: ISeriesApi<'Area'>; position?: ISeriesApi<'Area'>
  } | null = null
  /** `perDay` and `small`: what the marks without room were found for. */
  let marks: { list: Mark[]; primitive: MarksPrimitive; perDay: number; small: boolean } | null = null
  let bands: BandPrimitive[] = []
  let selected: Band | null = null
  let quiet = false
  const wish = wishFor<View>()

  const paneOf = (id: PaneId) => scene!.panes.findIndex((pane) => pane.id === id)
  const timeScale = chart.timeScale()
  const plotWidth = () => timeScale.width()
  const names = nameDates(chart, (time) => places.get(time) ?? -1, words.tick)

  /** Its number stands at the axis like the other marks there, not in a box as the value of a day does. */
  const levelLook = () => ({ color: colors.crosshair, axisLabelColor: colors.surface, axisLabelTextColor: colors.text })

  const paint = () => {
    chart.applyOptions({
      layout: { background: { type: ColorType.Solid, color: colors.surface }, textColor: colors.faint, panes: { separatorColor: colors.grid, separatorHoverColor: colors.grid } },
      grid: { horzLines: { color: colors.grid } },
      crosshair: {
        vertLine: { color: colors.crosshair, style: LineStyle.Dashed, width: 1, labelBackgroundColor: colors.tag },
        horzLine: { color: colors.crosshair, style: LineStyle.Dashed, width: 1, labelBackgroundColor: colors.tag },
      },
    })
    for (const { series, look } of lines) series.applyOptions({ color: palette[look.token] })
    if (!parts) return
    parts.candles.applyOptions({ upColor: colors.up, downColor: colors.down, wickUpColor: colors.up, wickDownColor: colors.down })
    parts.closes.applyOptions({ color: colors.close })
    parts.volume.paint(colors)
    parts.start?.applyOptions({ color: colors.start })
    for (const level of parts.levels) level.applyOptions(levelLook())
    parts.drawdown?.applyOptions({ lineColor: colors.drawdown.line, topColor: colors.drawdown.top, bottomColor: colors.drawdown.bottom })
    parts.position?.applyOptions({ lineColor: colors.position.line, topColor: colors.position.top, bottomColor: colors.position.bottom })
    marks?.primitive.set({ colors })
    shade()
  }

  const shade = () => {
    if (!scene) return
    const before = scene.input.window ? [{ from: -0.5, to: scene.input.window - 1, color: colors.before }] : []
    const list = selected ? [...before, { ...selected, color: colors.band }] : before
    for (const band of bands) band.set(list)
  }

  const clear = () => {
    // The first pane stays when its series go: what was drawn on it has to be taken off, or every redraw adds one more.
    const [first] = chart.panes()
    if (bands[0]) first.detachPrimitive(bands[0])
    if (marks) first.detachPrimitive(marks.primitive)
    // Series first: the panes they leave empty go with them.
    for (const pane of [...chart.panes()].reverse()) for (const series of pane.getSeries()) chart.removeSeries(series)
    lines = []
    parts = null
    marks = null
    bands = []
    candlesShown = null
    bucket = 0
  }

  const line = (pane: number, look: LineLook, points: ReturnType<typeof linePoints>, extra: Record<string, unknown> = {}) => {
    const series = chart.addSeries(LineSeries, {
      lineWidth: look.width as LineWidth, lineStyle: STYLES[look.style], priceLineVisible: false, lastValueVisible: false, crosshairMarkerVisible: false, ...extra,
    }, pane)
    series.setData(points as Parameters<typeof series.setData>[0])
    lines.push({ series, look })
    return series
  }

  const draw = (next: ChartScene) => {
    const kept = scene && scene.input.dates.length === next.input.dates.length && scene.input.dates[0] === next.input.dates[0] ? wish.take(engine.view()) : null
    clear()
    scene = next
    const { input } = next
    times = dayTimes(input.dates)
    places = new Map(times.map((time, index) => [time, index]))
    const scale = viewScale(input.factor, next.view)
    const priceFormat = { type: 'custom' as const, minMove: 0.0001, formatter: words.price, tickmarksFormatter: clearMarks(chart, () => (parts ? [parts.closes, parts.candles] : []), words.priceMark) }
    const quietLine = { priceLineVisible: false, lastValueVisible: false }
    const strip = (pane: number) => labelStrip(next.panes[pane].height)

    const volumePane = paneOf('volume')
    const volume = addVolume(chart, {
      ...quietLine, priceFormat: { type: 'custom', minMove: 1, formatter: words.volume, tickmarksFormatter: (values: number[]) => values.map(() => '') },
      ...(volumePane < 0 && { priceScaleId: 'volume' }),
    }, Math.max(0, volumePane))
    const candles = chart.addSeries(CandlestickSeries, { ...quietLine, lastValueVisible: true, borderVisible: false, priceFormat }, 0)
    const closes = chart.addSeries(LineSeries, { ...quietLine, lineWidth: 1.5 as LineWidth, crosshairMarkerVisible: false, priceFormat }, 0)
    candles.setData(candlePoints(times, input, scale) as Parameters<typeof candles.setData>[0])
    closes.setData(linePoints(times, input.close, scale) as Parameters<typeof closes.setData>[0])
    parts = { candles, closes, volume, levels: [] }
    candles.priceScale().applyOptions({
      scaleMargins: { top: 0.11, bottom: volumePane < 0 ? 0.22 : 0.08 }, mode: next.log ? PriceScaleMode.Logarithmic : PriceScaleMode.Normal,
    })
    if (volumePane < 0) chart.priceScale('volume', 0).applyOptions({ scaleMargins: { top: 0.82, bottom: 0 } })
    else volume.columns.priceScale().applyOptions({ scaleMargins: { top: strip(volumePane), bottom: 0 } })

    const indicators = input.indicators ?? []
    indicators.filter((item) => item.pane === 'price')
      .forEach((item, at) => line(0, methodLine(at), linePoints(times, item.values, item.scale === 'price' ? scale : undefined), { priceFormat }))
    const ownPane = paneOf('own')
    if (ownPane >= 0) {
      // Shares are counted in 万 and 亿, like the volume itself.
      const shares = next.own === 'volume'
      const levels = [...new Set(next.levels.filter(({ group }) => group === next.own).map(({ value }) => value))]
      const [said, mark] = shares ? [words.volume, words.volume] : [words.number, words.mark]
      const format = {
        type: 'custom', minMove: shares ? 1 : 0.0001, formatter: (value: number) => (levels.includes(value) ? mark(value) : said(value)),
        tickmarksFormatter: clearMarks(chart, () => (parts?.own ? [parts.own] : []), mark, levels),
      }
      const [first] = indicators.filter((item) => item.pane === 'own' && item.group === next.own).map((item, at) =>
        line(ownPane, methodLine(at), linePoints(times, item.values), { priceFormat: format }))
      parts.own = first
      // A number the indicator does not come near is still to be seen.
      first?.applyOptions({
        autoscaleInfoProvider: (original: () => AutoscaleInfo | null) => {
          const info = original()
          return info?.priceRange && levels.length ? { ...info, priceRange: { minValue: Math.min(info.priceRange.minValue, ...levels), maxValue: Math.max(info.priceRange.maxValue, ...levels) } } : info
        },
      })
      parts.levels = first ? levels.map((price) => first.createPriceLine({ price, lineWidth: 1, lineStyle: LineStyle.Dotted, axisLabelVisible: true, title: '', ...levelLook() })) : []
      chart.priceScale('right', ownPane).applyOptions({ scaleMargins: { top: strip(ownPane), bottom: 0.08 } })
    }

    const netPane = paneOf('net')
    if (netPane >= 0 && input.equity && input.capital) {
      const capital = input.capital
      const returns = fromZero(next.log)
      const netFormat = { type: 'custom' as const, minMove: 0.01, formatter: returns.said(words.net), tickmarksFormatter: clearMarks(chart, () => (parts?.net ? [parts.net] : []), returns.said(words.netMark)) }
      const add = (values: (number | null)[] | null | undefined, look: LineLook, extra = {}) =>
        (values ? line(netPane, look, linePoints(times, returns.line(asIndex(values, capital))), { priceFormat: netFormat, ...extra }) : null)
      add(input.index, INDEX_LINE)
      add(input.hold, HOLD_LINE)
      add(next.previous, PREVIOUS_LINE)
      const net = add(input.equity, OWN_LINE, { lastValueVisible: true })!
      parts.net = net as ISeriesApi<'Line'>
      parts.start = net.createPriceLine({ price: returns.at(100), color: colors.start, lineWidth: 1, lineStyle: LineStyle.Dotted, axisLabelVisible: false, title: '' })
      net.priceScale().applyOptions({ scaleMargins: { top: strip(netPane), bottom: 0.06 }, mode: next.log ? PriceScaleMode.Logarithmic : PriceScaleMode.Normal })
    }
    const fallPane = paneOf('drawdown')
    if (fallPane >= 0 && input.drawdown) {
      const priceScale = { type: 'custom' as const, minMove: 0.01, formatter: words.percent, tickmarksFormatter: (values: number[]) => values.map(words.percentMark) }
      const falls = chart.addSeries(AreaSeries, { ...quietLine, lineWidth: 1, invertFilledArea: true, crosshairMarkerVisible: false, priceFormat: priceScale }, fallPane)
      falls.setData(linePoints(times, asPercent(input.drawdown)) as Parameters<typeof falls.setData>[0])
      parts.drawdown = falls
      if (input.hold_drawdown) line(fallPane, HOLD_LINE, linePoints(times, asPercent(input.hold_drawdown)), { priceFormat: priceScale })
      // Its label stands under it: the falls hang from the top.
      falls.priceScale().applyOptions({ scaleMargins: { top: 0.04, bottom: strip(fallPane) }, tickMarkDensity: 1.6 })
    }
    const heldPane = paneOf('position')
    if (heldPane >= 0 && input.position) {
      const share = chart.addSeries(AreaSeries, {
        ...quietLine, lineWidth: 1, lineType: LineType.WithSteps, crosshairMarkerVisible: false,
        priceFormat: { type: 'custom', minMove: 0.01, formatter: words.percent, tickmarksFormatter: (values: number[]) => values.map(() => '') },
        autoscaleInfoProvider: () => ({ priceRange: { minValue: 0, maxValue: 100 } }),
      }, heldPane)
      share.setData(linePoints(times, asPercent(input.position)) as Parameters<typeof share.setData>[0])
      share.priceScale().applyOptions({ scaleMargins: { top: 0.12, bottom: 0 } })
      chart.applyOptions({}) // the pane exists now: its grid is that of the chart
      parts.position = share
    }

    const list = marksOf(input, scale, next.trades, next.events, next.unfilled)
    const primitive = new MarksPrimitive(chart, closes as AnySeries, { marks: list, colors, small: false, ticks: new Set(), selected: null })
    marks = { list, primitive, perDay: 0, small: false }
    chart.panes().forEach((pane, at) => {
      pane.setStretchFactor(next.panes[at]?.height ?? 1)
      const band = new BandPrimitive(chart)
      pane.attachPrimitive(band)
      bands.push(band)
      if (at === 0) pane.attachPrimitive(primitive)
    })
    paint()
    if (kept) engine.show(kept)
    react()
  }

  /** Candles or a line, the columns of the volume and the size of the marks follow the room a day has. */
  const react = () => {
    if (!scene || !parts) return
    const view = engine.view()
    const width = plotWidth()
    if (!view || !width) return
    const perDay = width / Math.max(1, view.to - view.from)
    const candles = drawsCandles(perDay)
    if (candles !== candlesShown) {
      candlesShown = candles
      parts.candles.applyOptions({ visible: candles })
      parts.closes.applyOptions({ visible: !candles, lastValueVisible: !candles })
      // Beside a line of closes the method's lines are thin, or a long period is one thick band.
      for (const { series, look } of lines) if (series.getPane().paneIndex() === 0) series.applyOptions({ lineWidth: (candles ? look.width : 1) as LineWidth })
    }
    const size = volumeBucket(perDay)
    if (size !== bucket) {
      bucket = size
      parts.volume.show(times, scene.input.volume, size)
    }
    if (marks) {
      const small = crowded(marks.list, view, width)
      if (small !== marks.small || Math.abs(perDay - marks.perDay) > perDay * 0.001) {
        Object.assign(marks, { perDay, small })
        marks.primitive.set({ small, ticks: withoutRoom(marks.list, perDay, small ? APART.many : APART.few) })
      }
    }
    names.moved()
    events.onView(view, width)
  }

  const inside = (index: number) => Math.max(0, Math.min(times.length - 1, Math.round(index))) // exact-ok: a day's number

  const engine: ChartEngine = {
    draw,
    theme: (next) => {
      palette = next
      colors = chartColors(next)
      paint()
    },
    show: ({ from, to }) => {
      wish.set({ from, to })
      const width = plotWidth()
      const room = width > 0 ? (RIGHT * (to - from)) / width : 0
      timeScale.setVisibleLogicalRange({ from: from as Logical, to: (to + Math.max(0.5, room)) as Logical })
    },
    view: () => {
      const range = timeScale.getVisibleLogicalRange()
      if (!range || !times.length) return null
      // The free room on the right is not a day.
      const width = plotWidth()
      const room = width > 0 ? (RIGHT * (range.to - range.from)) / width : 0
      return { from: Math.max(0, range.from), to: Math.min(times.length - 1, range.to - Math.min(Math.max(0.5, room), Math.max(0, range.to - (times.length - 1)))) }
    },
    cursor: (index) => {
      if (index === null || !parts || !scene) {
        chart.clearCrosshairPosition()
        return
      }
      const view = engine.view()
      if (view && (index < view.from || index > view.to)) {
        const length = view.to - view.from
        const from = index < view.from ? index - length * 0.1 : index - length * 0.9
        engine.show({ from: Math.max(0, from), to: Math.max(0, from) + length })
      }
      const close = scene.input.close[index] ?? scene.input.close.find((value) => value !== null) ?? 0
      quiet = true
      chart.setCrosshairPosition(close * viewScale(scene.input.factor, scene.view)[index], times[index] as Time, parts.closes)
      quiet = false
    },
    select: (trade, span) => {
      selected = span && { ...span, color: colors.band }
      marks?.primitive.set({ selected: trade?.no ?? null })
      shade()
    },
    zoom: (factor, around) => {
      wish.drop()
      const range = timeScale.getVisibleLogicalRange()
      if (!range) return
      const middle = around ?? (range.from + range.to) / 2
      const from = middle - (middle - range.from) / factor
      const to = middle + (range.to - middle) / factor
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
    if (quiet) return
    events.onCursor(param.point && param.logical !== undefined ? inside(param.logical) : null)
  })
  chart.subscribeClick((param) => {
    if (param.logical === undefined) return
    const view = engine.view()
    events.onPick(inside(param.logical), view ? Math.max(0.5, (7 * (view.to - view.from)) / Math.max(1, plotWidth())) : 0)
  })
  timeScale.subscribeVisibleLogicalRangeChange(react)
  timeScale.subscribeSizeChange(() => {
    // What was asked for before the chart had this width.
    const wanted = wish.take(null)
    if (wanted) engine.show(wanted)
    react()
  })
  return engine
}
