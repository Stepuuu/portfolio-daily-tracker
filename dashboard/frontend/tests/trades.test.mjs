// Run from the repository root: node --experimental-strip-types --test "dashboard/frontend/tests/*.test.mjs"
// 交易复盘: the address, the sentences, the figures that add up, the stocks that are left out, the realised results by
// currency, and one stock's lines, marks and trades, on the fictional answers of tests/fixtures/trades.json.
import assert from 'node:assert/strict';
import { readFileSync, readdirSync } from 'node:fs';
import { dirname, join } from 'node:path';
import test from 'node:test';
import { fileURLToPath } from 'node:url';
import { decSum } from '../src/features/ledger/decimal.ts';
import {
  DEFAULT_VIEW, FIRST_STOCKS, averageText, comparesSales, countedTrades, effectEstimates, effectRows, everHeld, everyEffectEstimated, everyEstimated, newestFirst, priceText,
  readView, realizedRows, reviewLines, reviewSentence, sellNames, sentenceText, stillHeld, summaryFacts, summarySentence, tradeMarks, tradeNote, tradePrice, tradeText,
  withheldGroups, writeView,
} from '../src/features/trades/model.ts';

const HERE = dirname(fileURLToPath(import.meta.url));
const SRC = join(HERE, '..', 'src');
const { summary, review } = JSON.parse(readFileSync(join(HERE, 'fixtures', 'trades.json'), 'utf8'));
const said = (parts) => (parts === null ? null : sentenceText(parts));
const total = (change) => ({ ...summary, total: { ...summary.total, ...change } });

// ---------------------------------------------------------------------------------------------- the address

test('the address holds the period and the account; the whole history is the start', () => {
  const read = (text) => readView(new URLSearchParams(text));
  const write = (text, change) => writeView(new URLSearchParams(text), change).toString();
  assert.deepEqual(read(''), DEFAULT_VIEW);
  assert.deepEqual(DEFAULT_VIEW, { range: 'all', account: null });
  assert.deepEqual(read('range=2w&account='), DEFAULT_VIEW, 'nonsense reads as the default');
  assert.deepEqual(read(write('', { range: '3m', account: '波段账户' })), { range: '3m', account: '波段账户' });
  assert.equal(write('range=3m&x=1', { range: 'all' }), 'x=1', 'defaults leave the address, other parameters stay');
  assert.equal(write('range=3m', { account: 'a' }), 'range=3m&account=a', 'a change keeps the rest');
});

// ---------------------------------------------------------------------------------------------- the overview

test('one sentence says whether the trades helped, with dividends on both sides', () => {
  assert.equal(said(summarySentence(summary)), '从 2026-10-28 到现在，你的买卖让股票部分比不动多赚 ¥457.00。');
  assert.equal(said(summarySentence(summary, '波段账户')), '从 2026-10-28 到现在，你在「波段账户」的买卖让股票部分比不动多赚 ¥457.00。');
  const amount = summarySentence(summary).find((part) => part.kind === 'amount');
  assert.equal(amount.sign, 1);
  const say = (actual, untouched, effect, dividends = '0') =>
    said(summarySentence(total({ actual_cny: actual, untouched_cny: untouched, effect_cny: effect, dividends_cny: dividends }))).replace(/^.*股票部分/, '');
  assert.equal(say('100', '400', '-300'), '比不动少赚 ¥300.00。');
  assert.equal(say('-100', '-400', '300'), '比不动少亏 ¥300.00。', 'a smaller loss is not a gain');
  assert.equal(say('-400', '-100', '-300'), '比不动多亏 ¥300.00。');
  assert.equal(say('-100', '200', '-300'), '比不动少赚 ¥300.00。');
  assert.equal(say('100', '-250', '300', '50'), '比不动多赚 ¥300.00。', 'without trading there would have been dividends too');
  assert.equal(say('150', '100', '0', '50'), '和不动一样。');
});

test('without trades or without a comparison there is no sentence, never a zero', () => {
  assert.equal(summarySentence(total({ trades: 0 })), null);
  assert.equal(summarySentence({ ...summary, from: null }), null);
  assert.equal(summarySentence(total({ actual_cny: null, untouched_cny: null, effect_cny: null, dividends_cny: null, reason: '没有报价' })), null);
});

test('the facts under it: a thin sample and what is left out are warnings, estimates are counted', () => {
  const facts = summaryFacts(summary);
  assert.deepEqual(facts.map((fact) => fact.warn), [true, false, true]);
  // The amounts are those of three stocks with 5 trades; the fourth one, with 2, is withheld.
  assert.equal(facts[0].text, '只有 5 笔买卖（卖出 3 笔），样本太少，只供回看。');
  assert.equal(facts[1].text, '其中 1 笔来自账本之前的每日快照：按当日收盘价估算，没有手续费。');
  assert.match(facts[2].text, /^另有 1 只股票（2 笔买卖）不能可靠地比较/);
  assert.deepEqual(countedTrades(summary), { trades: 5, sells: 3, left: 2 });
  assert.equal(countedTrades(summary).sells, summary.sells.filter((sell) => sell.effect !== null).length, 'as many as have an effect');
  const plain = summaryFacts({ ...total({ sample: 'ok', trades: 12, sells: 0, estimated_trades: 0 }), withheld: 0 });
  assert.deepEqual(plain, [{ text: '共 12 笔买卖（还没有卖出）。', warn: false }]);
  assert.match(summaryFacts(total({ estimated_trades: 5 }))[1].text, /全部来自账本之前的每日快照/);
  assert.ok(!summaryFacts(total({ effect_cny: null })).some((fact) => /没有算进来/.test(fact.text)), 'the sentence says that already');
  assert.deepEqual(summaryFacts(total({ trades: 0 })), []);
});

test('the stocks add up to the effect of the trades; those left out are listed with their reason, not as zero', () => {
  const { rows, rest, untouched } = effectRows(summary);
  assert.deepEqual(rows.map((row) => row.ticker), ['SHE:309999', 'SHA:609999', 'NASDAQ:DEMOA'], 'what made the result stands first');
  assert.equal(decSum(rows.map((row) => row.amount)), '457');
  assert.deepEqual([rest, untouched], [[], 0]);
  assert.equal(rows[0].sub, '卖 1 次 · 含估算 · 已清仓');
  assert.equal(rows[1].sub, '买 2 次 · 卖 1 次');
  assert.deepEqual(withheldGroups(summary.rows), [{ reason: '可能有拆分，待核对', stocks: [{ ticker: 'SHA:DEMOM', name: '示例新材' }] }]);
  const suspended = summary.rows.map((row) => (row.withheld_reason ? { ...row, withheld_reason: '没有可用的现价：模拟行情：停牌' } : row));
  assert.equal(withheldGroups(suspended)[0].reason, '没有可用的现价：模拟行情，停牌', 'one colon to a sentence');
});

test('a long list keeps the largest effects of either sign in sight, and its rows still add up', () => {
  const effects = [5, -900, 40, 800, -7, 3, 60, -50, 20, 11, -13, 2, 1, 0, 700];
  const rows = effects.map((effect, index) => ({ ...summary.rows[0], ticker: `SHA:60${1000 + index}`, name: '', effect_cny: `${effect}`, buys: 1, sells: 0 }));
  const idle = { ...summary.rows[0], ticker: 'SHA:601999', effect_cny: '0', buys: 0, sells: 0 };
  const whole = `${effects.reduce((sum, effect) => sum + effect, 0)}`;
  const list = effectRows({ ...total({ effect_cny: whole }), rows: [...rows, idle] });
  assert.equal(list.rows.length, FIRST_STOCKS);
  assert.equal(list.rows.length + list.rest.length, effects.length);
  assert.equal(list.untouched, 1, 'a stock nobody traded is counted, not listed');
  assert.deepEqual(list.rows.map((row) => row.amount), ['800', '700', '60', '40', '20', '11', '-7', '-13', '-50', '-900']);
  assert.equal(decSum([...list.rows.map((row) => row.amount), list.restAmount]), whole);
  assert.equal(list.rows[0].label, list.rows[0].ticker.replace('SHA:', ''), 'without a name the code stands in');
  // After a loss the worst stands first.
  const loss = effectRows({ ...total({ effect_cny: '-1' }), rows: rows.slice(0, 5) });
  assert.deepEqual(loss.rows.map((row) => row.amount), ['-900', '-7', '5', '40', '800']);
  assert.equal(effectRows({ ...summary, rows: rows.slice(0, FIRST_STOCKS + 1) }).rest.length, 0, 'one more row takes no more room than 其余 1 只');
});

test('estimates other than trades from snapshots say what they are', () => {
  const rows = [
    { ...summary.rows[0], estimated: true, estimated_reason: '2 笔成交按每日快照估算' },
    { ...summary.rows[1], estimated: true, estimated_reason: '起点 2026-11-12 的价格是估算' },
    { ...summary.rows[3], estimated: true, estimated_reason: '起点 2026-11-12 的价格是估算' },
  ];
  assert.deepEqual(
    effectEstimates(rows), { lines: ['1 只：起点那天的价格是估算'], details: [{ reason: '起点 2026-11-12 的价格是估算', names: ['Example Devices'] }] },
    'a stock that is left out needs no note',
  );
  assert.deepEqual(effectEstimates(summary.rows), { lines: [], details: [] }, 'trades read from snapshots are counted above the list');
  // Every stock has a quote of its own minute: one line, the minutes behind it.
  const quoted = summary.rows.slice(0, 3).map((row, index) => ({
    ...row, estimated: true, estimated_reason: '现价或汇率未经核实', estimated_detail: `现价或汇率未经核实：行情时间 12-23 15:0${index}（北京时间）`,
  }));
  assert.deepEqual(effectEstimates(quoted).lines, ['3 只：现价或汇率未经核实']);
  assert.equal(effectEstimates(quoted).details.length, 3);
  const three = quoted.map((row, index) => ({ ...row, estimated_reason: ['示例原因甲', '示例原因乙', '示例原因丙'][index] }));
  assert.equal(effectEstimates(three).lines.length, 2, 'never more than two');
});

test('a mark on every row is said once instead', () => {
  const marked = summary.rows.map((row) => ({ ...row, estimated: true }));
  assert.equal(everyEffectEstimated(marked), true);
  assert.equal(everyEffectEstimated(summary.rows), false);
  assert.ok(effectRows({ ...summary, rows: marked }).rows.every((row) => !row.sub.includes('含估算')));
  assert.ok(effectRows(summary).rows.some((row) => row.sub.includes('含估算')));
  assert.equal(everyEstimated([{ estimated: true }, { estimated: true }]), true);
  assert.equal(everyEstimated([{ estimated: true }]), false, 'a single row keeps its mark');
  assert.equal(everyEstimated([]), false);
});

test('a sale has a name: its own, the one its stock has elsewhere, else the bare code', () => {
  const nameless = { ...summary.sells[0], name: summary.sells[0].ticker };
  assert.equal(sellNames(summary)(nameless), 'Example Devices');
  assert.equal(sellNames({ rows: [], sells: [nameless] })(nameless), 'DEMOA');
  assert.equal(sellNames({ rows: [], sells: [] })({ ticker: 'SHA:609999', name: '' }), '609999');
});

test('a price read from a snapshot is rounded like a close; a recorded one keeps its digits', () => {
  const rounded = tradePrice({ price: '206.88999939', estimated: true }, 'CNY', 'SHA:609999');
  assert.deepEqual([rounded.text, rounded.full], ['¥206.89', '¥206.88999939']);
  assert.equal(tradePrice({ price: '206.8899', estimated: false }, 'CNY', 'SHA:609999').text, '¥206.8899');
  assert.equal(tradeText({ side: 'buy', quantity: '100', price: '12.60000038', estimated: true }, 'CNY', 'SHA:609999').text, '买入 100 股 @ ¥12.60');
});

test('realised results stay by currency', () => {
  const more = { ...summary, realized: { USD: summary.realized.USD, JPY: summary.realized.CNY, HKD: summary.realized.CNY, CNY: summary.realized.CNY } };
  assert.deepEqual(realizedRows(more).map((row) => row.currency), ['CNY', 'HKD', 'USD', 'JPY']);
  assert.deepEqual(realizedRows(summary).map((row) => [row.currency, row.amount, row.sells]), [['CNY', '200.00', 1], ['USD', '174.00', 1]]);
});

// ---------------------------------------------------------------------------------------------- one stock

const unsold = {
  ...review, trades: review.trades.filter((trade) => trade.side === 'buy'),
  summary: { ...review.summary, kept_pnl: '400', sell_effect: '0' },
};
const held = {
  ...review, points: [], reason: '2026-12-09 的成交价不在当天的范围内',
  summary: { ...review.summary, actual_pnl: null, kept_pnl: null, sell_effect: null, index_pnl: null },
  trades: review.trades.map((trade) => ({ ...trade, effect: null, bought_back: null })),
};

test('the sentence about a stock: the sales against keeping, or without a sale the index', () => {
  assert.equal(said(reviewSentence(review)), '你的卖出比一直没卖多赚 ¥100.00。');
  assert.equal(said(reviewSentence({ ...review, summary: { ...review.summary, kept_pnl: '400' } })), '到现在为止，你的卖出和一直没卖结果一样。');
  assert.equal(said(reviewSentence(unsold)), '你没有卖过，比同样的钱买虚构沪深300多赚 ¥375.00。');
  assert.equal(said(reviewSentence({ ...unsold, currency: 'HKD', summary: { ...unsold.summary, actual_pnl: '-20', index_pnl: '-5' } })), '你没有卖过，比同样的钱买虚构沪深300多亏 HK$15.00。');
  assert.match(said(reviewSentence({ ...unsold, summary: { ...unsold.summary, index_pnl: null } })), /还没有可以比较的/);
  assert.equal(reviewSentence(held), null, 'withheld: no sentence');
  assert.deepEqual([comparesSales(review), comparesSales(unsold), comparesSales(held)], [true, false, false]);
  // A sale after the last close waits: there is nothing to say about it yet.
  assert.equal(comparesSales({ ...review, trades: review.trades.map((trade) => ({ ...trade, effect: null })) }), false);
});

test('a stock nobody held shows nothing; whether it is still held picks the backtest link', () => {
  assert.ok(everHeld(review) && everHeld(held));
  assert.ok(!everHeld({ ...review, from: null, trades: [] }));
  assert.deepEqual([stillHeld(review), stillHeld(held)], [true, false]);
  assert.equal(stillHeld({ ...review, points: [{ ...review.points[0], quantity: '0' }] }), false);
});

test('the lines are the API\'s own figures, the owner\'s first; what cannot be compared has no line', () => {
  const lines = reviewLines(review);
  assert.deepEqual(lines.map((line) => line.id), ['actual', 'kept', 'index']);
  assert.deepEqual([lines[0].values.at(-1), lines[0].display.at(-1), lines[1].display.at(-1)], [400, '+¥400.00', '+¥300.00']);
  assert.ok(lines.every((line) => line.values.length === review.points.length && line.display.length === review.points.length));
  assert.deepEqual(reviewLines(unsold).map((line) => line.id), ['actual', 'index'], 'without a sale 一直没卖 is the same line');
  const alone = { ...review, points: review.points.map((point) => ({ ...point, index_pnl: null })) };
  assert.deepEqual(reviewLines(alone).map((line) => line.id), ['actual', 'kept']);
});

test('trades are marked on their day; one after the last close is not on the chart', () => {
  const trades = [...review.trades, { ...review.trades[0], date: '2026-12-24' }, { ...review.trades[0], estimated: true, date: '2026-12-10', price: '11.6' }];
  assert.deepEqual(tradeMarks({ ...review, trades }), [
    { index: 0, kind: 'event', label: '买入 100 股 @ ¥10.00' },
    { index: 2, kind: 'event', label: '卖出 100 股 @ ¥12.00' },
    { index: 4, kind: 'event', label: '买入 100 股 @ ¥11.00' },
    { index: 3, kind: 'estimated', label: '买入 100 股 @ ¥11.60（估算）' },
  ]);
});

test('a trade says why it is not compared, not again that it is an estimate', () => {
  const reason = '账本记账之前的变化';
  assert.equal(tradeNote(review.trades[0]), null);
  assert.equal(tradeNote({ ...review.trades[0], reason, estimated_reason: reason }), null);
  assert.equal(tradeNote({ ...review.trades[0], reason: '成交日的收盘价还没有', estimated_reason: reason }), '成交日的收盘价还没有');
  assert.deepEqual(newestFirst(review.trades).map((trade) => trade.date), ['2026-12-11', '2026-12-09', '2026-12-07']);
  assert.equal(review.trades[0].date, '2026-12-07', 'the answer itself is left alone');
});

test('recorded prices keep their digits; averages get three places unless they are a price', () => {
  assert.deepEqual([priceText('95.4', 'CNY').text, priceText('0.789', 'HKD').text, priceText('1.3295', 'CNY').text], ['¥95.40', 'HK$0.789', '¥1.3295']);
  assert.equal(priceText('257.8', 'HKD').text, 'HK$257.800');
  assert.deepEqual([averageText('95.15', 'CNY').text, averageText('98.860000', 'CNY').text, averageText('52.1553402343750003125', 'CNY').text], ['¥95.15', '¥98.86', '¥52.155']);
  // A fund's price has three places and its cost four, as on 今日 and in 持仓与成本.
  assert.deepEqual([averageText('1.2885', 'CNY', 'SHA:510000').text, averageText('1.2885', 'CNY', 'SHA:600000').text], ['¥1.2885', '¥1.289']);
  assert.equal(averageText('1.288', 'CNY', 'SHA:510000').text, '¥1.288');
  assert.equal(averageText('52.1553', 'CNY').full, '¥52.1553');
});

// ---------------------------------------------------------------------------------------------- the rules for the pages

const files = ['pages/trades', 'components/trades', 'features/trades'].flatMap((folder) =>
  readdirSync(join(SRC, folder)).filter((name) => name.includes('.')).map((name) => [`${folder}/${name}`, readFileSync(join(SRC, folder, name), 'utf8')]));

test('no advice about trades, and no binary rounding of a figure', () => {
  for (const [name, source] of files) {
    assert.doesNotMatch(source, /应该|建议|止损|目标价|仓位/, name);
    source.split('\n').forEach((line, index, lines) => {
      if (!/parseFloat|\bNumber\(|toFixed|Math\.round|digits:\s*\d/.test(line)) return;
      assert.ok(/exact-ok:/.test(line) || /exact-ok:/.test(lines[index - 1] ?? ''), `${name}:${index + 1} turns a figure into a binary number`);
    });
  }
});

test('what the comparison leaves out is said on the page', () => {
  const source = files.map(([, text]) => text).join('\n');
  for (const words of ['不含现金汇率和基金', '不买则留现金', '估算的成交用当日收盘价，没有手续费', '不含分红和单独记录的费用']) assert.ok(source.includes(words), words);
});
