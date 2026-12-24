import { Link } from 'react-router-dom'
import { EmptyState, Panel, buttonClass, cx, focusRing, numeric } from '@/components/ui'
import { useFeature } from '@/components/shell/useFeature'
import { reportDay, reportsOf } from '@/features/reports/library'
import { codeOf } from '@/lib/instrument'
import { GistLine, NO_DAY, reportHref } from './ReportTable'
import { useCachedReports } from './useReports'
import { t } from '@/lib/i18n'

export interface StockReportsProps {
  /** `EXCH:CODE`. */
  ticker: string
}

/** The latest few are enough here; the library has the rest. */
const SHOWN = 3

/**
 * The stock page's company reports. It never asks for them: the list is large, so it shows what this session has
 * read already, else a button that leads to the library. Nothing without the reports extension.
 */
export function StockReports({ ticker }: StockReportsProps) {
  const present = useFeature('research_reports') === 'present'
  const { items, complete } = useCachedReports()
  if (!present) return null
  const own = reportsOf(items ?? [], ticker)
  const all = `/reports?q=${encodeURIComponent(codeOf(ticker))}`
  if (own.length === 0) {
    return (
      <Panel title={t('公司研报')}>
        {complete
          ? <EmptyState inline title={t('没有这只股票的研报。')} />
          : <Link to={all} className={buttonClass({ size: 'sm' })}>{t('查看相关研报')}</Link>}
      </Panel>
    )
  }
  return (
    <Panel
      title={t('公司研报')}
      actions={(own.length > SHOWN || !complete) && <Link to={all} className={buttonClass({ size: 'sm', variant: 'ghost' })}>{complete ? t('全部 {count} 份', { count: own.length }) : t('查看全部')}</Link>}
    >
      <ul className="-my-2 divide-y divide-line">
        {own.slice(0, SHOWN).map((item) => (
          <li key={item.report_id} className="flex min-w-0 flex-col gap-x-4 gap-y-0.5 py-2 text-table sm:flex-row">
            <Link to={reportHref(item.report_id)} className={cx('w-fit shrink-0 rounded-sm font-medium text-fg underline-offset-4 hover:text-accent hover:underline', numeric, focusRing)}>
              {reportDay(item.title) ?? NO_DAY}
            </Link>
            <GistLine item={item} className="min-w-0" />
          </li>
        ))}
      </ul>
    </Panel>
  )
}
