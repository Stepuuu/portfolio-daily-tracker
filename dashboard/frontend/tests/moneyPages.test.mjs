// Run from the repository root: node --experimental-strip-types --test "dashboard/frontend/tests/*.test.mjs"
// What the money pages draw where a rule of a module is not enough: a debt without a rate stays on Today, and the
// requests of Today and 收益与回撤 wait long enough and refuse an answer that is not theirs.
import assert from 'node:assert/strict';
import { register } from 'node:module';
import test from 'node:test';

register('./renderHooks.mjs', import.meta.url);
const { createElement } = await import('react');
const { renderToStaticMarkup } = await import('react-dom/server');
const { MemoryRouter } = await import('react-router-dom');
const { default: api } = await import('../src/services/api.ts');
const { fetchToday } = await import('../src/services/today.ts');
const { readPerformance } = await import('../src/services/performance.ts');
const { TotalsBar } = await import('../src/components/today/TotalsBar.tsx');
const { Allocation } = await import('../src/components/today/Breakdown.tsx');
const { allocation } = await import('../src/features/today/parts.ts');

const text = (html) => html.replace(/<[^>]*>/g, '|').replace(/\|+/g, '|');
const draw = (element) => text(renderToStaticMarkup(createElement(MemoryRouter, null, element)));

const holding = (ticker, weight) => ({ ticker, name: `示例${ticker}`, currency: 'CNY', quantity: '1', price: '1', weight_pct: weight, market_value_cny: weight, quote: { status: 'live' } });

function borrowing({ debt, total = '100.00', cash = { CNY: '10.00', USD: '-200.00' } }) {
  return {
    accounts: [{ name: '甲', positions: [holding('SHA:1', '90')], closed_today: [], cash, cash_cny: null, fund_cny: '0.00', margin_debt_cny: debt }],
    totals: { total_cny: total, margin_debt_cny: debt, leverage: null, contributed_cny: '50.00', day_pnl_cny: null, total_pnl_cny: null, unavailable: [], estimated: [] },
    notices: [],
  };
}

test('a loan whose rate is missing keeps its line and its currency, on the figures and in 仓位', () => {
  const data = borrowing({ debt: null, total: null });
  const figures = draw(createElement(TotalsBar, { data }));
  assert.match(figures, /融资负债\|\$200\.00\|（折合人民币不可用）/);
  assert.match(figures, /杠杆\|[^|]*不可用/);
  const parts = draw(createElement(Allocation, { shares: allocation(data), total: null }));
  assert.match(parts, /融资负债\|\$200\.00\|.*不可用/);
  // An older backend without the figure: a loan in CNY is its own amount.
  assert.match(draw(createElement(TotalsBar, { data: borrowing({ debt: undefined, cash: { CNY: '-30.00' } }) })), /融资负债\|¥30\.00\|/);
  // Known, and none.
  assert.match(draw(createElement(TotalsBar, { data: borrowing({ debt: '1420.00' }) })), /融资负债\|¥1,420\.00\|/);
  assert.doesNotMatch(draw(createElement(TotalsBar, { data: borrowing({ debt: '0.00', cash: { CNY: '10.00' } }) })), /融资负债\|/);
});

test('Today waits for the slow answer it gets while every quote source hangs', async () => {
  let asked;
  const adapter = api.defaults.adapter;
  api.defaults.adapter = async (config) => {
    asked = config;
    return { status: 200, statusText: '', headers: {}, config, data: { accounts: [] } };
  };
  try {
    await fetchToday({ refresh: true });
  } finally {
    api.defaults.adapter = adapter;
  }
  assert.deepEqual([asked.url, asked.params], ['/today', { refresh: 1 }]);
  assert.ok(asked.timeout >= 25_000, `${asked.timeout} ms`);
});

test('an answer without the saved days is "could not be read", never a broken page', async () => {
  const adapter = api.defaults.adapter;
  let body;
  api.defaults.adapter = async (config) => ({ status: 200, statusText: '', headers: {}, config, data: body });
  try {
    for (body of [{}, { items: [] }, null, { points: [], months: [], years: [] }]) {
      await assert.rejects(readPerformance({ range: 'all' }), /返回的收益记录不完整/);
    }
    body = { points: [], months: [], years: [], current_drawdown: { value: null } };
    assert.deepEqual(await readPerformance({ range: 'all' }), body);
  } finally {
    api.defaults.adapter = adapter;
  }
});
