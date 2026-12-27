// Run from the repository root: node --experimental-strip-types --test "dashboard/frontend/tests/*.test.mjs"
// What the backtest pages share below the form (tests/backtest3Model.test.mjs has the form itself): links into them (the URL contract), the
// service's refusals next to their field, a run's settings read back, the person's holdings as things to backtest, and the few words made here
// from the codes of a run. At the end two rules about the code of all of them.
import assert from 'node:assert/strict';
import { readFileSync, readdirSync } from 'node:fs';
import { dirname, join } from 'node:path';
import test from 'node:test';
import { fileURLToPath } from 'node:url';
import { buildBody3, prefill3 } from '../src/features/backtest/form3.ts';
import { holdingsOf, splitSupport } from '../src/features/backtest/holdings.ts';
import {
  EMPTY_FORM, backtestHref, checkNumber, formFromSpec, fractionToPercentText, hasPrefill, holdingLink, parseLink, percentToFraction, planLink, refusalErrors, watchLink,
} from '../src/features/backtest/model.ts';
import { coverageProblems, decimalText, plainReading, sourceText, unfilledOutcome, unfilledReason } from '../src/features/backtest/result.ts';

const SRC = join(dirname(fileURLToPath(import.meta.url)), '..', 'src');

const param = (key, label, more = {}) => ({ key, label, type: 'number', unit: null, default: null, min: null, max: null, step: 1, choices: null, ...more });
const TREND = [param('period', '均线天数', { type: 'integer', unit: '日', default: 20, min: 2, max: 250 })];
const RSI = [param('buy_below', 'RSI 低于多少时买入', { default: 30, min: 5, max: 50 }), param('sell_above', 'RSI 高于多少时卖出', { default: 70, min: 50, max: 95 })];
const STOP = [
  param('entry_date', '买入日期', { type: 'date', unit: 'date' }), param('stop_pct', '亏损多少止损（0 表示不用）', { unit: '%', default: 8, min: 0, max: 50 }),
  param('target_pct', '盈利多少止盈（0 表示不用）', { unit: '%', default: 20, min: 0, max: 500 }),
];
const preset = (id, name, params) => ({ id, kind: 'preset', builtin: true, name, summary: '', params, problem: null, sha256: null, updated_at: null, versions: 0, last_run: null });
const LIBRARY = [preset('buy_and_hold', '一直持有', []), preset('ma_trend', '均线趋势', TREND), preset('rsi_rebound', '超跌反弹', RSI), preset('stop_target', '止损止盈', STOP)];

// -- links ----------------------------------------------------------------------------------------

test('a link is read by the documented keys; unknown keys are parameters, junk is dropped', () => {
  const link = parseLink('?ticker=sha:demo&preset=stop_target&entry=2025-03-03&from=holding&stop_pct=8&capital=50000&from2=&period=5y');
  assert.deepEqual([link.ticker, link.preset, link.entry, link.from, link.capital, link.period], ['SHA:DEMO', 'stop_target', '2025-03-03', 'holding', '50000', '5y']);
  assert.deepEqual(link.params, { stop_pct: '8' });
  assert.equal(parseLink('?from=elsewhere').from, null);
  assert.equal(parseLink('?period=9y').period, null);
  assert.equal(parseLink('?period=10y').period, '10y', 'every period of the bar can be linked');
  // Text no code can be is not taken from an address: it would only stretch the page.
  assert.equal(parseLink(`?ticker=${'A'.repeat(400)}`).ticker, null);
  assert.ok(hasPrefill(parseLink('?ticker=SHA:DEMO')));
  assert.ok(!hasPrefill(parseLink('?run=abc&tab=history')));
});

test('a parameter named like a key of the link travels as p.<key>; a custom period and the warm-up come with it', () => {
  const link = parseLink('?ticker=SHA:DEMO&preset=ma_trend&period=5y&p.period=60&stop_pct=8');
  assert.deepEqual([link.period, link.params], ['5y', { period: '60', stop_pct: '8' }]);
  const { form } = prefill3(link, LIBRARY);
  assert.deepEqual([form.params, form.period], [{ period: '60' }, '5y'], 'the days of the average, not the period of the run; a parameter the method has not is left out');
  const part = prefill3(parseLink('?ticker=SHA:DEMO&preset=ma_trend&start=2025-01-02&end=2026-11-18&warmup=149&p.period=120'), LIBRARY).form;
  assert.deepEqual(buildBody3(part, LIBRARY).body, {
    ticker: 'SHA:DEMO', preset: 'ma_trend', params: { period: 120 }, period: 'custom', start_date: '2025-01-02', end_date: '2026-11-18', warmup: 149, cost_model: 'fixed',
  });
  assert.equal(parseLink('?start=2025-13-40').start, null, 'a date that does not exist is dropped');
  // The keys of the other places are never taken for parameters.
  assert.deepEqual(parseLink('?mode=methods&tickers=A&train=70&metric=total_return&grid.period=10,20&sweep=x&view=days&ids=a,b').params, {});
});

test('holding, watch and plan links; a plan’s absolute stop and target become % of its entry price, shown', () => {
  assert.equal(holdingLink('SHA:DEMO', '50000'), '/backtest?ticker=SHA%3ADEMO&preset=ma_trend&from=holding&capital=50000&cost_model=size');
  for (const none of [null, '0']) assert.equal(holdingLink('SHA:DEMO', none), '/backtest?ticker=SHA%3ADEMO&preset=ma_trend&from=holding&cost_model=size');
  assert.equal(watchLink('HKG:00700'), '/backtest?ticker=HKG%3A00700&preset=ma_trend&from=watch&cost_model=size');
  assert.equal(backtestHref({ preset: 'x', ticker: '' }), '/backtest?preset=x');
  const href = planLink({ id: 7, ticker: 'SHA:DEMO', entry_low: '58', entry_high: '61', stop_price: '54', target_price: '66', entry_day: '2026-11-17' });
  const link = parseLink(href.split('?')[1]);
  assert.deepEqual([link.entryPrice, link.plan, link.entry], ['59.5', '7', '2026-11-17'], 'the middle of the entry range, exactly');
  const { form, conversions, notes } = prefill3(link, LIBRARY);
  assert.deepEqual(form.params, { stop_pct: '9.24', target_pct: '10.92', entry_date: '2026-11-17' });
  assert.match(conversions.stop_pct, /止损价 54 相对计划买入价 59.5 为 9.24%/);
  assert.match(conversions.target_pct, /10.92%/);
  assert.match(notes[0], /交易计划（计划 #7）/);
  assert.equal(form.costModel, 'size', 'begun in the app: the costs of a new run');
  // A stop above the entry is not converted, and the reason is shown.
  const odd = prefill3(parseLink(planLink({ id: 1, ticker: 'SHA:DEMO', entry_low: '50', entry_high: null, stop_price: '55', target_price: null, entry_day: null }).split('?')[1]), LIBRARY);
  assert.equal(odd.form.params.stop_pct, undefined);
  assert.match(odd.conversions.stop_pct, /没有换算/);
});

test('the URL contract is documented at the top of the model', () => {
  const head = readFileSync(join(SRC, 'features', 'backtest', 'model.ts'), 'utf8').slice(0, 2500);
  for (const key of ['ticker=EXCH:CODE', 'preset=<id>', 'entry=<YYYY-MM-DD>', 'from=holding|plan|watch', 'never starts a run']) assert.ok(head.includes(key), key);
});

// -- numbers and refusals -------------------------------------------------------------------------

test('percent is typed and a fraction is sent, both exactly', () => {
  assert.equal(percentToFraction('0.025'), 0.00025);
  assert.equal(fractionToPercentText(0.00025), '0.025');
  assert.equal(fractionToPercentText(0.0005), '0.05');
  assert.equal(fractionToPercentText(null), '');
  assert.equal(checkNumber('abc', { label: 'x' }), 'x应为数字');
  assert.equal(checkNumber('', { label: 'x', min: 1 }), null, 'empty is the default');
  assert.equal(decimalText(1e-7), '0.0000001', 'no exponent');
  assert.equal(decimalText(1234567.5), '1234567.5');
  assert.equal(decimalText(Number.NaN), null);
});

test('the service’s refusals go next to their field; a server error is never a field’s fault', () => {
  const said = (message, params = TREND, more = {}) => refusalErrors({ status: 422, message, errors: [], ...more }, params);
  assert.deepEqual(said('「均线天数」应为整数, 收到 20.5'), { 'param:period': '「均线天数」应为整数, 收到 20.5' });
  assert.deepEqual(said('本金必须大于 0', TREND, { errors: [{ field: 'capital', message: '本金必须大于 0' }] }), { capital: '本金必须大于 0' });
  assert.deepEqual(said('演示模式只能回测演示持仓里的标的：SHA:DEMO', TREND, { status: 403 }), { ticker: '演示模式只能回测演示持仓里的标的：SHA:DEMO' });
  assert.deepEqual(Object.keys(said('没有认出 70x，写全代码，例如 00700、600519、AAPL')), ['ticker'], 'a code that is not understood is said at the stock');
  assert.deepEqual(said('对比基准: 不认识的代码'), { benchmark: '对比基准: 不认识的代码' });
  assert.deepEqual(Object.keys(said('开始日期 2026-11-19 必须早于结束日期 2026-11-19')), ['start']);
  assert.deepEqual(Object.keys(said('买入日期 2030-01-01 晚于回测结束日期 2026-11-19', STOP)), ['param:entry_date']);
  // Two numbers together: next to each of them where the method has both.
  const pair = '买入的 RSI 线 (30) 应低于卖出的 RSI 线 (30)';
  assert.deepEqual(said(pair, RSI), { 'param:buy_below': pair, 'param:sell_above': pair });
  assert.deepEqual(said(pair), { form: pair });
  assert.deepEqual(said('预设方法出错，已记录', TREND, { status: 500 }), { form: '预设方法出错，已记录' });
  assert.deepEqual(said('请求超时，请稍后重试', TREND, { status: undefined }), { form: '请求超时，请稍后重试' });
  assert.deepEqual(said('说不清楚的问题'), { form: '说不清楚的问题' });
});

// -- a run read back ------------------------------------------------------------------------------

test('the specification of a run fills the form; what was left to the service stays empty', () => {
  const filled = formFromSpec({
    ticker: 'HKG:00700', strategy: { kind: 'preset', id: 'ma_trend', params: { period: 30 } }, period: { preset: '10y' },
    capital: 100, commission_buy: 0.0003, commission_sell: null, min_commission: null, slippage_pct: 0.0005, lot_size: null, benchmark: 'IDX:HSCEI', warmup: 90, warmup_auto: false,
  });
  assert.deepEqual(filled, {
    ...EMPTY_FORM, ticker: 'HKG:00700', method: { kind: 'preset', id: 'ma_trend' }, params: { period: '30' }, period: '10y', capital: '100', commissionBuy: '0.03', slippage: '0.05',
    benchmark: 'custom', benchmarkCode: 'IDX:HSCEI', warmup: '90',
  });
  assert.equal(formFromSpec({ ticker: 'X', warmup: 35, warmup_auto: true }).warmup, '', 'the days the service took by itself were not typed');
  assert.equal(formFromSpec({ ticker: 'X', benchmark: 'none' }).benchmark, 'none');
  const custom = formFromSpec({ ticker: 'X', period: { preset: 'custom', start: '2024-01-02', end: '2025-01-02' } });
  assert.deepEqual([custom.period, custom.start, custom.end], ['custom', '2024-01-02', '2025-01-02']);
});

// -- the person's holdings ------------------------------------------------------------------------

test('holdings: each stock once whatever the accounts, the largest first, sold-out rows left out, those the service refuses with its reason', () => {
  const position = (ticker, value, more = {}) => ({ ticker, name: ticker, quantity: '100', currency: 'CNY', market_value_cny: value, ...more });
  const held = holdingsOf({ accounts: [
    { positions: [position('A', '300'), position('B', '500'), position('Z', '900', { quantity: '0' })] },
    { positions: [position('A', '400'), position('C', null)] },
  ] });
  assert.deepEqual(held.map((item) => [item.ticker, item.value]), [['A', '700'], ['B', '500'], ['C', null]]);
  assert.deepEqual(holdingsOf(undefined), []);
  const split = splitSupport(held, { A: { refused: null }, B: { refused: '暂不支持北交所代码' } });
  assert.deepEqual([split.usable.map((item) => item.ticker), split.refused.map((item) => item.refused), split.pending], [['A'], ['暂不支持北交所代码'], 1]);
});

// -- words made here ------------------------------------------------------------------------------

test('an unfilled order always says why', () => {
  assert.equal(unfilledReason({ reason: 'limit_up', reason_zh: '涨停买不进' }), '涨停买不进');
  assert.equal(unfilledReason({ reason: 'lot_unaffordable' }), '一手超过可用资金');
  assert.equal(unfilledReason({ reason: 'something_new' }), 'something_new');
  assert.equal(unfilledReason({}), '服务没有给出原因');
  assert.equal(unfilledOutcome({ outcome: 'expired' }), '过期作废');
  assert.equal(unfilledOutcome({ outcome: null }), '不可用');
});

test('what is wrong with the bars is named with its days, and nothing is said when nothing is', () => {
  assert.equal(sourceText('demo.synthetic'), '演示数据（程序生成，不是真实行情）');
  const problems = coverageProblems({ ticker: 'SHA:600519', splice_seams: ['2024-01-02'], unverified: ['2023-12-29'], dropped_provisional: ['2026-11-19'] });
  assert.equal(problems.length, 3);
  assert.match(problems[0], /2024-01-02/);
  assert.deepEqual(coverageProblems({ ticker: 'IDX:SPX', last: '2026-11-13', last_session: '2026-11-18', ends_early: true }), ['数据到 2026-11-13，比最近收盘日 2026-11-18 早']);
  assert.deepEqual(coverageProblems({ ticker: 'X', complete: true, provisional_last_bar: true }), [], 'today’s bar left out before the close is no problem');
});

test('a model’s reading is plain text: markdown markers are taken out, nothing is rendered', () => {
  assert.equal(plainReading('## 策略分析\n*规则分析 (未使用 LLM)*\n\n\n**整体评级**: 较差 `x`'), '策略分析\n规则分析 (未使用 LLM)\n\n整体评级: 较差 x');
  assert.equal(plainReading('<img src=x onerror=alert(1)>'), '<img src=x onerror=alert(1)>', 'text stays text (React escapes it)');
  assert.equal(plainReading(null), '');
  assert.equal(plainReading('整体评级: ❌ 较差\n✅ 胜率 ⚠️ 回撤 🇺🇸'), '整体评级: 较差\n胜率 回撤');
});

// -- the code -------------------------------------------------------------------------------------

/** The files of a folder and of the folders in it, by their path from it. */
const filesIn = (dir) => readdirSync(dir, { recursive: true, withFileTypes: true }).filter((entry) => entry.isFile())
  .map((entry) => join(entry.parentPath, entry.name).slice(dir.length + 1)).sort();

// Figures are the service's: no float arithmetic on money or percentages, and no rounding of the page's own but for the eye. A line that
// converts typed input or pixels, or shows fewer places than there are, says why with `exact-ok:` on it or just above it.
test('the backtest pages never round or recompute a figure from the service without saying why', () => {
  const offenders = [];
  assert.ok(filesIn(join(SRC, 'components', 'backtest')).includes(join('shared', 'RunBar.tsx')), 'the folders of the pages are read too');
  for (const dir of [join(SRC, 'components', 'backtest'), join(SRC, 'features', 'backtest'), join(SRC, 'pages', 'research')]) {
    for (const name of filesIn(dir)) {
      const lines = readFileSync(join(dir, name), 'utf8').split('\n');
      lines.forEach((line, index) => {
        if (/^\s*(\/\/|\*)/.test(line)) return;
        const rounding = /\bdigits:\s*\d/.test(line) && !/exact:\s*true/.test(line);
        const risky = rounding || /\bparseFloat\(|\.toFixed\(|\.toPrecision\(|\bNumber\((?!\.)|\bMath\.(round|floor|ceil|trunc)\(|toLocaleString\(|≈|SHOWN_PLACES/.test(line);
        const justified = /exact-ok:/.test(line) || /exact-ok:/.test(lines[index - 1] ?? '');
        if (risky && !justified) offenders.push(`${name}:${index + 1}: ${line.trim()}`);
      });
    }
  }
  assert.deepEqual(offenders, []);
});

test('the backtest pages render text from results as text and colour by token only', () => {
  for (const dir of [join(SRC, 'components', 'backtest'), join(SRC, 'pages', 'research')]) {
    for (const name of filesIn(dir)) {
      const source = readFileSync(join(dir, name), 'utf8');
      assert.ok(!/dangerouslySetInnerHTML|ReactMarkdown|SafeMarkdown/.test(source), name);
      assert.ok(!/text-(red|green|emerald)-\d/.test(source), name);
    }
  }
});
