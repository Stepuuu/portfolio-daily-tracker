// 测策略 before a run: a stock with its chart, the methods beside it, and the runs made last. The last stock, method, period and capital are
// there already; a first visit starts with the largest holding, so that one click runs. Nothing here runs by itself.
import { useEffect } from 'react'
import { Link } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { Button, cx, focusRing } from '@/components/ui'
import { OneOrSeveral } from '@/components/backtest/portfolio/OneOrSeveral'
import { useAppMode } from '@/components/shell/useAppMode'
import { useDraft } from '@/features/backtest/draft'
import { sameStock, withStock } from '@/features/backtest/form3'
import { EMPTY_METHODS, methodsPath } from '@/features/backtest/methods3'
import { runPath } from '@/features/backtest/model'
import { EMPTY_SEARCH, firstTry, searchPath, searchable } from '@/features/backtest/search3'
import { EMPTY_WORDS } from '@/features/backtest/words3'
import { CATALOG_KEY, fetchCatalog, fetchRecords, fetchRunState, recordsKey, runStateKey } from '@/services/backtest'
import { t } from '@/lib/i18n'
import { useHoldings, type Holdings } from '../hooks'
import { ChartPlace } from '../shared/PageStates'
import { MethodList, chooseMethod } from '../shared/RunFields'
import { stageText } from '../shared/RunState'
import { useSpace } from '../shared/space'
import type { RunControl } from '../shared/useRunControl'
import { Part } from './parts'
import { RecentRuns, SHOWN } from './RecentRuns'
import { StockChart } from './StockChart'
import { StockStrip, seenStocks, type Pick } from './StockStrip'

/** Well-known ones, for somebody without holdings. */
const EXAMPLES: Pick[] = [
  { ticker: 'SHA:510300', name: t('沪深300ETF') }, { ticker: 'SHA:600519', name: t('贵州茅台') }, { ticker: 'HKG:00700', name: t('腾讯控股') }, { ticker: 'NASDAQ:AAPL', name: t('苹果') },
]
const LINK = cx('rounded-sm text-table text-accent hover:underline', focusRing)

export function Start({ control, waiting }: {
  control: RunControl
  /** A link is about to fill the bar: no stock is chosen for the person. */
  waiting: boolean
}) {
  const { form, set, desk } = control
  const { demo, lab, readOnlyReason, mode } = useAppMode()
  const wide = useSpace() === 'wide'
  const holdings = useHoldings(desk)
  const catalog = useQuery({ queryKey: CATALOG_KEY, queryFn: ({ signal }) => fetchCatalog(signal), staleTime: 60_000, retry: 1 })
  const seen = demo ? [] : seenStocks(catalog.data?.items ?? [], [...holdings.names.keys()])
  const known = mode !== undefined && !holdings.loading && !catalog.isPending

  const pick = ({ ticker, name }: Pick) => set(withStock(form, ticker, name === ticker ? null : name))
  // One's largest holding; without any, the stock tried last.
  const recent = useQuery({ queryKey: recordsKey(SHOWN), queryFn: ({ signal }) => fetchRecords(SHOWN, signal), staleTime: 15_000, retry: 1 })
  const tried = recent.data?.runs[0]
  const first: Pick | undefined = holdings.usable[0] ?? seen.find(({ ticker }) => tried?.ticker && sameStock(ticker, tried.ticker)) ?? seen[0]
  const ready = known && (holdings.usable.length > 0 || !recent.isPending)
  useEffect(() => {
    if (ready && !waiting && !form.ticker && first) pick(first)
  }, [ready, waiting])

  const ticker = form.ticker.trim()
  const { period, start, end, capital, method: chosen } = form
  const item = control.method
  const complete = /^[A-Z]+:[A-Z0-9.]+$/.test(ticker) || /^\d{5,6}$/.test(ticker) || (lab && ticker !== '')
  const methods = (
    <Part title={t('选一个方法')} className={wide ? 'w-80 shrink-0' : undefined}>
      {control.libraryProblem
        ? <p className="text-table text-fg-2">{control.libraryProblem} <Button size="sm" onClick={control.retryLibrary}>{t('重试')}</Button></p>
        : <MethodList library={control.library} chosen={form.method?.id ?? null} onChoose={(item) => chooseMethod(control, item)} className={cx(wide ? '-ml-2 max-h-[440px] overflow-y-auto pb-5 [mask-image:linear-gradient(to_bottom,#000_calc(100%-20px),transparent)]' : '-mx-2 sm:[&>fieldset]:columns-2 sm:[&>fieldset>label]:break-inside-avoid')} />}
      <p className="mt-1 flex flex-wrap gap-x-4 gap-y-1">
        <Link to="/backtest/write" className={LINK}>{t('写自己的策略')}</Link>
        {ticker && <Link to={methodsPath({ ...EMPTY_METHODS, tickers: [ticker], period, start, end, capital })} className={LINK}>{t('几种方法一起比')}</Link>}
        {ticker && item && searchable(item) && <Link to={searchPath({ ...EMPTY_SEARCH, tickers: [ticker], method: chosen, values: firstTry(item), period, start, end, capital })} className={LINK}>{t('试别的参数')}</Link>}
      </p>
    </Part>
  )
  return (
    <div className="flex min-w-0 flex-col gap-5">
      <OneOrSeveral value="one" />
      <Started />
      {demo && <p className="text-table text-fg-3">{t('演示：行情是程序编的，只能选演示持仓里的股票，结果不保存。')}</p>}
      <StockStrip holdings={holdings.usable} seen={seen} chosen={ticker} onPick={pick} />
      <div className={cx('flex min-w-0 gap-x-8 gap-y-6', !wide && 'flex-col')}>
        <div className="min-w-0 flex-1">
          {complete ? <StockChart key={ticker} control={control} readOnlyReason={readOnlyReason} /> : <NoStock desk={desk} holdings={holdings} demo={demo} waiting={!known || waiting} typed={ticker} onPick={pick} />}
        </div>
        {methods}
      </div>
      <RecentRuns />
    </div>
  )
}

function NoStock({ desk, holdings, demo, waiting, typed, onPick }: { desk: boolean; holdings: Holdings; demo: boolean; waiting: boolean; typed: string; onPick: (pick: Pick) => void }) {
  if (waiting) return <ChartPlace><p role="status" className="animate-delayed-in text-table text-fg-3">{t('正在读取…')}</p></ChartPlace>
  return (
    <ChartPlace>
      <p className="text-title font-medium text-fg">{typed ? t('还不知道 {typed} 是哪只股票', { typed }) : t('从一只股票开始')}</p>
      <p className="mt-1 text-body text-fg-2">{typed ? t('在上面的列表里点一下，或把代码写全，例如 600519。') : desk ? EMPTY_WORDS.run : t('研究模式不读取持仓和自选：股票请直接填代码。')}</p>
      {holdings.problem && <p className="mt-2 text-table text-warn">{t('读不到持仓：{problem}', { problem: holdings.problem })}</p>}
      {!demo && (
        <div className="mt-4 flex flex-wrap justify-center gap-2">
          {EXAMPLES.map((item) => <Button key={item.ticker} size="sm" onClick={() => onPick(item)}>{item.name}</Button>)}
        </div>
      )}
    </ChartPlace>
  )
}

/** A run that was started and left before it was done: how far it is, and the way to it. */
function Started() {
  const { formOf, last } = useDraft()
  const id = formOf !== null && formOf !== last?.id ? formOf : null
  const { data } = useQuery({
    queryKey: runStateKey(id ?? ''), queryFn: ({ signal }) => fetchRunState(id!, signal), enabled: id !== null, retry: false,
    refetchInterval: ({ state }) => (state.data?.status === 'running' || state.data?.status === 'queued' ? 1000 : false),
  })
  if (!id || !data || data.status === 'failed' || data.status === 'cancelled') return null
  const done = data.status === 'completed'
  return (
    <p role="status" className="flex items-center gap-3 text-table text-fg-2">
      {done ? t('刚才的回测跑完了。') : t('有一个回测还在跑：{stage}', { stage: stageText(data) })}
      <Link to={runPath(id)} className={LINK}>{done ? t('看结果') : t('去看它')}</Link>
    </p>
  )
}
