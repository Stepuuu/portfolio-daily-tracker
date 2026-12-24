// The chart part of the UI gallery: every figure strip, chart and state the pages use, on fictional series.
import { useState } from 'react'
import { Inbox } from 'lucide-react'
import {
  BarList, Button, ChartFrame, DataTable, DotLine, EmptyState, LongValue, MethodNote, MonthlyHeatmap, Panel, QueryState, SegmentedControl, StatStrip,
  TimeSeries, cx, numeric, toast, type BarListItem, type Column, type LineTone, type QueryLike, type SeriesMarker,
} from '@/components/ui'
import { StockLink } from '@/components/stock'
import {
  UNAVAILABLE, axisAmount, axisNumber, axisRatio, fmtAmount, fmtCost, fmtLong, fmtMoney, fmtNumber, fmtPrice, fmtRate, fmtRatio, toneOf,
} from '@/lib/format'
import { pnlTextClass } from '@/lib/pnlColor'
import { FLOWS, RANGES, RANGE_DAYS, days, heatmap } from './chartData'

const amount = (value: number, signed = false) => fmtMoney(value, 'CNY', { signed })
const ratio = (value: number, signed = true) => fmtRatio(value, { signed }).text
const signedAxis = (value: number) => axisRatio(value, { signed: true })


function Strips() {
  return (
    <div className="flex flex-col gap-4">
      <StatStrip
        ariaLabel="区间收益"
        items={[
          { label: '收益金额', size: 'display', tone: 'auto', value: fmtAmount('-48216.734500000000012', 'CNY', { signed: true }), note: '2026-05-18 至 2026-11-17 · 126 个交易日' },
          { label: '收益率（时间加权）', tone: 'auto', value: fmtRatio('-0.0731', { signed: true }) },
          { label: '超额', tone: 'auto', value: '-4.12', sub: <span className="text-fg-2">个百分点</span>, note: '对沪深300，不含股息' },
          { label: '当前回撤', tone: 'auto', value: fmtRatio('-0.1142'), note: '距最高点 97 天' },
          { label: '区间最大回撤', tone: 'auto', value: fmtRatio('-0.2068'), note: '2026-04-09 → 2026-07-28' },
        ]}
      />
      <StatStrip
        ariaLabel="账户"
        items={[
          { label: '总资产', size: 'lg', value: fmtAmount('1616954.45', 'CNY') },
          { label: '今日盈亏', size: 'lg', tone: 'auto', value: fmtAmount('3412', 'CNY', { signed: true }), sub: ratio(0.0021), subTone: 'auto' },
          { label: '融资负债', size: 'lg', value: fmtAmount('214000', 'CNY'), note: '杠杆 1.18 倍' },
        ]}
      />
      <StatStrip
        items={[
          { label: '实际', tone: 'auto', value: fmtAmount('-3120.5', 'CNY', { signed: true }) },
          { label: '不动', tone: 'auto', value: fmtAmount('1204.881', 'CNY', { signed: true }) },
          { label: '买卖的影响', tone: 'auto', value: fmtAmount('-4325.381', 'CNY', { signed: true }) },
          { label: '费用', value: fmtAmount('186.2', 'CNY') },
          { label: '夏普', value: null, unavailableReason: '不足 60 天' },
          { label: '胜率', value: fmtRatio('0.4871'), sub: '19/39' },
        ]}
      />
      {/* The largest figures the strip has to hold on a phone. */}
      <StatStrip
        ariaLabel="八位数"
        items={[
          { label: '区间盈亏', size: 'lg', tone: 'auto', value: fmtAmount('-12391156.0604', 'CNY', { signed: true }) },
          { label: '总资产', size: 'lg', value: fmtAmount('88888888.88', 'CNY') },
        ]}
      />
    </div>
  )
}

function ReturnChart() {
  const [range, setRange] = useState('all')
  const [selected, setSelected] = useState<number | null>(null)
  const [view, setView] = useState('return')
  const start = days.length - RANGE_DAYS[range]
  const shown = days.slice(start)
  const base = shown[0]
  const own = shown.map((day) => (1 + day.own) / (1 + base.own) - 1)
  const index = shown.map((day) => (1 + day.index) / (1 + base.index) - 1)
  const peak = { value: 0 }
  const drawdown = own.map((value) => {
    peak.value = Math.max(peak.value, value)
    return (1 + value) / (1 + peak.value) - 1
  })
  const last = shown.length - 1
  const markers: SeriesMarker[] = [
    ...FLOWS.filter((flow) => flow.index >= start).map((flow): SeriesMarker => ({
      index: flow.index - start, kind: 'flow', label: `${flow.amount > 0 ? '入金' : '出金'} ${amount(Math.abs(flow.amount))}`,
    })),
    ...shown.flatMap((_, i): SeriesMarker[] => (i + start >= 60 && i + start < 74 ? [{ index: i, kind: 'estimated', label: '估算：汇率未经核实' }] : [])),
    ...(start === 0 ? [{ index: 232, kind: 'event' as const, label: '账本从这一天开始' }] : []),
  ]
  const money = view === 'value'
  return (
    <ChartFrame
      title="收益与回撤"
      ranges={RANGES}
      range={range}
      onRangeChange={(next) => { setRange(next); setSelected(null) }}
      hasUnder
      readoutFigures={5}
      actions={(
        <>
          <MethodNote align="end">
            <p>收益率按时间加权：入金和出金当天不算作收益。</p>
            <p>大盘是价格指数，不含股息，按本币计算。</p>
          </MethodNote>
          <SegmentedControl size="sm" ariaLabel="显示" value={view} onChange={setView} options={[{ value: 'return', label: '收益率' }, { value: 'value', label: '净资产' }]} />
        </>
      )}
      legend={money
        ? [{ id: 'value', label: '净资产', tone: 'own', value: amount(shown[last].value) }, { id: 'in', label: '累计净投入', tone: 'basis', value: amount(shown[last].contributed) }]
        : [{ id: 'own', label: '我的组合', tone: 'own', value: ratio(own[last]) }, { id: 'index', label: '示例300指数', tone: 'benchmark', value: ratio(index[last]) }]}
      caption={selected === null ? '每日收盘后保存一次 · 点一天看当天的持仓' : `已选 ${shown[selected].date}`}
    >
      <TimeSeries
        label={money ? '净资产与累计净投入' : '累计收益率与示例300指数'}
        dates={shown.map((day) => day.date)}
        lines={money
          ? [
            { id: 'value', label: '净资产', tone: 'own', values: shown.map((day) => day.value), display: shown.map((day) => amount(day.value)) },
            { id: 'in', label: '累计净投入', tone: 'basis', values: shown.map((day) => day.contributed), display: shown.map((day) => amount(day.contributed)) },
          ]
          : [
            { id: 'own', label: '我的组合', tone: 'own', values: own, display: own.map((value) => ratio(value)) },
            { id: 'index', label: '示例300指数', tone: 'benchmark', values: index, display: index.map((value) => ratio(value)) },
          ]}
        baseline={money ? undefined : { value: 0, label: '起点' }}
        markers={markers}
        under={{ label: '回撤', values: drawdown, display: drawdown.map((value) => ratio(value, false)) }}
        formatAxis={money ? axisAmount : signedAxis}
        selected={selected}
        onSelect={setSelected}
        details={(i) => (i === 0 ? [] : [
          { label: '当日收益率', value: ratio((1 + own[i]) / (1 + own[i - 1]) - 1), tone: 'auto' },
          { label: '当日盈亏', value: amount(shown[i].value - shown[i - 1].value - (shown[i].contributed - shown[i - 1].contributed), true), tone: 'auto' },
        ])}
      />
    </ChartFrame>
  )
}

const CASES: { id: string; title: string; values: (number | null)[]; note: string }[] = [
  { id: 'gap', title: '有缺口', note: '缺的日子断开，单独的一天画成点', values: days.slice(0, 60).map((day, i) => ((i > 14 && i < 24) || (i > 40 && i < 50 && i !== 45) ? null : 1 + day.own)) },
  { id: 'flat', title: '一直不变', note: '画在中间', values: days.slice(0, 40).map(() => 1.0325) },
  { id: 'one', title: '只有一天', note: '一个点', values: [1.0325] },
  { id: 'none', title: '全是空值', note: '不画坐标', values: days.slice(0, 20).map(() => null) },
]

function MoreCharts() {
  const year = days.slice(-250)
  const other = (factor: number, drift: number) => year.map((day, i) => day.index * factor + drift * i)
  const lines: { id: string; label: string; tone: LineTone; dash?: boolean; values: number[] }[] = [
    { id: 'a', label: '均线交叉', tone: 'own', values: other(0.7, 0.0005) },
    { id: 'b', label: '通道突破', tone: 'cat2', values: other(0.4, 0.0002) },
    { id: 'c', label: '反转低吸', tone: 'cat3', values: other(1.2, -0.0004) },
    { id: 'd', label: '一直持有', tone: 'benchmark', dash: true, values: other(1, 0) },
  ]
  return (
    <>
      <div className="grid gap-6 lg:grid-cols-2">
        <ChartFrame title="四种方法放在一起" legend={lines.map((line) => ({ ...line, value: ratio(line.values[line.values.length - 1]) }))}>
          <TimeSeries
            label="四种方法的累计收益率"
            dates={year.map((day) => day.date)}
            lines={lines.map((line) => ({ ...line, display: line.values.map((value) => ratio(value)) }))}
            formatAxis={signedAxis}
          />
        </ChartFrame>
        <ChartFrame title="净资产" legend={[{ id: 'v', label: '净资产', tone: 'own', value: amount(year[249].value) }, { id: 'in', label: '累计净投入', tone: 'basis' }]} caption="线到最近一次收盘为止；圆环是盘中估值">
          <TimeSeries
            label="净资产与累计净投入"
            dates={year.map((day) => day.date)}
            lines={[
              { id: 'v', label: '净资产', tone: 'own', values: year.map((day) => day.value), display: year.map((day) => amount(day.value)) },
              { id: 'in', label: '累计净投入', tone: 'basis', values: year.map((day) => day.contributed), display: year.map((day) => amount(day.contributed)) },
            ]}
            live={{ value: year[249].value * 1.02, display: amount(year[249].value * 1.02), label: '盘中' }}
            formatAxis={axisAmount}
          />
        </ChartFrame>
        <ChartFrame title="参数与收益" legend={[{ id: 'train', label: '训练期', tone: 'cat2' }, { id: 'test', label: '样本外', tone: 'own' }]} caption="横轴是参数，不是日期">
          <TimeSeries
            label="均线天数与收益率"
            dates={['5', '10', '20', '40', '60']}
            formatStep={(step) => `${step} 天`}
            lines={[
              { id: 'test', label: '样本外', tone: 'own', values: [-0.04, 0.02, 0.06, 0.03, -0.01], display: ['-4.00%', '+2.00%', '+6.00%', '+3.00%', '-1.00%'] },
              { id: 'train', label: '训练期', tone: 'cat2', values: [0.08, 0.11, 0.13, 0.09, 0.04], display: ['+8.00%', '+11.00%', '+13.00%', '+9.00%', '+4.00%'] },
            ]}
            formatAxis={signedAxis}
          />
        </ChartFrame>
        <ChartFrame title="收盘价" legend={[{ id: 'p', label: '示例科技', tone: 'own', value: '¥168.20' }]} caption="模拟行情 · 不复权 · 10:32 读取">
          <TimeSeries
            label="示例科技收盘价"
            dates={year.map((day) => day.date)}
            lines={[{ id: 'p', label: '收盘', tone: 'own', values: year.map((day) => 150 * (1 + day.own)), display: year.map((day) => fmtPrice(150 * (1 + day.own), 'CNY', 'stock', { symbol: true })) }]}
            area
            baseline={{ value: 156.2, label: '成本 ¥156.200' }}
            under={{ label: '持仓数量', values: year.map((_, i) => (i < 40 ? 0 : i < 130 ? 600 : i < 170 ? 1200 : 800)), display: year.map((_, i) => (i < 40 ? '0' : i < 130 ? '600' : i < 170 ? '1,200' : '800')) }}
            formatAxis={axisNumber}
          />
        </ChartFrame>
      </div>
      <div className="grid gap-6 sm:grid-cols-2 lg:grid-cols-4">
        {CASES.map((item) => (
          <ChartFrame key={item.id} title={item.title} caption={item.note} height={140}>
            <TimeSeries
              label={item.title}
              dates={days.slice(0, item.values.length).map((day) => day.date)}
              lines={[{ id: 'v', label: '净值', tone: 'own', values: item.values, display: item.values.map((value) => (value === null ? null : fmtNumber(value, { digits: 4 }))) }]}
              formatAxis={axisNumber}
            />
          </ChartFrame>
        ))}
        <ChartFrame title="加载中" state="loading" height={140} caption="保持同样高度" />
        <ChartFrame title="没有数据" state="empty" height={140} message="这段时间还没有每日记录。" />
        <ChartFrame title="读取失败" state="error" height={140} message="大盘数据源没有响应。" onRetry={() => toast.info('正在重试')} />
        <ChartFrame title="正在更新" height={140} busy>
          <TimeSeries label="正在更新" dates={days.slice(0, 60).map((day) => day.date)} lines={[{ id: 'v', label: '净值', tone: 'own', values: days.slice(0, 60).map((day) => 1 + day.own) }]} area formatAxis={axisNumber} />
        </ChartFrame>
      </div>
    </>
  )
}

interface MonthDay { date: string; value: string; pnl: string; flow: string; cost: string; source: string }

const signedText = (value: string) => <span className={pnlTextClass(toneOf(value))}>{value}</span>
const monthDays: MonthDay[] = ['2026-11-16', '2026-11-13', '2026-11-12', '2026-10-30', '2026-10-29'].map((date, i) => ({
  date, value: amount(12138752.49 - i * 41250.5), pnl: amount(18250.31 - i * 9120.4, true), flow: i === 2 ? amount(60000, true) : '',
  cost: amount(13550000), source: i % 2 ? '每日快照' : '每日快照 · 估算',
}))

/** Months that open and close, and rows of two lines. */
function MonthTable() {
  const [closed, setClosed] = useState<string[]>(['2026-10'])
  const columns: Column<MonthDay>[] = [
    { key: 'date', header: '日期', render: (day) => <span className={numeric}>{day.date}</span> },
    { key: 'value', header: '净资产', numeric: true, render: (day) => day.value },
    { key: 'pnl', header: '当日盈亏', numeric: true, render: (day) => signedText(day.pnl) },
  ]
  return (
    <DataTable
      caption="每日记录"
      columns={columns}
      rows={monthDays}
      rowKey={(day) => day.date}
      groupBy={{
        key: (day) => day.date.slice(0, 7),
        header: (month, list) => <span>{month} <span className="ml-1 font-normal text-fg-3">{list.length} 天</span></span>,
        summary: (month) => ({ pnl: signedText(month === '2026-11' ? '+¥27,389.73' : '-¥17,980.89') }),
        collapsed: (month) => closed.includes(month),
        onToggle: (month) => setClosed((now) => (now.includes(month) ? now.filter((item) => item !== month) : [...now, month])),
      }}
    />
  )
}

/** Wider than its panel: the first column stays, the edge is shaded, and the row buttons stay in reach. */
function WideTable() {
  const names: [string, string][] = [['SHA:DEMO1', '示例红利低波动交易型开放式指数基金'], ['NYSE:DEMO.B', 'Sample Meridian Holdings Class B'], ['SHE:DEMO2', '示例科技']]
  const rows = names.flatMap(([ticker, name], i) => monthDays.map((day) => ({ ...day, ticker, name, id: `${i}:${day.date}` })))
  type Row = (typeof rows)[number]
  const more = ['现价', '成本', '市值', '持仓盈亏', '当日盈亏', '费用']
  const columns: Column<Row>[] = [
    { key: 'name', header: '标的', render: (row) => <StockLink ticker={row.ticker} name={row.name} sub={row.ticker} /> },
    ...more.map((header, i): Column<Row> => ({ key: `m${i}`, header, numeric: true, render: (row) => (i === 3 || i === 4 ? signedText(row.pnl) : row.value) })),
    { key: 'source', header: '来源', hideUnder: 700, render: (row) => <span className="text-fg-2">{row.source}</span> },
    { key: 'date', header: '日期', numeric: true, render: (row) => row.date },
  ]
  return (
    <DataTable
      caption="比面板宽的表"
      columns={columns}
      rows={rows}
      rowKey={(row) => row.id}
      rowActions={(row) => (
        <>
          <Button size="sm" variant="ghost" onClick={() => toast.info(row.name)}>买</Button>
          <Button size="sm" variant="ghost" onClick={() => toast.info(row.name)}>卖</Button>
        </>
      )}
      renderRowExtra={(row) => (row.id.endsWith('16') ? <span>备注：这一行和上一行是同一条记录</span> : null)}
    />
  )
}

function Tables() {
  return (
    <div className="grid gap-6 lg:grid-cols-2">
      <Panel padding="none" title="按月收起"><MonthTable /></Panel>
      <Panel padding="none" title="比面板宽的表"><WideTable /></Panel>
    </div>
  )
}

function Sources() {
  const [open, setOpen] = useState(true)
  const signed = (value: string) => fmtAmount(value, 'CNY', { signed: true })
  const parts: BarListItem[] = [
    { key: 'fx', label: '现金汇率', display: signed('-3100.2'), size: -3100, indent: true },
    { key: 'fees', label: '分红与费用', display: signed('4120.55'), size: 4120, indent: true },
    { key: 'rest', label: '对不上的部分', display: signed('-1996.27'), size: -1996, indent: true },
  ]
  return (
    <Panel title="盈亏来源（完整）" description="基金、其他和没有持仓记录的一段也在表里，最后一行是合计。">
      <BarList
        caption="完整的盈亏来源"
        mode="signed"
        items={[
          { key: 'a', label: '示例恒生科技交易型开放式指数基金联接A', sub: '长持账户 · 已清仓 · 估算', display: signed('-12345678.9'), size: -12345678, href: '/__ui' },
          { key: 'b', label: 'Sample Halcyon Grid Systems Class A', sub: '波段账户 · 已清仓 · 估算', display: signed('2204881.37'), size: 2204881, href: '/__ui' },
          { key: 'fund', label: '基金', display: signed('41000'), size: 41000, divider: true },
          { key: 'other', label: '其他', display: signed('-975.92'), size: -975, expanded: open, onClick: () => setOpen(!open) },
          ...(open ? parts : []),
          { key: 'before', label: '2026-03-02 以前（没有持仓记录）', sub: '从第一份快照开始才能分到每只股票', display: signed('-812000.4'), size: -812000, divider: true },
        ]}
        total={{ label: '合计', display: signed('-10912773.85') }}
      />
    </Panel>
  )
}

function Bars() {
  const [open, setOpen] = useState(false)
  return (
    <div className="grid gap-6 lg:grid-cols-2">
      <Panel title="盈亏来源" description="signed：从中轴向两边；颜色只表示盈亏。">
        <BarList
          caption="盈亏来源"
          mode="signed"
          items={[
            { key: 'a', label: '示例控股', sub: '波段账户 · 已清仓', display: fmtAmount('-31250.4400000000001', 'CNY', { signed: true }), size: -31250, href: '/__ui' },
            { key: 'b', label: '名字特别特别长的示例恒生科技交易型开放式指数基金', sub: '长持账户', display: fmtAmount('-12840.5', 'CNY', { signed: true }), size: -12840, href: '/__ui' },
            { key: 'c', label: '远航能源', sub: '波段账户', display: fmtAmount('-801', 'CNY', { signed: true }), size: -801, href: '/__ui' },
            { key: 'd', label: '示例科技', sub: '长持账户', display: fmtAmount('18200', 'CNY', { signed: true }), size: 18200, href: '/__ui' },
            { key: 'e', label: '基金', display: fmtAmount('0', 'CNY', { signed: true }), size: 0 },
            { key: 'f', label: '现金汇率', display: UNAVAILABLE, size: null },
          ]}
        />
      </Panel>
      <Panel title="仓位" description="share：只按正数分配长度；负数单独列出。">
        <BarList
          caption="仓位"
          mode="share"
          items={[
            { key: 'a', label: '示例科技', display: '41.20%', size: 0.412, href: '/__ui' },
            { key: 'b', label: '青山药业', display: '27.30%', size: 0.273, href: '/__ui' },
            { key: 'c', label: '示例红利ETF', display: '19.80%', size: 0.198, onClick: () => toast.info('示例红利ETF') },
            { key: 'd', label: '远航能源', display: '9.40%', size: 0.094, href: '/__ui' },
            { key: 'e', label: '现金 HKD', display: '2.30%', size: 0.023 },
            { key: 'f', label: '融资负债', display: '-18.60%', size: -0.186 },
          ]}
        />
      </Panel>
      <Panel title="仓位，几项合在一起" description="max：最大的一项画满；几项加起来的那条是灰色，最多也画满。">
        <BarList
          caption="几项合在一起"
          mode="share"
          max={0.153}
          items={[
            { key: 'a', label: '示例科技', display: '15.30%', size: 0.153, href: '/__ui' },
            { key: 'b', label: '青山药业', display: '7.65%', size: 0.0765, href: '/__ui' },
            { key: 'rest', label: '其余 7 项', display: '41.20%', size: 0.412, rest: true, divider: true },
          ]}
        />
      </Panel>
      <Panel
        title="收起的一节"
        fold={{ open, onToggle: () => setOpen(!open), summary: '最大回撤 -20.68%' }}
      >
        <DotLine className="text-table text-fg-2" items={['长持账户', '现金 ¥20,000.00', 'HK$1,200.00', '换行处不留圆点'].map((node) => ({ key: node, node }))} />
      </Panel>
    </div>
  )
}

const query = (patch: Partial<QueryLike>) => ({
  isPending: false, isError: false, fetchStatus: 'idle', error: null, data: undefined, refetch: () => toast.info('正在重试'), ...patch,
})

function Reads() {
  const failure = new Error('请求超时，请稍后重试')
  const content = () => <p className="text-body text-fg-2">共 12 份研报</p>
  return (
    <div className="grid gap-6 lg:grid-cols-3">
      <Panel title="读取失败"><QueryState what="研报" query={query({ isError: true, error: failure })}>{content}</QueryState></Panel>
      <Panel title="刷新失败"><QueryState query={query({ isError: true, error: failure, data: [] })}>{content}</QueryState></Panel>
      <Panel title="断网"><QueryState what="研报" query={query({ isPending: true, fetchStatus: 'paused' })}>{content}</QueryState></Panel>
      <Panel title="加载中"><QueryState what="研报" query={query({ isPending: true, fetchStatus: 'fetching' })}>{content}</QueryState></Panel>
      <Panel title="没有打开的查询">
        <QueryState what="大盘" idle={<p className="text-body text-fg-3">不比较大盘</p>} query={query({ isPending: true, fetchStatus: 'idle' })}>{content}</QueryState>
      </Panel>
      <Panel title="换了问题，旧答案先留着"><QueryState query={query({ data: [], isPlaceholderData: true })}>{content}</QueryState></Panel>
      <Panel title="空">
        <QueryState query={query({ data: [] })} isEmpty empty={<EmptyState icon={Inbox} title="还没有研报" description="研报由扩展生成后会出现在这里。"><span>最近一次检查 10:32</span></EmptyState>}>{content}</QueryState>
      </Panel>
      <Panel title="一行就够">
        <EmptyState inline title="今天还没有触发提醒" description="已启用 4 条规则" action={<Button size="sm" variant="ghost">设提醒</Button>} />
      </Panel>
    </div>
  )
}

const FORMATS: [string, string, Parameters<typeof LongValue>[0]['value']][] = [
  ['fmtAmount', '盈亏、市值：2 位', fmtAmount('-266560.54304762', 'CNY', { signed: true })],
  ['fmtCost', '平均成本：3 位', fmtCost('51.47083333333333333333333333', 'CNY')],
  ['fmtCost · etf', 'ETF、基金与 1 元以下：4 位', fmtCost('1.18034999', 'CNY', 'etf')],
  ['fmtRate', '汇率：4 位', fmtRate('0.918649')],
  ['fmtRatio', '百分比：2 位', fmtRatio('0.11424999', { signed: true })],
  ['fmtAmount', '不为 0 的数不显示成 0', fmtAmount('0.0032', 'CNY')],
  ['fmtLong', '记录的原值：最多 8 位', fmtLong('32.016666666666666666666666667', (value) => fmtPrice(value, 'CNY', 'stock', { exact: true }))],
]

function Figures() {
  return (
    <Panel title="取整的数字" description="有虚线的数字点开看完整值，可以复制。">
      <dl className="grid gap-x-8 gap-y-2 sm:grid-cols-2">
        {FORMATS.map(([name, use, value], index) => (
          <div key={index} className="flex items-baseline justify-between gap-4 text-table">
            <dt className="min-w-0 text-fg-3"><span className="text-fg-2">{name}</span> · {use}</dt>
            <dd className={cx('shrink-0', numeric)}><LongValue value={value} /></dd>
          </div>
        ))}
      </dl>
    </Panel>
  )
}

export function GalleryCharts() {
  return (
    <>
      <Strips />
      <ReturnChart />
      <MoreCharts />
      <Panel title="每月收益" actions={<MethodNote align="end">每个月按时间加权；不完整的月份用虚线框标出。</MethodNote>}>
        <MonthlyHeatmap caption="每月收益率" rows={heatmap} onSelect={(year, month) => toast.info(`${year} 年 ${month} 月`)} />
      </Panel>
      <Bars />
      <Sources />
      <Tables />
      <Reads />
      <Figures />
    </>
  )
}
