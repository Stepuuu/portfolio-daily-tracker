// 比参数: one method, the numbers to try, one to six stocks. The controls stay in the bar and right under it, the answer comes below in place;
// while a new search runs the last answer stays, said to be the last one. The address holds the whole form.
import { useEffect, useMemo, useState } from 'react'
import { useNavigate, useSearchParams } from 'react-router-dom'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { Play, Square } from 'lucide-react'
import { Button, InlineAlert, cx, numeric, toast } from '@/components/ui'
import { useAppMode } from '@/components/shell/useAppMode'
import type { LibraryItem } from '@/features/backtest/contract'
import { stockKey } from '@/features/backtest/bars3'
import { useDraft } from '@/features/backtest/draft'
import { currencyFor, methodOf, methodRef, periodText } from '@/features/backtest/form3'
import { linkId } from '@/features/backtest/model'
import {
  EMPTY_SEARCH, MAX_STOCKS, MAX_TICKERS, alongFrom, checkSearch, firstTry, formOfRequest, formOfResult, readSearch, roughTime, searchPath, searchable, tryable, workOf, type SearchForm, type SearchResult,
} from '@/features/backtest/search3'
import { fmtRelative } from '@/lib/format'
import { t } from '@/lib/i18n'
import { SWEEPS_KEY, cancelSweep, fetchSweep, refusal, saveSweep, startSweep, sweepKey } from '@/services/backtest'
import { useKeptPress } from '../hooks'
import { BacktestFrame } from '../shared/BacktestFrame'
import { NotKeptNotice } from '../shared/PageStates'
import { StatusIcon } from '../shared/TrustPanel'
import { SHEET } from '../shared/edge'
import { useSpace } from '../shared/space'
import { EarlierMenu, EarlierSearches } from './Earlier'
import { GO } from './look'
import { HowPicked } from './HowPicked'
import { MethodPick } from './MethodPick'
import { PhoneChips, ToolBar, type PageProps } from './ToolBar'
import { CapitalPick, PeriodPick } from './PeriodPick'
import { SearchView } from './SearchView'
import { StockSet, stockName, type Stocks } from './StockSet'
import { TryFields } from './TryFields'
import { useSearch } from './searchStore'

const titleOf = (form: Pick<SearchForm, 'tickers' | 'period' | 'start' | 'end'>, method: string, stocks: Stocks): string =>
  `${form.tickers.length > 2 ? t('{name} 等 {count} 只', { name: stockName(stocks, form.tickers[0]), count: form.tickers.length }) : form.tickers.map((ticker) => stockName(stocks, ticker)).join(t('、'))} · ${method} · ${periodText(form)}`

/** What a first visit starts with: the stock, years, capital and method of 测策略, as far as they can be searched. */
function useFirstForm(library: LibraryItem[], opened: boolean) {
  const { change } = useSearch()
  const draft = useDraft((state) => state.form)
  useEffect(() => {
    if (!library.length || opened) return
    const { form } = useSearch.getState()            // with what the address has put into it just now
    const own = methodOf(library, form.method)
    const changes: Partial<SearchForm> = form.tickers.length ? {} : { ...alongFrom(draft) }
    if (!own) {
      const fits = (item: LibraryItem | null) => (item && searchable(item) && tryable(item).length ? item : null)
      const item = (form.method ? null : fits(methodOf(library, draft.method)) ?? fits(library.find(({ id }) => id === 'ma_trend') ?? null) ?? library.find((entry) => fits(entry)) ?? null)
      if (item) Object.assign(changes, { method: methodRef(item), values: firstTry(item) })
    } else if (form.tickers.length < 2 && !Object.values(form.values).some((text) => text.trim())) changes.values = firstTry(own)
    if (Object.keys(changes).length) change(changes)
  }, [library])
}

export function SearchTab({ library, libraryProblem, retryLibrary, stocks, desk }: PageProps) {
  const [params] = useSearchParams()
  const navigate = useNavigate()
  const client = useQueryClient()
  const { unknown, readOnlyReason } = useAppMode()
  const { form, change, id, asked, result, pace, begin, open, finish } = useSearch()
  const [refused, setRefused] = useState<string | null>(null)
  const [starting, setStarting] = useState(false)
  const [tried, setTried] = useState(false)
  const linked = linkId(params.get('sweep'))

  // An address fills the form once; a search it names is opened, and never started by itself.
  const address = params.toString()
  // One opened from the list has only its name in the address: the form follows with its answer.
  const bare = linked !== null && readSearch(params) === null
  useEffect(() => {
    const read = readSearch(params, { ...EMPTY_SEARCH, ...useSearch.getState().form })
    if (read) change(read)
    if (linked) open(linked)
  }, [address])
  useFirstForm(library, bare)

  const method = methodOf(library, form.method)
  const check = useMemo(() => checkSearch(form, library), [form, library])
  const snapshot = useQuery({
    queryKey: sweepKey(id ?? ''), queryFn: ({ signal }) => fetchSweep(id!, signal), enabled: Boolean(id), retry: (count, error) => count < 2 && refusal(error).status !== 404, staleTime: 0, gcTime: 30 * 60_000,
    refetchInterval: ({ state: { data } }) => (data && data.status !== 'queued' && data.status !== 'running' ? false : 700), refetchOnWindowFocus: false,
  })
  const state = id ? snapshot.data ?? null : null
  const gone = Boolean(id) && snapshot.isError && refusal(snapshot.error).status === 404
  const running = Boolean(id) && !gone && !snapshot.isError && (!state || state.status === 'queued' || state.status === 'running')
  const failed = state?.status === 'failed' ? state.error?.message ?? t('服务没有给出原因') : snapshot.isError && !gone ? refusal(snapshot.error).message : null
  const made = state?.result ? formOfResult(state.result) : state?.request ? formOfRequest(state.request) : null
  useEffect(() => {
    if (!bare || id !== linked || !made) return
    change(made)
    navigate(searchPath(made, linked), { replace: true })
  }, [bare, id === linked && made !== null])
  useEffect(() => {
    if (state?.status !== 'completed' || !state.result || result?.sweep_id === state.result.sweep_id) return
    finish(state.result)
    void client.invalidateQueries({ queryKey: SWEEPS_KEY })
  }, [state?.status, state?.result?.sweep_id])

  /** `changes`: made to the form first. */
  const run = async (changes: Partial<SearchForm> = {}) => {
    const next = { ...form, ...changes }
    const { body, runs, combos, spread } = checkSearch(next, library)
    setTried(true)
    change(changes)
    if (!body || starting || running) return
    setStarting(true)
    setRefused(null)
    try {
      const { sweep_id } = await startSweep(body)
      begin({ id: sweep_id, ...(spread ? { runs: next.tickers.length, unit: 'stocks' } : { runs, unit: 'runs' }), work: workOf(next, combos), since: Date.now() })
      navigate(searchPath(next, sweep_id), { replace: true })
      void client.invalidateQueries({ queryKey: SWEEPS_KEY })
    } catch (exc) {
      setRefused(refusal(exc).message)
    } finally {
      setStarting(false)
    }
  }
  const [saving, setSaving] = useState(false)
  const keep = async () => {
    if (!id) return
    setSaving(true)
    try {
      client.setQueryData(sweepKey(id), await saveSweep(id))
      void client.invalidateQueries({ queryKey: SWEEPS_KEY })
    } catch (exc) {
      toast.warn(t('还是没有存成：{message}', { message: refusal(exc).message }))
    } finally {
      setSaving(false)
    }
  }
  const known = library.length > 0 || libraryProblem !== null
  const early = useKeptPress(known, () => void run())
  const stop = async () => {
    if (!id) return
    await cancelSweep(id).catch(() => undefined)
    void client.invalidateQueries({ queryKey: sweepKey(id) })
  }
  // What cannot be sent is said once the person has asked, but too many settings at once.
  const wrong = (check.combos > 1 || tried ? check.errors.count ?? (form.tickers.length ? check.errors.tickers : undefined) : undefined) ?? (tried ? check.errors.tickers ?? check.errors.method ?? check.errors.capital ?? check.errors.start ?? check.errors.end : undefined)
  const time = roughTime(workOf(form, check.combos) * pace)
  const asks = running ? null : !check.body ? (check.combos < 2 ? check.errors.count ?? null : null) : check.spread ? t('{count} 只股票，{time}', { count: form.tickers.length, time }) : t('{combos} 组，{time}', { combos: check.combos, time })
  // Many stocks and many settings do not go together: one click leaves one setting.
  const lessWay = form.tickers.length > 1 && check.combos > 1 && (check.errors.count || check.errors.tickers) ? <Button size="sm" onClick={() => change({ values: {} })}>{t('只用默认的数')}</Button> : null
  const chips = (
    <>
      <StockSet tickers={form.tickers} onChange={(tickers) => change({ tickers })} stocks={stocks} desk={desk} most={check.combos > 1 ? MAX_TICKERS : MAX_STOCKS} wrong={tried && Boolean(check.errors.tickers)} />
      <MethodPick library={library} problem={libraryProblem} onRetry={retryLibrary} wrong={tried && Boolean(check.errors.method)} chosen={method} onChoose={(item) => { if (item.id !== form.method?.id) change({ method: methodRef(item), values: firstTry(item) }) }} />
      <PeriodPick span={form} errors={check.errors} onChange={change} />
      <CapitalPick capital={form.capital} currency={currencyFor(form.tickers[0] ?? '')} several={form.tickers.length > 1} error={check.errors.capital} onChange={(capital) => change({ capital })} />
    </>
  )
  const go = running ? <Button icon={Square} onClick={() => void stop()} className={GO}>{t('停止')}</Button>
    : <Button className={GO} variant="primary" icon={Play} loading={starting || early.waiting} disabledReason={known ? check.errors.count ?? (form.tickers.length ? check.errors.tickers : undefined) : undefined} tipAlign="end" onClick={early.press}>{check.spread ? t('开始测') : t('开始找')}</Button>
  const answer = state?.status === 'completed' ? state.result : result
  // A stock without an answer has no name in it either.
  const shown = useMemo<SearchResult | null>(() => answer && { ...answer, tickers: answer.tickers.map((item) => (item.name ? item : { ...item, name: stocks.names.get(stockKey(item.ticker)) ?? null })) }, [answer, stocks.names.size])
  const before = shown !== null && (running || state?.status !== 'completed')
  // Read again later: how old it is, and what is no longer as it was.
  const old = !before && state?.made_at && Date.now() - Date.parse(state.made_at) > OLD ? state.made_at : null
  const stale = before ? null : state?.note ?? null
  return (
    <BacktestFrame
      place="search"
      bar={<ToolBar label={t('找参数：设定')} mode="search" chips={chips} says={asks} more={<EarlierMenu />} go={go} />}
    >
      <h1 className="sr-only">{t('找参数')}</h1>
      <PhoneChips says={asks}>{chips}</PhoneChips>
      <Setup {...{ form, method, check, change }} onRun={() => void run()} />
      {(wrong || refused) && <p role="alert" className="flex items-center gap-1.5 text-table text-fg"><StatusIcon status="warn" />{refused ?? wrong}{!refused && lessWay}</p>}
      {running && <Progress progress={state?.progress ?? 0} runs={asked?.id === id ? asked : null} since={asked?.id === id ? asked.since : null} doing={state?.stage_text ?? null} />}
      {failed && !running && <InlineAlert tone="warn" title={t('这次没有找完')} action={<Button size="sm" onClick={() => void run()}>{t('再试一次')}</Button>}>{failed}</InlineAlert>}
      {state?.status === 'cancelled' && <InlineAlert title={t('已经停止')} action={<Button size="sm" onClick={() => void run()}>{t('重新开始')}</Button>}>{shown ? t('下面还是上一次的结果。') : t('设定都还在，可以改了再开始。')}</InlineAlert>}
      {gone && <InlineAlert title={t('这次的结果已经不在了')} action={<Button size="sm" onClick={() => void run()}>{t('按上面的设定找一次')}</Button>}>{t('只留最近的 50 次。')}</InlineAlert>}
      {!before && state?.save_note && <NotKeptNotice title={t('这次的结果没有存下来')} text={state.save_note} busy={saving} onKeep={state.can_save === false ? undefined : () => void keep()} readOnlyReason={readOnlyReason} />}
      {shown ? (
        <div className="pt-1">
          {before && <p className="mb-3 text-table text-fg-2" data-before="">{running ? t('正在算新的，下面是上一次的：') : t('下面是上一次的：')}<span className="text-fg">{titleOf(formOfResult(shown), shown.preset_name, stocks)}</span></p>}
          {stale ? <div className="mb-4" data-stale=""><InlineAlert title={old ? t('{when}找的', { when: fmtRelative(old) }) : undefined} action={<Button size="sm" onClick={() => void run(formOfResult(shown))}>{t('再找一次')}</Button>}>{stale}</InlineAlert></div>
            : old && <p className="mb-3 text-table text-fg-3">{t('{when}找的', { when: fmtRelative(old) })}</p>}
          <div className={cx(before && running && 'opacity-60')} aria-busy={before && running || undefined}>
            <SearchView result={shown} method={library.find((item) => item.id === (shown.strategy ?? shown.preset)) ?? null} unkept={unknown} onCapital={running ? undefined : (capital) => void run({ ...formOfResult(shown), capital })} />
          </div>
        </div>
      ) : <Start waiting={running || (id !== null && snapshot.isPending)} />}
    </BacktestFrame>
  )
}

function Setup({ form, method, check, change, onRun }: { form: SearchForm; method: LibraryItem | null; check: ReturnType<typeof checkSearch>; change: (changes: Partial<SearchForm>) => void; onRun: () => void }) {
  const space = useSpace()
  const wide = space === 'wide' || space === 'mid'
  const picks = !check.spread
  return (
    <div className={cx(SHEET, 'flex gap-x-8 gap-y-4 pt-4', !wide && 'flex-col')}>
      {method ? <TryFields params={tryable(method)} form={form} check={check} onChange={(values) => change({ values })} onRun={onRun} /> : <p className="text-table text-fg-3">{t('先选一个方法，这里会列出它能改的数。')}</p>}
      <div className={wide ? 'w-[21.5rem] shrink-0' : undefined}>{picks ? <HowPicked form={form} onChange={change} /> : <p className="text-table text-fg-2">{t('每个参数只有一个数，没有东西要挑：每只股票从头到尾各测一次。')}</p>}</div>
    </div>
  )
}

/** A result is called old after this many milliseconds. */
const OLD = 10 * 60_000

function Progress({ progress, runs, since, doing }: { progress: number; runs: { runs: number; unit: 'runs' | 'stocks' } | null; since: number | null; /** What the service says it is doing. */ doing: string | null }) {
  const [now, setNow] = useState(Date.now)
  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now()), 1000)
    return () => window.clearInterval(timer)
  }, [])
  const passed = since === null ? null : (now - since) / 1000
  const left = passed !== null && progress > 0.05 && passed > 2 ? (passed / progress) * (1 - progress) : null
  const count = runs && { done: Math.min(runs.runs, Math.max(1, runs.unit === 'stocks' ? Math.ceil(progress * runs.runs) : Math.round(progress * runs.runs))), runs: runs.runs } // exact-ok: a count for reading
  return (
    <div role="status" data-searching="" className="flex min-w-0 flex-col gap-1.5">
      <p className={cx('flex justify-between gap-3 text-table text-fg-2', numeric)}>
        <span className="truncate">{doing ?? t('正在准备行情')}{count && progress > 0 && (runs!.unit === 'stocks' ? t('，第 {done} / {runs} 只', count) : t('，第 {done} / {runs} 次回测', count))}</span>
        {left !== null && <span className="shrink-0 text-fg-3">{t('还要{time}', { time: roughTime(left) })}</span>}
      </p>
      <div role="progressbar" aria-label={t('找参数的进度')} aria-valuemin={0} aria-valuemax={100} aria-valuenow={Math.round(progress * 100)} className="h-1.5 overflow-hidden rounded-full bg-fg/[.08]">{/* exact-ok: a share for reading */}
        <span className="block h-full rounded-full bg-accent transition-[width] duration-500" style={{ width: `${progress * 100}%` }} />
      </div>
    </div>
  )
}

/** Before the first search: what it does, and the ones made before. */
function Start({ waiting }: { waiting: boolean }) {
  return (
    <div className="flex min-w-0 flex-col gap-4">
      <div className={cx(SHEET, 'flex flex-col gap-2 pt-4')}>
      <p className="max-w-[56rem] text-body text-fg-2">{t('每一组数都在训练期里试一遍，挑出最好的一组，再放到它没见过的样本外检验。最后告诉你：有没有证据说明它不是碰巧。')}</p>
      <p className="max-w-[56rem] text-body text-fg-2">{t('想看一个方法在很多股票上怎么样：每个参数只填一个数，多选几只股票，最多 {count} 只。', { count: MAX_STOCKS })}</p>
      </div>
      {!waiting && <EarlierSearches />}
    </div>
  )
}
