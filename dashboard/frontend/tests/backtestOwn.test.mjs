// What a run says about itself on the pages: the text it was made with runs again and no other method in its place, its numbers have names,
// a rule and a series of prices are told in words, and an English page calls an American stock by its code.
import test from 'node:test';
import assert from 'node:assert/strict';
import { register } from 'node:module';
import { makeRun } from '../src/pages/dev/backtest3Run.ts';
import { aroundNumber, buildBody3, formFromRun } from '../src/features/backtest/form3.ts';
import { bodyWith, draftId, isDraft, textOfRequest, textOfRun, withOwn } from '../src/features/backtest/own3.ts';
import { comparedLabels, comparedName, comparedValues, providerText, titleNumbers } from '../src/features/backtest/result3.ts';
import { numbersText, plainTitle } from '../src/features/backtest/records.ts';
import { englishNames, nameFor } from '../src/features/backtest/names3.ts';
import { drawnApart, inOrder, lastSeen, marksOf } from '../src/components/backtest/shared/chartData.ts';

register('./renderHooks.mjs', import.meta.url);
const { chartWords } = await import('../src/components/backtest/shared/chartWords.ts');
const { wonOrLost } = await import('../src/components/backtest/result/Robust.tsx');

const run = makeRun({ years: 3, seed: 53 });
const PRESET = { id: 'ma_trend', kind: 'preset', builtin: true, name: '均线趋势', summary: '', params: [], problem: null, sha256: null, updated_at: null, versions: 0, last_run: null };
const setting = (label, value, text, group = 'strategy', key = label) => ({ key, group, label, value, text, default: false });

/** A run of a rule that was only tried: it has a name and a text, and no strategy is stored. */
const RULE = { version: 1, name: '试一试', entries: [], exits: [] };
const tried = { ...run, run_id: 'r9', source: { kind: 'rule', rule: RULE }, source_sha256: 'abc', file_id: null, facts: { ...run.facts, strategy: { ...run.facts.strategy, name: '试一试' } },
  manifest: { ...run.manifest, spec: { ...run.manifest.spec, strategy: { kind: 'rule', id: null, name: '试一试' } } } };

test('运行 above a run whose strategy is not stored runs its own text, never the first method of the list', () => {
  const form = formFromRun(tried);
  assert.equal(form.method.id, draftId(tried));
  assert.ok(isDraft(form.method.id));
  const own = textOfRun(tried);
  assert.equal(own.name, '试一试');
  const library = withOwn([PRESET], own);
  assert.deepEqual(library.map(({ name }) => name), ['试一试', '均线趋势']);
  const { body } = buildBody3(form, library);
  const sent = bodyWith(body, [PRESET], own);
  assert.equal(sent.strategy, undefined);
  assert.equal(sent.preset, undefined, 'no other method');
  assert.deepEqual(sent.rule, RULE);
  assert.equal(sent.save, false, 'a try, as it was');
  // Its sister cases: a stored method is left alone, a list that is still being read stays empty.
  assert.deepEqual(bodyWith({ ticker: 'SHA:600519', preset: 'ma_trend' }, [PRESET], own), { ticker: 'SHA:600519', preset: 'ma_trend' });
  assert.deepEqual(withOwn([], own), []);
  const code = textOfRequest({ ticker: 'SHA:600519', code: 'x = 1', file_id: 'custom:s_2' }, 'r1');
  assert.deepEqual([code.id, code.file_id, code.source], ['draft:r1', 'custom:s_2', { kind: 'code', code: 'x = 1' }]);
  assert.equal(textOfRequest({ ticker: 'SHA:600519', preset: 'ma_trend' }, 'r1'), null);
});

test('the numbers of a title say what they are as soon as there are more than two of a kind', () => {
  assert.equal(titleNumbers([setting('均线天数', 20, '20 日'), setting('本金', 100000, '¥100,000', 'account')]), '20');
  assert.equal(titleNumbers([setting('快线', 10, '10 日'), setting('慢线', 30, '30 日')]), '10/30');
  assert.equal(titleNumbers([setting('天数', 20, '20'), setting('放量倍数', 1.2, '1.2'), setting('亏损多少止损（0 表示不用）', 0.08, '8%')]), '天数 20，放量倍数 1.2，亏损 8% 止损');
  assert.equal(titleNumbers([setting('亏损多少止损', 0.08, '8%'), setting('天数', 20, '20')]), '亏损 8% 止损，天数 20', 'two of different kinds');
  assert.equal(titleNumbers([setting('均线天数', 15, '15 日', 'strategy', '/entries/0/days'), setting('均线天数', 60, '60 日', 'strategy', '/entries/1/days')]), '', 'a rule goes by its name');
  const usual = (label, value, text, chosen = false) => ({ ...setting(label, value, text), default: !chosen });
  const rsi = (low) => [usual('RSI 低于多少时买入', low, `${low} 点`, low !== 30), usual('RSI 高于多少时卖出', 70, '70 点'), usual('最长持有', 20, '20 日'), usual('亏损多少止损（0 表示不用）', 8, '8%')];
  assert.equal(titleNumbers(rsi(30)), '', 'four numbers nobody touched: the name says it');
  assert.equal(titleNumbers(rsi(25)), 'RSI 低于 25 时买入', 'the one that was changed, in its place');
  assert.deepEqual(aroundNumber('创几日新高买入', '20'), ['创', '20 日', '新高买入'], 'a chip has the number without its unit');
  assert.deepEqual(aroundNumber('RSI 低于多少时买入', '30'), ['RSI 低于', '30', '时买入']);
  assert.deepEqual(aroundNumber('亏损多少止损（0 表示不用）', ''), ['亏损多少止损', '', ''], 'nothing typed: the question stays');
  assert.deepEqual(aroundNumber('Buy when the RSI is below', '30'), ['Buy when the RSI is below', '30', '']);
  assert.equal(plainTitle('平安银行 · 止损止盈（持仓） 8/20/10'), '平安银行 · 止损止盈（持仓）');
  assert.equal(plainTitle('贵州茅台 · 双均线 10/30'), '贵州茅台 · 双均线 10/30');
  assert.equal(plainTitle('贵州茅台 · 均线趋势 60'), '贵州茅台 · 均线趋势 60');
});

test('the numbers of a rule are folded: which side, then its days', () => {
  assert.equal(numbersText({ params_text: '买入条件 1 · 均线天数 15 日 · 买入条件 1 · 均线天数 60 日 · 卖出条件 1 · 均线天数 10 日 · 亏损多少止损（0 表示不用） 8%' }), '买入 15/60 日 · 卖出 10 日 · 亏损 8% 止损');
  assert.equal(numbersText({ params_text: 'Buy condition 1 · Days of the average 15 d · Buy condition 2 · Times the usual volume 1.5' }), 'Buy 15 d/1.5', 'of different units each keeps its own');
  assert.equal(numbersText({ params_text: '快线 10 日 · 慢线 30 日' }), '快线 10 日 · 慢线 30 日');
});

test('a series of two sources names both, and no address of a server', () => {
  assert.equal(providerText('import+tencent.newfqkline'), '自己导入的 CSV、腾讯财经');
  assert.equal(providerText('tencent.newfqkline'), '腾讯财经');
  assert.equal(providerText('tencent.a+tencent.b'), '腾讯财经');
  assert.equal(providerText(null), '不可用');
});

test('a loss is no gain with a minus', () => {
  assert.deepEqual([0.123, -0.0634, 0, null].map(wonOrLost), ['赚 12.30%', '亏 6.34%', '不赚不亏', '—']);
});

test('what the run is compared with has one name and one figure everywhere', () => {
  const stock = { ...run.core.same_exposure, label: '价格（含分红）', total_return: 0.4 };
  const short = { ...run, core: { ...run.core, hold: { ...run.core.hold, usable: false, note: '没买够' }, stock } };
  assert.equal(comparedName(short.core), '价格（含分红）');
  assert.equal(comparedLabels(short.core).fall, '价格的回撤');
  // To the cent, as the ledger writes the value of holding: the last day gives the return of the table.
  const series = { ...run.series, dates: ['2026-01-05', '2026-01-06', '2026-01-07'], window: 1, capital: 100000, close: [3, 7, 11], factor: [1, 1, 1] };
  assert.deepEqual(comparedValues({ ...short, series }), [100000, 233333.33, 366666.67]);
});

test('the chart draws an order that was filled later or in part with its fill alone', () => {
  const [day] = run.series.dates.slice(40, 41);
  const missed = (outcome) => marksOf(run.series, run.series.factor.map(() => 1), [], [], [{ date: day, direction: 'buy', outcome }]).length;
  assert.deepEqual(['expired', 'open_at_end', 'partial', 'filled_late'].map(missed), [1, 1, 0, 0]);
  const marks = [{ kind: 'missed', trade: null }, { kind: 'buy', trade: 1 }, { kind: 'buy', trade: 2 }];
  assert.deepEqual(inOrder(marks, null), marks, 'nothing chosen: no order that was not filled covers a trade');
  assert.deepEqual(inOrder(marks, 1).map(({ trade }) => trade), [null, 2, 1]);
});

test('a price axis has no mark at zero or below, and the figures over a chart say when it is drawn at other prices', () => {
  const words = chartWords(() => ['2026-01-05'], 'USD');
  assert.deepEqual([words.priceMark(-40), words.priceMark(0), words.priceMark(40)], ['', '', '40']);
  assert.equal(words.netMark(-20), '', 'a net value cannot be below nothing');
  const factor = [1, 1, 1.05];
  assert.deepEqual([0, 1, 2].map((at) => drawnApart(factor, at)), [true, true, false]);
  // Without a pointer the line over the chart is of the last day in the picture, not of the last one of the run.
  assert.equal(lastSeen({ from: 100, to: 160 }), 160);
  assert.equal(lastSeen({ from: 100, to: 159.6 }), 159);
});

test('an English page calls an American stock by its code, and leaves what the person wrote', () => {
  const answer = { runs: [{ ticker: 'US:AAPL', name: '苹果', title: '苹果 · MA trend 20', method: '苹果策略', notes: '苹果真好', source: { code: '# 苹果' }, warnings: ['苹果 has gaps'] }, { ticker: 'SHA:600519', name: '贵州茅台', title: '贵州茅台 · MA trend' }] };
  const [apple, maotai] = englishNames(answer).runs;
  assert.deepEqual([apple.name, apple.title, apple.warnings], [null, 'AAPL · MA trend 20', ['AAPL has gaps']]);
  assert.deepEqual([apple.method, apple.notes, apple.source.code], ['苹果策略', '苹果真好', '# 苹果']);
  assert.deepEqual(maotai, answer.runs[1], 'a mainland name is the name');
  // The table of differences: the cell of the stock alone, no word of the person's own.
  const compared = { runs: [{ ticker: 'US:GE', name: 'GE航天航空' }, { ticker: 'US:AAPL', name: '苹果' }], differences: [{ key: 'ticker', label: 'Stock', values: ['GE航天航空', '苹果'] }, { key: 'method', label: 'Method', values: ['苹果均线', null] }] };
  assert.deepEqual(englishNames(compared).differences.map(({ values }) => values), [['GE', 'AAPL'], ['苹果均线', null]]);
  const plain = { runs: [{ ticker: 'US:SPY', name: 'SPDR S&P 500' }] };
  assert.equal(englishNames(plain), plain);
  assert.deepEqual([nameFor('US:GE', 'GE航天航空', true), nameFor('US:GE', 'GE航天航空', false), nameFor('HKG:00700', '腾讯控股', true)], [null, 'GE航天航空', '腾讯控股']);
});

test('a company that was handed out has one share of the price, that of the returns and of the check', async () => {
  const { partOfPrice } = await import('../src/features/backtest/bars3.ts');
  // GE HealthCare, 2023-01-04: 18.0433 of a close of 84.98 would be 21.23 %, but both together were worth less than that close.
  assert.equal(partOfPrice({ kind: 'spin_off', cash_per_share: 18.0433, price_factor: 0.791294 }, 84.98).toFixed(4), '0.2087');
  assert.equal(partOfPrice({ kind: 'dividend', cash_per_share: 2, price_factor: 0.95854 }, 48.24).toFixed(4), '0.0415');
  assert.equal(partOfPrice({ kind: 'split', cash_per_share: 0, price_factor: 0.5 }, 100), null);
});

test('a change of a saved strategy that was not saved is run again as it was, not as the file says', () => {
  const spec = { ...tried.manifest.spec, strategy: { kind: 'strategy', id: 'custom:s_1', name: '突破', draft: true } };
  const changed = { ...tried, file_id: 'custom:s_1', source_sha256: 'new', manifest: { ...tried.manifest, spec } };
  const file = { ...PRESET, id: 'custom:s_1', kind: 'rule', builtin: false, name: '突破', sha256: 'old' };
  const form = formFromRun(changed);
  assert.ok(isDraft(form.method.id), 'the bar is about the text on screen');
  const own = textOfRun(changed);
  const sent = bodyWith(buildBody3(form, withOwn([file], own)).body, [file], own);
  assert.deepEqual([sent.strategy, sent.rule, sent.file_id, sent.save], [undefined, RULE, 'custom:s_1', false]);
  // The saved text of the file is the file.
  const saved = { ...changed, manifest: { ...changed.manifest, spec: { ...spec, strategy: { ...spec.strategy, draft: undefined } } } };
  assert.equal(formFromRun(saved).method.id, 'custom:s_1');
  assert.equal(draftId(saved), null);
});
