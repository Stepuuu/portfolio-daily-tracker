// A run of several stocks that is on its way, was stopped or failed: how far it is, or why there is nothing and what would settle it.
import { Loader2 } from 'lucide-react'
import { Button, InlineAlert, cx, numeric } from '@/components/ui'
import type { PortfolioBody, PortfolioSnapshot } from '@/features/backtest/portfolio/contract'
import { goingText } from '@/features/backtest/portfolio/words'
import { t } from '@/lib/i18n'
import { ChartPlace } from '../shared/PageStates'
import { Remedies } from './Remedies'

export function Going({ snapshot, onStop, stopping }: { snapshot: PortfolioSnapshot; onStop: () => void; stopping: boolean }) {
  const { progress } = snapshot
  return (
    <ChartPlace className="relative overflow-hidden">
      <span aria-hidden className="absolute inset-x-0 top-0 h-0.5 overflow-hidden">
        <span className="block h-full bg-accent transition-[width] duration-300 motion-reduce:transition-none" style={{ width: `${progress?.total ? (progress.done / progress.total) * 100 : 0}%` }} />
      </span>
      <p role="status" data-going="" className={cx('inline-flex items-center gap-2 text-body text-fg', numeric)}>
        <Loader2 size={16} aria-hidden className="shrink-0 animate-spin text-accent motion-reduce:animate-none" />{goingText(snapshot)}
      </p>
      <p className="mt-2 text-table text-fg-3">{t('没用过的股票要先下载行情，一只大约 5 到 20 秒。可以离开这一页，回来时还在。')}</p>
      <Button size="sm" className="mt-4" loading={stopping} onClick={onStop}>{t('取消')}</Button>
    </ChartPlace>
  )
}

const TITLES: Record<NonNullable<PortfolioSnapshot['error']>['code'], string> = {
  data: t('行情有问题，没有跑完'), lot: t('本金不够买一手'), settings: t('设定有问题'), rates: t('缺少汇率，没有跑完'), internal: t('程序出错，没有跑完'),
}

export function Failed({ snapshot, name, busy, onAgain, onFix, onDrop }: {
  snapshot: PortfolioSnapshot; name: (ticker: string) => string; busy: boolean
  onAgain: () => void; onFix: (set: Partial<PortfolioBody>) => void; onDrop: (tickers: string[]) => void
}) {
  const { error, status } = snapshot
  if (status === 'cancelled') return <InlineAlert title={t('已经停止，没有结果。')} action={<Button size="sm" loading={busy} onClick={onAgain}>{t('再测一次')}</Button>} />
  const code = error?.code ?? 'internal'
  return (
    <div role="alert" data-failed={code} className="flex min-w-0 flex-col gap-3 rounded-lg border border-warn/50 bg-surface p-4">
      <p className="text-title font-medium text-fg">{TITLES[code]}</p>
      <p className="text-body text-fg-2">{error?.message ?? t('服务没有给出原因')}</p>
      <div className="flex flex-wrap items-center gap-2">
        <Button size="sm" variant="primary" loading={busy} onClick={onAgain}>{t('再试一次')}</Button>
        {error && <Remedies plain tickers={error.tickers} fix={error.fix} name={name} busy={busy} onFix={onFix} onDrop={onDrop} />}
      </div>
    </div>
  )
}
