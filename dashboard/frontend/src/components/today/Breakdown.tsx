// Under the holdings: 今日贡献, every holding's part of today's result, and 仓位, what the net assets are made of.
// Both list one line per listing and leave nothing out: what the parts do not explain has a line of its own.
import { useState } from 'react'
import { BarList, Panel, useMediaQuery, type BarListItem } from '@/components/ui'
import { UNAVAILABLE, fmtAmount, fmtRatio } from '@/lib/format'
import { barSize, largest, type DayParts, type Share } from '@/features/today/parts'
import { missingSummary } from '@/features/today/totals'
import { decMul, decSum } from '@/features/ledger/decimal'
import { stockHref } from '@/components/stock'
import type { TodayPayload } from '@/services/today'
import { t } from '@/lib/i18n'

/** Shown before the rest is asked for: about what fits next to each other without scrolling, and less on a phone. */
const useShown = () => (useMediaQuery('(max-width: 639px)') ? 6 : 10)

export function DayContribution({ day, data }: { day: DayParts; data: TodayPayload }) {
  const count = useShown()
  const [open, setOpen] = useState(false)
  const { shown, rest } = largest(day.parts.map((part) => ({ ...part, size: part.pnl })), day.parts.length > count + 1 ? count : day.parts.length)
  const listed = open ? day.parts : shown
  const missing = missingSummary(data.totals.unavailable, 'day_pnl')
  const items: BarListItem[] = listed.map((part) => ({
    key: part.key,
    label: part.name,
    display: fmtAmount(part.pnl, 'CNY', { signed: true }),
    size: barSize(part.pnl),
    sub: part.pnl === null ? part.reason ?? undefined : part.closed ? t('今日清仓') : undefined,
    href: stockHref(part.ticker),
  }))
  if (rest.length) {
    const pnl = decSum(rest.map((part) => part.pnl))
    items.push({
      key: 'rest', label: open ? t('收起') : t('其余 {count} 项', { count: rest.length }), display: open ? '' : fmtAmount(pnl, 'CNY', { signed: true }),
      size: open ? null : barSize(pnl), onClick: () => setOpen((value) => !value), expanded: open, divider: true,
    })
  }
  if (day.unattributed !== null) {
    items.push({
      key: 'unattributed', label: t('未归到持仓'), display: fmtAmount(day.unattributed, 'CNY', { signed: true }), size: barSize(day.unattributed),
      divider: true,
    })
  }
  return (
    <Panel title={t('今日贡献')} description={t('每项持仓今天的盈亏，折成人民币')}>
      <BarList
        caption={t('今日贡献')}
        mode="signed"
        items={items}
        total={{
          label: day.total === null && missing ? t('今日盈亏（{missing}）', { missing }) : t('今日盈亏'),
          display: day.total === null ? UNAVAILABLE : fmtAmount(day.total, 'CNY', { signed: true }),
        }}
      />
    </Panel>
  )
}

const share = (pct: string | null) => fmtRatio(pct === null ? null : decMul(pct, '0.01'))

export function Allocation({ shares, total }: { shares: Share[]; total: string | null }) {
  const count = useShown()
  const [open, setOpen] = useState(false)
  const parts = shares.filter((item) => item.kind !== 'debt')
  const debts = shares.filter((item) => item.kind === 'debt')
  const cut = parts.length > count + 1 ? count : parts.length
  const rest = parts.slice(cut)
  const item = (part: Share): BarListItem => ({
    key: part.key,
    label: part.name,
    display: share(part.pct),
    size: barSize(part.pct),
    sub: part.kind === 'position' ? undefined
      : part.owed ? part.owed.map(([currency, amount]) => fmtAmount(amount, currency).text).join(t('、'))
        : fmtAmount(part.amount, 'CNY').text,
    href: part.ticker ? stockHref(part.ticker) : undefined,
  })
  const items = (open ? parts : parts.slice(0, cut)).map(item)
  // The scale is the largest single part: several added up are grey and stop at the full width.
  const max = Math.max(0, ...items.map((entry) => entry.size ?? 0)) || undefined
  if (rest.length) {
    const pct = decSum(rest.map((part) => part.pct))
    items.push({
      key: 'rest', label: open ? t('收起') : t('其余 {count} 项', { count: rest.length }), display: open ? '' : share(pct), size: open ? null : barSize(pct),
      rest: true, onClick: () => setOpen((value) => !value), expanded: open, divider: true,
    })
  }
  return (
    <Panel title={t('仓位')} description={t('占总资产的比例，含现金和基金')}>
      <BarList
        caption={t('仓位')}
        mode="share"
        items={[...items, ...debts.map(item)]}
        max={max}
        total={{ label: t('总资产'), display: total === null ? UNAVAILABLE : fmtAmount(total, 'CNY') }}
      />
    </Panel>
  )
}
