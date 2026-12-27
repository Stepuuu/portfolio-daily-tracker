// The runs saved last, each a way back to its result: what was tried, how it went beside holding, and what the checks said.
import { Link, useNavigate } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { buttonClass, cx, focusRing, numeric } from '@/components/ui'
import { focusRingInset } from '@/components/ui/cx'
import type { HistoryRow3 } from '@/features/backtest/contract'
import { useDraft } from '@/features/backtest/draft'
import { runPath } from '@/features/backtest/model'
import { nameOf, numbersText } from '@/features/backtest/records'
import { verdictWord } from '@/features/backtest/words3'
import { fetchRecords, recordsKey } from '@/services/backtest'
import { t, tc } from '@/lib/i18n'
import { changeText, plainText } from '../shared/chartWords'
import { EDGE } from '../shared/edge'
import { useSpace } from '../shared/space'
import { StatusIcon } from '../shared/TrustPanel'
import { CELL, Gain, Part, Table, Th } from './parts'

/** What is asked for of the records: those made last. */
export const SHOWN = { limit: 6 }

/** The net value of a run as a small line; the dotted one is the capital. */
export function SmallLine({ values, width = 88, height = 20 }: { values: number[] | null; width?: number; height?: number }) {
  if (!values || values.length < 2) return <span aria-hidden style={{ width }} className="inline-block" />
  const [low, high] = [Math.min(1, ...values), Math.max(1, ...values)]
  const y = (value: number) => 1 + (1 - (value - low) / (high - low || 1)) * (height - 2)
  const x = (at: number) => (at / (values.length - 1)) * width
  return (
    <svg aria-hidden width={width} height={height} className="block">
      <line x1={0} x2={width} y1={y(1)} y2={y(1)} strokeWidth={1} strokeDasharray="1.5 2.5" className="stroke-line-input" />
      <polyline points={values.map((value, at) => `${x(at)},${y(value)}`).join(' ')} fill="none" strokeWidth={1.5} strokeLinejoin="round" className="stroke-accent" />
    </svg>
  )
}

/** Its numbers stand beside it with their names. */
const titleOf = (row: HistoryRow3) => (row.params_text ? nameOf(row) : row.title)
const dayOf = (row: HistoryRow3) => (row.run_date ?? '').slice(0, 10)
const span = (row: HistoryRow3) => (row.first_date && row.last_date ? t('{from} 至 {to}', { from: row.first_date.slice(0, 7), to: row.last_date.slice(0, 7) }) : '—')

export function RecentRuns() {
  const space = useSpace()
  const navigate = useNavigate()
  const last = useDraft((state) => state.last)
  const query = useQuery({ queryKey: recordsKey(SHOWN), queryFn: ({ signal }) => fetchRecords(SHOWN, signal), staleTime: 0, retry: 1 })
  const rows = query.data?.runs ?? []
  // Where nothing is kept (the demo), the last run of this visit can still be opened.
  if (!rows.length) {
    return last ? <p className="text-table text-fg-3">{t('刚才的回测：')}<Link to={runPath(last.id)} className={cx('rounded-sm text-accent hover:underline', focusRing)}>{last.title}</Link></p> : null
  }
  const all = <Link to="/backtest/runs" className={buttonClass({ size: 'sm', variant: 'ghost' })}>{tc('records', '全部记录')}</Link>
  if (space === 'phone' || space === 'slim') {
    return (
      <Part title={t('最近的回测')} actions={all}>
        <ul className={cx(EDGE, 'divide-y divide-line [&_li]:!px-0')}>
          {rows.map((row) => (
            <li key={row.run_id}>
              <Link to={runPath(row.run_id)} title={[row.title, row.params_text].filter(Boolean).join(' · ')} className={cx('grid grid-cols-[minmax(0,1fr)_auto] gap-x-3 px-4 py-2 text-table', numeric, focusRingInset)}>
                <span className="truncate font-medium text-fg">{titleOf(row)}</span><Gain value={row.total_return} className="text-right font-medium" />
                <span className="truncate text-caption text-fg-3">{[numbersText(row), dayOf(row)].filter(Boolean).join(' · ')}</span>
                <span className="text-right text-caption text-fg-3">{row.excess === null ? '' : t('比持有 {gap}', { gap: changeText(row.excess) })}</span>
              </Link>
            </li>
          ))}
        </ul>
      </Part>
    )
  }
  const wide = space === 'wide'
  return (
    <Part title={t('最近的回测')} actions={all}>
      <div className={EDGE}><Table
        label={t('最近的回测')}
        className="table-fixed [&_:is(td,th):nth-last-child(2)]:pl-6"
        head={(
          <>
            <Th left>{t('股票和方法')}</Th>{wide && <Th left width={132}>{t('区间')}</Th>}<Th left width={88}>{tc('chart', '净值')}</Th><Th width={76}>{tc('core', '收益')}</Th>
            <Th width={88} says={t('比同一段时间一直持有多多少，单位是百分点。')}>{t('比持有')}</Th><Th width={118}>{t('最大回撤')}</Th>{wide && <Th width={56}>{tc('core', '夏普')}</Th>}
            <Th left width={156}>{t('检查')}</Th><Th width={116}>{t('什么时候')}</Th>
          </>
        )}
      >
        {rows.map((row) => (
          <tr key={row.run_id} onClick={() => navigate(runPath(row.run_id))} className="h-9 cursor-pointer border-t border-line hover:bg-surface-2">
            <td className="pr-4 text-left">
              <span className="flex min-w-0 items-baseline gap-2.5">
                <Link to={runPath(row.run_id)} title={row.title} onClick={(event) => event.stopPropagation()} className={cx('min-w-0 truncate rounded-sm font-medium text-fg', row.params_text && 'shrink-0 max-w-[75%]', focusRing)}>{titleOf(row)}</Link>
                <span className="min-w-0 truncate text-caption text-fg-3" title={row.params_text}>{numbersText(row)}</span>
              </span>
            </td>
            {wide && <td className="text-left text-fg-3" title={`${row.first_date ?? ''} - ${row.last_date ?? ''}`}>{span(row)}</td>}
            <td><SmallLine values={row.spark} width={76} /></td>
            <td className={CELL}><Gain value={row.total_return} className="font-medium" /></td>
            <td className={CELL}><Gain value={row.excess} /></td>
            <td className={cx(CELL, 'text-fg-2')}>{changeText(row.max_drawdown)}</td>
            {wide && <td className={cx(CELL, 'text-fg-2')}>{plainText(row.sharpe)}</td>}
            <td className="pl-6 text-left text-fg-2">
              <span className="inline-flex items-center gap-1.5">{row.era === 'legacy' ? t('旧算法') : <><StatusIcon status={row.trust ?? 'unknown'} size={13} />{verdictWord(row.trust)}</>}</span>
            </td>
            <td className={cx(CELL, 'text-fg-3')} title={row.run_date ?? undefined}>{dayOf(row)}</td>
          </tr>
        ))}
      </Table></div>
    </Part>
  )
}
