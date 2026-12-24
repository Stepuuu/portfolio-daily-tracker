// 回测 in English: where a refusal is shown, the words made from a run's codes, and the sentences of the form. The
// Chinese is in backtestModel.test.mjs. The language is settled before the modules are read, as in main.tsx.
import assert from 'node:assert/strict';
import { readdirSync } from 'node:fs';
import test from 'node:test';
import { setLanguage } from '../src/lib/i18n.ts';

const areas = readdirSync(new URL('../src/i18n/en/', import.meta.url)).filter((name) => name !== 'index.ts');
const words = Object.assign({}, ...(await Promise.all(areas.map((name) => import(`../src/i18n/en/${name}`)))).map((area) => area.default));
setLanguage('en', words);
const { EMPTY_FORM, changedSettings, checkNumber, feeDefaultsLine, refusalErrors } = await import('../src/features/backtest/model.ts');
const { blockedText, exitReason, feeParts, fillReason, unfilledReason } = await import('../src/features/backtest/result.ts');
const { shortLabel } = await import('../src/features/backtest/sweep.ts');

const PERIOD = { key: 'period', label: 'Moving average days', unit: 'days', default: 20, min: 2, max: 250, step: 1 };
const RSI = [{ ...PERIOD, key: 'buy_below', label: 'Buy when the RSI is below' }, { ...PERIOD, key: 'sell_above', label: 'Sell when the RSI is above' }];

test('an English refusal finds its field by the Chinese text beside it, or by the name of a parameter it quotes', () => {
  const said = (message, original, params = [PERIOD]) => refusalErrors({ status: 422, message, original, errors: [] }, params);
  assert.deepEqual(said('The start date must be before the end date', '开始日期 2026-11-19 必须早于结束日期 2026-11-19'), { start: 'The start date must be before the end date' });
  assert.deepEqual(said('Unknown code', '对比基准: 不认识的代码'), { benchmark: 'Unknown code' });
  assert.deepEqual(said('“Moving average days” must be a whole number; received 20.5', '「均线天数」应为整数, 收到 20.5'),
    { 'param:period': '“Moving average days” must be a whole number; received 20.5' });
  const both = 'The RSI to buy at (50) must be lower than the RSI to sell at (50)';
  assert.deepEqual(said(both, '买入的 RSI 线 (50) 应低于卖出的 RSI 线 (50)', RSI), { 'param:buy_below': both, 'param:sell_above': both });
  assert.deepEqual(said('Something else', '说不清楚的问题'), { form: 'Something else' });
  // A field the service names needs no words.
  assert.deepEqual(refusalErrors({ status: 422, message: 'x', errors: [{ field: 'capital', message: 'Too small' }] }, [PERIOD]), { capital: 'Too small' });
});

test('a run saved in Chinese is told by its codes', () => {
  assert.equal(exitReason({ exit_reason: 'max_hold', exit_reason_zh: '到期' }), 'Time limit');
  assert.equal(exitReason({ exit_reason: 'own_rule', exit_reason_zh: null }), 'own_rule');
  assert.equal(fillReason({ reason: 'stop', reason_zh: '止损' }), 'Stop-loss');
  assert.equal(unfilledReason({ reason: 'lot_unaffordable', reason_zh: '一手超过可用资金' }), 'Cash below one lot');
  assert.equal(blockedText({ blocked: 't_plus_one', blocked_quantity: 100, quantity: 300, blocked_zh: '其中 100 股是最后一天买入的' }),
    'Could not really have been sold: bought on the last day, and A-shares cannot be sold on the day of purchase (T+1) (100 of the shares)');
  assert.equal(feeParts({ fees: { commission: 5, stamp_duty: 8.4 }, commission: 5 }, 'CNY'), 'Commission ¥5.00 · stamp duty ¥8.40');
});

test('the form speaks in whole sentences', () => {
  assert.equal(checkNumber('0', { label: 'Capital', min: 0, minExclusive: true }), 'Capital must be more than 0');
  assert.equal(feeDefaultsLine({ currency: 'CNY', commission: { rate: 0.00025, min: 5, source: 'default' }, taxes: [
    { id: 'stamp_duty', name: '印花税', rate: 0.0005, sides: ['sell'], side_label: '卖出' },
    { id: 'transfer_fee', name: '过户费', rate: 0.00001, sides: ['buy', 'sell'], side_label: '双边' }] }),
  'Empty means the default of the market: commission 0.025%, at least 5 CNY per trade. Added on top at the statutory rates of the day of the trade, not part of the commission: stamp duty (sales), transfer fee (both ways)');
  assert.deepEqual(changedSettings({ ...EMPTY_FORM, capital: '50000', commissionBuy: '0.03', warmup: '1', adjust: 'none' }, 'USD'),
    ['capital 50000 USD', 'commission 0.03% on buys / default on sales', 'warm-up of 1 bar', 'unadjusted']);
  assert.equal(shortLabel('stop_pct', { stop_pct: 'Stop-loss at a loss of (0 = off)' }), 'Stop-loss at a loss of');
});
