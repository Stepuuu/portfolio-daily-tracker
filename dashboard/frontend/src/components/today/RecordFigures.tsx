// The quiet line under the hero: this month, this year and the current drawdown, with the last saved day they
// go up to. From the request for the whole history, so they stay when the curve shows another range.
import { Button, LongValue, MethodNote, Skeleton, cx, numeric } from '@/components/ui'
import { UNAVAILABLE, toneOf } from '@/lib/format'
import { pnlTextClass } from '@/lib/pnlColor'
import { daysBetween, type RecordLine } from '@/features/today/history'
import { t } from '@/lib/i18n'
import { tx } from '@/lib/i18nRich'

/** Over a weekend and a day off the last row is three days old; after that it is worth a word. */
const OLD = 3

/** The line while it is read: pieces about as long as the figures, so that it wraps where they will. */
export function RecordSkeleton() {
  return (
    <div aria-hidden className="flex flex-wrap items-center gap-x-6 gap-y-1">
      {[168, 168, 272].map((width, index) => <span key={index} className="flex h-5 items-center"><Skeleton w={width} /></span>)}
      <span className="flex h-6 items-center"><Skeleton w={150} /></span>
    </div>
  )
}

export function RecordFigures({ line, today, error, onRetry }: { line: RecordLine | null; today: string | null; error: string | null; onRetry: () => void }) {
  if (error) {
    return (
      <p className="flex flex-wrap items-center gap-x-3 text-table text-warn">
        <span className="min-w-0">{tx('收益记录暂时读不到：{error}', { error })}</span>
        <Button size="sm" variant="ghost" onClick={onRetry}>{t('重试')}</Button>
      </p>
    )
  }
  if (!line) return null
  const age = daysBetween(line.date, today)
  return (
    <div className="flex flex-wrap items-baseline gap-x-6 gap-y-1 text-table text-fg-2">
      <dl className="contents">
        {line.figures.map((figure) => (
          <div key={figure.label} className="flex min-w-0 flex-wrap items-baseline gap-x-2">
            <dt>{figure.label}</dt>
            <dd className={cx('flex min-w-0 flex-wrap items-baseline gap-x-2', numeric)}>
              {figure.value === null
                ? <span className="text-fg-3" title={figure.reason ?? undefined}>{UNAVAILABLE}</span>
                : <span className={cx('font-medium', pnlTextClass(toneOf(figure.value.text)))}><LongValue value={figure.value} /></span>}
              {figure.detail && <span className="text-fg-3">{figure.detail}</span>}
            </dd>
          </div>
        ))}
      </dl>
      <span className={cx('flex items-baseline gap-x-3', numeric)}>
        <span className={age !== null && age > OLD ? 'text-warn' : 'text-fg-3'}>{tx('记录到 {date}{agePart}', { date: line.date, agePart: age !== null && age > OLD ? t('，{age} 天前', { age }) : '' })}</span>
        <MethodNote>
          <p>{t('来自每个交易日收盘后保存的记录，到最后一条为止，不含盘中的变动，也不随图上选的时间范围变化。')}</p>
          <p>{t('收益率是时间加权的，去掉了入金出金的影响；金额是这段时间总资产的变化减去净投入。')}</p>
          <p>{t('当前回撤：最后一条记录比此前的最高点低多少。')}</p>
        </MethodNote>
      </span>
    </div>
  )
}
