import { useEffect, useMemo, useState } from 'react'
import { ChevronLeft, ChevronRight } from 'lucide-react'
import {
  Badge, Button, DataTable, DateInput, EmptyState, IconButton, LongValue, Panel, QueryState, Skeleton, Stat, cx, dayLabel, numeric,
  type Column, type PanelFold,
} from '@/components/ui'
import { EstimateLines } from '@/components/EstimateLines'
import { StockLink } from '@/components/stock'
import { UNAVAILABLE, fmtAmount, fmtClose, fmtDateTime, fmtNumber, fmtQty, fmtRate, fmtRatio, toneOf } from '@/lib/format'
import { t, tc } from '@/lib/i18n'
import { tx } from '@/lib/i18nRich'
import { pnlTextClass } from '@/lib/pnlColor'
import { fmtWan } from '@/lib/trackerFormat'
import { instrumentKind } from '@/features/today/rows'
import { stockName } from '@/lib/instrument'
import {
  dayHoldings, holdingEstimates, neighbours, noResultReason, recordDays, recordOf, tradingDay, type DayHolding, type SnapshotDay,
} from '@/features/performance/holdings'
import type { DayMark } from '@/features/performance/estimates'
import { amountText, flowText, hasDebt, ratioText } from '@/features/performance/series'
import type { ContributionPayload, PerformancePayload } from '@/services/performance'
import { DAY_ID, steady, useContribution, usePerformance, useRecordedDays, useSnapshotDay } from './hooks'

const quiet = (text: string, title?: string | null) => <span title={title ?? undefined} className="text-fg-3">{text}</span>
const signedText = (amount: string) => {
  const shown = fmtAmount(amount, 'CNY', { signed: true })
  return <span className={pnlTextClass(toneOf(shown.text))}><LongValue value={shown} /></span>
}

/** A date field that waits for a whole date inside the records: a half-typed year must not move the page. */
function DayPicker({ date, dates, onDate }: { date: string; dates: string[]; onDate: (date: string, step?: boolean) => void }) {
  const shown = tradingDay(date)
  const [typed, setTyped] = useState(shown)
  useEffect(() => setTyped(shown), [shown])
  const { earlier, later } = neighbours(dates, date)
  const [newest, oldest] = [dates[0], dates.length ? tradingDay(dates[dates.length - 1]) : undefined]
  return (
    <div role="group" aria-label={t('选择日期')} className="flex items-center gap-1">
      <IconButton
        icon={ChevronLeft} label={earlier ? t('前一个记录日 {day}', { day: tradingDay(earlier) }) : t('前一个记录日')} disabled={!earlier}
        onClick={() => onDate(earlier!, true)}
      />
      <DateInput
        aria-label={t('快照日期')}
        className="w-40"
        value={typed}
        min={oldest}
        max={newest}
        onChange={(event) => {
          const next = event.target.value
          setTyped(next)
          if (next && next !== shown && (!oldest || next >= oldest) && (!newest || next <= newest)) onDate(next)
        }}
        onBlur={() => setTyped(shown)}
      />
      <IconButton
        icon={ChevronRight} label={later ? t('后一个记录日 {day}', { day: tradingDay(later) }) : t('后一个记录日')} disabled={!later}
        onClick={() => onDate(later!, true)} tipAlign="end"
      />
    </div>
  )
}

/** The day's own figures: they come from the daily records, so they are there without a snapshot too. */
function DayFigures({ data, busy }: { data: PerformancePayload; busy: boolean }) {
  const point = data.points[data.points.length - 1]
  if (!point) return null
  const flow = flowText(point.flow)
  const { as_of: day, total, accounts } = data.exposure
  const exposure = day !== point.source_date ? null : data.account ? accounts.find((item) => item.account === data.account) : total
  const first = point.pnl === null && data.first_date === point.date
  return (
    <div aria-busy={busy || undefined} className={cx('flex flex-wrap gap-x-10 gap-y-3 px-4 pb-4 transition-opacity duration-[120ms]', busy && 'opacity-60')}>
      <Stat label={t('净资产')} value={fmtAmount(point.value, 'CNY')} />
      <Stat
        label={t('当日盈亏')} tone="auto" value={point.pnl === null ? null : fmtAmount(point.pnl, 'CNY', { signed: true })}
        sub={ratioText(point.return)} subTone="auto"
        unavailableReason={first ? t('第一条记录，没有前一天') : t('没有前一天的记录')}
      />
      {flow && <Stat label={t('资金进出')} value={flow} />}
      {point.sessions > 1 && <Stat label={t('含交易日')} value={t('{count} 天', { count: point.sessions })} note={t('前面有缺的记录')} />}
      {exposure && hasDebt(exposure.margin_debt) && (
        <Stat
          label={t('融资负债')} value={amountText(exposure.margin_debt)}
          sub={exposure.leverage === null ? undefined : <span className="text-warn">{tx('杠杆 {leverage} 倍', { leverage: fmtNumber(exposure.leverage) })}</span>}
        />
      )}
      {exposure && exposure.margin_debt === null && <Stat label={t('融资负债')} value={null} unavailableReason={exposure.reason ?? t('融资负债不确定')} />}
    </div>
  )
}

const weightText = (weight: number) => fmtRatio(weight).text
const share = (row: DayHolding) => (row.weight === null ? quiet('—') : <span className={numeric}>{weightText(row.weight)}</span>)
const priceText = (row: DayHolding) => fmtClose(row.price, row.currency, instrumentKind(row.ticker))

/** What a holding's result reads: the amount, why there is none, or that it is on its way. */
interface ResultState { reason: string | null; pending: boolean }

function DayPnl({ row, state }: { row: DayHolding; state: ResultState }) {
  if (state.pending) return quiet('…', t('正在计算'))
  return row.pnl === null ? quiet(UNAVAILABLE, state.reason ?? t('这一天没有算出这只股票的盈亏')) : signedText(row.pnl)
}

type Marks = Map<string, DayMark>
/** Only on a row whose price rests on something else than most others': what they share is said once over the table. */
const Differs = ({ mark }: { mark: DayMark | undefined }) => (mark ? <Badge tone="warn" title={mark.title}>{mark.label}</Badge> : null)

function columns(state: ResultState, marks: Marks): Column<DayHolding>[] {
  return [
    {
      key: 'name', header: t('标的'),
      render: (row) => (
        <StockLink
          ticker={row.ticker} name={stockName(row.name, row.ticker)}
          sub={(
            <span className="flex items-center gap-2">
              {row.ticker}
              {row.quantity === null && <Badge>{t('当天清仓')}</Badge>}
              <Differs mark={marks.get(row.key)} />
            </span>
          )}
        />
      ),
      sortValue: (row) => row.name,
    },
    { key: 'quantity', header: t('数量'), numeric: true, render: (row) => (row.quantity === null ? quiet('0') : fmtQty(row.quantity)) },
    { key: 'price', header: t('收盘价'), numeric: true, render: (row) => (row.price === null ? quiet('—') : <LongValue value={priceText(row)} />) },
    {
      key: 'value', header: t('市值'), label: tc('card', '市值'), numeric: true, sortValue: (row) => row.value,
      render: (row) => (row.value === null ? quiet('—') : <LongValue value={fmtAmount(row.value, 'CNY')} />),
    },
    {
      key: 'pnl', header: t('当日盈亏（含汇率变动）'), label: t('当日盈亏'), numeric: true,
      render: (row) => <DayPnl row={row} state={state} />,
      sortValue: (row) => (row.pnl === null ? null : Number(row.pnl)), // exact-ok: sorting
    },
    { key: 'weight', header: t('占持仓市值'), numeric: true, hideUnder: 620, render: share, sortValue: (row) => row.weight },
  ]
}

function HoldingCard({ row, state, marks }: { row: DayHolding; state: ResultState; marks: Marks }) {
  return (
    <div className="flex flex-col gap-0.5">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0 text-body font-medium"><StockLink ticker={row.ticker} name={row.name} className="whitespace-normal" /></div>
        <span className={cx('shrink-0 text-table', numeric)}><DayPnl row={row} state={state} /></span>
      </div>
      <p className={cx('flex flex-wrap items-center gap-x-2 text-caption text-fg-3', numeric)}>
        {row.quantity === null ? <Badge>{t('当天清仓')}</Badge> : (
          <>
            <span>{fmtQty(row.quantity)} × <LongValue value={priceText(row)} /></span>
            <span>{tx('市值 {value}', { value: fmtWan(row.value).text })}</span>
            {row.weight !== null && <span>{tx('占 {weight}', { weight: weightText(row.weight) })}</span>}
          </>
        )}
        <Differs mark={marks.get(row.key)} />
      </p>
    </div>
  )
}

/** Fund and cash of an account, each currency by itself; borrowed money is named, not folded into cash. */
function AccountFooter({ group }: { group: SnapshotDay['groups'][string] | undefined }) {
  if (!group) return null
  const balances = Object.entries(group.cash_balances ?? (group.cash === undefined ? {} : { CNY: group.cash })).filter(([, amount]) => amount !== 0)
  const text = (list: [string, number][]) => list.map(([currency, amount]) => fmtAmount(amount, currency).text.replace(/^-/, '')).join(t('、'))
  const cash = balances.filter(([, amount]) => amount > 0)
  const debt = balances.filter(([, amount]) => amount < 0)
  return (
    <span className={cx('flex flex-wrap gap-x-5 gap-y-1 text-fg-3', numeric)}>
      {group.fund ? <span>{tx('基金 {amount}', { amount: <span className="text-fg-2">{fmtAmount(group.fund, 'CNY').text}</span> })}</span> : null}
      <span>{tx('现金 {amount}', { amount: <span className="text-fg-2">{cash.length ? text(cash) : tc('cash', '无')}</span> })}</span>
      {debt.length > 0 && <span>{tx('融资负债 {amount}', { amount: <span className="text-warn">{text(debt)}</span> })}</span>}
    </span>
  )
}

/** Fund, other and the day's total, after the holdings: the parts that make the day add up. */
function DayTotal({ results }: { results: ContributionPayload }) {
  if (results.total === null) return null
  const part = (label: string, amount: string, strong = false) => (
    <span className={strong ? 'font-medium text-fg' : undefined}>{label} {signedText(amount)}</span>
  )
  return (
    <span className={cx('flex flex-wrap justify-end gap-x-6 gap-y-1', numeric)}>
      {part(t('基金'), results.fund.pnl)}
      {part(t('其他'), results.other.total)}
      {results.uncovered && part(t('分不到股票'), results.uncovered.amount)}
      {part(t('当日合计'), results.total, true)}
    </span>
  )
}


export interface DayProps {
  date: string
  account: string | null
  /** The first day of the period with a holdings snapshot, when known. */
  covered: string | null
  /** `step`: one day on, by a button that is pressed many times; it leaves no trail for the back button. */
  onDate: (date: string, step?: boolean) => void
  /** On a phone the panel opens and closes; closed, nothing is read for it. */
  fold?: PanelFold
}

/** One day: its result, and the holdings of that evening's snapshot with what each of them made that day. */
export function Day({ date: asked, account, covered, onDate, fold }: DayProps) {
  const recorded = useRecordedDays()
  const dates = useMemo(() => recordDays(recorded.data?.dates ?? []), [recorded.data])
  const date = recordOf(dates, asked)
  const query = { from: date, to: date, ...(account ? { account } : {}) }
  const place = neighbours(dates, date)
  const known = !dates.length || place.at !== null
  const wanted = known && (fold?.open ?? true)
  const day = usePerformance(query, wanted)
  const contribution = useContribution(query, wanted)
  const snapshot = useSnapshotDay(wanted ? date : null)
  const busy = snapshot.isPlaceholderData
  // The holdings and their results are two answers. While only one of them has arrived for a new day, the results wait.
  const results = contribution.isPlaceholderData === busy ? contribution.data : undefined
  const state: ResultState = {
    reason: contribution.isError ? t('没有读到') : noResultReason(results),
    pending: !results && !contribution.isError,
  }
  const rows = useMemo(() => (snapshot.data ? dayHoldings(snapshot.data, results, account) : []), [snapshot.data, results, account])
  const estimates = useMemo(() => (snapshot.data && !snapshot.data.synthetic ? holdingEstimates(snapshot.data, rows) : undefined), [snapshot.data, rows])

  const body = () => {
    const shot = snapshot.data!
    if (shot.synthetic) {
      return (
        <div className="border-t border-line px-4 py-3">
          <EmptyState
            inline title={t('这一天只有资产汇总，没有持仓明细。')}
            action={covered && covered > date && <Button size="sm" variant="ghost" onClick={() => onDate(covered, true)}>{tx('看最早有明细的 {day}', { day: covered })}</Button>}
          />
        </div>
      )
    }
    const fx = Object.entries(shot.fx_rates ?? {}).filter(([currency]) => currency !== 'CNY')
    const byAccount = new Map(results && state.reason === null ? results.by_account.map((item) => [item.account, item.pnl]) : [])
    return (
      <>
        <EstimateLines key={shot.date} label={t('这一天的估算')} estimates={estimates!} className="px-4 pb-3 text-table" />
        {state.reason && (
          <p className="px-4 pb-3 text-table text-fg-2">
            {tx('每只股票的当日盈亏不可用：{reason}。', { reason: state.reason })}
            {contribution.isError && <Button size="sm" variant="ghost" className="-my-1" onClick={() => void contribution.refetch()}>{t('重试')}</Button>}
          </p>
        )}
        <div className="border-t border-line">
          <DataTable
            caption={t('{date} 的持仓', { date: shot.date })}
            columns={columns(state, estimates!.marks)}
            rows={rows}
            rowKey={(row) => row.key}
            mobile="cards"
            card={(row) => <HoldingCard row={row} state={state} marks={estimates!.marks} />}
            empty={<EmptyState title={t('这一天没有股票持仓')} />}
            groupBy={{
              key: (row) => row.account,
              header: (name) => name,
              summary: (name) => ({
                value: shot.groups[name]?.positions_value === undefined ? undefined : fmtAmount(shot.groups[name].positions_value, 'CNY').text,
                pnl: byAccount.has(name) ? signedText(byAccount.get(name)!) : undefined,
              }),
              footer: (name) => <AccountFooter group={shot.groups[name]} />,
            }}
            footer={results && results.reason === null ? <DayTotal results={results} /> : undefined}
          />
        </div>
        <p className={cx('flex flex-wrap gap-x-5 gap-y-1 border-t border-line px-4 py-2 text-caption text-fg-3', numeric)}>
          <span>{tx('快照生成于 {time}', { time: fmtDateTime(shot.generated_at) })}</span>
          {fx.map(([currency, rate]) => <span key={currency}>{tx('{currency} 汇率 {rate}', { currency, rate: fmtRate(rate).text })}</span>)}
        </p>
      </>
    )
  }

  return (
    <div id={DAY_ID} role="group" aria-label={t('当日持仓')} tabIndex={-1} className="min-w-0 outline-none">
      <Panel
        title={t('当日持仓 · {day}', { day: dayLabel(tradingDay(date)) })}
        description={tradingDay(date) === date ? undefined : t('这一天的记录保存于 {day}', { day: dayLabel(date) })}
        actions={<DayPicker date={date} dates={dates} onDate={onDate} />}
        padding="none"
        fold={fold}
      >
        {!known ? (
          <div className="px-4 pb-4">
            <EmptyState
              inline title={t('{date} 没有记录：休市，或那天没有保存。', { date })}
              action={place.earlier && <Button size="sm" variant="ghost" onClick={() => onDate(place.earlier!, true)}>{tx('看 {day}', { day: place.earlier })}</Button>}
            />
          </div>
        ) : (
          <>
            {day.data ? <DayFigures data={day.data} busy={day.isPlaceholderData} />
              : !day.isError && <div className="px-4 pb-4"><Skeleton w="40%" h={36} /></div>}
            <div aria-busy={busy || undefined} className={cx('transition-opacity duration-[120ms]', busy && 'opacity-60')}>
              <QueryState query={steady(snapshot)} what={t('当天的快照')} skeleton={<div className="px-4 pb-4"><Skeleton lines={6} h={20} /></div>}>
                {body}
              </QueryState>
            </div>
          </>
        )}
      </Panel>
    </div>
  )
}
