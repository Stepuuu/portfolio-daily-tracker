// 今日提醒: today's fired alerts and the monitor's state, with the honest limits. Hidden when the backend
// has no alerts API (an older backend: 404), never filled with made-up content. Only an answered,
// current history may say that nothing fired: a pending request says so, a failed one is 不可用, and a
// failed refresh marks what is shown as possibly outdated (rules in features/today/alerts.ts). One line while
// nothing fired; how and when rules are checked is behind 口径, a monitor that is not working stays in sight.
import { useQuery } from '@tanstack/react-query'
import { AlertTriangle } from 'lucide-react'
import { Badge, Button, MethodNote, Panel, cx, numeric } from '@/components/ui'
import { ALERT_LIMITS, alertLine, alertsListState, monitorState, todaysEvents } from '@/features/today/alerts'
import { fetchAlertEvents, fetchAlertStatus } from '@/services/today'
import { getApiErrorMessage, httpStatus } from '@/services/api'
import { useShell } from '@/components/shell/shellStore'
import { useAppMode } from '@/components/shell/useAppMode'
import { QuietPanel } from './QuietPanel'
import { t } from '@/lib/i18n'
import { tx } from '@/lib/i18nRich'

export function useAlertsFeed() {
  const status = useQuery({ queryKey: ['alerts', 'status'], queryFn: fetchAlertStatus, refetchInterval: 30_000, retry: false })
  const events = useQuery({ queryKey: ['alerts', 'events'], queryFn: () => fetchAlertEvents(20), refetchInterval: 15_000, retry: false })
  // An older backend without the alerts API answers 404: no panel. Any other failure is shown.
  const absent = status.isError && httpStatus(status.error) === 404
  const list = (today: string | null) => alertsListState({
    status: status.data ?? { status: 'unavailable' },
    events: events.data?.items,
    failed: events.isError,
    error: events.isError ? getApiErrorMessage(events.error) : null,
    updatedAt: events.dataUpdatedAt,
    today,
  })
  return {
    status,
    events,
    available: !absent && (status.isSuccess || status.isError),
    /** The history has not answered yet: nothing may be said to have fired or not. */
    loading: !absent && events.isPending,
    /** The latest request for the history failed: what fired today may be missing. */
    failed: !absent && events.isError,
    list,
    /**
     * `quiet` (nothing held): the panel shows only when something fired today, or when it cannot tell
     * (history unavailable or outdated) while rules are enabled.
     */
    shown: (today: string | null, quiet: boolean) => {
      if (absent || !(status.isSuccess || status.isError)) return false
      if (!quiet) return true
      const state = list(today)
      return state.kind === 'list' || (Boolean(status.data?.rules_enabled) && (state.kind === 'unavailable' || state.stale))
    },
    firedToday: (today: string | null) => todaysEvents(events.data?.items, today).length,
  }
}

export type AlertsFeed = ReturnType<typeof useAlertsFeed>

export function TodayAlerts({ feed, today, quiet = false, className }: { feed: AlertsFeed; today: string | null; quiet?: boolean; className?: string }) {
  const { status } = feed
  const { readOnlyReason } = useAppMode()
  const openEntry = useShell((state) => state.openEntry)
  if (!feed.shown(today, quiet)) return null
  const state = feed.list(today)
  const monitor = status.data ? monitorState(status.data) : { text: t('提醒监控 状态不可用'), tone: 'warn' as const, title: undefined }
  const monitorTitle = monitor?.title ?? (status.isError ? getApiErrorMessage(status.error) : undefined)
  const aside = (
    <>
      {monitor && (monitor.tone === 'warn'
        ? <Badge tone="warn" title={monitorTitle}>{monitor.text}</Badge>
        : <span title={monitorTitle}>{monitor.text}</span>)}
      <MethodNote align="end">
        <p>{status.data?.notice || t('{ALERT_LIMITS}。', { ALERT_LIMITS })}</p>
      </MethodNote>
    </>
  )
  if (state.kind !== 'list' && !state.staleText && state.kind !== 'unavailable') {
    return <QuietPanel title={t('今日提醒')} busy={state.kind === 'loading'} aside={aside} className={className}>{state.text}</QuietPanel>
  }
  return (
    <Panel className={className} title={t('今日提醒')} actions={<div className="flex flex-wrap items-baseline gap-x-3 text-table text-fg-3">{aside}</div>}>
      {state.staleText && (
        <p className="mb-2 flex items-start gap-1.5 text-table text-warn">
          <AlertTriangle size={14} aria-hidden className="mt-[3px] shrink-0" />
          {state.staleText}
        </p>
      )}
      {state.kind === 'list' ? (
        <ul className="-my-2 divide-y divide-line text-body">
          {state.fired.map((event) => {
            const line = alertLine(event)
            return (
              <li key={event.id} className="flex items-center justify-between gap-3 py-2">
                <span className="min-w-0">
                  <span className={cx('mr-2 text-fg-3', numeric)}>{line.time}</span>
                  {line.text}
                  {line.source && <span className={cx('ml-1 text-table text-fg-3', numeric)}>{tx('（{source}）', { source: line.source })}</span>}
                </span>
                {line.sell && (
                  <Button
                    size="sm"
                    variant="ghost"
                    tipAlign="end"
                    disabledReason={readOnlyReason}
                    onClick={() => openEntry({ kind: 'sell', ticker: event.ticker, name: event.name ?? undefined, account: event.account ?? undefined })}
                  >
                    {t('记一笔卖出')}
                  </Button>
                )}
              </li>
            )
          })}
        </ul>
      ) : (
        <p className={cx('text-table', state.kind === 'unavailable' ? 'text-warn' : 'text-fg-3')}>{state.text}</p>
      )}
    </Panel>
  )
}
