import { useEffect, useMemo, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Link } from 'react-router-dom'
import { ChartFrame, InlineAlert, MethodNote, Panel, QueryState, Skeleton, Stat, TimeSeries, buttonClass, type LineTone, type StatProps } from '@/components/ui'
import { holdingLink, watchLink } from '@/features/backtest/model'
import { decSign } from '@/features/ledger/decimal'
import { instrumentKind } from '@/features/today/rows'
import { DISPLAY_ZONE } from '@/features/today/session'
import {
  CURRENCY_NAME, comparesSales, everHeld, reviewLines, reviewSentence, sentenceText, stillHeld, tradeMarks, type ReviewLine,
} from '@/features/trades/model'
import { axisAmount, fmtAmount, fmtClose, fmtDateTime } from '@/lib/format'
import { fetchTradeReview, tradeReviewKey, type TradeReviewPayload } from '@/services/trades'
import { Sentence } from './Sentence'
import { TradeTable } from './TradeTable'
import { t } from '@/lib/i18n'
import { tx } from '@/lib/i18nRich'

export interface StockTradesProps {
  /** `EXCH:CODE`. */
  ticker: string
  /** One account; all of them together when left out. */
  account?: string
}

/** The answer waits for daily bars, which can take a while the first time. */
const SLOW_AFTER = 8_000

/** The stock page's review of the owner's own trades. Shows nothing for a stock that was never held. */
export function StockTrades({ ticker, account }: StockTradesProps) {
  const query = useQuery({
    queryKey: tradeReviewKey(ticker, account), queryFn: ({ signal }) => fetchTradeReview(ticker, account, signal), staleTime: 5 * 60_000, retry: false,
  })
  const data = query.data
  const waiting = query.isPending && query.fetchStatus === 'fetching'
  // Most stocks were never held, which is known at once: no frame comes and goes for them.
  const [shown, setShown] = useState<'none' | 'reading' | 'slow'>('none')
  useEffect(() => {
    setShown('none')
    if (!waiting) return
    const timers = [window.setTimeout(() => setShown('reading'), 400), window.setTimeout(() => setShown('slow'), SLOW_AFTER)]
    return () => timers.forEach((timer) => window.clearTimeout(timer))
  }, [waiting, ticker, account])

  if (data && !everHeld(data)) return null
  if (waiting && shown === 'none') return null
  return (
    <Panel
      padding="none"
      title={t('我的买卖复盘')}
      description={data?.from && [
        t('自 {from} 起{start_reasonPart}', { from: data.from, start_reasonPart: data.start_reason ? t('（{start_reason}）', { start_reason: data.start_reason }) : '' }),
        t('按{CURRENCY_NAME}计', { CURRENCY_NAME: CURRENCY_NAME[data.currency] ?? data.currency }),
        // Not the live price above it: a suspended stock's last close can be weeks old.
        data.points.length > 0 && t('用 {date} 的收盘价比较', { date: data.points[data.points.length - 1].date }),
      ].filter(Boolean).join(' · ')}
      actions={(
        <>
          <Method data={data} />
          {data && <Link to={stillHeld(data) ? holdingLink(ticker) : watchLink(ticker)} className={buttonClass({ size: 'sm' })}>{t('用规则回测这只')}</Link>}
        </>
      )}
    >
      <div className="px-4 pb-4">
        <QueryState query={query} what={t('买卖复盘')} skeleton={<Reading slow={shown === 'slow'} />}>
          {() => <Review data={data!} />}
        </QueryState>
      </div>
      {data && <TradeTable data={data} />}
    </Panel>
  )
}

function Method({ data }: { data: TradeReviewPayload | undefined }) {
  return (
    <MethodNote align="end">
      <p>{t('实际盈亏：从起点那天的收盘价算起，每天的持股市值，加上卖出收到的和分红，减去买入花的和手续费。')}</p>
      <p>{t('一直没卖：假如一股都没卖。卖出后再买回来的那部分不算新买，超过卖出数量的才算。')}</p>
      <p>{t('每次卖出：买回部分按卖出价和买回价比，未买回部分按卖出价和最近收盘价比，都已扣手续费。正数表示到现在为止，卖出比不卖好。')}</p>
      <p>{t('同样的钱买指数：每次买卖的同一天，用同样的钱买卖大盘指数。')}</p>
      <p>{t('交易复盘的总览把买入和留着现金比，卖出不管有没有买回，所以那里的数字和这里不一样。')}</p>
      <p>{t('收盘价是不复权的日线。成交价如果不在当天的最低和最高价之间，或者账本缺了拆分，就先不给出比较。')}</p>
      {data?.caveats.filter((caveat) => caveat.level !== 'warn').map((caveat) => <p key={caveat.code}>{tx('{text}。', { text: caveat.text })}</p>)}
    </MethodNote>
  )
}

const CHART_TITLE = <span className="text-table font-medium">{t('累计盈亏')}</span>

/** The place of the figures and the chart while the bars are on their way. */
function Reading({ slow }: { slow: boolean }) {
  return (
    <div className="flex flex-col gap-4">
      <p className="text-table text-fg-2">{slow ? t('数据源比较慢，还在读取日线…') : t('正在读取日线，核对每笔成交的价格…')}</p>
      <div className="grid h-[132px] grid-cols-2 content-start gap-x-6 gap-y-6 sm:grid-cols-3">
        {Array.from({ length: 6 }, (_, item) => <Skeleton key={item} w="70%" lines={2} h={14} />)}
      </div>
      <ChartFrame bare title={CHART_TITLE} state="loading" readoutFigures={4} className="border-t border-line pt-3" />
    </div>
  )
}

function Review({ data }: { data: TradeReviewPayload }) {
  const sentence = reviewSentence(data)
  // How far a comparison can be trusted says nothing while there is none.
  const warnings = data.caveats.filter((caveat) => caveat.level === 'warn' && !(data.reason !== null && caveat.code === 'few_sells'))
  return (
    <div className="flex min-w-0 flex-col gap-4">
      {data.reason !== null && (
        <InlineAlert tone="warn" title={t('暂时不给出比较')}>{tx('{reason}。{count}', { reason: data.reason, count: data.trades.length > 0 && t('下面仍列出你的买卖。') })}</InlineAlert>
      )}
      {(sentence || warnings.length > 0) && (
        <div className="flex min-w-0 flex-col gap-1">
          {sentence && <Sentence parts={sentence} />}
          {warnings.length > 0 && (
            <ul className="flex flex-col gap-0.5 text-table text-warn">{warnings.map((caveat) => <li key={caveat.code}>{tx('{text}。', { text: caveat.text })}</li>)}</ul>
          )}
        </div>
      )}
      <p role="status" className="sr-only">{sentence ? sentenceText(sentence) : data.reason}</p>
      <Figures data={data} />
      {data.points.length > 1 && <Chart data={data} />}
    </div>
  )
}

function Figures({ data }: { data: TradeReviewPayload }) {
  const { summary, currency, index, trades } = data
  const signed = (value: string | null | undefined) => (value === null || value === undefined ? null : fmtAmount(value, currency, { signed: true }))
  const paid = Boolean(decSign(summary.dividends))
  const figure = (label: string, value: string | null | undefined, note?: string): StatProps => ({ label, value: signed(value), tone: 'auto', note })
  const fees: StatProps = {
    label: t('费用'), value: summary.fees === null ? null : fmtAmount(summary.fees, currency),
    note: summary.fees === null ? t('估算的成交没有费用记录') : trades.some((trade) => trade.estimated) ? t('不含估算的成交') : t('已从盈亏里扣除'),
  }
  const realized = summary.realized ? [figure(t('已实现盈亏'), summary.realized, t('账本里的卖出，按平均成本'))] : []
  const items = summary.actual_pnl !== null
    ? [
      figure(t('实际盈亏'), summary.actual_pnl, t('自 {from} 起{paidPart}', { from: data.from, paidPart: paid ? t('，含分红 {text}', { text: fmtAmount(summary.dividends, currency).text }) : '' })),
      ...(comparesSales(data) ? [figure(t('一直没卖'), summary.kept_pnl, t('假如一股都没卖')), figure(t('卖出的影响'), summary.sell_effect, t('算上买回：实际减去一直没卖'))] : []),
      figure(t('同样的钱买指数'), summary.index_pnl, summary.index_pnl === null ? t('指数日线没有取到') : index?.name),
      ...(trades.length ? [fees] : []),
      ...realized,
    ]
    : [
      ...realized,
      ...(paid ? [figure(t('分红'), summary.dividends, t('自 {from} 起', { from: data.from }))] : []),
      ...(trades.length ? [fees] : []),
    ]
  if (!items.length) return null
  return (
    <div role="group" aria-label={t('我的买卖复盘')} className="grid grid-cols-2 gap-x-6 gap-y-3 sm:grid-cols-3">
      {items.map((item, position) => <Stat key={position} {...item} />)}
    </div>
  )
}

const TONE: Record<ReviewLine['id'], LineTone> = { actual: 'own', kept: 'benchmark', index: 'cat2' }

function Chart({ data }: { data: TradeReviewPayload }) {
  const { points, currency, ticker } = data
  const lines = useMemo(() => reviewLines(data).map((line) => ({ ...line, tone: TONE[line.id], dash: line.id === 'kept' })), [data])
  const dates = useMemo(() => points.map((point) => point.date), [points])
  const markers = useMemo(() => tradeMarks(data), [data])
  const last = points.length - 1
  const source = [data.source, t('{last} 收盘', { last: dates[last] }), data.fetched_at && t('{fetched_at} 取得', { fetched_at: fmtDateTime(data.fetched_at, { timeZone: DISPLAY_ZONE }) })]
  return (
    <ChartFrame
      bare
      title={CHART_TITLE}
      legend={lines.map((line) => ({ id: line.id, label: line.label, tone: line.tone, dash: line.dash, value: line.display[last] ?? undefined }))}
      readoutFigures={lines.length + 1}
      caption={source.filter(Boolean).join(' · ')}
      className="border-t border-line pt-3"
    >
      <TimeSeries
        label={t('自 {from} 起的累计盈亏', { from: data.from })} dates={dates} lines={lines} baseline={{ value: 0, label: t('起点') }}
        markers={markers} markerNames={{ event: t('买卖'), estimated: t('估算的买卖') }} formatAxis={axisAmount}
        details={(index) => [{ label: t('收盘价'), value: fmtClose(points[index].close, currency, instrumentKind(ticker)).text }]}
      />
    </ChartFrame>
  )
}
