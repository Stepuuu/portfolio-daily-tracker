// Run from the repository root: node --experimental-strip-types --test "dashboard/frontend/tests/*.test.mjs"
// The fictional answers in tests/fixtures (performance, trades, reports) hold together the way the contracts
// in src/features/*/types.ts say, so a page built on them can be checked against the same rules. Money is
// added up exactly (BigInt on the decimal text). Also: what the services ask the backend for.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { register } from 'node:module';
import { dirname, join } from 'node:path';
import test from 'node:test';
import { fileURLToPath } from 'node:url';

register('./tsxHooks.mjs', import.meta.url);
const HERE = dirname(fileURLToPath(import.meta.url));
const fixture = (name) => JSON.parse(readFileSync(join(HERE, 'fixtures', `${name}.json`), 'utf8'));
const { performance, benchmark, contribution } = fixture('performance');
const { summary, review } = fixture('trades');
const reports = fixture('reports');

const DECIMAL = /^-?\d+(\.\d+)?$/;
const SCALE = 12;
/** A decimal string as an exact whole number of 10^-12. */
function units(text) {
  assert.match(text, DECIMAL);
  const [whole, digits = ''] = text.replace('-', '').split('.');
  assert.ok(digits.length <= SCALE, text);
  const value = BigInt(whole + digits.padEnd(SCALE, '0'));
  return text.startsWith('-') ? -value : value;
}
const total = (texts) => texts.reduce((sum, text) => sum + units(text), 0n);
/** Two ratios equal to within the fixtures' own rounding (10 places). */
const near = (a, b, message) => assert.ok(Math.abs(Number(a) - Number(b)) < 2e-8, `${message}: ${a} ≠ ${b}`);

test('performance: rows, flows and results add up; the index links the daily returns', () => {
  const { points } = performance;
  assert.equal(points.length, performance.observations);
  const [base] = points;
  assert.deepEqual([base.index, base.pnl, base.return, base.flow], ['1', null, null, null], 'the base row');
  let index = 1;
  let peak = 1;
  for (let i = 1; i < points.length; i += 1) {
    const [before, now] = [points[i - 1], points[i]];
    assert.ok(now.date > before.date, now.date);
    assert.equal(units(now.contributed), units(before.contributed) + units(now.flow), `${now.date} flow`);
    assert.equal(units(now.value), units(before.value) + units(now.flow) + units(now.pnl), `${now.date} pnl`);
    near(now.return, Number(now.pnl) / Number(before.value), `${now.date} return`);
    index *= 1 + Number(now.pnl) / Number(before.value);
    peak = Math.max(peak, index);
    near(now.index, index, `${now.date} index`);
    near(now.drawdown, index / peak - 1, `${now.date} drawdown`);
  }
  const pnl = points.slice(1).map((point) => point.pnl);
  assert.equal(units(performance.summary.pnl.value), total(pnl));
  assert.equal(total(performance.months.map((month) => month.pnl)), total(pnl), 'the months cover the whole history');
  assert.equal(total(performance.years.map((year) => year.pnl)), total(pnl));
  near(performance.summary.twr.value, index - 1, 'time-weighted return');
  near(performance.summary.max_drawdown.value, Math.min(...points.map((point) => Number(point.drawdown))), 'largest drawdown');
  assert.equal(performance.win_days, pnl.filter((value) => units(value) > 0n).length);
  assert.equal(performance.return_days, pnl.length);
  for (const [name, metric] of Object.entries(performance.summary)) {
    assert.ok(metric.value === null ? metric.reason : DECIMAL.test(metric.value), `${name}: a value or a reason`);
  }
});

test('performance: a weekend row, a missing session, estimated days and days without a snapshot are all there', () => {
  const { points, quality } = performance;
  const [moved] = quality.moved_rows;
  const point = points.find((item) => item.source_date === moved.from);
  assert.equal(point.date, moved.to);
  assert.equal(new Date(`${point.source_date}T00:00:00Z`).getUTCDay(), 6);
  assert.ok(points.every((item) => ![0, 6].includes(new Date(`${item.date}T00:00:00Z`).getUTCDay())));
  assert.ok(quality.missing_sessions.every((day) => !points.some((item) => item.date === day)));
  assert.ok(points.some((item) => item.sessions === 2));
  assert.deepEqual(points.filter((item) => item.estimated).map((item) => item.date), quality.estimated_days);
  assert.ok(points.some((item) => item.estimated === null), 'not known without a snapshot');
});

test('performance: exposure per account adds up, and debt is its own positive figure', () => {
  const { total: all, accounts } = performance.exposure;
  for (const key of ['net', 'contributed', 'pnl', 'gross', 'cash', 'margin_debt']) {
    assert.equal(units(all[key]), total(accounts.map((account) => account[key])), key);
  }
  for (const row of [all, ...accounts]) {
    assert.equal(units(row.net), units(row.gross) + units(row.cash));
    assert.equal(units(row.pnl), units(row.net) - units(row.contributed));
    near(row.leverage, Number(row.gross) / Number(row.net), 'leverage');
    assert.ok(units(row.margin_debt) >= 0n);
  }
  assert.ok(accounts.some((row) => units(row.margin_debt) > 0n) && accounts.some((row) => row.margin_debt === '0'));
});

test('benchmark: one point per row, from 1, and the excess is the difference', () => {
  assert.deepEqual(benchmark.points.map((point) => point.source_date), performance.points.map((point) => point.source_date));
  assert.equal(benchmark.points[0].index, '1');
  near(benchmark.return, Number(benchmark.points.at(-1).index) - 1, 'return');
  assert.equal(benchmark.portfolio_return, performance.summary.twr.value);
  near(benchmark.excess, Number(benchmark.portfolio_return) - Number(benchmark.return), 'excess');
});

test('contribution: every part is shown and the parts make the total, to the cent', () => {
  const { rows, fund, other, uncovered, by_account: accounts, by_market: markets } = contribution;
  assert.equal(contribution.total, performance.summary.pnl.value);
  assert.equal(total(rows.map((row) => row.pnl)) + total([fund.pnl, other.total, uncovered.amount]), units(contribution.total));
  assert.equal(total([other.cash_fx, other.dividends_fees, other.unexplained]), units(other.total));
  assert.equal(total(accounts.map((item) => item.pnl)), total(rows.map((row) => row.pnl)));
  assert.equal(total(markets.map((item) => item.pnl)), total(rows.map((row) => row.pnl)));
  assert.equal(new Set(rows.map((row) => row.key)).size, rows.length);
  for (const row of rows) assert.equal(row.estimated, row.estimated_reason !== null, row.key);
  assert.ok(rows.some((row) => !row.still_held));
});

test('trades: the overview adds up over the stocks that are not withheld', () => {
  const kept = summary.rows.filter((row) => row.withheld_reason === null);
  assert.equal(summary.withheld, summary.rows.length - kept.length);
  assert.ok(summary.withheld > 0);
  for (const row of summary.rows.filter((item) => !kept.includes(item))) {
    assert.deepEqual([row.actual_cny, row.untouched_cny, row.effect_cny, row.dividends_cny], [null, null, null, null]);
  }
  for (const key of ['actual_cny', 'untouched_cny', 'effect_cny', 'dividends_cny']) {
    assert.equal(units(summary.total[key]), total(kept.map((row) => row[key])), key);
  }
  // Every part of the actual result has a field of its own, so a page can show them all.
  for (const row of [summary.total, ...kept]) {
    assert.equal(units(row.actual_cny), total([row.untouched_cny, row.effect_cny, row.dividends_cny]), row.ticker ?? 'total');
  }
  assert.equal(units(summary.total.effect_cny), total([summary.total.buys_effect_cny, summary.total.sells_effect_cny]));
  assert.equal(total(summary.sells.flatMap((sell) => (sell.effect === null ? [] : [sell.effect]))), units(summary.total.sells_effect_cny));
  assert.equal(summary.total.sells, summary.sells.length);
  assert.equal(summary.total.trades, summary.rows.reduce((sum, row) => sum + row.buys + row.sells, 0));
  // Realised figures: ledger sales only, each currency by itself.
  for (const [currency, realized] of Object.entries(summary.realized)) {
    const booked = summary.sells.filter((sell) => sell.currency === currency && sell.event_id !== null);
    assert.equal(realized.sells, booked.length);
    assert.equal(units(realized.amount), total(booked.map((sell) => sell.realized)));
  }
});

test('trades: buy at 10, sell at 12, buy back at 11, now 13: actual 400, never sold 300, the sale brought 100', () => {
  const last = review.points.at(-1);
  assert.deepEqual([last.actual_pnl, last.kept_pnl], ['400', '300']);
  assert.deepEqual([review.summary.actual_pnl, review.summary.kept_pnl, review.summary.sell_effect], ['400', '300', '100']);
  const [sale] = review.trades.filter((trade) => trade.side === 'sell');
  assert.deepEqual([sale.effect, sale.bought_back.effect, sale.not_bought_back], ['100', '100', null]);
  // Every trade says whose it is, and the sale is the overview's.
  assert.ok(review.trades.every((trade) => trade.account));
  assert.equal(summary.sells.find((sell) => sell.event_id === sale.event_id).account, sale.account);
  assert.equal(summary.rows.find((row) => row.ticker === review.ticker).actual_cny, review.summary.actual_pnl);
});

test('reports: the list and one report, with and without coverage, and only the fields the pages show', () => {
  const { items } = reports.list;
  assert.ok(items.length >= 3);
  const allowed = ['report_id', 'industry_name', 'symbol', 'company_name', 'title', 'summary', 'sections_json', 'charts_json', 'metadata_json',
    'publish_status', 'feishu_doc_url', 'created_at'];
  for (const item of items) {
    assert.deepEqual(Object.keys(item).sort(), [...allowed].sort(), item.report_id);
    assert.equal(item.sections_json.length, 8);
    assert.match(item.title, /\d{4}-\d{2}-\d{2}$/, 'the day is at the end of the title');
  }
  assert.ok(items.some((item) => item.metadata_json.coverage === undefined));
  assert.deepEqual({ ...reports.report.item, markdown: undefined }, { ...items[0], markdown: undefined });
});

test('the services ask for what the routes accept and nothing else', async () => {
  const { default: api } = await import('../src/services/api.ts');
  const asked = [];
  api.defaults.adapter = async (config) => {
    asked.push(`${config.url}?${new URLSearchParams(config.params)}`);
    return { data: { items: [], item: {}, runs: [] }, status: 200, statusText: 'OK', headers: {}, config };
  };
  const { benchmarkKey, contributionKey, fetchBenchmark, fetchContribution, fetchPerformance, performanceKey } = await import('../src/services/performance.ts');
  const { fetchTradeReview, fetchTradeSummary } = await import('../src/services/trades.ts');
  const { MAX_REPORTS, fetchReport, fetchReports } = await import('../src/services/reports.ts');
  const { fetchRecords, fetchSweeps } = await import('../src/services/backtest.ts');
  await fetchPerformance({ range: 'ytd' });
  await fetchPerformance({ range: 'ytd', from: '2026-11-01', to: '2026-11-30', account: '波段账户' });
  await fetchBenchmark('IDX:HSI', { range: '1m' });
  await fetchContribution({ from: '2026-12-01', to: '2026-12-01' });
  await fetchTradeSummary('all');
  await fetchTradeReview('SHA:DEMO', '长持账户');
  await fetchReports(MAX_REPORTS);
  await fetchReport('a/b');
  await fetchRecords();
  await fetchRecords({ ticker: 'SHA:DEMO', limit: 3 });
  await fetchSweeps();
  const encoded = (name) => encodeURIComponent(name);
  assert.deepEqual(asked, [
    '/tracker/performance?range=ytd',
    `/tracker/performance?from=2026-11-01&to=2026-11-30&account=${encoded('波段账户')}`,
    '/tracker/benchmark?ticker=IDX%3AHSI&range=1m',
    '/tracker/contribution?from=2026-12-01&to=2026-12-01',
    '/trades/summary?range=all',
    `/trades/review?ticker=SHA%3ADEMO&account=${encoded('长持账户')}`,
    '/research/reports?limit=500',
    '/research/reports/a%2Fb?',
    '/backtest/history?',
    '/backtest/history?ticker=SHA%3ADEMO&limit=3',
    '/backtest/sweeps?',
  ]);
  // The same question has the same key, however it is put; another range or account has another.
  assert.deepEqual(performanceKey({ range: 'ytd', account: undefined }), performanceKey({ range: 'ytd' }));
  assert.notDeepEqual(performanceKey({ range: 'ytd' }), performanceKey({ range: '1m' }));
  assert.notDeepEqual(contributionKey({ range: 'ytd' }), performanceKey({ range: 'ytd' }));
  assert.notDeepEqual(benchmarkKey('IDX:HSI', { range: 'ytd' }), benchmarkKey('IDX:SPX', { range: 'ytd' }));
});
