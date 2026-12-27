// What the linked chart draws and reads out, without a browser: prices on one scale, lines as an index of the capital, the days in view,
// marks, a measured stretch, and the sizes of the panes.
import test from 'node:test';
import assert from 'node:assert/strict';
import { makeRun } from '../src/pages/dev/backtest3Run.ts';
import { examples } from '../src/pages/dev/backtest3Examples.ts';
import {
  asIndex, baseDay, bucketed, candlePoints, crowded, dayChange, dayTimes, drawsCandles, indexOn, linePoints, marksOf, measure, ownGroups, periodOf, periodViews,
  stepTrade, tradeAt, viewOfTrade, viewScale, volumeBucket, withoutRoom,
} from '../src/components/backtest/shared/chartData.ts';
import { MarksPrimitive } from '../src/components/backtest/shared/chartMarks.ts';
import { clearMarks, fromZero, named, wishFor } from '../src/components/backtest/shared/chartAxes.ts';
import { DATES, chartColors, faded, labelStrip, methodLine, paneSizes, paneTops, plotHeight } from '../src/components/backtest/shared/chartTheme.ts';

const near = (a, b, within, what = '') => assert.ok(Math.abs(a - b) <= within, `${what}: ${a} and ${b}`);
const run = makeRun({ years: 3, seed: 53 });
const { series } = run;
const last = series.dates.length - 1;
const small = examples['GET /runs/{id}?view=page'].result;

test('前复权 leaves today as it is and moves the past, 真实价格 leaves everything', () => {
  const scale = viewScale(small.series.factor, 'qfq');
  near(scale.at(-1), 1, 1e-12);
  // The day before a dividend of 28.00 on a close of 1,520.00: times (1520 - 28) / 1520.
  near(1520 * scale[2], 1492, 0.001, 'the close before the dividend');
  assert.deepEqual(viewScale(small.series.factor, 'traded'), [1, 1, 1, 1, 1]);
  const [candle] = candlePoints(dayTimes(small.series.dates), small.series, scale);
  near(candle.close, 1498 * scale[0], 1e-9);
  // The shape of a day stays: high over low by the same share.
  near(candle.high / candle.low, 1501 / 1488, 1e-12);
});

test('a day without a value is a gap, not a zero', () => {
  const halted = { ...small.series, close: [1498, null, 1520, 1500, 1525], open: [1490, null, 1511, 1494, 1530] };
  const times = dayTimes(halted.dates);
  assert.deepEqual(candlePoints(times, halted, viewScale(halted.factor, 'traded'))[1], { time: times[1] });
  assert.deepEqual(linePoints(times, [null, 5, null, 0, 1])[0], { time: times[0] });
  assert.equal(linePoints(times, [null, 5, null, 0, 1])[3].value, 0, 'a real zero is drawn');
  assert.deepEqual(asIndex([null, 500000, 550000], 500000), [null, 100, (550000 / 500000) * 100]);
  assert.equal(times[1] - times[0], 86400);
});

test('the change of a day is what a holder saw, over dividends and halts', () => {
  // 1,520.00 to 1,500.00 with a dividend of 28.00 on the way is a gain.
  near(dayChange(small.series, 3), 1500 / 1492 - 1, 1e-6);
  assert.equal(dayChange(small.series, 0), null, 'no day before');
  const halted = { ...small.series, close: [1498, null, null, 1500, 1525] };
  assert.equal(dayChange(halted, 1), null);
  near(dayChange(halted, 3), (1500 * small.series.factor[3]) / 1498 - 1, 1e-9, 'against the last close before the halt');
});

test('the periods show the days they name, and only those shorter than the whole', () => {
  const views = periodViews(series);
  assert.deepEqual(views.map(({ id }) => id), ['3m', '1y', 'all'], '3 years of a run of 3 years are 全部');
  const year = views.find(({ id }) => id === '1y').view;
  assert.ok(series.dates[year.from] <= '2025-12-24' && series.dates[year.from + 1] >= '2025-12-24', series.dates[year.from]);
  const all = views.at(-1).view;
  assert.ok(all.from <= baseDay(series) && baseDay(series) - all.from < 12, 'from the base day on, with a little air');
  assert.equal(all.to, last);
  for (const { id, view } of views) assert.equal(periodOf(series, view), id);
  assert.equal(periodOf(series, { from: 100, to: 300 }), null);
  assert.deepEqual(periodViews(makeRun({ years: 10, seed: 16 }).series).map(({ id }) => id), ['3m', '1y', '3y', '5y', 'all']);
  assert.deepEqual(periodViews({ ...series, dates: [] }), []);
  assert.equal(indexOn(series.dates, '1990-01-01'), 0);
  assert.equal(indexOn(series.dates, '2099-01-01'), series.dates.length);
  assert.equal(series.dates[indexOn(series.dates, series.dates[77])], series.dates[77]);
});

test('candles need two pixels a day; volume columns are at least three pixels wide', () => {
  assert.deepEqual([drawsCandles(4.4), drawsCandles(2), drawsCandles(1.9)], [true, true, false]);
  assert.equal(volumeBucket(4), 1);
  for (const perDay of [1.5, 0.45, 0.1]) assert.ok(volumeBucket(perDay) * perDay >= 3, String(perDay));
  assert.deepEqual(bucketed([1, 3, null, 4, 10], 2), [2, 2, 4, 4, 10], 'the mean of the days that have one');
  assert.deepEqual(bucketed([null, null, 1], 2), [null, null, 1]);
  const values = [1, 2, 3];
  assert.equal(bucketed(values, 1), values);
});

test('every trade is marked on its days, purchases below the low and sales above the high', () => {
  const scale = viewScale(series.factor, 'qfq');
  const marks = marksOf(series, scale, run.trades, run.events, run.unfilled);
  const sells = run.trades.filter(({ sell_date }) => sell_date).length;
  const count = (kind) => marks.filter((mark) => mark.kind === kind).length;
  assert.deepEqual([count('buy'), count('sell'), count('event'), count('missed')], [run.trades.length, sells, run.events.filter(({ date }) => series.dates.includes(date)).length, run.unfilled.length]);
  for (const mark of marks) {
    const day = series.dates[mark.index];
    const trade = run.trades.find(({ no }) => no === mark.trade);
    if (mark.kind === 'buy') {
      assert.equal(day, trade.buy_date);
      near(mark.price, series.low[mark.index] * scale[mark.index], 1e-9);
    }
    if (mark.kind === 'sell') {
      assert.equal(day, trade.sell_date);
      near(mark.price, series.high[mark.index] * scale[mark.index], 1e-9);
    }
  }
  assert.deepEqual(marksOf(series, scale, [], [{ date: '1990-01-01' }]), [], 'a day outside the period has no mark');
  assert.equal(crowded(marks, { from: 0, to: last }, 1100), false);
  assert.equal(crowded(marks, { from: 0, to: last }, 200), true);
});

/** Trades of `length` days, one every `step` days, on a flat price. */
const often = (count, step, length = 2) => Array.from({ length: count }, (_, at) => [
  { kind: 'buy', index: at * step, price: 10, side: 'below', trade: at + 1 }, { kind: 'sell', index: at * step + length, price: 10, side: 'above', trade: at + 1 },
]).flat();

/** What the marks paint, on a canvas that only writes down: the triangles and the short lines, by layer. */
function painted(marks, state, perDay = 1) {
  const chart = { timeScale: () => ({ logicalToCoordinate: (index) => index * perDay }) };
  const primitive = new MarksPrimitive(chart, { priceToCoordinate: () => 100 }, { marks, colors: { accent: 'accent', warn: 'warn', event: 'event', surface: 'surface' }, small: false, ticks: new Set(), selected: null, ...state });
  return Object.fromEntries(primitive.paneViews().map((view) => {
    const found = { triangles: [], lines: [] };
    const context = { save() {}, restore() {}, beginPath() {}, moveTo(x) { this.x = x; }, lineTo() {}, closePath() {}, stroke() {}, fill() { found.triangles.push(this.x); }, fillRect(x) { found.lines.push(x + 0.5); } };
    view.renderer().draw({ useMediaCoordinateSpace: (draw) => draw({ context, mediaSize: { width: 1e6, height: 200 } }) });
    return [view.zOrder(), found];
  }));
}

test('many trades on a few pixels leave the price free, and none of them vanishes', () => {
  const marks = often(130, 19);
  const perDay = 1080 / 2470;
  const tight = withoutRoom(marks, perDay);
  const shown = marks.filter((mark) => !tight.has(mark));
  assert.ok(tight.size > 0 && shown.length > 0);
  for (const side of ['above', 'below']) {
    const days = shown.filter((mark) => mark.side === side).map(({ index }) => index);
    for (let at = 1; at < days.length; at += 1) assert.ok((days[at] - days[at - 1]) * perDay >= 11, `${side} ${days[at]}`);
  }
  // A trade is whole: both ends, or neither.
  for (const mark of marks) assert.equal(tight.has(mark), tight.has(marks.find((other) => other.trade === mark.trade && other !== mark)));
  // Every one of them is painted, all under the price.
  const { bottom, top } = painted(marks, { small: true, ticks: tight }, perDay);
  assert.deepEqual([bottom.triangles.length, bottom.lines.length, top.triangles.length, top.lines.length], [shown.length, tight.size, 0, 0]);
  assert.equal(bottom.triangles.length + bottom.lines.length, marks.length);
  // The trade that is looked at has its triangles, over everything.
  const chosen = [...tight][0].trade;
  const seen = painted(marks, { small: true, ticks: tight, selected: chosen }, perDay);
  assert.equal(seen.top.triangles.length, 2);
  assert.equal(seen.bottom.triangles.length + seen.bottom.lines.length, marks.length - 2);
  // Zoomed in, all of them are triangles, over the candles as before.
  assert.equal(withoutRoom(marks, 1080 / 250).size, 0);
  const near_ = painted(marks, {}, 4);
  assert.deepEqual([near_.top.triangles.length, near_.top.lines.length, near_.bottom.triangles.length], [marks.length, 0, 0]);
});

test('a few trades far apart keep their triangles, an order that was not filled gives way to a trade beside it', () => {
  assert.equal(withoutRoom(often(8, 300, 40), 0.44).size, 0);
  const missed = { kind: 'missed', index: 301, price: 10, side: 'below', trade: null };
  const event = { kind: 'event', index: 300, price: null, side: 'edge', trade: null };
  assert.deepEqual([...withoutRoom([event, missed, ...often(3, 300, 40)], 0.44)], [missed]);
});

test('trades are found by day, by the one before and after, and shown with room around them', () => {
  const { trades } = run;
  const day = (text) => indexOn(series.dates, text);
  assert.equal(stepTrade(trades, trades[3].buy_date, 1).no, 5);
  assert.equal(stepTrade(trades, trades[3].buy_date, -1).no, 3);
  assert.equal(stepTrade(trades, trades[0].buy_date, -1), null);
  assert.equal(stepTrade(trades, series.dates[last], 1), null);
  assert.equal(tradeAt(trades, series.dates, day(trades[2].buy_date) + 1, 2).no, 3);
  assert.equal(tradeAt(trades, series.dates, day(trades[2].sell_date), 0).no, 3);
  assert.equal(tradeAt([], series.dates, 100, 5), null);
  const view = viewOfTrade(trades[2], series.dates);
  assert.ok(view.from < day(trades[2].buy_date) && view.to > day(trades[2].sell_date));
  assert.ok(view.from >= 0 && view.to <= last);
  assert.equal(viewOfTrade({ buy_date: series.dates[last - 3], sell_date: null }, series.dates).to, last);
});

test('a measured stretch says what the stock and each line did between two closes', () => {
  const measured = measure(small.series, 1, 4);
  assert.deepEqual([measured.from, measured.to, measured.sessions], ['2026-06-23', '2026-06-26', 3]);
  // With the dividend: 1,510.00 to 1,525.00 and 28.00 on the way.
  near(measured.stock, (1525 * small.series.factor[4]) / 1510 - 1, 1e-9);
  near(measured.strategy, small.series.equity[4] / small.series.equity[1] - 1, 1e-12);
  near(measured.hold, small.series.hold[4] / small.series.hold[1] - 1, 1e-12);
  assert.equal(measured.index, null, 'no index');
  assert.deepEqual(measure(small.series, 4, 1), measured, 'dragged to the left');
  // From the base to the end it is the result itself.
  near(measure(series, baseDay(series), last).strategy, run.core.strategy.total_return, run.trades.at(-1).open ? 0.004 : 2e-6, 'the whole period');
  near(measure(series, baseDay(series), last).hold, run.core.hold.total_return, 0.004, 'holding, but for the fees of selling at the end');
  assert.equal(measure(series, 0, last).strategy, null, 'before the start there was no net value');
  const bars = { dates: series.dates, open: series.open, high: series.high, low: series.low, close: series.close, volume: series.volume, factor: series.factor };
  assert.equal(measure(bars, 0, 10).strategy, null, 'bars without a run');
});

test('every pane keeps a row free for its label, and more than half of it for its line', () => {
  // The label is 16 px high and begins 3 px under the edge of its pane (above it, under a drawdown).
  for (const layout of ['result', 'start', 'data']) for (const phone of [false, true]) for (const { id, height } of paneSizes(layout, phone, true)) {
    if (id === 'price' || id === 'position') continue;
    assert.ok(labelStrip(height) * height >= 19, `${layout} ${phone} ${id}: the label lies on the line`);
    assert.ok(labelStrip(height) <= 0.5, `${layout} ${phone} ${id}: nothing left for the line`);
  }
});

test('an axis of returns has its marks at round steps from 0, and a logarithmic one keeps the values it can draw', () => {
  const plain = fromZero(false);
  assert.deepEqual(plain.line([100, null, 1500]), [0, null, 1400]);
  assert.equal(plain.at(100), 0);
  // The library picks 0, 500, 1000: the words are those of the net value behind them.
  const mark = (value) => (value < 0 ? '' : `${value - 100}%`);
  assert.deepEqual([0, 500, 1000].map(plain.said(mark)), ['0%', '500%', '1000%']);
  assert.equal(plain.said(mark)(-120), '', 'a net value cannot be below nothing');
  const log = fromZero(true);
  assert.deepEqual([log.at(100), log.line([100, 1500]), log.said(mark)(200)], [100, [100, 1500], '100%']);
});

test('the panes have the heights of the design and stand one under the other', () => {
  const desk = paneSizes('result', false, false);
  assert.deepEqual(desk.map(({ id, height }) => [id, height]), [['price', 218], ['net', 104], ['drawdown', 66], ['position', 32]]);
  assert.equal(plotHeight(desk), 218 + 104 + 66 + 32 + 3 + DATES);
  assert.deepEqual(paneTops(desk), [0, 219, 324, 391]);
  assert.deepEqual(paneSizes('result', false, true).map(({ id }) => id), ['price', 'own', 'net', 'drawdown', 'position'], 'RSI and the like under the price');
  assert.equal(plotHeight(paneSizes('result', true, false)), 180 + 80 + 60 + 30 + 3 + DATES);
  assert.deepEqual(paneSizes('data', false, false).map(({ id }) => id), ['price', 'volume']);
  const rsi = makeRun({ years: 1, seed: 16, rsi: true }).series;
  assert.equal(ownGroups(rsi).length, 1);
  assert.deepEqual(ownGroups(series), []);
});

test('the strategy alone has the accent among the lines, and every colour is a token', () => {
  assert.notEqual(methodLine(0).token, methodLine(1).token);
  assert.notEqual(methodLine(0).style, methodLine(1).style, 'told apart without their hue');
  for (let at = 0; at < 8; at += 1) assert.notEqual(methodLine(at).token, 'accent');
  assert.equal(faded('#86b4ea', 0.5), '#86b4ea80');
  assert.equal(faded('#86b4ea', 0), '#86b4ea00');
  const tokens = Object.fromEntries(['bg', 'surface', 'surface-2', 'surface-3', 'border', 'border-input', 'text', 'text-2', 'text-3', 'accent', 'accent-fg', 'up', 'down', 'warn', 'chart-2', 'chart-3'].map((name, at) => [name, `#0000${String(at + 10)}`]));
  const colors = chartColors(tokens);
  assert.equal(colors.up, tokens.up);
  assert.equal(colors.warn, tokens.warn);
  assert.ok(colors.volume.startsWith(tokens['border-input']));
});

// ---- what stands beside a chart (shared/chartAxes.ts)

test('a date is named only where it stands whole, and a single day only where there is room for its neighbours', () => {
  assert.equal(named(40, 'day', [10, 90]), true);
  assert.equal(named(9, 'day', [10, 90]), false, 'the edge would cut it in half');
  assert.equal(named(91, 'month', [10, 90]), false);
  assert.equal(named(40, 'day', [0, 484]), false, 'a year of months has no single day between them');
  assert.equal(named(40, 'month', [0, 484]), true);
  assert.equal(named(0, 'year', [-Infinity, Infinity]), true);
});

test('a value of the scale that would look out from under the label of a line is left out', () => {
  // One pixel for one unit, the last value at 100.
  const line = { options: () => ({ lastValueVisible: true }), dataByIndex: () => ({ value: 100 }), priceToCoordinate: (value) => value };
  const quiet = { ...line, options: () => ({ lastValueVisible: false }), dataByIndex: () => ({ value: 60 }) };
  const chart = { timeScale: () => ({ getVisibleLogicalRange: () => ({ from: 0, to: 50 }) }) };
  assert.deepEqual(clearMarks(chart, () => [line, quiet], String)([40, 60, 88, 100, 114, 120]), ['40', '60', '', '', '', '120']);
  assert.deepEqual(clearMarks(chart, () => [quiet], String)([60, 100]), ['60', '100']);
  assert.deepEqual(clearMarks(chart, () => [], String)([60]), ['60'], 'nothing is drawn yet');
});

test('beside the numbers a method acts on, the other marks of that axis keep clear', () => {
  const chart = { timeScale: () => ({ getVisibleLogicalRange: () => null }) };
  const rsi = { priceToCoordinate: (value) => 60 - value * 0.6, options: () => ({ lastValueVisible: false }) };
  assert.deepEqual(clearMarks(chart, () => [rsi], String, [30, 70])([0, 50, 100]), ['0', '', '100']);
  assert.deepEqual(clearMarks(chart, () => [rsi], String)([0, 50, 100]), ['0', '50', '100']);
});

test('a stretch that was asked for stands until a hand moves the chart', () => {
  const wish = wishFor();
  assert.deepEqual(wish.take({ from: 300, to: 484 }), { from: 300, to: 484 }, 'nothing asked for: what is in view');
  wish.set({ from: 0, to: 484 });
  assert.deepEqual(wish.take({ from: 300, to: 484 }), { from: 0, to: 484 }, 'the chart has no width yet');
  assert.deepEqual(wish.take({ from: 12, to: 484 }), { from: 0, to: 484 }, 'the chart became narrower later');
  wish.drop();
  assert.equal(wish.take(null), null, 'a hand on the chart comes first');
});
