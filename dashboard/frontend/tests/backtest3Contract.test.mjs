// The backtest API, schema 3: the committed fixture is the examples of the contract, and every run in it and every generated one adds up.
// These are the sums the contract promises (src/features/backtest/contract.ts), so the service's tests can use the same ones.
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync, statSync } from 'node:fs';
import { examples } from '../src/pages/dev/backtest3Examples.ts';
import { legacyRun, makeRun, snapshotOf, stillChecking, withoutTrades } from '../src/pages/dev/backtest3Run.ts';
import { FIXTURE, fixtureText } from './exportBacktest3.mjs';

const near = (a, b, within, what) => assert.ok(Math.abs(a - b) <= within, `${what}: ${a} and ${b}`);
const sum = (values) => values.reduce((total, value) => total + value, 0);
const known = (values) => values.filter((value) => value !== null);

test('the committed fixture is the examples of the contract', () => {
  assert.equal(readFileSync(FIXTURE, 'utf8'), fixtureText(), 'run: node --experimental-strip-types tests/exportBacktest3.mjs');
  assert.ok(statSync(FIXTURE).size < 300_000);
});

/** Everything the contract says about one finished run; `fills` false: the run holds no single fills to check. */
function addsUp(run, name) {
  const { series, trades, costs, core, events } = run;
  const { dates, window, capital } = series;
  const base = Math.max(0, window - 1);

  // One entry per session in every array.
  for (const key of ['open', 'high', 'low', 'close', 'volume', 'factor', 'share_factor', 'equity', 'hold', 'drawdown', 'hold_drawdown', 'position']) {
    assert.equal(series[key].length, dates.length, `${name}: ${key}`);
  }
  for (const key of ['same_exposure', 'index']) if (series[key]) assert.equal(series[key].length, dates.length, `${name}: ${key}`);
  for (const line of series.indicators) assert.equal(line.values.length, dates.length, `${name}: ${line.key}`);
  assert.ok(series.indicators.length <= 8, name);
  assert.deepEqual([...dates].sort(), dates, `${name}: days in order`);
  assert.equal(new Set(dates).size, dates.length, `${name}: each day once`);

  // Bars that can exist.
  dates.forEach((day, at) => {
    const [open, high, low, close] = ['open', 'high', 'low', 'close'].map((key) => series[key][at]);
    if (close === null) return assert.deepEqual([open, high, low], [null, null, null], `${name} ${day}: a halt has no prices`);
    assert.ok(low <= Math.min(open, close) && high >= Math.max(open, close), `${name} ${day}: ${[open, high, low, close]}`);
  });

  // Every line starts at the capital on the base day and has nothing before it.
  for (const key of ['equity', 'hold', 'same_exposure']) {
    if (!series[key]) continue;
    assert.ok(series[key].slice(0, base).every((value) => value === null), `${name}: ${key} before the base`);
    near(series[key][base], capital, 0.005, `${name}: ${key} at the base`);
  }

  // From the base on, the growth factor is the product of the events; so is the share factor. (Events of the warm-up are not listed.)
  assert.deepEqual([series.factor[0], series.share_factor[0]], [1, 1], name);
  let [growth, shares] = [series.factor[base], series.share_factor[base]];
  dates.forEach((day, at) => {
    if (at < base) return;
    for (const event of events.filter(({ date }) => date === day && at > base)) {
      growth /= event.price_factor;
      shares *= 1 + event.share_ratio;
    }
    near(series.factor[at], growth, 2e-7 * growth, `${name} ${day}: factor`);
    near(series.share_factor[at], shares, 2e-7 * shares, `${name} ${day}: share factor`);
  });

  // The drawdown is that of the net value.
  let top = capital;
  dates.forEach((day, at) => {
    const value = series.equity[at];
    if (value === null) return;
    top = Math.max(top, value);
    near(series.drawdown[at], value / top - 1, 2e-6, `${name} ${day}: drawdown`);
    assert.ok(series.position[at] >= 0 && series.position[at] <= 1.000001, `${name} ${day}: position`);
  });

  // The trades: each by itself, one after the other, and all of them against the final value.
  let running = 0;
  trades.forEach((trade, at) => {
    const label = `${name}, trade ${trade.no}`;
    assert.equal(trade.no, at + 1, label);
    near(trade.return, trade.pnl / trade.cost, 1e-6, `${label}: return`);
    assert.equal(trade.open, trade.sell_date === null, label);
    assert.ok(!trade.signal_date || trade.signal_date < trade.buy_date, `${label}: decided before it was bought`);
    assert.ok(dates.includes(trade.buy_date) && (trade.open || dates.includes(trade.sell_date)), `${label}: on days of the period`);
    if (at) assert.ok(trades[at - 1].sell_date <= trade.buy_date, `${label}: after the one before`);
    assert.ok(trade.mae === null || trade.mae <= 0, label);
    assert.ok(trade.mfe === null || trade.mfe >= 0, label);
    if (trade.open) return assert.equal(trade.running_total, null, label);
    running += trade.pnl;
    near(trade.running_total, running, 0.02, `${label}: running total`);
    // Flat to flat: what was bought, with the bonus shares of the events in between, was sold.
    const between = events.filter(({ date }) => date > trade.buy_date && date <= trade.sell_date);
    near(trade.sell_quantity, trade.buy_quantity * between.reduce((by, event) => by * (1 + event.share_ratio), 1), 1, `${label}: shares`);
    // The prices hold the slippage already, so they and the fees are the whole of it.
    const bought = trade.buy_price * trade.buy_quantity;
    const sold = trade.sell_price * trade.sell_quantity;
    // The costs that know the size of the order stand beside the prices.
    const beside = (trade.spread_cost ?? 0) + (trade.impact_cost ?? 0);
    if (trade.spread_cost !== undefined) near(trade.slippage, beside, 0.005, `${label}: the two costs`);
    near(trade.pnl, sold - bought - trade.fees - beside + trade.dividends - trade.dividend_tax, 0.02 + 1e-4 * trade.sell_quantity, `${label}: profit`);
  });
  // The last day still holds the shares of an open trade; the result takes off what selling them would cost.
  const left = trades.filter(({ open }) => open);
  assert.ok(left.length <= 1 && left.every((trade) => trade === trades.at(-1)), `${name}: at most the last trade is open`);
  const last = known(series.equity).at(-1);
  const { final_value: final } = core.strategy;
  near(final, last, 0.005, `${name}: the line ends at the figure of the table`);
  assert.equal(Boolean(series.end_note), left.length > 0, `${name}: shares held to the end are said at the chart`);
  near(capital + sum(trades.map(({ pnl }) => pnl)) + costs.interest, final, 0.02, `${name}: capital, profits and interest make the final value`);
  if (core.strategy.total_return !== null) near(core.strategy.total_return, final / capital - 1, 2e-6, `${name}: total return`);
  if (run.era === 'current') {
    near(core.hold.total_return, core.hold.final_value / capital - 1, 2e-6, `${name}: return of holding`);
    near(core.hold.final_value, known(series.hold).at(-1), 0.005, `${name}: the line of the holder ends at its figure too`);
  }
  if (core.strategy.max_drawdown !== null) near(core.strategy.max_drawdown, Math.min(...known(series.drawdown)), 2e-6, `${name}: deepest fall`);

  // Costs: the parts make the total, and the trades hold the same money.
  near(costs.total, costs.commission + costs.stamp_duty + costs.other_fees + costs.dividend_tax + costs.slippage, 0.005, `${name}: costs`);
  near(core.strategy.costs, costs.total, 0.005, `${name}: one total, in the table and in the tab`);
  near(sum(costs.parts.map(({ amount }) => amount)), costs.total, 0.005, `${name}: the parts`);
  assert.deepEqual(costs.parts.map(({ amount }) => amount), costs.parts.map(({ amount }) => amount).sort((a, b) => b - a), `${name}: the largest first`);
  near(core.strategy.fees, costs.commission + costs.stamp_duty + costs.other_fees, 0.005, `${name}: fees`);
  near(sum(trades.map(({ fees }) => fees)), core.strategy.fees, 0.02, `${name}: fees of the trades`);
  near(sum(trades.map(({ dividends }) => dividends)), costs.dividends, 0.02, `${name}: dividends of the trades`);
  near(sum(trades.map(({ slippage }) => slippage)), costs.slippage, 0.02, `${name}: slippage of the trades`);
  const closed = trades.filter(({ open }) => !open);
  assert.equal(core.strategy.closed_trades, closed.length, `${name}: closed trades`);
  if (closed.length && core.strategy.win_rate !== null) near(core.strategy.win_rate, closed.filter(({ pnl }) => pnl > 0).length / closed.length, 1e-6, `${name}: win rate`);

  // A value that is missing says why, and is null.
  for (const row of Object.values(core).filter(Boolean)) {
    for (const [key, reason] of Object.entries(row.missing)) {
      assert.equal(row[key], null, `${name}: ${row.label} ${key}`);
      assert.ok(reason, `${name}: ${row.label} ${key} has a reason`);
    }
  }
}

test('the example of a run adds up to the cent', () => {
  const run = examples['GET /runs/{id}?view=page'].result;
  addsUp(run, 'example');
  // Worked by hand: 300 shares at 1,500.00, sold at 1,530.00, with 28.00 a share in dividends and 20 % tax on them.
  const [trade] = run.trades;
  assert.equal(run.trades.length, 1);
  assert.equal(trade.fills, 2);
  near(trade.cost, trade.buy_price * trade.buy_quantity + 117, 0.005, 'the purchase fee is part of the cost');
  near(trade.dividends, 28 * trade.buy_quantity, 0.005, 'dividends');
  near(trade.dividend_tax, trade.dividends * 0.2, 0.005, 'tax');
  // The holder at the end: 300 shares at 1,525.00, less 114.38 commission, 228.75 stamp duty, 4.58 transfer fee and the same tax.
  near(run.core.hold.final_value, 515783 - 114.38 - 228.75 - 4.58 - 1680, 0.005, 'holding');
  // The later checks change nothing but themselves.
  const later = examples['GET /runs/{id}/trust'];
  for (const key of ['commission', 'stamp_duty', 'other_fees', 'dividend_tax', 'slippage', 'total', 'dividends', 'interest']) assert.equal(later.costs[key], run.costs[key], key);
  assert.equal(later.costs.by_slippage.find(({ times }) => times === 1).total_return, run.core.strategy.total_return, 'the set slippage gives the run itself');
  assert.deepEqual(later.trust.checks.map(({ id }) => id), run.trust.checks.map(({ id }) => id));
});

test('generated runs of 1, 3 and 10 years add up, whatever the seed', () => {
  for (const years of [1, 3, 10]) {
    for (const seed of [1, 7, 16, 53, 90]) addsUp(makeRun({ years, seed }), `${years} years, seed ${seed}`);
  }
  addsUp(makeRun({ years: 3, seed: 5, rsi: true, capital: 1_000_000, fast: 20, slow: 60 }), 'other settings');
  for (const seed of [7, 53]) {
    for (const costTimes of [1, 2]) {
      const run = makeRun({ years: 3, seed, capital: 80_000_000, costModel: 'size', costTimes });
      addsUp(run, `size x ${costTimes}, seed ${seed}`);
      assert.equal(run.costs.by_slippage.find(({ times }) => times === costTimes).total_return, run.core.strategy.total_return, 'the run itself is one of its bars');
    }
    addsUp(makeRun({ years: 3, seed, costModel: 'none' }), `none, seed ${seed}`);
  }
  const { trades, series } = makeRun({ years: 3, seed: 53, costModel: 'size' });
  const open = (day) => series.open[series.dates.indexOf(day)];
  for (const trade of trades) assert.deepEqual([trade.buy_price, trade.sell_price], [open(trade.buy_date), open(trade.sell_date)], 'filled at a price that was traded');
});

test('the same seed gives the same run, another one another', () => {
  assert.equal(JSON.stringify(makeRun({ years: 3, seed: 53 })), JSON.stringify(makeRun({ years: 3, seed: 53 })));
  assert.notEqual(JSON.stringify(makeRun({ years: 3, seed: 53 }).series.close), JSON.stringify(makeRun({ years: 3, seed: 54 }).series.close));
});

test('the runs of the gallery look like real ones', () => {
  const [three, ten] = [makeRun({ years: 3, seed: 53 }), makeRun({ years: 10, seed: 16 })];
  const days = ({ series }) => series.dates.length - series.window;
  assert.ok(days(three) > 700 && days(three) < 760, String(days(three)));
  assert.ok(days(ten) > 2350 && days(ten) < 2550, String(days(ten)));
  assert.ok(three.trades.length >= 10 && ten.trades.length >= 30);
  assert.ok(ten.events.length >= 8, 'a dividend every year');
  for (const run of [three, ten]) assert.ok(Math.abs(run.core.strategy.total_return) < 1.5, String(run.core.strategy.total_return));
});

test('the states of a run keep to the contract', () => {
  const run = makeRun({ years: 3, seed: 53 });
  const checking = stillChecking(run, 3, 12);
  assert.equal(checking.trust.verdict, 'running');
  assert.ok(checking.trust.checks.some(({ status }) => status === 'running'));
  assert.equal(checking.costs.by_slippage, null);
  const none = withoutTrades(run);
  addsUp(none, 'without trades');
  assert.equal(none.core.strategy.total_return, null, 'no trades: no return, not 0');
  assert.ok(none.conditions.some(({ true_days }) => true_days === 0));
  const legacy = legacyRun(run);
  assert.equal(legacy.era, 'legacy');
  assert.equal(legacy.trust.verdict, 'bad');
  const shown = snapshotOf(run, { status: 'running', result: null });
  assert.equal(shown.result, null);
  assert.equal(shown.run_id, run.run_id);
});

test('the other examples agree with each other', () => {
  const library = examples['GET /strategies/library'];
  assert.ok(library.items.some(({ problem }) => problem), 'one that cannot run is listed with its reason');
  assert.equal(new Set(library.items.map(({ id }) => id)).size, library.items.length);
  const preflight = examples['POST /runs/preflight'];
  assert.equal(preflight.ready, !preflight.notes.some(({ status }) => status === 'bad'));
  const overlay = examples['GET /history/overlay'];
  for (const run of overlay.runs) assert.equal(run.net.length, run.dates.length, run.run_id);
  for (const { key, values } of overlay.differences) assert.equal(values.length, overlay.runs.length, key);
  const [row] = examples['GET /history'].runs;
  assert.ok(row.spark.length <= 40);
  near(row.spark.at(-1) - 1, row.total_return, 1e-6, 'the small curve ends at the return');
  const failed = examples['GET /runs/{id}  (failed)'];
  assert.equal(failed.result, null);
  assert.ok(failed.problem.line && failed.error.code === 'strategy');
});
