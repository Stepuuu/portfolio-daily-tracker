// The booking marks of a note in English: stored in Chinese on every page, shown in the language of the page. The
// language is settled before the modules are read, as in main.tsx; the Chinese is in ledger.test.mjs.
import assert from 'node:assert/strict';
import { readdirSync } from 'node:fs';
import test from 'node:test';
import { setLanguage } from '../src/lib/i18n.ts';

const areas = readdirSync(new URL('../src/i18n/en/', import.meta.url)).filter((name) => name !== 'index.ts');
setLanguage('en', Object.assign({}, ...(await Promise.all(areas.map((name) => import(`../src/i18n/en/${name}`)))).map((area) => area.default)));
const { provenanceMarks } = await import('../src/features/ledger/entry.ts');
const { markText, noteMarks } = await import('../src/features/ledger/events.ts');
const { sourceLabel, storedSource } = await import('../src/features/today/session.ts');

const TIME = '2026-11-16T15:00:00+08:00';
const bought = { kind: 'buy', ticker: 'SHA:DEMO', price: '60', fee: '5', currency: 'CNY' };
/** What an entry stores, and how it reads. */
const marks = (values, context = {}) => {
  const stored = provenanceMarks({ ...bought, ...values }, { feeEstimate: '5.02', feeBasis: null, ...context }).join('');
  return [stored, noteMarks(stored).map(markText)];
};

test('an estimated fee says which rates it rests on', () => {
  assert.deepEqual(marks({ fee: '' }, { feeBasis: '按账户费率估算' }), ['〔费用为估算：按账户费率估算〕', ['Fee estimated: from the fee rates of the account']]);
  assert.deepEqual(marks({ fee: '' }, { feeBasis: '按默认费率估算' }), ['〔费用为估算：按默认费率估算〕', ['Fee estimated: from the preset fee rates']]);
  assert.deepEqual(marks({ fee: '' }), ['〔费用为估算：按费率估算〕', ['Fee estimated: from the fee rates']]);
});

test('a price from a quote and a reference rate name their source, which is stored in Chinese on an English page too', () => {
  const priceFill = (basis, source, estimated = false) => ({ ticker: 'SHA:DEMO', basis, value: '60', source: storedSource(source) || null, time: source && TIME, estimated });
  assert.deepEqual(marks({ priceFill: priceFill('price', 'fake') }), ['〔价格取自现价：模拟行情 2026-11-16 15:00〕', ['Price from the current quote: Simulated quotes 2026-11-16 15:00']]);
  assert.deepEqual(marks({ priceFill: priceFill('prev_close', 'eastmoney+tencent', true) }),
    ['〔价格取自昨收：东财+腾讯 2026-11-16 15:00，估算〕', ['Price from the previous close: Eastmoney+Tencent 2026-11-16 15:00, estimated']]);
  assert.deepEqual(marks({ priceFill: priceFill('close', null) }), ['〔价格取自收盘价：来源不明〕', ['Price from the close: Source unknown']]);
  assert.deepEqual(marks({ kind: 'deposit', currency: 'USD', fxRate: '7.05', rateFill: { value: '7.05', source: storedSource('yahoo'), time: TIME } }),
    ['〔汇率取自参考汇率：雅虎 2026-11-16 15:00〕', ['Exchange rate from the reference rate: Yahoo 2026-11-16 15:00']]);
  assert.equal(sourceLabel('eastmoney+fake'), 'Eastmoney+Simulated quotes');
});
