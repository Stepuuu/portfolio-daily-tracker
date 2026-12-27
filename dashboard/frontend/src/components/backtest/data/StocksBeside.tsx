// Two to six stocks beside each other: every line starts at the same point on the first day all of them have, dividends counted in, and a
// table says how alike they move from day to day. A stock pointed at in the table is brought forward on the chart.
import { useMemo, useState, type ReactNode } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { ChevronLeft, Plus, X } from 'lucide-react'
import { Button, IconButton, Popover, SegmentedControl, Skeleton, cx, focusRing, numeric } from '@/components/ui'
import { usePageTitle } from '@/components/shell/usePageTitle'
import type { DataCompare, UpdateJob } from '@/features/backtest/contract'
import { codeOf, heardHere, monthsBefore, nameOf, type StockItem } from '@/features/backtest/bars3'
import { axisRatio, fmtNumber, fmtPct, toneOf } from '@/lib/format'
import { pnlTextClass } from '@/lib/pnlColor'
import { t, tc } from '@/lib/i18n'
import { compareKey, fetchCompare, refusal } from '@/services/backtest'
import { SHEET } from '../shared/edge'
import { BacktestFrame, FrameBar } from '../shared/BacktestFrame'
import { LookKey } from '../shared/ChartReadout'
import type { LineLook } from '../shared/chartTheme'
import { changeText, chartWords } from '../shared/chartWords'
import { ChartPlace, Unreachable } from '../shared/PageStates'
import { useSpace } from '../shared/space'
import { TimeChart } from './TimeChart'
import { ONE_LINE } from './BarsReadout'
import { StockField } from './StockField'
import { PRESSED } from './BarsChart'
import { LIST_PATH, MOST_BESIDE, besidePath, stockPath } from './paths'
import type { TimeScene } from './timeEngine'
import { useUpdates } from './updates'

type Years = '1' | '3' | '5' | '10' | 'all'
const YEARS: { value: Years; label: string }[] = [{ value: '1', label: t('1年') }, { value: '3', label: t('3年') }, { value: '5', label: t('5年') }, { value: '10', label: t('10年') }, { value: 'all', label: t('全部') }]

/** Six lines that differ in more than their colour. */
const LOOKS: LineLook[] = [
  { token: 'accent', width: 2, style: 'solid' }, { token: 'chart-2', width: 1.5, style: 'solid' }, { token: 'chart-3', width: 1.5, style: 'dotted' },
  { token: 'text', width: 1, style: 'solid' }, { token: 'text-3', width: 1, style: 'dashed' }, { token: 'chart-2', width: 1.5, style: 'dashed' },
]

export interface StocksBesideProps {
  tickers: string[]
  items: StockItem[]
  desk: boolean
  job: UpdateJob | null
  readOnlyReason?: string
  notes?: ReactNode
}

export function StocksBeside(props: StocksBesideProps) {
  usePageTitle(t('放在一起看'))
  return (
    <BacktestFrame place="data" bar={<Bar {...props} />}>
      <h1 className="sr-only">{t('放在一起看')}</h1>
      {props.notes}
      <Body {...props} />
    </BacktestFrame>
  )
}

function Bar({ tickers, items, desk }: StocksBesideProps) {
  const phone = useSpace() === 'phone'
  const navigate = useNavigate()
  const go = (next: string[]) => navigate(next.length > 1 ? besidePath(next) : next.length ? stockPath(next[0]) : LIST_PATH, { replace: true })
  const name = (ticker: string) => nameOf(items.find((item) => item.ticker === ticker) ?? { ticker, name: null })
  const others = items.filter((item) => !tickers.includes(item.ticker))
  return (
    <FrameBar label={t('放在一起看：操作')}>
      <Link to={LIST_PATH} aria-label={t('回到存过的股票')} className={cx('grid h-7 w-7 shrink-0 place-items-center rounded-md text-fg-2 hover:bg-fg/[.06] hover:text-fg', focusRing)}><ChevronLeft size={16} aria-hidden /></Link>
      <ul className="flex min-w-0 items-center gap-1.5 overflow-x-auto [scrollbar-width:none]">
        {tickers.map((ticker) => (
          <li key={ticker} className="flex h-7 shrink-0 items-center gap-1 rounded-md border border-line-input/40 bg-surface pl-2 text-table">
            <Link to={stockPath(ticker)} className={cx('whitespace-nowrap rounded-sm font-medium text-fg hover:underline', focusRing)}>{name(ticker)}</Link>
            <IconButton icon={X} size="sm" label={t('去掉{name}', { name: name(ticker) })} tipSide="bottom" onClick={() => go(tickers.filter((item) => item !== ticker))} className="h-6 w-6" />
          </li>
        ))}
      </ul>
      {tickers.length < MOST_BESIDE && (
        <Popover label={t('加一只')} className="w-72" trigger={<Button size="sm" variant="ghost" icon={Plus}>{phone ? null : t('加一只')}<span className={phone ? 'sr-only' : 'hidden'}>{t('加一只')}</span></Button>}>
          {(close) => (
            <div className="flex flex-col gap-2">
              <StockField desk={desk} autoFocus label={t('加一只')} onPick={(ticker) => { close(); go([...new Set([...tickers, ticker])]) }} />
              <ul className="max-h-64 overflow-y-auto">
                {others.map((item) => (
                  <li key={item.ticker}><button type="button" onClick={() => { close(); go([...tickers, item.ticker]) }} className={cx('flex h-8 w-full items-center gap-2 rounded-md px-2 text-left text-table text-fg hover:bg-surface-2 coarse:h-11', focusRing)}><span className="truncate">{nameOf(item)}</span><span className={cx('text-caption text-fg-3', numeric)}>{codeOf(item.ticker)}</span></button></li>
                ))}
              </ul>
            </div>
          )}
        </Popover>
      )}
    </FrameBar>
  )
}

/** Lines of which one has grown this many times as much as another are drawn so that the same rise has the same height. */
const FAR_APART = 4

function Body({ tickers, items, readOnlyReason, job }: StocksBesideProps) {
  const phone = useSpace() === 'phone'
  const { start } = useUpdates()
  const [years, setYears] = useState<Years>('5')
  const [chosen, setLog] = useState<boolean | null>(null)
  const end = items.filter((item) => tickers.includes(item.ticker)).map(({ last }) => last).sort()[0] ?? new Date().toISOString().slice(0, 10)
  const from = years === 'all' ? '1990-01-01' : monthsBefore(end, 12 * parseInt(years, 10))
  const query = useQuery({
    queryKey: compareKey(tickers, from), queryFn: ({ signal }) => fetchCompare(tickers, from, undefined, signal), staleTime: 60_000, retry: false,
    placeholderData: (old) => (old?.lines.map(({ ticker }) => ticker).concat(old.missing).sort().join() === [...tickers].sort().join() ? old : undefined),
  })
  const answer = query.data ?? null
  const log = useMemo(() => {
    const all = answer?.lines.flatMap(({ values }) => values.filter((value): value is number => value !== null)) ?? []
    return chosen ?? all.reduce((most, value) => Math.max(most, value), 1) / all.reduce((least, value) => Math.min(least, value), 1) > FAR_APART
  }, [answer, chosen])
  const missing = answer?.missing ?? []
  const picture = () => {
    if (!answer) return query.isError ? <Unreachable what={t('不能放在一起看')} error={refusal(query.error)} onRetry={() => void query.refetch()} /> : <div role="status" aria-label={t('正在读取行情')}><Skeleton h={390} className="rounded-lg" /></div>
    if (answer.dates.length > 1) return <Lines answer={answer} phone={phone} busy={query.isPlaceholderData} log={log} />
    return missing.length < tickers.length && <ChartPlace short><p className="text-body text-fg">{t('这几只没有共同的交易日，没法放在一起看。')}</p></ChartPlace>
  }
  return (
    <>
      {missing.length > 0 && (
        <p className="flex flex-wrap items-center gap-2 text-table text-fg">
          {t('还没有存过：{list}。', { list: missing.map(codeOf).join(t('、')) })}
          <Button size="sm" loading={job?.status === 'running'} disabledReason={readOnlyReason} onClick={() => void start(missing)}>{t('下载')}</Button>
        </p>
      )}
      <div className="flex min-w-0 flex-col gap-0.5">
        <div role="toolbar" aria-label={t('图的工具')} className={cx('flex items-center gap-2', phone ? 'h-10' : 'h-8')}>
          <SegmentedControl<Years> size="sm" ariaLabel={t('看多久')} value={years} onChange={setYears} options={YEARS} />
          <Button size="sm" variant="ghost" aria-pressed={log} title={t('同样的涨幅画成同样的高度')} onClick={() => setLog(!log)} className={cx(log && PRESSED)}>{tc('chart', '对数')}</Button>
        </div>
        {picture()}
      </div>
    </>
  )
}


/** What a line has gained by a day; none where its prices are in doubt: the line is drawn, the figure is not given. */
const gainAt = (line: DataCompare['lines'][number], index: number): string => (line.problem || line.values[index] === null ? '—' : changeText(line.values[index]! - 1))
const plain = (value: number | null) => (value === null ? '—' : fmtPct(value, { ratio: true, digits: 2 })) // exact-ok: two places, as the returns beside it

function Lines({ answer, phone, busy, log }: { answer: DataCompare; phone: boolean; busy: boolean; log: boolean }) {
  const [stressed, setStressed] = useState<string | null>(null)
  const { dates, lines } = answer
  const scene = useMemo<TimeScene>(() => {
    const words = chartWords(() => dates, lines[0]?.currency ?? 'CNY')
    return {
      dates, marks: [], bands: [], day: words.day, tick: words.tick,
      panes: [{
        id: 'net', height: phone ? 220 : 340, log, margins: { top: phone && lines.length > 2 ? 0.2 : 0.12, bottom: 0.06 }, guides: [100], zero: 100, value: words.net, mark: (value) => axisRatio(Number((value / 100 - 1).toPrecision(12)), { signed: true }), // exact-ok: a mark of the axis
        // The first line lies on top.
        lines: lines.map((line, at) => ({ key: line.ticker, look: LOOKS[at % LOOKS.length], values: line.values.map((value) => (value === null ? null : value * 100)) })).reverse(),
      }],
    }
  }, [dates, lines, phone, log])
  const names = lines.map((line) => line.name ?? codeOf(line.ticker))
  const unasked = names.filter((_, at) => lines[at].dividends === false)
  const sorted = lines.map((line, at) => ({ line, at })).filter(({ line }) => line.total_return !== null).sort((a, b) => b.line.total_return! - a.line.total_return!)
  const pairs = answer.correlation.flatMap((row, a) => row.flatMap((value, b) => (b > a && value !== null ? [{ a, b, value }] : [])))
  const [closest, farthest] = [[...pairs].sort((x, y) => y.value - x.value)[0], [...pairs].sort((x, y) => x.value - y.value)[0]]
  const two = (value: number) => fmtNumber(value, { digits: 2 }) // exact-ok: two places for reading
  return (
    <div className={cx('flex min-w-0 flex-col gap-3', busy && 'opacity-60')} aria-busy={busy || undefined}>
      <TimeChart
        label={t('{names}的走势，从同一天起算', { names: names.join(t('、')) })} scene={scene} scope={`${dates[0]}|${dates.length}|${lines.map(({ ticker }) => ticker).join()}`} start={{ from: 0, to: dates.length - 1 }}
        phone={phone} stressed={stressed} foot={<p className="truncate">{unasked.length ? t('从 {day} 起算，含分红；{names}还没有问过分红，这条线不含。', { day: dates[0], names: unasked.join(t('、')) }) : t('从 {day} 起算，含分红。', { day: dates[0] })}</p>}
        spoken={(index) => [dates[index], ...lines.map((line, at) => `${names[at]} ${gainAt(line, index)}`)].join(t('，'))}
      >
        {({ index, width }) => (
          <div className="absolute left-1 top-1" style={{ width: width - 8 }}>
            <div data-chart-day="" className={cx(ONE_LINE, phone && '!h-auto max-h-8', 'rounded-sm bg-surface px-1 text-caption', numeric)}>
              <span className="font-medium text-fg">{dates[index]}</span>
              {lines.map((line, at) => {
                const gain = gainAt(line, index)
                return <span key={line.ticker} className="inline-flex items-center gap-1"><LookKey look={LOOKS[at % LOOKS.length]} />{!phone && <span className="text-fg-2">{names[at]}</span>}<span className={pnlTextClass(toneOf(gain))}>{gain}</span></span>
              })}
            </div>
          </div>
        )}
      </TimeChart>
      {answer.warnings.length > 0 && <ul className="text-table text-fg-2">{answer.warnings.map((text) => <li key={text}>{heardHere(text)}</li>)}</ul>}
      <div className={cx('grid min-w-0 gap-4 pb-6', !phone && 'lg:grid-cols-[minmax(0,1fr)_auto]')}>
        <section aria-label={t('这段时间的数字')} className={SHEET}>
          <table className={cx('w-full whitespace-nowrap text-table', numeric)} data-beside="">
            <caption className="sr-only">{t('这段时间的数字')}</caption>
            <thead>
              <tr className="h-[26px] text-caption text-fg-3">
                <th scope="col" className="text-left font-normal">{t('股票')}</th>
                <th scope="col" className="pl-3 text-right font-normal">{tc('core', '收益')}</th>
                {!phone && <th scope="col" className="pl-3 text-right font-normal">{tc('core', '年化')}</th>}
                <th scope="col" className="pl-3 text-right font-normal">{t('最大回撤')}</th>
                <th scope="col" className="pl-3 text-right font-normal">{tc('core', '波动')}</th>
              </tr>
            </thead>
            <tbody onMouseLeave={() => setStressed(null)}>
              {sorted.concat(lines.map((line, at) => ({ line, at })).filter(({ line }) => line.total_return === null)).map(({ line, at }) => (
                <tr key={line.ticker} title={line.problem ?? undefined} onMouseEnter={() => setStressed(line.ticker)} className="h-8 border-t border-line hover:bg-fg/[.05]">
                  <th scope="row" className="max-w-0 text-left font-normal"><span className="flex min-w-0 items-center gap-2"><LookKey look={LOOKS[at % LOOKS.length]} /><Link to={stockPath(line.ticker)} onFocus={() => setStressed(line.ticker)} onBlur={() => setStressed(null)} className={cx('truncate rounded-sm font-medium text-fg hover:underline', focusRing)}>{names[at]}</Link>{line.name && <span className="text-fg-3 max-sm:hidden">{codeOf(line.ticker)}</span>}</span></th>
                  <td className={cx('pl-3 text-right font-medium', phone ? 'w-[4.75rem]' : 'w-24', pnlTextClass(toneOf(line.total_return)))}>{line.total_return === null ? '—' : changeText(line.total_return)}</td>
                  {!phone && <td className="w-24 pl-3 text-right text-fg">{line.annualized_return === null ? '—' : changeText(line.annualized_return)}</td>}
                  <td className={cx('pl-3 text-right text-fg', phone ? 'w-[4.75rem]' : 'w-24')}>{plain(line.max_drawdown)}</td>
                  <td className={cx('pl-3 text-right text-fg-2', phone ? 'w-16' : 'w-20')}>{plain(line.volatility)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
        <section aria-label={t('一起涨跌的程度')} className={SHEET}>
          <h2 className="text-table font-medium text-fg">{t('一起涨跌的程度')}</h2>
          {pairs.length === 0 ? <p className="mt-1 max-w-sm text-table text-fg-3">{lines.some(({ problem }) => problem) ? t('有的股票价格有疑问，没有算。原因写在上面。') : t('共同的交易日不到 60 天，说不准。')}</p> : (
            <>
              <table className={cx('mt-1 border-separate border-spacing-0.5 text-table', numeric)} data-correlation="">
                <caption className="sr-only">{t('每两只之间每天涨跌的相关系数')}</caption>
                <thead><tr className="text-caption text-fg-3"><td />{names.slice(0, -1).map((name, at) => <th key={lines[at].ticker} scope="col" className="max-w-20 truncate px-1 text-center font-normal" title={name}>{name}</th>)}</tr></thead>
                <tbody>
                  {names.slice(1).map((name, row) => (
                    <tr key={lines[row + 1].ticker}>
                      <th scope="row" className="max-w-24 truncate pr-2 text-right font-normal text-fg-2" title={name}>{name}</th>
                      {names.slice(0, -1).map((other, column) => {
                        const value = answer.correlation[row + 1]?.[column] ?? null
                        return column > row ? <td key={other} /> : <td key={other} className={cx('h-7 w-20 min-w-14 rounded text-center text-fg', depth(value))}>{value === null ? '—' : two(value)}</td>
                      })}
                    </tr>
                  ))}
                </tbody>
              </table>
              <p className="mt-2 max-w-sm text-caption text-fg-3">
                {pairs.length === 1 ? alike(pairs[0].value) : t('最像的是{a}和{b}（{high}），最不像的是{c}和{d}（{low}）。1 是天天同涨同跌，0 是互不相干。', { a: names[closest.a], b: names[closest.b], high: two(closest.value), c: names[farthest.a], d: names[farthest.b], low: two(farthest.value) })}
              </p>
            </>
          )}
        </section>
      </div>
    </div>
  )
}

/** The deeper the more alike; below zero they move against each other, which no shade says better than the sign. */
const depth = (value: number | null): string => (value === null || value < 0.2 ? 'bg-surface-2' : value < 0.4 ? 'bg-accent/10' : value < 0.6 ? 'bg-accent/20' : value < 0.8 ? 'bg-accent/30' : 'bg-accent/40')

const alike = (value: number): string => (value >= 0.7 ? t('多数日子一起涨跌：两只都拿，分散不了多少风险。') : value >= 0.3 ? t('有时一起涨跌：两只都拿，能分散一部分风险。') : value > -0.3 ? t('涨跌关系不大：两只都拿，起伏比只拿一只小。') : t('常常一只涨一只跌。'))
