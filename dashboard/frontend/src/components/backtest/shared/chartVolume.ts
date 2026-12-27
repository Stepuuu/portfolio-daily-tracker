// The volume of a chart: a column a day while a day has room for one, else one even shape with a step for every few days. The library leaves a
// pixel between two columns however narrow they are, and rounds their places: years of them look like a comb with teeth missing.
import { AreaSeries, HistogramSeries, LineType, type HistogramSeriesPartialOptions, type IChartApi, type ISeriesApi } from 'lightweight-charts'
import { bucketed, linePoints } from './chartData.ts'
import type { ChartColors } from './chartTheme.ts'

type Line = (number | null)[]

export interface VolumeSeries {
  /** On whose scale the shape stands too. */
  columns: ISeriesApi<'Histogram'>
  /** `size`: the days that share a step (chartData.volumeBucket). */
  show: (times: number[], values: Line, size: number) => void
  paint: (colors: ChartColors) => void
}

/** The series whose data was set last is seen; the other one is empty, so it has no part in the scale either. */
export function addVolume(chart: IChartApi, options: HistogramSeriesPartialOptions, pane: number): VolumeSeries {
  const columns = chart.addSeries(HistogramSeries, options, pane)
  const { priceScaleId, priceFormat } = options
  const shape = chart.addSeries(AreaSeries, {
    priceLineVisible: false, lastValueVisible: false, crosshairMarkerVisible: false, lineVisible: false, lineType: LineType.WithSteps, priceFormat, ...(priceScaleId && { priceScaleId }),
  }, pane)
  return {
    columns,
    show: (times, values, size) => {
      const points = linePoints(times, bucketed(values, size))
      columns.setData((size === 1 ? points : []) as Parameters<typeof columns.setData>[0])
      shape.setData((size === 1 ? [] : points) as Parameters<typeof shape.setData>[0])
    },
    paint: ({ volume, volumeShape }) => {
      columns.applyOptions({ color: volume })
      shape.applyOptions({ topColor: volumeShape, bottomColor: volumeShape })
    },
  }
}
