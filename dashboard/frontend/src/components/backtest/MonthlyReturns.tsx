// The monthly returns as the service computed them (`monthly_returns`: each month-end net value against the month
// before, the first month against the capital), a row per year. A year's figure is the change of the net value
// over the days of that year in the run.
import { MethodNote, MonthlyHeatmap, Panel } from '@/components/ui'
import { heatmapYears } from '@/features/backtest/result'
import type { RunResult } from '@/features/backtest/types'
import { t } from '@/lib/i18n'

export function MonthlyReturns({ result }: { result: RunResult }) {
  const years = heatmapYears(result)
  return (
    <Panel
      aria-label={t('月度收益')}
      data-chart="monthly"
      title={t('月度收益')}
      actions={(
        <MethodNote align="end">
          <p>{t('每个月是月末净值比上月月末，第一个月比本金，已扣佣金、税费和滑点。')}</p>
          <p>{t('全年是当年最后一天的净值比上年最后一天；首尾两年只算回测区间里的部分。')}</p>
        </MethodNote>
      )}
    >
      {years.length
        ? <MonthlyHeatmap caption={t('月度收益')} rows={years} />
        : <p className="text-table text-fg-3">{t('不可用：这条结果里没有月度数据（较早保存的记录没有这一项）。')}</p>}
    </Panel>
  )
}
