// Run from the repository root: node --experimental-strip-types --test "dashboard/frontend/tests/*.test.mjs"
// 参数搜索: typed codes and candidate values, the request, the limits shown before the service refuses, the link that
// holds a whole search, and how its figures are laid out. 几种方法一起比: the link, the queue, what may be compared.
// And the person's own holdings as the start of both.
import assert from 'node:assert/strict';
import test from 'node:test';
import {
  COMPARE_METHODS, COMPARE_WARMUP, FIXED_NOTICE, MAX_ACTIVE, cellHref, cellKey, checkCompare, compareHref, compareJobs, compareProgress,
  compareReading, compareRow, compareRows, figuresOf, methodTally, parseCompare, runJobs,
} from '../src/features/backtest/compare.ts';
import { capitalFor, holdingsOf, questionsFor, splitSupport } from '../src/features/backtest/holdings.ts';
import { EMPTY_FORM, parseLink, prefillFromLink } from '../src/features/backtest/model.ts';
import {
  VERDICTS, checkSweep, formFromSweep, metricFigure, paramsText, parseSweepLink, parseTickers, parseValues, rowHref, rowLinkParams, sweepForm,
  sweepHref, sweepLines, sweepMap, sweepPresets, variedKeys,
} from '../src/features/backtest/sweep.ts';

const MA = { id: 'ma_trend', name: '均线趋势', summary: '', params: [{ key: 'period', label: '均线天数', unit: '日', default: 20, min: 2, max: 250, step: 1 }] };
const STOP = { id: 'stop_target', name: '止损止盈', summary: '', params: [{ key: 'entry_date', label: '买入日期', unit: 'date', default: null, min: null, max: null, step: null }] };
const period = MA.params[0];

test('codes are split on commas of either kind, spaces and lines, each once', () => {
  assert.deepEqual(parseTickers(' 600519，510300, aapl\n0700.HK、600519 '), ['600519', '510300', 'AAPL', '0700.HK']);
  assert.deepEqual(parseTickers('  '), []);
});

test('candidate values are lists or ranges, checked against the bounds', () => {
  assert.deepEqual(parseValues('10, 20，60 20', period), { values: [10, 20, 60] });
  assert.deepEqual(parseValues('10-60/10', period), { values: [10, 20, 30, 40, 50, 60] });
  assert.deepEqual(parseValues('0.1-0.5/0.1', { label: 'x', min: 0, max: 1 }), { values: [0.1, 0.2, 0.3, 0.4, 0.5] });
  for (const bad of ['abc', '10-', '60-10/5', '10-60/0', '1', '300', '2-250/0.01']) assert.ok('error' in parseValues(bad, period), bad);
});

test('a valid form becomes the request; untouched values are left to the service', () => {
  const form = { ...sweepForm('ma_trend'), tickers: '600519, 510300' };
  const check = checkSweep(form, MA);
  assert.deepEqual(check.errors, {});
  assert.deepEqual(check.body, { tickers: ['600519', '510300'], preset: 'ma_trend', grid: { period: [10, 20, 30, 60, 120] }, period: '5y', metric: 'sharpe_ratio', train_ratio: 0.7 });
  assert.equal(check.runs, 20);
  assert.deepEqual(checkSweep({ ...form, values: { period: '' } }, MA).body.grid, {});
  assert.equal(checkSweep({ ...form, capital: '200000' }, MA).body.capital, 200000);
  assert.ok(checkSweep({ ...form, capital: '0' }, MA).errors.capital);
});

test('missing codes, too many codes and too many runs are refused before the request', () => {
  const form = sweepForm('ma_trend');
  assert.ok(checkSweep(form, MA).errors.tickers);
  assert.match(checkSweep({ ...form, tickers: '1 2 3 4 5 6 7' }, MA).errors.tickers, /最多 6 个/);
  assert.match(checkSweep({ ...form, tickers: 'A', values: { period: '2-100/1' } }, MA).errors.period ?? checkSweep({ ...form, tickers: 'A', values: { period: '2-62/1' } }, MA).errors.form, /太多|最多 60 组/);
  assert.match(checkSweep({ ...form, tickers: 'A B C', values: { period: '2-51/1' } }, MA).errors.form, /最多 240 次/);
  assert.equal(checkSweep({ ...form, tickers: 'A' }, undefined).body, null);
});

test('a one-time entry is not offered; rows read and link by their parameters; the tab has a link', () => {
  assert.deepEqual(sweepPresets([MA, STOP]).map((item) => item.id), ['ma_trend']);
  assert.equal(paramsText({ stop_pct: 8, period: null }, { stop_pct: '亏损多少止损（0 表示不用）', period: '均线天数' }), '亏损多少止损 8，均线天数 默认');
  assert.deepEqual(rowLinkParams({ params: { period: 60, x: null } }), { period: '60' });
  const link = parseLink('?tab=sweep&sweep=abc');
  assert.equal(link.tab, 'sweep');
  assert.deepEqual(link.params, {});
});

const query = (href) => new URLSearchParams(href.split('?')[1]);

test('a search’s link holds the whole form, so a search the service has forgotten can be run again', () => {
  const form = { ...sweepForm('breakout'), tickers: 'SHA:600519, HKG:00700', values: { high_days: '20, 40', low_days: '' }, period: '3y', trainPercent: '80', metric: 'calmar_ratio', capital: '500000' };
  const href = sweepHref(form, 'abc');
  assert.deepEqual(parseSweepLink(query(href)), form);
  assert.equal(query(href).get('sweep'), 'abc');
  assert.equal(parseSweepLink(new URLSearchParams('tab=sweep&sweep=abc')), null, 'an old link has only the id');
  // Text no code can be is left out of an address: it would only stretch the page.
  const long = 'A'.repeat(400);
  assert.deepEqual(parseCompare(new URLSearchParams(`methods=1&tickers=SHA:DEMO,${long}`)).tickers, ['SHA:DEMO']);
  assert.equal(parseSweepLink(new URLSearchParams(`tickers=SHA:DEMO,${long}`)).tickers, 'SHA:DEMO');
  assert.deepEqual(parseSweepLink(new URLSearchParams('tickers=A&preset=ma_trend&period=9y&train=5&metric=x')), { ...sweepForm('ma_trend'), tickers: 'A' });
  const back = formFromSweep({ tickers: [{ ticker: 'SHA:600519' }], preset: 'ma_trend', period: '1y', metric: 'total_return', train_ratio: 0.6, capital: null, grid: { period: [10, 20] } });
  assert.deepEqual(back, { tickers: 'SHA:600519', preset: 'ma_trend', period: '1y', metric: 'total_return', trainPercent: '60', capital: '', values: { period: '10, 20' } });
});

const sweepFigures = (sharpe, total, fills = 12) => ({ sharpe_ratio: sharpe, total_return: total, calmar_ratio: null, fills, closed_trades: fills / 2 });
const sweepRow = (params, train, test) => ({ params, train, test, train_rank: 1, test_rank: 1 });

test('two parameters are two maps on one scale, the pick marked in both; no trade is 没有交易, never 0.00%', () => {
  const rows = [
    sweepRow({ high_days: 40, low_days: 10 }, sweepFigures(2, 0.4), sweepFigures(-1, -0.1)),
    sweepRow({ high_days: 20, low_days: 10 }, sweepFigures(1, 0.2), sweepFigures(0.5, 0.05)),
    sweepRow({ high_days: 60, low_days: 10 }, sweepFigures(0.9, 0.1), sweepFigures(0, 0, 0)),
    sweepRow({ high_days: 20, low_days: 20 }, sweepFigures(0.8, 0.1), sweepFigures(1, 0.1)),
    sweepRow({ high_days: 40, low_days: 20 }, sweepFigures(null, 0.1), sweepFigures(1, 0.1)),
  ];
  const item = { ticker: 'X', rows };
  const map = sweepMap(item, ['high_days', 'low_days'], 'sharpe_ratio');
  assert.deepEqual([map.rowKey, map.rowValues, map.colKey, map.colValues], ['high_days', [20, 40, 60], 'low_days', [10, 20]]);
  const [train, test] = [map.parts.train, map.parts.test];
  assert.equal(train[1][0].text, '2.00');
  assert.ok(train[1][0].picked && test[1][0].picked, 'the pick is marked in both maps');
  assert.equal([...train.flat(), ...test.flat()].filter((cell) => cell?.picked).length, 2);
  assert.deepEqual([train[1][0].step, test[1][0].step], [4, 0], 'one scale: the highest of both and the lowest of both');
  assert.equal(train[0][0].step, test[0][1].step, 'the same figure has the same shade in both');
  assert.deepEqual([test[2][0].text, test[2][0].idle, test[2][0].step], ['没有交易', true, 0]);
  assert.equal(train[1][1].text, '不可用');
  assert.equal(train[2][1], undefined, 'a skipped combination has no cell');
  const returns = sweepMap(item, ['high_days', 'low_days'], 'total_return');
  assert.deepEqual([returns.parts.train[1][0].step, returns.parts.train[0][0].step, returns.parts.test[1][0].step], [4, 2, 1]);
  assert.equal(returns.parts.test[1][0].value, -0.1);
  assert.equal(metricFigure(sweepFigures(0, 0, 0), 'total_return').text, '没有交易');
  assert.equal(sweepMap(item, ['high_days'], 'sharpe_ratio'), null);
  // A third searched parameter is held at the pick's value, and said.
  const three = { rows: [...rows.map((row) => ({ ...row, params: { ...row.params, stop: 8 } })), sweepRow({ high_days: 20, low_days: 10, stop: 5 }, sweepFigures(9, 9), sweepFigures(9, 9))] };
  const held = sweepMap(three, ['high_days', 'low_days', 'stop'], 'sharpe_ratio');
  assert.deepEqual(held.fixed, [{ key: 'stop', value: 8 }]);
  assert.equal(held.parts.train[0][0].text, '1.00');
});

test('one parameter is two lines over its values, in order, with the pick', () => {
  const rows = [sweepRow({ period: 60 }, sweepFigures(2, 0.4), sweepFigures(-1, -0.1)), sweepRow({ period: 10 }, sweepFigures(1, 0.2), sweepFigures(0, 0, 0)), sweepRow({ period: 120 }, sweepFigures(0.5, 0.2), sweepFigures(1, 0.2))];
  const lines = sweepLines({ rows }, ['period'], 'sharpe_ratio');
  assert.deepEqual([lines.key, lines.steps, lines.train, lines.test, lines.picked], ['period', ['10', '60', '120'], [1, 2, 0.5], [null, -1, 1], 1]);
  assert.deepEqual(variedKeys({ rows: rows.slice(0, 1) }, ['period']), []);
  assert.equal(sweepLines({ rows: rows.slice(0, 1) }, ['period'], 'sharpe_ratio'), null);
});

test('a combination opens as a full backtest with its own parameters, over the whole period or one part', () => {
  const item = { ticker: 'SHA:600519', warmup: 149, train: { start: '2021-12-23', end: '2025-06-20' }, test: { start: '2025-06-23', end: '2026-12-22' } };
  const row = sweepRow({ period: 60 }, sweepFigures(1, 1), sweepFigures(1, 1));
  const presets = [MA];
  const open = (href) => prefillFromLink(parseLink(href.split('?')[1]), { presets }, EMPTY_FORM).form;
  const whole = open(rowHref(item, { preset: 'ma_trend', period: '5y', capital: null }, row));
  assert.deepEqual([whole.params.period, whole.period, whole.warmup], ['60', '5y', '149'], 'the parameter `period` and the range `period` are both kept');
  const part = open(rowHref(item, { preset: 'ma_trend', period: '5y', capital: 200000 }, row, 'test'));
  assert.deepEqual([part.params.period, part.period, part.start, part.end, part.capital], ['60', 'custom', '2025-06-23', '2026-12-22', '200000']);
});

test('every verdict of the service has its words; few trades is a warning, never the accent', () => {
  assert.deepEqual(Object.keys(VERDICTS).sort(), ['ahead', 'behind', 'few_trades', 'no_trades', 'unknown', 'unstable']);
  assert.equal(VERDICTS.few_trades.tone, 'warn');
  assert.deepEqual(Object.entries(VERDICTS).filter(([, view]) => view.tone === 'accent').map(([code]) => code), ['ahead']);
});

// -- 几种方法一起比 ---------------------------------------------------------------------------------

const SPEC = { tickers: ['SHA:600519'], period: '3y', capital: '' };

test('a comparison link holds what to run, never a run; its requests share dates, capital, costs and warm-up and are not saved', () => {
  const spec = { tickers: ['SHA:600519', 'HKG:00700'], period: '5y', capital: '500000' };
  assert.equal(compareHref(spec), '/backtest?tab=quick&methods=1&tickers=SHA%3A600519%2CHKG%3A00700&period=5y&capital=500000');
  assert.deepEqual(parseCompare(query(compareHref(spec))), spec);
  assert.equal(parseCompare(new URLSearchParams('ticker=A&preset=ma_trend')), null);
  assert.deepEqual(parseCompare(new URLSearchParams('methods=1')), { tickers: [], period: '3y', capital: '' });
  assert.equal(parseLink(query(compareHref(spec))).tab, 'quick');
  const jobs = compareJobs(spec);
  assert.equal(jobs.length, 8);
  assert.deepEqual([...new Set(jobs.map(({ body }) => { const { ticker, preset, ...rest } = body; return JSON.stringify(rest); }))],
    [JSON.stringify({ period: '5y', benchmark: 'none', warmup: COMPARE_WARMUP, save: false, capital: 500000 })], 'the method and the stock are the only differences');
  assert.deepEqual(jobs.slice(0, 4).map((job) => job.body.preset), [...COMPARE_METHODS]);
  assert.ok(jobs.every((job) => !('params' in job.body)), 'default parameters');
  assert.ok(checkCompare({ ...spec, tickers: [] }).tickers && checkCompare({ ...spec, tickers: ['1', '2', '3', '4', '5', '6', '7'] }).tickers);
  assert.ok(checkCompare({ ...spec, capital: '0' }).capital);
});

const facts = (over = {}) => ({ name: '示例', currency: 'CNY', capital: 100000, first_date: '2023-12-25', last_date: '2026-12-22', adjust: 'qfq',
  total_return: 0.1, annualized_return: 0.03, max_drawdown: -0.2, closed_trades: 12, fills: 25, fees_total: 80, same_stock_return: 0.1, ...over });
const finished = (id, over, hash = 'aaaaaaaaaa') => ({ run_id: id, status: 'completed', error: null, result: { facts: facts(over), metrics: { sharpe_ratio: 0.5 },
  equity: [{ date: '2023-12-25', net_value: 1 }, { date: '2026-12-22', net_value: 1.1 }], manifest: { data_sha256: hash } } });
const refusal = (error) => ({ status: error.status, message: error.message, errors: [] });
const failure = (status, message = 'x') => Object.assign(new Error(message), { status });

function fakeService({ limit = 4, busyFor = 0, polls = 2, answer = (body, id) => finished(id), refuse = () => null } = {}) {
  const live = new Map();
  const log = { most: 0, busy: 0, started: [], cancelled: [], waits: 0 };
  let next = 0;
  return {
    log,
    start: async (body) => {
      const refused = refuse(body);
      if (refused) throw refused;
      if (log.busy < busyFor || live.size >= limit) { log.busy += 1; throw failure(429, '同时进行的回测已有 4 个'); }
      const id = `r${next += 1}`;
      live.set(id, { body, polls });
      log.started.push(`${body.ticker} ${body.preset}`);
      log.most = Math.max(log.most, live.size);
      return id;
    },
    read: async (id) => {
      const run = live.get(id);
      if (!run) throw failure(404);
      run.polls -= 1;
      if (run.polls > 0) return { run_id: id, status: 'running', error: null, result: null };
      live.delete(id);
      return answer(run.body, id);
    },
    cancel: async (id) => { log.cancelled.push(id); live.delete(id); },
    wait: async () => { log.waits += 1; },
    refusal,
  };
}

async function compare(spec, service, stopped = () => false) {
  const cells = {};
  const notes = [];
  await runJobs(compareJobs(spec), service, (key, state) => { cells[key] = state; if (state.note) notes.push(state.note); }, stopped);
  return { cells, notes };
}

test('six stocks with four methods: never more than two at a time, and a full service is waited out, not shown as a failure', async () => {
  const spec = { tickers: ['A1', 'A2', 'A3', 'A4', 'A5', 'A6'], period: '3y', capital: '' };
  const service = fakeService({ busyFor: 5 });
  const { cells, notes } = await compare(spec, service);
  assert.equal(service.log.started.length, 24);
  assert.ok(service.log.most <= MAX_ACTIVE && MAX_ACTIVE <= 2, `at most two: ${service.log.most}`);
  assert.equal(service.log.busy, 5);
  assert.ok(Object.values(cells).every((cell) => cell.status === 'done' && cell.note === null));
  assert.ok(notes.every((note) => !/429|已有 4 个/.test(note)), 'the refusal itself never reaches the page');
  assert.deepEqual(compareProgress(spec, cells), { done: 24, total: 24 });
  assert.ok(Object.values(cells).every((cell) => cell.figures.curve === null), 'only the figures are kept');
});

test('a refused stock fails alone with the service’s reason; a lost connection is tried again; a run lost to a restart says so', async () => {
  const reason = '没有取到行情';
  const one = await compare({ ...SPEC, tickers: ['BAD', 'GOOD'] }, fakeService({ refuse: (body) => (body.ticker === 'BAD' ? failure(422, reason) : null) }));
  const [bad, good] = compareRows({ ...SPEC, tickers: ['BAD', 'GOOD'] }, one.cells);
  assert.ok(bad.settled && bad.problem.includes(reason) && good.problem === null && good.hold.status === 'done');
  let drops = 3;
  const flaky = await compare(SPEC, fakeService({ refuse: () => (drops-- > 0 ? failure(undefined, '连接失败') : null) }));
  assert.ok(Object.values(flaky.cells).every((cell) => cell.status === 'done'));
  const lost = fakeService();
  lost.read = async () => { throw failure(404); };
  assert.match(Object.values((await compare(SPEC, lost)).cells)[0].note, /服务重启过/);
});

test('stopping cancels what runs and leaves the rest marked as stopped', async () => {
  let stop = false;
  const service = fakeService({ polls: 1000 });
  service.wait = async () => { stop = true; };
  const { cells } = await compare(SPEC, service, () => stop);
  assert.equal(service.log.cancelled.length, MAX_ACTIVE);
  assert.equal(service.log.started.length, MAX_ACTIVE);
  assert.ok(Object.values(cells).every((cell) => cell.status === 'stopped'));
});

const cellsOf = (ticker, figures) => Object.fromEntries(COMPARE_METHODS.map((method) => {
  const { hash, ...over } = figures[method] ?? {};
  return [cellKey(ticker, method), { status: 'done', note: null, figures: figuresOf(finished(method, over, hash), true) }];
}));

test('the reading: who beat holding, a handful of trades named as luck, a shallower fall, no trade at all', () => {
  const row = compareRow('X', cellsOf('X', {
    buy_and_hold: { total_return: 0.314483, max_drawdown: -0.35, closed_trades: 0, fills: 1 },
    ma_trend: { total_return: 0.238875, max_drawdown: -0.216281, closed_trades: 51 },
    rsi_rebound: { total_return: 0.5, max_drawdown: -0.4, closed_trades: 4 },
    breakout: { total_return: 0, max_drawdown: 0, closed_trades: 0, fills: 0 },
  }));
  assert.deepEqual(row.cells.map((cell) => cell.gap), ['-0.075608', '0.185517', null]);
  assert.deepEqual(row.cells.map((cell) => [cell.few, cell.idle]), [[false, false], [true, false], [true, true]]);
  assert.equal(row.hold.gap, null);
  const text = compareReading(row);
  assert.match(text[0], /跑赢一直持有（\+31\.45%）的有：超跌反弹（\+50\.00%）/);
  assert.match(text[1], /超跌反弹只完成 4 笔交易，结果多半是运气/);
  assert.match(text[2], /最大回撤比一直持有（-35\.00%）浅的：均线趋势（-21\.63%）/);
  assert.match(text[3], /突破一次都没有交易/);
  assert.match(FIXED_NOTICE, /不代表以后有效/);
  const none = compareRow('X', cellsOf('X', { buy_and_hold: { total_return: 0.4, max_drawdown: -0.1, fills: 1 } }));
  assert.match(compareReading(none)[0], /三个方法都没有跑赢一直持有/);
  assert.equal(row.hold.figures.curve.values.length, 2, 'one stock keeps its curves for the chart');
});

test('runs that differ in dates, adjustment or data are named and never ranked', () => {
  const same = { total_return: 0.1 };
  const base = { buy_and_hold: same, ma_trend: { total_return: 0.9 }, rsi_rebound: same, breakout: same };
  assert.deepEqual(compareRow('X', cellsOf('X', base)).mismatch, []);
  for (const [change, words] of [
    [{ last_date: '2026-12-23' }, /起止日期不同：一直持有、超跌反弹、突破 2023-12-25 至 2026-12-22；均线趋势 2023-12-25 至 2026-12-23/],
    [{ adjust: 'hfq' }, /复权方式不同：.*均线趋势 后复权/],
    [{ hash: 'bbbbbbbbbbbb' }, /行情数据不同：.*均线趋势 指纹 bbbbbbbb/],
    [{ hash: null }, /均线趋势 没有记录行情数据，无法核对/],
  ]) {
    const row = compareRow('X', cellsOf('X', { ...base, ma_trend: { total_return: 0.9, ...change } }));
    assert.equal(row.mismatch.length, 1);
    assert.match(row.mismatch[0], words);
    assert.ok(row.cells.every((cell) => cell.gap === null), 'no difference is worked out');
    assert.deepEqual(compareReading(row), ['几次回测用的日期或数据不一样，不能排出高低。']);
    assert.ok(methodTally([row]).every((item) => item.compared === 0), 'and it counts for no method');
  }
});

test('a stock whose one lot costs more than the capital says why; the tally counts only what can be compared', () => {
  const reason = '一直持有也买不进。';
  const poor = compareRow('P', cellsOf('P', { buy_and_hold: { total_return: 0, fills: 0, same_stock_return: null, same_stock_reason: reason } }));
  assert.equal(poor.problem, reason);
  assert.ok(poor.cells.every((cell) => cell.gap === null));
  const rows = [poor, compareRow('X', cellsOf('X', { buy_and_hold: { total_return: 0.1 }, ma_trend: { total_return: 0.2 }, rsi_rebound: { total_return: 0.05 }, breakout: { total_return: 0, fills: 0 } }))];
  assert.deepEqual(methodTally(rows), [{ method: 'ma_trend', ahead: 1, compared: 1 }, { method: 'rsi_rebound', ahead: 0, compared: 1 }, { method: 'breakout', ahead: 0, compared: 0 }]);
  const href = cellHref('X', rows[1].cells[0], { ...SPEC, tickers: ['X'] });
  assert.equal(parseLink(href.split('?')[1]).run, 'ma_trend');
  const again = prefillFromLink(parseLink(href.split('?')[1]), { presets: [MA] }, EMPTY_FORM).form;
  assert.deepEqual([again.ticker, again.period, again.warmup], ['X', '3y', '60'], 'the same settings, should the run be gone');
});

// -- the person's holdings --------------------------------------------------------------------------

const position = (ticker, value, over = {}) => ({ ticker, name: `名 ${ticker}`, currency: 'CNY', quantity: '100', price: '10', market_value_cny: value, ...over });

test('holdings: each stock once whatever the accounts, the largest first, sold-out rows left out', () => {
  const held = holdingsOf({ accounts: [
    { positions: [position('A', '300'), position('B', '500'), position('Z', '900', { quantity: '0' })] },
    { positions: [position('A', '400'), position('C', null)] },
  ] });
  assert.deepEqual(held.map((item) => [item.ticker, item.value]), [['A', '700'], ['B', '500'], ['C', null]]);
  assert.deepEqual(holdingsOf(undefined), []);
  const split = splitSupport(held, { A: { lot: 100, refused: null }, B: { lot: null, refused: '暂不支持北交所代码' } });
  assert.deepEqual([split.usable.map((item) => item.ticker), split.refused.map((item) => item.refused), split.pending], [['A'], ['暂不支持北交所代码'], 1]);
});

test('the capital of a question fits two lots of every stock in it', () => {
  assert.equal(capitalFor([{ price: '10', lot: 100 }]), '');
  assert.equal(capitalFor([{ price: '500', lot: 100 }]), '', 'exactly two lots');
  assert.equal(capitalFor([{ price: '1500', lot: 100 }, { price: '10', lot: 100 }]), '500000');
  assert.equal(capitalFor([{ price: null, lot: 100 }, { price: '10', lot: null }]), '');
  assert.equal(capitalFor([{ price: '99999999', lot: 100 }]), '10000000');
});

test('the questions are filled links about the chosen holding, and none of them starts a run', () => {
  const all = ['A', 'B', 'C', 'D', 'E', 'F', 'G'].map((ticker) => ({ ticker, price: '10', lot: 100 }));
  const questions = questionsFor(all[1], all);
  assert.deepEqual(questions.map((item) => item.id), ['methods', 'timing', 'stop', 'period', 'portfolio']);
  const by = Object.fromEntries(questions.map((item) => [item.id, query(item.href)]));
  assert.deepEqual(parseCompare(by.methods), { tickers: ['B'], period: '3y', capital: '' });
  assert.deepEqual(parseCompare(by.portfolio).tickers, ['A', 'B', 'C', 'D', 'E', 'F'], 'six at most, the largest');
  assert.equal(by.timing.get('ticker'), 'B');
  assert.deepEqual(parseLink(by.stop).params, { stop_pct: '8', target_pct: '0', trailing_pct: '0' }, 'only the stop is on');
  assert.equal(parseSweepLink(by.period).tickers, 'B');
  assert.ok(questions.every((item) => !query(item.href).get('run') && !query(item.href).get('sweep')));
  assert.equal(questionsFor(all[0], all.slice(0, 1)).length, 4, 'one holding: nothing to put side by side');
  for (const item of questions) assert.doesNotMatch(item.title + item.text, /应该|建议/);
});
