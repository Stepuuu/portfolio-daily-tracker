import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Link, useSearchParams } from 'react-router-dom'
import { ArrowUpRight, RefreshCw, Search } from 'lucide-react'
import { InstrumentCombobox } from '@/components/inputs/InstrumentCombobox'
import { nameOf, useNames } from '@/components/market/hooks'
import { useAppMode } from '@/components/shell/useAppMode'
import { usePageTitle } from '@/components/shell/usePageTitle'
import { useTodayFeed } from '@/components/shell/useTodayFeed'
import { stockHref } from '@/components/stock'
import {
  Button, ChartFrame, EmptyState, Field, InlineAlert, Page, PageHeader, Panel, ScrollBox, SegmentedControl, Select, StatStrip,
  TableSkeleton, Tabs, TimeSeries, buttonClass, cx, focusRing, numeric, type SeriesLine,
} from '@/components/ui'
import {
  financialSource, financialTicker, holdings, labels, periods, ratios, samePeriod, statementAmount, statementRows, statements,
  type Filing, type Metric, type Period, type Sheet, type Statements, type Unit,
} from '@/features/financials'
import { instrumentKind } from '@/features/today/rows'
import { axisNumber, fmtDateTime, fmtPct, fmtQty } from '@/lib/format'
import { t } from '@/lib/i18n'
import { codeOf, stockName } from '@/lib/instrument'
import { getApiErrorMessage } from '@/services/api'
import { fetchFinancials, financialKey, refreshFinancials } from '@/services/financials'

const statementTabs = Object.entries(statements).map(([id, sheet]) => ({ id, label: sheet.title }))
const reportTypes = Object.entries(periods).map(([value, label]) => ({ value, label }))
const units = [{ label: t('百万'), value: 'million' }, { label: t('原币金额'), value: 'original' }] as const

function useStatements(ticker: string) {
  const client = useQueryClient()
  const query = useQuery({
    queryKey: financialKey(ticker), queryFn: ({ signal }) => fetchFinancials(ticker, signal),
    enabled: Boolean(ticker), retry: false, staleTime: 60_000,
  })
  const refresh = useMutation({
    mutationFn: refreshFinancials,
    onSuccess: async (report, target) => {
      await client.cancelQueries({ queryKey: financialKey(target) })
      client.setQueryData(financialKey(target), report)
    },
  })
  return { query, refresh }
}

function original(url: string | null, label: string) {
  const href = financialSource(url)
  return href ? (
    <a className={cx('inline-flex items-center gap-0.5 rounded-sm text-accent hover:underline', focusRing)}
       href={href} target="_blank" rel="noopener noreferrer">{label}<ArrowUpRight size={13} aria-hidden /></a>
  ) : label
}

function Source({ name, ticker, read }: { name: string; ticker: string; read: ReturnType<typeof useStatements> }) {
  const { readOnlyReason } = useAppMode()
  const { query, refresh } = read
  const report = query.data
  const failure = (refresh.variables === ticker && refresh.isError) ? refresh.error : query.error
  const busy = refresh.isPending && refresh.variables === ticker
  return (
    <div className="flex min-w-0 flex-col gap-1.5">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1.5 text-table text-fg-2">
        <Link to={stockHref(ticker)} className={cx('rounded-sm font-medium text-fg hover:text-accent', focusRing)}>
          {name}{name !== codeOf(ticker) && <span className="ml-1.5 font-normal text-fg-3">{ticker}</span>}
        </Link>
        {report?.kind !== 'fund' && report?.source && original(report.url, report.source)}
        {report?.fetched_at && <span>{t('更新于 {time}（北京时间）', { time: fmtDateTime(report.fetched_at, { timeZone: 'Asia/Shanghai' }) })}</span>}
        {report?.stale && <span className="text-warn">{t('数据待更新')}</span>}
        {report?.kind !== 'fund' && (
          <Button size="sm" icon={RefreshCw} loading={busy} disabledReason={readOnlyReason} disabled={query.isFetching || refresh.isPending}
                  onClick={() => refresh.mutate(ticker)}>{t('更新财报')}</Button>
        )}
      </div>
      {failure && <InlineAlert tone="warn" action={<Button size="sm" onClick={() => void query.refetch()}>{t('重新读取')}</Button>}>{getApiErrorMessage(failure)}</InlineAlert>}
      {report?.reason && <p className="text-table text-fg-2">{report.reason}</p>}
      {query.isPending && <p role="status" className="text-table text-fg-3">{t('正在读取财报…')}</p>}
    </div>
  )
}

function StatementCell({ filing, metric, unit }: { filing?: Filing; metric: Metric; unit: Unit }) {
  const amount = filing?.values[metric]
  const change = filing?.yoy[metric]
  return (
    <td className="border-b border-line px-3 py-2 text-right max-sm:px-2">
      <span className="block whitespace-nowrap" title={amount == null ? undefined : fmtQty(amount)}>{statementAmount(amount, unit)}</span>
      <span className="block whitespace-nowrap text-caption text-fg-3">{change == null ? '—' : fmtPct(change, { signed: true, digits: 1 })}</span>
    </td>
  )
}

interface Company { ticker: string; name: string; report: Statements }
interface Column { company: Company; filing?: Filing }

function displayLabel(metric: Metric, market: Statements['market']) {
  if (metric === 'cash' && market === 'CN') return t('货币资金')
  if (metric === 'revenue' && market !== 'CN') return market === 'HK' ? t('营业额') : labels.operating_revenue
  return labels[metric]
}

function periodLabel(filing: Filing) {
  return filing.fiscal_year ? t('{year} 财年 · {period}', { year: filing.fiscal_year, period: periods[filing.period] }) : periods[filing.period]
}

function StatementsTable({ columns, sheet, unit, comparing }: { columns: Column[]; sheet: Sheet; unit: Unit; comparing: boolean }) {
  const primary = columns[0].company.report
  const inChina = columns.some((col) => col.company.report.market === 'CN')
  const crossMarket = columns.some((col) => col.company.report.market !== primary.market)
  const pin = 'sticky left-0 z-10 w-36 min-w-[6rem] border-b border-r border-line bg-surface px-3 py-2 text-left font-medium max-sm:w-24'
  return (
    <ScrollBox label={statements[sheet].title}>
      <table className={cx('w-full border-separate border-spacing-0 text-table', numeric)}>
        <caption className="sr-only">{statements[sheet].title}</caption>
        <thead>
          <tr className="text-caption text-fg-2">
            <th scope="col" className={pin}>{t('项目')}<span className="block font-normal">{t('金额 / 同比')}</span></th>
            {columns.map(({ company, filing }, index) => (
              <th scope="col" className="min-w-32 border-b border-line px-3 py-2 text-right align-top font-normal max-sm:px-2" key={index}>
                {comparing && <span className="block font-medium text-fg">{company.name}</span>}
                {filing ? <>
                  <span className="block whitespace-nowrap font-medium text-fg">{periodLabel(filing)}</span>
                  <span className="block whitespace-nowrap">{filing.end} · {filing.currency ?? company.report.currency ?? t('币种未知')}</span>
                  <span className="block whitespace-nowrap">{original(filing.url, filing.published ? t('{date} 披露', { date: filing.published }) : t('披露日未知'))}</span>
                </> : t('缺少同期数据')}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {statementRows(sheet, inChina).map((metric) => (
            <tr key={metric} className="group hover:bg-surface-2">
              <th scope="row" className={cx(pin, 'text-fg-2 group-hover:bg-surface-2')}>{crossMarket && metric === 'revenue' ? t('收入') : displayLabel(metric, primary.market)}</th>
              {columns.map(({ filing }, index) => <StatementCell key={index} metric={metric} filing={filing} unit={unit} />)}
            </tr>
          ))}
        </tbody>
      </table>
    </ScrollBox>
  )
}

function Trends({ company, other, metric, period }: { company: Company; other?: Company; metric: Metric; period: Period }) {
  const reports = company.report.periods.filter((item) => item.period === period).reverse()
  const lines: SeriesLine[] = []
  for (const item of [company, other]) {
    if (!item) continue
    const points = reports.map((filing) => samePeriod(filing, item.report)?.yoy[metric] ?? null)
    if (!points.some((value) => value !== null)) continue
    lines.push({
      id: item.ticker, label: item.name, tone: item === company ? 'own' : 'benchmark',
      values: points.map((point) => point === null ? null : Number(point)), // exact-ok: pixel positions only
      display: points.map((point) => point === null ? null : fmtPct(point, { signed: true })),
    })
  }
  if (!lines.some((line) => line.values.filter((v) => v !== null).length >= 2)) {
    return <p className="text-table text-fg-3">{t('至少需要两个年度的同期增速才能绘制趋势。')}</p>
  }
  const title = t('{metric}同比 · {period}', { metric: displayLabel(metric, company.report.market), period: periods[period] })
  return (
    <ChartFrame title={title} legend={lines} height={155} readoutFigures={lines.length}>
      <TimeSeries label={title} dates={reports.map((filing) => filing.end)} lines={lines} formatAxis={(value) => axisNumber(value) + '%'} />
    </ChartFrame>
  )
}

function Figures({ company, other }: { company: Company; other?: Company }) {
  const [sheet, setSheet] = useState<Sheet>('income')
  const [period, setPeriod] = useState<Period | 'all'>('all')
  const [unit, setUnit] = useState<Unit>('million')
  const [metric, setMetric] = useState<Metric>('revenue')
  const { report } = company
  const available = reportTypes.filter(({ value }) => report.periods.some((row) => row.period === value))
  const selected = available.some(({ value }) => value === period) ? period : 'all'
  const visible = report.periods.filter((item) => selected === 'all' || item.period === selected)
  const latest = visible[0]
  const columns: Column[] = visible.flatMap((filing) => other
    ? [{ company, filing }, { company: other, filing: samePeriod(filing, other.report) }] : [{ company, filing }])
  const comparable = other && samePeriod(latest, other.report)
  const values = ratios(latest)
  const peer = comparable && ratios(comparable)
  const currency = report.currency ?? t('币种未知')
  return (
    <>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Select aria-label={t('报告期')} value={selected} className="max-w-40 max-sm:max-w-32"
                options={[{ label: t('全部报告期'), value: 'all' }, ...available]} onChange={(e) => setPeriod(e.target.value as Period | 'all')} />
        <SegmentedControl ariaLabel={t('金额单位')} options={[...units]} value={unit} onChange={setUnit} />
      </div>
      <div className="flex min-w-0 flex-col gap-2">
        <p className="text-table text-fg-2">{company.name} · {latest.end} · {periodLabel(latest)}</p>
        <StatStrip items={values.map(([label, value], index) => ({
          label, value, note: peer && other ? other.name + ' ' + peer[index][1] : undefined,
        }))} />
        {other && !comparable && <p className="text-table text-fg-3">{t('{name} 缺少相同报告期的数据，未做跨期比较。', { name: other.name })}</p>}
      </div>
      <Panel padding="none" aria-label={t('财务明细')}>
        <div className="px-3"><Tabs ariaLabel={t('报表类型')} items={statementTabs} value={sheet} onChange={(id) => {
          const next = id as Sheet
          setSheet(next)
          setMetric(statements[next].rows[0])
        }} /></div>
        <div className="px-3 pt-3 text-caption text-fg-2">
          {sheet === 'balance' ? t('期末余额') : t('财年初至报告期末累计')} · {other ? t('各列按报表币种列示') : currency} · {units.find((item) => item.value === unit)?.label}
        </div>
        <StatementsTable columns={columns} unit={unit} sheet={sheet} comparing={Boolean(other)} />
        <div className="space-y-1 px-3 py-2.5 text-caption text-fg-3">
          <p>{t('第二行是同比变化。横线表示数据缺失或同比不可比。')}</p>
          {sheet === 'cash' && <p>{t('自由现金流为经营现金流净额减资本开支。资本开支以正数列示支出。')}</p>}
          {sheet === 'income' && other && other.report.market !== report.market && (
            <p>{t('首行列示各自的收入指标。A 股为营业总收入，港股为营业额，美股为营业收入。')}</p>
          )}
        </div>
      </Panel>
      <div className="flex flex-col gap-2">
        <Select aria-label={t('同比趋势指标')} value={metric} className="max-w-60"
                options={statementRows(sheet, report.market === 'CN').map((value) => ({ value, label: displayLabel(value, report.market) }))} onChange={(e) => setMetric(e.target.value as Metric)} />
        <Trends company={company} other={other} metric={metric} period={latest.period} />
      </div>
    </>
  )
}

export default function Financials() {
  const [params, setParams] = useSearchParams()
  const [search, setSearch] = useState('')
  const today = useTodayFeed()
  const held = holdings(today.data?.accounts ?? [])
  const tickers = [...held.keys()]
  const asked = params.get('ticker')
  const ticker = (asked ? financialTicker(asked) : tickers.find((key) => instrumentKind(key) === 'stock') ?? tickers[0]) ?? ''
  const comparison = financialTicker(params.get('compare'))
  const other = comparison && comparison !== ticker ? comparison : ''
  const names = useNames([ticker, other].filter(Boolean))
  const title = (key: string) => stockName(nameOf(names, key) ?? held.get(key), key)
  const options = [...new Set([ticker, other, ...tickers].filter(Boolean))].map((value) => ({
    value, label: title(value) === codeOf(value) ? value : title(value) + ' · ' + value,
  }))
  const primary = useStatements(ticker)
  const peer = useStatements(other)
  const report = primary.query.data
  const comparisonReport = peer.query.data
  const choose = (key: string) => {
    setParams({ ticker: key, ...(other && other !== key ? { compare: other } : {}) })
    setSearch('')
  }
  usePageTitle(t('财务报表'))
  return (
    <Page className="max-sm:gap-4">
      <PageHeader title={ticker ? title(ticker) : t('财务报表')} actions={ticker && (
        <Link className={buttonClass({ size: 'sm' })} to={'/portfolio-research?ticker=' + encodeURIComponent(ticker)}>{t('持仓研判')}</Link>
      )} />
      <div className="grid min-w-0 grid-cols-2 gap-3 lg:grid-cols-3">
        <Field label={t('持仓公司')}>
          <Select value={ticker} options={options} placeholder={t('选择持仓')} onChange={(e) => choose(e.target.value)} disabled={!options.length} />
        </Field>
        <Field className="max-lg:order-last max-lg:col-span-2" label={t('查找股票')}>
          <InstrumentCombobox value={search} onValueChange={setSearch} ariaLabel={t('查找股票')} placeholder={t('输入股票代码或名称')}
                              prefix={<Search aria-hidden size={15} />} pickFirstOnEnter filter={(row) => row.kind !== 'index'}
                              onPick={(choice) => { if (choice.ticker) choose(choice.ticker) }} />
        </Field>
        <Field label={t('对比持仓')}>
          <Select value={other} disabled={!ticker || options.length < 2}
                  options={[{ value: '', label: t('不对比') }, ...options.filter((choice) => choice.value !== ticker)]}
                  onChange={(e) => setParams({ ticker, ...(e.target.value ? { compare: e.target.value } : {}) })} />
        </Field>
      </div>
      {today.isError && <InlineAlert tone="warn">{t('持仓暂时读不到，可以用股票代码或名称查找。')}</InlineAlert>}
      {!ticker ? (!asked && today.isPending ? <TableSkeleton /> : <EmptyState title={asked ? t('无法识别该股票代码') : t('查找股票')} description={t('输入股票代码或名称')} />) : (
        <>
          <div className="flex flex-col gap-3">
            <Source name={title(ticker)} ticker={ticker} read={primary} />
            {other && <Source name={title(other)} ticker={other} read={peer} />}
          </div>
          {primary.query.isPending && <TableSkeleton />}
          {report && (report.periods.length ? (
            <Figures key={ticker} company={{ ticker, name: title(ticker), report }}
                     other={comparisonReport && comparisonReport.periods.length ? { ticker: other, name: title(other), report: comparisonReport } : undefined} />
          ) : <EmptyState title={report.kind === 'fund' ? t('基金不适用公司财报') : t('暂无可展示的财报')} />)}
        </>
      )}
    </Page>
  )
}
