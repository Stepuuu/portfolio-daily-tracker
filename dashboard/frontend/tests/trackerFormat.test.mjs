// Run from the repository root: node --experimental-strip-types --test "dashboard/frontend/tests/*.test.mjs"
import assert from 'node:assert/strict';
import { readFileSync, readdirSync } from 'node:fs';
import { dirname, join } from 'node:path';
import test from 'node:test';
import { fileURLToPath } from 'node:url';
import { fmtSignedWan, fmtWan, wanColumn } from '../src/lib/trackerFormat.ts';

const SRC = join(dirname(fileURLToPath(import.meta.url)), '..', 'src');

test('a missing value is said to be unavailable, never a zero', () => {
  for (const value of [null, undefined, NaN, Infinity, '', 'abc']) {
    for (const format of [fmtWan, fmtSignedWan]) assert.deepEqual(format(value), { text: '不可用' }, `${format.name}(${value})`);
  }
});

test('from 1万 on the amount is in 万, with the full amount one tap away', () => {
  assert.deepEqual(fmtWan('123456.78'), { text: '¥12.35万', full: '¥123,456.78', label: '¥123,456.78' });
  assert.equal(fmtWan('13101664.05').text, '¥1,310.17万');
  assert.equal(fmtWan('-1057219.35').text, '-¥105.72万');
  assert.equal(fmtSignedWan('25000').text, '+¥2.50万');
  assert.equal(fmtSignedWan('-25000').text, '-¥2.50万');
  assert.equal(fmtWan('250000000').text, '¥2.50亿');
  assert.equal(fmtWan('123456.789').full, '¥123,456.789', 'every digit of the value');
});

test('under 1万 the full amount is shown, and a real zero is a zero', () => {
  assert.deepEqual(fmtWan('9812.4'), { text: '¥9,812.40' });
  assert.deepEqual(fmtSignedWan('-4528.01'), { text: '-¥4,528.01' });
  assert.deepEqual(fmtSignedWan('0'), { text: '¥0.00' });
  assert.equal(fmtWan('0.003').text, '¥0.003', 'a nonzero amount never reads as zero');
  assert.equal(fmtWan('9999.996').text, '¥1.00万', 'what rounds to 1万 is 1万');
});

test('amounts under each other have one unit: 万 for all of them as soon as one needs it, or the full amounts', () => {
  const column = ['13101664.05', '9812.40', '-4528.01', '12.3', null];
  const format = wanColumn(column);
  assert.deepEqual(column.map((value) => format(value).text), ['¥1,310.17万', '¥0.98万', '-¥0.45万', '¥12.30', '不可用'], 'a few yuan never read as 0.00万');
  assert.deepEqual(format('9812.40'), { text: '¥0.98万', full: '¥9,812.40', label: '¥9,812.40' });
  assert.equal(format('250000000', { signed: true }).text, '+¥25,000.00万', 'not 亿 next to 万');
  const small = wanColumn(['9812.40', '-1.5']);
  assert.deepEqual(small('-1.5'), { text: '-¥1.50' });
  const full = wanColumn(column, true);
  assert.deepEqual(full('13101664.05', { signed: true }), { text: '+¥13,101,664.05' });
});

test('the page has no formatter of its own', () => {
  const page = readFileSync(join(SRC, 'pages', 'PortfolioTracker.tsx'), 'utf8');
  assert.match(page, /@\/lib\/trackerFormat/);
  const parts = readdirSync(join(SRC, 'components', 'performance')).map((name) => readFileSync(join(SRC, 'components', 'performance', name), 'utf8'));
  for (const source of [page, ...parts]) {
    assert.doesNotMatch(source, /const fmt\w*\s*=/);
    assert.doesNotMatch(source, /toLocaleString|Intl\.NumberFormat|['"`]万/);
  }
});
