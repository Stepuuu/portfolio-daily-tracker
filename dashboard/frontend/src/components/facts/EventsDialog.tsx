// 全部公告 of one listing, in three lists: what the titles say is important, what is minor, and everything else. Nothing the picture leaves out
// is lost: it can be read here, newest first.
import { useState } from 'react'
import { useInfiniteQuery } from '@tanstack/react-query'
import { Button, Dialog, QueryState, Tabs } from '@/components/ui'
import type { Level, Timeline } from '@/features/facts/types'
import { sourceText } from '@/features/facts/words'
import { EVENTS_A_PAGE, factEventsKey, fetchFactEvents } from '@/services/facts'
import { t } from '@/lib/i18n'
import { NoticeRow } from './lines'

export function EventsDialog({ facts, name, level, onClose }: { facts: Timeline; name: string; level: Level | null; onClose: () => void }) {
  return (
    <Dialog open={level !== null} onClose={onClose} title={t('{name} · 全部公告', { name })} size="lg">
      {level !== null && <Announcements facts={facts} first={level} />}
    </Dialog>
  )
}

function Announcements({ facts, first }: { facts: Timeline; first: Level }) {
  const [level, setLevel] = useState<Level>(first)
  const { items, minor, other, cover } = facts.lanes.events
  const tabs = [{ id: '1', label: t('重要'), count: items.length }, { id: '2', label: t('次要'), count: minor }, { id: '0', label: t('其他'), count: other }]
  const query = useInfiniteQuery({
    queryKey: factEventsKey(facts.ticker, level),
    queryFn: ({ pageParam, signal }) => fetchFactEvents(facts.ticker, level, pageParam, signal),
    initialPageParam: null as string | null,
    getNextPageParam: (last) => (last.more && last.items.length ? last.items[last.items.length - 1].id : undefined),
    staleTime: 5 * 60_000, retry: false,
  })
  const pages = query.data?.pages ?? []
  const rows = pages.flatMap((page) => page.items)
  return (
    <div className="flex min-w-0 flex-col gap-3">
      <Tabs items={tabs} value={String(level)} onChange={(id) => setLevel(Number(id) as Level)} ariaLabel={t('公告的类别')} />{/* exact-ok: a level, no figure */}
      <QueryState query={query} what={t('公告')} isEmpty={query.isSuccess && !rows.length} empty={<p className="text-table text-fg-2">{t('这一类没有公告。')}</p>}>
        <ul className="divide-y divide-line">{rows.map((item) => <NoticeRow key={item.id} item={item} market={facts.market} />)}</ul>
        {query.hasNextPage && (
          <div><Button size="sm" loading={query.isFetchingNextPage} onClick={() => void query.fetchNextPage()}>{t('再看 {count} 条', { count: EVENTS_A_PAGE })}</Button></div>
        )}
      </QueryState>
      <p className="border-t border-line pt-3 text-caption text-fg-3">{sourceText(facts, pages[0]?.cover ?? cover)}</p>
    </div>
  )
}
