import { useEffect, useMemo, useRef } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Link, useLocation, useNavigate, useParams } from 'react-router-dom'
import { ChevronLeft, Copy, ExternalLink, RefreshCw } from 'lucide-react'
import { Badge, Button, EmptyState, InlineAlert, Page, PageHeader, Panel, QueryState, Skeleton, buttonClass, cx, focusRing, numeric, toast } from '@/components/ui'
import { stockHref } from '@/components/stock'
import { usePageTitle } from '@/components/shell/usePageTitle'
import { useWideNav } from '@/components/shell/useNavModel'
import SafeMarkdown from '@/components/SafeMarkdown'
import { ContentsBar, ReportContents } from '@/components/reports/ReportContents'
import { History, Peers, PreviousNext, PriceSince, QuoteThen, Sources } from '@/components/reports/ReportFacts'
import { NO_DAY } from '@/components/reports/ReportTable'
import { copyText } from '@/components/reports/copyText'
import { beijingToday, useCachedReports, useHeldTickers } from '@/components/reports/useReports'
import { useReading } from '@/components/reports/useReading'
import { feishuHref, feishuState, missingItems, realSummary, reportDay, reportTicker } from '@/features/reports/library'
import { neighbours, readerSections, wholeText } from '@/features/reports/reader'
import { httpStatus } from '@/services/api'
import { reportErrorText, reportQuery, type ReportItem } from '@/services/reports'
import { t } from '@/lib/i18n'

/** The link back to the list, with the filters it was left with. */
function BackLink({ list }: { list: string }) {
  return (
    <Link to={`/reports${list}`} className={cx('-ml-1 inline-flex w-fit items-center gap-1 rounded-sm pr-1 text-table text-fg-2 hover:text-fg', focusRing)}>
      <ChevronLeft size={16} aria-hidden />{t('公司研报')}
    </Link>
  )
}

/** What the report had to do without, before anything it says. */
function Coverage({ item }: { item: ReportItem }) {
  const missing = missingItems(item)
  if (missing === null) return <InlineAlert title={t('资料覆盖未记录')}>{t('这份报告没有记下用到了哪些资料、缺了哪些，读的时候请自己核对。')}</InlineAlert>
  if (missing.length === 0) return null
  return (
    <InlineAlert tone="warn" title={t('资料缺口')}>
      {t('写这份报告时没有拿到{list}，相关的判断缺少依据。', { list: missing.join(t('、')) })}
    </InlineAlert>
  )
}

const SURFACE = 'min-w-0 rounded-lg border border-line bg-surface'

function Reader({ item, markdown, copyProblem }: { item: ReportItem; markdown: string | undefined; copyProblem: { text: string; retry: () => void } | null }) {
  const navigate = useNavigate()
  const wide = useWideNav()
  const { hash, state } = useLocation()
  const list = (state as { list?: string } | null)?.list ?? ''
  const cached = useCachedReports()
  const held = useHeldTickers()
  const article = useRef<HTMLDivElement>(null)
  const sections = useMemo(() => {
    const own = readerSections(item)
    // An old report without its sections still has its text.
    return own.length > 0 || !markdown ? own : [{ id: 's-text', title: t('正文'), body: wholeText({ markdown, title: item.title }) }]
  }, [item, markdown])
  const { current, headings, go } = useReading(useMemo(() => sections.map((section) => section.id), [sections]), article)
  const move = (id: string) => {
    go(id)
    navigate({ hash: id }, { replace: true, state })
  }
  // An address with a section in it opens there, once the text stands (and after the shell went to the top).
  const start = useRef(hash)
  useEffect(() => {
    if (!start.current || sections.length === 0) return
    const frame = requestAnimationFrame(() => {
      let anchor = start.current.slice(1)
      try { anchor = decodeURIComponent(anchor) } catch { /* as it is */ }
      start.current = ''
      go(anchor, false)
    })
    return () => cancelAnimationFrame(frame)
  }, [sections, go])

  const day = reportDay(item.title)
  const ticker = reportTicker(item.symbol, held.tickers ?? undefined)
  const feishu = feishuHref(item.feishu_doc_url)
  const others = neighbours(cached.items, item.report_id)
  const today = beijingToday()
  const history = <History neighbours={others} id={item.report_id} symbol={item.symbol} list={list} />
  const contents = { sections, current, headings, onGo: move }

  return (
    // As wide as the text and the contents beside it, so the buttons end where the page does.
    <div className="flex min-w-0 max-w-[972px] flex-col gap-6">
      <div className="flex min-w-0 flex-col gap-2">
        <BackLink list={list} />
        <PageHeader
          title={item.company_name}
          titleShown={!wide}
          description={(
            <span className={cx('flex flex-wrap items-center gap-x-3 gap-y-1 text-table', numeric)}>
              <span>{item.symbol}</span>
              {item.industry_name && <span>{item.industry_name}</span>}
              <span>{day ? t('报告日 {day}', { day }) : NO_DAY}</span>
              <Badge>{t('由模型生成，仅供研究')}</Badge>
            </span>
          )}
          actions={(
            <>
              {ticker && <Link to={stockHref(ticker)} className={buttonClass()}>{t('股票页面')}</Link>}
              <Button
                icon={Copy}
                disabledReason={markdown === undefined ? (copyProblem ? t('全文没有读到') : t('正在读取全文')) : undefined}
                onClick={() => void copyText(markdown ?? '').then((copied) => (copied ? toast.success(t('已复制全文')) : toast.warn(t('浏览器不允许复制，请手动选择文字'))))}
              >
                {t('复制全文')}
              </Button>
              {feishu && (
                <a href={feishu} target="_blank" rel="noopener noreferrer nofollow" referrerPolicy="no-referrer" className={buttonClass()}>
                  {t('打开飞书文档')}<ExternalLink size={16} aria-hidden />
                </a>
              )}
            </>
          )}
        />
      </div>
      {copyProblem && (
        <InlineAlert tone="warn" title={t('全文没有读到')} action={<Button size="sm" icon={RefreshCw} onClick={copyProblem.retry}>{t('重试')}</Button>}>
          {t('下面是列表里带来的内容，可以照常阅读，只是不能复制全文。')}
        </InlineAlert>
      )}
      {sections.length > 0 && <ContentsBar {...contents} />}
      <div className="grid min-w-0 items-start gap-x-8 gap-y-6 lg:grid-cols-[minmax(0,680px)_minmax(200px,260px)]">
        <div ref={article} className="flex min-w-0 flex-col gap-6">
          <Coverage item={item} />
          {realSummary(item.summary) && (
            <Panel title={t('快速摘要')}><SafeMarkdown density="reading">{realSummary(item.summary)}</SafeMarkdown></Panel>
          )}
          <QuoteThen quote={item.metadata_json?.quote} />
          {ticker && day && <PriceSince ticker={ticker} day={day} today={today} />}
          <div className={SURFACE}>
            {sections.map((section) => (
              <section key={section.id} id={section.id} aria-labelledby={`${section.id}-title`} className="border-b border-line px-4 py-6 last:border-b-0">
                <h2 id={`${section.id}-title`} tabIndex={-1} className="mb-4 text-page text-fg outline-none">{section.title}</h2>
                {section.body
                  ? <SafeMarkdown density="reading" headingId={section.id}>{section.body}</SafeMarkdown>
                  : <p className="text-table text-fg-3">{t('这一节没有内容。')}</p>}
              </section>
            ))}
            {sections.length === 0 && <div className="px-4 py-6">{copyProblem ? <p className="text-table text-fg-3">{t('正文没有读到。')}</p> : <Skeleton lines={6} />}</div>}
          </div>
          <Peers peers={item.charts_json?.peer_quotes ?? []} />
          <Sources used={item.metadata_json?.coverage?.used_items ?? []} urls={item.metadata_json?.evidence_urls} />
          <PreviousNext neighbours={others} list={list} />
          <div className="lg:hidden">{history}</div>
          {!feishu && <p className="text-caption text-fg-3">{t('飞书文档：{state}', { state: feishuState(item) })}</p>}
        </div>
        {/* Stays beside the text; a long one scrolls by itself. */}
        <aside aria-label={t('目录和历次报告')} className="sticky top-6 hidden max-h-[calc(100dvh-7rem)] flex-col gap-6 overflow-y-auto pb-2 pr-1 lg:flex">
          <section aria-label={t('目录')} className="flex flex-col gap-2">
            <h2 className="text-title text-fg">{t('目录')}</h2>
            <ReportContents {...contents} />
          </section>
          {history}
        </aside>
      </div>
    </div>
  )
}

/** One company report. */
export default function Report() {
  const { id = '' } = useParams()
  const query = useQuery(reportQuery(id))
  const { items } = useCachedReports()
  // The list carries everything but the whole text in one piece, so a report opened from it is there at once.
  const item: ReportItem | undefined = query.data ?? items?.find((entry) => entry.report_id === id)
  usePageTitle(item?.company_name ?? null)

  if (item) {
    return (
      <Page>
        <Reader
          key={id}
          item={item}
          markdown={query.data?.markdown}
          copyProblem={query.isError && !query.data ? { text: reportErrorText(query.error), retry: () => void query.refetch() } : null}
        />
      </Page>
    )
  }
  if (query.isError && httpStatus(query.error) === 404) {
    return (
      <Page>
        <EmptyState
          page
          title={t('没有这份研报')}
          description={t('它可能已经被删除，或者地址不完整。')}
          action={<Link to="/reports" className={buttonClass({ size: 'sm' })}>{t('回到公司研报')}</Link>}
        />
      </Page>
    )
  }
  return (
    <Page>
      <BackLink list="" />
      <QueryState query={query} what={t('研报')} errorText={reportErrorText} skeleton={<Panel><Skeleton lines={8} /></Panel>}>{null}</QueryState>
    </Page>
  )
}
