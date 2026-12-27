// 比方法: the same stocks, days and capital with several methods, each a run of its own that can be opened. One stock: their lines on one
// chart and their figures. Several: a table of stocks and methods. Holding the stock, and the same money in it every day, always stand beside.
import { useEffect, useMemo, useState } from 'react'
import { Link, useSearchParams, useNavigate } from 'react-router-dom'
import { Play, Square } from 'lucide-react'
import { Button, InlineAlert, cx, focusRing, numeric } from '@/components/ui'
import type { CoreRow } from '@/features/backtest/contract'
import { useDraft } from '@/features/backtest/draft'
import { codeOf } from '@/features/backtest/bars3'
import {
  apart, cellKey, checkMethods, firstMethods, methodsPath, methodsTitle, overStocks, readMethods, type MethodCell, type MethodCells, type MethodFigures, type MethodsForm,
} from '@/features/backtest/methods3'
import { runPath } from '@/features/backtest/model'
import { MAX_TICKERS, alongFrom } from '@/features/backtest/search3'
import { currencyFor } from '@/features/backtest/form3'
import { axisRatio, fmtNumber, fmtPct, toneOf } from '@/lib/format'
import { pnlTextClass } from '@/lib/pnlColor'
import { t, tc } from '@/lib/i18n'
import { ONE_LINE } from '../data/BarsReadout'
import { TimeChart } from '../data/TimeChart'
import type { TimeScene } from '../data/timeEngine'
import { useKeptPress } from '../hooks'
import { BacktestFrame } from '../shared/BacktestFrame'
import { LookKey } from '../shared/ChartReadout'
import { StatusIcon } from '../shared/TrustPanel'
import { HOLD_LINE, type LineLook } from '../shared/chartTheme'
import { changeText, chartWords } from '../shared/chartWords'
import { useSpace } from '../shared/space'
import { DEFAULTS, MethodChecks, MethodsPick } from './MethodPick'
import { CapitalPick, PeriodPick } from './PeriodPick'
import { StockSet, stockName } from './StockSet'
import { PhoneChips, ToolBar, type PageProps } from './ToolBar'
import { Held, NONE, Return, pointsText } from './figures'
import { CARD, EDGE, SHEET } from '../shared/edge'
import { GO } from './look'
import { useMethods } from './methodsStore'

const LOOKS: LineLook[] = [
  { token: 'accent', width: 2, style: 'solid' }, { token: 'chart-2', width: 1.5, style: 'solid' }, { token: 'chart-3', width: 1.5, style: 'dotted' }, { token: 'text', width: 1, style: 'solid' },
  { token: 'accent', width: 1, style: 'dashed' }, { token: 'chart-2', width: 1.5, style: 'dashed' }, { token: 'chart-3', width: 1.5, style: 'dashed' }, { token: 'text', width: 1, style: 'dotted' },
]

export function MethodsTab({ library, libraryProblem, retryLibrary, stocks, desk }: PageProps) {
  const [params] = useSearchParams()
  const navigate = useNavigate()
  const { form, change, asked, cells, running, start, stop } = useMethods()
  const draft = useDraft((state) => state.form)
  const [tried, setTried] = useState(false)
  const address = params.toString()
  useEffect(() => {
    const read = readMethods(params, useMethods.getState().form)
    if (read) change(read)
  }, [address])
  useEffect(() => {
    if (!library.length) return
    const now = useMethods.getState().form
    const changes: Partial<MethodsForm> = now.tickers.length ? {} : { ...alongFrom(draft) }
    if (!now.methods.length) changes.methods = firstMethods(library)
    if (Object.keys(changes).length) change(changes)
  }, [library])
  const check = useMemo(() => checkMethods(form, library), [form, library])
  const wrong = tried ? Object.values(check.errors)[0] : undefined
  const run = () => {
    setTried(true)
    if (!check.jobs) return
    start(form, check.jobs)
    navigate(methodsPath(form), { replace: true })
  }
  const early = useKeptPress(library.length > 0 || libraryProblem !== null, run)
  const done = Object.values(cells).filter(({ status }) => status !== 'waiting' && status !== 'running').length
  const total = Object.keys(cells).length
  const chips = (
    <>
      <StockSet most={MAX_TICKERS} tickers={form.tickers} onChange={(tickers) => change({ tickers })} stocks={stocks} desk={desk} wrong={tried && Boolean(check.errors.tickers)} />
      <MethodsPick library={library} problem={libraryProblem} onRetry={retryLibrary} wrong={tried && Boolean(check.errors.method)} chosen={form.methods} onChange={(methods) => change({ methods })} />
      <PeriodPick span={form} errors={check.errors} onChange={change} />
      <CapitalPick capital={form.capital} currency={currencyFor(form.tickers[0] ?? '')} several={form.tickers.length > 1} error={check.errors.capital} onChange={(capital) => change({ capital })} />
    </>
  )
  const says = running ? t('第 {done} / {total} 次', { done: Math.min(total, done + 1), total }) : check.jobs ? t('{count} 次回测', { count: check.jobs.length }) : null
  const names = new Map(library.map((item) => [item.id, item.name]))
  return (
    <BacktestFrame
      place="search"
      bar={(
        <ToolBar
          label={t('比方法：设定')} mode="methods" chips={chips} says={says}
          go={running ? <Button icon={Square} onClick={stop} className={GO}>{t('停止')}</Button> : <Button variant="primary" icon={Play} loading={early.waiting} onClick={early.press} className={GO}>{t('开始比')}</Button>}
        />
      )}
    >
      <h1 className="sr-only">{t('比方法')}</h1>
      <PhoneChips says={says}>{chips}</PhoneChips>
      {wrong && <p role="alert" className="flex items-center gap-1.5 text-table text-fg"><StatusIcon status="warn" />{wrong}</p>}
      {asked ? <Compared form={asked} cells={cells} running={running} names={names} stockNames={(ticker) => stockName(stocks, ticker)} old={methodsPath(asked) !== methodsPath(form)} />
        : (
          <>
            <p className="max-w-[44rem] text-body text-fg-2">{t('同样的股票、日子和本金，几种方法各做一次回测，和一直持有放在一起看。每一次都能点开看完整的结果，不存进记录。')}</p>
            {library.length > 0 && (
              <section aria-label={t('选几个方法')} className={SHEET}>
                <h2 className="text-title text-fg">{t('选几个方法')}<span className="ml-2 text-table font-normal text-fg-3">{DEFAULTS}</span></h2>
                <MethodChecks library={library} chosen={form.methods} onChange={(methods) => change({ methods })} whole className="-mx-2 mt-2 gap-x-6 sm:columns-2 xl:columns-3" />
              </section>
            )}
          </>
        )}
    </BacktestFrame>
  )
}

interface ComparedProps { form: MethodsForm; cells: MethodCells; running: boolean; names: Map<string, string>; stockNames: (ticker: string) => string; old: boolean }

function Compared({ form, cells, running, names, stockNames, old }: ComparedProps) {
  const figures = Object.values(cells).flatMap((cell) => cell.figures ?? [])
  const single = form.tickers.length === 1
  const mixed = form.tickers.map((ticker) => apart(form.methods.flatMap((method) => cells[cellKey(ticker, method)]?.figures ?? []))).find(Boolean)
  return (
    <div className="flex min-w-0 flex-col gap-4 pb-6">
      {old && <p className="text-table text-fg-2" data-before="">{t('下面是上一次的：')}<span className="text-fg">{form.tickers.map(stockNames).join(t('、'))} · {methodsTitle(form)}</span></p>}
      {mixed && <InlineAlert tone="warn" title={t('不能直接比')}>{mixed}</InlineAlert>}
      {single ? <OneStock {...{ form, cells, names, running }} name={stockNames(form.tickers[0])} /> : <ManyStocks {...{ form, cells, names, stockNames }} />}
      {figures.length > 0 && <p className="max-w-[60rem] text-table text-fg-3">{t('都用默认的参数，扣了费用。方法比得越多，越容易碰巧有一种看着好：点开一次回测，看它自己的检查怎么说。')}</p>}
    </div>
  )
}

const percent = (value: number | null | undefined) => (value === null || value === undefined ? NONE : fmtPct(value, { ratio: true, digits: 1 })) // exact-ok: one place for reading
const ratio = (value: number | null | undefined) => (value === null || value === undefined ? NONE : fmtNumber(value, { digits: 2 })) // exact-ok: two places for reading

/** Why a cell has no figures yet, or never will. */
function State({ cell }: { cell: MethodCell | undefined }) {
  if (!cell || cell.status === 'waiting') return <span className="text-fg-3">{cell?.note ?? t('排队')}</span>
  if (cell.status === 'running') return <span className="inline-flex items-center gap-1.5 text-fg-2"><StatusIcon status="running" />{t('正在算')}</span>
  if (cell.status === 'stopped') return <span className="text-fg-3">{t('没有跑')}</span>
  return <span className="inline-flex min-w-0 max-w-full items-center gap-1.5 text-fg-2" title={cell.note ?? undefined}><StatusIcon status="warn" /><span className="truncate">{cell.note ?? t('没有结果')}</span></span>
}

function OneStock({ form, cells, names, name, running }: Pick<ComparedProps, 'form' | 'cells' | 'names' | 'running'> & { name: string }) {
  const space = useSpace()
  const phone = space === 'phone'
  const roomy = space === 'wide' || space === 'mid'
  const [stressed, setStressed] = useState<string | null>(null)
  const [ticker] = form.tickers
  const list = form.methods.map((method, at) => ({ method, name: names.get(method) ?? method, look: LOOKS[at % LOOKS.length], cell: cells[cellKey(ticker, method)] }))
  const ready = list.filter((item): item is typeof item & { cell: MethodCell & { figures: MethodFigures } } => Boolean(item.cell?.figures))
  const first = ready[0]?.cell.figures
  // The first one that is done gives the days and the line of holding; a run on other days is not drawn on them.
  const drawn = ready.filter(({ cell }) => cell.figures.dates.length === first!.dates.length && cell.figures.dates[0] === first!.dates[0])
  const scene = useMemo<TimeScene | null>(() => {
    if (!first) return null
    const words = chartWords(() => first.dates, first.currency)
    const over = (values: (number | null)[]) => values.map((value) => (value === null ? null : value * 100))
    return {
      dates: first.dates, marks: [], bands: [], day: words.day, tick: words.tick,
      panes: [{
        id: 'net', height: phone ? 200 : 280, margins: { top: phone ? 0.22 : 0.14, bottom: 0.06 }, guides: [100], zero: 100, value: words.net, mark: (value) => axisRatio(Number((value / 100 - 1).toPrecision(12)), { signed: true }), // exact-ok: a mark of the axis
        lines: [{ key: 'hold', look: HOLD_LINE, values: over(first.held) }, ...drawn.map(({ method, look, cell }) => ({ key: method, look, values: over(cell.figures.net) })).reverse()],
      }],
    }
  }, [first, drawn.length, phone])
  const gain = (value: number | null | undefined) => (value === null || value === undefined ? NONE : changeText(value - 1))
  const shown = [...drawn.map(({ method, name: label, look, cell }) => ({ key: method, label, look, values: cell.figures.net })), ...(first ? [{ key: 'hold', label: first.hold?.label ?? t('一直持有'), look: HOLD_LINE, values: first.held }] : [])]
  const best = [...ready].sort((a, b) => (b.cell.figures.own.total_return ?? -Infinity) - (a.cell.figures.own.total_return ?? -Infinity))
  const waiting = list.filter((item) => !item.cell?.figures)
  const over = ready.filter(({ cell }) => cell.figures.same?.total_return != null && (cell.figures.own.total_return ?? -Infinity) > cell.figures.same.total_return).length
  const cell = cx('pl-4 text-right', phone ? 'w-[4.75rem]' : 'w-28')
  const row = (key: string, label: React.ReactNode, look: LineLook, core: CoreRow | null, same: number | null | undefined, open: React.ReactNode) => (
    <tr key={key} onMouseEnter={() => setStressed(key)} className="h-8 border-t border-line hover:bg-fg/[.05]">
      <th scope="row" className="max-w-0 text-left font-normal"><span className="flex min-w-0 items-center gap-2"><LookKey look={look} />{label}</span></th>
      <td className={cell}><Return value={core?.total_return} className="font-medium" /></td>
      {roomy && <td className={cell}>{core?.annualized_return == null ? NONE : changeText(core.annualized_return)}</td>}
      {!phone && <td className={cell}>{same === undefined ? <span className="text-fg-3">{NONE}</span> : <Return value={same} />}</td>}
      <td className={cx(cell, 'text-fg')}>{percent(core?.max_drawdown)}</td>
      {roomy && <td className={cx(cell, 'text-fg-2')}>{percent(core?.exposure)}</td>}
      {!phone && <><td className={cx(cell, 'text-fg')}>{ratio(core?.sharpe)}</td><td className={cx(cell, 'text-fg-2')}>{core?.closed_trades ?? NONE}</td></>}
      <td className="w-16 pl-3 text-right">{open}</td>
    </tr>
  )
  return (
    <>
      {ready.length > 1 && !running && (
        <p className={cx('text-body text-fg', numeric)}>{over === 0 ? t('{name}：{count} 种方法里，没有一种的收益高过每天同样仓位。', { name, count: ready.length }) : t('{name}：{count} 种方法里，{over} 种的收益高过每天同样仓位。', { name, count: ready.length, over })}</p>
      )}
      {scene && (
        <TimeChart
          label={t('{name}：几种方法的净值', { name })} scene={scene} scope={`${ticker}|${scene.dates[0]}|${scene.dates.length}`} start={{ from: 0, to: scene.dates.length - 1 }} phone={phone} stressed={stressed}
          spoken={(index) => [scene.dates[index], ...shown.map(({ label, values }) => `${label} ${gain(values[index])}`)].join(t('，'))}
        >
          {({ index, width }) => (
            <div className="absolute left-1 top-1" style={{ width: width - 8 }}>
              <div data-chart-day="" className={cx(ONE_LINE, phone && '!h-auto max-h-8', 'rounded-sm bg-surface px-1 text-caption', numeric)}>
                <span className="font-medium text-fg">{scene.dates[index]}</span>
                {shown.map(({ key, label, look, values }) => <span key={key} className="inline-flex items-center gap-1"><LookKey look={look} />{!phone && <span className="text-fg-2">{label}</span>}<span className={pnlTextClass(toneOf(gain(values[index])))}>{gain(values[index])}</span></span>)}
              </div>
            </div>
          )}
        </TimeChart>
      )}
      <div className={cx(CARD, 'overflow-clip px-4 py-2')}>
      <table className={cx('w-full whitespace-nowrap text-table', numeric)} data-methods="">
        <caption className="sr-only">{t('几种方法的数字')}</caption>
        <thead>
          <tr className="h-[26px] text-caption text-fg-3">
            <th scope="col" className="text-left font-normal">{t('方法')}</th><th scope="col" className={cx(cell, 'font-normal')}>{tc('core', '收益')}</th>
            {roomy && <th scope="col" className={cx(cell, 'font-normal')}>{tc('core', '年化')}</th>}
            {!phone && <th scope="col" className={cx(cell, 'font-normal')}>{t('同样仓位')}</th>}<th scope="col" className={cx(cell, 'font-normal')}>{t('最大回撤')}</th>
            {roomy && <th scope="col" className={cx(cell, 'font-normal')}>{t('平均仓位')}</th>}
            {!phone && <><th scope="col" className={cx(cell, 'font-normal')}>{t('夏普比率')}</th><th scope="col" className={cx(cell, 'font-normal')}>{t('交易')}</th></>}<td />
          </tr>
        </thead>
        <tbody onMouseLeave={() => setStressed(null)}>
          {best.map(({ method, name: label, look, cell: { figures } }) => row(
            method, <Link to={runPath(figures.runId)} onFocus={() => setStressed(method)} onBlur={() => setStressed(null)} className={cx('truncate rounded-sm font-medium text-fg hover:underline', focusRing)}>{label}</Link>, look, figures.own,
            figures.same?.total_return, <Link to={runPath(figures.runId)} aria-label={t('打开{setting}的回测', { setting: label })} className={cx('rounded-sm text-accent hover:underline', focusRing)}>{t('打开')}</Link>,
          ))}
          {first && row('hold', <span title={first.priced ?? undefined} className="truncate text-fg-2">{first.hold?.label ?? t('一直持有')}</span>, HOLD_LINE, first.hold, undefined, null)}
          {waiting.map(({ method, name: label, look, cell: state }) => (
            <tr key={method} className="h-8 border-t border-line"><th scope="row" className="text-left font-normal"><span className="flex items-center gap-2"><LookKey look={look} /><span className="text-fg-2">{label}</span></span></th><td colSpan={8} className="max-w-0 pl-4 text-right"><span className="inline-flex max-w-full"><State cell={state} /></span></td></tr>
          ))}
        </tbody>
      </table>
      </div>
    </>
  )
}

function ManyStocks({ form, cells, names, stockNames }: Pick<ComparedProps, 'form' | 'cells' | 'names' | 'stockNames'>) {
  const of = (ticker: string, method: string) => cells[cellKey(ticker, method)]
  const phone = useSpace() === 'phone'
  const cell = 'pl-4 text-right'
  return (
    <div className={cx(SHEET, 'flex flex-col gap-3')}>
      <p className="text-table text-fg-2">{t('每格上面是这种方法的收益，下面是比每天同样仓位多赚了几个百分点。点一格看那次回测。')}</p>
      <div className={cx(EDGE, 'relative !overflow-x-auto')}>
        <table className={cx('w-full whitespace-nowrap text-table', numeric)} data-methods="">
          <caption className="sr-only">{t('每只股票、每种方法的收益')}</caption>
          <thead>
            <tr className="h-9 text-caption text-fg-3">
              <th scope="col" className="sticky left-0 z-[1] bg-surface pl-4 text-left font-normal">{t('股票')}</th><th scope="col" className={cx(cell, 'font-normal')}>{t('一直持有')}</th>
              {form.methods.map((method) => <th key={method} scope="col" className={cx(cell, 'font-normal last:pr-4')}>{names.get(method) ?? method}</th>)}
            </tr>
          </thead>
          <tbody>
            {form.tickers.map((ticker) => {
              const first = form.methods.map((method) => of(ticker, method)?.figures).find((found) => found?.hold)
              return (
                <tr key={ticker} className="h-12 border-t border-line">
                  <th scope="row" className="sticky left-0 z-[1] bg-surface pl-4 text-left font-normal"><span title={stockNames(ticker)} className={cx('block truncate font-medium text-fg', phone ? 'max-w-[7.5rem]' : 'max-w-[15rem]')}>{stockNames(ticker)}</span><span className="block text-caption text-fg-3">{codeOf(ticker)}</span></th>
                  <td className={cell}><Held of={first ? { hold_return: first.hold!.total_return, hold_note: first.priced } : undefined} /></td>
                  {form.methods.map((method) => {
                    const state = of(ticker, method)
                    const found = state?.figures
                    const [own, same] = [found?.own.total_return, found?.same?.total_return]
                    return (
                      <td key={method} className={cx(cell, 'max-w-[12rem] last:pr-4')}>
                        {!found ? <State cell={state} /> : (
                          <Link to={runPath(found.runId)} className={cx('inline-block rounded-sm hover:underline', focusRing)} aria-label={t('打开{setting}的回测', { setting: `${stockNames(ticker)} ${names.get(method) ?? method}` })}>
                            <Return value={own} className="block font-medium" />
                            <span className="block text-caption text-fg-3">{found.own.closed_trades === 0 ? t('没有交易') : own == null || same == null ? NONE : pointsText(own - same)}</span>
                          </Link>
                        )}
                      </td>
                    )
                  })}
                </tr>
              )
            })}
            <tr className="h-12 border-t border-line-input/40 text-fg-2">
              <th scope="row" colSpan={2} className="sticky left-0 bg-surface pl-4 text-left font-normal">{t('比同样仓位多赚的')}</th>
              {form.methods.map((method) => {
                const { middle, ahead, of: count } = overStocks(form.tickers.map((ticker) => of(ticker, method)?.figures ?? null))
                return <td key={method} className={cx(cell, 'last:pr-4')}>{count ? <>{t('{count} 只里 {ahead} 只', { ahead, count })}<span className="block text-caption text-fg-3">{t('中间数 {middle}', { middle: middle === null ? NONE : pointsText(middle) })}</span></> : NONE}</td>
              })}
            </tr>
          </tbody>
        </table>
      </div>
    </div>
  )
}
