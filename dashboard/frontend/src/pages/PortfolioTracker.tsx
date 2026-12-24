import { useEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import {
  Button, ChartFrame, EmptyState, InlineAlert, Page, QueryState, Skeleton, cx, numeric, useMediaQuery, type PanelFold,
} from '@/components/ui'
import { getApiErrorMessage } from '@/services/api'
import { toneOf } from '@/lib/format'
import { t } from '@/lib/i18n'
import { pnlTextClass } from '@/lib/pnlColor'
import { fmtSignedWan } from '@/lib/trackerFormat'
import { dailyRecords, ratioText } from '@/features/performance/series'
import { lateDays } from '@/features/performance/sources'
import { periodWords, queryOf } from '@/features/performance/view'
import { Accounts } from '@/components/performance/Accounts'
import { Day } from '@/components/performance/Day'
import { Months } from '@/components/performance/Months'
import { Records } from '@/components/performance/Records'
import { RenamedNote } from '@/components/performance/RenamedNote'
import { ReturnChart } from '@/components/performance/ReturnChart'
import { Risk } from '@/components/performance/Risk'
import { Sources } from '@/components/performance/Sources'
import { Figures, Headline, type BenchmarkState } from '@/components/performance/Summary'
import { Toolbar } from '@/components/performance/Toolbar'
import {
  DAY_ID, PARTS, RECORDS_ID, RISK_ID, goTo, steady, useBenchmark, useContribution, usePerformance, useView,
} from '@/components/performance/hooks'

/** A part of the page that can be jumped to. */
function Part({ id, children }: { id: (typeof PARTS)[number]['id']; children: ReactNode }) {
  return (
    <div id={id} role="group" aria-label={PARTS.find((part) => part.id === id)!.name} tabIndex={-1} className="min-w-0 outline-none">
      {children}
    </div>
  )
}

/** 收益与回撤: did the portfolio earn, did it beat the index, and which stocks made the result. */
export default function PortfolioTracker() {
  const [view, change] = useView()
  const { range, account, bench } = view
  const query = useMemo(() => queryOf({ range, account }), [range, account])
  const performance = usePerformance(query)
  const contribution = useContribution(query)
  const index = useBenchmark(bench, query)

  const data = performance.data
  // The accounts stay to choose from while a period fails.
  const [accounts, setAccounts] = useState<string[]>([])
  useEffect(() => {
    if (data) setAccounts(data.accounts)
  }, [data])
  const busy = performance.isPlaceholderData
  const benchmark: BenchmarkState = {
    bench,
    data: index.isPlaceholderData && !busy ? undefined : index.data,
    loading: bench !== 'none' && (index.isPending || (index.isPlaceholderData && !busy)),
    failure: index.isError ? getApiErrorMessage(index.error) : index.data && !index.data.points.length ? index.data.reason ?? t('数据源没有给出指数') : null,
  }
  // While the next period is on its way the sentence still tells about the one before, by its name.
  const period = periodWords(range, busy ? undefined : data?.range)
  const told = useRef(period)
  if (!contribution.isPlaceholderData) told.current = period
  const late = useMemo(() => lateDays(data, contribution.data), [data, contribution.data])

  const day = view.date ?? data?.points[data.points.length - 1]?.source_date ?? null
  // On a phone the long parts below begin closed, with their key figure in the title line. One that is asked for opens.
  const phone = useMediaQuery('(max-width: 639px)')
  const [opened, setOpened] = useState<Record<string, boolean>>(() => ({ [DAY_ID]: view.date !== null }))
  const fold = (id: string, summary: ReactNode): PanelFold | undefined => (phone
    ? { open: opened[id] ?? false, onToggle: () => setOpened((now) => ({ ...now, [id]: !now[id] })), summary } : undefined)
  const show = (id: string) => {
    setOpened((now) => ({ ...now, [id]: true }))
    requestAnimationFrame(() => goTo(id))
  }
  const openDay = (date: string) => {
    change({ date })
    show(DAY_ID)
  }
  const pnlOfDay = () => {
    const pnl = data?.points.find((point) => point.source_date === day)?.pnl ?? null
    return pnl === null ? undefined : <span className={cx(numeric, pnlTextClass(toneOf(pnl)))}>{fmtSignedWan(pnl).text}</span>
  }

  const content = () => {
    if (!data!.points.length && data!.first_date) {
      return (
        <EmptyState
          title={data!.summary.pnl.reason ?? t('这段时间没有每日记录')} description={t('记录从 {date} 开始。', { date: data!.first_date })}
          action={<Button size="sm" onClick={() => change({ range: 'all' })}>{t('看全部记录')}</Button>}
        />
      )
    }
    if (!data!.points.length) {
      return <EmptyState title={t('还没有每日记录')} description={t('每天收盘后会保存一次总资产和持仓。有两天的记录，这里就能算出收益率。')} />
    }
    return (
      <>
        <Headline
          data={contribution.data} period={told.current} late={late} busy={contribution.isPlaceholderData}
          loading={contribution.isPending && contribution.fetchStatus === 'fetching'}
        />
        <Figures data={data!} benchmark={benchmark} busy={busy} />
        {phone && (
          <nav aria-label={t('本页内容')} className="-my-2 flex flex-wrap items-center gap-x-0.5 text-table">
            <span aria-hidden className="mr-1 text-fg-3">{t('跳到')}</span>
            {PARTS.map((part) => (
              <Button key={part.id} size="sm" variant="ghost" aria-label={t('看{name}', { name: part.name })} onClick={() => show(part.id)}>{part.label}</Button>
            ))}
          </nav>
        )}
        <ReturnChart
          data={data!} busy={busy} benchmark={benchmark} onRetryBenchmark={() => void index.refetch()}
          chart={view.chart} onChart={(chart) => change({ chart }, { replace: true })}
          date={view.date} onSelect={(date) => change({ date })} onShowDay={() => show(DAY_ID)}
        />
        <Part id="performance-sources"><Sources query={contribution} data={contribution.data} account={account} late={late} /></Part>
        <Part id="performance-accounts"><Accounts data={data!} /></Part>
        <Part id="performance-months"><Months data={data!} range={range} onRange={(next) => change({ range: next })} /></Part>
        <Part id={RISK_ID}>
          <Risk
            data={data!} onDay={openDay}
            fold={fold(RISK_ID, data!.summary.volatility.value === null ? undefined : t('年化波动 {ratio}', { ratio: ratioText(data!.summary.volatility.value, false) }))}
          />
        </Part>
        {day && (
          <Day
            date={day} account={account} covered={contribution.data?.covered_from ?? null} fold={fold(DAY_ID, pnlOfDay())}
            onDate={(date, step) => change({ date }, { replace: step })}
          />
        )}
        <Part id={RECORDS_ID}>
          <Records data={data!} date={day ?? ''} onDay={openDay} fold={fold(RECORDS_ID, t('{count} 天', { count: dailyRecords(data!).length }))} />
        </Part>
      </>
    )
  }

  return (
    <Page>
      {/* The header shows the name as plain text; this is the heading of the page. */}
      <h1 className="sr-only">{t('收益与回撤')}</h1>
      <RenamedNote />
      <Toolbar view={view} accounts={data?.accounts ?? accounts} onChange={change} />
      <p role="status" className="sr-only">
        {data && !busy && t('{period}：收益 {amount}，收益率 {ratio}', {
          period, amount: fmtSignedWan(data.summary.pnl.value).text, ratio: ratioText(data.summary.twr.value),
        })}
      </p>
      {busy && performance.fetchStatus === 'paused' && (
        <InlineAlert tone="warn" title={t('网络已断开')}>{t('下面还是之前选的内容，网络恢复后会自动换成新的。')}</InlineAlert>
      )}
      <QueryState query={steady(performance)} what={t('收益与回撤')} skeleton={<Loading />}>
        {content}
      </QueryState>
    </Page>
  )
}

/** The shape of the first screen while the records are being read. */
function Loading() {
  return (
    <div className="flex flex-col gap-6">
      <Skeleton w="50%" h={14} />
      <div className="grid h-[98px] grid-cols-2 gap-px overflow-hidden rounded-lg border border-line bg-surface p-4 sm:grid-cols-5 max-sm:h-[210px]">
        {Array.from({ length: 5 }, (_, item) => <Skeleton key={item} w="60%" h={14} />)}
      </div>
      <ChartFrame title={t('收益率走势')} state="loading" hasUnder readoutFigures={5} />
    </div>
  )
}
