// 最近测过: the runs of several stocks the service still has, newest first, each a way back to its result.
import { Link } from 'react-router-dom'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { Trash2 } from 'lucide-react'
import { Button, IconButton, Popover, cx, numeric, toast } from '@/components/ui'
import { focusRingInset } from '@/components/ui/cx'
import { useAppMode } from '@/components/shell/useAppMode'
import { deletePortfolio, fetchPortfolios, portfolioListKey, portfolioPath } from '@/features/backtest/portfolio/api'
import type { PortfolioList } from '@/features/backtest/portfolio/contract'
import { isGoing } from '@/features/backtest/portfolio/words'
import { fmtDateTime } from '@/lib/format'
import { refusal } from '@/services/backtest'
import { t } from '@/lib/i18n'
import { Gain, Part } from '../result/parts'
import { StatusIcon } from '../shared/TrustPanel'

type Row = PortfolioList['runs'][number]
const FIRST = 8

function Outcome({ row }: { row: Row }) {
  if (isGoing(row)) return <span className="inline-flex items-center gap-1.5 text-fg-2"><StatusIcon status="running" />{t('正在算')}</span>
  if (row.status === 'failed') return <span className="inline-flex items-center gap-1.5 text-fg-2"><StatusIcon status="warn" />{t('没有跑完')}</span>
  if (row.status === 'cancelled') return <span className="text-fg-3">{t('停掉了')}</span>
  return <span className="inline-flex items-center gap-1.5">{(row.verdict === 'bad' || row.verdict === 'warn') && <StatusIcon status={row.verdict} />}<Gain value={row.total_return} className="font-medium" /></span>
}

export function Recent() {
  const client = useQueryClient()
  const { readOnlyReason } = useAppMode()
  const query = useQuery({ queryKey: portfolioListKey, queryFn: ({ signal }) => fetchPortfolios(signal), staleTime: 0, retry: 1, refetchInterval: ({ state }) => (state.data?.runs.some(isGoing) ? 3000 : false) })
  const rows = query.data?.runs ?? []
  if (!rows.length) return null
  const remove = async (id: string) => {
    try {
      await deletePortfolio(id)
      void client.invalidateQueries({ queryKey: portfolioListKey })
    } catch (error) {
      toast.warn(refusal(error).message)
    }
  }
  return (
    <Part title={t('最近测过')}>
      <ul data-recent="" className="divide-y divide-line border-t border-line">
        {rows.slice(0, FIRST).map((row) => (
          <li key={row.id} className="flex min-w-0 items-center gap-2">
            <Link to={portfolioPath(row.id)} className={cx('grid min-h-9 min-w-0 flex-1 grid-cols-[minmax(0,1fr)_auto] items-center gap-x-4 rounded-md py-1.5 text-table hover:bg-surface-2 coarse:min-h-11 sm:grid-cols-[minmax(0,1fr)_7rem_9rem]', numeric, focusRingInset)}>
              <span className="min-w-0"><span className="block font-medium text-fg sm:truncate">{row.title}</span>{row.about && <span className="block text-caption text-fg-3 sm:truncate">{row.about}</span>}</span>
              <span className="text-right"><Outcome row={row} /></span>
              <span className="text-caption text-fg-3 max-sm:col-span-2 sm:text-right sm:text-table">{fmtDateTime(row.created_at, { timeZone: 'Asia/Shanghai' })}</span>
            </Link>
            <Popover align="end" label={t('删掉这次结果')} className="w-56" trigger={<IconButton icon={Trash2} size="sm" label={t('删掉“{title}”', { title: row.title })} disabledReason={readOnlyReason} />}>
              {(close) => (
                <div className="flex flex-col gap-3">
                  <p className="text-table text-fg-2">{t('删掉后就找不回来了，可以再测一次。')}</p>
                  <div className="flex justify-end gap-2"><Button size="sm" variant="ghost" onClick={close}>{t('取消')}</Button><Button size="sm" onClick={() => { close(); void remove(row.id) }}>{t('删掉')}</Button></div>
                </div>
              )}
            </Popover>
          </li>
        ))}
      </ul>
    </Part>
  )
}
