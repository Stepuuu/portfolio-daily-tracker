// The stored stocks: how far back and up to which day each goes, what is missing, what the checks have doubts about. What needs a look comes
// first. ↑ ↓ go through the list, Enter opens, Space ticks; ticked stocks are put beside each other or updated together.
import { useEffect, useMemo, useRef, useState, type KeyboardEvent, type ReactNode } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { Download, GitCompareArrows, RefreshCw, Upload } from 'lucide-react'
import { Button, Checkbox, DataTable, IconButton, InlineAlert, SegmentedControl, cx, focusRing, numeric, type Column } from '@/components/ui'
import type { Catalog as Answer, DataQuote, UpdateJob } from '@/features/backtest/contract'
import { FILTERS, codeOf, coverageScale, isIndex, listOrder, nameOf, sameStock, type StockFilter, type StockItem } from '@/features/backtest/bars3'
import { providerText } from '@/features/backtest/result3'
import { fmtQty } from '@/lib/format'
import { t, tc } from '@/lib/i18n'
import { useHoldings } from '../hooks'
import { BacktestFrame, FrameBar } from '../shared/BacktestFrame'
import { EmptyPlace } from '../shared/PageStates'
import { Spark } from '../records/Spark'
import { Gain } from '../result/parts'
import { digitsOf, priceText } from '../shared/chartWords'
import { StatusIcon } from '../shared/TrustPanel'
import { useQuotes, type Quotes } from './useQuotes'
import { useSpace } from '../shared/space'
import { CoverageBar, CoverageHead, inDoubt } from './CoverageBar'
import { OldSeries } from './OldSeries'
import { INDEX_WORDS, StateWord } from './StateWord'
import { StockField } from './StockField'
import { MOST_BESIDE, besidePath, stockPath } from './paths'
import { itemOf, useUpdates } from './updates'

export interface CatalogProps {
  answer: Answer
  desk: boolean
  job: UpdateJob | null
  readOnlyReason?: string
  /** The stock last looked at: the list opens on it. */
  opened: string | null
  /** A code that is not stored: it is downloaded and opened. */
  onAdd: (ticker: string, name: string | null) => void
  onImport: () => void
  /** The line about an update, and other notes. */
  notes?: ReactNode
}

type Shared = Pick<CatalogProps, 'desk' | 'job' | 'readOnlyReason' | 'onAdd' | 'onImport' | 'opened'> & {
  items: StockItem[]
  filter: StockFilter
  setFilter: (filter: StockFilter) => void
  ticked: string[]
  setTicked: (tickers: string[]) => void
  /** Stocks an earlier version stored in another way, to be downloaded again. */
  again: number
  /** Why nothing can be updated now. */
  blocked?: string
}

export function Catalog({ answer, notes, ...rest }: CatalogProps) {
  const { starting } = useUpdates()
  const [filter, setFilter] = useState<StockFilter>('all')
  const [ticked, setTicked] = useState<string[]>([])
  const items = useMemo(() => listOrder(answer.items), [answer.items])
  useEffect(() => { if (filter !== 'all' && !items.some(FILTERS[filter])) setFilter('all') }, [items])
  const busy = rest.job?.status === 'running' || starting !== null
  const { old = [], old_note: note } = answer
  const shared: Shared = { ...rest, items, again: note?.again ?? 0, filter, setFilter, ticked, setTicked, blocked: rest.readOnlyReason ?? (busy ? t('正在更新') : undefined) }
  return (
    <BacktestFrame place="data" className="gap-0 pt-0" bar={<CatalogBar {...shared} />}>
      <h1 className="sr-only">{t('看数据')}</h1>
      <div className="flex flex-col gap-2 py-3 empty:hidden">
        {notes}
        {note && <OldSeries note={note} old={old} blocked={shared.blocked} readOnlyReason={rest.readOnlyReason} />}
        {answer.unasked_note && <Unasked note={answer.unasked_note} blocked={shared.blocked} />}
      </div>
      {(items.length > 0 || !shared.again) && <StockTable {...shared} />}
    </BacktestFrame>
  )
}

/** Stocks whose dividends nobody asked for yet: said once over the list, with the button that asks for all of them. */
function Unasked({ note, blocked }: { note: NonNullable<Answer['unasked_note']>; blocked?: string }) {
  const { start } = useUpdates()
  return (
    <div data-unasked="">
      <InlineAlert action={<Button size="sm" disabledReason={blocked} tipAlign="end" onClick={() => void start('unasked')}>{t('现在去问')}</Button>}>{note.text}</InlineAlert>
    </div>
  )
}

function CatalogBar({ items, again, filter, setFilter, ticked, setTicked, desk, blocked, readOnlyReason, onAdd, onImport }: Shared) {
  const phone = useSpace() === 'phone'
  const navigate = useNavigate()
  const { start } = useUpdates()
  const count = (id: StockFilter) => items.filter(FILTERS[id]).length
  const name = (ticker: string) => nameOf(items.find((item) => item.ticker === ticker) ?? { ticker, name: null })
  if (ticked.length) {
    return (
      <FrameBar label={t('选中的股票')}>
        <p className={cx('min-w-0 flex-1 truncate text-table text-fg', numeric)}>
          {t('选中 {count} 只', { count: ticked.length })}{!phone && <span className="text-fg-3">{t('：')}{ticked.map(name).join(t('、'))}</span>}
        </p>
        <Button size="sm" variant="ghost" onClick={() => setTicked([])}>{t('取消')}</Button>
        <Button size="sm" icon={phone ? undefined : RefreshCw} disabledReason={blocked} onClick={() => { void start(ticked); setTicked([]) }}>{t('更新')}</Button>
        <Button
          size="sm" variant="primary" icon={phone ? undefined : GitCompareArrows} tipAlign="end" onClick={() => navigate(besidePath(ticked))}
          disabledReason={ticked.length < 2 ? t('再选一只') : ticked.length > MOST_BESIDE ? t('最多 {count} 只', { count: MOST_BESIDE }) : undefined}
        >
          {t('放在一起看')}
        </Button>
      </FrameBar>
    )
  }
  const filters: { value: StockFilter; label: string }[] = [
    { value: 'all', label: t('全部 {count}', { count: items.length }) }, { value: 'doubt', label: t('有疑问 {count}', { count: count('doubt') }) }, { value: 'old', label: t('不是最新 {count}', { count: count('old') }) },
  ]
  return (
    <FrameBar label={t('存过的行情：操作')}>
      <div className={phone ? 'min-w-0 flex-1' : 'w-72 shrink-0'}>
        <StockField
          desk={desk} label={t('看一只股票')} placeholder={readOnlyReason ? t('代码或名称') : t('代码或名称，没有的会下载')}
          onPick={(ticker, picked) => {
            const stored = items.find((item) => sameStock(item.ticker, ticker))
            if (stored) navigate(stockPath(stored.ticker))
            else onAdd(ticker, picked)
          }}
        />
      </div>
      {!phone && items.length > 0 && (
        <SegmentedControl<StockFilter> size="sm" ariaLabel={t('列出哪些')} value={filter} onChange={setFilter} options={filters.filter(({ value }) => value === 'all' || count(value) > 0)} />
      )}
      {!phone && <span className="flex-1" />}
      {phone ? <IconButton icon={Upload} size="sm" label={t('导入 CSV')} tipSide="bottom" tipAlign="end" disabledReason={readOnlyReason} onClick={onImport} />
        : <Button size="sm" variant="ghost" icon={Upload} disabledReason={readOnlyReason} onClick={onImport}>{t('导入 CSV')}</Button>}
      {(items.length > 0 || again > 0) && <Button size="sm" icon={phone ? undefined : RefreshCw} tipAlign="end" disabledReason={blocked} onClick={() => void start('all')}>{t('全部更新')}</Button>}
    </FrameBar>
  )
}

const EXAMPLES = [{ ticker: 'SHA:600519', name: t('贵州茅台') }, { ticker: 'SHA:510300', name: t('沪深300ETF') }, { ticker: 'HKG:00700', name: t('腾讯控股') }, { ticker: 'NASDAQ:AAPL', name: t('苹果') }]

/** The last stored day, or what happens to the stock in the running update. */
function LastDay({ job, item }: { job: UpdateJob | null; item: StockItem }) {
  const moving = job?.status === 'running' ? itemOf(job, item.ticker) : null
  if (moving?.status === 'running') return <span className="inline-flex items-center gap-1.5 text-fg-2"><StatusIcon status="running" />{t('正在更新')}</span>
  if (moving?.status === 'waiting' && moving.message === null) return <span className="text-fg-3">{t('排队')}</span>
  const old = FILTERS.old(item)
  return <span className={old ? 'text-warn' : undefined} title={old ? t('后面还有交易日没有存') : undefined}>{item.last}</span>
}

/** Nothing stored yet: what the person holds, or a well-known stock, is one click away. */
function Starters({ desk, blocked, onAdd }: Pick<Shared, 'desk' | 'blocked' | 'onAdd'>) {
  const { usable } = useHoldings(desk)
  const { start } = useUpdates()
  return (
    <div className="flex flex-col items-center gap-3">
      {usable.length > 0 && <Button variant="primary" icon={Download} disabledReason={blocked} onClick={() => void start(usable.map(({ ticker }) => ticker))}>{t('存下我的持仓（{count} 只）', { count: usable.length })}</Button>}
      <p className="flex flex-wrap items-center justify-center gap-1.5 text-table text-fg-3">
        {t('或者先看一只')}
        {EXAMPLES.map(({ ticker, name }) => <Button key={ticker} size="sm" disabledReason={blocked} onClick={() => onAdd(ticker, name)}>{name}</Button>)}
      </p>
    </div>
  )
}

/** The close as traded, in the places its market writes. */
function Close({ item, quotes }: { item: StockItem; quotes: Quotes }) {
  const close = quotes.get(item.ticker)?.close
  return <span className={close ? 'text-fg' : 'text-fg-3'}>{priceText(close, digitsOf(MONEY[item.market], item.kind))}</span>
}

/** The year behind the last day; without its dividends when nobody asked for them, and then it says so. */
function YearGain({ quote }: { quote: DataQuote | undefined }) {
  const gain = <Gain value={quote?.year} />
  if (quote?.problem) return <span title={quote.problem}>{gain}<span className="sr-only">{quote.problem}</span></span>
  return quote?.dividends === false && quote.year !== null ? <span title={t('不含分红：还没有问过')}>{gain}<span aria-label={t('不含分红：还没有问过')} className="text-fg-3">*</span></span> : gain
}

const MONEY = { CN: 'CNY', HK: 'HKD', US: 'USD' } as const

function StockTable({ items, filter, ticked, setTicked, job, blocked, opened, desk, onAdd }: Shared) {
  const phone = useSpace() === 'phone'
  const navigate = useNavigate()
  const { start } = useUpdates()
  const box = useRef<HTMLDivElement>(null)
  const scale = useMemo(() => coverageScale(items), [items])
  useEffect(() => {
    if (opened) box.current?.querySelector<HTMLElement>(`[data-stock="${CSS.escape(opened)}"]`)?.focus()
  }, [])
  const quotes = useQuotes(items)
  if (!items.length || !scale) return <div className="-mx-4 bg-surface md:-mx-6"><EmptyPlace id="data" action={<Starters {...{ desk, blocked, onAdd }} />} /></div>

  const tick = (ticker: string) => setTicked(ticked.includes(ticker) ? ticked.filter((item) => item !== ticker) : [...ticked, ticker])
  const onKeyDown = (event: KeyboardEvent<HTMLDivElement>) => {
    const links = [...box.current?.querySelectorAll<HTMLElement>('[data-stock]') ?? []]
    const at = links.findIndex((link) => link === document.activeElement)
    if (at < 0 || event.metaKey || event.ctrlKey || event.altKey) return
    const to = { ArrowDown: at + 1, ArrowUp: at - 1, Home: 0, End: links.length - 1 }[event.key]
    if (event.key !== ' ' && to === undefined) return
    event.preventDefault()
    if (to === undefined) tick(links[at].dataset.stock!)
    else links[Math.max(0, Math.min(links.length - 1, to))]?.focus()
  }

  const name = (item: StockItem) => (
    <Link to={stockPath(item.ticker)} data-stock={item.ticker} className={cx('inline-flex min-w-0 max-w-full items-baseline gap-2 rounded-sm hover:underline', focusRing)}>
      <span className="truncate font-medium text-fg">{nameOf(item)}</span>
      {item.name && <span className={cx('shrink-0 text-fg-3', numeric)}>{codeOf(item.ticker)}</span>}
    </Link>
  )
  const box_ = (item: StockItem) => <span className="flex h-5 items-center"><Checkbox checked={ticked.includes(item.ticker)} onChange={() => tick(item.ticker)} tabIndex={-1} aria-label={t('选中 {name}', { name: nameOf(item) })} /></span>
  const refresh = (item: StockItem) => (
    <IconButton icon={RefreshCw} size="sm" tipAlign="end" label={t('更新{name}', { name: nameOf(item) })} disabledReason={blocked} onClick={() => void start([item.ticker])} className="text-fg-3" />
  )
  const unknown = <span className="text-fg-3" title={t('不知道那几年交易所哪些天开市')}>—</span>
  const asIndex = <span className="text-fg-3" title={t('回测时用来对比，自己不能买卖')}>{INDEX_WORDS}</span>
  const state = (item: StockItem) => (item.choose
    ? <span className="inline-flex items-center gap-1.5 whitespace-nowrap font-medium text-fg" title={t('你导入的行情和下载的不一样')}><StatusIcon status="warn" />{t('要你选一份')}</span> : <StateWord {...item} quiet />)
  const columns: Column<StockItem>[] = [
    { key: 'tick', header: <span className="sr-only">{t('选中')}</span>, label: t('选中'), width: 44, render: box_ },
    { key: 'name', header: t('股票'), width: '19%', render: name, sortValue: nameOf },
    { key: 'course', header: t('近一年'), label: t('近一年的走势'), hideUnder: 980, width: 100, render: (item) => <Spark values={quotes.get(item.ticker)?.spark} width={76} /> },
    { key: 'close', header: t('收盘价'), numeric: true, render: (item) => <Close item={item} quotes={quotes} /> },
    { key: 'change', header: t('涨跌'), numeric: true, render: (item) => <Gain value={quotes.get(item.ticker)?.change} />, sortValue: (item) => quotes.get(item.ticker)?.change ?? null },
    { key: 'year', header: t('一年收益'), numeric: true, hideUnder: 760, render: (item) => <YearGain quote={quotes.get(item.ticker)} />, sortValue: (item) => quotes.get(item.ticker)?.year ?? null },
    { key: 'coverage', header: <CoverageHead scale={scale} />, label: t('存了哪些日子'), width: '21%', hideUnder: 860, render: (item) => <CoverageBar item={item} scale={scale} /> },
    { key: 'last', header: t('最后一天'), numeric: true, render: (item) => <LastDay job={job} item={item} />, sortValue: (item) => item.last },
    { key: 'bars', header: t('交易日'), numeric: true, hideUnder: 1180, render: (item) => fmtQty(item.bars), sortValue: (item) => item.bars },
    { key: 'missing', header: tc('days', '缺'), numeric: true, sortValue: (item) => item.missing, render: (item) => (item.missing === null ? unknown : <span className={inDoubt(item) ? 'text-warn' : item.missing ? 'text-fg-2' : 'text-fg-3'}>{item.missing}</span>) },
    { key: 'events', header: t('分红和拆股'), numeric: true, hideUnder: 1360, render: (item) => item.events ?? <span className="text-fg-3" title={t('还没有问过这只股票的分红和拆股。')}>—</span>, sortValue: (item) => item.events },
    { key: 'state', header: t('检查'), render: (item) => (isIndex(item) ? asIndex : state(item)), sortValue: (item) => ({ bad: 0, warn: 1 } as Record<string, number>)[item.status] ?? 2 },
    { key: 'source', header: t('来源'), hideUnder: 1460, render: (item) => <span className="text-fg-3">{providerText(item.source)}</span> },
    { key: 'update', header: <span className="sr-only">{t('更新')}</span>, label: t('更新'), width: 60, align: 'right', render: refresh },
  ]
  const card = (item: StockItem) => (
    <div className="flex min-w-0 items-start gap-3">
      {box_(item)}
      <div className="flex min-w-0 flex-1 flex-col gap-2">
        <div className="flex min-w-0 items-baseline justify-between gap-3">
          {name(item)}
          <span className={cx('flex shrink-0 items-baseline gap-2 text-table', numeric)}><Close item={item} quotes={quotes} /><Gain value={quotes.get(item.ticker)?.change} /></span>
        </div>
        <CoverageBar item={item} scale={scale} />
        <p className={cx('flex justify-between gap-2 text-caption text-fg-3', numeric)}>
          {isIndex(item) ? asIndex : item.choose || item.word || item.status === 'warn' || item.status === 'bad' ? state(item) : <span>{item.first}</span>}<span>{t('{count} 天', { count: fmtQty(item.bars) })}{item.missing ? t('，缺 {count} 天', { count: item.missing }) : ''}</span><span className="text-fg-2"><LastDay job={job} item={item} /></span>
        </p>
      </div>
    </div>
  )
  return (
    <>
      <div ref={box} onKeyDown={onKeyDown} className="-mx-4 min-w-0 overflow-clip border-b border-line bg-surface [--sticky-top:44px] md:-mx-6 md:[&_tr>*:first-child]:pl-6 md:[&_tr>*:last-child]:pr-6">
        <DataTable
          caption={t('存过的行情')} columns={columns} rows={items.filter(FILTERS[filter])} rowKey={(item) => item.ticker} mobile="cards" card={card}
          onRowClick={(item) => navigate(stockPath(item.ticker))} rowClassName={(item) => (ticked.includes(item.ticker) ? 'bg-accent/10' : undefined)}
        />
      </div>
      {items.length > 1 && !phone && <p className="py-2 text-caption text-fg-3">{t('↑ ↓ 选一只，回车打开，空格勾选。灰条是存下的日子，断开的地方没有行情，橙色的要留意。')}</p>}
    </>
  )
}
