// What 几种方法一起比 found. One stock: a sentence, the four net values, and a table with a column per method. Several:
// a grid of stock × method, each cell the difference from holding that stock with the number of trades behind it.
// Runs that differ in dates, adjustment or data are said to differ and are not put in an order. The figures are the
// backtests' own; every cell opens its full backtest.
import { Fragment, useMemo, type ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { AlertTriangle, ArrowLeftRight } from 'lucide-react'
import {
  Button, ChartFrame, EmptyState, InlineAlert, LongValue, MethodNote, Panel, TimeSeries, cx, focusRing, numeric, type LineTone, type SeriesLine,
} from '@/components/ui'
import { StockLink } from '@/components/stock'
import { UNAVAILABLE, axisRatio, currencySymbol, toneOf, type Shown } from '@/lib/format'
import { pnlTextClass } from '@/lib/pnlColor'
import {
  FEW_TRADES, FIXED_NOTICE, HOLD, METHOD_NAMES, TIMING_METHODS, cellHref, changeOf, compareProgress, compareReading,
  compareRows, compareSpan, methodTally, type CompareRow, type CompareSpec, type MethodCell, type MethodFigures, type MethodId,
} from '@/features/backtest/compare'
import { bareMoney, drawdownTone, gainTone, gapFigure, moneyText, pctFigure, pointsFigure, ratioFigure, type Tone } from '@/features/backtest/result'
import { ProgressBar } from './ProgressBar'
import type { CompareEntry } from './compareStore'
import type { Holdings } from './hooks'

const TONE: Record<MethodId, LineTone> = { buy_and_hold: 'basis', ma_trend: 'own', rsi_rebound: 'cat2', breakout: 'cat3' }
/** The third colour is dotted by the kit; the holding line is the dashed one. */
const signedAxis = (value: number) => axisRatio(value, { signed: true })
const PERIOD_NAME = { '1y': '近 1 年', '3y': '近 3 年', '5y': '近 5 年' } as const

function Figure({ value, tone = 'flat' }: { value: Shown; tone?: Tone }) {
  return <LongValue value={value} className={cx(numeric, value.text === UNAVAILABLE ? 'text-fg-3' : tone === 'flat' ? 'text-fg' : pnlTextClass(tone))} />
}

/** Failed, stopped or still on its way: what stands where a figure would. */
function Pending({ cell }: { cell: MethodCell }) {
  if (cell.status === 'waiting' || cell.status === 'running') {
    return <span className="text-fg-3" title={cell.note ?? undefined}>{cell.status === 'running' ? '回测中…' : '排队中'}</span>
  }
  return <span className={cell.status === 'failed' ? 'text-warn' : 'text-fg-3'} title={cell.note ?? undefined}>{cell.status === 'failed' ? '没跑成' : '已停止'}</span>
}

// -------------------------------------------------------------------------------------------------
// One stock

interface Line { key: string; label: string; note?: string; show: (figures: MethodFigures) => { value: Shown; tone?: Tone } }

const LINES: Line[] = [
  { key: 'total', label: '总收益', show: (item) => ({ value: pctFigure(item.total), tone: gainTone(item.total) }) },
  { key: 'annual', label: '年化收益', show: (item) => ({ value: pctFigure(item.annual), tone: gainTone(item.annual) }) },
  { key: 'drawdown', label: '最大回撤', show: (item) => ({ value: pctFigure(item.drawdown), tone: drawdownTone(item.drawdown) }) },
  { key: 'sharpe', label: '夏普比率', show: (item) => ({ value: ratioFigure(item.sharpe) }) },
  { key: 'closed', label: '完成交易', show: (item) => ({ value: { text: item.closed === null ? UNAVAILABLE : `${item.closed} 笔` } }) },
  // The currency stands in the row's name: on a phone four amounts share one line.
  { key: 'fees', label: '费用', show: (item) => ({ value: bareMoney(item.fees) }) },
]


function Entry({ line, cell }: { line: Line; cell: MethodCell }) {
  if (!cell.figures) return line.key === 'total' ? <Pending cell={cell} /> : <span className="text-fg-3">—</span>
  if (cell.idle && line.key !== 'closed' && line.key !== 'fees') return <span className="text-fg-3">{line.key === 'total' ? '没有交易' : '—'}</span>
  const { value, tone } = line.show(cell.figures)
  return (
    <span className="inline-flex items-center justify-end gap-1">
      {line.key === 'closed' && cell.few && !cell.idle && <AlertTriangle size={12} aria-label="交易太少" className="shrink-0 text-warn" />}
      <Figure value={value} tone={tone} />
    </span>
  )
}

function MethodTable({ row, spec }: { row: CompareRow; spec: CompareSpec }) {
  const cells = [row.hold, ...row.cells]
  const currency = cells.find((cell) => cell.figures)?.figures?.currency
  const gapOf = (cell: MethodCell) => (cell.method === HOLD ? null : pointsFigure(cell.gap))
  const open = (cell: MethodCell) => (cell.figures
    ? <Link to={cellHref(row.ticker, cell, spec)} aria-label={`打开${METHOD_NAMES[cell.method]}的完整回测`} className={cx('rounded-sm text-accent hover:underline', focusRing)}>完整回测</Link> : null)
  return (
    <Panel padding="none" title="逐项比较">
      {/* One column per method; on a phone the names stand in two lines and every figure still fits. */}
      <table className="w-full table-fixed text-table max-sm:text-caption">
        <caption className="sr-only">四种方法的各项数字</caption>
        <thead>
          <tr className="text-caption text-fg-3">
            <th scope="col" className="w-[19%] px-4 py-2 text-left font-medium max-sm:pl-3 max-sm:pr-0"><span className="sr-only">项目</span></th>
            {cells.map((cell) => (
              <th key={cell.method} scope="col" className="px-2 py-2 text-right font-medium text-fg-2 last:pr-4 max-sm:px-1 max-sm:last:pr-3">{METHOD_NAMES[cell.method]}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {LINES.map((line) => (
            <Fragment key={line.key}>
              <tr className="border-t border-line">
                <th scope="row" className="h-9 whitespace-nowrap px-4 text-left font-normal text-fg-2 max-sm:pl-3 max-sm:pr-0">
                  {line.label}{line.key === 'fees' && currency ? ` ${currencySymbol(currency)}` : ''}
                </th>
                {cells.map((cell) => <td key={cell.method} className="px-2 text-right last:pr-4 max-sm:px-1 max-sm:last:pr-3"><Entry line={line} cell={cell} /></td>)}
              </tr>
              {line.key === 'total' && (
                <tr className="border-t border-line">
                  <th scope="row" className="h-9 whitespace-nowrap px-4 text-left font-normal text-fg-2 max-sm:pl-3 max-sm:pr-0">和持有比<span className="block text-caption text-fg-3">百分点</span></th>
                  {cells.map((cell) => {
                    const gap = gapOf(cell)
                    return (
                      <td key={cell.method} className="px-2 text-right last:pr-4 max-sm:px-1 max-sm:last:pr-3">
                        {gap === null || cell.gap === null ? <span className="text-fg-3">—</span> : <Figure value={gap} tone={toneOf(cell.gap)} />}
                      </td>
                    )
                  })}
                </tr>
              )}
            </Fragment>
          ))}
          <tr className="border-t border-line">
            <th scope="row" className="h-10 px-4 text-left font-normal text-fg-2 max-sm:pl-3 max-sm:pr-0"><span className="sr-only">明细</span></th>
            {cells.map((cell) => <td key={cell.method} className="px-2 text-right last:pr-4 max-sm:px-1 max-sm:last:pr-3">{open(cell)}</td>)}
          </tr>
        </tbody>
      </table>
    </Panel>
  )
}

function OneStock({ row, spec }: { row: CompareRow; spec: CompareSpec }) {
  const cells = [row.hold, ...row.cells]
  // The first line lies on top: the methods over the one they are compared with.
  const drawn = [...row.cells, row.hold].filter((cell) => cell.figures?.curve && !cell.idle)
  const dates = useMemo(() => {
    const longest = drawn.map((cell) => cell.figures!.curve!.dates).sort((a, b) => b.length - a.length)[0]
    return longest ?? []
  }, [drawn.map((cell) => cell.figures!.runId).join()]) // eslint-disable-line react-hooks/exhaustive-deps
  const lines = useMemo<SeriesLine[]>(() => drawn.map((cell) => {
    const curve = cell.figures!.curve!
    const at = new Map(curve.dates.map((date, index) => [date, curve.values[index]]))
    const values = dates.map((date) => at.get(date) ?? null)
    const changes = values.map(changeOf)
    return {
      id: cell.method, label: METHOD_NAMES[cell.method], tone: TONE[cell.method], dash: cell.method === HOLD || undefined,
      values: values.map((value) => (value === null ? null : value - 1)),
      display: changes.map((change) => (change === null ? null : gapFigure(change).text)),
    }
  }), [dates, drawn.length]) // eslint-disable-line react-hooks/exhaustive-deps
  const reading = row.settled ? compareReading(row) : null
  const waiting = cells.some((cell) => cell.status === 'waiting' || cell.status === 'running')
  return (
    <>
      {row.mismatch.length > 0 && (
        <InlineAlert tone="warn" title="这几次回测用的日期或数据不一样，不排高低">
          <ul className={numeric}>{row.mismatch.map((text) => <li key={text}>{text}。</li>)}</ul>
        </InlineAlert>
      )}
      {row.problem && row.settled && <InlineAlert tone="warn" title="没有可以比较的结果">{row.problem}</InlineAlert>}
      {reading && !row.problem && !row.mismatch.length && (
        <div data-compare-reading="" className="flex flex-col gap-1">
          <p className="text-title font-normal leading-7 text-fg">{reading[0]}</p>
          {reading.slice(1).map((text) => <p key={text} className="text-body text-fg-2">{text}</p>)}
        </div>
      )}
      {(drawn.length > 0 || waiting) && (
        <section aria-label="四种方法的净值走势" data-chart="compare" className="min-w-0">
          <ChartFrame
            title="净值走势"
            state={drawn.length ? 'ready' : 'loading'}
            busy={waiting && drawn.length > 0}
            readoutFigures={4}
            legend={cells.filter((cell) => cell.figures && !cell.idle).map((cell) => ({
              id: cell.method, label: METHOD_NAMES[cell.method], value: pctFigure(cell.figures!.total).text, tone: TONE[cell.method], dash: cell.method === HOLD || undefined,
            }))}
            caption="相对本金的涨跌，已扣佣金、税费和滑点。"
          >
            <TimeSeries label="四种方法的净值走势，相对本金的涨跌" dates={dates} lines={lines} baseline={{ value: 0, label: '本金' }} formatAxis={signedAxis} />
          </ChartFrame>
        </section>
      )}
      <MethodTable row={row} spec={spec} />
    </>
  )
}

// -------------------------------------------------------------------------------------------------
// Several stocks

function GapCell({ row, cell, spec, named = false }: { row: CompareRow; cell: MethodCell; spec: CompareSpec; named?: boolean }) {
  const name = row.name ?? row.ticker
  let body: ReactNode
  if (cell.figures && cell.idle) body = <span className="text-fg-3">没有交易</span>
  else if (cell.figures && cell.gap !== null) {
    const gap = pointsFigure(cell.gap)
    body = (
      <>
        <span className={cx('text-body font-medium', pnlTextClass(toneOf(cell.gap)))}>{gap.text}</span>{' '}
        <span className={cx('text-caption', cell.few ? 'text-warn' : 'text-fg-3')}>{cell.figures.closed ?? 0} 笔</span>
      </>
    )
  } else if (cell.figures) body = <span className="text-fg-3">不比较</span>
  else body = <Pending cell={cell} />
  const content = (
    <>
      {named && <span className="text-caption text-fg-3">{METHOD_NAMES[cell.method]}</span>}{' '}
      {body}
    </>
  )
  const box = cx('flex min-h-14 w-full flex-col items-end justify-center gap-0 rounded-md px-2 py-1 text-table', named && 'items-start', numeric)
  if (!cell.figures) return <span className={box}>{content}</span>
  return (
    <Link
      to={cellHref(row.ticker, cell, spec)}
      title={`${pctFigure(cell.figures.total).text}，打开完整回测`}
      // What the cell shows comes first and in its own words, so it can be asked for by voice.
      aria-label={`${name}：${METHOD_NAMES[cell.method]} ${cell.idle ? '没有交易' : cell.gap === null ? '不比较' : `${pointsFigure(cell.gap).text} ${cell.figures.closed ?? 0} 笔，和一直持有相差的百分点和交易笔数`}。打开完整回测`}
      className={cx(box, 'hover:bg-surface-2', focusRing)}
    >
      {content}
    </Link>
  )
}

function StockName({ row, desk }: { row: CompareRow; desk: boolean }) {
  const code = <span className={numeric}>{row.ticker}</span>
  return desk
    ? <StockLink ticker={row.ticker} name={row.name} sub={code} />
    : <div className="min-w-0 py-1.5"><span className="block truncate font-medium text-fg">{row.name ?? row.ticker}</span><span className="text-caption text-fg-3">{code}</span></div>
}

const RowNote = ({ row }: { row: CompareRow }) => (row.settled && (row.problem || row.mismatch.length) ? (
  <p className="pb-2 text-caption text-warn">{row.problem ?? `数据不一致，不比较：${row.mismatch.join('；')}`}</p>
) : null)

function Grid({ rows, spec, desk }: { rows: CompareRow[]; spec: CompareSpec; desk: boolean }) {
  const settled = rows.every((row) => row.settled)
  const tally = methodTally(rows)
  const held = (row: CompareRow) => (row.hold.figures && !row.hold.idle
    ? <Figure value={pctFigure(row.hold.figures.total)} tone={gainTone(row.hold.figures.total)} /> : row.hold.figures ? <span className="text-fg-3">买不进</span> : <Pending cell={row.hold} />)
  return (
    <Panel
      padding="none"
      title="和一直持有相差多少"
      description="总收益减去同一只股票一直持有的收益（百分点）。点一格看完整回测。"
      actions={(
        <MethodNote align="end">
          <p>每一格是一次单独的回测：同样的起止日期、每只同样的本金、同样的佣金、税费和滑点，方法都用默认参数。</p>
          <p>“笔”是买入后又卖出的完整交易；少于 {FEW_TRADES} 笔用橙色标出，几笔交易的结果多半是运气。</p>
        </MethodNote>
      )}
    >
      <table className="w-full table-fixed text-table max-md:hidden">
        <caption className="sr-only">各只股票用三种方法和一直持有的差距</caption>
        <thead>
          <tr className="border-t border-line text-caption text-fg-3">
            <th scope="col" className="w-[34%] px-4 py-2 text-left font-medium">标的</th>
            <th scope="col" className="px-2 py-2 text-right font-medium">一直持有</th>
            {TIMING_METHODS.map((method) => <th key={method} scope="col" className="px-4 py-2 text-right font-medium text-fg-2">{METHOD_NAMES[method]}</th>)}
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row.ticker} data-compare-row={row.ticker} className="border-t border-line align-middle">
              <th scope="row" className="min-w-0 px-4 text-left font-normal"><StockName row={row} desk={desk} /><RowNote row={row} /></th>
              <td className="px-2 text-right">{held(row)}</td>
              {row.cells.map((cell) => <td key={cell.method} className="px-2 py-0.5"><GapCell row={row} cell={cell} spec={spec} /></td>)}
            </tr>
          ))}
        </tbody>
        {settled && (
          <tfoot>
            <tr className="border-t border-line bg-surface-2">
              <th scope="row" colSpan={2} className="h-10 px-4 text-left font-medium text-fg">跑赢一直持有的有几只</th>
              {tally.map((item) => <td key={item.method} className={cx('px-4 text-right font-medium text-fg', numeric)}>{item.compared ? `${item.ahead} / ${item.compared}` : '—'}</td>)}
            </tr>
          </tfoot>
        )}
      </table>
      {/* A phone: a block per stock, the methods named in each. */}
      <ul aria-label="各只股票和一直持有的差距" className="divide-y divide-line border-t border-line md:hidden">
        {rows.map((row) => (
          <li key={row.ticker} data-compare-row={row.ticker} className="px-4 py-2">
            <div className="flex min-w-0 items-start justify-between gap-3">
              <div className="min-w-0"><StockName row={row} desk={desk} /></div>
              <div className={cx('shrink-0 py-1.5 text-right text-table', numeric)}><span className="mr-2 text-caption text-fg-3">一直持有</span>{held(row)}</div>
            </div>
            <div className="-mx-2 grid grid-cols-3 gap-1">{row.cells.map((cell) => <GapCell key={cell.method} row={row} cell={cell} spec={spec} named />)}</div>
            <RowNote row={row} />
          </li>
        ))}
        {settled && (
          <li className="bg-surface-2 px-4 py-2">
            <p className="text-table font-medium text-fg">跑赢一直持有的有几只</p>
            <dl className="-mx-2 grid grid-cols-3 gap-1">
              {tally.map((item) => (
                <div key={item.method} className="px-2">
                  <dt className="text-caption text-fg-3">{METHOD_NAMES[item.method]}</dt>
                  <dd className={cx('text-body font-medium text-fg', numeric)}>{item.compared ? `${item.ahead} / ${item.compared}` : '—'}</dd>
                </div>
              ))}
            </dl>
          </li>
        )}
      </ul>
    </Panel>
  )
}

function gridReading(rows: CompareRow[]): string {
  const tally = methodTally(rows)
  const compared = tally.reduce((sum, item) => sum + item.compared, 0)
  const ahead = tally.reduce((sum, item) => sum + item.ahead, 0)
  if (!compared) return '没有可以和一直持有比较的结果。'
  const few = rows.flatMap((row) => row.cells).filter((cell) => cell.gap !== null && cell.few).length
  return `${rows.length} 只股票、三种方法，能和一直持有比较的有 ${compared} 格，其中 ${ahead} 格跑赢。`
    + (few ? `有 ${few} 格完成的交易不到 ${FEW_TRADES} 笔（橙色），结果多半是运气。` : '')
}

// -------------------------------------------------------------------------------------------------

export interface CompareViewProps {
  spec: CompareSpec
  entry: CompareEntry | undefined
  onStart: () => void
  onStop: () => void
  holdings: Holdings
  desk: boolean
}

export function CompareView({ spec, entry, onStart, onStop, holdings, desk }: CompareViewProps) {
  if (!entry) {
    const count = spec.tickers.length
    return (
      <Panel>
        <EmptyState
          icon={ArrowLeftRight}
          title={count ? `${count === 1 ? holdings.names.get(spec.tickers[0]) ?? spec.tickers[0] : `${count} 只股票`} · ${PERIOD_NAME[spec.period]}` : '同一段历史，几种方法放在一起比'}
          description={count
            ? '同样的日期、本金和费用，各跑一遍一直持有、均线趋势、超跌反弹、突破。链接里记的是这份设定，每次打开都要点一下才运行。'
            : '在表单里填入持仓，或加几个代码。'}
          action={count ? <Button onClick={onStart}>开始比较</Button> : undefined}
        />
      </Panel>
    )
  }
  // Until a run has answered, a stock is called what the holdings call it.
  const rows = compareRows(spec, entry.cells).map((row) => ({ ...row, name: row.name ?? holdings.names.get(row.ticker) ?? null }))
  const progress = compareProgress(spec, entry.cells)
  const running = entry.status === 'running'
  const span = compareSpan(rows)
  const one = rows.length === 1 ? rows[0] : null
  const figures = rows.flatMap((row) => [row.hold, ...row.cells]).find((cell) => cell.figures)?.figures
  const demo = Boolean(figures?.demo)
  const failed = rows.flatMap((row) => [row.hold, ...row.cells]).filter((cell) => cell.status === 'failed').length
  const busy = Object.values(entry.cells).some((cell) => cell.status === 'waiting' && cell.note)
  return (
    <article aria-label="比较结果" className="flex min-w-0 flex-col gap-6">
      <header className="flex min-w-0 flex-col gap-2">
        <div>
          <h2 className="text-title text-fg">
            {one ? <>{one.name && one.name !== one.ticker ? `${one.name} ` : ''}<span className={cx('font-normal text-fg-2', numeric)}>{one.ticker}</span></> : `${rows.length} 只股票`} · 四种方法
          </h2>
          <p className={cx('text-table text-fg-3', numeric)}>
            {[
              span ? `${span.first} 至 ${span.last}（${PERIOD_NAME[spec.period]}）` : PERIOD_NAME[spec.period],
              one && figures?.capital ? `本金 ${moneyText(figures.capital, figures.currency)}` : `每只本金 ${spec.capital || '100,000'}（各自的货币）`,
              '参数都是默认值', demo ? '演示数据，不是真实行情' : null,
            ].filter(Boolean).join(' · ')}
          </p>
        </div>
        {!one && !running && <p className="text-title font-normal leading-7 text-fg" data-compare-reading="">{gridReading(rows)}</p>}
      </header>
      {running && (
        <div role="status" aria-label="比较进度" className="flex flex-col gap-2">
          <div className="flex items-center justify-between gap-3 text-body text-fg">
            <p className={numeric}>已完成 {progress.done} / {progress.total} 次回测{busy ? '，服务正忙，正在排队' : ''}</p>
            <Button size="sm" onClick={onStop}>停止</Button>
          </div>
          <ProgressBar label="已完成的回测" value={progress.done} max={progress.total} />
        </div>
      )}
      {entry.status === 'stopped' && <InlineAlert action={<Button size="sm" onClick={onStart}>重新比较</Button>}>已停止，只有一部分结果。</InlineAlert>}
      {failed > 0 && !running && (
        <InlineAlert tone="warn" title={`有 ${failed} 次回测没有跑成`} action={<Button size="sm" onClick={onStart}>再比较一次</Button>}>
          {[...new Set(rows.flatMap((row) => [row.hold, ...row.cells]).filter((cell) => cell.status === 'failed').map((cell) => cell.note))].join('；')}
        </InlineAlert>
      )}
      {one ? <OneStock row={one} spec={spec} /> : <Grid rows={rows} spec={spec} desk={desk} />}
      {!one && holdings.refused.length > 0 && (
        <p className="text-table text-fg-3">没有放进来的持仓：{holdings.refused.map((item) => `${item.name}（${item.refused}）`).join('；')}</p>
      )}
      <p className="flex items-start gap-2 text-table text-fg-2" data-compare-notice="">
        <AlertTriangle size={14} aria-hidden className="mt-[3px] shrink-0 text-warn" />
        <span>{FIXED_NOTICE}</span>
      </p>
    </article>
  )
}
