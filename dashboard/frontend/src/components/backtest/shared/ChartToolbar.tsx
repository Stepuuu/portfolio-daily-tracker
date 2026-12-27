// The line of controls over the linked chart: how long, which prices, which scale, and measuring. On a phone only the periods stand
// there; the rest is behind one button.
import type { ReactNode } from 'react'
import { MoreHorizontal, Ruler } from 'lucide-react'
import { Button, Checkbox, IconButton, Popover, SegmentedControl, Select, cx } from '@/components/ui'
import { t, tc } from '@/lib/i18n'
import type { PeriodId, PriceView } from './chartData'

export interface ChartToolbarProps {
  periods: { id: PeriodId; label: string }[]
  /** The one in view; null after panning. */
  period: PeriodId | null
  onPeriod: (id: PeriodId) => void
  view: PriceView
  onView: (view: PriceView) => void
  log: boolean
  onLog: (log: boolean) => void
  measuring: boolean
  onMeasure: (measuring: boolean) => void
  /** Own indicators in more than one group: which is shown. */
  groups: { id: string; label: string }[]
  group: string | null
  onGroup: (id: string) => void
  phone: boolean
  /** Beside other things: the prices have their short names. */
  tight?: boolean
  /** More on the right: what the page adds. */
  children?: ReactNode
}

const PRICES: { value: PriceView; label: string }[] = [{ value: 'qfq', label: t('前复权') }, { value: 'traded', label: t('真实价格') }]
const SHORT_PRICES: typeof PRICES = [{ value: 'qfq', label: tc('short', '前复权') }, { value: 'traded', label: tc('short', '真实价格') }]

export function ChartToolbar({ periods, period, onPeriod, view, onView, log, onLog, measuring, onMeasure, groups, group, onGroup, phone, tight = false, children }: ChartToolbarProps) {
  const pick = (
    <SegmentedControl
      size="sm" ariaLabel={t('图上的区间')} value={(period ?? '') as PeriodId} onChange={onPeriod} options={periods.map(({ id, label }) => ({ value: id, label }))}
    />
  )
  const prices = <SegmentedControl<PriceView> size="sm" ariaLabel={t('价格画成')} value={view} onChange={onView} options={tight && !phone ? SHORT_PRICES : PRICES} />
  const own = groups.length > 1 && (
    <Select size="sm" aria-label={t('副图指标')} value={group ?? ''} onChange={(event) => onGroup(event.target.value)} options={groups.map(({ id, label }) => ({ value: id, label }))} className="w-28" />
  )
  if (phone) {
    return (
      <div className="flex h-10 items-center gap-2">
        {pick}
        <span className="flex-1" />
        {children}
        <Popover align="end" label={t('图的显示')} trigger={<IconButton icon={MoreHorizontal} label={t('图的显示')} size="sm" />}>
          <div className="flex flex-col items-start gap-3">
            {prices}
            <Checkbox label={t('对数坐标')} checked={log} onChange={(event) => onLog(event.target.checked)} />
            {own}
          </div>
        </Popover>
      </div>
    )
  }
  const toggle = (on: boolean) => cx(on && 'bg-surface-3 text-fg ring-1 ring-inset ring-line-input hover:bg-surface-3')
  return (
    <div role="toolbar" aria-label={t('图的工具')} className="flex h-8 min-w-0 items-center gap-2">
      {pick}
      {prices}
      <Button size="sm" variant="ghost" aria-pressed={log} title={t('同样的涨幅画成同样的高度')} onClick={() => onLog(!log)} className={toggle(log)}>{tc('chart', '对数')}</Button>
      <Button size="sm" variant="ghost" icon={Ruler} aria-pressed={measuring} title={t('在图上拖一段，看这段时间各涨跌多少（也可以按住 Shift 拖）')} onClick={() => onMeasure(!measuring)} className={toggle(measuring)}>{t('测量')}</Button>
      {own}
      <span className="flex-1" />
      {children}
    </div>
  )
}
