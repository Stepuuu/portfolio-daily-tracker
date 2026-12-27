// The shared parts of the backtest pages in every state (/__ui/backtest, development builds only), drawn from the examples of the
// contract and from generated runs, so the service is not needed. `?part=` shows one part, `?theme=light|dark` picks the theme and
// `?width=` the room a part has: the layouts follow the room, not the window.
import { useLayoutEffect, useMemo, useState, type ReactNode } from 'react'
import { useSearchParams } from 'react-router-dom'
import { Button, SegmentedControl, cx, useTheme } from '@/components/ui'
import { applyTheme, followThemePreference, type Theme } from '@/lib/theme'
import type { LibraryItem, Preflight, RunResult3, RunSnapshot3, Trust } from '@/features/backtest/contract'
import { EMPTY_FORM3, changedChips, methodOf, type Form3 } from '@/features/backtest/form3'
import { refusalErrors } from '@/features/backtest/model'
import { EMPTY_WORDS, type EmptyId } from '@/features/backtest/words3'
import { BacktestFrame } from '@/components/backtest/shared/BacktestFrame'
import { CoreTable } from '@/components/backtest/shared/CoreTable'
import { LinkedChart } from '@/components/backtest/shared/LinkedChart'
import {
  DataChangedNotice, EmptyPlace, LegacyNotice, NoBars, NoTradesNote, SwitchOffNote, Unreachable,
} from '@/components/backtest/shared/PageStates'
import { ProblemNote } from '@/components/backtest/shared/ProblemNote'
import { ResultTop } from '@/components/backtest/shared/ResultTop'
import { RunBar } from '@/components/backtest/shared/RunBar'
import { RunFailed, RunLine } from '@/components/backtest/shared/RunState'
import { SpaceBox } from '@/components/backtest/shared/space'
import { TrustPanel } from '@/components/backtest/shared/TrustPanel'
import type { RunControl } from '@/components/backtest/shared/useRunControl'
import { Costs } from '@/components/backtest/result/Costs'
import { Details } from '@/components/backtest/result/Details'
import { TradeTable } from '@/components/backtest/result/TradeTable'
import { AccountFields } from '@/components/backtest/shared/RunFields'
import { examples } from './backtest3Examples'
import { legacyRun, makeRun, snapshotOf, stillChecking, withoutTrades } from './backtest3Run'

const nothing = () => {}

function useGalleryTheme(): [Theme, (theme: Theme) => void] {
  const [params, setParams] = useSearchParams()
  const theme = useTheme()
  const asked = params.get('theme')
  useLayoutEffect(() => {
    if (asked === 'light' || asked === 'dark') applyTheme(asked)
  }, [asked])
  useLayoutEffect(() => () => followThemePreference(), [])
  return [theme, (next) => setParams((old) => { const copy = new URLSearchParams(old); copy.set('theme', next); return copy }, { replace: true })]
}

const runs = {
  three: () => makeRun({ years: 3, seed: 53 }),
  ten: () => makeRun({ years: 10, seed: 16 }),
  rsi: () => makeRun({ years: 1, seed: 16, rsi: true, runId: 'demo-rsi' }),
  size: () => makeRun({ years: 3, seed: 53, capital: 80_000_000, costModel: 'size', runId: 'demo-size' }),
  free: () => makeRun({ years: 3, seed: 53, costModel: 'none', runId: 'demo-free' }),
}
const made = new Map<keyof typeof runs, RunResult3>()
const run = (id: keyof typeof runs): RunResult3 => {
  if (!made.has(id)) made.set(id, runs[id]())
  return made.get(id)!
}

const LIBRARY: LibraryItem[] = [
  ...examples['GET /strategies/library'].items,
  {
    id: 'ma_cross', kind: 'preset', builtin: true, name: '双均线', summary: '快线上穿慢线时买入，下穿时卖出。', problem: null, sha256: null, updated_at: null, versions: 0, last_run: null,
    params: [
      { key: 'fast', label: '快线', type: 'integer', unit: '日', default: 10, min: 2, max: 60, step: 1, choices: null },
      { key: 'slow', label: '慢线', type: 'integer', unit: '日', default: 30, min: 5, max: 250, step: 1, choices: null },
    ],
  },
  {
    id: 'stop_target', kind: 'preset', builtin: true, name: '止损止盈', summary: '某天买入，跌到止损价或涨到目标价就卖。', problem: null, sha256: null, updated_at: null, versions: 0, last_run: null,
    params: [
      { key: 'entry_date', label: '买入日', type: 'date', unit: 'date', default: null, min: null, max: null, step: null, choices: null },
      { key: 'stop_pct', label: '止损', type: 'number', unit: '%', default: 8, min: 1, max: 50, step: 0.5, choices: null },
      { key: 'target_pct', label: '止盈', type: 'number', unit: '%', default: 20, min: 1, max: 200, step: 1, choices: null },
      { key: 'trailing', label: '移动止损', type: 'boolean', unit: null, default: false, min: null, max: null, step: null, choices: null },
      { key: 'price', label: '看哪个价', type: 'choice', unit: null, default: 'close', min: null, max: null, step: null, choices: [{ value: 'close', label: '收盘价' }, { value: 'open', label: '开盘价' }] },
    ],
  },
]

const FORM: Form3 = { ...EMPTY_FORM3, ticker: 'SHA:600519', name: '贵州茅台', method: { kind: 'preset', id: 'ma_cross' }, period: '3y', capital: '500000' }

/** The bar's control without the service: the form changes, nothing runs. */
function useFakeControl(start: Partial<Form3> = {}, shown: Form3 | null = FORM, more: Partial<RunControl> = {}): RunControl {
  const [form, setForm] = useState<Form3>({ ...FORM, ...start })
  const set = (changes: Partial<Form3>) => setForm((old) => ({ ...old, ...changes }))
  return {
    form, library: LIBRARY, libraryProblem: null, retryLibrary: nothing, method: methodOf(LIBRARY, form.method), currency: 'CNY', desk: false, errors: {},
    changed: shown ? changedChips(form, shown, LIBRARY) : new Set(), before: null, usual: run('three').settings, set, setParam: (key, value) => set({ params: { ...form.params, [key]: value } }),
    run: nothing, starting: false, blocked: null, ...more,
  }
}

const lotNote: Preflight = {
  ...examples['POST /runs/preflight'], ready: false,
  notes: [{ id: 'lot', status: 'bad', text: '本金 ¥100,000 买不起一手：100 股按 2026-12-24 的收盘价要 ¥149,026。', fix: { label: '改成 ¥500,000', set: { capital: 500000 } } }],
}

const checksWith = (changes: Partial<Record<Trust['checks'][number]['id'], Trust['checks'][number]['status']>>, trust: Trust): Trust => ({
  ...trust, checks: trust.checks.map((check) => (changes[check.id] ? { ...check, status: changes[check.id]! } : check)),
})
const BAD: Trust = {
  ...checksWith({ lookahead: 'bad', out_of_sample: 'skipped', sample: 'unknown' }, run('three').trust), verdict: 'bad', title: '不能用',
  text: '截掉 2025-03-14 之后的行情，之前的下单就变了：策略用到了当时还不知道的数据。',
}

const CODE = [
  'class Breakout(Strategy):', '    def init(self):', '        self.high = self.highest(self.data.high, 20)', '', '    def next(self):',
  '        if self.position:', '            return', '        # 突破前 20 天的最高价就买', '        level = self.high[-1] * self.margin',
  '        if self.data.close[-1] > level:', '            self.log("突破，买入")', '            self.buy(size=0.95)',
].join('\n')

const failed = (code: NonNullable<RunSnapshot3['error']>['code'], changes: Partial<RunSnapshot3> = {}, message = ''): RunSnapshot3 => ({
  ...snapshotOf(run('three')), status: 'failed', result: null, error: { status: 422, message, code, fix: null }, ...changes,
})
const running = (changes: Partial<RunSnapshot3>): RunSnapshot3 => ({ ...snapshotOf(run('three')), status: 'running', result: null, stage: 'simulate', stage_label: '模拟交易', stage_text: '正在模拟交易', progress: 0.4, ...changes })
const refused = { status: 503, message: '连不上后端。', errors: [] }

interface Part { id: string; title: string; about: string; draw: () => ReactNode }

function Result({ of, previous }: { of: RunResult3; previous?: RunResult3 }) {
  const [selected, setSelected] = useState<number | null>(null)
  return (
    <>
      <ResultTop result={of} selected={selected} onSelect={setSelected} previous={previous ? { title: '贵州茅台 · 双均线 20/60', series: previous.series } : null}>
        {of.trades.length === 0 && <NoTradesNote conditions={of.conditions} unfilled={of.unfilled.length} onChange={nothing} />}
      </ResultTop>
      <Details result={of} selected={selected} onSelect={setSelected} />
    </>
  )
}

const mark = { id: 'older', ticker: 'SHA:600519', title: '贵州茅台 · 双均线 20/60', total_return: 0.1823 }

function Bar({ start, shown = FORM, more, running: busy, snapshot, first }: { start?: Partial<Form3>; shown?: Form3 | null; more?: Partial<RunControl>; running?: boolean; snapshot?: RunSnapshot3; first?: boolean }) {
  const control = useFakeControl(start, shown, more)
  const [on, setOn] = useState(false)
  const [starred, setStarred] = useState(false)
  return (
    <RunBar
      control={control} running={busy} snapshot={snapshot} onStop={nothing} previous={first ? null : { mark, on, toggle: () => setOn(!on) }} compareHref={first ? null : '/__ui/backtest'}
      star={first ? null : { on: starred, toggle: () => setStarred(!starred) }}
    />
  )
}

/** 买卖的代价 with each model: the setting, the tab 成本, and what stands with a trade. */
function CostModels() {
  const control = useFakeControl({ costModel: 'size' })
  const fixed = useFakeControl({ costModel: 'fixed', slippage: '0.1' })
  const [selected, setSelected] = useState<number | null>(3)
  const { trades } = run('size')
  return (
    <div className="flex min-w-0 flex-col gap-6">
      <div className="grid gap-6 lg:grid-cols-2">{[control, fixed].map((one, index) => <AccountFields key={index} {...one} />)}</div>
      <Costs result={run('size')} checking={false} />
      <TradeTable result={run('size')} rows={trades} order={{ key: 'no', down: false }} onOrder={nothing} filter={{ kind: 'all' }} onFilter={nothing} chosen={null} selected={selected} onPick={setSelected} />
      <Costs result={{ ...run('size'), costs: { ...run('size').costs, by_slippage: null } }} checking />
      <Costs result={run('three')} checking={false} />
      <Costs result={run('free')} checking={false} />
    </div>
  )
}

/** The whole page of a result, as it stands in the shell. */
function WholePage({ of }: { of: RunResult3 }) {
  return <BacktestFrame place="run" bar={<Bar />}><Result of={of} previous={undefined} /></BacktestFrame>
}

const PARTS: Part[] = [
  { id: 'page', title: '一次结果', about: '三年，整页', draw: () => <WholePage of={run('three')} /> },
  { id: 'ten', title: '十年', about: '2,400 天；收盘价画成线，标记缩小', draw: () => <WholePage of={run('ten')} /> },
  { id: 'checking', title: '还在检查', about: '数字已经有了，后面的检查还在跑', draw: () => <Result of={stillChecking(run('three'), 3, 12)} /> },
  { id: 'previous', title: '叠上一次', about: '上一次的净值画在净值栏里', draw: () => <Result of={run('three')} previous={makeRun({ years: 3, seed: 53, fast: 20, slow: 60, runId: 'older' })} /> },
  { id: 'rsi', title: '副图指标', about: 'RSI 在自己的一栏', draw: () => <Result of={run('rsi')} /> },
  { id: 'short', title: '只有几天', about: '契约里的例子：五天，很多数算不出来', draw: () => <Result of={examples['GET /runs/{id}?view=page'].result as RunResult3} /> },
  { id: 'none', title: '没有交易', about: '收益是“—”，不是 0；条件各有几天成立', draw: () => <Result of={withoutTrades(run('three'))} /> },
  { id: 'legacy', title: '旧算法', about: '没有的部分不画', draw: () => <><LegacyNotice onRerun={nothing} /><Result of={legacyRun(run('three'))} /></> },
  { id: 'changed', title: '行情变过', about: '数字还是当时的', draw: () => <><DataChangedNotice days={3} onRerun={nothing} onDays={nothing} /><DataChangedNotice days={null} onRerun={nothing} /></> },
  {
    id: 'bar', title: '设定栏', about: '没有结果时；改过一项；买不起一手；填错；参数很多；停在链接里的坏方法', draw: () => (
      <div className="flex flex-col gap-6">
        <Bar first shown={null} />
        <Bar start={{ params: { fast: '20' }, costModel: 'fixed', slippage: '0.1', reinvest: true }} />
        <Bar start={{ capital: '100000' }} more={{ before: lotNote, blocked: lotNote.notes[0].text }} />
        <Bar start={{ params: { fast: '1' } }} more={{ errors: { 'param:fast': '快线应在 2 到 60 日之间' } }} />

        <Bar start={{ method: { kind: 'preset', id: 'stop_target' } }} />
        <Bar start={{ ticker: '', name: null, method: null }} shown={null} first more={{ errors: refusalErrors({ status: 422, message: '链接里的方法 my_old 现在没有了，请另选一个。', errors: [] }, []) }} />
      </div>
    ),
  },
  {
    id: 'trust', title: '检查结果', about: '有疑问、不能用、还在检查、没有结论', draw: () => (
      <div className="grid gap-6 lg:grid-cols-3">
        {[run('three').trust, BAD, stillChecking(run('three'), 3, 12).trust].map((trust, index) => <TrustPanel key={index} trust={trust} />)}
      </div>
    ),
  },
  { id: 'core', title: '四行数字', about: '同一张表，几种宽度', draw: () => <CoreTable core={run('three').core} currency="CNY" /> },
  { id: 'costs', title: '买卖的代价', about: '按单子大小估、固定比例、不计', draw: () => <CostModels /> },
  { id: 'data', title: '看数据的图', about: '只有价格和成交量', draw: () => <LinkedChart input={{ ...run('three').series, equity: undefined, hold: undefined, index: undefined, indicators: undefined, window: undefined }} layout="data" name="贵州茅台 600519" currency="CNY" events={run('three').events} /> },
  {
    id: 'running', title: '正在跑', about: '第一次；有上一次的结果时只有一行；排队', draw: () => (
      <div className="flex flex-col gap-6">
        <RunLine snapshot={running({ stage_text: '正在下载行情，第 3 段，共 10 段', progress: 0.3 })} framed onStop={nothing} />
        <Bar running snapshot={running({})} />
        <Bar running snapshot={running({ status: 'queued', progress: null })} />
      </div>
    ),
  },
  {
    id: 'failed', title: '没有跑完', about: '自己的代码、行情、本金、超时、停止', draw: () => (
      <div className="flex flex-col gap-4">
        <RunFailed
          code={CODE} onLine={nothing} snapshot={failed('strategy', {
            problem: {
              level: 'error', kind: 'runtime', message: "'Breakout' 没有 margin 这个属性。", hint: '在类里先写 margin = 1.0，或把这一行改成一个数。', line: 9, column: 33, end_column: 44, bar_date: '2024-02-05', path: null,
              frames: [{ line: 5, name: 'next', text: 'def next(self):' }, { line: 9, name: 'next', text: 'level = self.high[-1] * self.margin' }],
            },
            logs: Array.from({ length: 8 }, (_, index) => ({ date: `2024-01-${String(10 + index)}`, level: index === 6 ? 'warn' : 'info', text: index === 6 ? '最高价还不够 20 天' : `收盘 ${1650 + index * 7}`, line: 11 })),
          })}
        />
        <RunFailed onRetry={nothing} onData={nothing} snapshot={failed('data', {}, '2025-03-03 到 2025-03-14 没有行情，来源没有返回这几天。')} />
        <RunFailed onFix={nothing} snapshot={failed('lot', { error: { status: 422, message: '这段时间最便宜的一手也要 ¥128,018，本金只有 ¥100,000。', code: 'lot', fix: { label: '改成 ¥500,000', set: { capital: 500000 } } } })} />
        <RunFailed onRetry={nothing} onCode={nothing} snapshot={failed('timeout', {}, '超过 60 秒没有跑完，已经停止。')} />
        <RunFailed onRetry={nothing} snapshot={{ ...failed('internal'), status: 'cancelled' }} />
      </div>
    ),
  },
  { id: 'problem', title: '写的时候的提醒', about: '没有日志，没有调用', draw: () => <ProblemNote code={CODE} problem={{ level: 'warning', kind: 'future', message: '这里像是读了当天之后的数据。', hint: '用 [-1] 读最近一天。', line: 10, column: 12, end_column: 31, bar_date: null, path: null, frames: [] }} onLine={nothing} /> },
  {
    id: 'states', title: '还没有内容', about: '没有行情、正在下载、没下载成功、开关没开、连不上，和每一句空状态', draw: () => (
      <div className="flex flex-col gap-4">
        <div className="grid gap-4 lg:grid-cols-2">
          <NoBars name="贵州茅台" onRun={nothing} onDownload={nothing} />
          <NoBars name="贵州茅台" onCancel={nothing} job={{ ...examples['POST /data/update'], status: 'running', items: [{ ticker: 'SHA:600519', status: 'running', added: 0, last: null, message: null }] }} />
        </div>
        <SwitchOffNote reason={examples['GET /strategies/library'].code.reason ?? '在 .env 里写上 TRACKER_ALLOW_CUSTOM_STRATEGIES=1，再重启后端。'} onCopy={nothing} />
        <Unreachable error={refused} what="读不到这次回测" onRetry={nothing} />
        <div className="grid gap-x-6 lg:grid-cols-3">{(Object.keys(EMPTY_WORDS) as EmptyId[]).map((id) => <EmptyPlace key={id} id={id} />)}</div>
      </div>
    ),
  },
]

export default function BacktestGallery() {
  const [theme, setTheme] = useGalleryTheme()
  const [params] = useSearchParams()
  const only = params.get('part')
  const width = params.get('width')
  const shown = useMemo(() => PARTS.filter(({ id }) => !only || only.split(',').includes(id)), [only])
  if (params.has('bare') && shown.length === 1) return <div className="h-[100dvh] overflow-auto bg-bg"><div className="p-4 md:p-6" style={width ? { width: `${width}px` } : undefined}><SpaceBox className="flex min-w-0 flex-col gap-3">{shown[0].draw()}</SpaceBox></div></div>
  return (
    <div className="h-[100dvh] overflow-auto bg-bg">
      <header className="sticky top-0 z-30 flex h-12 items-center gap-3 overflow-x-auto border-b border-line bg-surface px-4 [scrollbar-width:none] md:px-6">
        <h1 className="shrink-0 text-title font-medium text-fg">回测的公共部件</h1>
        <SegmentedControl<Theme> size="sm" ariaLabel="主题" value={theme} onChange={setTheme} options={[{ value: 'light', label: '浅色' }, { value: 'dark', label: '深色' }]} />
        <nav aria-label="部件" className="flex gap-1">
          {PARTS.map(({ id, title }) => <Button key={id} size="sm" variant="ghost" onClick={() => document.getElementById(id)?.scrollIntoView()}>{title}</Button>)}
        </nav>
      </header>
      <main className="flex flex-col gap-10 p-4 md:p-6">
        {shown.map(({ id, title, about, draw }) => (
          <section key={id} id={id} aria-labelledby={`${id}-title`} className="flex min-w-0 scroll-mt-16 flex-col gap-4">
            <div className="flex flex-wrap items-baseline gap-x-3 border-b border-line pb-2">
              <h2 id={`${id}-title`} className="text-body font-medium text-fg">{title}</h2>
              <p className="text-table text-fg-3">{about}</p>
            </div>
            <div className={cx('min-w-0', (id === 'page' || id === 'ten') && 'pt-6')} style={width ? { width: `${width}px` } : undefined}><SpaceBox className="flex min-w-0 flex-col gap-3">{draw()}</SpaceBox></div>
          </section>
        ))}
      </main>
    </div>
  )
}
