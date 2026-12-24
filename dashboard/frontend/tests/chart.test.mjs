// Run from the repository root: node --experimental-strip-types --test "dashboard/frontend/tests/*.test.mjs"
// Chart geometry (src/lib/chart.ts): round axis marks, date marks, broken lines, the day under a pointer, bars.
import assert from 'node:assert/strict';
import test from 'node:test';
import {
  LIVE_NAME, areaPath, barFractions, crisp, dateTicks, deepestDay, drawdownArea, evenLabels, heatStep, indexAt, labelWidth, linePath, liveNameOver, loneDays, placedTicks, runs, stepAreaPath,
  stretches, stripColumns, valueAxis, xScale, yScale,
} from '../src/lib/chart.ts';
import { axisAmount, axisNumber, axisRatio } from '../src/lib/format.ts';

/** `count` weekdays from `from`, as the backend's daily rows. */
function weekdays(from, count) {
  const out = [];
  const day = new Date(`${from}T00:00:00Z`);
  while (out.length < count) {
    if (day.getUTCDay() % 6 !== 0) out.push(day.toISOString().slice(0, 10));
    day.setUTCDate(day.getUTCDate() + 1);
  }
  return out;
}

test('the value axis has 3 or 4 round ticks inside its range, for any size of numbers', () => {
  const cases = [
    [0, 1], [0.97, 1.31], [-0.2068, 0.1142], [1180000, 1642000], [-3, 3], [99.7, 100.4], [12.01, 12.02], [-48216, -120], [0, 97],
    [1e-6, 3e-6], [2e9, 7.3e9], [-1, 1000], [0.0001, 0.00035],
  ];
  for (let k = 0; k < 400; k += 1) {
    const low = Math.sin(k * 12.9898) * 10 ** (k % 7);
    cases.push([low, low + Math.abs(Math.cos(k * 78.233)) * 10 ** ((k * 3) % 7) + 1e-3]);
  }
  for (const [low, high] of cases) {
    const axis = valueAxis([low, null, high]);
    const name = `${low}…${high}: ${axis.ticks.join(' ')}`;
    assert.ok(axis.ticks.length === 3 || axis.ticks.length === 4, name);
    assert.ok(axis.min <= low && axis.max >= high, `${name} covers the values`);
    for (const tick of axis.ticks) assert.ok(tick >= axis.min - 1e-9 * Math.abs(tick) && tick <= axis.max + 1e-9 * Math.abs(tick), name);
    const steps = axis.ticks.slice(1).map((tick, i) => tick - axis.ticks[i]);
    for (const step of steps) assert.ok(Math.abs(step - steps[0]) <= steps[0] * 1e-6, `${name}: even steps`);
    const lead = Number(steps[0].toExponential(6).slice(0, 8));
    assert.ok([1, 2, 2.5, 4, 5].some((round) => Math.abs(lead - round) < 1e-5), `${name}: a round step (${lead})`);
  }
  assert.deepEqual(valueAxis([-0.17, 0.1]).ticks, [-0.1, 0, 0.1], 'no binary dust, no -0');
});

test('a flat series sits in the middle, all zero shows only the 0 line, nothing at all has no axis', () => {
  const flat = valueAxis([1.0325, 1.0325, null, 1.0325]);
  assert.ok(flat.min < 1.0325 && flat.max > 1.0325);
  assert.ok(Math.abs((flat.max - 1.0325) - (1.0325 - flat.min)) < (flat.max - flat.min) * 0.3, 'about the middle');
  assert.ok(flat.ticks.length >= 3);
  assert.deepEqual(valueAxis([0, 0]), { min: -1, max: 1, ticks: [0] });
  assert.equal(valueAxis([null, null]), null);
  assert.equal(valueAxis([]), null);
  assert.equal(valueAxis([NaN, Infinity]), null);
  assert.ok(valueAxis([5]).ticks.length >= 3, 'one point');
});

test('the baseline is always inside the axis, and ticks never share a label', () => {
  const axis = valueAxis([140, 150], { include: [156.2] });
  assert.ok(axis.max > 156.2);
  const whole = (value) => String(Math.round(value));
  const labelled = valueAxis([1.1, 2.3], { label: whole });
  assert.equal(new Set(labelled.ticks.map(whole)).size, labelled.ticks.length);
});

test('axis marks are short and share their decimals', () => {
  assert.deepEqual([0, 5000, 10000, 125e4, 1.2e8, -3e4].map(axisAmount), ['0', '5,000', '1万', '125万', '1.2亿', '-3万']);
  assert.deepEqual([-0.1, 0, 0.025].map((mark) => axisRatio(mark, { signed: true })), ['-10%', '0%', '+2.5%']);
  assert.equal(axisRatio(0.05), '5%');
  assert.deepEqual([0.98, 1, 3200].map(axisNumber), ['0.98', '1', '3,200']);
  assert.deepEqual(evenLabels(['0.96', '0.98', '1']), ['0.96', '0.98', '1.00']);
  assert.deepEqual(evenLabels(['0%', '+2.5%', '+5%']), ['0.0%', '+2.5%', '+5.0%']);
  assert.deepEqual(evenLabels(['0', '5,000', '1万', '1.5万']), ['0', '5,000', '1.0万', '1.5万']);
  assert.deepEqual(evenLabels(['低', '高']), ['低', '高'], 'text stays');
});

test('the room kept for axis labels is never less than they take (Noto Sans at 12 px)', () => {
  // Measured in Chromium.
  for (const [text, taken] of [['+10%', 31.1], ['-12.5%', 38.6], ['¥130万', 38.7], ['2026-01', 44.2]]) {
    assert.ok(labelWidth(text) >= taken && labelWidth(text) <= taken + 8, `${text}: ${labelWidth(text)}`);
  }
});

test('a value maps to pixels from the top; a 1 px line falls on a whole pixel', () => {
  const y = yScale({ min: 0, max: 10 }, 200);
  assert.deepEqual([y(0), y(5), y(10)], [200, 100, 0]);
  assert.deepEqual([crisp(10), crisp(10.4), crisp(10.6)], [10.5, 10.5, 10.5]);
});

test('date marks: month starts for long periods, days for short ones, never more than fit', () => {
  const year = weekdays('2025-10-20', 282);
  const marks = dateTicks(year, 6);
  assert.deepEqual(marks.map((mark) => mark.label), ['2026-01', '2026-04', '2026-07', '2026-10']);
  for (const mark of marks) {
    assert.equal(year[mark.index].slice(0, 7), mark.label);
    assert.notEqual(year[mark.index - 1].slice(0, 7), mark.label, 'the first day of its month');
  }
  assert.deepEqual(dateTicks(weekdays('2026-01-02', 200), 6).map((mark) => mark.label),
    ['2026-01', '2026-03', '2026-05', '2026-07', '2026-09'], 'a period that starts with the month counts it');
  const quarter = weekdays('2026-09-14', 45);
  const short = dateTicks(quarter, 6);
  assert.equal(short.length, 6);
  assert.equal(short[0].index, 0);
  assert.equal(short[5].index, 44);
  assert.match(short[0].label, /^09-14$/);
  for (let count = 1; count <= 1300; count += 13) {
    for (const max of [2, 3, 4, 6, 20]) {
      const ticks = dateTicks(weekdays('2021-03-10', count), max);
      assert.ok(ticks.length >= 1 && ticks.length <= Math.min(6, max), `${count} days, room for ${max}: ${ticks.length}`);
      assert.equal(new Set(ticks.map((tick) => tick.label)).size, ticks.length, `${count} days: no label twice`);
      if (count > 80 && max >= 4) assert.ok(ticks.length >= 3, `${count} days: ${ticks.map((tick) => tick.label)}`);
    }
  }
  // On a narrow chart a label that starts at the edge takes its whole width to the right: the next one may not touch it.
  const phone = weekdays('2026-01-05', 250);
  for (const width of [280, 300, 330, 390]) {
    const x = xScale(phone.length, width);
    const drawn = placedTicks(dateTicks(phone, Math.max(2, Math.floor(width / 68))), x, width + 50);
    const spans = drawn.map((tick) => [tick.x - labelWidth(tick.label) * { start: 0, middle: 0.5, end: 1 }[tick.anchor], labelWidth(tick.label)]);
    assert.ok(drawn.length >= 2, `${width}`);
    spans.slice(1).forEach(([left], index) => assert.ok(left >= spans[index][0] + spans[index][1] + 3, `${width}: ${drawn.map((tick) => tick.label)}`));
  }
  const crowded = placedTicks([0, 60, 130, 200].map((index) => ({ index, label: '2026-01' })), (index) => index, 260);
  assert.deepEqual(crowded.map((tick) => tick.index), [60, 130, 200], 'the label at the edge gives way, the even ones stay');
  assert.equal(placedTicks([{ index: 0, label: '2026-11-17' }], () => 5, 300, true)[0].anchor, 'middle');
  assert.deepEqual(dateTicks(['2026-11-17'], 6), [{ index: 0, label: '2026-11-17' }]);
  assert.deepEqual(dateTicks([], 6), []);
  // Steps that are no dates keep their own names.
  assert.deepEqual(dateTicks(['5', '10', '20', '40', '60'], 6).map((mark) => mark.label), ['5', '10', '20', '40', '60']);
});

test('the day under a pointer: nearest day on a line, the slot of a candle, clamped at both ends', () => {
  assert.deepEqual([-20, 0, 24, 26, 100, 480].map((x) => indexAt(3, 100, x)), [0, 0, 0, 1, 2, 2]);
  assert.deepEqual([0, 33, 34, 66, 67, 100, 140].map((x) => indexAt(3, 100, x, { band: true })), [0, 0, 1, 1, 2, 2, 2]);
  assert.equal(indexAt(1, 100, 80), 0);
  assert.equal(indexAt(5, 0, 10), 0);
  const line = xScale(3, 100);
  const band = xScale(4, 100, { band: true });
  assert.deepEqual([line(0), line(1), line(2)], [0, 50, 100]);
  assert.deepEqual([band(0), band(3)], [12.5, 87.5]);
  assert.equal(xScale(1, 100)(0), 50, 'a single day sits in the middle');
  for (let index = 0; index < 50; index += 1) {
    assert.equal(indexAt(50, 777, xScale(50, 777)(index)), index);
    assert.equal(indexAt(50, 777, xScale(50, 777, { band: true })(index), { band: true }), index);
  }
});

test('a missing day breaks the line and the area; a day on its own becomes a dot', () => {
  const values = [1, 2, null, 3, null, null, 4, 5];
  const x = (index) => index * 10;
  const y = (value) => 100 - value * 10;
  assert.deepEqual(runs(values), [[0, 1], [3, 3], [6, 7]]);
  assert.deepEqual(loneDays(values), [3]);
  assert.equal(linePath(values, x, y), 'M0 90L10 80M30 70M60 60L70 50');
  assert.equal(areaPath(values, x, y, 100), 'M0 100L0 90L10 80L10 100ZM60 100L60 60L70 50L70 100Z');
  assert.equal(linePath([null, null], x, y), '');
  assert.deepEqual(runs([NaN, 1]), [[1, 1]], 'NaN is a gap');
});

test('a quantity is drawn as level steps that stay inside the plot', () => {
  assert.equal(stepAreaPath([2, 4], 100, (value) => 10 - value, 10), 'M0 10L0 8L50 8L50 6L100 6L100 10Z');
  assert.equal(stepAreaPath([null, 4, null], 100, (value) => 10 - value, 10), 'M25 10L25 6L75 6L75 10Z');
});

test('the drawdown hangs from 0 with the deepest day at the bottom; none means nothing to draw', () => {
  const drop = drawdownArea([0, -0.1, -0.2, -0.05, null], 80, 40);
  assert.equal(drop.index, 2);
  assert.equal(drop.value, -0.2);
  assert.equal(drop.line, 'M0 0L20 20L40 40L60 10');
  assert.equal(drop.area, 'M0 0L0 0L20 20L40 40L60 10L60 0Z');
  assert.equal(deepestDay([0, -0.1, -0.2, null, -0.05]), 2, 'known before the width is');
  assert.equal(deepestDay([0, null, 0.1]), null);
  assert.equal(drawdownArea([0, 0, null], 80, 40), null);
  assert.equal(drawdownArea([], 80, 40), null);
  assert.equal(drawdownArea([0, -0.1], 0, 40), null);
});

test('the word beside the live ring stays inside the plot and off the line where it can', () => {
  const box = { top: 0, floor: 160 };
  const over = (live, end) => liveNameOver({ live, end, ...box });
  assert.equal(over(80, 100), true, 'the line comes from below: the word is over the ring');
  assert.equal(over(80, 60), false, 'it comes from above: under it');
  assert.equal(over(150, 60), true, 'near the lower edge there is no room under it');
  assert.equal(over(10, 100), false, 'near the upper edge none over it');
  // Wherever the ring is, the letters (12 px over the base line, a few under it) are inside.
  for (let live = 0; live <= 160; live += 1) {
    for (const end of [0, 80, 160]) {
      const base = live + (over(live, end) ? LIVE_NAME.over : LIVE_NAME.under);
      assert.ok(base - 12 >= 0 && base + 4 <= 160, `${live} from ${end}: ${base}`);
    }
  }
});

test('neighbouring marked days join into one stretch', () => {
  assert.deepEqual(stretches([5, 3, 4, 9, 4]), [[3, 5], [9, 9]]);
  assert.deepEqual(stretches([]), []);
});

test('bars: signed ones share the largest size, parts of a whole ignore negative items', () => {
  assert.deepEqual(barFractions([-50, 25, 0, null], 'signed'), [1, 0.5, 0, null]);
  assert.deepEqual(barFractions([0, null], 'signed'), [0, null]);
  // A debt of 30 has no bar and leaves the shares of the others what they are without it.
  assert.deepEqual(barFractions([60, 30, 10, -30, null], 'share'), [0.6, 0.3, 0.1, null, null]);
  assert.deepEqual(barFractions([60, 30, 10], 'share'), [0.6, 0.3, 0.1]);
  assert.deepEqual(barFractions([-1, -2], 'share'), [null, null]);
  // One scale for several lists; nothing grows past the space for it.
  assert.deepEqual(barFractions([-50, 25, 400], 'signed', 200), [0.25, 0.125, 1]);
  assert.deepEqual(barFractions([50, -10], 'share', 200), [0.25, null]);
  assert.deepEqual(barFractions([-50, 25], 'signed', 0), [1, 0.5]);
});

test('heatmap steps: under 1%, 3%, 6%, and above, by size; zero and unknown have none', () => {
  assert.deepEqual([0.0099, 0.01, -0.0299, 0.03, -0.0599, 0.06, -0.4].map(heatStep), [1, 2, 2, 3, 3, 4, 4]);
  assert.deepEqual([0, null, NaN].map(heatStep), [0, 0, 0]);
});

test('a strip of figures picks the columns that leave the fewest holes', () => {
  assert.equal(stripColumns(6, [3, 4]), 3);
  assert.equal(stripColumns(4, [3, 4]), 4);
  assert.equal(stripColumns(7, [3, 4]), 4);
  assert.equal(stripColumns(8, [3, 4, 5, 6]), 4);
  assert.equal(stripColumns(10, [3, 4, 5, 6]), 5);
  assert.equal(stripColumns(5, [5]), 5);
});
