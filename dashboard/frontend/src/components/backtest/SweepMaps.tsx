// The searched combinations at a glance. Two parameters: two maps side by side on one scale, 训练期 (样本内, where the
// combination was picked) and 样本外 (where it was only checked), the picked one outlined in both. One parameter: two
// lines over its values. A cell opens the backtest of that part, which gives the very figure in the cell.
import { useMemo } from 'react'
import { Link } from 'react-router-dom'
import { ChartFrame, TimeSeries, cx, focusRing, numeric, type SeriesLine } from '@/components/ui'
import { axisNumber, axisRatio } from '@/lib/format'
import { pnlHeatClass } from '@/lib/pnlColor'
import {
  metricFigure, metricInline, metricShort, rowHref, shortLabel, sweepLines, sweepMap,
  type MapCell, type SweepMap, type SweepMetric, type SweepPartKey, type SweepResult, type SweepTicker,
} from '@/features/backtest/sweep'
import { t, tc, type TextValues } from '@/lib/i18n'
import { tx } from '@/lib/i18nRich'

const PART_NAME: Record<SweepPartKey, string> = { train: t('训练期（样本内）'), test: t('样本外') }
const PART_NOTE: Record<SweepPartKey, string> = { train: t('参数是在这一段上挑的'), test: t('这一段只用来检验') }

/** A ratio is neither a gain nor a loss: one colour, deeper for higher. */
const DEPTH = ['bg-surface-2', 'bg-accent/10', 'bg-accent/20', 'bg-accent/30', 'bg-accent/40'] as const
const fill = (cell: MapCell, metric: SweepMetric) =>
  (cell.idle || cell.value === null ? 'bg-surface-2' : metric === 'total_return' ? pnlHeatClass(cell.value, cell.step) : DEPTH[cell.step])

const PICKED = (values: TextValues) => t('{part}，{where}：{metric} {figure}，{trades} 笔交易，训练期第一。打开这一段的完整回测', values)
const NOT_PICKED = (values: TextValues) => t('{part}，{where}：{metric} {figure}，{trades} 笔交易。打开这一段的完整回测', values)

interface MapProps { map: SweepMap; item: SweepTicker; result: SweepResult; metric: SweepMetric }

function PartMap({ map, item, result, metric, part }: MapProps & { part: SweepPartKey }) {
  const labels = result.param_labels
  const [down, across] = [shortLabel(map.rowKey, labels), shortLabel(map.colKey, labels)]
  const at = (value: number, column: number) => `${down} ${value}${t('，')}${across} ${map.colValues[column]}`
  return (
    <div data-sweep-map={part} className="min-w-0">
      <p className="mb-2 text-table text-fg-2"><span className="font-medium text-fg">{PART_NAME[part]}</span> · {PART_NOTE[part]}</p>
      <table className="w-full table-fixed border-separate border-spacing-0.5 text-table">
        <caption className="sr-only">{t('{part}的{metric}：每行一个{down}，每列一个{across}', { part: PART_NAME[part], metric: metricInline(metric), down, across })}</caption>
        <thead>
          <tr className={cx('text-caption text-fg-3', numeric)}>
            <td className="w-12" />
            {map.colValues.map((value) => <th key={value} scope="col" className="pb-1 text-center font-medium">{value}</th>)}
          </tr>
        </thead>
        <tbody>
          {map.rowValues.map((value, rowIndex) => (
            <tr key={value}>
              <th scope="row" className={cx('pr-2 text-right text-caption font-medium text-fg-3', numeric)}>{value}</th>
              {map.parts[part][rowIndex].map((cell, index) => (
                <td key={map.colValues[index]} className="p-0">
                  {cell ? (
                    <Link
                      to={rowHref(item, result, cell.row, part)}
                      data-picked={cell.picked || undefined}
                      title={t('{where}：{figure}（{trades} 笔交易）。打开这一段的完整回测', { where: at(value, index), figure: cell.text, trades: cell.row[part].closed_trades })}
                      aria-label={(cell.picked ? PICKED : NOT_PICKED)({ part: PART_NAME[part], where: at(value, index), metric: metricInline(metric), figure: cell.text, trades: cell.row[part].closed_trades })}
                      className={cx(
                        'flex h-9 min-w-0 items-center justify-center rounded-md text-caption coarse:h-11', numeric, fill(cell, metric),
                        cell.idle ? 'text-fg-3' : 'text-fg', cell.picked ? 'font-medium outline outline-2 -outline-offset-2 outline-fg' : 'hover:shadow-[inset_0_0_0_1px_rgb(var(--border-input))]', focusRing,
                      )}
                    >
                      <span className="truncate">{cell.text}</span>
                    </Link>
                  ) : <span className="flex h-9 items-center justify-center text-caption text-fg-3" title={t('这组参数互相矛盾，没有回测')}>—</span>}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function Maps(props: MapProps) {
  const { map, result, metric } = props
  const labels = result.param_labels
  const axes = { metric: <span className="font-medium text-fg">{metricShort(metric)}</span>, down: shortLabel(map.rowKey, labels), across: shortLabel(map.colKey, labels) }
  return (
    <div className="flex min-w-0 flex-col gap-3">
      <p className="text-table text-fg-2">
        {map.fixed.length > 0
          ? tx('{metric} · 竖：{down}，横：{across}；其他参数固定在 {list}', { ...axes, list: map.fixed.map((item) => `${shortLabel(item.key, labels)} ${item.value ?? tc('inline', '默认')}`).join(t('、')) })
          : tx('{metric} · 竖：{down}，横：{across}', axes)}
      </p>
      <div className={cx('grid min-w-0 gap-6', map.colValues.length <= 6 && 'md:grid-cols-2')}>
        <PartMap {...props} part="train" />
        <PartMap {...props} part="test" />
      </div>
      <p className="flex flex-wrap items-center gap-x-4 gap-y-1 text-caption text-fg-3">
        <span className="inline-flex items-center gap-1.5"><span aria-hidden className="h-3 w-3 rounded-sm outline outline-2 -outline-offset-2 outline-fg" />{t('训练期第一，在样本外的同一格')}</span>
        <span>{metric === 'total_return' ? t('颜色越深收益或亏损越大，两张图同一把尺；点一格看这一段的完整回测') : t('颜色越深数值越高，两张图同一把尺；点一格看这一段的完整回测')}</span>
      </p>
    </div>
  )
}

function Lines({ item, result, metric }: Omit<MapProps, 'map'>) {
  const lines = useMemo(() => sweepLines(item, result.grid_keys, metric), [item, result.grid_keys, metric])
  const drawn = useMemo<SeriesLine[]>(() => (lines ? [
    { id: 'test', label: PART_NAME.test, tone: 'own', values: lines.test, display: lines.rows.map((row) => metricFigure(row.test, metric).text) },
    { id: 'train', label: PART_NAME.train, tone: 'basis', values: lines.train, display: lines.rows.map((row) => metricFigure(row.train, metric).text) },
  ] : []), [lines, metric])
  if (!lines) return null
  const label = shortLabel(lines.key, result.param_labels)
  const name = (step: string) => `${label} ${step}`
  const picked = lines.rows[lines.picked]
  return (
    <div data-sweep-lines="" className="min-w-0">
      <ChartFrame
        bare
        title={t('{metric}随{label}的变化', { metric: metricShort(metric), label })}
        legend={[
          { id: 'test', label: PART_NAME.test, value: metricFigure(picked.test, metric).text, tone: 'own' },
          { id: 'train', label: PART_NAME.train, value: metricFigure(picked.train, metric).text, tone: 'basis' },
        ]}
        height={180}
        caption={t('竖线是训练期第一的 {name}，图例里是它的数字。两条线走势差得远，说明在训练期挑出来的参数靠不住。', { name: name(lines.steps[lines.picked]) })}
      >
        <TimeSeries
          label={t('{metric}随{label}的变化', { metric: metricShort(metric), label })}
          dates={lines.steps}
          formatStep={(step) => step}
          lines={drawn}
          formatAxis={metric === 'total_return' ? (value) => axisRatio(value, { signed: true }) : axisNumber}
          selected={lines.picked}
          details={(index) => [{ label: t('样本外交易'), value: t('{trades} 笔', { trades: lines.rows[index].test.closed_trades }) }]}
        />
      </ChartFrame>
    </div>
  )
}

export function SweepMaps({ item, result, metric }: { item: SweepTicker; result: SweepResult; metric: SweepMetric }) {
  const map = useMemo(() => sweepMap(item, result.grid_keys, metric), [item, result.grid_keys, metric])
  return map ? <Maps map={map} item={item} result={result} metric={metric} /> : <Lines item={item} result={result} metric={metric} />
}
