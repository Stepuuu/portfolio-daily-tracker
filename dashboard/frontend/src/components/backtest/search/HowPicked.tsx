// How the search chooses, and on what: the figure that counts as good, and the cut between the part that picks and the part that only checks.
// The bar shows the cut; once a search is done it holds the days of the two parts.
import { SegmentedControl, Select, cx, numeric } from '@/components/ui'
import { AIMS, SPLITS, type PartSpan, type SearchForm, type SweepMetric } from '@/features/backtest/search3'
import { t } from '@/lib/i18n'

export function SplitBar({ ratio, train, test }: { ratio: number; train?: PartSpan; test?: PartSpan }) {
  const days = (part?: PartSpan) => (part ? t('{from} 至 {to}', { from: part.start.slice(0, 7), to: part.end.slice(0, 7) }) : null)
  return (
    <div className={cx('flex min-w-0 flex-col gap-1 text-caption text-fg-3', numeric)} data-split="">
      <div aria-hidden className="flex gap-0.5"><span className="h-1.5 rounded-l-sm bg-line-input" style={{ width: `${ratio * 100}%` }} /><span className="h-1.5 flex-1 rounded-r-sm bg-accent" /></div>
      <div className="flex justify-between gap-3">
        <p className="flex min-w-0 flex-wrap gap-x-1"><span className="text-fg-2">{t('训练期')}</span> {days(train) ?? t('用来挑')}</p>
        <p className="flex min-w-0 flex-wrap justify-end gap-x-1"><span className="text-fg-2">{t('样本外')}</span> {days(test) ?? t('只检验')}</p>
      </div>
    </div>
  )
}

export function HowPicked({ form, onChange }: { form: SearchForm; onChange: (changes: Partial<SearchForm>) => void }) {
  return (
    <div role="group" aria-label={t('怎么挑')} className="flex min-w-0 flex-col gap-1">
      <div className="flex min-w-0 flex-wrap items-center gap-2 text-table">
        <label className="flex min-w-0 flex-1 basis-48 items-center gap-2"><span className="shrink-0 font-medium text-fg">{t('按什么挑')}</span>
          <Select size="sm" value={form.metric} onChange={(event) => onChange({ metric: event.target.value as SweepMetric })} options={AIMS.map(({ value, short }) => ({ value, label: short }))} />
        </label>
        <SegmentedControl<SearchForm['trainPercent']> size="sm" ariaLabel={t('训练期占多少')} value={form.trainPercent} onChange={(trainPercent) => onChange({ trainPercent })} options={SPLITS.map(({ value, label }) => ({ value, label }))} />
      </div>
      <div className="pt-1.5"><SplitBar ratio={SPLITS.find(({ value }) => value === form.trainPercent)!.ratio} /></div>
    </div>
  )
}
