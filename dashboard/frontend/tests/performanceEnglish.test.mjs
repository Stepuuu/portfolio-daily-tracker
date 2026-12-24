// 收益与回撤 and 交易复盘 in English: whole sentences, the causes read out of an English answer, and the words of a
// period. The language is settled before the modules are read, as in main.tsx; the Chinese is in performance.test.mjs.
import assert from 'node:assert/strict';
import { readFileSync, readdirSync } from 'node:fs';
import test from 'node:test';
import { setLanguage } from '../src/lib/i18n.ts';

const areas = readdirSync(new URL('../src/i18n/en/', import.meta.url)).filter((name) => name !== 'index.ts');
const words = Object.assign({}, ...(await Promise.all(areas.map((name) => import(`../src/i18n/en/${name}`)))).map((area) => area.default));
setLanguage('en', words);
const { causesOf, dayEstimates } = await import('../src/features/performance/estimates.ts');
const { allEstimatedText, headline, sourceEstimates, sourceRows } = await import('../src/features/performance/sources.ts');
const { monthText, periodWords } = await import('../src/features/performance/view.ts');
const { CURRENCY_NAME } = await import('../src/features/trades/model.ts');
const { contribution: chinese } = JSON.parse(readFileSync(new URL('fixtures/performance.json', import.meta.url), 'utf8'));

const CHINESE = /[\u3000-\u303f\u3400-\u9fff\uff00-\uffef]/;
const contribution = { ...chinese, rows: chinese.rows.map((row, index) => ({ ...row, name: `Example ${'ABCDEFGH'[index]}`, account: 'Core' })) };
const sentence = (data, period = periodWords('ytd', undefined)) => headline(data, period)
  .map((part) => (part.kind === 'text' ? part.text : part.kind === 'stock' ? part.name : part.bare ? part.value.replace('-', '') : part.value)).join('');

test('the sentence at the top is one English sentence, with a space before what is said of the estimates', () => {
  const text = sentence(contribution);
  assert.match(text, /^This year: a loss of 6708\.39, mainly from Example \w, Example \w, Example \w \(-14810\.44 together\); the most was gained on Example \w \(3567\.77\)\. The amounts of Example \w contain estimates\.$/);
  const [a, b, c, d] = contribution.rows;
  const none = { total: '0', cash_fx: '0', dividends_fees: '0', unexplained: '0' };
  const turned = {
    ...contribution, total: '-65557.53', uncovered: { ...contribution.uncovered, amount: '-74913.85' }, fund: { pnl: '0', estimated: false }, other: none,
    rows: [{ ...a, pnl: '21000.00' }, { ...b, pnl: '-9000.00' }, { ...c, pnl: '-3000.00', estimated: false }, { ...d, pnl: '356.32' }],
  };
  assert.match(sentence(turned, monthText('2026-03')),
    /^Mar 2026: a loss of 65557\.53, of which -74913\.85 before 2026-11-12, when there was no record of holdings; after that a profit of 9356\.32, mainly from Example A \(21000\); the most was lost on Example B \(-9000\)\.$/);
  const rest = { ...contribution, uncovered: null, total: '4600', rows: [{ ...a, pnl: '400' }], fund: { pnl: '100', estimated: false }, other: { ...none, total: '4100', unexplained: '4100' } };
  assert.equal(sentence(rest), 'This year: a profit of 4600, mainly from a difference that is not explained (4100).');
});

test('a period and a month are named in words', () => {
  assert.equal(monthText('2026-11'), 'Nov 2026');
  const range = (from) => ({ key: 'custom', from, to: '2026-12-23', base_date: from });
  assert.equal(periodWords('ytd', range('2026-03-13')), 'Since the first record on 2026-03-13');
  assert.equal(periodWords('2026-03', range('2026-03-13')), 'Mar 2026 (records only from 2026-03-13)');
});

test('the rows of the list have no Chinese but the names of the owner', () => {
  for (const by of ['holding', 'account', 'market']) {
    for (const row of sourceRows(contribution, { by, all: true, other: true, oneAccount: false, late: null })) {
      if (by !== 'account') assert.doesNotMatch(`${row.label} ${row.sub ?? ''}`, CHINESE);
    }
  }
  const every = { ...contribution, rows: contribution.rows.map((row) => ({ ...row, estimated: true })) };
  assert.doesNotMatch(allEstimatedText(every), CHINESE);
  assert.deepEqual(Object.values(CURRENCY_NAME), ['CNY', 'HKD', 'USD']);
});

test('the cause is found in the Chinese beside an English reason, and what is shown is the English', () => {
  const at = { ticker: 'SHA:DEMO', day: '2026-12-22', session: '2026-12-22' };
  assert.deepEqual(causesOf('行情时间 12-22 15:01（北京时间）', at).map((item) => item.cause.key), ['after']);
  const row = (key, text, original) => ({ key, ticker: `SHA:DEMO${key}`, name: `Example ${key}`, estimated: text, original });
  const after = ['Quote time 12-22 15:01 (Beijing time)', '行情时间 12-22 15:01（北京时间）'];
  const carried = ['Carried over from the snapshot of 12-21 16:40 (Beijing time)', '沿用快照 12-21 16:40（北京时间）'];
  const { lines, marks, details } = dayEstimates([row('1', ...after), row('2', ...after), row('3', ...carried)], [], '2026-12-22');
  assert.equal(lines.length, 1);
  assert.deepEqual([...marks], [['3', { label: 'Carried over', title: carried[0] }]]);
  for (const text of [...lines, ...details.map(({ reason }) => reason)]) assert.doesNotMatch(text, CHINESE);
});

test('a reason nobody has translated is shown as it is', () => {
  const rows = contribution.rows.map((row) => ({ ...row, estimated: true, estimated_reason: '示例原因甲', estimated_reason_original: undefined, estimated_detail: null }));
  const { lines, details } = sourceEstimates({ ...contribution, rows });
  assert.match([...lines, ...details.map(({ reason }) => reason)].join(' '), /示例原因甲/);
});
