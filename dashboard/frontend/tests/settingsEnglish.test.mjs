// Run from the repository root: node --experimental-strip-types --test "dashboard/frontend/tests/*.test.mjs"
// 设置 in English: what is stored stays Chinese and is shown in English, and the documents open in English.
import assert from 'node:assert/strict';
import { existsSync } from 'node:fs';
import { dirname, join } from 'node:path';
import test, { after } from 'node:test';
import { fileURLToPath } from 'node:url';
import { setLanguage } from '../src/lib/i18n.ts';
import words from '../src/i18n/en/settings.ts';
import common from '../src/i18n/en/common.ts';
import ledger from '../src/i18n/en/ledger.ts';

// The tables are made when their module is read, so the language is settled first, as in main.tsx.
setLanguage('en', { ...common, ...ledger, ...words });
const memory = await import('../src/features/settings/memory.ts');
const { DOC_LINKS } = await import('../src/features/settings/about.ts');
const { calendarLine, cacheFacts } = await import('../src/features/settings/data.ts');
const { OFF, ON, routineRows } = await import('../src/features/settings/routines.ts');
after(() => setLanguage('zh'));

const CHINESE = /[\u3400-\u9fff]/;
const REPO = join(dirname(fileURLToPath(import.meta.url)), '..', '..', '..');

test('sectors are saved in Chinese and shown in English; one written by hand stays as it is', () => {
  assert.ok(memory.SECTORS.includes('半导体'));
  assert.equal(memory.sectorName('半导体'), 'Semiconductors');
  for (const sector of memory.SECTORS) assert.doesNotMatch(memory.sectorName(sector), CHINESE, sector);
  assert.equal(new Set(memory.SECTORS.map(memory.sectorName)).size, memory.SECTORS.length);
  assert.equal(memory.sectorName('旧板块'), '旧板块');
  const saved = memory.profileForm(undefined);
  assert.deepEqual(memory.profileChanges(saved, { ...saved, sectors: ['半导体'] }).add, ['半导体'], 'the stored name is what is sent');
});

test('a document with an English version opens in it', () => {
  const files = DOC_LINKS.map((doc) => doc.href.split('/blob/main/')[1]);
  assert.deepEqual(files.filter((file) => /_CN\.md$/.test(file)), []);
  for (const file of files) assert.ok(existsSync(join(REPO, file)), file);
});

test('the calendar, the cache and the daily jobs in English', () => {
  assert.equal(calendarLine([2024, 2026], null).text, '2024, 2026 covered · from 2027 assumed from weekdays');
  assert.deepEqual(calendarLine([2026], '2027-03-02'), { text: '2026 covered · this year (2027) assumed from weekdays', warn: true });
  assert.deepEqual(cacheFacts({ symbols: 2, total_rows: 900, earliest_date: '2026-01-05', latest_date: '2026-11-16' }).rows,
    [['Stocks', '2'], ['Daily prices', '900'], ['Dates', '2026-01-05 to 2026-11-16']]);
  const rows = routineRows({ routines: [{ kind: 'premarket', title: 'a' }, { kind: 'postmarket', title: 'b' }],
    settings: { premarket: { enabled: true, time: '08:45' }, postmarket: { enabled: false, time: '15:45' } } });
  assert.deepEqual(rows.map((row) => row.switch), [ON, OFF]);
  assert.deepEqual([ON, OFF], ['On', 'Off']);
});
