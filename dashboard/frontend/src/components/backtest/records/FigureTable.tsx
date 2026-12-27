// The figures of the compared runs, a run to a line, in the columns of a result page. The better value of a column has a word under it
// ("最高", "最浅"), so it is seen without colour; there is none where nobody can say which is better.
import { useState, type ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { ExternalLink, Loader2, RotateCw, X } from 'lucide-react'
import { ScrollBox, cx, focusRing, numeric } from '@/components/ui'
import type { Overlay } from '@/features/backtest/contract'
import { runPath } from '@/features/backtest/model'
import { betterRun, betterWord, spanOf, type Judged } from '@/features/backtest/records'
import { fmtMoney, fmtPct } from '@/lib/format'
import { language, t, tc } from '@/lib/i18n'
import { CARD } from '../shared/edge'
import { LookKey } from '../shared/ChartReadout'
import { changeText } from '../shared/chartWords'
import { useSpace, type Space } from '../shared/space'
import { Change, NONE, Verdict, ratioText } from './figures'
import { lookOf } from './OverlayChart'
import type { Rerun } from './work'

type Run = Overlay['runs'][number]
const whole = (value: number | null) => (value === null ? NONE : fmtPct(value, { ratio: true, digits: 0 })) // exact-ok: whole percents for reading

interface Column { key: string; head: string; judged?: Judged; width: number; cell: (run: Run) => ReactNode; more?: (run: Run) => string | null }

const COLUMNS: Column[] = [
  { key: 'total_return', head: tc('core', '收益'), judged: 'total_return', width: 84, cell: ({ core, era }) => <span className="font-medium"><Change value={core.total_return} quiet={era === 'legacy'} /></span> },
  { key: 'excess', head: tc('records', '比持有'), judged: 'excess', width: 84, cell: ({ excess, era }) => <Change value={excess} quiet={era === 'legacy'} /> },
  { key: 'annualized_return', head: tc('core', '年化'), judged: 'annualized_return', width: 80, cell: ({ core, era }) => <Change value={core.annualized_return} quiet={era === 'legacy'} /> },
  { key: 'max_drawdown', head: tc('records', '最大回撤'), judged: 'max_drawdown', width: 84, cell: ({ core, era }) => <Change value={core.max_drawdown} tone={false} quiet={era === 'legacy'} /> },
  { key: 'volatility', head: tc('core', '波动'), judged: 'volatility', width: 68, cell: ({ core }) => <span className={core.volatility === null ? 'text-fg-3' : undefined}>{changeText(core.volatility).replace('+', '')}</span> },
  {
    key: 'sharpe', head: tc('core', '夏普'), judged: 'sharpe', width: 112, cell: ({ core }) => <span className={core.sharpe === null ? 'text-fg-3' : 'text-fg'}>{ratioText(core.sharpe)}</span>,
    more: ({ core }) => (core.sharpe_low === null || core.sharpe_high === null ? null : t('{low} 到 {high}', { low: ratioText(core.sharpe_low), high: ratioText(core.sharpe_high) })),
  },
  { key: 'exposure', head: tc('core', '仓位'), width: 56, cell: ({ core }) => whole(core.exposure) },
  { key: 'closed_trades', head: tc('core', '笔数'), width: 72, cell: ({ core }) => core.closed_trades ?? NONE, more: ({ core }) => (core.win_rate === null ? null : t('胜率 {rate}', { rate: whole(core.win_rate) })) },
  { key: 'costs', head: tc('core', '成本'), width: 84, cell: ({ core, currency }) => (core.costs === null || core.costs === undefined ? NONE : fmtMoney(core.costs, currency, { digits: 0 })) }, // exact-ok: whole units for reading
]
const LESS: Record<Exclude<Space, 'phone'>, string[]> = { wide: [], mid: ['volatility', 'costs'], slim: ['volatility', 'costs', 'annualized_return', 'exposure', 'closed_trades', 'sharpe'] }

export interface FigureTableProps {
  runs: Run[]
  names: string[]
  /** Why no value is called better; empty: they may be compared. */
  doubts: string[]
  reruns: Record<string, Rerun>
  onRerun: (run: Run) => void
  onRemove: (run: Run) => void
  readOnlyReason?: string
}

const columnsOf = (runs: Run[]) => COLUMNS.filter(({ key }) => key !== 'excess' || runs.some(({ excess }) => excess !== null && excess !== undefined))
const spanText = (run: Run) => spanOf({ first_date: run.dates[0], last_date: run.dates[run.dates.length - 1] })

export function FigureTable({ runs, names, doubts, reruns, onRerun, onRemove, readOnlyReason }: FigureTableProps) {
  const space = useSpace()
  const best = (key: Judged | undefined) => (key && !doubts.length ? betterRun(runs, key) : null)
  if (space === 'phone') return <Turned runs={runs} names={names} best={best} />
  const columns = columnsOf(runs).filter(({ key }) => !LESS[space].includes(key))
  return (
    <div className={cx(CARD, 'px-4 py-2')}>
    <table data-figures="" className={cx('w-full table-fixed whitespace-nowrap text-table', numeric)}>
      <caption className="sr-only">{t('几次回测的结果')}</caption>
      <colgroup><col />{columns.map(({ key, width }) => <col key={key} style={{ width }} />)}<col style={{ width: language() === 'en' ? 100 : 84 }} /><col style={{ width: 88 }} /></colgroup>
      <thead>
        <tr className="h-[26px] text-caption text-fg-3">
          <th scope="col" className="text-left font-normal">{t('回测')}</th>
          {columns.map(({ key, head }) => <th key={key} scope="col" className="pl-2 text-right font-normal">{head}</th>)}
          <th scope="col" className="pl-4 text-left font-normal">{tc('records', '检查')}</th>
          <th scope="col"><span className="sr-only">{t('操作')}</span></th>
        </tr>
      </thead>
      <tbody>
        {runs.map((run, index) => {
          const again = reruns[run.run_id]
          const busy = again?.state === 'running' || again?.state === 'waiting'
          const code = run.ticker.split(':')[1] ?? run.ticker
          return (
            <tr key={run.run_id} data-run={run.run_id} className="group/row h-[46px] border-t border-line align-top">
              <th scope="row" className="py-1 pr-2 text-left font-normal">
                <span className="flex min-w-0 items-center gap-2">
                  <LookKey look={lookOf(index)} />
                  <Link to={runPath(run.run_id)} title={run.title} className={cx('min-w-0 truncate rounded-sm font-medium text-fg hover:underline', focusRing)}>{run.title}</Link>
                </span>
                <span className="flex min-w-0 items-center gap-1.5 pl-[22px] text-caption text-fg-3" title={spanText(run)?.full}>
                  {again && again.state !== 'done'
                    ? <>{busy && <Loader2 size={12} aria-hidden className="shrink-0 animate-spin text-accent motion-reduce:animate-none" />}<span role="status" className={cx('truncate', again.state === 'failed' && 'text-warn')} title={again.text ?? undefined}>{again.state === 'failed' ? t('没有跑完：{reason}', { reason: again.text ?? t('服务没有给出原因') }) : again.text ?? t('正在开始')}</span></>
                    : <span className="truncate">{[[run.name, code].filter(Boolean).join(' '), spanText(run)?.text].filter(Boolean).join(' · ')}</span>}
                </span>
              </th>
              {columns.map((column) => {
                const missing = run.core.missing?.[column.key]
                const better = best(column.judged) === index
                const more = better ? betterWord(column.judged!, runs.length) : column.more?.(run)
                return (
                  <td key={column.key} title={missing} data-better={better || undefined} className="py-1 pl-2 text-right text-fg">
                    <span className={cx('block', better && 'font-medium')}>{column.cell(run)}</span>
                    {more && <span className={cx('block text-caption', better ? 'font-medium text-fg-2' : 'text-fg-3')}>{more}</span>}
                    {missing && <span className="sr-only">{missing}</span>}
                  </td>
                )
              })}
              <td className="py-1 pl-4"><Verdict trust={run.trust} era={run.era} /></td>
              <td className="pt-px">
                <span className="flex justify-end">
                  <Link to={runPath(run.run_id)} title={t('打开')} aria-label={t('打开 {name}', { name: names[index] })} className={ACT}><ExternalLink size={14} aria-hidden /></Link>
                  <button type="button" title={readOnlyReason ?? (run.era === 'legacy' ? t('用现在的程序重新运行') : t('重新运行'))} aria-label={t('重新运行 {name}', { name: names[index] })} disabled={busy || Boolean(readOnlyReason)} onClick={() => onRerun(run)} className={ACT}><RotateCw size={14} aria-hidden /></button>
                  <button type="button" title={t('不比这一个')} aria-label={t('不比 {name}', { name: names[index] })} onClick={() => onRemove(run)} className={ACT}><X size={14} aria-hidden /></button>
                </span>
              </td>
            </tr>
          )
        })}
      </tbody>
    </table>
    </div>
  )
}

const ACT = cx('grid h-7 w-7 place-items-center rounded-md text-fg-3 enabled:hover:bg-fg/[.06] hover:text-fg disabled:opacity-40 coarse:h-9 coarse:w-9', focusRing)

/** On a phone: a line for each figure, a column for each run. */
function Turned({ runs, names, best }: { runs: Run[]; names: string[]; best: (key: Judged | undefined) => number | null }) {
  const [all, setAll] = useState(false)
  const columns = columnsOf(runs)
  const shown = all ? columns : columns.filter(({ key }) => ['total_return', 'excess', 'max_drawdown', 'sharpe', 'closed_trades'].includes(key))
  return (
    <div className={cx(CARD, 'px-4 pb-3 pt-2')}>
      <ScrollBox label={t('几次回测的结果')} className="-mx-4 px-4">
        <table data-figures="" className={cx('w-full text-table', numeric)}>
          <thead>
            <tr className="align-bottom text-caption">
              <th scope="col" className="sticky left-0 z-[1] w-[4.25rem] bg-surface pb-1.5 text-left font-normal text-fg-3"><span className="sr-only">{t('数字')}</span></th>
              {runs.map((run, index) => (
                <th key={run.run_id} scope="col" className="min-w-[5.5rem] pb-1.5 pl-2 text-right font-normal">
                  <span className="flex justify-end pb-1"><LookKey look={lookOf(index)} /></span>
                  <Link to={runPath(run.run_id)} className={cx('line-clamp-3 rounded-sm font-medium text-fg', focusRing)}>{names[index]}</Link>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {shown.map((column) => (
              <tr key={column.key} className="border-t border-line align-top">
                <th scope="row" className="sticky left-0 z-[1] whitespace-nowrap bg-surface py-2 pr-2 text-left font-normal text-fg-2">{column.head}</th>
                {runs.map((run, index) => {
                  const better = best(column.judged) === index
                  const more = better ? betterWord(column.judged!, runs.length) : column.more?.(run)
                  return <td key={run.run_id} data-better={better || undefined} className="whitespace-nowrap py-2 pl-2 text-right text-fg"><span className={cx(better && 'font-medium')}>{column.cell(run)}</span>{more && <span className={cx('block text-caption', better ? 'font-medium text-fg-2' : 'text-fg-3')}>{more}</span>}</td>
                })}
              </tr>
            ))}
            <tr className="border-t border-line"><th scope="row" className="sticky left-0 z-[1] bg-surface py-2 text-left font-normal text-fg-2">{tc('records', '检查')}</th>{runs.map((run) => <td key={run.run_id} className="py-2 pl-2 text-right"><Verdict trust={run.trust} era={run.era} /></td>)}</tr>
          </tbody>
        </table>
      </ScrollBox>
      <button type="button" aria-expanded={all} onClick={() => setAll(!all)} className={cx('mt-1.5 rounded-sm text-table text-accent hover:underline', focusRing)}>{all ? t('只看主要的') : t('全部数字')}</button>
    </div>
  )
}
