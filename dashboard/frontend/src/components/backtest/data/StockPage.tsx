// One stock: its bars on the chart, and under them what holding it was like, what the checks say, its dividends, the other source and every
// day. A day named anywhere on the page moves the chart to it. The chart keeps the arrows: ← → a bar, ↑ ↓ the next stock of the list.
import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { ChevronDown, ChevronLeft, ChevronRight, Download, FileX2, FlaskConical, GitCompareArrows, History, MoreHorizontal, RefreshCw, RotateCcw, Search, Trash2, SearchX } from 'lucide-react'
import { Button, Dialog, IconButton, Popover, Skeleton, Tabs, cx, focusRing, numeric, toast } from '@/components/ui'
import { focusRingInset } from '@/components/ui/cx'
import { usePageTitle } from '@/components/shell/usePageTitle'
import type { DataQuality, UpdateJob } from '@/features/backtest/contract'
import { allHeardHere, heardHere, spaced, codeOf, doubtDays, isIndex, monthsBefore, nameOf, neutralWord, sameStock, type StockItem } from '@/features/backtest/bars3'
import { useDraft } from '@/features/backtest/draft'
import { PRICE_WORDS } from '@/features/backtest/form3'
import { providerText } from '@/features/backtest/result3'
import { fmtQty, type InstrumentKind } from '@/lib/format'
import { t } from '@/lib/i18n'
import { CATALOG_KEY, barsCsvUrl, deleteCachedSymbol, fetchQuality, fetchStats, qualityKey, refusal, statsKey } from '@/services/backtest'
import { digitsOf } from '../shared/chartWords'
import { BacktestFrame, FrameBar } from '../shared/BacktestFrame'
import { ChartPlace, Unreachable } from '../shared/PageStates'
import { SHEET } from '../shared/edge'
import { useSpace, useTall } from '../shared/space'
import { BarsChart, chartHeight, type BarsChartHandle } from './BarsChart'
import { BarsTable } from './BarsTable'
import { EventsTable } from './EventsTable'
import { Refused, SpanTable, YearBars, YieldLine } from './HoldingFigures'
import { DownloadedInstead, ImportedChoice, VolumeUnit, useImportedChoice } from './ImportedChoice'
import { QualityList } from './QualityList'
import { SecondSource } from './SecondSource'
import { INDEX_WORDS, StateWord, problemsOf } from './StateWord'
import { StockField } from './StockField'
import { StockRail } from './StockRail'
import { Unstored } from './Unstored'
import { useChartSettings } from './chartSettings'
import { LIST_PATH, besidePath, stockPath } from './paths'
import { itemOf, useUpdates } from './updates'
import { useReadAhead, useStockBars, type StockBars } from './useStockBars'

export interface StockPageProps {
  ticker: string
  items: StockItem[]
  desk: boolean
  job: UpdateJob | null
  readOnlyReason?: string
  onOpen: (ticker: string, name: string | null) => void
  notes?: ReactNode
}

type PartId = 'overview' | 'events' | 'second' | 'days'

interface Shared extends StockPageProps {
  item: StockItem | null
  name: string
  bars: StockBars
  quality: DataQuality | null
  go: (step: 1 | -1) => void
  onWhole: () => void
}

export function StockPage(props: StockPageProps) {
  const { ticker, items } = props
  const navigate = useNavigate()
  const { lines } = useChartSettings()
  const [params] = useSearchParams()
  const [whole, setWhole] = useState(false)
  const bars = useStockBars(ticker, lines, whole)
  const ahead = useReadAhead()
  // The service answers with the full code: a typed 600519 is SHA:600519 in the list.
  const full = bars.series?.ticker ?? ticker
  const quality = useQuery({ queryKey: qualityKey(full), queryFn: ({ signal }) => fetchQuality(full, signal), staleTime: 60_000, retry: false, enabled: Boolean(bars.series?.dates.length) })
  const said = useMemo(() => (quality.data ? allHeardHere(quality.data, true) : null), [quality.data])
  const at = items.findIndex((item) => sameStock(item.ticker, full))
  const item = at < 0 ? null : items[at]
  const name = item ? nameOf(item) : bars.series?.name ?? codeOf(full)
  usePageTitle(name === codeOf(full) ? name : `${name} ${codeOf(full)}`)
  // The list of dividends is that of every stored year, not only of the ten on the chart.
  const first = bars.series?.dates[0]
  const more = params.get('view') === 'events' && item !== null && first !== undefined && item.first < first
  useEffect(() => { if (more) setWhole(true) }, [more])

  const go = useCallback((step: 1 | -1) => {
    const next = items[(at < 0 ? (step > 0 ? 0 : items.length - 1) : at + step)]
    if (next) navigate(stockPath(next.ticker), { replace: true })
  }, [items, at, navigate])
  useEffect(() => {
    if (!bars.series || bars.loading) return
    for (const next of [items[at + 1], items[at - 1]]) ahead(next?.ticker ?? null, lines)
  }, [bars.series, bars.loading, at])

  const shared: Shared = { ...props, ticker: full, item, name, bars, quality: said, go, onWhole: () => setWhole(true) }
  return (
    <BacktestFrame place="data" bar={<StockBar {...shared} />}>
      <h1 className="sr-only">{t('{name}的行情', { name: spaced(name) })}</h1>
      {props.notes}
      <Body {...shared} />
    </BacktestFrame>
  )
}

// -------------------------------------------------------------------------------------------------
// The bar

const MENU = cx('flex h-8 w-full items-center gap-2 rounded-md px-2 text-left text-body text-fg hover:bg-surface-2 disabled:text-fg-3 coarse:h-11', focusRingInset)

function StockBar({ ticker, items, item, name, bars, quality, desk, job, readOnlyReason, onOpen, go }: Shared) {
  const space = useSpace()
  const phone = space === 'phone'
  const navigate = useNavigate()
  const { start, starting } = useUpdates()
  const [picking, setPicking] = useState(false)
  const [deleting, setDeleting] = useState(false)
  const [replacing, setReplacing] = useState(false)
  const own = useImportedChoice(ticker)
  const stored = Boolean(bars.series?.dates.length)
  const last = item?.last ?? bars.series?.stored?.last ?? null
  // Adjusted prices alone: the days in the list are theirs, and there is no chart of them.
  const adjusted = bars.series?.adjusted_only ?? null
  const index = item !== null && isIndex(item)
  const old = item?.up_to_date === false && !index
  const blocked = readOnlyReason ?? (job?.status === 'running' || starting ? t('正在更新') : undefined)
  const at = items.findIndex((other) => sameStock(other.ticker, ticker))
  const problems = quality ? { status: quality.status, problems: problemsOf(quality), word: item?.word ?? (quality.status === 'unknown' ? neutralWord(quality) : null) } : item
  const test = () => {
    useDraft.getState().change({ ticker, name: name === codeOf(ticker) ? null : name })
    navigate('/backtest')
  }
  const code = codeOf(ticker)
  const steps = items.length > 1 && (
    <span className="flex shrink-0">
      <IconButton icon={ChevronLeft} size="sm" label={t('上一只（↑）')} tipSide="bottom" tipAlign="start" disabled={at === 0} onClick={() => go(-1)} />
      <IconButton icon={ChevronRight} size="sm" label={t('下一只（↓）')} tipSide="bottom" tipAlign="start" disabled={at === items.length - 1} onClick={() => go(1)} />
    </span>
  )
  const more = stored && (
    <Popover align="end" label={t('更多操作')} className="w-60 p-1" trigger={<IconButton icon={MoreHorizontal} label={t('更多操作')} size="sm" tipSide="bottom" tipAlign="end" />}>
      {(close) => (
        <>
          {phone && <button type="button" className={MENU} disabled={Boolean(blocked)} title={blocked} onClick={() => { void start([ticker]); close() }}><RefreshCw size={14} aria-hidden />{t('更新到最近一天')}</button>}
          <button type="button" className={MENU} disabled={Boolean(blocked)} title={blocked} onClick={() => { void start([ticker], { start: monthsBefore(bars.series!.stored?.first ?? bars.series!.dates[0], 120) }); close() }}><History size={14} aria-hidden />{t('下载更早的十年')}</button>
          <button type="button" className={MENU} disabled={Boolean(blocked)} title={blocked ?? t('“更新”只补新的几天；以前的价格后来改过时，用这个')} onClick={() => { void start([ticker], { again: true }); close() }}><RotateCcw size={14} aria-hidden />{t('从头再下载一遍')}</button>
          {quality?.imported && <button type="button" className={MENU} disabled={Boolean(blocked)} title={blocked} onClick={() => { close(); setReplacing(true) }}><FileX2 size={14} aria-hidden />{t('导入的换成下载的')}</button>}
          <a href={barsCsvUrl(ticker)} download className={MENU} onClick={close}><Download size={14} aria-hidden />{t('导出 CSV')}</a>
          {items.length > 1 && <BesideMenu {...{ ticker, items, close }} />}
          <button type="button" className={MENU} disabled={Boolean(blocked)} title={blocked} onClick={() => { close(); setDeleting(true) }}><Trash2 size={14} aria-hidden />{t('删掉存下的行情')}</button>
        </>
      )}
    </Popover>
  )
  return (
    <FrameBar label={t('这只股票：操作')} className={phone ? 'h-14' : undefined}>
      {!phone && steps}
      {picking ? (
        <div className={phone ? 'min-w-0 flex-1' : 'w-64 shrink-0'} onBlur={() => window.setTimeout(() => setPicking(false), 150)} onKeyDown={(event) => { if (event.key === 'Escape') setPicking(false) }}>
          <StockField desk={desk} autoFocus label={t('换一只股票')} onPick={(next, picked) => { setPicking(false); onOpen(next, picked) }} />
        </div>
      ) : (
        <button type="button" title={t('换一只股票')} onClick={() => setPicking(true)} className={cx('inline-flex min-w-0 items-center gap-1.5 whitespace-nowrap rounded-md text-table', phone ? 'flex-1 flex-wrap gap-y-0 text-left' : 'h-7 shrink-0 border border-line-input/40 bg-surface px-2 hover:border-line-input/70 hover:bg-surface-2', focusRing)}>
          {!phone && <Search size={13} aria-hidden className="shrink-0 text-fg-3" />}
          <span className={cx('truncate font-medium text-fg', phone && 'text-body')}>{name}</span>
          {name !== code && <span className={cx('text-fg-3', numeric)}>{code}</span>}
          {phone && <ChevronDown size={13} aria-hidden className="text-fg-3" />}
          {phone && last && <span className={cx('w-full truncate text-caption', old ? 'text-warn' : 'text-fg-3', numeric)}>{t('行情到 {day}', { day: last })}</span>}
        </button>
      )}
      {!phone && adjusted && <p className="min-w-0 truncate text-table text-fg-3">{t('只有导入的{kind}价格', { kind: PRICE_WORDS[adjusted] })}</p>}
      {!phone && !adjusted && last && (
        <p className={cx('min-w-0 truncate text-table text-fg-3', numeric)}>
          <span className={old ? 'text-warn' : undefined}>{t('行情到 {day}', { day: last })}</span>
          {item && space !== 'slim' && <> · {t('{count} 个交易日', { count: fmtQty(item.bars) })}{item.missing ? t('，缺 {count} 天', { count: item.missing }) : ''} · {providerText(item.source)}</>}
        </p>
      )}
      {!phone && index && <span className="whitespace-nowrap text-table text-fg-3">{INDEX_WORDS}</span>}
      {!phone && !index && problems && stored && <StateWord status={problems.status} problems={problems.problems} word={problems.word} className="text-table" />}
      {!phone && <span className="flex-1" />}
      {!phone && stored && <Button size="sm" variant={old ? 'secondary' : 'ghost'} icon={RefreshCw} disabledReason={blocked} onClick={() => void start([ticker])}>{t('更新')}</Button>}
      {more}
      {stored && <Button size={phone ? 'md' : 'sm'} variant="primary" icon={phone ? undefined : FlaskConical} disabledReason={index ? t('指数不能买卖，回测要选股票或基金') : undefined} tipAlign="end" onClick={test}>{t('用它回测')}</Button>}
      <DeleteDialog ticker={ticker} name={name} open={deleting} onClose={() => setDeleting(false)} />
      <DownloadedInstead name={name} open={replacing} busy={own.busy !== null} onClose={() => setReplacing(false)} onDo={() => void own.choose('download').then(() => setReplacing(false))} />
    </FrameBar>
  )
}

/** Beside which other stock: the stored ones, one click. */
function BesideMenu({ ticker, items, close }: { ticker: string; items: StockItem[]; close: () => void }) {
  const [open, setOpen] = useState(false)
  return (
    <>
      <button type="button" aria-expanded={open} className={MENU} onClick={() => setOpen(!open)}><GitCompareArrows size={14} aria-hidden />{t('和别的股票放在一起看')}</button>
      {open && (
        <ul className="ml-6 max-h-56 overflow-y-auto">
          {items.filter((item) => item.ticker !== ticker).map((item) => (
            <li key={item.ticker}><Link to={besidePath([ticker, item.ticker])} onClick={close} className={cx(MENU, 'h-7 text-table')}><span className="truncate">{nameOf(item)}</span><span className={cx('text-caption text-fg-3', numeric)}>{codeOf(item.ticker)}</span></Link></li>
          ))}
        </ul>
      )}
    </>
  )
}

function DeleteDialog({ ticker, name, open, onClose }: { ticker: string; name: string; open: boolean; onClose: () => void }) {
  const client = useQueryClient()
  const navigate = useNavigate()
  const [busy, setBusy] = useState(false)
  const remove = async () => {
    setBusy(true)
    try {
      await deleteCachedSymbol(ticker)
      await client.invalidateQueries({ queryKey: CATALOG_KEY })
      navigate(LIST_PATH)
      toast.success(t('已经删掉{name}的行情', { name: spaced(name) }))
    } catch (exc) {
      toast.warn(t('没有删掉：{problem}', { problem: refusal(exc).message }))
    } finally {
      setBusy(false)
    }
  }
  return (
    <Dialog
      open={open} onClose={onClose} size="sm" title={t('删掉{name}的行情？', { name: spaced(name) })}
      footer={<><Button data-autofocus onClick={onClose}>{t('取消')}</Button><Button variant="warn-outline" loading={busy} onClick={() => void remove()}>{t('删掉')}</Button></>}
    >
      <p className="text-body text-fg-2">{t('下次用到时会重新下载。自己导入的行情要重新导入。保存过的回测不受影响。')}</p>
    </Dialog>
  )
}

// -------------------------------------------------------------------------------------------------
// The page

function Body({ ticker, items, item, name, bars, quality, job, readOnlyReason, go, onWhole }: Shared) {
  const space = useSpace()
  const phone = space === 'phone'
  const tall = useTall()
  const [params, setParams] = useSearchParams()
  const { start, starting, problem } = useUpdates()
  const chart = useRef<BarsChartHandle>(null)
  const top = useRef<HTMLDivElement>(null)
  const kind = item?.kind as InstrumentKind | undefined
  const { series } = bars
  const index = item !== null && isIndex(item)
  const stored = Boolean(series?.dates.length)
  const stats = useQuery({ queryKey: statsKey(ticker), queryFn: ({ signal }) => fetchStats(ticker, signal), staleTime: 60_000, retry: false, enabled: stored })
  const doubts = useMemo(() => doubtDays(quality), [quality])
  const mine = itemOf(job, ticker)

  // Opened with the keyboard or a click, the chart has the arrows at once.
  useEffect(() => { if (stored && !phone && (document.activeElement === document.body || document.activeElement === null)) chart.current?.focus() }, [stored, ticker])

  const showDay = (day: string) => {
    chart.current?.goDay(day)
    chart.current?.focus()
    const box = top.current?.getBoundingClientRect()
    if (box && box.top < 100) top.current?.scrollIntoView({ block: 'start', behavior: window.matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' })
  }

  const rail = space === 'wide' && items.length > (item ? 1 : 0)
  const within = (content: ReactNode) => (
    <div className="flex min-w-0 gap-5">
      {rail && <StockRail items={items} ticker={ticker} onStock={go} />}
      <div className="flex min-w-0 flex-1 flex-col gap-3">{content}</div>
    </div>
  )
  if (!series) {
    // 422: there is no such code. Asking again would not help; another code does.
    if (bars.error?.status === 422) {
      return within(
        <ChartPlace>
          <SearchX size={20} aria-hidden className="mx-auto mb-2 text-fg-3" />
          <p role="alert" className="text-body font-medium text-fg">{t('没有{name}这个代码', { name: spaced(name) })}</p>
          <p className="mt-1 text-table text-fg-2">{t('看看有没有多打或少打一位。点上面的代码可以换一只，搜名字也行。')}</p>
        </ChartPlace>,
      )
    }
    return within(bars.error ? <Unreachable what={t('读不到这只股票的行情')} error={bars.error} onRetry={bars.retry} />
      : <div role="status" aria-label={t('正在读取行情')} className="flex flex-col gap-2 pt-9"><Skeleton h={chartHeight(phone, tall)} className="rounded-lg" /></div>)
  }
  if (!stored) return within(<Unstored name={name} item={mine} starting={starting !== null} problem={problem && heardHere(problem, true)} onDownload={() => void start([ticker])} note={series.note} readOnlyReason={readOnlyReason} />)

  const events = item?.events ?? series.events.length
  const differences = quality?.second_source ? quality.second_source.differences.length + quality.second_source.more : undefined
  const parts: { id: PartId; label: string; count?: number }[] = [
    { id: 'overview', label: t('概况') }, ...(index ? [] : [{ id: 'events' as const, label: t('分红和拆股'), count: events || undefined }]), { id: 'second', label: t('两处来源'), count: differences || undefined }, { id: 'days', label: t('每天的数字') },
  ]
  const part = parts.find(({ id }) => id === params.get('view'))?.id ?? 'overview'
  const digits = digitsOf(series.currency, kind)
  const setPart = (id: string) => setParams((old) => {
    const next = new URLSearchParams(old)
    if (id === 'overview') next.delete('view')
    else next.set('view', id)
    return next
  }, { replace: true })
  const block = cx(SHEET, 'flex flex-col gap-2')
  const heading = 'text-title text-fg'
  return within(
    <>
      {quality?.imported?.choose && <ImportedChoice ticker={ticker} name={name} imported={quality.imported} readOnlyReason={readOnlyReason} />}
      {quality?.imported?.volume && <VolumeUnit ticker={ticker} text={quality.imported.volume.text} readOnlyReason={readOnlyReason} />}
      <div ref={top} className="scroll-mt-14">
        <BarsChart
          key={series.currency} ref={chart} series={series} name={`${name} ${codeOf(ticker)}`} kind={kind} quality={quality} loading={bars.loading} onWhole={onWhole}
          onStock={items.length > 1 ? go : undefined}
        />
      </div>
      <div className="min-w-0">
        <Tabs items={parts} value={part} onChange={setPart} ariaLabel={t('这只股票的数据')} />
        <div role="tabpanel" aria-label={parts.find(({ id }) => id === part)!.label} className="min-w-0 pb-6 pt-3">
          {part === 'overview' && (
            <div className={cx('grid min-w-0 gap-4', space === 'wide' || space === 'mid' ? 'grid-cols-[minmax(min-content,1fr)_minmax(0,1fr)]' : 'grid-cols-1')}>
              <section className={block} aria-label={index ? t('指数的涨跌') : t('拿着它的收益')}>
                <h2 className={heading}>{index ? t('指数的涨跌') : t('拿着它的收益')}<span className="ml-3 text-caption font-normal text-fg-3">{index ? t('按点位算') : stats.data?.dividends === false ? t('没扣费用') : t('含分红，没扣费用')}</span></h2>
                {!index && [...stats.data?.notes ?? [], ...(stats.data?.dividends_note ? [stats.data.dividends_note] : [])].map((text) => <p key={text} className="text-table text-fg-2">{text}</p>)}
                {stats.data ? <><Refused stats={stats.data} /><SpanTable stats={stats.data} />{!index && <YieldLine stats={stats.data} events={series.events} />}</> : stats.isError ? <Unreachable what={t('算不出收益')} error={refusal(stats.error)} onRetry={() => void stats.refetch()} /> : <Skeleton lines={5} h={14} />}
              </section>
              <section className={block} aria-label={t('每一年')}>
                <h2 className={heading}>{t('每一年')}</h2>
                {stats.data ? <YearBars stats={stats.data} /> : !stats.isError && <Skeleton lines={5} h={14} />}
              </section>
              <section className={cx(block, (space === 'wide' || space === 'mid') && 'col-span-2')} aria-label={t('核对了什么')}>
                <h2 className={heading}>{t('核对了什么')}</h2>
                {quality ? <QualityList quality={quality} onDay={showDay} readOnlyReason={readOnlyReason} /> : <Skeleton lines={5} h={14} />}
              </section>
            </div>
          )}
          {part === 'events' && <div className={cx(SHEET, 'pt-4')}><EventsTable series={series} quality={quality} onDay={showDay} onAsk={() => void start([ticker])} blocked={readOnlyReason ?? (job?.status === 'running' || starting ? t('正在更新') : undefined)} /></div>}
          {part === 'second' && <div className={cx(SHEET, 'pt-4')}>{quality ? <SecondSource quality={quality} digits={digits} onDay={showDay} /> : <Skeleton lines={4} h={14} />}</div>}
          {part === 'days' && <BarsTable series={series} doubts={doubts} digits={digits} onDay={showDay} />}
        </div>
      </div>
    </>,
  )
}
