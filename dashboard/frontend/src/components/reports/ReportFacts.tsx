// What stands around a report's text: the quote it was written with, the price since, the peers, the sources and
// the company's other reports.
import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Link } from 'react-router-dom'
import { ArrowLeft, ArrowRight, RefreshCw } from 'lucide-react'
import { Button, DataTable, EmptyState, MethodNote, Panel, Skeleton, StatStrip, buttonClass, cx, focusRing, numeric, type Column } from '@/components/ui'
import { StockLink } from '@/components/stock'
import { barsNeeded, hasQuote, priceSince, sourceLinks, type Neighbours } from '@/features/reports/reader'
import { reportDay, reportTicker } from '@/features/reports/library'
import { isUnadjusted } from '@/features/market/splits'
import { fmtCompact, fmtNumber, fmtPct, fmtRatio, toneOf } from '@/lib/format'
import { pnlTextClass } from '@/lib/pnlColor'
import { fetchBars } from '@/services/market'
import type { ReportPeer, ReportQuote } from '@/services/reports'
import { NO_DAY, reportHref } from './ReportTable'
import { t, tc } from '@/lib/i18n'

const TITLE = 'text-title text-fg'
/** A figure of the report, or null for 不可用. */
const known = (value: number | null | undefined, format: (value: number) => string) => (typeof value === 'number' ? format(value) : null)

/** 报告时行情: what the report was written with, not today's quote. */
export function QuoteThen({ quote }: { quote: ReportQuote | undefined }) {
  return (
    <section aria-label={t('报告时行情')} className="flex min-w-0 flex-col gap-2">
      <h2 className={TITLE}>{t('报告时行情')}</h2>
      {hasQuote(quote) ? (
        <StatStrip
          ariaLabel={t('报告时行情')}
          items={[
            { label: t('价格'), value: known(quote.price, fmtNumber), sub: known(quote.change_pct, (value) => fmtPct(value, { signed: true })) ?? undefined, subTone: 'auto' },
            { label: t('开盘'), value: known(quote.open, fmtNumber) },
            { label: t('最高'), value: known(quote.high, fmtNumber) },
            { label: t('最低'), value: known(quote.low, fmtNumber) },
            { label: t('昨收'), value: known(quote.prev_close, fmtNumber) },
            { label: t('市盈率'), value: known(quote.pe, fmtNumber) },
            { label: t('换手率'), value: known(quote.turnover, (value) => fmtPct(value)) },
            { label: t('成交额'), value: known(quote.amount, (value) => fmtCompact(value)) },
          ]}
        />
      ) : <EmptyState inline title={t('这份报告没有带行情数据。')} />}
    </section>
  )
}

/** 报告以来表现: adjusted closes at both ends. The only request the reader makes besides the report itself. */
export function PriceSince({ ticker, day, today }: { ticker: string; day: string; today: string }) {
  const days = barsNeeded(day, today)
  const query = useQuery({
    queryKey: ['reports', 'since', ticker, day],
    queryFn: ({ signal }) => fetchBars(ticker, days ?? 5, signal),
    enabled: days !== null,
    staleTime: 5 * 60_000,
    retry: false,
  })
  const since = query.data && priceSince(query.data.bars, day)
  const raw = query.data !== undefined && isUnadjusted(query.data)
  const adjusted = query.data?.adjust_label || tc('prices', '复权')
  const line = () => {
    if (days === null) return <EmptyState inline title={t('报告写得比能读到的日线还早，不能比较。')} />
    if (query.isPending) return <Skeleton h={76} />
    if (query.isError) {
      return (
        <EmptyState inline title={t('日线没有读到，不能比较。')}
          action={<Button size="sm" icon={RefreshCw} loading={query.isFetching} onClick={() => void query.refetch()}>{t('重试')}</Button>} />
      )
    }
    if (!since) {
      const reached = query.data.bars.some((bar) => bar.date <= day)
      return <EmptyState inline title={reached ? t('报告日之后还没有新的收盘价。') : t('日线没有覆盖到报告日，不能比较。')} />
    }
    return (
      <>
        <StatStrip
          ariaLabel={t('报告以来表现')}
          items={[
            { label: t('涨跌'), value: fmtRatio(since.change, { signed: true }), tone: 'auto' },
            { label: t('报告日收盘'), value: fmtNumber(since.from.close), note: since.from.date },
            { label: query.data.last_bar_provisional ? t('最新价（盘中）') : t('最近收盘'), value: fmtNumber(since.to.close), note: since.to.date },
          ]}
        />
        {raw && <p className="text-caption text-fg-3">{t('这次读到的日线不复权：中间如果有分红或拆股，也算进了涨跌。')}</p>}
      </>
    )
  }
  return (
    <section aria-label={t('报告以来表现')} className="flex min-w-0 flex-col gap-2">
      <div className="flex items-center gap-2">
        <h2 className={TITLE}>{t('报告以来表现')}</h2>
        <MethodNote>
          {raw
            ? t('两端都用同一次读到的{adjusted}日线。报告日没有交易时，取它之前最近一个收盘价。 价格的变化不说明报告的判断对不对。', { adjusted })
            : t('两端都用同一次读到的{adjusted}日线，中间的分红和拆股不算涨跌。报告日没有交易时，取它之前最近一个收盘价。 价格的变化不说明报告的判断对不对。', { adjusted })}
        </MethodNote>
      </div>
      {line()}
    </section>
  )
}

/** The companies the report compared with, as they stood then. */
export function Peers({ peers }: { peers: ReportPeer[] }) {
  if (peers.length === 0) return null
  const columns: Column<ReportPeer>[] = [
    {
      key: 'name', header: t('公司'),
      render: (peer) => {
        const ticker = reportTicker(peer.symbol)
        return ticker ? <StockLink ticker={ticker} name={peer.name} sub={peer.symbol} /> : <span className="text-fg">{peer.name || peer.symbol}</span>
      },
    },
    { key: 'price', header: t('价格'), numeric: true, render: (peer) => fmtNumber(peer.price), sortValue: (peer) => peer.price },
    {
      key: 'change', header: t('涨跌幅'), numeric: true, sortValue: (peer) => peer.change_pct,
      render: (peer) => <span className={pnlTextClass(toneOf(peer.change_pct))}>{fmtPct(peer.change_pct, { signed: true })}</span>,
    },
    { key: 'pe', header: t('市盈率'), numeric: true, render: (peer) => fmtNumber(peer.pe), sortValue: (peer) => peer.pe },
    { key: 'turnover', header: t('换手率'), numeric: true, render: (peer) => fmtPct(peer.turnover), sortValue: (peer) => peer.turnover },
  ]
  return (
    <Panel title={t('同业对比')} description={t('报告写成时的行情')} padding="none">
      <DataTable caption={t('同业对比')} columns={columns} rows={peers} rowKey={(peer) => peer.symbol} mobile="cards" stickyHeader={false} />
    </Panel>
  )
}

const LINKS = 6

/** 资料与来源: what the report says it used, and the addresses it names. */
export function Sources({ used, urls }: { used: string[]; urls: string[] | undefined }) {
  const [all, setAll] = useState(false)
  const links = sourceLinks(urls)
  const shown = all ? links : links.slice(0, LINKS)
  return (
    <Panel title={t('资料与来源')}>
      <div className="flex min-w-0 flex-col gap-4 text-table">
        {used.length > 0
          ? <ul className={cx('flex list-disc flex-col gap-1 pl-5 text-fg-2 marker:text-fg-3', numeric)}>{used.map((text, index) => <li key={index} className="break-words">{text}</li>)}</ul>
          : <p className="text-fg-3">{t('没有记录用到了哪些资料。')}</p>}
        {links.length > 0 ? (
          <div className="min-w-0">
            <h3 className="mb-1 font-medium text-fg">{t('引用链接')}</h3>
            <ul className="flex min-w-0 flex-col">
              {shown.map((link) => (
                <li key={link.href} className="min-w-0">
                  <a href={link.href} title={link.href} target="_blank" rel="noopener noreferrer nofollow" referrerPolicy="no-referrer"
                    className={cx('group flex min-w-0 max-w-full gap-1 rounded-sm py-1 text-accent coarse:py-2.5', focusRing)}>
                    <span className="shrink-0 underline-offset-4 group-hover:underline">{link.host}</span>
                    <span className="min-w-0 truncate text-fg-3">{link.path}</span>
                  </a>
                </li>
              ))}
            </ul>
            {links.length > LINKS && <Button size="sm" variant="ghost" className="-ml-2 mt-1" onClick={() => setAll(!all)}>{all ? t('收起') : t('显示全部 {count} 条', { count: links.length })}</Button>}
          </div>
        ) : <p className="text-fg-3">{t('报告没有附上引用链接。')}</p>}
      </div>
    </Panel>
  )
}

const HISTORY = 6

/** 历次报告: the same company's reports in the list this session has read. */
export function History({ neighbours, id, symbol, list }: { neighbours: Neighbours | null; id: string; symbol: string; list: string }) {
  const all = neighbours?.all ?? []
  return (
    <section aria-label={t('历次报告')} className="flex min-w-0 flex-col gap-2 text-table">
      <h2 className={TITLE}>{t('历次报告')}</h2>
      {neighbours === null ? (
        <Link to={`/reports?q=${encodeURIComponent(symbol)}`} className={cx('w-fit rounded-sm text-accent underline-offset-4 hover:underline', focusRing)}>{t('在研报库里找这家公司')}</Link>
      ) : all.length === 1 ? (
        <p className="text-fg-3">{t('读到的研报里只有这一份。')}</p>
      ) : (
        <ul className={cx('flex flex-col', numeric)}>
          {all.slice(0, HISTORY).map((item) => (
            <li key={item.report_id}>
              {item.report_id === id
                ? <span aria-current="page" className="block py-1 font-medium text-fg coarse:py-2.5">{reportDay(item.title) ?? NO_DAY}<span className="ml-2 font-normal text-fg-3">{t('正在看')}</span></span>
                : <Link to={reportHref(item.report_id)} state={{ list }} className={cx('block w-fit rounded-sm py-1 text-accent underline-offset-4 hover:underline coarse:py-2.5', focusRing)}>{reportDay(item.title) ?? NO_DAY}</Link>}
            </li>
          ))}
          {all.length > HISTORY && (
            <li><Link to={`/reports?q=${encodeURIComponent(symbol)}`} className={cx('block w-fit rounded-sm py-1 text-fg-3 underline-offset-4 hover:underline coarse:py-2.5', focusRing)}>{t('全部 {count} 份', { count: all.length })}</Link></li>
          )}
        </ul>
      )}
    </section>
  )
}

/** The next older and newer report of the company, at the end of the text. */
export function PreviousNext({ neighbours, list }: { neighbours: Neighbours | null; list: string }) {
  const { older, newer } = neighbours ?? { older: null, newer: null }
  if (!older && !newer) return null
  return (
    <nav aria-label={t('同一家公司的上一份和下一份')} className={cx('flex flex-wrap justify-between gap-3', numeric)}>
      {older ? <Link to={reportHref(older.report_id)} state={{ list }} className={buttonClass()}><ArrowLeft size={16} aria-hidden />{t('上一份 {day}', { day: reportDay(older.title) ?? '' })}</Link> : <span />}
      {newer && <Link to={reportHref(newer.report_id)} state={{ list }} className={buttonClass()}>{t('下一份 {day}', { day: reportDay(newer.title) ?? '' })}<ArrowRight size={16} aria-hidden /></Link>}
    </nav>
  )
}
