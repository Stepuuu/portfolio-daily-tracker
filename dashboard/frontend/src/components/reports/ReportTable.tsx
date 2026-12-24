import type { ReactNode } from 'react'
import { ExternalLink } from 'lucide-react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { Badge, DataTable, cx, focusRing, numeric, type Column } from '@/components/ui'
import { StockLink } from '@/components/stock'
import { sameTicker } from '@/lib/instrument'
import {
  byCompany, feishuHref, feishuState, gistOf, missingItems, reportDay, reportTicker, type CompanyReports, type FoundReport,
} from '@/features/reports/library'
import type { ReportItem } from '@/services/reports'
import { useMore } from './useMore'

export const NO_DAY = '日期未记录'
export const reportHref = (id: string) => `/reports/${encodeURIComponent(id)}`

const LINK = cx('rounded-sm underline-offset-4 hover:text-accent hover:underline', focusRing)

/** The day a report is from, leading to it. */
function DayLink({ item, className }: { item: ReportItem; className?: string }) {
  const { search } = useLocation()
  const day = reportDay(item.title) ?? NO_DAY
  return (
    <Link to={reportHref(item.report_id)} state={{ list: search }} aria-label={`${item.company_name} ${day} 的研报`}
      className={cx(LINK, 'font-medium text-fg', numeric, className)}>
      {day}
    </Link>
  )
}

interface Placed {
  item: ReportItem
  /** Tickers held. */
  known: string[]
}

/** The code, and whether it is held. */
function Code({ item, known }: Placed) {
  const ticker = reportTicker(item.symbol, known)
  return <span className={numeric}>{item.symbol}{known.some((other) => sameTicker(other, ticker)) && ' · 持仓'}</span>
}

/** The company, leading to its stock page when its code can be placed. */
function Company({ item, known, bare = false }: Placed & { bare?: boolean }) {
  const ticker = reportTicker(item.symbol, known)
  const sub = <Code item={item} known={known} />
  if (ticker) return <StockLink ticker={ticker} name={item.company_name} sub={bare ? undefined : sub} />
  return (
    <div className={cx('min-w-0', !bare && 'py-1.5')}>
      <div className="truncate font-medium text-fg">{item.company_name}</div>
      {!bare && <div className="text-caption text-fg-3">{sub}</div>}
    </div>
  )
}

/** The first line of the summary, or the first words of the report itself, with the section they are from. */
export function GistLine({ item, className }: { item: ReportItem; className?: string }) {
  const gist = gistOf(item)
  if (!gist) return <p className={cx('text-fg-3', className)}>无摘要</p>
  return <p className={cx('line-clamp-2 text-fg-2', className)}>{gist.section && <span className="text-fg-3">{gist.section}：</span>}{gist.text}</p>
}

/** What the list says about a report, or where the words were found. */
function Finding({ found }: { found: FoundReport }) {
  if (!found.hit) return <GistLine item={found.item} />
  const { section, before, match, after } = found.hit
  return (
    <p className="line-clamp-2 text-fg-2">
      <span className="text-fg-3">{section}：</span>{before}<mark className="rounded-sm bg-accent/10 text-accent">{match}</mark>{after}
    </p>
  )
}

/** How much the report had to work with. Quiet: most reports miss something, and the report itself says what. */
function Coverage({ item, named = false }: { item: ReportItem; named?: boolean }) {
  const missing = missingItems(item)
  // Without a column header over it the badge says what it counts.
  const name = named ? '资料' : ''
  if (missing === null) return <span className="text-fg-3">{name}未记录</span>
  if (missing.length === 0) return <span className="text-fg-3">{name}齐全</span>
  return <Badge title={`没有用到：${missing.join('、')}`}>{name}缺 {missing.length} 项</Badge>
}

function Feishu({ item }: { item: ReportItem }) {
  const href = feishuHref(item.feishu_doc_url)
  if (!href) return <span className="text-fg-3">{feishuState(item)}</span>
  return (
    <a href={href} target="_blank" rel="noopener noreferrer nofollow" referrerPolicy="no-referrer" aria-label={`在飞书打开 ${item.company_name} 的研报`}
      className={cx(LINK, 'inline-flex items-center gap-1 text-fg-2')}>
      打开<ExternalLink size={12} aria-hidden />
    </a>
  )
}

const CAPTION = '公司研报'

export interface ReportTableProps {
  found: FoundReport[]
  /** Tickers held, to place codes and to mark what is held. */
  known: string[]
  /** `found` is every report there is: nothing is filtered out or still on its way. */
  whole?: boolean
  empty: ReactNode
}

/** 按时间: one row per report, the newest first. */
export function ReportsByTime({ found, known, empty }: ReportTableProps) {
  const navigate = useNavigate()
  const { search } = useLocation()
  const columns: Column<FoundReport>[] = [
    { key: 'day', header: '日期', render: ({ item }) => <DayLink item={item} />, sortValue: ({ item }) => reportDay(item.title) },
    { key: 'company', header: '公司', render: ({ item }) => <Company item={item} known={known} />, sortValue: ({ item }) => item.company_name },
    { key: 'industry', header: '行业', render: ({ item }) => <span className="block max-w-[12em] truncate text-fg-2" title={item.industry_name ?? undefined}>{item.industry_name ?? '未分类'}</span>, sortValue: ({ item }) => item.industry_name, hideUnder: 820 },
    { key: 'summary', header: '摘要', wrap: true, render: (entry) => <div className="py-1.5"><Finding found={entry} /></div> },
    { key: 'coverage', header: '资料', render: ({ item }) => <Coverage item={item} />, sortValue: ({ item }) => missingItems(item)?.length ?? null, hideUnder: 640 },
    { key: 'feishu', header: '飞书', render: ({ item }) => <Feishu item={item} /> },
  ]
  const { limit, button } = useMore(found.length, '份')
  return (
    <DataTable
      caption={CAPTION}
      columns={columns}
      rows={found}
      limit={limit}
      footer={button}
      rowKey={({ item }) => item.report_id}
      empty={empty}
      onRowClick={({ item }) => navigate(reportHref(item.report_id), { state: { list: search } })}
      mobile="cards"
      card={(entry) => (
        <div className="flex min-w-0 flex-col gap-1.5 text-table">
          <div className="flex min-w-0 items-baseline justify-between gap-3">
            <div className="min-w-0 text-body"><Company item={entry.item} known={known} bare /></div>
            <DayLink item={entry.item} className="shrink-0 py-1 font-normal text-fg-2" />
          </div>
          <Finding found={entry} />
          <div className={cx('flex flex-wrap items-center gap-x-3 gap-y-1 text-caption text-fg-3', numeric)}>
            <Code item={entry.item} known={known} />
            <span className="min-w-0 truncate">{entry.item.industry_name ?? '未分类'}</span>
            <Coverage item={entry.item} named />
          </div>
        </div>
      )}
    />
  )
}

/** Earlier reports of a company as their days; the rest are counted and lead to the list of that company. */
const EARLIER = 3

function Earlier({ company, whole }: { company: CompanyReports; whole: boolean }) {
  // Only when every report is in view can one be called the only one.
  if (company.earlier.length === 0) return whole ? <span className="text-fg-3">只有这一份</span> : null
  const rest = company.earlier.length - EARLIER
  return (
    <span className="flex flex-wrap gap-x-3 gap-y-1">
      {company.earlier.slice(0, EARLIER).map(({ item }) => <DayLink key={item.report_id} item={item} className="font-normal text-fg-2" />)}
      {rest > 0 && <Link to={`/reports?q=${encodeURIComponent(company.symbol)}`} className={cx(LINK, 'text-fg-3')}>另有 {rest} 份</Link>}
    </span>
  )
}

/** 按公司: one row per company with its latest report and the days of the others. */
export function ReportsByCompany({ found, known, whole = false, empty }: ReportTableProps) {
  const navigate = useNavigate()
  const { search } = useLocation()
  const columns: Column<CompanyReports>[] = [
    { key: 'company', header: '公司', render: ({ latest }) => <Company item={latest.item} known={known} />, sortValue: ({ name }) => name },
    { key: 'industry', header: '行业', render: ({ latest }) => <span className="block max-w-[12em] truncate text-fg-2" title={latest.item.industry_name ?? undefined}>{latest.item.industry_name ?? '未分类'}</span>, sortValue: ({ latest }) => latest.item.industry_name, hideUnder: 820 },
    { key: 'day', header: '最近一份', render: ({ latest }) => <DayLink item={latest.item} />, sortValue: ({ latest }) => reportDay(latest.item.title) },
    { key: 'summary', header: '摘要', wrap: true, render: ({ latest }) => <div className="py-1.5"><Finding found={latest} /></div> },
    { key: 'earlier', header: '更早的', render: (company) => <Earlier company={company} whole={whole} />, sortValue: ({ earlier }) => earlier.length, hideUnder: 640 },
    { key: 'feishu', header: '飞书', render: ({ latest }) => <Feishu item={latest.item} />, hideUnder: 960 },
  ]
  const companies = byCompany(found)
  const { limit, button } = useMore(companies.length, '家')
  return (
    <DataTable
      caption={`${CAPTION}，按公司`}
      columns={columns}
      rows={companies}
      limit={limit}
      footer={button}
      rowKey={({ symbol }) => symbol}
      empty={empty}
      onRowClick={({ latest }) => navigate(reportHref(latest.item.report_id), { state: { list: search } })}
      mobile="cards"
      card={(company) => (
        <div className="flex min-w-0 flex-col gap-1.5 text-table">
          <div className="flex min-w-0 items-baseline justify-between gap-3">
            <div className="min-w-0 text-body"><Company item={company.latest.item} known={known} bare /></div>
            <DayLink item={company.latest.item} className="shrink-0 py-1 font-normal text-fg-2" />
          </div>
          <Finding found={company.latest} />
          {company.earlier.length > 0 && <div className="flex items-baseline gap-2 text-caption text-fg-3"><span className="shrink-0">更早的</span><Earlier company={company} whole={whole} /></div>}
        </div>
      )}
    />
  )
}
