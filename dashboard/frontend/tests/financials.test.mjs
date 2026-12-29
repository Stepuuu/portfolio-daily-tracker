import test from 'node:test';
import assert from 'node:assert/strict';
import { financialSource, financialTicker, holdings, ratios, samePeriod, statementAmount } from '../src/features/financials.ts';

test('one company from several accounts, with the listing and a proper display name', () => {
  const held = holdings([
    { positions: [{ ticker: 'HKG:0999', name: 'HKG:0999' }] },
    { positions: [{ ticker: 'HKG:00999', name: 'Example' }] },
  ]);
  assert.deepEqual([...held], [['HKG:00999', 'Example']]);
  assert.equal(financialTicker('IDX:000300'), null);
});

test('matching a fiscal period requires the same end date and reporting duration', () => {
  const latest = { end: '2026-03-31', period: 'fy' };
  const different = [{ end: '2026-03-31', period: 'q1' }, { end: '2026-12-31', period: 'fy' }];
  assert.equal(samePeriod(latest, { periods: different }), undefined);
  assert.equal(samePeriod(latest, { periods: [...different, latest] }), latest);
});

test('gross profit uses operating revenue, and no ratio is inferred when a denominator is absent', () => {
  const values = { revenue: '1000', operating_revenue: '900', gross_profit: '360', net_profit: '-200', operating_cash: '0', liabilities: '300' };
  assert.deepEqual(ratios({ values }).map(([, value]) => value), ['40.00%', '-20.00%', '0.00%', '—']);
  assert.deepEqual(ratios({ values: { ...values, operating_revenue: null, revenue: '0', assets: '600' } }).map(([, value]) => value), ['—', '—', '—', '50.00%']);
});

test('amounts preserve precision and distinguish a missing figure from zero', () => {
  assert.equal(statementAmount('10000000000000001.01', 'original'), '10,000,000,000,000,001.01');
  assert.equal(statementAmount('-1005000', 'million'), '-1.01');
  assert.equal(statementAmount('0', 'million'), '0.00');
  assert.equal(statementAmount('1', 'million'), '0.000001');
  assert.equal(statementAmount(null, 'million'), '—');
  assert.equal(statementAmount(undefined, 'original'), '—');
});

test('only a link at the disclosed financial data source is clickable', () => {
  assert.equal(financialSource('https://data.eastmoney.com/a/notice.html'), 'https://data.eastmoney.com/a/notice.html');
  for (const value of ['https://data.eastmoney.com.evil.invalid/', 'https://emweb.eastmoney.com@evil.invalid', 'javascript:alert(1)', null]) {
    assert.equal(financialSource(value), null);
  }
});
