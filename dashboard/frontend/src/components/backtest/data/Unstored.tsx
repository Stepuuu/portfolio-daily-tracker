// A stock without stored days: the button to download it, how far that is, or why it did not work. Nothing is downloaded by only looking.
import { Download } from 'lucide-react'
import { Button, cx, numeric } from '@/components/ui'
import { spaced } from '@/features/backtest/bars3'
import type { UpdateJob } from '@/features/backtest/contract'
import { t } from '@/lib/i18n'
import { ChartPlace } from '../shared/PageStates'
import { StatusIcon } from '../shared/TrustPanel'

export interface UnstoredProps {
  name: string
  /** What the running or last update says about this stock. */
  item: UpdateJob['items'][number] | null
  /** Asked for, not answered yet. */
  starting: boolean
  problem: string | null
  onDownload: () => void
  /** Something is there, but not what a chart needs: the service's sentence about it. */
  note?: string | null
  readOnlyReason?: string
}

export function Unstored({ name: plain, item, starting, problem, onDownload, note, readOnlyReason }: UnstoredProps) {
  const name = spaced(plain)
  if (starting || item?.status === 'running' || item?.status === 'waiting') {
    return (
      <ChartPlace>
        <p role="status" className="inline-flex items-center gap-2 text-body font-medium text-fg"><StatusIcon status="running" />{t('正在下载{name}的行情', { name })}</p>
        <p className={cx('mt-1 text-table text-fg-3', numeric)}>{item?.status === 'waiting' ? t('前面还有别的股票，排队中') : item?.message ?? t('第一次要十几秒，以后只补新的几天。')}</p>
      </ChartPlace>
    )
  }
  const wrong = problem ?? (item?.status === 'failed' ? item.message ?? t('没有下载成功。') : null)
  return (
    <ChartPlace>
      <Download size={20} aria-hidden className="mx-auto mb-2 text-fg-3" />
      <p className="text-body font-medium text-fg">{wrong ? t('{name}没有下载成功', { name }) : note ?? t('还没有存过{name}的行情', { name })}</p>
      <p role={wrong ? 'alert' : undefined} className={cx('mt-1 text-table text-fg-2', numeric)}>{wrong ?? t('下载日线、分红和拆股，要十几秒。')}</p>
      <Button variant="primary" className="mt-4" onClick={onDownload} disabledReason={readOnlyReason}>{wrong ? t('再试一次') : t('下载')}</Button>
    </ChartPlace>
  )
}
