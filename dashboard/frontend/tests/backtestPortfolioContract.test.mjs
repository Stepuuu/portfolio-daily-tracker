// Several stocks in one account: the committed fixture is the examples of the contract, and both results in it add up. These are the sums the
// contract promises (src/features/backtest/portfolio/contract.ts), so the service's tests can use the same ones.
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync, statSync } from 'node:fs';
import { examples } from '../src/pages/dev/backtestPortfolioExamples.ts';
import { FIXTURE, fixtureText } from './exportBacktestPortfolio.mjs';

const near = (a, b, within, what) => assert.ok(Math.abs(a - b) <= within, `${what}: ${a} and ${b}`);
const sum = (values) => values.reduce((total, value) => total + value, 0);
const snapshots = ['GET /portfolios/runs/{id}', 'GET /portfolios/runs/{id}  (mainland)'].map((route) => examples[route]);

test('the committed fixture is the examples of the contract', () => {
  assert.equal(readFileSync(FIXTURE, 'utf8'), fixtureText(), 'run: node --experimental-strip-types tests/exportBacktestPortfolio.mjs');
  assert.deepEqual(JSON.parse(fixtureText()), JSON.parse(JSON.stringify(examples)));
  assert.ok(statSync(FIXTURE).size < 200_000);
});

test('both results add up', () => {
  for (const { id, request, result } of snapshots) {
    const { core, series, stocks, fills, rebalances, costs, blocked, now } = result;
    const { dates, capital } = series;
    const tickers = stocks.map(({ ticker }) => ticker);
    assert.equal(result.id, id);
    assert.deepEqual(tickers, request.stocks.map(({ ticker }) => ticker), 'the order of the list');
    assert.deepEqual([...new Set(dates)].sort(), dates);

    // Every line has one value a day, begins with the capital and ends at the figure of the table.
    for (const [line, row] of [['equity', 'strategy'], ['hold', 'hold'], ['stock', 'stock'], ['same_exposure', 'same_exposure'], ['index', 'index']]) {
      assert.equal(series[line].length, dates.length, line);
      assert.equal(series[line][0], capital, line);
      near(series[line].at(-1), core[row].final_value, 0.005, line);
      near(core[row].total_return, core[row].final_value / capital - 1, 2e-6, line);
    }
    let top = capital;
    dates.forEach((day, at) => {
      top = Math.max(top, series.equity[at]);
      near(series.drawdown[at], series.equity[at] / top - 1, 2e-6, `${day}: drawdown`);
      assert.ok(series.position[at] >= 0 && series.position[at] <= 1, day);
    });
    near(Math.min(...series.drawdown), core.strategy.max_drawdown, 2e-6, 'deepest fall');
    near(sum(series.position.slice(1)) / (dates.length - 1), core.strategy.exposure, 2e-6, 'exposure');

    // The stocks: what they made is the profit, what they cost is all it cost.
    near(sum(stocks.map(({ earned }) => earned)), core.strategy.final_value - capital, 0.005, 'earned');
    near(sum(stocks.map((stock) => stock.costs)), costs.total, 0.05, 'costs of the stocks');
    near(sum(stocks.map(({ weight }) => weight)), series.position.at(-1), 1e-5, 'weights');
    near(sum(stocks.map(({ average }) => average)), core.strategy.exposure, 1e-5, 'average weights');
    near(sum(costs.parts.map(({ amount }) => amount)), costs.total, 0.005, 'parts');
    assert.deepEqual(costs.parts.map(({ amount }) => amount), costs.parts.map(({ amount }) => amount).sort((a, b) => b - a), 'the largest first');
    near(costs.share, costs.total / capital, 1e-6, 'share');
    assert.equal(core.strategy.costs, costs.total);
    near(core.strategy.slippage, sum(costs.parts.filter(({ key }) => ['spread', 'impact'].includes(key)).map(({ amount }) => amount)), 0.005, 'spread and impact');

    // Decisions: their fills make their shares and their money.
    for (const { date, done_on: done, rows, traded } of rebalances) {
      const own = fills.filter(({ decided }) => decided === date);
      assert.equal(done, own.at(-1)?.date ?? null, date);
      near(traded, sum(own.map(({ shares, price, rate }) => shares * price * rate)), 0.01, date);
      for (const { ticker, before, after, target, reason, text } of rows) {
        const moved = sum(own.filter((fill) => fill.ticker === ticker).map(({ side, shares }) => (side === 'buy' ? shares : -shares)));
        assert.equal(before + moved, after, `${date} ${ticker}`);
        assert.equal(reason === null, text === null);
        assert.ok(reason !== null || after === target, `${date} ${ticker}: a target that was missed has its reason`);
      }
    }
    assert.ok(fills.every(({ date, decided, ticker }) => decided < date && dates.includes(date) && tickers.includes(ticker)));
    assert.equal(fills.length, sum(result.yearly.map(({ trades }) => trades)));
    assert.ok(blocked.length > 0 && blocked.every(({ text, ended }) => text && /。$/.test(ended)));
    assert.equal(now.day, dates.at(-1));
    assert.ok(now.next > now.day && sum(Object.values(now.weights)) <= 1.000001);

    // A value that is missing says why, and is null.
    for (const row of Object.values(core)) {
      for (const [key, value] of Object.entries(row)) if (value === null && key !== 'note') assert.ok(row.missing[key], `${row.label} ${key} has a reason`);
      for (const key of Object.keys(row.missing)) assert.equal(row[key], null, `${row.label} ${key}`);
    }
    assert.deepEqual(result.trust.checks.map(({ id: check }) => check), ['data', 'books', 'rules', 'lookahead', 'repeat', 'tries']);
    assert.ok(result.honest.length >= 1);
  }
});

test('the other examples agree with each other', () => {
  const preflight = examples['POST /portfolios/preflight'];
  assert.equal(preflight.ready, !preflight.notes.some(({ status }) => status === 'bad'));
  const [dear] = preflight.stocks.filter(({ lot_money: lot, part_money: part }) => lot > part);
  assert.deepEqual(preflight.notes[0].tickers, [dear.ticker]);
  const failed = examples['GET /portfolios/runs/{id}  (failed)'];
  assert.ok(failed.result === null && failed.error.tickers.every((ticker) => failed.request.stocks.some((stock) => stock.ticker === ticker)));
  const list = examples['GET /portfolios/runs'].runs;
  for (const { id, result } of snapshots) assert.equal(list.find((run) => run.id === id).total_return, result.core.strategy.total_return);
  const { held, money } = examples['POST /portfolios/runs/{id}/now'];
  const answer = examples['POST /portfolios/runs/{id}/now  (answer)'];
  near(answer.total, money + sum(answer.rows.map(({ worth }) => worth)), 0.005, 'the money there is');
  for (const row of answer.rows) assert.equal(row.held, held[row.ticker] ?? 0);
  assert.ok(sum(answer.rows.map(({ target_worth: worth }) => worth)) <= answer.total);
  assert.ok(answer.rows.some(({ leave }) => leave) && Object.keys(held).some((ticker) => !answer.rows.some((row) => row.ticker === ticker)));
});
