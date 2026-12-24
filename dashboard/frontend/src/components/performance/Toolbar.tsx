import { X } from 'lucide-react'
import { Button, SegmentedControl, Select } from '@/components/ui'
import { BENCHES, RANGES, isMonth, monthText, type Bench, type View } from '@/features/performance/view'
import { t } from '@/lib/i18n'

const ALL = ''

/** The period, the account and the index. Everything below follows them. */
export function Toolbar({ view, accounts, onChange }: { view: View; accounts: string[]; onChange: (change: Partial<View>) => void }) {
  // An account from the address stays in the list even when the server does not know it.
  const names = view.account && !accounts.includes(view.account) ? [...accounts, view.account] : accounts
  return (
    <div role="group" aria-label={t('显示范围')} className="flex flex-wrap items-center gap-x-4 gap-y-3">
      <div className="flex min-w-0 flex-wrap items-center gap-2">
        <SegmentedControl ariaLabel={t('时间范围')} options={RANGES} value={view.range as typeof RANGES[number]['value']} onChange={(range) => onChange({ range })} />
        {isMonth(view.range) && (
          <Button size="md" icon={X} onClick={() => onChange({ range: 'ytd' })} aria-label={t('只看 {month}，回到今年', { month: monthText(view.range) })}>
            {monthText(view.range)}
          </Button>
        )}
      </div>
      <div className="flex min-w-0 flex-wrap items-center gap-x-4 gap-y-2 max-sm:w-full max-sm:flex-nowrap max-sm:gap-x-3">
        {(names.length > 1 || view.account) && (
          <Select
            aria-label={t('账户')}
            className="w-36 max-sm:w-auto max-sm:flex-1"
            value={view.account ?? ALL}
            options={[{ value: ALL, label: t('全部账户') }, ...names.map((name) => ({ value: name, label: name }))]}
            onChange={(event) => onChange({ account: event.target.value || null })}
          />
        )}
        <label className="flex min-w-0 items-center gap-2 text-table text-fg-3 max-sm:flex-1">
          <span className="shrink-0">{t('对比')}</span>
          <Select
            aria-label={t('对比的大盘')}
            className="w-32 max-sm:w-auto max-sm:flex-1"
            value={view.bench}
            options={BENCHES}
            onChange={(event) => onChange({ bench: event.target.value as Bench })}
          />
        </label>
      </div>
    </div>
  )
}
