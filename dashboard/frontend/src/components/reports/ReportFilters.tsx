import { useEffect, useState } from 'react'
import { Search } from 'lucide-react'
import { Checkbox, Input, SegmentedControl, Select } from '@/components/ui'
import type { Filters, Order, Period } from '@/features/reports/library'
import { t } from '@/lib/i18n'

const PERIODS: { value: Period; label: string }[] = [
  { value: '30', label: t('近30天') }, { value: '90', label: t('近90天') }, { value: 'all', label: t('全部') },
]
const ORDERS: { value: Order; label: string }[] = [{ value: 'time', label: t('按时间') }, { value: 'company', label: t('按公司') }]

/** The search field: what is typed shows at once, and searches a moment later. */
function SearchField({ value, onSearch }: { value: string; onSearch: (text: string) => void }) {
  const [text, setText] = useState(value)
  // The address changed by itself (清除筛选, back, a link with ?q=): the field follows.
  useEffect(() => setText((current) => (current.trim() === value ? current : value)), [value])
  useEffect(() => {
    if (text.trim() === value) return
    const timer = window.setTimeout(() => onSearch(text.trim()), 200)
    return () => window.clearTimeout(timer)
    // eslint-disable-next-line react-hooks/exhaustive-deps -- only typing starts the clock
  }, [text])
  return (
    <Input
      type="search"
      aria-label={t('搜索研报')}
      placeholder={t('公司、代码、行业或正文')}
      prefix={<Search size={14} aria-hidden />}
      value={text}
      onChange={(event) => setText(event.target.value)}
      className="w-full sm:w-64"
    />
  )
}

export interface ReportFiltersProps {
  filters: Filters
  onChange: (part: Partial<Filters>) => void
  industries: { name: string; count: number }[]
  /** Whether 只看持仓 is offered, and whether it can be used yet. */
  held: { offered: boolean; ready: boolean }
}

export function ReportFilters({ filters, onChange, industries, held }: ReportFiltersProps) {
  // An industry from the address stays choosable while its reports are still on their way.
  const known = industries.some((industry) => industry.name === filters.industry)
  return (
    <div role="search" aria-label={t('筛选研报')} className="flex flex-wrap items-center gap-x-4 gap-y-3">
      <SearchField value={filters.q} onSearch={(q) => onChange({ q })} />
      <Select aria-label={t('行业')} value={filters.industry} onChange={(event) => onChange({ industry: event.target.value })} className="w-full sm:w-48">
        <option value="">{t('全部行业')}</option>
        {filters.industry && !known && <option value={filters.industry}>{filters.industry}</option>}
        {industries.map(({ name, count }) => <option key={name} value={name}>{t('{name}（{count}）', { name, count })}</option>)}
      </Select>
      <SegmentedControl ariaLabel={t('报告日期')} options={PERIODS} value={filters.period} onChange={(period) => onChange({ period })} />
      {held.offered && (
        <Checkbox label={t('只看持仓')} checked={filters.held} disabled={!held.ready && !filters.held} onChange={(event) => onChange({ held: event.target.checked })} />
      )}
      <SegmentedControl ariaLabel={t('排列')} options={ORDERS} value={filters.order} onChange={(order) => onChange({ order })} className="sm:ml-auto" />
    </div>
  )
}
