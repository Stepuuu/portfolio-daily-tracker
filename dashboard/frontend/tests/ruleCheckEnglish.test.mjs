// 按规则对账 in English: the amount stands where the sentence needs it, one and many, and no Chinese is left over. The Chinese is in
// ruleCheck.test.mjs. The language is settled before the modules are read, as in main.tsx.
import assert from 'node:assert/strict';
import { readFileSync, readdirSync } from 'node:fs';
import test from 'node:test';
import { setLanguage } from '../src/lib/i18n.ts';

const areas = readdirSync(new URL('../src/i18n/en/', import.meta.url)).filter((name) => name !== 'index.ts');
setLanguage('en', Object.assign({}, ...(await Promise.all(areas.map((name) => import(`../src/i18n/en/${name}`)))).map((area) => area.default)));
const {
  answerFigures, answerNotes, answerSentence, beginsText, buyWorking, departedLine, firstSentence, groundLine, heldText, notHisLine, partSum, passedText, purchaseText, ruleCell, ruleName, saleEnded, saleParts,
  saleWorking, soldSince, statusWord, whyBought, yourCell,
} = await import('../src/features/trades/rule.ts');
const { sentenceText } = await import('../src/features/trades/model.ts');

// The service would answer in English too: its texts, and the names, are not what is looked at here.
const answer = JSON.parse(readFileSync(new URL('./fixtures/ruleCheck.json', import.meta.url), 'utf8').replace(/收盘价小于 9\.5/g, 'close below 9.5')
  .replace(/收盘价大于 10\.1/g, 'close above 10.1').replace(/示例/g, 'Demo ').replace(/银行/g, 'Bank').replace(/电子/g, 'Devices').replace(/食品/g, 'Foods').replace(/地产/g, 'Estates'));

test('the sentence, what stands under it and the first departure', () => {
  assert.equal(sentenceText(answerSentence(answer)),
    'Since the rule was saved you did not follow it 1 time; 5 more trades from before that are unlike it. Deviations total -¥549.76. Sold on time (2) contributed -¥426.28. Overall difference: -¥976.04.');
  assert.equal(sentenceText(departedLine(answer)), 'Of this, what was not sold, sold late, sold early or bought unlike the rule comes to -¥549.76 together.');
  const own = structuredClone(answer);
  own.counts.before_rule = 0;
  assert.equal(sentenceText(answerSentence(own)), 'You did not follow the rule 6 times. Deviations total -¥549.76. Sold on time (2) contributed -¥426.28. Overall difference: -¥976.04.');
  assert.equal(firstSentence(own), 'The first sale unlike the rule: on 2026-03-05 you sold 500 shares of Demo Bank, when the rule had not asked for a sale.');
  const ready = { ...own, rule: { ...own.rule, kind: 'ready' } };
  assert.equal(sentenceText(answerSentence(ready)), 'Compared with following this rule from beginning to end, you now have ¥976.04 less.');
  assert.equal(firstSentence(ready), 'For example Demo Bank: you sold 500 shares on 2026-03-05, when the rule would not have sold yet.');
  assert.equal(groundLine(answer, false), '6 purchases compared, up to the close of 2026-03-25; 1 trade just booked, compared once there is a close; 2 items were not compared.');
  assert.equal(notHisLine(answer), 'The rule was saved on 2026-03-15. The 5 times before that are only a look back, not a rule you did not keep.');
  const once = structuredClone(own);
  for (const [name, part] of Object.entries(once.total.parts)) part.count = name === 'late' ? 1 : 0;
  assert.equal(sentenceText(answerSentence(once)), 'You did not follow the rule 1 time. So far you have ¥976.04 less than by the rule all the way.');
});

test('his own rule: from when, stopped and begun again, and before its first close', () => {
  const spans = [{ from: '2026-03-02', until: '2026-03-10' }, { from: '2026-03-12', until: null }];
  const mine = (some) => ({ ...answer, counts: { ...answer.counts, before_rule: 0 }, rule: { ...answer.rule, id: 'mine', kind: 'mine', name: 'Out below 9.5', spans: some } });
  assert.equal(sentenceText(answerSentence(mine(spans.slice(1)))), 'Since you set this rule on Mar 12 you did not follow it 6 times. Deviations total -¥549.76. Sold on time (2) contributed -¥426.28. Overall difference: -¥976.04.');
  assert.match(sentenceText(answerSentence(mine(spans))), /^In the time of your rule \(Mar 2 to Mar 10, from Mar 12 on\) you did not follow it 6 times\./);
  assert.equal(ruleName(mine(spans).rule, [], '2026-03-13'), 'My rule: Out below 9.5 (from Mar 12 on)');
  assert.equal(ruleName({ ...mine(spans.slice(0, 1)).rule, until: '2026-03-10' }, [], '2026-03-13'), 'Out below 9.5 (Mar 2 to Mar 10)');
  const begins = beginsText({ ...mine(spans), waiting: { stocks: 6, starts: { a_share: '2026-03-16', us: '2026-03-13' } } }, '2026-03-13');
  assert.deepEqual(begins, { title: 'Your rule counts from the next trading day on (A-shares Mar 16, US in the evening of Mar 13); come back after that close',
    description: 'The 6 stocks you hold now are followed from the close at which it takes over.' });
});

test('no Chinese in the facts, the rows and their working', () => {
  const split = answer.rows.map((row) => ({
    ...row, splits: [{ day: '2026-03-10', ratio: '2' }], shares: { rule: '1', actual: '2' }, rule: { ...row.rule, reason: 'stop', own: { day: '2026-03-02', price: '9' } }, actual: { ...row.actual, tax: '5' },
  }));
  const texts = [
    ...answerNotes({ ...answer, from: '2026-01-01', funds: true }).map(sentenceText), whyBought({ ...answer.bought[0], why: 'sold_since', last_signal: null }),
    ...[true, false].map((stopped) => saleEnded({ ...answer.rows[0], actual: { ...answer.rows[0].actual, day: null }, again: null, ended: { day: '2026-03-13', close: '9', from: '2026-03-02', until: '2026-03-13', stopped } })),
    ...['50', '5000'].flatMap((quantity) => { const [held] = answer.rows.filter(({ status }) => status === 'missed'); const later = [{ side: 'sell', ticker: held.ticker, account: held.account, quantity, day: '2026-03-26' }]; return heldText(held, soldSince({ rows: [held], later }).get(held.id)); }),
    ...answerFigures(answer).flatMap(({ label, note }) => [label, note]), ...saleParts(answer).map((part) => sentenceText(partSum(answer, part))),
    ...split.flatMap((row) => [purchaseText(row), ...yourCell(row), ...saleWorking(row, answer.stocks[0]).flatMap(({ who, text, notes }) => [who, text, ...(notes ?? [])])]),
    ...answer.rows.flatMap((row) => [statusWord(row), ...ruleCell(row), ...yourCell(row), passedText(row, 3), ...saleWorking(row, answer.stocks[0]).flatMap(({ who, text, steps, notes }) => [who, text, steps ?? '', ...(notes ?? [])])]),
    ...answer.bought.flatMap((row) => [whyBought(row), ...buyWorking(row).flatMap(({ who, text, steps }) => [who, text, steps ?? ''])]),
  ];
  assert.ok(texts.length > 80);
  for (const text of texts) assert.doesNotMatch(text, /[\u3000-\u303f\u3400-\u9fff\uff00-\uffef]|undefined|null/);
});
