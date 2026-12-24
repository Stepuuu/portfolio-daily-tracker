// The rules table of 提醒: 标的, 类型, 条件 (the stored threshold, digit for digit), 现价 / 距离, 来源, 状态
// (what the backend says: 暂停检查 in amber with its reason and since when, said once under the table when
// all rules share it, a duplicate disabled by the system with why), 今日触发 (counted over the whole day; 不可用 while unknown, never 0), and
// 编辑 · 停用 · 删除. A row and its name open the stock's page. Rules a trade plan owns are read-only here
// (changed in the plan), with a link to the plans page when it exists.
import type { ReactNode } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { Badge, Button, DataTable, cx, focusRing, numeric, touchArea, type Column } from '@/components/ui'
import { UNAVAILABLE } from '@/lib/format'
import { commonReason, conditionText, distanceView, kindLabel, ruleState, sourceInfo, type AlertRule } from '@/features/alerts/rules'
import { StockLink, stockHref } from '@/components/stock'
import { navPages } from '@/routes'
import { t, tc } from '@/lib/i18n'
import { tx } from '@/lib/i18nRich'

/** The plans page, when its package has landed (the link is shown only then). */
export const PLANS_PATH = navPages.some((page) => page.path === '/plans') ? '/plans' : null

/** The plans page opened on one plan's drawer (`/plans?plan=<id>`), when the page exists. */
export function planLink(planId: string | null): string | null {
  return PLANS_PATH && planId && /^\d{1,16}$/.test(planId) ? `${PLANS_PATH}?plan=${planId}` : PLANS_PATH
}

/** Today's fires per rule, once every fire of the day has been read. */
export type FiredCounts = { state: 'loading' } | { state: 'unavailable'; reason: string } | { state: 'ok'; counts: Map<number, number> }

export interface RulesTableProps {
  rules: AlertRule[]
  loading: boolean
  names: (ticker: string) => string | null
  firesToday: FiredCounts
  /** The page's Beijing date (from the backend's clock), for "自 10:05 起". */
  today: string | null
  /** Rules the monitor could not evaluate in its last cycle. */
  errored: Set<number>
  readOnly?: string
  busy: Set<number>
  onEdit: (rule: AlertRule) => void
  onToggle: (rule: AlertRule) => void
  onDelete: (rule: AlertRule) => void
}

export function RulesTable({ rules, loading, names, firesToday, today, errored, readOnly, busy, onEdit, onToggle, onDelete }: RulesTableProps) {
  const navigate = useNavigate()
  const shared = commonReason(rules.filter((rule) => rule.enabled).map((rule) => ruleState(rule, errored.has(rule.id), today)))
  const subject = (rule: AlertRule) => {
    const name = names(rule.ticker)
    return (
      <StockLink ticker={rule.ticker} name={name} sub={<span className={numeric}>{[rule.ticker, rule.account].filter(Boolean).join(' · ')}</span>} />
    )
  }
  const distance = (rule: AlertRule) => {
    const view = distanceView(rule)
    return (
      <span title={view.title} className="inline-flex items-baseline justify-end gap-2">
        <span className={view.now === null ? 'text-fg-3' : 'text-fg'}>{view.now ?? t('不可用')}</span>
        {view.gap && <span className={view.tone === 'warn' ? 'text-warn' : 'text-fg-3'}>{view.gap}</span>}
      </span>
    )
  }
  const stateParts = (rule: AlertRule): { label: ReactNode; reason: ReactNode } => {
    const view = ruleState(rule, errored.has(rule.id), today)
    // 休市，不检查 says it all; its reason stays in the tip, as does one that stands under the table.
    const own = view.detail && view.tone !== 'plain' && !view.label.startsWith(t('休市')) && !(shared && view.tone === 'warn')
    return {
      label: view.tone === 'plain'
        ? <span className="text-fg-2">{view.label}</span>
        : <Badge tone={view.tone === 'warn' ? 'warn' : 'neutral'} title={view.detail ?? undefined}>{view.label}</Badge>,
      reason: own ? <span className={cx('text-caption', view.tone === 'warn' ? 'text-warn' : 'text-fg-3')}>{view.detail}</span> : null,
    }
  }
  const state = (rule: AlertRule) => {
    const { label, reason } = stateParts(rule)
    return <span className="inline-flex max-w-[18rem] flex-col items-start gap-0.5 whitespace-normal py-1">{label}{reason}</span>
  }
  const fired = (rule: AlertRule): { text: string; count: number | null; title?: string } => {
    if (firesToday.state === 'loading') return { text: '…', count: null, title: t('正在读取今天的触发记录') }
    if (firesToday.state === 'unavailable') return { text: UNAVAILABLE, count: null, title: firesToday.reason }
    const count = firesToday.counts.get(rule.id) ?? 0
    return { text: String(count), count }
  }
  const actions = (rule: AlertRule) => {
    const source = sourceInfo(rule.source)
    if (source.readOnly) {
      const link = planLink(source.planId)
      return link ? (
        <Link to={link} className={cx('rounded-sm px-2 text-table text-accent hover:underline', touchArea, focusRing)}>{t('查看计划')}</Link>
      ) : (
        <span className="px-2 text-table text-fg-3">{t('由计划管理')}</span>
      )
    }
    const pending = busy.has(rule.id)
    return (
      <>
        <Button size="sm" variant="ghost" disabledReason={readOnly} onClick={() => onEdit(rule)}>{t('编辑')}</Button>
        <Button size="sm" variant="ghost" disabledReason={readOnly} loading={pending} onClick={() => onToggle(rule)}>{rule.enabled ? t('停用') : tc('action', '启用')}</Button>
        <Button size="sm" variant="ghost" disabledReason={readOnly} tipAlign="end" disabled={pending} onClick={() => onDelete(rule)}>{t('删除')}</Button>
      </>
    )
  }

  const columns: Column<AlertRule>[] = [
    { key: 'subject', header: t('标的'), render: subject, sortValue: (rule) => names(rule.ticker) ?? rule.ticker },
    { key: 'kind', header: t('类型'), render: (rule) => kindLabel(rule.kind), sortValue: (rule) => rule.kind },
    { key: 'condition', header: t('条件'), numeric: true, render: (rule) => conditionText(rule) },
    { key: 'distance', header: t('现价 / 距离'), numeric: true, render: distance },
    { key: 'source', header: t('来源'), hideUnder: 930, render: (rule) => sourceInfo(rule.source).label },
    { key: 'state', header: t('状态'), hideBelow: 'md', wrap: true, render: state },
    {
      key: 'fired', header: t('今日触发'), numeric: true, hideUnder: 850,
      render: (rule) => {
        const view = fired(rule)
        return <span className={view.count ? 'text-warn' : 'text-fg-3'} title={view.title}>{view.text}</span>
      },
      sortValue: (rule) => fired(rule).count ?? -1,
    },
  ]

  const card = (rule: AlertRule) => {
    const view = distanceView(rule)
    const count = fired(rule)
    const { label, reason } = stateParts(rule)
    return (
      <div className="flex flex-col gap-1">
        <div className="flex items-start justify-between gap-3">
          <div className="min-w-0">
            <StockLink ticker={rule.ticker} name={names(rule.ticker)} className="text-body" />
            <div className={cx('text-table text-fg-2', numeric)}>{kindLabel(rule.kind)} {conditionText(rule)}</div>
          </div>
          <div className={cx('shrink-0 text-right text-table', numeric)} title={view.title}>
            <div className={view.now === null ? 'text-fg-3' : 'text-fg'}>{view.now ?? t('不可用')}</div>
            {view.gap && <div className={view.tone === 'warn' ? 'text-warn' : 'text-fg-3'}>{view.gap}</div>}
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-1.5 text-caption text-fg-3">
          <Badge>{sourceInfo(rule.source).label}</Badge>
          {label}
          {(count.count ?? 0) > 0 && <Badge tone="warn">{tx('今日触发 {count}', { count: count.count })}</Badge>}
          {count.count === null && <Badge title={count.title}>{tx('今日触发 {text}', { text: count.text })}</Badge>}
        </div>
        {reason}
      </div>
    )
  }

  return (
    <DataTable
      caption={t('提醒规则')}
      columns={columns}
      rows={rules}
      rowKey={(rule) => String(rule.id)}
      loading={loading}
      mobile="cards"
      card={card}
      rowActions={actions}
      onRowClick={(rule) => navigate(stockHref(rule.ticker))}
      rowClassName={(rule) => (rule.enabled ? undefined : 'text-fg-3')}
      footer={shared ? <span className="text-warn">{tx('暂停检查的原因：{shared}', { shared })}</span> : undefined}
    />
  )
}
