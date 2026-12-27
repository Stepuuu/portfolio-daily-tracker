// Every setting that was tried, at a glance. Two numbers: two maps of the same places on one scale, 训练期 where the setting was picked and
// 样本外 where it was only checked; the picked one is outlined in both and the ones a step beside it are marked, because a good setting has
// good neighbours and a lucky one stands alone. One number: two lines over its values. A cell shows its setting everywhere on the page.
import { useMemo } from 'react'
import { LineKey, TimeSeries, cx, focusRing, numeric, type SeriesLine } from '@/components/ui'
import type { Param } from '@/features/backtest/contract'
import {
  aimShort, figureOf, idle, standing, tryMap, valueText, varied, type FullStock, type SearchResult, type SweepMetric, type TryCell, type TryMap, type TriedRow,
} from '@/features/backtest/search3'
import { plainLabel } from '@/features/backtest/form3'
import { axisNumber, axisRatio } from '@/lib/format'
import { pnlHeatClass } from '@/lib/pnlColor'
import { t } from '@/lib/i18n'
import { tx } from '@/lib/i18nRich'
import { StatusIcon } from '../shared/TrustPanel'
import { useSpace } from '../shared/space'
import { NONE, aimText } from './figures'

/** A ratio is neither a gain nor a loss: one colour, deeper for higher. */
const DEPTH = ['bg-surface-2', 'bg-accent/10', 'bg-accent/20', 'bg-accent/30', 'bg-accent/40'] as const
const fill = ({ value, shade }: TryCell, metric: SweepMetric) => (value === null ? 'bg-surface-2' : metric === 'total_return' ? pnlHeatClass(value, shade) : DEPTH[shade])

export interface MapsProps {
  stock: FullStock
  result: SearchResult
  metric: SweepMetric
  params: Param[]
  selected: TriedRow
  onSelect: (row: TriedRow) => void
}

const PART = { train: t('训练期'), test: t('样本外') }

function OneMap({ map, part, metric, params, selected, onSelect, labels }: Pick<MapsProps, 'metric' | 'params' | 'selected' | 'onSelect'> & { map: TryMap; part: 'train' | 'test'; labels: Record<string, string> }) {
  const label = (key: string) => plainLabel(labels[key] ?? key)
  const text = (key: string, value: TryMap['rowValues'][number]) => valueText(params.find((param) => param.key === key) ?? null, value)
  const low = map.rowValues.length > 10 ? 'h-6' : 'h-8'
  const bare = map.colValues.length > 9
  return (
    <div className="min-w-0" data-map={part}>
      <p className="mb-1 text-table text-fg"><span className="font-medium">{PART[part]}</span><span className="text-fg-3"> · {part === 'train' ? t('在这里挑') : t('只用来检验')}</span></p>
      <table className="w-full table-fixed border-separate border-spacing-0.5">
        <caption className="sr-only">{t('{part}的{metric}：每行一个{down}，每列一个{across}', { part: PART[part], metric: aimShort(metric), down: label(map.rowKey), across: label(map.colKey) })}</caption>
        <thead>
          <tr className={cx('text-caption text-fg-3', numeric)}>
            <td className="w-14" />
            {map.colValues.map((value) => <th key={String(value)} scope="col" className="truncate pb-0.5 text-center font-normal">{text(map.colKey, value)}</th>)}
          </tr>
        </thead>
        <tbody>
          {map.rowValues.map((down, line) => (
            <tr key={String(down)}>
              <th scope="row" className={cx('truncate pr-2 text-right text-caption font-normal text-fg-3', numeric)}>{text(map.rowKey, down)}</th>
              {map[part][line].map((cell, column) => {
                const across = map.colValues[column]
                if (!cell) return <td key={String(across)} className="p-0"><span className={cx('block', low)} title={t('这组数互相矛盾，没有试')}><span className="sr-only">{t('这组数互相矛盾，没有试')}</span></span></td>
                const said = cell.value === null ? t('没有交易') : aimText(cell.value, metric)
                const where = `${label(map.rowKey)} ${text(map.rowKey, down)} · ${label(map.colKey)} ${text(map.colKey, across)}`
                return (
                  <td key={String(across)} className="p-0">
                    <button
                      type="button" onClick={() => onSelect(cell.row)} aria-pressed={cell.row === selected} data-picked={cell.picked || undefined} data-beside={cell.beside || undefined}
                      title={`${where}${t('：')}${said}${t('，{count} 笔交易', { count: cell.row[part].closed_trades })}`}
                      aria-label={`${PART[part]}${t('，')}${where}${t('：')}${said}${cell.picked ? t('，训练期第一') : ''}`}
                      className={cx(
                        'relative flex w-full min-w-0 items-center justify-center rounded text-caption coarse:h-10', low, numeric, fill(cell, metric), cell.value === null ? 'text-fg-3' : 'text-fg',
                        cell.picked ? 'font-semibold outline outline-2 -outline-offset-2 outline-fg' : cell.beside ? 'outline-dashed outline-1 -outline-offset-1 outline-fg-3' : 'hover:shadow-[inset_0_0_0_1px_rgb(var(--border-input))]',
                        cell.row === selected && !cell.picked && 'shadow-[inset_0_0_0_2px_rgb(var(--accent))] hover:shadow-[inset_0_0_0_2px_rgb(var(--accent))]', focusRing,
                      )}
                    >
                      {!bare && <span className="truncate">{cell.value === null ? NONE : said}</span>}
                    </button>
                  </td>
                )
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

/** Whether the picked setting stands on a hill or alone, in one sentence. */
function Standing({ stock, result, metric }: Pick<MapsProps, 'stock' | 'result' | 'metric'>) {
  const found = useMemo(() => standing(stock.rows, result.grid_keys, metric), [stock.rows, result.grid_keys, metric])
  if (!found) return null
  const { count, own, beside, all, kind } = found
  const values = { count, own: <span className={cx('text-fg', numeric)}>{aimText(own, metric)}</span>, beside: <span className={cx('text-fg', numeric)}>{aimText(beside, metric)}</span>, all: aimText(all, metric) }
  const said = {
    lonely: tx('训练期里它是 {own}，旁边 {count} 组的中间数只有 {beside}（全部是 {all}）：孤零零一个高点，更像是碰巧。', values),
    middle: tx('训练期里它是 {own}，旁边 {count} 组的中间数是 {beside}（全部是 {all}）：数字差一点，结果就差一截。', values),
    hill: tx('训练期里它是 {own}，旁边 {count} 组的中间数是 {beside}（全部是 {all}）：数字差一点，结果也差不多。', values),
  }
  return (
    <p data-standing={kind} className="flex min-w-0 gap-1.5 text-table text-fg-2">
      {kind === 'lonely' && <span className="pt-0.5"><StatusIcon status="warn" /></span>}
      <span>{said[kind]}</span>
    </p>
  )
}

const bareStep = (step: string) => step

function Lines({ stock, result, metric, params, selected, onSelect }: MapsProps) {
  const key = varied(stock.rows, result.grid_keys)[0]
  const rows = useMemo(() => [...stock.rows].sort((a, b) => Number(a.params[key]) - Number(b.params[key])), [stock.rows, key]) // exact-ok: the order of the axis
  const lines = useMemo<SeriesLine[]>(() => [
    { id: 'test', label: PART.test, tone: 'own', values: rows.map((row) => figureOf(row, 'test', metric)), display: rows.map((row) => aimText(figureOf(row, 'test', metric), metric)) },
    { id: 'train', label: PART.train, tone: 'basis', values: rows.map((row) => figureOf(row, 'train', metric)), display: rows.map((row) => aimText(figureOf(row, 'train', metric), metric)) },
  ], [rows, metric])
  const param = params.find((item) => item.key === key) ?? null
  const name = plainLabel(result.param_labels[key] ?? key)
  const at = rows.indexOf(selected)
  // On a phone the chart has a line of its own with the figures of the setting that was touched.
  const phone = useSpace() === 'phone'
  const title = t('{metric}随{label}的变化', { metric: aimShort(metric), label: name })
  const key_ = (tone: 'own' | 'basis', part: 'train' | 'test') => <span className="inline-flex items-center gap-1.5"><LineKey tone={tone} />{PART[part]} <span className={cx('text-fg', numeric)}>{aimText(figureOf(selected, part, metric), metric)}</span></span>
  return (
    <div data-lines="" className="flex min-w-0 flex-col gap-2">
      <p className="flex flex-wrap items-center gap-x-4 gap-y-1 text-table text-fg-2"><span className="text-title text-fg">{title}</span>{!phone && <><span className={numeric}>{name} {valueText(param, selected.params[key])}</span>{key_('own', 'test')}{key_('basis', 'train')}</>}</p>
      <TimeSeries
        label={title} height={200} dates={rows.map((row) => String(row.params[key]))} formatStep={(step) => `${name} ${step}`} markStep={bareStep} lines={lines} selected={at} onSelect={(index) => onSelect(rows[index])}
        formatAxis={metric === 'total_return' ? (value) => axisRatio(value, { signed: true }) : axisNumber}
        details={(index) => [{ label: t('样本外交易'), value: idle(rows[index].test) ? t('没有交易') : t('{trades} 笔', { trades: rows[index].test.closed_trades }) }]}
      />
    </div>
  )
}

export function TryMaps(props: MapsProps) {
  const { stock, result, metric, params, selected, onSelect } = props
  const phone = useSpace() === 'phone'
  const map = useMemo(() => tryMap(stock.rows, result.grid_keys, metric, selected), [stock.rows, result.grid_keys, metric, selected])
  const label = (key: string) => plainLabel(result.param_labels[key] ?? key)
  const quiet = map !== null && [...map.train, ...map.test].flat().some((cell) => cell !== null && cell.value === null)
  const single = !map && varied(stock.rows, result.grid_keys).length === 1
  if (!map && !single) return null
  return (
    <section aria-label={t('试过的每一组')} className="flex min-w-0 flex-col gap-3">
      {map && (
        <p className="text-table text-fg-2">
          <span className="mr-2 text-title text-fg">{aimShort(metric)}</span>{t('竖着是{down}，横着是{across}', { down: label(map.rowKey), across: label(map.colKey) })}{t('，')}{metric === 'total_return' ? t('颜色越深，赚或亏得越多') : t('颜色越深数越大')}
          {map.fixed.length > 0 && t('；{list} 不变', { list: map.fixed.map(({ key, value }) => `${label(key)} ${valueText(params.find((param) => param.key === key) ?? null, value)}`).join(t('、')) })}
        </p>
      )}
      {map ? (
        <div className={cx('grid min-w-0 gap-x-8 gap-y-4', !phone && map.colValues.length <= 12 && 'grid-cols-2')}>
          {(['train', 'test'] as const).map((part) => <OneMap key={part} {...{ map, part, metric, params, selected, onSelect }} labels={result.param_labels} />)}
        </div>
      ) : <Lines {...props} />}
      <div className="flex min-w-0 flex-col gap-1">
        <Standing {...{ stock, result, metric }} />
        {map && <p className="flex flex-wrap items-center gap-x-4 gap-y-1 text-caption text-fg-3"><span className="inline-flex items-center gap-1.5"><span aria-hidden className="h-3 w-4 rounded-sm outline outline-2 -outline-offset-2 outline-fg" />{t('训练期第一')}</span><span className="inline-flex items-center gap-1.5"><span aria-hidden className="h-3 w-4 rounded-sm outline-dashed outline-1 -outline-offset-1 outline-fg-3" />{t('旁边的几组')}</span>{quiet && <span>{NONE} {t('没有交易')}</span>}</p>}
      </div>
    </section>
  )
}
