// 参数搜索: one method, several parameter values, several instruments. Each history is cut in two: the
// parameters are picked on the first part (训练期) and only checked on the second (样本外). The link holds the
// whole form next to the search's id (features/backtest/sweep.ts `sweepHref`): the service keeps results in
// memory only, and a search it has forgotten is run again from the same link, after a click.
import { useEffect, useRef, useState, type ReactNode } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { Play, Search } from 'lucide-react'
import {
  Badge, Button, DataTable, EmptyState, Field, InlineAlert, Input, MethodNote, NumberInput, Panel, SegmentedControl, Select, cx, focusRing,
  numeric, toast, type Column,
} from '@/components/ui'
import { StockLink } from '@/components/stock'
import { UNAVAILABLE, currencySymbol, fmtMoney, fmtPct } from '@/lib/format'
import { pnlTextClass } from '@/lib/pnlColor'
import { linkId, paramHint } from '@/features/backtest/model'
import { drawdownTone, gainTone, pctFigure, type Tone } from '@/features/backtest/result'
import type { Preset } from '@/features/backtest/types'
import {
  SWEEP_METRICS, SWEEP_SPLITS, VERDICTS, checkSweep, formFromSweep, isIdle, metricFigure, metricShort, paramsText, parseSweepLink,
  parseTickers, rowHref, shortLabel, sweepForm, sweepHref, sweepPresets,
  type SweepFigures, type SweepForm, type SweepMetric, type SweepPart, type SweepPeriod, type SweepResult, type SweepRow, type SweepTicker,
} from '@/features/backtest/sweep'
import { cancelSweep, fetchSweep, refusal, startSweep, sweepKey } from '@/services/backtest'
import { FormShell } from './FormShell'
import { ProgressBar } from './ProgressBar'
import { StockSet } from './StockSet'
import { SweepMaps } from './SweepMaps'
import { here, type Holdings } from './hooks'

const PERIODS: { value: SweepPeriod; label: string }[] = [{ value: '1y', label: '近1年' }, { value: '3y', label: '近3年' }, { value: '5y', label: '近5年' }]

/** A return or a fall as text in its colour; plain, because it stands in tables and cards next to its full backtest. */
function Percent({ value, tone = gainTone(value) }: { value: number | null | undefined; tone?: Tone }) {
  const { text } = pctFigure(value)
  return <span className={cx('whitespace-nowrap', numeric, text === UNAVAILABLE ? 'text-fg-3' : pnlTextClass(tone))}>{text}</span>
}

/** One figure of a combination in one part; 没有交易 instead of a return of 0 that is no result. */
function PartFigure({ figures, metric }: { figures: SweepFigures; metric: SweepMetric }) {
  if (isIdle(figures)) return <span className="whitespace-nowrap text-fg-3">没有交易</span>
  if (metric === 'total_return') return <Percent value={figures.total_return} />
  return <span className={cx('whitespace-nowrap', numeric)}>{metricFigure(figures, metric).text}</span>
}

const sortable = (figures: SweepFigures, metric: SweepMetric) => (isIdle(figures) ? null : figures[metric])

function PartLine({ label, part }: { label: string; part: SweepPart }) {
  return (
    <div className="min-w-0">
      <dt className="text-caption text-fg-3">{label}</dt>
      <dd className={cx('text-table text-fg-2', numeric)}>{part.start} 至 {part.end}（{part.bars} 天）· 一直持有 <Percent value={part.hold_return} /></dd>
    </div>
  )
}

function TickerResult({ item, result, desk }: { item: SweepTicker; result: SweepResult; desk: boolean }) {
  const name = item.name && item.name !== item.ticker ? item.name : null
  const title = (
    <span className="flex min-w-0 flex-wrap items-baseline gap-x-2">
      {desk ? <StockLink ticker={item.ticker} name={name ?? item.ticker} className="text-title" /> : name ?? item.ticker}
      {name && <span className={cx('text-table font-normal text-fg-3', numeric)}>{item.ticker}</span>}
    </span>
  )
  if (item.error || !item.rows || !item.train || !item.test || !item.verdict) {
    return <Panel title={title}><InlineAlert tone="warn" title="这个标的没有结果">{item.error ?? '没有返回结果'}</InlineAlert></Panel>
  }
  const metric = item.metric_used ?? result.metric
  const returns = metric === 'total_return'
  const pick = item.rows[0]
  const verdict = VERDICTS[item.verdict.code]
  const full = (row: SweepRow) => (
    <Link className={cx('whitespace-nowrap rounded-sm text-table text-accent hover:underline', focusRing)} to={rowHref(item, result, row)}
      aria-label={`${paramsText(row.params, result.param_labels)}：打开整段区间的完整回测`}>
      打开
    </Link>
  )
  // The parameters take what their names need; the columns that can wait are shown where there is room for them too.
  const names = result.grid_keys.reduce((sum, key) => sum + 40 + 12 * shortLabel(key, result.param_labels).length, 0)
  const columns: Column<SweepRow>[] = [
    { key: 'rank', header: '训练期名次', numeric: true, render: (row) => row.train_rank, sortValue: (row) => row.train_rank },
    // One narrow column per searched parameter: the values are what tells the rows apart.
    ...result.grid_keys.map((key): Column<SweepRow> => ({
      key: `param:${key}`, header: shortLabel(key, result.param_labels), numeric: true,
      render: (row) => <span className="font-medium text-fg">{row.params[key] ?? '默认'}</span>,
      sortValue: (row) => (typeof row.params[key] === 'number' ? row.params[key] as number : null),
    })),
    { key: 'train', header: `训练期${metricShort(metric)}`, numeric: true, render: (row) => <PartFigure figures={row.train} metric={metric} />, sortValue: (row) => sortable(row.train, metric) },
    { key: 'test', header: `样本外${metricShort(metric)}`, numeric: true, render: (row) => <PartFigure figures={row.test} metric={metric} />, sortValue: (row) => sortable(row.test, metric) },
    ...(returns ? [] : [
      { key: 'testReturn', header: '样本外总收益', numeric: true, hideUnder: 720 + names, render: (row) => <PartFigure figures={row.test} metric="total_return" />, sortValue: (row) => sortable(row.test, 'total_return') } satisfies Column<SweepRow>,
    ]),
    {
      key: 'drawdown', header: '样本外最大回撤', numeric: true, hideUnder: 850 + names, sortValue: (row) => (isIdle(row.test) ? null : row.test.max_drawdown),
      render: (row) => (isIdle(row.test) ? <span className="text-fg-3">—</span> : <Percent value={row.test.max_drawdown} tone={drawdownTone(row.test.max_drawdown)} />),
    },
    { key: 'trades', header: '样本外交易', numeric: true, render: (row) => `${row.test.closed_trades} 笔`, sortValue: (row) => row.test.closed_trades },
    { key: 'testRank', header: '样本外名次', numeric: true, hideUnder: 610 + names, render: (row) => row.test_rank, sortValue: (row) => row.test_rank },
    { key: 'open', header: <span className="sr-only">完整回测</span>, label: '完整回测', render: full },
  ]
  return (
    <Panel title={title} padding="none" data-sweep-ticker={item.ticker}>
      <div className="flex min-w-0 flex-col gap-4 px-4 pb-4">
        <div className="flex min-w-0 flex-col items-start gap-2">
          <Badge tone={verdict.tone}>{verdict.label}</Badge>
          <p className="text-body text-fg" data-verdict={item.verdict.code}>
            {isIdle(pick.train) ? item.verdict.text : <>
            训练期第一是 <span className="font-medium">{paramsText(Object.fromEntries(result.grid_keys.map((key) => [key, pick.params[key]])), result.param_labels)}</span>
            {/* The verdicts about too few trades say the count themselves. */}
            {item.verdict.code === 'few_trades' || item.verdict.code === 'no_trades' ? '。' : `，样本外完成 ${pick.test.closed_trades} 笔交易。`}{item.verdict.text}
            </>}
          </p>
        </div>
        <dl className="grid min-w-0 gap-x-6 gap-y-2 md:grid-cols-2">
          <PartLine label="训练期（样本内，挑参数）" part={item.train} />
          <PartLine label="样本外（只检验）" part={item.test} />
        </dl>
        {item.metric_used !== result.metric && <p className="text-table text-warn">{metricShort(result.metric)}在训练期算不出来，改按总收益排名。</p>}
        {!isIdle(pick.train) && <SweepMaps item={item} result={result} metric={metric} />}
      </div>
      <DataTable
        caption={`${name ?? item.ticker} 的各组参数`}
        columns={columns}
        rows={item.rows}
        rowKey={(row) => JSON.stringify(row.params)}
        rowClassName={(row) => (row === pick ? 'bg-surface-2' : undefined)}
        density="compact"
        mobile="cards"
        maxHeight={420}
        card={(row) => (
          <div className="flex min-w-0 flex-col gap-1.5">
            <div className="flex min-w-0 items-start justify-between gap-3">
              <p className={cx('min-w-0 text-body font-medium text-fg', numeric)}>
                {result.grid_keys.length ? result.grid_keys.map((key) => <span key={key} className="mr-3 inline-block">{shortLabel(key, result.param_labels)} {row.params[key] ?? '默认'}</span>) : '默认参数'}
              </p>
              {full(row)}
            </div>
            <dl className={cx('grid grid-cols-2 gap-x-6 gap-y-1 text-table', numeric)}>
              {([
                [`训练期${metricShort(metric)}`, <PartFigure key="a" figures={row.train} metric={metric} />], [`样本外${metricShort(metric)}`, <PartFigure key="b" figures={row.test} metric={metric} />],
                ['训练期名次', row.train_rank], ['样本外名次', row.test_rank],
                ['样本外交易', `${row.test.closed_trades} 笔`],
                returns
                  ? ['样本外最大回撤', isIdle(row.test) ? <span key="c" className="text-fg-3">—</span> : <Percent key="c" value={row.test.max_drawdown} tone={drawdownTone(row.test.max_drawdown)} />]
                  : ['样本外总收益', <PartFigure key="c" figures={row.test} metric="total_return" />],
              ] as [string, ReactNode][]).map(([label, value]) => (
                <div key={label} className="flex min-w-0 items-baseline justify-between gap-2"><dt className="text-caption text-fg-3">{label}</dt><dd>{value}</dd></div>
              ))}
            </dl>
          </div>
        )}
      />
    </Panel>
  )
}

function Summary({ result }: { result: SweepResult }) {
  const rows = result.tickers.filter((item) => item.rows?.length)
  const columns: Column<SweepTicker>[] = [
    { key: 'ticker', header: '标的', render: (item) => <span className="font-medium text-fg">{item.name ?? item.ticker}</span> },
    { key: 'params', header: '训练期第一', wrap: true, render: (item) => (isIdle(item.rows![0].train) ? '—' : paramsText(Object.fromEntries(result.grid_keys.map((key) => [key, item.rows![0].params[key]])), result.param_labels)) },
    { key: 'test', header: '样本外收益', numeric: true, render: (item) => <PartFigure figures={item.rows![0].test} metric="total_return" />, sortValue: (item) => sortable(item.rows![0].test, 'total_return') },
    { key: 'hold', header: '样本外一直持有', numeric: true, render: (item) => <Percent value={item.test!.hold_return} />, sortValue: (item) => item.test!.hold_return },
    { key: 'trades', header: '样本外交易', numeric: true, render: (item) => `${item.rows![0].test.closed_trades} 笔`, sortValue: (item) => item.rows![0].test.closed_trades },
    { key: 'verdict', header: '结论', render: (item) => <Badge tone={VERDICTS[item.verdict!.code].tone}>{VERDICTS[item.verdict!.code].label}</Badge> },
  ]
  return (
    <Panel title="标的对比" padding="none">
      <DataTable caption="各标的的样本外对比" columns={columns} rows={rows} rowKey={(item) => item.ticker} mobile="cards" />
    </Panel>
  )
}

function ResultHeader({ result }: { result: SweepResult }) {
  const spans = [...new Set(result.tickers.flatMap((item) => (item.train && item.test ? [`训练期 ${item.train.start} 至 ${item.train.end}，样本外 ${item.test.start} 至 ${item.test.end}`] : [])))]
  const currencies = [...new Set(result.tickers.map((item) => item.currency))]
  const capital = result.capital === null ? '100,000' : fmtMoney(result.capital, '', { exact: true, digits: 0 }).trim()
  return (
    <header className="flex min-w-0 flex-col gap-1">
      <h2 className="text-title text-fg">参数搜索 · {result.preset_name}{result.demo && <Badge tone="warn" className="ml-2 align-middle">演示数据，不是真实行情</Badge>}</h2>
      <p className={cx('text-table text-fg-3', numeric)}>
        {[
          PERIODS.find((item) => item.value === result.period)?.label, spans.length === 1 ? spans[0] : spans.length ? '各标的的切分日期写在下面' : null,
          `按${metricShort(result.metric)}挑`, `${result.combos} 组参数`,
          currencies.length === 1 ? `每个标的本金 ${currencySymbol(currencies[0])}${capital}` : `每个标的本金 ${capital}（各自的货币）`,
        ].filter(Boolean).join(' · ')}
      </p>
    </header>
  )
}

export function SweepTab({ presets, presetsProblem, holdings, desk, demo }: {
  presets: Preset[]
  presetsProblem: string | null
  holdings: Holdings
  desk: boolean
  demo: boolean
}) {
  const [params, setParams] = useSearchParams()
  const navigate = useNavigate()
  const sweepId = linkId(params.get('sweep'))
  const search = params.toString()
  const linked = parseSweepLink(params)
  const usable = sweepPresets(presets)
  const [form, setForm] = useState<SweepForm>(() => linked ?? sweepForm('ma_trend'))
  const [touched, setTouched] = useState(false)
  const [starting, setStarting] = useState(false)
  const [problem, setProblem] = useState<string | null>(null)
  const [folded, setFolded] = useState(Boolean(sweepId))
  const preset = usable.find((item) => item.id === form.preset)
  const check = checkSweep(form, preset)
  const errors = touched ? check.errors : {}
  const set = (patch: Partial<SweepForm>) => setForm((current) => ({ ...current, ...patch }))

  // The form follows the link when the link changes (back, a question of another holding), not while it is edited.
  const applied = useRef(search)
  useEffect(() => {
    if (applied.current === search) return
    applied.current = search
    if (linked) setForm(linked)
    setProblem(null)
  }, [search]) // `linked` is read from `search`

  useEffect(() => {
    if (usable.length && !preset) setForm((current) => sweepForm(usable[0].id, current))
  }, [presets]) // only when the list arrives

  const sweep = useQuery({
    queryKey: sweepKey(sweepId ?? ''),
    queryFn: ({ signal }) => fetchSweep(sweepId!, signal),
    enabled: Boolean(sweepId),
    retry: (count, error) => count < 2 && refusal(error).status !== 404,
    refetchInterval: (query) => {
      const status = query.state.data?.status
      return status === 'queued' || status === 'running' ? 700 : false
    },
  })
  const running = sweep.data?.status === 'queued' || sweep.data?.status === 'running'
  const result = sweep.data?.result
  const forgotten = sweepId !== null && sweep.isError && !sweep.data && refusal(sweep.error).status === 404

  // An old link has only the id: the search itself says what it was made with.
  useEffect(() => {
    if (result && !linked) setForm(formFromSweep(result))
  }, [result?.sweep_id]) // once per search

  const start = async () => {
    setTouched(true)
    setProblem(null)
    if (!check.body) return
    setStarting(true)
    const still = here()
    try {
      const answer = await startSweep(check.body)
      const href = sweepHref(form, answer.sweep_id)
      if (!still()) {
        toast.success('参数搜索已经开始', { action: { label: '查看', onClick: () => navigate(href) } })
        return
      }
      const next = new URLSearchParams(href.split('?')[1])
      applied.current = next.toString()
      setFolded(true)
      setParams(next)
    } catch (exc) {
      const { message } = refusal(exc)
      if (still()) setProblem(message)
      else toast.warn(`参数搜索没有开始：${message}`)
    } finally {
      setStarting(false)
    }
  }
  const cancel = () => {
    if (sweepId) cancelSweep(sweepId).then(() => sweep.refetch(), (exc) => setProblem(refusal(exc).message))
  }

  const tickers = parseTickers(form.tickers)
  // exact-ok: a progress percentage, not a figure of the result
  const progress = fmtPct(sweep.data?.progress ?? 0, { ratio: true, digits: 0 })
  return (
    <div className="grid min-w-0 gap-6 lg:grid-cols-[320px_minmax(0,1fr)]">
      <FormShell
        label="参数搜索"
        onSubmit={() => void start()}
        folded={folded}
        onFold={setFolded}
        summary={`${tickers.length > 1 ? `${tickers.length} 个标的` : holdings.names.get(tickers[0]) ?? tickers[0] ?? '还没有选标的'} · ${preset?.name ?? ''} · ${check.combos} 组参数`}
        footer={(
          <>
            <p className={cx('text-table text-fg-2', numeric)}>共 {check.combos} 组参数，{check.runs} 次回测</p>
            {errors.form && <InlineAlert tone="warn">{errors.form}</InlineAlert>}
            {problem && <InlineAlert tone="warn" title="没有完成操作">{problem}</InlineAlert>}
            <Button type="submit" variant="primary" icon={Play} loading={starting} disabledReason={running ? '正在运行，请等它完成或先取消' : undefined} className="w-full">
              开始搜索
            </Button>
          </>
        )}
      >
        {presetsProblem && <InlineAlert tone="warn">{presetsProblem}</InlineAlert>}
        <StockSet tickers={tickers} onChange={(next) => set({ tickers: next.join(', ') })} holdings={holdings} desk={desk} error={errors.tickers} />
        <Field label="方法" hint={preset?.summary}>
          <Select value={form.preset} onChange={(event) => setForm((current) => sweepForm(event.target.value, current))}
            options={usable.map((item) => ({ value: item.id, label: item.name }))} />
        </Field>
        {preset?.params.map((param) => (
          <Field key={param.key} label={`${shortLabel(param.key, { [param.key]: param.label })}：候选值`} error={errors[param.key]} hint={paramHint(param)}>
            <Input value={form.values[param.key] ?? ''} onChange={(event) => set({ values: { ...form.values, [param.key]: event.target.value } })}
              placeholder={`只用默认 ${param.default ?? ''}`} autoComplete="off" spellCheck={false} />
          </Field>
        ))}
        <p className="-mt-2 text-caption text-fg-3">候选值用逗号隔开，或写 10-60/10；留空只用默认值。</p>
        <Field label="区间">
          <SegmentedControl<SweepPeriod> value={form.period} onChange={(period) => set({ period })} options={PERIODS} />
        </Field>
        <Field label="训练期占比" hint="前面这部分用来挑参数，剩下的只用来检验">
          <SegmentedControl<SweepForm['trainPercent']> value={form.trainPercent} onChange={(trainPercent) => set({ trainPercent })}
            options={SWEEP_SPLITS.map(({ value, label }) => ({ value, label }))} />
        </Field>
        <Field label="按什么挑参数">
          <Select value={form.metric} onChange={(event) => set({ metric: event.target.value as SweepMetric })} options={SWEEP_METRICS} />
        </Field>
        <Field label="每个标的的本金" hint="按它自己的货币；留空为 100,000，要够买一手" error={errors.capital}>
          <NumberInput value={form.capital} onValueChange={(capital) => set({ capital })} placeholder="100000" />
        </Field>
      </FormShell>

      <div className="flex min-w-0 flex-col gap-6">
        {!sweepId && (
          <Panel>
            <EmptyState icon={Search} title="哪组参数经得起检验？"
              description="把一段历史切成两截：前一截挑出最好的参数，后一截检验它是不是碰巧。选好标的，候选值可以先用给出的，点“开始搜索”。" />
          </Panel>
        )}
        {forgotten && (
          <InlineAlert title="这次搜索已不在内存里" action={linked ? <Button size="sm" loading={starting} onClick={() => void start()}>重新运行</Button> : undefined}>
            {linked ? '参数搜索的结果只保留到服务重启。表单已按链接里的设定填好，点击重新运行。' : '参数搜索的结果只保留到服务重启，这个旧链接里没有记下设定，请在表单里重新填写。'}
          </InlineAlert>
        )}
        {sweepId && sweep.isError && !sweep.data && !forgotten && (
          <InlineAlert tone="warn" title="打不开这次搜索" action={<Button size="sm" onClick={() => void sweep.refetch()}>重试</Button>}>
            {refusal(sweep.error).message}
          </InlineAlert>
        )}
        {running && (
          <div role="status" aria-label="搜索进度" className="flex flex-col gap-2">
            <div className="flex items-center justify-between gap-3">
              <p className={cx('text-body text-fg', numeric)}>正在回测 {sweep.data?.stage_detail ?? ''}… {progress}</p>
              <Button size="sm" onClick={cancel}>取消</Button>
            </div>
            <ProgressBar label="已完成的部分" value={sweep.data?.progress ?? 0} max={1} />
          </div>
        )}
        {sweep.data?.status === 'cancelled' && <InlineAlert action={<Button size="sm" loading={starting} onClick={() => void start()}>重新运行</Button>}>这次搜索已取消，没有结果。</InlineAlert>}
        {sweep.data?.status === 'failed' && <InlineAlert tone="warn" title="搜索失败">{sweep.data.error?.message ?? '未知错误'}</InlineAlert>}
        {result && (
          <article aria-label="搜索结果" className="flex min-w-0 flex-col gap-6">
            <ResultHeader result={result} />
            {result.tickers.filter((item) => item.rows?.length).length > 1 && <Summary result={result} />}
            {result.tickers.map((item) => <TickerResult key={item.ticker} item={item} result={result} desk={desk} />)}
            <Panel
              title="怎样看这个结果"
              actions={(
                <MethodNote align="end">
                  <p>每一格都是一次普通回测：两段各自从全额本金、空仓开始，扣除佣金、税费和滑点。样本外的数据不参与挑选。</p>
                  <p>先看完成交易数：样本外不到 5 笔时不下结论。再看训练期第一在样本外排第几，然后才看有没有跑赢一直持有。</p>
                </MethodNote>
              )}
            >
              <ul className="flex list-disc flex-col gap-1 pl-5 text-table text-fg-2">
                {result.caveats.map((text) => <li key={text}>{text}</li>)}
                <li>结果只保留到服务重启，链接里记着设定，可以再跑一次。{demo ? '' : '点“完整回测”会带着这组参数打开快速回测，运行后存进历史。'}</li>
              </ul>
            </Panel>
          </article>
        )}
      </div>
    </div>
  )
}
