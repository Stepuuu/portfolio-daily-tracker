import { useMemo } from 'react'
import { ArrowUp } from 'lucide-react'
import { Button, MonthlyHeatmap, Panel, type HeatmapYear } from '@/components/ui'
import { t } from '@/lib/i18n'
import { tx } from '@/lib/i18nRich'
import { amountText } from '@/features/performance/series'
import { isMonth, monthKey, monthText } from '@/features/performance/view'
import type { PerformancePayload } from '@/services/performance'
import { CHART_ID, goTo } from './hooks'

/** Every month of the whole history, whatever the period. A click makes the month the period. */
export function Months({ data, range, onRange }: { data: PerformancePayload; range: string; onRange: (range: string) => void }) {
  const rows = useMemo<HeatmapYear[]>(() => [...data.years].sort((a, b) => b.year - a.year).map(({ year, return: total }) => ({
    year,
    total,
    months: data.months.filter((month) => month.year === year).map((month) => ({
      month: month.month, ratio: month.return, partial: month.partial, title: month.pnl === null ? undefined : amountText(month.pnl, true),
    })),
  })), [data])
  if (!rows.length) return null
  return (
    <Panel
      title={t('每月收益率')}
      description={t('全部记录，从 {date} 起 · 点一个月，上面就只看那个月', { date: data.first_date })}
      actions={isMonth(range) && (
        <>
          <span className="text-table text-fg-2">{tx('正在看 {month}', { month: monthText(range) })}</span>
          <Button size="sm" icon={ArrowUp} onClick={() => goTo(CHART_ID)}>{t('看走势')}</Button>
          <Button size="sm" variant="ghost" onClick={() => onRange('ytd')}>{t('回到今年')}</Button>
        </>
      )}
    >
      <MonthlyHeatmap caption={t('每月收益率')} rows={rows} onSelect={(year, month) => onRange(monthKey(year, month))} />
    </Panel>
  )
}
