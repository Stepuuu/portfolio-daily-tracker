// Run from the repository root: node --experimental-strip-types --test "dashboard/frontend/tests/*.test.mjs"
// 记录 and 对比: a filter and its address are the same thing; of thousands of rows exactly those in view are drawn; lines of different
// length are held against each other on the days they share and on no others; nothing is called better that cannot be compared; and two
// strategies line by line give back both texts.
import test from 'node:test';
import assert from 'node:assert/strict';
import { register } from 'node:module';
import { readFileSync, readdirSync } from 'node:fs';
import { createElement as h } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { MemoryRouter } from 'react-router-dom';
import * as records from '../src/features/backtest/records.ts';
import { examples } from '../src/pages/dev/backtest3Examples.ts';
import words from '../src/i18n/en/backtestRecords.ts';

register('./renderHooks.mjs', import.meta.url);
const part = (name) => import(`../src/components/backtest/records/${name}.tsx`);
const { FigureTable } = await part('FigureTable');
const { DifferenceTable } = await part('DifferenceTable');
const { columnsFor } = await part('RunsTable');
const { Verdict } = await part('figures');
const { SpaceFixed } = await import('../src/components/backtest/shared/space.tsx');

const { NO_FILTER, PAGE, alikeLines, betterRun, betterWord, changedParts, commonDays, diffLines, doubts, filterOf, filterParams, foldedDiff, isFiltered, marksOf, namesOf, numbersBeside, numbersOf, numbersText, othersFor,
  overlayLines, pagesOf, periodsDiffer, queryOf, sharedSettings, shortNames, spanOf, splitDifferences, textsOf, thinned, topOf, whenOf, windowOf } = records;
const plain = (html) => html.replace(/<(style|svg)[\s\S]*?<\/\1>/g, '').replace(/<[^>]+>/g, ' ').replace(/\s+/g, ' ').trim();
const draw = (element, space = 'wide') => renderToStaticMarkup(h(MemoryRouter, null, h(SpaceFixed, { value: space }, element)));
/** Repeatable: the same numbers in every run of the tests. */
const dice = (seed) => () => { seed = (seed * 1103515245 + 12345) % 2147483648; return seed / 2147483648; };

// -- the filter ------------------------------------------------------------------------------------

test('a filter and its address are the same thing', () => {
  const filters = [NO_FILTER, { ...NO_FILTER, q: '茅台 20&60' }, { ...NO_FILTER, ticker: 'SHA:600519', starred: true }, { ...NO_FILTER, strategy: 'custom:a b', legacy: true, sort: '-excess' }];
  for (const filter of filters) assert.deepEqual(filterOf(new URLSearchParams(filterParams(filter).toString())), filter);
  assert.equal(filterParams(NO_FILTER).toString(), '', 'nothing chosen, nothing in the address');
  assert.deepEqual(filterOf(new URLSearchParams('sort=nonsense&starred=yes&era=new&q=%20%20')), NO_FILTER, 'an address nobody made asks for everything');
  assert.equal(isFiltered({ ...NO_FILTER, sort: '-return' }), false, 'an order leaves nothing out');
  assert.equal(isFiltered({ ...NO_FILTER, legacy: true }), true);
});

test('only what is chosen is asked for, a page at a time', () => {
  assert.deepEqual(queryOf(NO_FILTER, 0), { sort: '-created', limit: PAGE, offset: 0 });
  assert.deepEqual(queryOf({ ...NO_FILTER, starred: true, legacy: true, q: 'x' }, 3), { q: 'x', starred: 1, era: 'legacy', sort: '-created', limit: PAGE, offset: 3 * PAGE });
});

// -- the rows in view ------------------------------------------------------------------------------

test('the rows drawn cover the view, and the space above and below is that of all others', () => {
  const next = dice(7);
  for (let round = 0; round < 400; round += 1) {
    const count = Math.floor(next() * 300);
    const height = 36;
    const extras = Array.from({ length: count }, (_, index) => index).filter(() => next() < 0.05).map((index) => ({ index, more: next() < 0.5 ? 36 : -36 }));
    const heights = Array.from({ length: count }, (_, index) => height + (extras.find((extra) => extra.index === index)?.more ?? 0));
    const whole = heights.reduce((a, b) => a + b, 0);
    const top = next() * (whole + 400) - 200;
    const room = 100 + next() * 900;
    const { first, last, before, after } = windowOf(top, room, count, height, extras);
    assert.equal(before, heights.slice(0, first).reduce((a, b) => a + b, 0));
    assert.equal(after, heights.slice(last).reduce((a, b) => a + b, 0));
    assert.equal(topOf(count, height, extras), whole);
    let at = 0;
    heights.forEach((size, index) => {
      if (size && at + size > top && at < top + room) assert.ok(index >= first && index < last, `row ${index} is in view and not drawn (${first} to ${last})`);
      at += size;
    });
    assert.ok(last - first <= room / 1 / 36 * 2 + 40, 'a list of any length draws a screen of rows');
  }
  assert.deepEqual(windowOf(0, 800, 0, 36), { first: 0, last: 0, before: 0, after: 0 });
});

test('the pages asked for are those the rows in view stand on', () => {
  assert.deepEqual(pagesOf({ first: 0, last: 0 }), []);
  assert.deepEqual(pagesOf({ first: 0, last: PAGE }), [0]);
  assert.deepEqual(pagesOf({ first: PAGE - 1, last: PAGE + 1 }), [0, 1]);
  assert.deepEqual(pagesOf({ first: 2500, last: 2701 }), [25, 26, 27]);
});

test('less room takes columns away in one order, and what a choice hangs on stays', () => {
  const shown = [1500, 1216, 1100, 1044, 900, 844, 700, 600].map((width) => columnsFor(width).columns);
  shown.reduce((wide, slim) => { assert.ok(slim.every((id) => wide.includes(id)), 'no column comes back when there is less room'); return slim; });
  for (const columns of shown) for (const id of ['box', 'star', 'stock', 'method', 'return', 'excess', 'checks', 'time']) assert.ok(columns.includes(id), id);
  assert.equal(shown[0].length, 14);
});

// -- the words of a row ----------------------------------------------------------------------------

const ROW = examples['GET /history'].runs[0];

test('stock and method come from their own fields, else from the title', () => {
  assert.deepEqual(namesOf({ ...ROW, ticker: 'SHA:600519', name: '贵州茅台', method: '双均线', title: 'x' }), { stock: '贵州茅台', code: '600519', method: '双均线' });
  assert.deepEqual(namesOf({ ...ROW, ticker: 'SHA:600519', name: undefined, method: undefined, title: '贵州茅台 · 突破 · 二' }), { stock: '贵州茅台', code: '600519', method: '突破 · 二' });
  assert.equal(namesOf({ ...ROW, method: undefined, title: 'SHA:600519 · 双均线 10/60', strategy_name: '双均线' }).method, '双均线', 'the numbers stand beside it in words');
  assert.deepEqual(namesOf({ ...ROW, ticker: 'US:AAPL', name: null, method: undefined, title: '突破', strategy_name: '突破' }), { stock: 'AAPL', code: '', method: '突破' }, 'a stock without a name is its code, once');
});

test('the numbers of a method are never cut off where two runs differ', () => {
  const row = { ...ROW, method: undefined, strategy_name: 'SMA金叉策略', title: '贵州茅台 · SMA金叉策略 10/60/0.95', params_text: '短均线天数 10 日 · 长均线天数 60 日 · 占可用资金的比例 0.95' };
  assert.equal(numbersOf(row, 10), row.params_text, 'three bare numbers would not say what they are');
  assert.equal(numbersOf({ ...row, title: '贵州茅台 · SMA金叉策略 10/60' }, 10), '10/60');
  assert.equal(numbersOf(row, 60), row.params_text, 'in words where there is room');
  assert.equal(numbersText({ params_text: '亏损多少止损（0 表示不用） 8% · 盈利多少止盈（0 表示不用） 20%' }), '亏损 8% 止损 · 盈利 20% 止盈', 'without the remarks');
  assert.equal(numbersText({ params_text: 'RSI 低于多少时买入 30 点 · RSI 高于多少时卖出 70 点 · 最长持有 20 日' }), 'RSI 低于 30 时买入 · RSI 高于 70 时卖出 · 最长持有 20 日');
  assert.equal(numbersText({ params_text: '创几日新高买入 20 日 · 跌破几日最低卖出 10 日' }), '创 20 日新高买入 · 跌破 10 日最低卖出');
  assert.equal(numbersText({ params_text: '从高点回落多少离场（0 表示不用） 没有' }), '从高点回落多少离场 没有');
  assert.equal(numbersOf({ ...row, params_text: '均线天数 60 日', title: '贵州茅台 · SMA金叉策略 60' }, 10), '均线天数 60 日');
  assert.equal(numbersOf({ ...row, title: '贵州茅台 · SMA金叉策略' }, 10), row.params_text, 'no short form: the words');
  assert.equal(numbersOf({ ...row, params_text: null }, 10), '');
});

test('beside the name of its method the numbers stay whole, in words only where both have room', () => {
  const long = { ...ROW, method: '放量突破加均线过滤', title: '苹果 · 放量突破加均线过滤 3/60', params_text: '量比 3 · 均线 60 日' };
  const short = { ...ROW, method: '双均线', title: '贵州茅台 · 双均线 10/120', params_text: '快线 10 · 慢线 120' };
  const at = (width) => columnsFor(width).room;
  assert.deepEqual(numbersBeside(long, at(1216)), { numbers: '3/60', whole: true });
  assert.deepEqual(numbersBeside(long, 20), { numbers: '量比 3 · 均线 60 日', whole: true });
  assert.deepEqual(numbersBeside(short, at(1216)), { numbers: '快线 10 · 慢线 120', whole: true });
  for (const width of [1500, 1216, 1100, 1044, 900, 844, 700]) for (const row of [long, short]) assert.ok(numbersBeside(row, at(width)).whole, `${row.method} at ${width}`);
  assert.equal(numbersBeside({ ...long, title: '苹果 · 放量突破加均线过滤', params_text: '一个很长很长的参数名字 3 · 另一个很长的名字 60' }, 13).whole, false, 'no short form: cut at the end as before');
});

test('the prices of a run are said once: by the mark, not among its numbers as well', () => {
  const own = { ...ROW, method: '记住最高价止损', title: '工商银行 · 记住最高价止损', params_text: '前复权', adjust: 'qfq' };
  assert.deepEqual(numbersBeside(own, 12), { numbers: '', whole: true });
  assert.deepEqual(numbersBeside({ ...own, params_text: '回落 8% · 前复权' }, 20), { numbers: '回落 8%', whole: true });
  // Without a mark nothing else says it.
  assert.equal(numbersText(own), '前复权');
  assert.equal(numbersBeside({ ...own, params_text: '回落 8%', adjust: 'real' }, 20).numbers, '回落 8%');
});

test('a run is set against those of its own stock first', () => {
  const [a, b, c, d] = ['AAPL', 'HKG:00700', 'AAPL', 'HKG:00700'].map((ticker, index) => ({ ...ROW, ticker, run_id: `r${index}` }));
  assert.deepEqual(othersFor([a, b, c, d], ['r1']), [d, a, c]);
  assert.deepEqual(othersFor([a, b, c, d], ['r1', 'r3']), [a, c], 'one that is in the comparison already is not offered');
  assert.deepEqual(othersFor([a, b], ['not-kept']), [a, b], 'a run that is not among the latest: the order they came in');
  assert.deepEqual(othersFor([a, b], ['not-kept'], 'HKG:00700'), [b, a], 'unless its stock is known from the run itself');
});

test('the time is as short as it can be read', () => {
  assert.equal(whenOf('2026-12-26T07:41:12', '2026-12-26').text, '07:41');
  assert.equal(whenOf('2026-12-25T23:59:12', '2026-12-26').text, '昨天 23:59');
  assert.equal(whenOf('2025-12-31T08:00:00', '2026-01-01').text, '昨天 08:00');
  assert.equal(whenOf('2026-02-03T08:00:00', '2026-12-26').text, '02-03');
  assert.equal(whenOf('2024-02-03T08:00:00', '2026-12-26').text, '2024-02-03');
  assert.equal(whenOf('2024-02-03T08:00:00', '2026-12-26').full, '2024-02-03 08:00');
  assert.equal(whenOf(null, '2026-12-26'), null);
});

test('the days a run covered, not those it was asked for', () => {
  const row = { first_date: '2020-01-06', last_date: '2026-12-24', start_date: '2019-01-01', end_date: '2026-12-31' };
  assert.deepEqual(spanOf(row), { text: '2020-01 至 2026-12', full: '2020-01-06 至 2026-12-24' });
  assert.equal(spanOf({ first_date: null, last_date: null, start_date: null, end_date: null }), null);
});

test('a small curve keeps its ends and leaves out nothing it has to say twice', () => {
  const line = Array.from({ length: 700 }, (_, index) => index);
  assert.equal(thinned(line).length, 40);
  assert.deepEqual([thinned(line)[0], thinned(line)[39]], [0, 699]);
  assert.deepEqual(thinned([null, 1, null, 2]), [1, 2]);
});

// -- several runs on one scale ---------------------------------------------------------------------

const core = (patch = {}) => ({ total_return: 0.2, annualized_return: 0.06, max_drawdown: -0.1, volatility: 0.15, sharpe: 0.5, sharpe_low: -0.6, sharpe_high: 1.6,
  exposure: 0.5, closed_trades: 10, win_rate: 0.5, fees: 100, ...patch });
const run = (patch = {}) => ({ run_id: 'a', title: '双均线 20/60', ticker: 'SHA:600519', name: '贵州茅台', currency: 'CNY', era: 'current', settings: [], core: core(patch.core), trust: 'ok',
  dates: ['2024-01-02', '2024-01-03', '2024-01-04'], net: [1, 1.1, 1.2], source_sha256: null, source: null, data_sha256: 'x', excess: 0.05, ...patch, ...(patch.core && { core: core(patch.core) }) });

test('lines over the same days show the return the table shows', () => {
  const first = run({ net: [1, 0.9, 1.2] });
  const late = run({ net: [1.01, 1.02, 1.2], core: { total_return: 0.2 } });
  const { dates, net, fall } = overlayLines([first, late], false);
  assert.deepEqual(dates, first.dates);
  assert.deepEqual(net[0], [1, 0.9, 1.2]);
  assert.deepEqual(net[1], [1.01, 1.02, 1.2], 'a line whose first value is already the result of a day is not moved to 0');
  assert.deepEqual(fall[0].map((value) => +value.toFixed(6)), [0, -0.1, 0]);
});

test('on the shared days every line and every fall starts afresh', () => {
  const long = run({ dates: ['2023-01-03', '2024-01-02', '2024-01-03', '2024-01-05'], net: [1, 2, 1.5, 3] });
  const short = run({ dates: ['2024-01-02', '2024-01-04', '2024-01-05', '2024-01-08'], net: [1, 1.1, 1.21, 9] });
  assert.deepEqual(commonDays([long, short]), { from: '2024-01-02', to: '2024-01-05' });
  const { dates, net, fall } = overlayLines([long, short], true);
  assert.deepEqual(dates, ['2024-01-02', '2024-01-03', '2024-01-04', '2024-01-05']);
  assert.deepEqual(net[0], [1, 0.75, 0.75, 1.5], 'a day its exchange was closed keeps the value of the day before');
  assert.deepEqual(net[1], [1, 1, 1.1, 1.21]);
  assert.deepEqual(fall[0], [0, -0.25, -0.25, 0]);
  const whole = overlayLines([long, short], false);
  assert.equal(whole.net[1][0], null, 'nothing before its first day');
  assert.equal(whole.net[0][whole.dates.length - 1], null, 'nothing after its last');
  assert.equal(commonDays([run({ dates: ['2020-01-02', '2020-02-02'] }), run({ dates: ['2021-01-02', '2021-02-02'] })]), null);
  assert.deepEqual(overlayLines([run({ dates: ['2020-01-02', '2020-02-02'], net: [1, 1] }), run({ dates: ['2021-01-02', '2021-02-02'], net: [1, 1] })], true).dates.length, 4, 'without a shared day nothing is cut away');
});


test('a holiday is no other period, half a year is', () => {
  const days = (from, to) => run({ dates: [from, to] });
  assert.equal(periodsDiffer([days('2020-01-02', '2026-12-24'), days('2020-01-08', '2026-12-28')]), false);
  assert.equal(periodsDiffer([days('2020-01-02', '2026-12-24'), days('2020-07-01', '2026-12-24')]), true);
  assert.equal(periodsDiffer([days('2020-01-02', '2026-12-24'), days('2020-01-02', '2026-06-24')]), true);
  assert.equal(periodsDiffer([]), false);
});

// -- what may be compared --------------------------------------------------------------------------

test('what may not be compared is said, the words of the service first', () => {
  const said = (runs, warnings = []) => doubts({ runs, warnings });
  assert.deepEqual(said([run(), run()]), []);
  assert.deepEqual(said([run(), run()], ['x']), ['x']);
  assert.match(said([run(), run({ era: 'legacy' })])[0], /旧算法/);
  assert.match(said([run(), run({ currency: 'USD', ticker: 'US:AAPL', data_sha256: 'y' })]).join(), /^它们的货币不同/);
  assert.deepEqual(said([run(), run({ data_sha256: 'y' })]), [], 'another warm-up reads other days: only the service knows whether prices changed');
});

test('the better value is that of the figure, and only where there is one', () => {
  const pair = (key, a, b) => betterRun([run({ core: { [key]: a } }), run({ core: { [key]: b } })], key);
  assert.equal(pair('total_return', 0.1, 0.2), 1);
  assert.equal(pair('max_drawdown', -0.1, -0.2), 0, 'the shallower fall');
  assert.equal(pair('volatility', 0.1, 0.2), 0, 'the calmer');
  assert.equal(pair('total_return', 0.10001, 0.10002), null, 'the same as they are written');
  assert.equal(pair('total_return', null, 0.2), null);
  assert.equal(betterRun([run()], 'total_return'), null, 'one run is not better than itself');
  assert.equal(betterRun([run({ excess: 0.1 }), run({ excess: undefined })], 'excess'), null);
  assert.equal(betterRun([run({ core: { total_return: 0.9 }, trust: 'bad' }), run()], 'total_return'), null, 'a result that must not be used wins nothing');
});

test('a Sharpe ratio is better only when chance does not explain it', () => {
  const pair = (a, b) => betterRun([run({ core: a }), run({ core: b })], 'sharpe');
  assert.equal(pair({ sharpe: 2, sharpe_low: 1.2 }, { sharpe: 0.5 }), 0);
  assert.equal(pair({ sharpe: 2, sharpe_low: 0.4 }, { sharpe: 0.5 }), null);
  assert.equal(pair({ sharpe: 2, sharpe_low: null }, { sharpe: 0.5 }), null);
});

test('two are compared, more of them have a highest', () => {
  assert.deepEqual(['total_return', 'max_drawdown', 'volatility'].map((key) => betterWord(key, 2)), ['更高', '更浅', '更小']);
  assert.deepEqual(['total_return', 'max_drawdown', 'volatility'].map((key) => betterWord(key, 3)), ['最高', '最浅', '最小']);
});

test('a short name says what tells the runs apart', () => {
  assert.deepEqual(shortNames([run(), run({ title: '突破 55' })]), ['双均线 20/60', '突破 55']);
  assert.deepEqual(shortNames([run(), run({ ticker: 'US:AAPL', name: null })]), ['贵州茅台', 'AAPL']);
  assert.deepEqual(shortNames([run(), run({ dates: ['2020-01-02', '2024-01-04'] })]), ['2024-01 至 2024-01', '2020-01 至 2024-01']);
  const same = shortNames([run(), run()]);
  assert.equal(new Set(same).size, 2, 'two that are the same in everything are numbered');
  assert.ok(same[0].startsWith('双均线 20/60'));
});

test('what somebody chose stands apart from what follows from the stock or the method', () => {
  const set = (key, text, usual) => ({ key, label: key, value: text, text, default: usual, group: 'account' });
  const runs = [run({ settings: [set('fast', '5', false), set('warmup', '60', true), set('capital', '1', true)] }), run({ settings: [set('fast', '10', true), set('warmup', '77', true), set('capital', '2', false)] })];
  const differences = ['ticker', 'fast', 'warmup', 'capital'].map((key) => ({ key, label: key, values: ['a', 'b'] }));
  const { chosen, follows } = splitDifferences({ runs, differences });
  assert.deepEqual(chosen.map(({ key }) => key), ['ticker', 'fast', 'capital'], 'one of the two was chosen');
  assert.deepEqual(follows.map(({ key }) => key), ['warmup']);
  // The numbers of two rules: each the usual one of its rule. Against another method, which has no such number, they follow from the method.
  const days = (text) => run({ settings: [{ key: 'days', label: '均线天数', value: text, text, default: true, group: 'strategy' }] });
  const days_differ = [{ key: 'days', label: '均线天数', values: ['20 日', '60 日'] }];
  assert.equal(splitDifferences({ runs: [days('20 日'), days('60 日')], differences: days_differ }).chosen.length, 1);
  assert.equal(splitDifferences({ runs: [days('20 日'), run({ settings: [] })], differences: days_differ }).follows.length, 1);
});

test('the mark of a text is not shown: it says nothing to a person', () => {
  const source = { key: 'source', label: '策略内容', values: ['d352f3fa', '3686bfe3'] };
  assert.deepEqual(splitDifferences({ runs: [run({}), run({})], differences: [source] }), { chosen: [], follows: [] });
});

test('lines that lie on each other are named', () => {
  assert.deepEqual(alikeLines([[1, 1.1, null], [1, 1.2, null], [1, 1.1, null], [1, 1.2, null], [1, 1.3, null]]), [[0, 2], [1, 3]]);
  assert.deepEqual(alikeLines([[1, 1.1], [1, 1.1000001]]), [], 'nearly is not the same');
});

test('the settings all have in common are those with the same text', () => {
  const set = (fast) => [{ key: 'fast', label: '快线', text: fast }, { key: 'capital', label: '本金', text: '500,000' }];
  assert.deepEqual(sharedSettings([run({ settings: set('5') }), run({ settings: set('10') })]).map(({ key }) => key), ['capital']);
  assert.deepEqual(sharedSettings([]), []);
});

// -- two texts line by line ------------------------------------------------------------------------

const rebuilt = (lines, side) => lines.filter(({ kind }) => kind !== (side === 'left' ? 'new' : 'gone')).map(({ text }) => text);

test('the comparison of two texts gives back both, and says no more than it must', () => {
  const next = dice(11);
  const alphabet = ['a', 'b', 'c', '', '  d'];
  const text = (count) => Array.from({ length: count }, () => alphabet[Math.floor(next() * alphabet.length)]);
  const longest = (a, b) => { // the slow and certain way
    const table = Array.from({ length: a.length + 1 }, () => Array(b.length + 1).fill(0));
    for (let i = a.length - 1; i >= 0; i -= 1) for (let j = b.length - 1; j >= 0; j -= 1) table[i][j] = a[i] === b[j] ? table[i + 1][j + 1] + 1 : Math.max(table[i + 1][j], table[i][j + 1]);
    return table[0][0];
  };
  for (let round = 0; round < 300; round += 1) {
    const [a, b] = [[...text(Math.floor(next() * 12)), 'end'], [...text(Math.floor(next() * 12)), 'end']];
    const lines = diffLines(a.join('\n'), b.join('\n'));
    assert.deepEqual(rebuilt(lines, 'left'), a);
    assert.deepEqual(rebuilt(lines, 'right'), b);
    assert.deepEqual(lines.filter(({ left }) => left !== null).map(({ left }) => left), a.map((_, index) => index + 1));
    assert.deepEqual(lines.filter(({ right }) => right !== null).map(({ right }) => right), b.map((_, index) => index + 1));
    assert.equal(lines.filter(({ kind }) => kind === 'same').length, longest(a, b), JSON.stringify([a, b]));
  }
});

test('line ends of another system and a last empty line are no change', () => {
  assert.ok(diffLines('a\r\nb\r\n', 'a\nb').every(({ kind }) => kind === 'same'));
  assert.equal(diffLines('', '').length, 1);
});

test('in a changed line the words that changed are marked, and only those', () => {
  const [a, b] = ['fast=参数(20, 5, 60, "均线")', 'fast=参数(60, 5, 120, "均线")'];
  const marks = changedParts(a, b);
  assert.deepEqual(marks.left.map(([from, to]) => a.slice(from, to)), ['20', '60']);
  assert.deepEqual(marks.right.map(([from, to]) => b.slice(from, to)), ['60', '120']);
  assert.equal(changedParts('return a > b', '# 跌破均线才卖'), null, 'another line, not a changed one');
  const lines = diffLines(a, b);
  assert.deepEqual(lines.map(({ kind, marks: found }) => [kind, found?.length]), [['gone', 2], ['new', 2]]);
});

test('long stretches that are the same are folded, the lines around a change are not', () => {
  const lines = (change) => Array.from({ length: 60 }, (_, index) => (index === 30 ? change : `line ${index}`)).join('\n');
  const parts = foldedDiff(diffLines(lines('old'), lines('new')));
  assert.deepEqual(parts.map(({ folded, lines: held }) => [folded, held.length]), [[true, 27], [false, 8], [true, 26]]);
  assert.equal(parts.flatMap(({ lines: held }) => held).length, 61, 'nothing is lost');
  assert.deepEqual(foldedDiff(diffLines('a\nb\nc\nd', 'a\nb\nc\nx')).map(({ folded }) => folded), [false], 'three lines are not worth a fold');
});

test('a strategy that is the same in two runs is not compared with itself', () => {
  const code = (text) => ({ kind: 'code', code: text });
  assert.deepEqual(textsOf([run({ source: code('a'), source_sha256: '1' }), run({ source: code('a'), source_sha256: '1' }), run({ source: null }), run({ source: code('b'), source_sha256: '2' })]).map(({ index }) => index), [0, 3]);
  assert.deepEqual(textsOf([run({ source: code('a') }), run({ source: code('a') })]).length, 1);
});

// -- drawn -----------------------------------------------------------------------------------------

const table = (runs, said, space) => plain(draw(h(FigureTable, { runs, names: shortNames(runs), doubts: said, reruns: {}, onRemove() {}, onRerun() {} }), space));

test('the better value has a word beside it, and has none when the runs may not be compared', () => {
  const runs = [run({ run_id: 'a' }), run({ run_id: 'b', title: '突破 55', core: { total_return: 0.3, max_drawdown: -0.3 } })];
  const text = table(runs, []);
  assert.match(text, /\+30\.00% 更高/);
  assert.match(text, /-10\.00% 更浅/);
  for (const space of ['wide', 'mid', 'slim', 'phone']) assert.doesNotMatch(table(runs, ['x'], space), /更高|更浅|更小/, space);
  assert.match(table(runs, [], 'phone'), /更高/);
});

test('what differs is a row per setting; when nothing does it says so', () => {
  const runs = [run({ settings: [{ key: 'fast', label: '快线', text: '5 日' }] }), run({ settings: [{ key: 'fast', label: '快线', text: '10 日' }] })];
  const say = (differences) => plain(draw(h(DifferenceTable, { overlay: { runs, differences, warnings: [], missing: [] }, names: ['一', '二'] })));
  assert.match(say([{ key: 'fast', label: '快线', values: ['5 日', '10 日'] }]), /快线 5 日 10 日/);
  assert.match(say([]), /一样/);
});

test('a record of the old method is marked in words, with the reason', () => {
  const html = draw(h(Verdict, { trust: null, era: 'legacy' }));
  assert.match(plain(html), /旧算法/);
  assert.match(html, /title="[^"]*不可靠/);
  assert.match(plain(draw(h(Verdict, { trust: 'bad', era: 'current' }))), /不能用/);
});

test('no sentence of the two pages promises what a backtest cannot', () => {
  const folder = new URL('../src/components/backtest/records/', import.meta.url);
  const sources = [...readdirSync(folder).map((name) => new URL(name, folder)), new URL('../src/features/backtest/records.ts', import.meta.url),
    new URL('../src/pages/research/BacktestRuns.tsx', import.meta.url), new URL('../src/pages/research/BacktestCompare.tsx', import.meta.url)].map((url) => readFileSync(url, 'utf8')).join('\n');
  for (const word of ['有效', '验证通过', '没有未来函数', '稳赚', '最优', '可信', 'schema', 'legacy record', 'payload']) assert.ok(!Object.keys(words).some((key) => key.includes(word)), word);
  assert.doesNotMatch(Object.keys(words).join('\n'), /(?<!不)可靠/);
  assert.doesNotMatch(sources, /[✔★⚠]|\p{Extended_Pictographic}(?=\uFE0F)/u);
});

test('a record says what keeps it from being set beside others: other prices than the real ones, days that changed since', () => {
  const words = (row) => marksOf({ era: 'current', adjust: 'real', data_changed: null, ...row }).map(({ text }) => text);
  assert.deepEqual(words({}), []);
  assert.deepEqual([words({ adjust: 'qfq' }), words({ adjust: 'hfq' }), words({ adjust: '' })], [['前复权'], ['后复权'], ['不复权']]);
  assert.deepEqual(words({ adjust: null }), [], 'not known');
  assert.deepEqual(words({ data_changed: true }), ['行情变过']);
  assert.deepEqual(words({ data_changed: false }), []);
  assert.deepEqual(words({ era: 'legacy', adjust: 'qfq' }), [], 'the old method says it all');
  // Many tries are no doubt about the figures: a word without the colour of one.
  assert.deepEqual(marksOf({ era: 'current', adjust: 'real', data_changed: null, many_tries: true }).map(({ text, warn }) => [text, warn]), [['试过很多次', false]]);
});
