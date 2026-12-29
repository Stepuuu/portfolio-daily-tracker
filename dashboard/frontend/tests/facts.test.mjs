// 买卖当时, the picture and the card on the stock page (src/features/facts, src/components/facts): the sides are those of the service, no mark
// ever stands on the wrong side of a trade, every sentence word for word, titles as text and links to one address only. The answers are
// the invented ones the service is held to as well (fixtures/facts.json); what it lacks is made by changing a copy.
import test, { after } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync, readdirSync } from 'node:fs';
import { register } from 'node:module';
import { fileURLToPath } from 'node:url';
import { join } from 'node:path';
import { createElement as h } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { labelWidth } from '../src/lib/chart.ts';
import { setLanguage } from '../src/lib/i18n.ts';
import {
  eventsNear, onDay, outside, pictureOf, pricesOf, reachable, sideOf, slotOf, tradeNear, tradeSlot, wantsYears, windowOf,
} from '../src/features/facts/model.ts';
import { boxOf, cardRows, fillsText, growthText, lineText, nextText, sourceText, stampText, tradeText, underLines } from '../src/features/facts/words.ts';

register('./renderHooks.mjs', import.meta.url);
const { FactsCard } = await import('../src/components/facts/FactsCard.tsx');
after(() => setLanguage('zh'));

const SRC = fileURLToPath(new URL('../src/', import.meta.url));
const examples = JSON.parse(readFileSync(new URL('./fixtures/facts.json', import.meta.url), 'utf8'));
const TIMELINES = Object.keys(examples).filter((name) => name.startsWith('timeline'));
/** A copy of an example, changed. */
const facts = (name = 'timeline', change = () => {}) => {
  const copy = structuredClone(examples[name]);
  change(copy);
  return copy;
};

/** Every weekday from December 2023 to the day of the examples. */
const DAYS = [];
for (let day = Date.UTC(2023, 11, 26); day <= Date.UTC(2026, 11, 25); day += 864e5) if (new Date(day).getUTCDay() % 6) DAYS.push(new Date(day).toISOString().slice(0, 10));
const PRICES = pricesOf(DAYS.map((date, at) => ({ date, close: 10 + Math.sin(at / 9) + at / 400 })));

// ---------------------------------------------------------------------------------------------- the sides

test('the page finds the same sides as the service', () => {
  let looked = 0;
  for (const name of TIMELINES) {
    const { trades, lanes, rules } = facts(name);
    for (const trade of trades) {
      const start = new Date(Date.parse(trade.day) - rules.window_days * 864e5).toISOString().slice(0, 10);
      const of = (side, items) => items.filter((item) => sideOf(item, trade) === side).map((item) => item.id).reverse();
      const { items } = lanes.events;
      assert.deepEqual(of('known', items.filter((item) => item.at.session >= start)), trade.events.known, trade.id);
      assert.deepEqual(of('same_day', items), trade.events.same_day, trade.id);
      assert.equal(of('later', items).length, trade.events.after, trade.id);
      assert.deepEqual(of('same_day', lanes.company.figures), trade.company.same_day);
      const { known, with: beside } = trade.company;
      if (known) assert.deepEqual(of('known', lanes.company.figures).slice(0, beside ? 2 : 1), [known, beside].filter(Boolean));
      looked += 1;
    }
  }
  assert.equal(looked, 8);
  // Worked out from snapshots, and nobody knows since when.
  const trade = { first_day: null, last_day: '2026-09-14' };
  const at = (session, part = 'before') => ({ at: { session, part } });
  assert.deepEqual([at('2020-01-02'), at('2026-09-14', 'during'), at('2026-09-15')].map((item) => sideOf(item, trade)), ['same_day', 'same_day', 'later']);
});

// ---------------------------------------------------------------------------------------------- the days

test('the picture shows one year with the chosen trade in it', () => {
  assert.deepEqual([slotOf('2023-01-01', DAYS), slotOf('2023-12-30', DAYS), DAYS[slotOf('2023-12-30', DAYS)], slotOf('2026-12-28', DAYS)], [-1, 4, '2024-01-01', DAYS.length]);
  assert.deepEqual(windowOf(732, null, false), [489, 732]);
  assert.deepEqual(windowOf(732, 489, false), [489, 732], 'inside of the last year');
  assert.deepEqual(windowOf(732, 488, false), [308, 552], '180 sessions before it, 63 after');
  assert.deepEqual(windowOf(732, 100, false), [0, 164]);
  assert.deepEqual(windowOf(732, 100, true), [0, 732]);
  assert.deepEqual(windowOf(40, 39, false), [0, 40]);
  assert.equal(PRICES.days.length, 732);

  const gap = DAYS.filter((day) => day < '2026-06-01' || day > '2026-06-19');
  const trades = ['2023-12-01', '2026-06-06', '2026-06-08', '2026-06-20', '2026-12-28', '2027-01-20'].map((day) => ({ day }));
  assert.deepEqual(trades.map(({ day }) => tradeSlot(day, gap)).map((slot) => gap[slot] ?? slot), ['early', 'bare', 'bare', '2026-06-22', gap.length, 'bare'], 'a weekend, days without prices, and a day whose close is still to come');
  const reach = reachable(trades, { days: gap, closes: [] });
  assert.deepEqual([reach.trades.map((trade) => trade.day), reach.early, reach.bare], [['2026-06-20', '2026-12-28'], 1, 3]);
  assert.deepEqual([facts(), facts('timeline_us'), facts('timeline', (copy) => { copy.trades = []; })].map(wantsYears), [true, false, false]);

  // An older trade: what came long after that year is not heaped up at its end.
  const old = facts('timeline', (copy) => { copy.trades[0] = { ...copy.trades[0], day: '2025-03-03', first_day: '2025-03-03', last_day: '2025-03-03' }; });
  const picture = pictureOf({ prices: PRICES, facts: old, trade: old.trades[0], width: 1114 });
  assert.deepEqual([picture.days[0] < '2025-03-03', picture.days.length, picture.slots, picture.events.length, picture.placed.length], [true, 244, 244, 0, 1]);
  assert.ok(picture.quiet && picture.band, 'the lane stays and says that it is empty');
  // Published on the evening of the last day: one place more.
  const evening = facts('timeline', (copy) => { copy.lanes.events.items.at(-1).at.session = '2026-12-28'; });
  const late = pictureOf({ prices: PRICES, facts: evening, trade: evening.trades[3], width: 1114 });
  assert.equal(late.slots, late.days.length + 1);
  assert.equal(pictureOf({ prices: pricesOf([{ date: '2026-12-25', close: 1 }]), facts: evening, trade: null, width: 1114 }), null);
  assert.equal(pictureOf({ prices: pricesOf([]), facts: evening, trade: null, width: 1114 }), null);
});

// ---------------------------------------------------------------------------------------------- the places

/** How many marks stand on another side of a trade mark than their publication. */
function wrongSides(picture) {
  let wrong = 0;
  for (const mark of picture.events) {
    if (mark.side === 'same_day') continue;
    for (const item of mark.items) {
      for (const trade of picture.trades) {
        const places = picture.placed.filter((placed) => trade.trades.includes(placed.trade)).map((placed) => picture.x(placed.at));
        if (item.x < Math.min(...places) - 0.01 && mark.x >= trade.x) wrong += 1;
        if (item.x > Math.max(...places) + 0.01 && mark.x <= trade.x) wrong += 1;
      }
    }
  }
  return wrong;
}

/** The labels of a picture: apart from each other, and none over the line. */
function checkValues(picture, name) {
  picture.values.forEach((value, at) => {
    assert.ok(value.x >= picture.left && value.x + value.width <= picture.width + 0.01, `${name}: ${value.text} leaves the picture`);
    for (const other of picture.values.slice(at + 1)) assert.ok(value.x + value.width < other.x || other.x + other.width < value.x, `${name}: ${value.text} over ${other.text}`);
    if (picture.line !== null) assert.ok(value.x > picture.line || value.x + value.width < picture.line, `${name}: ${value.text} over the line`);
  });
}

/** An owner with many trades and publications, all invented, always the same ones. */
function many(count, start) {
  let seed = start;
  const random = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
  const pick = (amount, make) => [...new Set(Array.from({ length: amount * 3 }, () => 60 + Math.floor(random() * (DAYS.length - 70))))].slice(0, amount).sort((a, b) => a - b).map(make);
  return facts('timeline', (copy) => {
    copy.trades = pick(count, (at, place) => ({
      ...copy.trades[0], id: `t${place}`, day: DAYS[at], first_day: DAYS[at], last_day: DAYS[at], side: place % 3 === 2 ? 'sell' : 'buy',
    }));
    copy.lanes.events.items = pick(40, (at, place) => ({ ...copy.lanes.events.items[0], id: `e${place}`, at: { session: DAYS[at], part: place % 7 ? 'before' : 'during' } }));
  });
}

test('40 trades, each chosen in turn, on a phone and on a computer, one year and three: no mark on another side of any trade', () => {
  let pictures = 0;
  for (const start of [7, 23, 101]) {
    const owner = many(40, start);
    for (const [width, long] of [[309, false], [309, true], [1114, false], [1114, true]]) {
      for (const trade of owner.trades) {
        const picture = pictureOf({ prices: PRICES, facts: owner, trade, width, long });
        const name = `${start}, ${width} px, ${trade.day}`;
        assert.equal(wrongSides(picture), 0, name);
        checkValues(picture, name);
        assert.ok(picture.line !== null && picture.trades.filter((mark) => mark.chosen).length === 1, name);
        assert.equal(picture.trades.find((mark) => mark.chosen).trades.length, 1, 'the chosen one stands alone');
        for (const mark of picture.events) {
          if (mark.side === 'same_day') assert.equal(mark.x, picture.line, 'what is open lies on the line');
          for (const item of mark.items) assert.equal(sideOf(item.event, trade), mark.side, 'the form tells the side of every one in it');
        }
        pictures += 1;
      }
    }
  }
  assert.equal(pictures, 480);
});

test('the labels of the examples stand as in the design', () => {
  const values = (name, at, width) => {
    const example = facts(name);
    const picture = pictureOf({ prices: PRICES, facts: example, trade: example.trades[at], width });
    checkValues(picture, name);
    assert.equal(wrongSides(picture), 0);
    return picture;
  };
  const texts = (picture) => picture.values.map((value) => value.text).sort();
  const desk = values('timeline', 2, 1114);
  assert.deepEqual(texts(desk), ['+12.1%', '+17.2%', '一季报 +24.0% · 年报 +27.8%', '没有核对到']);
  assert.deepEqual(desk.values.filter((value) => value.front).map((value) => value.text), ['+17.2%'], 'only the one in force is never faded');
  assert.deepEqual(desk.steps.map((step) => step.proven), [false, true, true, true]);
  assert.equal(values('timeline', 1, 1114).values.find((value) => value.front).text, '一季报 +24.0% · 年报 +27.8%');
  assert.equal(values('timeline', 1, 309).values.find((value) => value.front).text, '+24.0%', 'the longest that fits');
  assert.equal(labelWidth('+24.0%'), 46);
  const [marks, phone] = [desk, values('timeline', 2, 309)].map((picture) => picture.events.map((mark) => [mark.side, mark.items.length]));
  assert.deepEqual(marks.filter(([side]) => side === 'known').map(([, count]) => count), [1, 3, 1, 1, 1]);
  assert.ok(phone.length < marks.length);
  const sale = values('timeline', 3, 1114);
  assert.deepEqual(sale.events.filter((mark) => mark.side === 'same_day').map((mark) => [mark.x === sale.line, mark.items.length]), [[true, 1]]);
  assert.deepEqual(values('timeline_hk', 0, 1114).lanes.map((lane) => lane.id), ['events']);
  assert.deepEqual(values('timeline_fund', 0, 309).lanes, []);

  // No percentage: over 1000 %, and nothing to compare with. A figure that is not proven never appears, also not as the second name of a step.
  const words = facts('timeline', (copy) => {
    const [, annual, first, half] = copy.lanes.company.figures;
    Object.assign(annual.revenue, { grade: 'later' });
    Object.assign(first.revenue, { growth: '1100.0', words: 'over_ten' });
    Object.assign(half.revenue, { growth: null, words: 'no_base' });
  });
  const drawn = pictureOf({ prices: PRICES, facts: words, trade: null, width: 1114 });
  assert.deepEqual(texts(drawn), ['+12.1%', '没有可比的数', '没有核对到', '超过 10 倍'].sort());
  assert.ok(drawn.steps.every((step) => !/NaN|Infinity/.test(step.path)));
  assert.equal(drawn.line, null);
  assert.ok(drawn.events.every((mark) => mark.side === 'known'));
});

test('a click finds the nearest trade and everything near a mark', () => {
  const example = facts();
  const [, , trade] = example.trades;
  const picture = pictureOf({ prices: PRICES, facts: example, trade, width: 1114 });
  assert.equal(tradeNear(picture, picture.line + 21).trades[0], trade);
  assert.equal(tradeNear(picture, picture.line + 23), null);
  assert.equal(tradeNear(picture, picture.left, Infinity).trades[0], example.trades[0]);
  const evening = picture.events.find((mark) => mark.items.length === 3);
  assert.deepEqual(eventsNear(picture, evening.x).map((event) => event.title), ['2026年第一季度报告', '2025年度利润分配预案的公告', '2025年年度报告'], 'newest first');
  const day = picture.placed.find((item) => item.trade === trade).at;
  assert.deepEqual(onDay(picture, day).trades, [trade]);
  assert.deepEqual(onDay(picture, day).events.map((event) => event.title), ['2026年半年度报告'], 'published on Friday evening, new on Monday');
  // Two trades of one day in two accounts: a click takes the one that is not chosen yet.
  const twice = facts('timeline', (copy) => { copy.trades.splice(3, 0, { ...copy.trades[2], id: 'other', account: '研究账户' }); });
  const both = pictureOf({ prices: PRICES, facts: twice, trade: twice.trades[2], width: 1114 });
  assert.equal(tradeNear(both, both.line).trades[0].id, 'other');
  assert.deepEqual([outside(trade, { low: 12.2, high: 12.6 }), outside(trade, { low: 12.5, high: 12.9 }), outside(trade, { low: 11, high: 12.3 }), outside(trade, undefined)], [false, true, true, false]);
});

// ---------------------------------------------------------------------------------------------- the texts

const said = (cell) => [cell.head, ...cell.small].map(lineText).filter(Boolean);
/** The card of a trade: per row its name, the left column and the right one. */
const card = (example, at) => cardRows(example.trades[at], example).map((row) => [row.name, said(row.left), said(row.right)]);
const box = (example, at) => boxOf(example.trades[at], example).lines.map(lineText);
const NOW = { from: '2026-01-21', to: '2026-12-25', early: 0, bare: 0 };
const under = (example, shown = NOW) => underLines(example, shown).map(lineText);

test('the card of the examples, word for word', () => {
  const main = facts();
  assert.deepEqual(main.trades.map((trade) => tradeText(trade, main)), ['买入 1,000 股 @ 10.00', '买入 800 股 @ 12.90', '买入 500 股 @ 12.40', '卖出 600 股 @ 11.20']);
  assert.deepEqual(main.trades.map((trade) => fillsText(trade, main)), [null, null, null, '当天 2 笔，合计 600 股，均价 11.20']);
  assert.deepEqual(card(main, 2), [
    ['收入增速（年初至期末）', ['+17.2%', '2026 半年报，8 月 28 日 20:14 公布 原文', '上一期 +24.0%'], ['+12.1%', '2026 三季报，10 月 29 日 19:02 公布 原文']],
    ['净利润增速（年初至期末）', ['+6.3%', '上一期 +18.9%'], ['-4.5%']],
    ['公司大事（前 60 天）', ['2 件', '08-28 2026年半年度报告', '07-14 关于回购公司股份方案的公告', '另有 27 条其他公告 看标题'], ['之后 6 件 看标题']],
  ]);
  assert.deepEqual(card(main, 1)[0], ['收入增速（年初至期末）', ['+24.0%', '2026 一季报，4 月 27 日 20:06 公布 原文', '同一晚还公布了 2025 年报：+27.8%'], ['+12.1%', '2026 三季报，10 月 29 日 19:02 公布 原文']]);
  assert.deepEqual(card(main, 0).slice(0, 2), [
    ['收入增速（年初至期末）', ['那天最新的财报：2025年第三季度报告', '2025 年 10 月 30 日 18:33 公布 原文', '当时公布的数没有核对到', '之后还发过业绩预告（1 月 22 日），数字看原文'],
      ['+12.1%', '2026 三季报，10 月 29 日 19:02 公布 原文', '2025 三季报来源现在写 +30.9%，可能和当时公布的不一样']],
    ['净利润增速（年初至期末）', ['当时公布的数没有核对到'], ['-4.5%', '2025 三季报来源现在写 +26.0%，可能和当时公布的不一样']],
  ]);
  assert.deepEqual(card(main, 3)[0], ['收入增速（年初至期末）', ['+12.1%', '2026 三季报，10 月 29 日 19:02 公布 原文', '上一期 +17.2%'], ['还没有更新的财报']]);
  assert.deepEqual([box(main, 2), box(main, 3)], [[], ['当天公布，先后不明：12:10 关于重要事项停牌的公告 原文。', '账本只记了日期，看不出你卖在它前面还是后面。']]);

  const hk = facts('timeline_hk');
  assert.deepEqual(box(hk, 0), ['这笔是按每日快照推出来的，在 9 月 10 日到 9 月 14 日之间。这几天公布的都算「先后不明」。']);
  assert.deepEqual(card(hk, 0), [
    ['收入增速', ['那天最新的财报：截至2026年6月30日止六个月中期业绩公告', '8 月 19 日 12:19 公布 原文', '数字还没有接上'], ['后续财报没有取全']],
    ['公司大事（前 60 天）', ['2 件', '08-19 截至2026年6月30日止六个月中期业绩公告', '07-31 盈利警告', '另有 3 条其他公告 看标题'],
      ['按标题没有认出重要的，另有 4 条其他公告 看标题', '这段时间的公告没有取全，可能有遗漏']],
  ]);

  const us = facts('timeline_us');
  assert.deepEqual(box(us, 0), [
    '这几天公布，先后不明：8 月 26 日 16:23（纽约） 业绩公布（8-K 2.02） 原文；8 月 26 日 16:37（纽约） 定期报告（10-Q） 原文。',
    '账本写的是 8 月 27 日，可能是纽约的日期，也可能是北京的，所以前一天公布的也算「先后不明」。',
  ]);
  assert.equal(boxOf(us.trades[0], us).days, 'ask');
  assert.deepEqual(card(us, 0)[0], ['收入增速', ['那天最新的财报：定期报告（10-Q）', '5 月 20 日 16:41（纽约） 公布 原文', '数字还没有接上'], ['还没有更新的财报']]);
  const answered = facts('timeline_us_said');
  assert.deepEqual([box(answered, 0), boxOf(answered.trades[0], answered).days], [['这个账户的美股按纽约日期算'], 'said']);
  assert.deepEqual(card(answered, 0)[1][1].slice(0, 2), ['3 件', '08-26 定期报告（10-Q）']);
  const beijing = facts('timeline_us', (copy) => { copy.us_days['长期账户'] = 'shanghai'; });
  assert.equal(box(beijing, 0)[1], '这个账户的美股按北京日期算');

  const fund = facts('timeline_fund');
  assert.deepEqual([tradeText(fund.trades[0], fund), card(fund, 0), box(fund, 0)], ['买入 2,000 份 @ 3.950', [], []]);
});

test('the other texts of the card', () => {
  const change = (at, edit) => facts('timeline', (copy) => edit(copy, copy.trades[at], copy.lanes.company.figures));
  const left = (example, at, row = 0) => card(example, at)[row][1];
  const right = (example, at, row = 0) => card(example, at)[row][2];
  assert.deepEqual(left(change(2, (copy, trade) => Object.assign(trade.company, { known: null, before: null, report: null })), 2), ['那天还没有取到它的财报']);
  assert.ok(left(change(2, (copy, trade, figures) => { figures[3].fresh = true; }), 2).includes('刚公布，还可能更正'));
  assert.ok(left(change(2, (copy, trade) => { trade.company.year_ago = 'f:2025-12-31'; }), 2).includes('去年同期 +27.8%'));
  assert.equal(left(change(0, (copy) => { copy.lanes.company.cover.reason = 'waiting'; }), 0)[2], '当时公布的数还在核对，每天晚上核对一部分');
  // A figure changed since: today's value stands on the side of today only, whichever report it is.
  const changed = change(2, (copy, trade, figures) => {
    figures[3].revenue.now = { growth: '19.5', seen: '2026-11-02' };
    figures[4].revenue.now = { growth: '11.0', seen: '2026-11-20' };
  });
  assert.deepEqual(left(changed, 2), left(facts(), 2));
  assert.deepEqual(right(changed, 2).slice(2), ['后来改成 +11.0%', '2026 半年报后来改成 +19.5%']);
  // Only the day is known, and there is no page.
  const bare = change(2, (copy, trade, figures) => Object.assign(figures[3], { published: '2026-08-31', url: null }));
  assert.equal(left(bare, 2)[1], '2026 半年报，8 月 31 日 公布');
  const unnamed = change(0, (copy, trade) => { trade.company.report = null; });
  assert.deepEqual(left(unnamed, 0).slice(0, 2), ['那天最新的财报：2025 三季报', '2025 年 10 月 30 日 18:33 公布 原文']);
  const nothingNewer = change(0, (copy, trade) => { trade.company.latest = null; });
  assert.deepEqual(right(nothingNewer, 0), ['2026年第三季度报告', '10 月 29 日 19:02 原文', '当时公布的数没有核对到', '2025 三季报来源现在写 +30.9%，可能和当时公布的不一样']);
  // The newest report came out in the days of the trade.
  const open = change(3, (copy, trade) => Object.assign(trade.company, { known: 'f:2026-06-30', latest: 'f:2026-09-30', same_day: ['f:2026-09-30'], before: null }));
  assert.ok(right(open, 3).includes('先后不明'));
  assert.deepEqual(['turned_profit', 'turned_loss', 'still_loss_more', 'still_loss_less', 'no_base', 'over_ten'].map((words) => growthText({ growth: null, words })),
    ['扭亏', '由盈转亏', '继续亏损，亏得比去年多', '继续亏损，亏得比去年少', '去年同期没有可比的数', '超过 10 倍']);
  assert.deepEqual([growthText({ growth: '0.0', words: null }), growthText({ growth: null, words: null })], ['0.0%', null]);

  // The announcements.
  const events = (edit, at = 2, edits = () => {}) => card(change(at, (copy, trade) => { edits(copy); Object.assign(trade.events, edit); }), at).at(-1);
  assert.deepEqual(events({ known: [], known_other: 14, after: 0, after_other: 9 }).slice(1), [['按标题没有认出重要的，另有 14 条其他公告 看标题'], ['按标题没有认出重要的，另有 9 条其他公告 看标题']]);
  assert.deepEqual(events({ known: [], known_other: 0, after: 0, after_other: 0 }).slice(1), [['没有公告'], ['没有公告']]);
  const late = (copy) => { copy.lanes.events.cover = { ...copy.lanes.events.cover, state: 'partly', from: '2026-08-01', to: '2026-10-12', reason: 'gap' }; };
  assert.deepEqual(events({ known: [], known_other: 0, after: 0, after_other: 0 }, 2, late).slice(1), [['这段时间的公告没有取全，可能有遗漏'], ['这段时间的公告没有取全，可能有遗漏']], 'nobody says 没有公告 of a list that was not read');
  const five = events({ known: facts().lanes.events.items.slice(0, 5).map((item) => item.id), known_other: 0 })[1];
  assert.deepEqual([five.length, five[0], five.at(-1)], [5, '5 件', '看标题'], 'three titles, and the rest one click away');

  // From snapshots.
  const snapshot = (first, last) => box(change(2, (copy, trade) => Object.assign(trade, { estimated: true, first_day: first, last_day: last })), 2);
  assert.deepEqual(snapshot(null, '2026-08-31'), ['这笔是按每日快照推出来的，最晚在 8 月 31 日。之前公布的都算「先后不明」。']);
  assert.deepEqual(snapshot('2026-08-31', '2026-08-31'), ['这笔是按每日快照推出来的，在 8 月 31 日。这天开盘后公布的都算「先后不明」。']);
  assert.equal(tradeText({ ...facts().trades[2], estimated: true, price: '12.4033333333' }, facts()), '买入 500 股 @ 12.40');
});

test('the line under the picture says why a lane is missing', () => {
  assert.deepEqual(under(facts()), []);
  assert.deepEqual(under(facts('timeline_us')), [`美股的业绩数字还没有接上。`]);
  assert.deepEqual(under(facts('timeline_hk')), [
    `港股的业绩数字还没有接上。10 月 12 日之后没有取到公告，空着不代表没有事。`, '你的记录从 2025 年 6 月 2 日开始，那时已经持有 300 股，不知道是哪天买的，所以没有画。',
  ]);
  assert.deepEqual(under(facts('timeline_fund')), ['基金没有公司业绩和公司公告，这里只有价格和你的买卖。']);
  const changed = (edit, shown) => under(facts('timeline', (copy) => edit(copy.lanes, copy)), shown);
  assert.deepEqual(changed((lanes, copy) => { copy.kind = 'maybe_fund'; lanes.company.figures = []; }), [`没有找到业绩公告，可能是基金。`]);
  assert.deepEqual(changed(({ company }) => { company.cover = { ...company.cover, state: 'partly', reason: 'gap', to: '2026-10-12' }; }), [`10 月 12 日之后没有取到财报，空着不代表没有。`]);
  assert.deepEqual(changed(({ company, events }) => {
    company.figures = [];
    Object.assign(events, { items: [], minor: 4, other: 10 });
  }), [`没有找到财报。从 2025 年 10 月 1 日到 12 月 25 日按标题没有认出重要公告，另有 14 条 看标题。`]);
  assert.deepEqual(changed(({ events }) => Object.assign(events, { items: [], minor: 0, other: 0 })), [`从 2025 年 10 月 1 日到 12 月 25 日没有公告。`]);
  const never = { state: 'none', from: null, to: null, checked_at: null, reason: null, problem: null };
  assert.deepEqual(changed((lanes) => {
    lanes.company = { cover: never, figures: [] };
    lanes.events = { cover: never, items: [], minor: 0, other: 0 };
  }), [`还没有取到财报，空着不代表没有。还没有取到公告，空着不代表没有事。`]);
  assert.deepEqual(changed(() => {}, { from: '2023-12-26', to: '2026-12-25', early: 4, bare: 1 }),
    [`2025 年 10 月 1 日之前的公告没有取过，空着不代表没有事。`, '更早的 4 笔不在这 3 年里，没有画。有 1 笔的日子没有价格，没有画。']);
});

test('the next results, and the note under all announcements', () => {
  const [main, hk, us] = examples.status.stocks.map((stock) => stock.next);
  assert.equal(nextText(main, '2026-12-25'), '下次公布业绩：2027 年 3 月 25 日晚上前后（年报，预约披露日 2027 年 3 月 26 日，可能改期）', 'on the evening before its day, as in the morning brief');
  assert.equal(nextText({ ...main, before: '2027-03-20' }, '2027-03-01'), '下次公布业绩：3 月 25 日晚上前后（年报，改过期：预约披露日 3 月 26 日，原来是 3 月 20 日）');
  assert.equal(nextText(main, '2027-03-26'), '下次公布业绩：3 月 26 日（年报，已预约）');
  assert.equal(nextText({ day: '2027-03-18', report: null, sure: 'announced', before: null, url: null }, '2027-03-01'), '下次公布业绩：3 月 18 日（公司已公告董事会日期）');
  assert.equal(nextText({ day: '2027-03-18', report: null, sure: 'announced', before: '2027-03-11', url: null }, '2027-03-01'), '下次公布业绩：3 月 18 日（公司已公告董事会日期，改过期，原来是 3 月 11 日）');
  assert.deepEqual([nextText(hk, '2026-12-25'), nextText(us, '2026-12-25')], [null, null]);
  assert.equal(sourceText(facts(), facts().lanes.events.cover), '分类是程序按标题判断的，可能有错。来源：东方财富公告。最近一次查看：12 月 25 日 21:41。');
  assert.match(sourceText(facts('timeline_us'), facts('timeline_us').lanes.events.cover), /内部人买卖和票据募集书这类文件没有收进来（424B、FWP、3、4、5、144）。$/);
  assert.match(sourceText(facts('timeline_hk'), facts('timeline_hk').lanes.events.cover), /10 月 12 日之后没有取到公告，空着不代表没有事。$/);
  assert.deepEqual([stampText('2026-08-26T16:23:00-04:00', 'US'), stampText('2026-12-07T20:31:00+08:00', 'CN'), stampText('2026-12-07', 'CN')], ['2026-08-26 16:23（纽约）', '2026-12-07 20:31', '2026-12-07']);
});

// ---------------------------------------------------------------------------------------------- the page

function draw(example, at, props = {}) {
  const client = new QueryClient();
  return renderToStaticMarkup(h(QueryClientProvider, { client }, h(FactsCard, {
    facts: example, trades: example.trades, trade: example.trades[at], adjusted: false, narrow: false, onChoose() {}, onTitles() {}, ...props,
  })));
}
const words = (html) => html.replace(/<svg[\s\S]*?<\/svg>/g, '').replace(/<[^>]+>/g, ' ').replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/&quot;/g, '"').replace(/&amp;/g, '&').replace(/\s+/g, ' ').trim();

test('titles are text, and links lead to the page of the source only', () => {
  const example = facts('timeline', (copy) => {
    const items = new Map(copy.lanes.events.items.map((item) => [item.id, item]));
    const [first, second] = copy.trades[2].events.known.map((id) => items.get(id));
    Object.assign(first, { title: '<img src=x onerror=alert(1)>', url: 'https://data.eastmoney.com.example.org/a' });
    Object.assign(second, { url: 'javascript:alert(1)' });
  });
  const html = draw(example, 2);
  assert.ok(!html.includes('<img') && words(html).includes('<img src=x onerror=alert(1)>'));
  const links = [...html.matchAll(/<a [^>]*href="([^"]*)"[^>]*>/g)];
  assert.equal(links.length, 2, 'the two reports; the addresses that were changed are no links');
  for (const [link, href] of links) {
    assert.ok(href.startsWith('https://data.eastmoney.com/'), href);
    assert.match(link, /target="_blank" rel="noopener noreferrer"/);
  }
  assert.match(draw(facts(), 2, { adjusted: true }), /价格线按分红和拆股调整过，和你的成交价会有差别/);
});

test('the card on both widths has the same words, and the question has its two buttons', () => {
  const us = facts('timeline_us');
  const wide = draw(us, 0);
  assert.match(words(wide), /你记的是？ 纽约 北京/);
  assert.deepEqual(words(draw(us, 0, { narrow: true })).split(' ').sort(), words(wide).split(' ').sort());
  const main = words(draw(facts(), 2));
  assert.match(main, /^2026-08-31 买入 500 股 @ 12.40 长期账户 第 3 笔，共 4 笔 上一笔 下一笔/);
  assert.ok(main.includes('那天已经公布 后来到现在 收入增速（年初至期末） +17.2%'));
});

/** Every text there is for these answers. */
function everything() {
  const texts = [];
  const add = (example) => {
    texts.push(...under(example, { from: '2023-12-26', to: '2026-12-25', early: 1, bare: 2 }), sourceText(example, example.lanes.events.cover));
    example.trades.forEach((trade, at) => texts.push(...card(example, at).flat(2), ...box(example, at), tradeText(trade, example), fillsText(trade, example) ?? '', words(draw(example, at))));
    for (const trade of [null, ...example.trades]) texts.push(...pictureOf({ prices: PRICES, facts: example, trade, width: 1114 }).values.map((value) => value.text));
  };
  for (const name of TIMELINES) add(facts(name));
  for (const words of ['turned_profit', 'turned_loss', 'still_loss_more', 'still_loss_less', 'no_base', 'over_ten']) {
    add(facts('timeline', (copy) => copy.lanes.company.figures.forEach((figure, at) => {
      Object.assign(figure, { fresh: true });
      Object.assign(figure.revenue, { words, now: at % 2 ? { growth: '1.0', seen: '2026-12-01' } : null });
      Object.assign(figure.profit, { words });
    })));
  }
  for (const next of examples.status.stocks.map((stock) => stock.next)) texts.push(nextText(next, '2026-12-25') ?? '');
  return texts;
}

test('no text connects an announcement with a price, calls a figure faster or slower, or says that nothing important happened', () => {
  for (const text of everything()) assert.doesNotMatch(text, /加快|放慢|没有重要公告|因为|导致|由于|应该|建议|undefined|null|NaN/, text);
  const files = ['components/facts', 'features/facts'].flatMap((dir) => readdirSync(join(SRC, dir)).map((name) => join(SRC, dir, name)));
  for (const file of files) {
    const source = readFileSync(file, 'utf8');
    assert.doesNotMatch(source, /加快|放慢|没有重要公告|因为|导致|由于|应该|建议/, file);
    assert.doesNotMatch(source, /dangerouslySetInnerHTML|ReactMarkdown|SafeMarkdown/, file);
    assert.doesNotMatch(source, /\b(text|fill|stroke|bg)-(up|down|warn)\b/, `${file}: no red, green or amber in this panel`);
  }
  assert.ok(files.length >= 9);
});
