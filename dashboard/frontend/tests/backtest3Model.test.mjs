// The backtest pages, version 3, without a browser: old addresses, the form and its request, a finished run read back into the form, how
// often a run is asked for, what the pages share, and the words they may use.
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { examples } from '../src/pages/dev/backtest3Examples.ts';
import { makeRun, stillChecking } from '../src/pages/dev/backtest3Run.ts';
import { comparePath, holdingLink, newAddress, parseLink, runPath, watchLink } from '../src/features/backtest/model.ts';
import {
  EMPTY_FORM3, amountText, buildBody3, capitalText, changedChips, changedSettings3, checkParam, currencyFor, defaultMethod3, formFromRequest, formFromRun, methodOf, paramHint3, paramShown, paramText,
  periodText, plainLabel, prefill3, usualText, withFix, withStock,
} from '../src/features/backtest/form3.ts';
import { CHECKS_WAIT, FAILED_WAIT, LATER_WAIT, isOpen, mergeTrust, nextCheck, nextRead, pollDelay, runPhase, stockTitle } from '../src/features/backtest/run3.ts';
import { keptForm, previousOf, useDraft } from '../src/features/backtest/draft.ts';
import { CHECK_ORDER, EMPTY_WORDS, PLACES, STATUS_WORD, verdictWord } from '../src/features/backtest/words3.ts';

const param = (key, more = {}) => ({ key, label: key, type: 'integer', unit: '日', default: 10, min: 2, max: 60, step: 1, choices: null, ...more });
const method = (id, more = {}) => ({
  id, kind: 'preset', builtin: true, name: id, summary: '', params: [], problem: null, sha256: null, updated_at: null, versions: 0, last_run: null, ...more,
});
const LIBRARY = [
  method('ma_trend', { name: '均线趋势' }),
  method('cross', { name: '双均线', params: [param('fast', { label: '快线' }), param('slow', { label: '慢线', default: 30, max: 250 })] }),
  method('stop_target', {
    name: '止损止盈',
    params: [
      param('entry_date', { type: 'date', unit: 'date', default: null, min: null, max: null }), param('stop_pct', { label: '止损', type: 'number', unit: '%', default: 8, min: 1, max: 50 }),
      param('target_pct', { label: '止盈', type: 'number', unit: '%', default: 20, min: 1, max: 200 }), param('trailing', { type: 'boolean', unit: null, default: false, min: null, max: null }),
      param('price', { type: 'choice', unit: null, default: 'close', min: null, max: null, choices: [{ value: 'close', label: '收盘价' }, { value: 'open', label: '开盘价' }] }),
    ],
  }),
  method('custom:s_1', { kind: 'code', builtin: false, name: '放量突破', problem: { message: '第 12 行少了冒号' } }),
  method('custom:s_2', { kind: 'rule', builtin: false, name: '站上均线' }),
];
const form = (more = {}) => ({ ...EMPTY_FORM3, ticker: 'SHA:600519', method: { kind: 'preset', id: 'cross' }, ...more });
const body = (more) => {
  const built = buildBody3(form(more), LIBRARY);
  assert.ok(built.ok, JSON.stringify(built.errors));
  return built.body;
};
const errors = (more) => {
  const built = buildBody3(form(more), LIBRARY);
  assert.ok(!built.ok, 'refused');
  return built.errors;
};

// -- addresses

/** A setting as the service lists it. */
const setting = (key, value, isDefault) => ({ key, label: key, value, text: String(value), default: isDefault, group: key === 'fast' || key === 'slow' ? 'strategy' : 'account' });

test('every old address leads to its new place, and a prefill stays on the page', () => {
  const table = {
    '?run=ab12': '/backtest/runs/ab12',
    'run=ab12&ticker=SHA:600519&preset=cross&fast=20': '/backtest/runs/ab12?ticker=SHA%3A600519&preset=cross&fast=20',
    '?tab=quick&run=ab12': '/backtest/runs/ab12',
    '?tab=sweep': '/backtest/search',
    '?tab=sweep&tickers=SHA:600519&preset=cross&train=70': '/backtest/search?tickers=SHA%3A600519&preset=cross&train=70',
    '?tab=sweep&sweep=s9': '/backtest/search?sweep=s9',
    '?sweep=s9': '/backtest/search?sweep=s9',
    '?tab=quick&methods=1&tickers=SHA:600519,HKG:00700&period=3y': '/backtest/search?tickers=SHA%3A600519%2CHKG%3A00700&period=3y&mode=methods',
    '?tab=history': '/backtest/runs',
    '?tab=data': '/backtest/data',
    '?tab=strategies': '/backtest/write',
  };
  for (const [old, now] of Object.entries(table)) assert.equal(newAddress(old), now, old);
  for (const stays of ['', '?tab=quick', '?ticker=SHA:600519&preset=stop_target&stop_pct=8&from=holding', '?strategy=custom:s_1', '?tab=nothing', '?run=', '?run=../../x']) {
    assert.equal(newAddress(stays), null, stays);
  }
  // Once there, it stays there.
  for (const now of Object.values(table)) assert.equal(newAddress(now.split('?')[1] ?? '')?.startsWith('/backtest/search') ?? true, true, now);
  assert.equal(runPath('ab 1', 'trades'), '/backtest/runs/ab%201?view=trades');
  assert.equal(comparePath(['a', 'b']), '/backtest/compare?ids=a,b');
});

test('the words of the new addresses are never read as parameters of a method', () => {
  assert.deepEqual(parseLink(new URLSearchParams('ticker=SHA:600519&view=trades&mode=methods&ids=a,b&fast=20')).params, { fast: '20' });
});

// -- the request

test('only what was chosen is sent', () => {
  assert.deepEqual(body(), { ticker: 'SHA:600519', preset: 'cross', period: '3y', cost_model: 'size' }, 'and with it how the costs are worked out, always');
  assert.deepEqual(body({
    params: { fast: '20', slow: '' }, period: '10y', capital: '500000', costModel: 'fixed', slippage: '0.1', commissionBuy: '0.025', minCommission: '5', adjust: 'qfq', dividendTax: 'rate', dividendRate: '10',
    reinvest: true, rights: 'skip', cashRate: 'rate', cashYearly: '1.5', warmup: '60', benchmark: 'none',
  }), {
    ticker: 'SHA:600519', preset: 'cross', params: { fast: 20 }, period: '10y', capital: 500000, slippage_pct: 0.001, commission_buy: 0.00025, min_commission: 5, adjust: 'qfq',
    dividend_tax: 0.1, reinvest_dividends: true, rights: 'skip', cash_rate: 0.015, warmup: 60, benchmark: 'none', cost_model: 'fixed',
  });
  assert.deepEqual(body({ method: { kind: 'strategy', id: 'custom:s_2' }, period: 'custom', start: '2023-01-03', end: '2024-01-03' }),
    { ticker: 'SHA:600519', strategy: 'custom:s_2', period: 'custom', start_date: '2023-01-03', end_date: '2024-01-03', cost_model: 'size' });
  assert.deepEqual(body({ adjust: 'none', dividendTax: 'none', cashRate: 'market' }),
    { ticker: 'SHA:600519', preset: 'cross', period: '3y', adjust: 'none', allow_unadjusted: true, dividend_tax: 'none', cash_rate: 'market', cost_model: 'size' });
  assert.deepEqual(body({ method: { kind: 'preset', id: 'stop_target' }, params: { entry_date: '2025-02-03', stop_pct: '7.5', trailing: 'true', price: 'open' } }).params,
    { entry_date: '2025-02-03', stop_pct: 7.5, trailing: true, price: 'open' });
});

test('买卖的代价: a new form asks for the costs that know the order, and what names no model keeps the fixed rate it had', () => {
  assert.deepEqual([body({ costTimes: '0.5' }).cost_times, body({ costTimes: '2' }).cost_times], [0.5, 2]);
  assert.ok(!('slippage_pct' in body({ slippage: '0.1' })), 'typed for the fixed rate, and refused with the other: not sent');
  assert.deepEqual(body({ costModel: 'none', slippage: 'x', costTimes: '2' }), { ticker: 'SHA:600519', preset: 'cross', period: '3y', cost_model: 'none' });
  assert.ok(errors({ costModel: 'fixed', slippage: 'x' }).slippage);
  assert.deepEqual([{ costTimes: '2' }, { costTimes: '3' }, { costModel: 'none' }, { costModel: 'fixed', slippage: '0.1' }].map((more) => changedSettings3(form({ slippage: '9', ...more }))),
    [['买卖的代价 两倍'], ['买卖的代价 3 倍'], ['买卖的代价 不计'], ['买卖的代价 固定比例', '滑点 0.1%']]);
  // A request of before, or of a script.
  const old = formFromRequest({ ticker: 'SHA:600519', preset: 'cross', period: '3y', slippage_pct: 0.001 });
  assert.deepEqual([old.costModel, old.slippage, formFromRequest({ ticker: 'X' }).costModel], ['fixed', '0.1', 'fixed']);
  // A record: its numbers come again from its own bar, and the page does not call that the usual.
  const result = (spec) => ({ facts: { ticker: 'SHA:600519', name: null }, manifest: { spec }, settings: [], price_mode: 'real', file_id: null });
  assert.deepEqual([undefined, {}, { cost_model: 'fixed' }, { cost_model: 'none' }, { cost_model: 'size', cost_times: 0.5, slippage_pct: 0.0005 }].map((spec) => formFromRun(result(spec)))
    .map(({ costModel, costTimes, slippage }) => [costModel, costTimes, slippage]), [['fixed', '1', ''], ['fixed', '1', ''], ['fixed', '1', ''], ['none', '1', ''], ['size', '0.5', '']]);
  // A link of the app says which; an older one, or one with a slippage, cannot have meant the new costs.
  const linked = (text) => { const { form: made } = prefill3(parseLink(`ticker=SHE:000001&preset=cross&${text}`), LIBRARY); return [made.costModel, made.costTimes, made.slippage]; };
  assert.deepEqual(['cost_model=size', 'cost_model=size&cost_times=2', 'cost_model=none', '', 'cost_model=other', 'slippage_pct=0.001', 'cost_model=size&slippage_pct=0.001'].map(linked),
    [['size', '1', ''], ['size', '2', ''], ['none', '1', ''], ['fixed', '1', ''], ['fixed', '1', ''], ['fixed', '1', '0.1'], ['fixed', '1', '0.1']]);
  for (const href of [holdingLink('SHE:000001'), watchLink('SHE:000001')]) assert.equal(prefill3(parseLink(href.split('?')[1]), LIBRARY).form.costModel, 'size');
  assert.deepEqual([withFix(form(), { cost_model: 'none' }).costModel, withFix(form(), { cost_times: 2 }).costTimes, withFix(form(), { cost_model: 'x' })], ['none', '2', null]);
});

test('a method that is missing or broken is an error and never another method', () => {
  assert.match(errors({ method: { kind: 'strategy', id: 'custom:gone' } }).method, /没有了/);
  assert.match(errors({ method: { kind: 'strategy', id: 'custom:s_1' } }).method, /第 12 行少了冒号/);
  assert.ok(errors({ method: null }).method);
  assert.ok(errors({ ticker: ' ' }).ticker);
});

test('what cannot be sent is said field by field', () => {
  assert.deepEqual(Object.keys(errors({ params: { fast: '1', slow: '30.5' }, capital: '0', dividendTax: 'rate', dividendRate: '80', cashRate: 'rate' })).sort(),
    ['capital', 'cashYearly', 'dividendRate', 'param:fast', 'param:slow']);
  assert.ok(errors({ period: 'custom' }).start);
  assert.ok(errors({ period: 'custom', start: '2024-02-30' }).start, 'a day that does not exist');
  assert.ok(errors({ period: 'custom', start: '2024-03-01', end: '2024-02-01' }).end);
  assert.ok(checkParam(LIBRARY[2].params[4], 'high'));
  assert.equal(checkParam(LIBRARY[2].params[4], 'open'), null);
  assert.equal(checkParam(LIBRARY[1].params[0], ''), null, 'empty: the default');
});

test('chips say the value that will be used', () => {
  const [entry, stop, , trailing, price] = LIBRARY[2].params;
  assert.equal(paramShown(stop, {}), '8%');
  assert.equal(paramShown(stop, { stop_pct: '7.5' }), '7.5%');
  assert.equal(paramShown(trailing, {}), '关');
  assert.equal(paramShown(price, { price: 'open' }), '开盘价');
  assert.equal(paramShown(entry, {}), '不限');
  assert.equal(paramText(LIBRARY[1].params[0], { fast: '  ' }), '10');
  assert.equal(paramHint3(LIBRARY[1].params[0]), '默认 10 日 · 可填 2–60 日');
  assert.equal(periodText(form({ period: 'custom', start: '2023-01-03' })), '2023-01-03 起');
  assert.deepEqual(['亏损多少止损（0 表示不用）', 'Stop at a loss of (0: none)', '快线'].map(plainLabel), ['亏损多少止损', 'Stop at a loss of', '快线']);

  assert.deepEqual(changedSettings3(form()), []);
  assert.deepEqual(changedSettings3(form({ costModel: 'fixed', slippage: '0.1', reinvest: true })), ['买卖的代价 固定比例', '滑点 0.1%', '分红再买入']);
});

test('the capital is the service’s to choose until one is typed: the chip says 自动 with its number, and the request leaves it out', () => {
  const said = (value, isDefault) => [{ key: 'capital', label: '本金', value, text: '¥500,000，买得起一手的整数本金', default: isDefault, group: 'account' }];
  assert.equal(capitalText(form(), 'CNY', said(500000, true)), '自动 ¥500,000');
  assert.equal(capitalText(form(), 'CNY'), '自动', 'before the service has said, no number is made up');
  assert.equal(capitalText(form(), 'CNY', said(300000, false)), '自动', 'one that was typed for the run on screen is not what it would take');
  assert.equal(capitalText(form({ capital: '123456.78' }), 'HKD', said(500000, true)), 'HK$123,456.78', 'a typed one is never rounded');
  assert.equal(amountText(form(), 'CNY', said(500000, true)), '¥500,000', 'a phone has no room for the word');
  assert.equal(amountText(form(), 'CNY'), '自动');
  assert.ok(!('capital' in body()));
  assert.equal(body({ capital: '500000' }).capital, 500000);
});

test('the currency follows the code, a short one too, and an amount typed in another one is not taken along', () => {
  const codes = ['600519', 'SHA:600519', '700', '00700', '0700.HK', 'HKG:00700', 'AAPL', 'US:AAPL', 'NASDAQ:AAPL', 'BRK.B'];
  assert.deepEqual(codes.map(currencyFor), ['CNY', 'CNY', 'HKD', 'HKD', 'HKD', 'HKD', 'USD', 'USD', 'USD', 'USD']);
  assert.deepEqual(withStock(form({ capital: '500000' }), 'SHE:000001', '平安银行'), { ticker: 'SHE:000001', name: '平安银行' });
  assert.deepEqual(withStock(form({ capital: '500000' }), 'US:AAPL', '苹果'), { ticker: 'US:AAPL', name: '苹果', capital: '' });
  assert.deepEqual(withStock(EMPTY_FORM3, 'US:AAPL', null), { ticker: 'US:AAPL', name: null });
});

test('a run that failed fills the bar with what it was asked with, and its remedy runs that stock', () => {
  for (const more of [{}, { capital: '100000', params: { fast: '20' }, period: 'custom', start: '2023-01-03', end: '2024-01-03' },
    { commissionBuy: '0.025', minCommission: '5', costModel: 'fixed', slippage: '0.1', lotSize: '200', warmup: '60', adjust: 'qfq', dividendTax: 'rate', dividendRate: '10', reinvest: true, rights: 'skip', cashRate: 'rate', cashYearly: '1.5', benchmark: 'none' },
    { dividendTax: 'none', cashRate: 'market', benchmark: 'custom', benchmarkCode: 'IDX:HSI', adjust: 'none', costTimes: '2' }, { costModel: 'none' }]) {
    const asked = body(more);
    assert.deepEqual(body({ ...formFromRequest(asked) }), asked, 'there and back');
  }
  const failed = formFromRequest({ ticker: 'SHA:600519', preset: 'cross', period: '3y', capital: 100000 });
  assert.deepEqual(buildBody3(withFix(failed, { capital: 500000 }), LIBRARY).body, { ticker: 'SHA:600519', preset: 'cross', period: '3y', capital: 500000, cost_model: 'fixed' });
  assert.deepEqual(formFromRequest({ ticker: 'SHA:600519', code: 'x', file_id: 'custom:s_2' }, 'r1').method, { kind: 'strategy', id: 'draft:r1' }, 'the text that was sent, which the file may not say any more');
  assert.equal(formFromRequest({ ticker: 'SHA:600519' }, 'r1').method, null, 'nothing was sent: no method is run in its place');
});

test('a link fills the form, says so, and blocks a method that is not there', () => {
  const link = (text) => parseLink(new URLSearchParams(text));
  const holding = prefill3(link('ticker=SHE:000001&preset=stop_target&entry=2025-02-03&from=holding&capital=20000'), LIBRARY);
  assert.deepEqual([holding.form.ticker, holding.form.method.id, holding.form.params, holding.form.capital, holding.blocked], ['SHE:000001', 'stop_target', { entry_date: '2025-02-03' }, '20000', null]);
  assert.equal(holding.notes.length, 1);
  const plan = prefill3(link('ticker=SHE:000001&preset=stop_target&entry_price=10&stop_price=9.2&target_price=12&from=plan&plan=4'), LIBRARY);
  assert.deepEqual([plan.form.params.stop_pct, plan.form.params.target_pct], ['8', '20']);
  assert.match(plan.conversions.stop_pct, /9\.2/);
  const gone = prefill3(link('ticker=SHE:000001&strategy=custom:gone'), LIBRARY, form());
  assert.equal(gone.form.method, null, 'the method of before is not run in its place');
  assert.match(gone.blocked, /custom:gone/);
  assert.match(prefill3(link('strategy=custom:s_1'), LIBRARY).blocked, /少了冒号/);
  assert.equal(prefill3(link('ticker=HKG:00700'), LIBRARY, form({ name: '贵州茅台' })).form.name, null, 'another stock does not keep the name');
  assert.deepEqual(defaultMethod3(LIBRARY), { kind: 'preset', id: 'ma_trend' });
  assert.equal(methodOf(LIBRARY, { kind: 'preset', id: 'x' }), null);
});

test('a finished run gives back the form it was made with, defaults left to the service', () => {
  const run = makeRun({ years: 3, seed: 53 });
  const read = formFromRun(run);
  assert.deepEqual([read.ticker, read.name, read.period], ['SHA:600519', '贵州茅台', '3y']);
  assert.equal(read.capital, '500000');
  // Asking again asks for the same.
  const result = (spec, settings, price_mode = 'real') => ({ facts: { ticker: 'SHA:600519', name: null }, manifest: { spec }, settings, price_mode, file_id: null });
  const spec = {
    strategy: { kind: 'preset', id: 'cross', params: { fast: 20, slow: 30 } }, period: { preset: '5y' }, capital: 300000, slippage_pct: 0.001, dividend_tax: 0.1, reinvest_dividends: true, rights: 'skip',
    cash_rate: 'market', benchmark: 'auto',
  };
  const again = formFromRun(result(spec, [setting('capital', 300000, false), setting('slippage_pct', 0.001, false), setting('slow', 30, true), setting('fast', 20, false), setting('adjust', 'real', true)]));
  assert.deepEqual(buildBody3(again, LIBRARY), {
    ok: true,
    body: { ticker: 'SHA:600519', preset: 'cross', params: { fast: 20 }, period: '5y', capital: 300000, slippage_pct: 0.001, dividend_tax: 0.1, reinvest_dividends: true, rights: 'skip', cash_rate: 'market', cost_model: 'fixed' },
  });
  assert.equal(formFromRun(result(spec, [setting('capital', 300000, true)])).capital, '', 'a default stays the service\'s to choose');
  assert.equal(formFromRun(result({ ...spec, period: { preset: 'custom', start: '2023-01-03', end: '2024-01-03' } }, [])).start, '2023-01-03');
  assert.equal(formFromRun(result(undefined, [])).ticker, 'SHA:600519', 'a record without a specification');
});

test('an empty field shows what the service takes there, and nothing it has not said', () => {
  const { settings } = makeRun({ years: 3, seed: 53 });
  assert.deepEqual(['commission_buy', 'slippage_pct', 'warmup', 'adjust'].map((key) => usualText(settings, key)), ['0.025', '0.05', '35', '真实价格']);
  assert.equal(usualText(settings, 'capital'), null, 'what a person chose is no default');
  assert.equal(usualText(settings, 'lot_size'), null);
  assert.equal(usualText([], 'commission_buy'), null);
});

test('the chips that differ from the run on screen are known one by one', () => {
  const shown = form({ params: { fast: '10' } });
  assert.deepEqual([...changedChips(form(), shown, LIBRARY)], [], 'a default typed out is no change');
  assert.deepEqual([...changedChips(form({ capital: '100000' }), shown, LIBRARY)], ['capital'], 'a typed capital stays, 自动 may become another number');
  assert.deepEqual([...changedChips(form({ params: { fast: '20' }, period: '5y', capital: '500000', reinvest: true }), shown, LIBRARY)].sort(), ['capital', 'param:fast', 'period', 'settings']);
  assert.deepEqual([...changedChips(form({ method: { kind: 'preset', id: 'ma_trend' }, ticker: 'HKG:00700' }), shown, LIBRARY)].sort(), ['method', 'ticker']);
});

test('a link that says in other words what was run marks nothing as changed', () => {
  const ran = form({ ticker: 'SHA:600036', name: '招商银行' });
  const took = [setting('capital', 100000, true), setting('slippage_pct', 0.0005, true)];
  assert.deepEqual([...changedChips(form({ ticker: '600036', capital: '100000' }), ran, LIBRARY, took)], [], 'a bare code, and the capital the run takes by itself');
  assert.deepEqual([...changedChips(form({ ticker: '600036', capital: '200000' }), ran, LIBRARY, took)], ['capital']);
  assert.deepEqual([...changedChips(form({ ticker: '600519' }), ran, LIBRARY, took)], ['ticker'], 'another code is another stock');
  assert.deepEqual([...changedChips(form({ ticker: 'SHA:600036', costModel: 'fixed', slippage: '0.1' }), ran, LIBRARY, took)], ['settings']);
  assert.deepEqual([...changedChips(form({ ticker: 'SHA:600036', capital: '100000' }), ran, LIBRARY, [setting('capital', 100000, false)])], ['capital'], 'only what the run chose by itself');
});

test('a remedy of the service changes the form, or is not offered', () => {
  const [note] = examples['POST /runs/preflight'].notes;
  assert.equal(withFix(form(), note.fix.set).capital, '500000');
  assert.deepEqual(withFix(form({ params: { slow: '40' } }), { params: { fast: 5 }, slippage_pct: 0.001, adjust: 'qfq', start_date: '2023-01-03' }),
    form({ params: { slow: '40', fast: '5' }, costModel: 'fixed', slippage: '0.1', adjust: 'qfq', period: 'custom', start: '2023-01-03' }));
  assert.equal(withFix(form(), { fill: 'next_open' }), null);
});

// -- following a run

test('a run is asked for quickly at first, then every second, and no longer than needed', () => {
  assert.deepEqual([1, 2, 3, 4, 5, 50].map(pollDelay), [150, 250, 400, 700, LATER_WAIT, LATER_WAIT]);
  assert.equal(nextRead(undefined, 0, null), 150);
  assert.equal(nextRead('running', 3, null), 400);
  for (const ended of ['completed', 'failed', 'cancelled']) assert.equal(nextRead(ended, 3, null), false, ended);
  assert.equal(nextRead(undefined, 0, { status: 404 }), false, 'a run the service does not have is asked for once');
  assert.equal(nextRead('running', 9, { status: 503 }), FAILED_WAIT);
  assert.equal(nextRead(undefined, 0, { status: undefined }), FAILED_WAIT, 'no answer at all');
  assert.equal(nextCheck(undefined, false, null), CHECKS_WAIT);
  assert.equal(nextCheck({ state: 'running', done: 1, total: 12 }, true, null), CHECKS_WAIT);
  assert.equal(nextCheck({ state: 'done', done: 12, total: 12 }, true, null), false);
  assert.equal(nextCheck(null, true, null), false, 'nothing left to check');
  assert.equal(nextCheck(undefined, true, { status: 404 }), false);
});

test('the phases of a run', () => {
  const phase = (status, error = null, complete = false) => runPhase('a', status && { status }, error, complete);
  assert.equal(runPhase(null, undefined, null, false), 'none');
  assert.deepEqual([phase(), phase('queued'), phase('running'), phase('failed'), phase('cancelled')], ['loading', 'waiting', 'running', 'failed', 'cancelled']);
  assert.deepEqual([phase('completed'), phase('completed', null, true), phase('completed', { status: 500 })], ['loading', 'completed', 'unreachable']);
  assert.deepEqual([phase(undefined, { status: 404 }), phase(undefined, { status: 503 })], ['gone', 'unreachable']);
});

test('the later checks change the checks and what they fill in, nothing else', () => {
  const run = makeRun({ years: 3, seed: 53 });
  const early = stillChecking(run, 3, 12);
  const merged = mergeTrust(early, { checks: { state: 'done', done: 12, total: 12 }, trust: run.trust, costs: run.costs, robust: run.robust });
  assert.deepEqual(merged, run);
  assert.equal(mergeTrust(early, undefined), early);
  assert.deepEqual([isOpen({ state: 'waiting' }), isOpen({ state: 'stopped' }), isOpen(null), isOpen(undefined)], [true, false, false, false]);
  assert.equal(stockTitle({ ticker: 'SHA:600519', name: '贵州茅台' }), '贵州茅台 600519');
  assert.equal(stockTitle({ ticker: 'NASDAQ:AAPL', name: null }), 'AAPL');
});

// -- shared between the pages

test('the draft keeps the form, and 上一次 is the last run of the same stock', () => {
  const draft = useDraft;
  const mark = (id, ticker = 'SHA:600519') => ({ id, ticker, title: id, total_return: 0.1 });
  const before = (id, ticker = 'SHA:600519') => previousOf(draft.getState().recent, id, ticker)?.id ?? null;
  draft.getState().change({ ticker: 'SHA:600519' });
  assert.equal(draft.getState().form.ticker, 'SHA:600519');
  draft.getState().shown(mark('a'));
  assert.deepEqual([draft.getState().last.id, before('a')], ['a', null]);
  draft.getState().shown({ ...mark('a'), title: 'renamed' });
  assert.equal(before('a'), null, 'the same run again is no comparison');
  draft.getState().shown(mark('b'));
  assert.deepEqual([draft.getState().last.id, before('b')], ['b', 'a']);
  draft.getState().setOverlay(true);
  draft.getState().shown(mark('a'));
  assert.deepEqual([draft.getState().last.id, before('a'), draft.getState().overlay], ['a', 'b', true], 'going back turns them round');
  // Another stock in between is no comparison: its line is not laid over this one, and the way back finds the old partner.
  draft.getState().shown(mark('t', 'HKG:00700'));
  assert.deepEqual([before('t', 'HKG:00700'), draft.getState().overlay], [null, false]);
  assert.equal(before('new'), 'a');
  draft.getState().shown(mark('u', 'US:AAPL'));
  assert.equal(before('v', 'NASDAQ:AAPL'), 'u', 'one stock goes by two codes');
  draft.getState().began('c');
  assert.equal(draft.getState().formOf, 'c');
});

test('the form of the last visit is read with care', () => {
  const store = (text) => ({ getItem: () => text, setItem() {} });
  const kept = keptForm(store(JSON.stringify({
    ticker: 'SHA:600519', name: '贵州茅台', method: { kind: 'preset', id: 'cross' }, params: { fast: '20', slow: 5 }, period: '10y', start: '', end: '', capital: '500000', slippage: '9',
  })));
  assert.deepEqual([kept.ticker, kept.method, kept.params, kept.period, kept.capital], ['SHA:600519', { kind: 'preset', id: 'cross' }, { fast: '20' }, '10y', '500000']);
  assert.equal(kept.slippage, '', 'costs start from the defaults each time');
  for (const text of [null, '', 'x', '[]', '{"method":{"kind":"x"},"period":"99y","params":7}']) {
    const { method: none, period, params } = keptForm(store(text));
    assert.deepEqual([none, period, params], [null, '3y', {}], String(text));
  }
  assert.equal(keptForm({ getItem() { throw new Error('blocked'); }, setItem() {} }).ticker, '');
});

// -- words

test('no word promises more than was looked at', () => {
  const FORBIDDEN = /(?<!不)有效|(?<!不)可靠|可信|验证通过|没有未来函数|稳赚|最优/;
  const read = (name) => readFileSync(new URL(`../src/${name}`, import.meta.url), 'utf8');
  const files = ['features/backtest/words3.ts', 'features/backtest/form3.ts', 'pages/dev/backtest3Examples.ts', 'pages/dev/backtest3Run.ts',
    ...['TrustPanel', 'CoreTable', 'PageStates', 'RunState', 'RunBar', 'chips', 'ProblemNote', 'LinkedChart'].map((name) => `components/backtest/shared/${name}.tsx`)];
  for (const name of files) assert.doesNotMatch(read(name).replace(/^\s*(\/\/|\*).*$/gm, ''), FORBIDDEN, name);
  assert.equal(STATUS_WORD.ok, '没有发现问题');
  assert.equal(verdictWord(null), '没有检查过');
  assert.equal(PLACES.length, 5);
  assert.ok(Object.values(EMPTY_WORDS).every((text) => /。$/.test(text)));
  const run = makeRun({ years: 1, seed: 7 });
  assert.deepEqual(run.trust.checks.map(({ id }) => id), CHECK_ORDER);
});
