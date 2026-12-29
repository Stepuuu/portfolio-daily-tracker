// 买卖当时 in English: whole sentences, one and many, and no Chinese left over but what a source or he himself has written. The Chinese is in
// facts.test.mjs. The language is settled before the modules are read, as in main.tsx.
import assert from 'node:assert/strict';
import { readFileSync, readdirSync } from 'node:fs';
import test from 'node:test';
import { setLanguage } from '../src/lib/i18n.ts';

const areas = readdirSync(new URL('../src/i18n/en/', import.meta.url)).filter((name) => name !== 'index.ts');
setLanguage('en', Object.assign({}, ...(await Promise.all(areas.map((name) => import(`../src/i18n/en/${name}`)))).map((area) => area.default)));
const { boxOf, cardRows, fillsText, growthText, lineText, nextText, sourceText, tradeText, underLines } = await import('../src/features/facts/words.ts');
const { pictureOf, pricesOf } = await import('../src/features/facts/model.ts');

// The service answers in English too: its labels, the titles and the names are not what is looked at here.
const raw = readFileSync(new URL('./fixtures/facts.json', import.meta.url), 'utf8').replace(/("label": ")(\d{4}) [^"]*"/g, '$1$2 report"')
  .replace(/"(label|title|name)": "[^"]*[\u3400-\u9fff][^"]*"/g, '"$1": "Something"').replace(/长期账户|研究账户/g, 'Main');
const examples = JSON.parse(raw);
const CHINESE = /[\u3000-\u303f\u3400-\u9fff\uff00-\uffef]|undefined|null/;
const card = (example, at) => cardRows(example.trades[at], example).map((row) => [row.name, ...[row.left, row.right].flatMap((cell) => [cell.head, ...cell.small].map(lineText))]);

test('the sentences of the card and under the picture', () => {
  const { timeline: main, timeline_us: us, timeline_hk: hk, timeline_fund: fund } = examples;
  assert.equal(tradeText(main.trades[2], main), 'Buy 500 shares @ 12.40');
  assert.equal(fillsText(main.trades[3], main), '2 bookings that day, 600 shares together, average price 11.20');
  assert.deepEqual(card(main, 2), [
    ['Revenue growth (year to date)', '+17.2%', '2026 report, published Aug 28 20:14 Original', 'The report before: +24.0%', '+12.1%', '2026 report, published Oct 29 19:02 Original'],
    ['Net profit growth (year to date)', '+6.3%', 'The report before: +18.9%', '-4.5%'],
    ['Company events (60 days before)', '2 events', '08-28 Something', '07-14 Something', '27 other announcements Show the titles', '6 events since Show the titles'],
  ]);
  assert.equal(card(main, 0)[0][4], 'After it came: Something (Jan 22); see the original for its figures');
  assert.deepEqual(boxOf(us.trades[0], us).lines.map(lineText), [
    'Published in these days, unclear which came first: Aug 26 16:23 (New York) Something (8-K 2.02) Original; Aug 26 16:37 (New York) Something (10-Q) Original.',
    "The ledger says Aug 27. That can be New York's day or Beijing's, so what was published the day before counts as unclear too.",
  ]);
  assert.deepEqual(underLines(hk, { from: '2026-01-21', to: '2026-12-25', early: 1, bare: 2 }).map(lineText), [
    'Results figures of Hong Kong stocks are not connected yet. No announcements could be read after Oct 12: an empty place does not mean that nothing happened.',
    '1 earlier trade lies before these 3 years and is not drawn. 2 trades are not drawn: there is no price for their days.',
    'Your records begin on Jun 2, 2025. You held 300 shares by then; nobody knows when they were bought, so they are not drawn.',
  ]);
  assert.equal(tradeText(fund.trades[0], fund), 'Buy 2,000 units @ 3.950');
  assert.equal(nextText(examples.status.stocks[0].next, '2027-03-01'), 'Next results: around the evening of Mar 25 (annual report, booked for Mar 26, may still be moved)');
});

test('no Chinese in any of them', () => {
  const days = [];
  for (let day = Date.UTC(2024, 2, 1); day <= Date.UTC(2026, 11, 25); day += 864e5) if (new Date(day).getUTCDay() % 6) days.push(new Date(day).toISOString().slice(0, 10));
  const prices = pricesOf(days.map((date, at) => ({ date, close: 10 + Math.sin(at / 9) })));
  const never = { state: 'none', from: null, to: null, checked_at: null, reason: null, problem: null };
  const changed = (change) => { const copy = structuredClone(examples.timeline); change(copy, copy.lanes); return copy; };
  const all = [
    ...Object.entries(examples).filter(([name]) => name.startsWith('timeline')).map(([, example]) => example),
    changed((copy, lanes) => { copy.kind = 'maybe_fund'; lanes.company.figures = []; lanes.events.items = []; }),
    changed((copy, lanes) => { lanes.company = { cover: never, figures: [] }; Object.assign(lanes.events, { cover: never, items: [], minor: 0, other: 0 }); }),
    changed((copy, lanes) => { lanes.company.cover = { ...lanes.company.cover, reason: 'gap', to: '2026-10-12' }; Object.assign(lanes.events, { items: [], minor: 0, other: 0 }); }),
    changed((copy, lanes) => { lanes.company.cover.reason = 'waiting'; copy.trades.forEach((trade) => Object.assign(trade, { estimated: true, first_day: null })); }),
    changed((copy, lanes) => {
      copy.trades.forEach((trade) => { Object.assign(trade, { estimated: true, first_day: trade.last_day }); Object.assign(trade.company, { year_ago: 'f:2025-12-31', latest: null }); });
      lanes.company.figures.forEach((figure) => { figure.fresh = true; Object.assign(figure.revenue, { words: 'no_base', now: { growth: '1.0', seen: '2026-12-01' } }); });
    }),
  ];
  const texts = all.flatMap((example) => [
    ...underLines(example, { from: '2023-12-26', to: '2026-12-25', early: 2, bare: 1 }).map(lineText), sourceText(example, example.lanes.events.cover),
    ...example.trades.flatMap((trade, at) => [...card(example, at).flat(), ...boxOf(trade, example).lines.map(lineText), tradeText(trade, example), fillsText(trade, example) ?? '',
      ...pictureOf({ prices, facts: example, trade, width: 1114 }).values.map((value) => value.text)]),
  ]);
  for (const words of ['turned_profit', 'turned_loss', 'still_loss_more', 'still_loss_less', 'no_base', 'over_ten']) texts.push(growthText({ growth: null, words }));
  for (const before of [null, '2027-03-11']) for (const sure of ['booked', 'announced']) for (const today of ['2027-03-01', '2027-03-18']) texts.push(nextText({ day: '2027-03-18', report: 'fy', sure, before, url: null }, today));
  assert.ok(texts.length > 150);
  for (const text of texts) assert.doesNotMatch(text, CHINESE);
});
