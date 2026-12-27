// Every setting as a row, in the order of the part that picked. A row shows itself on the maps; 打开 makes it a run of its own.
import { useState } from 'react'
import { Button, DataTable, cx, numeric, type Column } from '@/components/ui'
import type { Param } from '@/features/backtest/contract'
import { aimShort, figureOf, idle, settingText, valueText, varied, type FullStock, type SearchResult, type SweepMetric, type TriedRow } from '@/features/backtest/search3'
import { plainLabel } from '@/features/backtest/form3'
import { fmtPct } from '@/lib/format'
import { t } from '@/lib/i18n'
import { NONE, Return, aimText } from './figures'
import { EDGE, SHEET } from '../shared/edge'

const SEEN = 10
/** The names of the columns are longer than their figures, above all in English: they take two lines before the table scrolls sideways. */
const head = (text: string) => ({ header: <span className="inline-block max-w-[7rem] whitespace-normal text-right align-bottom leading-4">{text}</span>, label: text })

export function TryTable({ stock, result, metric, params, selected, onSelect, onOpen, opening }: {
  stock: FullStock; result: SearchResult; metric: SweepMetric; params: Param[]; selected: TriedRow; onSelect: (row: TriedRow) => void; onOpen: (row: TriedRow) => void; opening: TriedRow | null
}) {
  const [all, setAll] = useState(false)
  const { rows } = stock
  const keys = varied(rows, result.grid_keys)
  const label = (key: string) => plainLabel(result.param_labels[key] ?? key)
  const param = (key: string) => params.find((item) => item.key === key) ?? null
  const aim = (row: TriedRow, part: 'train' | 'test') => (idle(row[part]) ? <span className="text-fg-3">{t('没有交易')}</span> : <span className={numeric}>{aimText(figureOf(row, part, metric), metric)}</span>)
  const depth = (value: number | null) => (value === null ? <span className="text-fg-3">{NONE}</span> : fmtPct(value, { ratio: true, digits: 1 })) // exact-ok: one place for reading
  const open = (row: TriedRow) => <Button size="sm" variant="ghost" className="text-accent" loading={opening === row} disabled={opening !== null && opening !== row} aria-label={t('打开{setting}的回测', { setting: settingText(result, row, params) })} onClick={() => onOpen(row)}>{t('打开')}</Button>
  const columns: Column<TriedRow>[] = [
    { key: 'rank', ...head(t('训练期名次')), numeric: true, width: 124, render: (row) => row.train_rank, sortValue: (row) => row.train_rank },
    ...keys.map((key): Column<TriedRow> => ({
      key: `param:${key}`, ...head(label(key)), numeric: param(key)?.type !== 'choice', render: (row) => <span className="font-medium text-fg">{valueText(param(key), row.params[key])}</span>,
      sortValue: (row) => { const value = row.params[key]; return typeof value === 'boolean' ? String(value) : value },
    })),
    { key: 'train', ...head(t('训练期{metric}', { metric: aimShort(metric) })), numeric: true, render: (row) => <span className="text-fg-3">{aim(row, 'train')}</span>, sortValue: (row) => figureOf(row, 'train', metric) },
    { key: 'test', ...head(t('样本外{metric}', { metric: aimShort(metric) })), numeric: true, render: (row) => aim(row, 'test'), sortValue: (row) => figureOf(row, 'test', metric) },
    ...(metric === 'total_return' ? [] : [{ key: 'gain', ...head(t('样本外收益')), numeric: true, render: (row: TriedRow) => <Return value={idle(row.test) ? null : row.test.total_return} />, sortValue: (row: TriedRow) => (idle(row.test) ? null : row.test.total_return) }]),
    { key: 'same', ...head(t('同样仓位')), numeric: true, hideUnder: 960, render: (row) => <Return value={row.test.same_exposure_return} />, sortValue: (row) => row.test.same_exposure_return ?? null },
    { key: 'drawdown', ...head(t('样本外最大回撤')), numeric: true, hideUnder: 1120, render: (row) => depth(idle(row.test) ? null : row.test.max_drawdown), sortValue: (row) => row.test.max_drawdown },
    { key: 'trades', ...head(t('样本外交易')), numeric: true, hideUnder: 700, render: (row) => row.test.closed_trades, sortValue: (row) => row.test.closed_trades },
    { key: 'open', header: <span className="sr-only">{t('打开')}</span>, label: t('打开'), width: 72, align: 'right', render: open },
  ]
  return (
    <section aria-label={t('每一组的数字')} data-tries="" className={cx(SHEET, 'flex flex-col gap-2')}>
      <div className="flex min-h-7 items-center justify-between gap-3"><h3 className="text-title text-fg">{t('每一组的数字')}</h3>{rows.length > SEEN ? <Button size="sm" variant="ghost" onClick={() => setAll(!all)}>{all ? t('只看前 {count} 组', { count: SEEN }) : t('全部 {count} 组', { count: rows.length })}</Button> : null}</div>
      <div className={EDGE}><DataTable
        caption={t('每一组的数字')} columns={columns} rows={all ? rows : rows.slice(0, SEEN)} rowKey={(row) => String(row.train_rank)} mobile="cards" onRowClick={onSelect}
        rowClassName={(row) => cx(row === selected && 'bg-accent/10')}
        card={(row) => (
          <div className="flex min-w-0 flex-col gap-1">
            <div className="flex items-center justify-between gap-2"><span className={cx('text-table font-medium text-fg', numeric)}>{row.train_rank}. {settingText(result, row, params)}</span>{open(row)}</div>
            <p className={cx('flex flex-wrap gap-x-4 text-table text-fg-2', numeric)}><span>{t('训练期')} {aim(row, 'train')}</span><span>{t('样本外')} {aim(row, 'test')}</span><span><Return value={idle(row.test) ? null : row.test.total_return} /></span><span>{t('{count} 笔', { count: row.test.closed_trades })}</span></p>
          </div>
        )}
      /></div>
    </section>
  )
}
