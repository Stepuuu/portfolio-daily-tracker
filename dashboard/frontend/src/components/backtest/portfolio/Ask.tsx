// What is tested: which stocks, how the money is shared out among them, and when that is put right again. The list is filled when somebody comes here
// for the first time (his holdings, else what he watches), so that one more click runs it. The service looks at every change before it is run and says
// what stands in its way, with the one change that would settle it; nothing is changed without being asked.
import { useEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import { useSearchParams } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { Play } from 'lucide-react'
import { Button, InlineAlert, NumberInput, Select, cx, numeric } from '@/components/ui'
import { useAppMode } from '@/components/shell/useAppMode'
import type { PortfolioBody, PortfolioNote } from '@/features/backtest/portfolio/contract'
import { portfolioPreflightKey, preflightPortfolio } from '@/features/backtest/portfolio/api'
import {
  EVERY_WORDS, FIRST, MOST, USUAL, usesBand, bodyWith, buildPortfolio, chosenEvery, everyOf, formOf, homeOf, onlyStocks, without, type Every, type PortfolioErrors, type PortfolioForm,
} from '@/features/backtest/portfolio/form'
import { stockWord } from '@/features/backtest/portfolio/words'
import { fmtMoney } from '@/lib/format'
import { t } from '@/lib/i18n'
import { fetchLibrary, LIBRARY_KEY, refusal } from '@/services/backtest'
import { useDebounced, useKeptPress } from '../hooks'
import { CapitalPick, PeriodPick } from '../search/PeriodPick'
import { stockName, useStocks } from '../search/StockSet'
import { CARD } from '../shared/edge'
import { useSpace } from '../shared/space'
import { MoreSettings } from './MoreSettings'
import { Notes } from './Remedies'
import { StocksLine, useOwnLists } from './StocksLine'
import { WayLine } from './WayLine'
import { usePortfolioForm, useStartPortfolio } from './store'

function Line({ label, children }: { label: string; children: ReactNode }) {
  const phone = useSpace() === 'phone'
  return (
    <div className={cx('min-w-0', phone ? 'flex flex-col gap-1.5' : 'grid grid-cols-[4rem_minmax(0,1fr)] gap-x-3')}>
      <p aria-hidden className={cx('text-table font-medium text-fg', !phone && 'pt-1')}>{label}</p>
      <div className="min-w-0">{children}</div>
    </div>
  )
}

/** One setting of the last line: its name beside it, as on the sheet of a form. */
function Item({ label, children }: { label: string; children: ReactNode }) {
  return <div role="group" aria-label={label} className="flex min-w-0 items-center gap-2"><span aria-hidden className="shrink-0 text-table text-fg-2">{label}</span>{children}</div>
}

/** Said while typing: what is wrong with something that was typed. What is only missing waits until somebody wants to start. */
const early = ({ stocks, weights, ...rest }: PortfolioErrors, form: PortfolioForm): PortfolioErrors =>
  ({ ...rest, ...(form.tickers.every((ticker) => form.weights[ticker]?.trim()) && weights && { weights }) })

export function Ask() {
  const { form, change, replace } = usePortfolioForm()
  const [params, setParams] = useSearchParams()
  const { mode, demo } = useAppMode()
  const desk = mode === 'full' || mode === 'demo'
  const own = useOwnLists(desk)
  const stocks = useStocks(desk)
  const { start, busy, refused } = useStartPortfolio()
  const [tried, setTried] = useState(false)
  const ready = mode !== undefined && !own.loading
  const code = form.way === 'code'
  const library = useQuery({ queryKey: LIBRARY_KEY, queryFn: ({ signal }) => fetchLibrary(signal), enabled: code && !demo, staleTime: 30_000, retry: 1 })
  const access = library.data?.code
  const blocked = !code ? undefined : demo ? t('演示模式只允许使用内置方法和多因子策略。')
    : library.isPending ? t('正在读取策略权限…')
      : library.isError ? t('暂时读不到策略权限，请刷新页面重试。')
        : access?.allowed ? undefined : access?.reason || t('这台机器上没有开自己写的代码，现在只能看。')

  // Only for somebody who comes with an empty list; one who empties it himself wants it empty.
  const filled = useRef(form.tickers.length > 0)
  useEffect(() => {
    if (!ready) return
    if (params.get('holdings') === '1') {
      filled.current = true
      usePortfolioForm.getState().selectAccount('')
      const source = usePortfolioForm.getState().form
      const wanted = params.get('method') === 'score' ? { ...source, way: 'score' as const, every: '' as const } : source
      if (own.holdings.usable.length) replace(onlyStocks(wanted, own.holdings.usable.slice(0, MOST), own.values))
      else replace({ ...wanted, tickers: [], weights: {} })
      setParams((current) => {
        const next = new URLSearchParams(current)
        next.delete('holdings')
        next.delete('method')
        return next
      }, { replace: true })
      return
    }
    if (filled.current) return
    filled.current = true
    const list = own.holdings.usable.length > 1 ? own.holdings.usable : own.watched.length > 1 ? own.watched : []
    if (list.length && !usePortfolioForm.getState().form.tickers.length) replace(onlyStocks(form, list.slice(0, FIRST), own.values))
  }, [ready, params])

  const built = useMemo(() => buildPortfolio(form), [form])
  const body = useDebounced<PortfolioBody | null>(built.ok && !blocked ? built.body : null, 400)
  const before = useQuery({ queryKey: portfolioPreflightKey(body), queryFn: ({ signal }) => preflightPortfolio(body!, signal), enabled: body !== null && !blocked, gcTime: 0, staleTime: 60_000, retry: false })
  const said = built.ok ? before.data : undefined
  // What the service refuses is said at once, not when somebody wants to start: an index on the list, with the way to take it off.
  const no = built.ok && before.isError ? refusal(before.error) : null
  const stopped: PortfolioNote[] = no?.status === 422 ? [{ id: 'refused', status: 'warn', text: no.message, tickers: form.tickers.filter((ticker) => /^IDX:/i.test(ticker)), fix: null }] : []
  const phone = useSpace() === 'phone'
  // The service answers with whole tickers in the order of the list: what each was typed as.
  const typed = useMemo(() => new Map((before.data?.stocks ?? []).map(({ ticker }, at) => [ticker, body?.stocks[at]?.ticker ?? ticker])), [before.data])
  const names = useMemo(() => {
    const known = Object.fromEntries(form.tickers.flatMap((ticker) => { const name = stockName(stocks, ticker); return name === stockWord(ticker) ? [] : [[ticker, name]] }))
    return { ...Object.fromEntries((before.data?.stocks ?? []).flatMap(({ ticker, name }) => (name ? [[typed.get(ticker) ?? ticker, name]] : []))), ...known, ...form.names }
  }, [form, stocks.names, before.data])
  const name = (ticker: string) => stockWord(ticker, names[typed.get(ticker) ?? ticker])

  const errors: PortfolioErrors = built.ok ? {} : tried ? built.errors : early(built.errors, form)
  const go = () => {
    if (blocked || busy) return
    setTried(true)
    const now = buildPortfolio(usePortfolioForm.getState().form)
    if (now.ok) void start(now.body)
  }
  const press = useKeptPress(ready || (form.tickers.length > 0 && params.get('holdings') !== '1'), go)
  const every = chosenEvery(form)
  const home = homeOf(form.tickers)
  const begin = <Button variant="primary" icon={Play} disabledReason={blocked} loading={busy || press.waiting} onClick={press.press} className={phone ? 'w-full' : 'ml-auto'}>{t('开始回测')}</Button>

  return (
    <section aria-label={t('测什么')} data-ask="" className={cx(CARD, 'flex min-w-0 flex-col gap-4 px-4 py-4')}>
      <Line label={t('股票')}><StocksLine form={form} names={names} own={own} desk={desk} onChange={replace} problem={errors.stocks} /></Line>
      <Line label={t('怎么分')}><WayLine form={form} onChange={change} errors={errors} names={names} values={own.accountValues} access={{ blocked, rights: access?.rights, run: go }} /></Line>
      <Line label={t('调仓')}>
        <div className="flex min-w-0 flex-wrap items-center gap-x-5 gap-y-2.5">
          <div className="flex min-w-0 items-center gap-2">
            <Select size="sm" aria-label={t('什么时候调仓')} value={every} onChange={(event) => change({ every: event.target.value as Every })} options={everyOf(form).map((value) => ({ value, label: value === 'day' && (code || form.way === 'score') ? t('每个交易日') : EVERY_WORDS[value] }))} className="!w-44" />
            {usesBand(form) && (
              <label className="flex items-center gap-1.5 whitespace-nowrap text-table text-fg-2">
                {t('差')}<span className="w-16"><NumberInput size="sm" value={form.band} onValueChange={(band) => change({ band })} step={1} min={0} placeholder={USUAL.band} aria-label={t('偏离多少个百分点才调')} /></span>{t('个百分点以上')}
              </label>
            )}
          </div>
          <Item label={t('区间')}><PeriodPick span={form} errors={{ start: errors.start, end: errors.end }} onChange={change} /></Item>
          <Item label={t('本金')}>
            <CapitalPick capital={form.capital} currency={home} several={false} error={errors.capital} onChange={(capital) => change({ capital })} />
            {said?.capital_auto && !form.capital && said.stocks.every(({ state }) => state !== 'missing') && <span data-auto-capital="" className={cx('text-table text-fg-3', numeric)}>{t('会用 {amount}', { amount: fmtMoney(said.capital, said.home, { digits: 0, exact: true }) })}</span>}
          </Item>
          {!phone && begin}
        </div>
        {[errors.band, errors.start, errors.end, errors.capital].map((problem) => problem && <p key={problem} role="alert" className="mt-2 text-table text-warn">{problem}</p>)}
      </Line>
      {(said || stopped.length > 0) && <Notes notes={said?.notes ?? stopped} count={form.tickers.length} name={name} onFix={(set) => { if (built.ok) replace(formOf(bodyWith(built.body, set), names)) }} onDrop={(gone) => replace(without(form, gone.map((ticker) => typed.get(ticker) ?? ticker)))} />}
      {refused && !stopped.some(({ text }) => text === refused.message) && (
        <InlineAlert tone="warn" title={t('没有开始')}>
          {(refused.errors.length ? refused.errors.map(({ message }) => message) : [refused.message]).map((message) => <p key={message}>{message}</p>)}
        </InlineAlert>
      )}
      <MoreSettings form={form} onChange={change} errors={errors} />
      {demo && <p className="text-table text-fg-3">{t('演示：行情是程序编的，只能选演示持仓里的股票，结果不保存。')}</p>}
      {/* On a phone the list is long: the button stays in view. */}
      {phone && <div className="sticky bottom-0 z-10 -mx-4 -mb-4 rounded-b-lg border-t border-line bg-surface px-4 py-2.5">{begin}</div>}
    </section>
  )
}
