// 几只股票: the form and its request, there and back; the sentences the pages make themselves; the person's shares for 现在该拿什么. Codes and figures are invented.
import test from 'node:test';
import assert from 'node:assert/strict';
import { examples } from '../src/pages/dev/backtestPortfolioExamples.ts';
import {
  EMPTY_PORTFOLIO, bodyWithout, buildPortfolio, changedMore, chosenEvery, everyOf, firstWeights, formOf, homeOf, keepPortfolio, keptPortfolio, onlyStocks, placesOf, sumOf, wholeParts,
  withStocks, without,
} from '../src/features/backtest/portfolio/form.ts';
import { asOneStock, askedWith, blockedRows, blockedText, feesOf, goingText, heldFor, newestFirst, nowRows, stockWord, tradedOnes } from '../src/features/backtest/portfolio/words.ts';
import { holdingsOf } from '../src/features/backtest/holdings.ts';

const A = 'SHA:600990', B = 'SHE:300990', C = 'HKG:09990', D = 'NASDAQ:ZZZX';
const list = (...tickers) => withStocks(EMPTY_PORTFOLIO, tickers.map((ticker) => ({ ticker })));
const built = (form) => { const made = buildPortfolio(form); assert.ok(made.ok, JSON.stringify(made.errors)); return made.body; };
const wrong = (form) => { const made = buildPortfolio(form); assert.equal(made.ok, false); return made.errors; };

test('a list and one click: the usual settings are said, everything else is left to the service', () => {
  assert.deepEqual(built(list(A, B)), {
    stocks: [{ ticker: A, weight: null }, { ticker: B, weight: null }], method: { kind: 'fixed' }, schedule: { every: 'month' }, period: '5y', costs: { cost_model: 'size' },
  });
  assert.match(wrong(EMPTY_PORTFOLIO).stocks, /至少两只/);
  assert.match(wrong(list(A)).stocks, /只有一只股票/);
  const many = Array.from({ length: 60 }, (_, at) => `SHA:${600900 + at}`);
  assert.equal(list(...many).tickers.length, 50, 'the list takes no more than fifty');
  assert.match(wrong({ ...EMPTY_PORTFOLIO, tickers: many }).stocks, /最多 50 只，现在有 60 只/);
});

test('every request of the examples comes back out of the form it fills', () => {
  for (const [route, answer] of Object.entries(examples)) {
    if (!answer?.request?.stocks) continue;
    const { request } = answer;
    const body = built(formOf(request));
    assert.deepEqual(body.stocks, request.stocks.map(({ ticker, weight }) => ({ ticker, weight: weight ?? null })), route);
    assert.deepEqual(body.method, request.method, route);
    assert.equal(body.schedule.every, request.schedule.every, route);
    for (const key of ['period', 'start_date', 'end_date', 'capital']) assert.equal(body[key], request[key] ?? undefined, `${route} ${key}`);
  }
  const all = {
    stocks: [{ ticker: A, weight: 0.4 }, { ticker: C, weight: 0.255 }], method: { kind: 'fixed' }, schedule: { every: 'day', band: 0.075 }, period: 'custom', start_date: '2023-01-03', end_date: '2023-12-29',
    capital: 300000, benchmark: 'IDX:000905', costs: { cost_model: 'fixed', exchange_cost: 0.005, by_market: { CN: { commission_buy: 0.0003, min_commission: 0 }, HK: { dividend_tax: 0.1 } } },
  };
  assert.deepEqual(built(formOf(all)), all);
  const above = { stocks: [{ ticker: A, weight: null }, { ticker: B, weight: null }], method: { kind: 'above', days: 120 }, schedule: { every: 'week' }, period: '3y', leave_small: 0.05, benchmark: 'none', costs: { cost_model: 'none' } };
  assert.deepEqual(built(formOf(above)), above);
});

test('shares: today’s parts when all are held, equal ones when not, and never more than 100', () => {
  assert.deepEqual(wholeParts([1, 1, 1]), [34, 33, 33]);
  assert.deepEqual(wholeParts([0, 0]), [0, 0]);
  assert.equal(wholeParts([7, 11, 13, 17, 19, 23]).reduce((sum, value) => sum + value, 0), 100);
  assert.deepEqual(firstWeights([A, B], new Map([[A, 3000], [B, 1000]])), { [A]: '75', [B]: '25' });
  assert.deepEqual(firstWeights([A, B, C], new Map([[A, 3000], [B, 1000]])), { [A]: '34', [B]: '33', [C]: '33' }, 'one of them is not held');
  const form = { ...list(A, B), way: 'weights', weights: { [A]: '60.5', [B]: '39.5' } };
  assert.equal(sumOf(form), 100);
  assert.deepEqual(built(form).stocks, [{ ticker: A, weight: 0.605 }, { ticker: B, weight: 0.395 }]);
  assert.deepEqual(built(form).schedule, { every: 'day', band: 0.05 });
  assert.match(wrong({ ...form, weights: { [A]: '60.5', [B]: '39.51' } }).weights, /加起来是 100.01%，不能超过 100%/);
  assert.match(wrong({ ...form, weights: { [A]: '60' } }).weights, /还有 1 只没有填/);
  assert.match(wrong({ ...form, weights: { [A]: '0', [B]: '0' } }).weights, /什么也不会买/);
  assert.match(wrong({ ...form, weights: { [A]: '-5', [B]: '50' } }).weights, /./);
  assert.deepEqual(onlyStocks(form, [{ ticker: B }, { ticker: C }], new Map()).weights, { [B]: '50', [C]: '50' });
  assert.deepEqual(without(form, [A]).weights, { [B]: '39.5' });
  assert.deepEqual(without(list('600990', '09990', B), [A, C]).tickers, [B], 'typed as a code, taken off by the ticker of the run');
  assert.deepEqual(without(list('SHE:600990', B), [A]).tickers, ['SHE:600990', B], 'the same code on another exchange is another stock');
});

test('when it decides: what fits the way, and never simply every day', () => {
  assert.equal(chosenEvery({ way: 'equal', every: '' }), 'month');
  assert.equal(chosenEvery({ way: 'weights', every: '' }), 'day');
  assert.equal(chosenEvery({ way: 'top', every: 'once' }), 'month', 'the strongest few cannot be bought once and for all');
  assert.ok(!everyOf({ way: 'above' }).includes('day'));
  assert.match(wrong({ ...list(A, B), every: 'day', band: '0' }).band, /每天都调仓只会多付费用/);
  assert.equal(built({ ...list(A, B), every: 'day', leaveSmall: '3' }).leave_small, undefined, 'a drift says already what is small');
});

test('the strongest few: as many as there are at the most', () => {
  assert.deepEqual(built({ ...list(A, B), way: 'top' }).method, { kind: 'top', count: 1, lookback: 60, skip_falling: true });
  assert.match(wrong({ ...list(A, B), way: 'top', count: '3' }).count, /名单里只有 2 只/);
  const three = built({ ...list(A, B, C), way: 'top', count: '3' });
  assert.deepEqual(bodyWithout(three, [C]).method.count, 2);
  assert.equal(bodyWithout(built(list(A, B)), [A]), null, 'one stock is no list');
});

test('markets and money: an amount in one currency is not taken along into another', () => {
  assert.deepEqual(placesOf([D, A, C]), ['CN', 'HK', 'US']);
  assert.deepEqual([homeOf([D]), homeOf([C, C]), homeOf([A, D]), homeOf([])], ['USD', 'HKD', 'CNY', 'CNY']);
  const typed = { ...list(D, 'NYSE:ZZZY'), capital: '50000' };
  assert.equal(withStocks(typed, [{ ticker: 'US:ZZZW' }]).capital, '50000');
  assert.equal(withStocks(typed, [{ ticker: A }]).capital, '');
  assert.equal(withStocks(typed, [{ ticker: 'US:ZZZX' }]).tickers.length, 2, 'the same company under another exchange');
  // Costs of a market that is no longer in the list, and exchange without two currencies, are not sent.
  const form = { ...list(A, B), exchange: '1', markets: { US: { buy: '0.1', sell: '', least: '', tax: '', taxRate: '' } } };
  assert.deepEqual(built(form).costs, { cost_model: 'size' });
  assert.deepEqual(changedMore(form), []);
  assert.equal(changedMore({ ...form, costModel: 'none', leaveSmall: '5' }).length, 2);
});

test('the form of the last visit: read back, and a broken or older one does no harm', () => {
  const kept = new Map();
  const store = { getItem: (key) => kept.get(key) ?? null, setItem: (key, value) => kept.set(key, value) };
  assert.deepEqual(keptPortfolio(store), EMPTY_PORTFOLIO);
  const form = { ...list(A, B), way: 'top', count: '1' };
  keepPortfolio(form, store);
  assert.deepEqual(keptPortfolio(store), form);
  const [key] = kept.keys();
  for (const text of ['{', '[]', '{"tickers":3}']) { kept.set(key, text); assert.deepEqual(keptPortfolio(store), EMPTY_PORTFOLIO); }
  kept.set(key, JSON.stringify({ tickers: [A], count: 5, gone: 1 }));
  assert.deepEqual(keptPortfolio(store), { ...EMPTY_PORTFOLIO, tickers: [A] });
  assert.doesNotThrow(() => keepPortfolio(form, { getItem: () => null, setItem: () => { throw new Error('full'); } }));
});

test('shares held: over all accounts, by the codes of the run, whole ones only', () => {
  const position = (ticker, quantity, value) => ({ ticker, name: ticker, currency: 'CNY', quantity, market_value_cny: value });
  const holdings = holdingsOf({ accounts: [{ positions: [position(A, '1000', '10'), position('NYSE:ZZZX', '3.75', '5')] }, { positions: [position(A, '200', '2'), position(B, '0', '0'), position('SHA:600991', '100', '1')] }] });
  assert.equal(holdings.find(({ ticker }) => ticker === A).quantity, '1200');
  assert.deepEqual(heldFor(holdings, [A, B, D]), { held: { [A]: 1200, [D]: 3, 'SHA:600991': 100 }, mine: 2, cut: true });
  assert.deepEqual(heldFor([], [A]), { held: {}, mine: 0, cut: false });
});

test('orders that never were are told once for each stock, the others one by one', () => {
  const order = (date, ticker, reason, shares, side = 'buy') => ({ date, ticker, reason, side, shares, text: '停牌', ended: '没有再买。' });
  const rows = blockedRows([order('2023-01-31', A, 'lot_too_dear', 0), order('2023-02-28', A, 'lot_too_dear', 0), order('2023-02-28', B, 'halted', 300, 'sell'), order('2023-03-31', B, 'halted', 300, 'sell')]);
  assert.deepEqual(rows.map(({ ticker, times, last }) => [ticker, times, last]), [[B, 1, '2023-03-31'], [A, 2, '2023-02-28'], [B, 1, '2023-02-28']]);
  assert.equal(blockedText(rows[0]), '想卖 300 股，停牌；没有再买。');
  assert.equal(blockedText(rows[1]), '有 2 次想买，都没有买：停牌。');
  // With figures: the first and the last ones, each its own.
  const dear = (date, share) => ({ ...order(date, A, 'lot_too_dear', 0), text: `一手太贵：一手 ¥1,000，分到 ¥${share}` });
  assert.equal(blockedText(blockedRows([dear('2023-01-31', 900), dear('2023-02-28', 800), dear('2023-03-31', 700)])[0]),
    '有 3 次想买，都没有买。第一次是一手太贵：一手 ¥1,000，分到 ¥900；最近一次是一手太贵：一手 ¥1,000，分到 ¥700。');
});

test('现在该拿什么: what has to be done first, remarks next, the rest folded', () => {
  const row = (ticker, change, quiet) => ({ ticker, change, quiet });
  const rows = [row(A, 0, true), row(B, 0, false), row(C, -100, false), row(D, 0, true)];
  assert.deepEqual(nowRows(rows), { shown: [rows[2], rows[1]], folded: [rows[0], rows[3]] });
  assert.deepEqual(nowRows([rows[0], rows[3]]), { shown: [rows[0], rows[3]], folded: [] }, 'nothing to do at all: the stocks are the answer');
});

test('fees are money: to the cent', () => {
  assert.equal(feesOf({ fees: { commission: 12.29, stamp_duty: 5.12, transfer: 0.1 } }), 17.51);
  assert.equal(feesOf({ fees: { a: 0.1, b: 0.2 } }), 0.3);
});

test('titles and the shape of one stock', () => {
  const { request, result } = examples['GET /portfolios/runs/{id}'];
  assert.match(askedWith(request, result), /^每月末调仓 · 本金 ¥1,000,000 · \d{4}-\d\d-\d\d 测的$/);
  assert.equal(askedWith(built({ ...list(A, B), every: 'day' }), null), '偏离 5 个百分点以上才调仓 · 本金自动');
  assert.equal(stockWord(A, null), '600990');
  const plain = asOneStock(result);
  assert.equal(plain.series.hold, result.series.hold);
  const poor = asOneStock({ ...result, core: { ...result.core, hold: { ...result.core.hold, usable: false } } });
  assert.equal(poor.series.hold, result.series.stock, 'holding that could not buy enough is not what one is measured by');
  assert.equal(poor.core.hold.total_return, result.core.stock.total_return);
  assert.equal(newestFirst(result.rebalances)[0].date, result.rebalances.at(-1).date);
  assert.equal(tradedOnes(result.rebalances), new Set(result.fills.map(({ decided }) => decided)).size);
  assert.equal(goingText(examples['GET /portfolios/runs/{id}  (running)']), '正在下载行情：第 5 只，一共 6 只');
});

test('factor ranking respects both exposure limits, reopens the run and never treats daily as a band', () => {
  const form = { ...list(A, B, C), way: 'score', every: 'day', band: '8', leaveSmall: '2', count: '2', trend: '0',
    momentum: '0.9', volatility: '0.6', drawdown: '0.2', exposure: '70', cap: '30', skipFalling: false };
  const body = built(form);
  assert.deepEqual(body.method, { kind: 'score', count: 2, trend: 0, lookback: 60, momentum: 0.9, volatility: 0.6,
    drawdown: 0.2, exposure: 0.7, cap: 0.3, skip_falling: false });
  assert.deepEqual(body.schedule, { every: 'day' });
  assert.equal(body.leave_small, 0.02);
  assert.match(askedWith(body, null), /每个交易日/);
  assert.deepEqual(built(formOf(body)), body);
  assert.ok(wrong({ ...form, exposure: '101', cap: '0' }).cap);
  assert.ok(wrong({ ...form, trend: '1' }).trend);
  assert.ok(wrong({ ...form, momentum: '0', volatility: '0', drawdown: '0' }).momentum);
  assert.equal(bodyWithout(body, [C]).method.count, 2);
});

test('a Python weight function keeps its source, numeric arguments and warm-up separate from portfolio weights', () => {
  const form = { ...list(A, C, D), way: 'code', codeName: 'Example', source: 'def weights(closes, n=2):\n    return None',
    warmup: '90', every: 'week', params: 'n=3', weights: { [A]: '5' } };
  const body = built(form);
  assert.deepEqual(body.method, { kind: 'code', name: 'Example', source: form.source, lookback: 90, params: { n: 3 } });
  assert.ok(body.stocks.every((item) => item.weight === null));
  assert.deepEqual(built(formOf(body)), body);
  for (const params of ['held=4', 'turnover=0', 'closes=6', 'n=1,n=2', 'n=1e999', 'n=a', 'n=1+1']) {
    assert.ok(wrong({ ...form, params }).params, params);
  }
  assert.ok(wrong({ ...form, source: ' ' }).source);
  assert.ok(wrong({ ...form, warmup: '751' }).warmup);
  assert.equal(built({ ...form, way: 'equal' }).method.source, undefined);
});
