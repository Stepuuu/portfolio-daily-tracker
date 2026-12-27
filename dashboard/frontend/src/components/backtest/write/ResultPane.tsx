// What came out of the last try, beside the text that made it: the figures with holding and with the version before, one sentence on how far they can
// be believed, and the chart. While a new one is made, or when it fails, the last good result stays, dimmed, and says so.
import { useMemo, useState, type ReactNode } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { AlertTriangle, ArrowRight, Loader2 } from 'lucide-react'
import { Button, cx, focusRing, numeric } from '@/components/ui'
import { focusRingInset } from '@/components/ui/cx'
import { fmtNumber, fmtPct, toneOf } from '@/lib/format'
import { pnlTextClass } from '@/lib/pnlColor'
import { codeOf, sameStock } from '@/features/backtest/bars3'
import type { Catalog, CoreRow, Note, RunResult3 } from '@/features/backtest/contract'
import { withFix } from '@/features/backtest/form3'
import { runPath } from '@/features/backtest/model'
import { comparedLabels, comparedSeries, levelsOf, notesOf } from '@/features/backtest/result3'
import { stockTitle } from '@/features/backtest/run3'
import { CATALOG_KEY, fetchCatalog, fetchUpdate, refusal, startUpdate, updateKey } from '@/services/backtest'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { t, tc } from '@/lib/i18n'
import { stockPath } from '../data/paths'
import { LinkedChart } from '../shared/LinkedChart'
import { ChartPlace, NoBars, NoTradesNote, Unreachable } from '../shared/PageStates'
import { placeText } from '../shared/ProblemNote'
import { ResultSkeleton, RunFailed, RunLine } from '../shared/RunState'
import { SpaceFixed } from '../shared/space'
import { StockField } from '../shared/RunFields'
import type { Writer } from './useWriter'
import { inShort } from './whatChanged'

export interface ResultPaneProps {
  writer: Writer
  working: boolean
  phone: boolean
  selected: number | null
  onSelect: (no: number | null) => void
  onChecks: () => void
  onLine: (line: number) => void
  onProblems: () => void
}

const NONE = '—'
// exact-ok: two places for reading; the full result keeps every digit
const pct = (value: number | null, signed = false) => (value === null ? NONE : fmtPct(value, { ratio: true, digits: 2, signed })) // exact-ok: as above
const share = (value: number | null) => (value === null ? NONE : fmtPct(value, { ratio: true, digits: 0 })) // exact-ok: as above
const ratio = (value: number | null) => (value === null ? NONE : fmtNumber(value, { digits: 2 })) // exact-ok: as above

export function ResultPane({ writer, working, phone, selected, onSelect, onChecks, onLine, onProblems }: ResultPaneProps) {
  const { control, run, shown, live, stale, before, startProblem, runProblem, work, outdated } = writer
  const [overlay, setOverlay] = useState(false)
  const navigate = useNavigate()
  const series = useMemo(() => shown && comparedSeries(shown), [shown])
  const levels = useMemo(() => (shown ? levelsOf(shown) : undefined), [shown])
  const failed = !working && (run.phase === 'failed' || run.phase === 'cancelled') && run.snapshot
  const own = failed && run.snapshot?.error?.code === 'strategy'
  const note = control.before?.notes.find(({ status }) => status === 'bad') ?? null
  const fixed = note?.fix ? withFix(control.form, note.fix.set) : null
  const said = control.errors.start ?? control.errors.end ?? control.errors.capital ?? startProblem
  if (writer.finding && !shown) return <div className="p-4"><ResultSkeleton /></div>
  if (!control.form.ticker) return <NoStock writer={writer} />
  return (
    <SpaceFixed value={phone ? 'phone' : 'slim'}>
      <div className="flex min-w-0 flex-col">
        {(said || (note && shown)) && !working && (
          <Line action={!said && note?.fix && fixed && <Button size="sm" onClick={() => control.set(fixed)}>{note.fix.label}</Button>}>{said ?? note?.text}</Line>
        )}
        {own && runProblem && (
          <Line
            stopped action={runProblem.line !== null && work?.kind === 'code' ? <Button size="sm" onClick={() => onLine(runProblem.line!)}>{t('去第 {line} 行', { line: runProblem.line })}</Button> : <Button size="sm" onClick={onProblems}>{t('看原因')}</Button>}
          >
            <strong className="font-medium">{placeText(runProblem) && t('{title}：', { title: placeText(runProblem) })}</strong>{runProblem.message}
          </Line>
        )}
        {failed && !(own && runProblem) && (
          <div className="p-4 pb-0"><RunFailed snapshot={run.snapshot!} onRetry={control.run} onData={() => navigate(stockPath(control.form.ticker))} onFix={(fix) => { const next = withFix(control.form, fix.set); if (next) { control.set(next); control.run() } }} /></div>
        )}
        {run.phase === 'unreachable' && run.error && <div className="p-4 pb-0"><Unreachable error={run.error} what={t('读不到这次试跑')} onRetry={run.retry} /></div>}
        {shown && live && !stale && run.snapshot?.save_note && (
          <Line action={<Button size="sm" loading={writer.keeping} disabledReason={writer.readOnlyReason} tipAlign="end" onClick={writer.keep}>{t('再存一次')}</Button>}>{run.snapshot.save_note}</Line>
        )}
        {shown && live && !stale && !working && outdated && (
          <Line quiet action={<Button size="sm" onClick={() => control.run()}>{t('再跑一次')}</Button>}>
            {outdated.why === 'changed' ? (outdated.days === null ? t('存着的行情换过，和当时用的不一样。') : t('存着的行情换过，有 {count} 天和当时用的不一样。', { count: outdated.days }))
              : outdated.stored ? t('这是算到 {day} 的结果，行情已经到 {last}。', { day: outdated.day, last: outdated.stored }) : t('这是算到 {day} 的结果，后面几天的行情还没有下载。', { day: outdated.day })}
          </Line>
        )}
        {shown ? (
          <section
            aria-label={live && !stale ? t('试跑结果') : t('上一次的结果')} aria-busy={working || undefined} data-before={live ? undefined : ''}
            className={cx('flex min-w-0 flex-col transition-opacity motion-reduce:transition-none', !live && 'opacity-60')}
          >
            <Head writer={writer} result={shown} stale={stale && !working} failed={Boolean(failed)} />
            <Figures result={shown} before={before} changes={live && !stale ? writer.changes : null} overlay={overlay} onOverlay={() => setOverlay(!overlay)} phone={phone} />
            {(live || shown.trust.verdict !== 'running') && <Verdict result={shown} onChecks={onChecks} />}
            {shown.core.strategy.total_return === null && shown.trades.length === 0 && (
              <div className="px-4 pb-3"><NoTradesNote conditions={shown.conditions} unfilled={shown.unfilled.length} /></div>
            )}
            <div className="px-4 pb-3">
              <LinkedChart
                input={series!} name={stockTitle(shown.facts)} currency={shown.currency} trades={shown.trades} events={shown.events} unfilled={shown.unfilled} selected={selected} onSelect={onSelect}
                levels={levels} labels={comparedLabels(shown.core)} previous={overlay && before ? { title: t('改之前'), series: before.series } : null}
              />
            </div>
          </section>
        ) : working ? <div className="p-4"><RunLine snapshot={run.snapshot} framed /></div>
          : run.phase === 'loading' || writer.soon ? <div className="p-4"><ResultSkeleton /></div>
            : failed ? null : <NotYet writer={writer} note={note} onFix={fixed && (() => control.set(fixed))} />}
      </div>
    </SpaceFixed>
  )
}

/** One line over the result: what is in the way, and what to do. */
function Line({ children, action, stopped = false, quiet = false }: { children: ReactNode; action: ReactNode; stopped?: boolean; quiet?: boolean }) {
  return (
    <div role={quiet ? 'status' : 'alert'} data-run-stopped={stopped ? '' : undefined} className={cx('flex items-start gap-2 py-1.5 pl-4 pr-3 text-table text-fg', quiet ? 'bg-surface-2' : 'bg-warn/10')}>
      {!quiet && <AlertTriangle size={14} aria-hidden className="mt-1 shrink-0 text-warn" />}
      <p className="min-w-0 flex-1 py-0.5">{children}</p>
      {action && <span className="shrink-0">{action}</span>}
    </div>
  )
}

/** The days it is about, whether it is kept, and the way to the whole result. */
function Head({ writer, result, stale, failed }: { writer: Writer; result: RunResult3; stale: boolean; failed: boolean }) {
  const { live, kept, keeping, keep, readOnlyReason } = writer
  const { series, facts } = result
  const from = series.dates[series.window] ?? series.dates[0]
  const to = series.dates[series.dates.length - 1]
  const old = stale || failed || !live
  return (
    <div className="flex h-9 min-w-0 items-center gap-3 px-4 text-caption text-fg-3 coarse:h-11">
      <p className={cx('min-w-0 flex-1 truncate', numeric)}>
        {old ? <span className="text-fg-2">{t('这是改动以前的结果')}</span> : <>{stockTitle(facts)} · {t('{from} 至 {to}', { from, to })}</>}
      </p>
      {!old && kept === true && <Link to="/backtest/runs" data-kept="" title={t('这次试跑已经在“记录”里，明天还能找到。')} className={cx('shrink-0 rounded-sm hover:text-fg-2 hover:underline', focusRing)}>{t('已存进记录')}</Link>}
      {!old && kept === false && !writer.run.snapshot?.save_note && <Button size="sm" variant="ghost" loading={keeping} disabledReason={readOnlyReason} title={t('没保存的策略，试跑的结果不会自己留下。点一下，把这一次存进“记录”。')} onClick={keep} className="-mx-1 shrink-0">{t('存进记录')}</Button>}
      <Link to={runPath(result.run_id)} className={cx('inline-flex shrink-0 items-center gap-1 rounded-sm text-table text-accent hover:underline', focusRing)}>{t('完整结果')}<ArrowRight size={13} aria-hidden /></Link>
    </div>
  )
}

const COLUMNS: { head: string; says?: string; cell: (row: CoreRow) => { text: string; more?: string; tone?: boolean }; phone?: false }[] = [
  { head: tc('core', '收益'), cell: (row) => ({ text: pct(row.total_return, true), tone: true }) },
  { head: tc('core', '最大回撤'), cell: (row) => ({ text: pct(row.max_drawdown) }) },
  { head: tc('core', '夏普'), cell: (row) => ({ text: ratio(row.sharpe) }) },
  { head: tc('chart', '仓位'), says: t('平均有多少钱在股票里。不在场的钱不涨也不跌。'), cell: (row) => ({ text: share(row.exposure) }), phone: false },
  { head: tc('short', '笔数 · 胜率'), says: t('做完了几笔，赚钱的占多少。笔数少的时候，胜率说明不了什么。'), cell: (row) => ({ text: row.closed_trades === null ? NONE : String(row.closed_trades), more: row.win_rate === null ? undefined : share(row.win_rate) }) },
]

/** The strategy, the same strategy before the last change, and holding: three rows of the same columns. */
function Figures({ result, before, changes, overlay, onOverlay, phone }: { result: RunResult3; before: RunResult3 | null; changes: Writer['changes']; overlay: boolean; onOverlay: () => void; phone: boolean }) {
  const { core } = result
  const columns = phone ? COLUMNS.filter((column) => column.phone !== false) : COLUMNS
  const rows: { id: string; label: string; row: CoreRow }[] = [
    { id: 'strategy', label: core.strategy.label, row: core.strategy },
    ...(before ? [{ id: 'before', label: t('改之前'), row: before.core.strategy }] : []),
    ...(core.hold ? [{ id: 'hold', label: core.hold.label, row: core.hold }] : []),
    ...(core.stock ? [{ id: 'stock', label: core.stock.label, row: core.stock }] : []),
  ]
  const missing = core.strategy.total_return === null ? null : core.strategy.sharpe === null ? core.strategy.missing.sharpe : null
  return (
    <div className="px-4 pb-2">
      <table data-core-table="" className={cx('w-full whitespace-nowrap text-table', numeric)}>
        <caption className="sr-only">{t('这次试跑、改之前和一直持有')}</caption>
        <thead>
          <tr className="h-6 text-caption text-fg-3">
            <th scope="col" className="text-left font-normal"><span className="sr-only">{t('比较的对象')}</span></th>
            {columns.map(({ head, says }) => <th key={head} scope="col" title={says} className="pl-3 text-right font-normal">{head}</th>)}
          </tr>
        </thead>
        <tbody>
          {rows.map(({ id, label, row }) => {
            const strong = id === 'strategy'
            return (
              <tr key={id} data-core={id} className={cx('h-[26px] border-t border-line', strong && 'font-medium')}>
                <th scope="row" title={label} className={cx('w-full max-w-0 truncate text-left', strong ? 'font-medium text-fg' : 'font-normal text-fg-2')}>
                  {id === 'before' ? (
                    <button type="button" aria-pressed={overlay} onClick={onOverlay} title={t('点一下，把改之前的净值画到图上')} className={cx('-ml-1.5 inline-flex h-[22px] items-center gap-1.5 rounded px-1.5 hover:bg-fg/[.06] hover:text-fg', overlay && 'bg-fg/[.08] text-fg', focusRingInset)}>
                      {label}<svg aria-hidden width={12} height={8}><line x1={0} x2={12} y1={4} y2={4} strokeWidth={2} className="stroke-chart-2" /></svg>
                    </button>
                  ) : label}
                </th>
                {columns.map(({ head, cell }) => {
                  const { text, more, tone } = cell(row)
                  return <td key={head} className={cx('pl-3 text-right', text === NONE ? 'text-fg-3' : tone ? pnlTextClass(toneOf(text)) : strong ? 'text-fg' : 'text-fg-2')}>{text}{rows.some((other) => cell(other.row).more) && <span className="ml-1.5 inline-block min-w-[2.25rem] font-normal text-fg-3">{more}</span>}</td>
                })}
              </tr>
            )
          })}
        </tbody>
      </table>
      {notesOf(result).map((note) => <p key={note} data-note="" title={note} className="mt-1 flex gap-1.5 text-caption text-fg-2"><AlertTriangle size={12} aria-hidden className="mt-0.5 shrink-0 text-warn" /><span>{note}</span></p>)}
      {missing && <p className="mt-1 truncate text-caption text-fg-3">{t('{names}：{reason}', { names: tc('core', '夏普'), reason: missing })}</p>}
      {changes && (
        <p data-changes="" className={cx('mt-1 text-caption text-fg-2', numeric)}>
          {changes.same ? t('改了：{what}。数字没有变。', { what: inShort(changes.parts) }) : before || changes.total_return === null ? t('改了：{what}。', { what: inShort(changes.parts) })
            : t('上一次的收益是 {value}。改了：{what}。', { value: pct(changes.total_return, true), what: inShort(changes.parts) })}
        </p>
      )}
    </div>
  )
}

/** The first thing to know about the figures, in full; the checks behind it are one click away. */
function Verdict({ result, onChecks }: { result: RunResult3; onChecks: () => void }) {
  const { verdict, title, text } = result.trust
  const Icon = verdict === 'running' ? Loader2 : verdict === 'ok' ? null : AlertTriangle
  return (
    <button type="button" data-verdict={verdict} onClick={onChecks} title={t('看每一项检查')} className={cx('mx-4 mb-2 rounded-sm text-left text-table text-fg-2 hover:text-fg', focusRing)}>
      {Icon && <Icon size={13} aria-hidden className={cx('mr-1 inline-block align-[-2px]', verdict === 'running' ? 'animate-spin text-fg-2 motion-reduce:animate-none' : 'text-warn')} />}
      <strong className="font-medium text-fg">{t('{title}：', { title })}</strong>{text}
    </button>
  )
}

const KNOWN = [{ ticker: 'SHA:600519', name: t('贵州茅台') }, { ticker: 'SHA:510300', name: t('沪深300ETF') }, { ticker: 'HKG:00700', name: t('腾讯控股') }, { ticker: 'NASDAQ:AAPL', name: t('苹果') }]
const OFFERED = 4

/** Stocks to begin with: those whose prices are here, which run at once, then some that everybody knows. The demo has only its own. */
function offered(catalog: Catalog | undefined, last: string | null): { ticker: string; name: string | null }[] {
  if (!catalog) return []
  const here = catalog.items.filter(({ kind }) => kind !== 'index').map(({ ticker, name }) => ({ ticker, name }))
  const more = catalog.kept ? KNOWN.filter(({ ticker, name }) => !here.some((stock) => sameStock(stock.ticker, ticker) || stock.name === name)) : []
  const all = [...here, ...more]
  // The one it was tried on last comes first.
  return [...all.filter(({ ticker }) => last !== null && sameStock(ticker, last)), ...all.filter(({ ticker }) => last === null || !sameStock(ticker, last))].slice(0, OFFERED)
}

function NoStock({ writer }: { writer: Writer }) {
  const { control } = writer
  const catalog = useQuery({ queryKey: CATALOG_KEY, queryFn: ({ signal }) => fetchCatalog(signal), staleTime: 30_000 })
  const stocks = catalog.isError ? KNOWN : offered(catalog.data, writer.lastTicker)
  return (
    <div className="mx-auto flex w-full max-w-sm flex-col gap-3 px-4 py-16">
      <p className="text-body font-medium text-fg">{t('在哪只股票上试？')}</p>
      <StockField control={control} />
      {stocks.length > 0 && (
        <p className="flex flex-wrap items-center gap-1.5 text-table text-fg-3">
          {t('比如')}
          {stocks.map((stock) => <Button key={stock.ticker} size="sm" onClick={() => control.set({ ticker: stock.ticker, name: stock.name })}>{stock.name ?? codeOf(stock.ticker)}</Button>)}
        </p>
      )}
    </div>
  )
}

/** A stock, and no result yet: its bars are missing, or nobody has asked. */
function NotYet({ writer, note, onFix }: { writer: Writer; note: Note | null; onFix: (() => void) | null }) {
  const { control, work, codeAllowed, read, readOnlyReason } = writer
  const client = useQueryClient()
  const name = control.form.name ?? control.form.ticker.split(':')[1] ?? control.form.ticker
  const start = useMutation({ mutationFn: () => startUpdate([control.form.ticker]) })
  const id = start.data?.id ?? null
  const job = useQuery({ queryKey: updateKey(id ?? ''), queryFn: ({ signal }) => fetchUpdate(id!, signal), enabled: id !== null, refetchInterval: ({ state }) => {
    if (state.data && state.data.status !== 'running') { void client.invalidateQueries({ queryKey: ['backtest', 'preflight'] }); return false }
    return 700
  } })
  const closed = work?.kind === 'code' && !codeAllowed
  if (control.before?.data.state === 'missing' && !closed) {
    return <div className="p-4"><NoBars name={name} onRun={control.run} onDownload={() => start.mutate()} job={job.data ?? start.data ?? null} readOnlyReason={readOnlyReason} />{start.isError && <p role="alert" className="pt-2 text-table text-warn">{refusal(start.error).message}</p>}</div>
  }
  if (note && !closed) {
    return (
      <div className="p-4">
        <ChartPlace>
          <AlertTriangle size={20} aria-hidden className="mx-auto mb-2 text-warn" />
          <p role="alert" className="text-body text-fg">{note.text}</p>
          {note.fix && onFix && <Button variant="primary" className="mt-4" onClick={onFix}>{note.fix.label}</Button>}
        </ChartPlace>
      </div>
    )
  }
  return (
    <div className="p-4">
      <ChartPlace>
        <p className="text-body font-medium text-fg">{closed ? t('这段代码现在不能运行') : read && !read.spec ? t('填好以后，结果会出现在这里') : t('还没有结果')}</p>
        <p className="mt-1 text-table text-fg-3">{closed ? t('可以先用左边的规则模板。') : t('在 {name} 上试跑一次，看看买卖点和收益。', { name })}</p>
        {!closed && <Button variant="primary" className="mt-4" loading={control.starting} disabledReason={control.blocked ?? undefined} onClick={() => control.run()}>{t('试跑')}</Button>}
      </ChartPlace>
    </div>
  )
}
