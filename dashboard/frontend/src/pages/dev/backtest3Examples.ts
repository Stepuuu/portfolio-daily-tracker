// One example per route of the backtest API, schema 3 (features/backtest/contract.ts). The run's figures are invented; its
// arithmetic holds (tests/backtest3Contract.test.mjs adds it up). `node tests/exportBacktest3.mjs` writes them to
// tests/fixtures/backtest3.json: the service's tests compare the keys and types of its answers with that file, the
// pages' tests draw it. A larger run is made by backtest3Run.ts.
import type {
  Catalog, CheckAnswer, CheckBody, DataQuality, DataCompare, DataSeries, DataStats, FileVersions, HistoryList3, Library, NewFileBody, Overlay, Preflight, RunBody3,
  RunSnapshot3, SaveFileBody, SelfCheck, Setting, StrategyFile, TrustAnswer, UpdateJob, CoreRow, Trust, Costs, Param, RuleSpec, SweepList,
} from '../../features/backtest/contract.ts'

const settings: Setting[] = [
  { key: 'fast', label: '快线', value: 10, text: '10 日', default: true, group: 'strategy' },
  { key: 'capital', label: '本金', value: 500000, text: '¥500,000', default: false, group: 'account' },
  { key: 'slippage_pct', label: '滑点', value: 0.0005, text: '每边 0.05%', default: true, group: 'cost' },
]
const param: Param = { key: 'fast', label: '快线', type: 'integer', unit: '日', default: 10, min: 2, max: 60, step: 1, choices: null }
const rule: RuleSpec = {
  version: 2, name: '站上均线且放量',
  entry: { all: [
    { rule: 'compare', left: { indicator: 'close' }, op: 'cross_above', right: { indicator: 'sma', period: 20 } },
    { rule: 'compare', left: { indicator: 'volume' }, op: '>', right: { indicator: 'volume_sma', period: 20, times: 1.5 } },
  ] },
  exits: [{ rule: 'compare', left: { indicator: 'close' }, op: 'cross_below', right: { indicator: 'sma', period: 20 } }],
  position_pct: 95, stop_pct: 8,
}
const few = '只有 4 个交易日，算不出来'
const core = (row: Partial<CoreRow> & { label: string }): CoreRow => ({
  total_return: null, annualized_return: null, max_drawdown: null, volatility: null, sharpe: null, sharpe_low: null, sharpe_high: null,
  exposure: null, closed_trades: null, win_rate: null, win_low: null, win_high: null, fees: null, slippage: null, costs: null, dividends: null,
  final_value: null, missing: { annualized_return: few, volatility: few, sharpe: few }, ...row,
})
const trust: Trust = {
  verdict: 'running', title: '还在检查', text: '数字已经算好，还在检查有没有用到未来数据（3/12），先别下结论。做了 6 项检查，1 项没有做。',
  checks: [
    { id: 'data', status: 'ok', title: '数据', text: '5 个交易日都有行情；1 次分红送股，两处来源一致。', evidence: [] },
    { id: 'books', status: 'ok', title: '账目', text: '用另一套程序重算了 5 天的现金、持股和净值，最大相差 ¥0.00。', evidence: [] },
    { id: 'rules', status: 'ok', title: '成交', text: '2 笔成交都在当天最高价和最低价之间，符合当天的涨跌停、停牌、T+1 和整手规则；0 个委托没有成交。', evidence: [] },
    { id: 'lookahead', status: 'running', title: '未来数据', text: '正在截断行情重跑（3/12）。', evidence: [] },
    { id: 'repeat', status: 'ok', title: '可重复', text: '同样的行情再跑一次，下单完全一样。', evidence: [] },
    { id: 'sample', status: 'warn', title: '笔数', text: '只完成 1 笔交易，看不出这个方法好不好。', evidence: [{ date: '2026-06-26', text: '第 1 笔：2026-06-23 买入，2026-06-26 卖出' }] },
    { id: 'out_of_sample', status: 'skipped', title: '样本外', text: '没有留出一段没见过的数据来检验。', evidence: [] },
    { id: 'tries', status: 'ok', title: '尝试', text: '这只股票的这段时间，第 1 次试。', evidence: [] },
  ],
}
const costs: Costs = {
  commission: 227.25, stamp_duty: 229.5, other_fees: 9.09, dividend_tax: 1680, slippage: 456, total: 2601.84, dividends: 8400, interest: 0,
  share_of_gross: 0.145712, by_slippage: null, break_even_slippage: null,
  parts: [
    { key: 'dividend_tax', label: '股息税', amount: 1680 }, { key: 'slippage', label: '滑点（估计）', amount: 456 }, { key: 'stamp_duty', label: '印花税', amount: 229.5 },
    { key: 'commission', label: '佣金', amount: 227.25 }, { key: 'other_fees', label: '过户费等', amount: 9.09 },
  ],
  text: '股息税 ¥1,680.00，滑点（估计）¥456.00，印花税 ¥229.50，佣金 ¥227.25，过户费等 ¥9.09。',
}

/** The same after the last check: nothing is running any more, and the slippage reruns are there. */
const trustDone: Trust = {
  verdict: 'warn', title: '看不出好坏', text: '只完成 1 笔交易。这段历史里比一直持有少 0.11 个百分点。做了 7 项检查，1 项没有做。',
  checks: trust.checks.map((check) => (check.id !== 'lookahead' ? check
    : { ...check, status: 'ok', text: '在 4 个日期截掉后面的行情重跑，截断前的下单都一样，没有发现用到未来数据。' })),
}
const costsDone: Costs = {
  ...costs, by_slippage: [{ times: 0, total_return: 0.03142 }, { times: 1, total_return: 0.030508 }, { times: 2, total_return: 0.029597 }, { times: 3, total_return: 0.028691 }],
}

export const examples = {
  'POST /runs': { ticker: 'SHA:600519', code: '名称 = "双均线"\n…', file_id: 'custom:s_5e1c91ab', params: { fast: 10 }, period: '3y', capital: 500000,
    adjust: 'real', dividend_tax: 'rule', replaces: '4f0c2a91b7de' } satisfies RunBody3,
  'POST /runs/preflight': {
    ticker: 'SHA:600519', name: '贵州茅台', currency: 'CNY', ready: false,
    notes: [
      { id: 'lot', status: 'bad', text: '本金 ¥100,000 买不起一手：100 股约 ¥156,546（2026-12-24 收盘价）。', fix: { label: '改成 ¥500,000', set: { capital: 500000 } } },
      { id: 'data', status: 'warn', text: '行情存到 2026-12-18，运行时会先更新。', fix: null },
    ],
    lot: { shares: 100, source: 'rule', cost: 156546, on: '2026-12-24', suggested_capital: 500000 },
    data: { state: 'stale', first: '2016-12-26', last: '2026-12-18' },
    first_decision: '2023-12-25', first_fill: '2023-12-26', warmup_bars: 35, settings,
  } satisfies Preflight,
  'GET /runs/{id}?view=page': {
    run_id: '9b1d04c7e2aa', kind: 'run', status: 'completed', stage: 'done', stage_label: '完成', stage_detail: null, progress: null,
    stages: [{ id: 'simulate', label: '模拟交易' }], created_at: '2026-12-26T00:04:49+08:00', finished_at: '2026-12-26T00:04:50+08:00',
    saved_to_history: true, reflection: { status: 'none', result: null, message: null },
    error: null, problem: null, logs: [], checks: { state: 'running', done: 3, total: 12 },
    result: {
      schema: 3, era: 'current', price_mode: 'real', currency: 'CNY', run_id: '9b1d04c7e2aa',
      facts: { ticker: 'SHA:600519', name: '贵州茅台', currency: 'CNY' }, headline_zh: '…', caveats: [], metrics: {},
      round_trips: [], fills: [], unfilled: [], manifest: { engine_version: '3.0.0' },
      settings, trust,
      core: {
        strategy: core({ label: '这个策略', total_return: 0.030508, max_drawdown: 0, exposure: 0.671883, closed_trades: 1, win_rate: 1, win_low: 0.206549, win_high: 1, fees: 465.84, slippage: 456, costs: 2601.84, dividends: 8400, final_value: 515254.16 }),
        hold: core({ label: '一直持有', total_return: 0.027511, max_drawdown: 0, exposure: 0.893634, closed_trades: 0, fees: 464.71, slippage: 225, costs: 2369.71, dividends: 8400, final_value: 513755.29 }),
        same_exposure: null, index: null,
      },
      series: {
        dates: ['2026-06-22', '2026-06-23', '2026-06-24', '2026-06-25', '2026-06-26'], window: 1, capital: 500000,
        open: [1490, 1499.25, 1511, 1494, 1530.77], high: [1501, 1514, 1528, 1506, 1535], low: [1488, 1495, 1508, 1490, 1519], close: [1498, 1510, 1520, 1500, 1525],
        volume: [2514300, 2688100, 2402200, 3120900, 2977500], factor: [1, 1, 1, 1.01876676, 1.01876676], share_factor: [1, 1, 1, 1, 1],
        equity: [500000, 502883, 505883, 508283, 515254.16], hold: [500000, 502883, 505883, 508283, 513755.29], same_exposure: null, index: null,
        drawdown: [0, 0, 0, 0, 0], hold_drawdown: [0, 0, 0, 0, 0], position: [0, 0.900806, 0.901394, 0.885333, 0],
        indicators: [{ key: 'sma_fast', label: 'SMA 10', pane: 'price', group: 'price', scale: 'price', values: [null, 1492.1, 1494.8, 1469.95, 1474.6] }],
        indicators_dropped: 0, end_note: null,
      },
      events: [{ date: '2026-06-25', kind: 'cash', text: '每股分红 28 元', cash_per_share: 28, share_ratio: 0, price_factor: 0.98157895, shares_held: 300, received: 8400, shares_added: 0, paid_on: '2026-06-25' }],
      trades: [{
        no: 1, signal_date: '2026-06-22', buy_date: '2026-06-23', buy_price: 1500, buy_quantity: 300, sell_date: '2026-06-26', sell_price: 1530, sell_quantity: 300,
        open: false, fills: 2, days: 3, cost: 450117, pnl: 15254.16, return: 0.033889, dividends: 8400, dividend_tax: 1680, fees: 465.84, slippage: 456,
        mae: -0.003333, mfe: 0.022842, ambiguous: false, exit_reason: 'signal', exit_reason_zh: '信号', running_total: 15254.16,
      }],
      trade_stats: { average: 0.033889, median: 0.033889, average_win: 0.033889, average_loss: null, payoff: null, profit_factor: null, average_days: 3, without_best_1: 0, without_best_3: 0, bins: [{ from: 0, to: 0.05, count: 1 }] },
      yearly: [{ year: 2026, partial: true, strategy: 0.030508, hold: 0.027511, index: null, max_drawdown: 0, trades: 1 }],
      drawdowns: [], rolling: null, costs, robust: null,
      logs: [{ date: '2026-06-22', level: 'info', text: '金叉', line: 9 }], logs_dropped: 0, conditions: [],
      source: { kind: 'code', code: '名称 = "双均线"\n…' }, file_id: 'custom:s_5e1c91ab', source_sha256: '5e1c…',
    },
  } satisfies RunSnapshot3,
  'GET /runs/{id}  (failed)': {
    run_id: '77aa01', status: 'failed', stage: 'simulate', stage_label: '模拟交易', stage_detail: null, stage_text: null, progress: 0.4, stages: [],
    request: { ticker: 'SHA:600519', strategy: 'custom:s_5e1c91ab', params: { fast: 10 }, period: '3y' },
    reflection: { status: 'none', result: null, message: null }, result: null, checks: null,
    error: { status: 422, message: '策略在 2024-03-07 运行到第 12 行时出错。', code: 'strategy', fix: null },
    problem: { level: 'error', kind: 'runtime', message: '没有 close_positon 这个名字', hint: '是不是 close_position？', line: 12, column: 14, end_column: 27, bar_date: '2024-03-07', path: null, frames: [{ line: 12, name: 'next', text: 'self.close_positon()' }] },
    logs: [{ date: '2024-03-06', level: 'info', text: '准备卖出', line: 11 }],
  } satisfies RunSnapshot3,
  'GET /runs/{id}/trust': { checks: { state: 'done', done: 12, total: 12 }, trust: trustDone, costs: costsDone, robust: { random_entry: null, psr: null, dsr: null, tries: 1, min_years: null, missing: { psr: few, random_entry: '交易少于 10 笔，不做随机对照' } } } satisfies TrustAnswer,
  'POST /runs/{id}/save': { run_id: '9b1d04c7e2aa', saved: true },
  'GET /strategies/library': {
    items: [
      { id: 'ma_trend', kind: 'preset', builtin: true, name: '均线趋势', summary: '站上均线买入，跌破卖出', params: [param], problem: null, sha256: null, updated_at: null, versions: 0, last_run: null },
      { id: 'custom:s_91ab03fe', kind: 'code', builtin: false, name: '放量突破', summary: '', params: [], sha256: '91ab…', updated_at: '2026-12-25T21:10:00+08:00', versions: 7, last_run: null,
        problem: { level: 'error', kind: 'syntax', message: '这一行少了冒号', hint: null, line: 13, column: 41, end_column: 42, bar_date: null, path: null, frames: [] } },
    ],
    code: { allowed: false, reason: '自己写的 Python 会在这台电脑上运行。要使用，请设置 TRACKER_ALLOW_CUSTOM_STRATEGIES=1 后重新启动。' },
    indicators: [{ id: 'sma', label: '均线', unit: 'price', args: [{ key: 'period', label: '天数', default: 20, min: 1, max: 1000 }] }],
    templates: [{ id: 'hold', name: '一直持有', text: '第一个能成交的交易日买入，一直拿到最后', rule: { version: 2, name: '一直持有', entry: { rule: 'always' }, exits: [], position_pct: 100 }, code: 'from backtesting.write import *\n…' }],
  } satisfies Library,
  'POST /strategies/check  (body)': { kind: 'rule', rule } satisfies CheckBody,
  'POST /strategies/check': { ok: true, problems: [], params: [{ ...param, key: '/entry/all/0/right/period', label: '买入条件 1 · 均线天数', default: 20, max: 1000 }], sentence: '收盘价上穿 20 日均线，并且成交量大于 20 日均量的 1.5 倍时买入；收盘价下穿 20 日均线时卖出；亏 8% 止损。', python: 'from backtesting.write import *\n…' } satisfies CheckAnswer,
  'POST /strategies/files  (body)': { kind: 'rule', name: '站上均线且放量', rule } satisfies NewFileBody,
  'GET /strategies/files/{id}': { kind: 'rule', rule, id: 'custom:s_c0de77a2', name: '站上均线且放量', sha256: 'c0de…', updated_at: '2026-12-26T00:01:00+08:00', params: [], problem: null, draft: null } satisfies StrategyFile,
  'PUT /strategies/files/{id}  (body)': { kind: 'rule', rule, base_sha256: 'c0de…', note: '止损改成 8%' } satisfies SaveFileBody,
  'DELETE /strategies/files/{id}': { deleted: 'custom:s_c0de77a2' },
  'GET /strategies/files/{id}/versions': { items: [{ sha256: 'c0de…', created_at: '2026-12-26T00:01:00+08:00', note: '止损改成 8%', runs: 3 }] } satisfies FileVersions,
  'GET /data/catalog': { kept: true, items: [{ ticker: 'HKG:00700', name: '腾讯控股', market: 'HK', kind: 'stock', first: '2016-12-28', last: '2026-12-24', bars: 2458, expected: 2459, missing: 1, up_to_date: true, status: 'warn', problems: 1, events: 11, source: '腾讯财经', fetched_at: '2026-12-25T18:00:00+08:00', runs: 4, gaps: [{ from: '2024-12-24', to: '2024-12-24', days: 1 }] }] } satisfies Catalog,
  'GET /data/series/{ticker}': { ticker: 'SHA:600519', name: '贵州茅台', currency: 'CNY', stored: { first: '2016-12-26', last: '2026-12-24' }, dates: ['2026-06-24', '2026-06-25'], open: [1511, 1494], high: [1528, 1506], low: [1508, 1490], close: [1520, 1500], volume: [2402200, 3120900], factor: [1, 1.01876676], share_factor: [1, 1], events: [{ date: '2026-06-25', kind: 'cash', text: '每股分红 28 元', cash_per_share: 28, share_ratio: 0, price_factor: 0.98157895, paid_on: null }], source: '腾讯财经', provisional_last: false,
    indicators: [{ key: 'sma(2)', label: 'SMA 2', pane: 'price', group: 'price', scale: 'price', values: [1515, 1496] }] } satisfies DataSeries,
  'GET /data/stats/{ticker}': { ticker: 'SHA:600519', currency: 'CNY', last: '2026-12-24', dividends_12m: 51.6, dividend_yield: 0.03296, spans: [{ key: '1y', start: '2025-12-24', total_return: 0.1423, annualized_return: 0.1423, volatility: 0.2211, max_drawdown: -0.1532, sharpe: 0.62 }, { key: 'all', start: '2016-12-26', total_return: 4.926, annualized_return: 0.1947, volatility: 0.2902, max_drawdown: -0.4731, sharpe: 0.71 }], yearly: [{ year: 2025, partial: false, total_return: -0.0312, max_drawdown: -0.1866 }, { year: 2026, partial: true, total_return: 0.1398, max_drawdown: -0.1532 }] } satisfies DataStats,
  'GET /data/compare': { dates: ['2026-12-23', '2026-12-24'], lines: [{ ticker: 'SHA:600519', name: '贵州茅台', currency: 'CNY', values: [1, 1.0061], total_return: 0.0061, annualized_return: null, volatility: null, max_drawdown: 0 }, { ticker: 'HKG:00700', name: '腾讯控股', currency: 'HKD', values: [1, 0.9954], total_return: -0.0046, annualized_return: null, volatility: null, max_drawdown: -0.0046 }], correlation: [[1, null], [null, 1]], warnings: ['两只的币种不同，没有换算汇率。'], missing: [] } satisfies DataCompare,
  'GET /data/quality/{ticker}': { ticker: 'HKG:00700', status: 'warn', checked_at: '2026-12-25T18:00:02+08:00', checks: [{ id: 'half_days', status: 'warn', title: '半日市', text: '1 个半日市没有成交量，已用第二来源补上。', count: 1, dates: ['2024-12-24'] }], second_source: { name: '雅虎财经', days: 2458, same: 0.998373, differences: [{ date: '2025-03-20', field: 'close', ours: 520, theirs: 519.5 }], more: 3 } } satisfies DataQuality,
  'POST /data/update': { id: 'u7', status: 'running', done: 1, total: 2, items: [{ ticker: 'SHA:600519', status: 'done', added: 4, last: '2026-12-24', message: null }, { ticker: 'HKG:00700', status: 'waiting', added: 0, last: null, message: null }] } satisfies UpdateJob,
  'GET /history': { total: 128, stats: { total_runs: 128, kept: true }, runs: [{ run_id: '9b1d04c7e2aa', run_date: '2026-12-26 00:04:50', ticker: 'SHA:600519', total_return: 0.030508, max_drawdown: 0, starred: false, title: '贵州茅台 · 双均线', params_text: '快线 10 · 慢线 30', excess: 0.002997, sharpe: null, notes: null, trust: 'warn', era: 'current', source_sha256: '5e1c…', spark: [1, 1.005766, 1.011766, 1.016566, 1.030508] }] } satisfies HistoryList3,
  'GET /history/overlay': {
    missing: [], warnings: [], differences: [{ key: 'slow', label: '慢线', values: ['30 日', '60 日'] }],
    runs: [
      { run_id: '9b1d04c7e2aa', title: '双均线 10/30', ticker: 'SHA:600519', name: '贵州茅台', currency: 'CNY', era: 'current', settings, core: core({ label: '双均线 10/30', total_return: 0.030508 }), trust: 'warn', dates: ['2026-06-22', '2026-06-23', '2026-06-24', '2026-06-25', '2026-06-26'], net: [1, 1.005766, 1.011766, 1.016566, 1.030508], source_sha256: '5e1c…', source: null, data_sha256: 'aa31…' },
      { run_id: '4f0c2a91b7de', title: '双均线 10/60', ticker: 'SHA:600519', name: '贵州茅台', currency: 'CNY', era: 'current', settings, core: core({ label: '双均线 10/60', total_return: 0 }), trust: 'warn', dates: ['2026-06-22', '2026-06-23', '2026-06-24', '2026-06-25', '2026-06-26'], net: [1, 1, 1, 1, 1], source_sha256: '5e1c…', source: null, data_sha256: 'aa31…' },
    ],
  } satisfies Overlay,
  'GET /sweeps': {
    kept: true, items: [{
      sweep_id: '5c1f90ab77de', created_at: '2026-12-25T21:40:12+08:00', status: 'completed', kind: 'settings', title: '贵州茅台 · 均线趋势 · 近 5 年', method: '均线趋势',
      tickers: [{ ticker: 'SHA:600519', name: '贵州茅台' }], combos: 8, preset: 'ma_trend', strategy: null, period: '5y', start_date: null, end_date: null, text: '后面没跑赢',
    }],
  } satisfies SweepList,
  'GET /selfcheck': { engine_version: '3.0.0', ran_at: '2026-12-26T00:00:10+08:00', status: 'ok', items: [{ id: 'referee', title: '两套程序对账', status: 'ok', text: '40 组随机行情，两套程序逐日相差不超过 ¥0.02。' }] } satisfies SelfCheck,
}
