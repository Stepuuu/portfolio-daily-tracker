// The line under the page title: market states, how fresh the quotes are, and the close snapshot.
// "A股 盘中 10:32:05 · 东财 3 秒前 · 美股 已收盘 · 今日快照 15:40 自动生成"
import type { ReactElement } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Badge, DotLine, cx, numeric } from '@/components/ui'
import { fmtRelative, fmtTime } from '@/lib/format'
import { DISPLAY_ZONE, WEEKDAY_ONLY_QUALIFIER, marketStates, sourceLabel, type MarketState } from '@/features/today/session'
import { snapshotChip } from '@/features/today/snapshot'
import { fetchRoutinesStatus, type TodayPayload } from '@/services/today'
import { useNow } from '@/components/shell/useNow'
import { snapshotReceivedAt } from '@/components/shell/useTodayFeed'
import { atLeast, useLastHeight } from './useLastHeight'
import { t } from '@/lib/i18n'
import { tx } from '@/lib/i18nRich'

// As high as with a chip in it, and on a phone two lines, from the start: the page does not move when it arrives.
const lineClass = 'min-w-0 py-1 text-table min-h-[1.875rem] max-sm:min-h-[3.375rem]'

const isElement = (item: ReactElement | false | null | undefined): item is ReactElement => Boolean(item)

export function SessionBar({ data }: { data: TodayPayload | undefined }) {
  const now = useNow(1000)
  const routines = useQuery({ queryKey: ['routines-status'], queryFn: fetchRoutinesStatus, refetchInterval: 60_000, retry: false })
  const states = marketStates(data)
  const snapshot = snapshotChip(routines.data, now)
  // Three markets, or a phase that needs explaining, take more lines on a phone.
  const [box, last] = useLastHeight<HTMLParagraphElement>('session', data !== undefined && !routines.isPending)
  if (!data) return <p ref={box} style={atLeast(last)} className={cx(lineClass, 'text-fg-3')}>{t('正在读取行情…')}</p>
  // How old the snapshot on screen is: from when it arrived (else its own time).
  const receivedAt = snapshotReceivedAt(data)
  const [first, ...others] = states
  // A phase decided by weekday alone (no holiday table for the year) keeps its amber qualifier.
  const unsure = (state: MarketState) => state.uncertain && (
    <Badge tone="warn" title={state.reason ?? undefined} className="ml-1">
      {WEEKDAY_ONLY_QUALIFIER}
      <span className="sr-only">{tx('：{reason}', { reason: state.reason })}</span>
    </Badge>
  )
  const items = [
    first && (
      <span key="market" className="inline-flex flex-wrap items-center gap-x-1.5">
        <span aria-hidden className={cx('h-1.5 w-1.5 rounded-full', states.some((state) => state.moving) ? 'bg-accent' : 'bg-fg-3')} />
        {first.label} {first.phase}{unsure(first)} <span className={numeric}>{fmtTime(data.as_of, { timeZone: DISPLAY_ZONE })}</span>
      </span>
    ),
    <span key="source" title={t('数据时间 {as_of}（北京时间）', { as_of: fmtTime(data.as_of, { timeZone: DISPLAY_ZONE }) })}>
      {sourceLabel(data.source)} <span className={numeric}>{fmtRelative(receivedAt ?? data.as_of, now)}</span>
    </span>,
    ...others.map((state) => <span key={state.market} className="inline-flex items-center">{state.label} {state.phase}{unsure(state)}</span>),
    snapshot && (snapshot.tone === 'warn'
      ? <Badge key="snapshot" tone="warn" title={snapshot.title}>{snapshot.label}</Badge>
      : <span key="snapshot" title={snapshot.title}>{snapshot.label}</span>),
  ].filter(isElement)
  return (
    <p ref={box} style={atLeast(last)} className={cx(lineClass, 'text-fg-2')}>
      <DotLine className="items-center gap-y-1" items={items.map((item) => ({ key: String(item.key), node: item }))} />
    </p>
  )
}
