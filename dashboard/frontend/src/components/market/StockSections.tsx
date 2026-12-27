// The sections of the stock page under the chart: the position in each account, alerts, the last backtests, and
// everything on record about the stock (trades, dividends, splits, notes). A section with nothing in it is one line
// with the next step.
import { useMemo, useState, type ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { Badge, Button, DataTable, EmptyState, LongValue, Panel, QueryState, Skeleton, cx, focusRing, numeric, touchArea, type Column } from '@/components/ui'
import { UNAVAILABLE, fmtAmount, toneOf } from '@/lib/format'
import { pnlTextClass } from '@/lib/pnlColor'
import { heldTogether, positionView, recordsBesides, stockRecords, type RecordRow } from '@/features/market/stock'
import { commonReason, conditionText, distanceView, kindLabel, ruleState, sourceInfo } from '@/features/alerts/rules'
import { runPath } from '@/features/backtest/model'
import { namesOf, spanOf } from '@/features/backtest/records'
import { changeText } from '@/components/backtest/shared/chartWords'
import { eventCash } from '@/features/ledger/events'
import { useAppMode } from '@/components/shell/useAppMode'
import { useShell } from '@/components/shell/shellStore'
import { openEditAlert, openNewAlert } from '@/components/alerts/alertDialogStore'
import { fetchRecords, recordsKey } from '@/services/backtest'
import { LEDGER_JOURNAL_KEY } from '@/services/ledger'
import { fetchJournal } from '@/services/today'
import { QuoteMeta } from './QuoteMeta'
import { errorText } from './hooks'
import type { StockData } from './useStock'
import { t } from '@/lib/i18n'
import { tx } from '@/lib/i18nRich'

export const SECTION_LINK = cx('shrink-0 rounded-sm text-table text-accent underline-offset-4 hover:underline', touchArea, focusRing)

/** One titled group inside the page's side panel, as the plans package draws its own (交易计划). */
export function SideSection({ title, action, children }: { title: string; action?: ReactNode; children: ReactNode }) {
  return (
    <section aria-label={title} className="flex flex-col gap-2 px-4 py-3">
      <div className="flex items-center justify-between gap-3">
        <h3 className="text-table font-medium text-fg-2">{title}</h3>
        {action}
      </div>
      {children}
    </section>
  )
}

const tone = (text: string) => (text === UNAVAILABLE ? 'text-fg-3' : pnlTextClass(toneOf(text)))

function Cell({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="flex min-w-0 items-baseline justify-between gap-4 py-0.5">
      <dt className="shrink-0 text-fg-3">{label}</dt>
      <dd className="min-w-0 text-right">{children}</dd>
    </div>
  )
}

/** 持仓: every account's shares, average cost, value and result, with the quote each rests on. */
export function PositionPanel({ stock }: { stock: StockData }) {
  const { held, today, date, qualityReason, ownEvents } = stock
  const together = heldTogether(held)
  return (
    <Panel title={t('持仓')} padding="none">
      {held.length === 0 ? (
        <div className="px-4 pb-3">
          {today.isPending ? <Skeleton lines={2} /> : today.isError && !today.data ? (
            <p className="text-table text-warn">{tx('持仓暂时读不到：{errorText}', { errorText: errorText(today.error) })}</p>
          ) : (
            <p className="text-table text-fg-3">{ownEvents.some((event) => event.kind === 'sell') ? t('已经清仓，现在没有持有。') : t('现在没有持有。')}</p>
          )}
        </div>
      ) : (
        <ul className="divide-y divide-line border-t border-line">
          {held.map(({ account, row }) => {
            const view = positionView(row, today.data?.totals.quality, qualityReason)
            return (
              <li key={account} className="px-4 py-3">
                <p className="flex flex-wrap items-center justify-between gap-x-3 gap-y-1">
                  <span className="text-table font-medium text-fg">{account}</span>
                  {/* The holding's own quote: source, time, state, and 估算 when the row is estimated. */}
                  <QuoteMeta ticker={row.ticker} quote={row as Parameters<typeof QuoteMeta>[0]['quote']} today={date} showTicker={false} />
                </p>
                <dl className={cx('mt-1.5 text-table text-fg', numeric)}>
                  <Cell label={t('数量')}>{view.quantity}</Cell>
                  <Cell label={t('成本')}><LongValue value={view.cost} /></Cell>
                  <Cell label={t('市值')}><LongValue value={view.marketValue} /></Cell>
                  <Cell label={t('占比')}>
                    <span className="flex flex-wrap items-center justify-end gap-1">
                      <span className={row.weight_pct === null ? 'text-fg-3' : undefined}>{view.weight}</span>
                      {view.weightEstimated && <Badge tone="warn" title={view.weightTitle}>{t('估算')}</Badge>}
                    </span>
                  </Cell>
                  <Cell label={t('今日盈亏')}><span className={tone(view.dayPnl.text)}><LongValue value={view.dayPnl} /></span></Cell>
                  <Cell label={t('持仓盈亏')}>
                    <span className={cx('font-medium', tone(view.totalPnl.text))}><LongValue value={view.totalPnl} /></span>
                    <span className={cx('ml-2', tone(view.totalPct))}>{view.totalPct}</span>
                  </Cell>
                </dl>
              </li>
            )
          })}
          {together && (
            <li className={cx('flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1 px-4 py-2.5 text-table', numeric)}>
              <span className="text-fg-2">{tx('{count} 个账户合计 {quantity} 股', { count: held.length, quantity: together.quantity })}</span>
              <span className={cx('font-medium', tone(together.totalPnl.text))}><LongValue value={together.totalPnl} /></span>
            </li>
          )}
        </ul>
      )}
    </Panel>
  )
}

/** 提醒: this listing's rules, with how far each is and why one is not checked. */
export function AlertSection({ ticker, label, stock }: { ticker: string; label: string; stock: StockData }) {
  const { readOnlyReason: reason } = useAppMode()
  const { rules, ownRules, date } = stock
  const states = ownRules.map((rule) => ruleState(rule, false, date))
  // One reason for all of them (the demo, a closed session, a source that is down) stands once under the list.
  const common = commonReason(states)
  return (
    <SideSection title={t('提醒')} action={<Link to="/alerts" className={SECTION_LINK}>{t('全部提醒')}</Link>}>
      {rules.isError ? (
        <p className="text-table text-fg-3">{tx('提醒规则暂时无法读取：{errorText}', { errorText: errorText(rules.error) })}</p>
      ) : ownRules.length === 0 ? (
        rules.isPending ? <Skeleton lines={2} /> : (
          <p className="text-table text-fg-3">
            {t('还没有提醒。')}
            {!reason && <button type="button" onClick={() => openNewAlert({ ticker, name: label })} className={cx(SECTION_LINK, 'ml-1')}>{t('设一个到价提醒')}</button>}
          </p>
        )
      ) : (
        <ul className="flex flex-col divide-y divide-line">
          {ownRules.map((rule, index) => {
            const source = sourceInfo(rule.source)
            const distance = distanceView(rule)
            const state = states[index]
            return (
              <li key={rule.id} className="flex items-start justify-between gap-3 py-2 first:pt-0 last:pb-0">
                <span className="min-w-0">
                  <span className={cx('flex flex-wrap items-baseline gap-x-2 text-table', !rule.enabled && 'text-fg-3')}>
                    <span className="font-medium">{kindLabel(rule.kind)}</span>
                    <span className={numeric}>{conditionText(rule)}</span>
                    {distance.gap && <span className={cx('text-caption', distance.tone === 'warn' ? 'text-warn' : 'text-fg-3', numeric)}>{distance.gap}</span>}
                  </span>
                  <span className="mt-0.5 flex flex-wrap items-center gap-1">
                    <Badge>{source.label}</Badge>
                    {rule.account && <span className="text-caption text-fg-3">{rule.account}</span>}
                    {state.label !== t('启用') && <Badge tone={state.tone === 'warn' ? 'warn' : 'neutral'} title={state.detail ?? undefined}>{state.label}</Badge>}
                  </span>
                  {common === null && state.tone === 'warn' && state.detail && <span className="mt-0.5 block text-caption text-warn">{state.detail}</span>}
                </span>
                {!source.readOnly && (
                  <Button size="sm" variant="ghost" disabledReason={reason} tipAlign="end" className="-mr-2" onClick={() => openEditAlert(rule, label)}>{t('编辑')}</Button>
                )}
              </li>
            )
          })}
        </ul>
      )}
      {common !== null && <p className="text-caption text-warn">{common}</p>}
      {ownRules.some((rule) => sourceInfo(rule.source).readOnly) && <p className="text-caption text-fg-3">{t('来自交易计划的规则在计划中修改。')}</p>}
    </SideSection>
  )
}

/** 回测: the last three saved runs of this stock. */
export function BacktestSection({ ticker, href }: { ticker: string; href: string }) {
  const last = { ticker, limit: 3 }
  const query = useQuery({ queryKey: recordsKey(last), queryFn: ({ signal }) => fetchRecords(last, signal), staleTime: 60_000 })
  const rows = query.data?.runs ?? []
  return (
    <SideSection title={t('回测')} action={<Link to={href} className={SECTION_LINK}>{t('回测这只')}</Link>}>
      <QueryState
        query={query}
        what={t('回测记录')}
        skeleton={<Skeleton lines={2} />}
        isEmpty={rows.length === 0}
        empty={<p className="text-table text-fg-3">{query.data?.stats.kept === false ? t('演示模式不保存回测记录。') : t('还没有保存过这只的回测。')}</p>}
      >
        <ul className="flex flex-col divide-y divide-line">
          {rows.map((row) => {
            const [method, gain] = [namesOf(row).method, changeText(row.total_return)]
            return (
              <li key={row.run_id} className="py-2 first:pt-0 last:pb-0">
                <p className="flex items-baseline justify-between gap-3 text-table">
                  <Link to={runPath(row.run_id)} className={cx('min-w-0 truncate rounded-sm font-medium text-fg hover:text-accent hover:underline', focusRing)} title={[method, row.params_text].filter(Boolean).join(' · ')}>{method}</Link>
                  <span className={cx('shrink-0', numeric, tone(gain))}>{gain}</span>
                </p>
                <p className={cx('text-caption text-fg-3', numeric)}>{spanOf(row)?.full}</p>
              </li>
            )
          })}
        </ul>
      </QueryState>
    </SideSection>
  )
}

const FIRST = 12

/** What the ledger and the notes hold about this stock, newest first, but the trades the review above lists already. */
export function RecordPanel({ ticker, label, stock }: { ticker: string; label: string; stock: StockData }) {
  const { readOnlyReason: reason } = useAppMode()
  const openEntry = useShell((state) => state.openEntry)
  const { events, ownEvents, openings, reversed, review } = stock
  const notes = useQuery({ queryKey: LEDGER_JOURNAL_KEY, queryFn: fetchJournal, staleTime: 60_000 })
  const [all, setAll] = useState(false)
  const { rows, dropped } = useMemo(() => {
    const listed = new Set((review.data?.trades ?? []).flatMap((trade) => trade.event_id ?? []))
    return recordsBesides(stockRecords(ownEvents, openings, notes.data?.entries, ticker, (event) => eventCash(event)), listed)
  }, [ownEvents, openings, notes.data, ticker, review.data])
  const title = dropped > 0 && !rows.some((row) => row.kind === 'buy' || row.kind === 'sell') ? t('分红、拆股与笔记') : t('买卖与笔记')
  const about = [
    rows.length ? t('{count} 条', { count: rows.length }) : '', dropped > 0 ? t('买卖列在上面的「每笔买卖」') : '', reversed > 0 ? t('另有 {reversed} 条已冲销，不列出', { reversed }) : '',
  ].filter(Boolean).join(' · ')
  const columns: Column<RecordRow>[] = [
    { key: 'date', header: t('日期'), width: 108, render: (row) => <span className={numeric}>{row.date}</span> },
    { key: 'label', header: t('类型'), width: 92, render: (row) => row.label },
    {
      key: 'detail', header: t('明细'), wrap: true, render: (row) => (
        <div className="py-1.5">
          <span className={cx('text-fg [overflow-wrap:anywhere]', row.kind !== 'note' && numeric)}><LongValue value={row.detail} /></span>
          {row.more && <span className="mt-0.5 block text-caption text-fg-3">{row.more}</span>}
        </div>
      ),
    },
    { key: 'account', header: t('账户'), hideUnder: 560, render: (row) => <span className="text-fg-2">{row.account ?? ''}</span> },
    {
      key: 'amount', header: t('现金变动'), numeric: true,
      // Money in or out is neither a profit nor a price move: it has no colour.
      render: (row) => (row.amount === null || row.currency === null ? '' : <LongValue value={fmtAmount(row.amount, row.currency, { signed: true })} />),
    },
  ]
  const shown = all ? rows : rows.slice(0, FIRST)
  const unread = events.isError && !events.data ? errorText(events.error) : null
  const hidden = rows.length - shown.length
  return (
    <Panel
      padding="none"
      title={title}
      description={about ? <span className={numeric}>{about}</span> : undefined}
      actions={<Link to="/ledger" className={SECTION_LINK}>{t('全部流水')}</Link>}
    >
      {unread && <p className="px-4 pb-3 text-table text-warn">{tx('账本暂时读不到，下面只有笔记：{unread}', { unread })}</p>}
      {notes.isError && !notes.data && <p className="px-4 pb-3 text-table text-warn">{tx('笔记暂时读不到：{errorText}', { errorText: errorText(notes.error) })}</p>}
      {rows.length === 0 && !events.isPending ? (
        !unread && (
          <EmptyState
            inline className="px-4 pb-3" title={dropped > 0 ? t('没有分红、拆股或笔记。')
              : review.data?.trades.length ? t('账本里还没有这只的记录：上面的买卖来自账本开始以前的每日快照。') : t('账本里没有这只的买卖、分红或笔记。')}
            action={!reason && <button type="button" onClick={() => openEntry({ ticker, name: label })} className={SECTION_LINK}>{t('记一笔')}</button>}
          />
        )
      ) : (
        <div className="border-t border-line">
          <DataTable
            caption={title} columns={columns} rows={shown} rowKey={(row) => row.id} loading={events.isPending} mobile="cards"
            card={(row) => (
              <div className="flex flex-col gap-0.5">
                <p className="flex items-baseline justify-between gap-3">
                  <span className="text-body font-medium text-fg">{row.label}</span>
                  <span className={cx('text-body text-fg', numeric)}>{row.amount !== null && row.currency !== null && <LongValue value={fmtAmount(row.amount, row.currency, { signed: true })} />}</span>
                </p>
                <p className={cx('text-table text-fg-2 [overflow-wrap:anywhere]', row.kind !== 'note' && numeric)}><LongValue value={row.detail} /></p>
                <p className={cx('text-caption text-fg-3', numeric)}>{[row.date, row.account, row.more].filter(Boolean).join(' · ')}</p>
              </div>
            )}
            footer={hidden > 0 || all ? (
              <Button size="sm" variant="ghost" className="-ml-2" onClick={() => setAll((on) => !on)}>{all ? t('收起') : t('再显示 {hidden} 条', { hidden })}</Button>
            ) : undefined}
          />
        </div>
      )}
    </Panel>
  )
}
