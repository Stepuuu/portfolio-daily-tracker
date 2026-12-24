// Run from the repository root: node --experimental-strip-types --test "dashboard/frontend/tests/*.test.mjs"
// The 行情 page's decisions: exact decimal arithmetic, the watchlist poll rhythm (Today's rule on the
// watched markets), change amounts that never turn an unknown price into 0, reordering, rule counts, the index
// cards, the held stocks, the candle chart (periods, weeks, averages, marks, levels, sharp edges, the words about
// its own data) and what the stock page puts together: the owner's trades on the right day in any spelling of the
// ticker, the levels, the record.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';
import { applyPercent, compare, isDecimal, percentChange, sign, subtract, sum } from '../src/features/market/decimal.ts';
import {
  changeAmount, displayName, hasPrice, moveItem, restoreItem, ruleCountFor, ruleCounts, tickerMarket, watchPollMs,
} from '../src/features/market/watchlist.ts';
import { INDEX_NAMES, INDEX_STRIP, closeItem, lastClose, stripItems } from '../src/features/market/indices.ts';
import { heldStocks, orderWatchlist } from '../src/features/market/holdings.ts';
import { requestQueue } from '../src/features/market/queue.ts';
import { isUnadjusted, splitAdjusted } from '../src/features/market/splits.ts';
import {
  CANDLE_RANGES, averagesOf, axisNames, barsRefreshMs, barsStaleMs, barsToFetch, candleChange, candlePaths, candleTone, candleView, chartDigits, coverageNote, drawnWeekly,
  movingAverage, placeEvents, placeTrades, priceAt, priceScale, shortSource, spreadLabels, viewSummary, yScale,
} from '../src/features/market/candles.ts';
import { parsePrefs } from '../src/features/market/chartPrefs.ts';
import {
  chartEvents, eventsOf, heldTogether, holdingsOf, ledgerTrades, positionView, priceLevels, recordsBesides, reversedCount, snapshotTrades, splitsOf, stockRecords, stockTicker,
} from '../src/features/market/stock.ts';
import { eventCash } from '../src/features/ledger/events.ts';
import { searchKeys, searchShortcut } from '../src/features/market/searchShortcut.ts';
import { fmtPct } from '../src/lib/format.ts';
import { identityKey } from '../src/lib/instrument.ts';
import { POLL_IN_SESSION_MS, POLL_OUT_OF_SESSION_MS } from '../src/features/today/session.ts';
import EN from '../src/i18n/en/market.ts';

const TODAY = '2026-11-17';

function quoteObject(ticker, price, prevClose, status = 'live', overrides = {}) {
  return {
    ticker, name: null, price, prev_close: prevClose, change_pct: null, currency: 'CNY', estimated: false, estimated_reason: null,
    quote: { source: 'fake', quote_time: `${TODAY}T10:32:02+08:00`, fetched_at: `${TODAY}T10:32:05+08:00`, status, reason: null, session_date: TODAY },
    ...overrides,
  };
}

test('decimal strings: exact differences, sums, comparisons and percentages', () => {
  assert.equal(subtract('61.20', '60.80'), '0.4');
  assert.equal(subtract('0.1', '0.3'), '-0.2');
  assert.equal(subtract('60.80', '60.80'), '0');
  assert.equal(subtract(null, '1'), null);
  assert.equal(subtract('abc', '1'), null);
  assert.equal(sum(['57.9', '0.1', '2']), '60');
  assert.equal(sum(['1', null]), null);
  assert.equal(sum([]), null);
  assert.equal(compare('10', '9.99'), 1);
  assert.equal(compare('-1', '0'), -1);
  assert.equal(compare('1.50', '1.5'), 0);
  assert.equal(sign('-0.00'), 0);
  assert.equal(isDecimal('1,000'), false);
  assert.equal(isDecimal('.5'), true);
  // 61.20 → 54: -11.764…% → -11.8 (one decimal), half away from zero.
  assert.equal(percentChange('61.20', '54', 1), '-11.8');
  assert.equal(percentChange('61.20', '66', 1), '7.8');
  assert.equal(percentChange('8', '9', 2), '12.5');
  assert.equal(percentChange('0', '9'), null);
  assert.equal(applyPercent('61.20', '-8', 2), '56.3');
  assert.equal(applyPercent('61.20', '10', 2), '67.32');
  assert.equal(applyPercent('100', '-5.5', 3), '94.5');
  assert.equal(applyPercent(null, '5'), null);
});

test('the watchlist polls every 5 s while a watched market moves, every 60 s otherwise', () => {
  const open = { phase: 'morning', trading_day: TODAY, is_trading_day: true, calendar_confidence: 'calendar', next_open: null };
  const closed = { ...open, phase: 'closed' };
  const usOpen = { ...open, phase: 'open' };
  const session = { markets: { CN: open, HK: closed, US: closed } };
  assert.equal(watchPollMs(['SHA:600519'], session), POLL_IN_SESSION_MS);
  assert.equal(watchPollMs(['NASDAQ:DEMOW', 'HKG:00700'], session), POLL_OUT_OF_SESSION_MS);
  assert.equal(watchPollMs(['IDX:000300'], session), POLL_IN_SESSION_MS, 'an A-share index follows the A-share session');
  assert.equal(watchPollMs(['IDX:IXIC'], { markets: { CN: closed, HK: closed, US: usOpen } }), POLL_IN_SESSION_MS);
  assert.equal(watchPollMs([], session), POLL_OUT_OF_SESSION_MS);
  assert.equal(watchPollMs(['SHA:600519'], undefined), POLL_OUT_OF_SESSION_MS);
  assert.equal(watchPollMs(['SHA:600519'], { markets: { CN: { ...open, is_trading_day: false } } }), POLL_OUT_OF_SESSION_MS);
  assert.equal(tickerMarket('IDX:HSI'), 'HK');
  assert.equal(tickerMarket('IDX:000001'), 'CN');
  assert.equal(tickerMarket('NYSE:DEMOX'), 'US');
  assert.equal(tickerMarket('XYZ:1'), null);
});

test('change amount: price − previous close, never computed from a missing price', () => {
  assert.equal(changeAmount(quoteObject('SHA:DEMO', '61.20', '60.80')), '0.4');
  assert.equal(changeAmount(quoteObject('SHA:DEMO', '59.5', '60.80')), '-1.3');
  assert.equal(changeAmount(quoteObject('SHA:DEMO', null, '60.80', 'unavailable')), null);
  assert.equal(changeAmount(quoteObject('SHA:DEMO', '61.20', null)), null);
  assert.equal(changeAmount(null), null);
  assert.equal(hasPrice(quoteObject('SHA:DEMO', '61.2', '60', 'stale')), true, 'a stale price is shown, marked');
  assert.equal(hasPrice(quoteObject('SHA:DEMO', '61.2', '60', 'unavailable')), false);
  assert.equal(displayName({ ticker: 'NYSE:DEMOX', name: null, quote: quoteObject('NYSE:DEMOX', '1', '1', 'live', { name: '示例价值股' }) }), '示例价值股');
  assert.equal(displayName({ ticker: 'NYSE:DEMOX', name: '自选名', quote: null }), '自选名');
  assert.equal(displayName({ ticker: 'NYSE:DEMOX', name: null, quote: null }), 'NYSE:DEMOX');
});

test('reordering moves one place and refuses the ends; undo puts an item back where it was', () => {
  const items = ['A', 'B', 'C'].map((ticker) => ({ ticker }));
  assert.deepEqual(moveItem(items, 'B', -1), { items: [{ ticker: 'B' }, { ticker: 'A' }, { ticker: 'C' }], order: 0 });
  assert.deepEqual(moveItem(items, 'B', 1)?.order, 2);
  assert.equal(moveItem(items, 'A', -1), null);
  assert.equal(moveItem(items, 'C', 1), null);
  assert.equal(moveItem(items, 'Z', 1), null);
  assert.deepEqual(restoreItem([{ ticker: 'A' }, { ticker: 'C' }], { ticker: 'B' }, 1).map((item) => item.ticker), ['A', 'B', 'C']);
  assert.deepEqual(restoreItem([{ ticker: 'A' }], { ticker: 'B' }, 9).map((item) => item.ticker), ['A', 'B']);
});

test('rule counts per ticker merge Hong Kong spellings', () => {
  const counts = ruleCounts([
    { ticker: 'SHA:DEMO', enabled: true }, { ticker: 'SHA:DEMO', enabled: false }, { ticker: 'HKG:0700', enabled: true },
    { ticker: 'HKG:00700', enabled: true },
  ]);
  assert.deepEqual(counts.get('SHA:DEMO'), { total: 2, enabled: 1 });
  assert.deepEqual(counts.get(identityKey('HKG:00700')), { total: 2, enabled: 2 });
  assert.equal(counts.get('SHE:000001'), undefined);
  assert.equal(ruleCounts(undefined).size, 0);
});

test('the index cards: their order, 不可用 for anything without a price, a state word when not live', () => {
  const stripped = stripItems([
    quoteObject('IDX:000001', '3312.45', '3295.3', 'live', { change_pct: '0.52' }),
    quoteObject('IDX:HSI', '19880', '19820', 'stale', { quote: { source: 'fake', quote_time: `${TODAY}T10:00:00+08:00`, status: 'stale', reason: null } }),
    quoteObject('IDX:IXIC', '18000', '18100', 'closed', { quote: { source: 'fake', quote_time: '2026-11-17T05:00:00+08:00', status: 'closed', reason: null } }),
    quoteObject('IDX:000300', null, null, 'unavailable', { quote: { source: 'fake', status: 'unavailable', reason: '停牌' } }),
  ], TODAY);
  assert.deepEqual(stripped.map((item) => item.label), INDEX_STRIP.map((entry) => entry.label));
  const items = Object.fromEntries(stripped.map((item) => [item.ticker, item]));
  assert.deepEqual(
    { ...items['IDX:000001'], meta: undefined },
    { ticker: 'IDX:000001', label: '上证指数', price: '3312.45', changePct: '0.52', state: null, warn: false, title: undefined, meta: undefined },
  );
  assert.equal(items['IDX:000300'].price, null);
  assert.equal(items['IDX:000300'].title, '停牌');
  assert.equal(items['IDX:399006'].price, null, 'missing from the answer: unavailable');
  assert.equal(items['IDX:HSI'].state, '已过期');
  assert.equal(items['IDX:HSI'].warn, true);
  assert.equal(items['IDX:IXIC'].state, '收盘');
  const noon = { is_trading_day: true, phase: 'lunch_break', trading_day: TODAY, calendar_confidence: 'calendar', next_open: null };
  const morning = quoteObject('IDX:000001', '3312.45', '3295.3', 'closed', { quote: { source: 'fake', quote_time: `${TODAY}T11:30:00+08:00`, status: 'closed', reason: null } });
  const [atNoon] = stripItems([morning], TODAY, { market: 'CN', ...noon, markets: { CN: noon } });
  assert.deepEqual([atNoon.state, atNoon.meta], ['午间', '模拟行情 午间价 11:30'], 'at noon there is no close yet');
  const evening = { ...morning, quote: { ...morning.quote, quote_time: `${TODAY}T15:00:00+08:00` } };
  const [closed] = stripItems([evening], TODAY, { market: 'CN', ...noon, markets: { CN: noon } });
  assert.deepEqual([closed.state, closed.meta], ['收盘', '模拟行情 收盘价 15:00'], 'a session older than the quote does not undo a close');
  for (const ticker of ['IDX:000300', 'IDX:HSI', 'IDX:SPX']) assert.ok(items[ticker], `${ticker} has a card`);
  for (const { ticker, label } of INDEX_STRIP) assert.equal(INDEX_NAMES[ticker], label, 'the card and the page have one name');
});

test('an index without a quote shows its last daily close with the day, and a quote is never replaced by one', () => {
  const [, item] = stripItems([], TODAY);
  const bars = payload([bar('2026-11-13', 100), bar('2026-11-16', 101.5)], { source: '虚构日线' });
  const shown = closeItem(item, bars);
  assert.equal(shown.price, '101.5');
  assert.equal(shown.changePct, '1.5');
  assert.equal(shown.state, '11-16 收盘');
  assert.equal(shown.warn, false);
  assert.match(shown.title, /2026-11-16 的日线价格/);
  assert.equal(closeItem(item, undefined).price, null);
  assert.equal(closeItem(item, payload([])).price, null);
  const quoted = { ...item, price: '99' };
  assert.equal(closeItem(quoted, bars), quoted);
  assert.equal(lastClose({ ...bars, last_bar_provisional: true }).provisional, true, 'a session still open is not called a close');
  assert.equal(lastClose(payload([bar('2026-11-16', 5)])).changePct, null, 'one bar has no change');
});

// -- the candle chart ---------------------------------------------------------------------------------

const DAY = 86_400_000;
const bar = (date, close, extra = {}) => ({ date, open: close, high: close, low: close, close, volume: 100, ...extra });
const payload = (bars, extra = {}) => ({
  ticker: 'SHA:DEMO', currency: 'CNY', source: 'x', adjust: 'qfq', adjust_label: '前复权', adjust_note: '', fetched_at: `${TODAY}T10:32:05+08:00`,
  data_date: bars.at(-1)?.date ?? null, last_bar_provisional: false, coverage: { complete: true, last: bars.at(-1)?.date ?? null }, bars, ...extra,
});
/** `count` weekday bars from a Monday, closing at 1, 2, 3 … */
const weekdays = (count, from = '2026-01-05') => {
  const out = [];
  for (let at = Date.parse(`${from}T00:00:00Z`); out.length < count; at += DAY) {
    const day = new Date(at);
    if (day.getUTCDay() % 6) out.push(bar(day.toISOString().slice(0, 10), out.length + 1));
  }
  return out;
};

test('the periods are 3月 6月 1年 3年, and 60 more bars are asked for so that MA60 starts with the period', () => {
  assert.deepEqual(CANDLE_RANGES.map((range) => range.label), ['3月', '6月', '1年', '3年']);
  for (const { value, days } of CANDLE_RANGES) {
    assert.equal(barsToFetch(value), days + 60);
    assert.ok(barsToFetch(value) <= 800, 'the backend serves at most 800');
  }
  const view = candleView(weekdays(126), 66);
  assert.equal(view.candles.length, 66, 'the 60 bars before are not drawn');
  assert.equal(view.candles[0].close, 61);
  assert.equal(view.candles[0].before, 60, 'but the first change is against the close before');
  assert.equal(view.averages[60][0], 31.5, 'the mean of the closes 2 to 61');
  assert.deepEqual(movingAverage([1, 2, 3, 4], 3), [null, null, 2, 3]);
});

test('a dense period is drawn in weeks: first open, last close, extremes, summed volume, Monday to Sunday', () => {
  assert.equal(drawnWeekly(732, 1080), true);
  assert.equal(drawnWeekly(732, 1500), false);
  assert.equal(drawnWeekly(244, 266), true);
  assert.equal(drawnWeekly(66, 266), false);
  assert.equal(drawnWeekly(732, 0), false, 'not before the width is known');
  const bars = [
    bar('2026-01-08', 10, { open: 9, high: 12, low: 8, volume: 1 }), bar('2026-01-09', 11, { high: 13, volume: 2 }),
    bar('2026-01-12', 12, { low: 7, volume: 3 }), bar('2026-01-13', 9, { volume: null }),
  ];
  const { candles, dayIndex } = candleView(bars, 3, { weekly: true, provisional: true });
  assert.equal(candles.length, 2);
  assert.deepEqual({ ...candles[0] }, { date: '2026-01-09', from: '2026-01-08', days: 2, open: 9, high: 13, low: 8, close: 11, volume: 3, provisional: false, before: null },
    'the first week is whole though the period starts inside it');
  assert.equal(candles[1].low, 7);
  assert.equal(candles[1].volume, null, 'an unknown day leaves the week unknown');
  assert.equal(candles[1].provisional, true);
  assert.equal(candles[1].before, 11);
  assert.equal(dayIndex.get('2026-01-13'), 1);
  assert.deepEqual(averagesOf({ weekly: true }), [20, 60]);
  assert.deepEqual(averagesOf({ weekly: false }), [5, 20, 60]);
});

test('changes are exact decimals and unavailable from a zero or missing close before', () => {
  assert.equal(candleChange({ close: 200.01, before: 200 }), '0.01');
  assert.equal(candleChange({ close: 0.3, before: 0.1 }), '200');
  assert.equal(candleChange({ close: 5, before: 0 }), null, 'not 0.00%');
  assert.equal(candleChange({ close: 5, before: null }), null);
  const summary = viewSummary(candleView([bar('2026-01-05', 10), bar('2026-01-06', 12, { high: 20 }), bar('2026-01-07', 11, { low: 3 })], 2));
  assert.equal(summary.change, '10', 'from the close before the period');
  assert.equal(summary.high, 0);
  assert.equal(summary.low, 1);
  assert.equal(viewSummary(candleView([], 5)), null);
  assert.equal(candleView([bar('2026-01-05', 10), { ...bar('2026-01-06', 1), open: null }], 5).candles.length, 1, 'a bar without all four prices is left out');
  assert.equal(candleTone({ open: 10, close: 10, before: 9 }), 'up', 'a day without a body goes by the close before');
  assert.equal(candleTone({ open: 10, close: 9, before: 1 }), 'down');
  assert.equal(candleTone({ open: 10, close: 10, before: null }), 'flat');
});

test('the price digits are the market\'s, more for a fund at three places, never those of an adjustment factor', () => {
  assert.equal(chartDigits([bar('2026-01-05', 36.2)], 2), 2);
  assert.equal(chartDigits([bar('2026-01-05', 1.327)], 2), 3);
  assert.equal(chartDigits([bar('2026-01-05', 229.603149)], 2), 2);
  assert.equal(chartDigits([bar('2026-01-05', 0.843712)], 2), 4);
});

test('the chart says when the last session is missing or its bars are old', () => {
  const coverage = { complete: true, last: '2026-11-16', latest_expected: '2026-11-17' };
  assert.equal(coverageNote(payload([bar('2026-11-16', 1)], { coverage }), ''), '日线截至 2026-11-16，最近交易日（2026-11-17）的数据还没有');
  assert.match(coverageNote(payload([bar('2026-11-16', 1)], { coverage, stale: true }), '2026-11-16 18:00'), /^数据源暂时取不到，显示的是 2026-11-16 18:00 取得的日线，截至 2026-11-16/);
  assert.equal(coverageNote(payload([bar('2026-11-17', 1)], { coverage: { ...coverage, last: '2026-11-17' } }), ''), null);
  assert.equal(coverageNote(payload([bar('2026-11-17', 1)]), ''), null, 'an older backend that says nothing');
  assert.equal(shortSource('akshare.stock_zh_a_hist（东方财富）'), '东方财富');
  assert.equal(shortSource('虚构日线'), '虚构日线');
});

test('bars that are on their way are asked for again in seconds, and the chart does not call the source down', () => {
  const coverage = { complete: true, last: '2026-11-16', latest_expected: '2026-11-17' };
  const late = payload([bar('2026-11-16', 1)], { coverage, stale: true, notes: ['最近一次更新还没有返回，以下是 2026-11-16 18:00 取得的日线。'] });
  const down = payload([bar('2026-11-16', 1)], { coverage, stale: true, notes: ['最近一次更新没有成功（连接失败），以下是 2026-11-16 18:00 取得的日线。'] });
  assert.equal(coverageNote(late, '2026-11-16 18:00'), '正在更新，先显示 2026-11-16 18:00 取得的日线，截至 2026-11-16');
  assert.match(coverageNote(down, '2026-11-16 18:00'), /^数据源暂时取不到/);
  // The words are the backend's own: when they change there, they change here.
  assert.match(readFileSync(new URL('../../core/market/bars.py', import.meta.url), 'utf8'), /what = msg\('还没有返回'\) if late else/);
  const english = /'还没有返回': '(.*)',/.exec(readFileSync(new URL('../../core/texts_en.py', import.meta.url), 'utf8'))[1];
  assert.ok(english.includes(EN['还没有返回']), 'the page looks for the English words the backend uses');
  assert.equal(barsRefreshMs(late), 10_000);
  assert.equal(barsRefreshMs(down), 60_000);
  assert.equal(barsRefreshMs(payload([bar('2026-11-17', 1)], { last_bar_provisional: true })), 60_000);
  assert.equal(barsRefreshMs(payload([bar('2026-11-17', 1)])), 600_000, 'a finished day too: the next session begins while the page is open');
  assert.equal(barsStaleMs(late), 0, 'coming back to the page asks again');
  assert.equal(barsStaleMs(down), 0);
  assert.equal(barsStaleMs(payload([bar('2026-11-17', 1)])), 300_000);
});

test('a split in the ledger divides the unadjusted prices before it: change, averages, extremes and cost are in today\'s shares', () => {
  // Ten days near 100, then ten near 50: a 1-to-2 split on the eleventh day.
  const days = weekdays(20).map((item, index) => {
    const close = index < 10 ? 100 + index : 50 + index - 10;
    return { ...item, open: close, high: close + 1, low: close - 1, close };
  });
  const day = days[10].date;
  const raw = viewSummary(candleView(days, 15));
  assert.equal(raw.change, '-43.27', 'without the split the period looks like a loss');
  // Two accounts hold the stock: each books the split, the price is divided once.
  const { bars, applied } = splitAdjusted(days, [{ date: day, ratio: '2' }, { date: day, ratio: '2' }]);
  assert.deepEqual(applied, [{ date: day, ratio: '2' }]);
  assert.equal(bars[9].close, 54.5);
  assert.equal(bars[9].volume, 100, 'volumes stay as traded');
  assert.equal(bars[10], days[10], 'the days after are the bars themselves');
  const view = candleView(bars, 15);
  const summary = viewSummary(view);
  assert.equal(summary.change, '13.46', '52 to 59');
  assert.equal(view.candles[summary.high].high, 60);
  assert.equal(candleChange(view.candles[5]), '-8.26', 'the day of the split shows its own move');
  assert.ok(view.averages[5].every((value) => value === null || value < 60));
  // The ledger may have the day the shares arrived: the day the price fell is the one that counts.
  assert.deepEqual(splitAdjusted(days, [{ date: days[12].date, ratio: '2' }]).applied, [{ date: day, ratio: '2' }]);
  // No jump near the day: the source has already divided its prices, and they are left alone.
  assert.equal(splitAdjusted(days.slice(0, 9), [{ date: days[5].date, ratio: '2' }]).applied.length, 0);
  // Booked for a day the bars have not reached: all of them are older.
  const all = splitAdjusted(days.slice(0, 10), [{ date: day, ratio: '2' }]);
  assert.equal(all.applied.length, 1);
  assert.equal(all.bars[0].close, 50);
  // Before the first bar, a ratio of one, none at all: nothing to do.
  for (const splits of [[{ date: '2025-01-06', ratio: '2' }], [{ date: day, ratio: '1' }], [{ date: day, ratio: '' }], []]) {
    assert.equal(splitAdjusted(days, splits).bars, days);
  }
  assert.equal(isUnadjusted({ adjust: 'none' }), true);
  assert.equal(isUnadjusted({ adjust: 'qfq' }), false);
  // The last close in place of a quote: no fall of half on the day of the split.
  assert.equal(lastClose(payload(days.slice(0, 11), { adjust: 'none' }), [{ date: day, ratio: '2' }]).changePct, '-8.26');
  assert.equal(lastClose(payload(days.slice(0, 11), { adjust: 'qfq' }), [{ date: day, ratio: '2' }]).changePct, '-54.13', 'an adjusted series is never divided again');
});

test('a split keeps its ratio on the way from the ledger to the chart', () => {
  const split = { id: 's', kind: 'split', date: '2026-01-19', ticker: 'SHA:DEMO', account: '长持账户', ratio: '2' };
  assert.deepEqual(splitsOf(chartEvents(eventsOf([split], 'SHA:DEMO'))), [{ date: '2026-01-19', ratio: '2' }]);
});

test('requests that are only decoration go two at a time, and one given up leaves its place', async () => {
  const run = requestQueue(2);
  const started = [];
  const finish = {};
  const task = (name) => () => new Promise((resolve) => { started.push(name); finish[name] = () => resolve(name); });
  const gone = new AbortController();
  const answers = ['a', 'b', 'c', 'd'].map((name) => run(task(name), name === 'c' ? gone.signal : undefined).catch((error) => error.name));
  await new Promise(setImmediate);
  assert.deepEqual(started, ['a', 'b']);
  gone.abort();
  finish.a();
  await new Promise(setImmediate);
  assert.deepEqual(started, ['a', 'b', 'd'], 'c was given up before its turn');
  finish.b();
  finish.d();
  assert.deepEqual(await Promise.all(answers), ['a', 'b', 'AbortError', 'd']);
  await assert.rejects(run(async () => { throw new Error('refused'); }), /refused/);
  assert.equal(await run(async () => 'next'), 'next', 'a failure frees its place');
});

test('trades stand on their own day; several on one side merge, days without a bar are counted, earlier ones are not', () => {
  const view = candleView(weekdays(10), 5);   // 2026-01-12 … 16
  const trade = (id, date, side = 'buy', estimated = false) => ({ id, date, side, account: '长持账户', quantity: '100', price: '9.9', estimated });
  const { marks, missing } = placeTrades([
    trade('late', '2026-01-19'), trade('a', '2026-01-14'), trade('b', '2026-01-14', 'buy', true), trade('c', '2026-01-14', 'sell'), trade('old', '2026-01-06'),
    trade('weekend', '2026-01-17', 'buy', true), trade('guess', '2026-01-13', 'sell', true),
  ], view);
  assert.deepEqual(marks.map((mark) => [mark.index, mark.side, mark.trades.map((item) => item.id), mark.estimated]), [
    [1, 'sell', ['guess'], true], [2, 'buy', ['a', 'b'], false], [2, 'sell', ['c'], false],
  ]);
  assert.deepEqual(missing.map((item) => item.id), ['weekend', 'late']);
  const events = placeEvents([{ id: 'd', date: '2026-01-10', kind: 'dividend', text: '' }, { id: 'e', date: '2026-01-15', kind: 'split', text: '' }, { id: 'f', date: '2026-01-19', kind: 'split', text: '' }], view);
  assert.deepEqual(events.map((item) => item.index), [3, 4], 'one after the last bar stands at it; one before the period is not shown');
  const weekly = candleView(weekdays(10), 10, { weekly: true });
  assert.deepEqual(placeTrades([trade('a', '2026-01-14'), trade('b', '2026-01-16')], weekly).marks.map((mark) => [mark.index, mark.trades.length]), [[1, 2]]);
});

test('levels near the candles are lines, the far ones a note at the edge, and names do not overlap', () => {
  const view = candleView(weekdays(40).map((item) => ({ ...item, high: 110, low: 90, open: 100, close: 100 })), 20);
  const level = (id, price, low) => ({ id, group: 'plan', name: id, text: '', price, low });
  const scale = priceScale(view, { averages: true, levels: [level('near', 112), level('far', 200), level('under', 20), level('band', 96, 94)] });
  assert.deepEqual(scale.drawn.map((item) => item.id), ['near', 'band']);
  assert.deepEqual(scale.above.map((item) => item.id), ['far']);
  assert.deepEqual(scale.below.map((item) => item.id), ['under']);
  assert.ok(scale.axis.max >= 112 && scale.axis.max < 130 && scale.axis.min <= 90 && scale.axis.min > 70, 'a far level does not flatten the candles');
  assert.equal(priceScale(candleView([], 5)), null);
  assert.deepEqual(spreadLabels([50, 52, 100], 15, 0, 200), [50, 65, 100]);
  assert.deepEqual(spreadLabels([198, 199], 15, 0, 200), [185, 200]);
  assert.deepEqual(spreadLabels([52, 50], 15, 0, 200), [65, 50], 'in the order of the heights, whatever the order given');
});

test('the names on the price axis cover neither the tag of the last price nor each other', () => {
  const tag = { at: 100, size: 18 };
  assert.deepEqual(axisNames([30, 160], 16, tag, 8, 200), [30, 160], 'with room each stands at its line');
  assert.deepEqual(axisNames([98, 103], 16, tag, 8, 200), [83, 117], 'beside the tag, each on its own side');
  assert.deepEqual(axisNames([0], 16, tag, 8, 200), [8], 'inside the plot');
  // The last price is at the lower edge: there is no room under it.
  assert.deepEqual(axisNames([195], 16, { at: 190, size: 18 }, 8, 200), [173]);
  for (const last of [9, 40, 100, 185]) {
    for (const heights of [[last], [last - 2, last + 2], [last, last, last, last], [0, 0, 200, 200], [90, 95, 100, 105, 110]]) {
      const at = axisNames(heights, 16, { at: last, size: 18 }, 8, 200).sort((a, b) => a - b);
      assert.ok(at.every((middle) => middle >= 8 && middle <= 200 && Math.abs(middle - last) >= 17), `${heights} at ${last}: ${at}`);
      assert.ok(at.every((middle, index) => index === 0 || middle - at[index - 1] >= 16), `${heights} at ${last}: ${at}`);
    }
  }
});

test('every edge of a candle is on a device pixel, and the unfinished one is an outline', () => {
  const bars = weekdays(66).map((item, index) => ({ ...item, open: 10 + index / 7, close: 10 + index / 5, high: 26, low: 9, volume: 1 + index }));
  const view = candleView(bars, 66, { provisional: true });
  for (const [ratio, width] of [[1, 1077.4], [2, 266.3], [3, 311.7]]) {
    const y = yScale({ min: 5, max: 30 }, 300);
    const paths = candlePaths(view, { width, y, stripTop: 320, stripHeight: 60, ratio });
    for (const shape of [paths.candles.up, paths.volume.up]) {
      for (const [, x, top] of shape.matchAll(/M([\d.]+) ([\d.]+)/g)) {
        for (const at of [x, top]) assert.ok(Math.abs(at * ratio - Math.round(at * ratio)) < 0.01, `${at} at ${ratio} device pixels`);
      }
    }
    assert.ok(paths.bodyWidth >= 1 && paths.bodyWidth <= width / 66, 'a body fits its day');
    assert.equal((paths.bodyWidth * ratio - Math.floor(ratio)) % 2, 0, 'the wick stands in the middle');
    assert.equal(paths.open.tone, 'up');
    assert.ok(paths.open.body && paths.open.wick && paths.open.column);
    assert.equal(paths.peak, 66);
  }
  const axis = { min: 5, max: 30 };
  assert.equal(Math.round(priceAt(axis, 300, yScale(axis, 300)(17.3)) * 1000), 17300, 'the price under the mouse is the inverse of the scale');
});

test('what is drawn is remembered, and a damaged memory is the default', () => {
  assert.deepEqual(parsePrefs('{"range":"1y","hidden":["cost","nonsense"]}'), { range: '1y', hidden: ['cost'] });
  for (const text of [null, '', '{', '[]', '{"range":"9y","hidden":3}']) assert.deepEqual(parsePrefs(text), { range: null, hidden: [] }, String(text));
});

// -- the stock page -----------------------------------------------------------------------------------

test('an address names a listing or a known index, in any case; anything else leads to the search', () => {
  assert.equal(stockTicker('nyse:sample.b'), 'NYSE:SAMPLE.B');
  for (const spelling of [' HKG:700 ', 'HKG:0700', 'hkg:00700']) assert.equal(stockTicker(spelling), 'HKG:00700', 'one page for one listing');
  assert.equal(stockTicker('NYSE:BRK-B'), 'NYSE:BRK.B');
  assert.equal(stockTicker('SHA:LX6101'), 'SHA:LX6101');
  assert.equal(stockTicker('IDX:SPX'), 'IDX:SPX');
  for (const text of ['', null, 'abc', 'SHA:', 'BSE:430047', 'IDX:NOPE', 'SHA:600519/..', 'SHA:<b>']) assert.equal(stockTicker(text), null, String(text));
});

const LEDGER = [
  { id: 'o1', kind: 'opening', date: '2026-09-01', account: '长持账户', _sequence: 1, positions: [{ ticker: 'HKG:00700', quantity: '100', cost_price: '300.123456' }, { ticker: 'SHA:DEMO', quantity: '5', cost_price: '1' }] },
  { id: 'b1', kind: 'buy', date: '2026-09-15', account: '长持账户', ticker: 'HKG:700', name: '示例', quantity: '1200', price: '388.4', fee: '5.00', currency: 'HKD', _sequence: 2 },
  { id: 'b2', kind: 'buy', date: '2026-09-16', account: '长持账户', ticker: 'HKG:00700', quantity: '1', price: '1', fee: '0', currency: 'HKD', _sequence: 3 },
  { id: 'r2', kind: 'reverse', date: '2026-09-16', account: '长持账户', target_id: 'b2', _sequence: 4 },
  { id: 's1', kind: 'sell', date: '2026-10-08', account: '波段账户', ticker: 'HKG:0700', quantity: '200', price: '401.6', fee: '3', currency: 'HKD', _sequence: 5 },
  { id: 'd1', kind: 'dividend', date: '2026-10-20', account: '长持账户', ticker: 'HKG:00700', amount: '340', currency: 'HKD', _sequence: 6 },
  { id: 'p1', kind: 'split', date: '2026-10-21', account: '长持账户', ticker: 'HKG:00700', ratio: '2', _sequence: 7 },
  { id: 'x1', kind: 'buy', date: '2026-09-15', account: '长持账户', ticker: 'SHA:DEMO', quantity: '9', price: '9', currency: 'CNY', _sequence: 8 },
];

test('the owner\'s trades are found in any spelling of the ticker, on their day, at the real price; reversed ones are not', () => {
  for (const ticker of ['HKG:700', 'HKG:00700']) {
    const trades = ledgerTrades(eventsOf(LEDGER, ticker));
    assert.deepEqual(trades.map(({ date, side, quantity, price, account }) => [date, side, quantity, price, account]), [
      ['2026-09-15', 'buy', '1200', '388.4', '长持账户'], ['2026-10-08', 'sell', '200', '401.6', '波段账户'],
    ], ticker);
    assert.equal(reversedCount(LEDGER, ticker), 1);
    assert.deepEqual(chartEvents(eventsOf(LEDGER, ticker)).map((event) => [event.kind, event.text]), [
      ['dividend', '分红 HK$340.00 · 长持账户'], ['split', '拆股/送转 每 1 股变 2 股 · 长持账户'],
    ]);
  }
  assert.deepEqual(eventsOf(undefined, 'SHA:DEMO'), []);
  // From the review only what the ledger does not have: the trades read from snapshots.
  const review = [
    { date: '2026-05-06', account: '长持账户', side: 'buy', quantity: '100', price: '10.5', event_id: null }, { date: '2026-09-15', account: '长持账户', side: 'buy', quantity: '1200', price: '388.4', event_id: 'b1' },
  ];
  assert.deepEqual(snapshotTrades(review).map((trade) => [trade.date, trade.estimated]), [['2026-05-06', true]]);
});

test('the record has trades, dividends, splits, the opening holding and notes, newest first', () => {
  const notes = [{ id: 'n1', ticker: 'HKG:700', created_at: '2026-10-08T21:00:00+08:00', thesis: '虚构笔记', invalidation: '跌破 300', review_on: '2026-12-01' }, { id: 'n2', ticker: 'SHA:DEMO', created_at: '2026-10-08T21:00:00+08:00', thesis: 'x' }];
  const rows = stockRecords(eventsOf(LEDGER, 'HKG:00700'), LEDGER.filter((event) => event.kind === 'opening'), notes, 'HKG:00700', (event) => eventCash(event));
  assert.deepEqual(rows.map((row) => [row.date, row.label]), [
    ['2026-10-21', '拆股/送转'], ['2026-10-20', '分红'], ['2026-10-08', '笔记'], ['2026-10-08', '卖出'], ['2026-09-15', '买入'], ['2026-09-01', '期初持仓'],
  ]);
  assert.equal(rows[4].detail.text, '1,200 股 @ 388.400 · 费用 HK$5.00');
  assert.equal(rows[4].amount, '-466085');
  assert.equal(rows[3].amount, '80317');
  assert.equal(rows[5].detail.text, '100 股 · 成本 HK$300.123');
  assert.match(rows[5].detail.full, /300\.123456/);
  assert.equal(rows[2].more, '不成立的条件：跌破 300 · 复盘 2026-12-01');
  // The trades the review lists are not listed a second time; one it does not know stays.
  const { rows: rest, dropped } = recordsBesides(rows, new Set([rows[3].id, rows[0].id]));
  assert.equal(dropped, 1);
  assert.deepEqual(rest.map((row) => row.label), ['拆股/送转', '分红', '笔记', '买入', '期初持仓'], 'only a trade is dropped, whatever else the ids name');
  assert.equal(recordsBesides(rows, new Set()).rows.length, rows.length, 'nothing is known of the review: every record');
});

test('levels: a cost per account, a plan\'s band, stop and target, price alerts; a plan\'s own alert is not drawn twice', () => {
  const held = [{ account: '长持账户', row: { ticker: 'HKG:00700', currency: 'HKD', cost_price: '309.3254' } }, { account: '波段账户', row: { ticker: 'HKG:00700', currency: 'HKD', cost_price: '300.6' } }];
  const plan = { id: 7, account: null, entry_low: '290', entry_high: '295.5', stop_price: '270', target_price: '350' };
  const rule = (id, kind, threshold, extra = {}) => ({ id, ticker: 'HKG:00700', kind, threshold, enabled: true, source: 'manual', ...extra });
  const levels = priceLevels('HKG:00700', held, [plan], [
    rule(1, 'stop_loss', '260'), rule(2, 'stop_loss', '270', { source: 'plan:7' }), rule(3, 'day_move', '5'), rule(4, 'target_price', '400', { enabled: false }), rule(5, 'target_price', '360', { source: 'plan:9' }),
  ]);
  assert.deepEqual(levels.map((level) => [level.group, level.name, level.text, level.price, level.low]), [
    ['cost', '长持账户成本', '309.325', 309.3254, undefined], ['cost', '波段账户成本', '300.600', 300.6, undefined],
    ['plan', '计划买入', '290.000–295.500', 295.5, 290], ['plan', '计划止损', '270.000', 270, undefined], ['plan', '计划目标', '350.000', 350, undefined],
    ['alert', '提醒', '≤ 260.000', 260, undefined], ['alert', '提醒', '≥ 360.000', 360, undefined],
  ]);
  assert.deepEqual(priceLevels('HKG:00700', [held[0], { ...held[0], account: '波段账户' }], [], []).map((level) => level.name), ['成本'], 'one line for one price');
  assert.deepEqual(priceLevels('HKG:00700', [{ account: 'a', row: { ...held[0].row, cost_price: null } }], [], []), []);
});

test('我的持仓 has one row per listing whichever accounts hold it; an unknown part leaves the sum unknown', () => {
  const row = (ticker, extra = {}) => ({ ticker, name: '示例', currency: 'HKD', quantity: '100', day_pnl: '10.5', total_pnl: '-3', weight_pct: '1.25', market_value: '900', change_pct: '1', ...extra });
  const accounts = [
    { name: '长持账户', positions: [row('HKG:700'), row('SHA:DEMO', { currency: 'CNY' })] },
    { name: '波段账户', positions: [row('HKG:00700', { quantity: '0.5', day_pnl: null })] },
  ];
  const stocks = heldStocks(accounts);
  assert.equal(stocks.length, 2);
  assert.deepEqual([stocks[0].accounts, stocks[0].quantity, stocks[0].dayPnl, stocks[0].totalPnl, stocks[0].weight], [['长持账户', '波段账户'], '100.5', null, '-6', '2.5']);
  assert.deepEqual(heldStocks(undefined), []);
  const held = holdingsOf(accounts, 'HKG:0700');
  assert.deepEqual(held.map((item) => item.account), ['长持账户', '波段账户']);
  assert.equal(heldTogether(held).quantity, '100.5');
  assert.equal(heldTogether(held).totalPnl.text, '-HK$6.00');
  assert.equal(heldTogether(held.slice(0, 1)), null);
  // Rounded once, after adding: 6.22664 + 1.55666 is 7.78 as on Today, not 6.23 + 1.56.
  const [exact] = heldStocks([
    { name: '长持账户', positions: [row('HKG:700', { weight_pct: '6.23', weight_pct_exact: '6.22664' })] },
    { name: '波段账户', positions: [row('HKG:00700', { weight_pct: '1.56', weight_pct_exact: '1.55666' })] },
  ]);
  assert.equal(fmtPct(exact.weight), '7.78%');
});

test('the watchlist by today\'s change: unknown changes last, the person\'s own order untouched', () => {
  const item = (ticker, change) => ({ ticker, quote: change === undefined ? null : { change_pct: change } });
  const items = [item('A', '1.2'), item('B', undefined), item('C', '-3'), item('D', '10.1'), item('E', null), item('F', '1.2')];
  const order = (kind) => orderWatchlist(items, kind).map((entry) => entry.ticker).join('');
  assert.equal(order('own'), 'ABCDEF');
  assert.equal(order('gainers'), 'DAFCBE');
  assert.equal(order('losers'), 'CAFDBE');
  assert.equal(items.map((entry) => entry.ticker).join(''), 'ABCDEF');
});

// -- review r3 ----------------------------------------------------------------------------------------

test('decimal strings are parsed as written: no exponent forms, no float round trip, bounded length', () => {
  for (const text of ['1e21', '1E-13', '1e-13', '-2.5e3', 'Infinity', 'NaN', '1'.repeat(80)]) {
    assert.equal(isDecimal(text), false, text);
    assert.equal(subtract(text, '0'), null, text);
    assert.equal(compare(text, '0'), null, text);
  }
  assert.equal(isDecimal(1e21), false, 'a number that prints with an exponent is not read');
  assert.equal(subtract('0.0000000000001', '0'), '0.0000000000001');
  assert.equal(percentChange('200', '200.01', 2), '0.01');
});


test('reordering keeps each item\'s order, so undoing a removal after a move restores what was on screen', () => {
  const items = [{ ticker: 'A', order: 0 }, { ticker: 'B', order: 1 }];
  const moved = moveItem(items, 'B', -1);
  assert.deepEqual(moved.items, [{ ticker: 'B', order: 0 }, { ticker: 'A', order: 1 }]);
  const removed = moved.items[0];
  const left = moved.items.filter((item) => item.ticker !== 'B');
  assert.deepEqual(restoreItem(left, removed, removed.order).map((item) => [item.ticker, item.order]), [['B', 0], ['A', 1]]);
});

test('rule counts go by the listing identity (the payload\'s when it has one); unknown counts are null', () => {
  const counts = ruleCounts([
    { ticker: 'NYSE:BRK.B', enabled: true, identity: 'NYSE:BRK.B' }, { ticker: 'NYSE:BRK-B', enabled: true },
    { ticker: 'SHA:DEMO', enabled: false },
  ]);
  assert.deepEqual(ruleCountFor(counts, { ticker: 'NYSE:BRK-B', identity: 'NYSE:BRK.B' }), 2);
  assert.equal(ruleCountFor(counts, { ticker: 'SHA:DEMO' }), 0, 'disabled rules are not counted');
  assert.equal(ruleCountFor(counts, { ticker: 'SHE:000001' }), 0);
  assert.equal(ruleCountFor(null, { ticker: 'SHA:DEMO' }), null, 'the rules request failed: not 0');
});

test('an index close from a weekday-only calendar keeps its amber estimate; each index says its source and time', () => {
  const [first] = stripItems([
    quoteObject('IDX:000001', '3312.45', '3295.3', 'closed', {
      estimated: true, estimated_reason: '交易日历只按工作日判断，收盘价未核实',
      quote: { source: 'eastmoney', quote_time: `${TODAY}T15:00:00+08:00`, fetched_at: `${TODAY}T15:01:00+08:00`, status: 'closed', reason: null, session_date: TODAY },
    }),
  ], TODAY);
  assert.equal(first.warn, true);
  assert.match(first.title, /未核实/);
  assert.match(first.meta, /15:00/);
  const [live] = stripItems([quoteObject('IDX:000001', '3312.45', '3295.3', 'live')], TODAY);
  assert.match(live.meta, /10:32:02/);
});

test('the stock page shows a holding with its cost rounded, the full value within reach, and marks an estimated weight', () => {
  const row = {
    ticker: 'SHA:DEMO', name: '示例宽基', currency: 'CNY', quantity: '1000', cost_price: '12.345679', price: '61.2', prev_close: '60.8',
    change_pct: '0.66', market_value: '61200', market_value_cny: '61200', day_pnl: '400', day_pnl_cny: '400', total_pnl: '48854.32',
    total_pnl_cny: '48854.32', total_pnl_pct: '395.72', weight_pct: '57.93',
    quote: { source: 'fake', quote_time: `${TODAY}T10:32:02+08:00`, fetched_at: null, status: 'live', reason: null, session_date: TODAY },
    estimated: false, estimated_reason: null,
  };
  const plain = positionView(row, 'complete');
  assert.equal(plain.cost.text, '¥12.346');
  assert.match(plain.cost.full, /12\.345679/);
  // An average cost that repeats ((cost + fees) ÷ quantity) keeps every digit in the full value.
  assert.match(positionView({ ...row, cost_price: '61.2166666666666666666666667' }, 'complete').cost.full, /61\.2166666666666666666666667/);
  assert.equal(plain.totalPnl.text, '+¥48,854.32');
  assert.equal(plain.weight, '57.93%');
  assert.equal(plain.weightEstimated, false);
  const fx = positionView(row, 'estimated', '汇率 USD：已过期');
  assert.equal(fx.weightEstimated, true, 'the total behind the weight is estimated');
  assert.match(fx.weightTitle, /USD/);
  assert.equal(positionView({ ...row, estimated: true, estimated_reason: '行情已过期' }, 'complete').weightEstimated, true);
  assert.equal(positionView({ ...row, weight_pct: null, cost_price: null }, 'complete').weight, '不可用');
  assert.deepEqual(positionView({ ...row, weight_pct: null, cost_price: null }, 'complete').cost, { text: '不可用' });
});

test('the search\'s keys are named as on this computer', () => {
  assert.equal(searchKeys('MacIntel'), '⌘K');
  assert.equal(searchKeys('iPad'), '⌘K');
  assert.equal(searchKeys('Linux x86_64'), 'Ctrl K');
  assert.equal(searchKeys('Win32'), 'Ctrl K');
  assert.equal(searchKeys(undefined), 'Ctrl K');
});

test('⌘K and / never take the focus from a field being typed in or an input method composing', () => {
  const key = (overrides) => ({ key: 'k', ctrlKey: true, metaKey: false, altKey: false, isComposing: false, keyCode: 75, target: null, ...overrides });
  const field = (tagName, extra = {}) => ({ tagName, isContentEditable: false, type: 'text', ...extra });
  assert.equal(searchShortcut(key({})), 'focus');
  assert.equal(searchShortcut(key({ target: field('INPUT') })), 'block', 'swallowed: no focus change, no browser shortcut, no blur-save');
  assert.equal(searchShortcut(key({ target: field('TEXTAREA') })), 'block');
  assert.equal(searchShortcut(key({ target: field('DIV', { isContentEditable: true }) })), 'block');
  assert.equal(searchShortcut(key({ target: field('INPUT', { type: 'checkbox' }) })), 'focus', 'a checkbox is not typed in');
  assert.equal(searchShortcut(key({ isComposing: true })), 'ignore');
  assert.equal(searchShortcut(key({ keyCode: 229 })), 'ignore');
  assert.equal(searchShortcut(key({ key: '/', ctrlKey: false, keyCode: 191 })), 'focus');
  assert.equal(searchShortcut(key({ key: '/', ctrlKey: false, target: field('INPUT') })), 'ignore');
  assert.equal(searchShortcut(key({ key: '/', ctrlKey: false, isComposing: true })), 'ignore');
  assert.equal(searchShortcut(key({ key: 'j' })), 'ignore');
});

// A quote is shown with the digits the backend sent: a $0.8437 holding against a $0.84 close is "$0.8437" and
// "+0.0037", never "$0.84" and "+0.00" (sub-dollar listings and Hong Kong penny stocks carry 3-4 places). The
// market's digits are a minimum (`exact`), not a rounding; a fixed `digits: 2` on a price is the same defect.
test('market pages and the stock page show a quote\'s price, change and close with every digit sent', async () => {
  const { readdirSync, readFileSync } = await import('node:fs');
  const { dirname, join, relative } = await import('node:path');
  const { fileURLToPath } = await import('node:url');
  const src = join(dirname(fileURLToPath(import.meta.url)), '..', 'src');
  const files = [];
  const walk = (dir) => {
    for (const entry of readdirSync(dir, { withFileTypes: true })) {
      const path = join(dir, entry.name);
      if (entry.isDirectory()) walk(path);
      else if (/\.tsx?$/.test(entry.name)) files.push(path);
    }
  };
  for (const dir of ['components/market', 'pages/market', 'features/market']) walk(join(src, dir));
  const offenders = [];
  for (const file of files) {
    readFileSync(file, 'utf8').split('\n').forEach((line, index) => {
      const where = `${relative(src, file)}:${index + 1}: ${line.trim()}`;
      // The definition itself is not a quote.
      if (/export function fmtTickerPrice|exact-ok:/.test(line)) return;
      for (const call of line.matchAll(/fmtTickerPrice\(([^()]|\([^()]*\))*\)/g)) {
        if (!/exact:\s*true/.test(call[0])) offenders.push(`${where} (fmtTickerPrice without exact)`);
      }
      if (/fmtNumber\([^)]*price[^)]*digits:\s*\d/.test(line) && !/exact:\s*true/.test(line)) offenders.push(`${where} (a price at fixed digits)`);
      if (/fmtPct\([^)]*change_?[pP]ct[^)]*\)/.test(line) && !/exact:\s*true/.test(line)) offenders.push(`${where} (a change rounded again)`);
    });
  }
  assert.deepEqual(offenders, []);
});
