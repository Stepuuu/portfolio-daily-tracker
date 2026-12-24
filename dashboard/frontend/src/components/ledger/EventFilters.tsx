// The filters over 流水: account, kind, text and days (a preset sets both ends). On a phone the search stays and
// the rest is behind 筛选, which counts what is set; the order is there too, elsewhere it is on the date column.
import { useEffect, useRef, useState } from 'react'
import { Search, SlidersHorizontal } from 'lucide-react'
import { Button, DateInput, Input, SegmentedControl, Select, cx, useMediaQuery } from '@/components/ui'
import { ALL, NO_FILTER, filterCount, rangeDays, rangeOf, type DateRange, type Order } from '@/features/ledger/filters'
import { kindLabel } from '@/features/ledger/kinds'
import type { LedgerFilter } from './useEventFilter'
import { t } from '@/lib/i18n'
import { tx } from '@/lib/i18nRich'

const RANGES: { value: DateRange; label: string }[] = [
  { value: 'week', label: t('本周') }, { value: 'month', label: t('本月') }, { value: 'year', label: t('今年') }, { value: 'all', label: t('全部') },
]
const ORDERS: { value: Order; label: string }[] = [{ value: 'desc', label: t('新的在前') }, { value: 'asc', label: t('旧的在前') }]

/** The text field answers at once; the address follows when the typing pauses. */
function useSearchText(query: string, commit: (query: string) => void): [string, (text: string) => void] {
  const [text, setText] = useState(query)
  const sent = useRef(query)
  // Changed elsewhere (清除筛选, back from another tab).
  useEffect(() => {
    if (query !== sent.current) {
      sent.current = query
      setText(query)
    }
  }, [query])
  useEffect(() => {
    if (text === sent.current) return
    const timer = window.setTimeout(() => {
      sent.current = text
      commit(text)
    }, 200)
    return () => window.clearTimeout(timer)
  }, [text, commit])
  return [text, setText]
}

export interface EventFiltersProps {
  filter: LedgerFilter
  onChange: (next: Partial<LedgerFilter>) => void
  accounts: string[]
  /** The kinds that occur. */
  kinds: string[]
  /** The backend's today (YYYY-MM-DD, Beijing time); null while unknown: the presets are off then. */
  today: string | null
}

export function EventFilters({ filter, onChange, accounts, kinds, today }: EventFiltersProps) {
  const phone = useMediaQuery('(max-width: 639px)')
  const [open, setOpen] = useState(false)
  const [text, setText] = useSearchText(filter.query, (query) => onChange({ query }))
  const range = rangeOf(filter, today)
  const count = filterCount(filter)
  // The search is in sight on a phone; the button counts what is not.
  const hidden = count - (filter.query.trim() ? 1 : 0)
  const kindOptions = filter.kind && !kinds.includes(filter.kind) ? [...kinds, filter.kind] : kinds
  const search = (
    <Input size="sm" aria-label={t('搜索流水')} placeholder={t('代码、名称、备注、来源')} prefix={<Search size={14} aria-hidden />}
      className={phone ? 'min-w-0 flex-1' : 'min-w-0 max-w-56 flex-[1_1_11.5rem]'} value={text} onChange={(event) => setText(event.target.value)} />
  )
  const clear = count > 0 && (
    <Button size="sm" variant="ghost" onClick={() => { setText(''); onChange(NO_FILTER) }}>{t('清除筛选')}</Button>
  )
  const rest = (
    <>
      <Select size="sm" aria-label={t('账户')} className="w-32 max-sm:flex-[1_1_40%]" value={filter.account} onChange={(event) => onChange({ account: event.target.value })}
        options={[{ value: ALL, label: t('全部账户') }, ...accounts.map((name) => ({ value: name, label: name }))]} />
      <Select size="sm" aria-label={t('类型')} className="w-28 max-sm:flex-[1_1_40%]" value={filter.kind} onChange={(event) => onChange({ kind: event.target.value })}
        options={[{ value: ALL, label: t('全部类型') }, ...kindOptions.map((kind) => ({ value: kind, label: kindLabel(kind) }))]} />
      {!phone && search}
      <SegmentedControl<DateRange | ''> size="sm" ariaLabel={t('日期范围')} value={range ?? ''}
        onChange={(next) => next && onChange(next === 'all' ? { from: '', to: '' } : rangeDays(next, today!))}
        options={RANGES.map((item) => ({ ...item, disabled: item.value !== 'all' && !today }))} />
      <div className="flex min-w-0 items-center gap-1.5 text-table text-fg-3 max-sm:w-full">
        <DateInput size="sm" aria-label={t('从')} className="w-[8.5rem] max-sm:flex-1" value={filter.from} max={filter.to || undefined} onChange={(event) => onChange({ from: event.target.value })} />
        {t('至')}
        <DateInput size="sm" aria-label={t('到')} className="w-[8.5rem] max-sm:flex-1" value={filter.to} min={filter.from || undefined} onChange={(event) => onChange({ to: event.target.value })} />
      </div>
      {phone && <SegmentedControl<Order> size="sm" ariaLabel={t('排序')} value={filter.order} onChange={(order) => onChange({ order })} options={ORDERS} />}
      {clear}
    </>
  )
  if (!phone) return <div role="group" aria-label={t('筛选')} className="flex flex-wrap items-center gap-2">{rest}</div>
  return (
    <div role="group" aria-label={t('筛选')} className="flex flex-col gap-2">
      <div className="flex items-center gap-2">
        {search}
        <Button size="sm" icon={SlidersHorizontal} aria-expanded={open} onClick={() => setOpen((value) => !value)} className={cx(hidden > 0 && 'text-accent')}>
          {tx('筛选{hiddenPart}', { hiddenPart: hidden > 0 ? ` ${hidden}` : '' })}
        </Button>
      </div>
      {open ? <div className="flex flex-wrap items-center gap-2">{rest}</div> : clear && <div>{clear}</div>}
    </div>
  )
}
