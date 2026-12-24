// The first screen: the figures, the net assets over time, and what moved and needs action, on one surface with
// a quiet line underneath. Three columns when the page is wide enough; in a narrower space the figures come
// first, then what moved, then the curve. Without saved days there is no chart and no empty box for one, nor space
// held for one while they are read.
import { cx } from '@/components/ui'
import type { DayParts } from '@/features/today/parts'
import { marketStates } from '@/features/today/session'
import type { TodayPayload } from '@/services/today'
import { Attention } from './Attention'
import { HistoryCurve, type HistoryState } from './HistoryCurve'
import { Movers } from './Movers'
import { RecordFigures, RecordSkeleton } from './RecordFigures'
import type { Agenda } from './TodayAgenda'
import type { AlertsFeed } from './TodayAlerts'
import { TotalsBar, TotalsSkeleton } from './TotalsBar'
import { exactly, useLastHeight } from './useLastHeight'
import { t } from '@/lib/i18n'

export interface HeroProps {
  data: TodayPayload | undefined
  today: string | null
  day: DayParts
  agenda: Agenda
  alerts: AlertsFeed
  history: HistoryState
}

export function Hero({ data, today, day, agenda, alerts, history }: HeroProps) {
  const waiting = history.state === 'loading' && history.expected
  const curve = history.state === 'ready' || waiting
  // The columns depend on the curve: on the very first visit the second one waits for the word on it, or for the figures.
  const undecided = history.state === 'loading' && history.first && !data
  const [totals, totalsHeight] = useLastHeight('totals', data !== undefined)
  const [record, recordHeight] = useLastHeight('record', history.line !== null)
  const moving = marketStates(data).some((state) => state.moving)
  return (
    <section aria-label={t('总览')} className="min-w-0 rounded-lg border border-line bg-surface [container-type:inline-size]">
      <div
        className={cx(
          'grid gap-x-6 gap-y-5 p-4 cq-md:grid-cols-2',
          curve ? 'cq-xl:grid-cols-[minmax(0,1fr)_minmax(0,1.15fr)_minmax(0,1.05fr)] cq-2xl:gap-x-8' : 'cq-xl:grid-cols-[minmax(0,1fr)_minmax(0,1.4fr)]',
        )}
      >
        <div className="min-w-0">
          <div ref={totals} style={exactly(totalsHeight)}>{data ? <TotalsBar data={data} /> : <TotalsSkeleton />}</div>
        </div>
        <div className={cx('flex min-w-0 flex-col gap-4 max-md:border-t max-md:border-line max-md:pt-4', curve && 'cq-xl:order-last', undecided && 'invisible')}>
          <Movers day={day} loading={!data} />
          <Attention data={data} today={today} agenda={agenda} alerts={alerts} />
        </div>
        {curve && (
          <HistoryCurve
            now={data?.totals.total_cny ?? null}
            moving={moving}
            loading={history.state === 'loading'}
            className="cq-md:col-span-2 cq-xl:col-span-1"
          />
        )}
      </div>
      {(waiting || history.line || history.error) && (
        <div ref={record} style={waiting ? exactly(recordHeight) : undefined} className="border-t border-line px-4 py-2.5">
          {waiting
            ? <RecordSkeleton />
            : <RecordFigures line={history.line} today={today} error={history.error} onRetry={history.retry} />}
        </div>
      )}
    </section>
  )
}
