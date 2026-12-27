// The answer of a search from the top down: the stocks, what the search found, every setting on the maps, whether the order held, what
// choosing again and again was worth, and all the figures. One setting is shown everywhere at once.
import { useEffect, useMemo, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Button, InlineAlert, cx, focusRing, numeric, toast } from '@/components/ui'
import type { LibraryItem, RunBody3 } from '@/features/backtest/contract'
import { runPath } from '@/features/backtest/model'
import { codeOf } from '@/features/backtest/bars3'
import { aimShort, carried, idle, isFull, runOf, settingText, tooPoor, type SearchResult, type SearchedStock, type TriedRow } from '@/features/backtest/search3'
import { fetchRunState, refusal, startRun3 } from '@/services/backtest'
import { t } from '@/lib/i18n'
import { here } from '../hooks'
import { SHEET } from '../shared/edge'
import { useSpace } from '../shared/space'
import { Finding } from './Finding'
import { SplitBar } from './HowPicked'
import { Ranks } from './Ranks'
import { SpreadView } from './SpreadView'
import { StocksTable } from './StocksTable'
import { TryMaps } from './TryMaps'
import { TryTable } from './TryTable'
import { WalkLine } from './WalkLine'
import { Return, aimText } from './figures'

interface SearchViewProps {
  result: SearchResult
  method: LibraryItem | null
  /** While the mode of the app is not known nothing is kept. */
  unkept: boolean
  /** The same search once more with this capital; '' is 自动. Left out while one runs. */
  onCapital?: (capital: string) => void
}

export function SearchView(props: SearchViewProps) {
  return props.result.kind === 'stocks' ? <Spread {...props} /> : <Settings {...props} />
}

/** The typed capital was too small for some of the stocks: one click gives each what is enough. */
function PoorNote({ result, onCapital }: Pick<SearchViewProps, 'result' | 'onCapital'>) {
  const poor = tooPoor(result)
  if (!poor.length || result.tickers.length < 2) return null
  return (
    <InlineAlert tone="warn" action={onCapital && <Button size="sm" onClick={() => onCapital('')}>{t('本金改成自动，再找一次')}</Button>}>
      {t('{names}：这笔本金不够买一手，或者有些日子不够。', { names: poor.map(({ ticker, name }) => name ?? codeOf(ticker)).join(t('、')) })}
    </InlineAlert>
  )
}

/** Starts a setting as a run of its own and goes there, unless the person went elsewhere in the meantime. */
function useOpenRun(result: SearchResult, unkept: boolean) {
  const navigate = useNavigate()
  return async (stock: SearchedStock, row: Pick<TriedRow, 'params'>, body: RunBody3 = runOf(result, stock, row)) => {
    const still = here()
    try {
      const { run_id } = await startRun3({ ...body, ...(unkept && { save: false }) })
      if (still()) navigate(runPath(run_id))
      else toast.success(t('回测已经开始'), { action: { label: t('看结果'), onClick: () => navigate(runPath(run_id)) } })
    } catch (exc) {
      toast.warn(t('回测没有开始：{message}', { message: refusal(exc).message }))
    }
  }
}

function Spread({ result, method, unkept, onCapital }: SearchViewProps) {
  const start = useOpenRun(result, unkept)
  const [opening, setOpening] = useState<string | null>(null)
  const open = async (stock: SearchedStock) => {
    if (opening) return
    setOpening(stock.ticker)
    await start(stock, { params: {} })
    setOpening(null)
  }
  return (
    <div className="flex min-w-0 flex-col gap-4">
      <PoorNote result={result} onCapital={onCapital} />
      <SpreadView result={result} params={method?.params ?? []} opening={opening} onOpen={(stock) => void open(stock)} />
      <Caveats result={result} />
    </div>
  )
}

/** What to keep in mind about the figures; nothing where there are none. */
const Caveats = ({ result: { caveats: lines, tickers } }: { result: SearchResult }) => (lines.length > 0 && tickers.some(isFull) ? <ul className="flex flex-col gap-0.5 pb-6 text-caption text-fg-3">{lines.map((text) => <li key={text}>{text}</li>)}</ul> : null)

function Settings({ result, method, unkept, onCapital }: SearchViewProps) {
  const space = useSpace()
  const navigate = useNavigate()
  const start = useOpenRun(result, unkept)
  const [ticker, setTicker] = useState(result.tickers[0]?.ticker ?? '')
  const [chosen, setChosen] = useState<TriedRow | null>(null)
  const [opening, setOpening] = useState<TriedRow | null>(null)
  useEffect(() => {
    setTicker(result.tickers[0]?.ticker ?? '')
    setChosen(null)
  }, [result])
  const stock = result.tickers.find((item) => item.ticker === ticker) ?? result.tickers[0]
  const params = useMemo(() => method?.params ?? [], [method])
  const several = result.tickers.length > 1

  const open = async (row: TriedRow) => {
    if (opening || !stock) return
    // The picked setting was run over the whole time already, with every check: that run is opened while the service still has it.
    setOpening(row)
    const done = row === stock.rows?.[0] ? stock.best_run : null
    const kept = done ? await fetchRunState(done.run_id).then(() => true, () => false) : false
    if (kept) navigate(runPath(done!.run_id))
    else await start(stock, row, done?.request)
    setOpening(null)
  }
  if (!stock) return null
  const metric = stock.metric_used ?? result.metric
  const row = isFull(stock) ? (chosen && stock.rows.includes(chosen) ? chosen : stock.rows[0]) : null
  // The column beside the maps is there only when it has something to say.
  const ranked = space === 'wide' && isFull(stock) && carried(stock.rows) !== null
  const enough = several ? undefined : stock.fix?.set.capital
  const more = enough !== undefined && onCapital && <Button size="sm" onClick={() => onCapital(String(enough))}>{t('{label}，再找一次', { label: stock.fix!.label })}</Button>
  return (
    <div data-search={result.sweep_id} className="flex min-w-0 flex-col gap-4">
      <PoorNote result={result} onCapital={onCapital} />
      {several && <StocksTable result={result} params={params} chosen={stock.ticker} onChoose={(next) => { setTicker(next); setChosen(null) }} />}
      {!isFull(stock) || !row ? <InlineAlert tone="warn" title={t('{name}没有结果', { name: stock.name ?? codeOf(stock.ticker) })} action={more || undefined}>{stock.note ?? stock.error ?? t('没有返回结果')}</InlineAlert> : (
        <>
          <div className={cx(SHEET, 'flex flex-col gap-3')}>
            <div className={cx('flex min-w-0 gap-x-8 gap-y-2', space === 'phone' || space === 'slim' ? 'flex-col' : 'items-end justify-between')}>
              <p className={cx('min-w-0 truncate text-table text-fg-2', numeric)}>
                <span className="font-medium text-fg">{stock.name ?? codeOf(stock.ticker)}</span> · {result.preset_name} · {t('试了 {count} 组', { count: stock.rows.length })}{result.skipped > 0 && t('，跳过 {count} 组互相矛盾的', { count: result.skipped })}
              </p>
              <div className={space === 'phone' || space === 'slim' ? 'w-full' : 'w-[26rem]'}><SplitBar ratio={result.train_ratio} train={stock.train} test={stock.test} /></div>
            </div>
            {stock.counts_text && <p data-counts-from="" className="text-table text-fg-2">{stock.counts_text}</p>}
            {metric !== result.metric && <p className="text-table text-fg-2">{t('训练期太短，算不出{wanted}，改按{used}挑。', { wanted: aimShort(result.metric), used: aimShort(metric) })}</p>}
            {stock.note && <InlineAlert tone="warn" action={more || undefined}>{stock.note}</InlineAlert>}
            {stock.notes && stock.notes.length > 0 && <ul className="flex flex-col gap-0.5 text-table text-fg-2">{stock.notes.map((text) => <li key={text}>{text}</li>)}</ul>}
            <Finding stock={stock} result={result} params={params} opening={opening === stock.rows[0]} onOpen={() => void open(stock.rows[0])} />
          </div>
          {stock.rows.length > 1 && <div className={cx(SHEET, 'grid gap-x-8 gap-y-6 pt-4', ranked && 'grid-cols-[minmax(0,1fr)_226px]')}>
            <div className="flex min-w-0 flex-col gap-3">
              <TryMaps {...{ stock, result, metric, params, selected: row }} onSelect={setChosen} />
              {row !== stock.rows[0] && (
                <div data-chosen="" className={cx('flex min-w-0 flex-wrap items-center gap-x-4 gap-y-1 rounded-md bg-accent/10 px-3 py-1.5 text-table text-fg-2', numeric)}>
                  <span className="font-medium text-fg">{settingText(result, row, params)}</span>
                  <span>{t('训练期第 {rank}', { rank: row.train_rank })} · {aimText(idle(row.train) ? null : row.train[metric], metric)}</span>
                  <span>{t('样本外第 {rank}', { rank: row.test_rank })} · {aimText(idle(row.test) ? null : row.test[metric], metric)}</span>
                  <span>{t('样本外收益')} <Return value={idle(row.test) ? null : row.test.total_return} /></span>
                  <span className="ml-auto flex gap-1"><Button size="sm" variant="ghost" loading={opening === row} onClick={() => void open(row)}>{t('打开回测')}</Button><Button size="sm" variant="ghost" onClick={() => setChosen(null)}>{t('回到第一名')}</Button></span>
                </div>
              )}
            </div>
            <Ranks {...{ stock, result, params, selected: row }} onSelect={setChosen} />
          </div>}
          {stock.walk_forward && stock.walk_forward.dates.length > 1 && <div className={cx(SHEET, 'pt-4')}><WalkLine walk={stock.walk_forward} name={stock.name ?? codeOf(stock.ticker)} currency={stock.currency} result={result} params={params} /></div>}
          <TryTable {...{ stock, result, metric, params, selected: row, opening }} onSelect={setChosen} onOpen={(next) => void open(next)} />
          {stock.failed && stock.failed.length > 0 && <Failed result={result} params={params} failed={stock.failed} />}
        </>
      )}
      <Caveats result={result} />
    </div>
  )
}

/** Settings that did not come to an end: said, with the reason, because their absence would pass unnoticed. */
function Failed({ result, params, failed }: { result: SearchResult; params: LibraryItem['params']; failed: NonNullable<SearchedStock['failed']> }) {
  return (
    <details className="text-table text-fg-2">
      <summary className={cx('w-fit cursor-pointer rounded-sm', focusRing)}>{t('有 {count} 组没有算出来，不在上面', { count: failed.length })}</summary>
      <ul className="mt-1 flex flex-col gap-0.5 pl-4">{failed.map((item) => <li key={settingText(result, item, params)} className={numeric}><span className="text-fg">{settingText(result, item, params)}</span>{t('：')}{item.error}</li>)}</ul>
    </details>
  )
}
