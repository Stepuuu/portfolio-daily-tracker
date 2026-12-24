// 今日事项: what is due today: research notes and active trade plans whose review date has come. One line when
// nothing is due; when the notes or the plans cannot be read it says so instead (that is not "nothing due").
import { useQuery } from '@tanstack/react-query'
import { Link } from 'react-router-dom'
import { Panel, cx, focusRing, numeric, touchArea } from '@/components/ui'
import { fetchJournal, type JournalEntry } from '@/services/today'
import { getApiErrorMessage } from '@/services/api'
import { useActivePlans } from '@/features/plans/hooks'
import type { PlanItem } from '@/features/plans/types'
import { duePlans } from '@/features/plans/view'
import { isoDay } from '@/features/today/session'
import { QuietPanel } from './QuietPanel'
import { t } from '@/lib/i18n'
import { tx } from '@/lib/i18nRich'

/** Notes whose review date has come; none while today's date is not known (a non-date never compares). */
export function dueEntries(entries: JournalEntry[] | undefined, today: string | null): JournalEntry[] {
  const day = isoDay(today)
  if (!entries || !day) return []
  return entries.filter((entry) => isoDay(entry.review_on) && entry.review_on <= day).sort((a, b) => a.review_on.localeCompare(b.review_on))
}

export interface Agenda {
  due: JournalEntry[]
  /** The notes could not be read (no answer yet, or the latest request failed): why, else null. */
  unavailable: string | null
  /** Active trade plans whose review date has come (the shared Today query of active plans). */
  plans: PlanItem[]
  /** The plans could not be read: why, else null. */
  plansUnavailable: string | null
  /** One of the two has not answered yet, or today's date is not known: nothing may be said to be due or not. */
  loading: boolean
}

export function useAgenda(today: string | null): Agenda {
  const journal = useQuery({ queryKey: ['ledger-journal'], queryFn: fetchJournal, refetchInterval: 300_000, retry: false })
  const plans = useActivePlans()
  return {
    due: dueEntries(journal.data?.entries, today),
    // A failure is not "nothing due": the panel says the notes could not be read.
    unavailable: journal.isError ? getApiErrorMessage(journal.error) : null,
    plans: duePlans(plans.data?.items, isoDay(today)),
    plansUnavailable: plans.isError ? getApiErrorMessage(plans.error) : null,
    loading: journal.isPending || plans.isPending || isoDay(today) === null,
  }
}

export function TodayAgenda({ agenda, className }: { agenda: Agenda; className?: string }) {
  const { due, unavailable, plans, plansUnavailable } = agenda
  if (!due.length && !unavailable && !plans.length && !plansUnavailable) {
    return (
      <QuietPanel title={t('今日事项')} busy={agenda.loading} className={className}>
        {agenda.loading ? t('正在读取笔记和计划的复查日…') : t('没有到期要复查的笔记或计划。')}
      </QuietPanel>
    )
  }
  return (
    <Panel className={className} title={t('今日事项')}>
      {unavailable && (
        <p className="mb-2 text-table text-warn">
          {tx('{countPart}研究笔记的复查日暂时读不到（{unavailable}），今天是否有到期的复查，现在无法确认。', { countPart: due.length ? t('列表可能不是最新：') : '', unavailable })}
        </p>
      )}
      {plansUnavailable && (
        <p className="mb-2 text-table text-warn">
          {tx('{countPart}交易计划的复查日暂时读不到（{plansUnavailable}），今天是否有到期的计划，现在无法确认。', { countPart: plans.length ? t('列表可能不是最新：') : '', plansUnavailable })}
        </p>
      )}
      {plans.length > 0 && (
        <ul aria-label={t('到期的交易计划')} className={cx('-my-2 divide-y divide-line text-body', due.length > 0 && 'mb-2')}>
          {plans.map((plan) => (
            <li key={plan.id} className="flex items-center justify-between gap-3 py-2">
              <span className="min-w-0">
                {tx('复查到期：{ticker} 交易计划 #{id}', { ticker: plan.ticker, id: plan.id })}
                <span className={cx('ml-2 text-table text-fg-3', numeric)}>{plan.review_on}</span>
              </span>
              <Link to={`/plans?plan=${plan.id}`} className={cx('shrink-0 rounded-sm text-table text-accent underline-offset-4 hover:underline', touchArea, focusRing)}>{t('打开')}</Link>
            </li>
          ))}
        </ul>
      )}
      {due.length > 0 && (
        <ul aria-label={t('到期的研究笔记')} className="-my-2 divide-y divide-line text-body">
          {due.map((entry) => (
            <li key={entry.id} className="flex items-center justify-between gap-3 py-2">
              <span className="min-w-0">
                {tx('复查到期：{ticker} 研究笔记', { ticker: entry.ticker })}
                <span className={cx('ml-2 text-table text-fg-3', numeric)}>{entry.review_on}</span>
              </span>
              <Link to="/notes" className={cx('shrink-0 rounded-sm text-table text-accent underline-offset-4 hover:underline', touchArea, focusRing)}>{t('打开')}</Link>
            </li>
          ))}
        </ul>
      )}
    </Panel>
  )
}
