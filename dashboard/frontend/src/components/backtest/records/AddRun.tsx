// One more run into a comparison, without leaving it: the latest records, or those a word finds.
import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Plus } from 'lucide-react'
import { Button, Input, Popover, Skeleton, cx, numeric } from '@/components/ui'
import { focusRingInset } from '@/components/ui/cx'
import { MOST, nameOf, namesOf, numbersOf, othersFor, spanOf } from '@/features/backtest/records'
import { fetchRecords, fetchRunPage, recordsKey, refusal, runPageKey, type HistoryQuery } from '@/services/backtest'
import { t } from '@/lib/i18n'
import { useDebounced } from '../hooks'
import { useSpace } from '../shared/space'
import { runTitle } from '../shared/useRun3'
import { Change } from './figures'

const LATEST: HistoryQuery = { sort: '-created', limit: 30 }

export function AddRun({ ids, onAdd }: { ids: string[]; onAdd: (id: string) => void }) {
  const full = ids.length >= MOST ? t('一次最多对比 {most} 次回测', { most: MOST }) : undefined
  return (
    <Popover align="end" label={t('再加一个')} className="w-[min(26rem,calc(100vw-16px))] p-2" trigger={<Button size="sm" icon={Plus} disabledReason={full} tipAlign="end">{t('再加一个')}</Button>}>
      {(close) => (full ? null : <Finder ids={ids} onAdd={(id) => { onAdd(id); close() }} />)}
    </Popover>
  )
}

/** The page of a comparison that has its first run only: which one it is set against, chosen here and not in another list. */
export function PickOther({ id, onAdd }: { id: string; onAdd: (id: string) => void }) {
  const { data } = useQuery({ queryKey: recordsKey(LATEST), queryFn: ({ signal }) => fetchRecords(LATEST, signal), staleTime: 15_000 })
  const own = data?.runs.find(({ run_id }) => run_id === id) ?? null
  // A run that is not kept (a strategy being written) or an older one: it tells its name itself.
  const { data: read } = useQuery({ queryKey: runPageKey(id), queryFn: ({ signal }) => fetchRunPage(id, signal), enabled: data !== undefined && !own, staleTime: Infinity, retry: false })
  const run = own ? null : read?.result ?? null
  const name = own ? [nameOf(own), numbersOf(own, 10)].filter(Boolean).join(' ') : run ? runTitle(run, run.facts.strategy?.name ?? null) : ''
  return (
    <section data-pick-other={id} className="flex min-w-0 flex-col gap-2">
      <h2 className="text-title font-medium text-fg">{name ? t('{name} 和哪一次比？', { name }) : t('和哪一次比？')}</h2>
      <Finder ids={[id]} stock={run?.facts.ticker} onAdd={onAdd} open />
    </section>
  )
}

function Finder({ ids, stock, onAdd, open = false }: { ids: string[]; stock?: string; onAdd: (id: string) => void; open?: boolean }) {
  const [text, setText] = useState('')
  const q = useDebounced(text.trim(), 200)
  const query: HistoryQuery = q ? { q, ...LATEST } : LATEST
  const { data, isError, error } = useQuery({ queryKey: recordsKey(query), queryFn: ({ signal }) => fetchRecords(query, signal), staleTime: 15_000, placeholderData: (old) => old })
  const rows = data ? othersFor(data.runs, ids, stock) : []
  const line = useSpace() !== 'phone' && open
  return (
    <div className={cx('flex min-w-0 flex-col', open ? 'gap-3' : 'gap-1')}>
      <Input size="sm" className={open ? 'max-w-md' : undefined} value={text} role="searchbox" aria-label={t('在记录里找')} placeholder={t('股票、方法、备注')} onChange={(event) => setText(event.target.value)} />
      {!data && !isError && <div className="p-2"><Skeleton lines={4} /></div>}
      {isError && <p role="alert" className="p-2 text-table text-warn">{refusal(error).message}</p>}
      {data && rows.length === 0 && <p className="p-2 text-table text-fg-3">{t('没有符合条件的记录。')}</p>}
      {rows.length > 0 && <ul className={cx(open ? '-mx-4 divide-y divide-line border-y border-line bg-surface md:-mx-6' : 'max-h-72 overflow-auto', numeric)}>
        {rows.map((row) => {
          const { stock, code, method } = namesOf(row)
          if (line) {
            return (
              <li key={row.run_id}>
                <button type="button" onClick={() => onAdd(row.run_id)} className={cx('flex h-9 w-full min-w-0 items-center gap-4 px-6 text-left text-table text-fg-2 hover:bg-surface-2', focusRingInset)}>
                  <span title={`${stock} ${code}`} className="w-44 shrink-0 truncate"><span
 className="font-medium text-fg">{stock}</span> <span className="text-fg-3">{code}</span></span>
                  <span title={`${method} ${numbersOf(row, 40)}`} className="min-w-0 flex-1 truncate"><span className="font-medium text-fg">{method}</span> {numbersOf(row, 40)}</span>
                  <span className="shrink-0 text-fg-3">{spanOf(row)?.text}</span>
                  <span className="w-28 shrink-0 text-right">{t('收益')} <Change value={row.total_return} quiet={row.era === 'legacy'} /></span>
                </button>
              </li>
            )
          }
          return (
            <li key={row.run_id}>
              <button type="button" onClick={() => onAdd(row.run_id)} className={cx('flex w-full min-w-0 items-center gap-3 text-left hover:bg-surface-2', open ? 'px-4 py-2' : 'rounded-md px-2 py-1', focusRingInset)}>
                <span className="min-w-0 flex-1">
                  <span title={`${stock} ${method} ${numbersOf(row, 40)}`} className="block truncate text-table text-fg"><span className="font-medium">{stock}</span> {method} {numbersOf(row, open ? 40 : 12)}</span>
                  <span className="block text-caption text-fg-3">{spanOf(row)?.text}</span>
                </span>
                <span className="shrink-0 text-table"><Change value={row.total_return} quiet={row.era === 'legacy'} /></span>
              </button>
            </li>
          )
        })}
      </ul>}
    </div>
  )
}
