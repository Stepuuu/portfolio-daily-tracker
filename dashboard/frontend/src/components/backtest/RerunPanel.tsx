// What a rerun of a saved run found: the same data? the same strategy? (相同 / 不同 / 无法核对), whether the
// figures came out identical, and the reasons in plain words with the service's own sentence under each.
import { Link } from 'react-router-dom'
import { Badge, Panel, cx, focusRing, numeric } from '@/components/ui'
import { backtestHref } from '@/features/backtest/model'
import { rerunFindings, triState } from '@/features/backtest/result'
import type { RunResult } from '@/features/backtest/types'
import { t } from '@/lib/i18n'

export function RerunPanel({ result }: { result: RunResult }) {
  const rerun = result.rerun
  if (!rerun) return null
  const data = triState(rerun.same_data)
  const strategy = triState(rerun.same_strategy)
  const changed = Object.keys(rerun.changed_metrics ?? {}).length
  const findings = rerunFindings(result)
  return (
    <Panel
      aria-label={t('重跑核对')}
      title={t('重跑核对')}
      actions={rerun.of && (
        <Link to={backtestHref({ run: rerun.of })} className={cx('rounded-sm text-table text-accent hover:underline', focusRing)}>
          {t('打开原来的记录')}
        </Link>
      )}
    >
     <div className="flex min-w-0 flex-col gap-3">
      <dl className="grid grid-cols-1 gap-3 sm:grid-cols-3">
        <div>
          <dt className="text-table text-fg-3">{t('行情数据和保存时')}</dt>
          <dd className="mt-1" data-check="same-data"><Badge tone={data.tone}>{data.text}</Badge></dd>
        </div>
        <div>
          <dt className="text-table text-fg-3">{t('策略和保存时')}</dt>
          <dd className="mt-1" data-check="same-strategy"><Badge tone={strategy.tone}>{strategy.text}</Badge></dd>
        </div>
        <div>
          <dt className="text-table text-fg-3">{t('结果数字')}</dt>
          <dd className={cx('mt-1', numeric)}>
            {rerun.metrics_identical ? <Badge>{t('和原记录完全相同')}</Badge> : <Badge tone="warn">{changed ? t('{count} 项和原记录不同', { count: changed }) : t('无法比较')}</Badge>}
          </dd>
        </div>
      </dl>
      {findings.length > 0 && (
        <ul className="flex flex-col gap-2">
          {findings.map((item) => (
            <li key={`${item.code}-${item.text}`} className="flex flex-col gap-0.5">
              <span className={cx('text-body font-medium', item.tone === 'warn' ? 'text-warn' : 'text-fg')}>{item.title}</span>
              <span className="text-table text-fg-2">{item.text}</span>
            </li>
          ))}
        </ul>
      )}
      {findings.length === 0 && rerun.same_data === true && rerun.same_strategy === true && (
        <p className="text-table text-fg-2">{t('数据、策略和设置都和保存时一样。')}</p>
      )}
     </div>
    </Panel>
  )
}
