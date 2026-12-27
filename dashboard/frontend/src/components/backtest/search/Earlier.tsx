// The searches made before, which the service keeps: a list before the first one, a button of the bar from then on.
import { Link } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { History } from 'lucide-react'
import { IconButton, Popover, Skeleton, cx, numeric } from '@/components/ui'
import { focusRingInset } from '@/components/ui/cx'
import type { SweepItem } from '@/features/backtest/contract'
import { openedPath } from '@/features/backtest/search3'
import { fmtRelative } from '@/lib/format'
import { t } from '@/lib/i18n'
import { SWEEPS_KEY, fetchSweeps } from '@/services/backtest'
import { EDGE, SHEET } from '../shared/edge'
import { useSpace } from '../shared/space'

const useSweeps = () => useQuery({ queryKey: SWEEPS_KEY, queryFn: ({ signal }) => fetchSweeps(signal), staleTime: 30_000, retry: 1 })

/** `row`: each on one line, for the page; else two lines, for the menu and a phone. */
function List({ items, onOpen, row = false }: { items: SweepItem[]; onOpen?: () => void; row?: boolean }) {
  return (
    <ul className="divide-y divide-line" data-earlier="">
      {items.map(({ sweep_id: id, title, text, status, created_at, kept }) => {
        const said = [status === 'completed' ? text : t('还在找'), kept === false && status === 'completed' ? t('没有存下来') : null].filter(Boolean).join(' · ')
        return (
          <li key={id}>
            <Link to={openedPath(id)} onClick={onOpen} className={cx('flex min-w-0 items-baseline gap-3 text-table', row ? 'h-9 px-4 leading-9 hover:bg-surface-2' : 'px-3 py-2 hover:bg-surface-2 coarse:px-4 coarse:py-3', focusRingInset)}>
              {row ? <><span className="w-[24rem] shrink truncate font-medium text-fg" title={title}>{title}</span><span className="min-w-0 flex-1 truncate text-fg-2" title={said ?? undefined}>{said}</span></>
                : <span className="min-w-0 flex-1"><span className="block truncate text-fg" title={title}>{title}</span>{said && <span className="block truncate text-caption text-fg-2" title={said}>{said}</span>}</span>}
              <span className={cx('shrink-0 text-right text-caption text-fg-3', numeric)}>{fmtRelative(created_at)}</span>
            </Link>
          </li>
        )
      })}
    </ul>
  )
}

/** Those made last, on the page itself. Nothing when there are none, or while they cannot be read: the page is about a new one. */
export function EarlierSearches() {
  const items = useSweeps().data?.items ?? []
  const phone = useSpace() === 'phone'
  if (!items.length) return null
  return (
    <section aria-label={t('以前找过的')} className={cx(SHEET, 'flex flex-col gap-2')}>
      <h2 className="text-title text-fg">{t('以前找过的')}</h2>
      <div className={cx(EDGE, '[&_li]:!px-0')}><List items={items.slice(0, 8)} row={!phone} /></div>
    </section>
  )
}

export function EarlierMenu() {
  const { data, isPending } = useSweeps()
  return (
    <Popover align="end" label={t('以前找过的')} className="w-[min(26rem,calc(100vw-16px))] p-1" trigger={<IconButton icon={History} size="sm" label={t('以前找过的')} tipSide="bottom" tipAlign="end" />}>
      {(close) => (
        <div className="max-h-[min(28rem,60dvh)] overflow-y-auto">
          {isPending ? <Skeleton lines={3} className="p-2" /> : data?.items.length ? <List items={data.items} onOpen={() => close()} /> : <p className="p-2 text-table text-fg-3">{t('还没有找过。')}</p>}
          {data?.kept === false && <p className="p-2 text-caption text-fg-3">{t('演示模式不保存，程序重启后就没有了。')}</p>}
        </div>
      )}
    </Popover>
  )
}
