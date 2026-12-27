// 看数据 and 找参数: what the pages work out themselves. Weeks and months from days, the scale a chart is drawn on, what an indicator asks for,
// dividends by year, a CSV file read before it is sent; the values a person types, what stands beside the picked setting, whether the order of
// the first part held in the second, and the queue of a comparison.
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import {
  LINE_KINDS, USUAL_LINES, around, barOf, barsOf, cashByYear, codeInName, coverageScale, datedNotes, dayRuns, doubtDays, drawnScales, eventShort, isColumns, lineProblem, linePanes, lineRequests, listOrder,
  allHeardHere, columnsRead, heardHere, inShares, monthsBefore, neutralWord, onBars, perShare, readLines, sameDays, sameStock, spaced, spanOf, spanViews, stockKey, timesBy, withoutTableNote, yearMarks, FILTERS,
} from '../src/features/backtest/bars3.ts';
import {
  EMPTY_SEARCH, FINDINGS, SPREAD_SAYS, aimShort, alongFrom, around5, beating, carried, checkSearch, choices, firstTry, formOfRequest, formOfResult, idle, isSpread, linkTickers, median, neighboursOf, niceStep, paramsText, readSearch, readTried, roughTime, runOf,
  searchPath, settingText, standing, tooPoor, tryMap, valuesText, varied, workOf,
} from '../src/features/backtest/search3.ts';
import { EMPTY_METHODS, apart, cellKey, checkMethods, firstMethods, methodsPath, overStocks, readMethods, runQueue } from '../src/features/backtest/methods3.ts';

const close = (got, wanted, note) => assert.ok(Math.abs(got - wanted) < 1e-9, `${note ?? ''} ${got} is not ${wanted}`);

// ---- days, weeks, months

/** Two weeks: a Friday, then Monday to Wednesday of the next; a dividend on the Tuesday, a two-for-one split on the Wednesday. */
const DAYS = {
  dates: ['2026-01-30', '2026-02-02', '2026-02-03', '2026-02-04'],
  open: [10, 10.5, 10, 5.1], high: [11, 11, 10.4, 5.6], low: [9, 10, 9.8, 5], close: [10, 10.8, 10.2, 5.5], volume: [100, 200, 300, 800],
  // Tuesday: 0.8 paid on a close of 10.8. Wednesday: one share becomes two.
  factor: [1, 1, 10.8 / 10, (10.8 / 10) * 2], share_factor: [1, 1, 1, 2],
};

test('a week opens with its first day and closes with its last, on the scale of the last', () => {
  const weeks = barsOf(DAYS, 'week');
  assert.deepEqual(weeks.dates, ['2026-01-30', '2026-02-04']);
  assert.deepEqual([weeks.from, weeks.to], [[0, 1], [0, 3]]);
  const last = DAYS.factor[3];
  close(weeks.open[1], 10.5 / last, 'open of Monday');
  close(weeks.high[1], Math.max(11 / last, (10.4 * 1.08) / last, 5.6), 'highest of the three days');
  close(weeks.low[1], Math.min(10 / last, (9.8 * 1.08) / last, 5), 'lowest of the three days');
  close(weeks.close[1], 5.5, 'close of Wednesday, as traded');
  close(weeks.volume[1], 200 * 2 + 300 * 2 + 800, 'in the shares after the split');
  assert.deepEqual(weeks.factor, [1, last]);
  // The move from bar to bar is that of the days, dividends counted in.
  close((weeks.close[1] * weeks.factor[1]) / (weeks.close[0] * weeks.factor[0]), (5.5 * last) / 10);
});

test('months, a halted week and days as they are', () => {
  assert.deepEqual(barsOf(DAYS, 'month').dates, ['2026-01-30', '2026-02-04']);
  assert.equal(barsOf(DAYS, 'day').dates, DAYS.dates);
  const none = [null, null];
  const halted = barsOf({ dates: ['2026-03-02', '2026-03-03'], open: none, high: none, low: none, close: none, volume: none, factor: [1, 1] }, 'week');
  assert.deepEqual([halted.open, halted.high, halted.close, halted.volume], [[null], [null], [null], [null]]);
  // A Sunday and the Monday after it are two weeks; New Year does not cut one.
  const across = { dates: ['2025-12-31', '2026-01-02', '2026-01-05'], open: [1, 1, 1], high: [1, 1, 1], low: [1, 1, 1], close: [1, 1, 1], volume: [1, 1, 1], factor: [1, 1, 1] };
  assert.deepEqual(barsOf(across, 'week').to, [1, 2]);
  assert.deepEqual(barsOf(across, 'month').to, [0, 2]);
});

test('前复权 draws every price in the money and shares of today; the last bar is as traded', () => {
  const { price, shares } = drawnScales({ ...DAYS }, 'qfq');
  close(price[3], 1);
  close(price[0] * 10, 10 / DAYS.factor[3], 'before the dividend and the split');
  assert.deepEqual(shares, [2, 2, 2, 1]);
  assert.deepEqual(drawnScales(DAYS, 'traded').price, [1, 1, 1, 1]);
  assert.deepEqual(timesBy([1, null], [2, 2]), [2, null]);
  assert.deepEqual(onBars([1, 2, null, 4], barsOf(DAYS, 'week')), [1, 4]);
});

test('a day without a bar is the next one with a bar', () => {
  assert.equal(barOf(DAYS, '2026-02-02'), 1);
  assert.equal(barOf(DAYS, '2026-01-31'), 1);
  assert.equal(barOf(DAYS, '2020-01-01'), 0);
  assert.equal(barOf(DAYS, '2030-01-01'), 3);
  assert.equal(monthsBefore('2026-05-31', 3), '2026-02-28');
  assert.equal(monthsBefore('2024-02-29', 12), '2023-02-28');
  assert.deepEqual(around(5, 100, 10), { from: 0, to: 15 });
  assert.deepEqual(around(98, 100, 10), { from: 79, to: 99 });
});

test('the spans over the chart are those the stored days cover; 全部 has to be read when more is stored', () => {
  const dates = Array.from({ length: 800 }, (_, at) => new Date(Date.UTC(2024, 0, 1) + at * 86_400_000).toISOString().slice(0, 10));
  const spans = spanViews({ dates }, dates[0]);
  assert.deepEqual(spans.map(({ id }) => id), ['3m', '6m', '1y', 'all']);
  assert.deepEqual(spans[3].view, { from: 0, to: 799 });
  assert.equal(spanViews({ dates }, '2001-01-01').at(-1).view, null);
  // Weekly bars are named by their last day: everything is read when the first day is.
  const weekly = barsOf({ dates: DAYS.dates.slice(1), ...Object.fromEntries(['open', 'high', 'low', 'close', 'volume', 'factor'].map((key) => [key, [1, 1, 1]])) }, 'week');
  assert.deepEqual(spanViews(weekly, '2026-02-02', '2026-02-02').at(-1).view, { from: 0, to: 0 });
  assert.equal(spanOf(spans, { from: 0.4, to: 799 }), 'all');
  assert.equal(spanOf(spans, { from: 100, to: 300 }), null);
  const weeks = barsOf({ dates, ...Object.fromEntries(['open', 'high', 'low', 'close', 'volume', 'factor'].map((key) => [key, dates.map(() => 1)])) }, 'week');
  const kept = sameDays({ from: 0, to: 700 }, { dates }, weeks);
  assert.equal(weeks.dates[kept.to] >= dates[700], true);
});

// ---- indicators

test('indicators: what is asked for, five lines a request, and the pane each stands in', () => {
  assert.deepEqual(lineRequests(USUAL_LINES), ['sma:20,sma:60']);
  const all = Object.fromEntries(LINE_KINDS.map(({ id }) => [id, { ...USUAL_LINES[id], on: true }]));
  const requests = lineRequests(all);
  assert.ok(requests.length > 1 && requests.every((text) => text.split(',').length <= 5), requests.join(' | '));
  assert.ok(requests.join(',').includes('macd:12:26:9') && requests.join(',').includes('boll:20:2') && requests.join(',').includes('volume_sma:20'));
  assert.deepEqual(lineRequests(Object.fromEntries(LINE_KINDS.map(({ id }) => [id, { ...USUAL_LINES[id], on: false }]))), ['']);
  assert.equal(lineProblem('macd', [12, 26, 9]), null);
  assert.ok(lineProblem('macd', [26, 12, 9]), 'the fast one is the shorter');
  assert.ok(lineProblem('sma', []) && lineProblem('sma', [20.5]) && lineProblem('sma', [1, 2, 3, 4, 5]));
  assert.deepEqual(readLines('not json'), USUAL_LINES);
  assert.deepEqual(readLines(JSON.stringify({ rsi: { on: true, numbers: [6] } })).rsi, { on: true, numbers: [6] });
  assert.deepEqual(readLines(JSON.stringify({ rsi: { on: true, numbers: ['x'] } })).rsi.numbers, USUAL_LINES.rsi.numbers);

  const line = (key, pane, group, values = [1, 2]) => ({ key, label: key, pane, group, scale: 'none', values });
  const panes = linePanes([line('sma(20)', 'price', 'price'), line('volume_sma(20)', 'own', 'volume'), line('kdj_k(9,3,3)', 'own', 'kdj', [50, null]), line('kdj_d(9,3,3)', 'own', 'kdj', [40, 40]), line('macd_hist(12,26,9)', 'own', 'macd')]);
  assert.deepEqual([panes.price.length, panes.volume.length, panes.own.map(({ id }) => id)], [1, 1, ['kdj', 'macd']]);
  assert.deepEqual(panes.own[0].lines[2].values, [3 * 50 - 2 * 40, null], 'J');
  assert.ok(isColumns(panes.own[1].lines[0]));
});

// ---- dividends, days in question, the list

test('what was paid, short beside its mark, and by year in the shares of today', () => {
  const event = (date, cash, ratio, kind = 'cash') => ({ date, kind, cash_per_share: cash, share_ratio: ratio, text: '' });
  assert.equal(eventShort(event('', 28.0242, 0), '¥'), '¥28.02');
  assert.equal(eventShort(event('', 28, 0), '¥'), '¥28');
  assert.equal(eventShort(event('', 0.0881, 0), '$'), '$0.0881', 'a small amount keeps what it is');
  assert.equal(eventShort(event('', 0.5, 0.8, 'bonus'), '¥'), '10送8');
  assert.equal(eventShort(event('', 0, 9, 'split'), '$'), '1拆10');
  assert.equal(eventShort(event('', 0, -0.9, 'split'), '$'), '10并1');
  assert.equal(eventShort(event('', 0, 0.3, 'rights'), '¥'), '配股');
  const years = cashByYear([event('2024-05-01', 1, 0), event('2025-05-01', 1, 1, 'bonus'), event('2026-05-01', 0.6, 0), event('2026-11-01', 0.4, 0)]);
  assert.deepEqual(years.map(({ year, times }) => [year, times]), [['2026', 2], ['2025', 1], ['2024', 1]]);
  close(years[0].cash, 1);
  close(years[1].cash, 0.5, 'paid on one share that became two');
  close(years[2].cash, 0.5);
  // GE in 2024: 0.28 four times, and a company worth 35.71 a share handed out. The dividends were 1.12, not 36.83.
  const ge = [event('2024-04-02', 35.7125, 0, 'spin_off'), ...['2024-04-12', '2024-07-11', '2024-09-26', '2024-12-27'].map((day) => event(day, 0.28, 0))];
  assert.deepEqual(cashByYear(ge).map(({ times }) => times), [4]);
  close(cashByYear(ge)[0].cash, 1.12);
});

test('the general sentence about the table of spin-offs is told apart from what was found', () => {
  const said = '41 次分红、拆合股或配股，每次都至少有两处来源一致（腾讯财经、新浪财经）。 公司分拆按公司公告整理的表计算（171 家公司，整理于 2026-12-26），表里没有的分拆会被当成下跌。';
  const { found, general } = withoutTableNote(said);
  assert.ok(found.endsWith('新浪财经）。') && general.startsWith('公司分拆按') && general.endsWith('下跌。'));
  assert.deepEqual(withoutTableNote('2 次分红，每次都至少有两处来源一致。'), { found: '2 次分红，每次都至少有两处来源一致。', general: '' });
  // The words are the service's: when they change there, they change here.
  const read = (name) => readFileSync(new URL(`../../${name}`, import.meta.url), 'utf8');
  assert.ok(read('backtesting/data/actions.py').includes('msg("公司分拆按公司公告整理的表'));
  assert.ok(read('core/texts_en_backtest/data.py').includes('"Spin-offs come from a table '));
});

test('days in question: only of checks that found something, one after another as one stretch', () => {
  const checks = [{ status: 'ok', title: 'a', dates: ['2026-01-02'] }, { status: 'warn', title: 'b', dates: ['2026-01-05'] }, { status: 'bad', title: 'c', dates: ['2026-01-05', '2026-01-06'] }];
  assert.deepEqual([...doubtDays({ checks })], [['2026-01-05', ['b', 'c']], ['2026-01-06', ['c']]]);
  assert.deepEqual(dayRuns(['2019-07-05', '2019-07-04', '2019-07-08', '2020-01-02']), [{ from: '2019-07-04', to: '2019-07-08', count: 3 }, { from: '2020-01-02', to: '2020-01-02', count: 1 }]);
  assert.equal(dayRuns(['2019-07-04', '2019-07-05']).length, 2, 'two days are two days');
});

test('the list: what needs a look first, and one scale for every bar', () => {
  const item = (ticker, status, first, last) => ({ ticker, status, first, last });
  assert.deepEqual(listOrder([item('A', 'ok'), item('B', 'warn'), item('C', 'bad'), item('D', 'unknown')]).map(({ ticker }) => ticker).slice(0, 2), ['C', 'B']);
  const scale = coverageScale([item('A', 'ok', '2016-03-01', '2026-12-24'), item('B', 'ok', '2020-01-02', '2026-06-30')]);
  assert.ok(scale.place('2016-03-01') >= 0 && scale.place('2026-12-24') <= 1 && scale.place('2020-01-01') > scale.place('2018-01-01'));
  assert.ok(yearMarks(scale.years, 6).length <= 6);
  assert.equal(coverageScale([]), null);
});

test('an index stands last and is never out of date; one stock goes by several codes', () => {
  const item = (ticker, kind, up_to_date) => ({ ticker, kind, status: 'ok', up_to_date });
  assert.deepEqual(listOrder([item('IDX:HSI', 'index'), item('SHA:600519', 'stock')]).map(({ ticker }) => ticker), ['SHA:600519', 'IDX:HSI']);
  assert.deepEqual([item('IDX:HSI', 'index', false), item('SHA:600519', 'stock', false), item('SHA:600519', 'stock', null)].map(FILTERS.old), [false, true, false]);
  assert.equal(stockKey('NASDAQ:AAPL'), stockKey('US:AAPL'));
  assert.deepEqual([['NASDAQ:AAPL', 'US:AAPL'], ['600519', 'SHA:600519'], ['SHA:000001', 'SHE:000001'], ['aapl', 'US:AAPL']].map(([a, b]) => sameStock(a, b)), [true, true, false, true]);
});

test('what was read in a CSV file is told by its own names, and the volume in shares', () => {
  const look = {
    rows: 2, first: '2024-01-02', last: '2024-01-03', columns: { date: '时间', volume: '总手', close: '收盘', open: '开盘', high: '最高', low: '最低' }, lots: true, sorted: true,
    ignored: ['涨幅', '金额'], sample: [['2024-01-03', 10.5, 11, 10, 10.8, 1200]], problem: null, errors: [],
  };
  assert.deepEqual(columnsRead(look), ['认出的列：时间、开盘、最高、最低、收盘、总手。', '“总手”是按手写的，已经换成股。', '日期不是从早到晚，会先排好。', '没有用到的列：涨幅、金额。']);
  assert.deepEqual(columnsRead({ ...look, lots: false, sorted: false, ignored: [] }), ['认出的列：时间、开盘、最高、最低、收盘、总手。']);
  assert.deepEqual([inShares(look.sample, false)[0][5], inShares(look.sample, true)[0][5]], [1200, 120000]);
  assert.deepEqual(['SHA_600519.csv', '600519-2016.csv', 'nasdaq.AAPL.csv', 'prices.csv'].map(codeInName), ['SHA:600519', '600519', 'NASDAQ:AAPL', '']);
});

// ---- the values to try

const param = (key, value, more = {}) => ({ key, label: key, type: 'integer', unit: '日', default: value, min: 2, max: 250, step: 1, choices: null, ...more });
const CROSS = { id: 'sma_cross', kind: 'preset', builtin: true, name: '双均线', summary: '', problem: null, params: [param('fast', 10, { max: 60 }), param('slow', 30)] };
const LIBRARY = [
  CROSS,
  { ...CROSS, id: 'buy_and_hold', name: '一直持有', params: [] },
  { ...CROSS, id: 'stop_target', name: '止损止盈', params: [param('entry', null, { type: 'date', unit: 'date' })] },
  { ...CROSS, id: 'custom:s_1.py', kind: 'code', builtin: false, name: '我的', params: [param('mode', 'a', { type: 'choice', choices: [{ value: 'a', label: '甲' }, { value: 'b', label: '乙' }] }), param('strict', true, { type: 'boolean' }), param('drop', 8, { type: 'number', unit: '%', min: 0.5, max: 20, step: 0.5 })] },
];

test('values are read as people write them', () => {
  const read = (text, of = CROSS.params[1]) => readTried(of, text);
  const five = [5, 10, 15, 20];
  for (const text of ['5-20 步长 5', '5-20/5', '5~20 每 5', '5 到 20 每5', '5 to 20 step 5', '5 - 20 / 5', '５－２０／５', '20, 15，10、5', '5-10/5 15 20']) assert.deepEqual(read(text).values, five, text);
  assert.deepEqual(read('').values, []);
  assert.deepEqual(read('20 20').values, [20]);
  assert.deepEqual(read('10-60').values, [10, 20, 30, 40, 50, 60], 'a step is chosen');
  assert.deepEqual(read('0.5-2 步长 0.5', LIBRARY[3].params[2]).values, [0.5, 1, 1.5, 2]);
  assert.deepEqual(read('5%, 10%', LIBRARY[3].params[2]).values, [5, 10]);
  assert.match(read('20-5').problem, /更小/);
  assert.match(read('5-20 步长 0').problem, /步长/);
  assert.match(read('5, abc').problem, /abc/);
  assert.match(read('1.5').problem, /整数/);
  assert.match(read('1').problem, /2/, 'outside the limits of the parameter');
  assert.match(read('2-250 步长 1').problem, /太多/);
  assert.deepEqual(readTried(LIBRARY[3].params[0], 'b,a').values, ['a', 'b']);
  assert.deepEqual(readTried(LIBRARY[3].params[1], 'false').values, [false]);
  assert.equal(valuesText(LIBRARY[3].params[0], ['a', 'b']), '甲 乙');
  assert.deepEqual([0.3, 3, 7, 10, 11, 0.02].map(niceStep), [0.5, 5, 10, 10, 20, 0.02]);
});

test('a method starts with values around its own ones, inside its limits', () => {
  assert.ok(around5(param('days', 20)).includes(20));
  assert.deepEqual(around5(param('level', 30, { min: 5, max: 50 })), [20, 25, 30, 35, 40]);
  assert.ok(around5(param('days', 2)).every((value) => value >= 2));
  assert.deepEqual(Object.keys(firstTry(CROSS)), ['fast', 'slow']);
  const first = checkSearch({ ...EMPTY_SEARCH, tickers: ['SHA:600519'], method: { kind: 'preset', id: 'sma_cross' }, values: firstTry(CROSS) }, LIBRARY);
  assert.ok(first.body && first.combos >= 9 && first.combos <= 60, `${first.combos}`);
});

const FORM = { ...EMPTY_SEARCH, tickers: ['SHA:600519'], method: { kind: 'preset', id: 'sma_cross' }, values: { fast: '5-20 步长 5', slow: '30, 60' } };

test('the request holds what was typed, or says what is wrong', () => {
  const check = checkSearch(FORM, LIBRARY);
  assert.deepEqual(check.body, { tickers: ['SHA:600519'], preset: 'sma_cross', grid: { fast: [5, 10, 15, 20], slow: [30, 60] }, period: '5y', train_ratio: 0.7, metric: 'sharpe_ratio', cost_model: 'size' });
  assert.deepEqual([check.combos, check.runs, check.spread], [8, 17, false]);
  const own = checkSearch({ ...FORM, method: { kind: 'strategy', id: 'custom:s_1.py' }, values: { mode: 'a,b', strict: 'true,false', drop: '5' }, capital: '500000', period: 'custom', start: '2020-01-01' }, LIBRARY);
  assert.deepEqual(own.body, { tickers: ['SHA:600519'], strategy: 'custom:s_1.py', grid: { mode: ['a', 'b'], strict: [true, false], drop: [5] }, period: 'custom', start_date: '2020-01-01', train_ratio: 0.7, metric: 'sharpe_ratio', cost_model: 'size', capital: 500000 });
  const wrong = (changes) => Object.keys(checkSearch({ ...FORM, ...changes }, LIBRARY).errors);
  assert.deepEqual(wrong({ tickers: [] }), ['tickers']);
  assert.deepEqual(wrong({ values: { fast: '10' } }), ['count'], 'one setting is no search');
  assert.deepEqual(wrong({ values: { fast: '2-60 步长 2', slow: '30, 60, 90' } }), ['count']);
  assert.deepEqual(wrong({ values: { ...FORM.values, slow: 'x' } }), ['param:slow']);
  assert.deepEqual(wrong({ method: { kind: 'preset', id: 'stop_target' } }), ['method']);
  assert.deepEqual(wrong({ method: { kind: 'preset', id: 'gone' } }), ['method']);
  assert.deepEqual(wrong({ capital: '-1' }), ['capital']);
  assert.deepEqual(wrong({ period: 'custom' }), ['start']);
  assert.deepEqual(wrong({ tickers: ['1', '2', '3', '4', '5'], values: { fast: '5-60 步长 5', slow: '30, 60, 90' } }), ['count']);
  assert.deepEqual(wrong({ tickers: Array.from({ length: 7 }, (_, at) => `${at}`) }), ['tickers'], 'several settings on more than six');
});

test('one setting on many stocks picks nothing: an empty grid, and up to thirty stocks', () => {
  const tickers = Array.from({ length: 30 }, (_, at) => `60${1000 + at}`);
  const check = checkSearch({ ...FORM, tickers, values: { fast: '10', slow: '' } }, LIBRARY);
  assert.deepEqual([check.spread, check.combos, check.runs, check.errors], [true, 1, 60, {}]);
  assert.deepEqual([check.body.grid, check.body.params, check.body.tickers.length], [{}, { fast: 10 }, 30]);
  assert.deepEqual(Object.keys(checkSearch({ ...FORM, tickers: [...tickers, '1'], values: {} }, LIBRARY).errors), ['tickers']);
  assert.equal(checkSearch({ ...FORM, tickers, values: {} }, LIBRARY).body.params, undefined);
  assert.equal(readSearch(new URLSearchParams({ tickers: tickers.join(','), preset: 'sma_cross', 'grid.fast': '10' })).tickers.length, 30);
});

test('the address holds the form in either language and gives it back', () => {
  const form = { ...FORM, tickers: ['SHA:600519', 'HKG:00700'], trainPercent: '80', metric: 'calmar_ratio', capital: '200000', values: { fast: '5-20 步长 5', slow: '' } };
  const path = searchPath(form, 'abc');
  assert.match(decodeURIComponent(path), /grid\.fast=5-20\/5&grid\.slow=default/);
  const back = readSearch(new URLSearchParams(path.split('?')[1]));
  assert.deepEqual(back, form);
  assert.equal(searchPath({ ...form, values: { fast: '5 to 20 step 5', slow: '' } }, 'abc'), path);
  assert.equal(readSearch(new URLSearchParams('mode=methods')), null);
  // Another method in the address does not take over the numbers of the one before.
  assert.deepEqual(readSearch(new URLSearchParams('strategy=mine&tickers=AAPL'), form).values, {});
  // Nor does the same one without numbers: it begins with the usual ones. An address without a method leaves both as they are.
  assert.deepEqual(readSearch(new URLSearchParams(`preset=${form.method.id}&tickers=AAPL`), form).values, {});
  assert.deepEqual(readSearch(new URLSearchParams('tickers=AAPL'), form).values, form.values);
  assert.deepEqual(linkTickers(new URLSearchParams({ tickers: '600519, AAPL 12/x"' })), ['600519', 'AAPL']);
});

test('how long it may take is a rough word', () => {
  assert.equal(workOf(FORM, 8), 5 * 9);
  close(workOf({ ...FORM, period: 'custom', start: '2024-12-24', end: '2026-12-24' }, 1), (2 * 730) / 365.25);
  assert.deepEqual([3, 34, 200].map(roughTime), ['几秒', '约 40 秒', '约 4 分钟']);
});

// ---- reading an answer

const part = (sharpe, more = {}) => ({ total_return: sharpe / 10, annualized_return: sharpe / 10, max_drawdown: -0.1, sharpe_ratio: sharpe, calmar_ratio: sharpe, closed_trades: 5, fills: 10, fees_total: 1, same_exposure_return: 0.05, ...more });
/** Rows of a 4 by 3 search from what each setting reached in the two parts, ranked as the service does. */
function rowsOf(train, test) {
  const rows = [5, 10, 15, 20].flatMap((fast, a) => [30, 60, 90].map((slow, b) => ({ params: { fast, slow }, train: part(train[a][b]), test: part(test[a][b]) })));
  for (const side of ['test', 'train']) {
    rows.sort((x, y) => y[side].sharpe_ratio - x[side].sharpe_ratio);
    rows.forEach((row, at) => { row[`${side}_rank`] = at + 1; });
  }
  return rows;
}
const KEYS = ['fast', 'slow'];
const LONELY = rowsOf([[0.1, 0.2, 0.1], [0.2, 2, 0.2], [0.1, 0.2, 0.1], [0, 0.1, 0]], [[1, 0.9, 0.8], [0.7, 0, 0.6], [0.5, 0.4, 0.3], [0.2, 0.1, 0.05]]);
const HILL = rowsOf([[1.5, 1.6, 1.5], [1.7, 1.8, 1.6], [1.5, 1.6, 1.5], [0, 0.1, 0]], [[1.5, 1.6, 1.5], [1.7, 1.8, 1.6], [1.5, 1.6, 1.4], [0, 0.1, 0.05]]);

test('a lonely peak is told from a hill by its neighbours', () => {
  assert.equal(neighboursOf(LONELY, KEYS, LONELY[0]).length, 8);
  const alone = standing(LONELY, KEYS, 'sharpe_ratio');
  assert.deepEqual([alone.count, alone.own, alone.kind], [8, 2, 'lonely']);
  close(alone.beside, 0.15);
  assert.equal(standing(HILL, KEYS, 'sharpe_ratio').kind, 'hill');
  const slope = rowsOf([[1.2, 1.4, 1.2], [1.3, 1.6, 1.4], [1.2, 1.3, 1.2], [0.6, 0.6, 0.5]], [[0, 0, 0], [0, 0, 0], [0, 0, 0], [0, 0, 0]]);
  assert.equal(standing(slope, KEYS, 'sharpe_ratio').kind, 'middle');
  assert.equal(standing(HILL.map((row) => ({ ...row, train: part(1) })), KEYS, 'sharpe_ratio').kind, 'hill', 'all the same');
  assert.equal(standing(LONELY.slice(0, 2), KEYS, 'sharpe_ratio'), null, 'too few neighbours to say');
  assert.deepEqual([median([3, 1, 2]), median([4, 1, 2, 3]), median([])], [2, 2.5, null]);
});

test('whether the order of the first part held in the second', () => {
  assert.ok(carried(HILL).alike > 0.8, `${carried(HILL).alike}`);
  assert.ok(carried(LONELY).alike < 0.5);
  assert.equal(carried(LONELY.slice(0, 7)), null);
  const upside = HILL.map((row, at, all) => ({ ...row, test_rank: all.length - at }));
  close(carried(upside).alike, -1);
  assert.deepEqual(beating(HILL), { ahead: HILL.filter((row) => row.test.total_return > 0.05).length, of: 12 });
  assert.equal(beating(HILL.map((row) => ({ ...row, test: { ...row.test, same_exposure_return: undefined } }))), null);
});

test('the maps: both parts on the same places and one scale, the picked one and its neighbours marked', () => {
  const map = tryMap(LONELY, KEYS, 'sharpe_ratio');
  assert.deepEqual([map.rowKey, map.colKey, map.rowValues, map.colValues], ['fast', 'slow', [5, 10, 15, 20], [30, 60, 90]]);
  assert.deepEqual([map.train[1][1].picked, map.test[1][1].picked, map.test[1][1].value], [true, true, 0]);
  assert.equal(map.train.flat().filter(({ beside }) => beside).length, 8);
  assert.equal(map.train[1][1].shade, 4);
  // A setting that never traded has no figure, and one the service refused has no cell.
  const holes = LONELY.filter(({ params }) => params.fast !== 20 || params.slow !== 30).map((row) => (row.params.fast === 5 ? { ...row, test: { ...row.test, fills: 0, closed_trades: 0 } } : row));
  const rough = tryMap(holes, KEYS, 'total_return');
  assert.deepEqual([rough.test[0][0].value, rough.train[3][0]], [null, null]);
  assert.ok(idle(holes.find(({ params }) => params.fast === 5).test));
  assert.equal(tryMap(LONELY.filter(({ params }) => params.slow === 60), KEYS, 'sharpe_ratio'), null, 'one number is drawn as lines');
  assert.deepEqual(varied(LONELY.filter(({ params }) => params.slow === 60), KEYS), ['fast']);
  // The other numbers stand at those of the setting shown.
  const three = LONELY.flatMap((row) => [1, 2].map((third) => ({ ...row, params: { ...row.params, third } })));
  assert.deepEqual(tryMap(three, [...KEYS, 'third'], 'sharpe_ratio', three[3]).fixed, [{ key: 'third', value: 2 }]);
});

test('only one verdict speaks for a setting, and none of the words promises anything', () => {
  assert.deepEqual(Object.entries(FINDINGS).filter(([, { status }]) => status === 'ok').map(([code]) => code), ['ahead']);
  for (const { title, short } of Object.values(FINDINGS)) assert.doesNotMatch(title + short, /有效|可靠|最优|稳赚/);
  for (const text of Object.values(SPREAD_SAYS)) assert.doesNotMatch(text, /有效|可靠|最优|稳赚/);
  assert.equal(aimShort('calmar_ratio'), '收益回撤比');
});

const RESULT = {
  sweep_id: 's', preset: 'sma_cross', preset_name: '双均线', param_labels: { fast: '快线（日）', slow: '慢线' }, grid_keys: KEYS, grid: { fast: [5, 10], slow: [30, 60] }, params: { stop: 8 }, metric: 'sharpe_ratio', metric_label: '',
  train_ratio: 0.7, period: '5y', capital: 200000, combos: 4, skipped: 0, demo: false, caveats: [], start_date: null, end_date: null,
  tickers: [{ ticker: 'SHA:600519', name: '贵州茅台', currency: 'CNY', error: null, warmup: 90, train: { start: '2021-12-24', end: '2025-06-20' }, test: { start: '2025-06-23', end: '2026-12-24' }, rows: LONELY }],
};

test('a setting opens as the run it was: its numbers, the same bars before it, the whole stretch or one part', () => {
  const [stock] = RESULT.tickers;
  assert.deepEqual(runOf(RESULT, stock, LONELY[0]), { ticker: 'SHA:600519', preset: 'sma_cross', period: '5y', params: { stop: 8, fast: 10, slow: 60 }, capital: 200000, warmup: 90, sweep_id: RESULT.sweep_id });
  assert.ok(!('capital' in runOf({ ...RESULT, capital: null }, stock, LONELY[0])), 'a capital the service chose is left to it again');
  const sized = runOf({ ...RESULT, cost_model: 'size', cost_times: 2 }, stock, LONELY[0]);
  assert.deepEqual([sized.cost_model, sized.cost_times], ['size', 2], 'the costs of the search; one from before there was a choice names none');
  assert.deepEqual(runOf(RESULT, stock, LONELY[0], 'test').start_date, '2025-06-23');
  assert.equal(runOf({ ...RESULT, preset: null, strategy: 'custom:a.py' }, stock, LONELY[0]).strategy, 'custom:a.py');
  assert.equal(settingText(RESULT, LONELY[0]), '快线 10 · 慢线 60');
  const form = formOfResult(RESULT);
  assert.deepEqual([form.values, form.trainPercent, form.capital, form.method], [{ stop: '8', fast: '5, 10', slow: '30, 60' }, '70', '200000', { kind: 'preset', id: 'sma_cross' }]);
  // One that still runs, or failed, says what it was asked with instead.
  const asked = { tickers: ['SHA:600519'], preset: 'sma_cross', params: { stop: 8 }, grid: { fast: [5, 10], slow: [30, 60] }, period: '5y', train_ratio: 0.7, metric: RESULT.metric };
  assert.deepEqual(formOfRequest(asked), { ...form, capital: '' });
  const spread = { ...RESULT, kind: 'stocks', grid: {}, grid_keys: [], params: { fast: 10, slow: 60 } };
  assert.deepEqual([paramsText(spread), paramsText({ ...spread, params: { fast: 20 } }, CROSS.params), formOfResult(spread).values], ['快线 10 · 慢线 60', '快线 20 · 慢线 30', { fast: '10', slow: '60' }]);
  assert.deepEqual(runOf(spread, stock, { params: {} }).params, { fast: 10, slow: 60 });
  assert.equal(isSpread({ ...stock, verdict: { code: 'behind' }, whole: part(1) }), true);
  assert.equal(isSpread({ ...stock, error: '没有取到行情' }), false);
  assert.deepEqual(choices({ picks: [{ params: { a: 1 } }, { params: { a: 2 } }, { params: { a: 1 } }] }), { times: 3, different: 2 });
});

test('a first search takes the stock, the years and the capital of the run along', () => {
  const draft = { ticker: 'US:AAPL', period: '3y', start: '', end: '', capital: '500000', name: '苹果' };
  assert.deepEqual(alongFrom(draft), { tickers: ['US:AAPL'], period: '3y', start: '', end: '', capital: '500000' });
  assert.equal(alongFrom({ ...draft, ticker: '' }), null);
});

test('the stocks a typed capital was too small for are known, whether they have no figures or poor ones', () => {
  const [stock] = RESULT.tickers;
  const fix = { label: '改成 ¥500,000', set: { capital: 500000 } };
  const poor = [{ ...stock, ticker: 'A', error: '本金买不起一手', fix }, { ...stock, ticker: 'B', note: '有些日子买不起一手', fix }, { ...stock, ticker: 'C', error: '没有取到行情' }, stock];
  assert.deepEqual(tooPoor({ tickers: poor }).map(({ ticker }) => ticker), ['A', 'B']);
});

// ---- methods beside each other

const METHODS = { ...EMPTY_METHODS, tickers: ['SHA:600519', 'HKG:00700'], methods: ['sma_cross', 'custom:s_1.py'] };

test('a comparison: one run for every stock and method, on the same days, none of them saved', () => {
  const { jobs } = checkMethods(METHODS, LIBRARY);
  assert.equal(jobs.length, 4);
  assert.deepEqual(new Set(jobs.map(({ body }) => `${body.period}|${body.warmup}|${body.save}`)).size, 1);
  assert.deepEqual([jobs[0].body.preset, jobs[1].body.strategy, jobs[0].body.save], ['sma_cross', 'custom:s_1.py', false]);
  assert.ok(jobs.every(({ body }) => body.cost_model === 'size'), 'the costs that one stock is tested with too');
  assert.ok(checkMethods({ ...METHODS, methods: ['gone'] }, LIBRARY).errors.method);
  assert.ok(checkMethods({ ...METHODS, tickers: [] }, LIBRARY).errors.tickers);
  assert.deepEqual(firstMethods(LIBRARY), ['sma_cross'], 'neither holding nor a method for one day');
  const back = readMethods(new URLSearchParams(methodsPath({ ...METHODS, period: '5y' }).split('?')[1]));
  assert.deepEqual([back.tickers, back.methods, back.period], [METHODS.tickers, METHODS.methods, '5y']);
  assert.equal(readMethods(new URLSearchParams('tickers=AAPL')), null);
});

const snapshot = (id, total) => ({
  run_id: id, status: 'completed', error: null,
  result: {
    facts: { ticker: 'SHA:600519', name: '贵州茅台', currency: 'CNY', capital: 100, first_date: '2026-01-05', last_date: '2026-01-07' }, manifest: { data_sha256: 'd' }, trust: { verdict: 'ok' },
    series: { window: 2, dates: ['2026-01-02', '2026-01-05', '2026-01-06', '2026-01-07'], equity: [null, 100, 101, 100 + 100 * total], hold: [null, 100, 100, 110] },
    core: { strategy: { total_return: total, closed_trades: 3 }, hold: { total_return: 0.1 }, same_exposure: { total_return: 0.04 } },
  },
});

test('the queue: one at a time, a full service is waited out, a refused run fails alone, stopping ends it', async () => {
  const { jobs } = checkMethods({ ...METHODS, tickers: ['SHA:600519'], methods: ['sma_cross', 'custom:s_1.py'] }, LIBRARY);
  const cells = {};
  let running = 0;
  let full = 1;
  const deps = {
    start: async (body) => {
      if (full) { full -= 1; throw Object.assign(new Error('busy'), { status: 429 }); }
      if (body.strategy) throw Object.assign(new Error('第 3 行有错误'), { status: 422 });
      running += 1;
      assert.equal(running, 1);
      return 'r1';
    },
    state: async () => ({ status: 'completed', error: null }), read: async (id) => { running -= 1; return snapshot(id, 0.07); }, cancel: async () => {}, wait: async () => {},
    refusal: (error) => ({ status: error.status, message: error.message }),
  };
  await runQueue(jobs, deps, (key, cell) => { cells[key] = cell; }, () => false);
  const done = cells[cellKey('SHA:600519', 'sma_cross')];
  assert.equal(done.status, 'done');
  assert.deepEqual(done.figures.net, [1, 1.01, 1.07], 'from the last day before an order could be filled');
  assert.deepEqual([done.figures.dates[0], done.figures.held.at(-1), done.figures.runId], ['2026-01-05', 1.1, 'r1']);
  assert.deepEqual([cells[cellKey('SHA:600519', 'custom:s_1.py')].status, cells[cellKey('SHA:600519', 'custom:s_1.py')].note], ['failed', '第 3 行有错误']);
  await runQueue(jobs, deps, (key, cell) => { cells[key] = cell; }, () => true);
  assert.ok(Object.values(cells).every(({ status }) => status === 'stopped'));

  const other = { ...done.figures, last: '2026-01-06' };
  assert.match(apart([done.figures, other]), /起止日期/);
  assert.match(apart([done.figures, { ...done.figures, data: 'e' }]), /数据不一样/);
  assert.equal(apart([done.figures, done.figures]), null);
  const over = overStocks([done.figures, null, { ...done.figures, own: { total_return: 0.01, closed_trades: 2 } }]);
  assert.deepEqual([over.ahead, over.of], [1, 2]);
  close(over.middle, 0);
});

// ---- words of the page of a stock

test('money for one share has two places, and more only when it is small', () => {
  assert.deepEqual([53.6242, 28, 1.005, 0.5, 0.0881, 0.42319, 0].map((value) => perShare(value, '¥')), ['¥53.62', '¥28.00', '¥1.00', '¥0.50', '¥0.0881', '¥0.4232', '¥0.00']);
});

test('a code stands apart from the Chinese around it, a name does not', () => {
  assert.equal(spaced('688845'), ' 688845 ');
  assert.equal(spaced('贵州茅台'), '贵州茅台');
  assert.equal(spaced('GE航天航空'), ' GE航天航空');
});

test('on the page of the data no sentence of the service sends the reader to that page', () => {
  const zh = '在“看数据”里';
  assert.equal(heardHere(`价格跳了一下。要是你查过、确定是真实的涨跌，可以${zh}这只股票下面确认。`, true), '价格跳了一下。要是你查过、确定是真实的涨跌，可以在下面确认。');
  assert.equal(heardHere(`还有 3 处，${zh}这只股票下面都能看到。`, true), '还有 3 处，在下面都能看到。');
  assert.equal(heardHere(`请${zh}打开这只股票，选一份：用导入的，还是换成下载的。`, true), '请选一份：用导入的，还是换成下载的。');
  assert.equal(heardHere(`请${zh}打开这只股票，选一份：用导入的，还是换成下载的。`), '请打开这只股票，选一份：用导入的，还是换成下载的。', 'in the list there is one to open');
  assert.equal(heardHere('To change that, open the stock under Data and take the downloaded ones.', true), 'To change that, take the downloaded ones.');
  assert.equal(heardHere('They were not added. Open the stock under Data and choose one.', true), 'They were not added. Choose one.');
  // All that the stored data can say, in both languages.
  const said = readFileSync(new URL('../../core/texts_en_backtest/data.py', import.meta.url), 'utf8').replace(/'\n\s*'/g, '').match(/'[^'\n]*'/g).filter((text) => /“看数据”|under Data|on the data page/.test(text));
  assert.ok(said.length >= 8, `${said.length} sentences`);
  for (const text of said) for (const stock of [true, false]) assert.doesNotMatch(heardHere(text, stock), /看数据|under Data|data page/, text);
  assert.deepEqual(allHeardHere({ checks: [{ text: `可以${zh}这只股票下面确认`, dates: ['2026-01-05'], days: null }], days: 3 }), { checks: [{ text: '可以在下面确认', dates: ['2026-01-05'], days: null }], days: 3 });
});

test('a text about several days is a list, and what each of them repeats is said once', () => {
  const again = '按收到同样价值的现金计算。';
  const said = datedNotes(`47 次分红，有 2 处要留意。2019-02-26：公司分拆了一块业务，少了 0.42 美元（3.8%）。${again} 2023-01-04：公司分拆了一块业务，少了 18.64 美元（21.9%）。${again}`);
  assert.deepEqual(said, { lead: '47 次分红，有 2 处要留意。', notes: [{ day: '2019-02-26', text: '公司分拆了一块业务，少了 0.42 美元（3.8%）。' }, { day: '2023-01-04', text: '公司分拆了一块业务，少了 18.64 美元（21.9%）。' }], tail: again });
  const english = datedNotes('2 need a look. 2019-02-26: A part was spun off, 0.42 USD (3.8%). It counts as cash. 2023-01-04: Another one, 18.64 USD. It counts as cash.');
  assert.deepEqual([english.notes[0].text, english.tail], ['A part was spun off, 0.42 USD (3.8%).', 'It counts as cash.']);
  assert.equal(datedNotes('5 个交易日没有 K 线：2017-01-12、2017-06-07 等 5 天。'), null);
  assert.equal(datedNotes('2019-02-26：只有一天。'), null);
  assert.equal(datedNotes('甲。2019-02-26：一。2020-02-26：二。').tail, '');
});

test('beside a neutral mark stands what is missing, and 没有核对过 only when nothing was checked', () => {
  const checks = [{ id: 'sessions', status: 'ok' }];
  assert.equal(neutralWord({ checks: [], second_source: null }), '没有核对过');
  assert.equal(neutralWord({ checks, second_source: null }), '价格只有一处来源', 'five ticks and no second source');
  assert.equal(neutralWord({ checks, second_source: { name: '新浪财经', days: 10, partly: true } }), '只核对了一部分');
});
