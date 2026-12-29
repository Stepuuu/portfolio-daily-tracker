// 我的规则 in English: whole sentences, one and many, and no Chinese left over. The Chinese is in myRule.test.mjs. The language is settled
// before the modules are read, as in main.tsx.
import assert from 'node:assert/strict';
import { readFileSync, readdirSync } from 'node:fs';
import test from 'node:test';
import { setLanguage } from '../src/lib/i18n.ts';

const areas = readdirSync(new URL('../src/i18n/en/', import.meta.url)).filter((name) => name !== 'index.ts');
setLanguage('en', Object.assign({}, ...(await Promise.all(areas.map((name) => import(`../src/i18n/en/${name}`)))).map((area) => area.default)));
const { dayWords } = await import('../src/lib/days.ts');
const rule = await import('../src/features/myRule/rule.ts');
const { addedText, askLines, askedStocks, closesText, deviationText, quietText, requestDetails, requestLines, requestShares, requestTitle, requestsHead, restsOn, sinceText, unwatchedLines, wakesText } = rule;

// The service would answer in English too: its texts, and the names, are not what is looked at here.
const raw = readFileSync(new URL('./fixtures/myRule.json', import.meta.url), 'utf8').replace(/收盘价小于 9\.5/g, 'close below 9.5')
  .replace(/示例银行/g, 'Demo Bank').replace(/示例能源/g, 'Demo Energy').replace(/长期账户|研究账户/g, 'Main').replace(/"label": "[^"]*"/g, '"label": "Afraid it goes on rising"');
const state = JSON.parse(raw)['GET /api/my-rule'];
const TODAY = '2026-03-13';
const [held] = state.requests;
const [bought] = state.news;

test('a request, the trades unlike the rule and the line on Today', () => {
  assert.equal(dayWords('2025-12-30', TODAY), 'Dec 30, 2025');
  assert.equal(requestTitle(askedStocks([held])[0]), 'Your rule asks to sell: Demo Bank · Main, 600 shares');
  assert.deepEqual(requestLines({ ...held, sessions: 1, still: true, now: { day: TODAY, close: '9.4', pct: null } }, TODAY),
    ['Mar 6: closed at 9.4, close below 9.5; 1 trading day has passed.', 'Now 9.4, and the sell condition is still met.']);
  assert.deepEqual(requestDetails(held, TODAY), ['By the rule it was due at the open of Mar 9 (9.35).']);
  assert.equal(deviationText(bought, TODAY), 'On Mar 13 you bought 500 shares of Demo Energy. The rule had not asked for it, and a sell condition is met already. What was on your mind?');
  assert.deepEqual(askLines(state, TODAY)[1], { key: `rule:${held.ticker}`, text: 'Your rule asks to sell: Demo Bank', detail: 'since Mar 6, 4 trading days ago' });
  assert.equal(closesText(state.closes, TODAY), 'Up to the close of Mar 13');
});

test('no Chinese in any of them', () => {
  const level = (from) => ({ pct: '8', from, price: '10.1', line: '9.29', now: '9.29' });
  const now = (pct, more = {}) => ({ ...held, now: { day: TODAY, close: '9', pct }, ...more });
  const parts = [{ day: held.decided, sessions: 4, shares: '400' }, { day: '2026-03-09', sessions: 4, shares: '100' }, { day: null, sessions: null, shares: '100' }];
  const requests = [
    ...['-2', '0', '3'].flatMap((pct) => ['stop', 'target', 'trailing'].map((reason) => now(pct, { reason, level: level(reason === 'trailing' ? 'high' : 'buy') }))), now(null, { reason: 'max_hold' }), now(null, { still: false }),
    now(null, { still: true }), now('-2', { reason: 'stop', level: level('buy'), splits: [{ day: '2026-03-10', ratio: '2' }] }), now(null, { splits: [{ day: '2026-03-10', ratio: '2' }] }), { ...held, parts }, { ...held, parts: parts.slice(0, 2) },
    { ...held, day: null, wait: 'missing', due_on: TODAY }, { ...held, added: { day: '2026-03-10', shares: '300', new: true } },
    held, { ...held, reason: 'stop', level: level('buy') }, { ...held, reason: 'stop', level: level('taken'), day: held.decided }, { ...held, reason: 'stop', level: level('taken'), day: held.decided, sessions: 0 },
    { ...held, reason: 'target', level: level('buy') }, { ...held, reason: 'target', level: level('taken') }, { ...held, reason: 'trailing', level: level('high'), sessions: 0 }, { ...held, close: null },
    { ...held, day: null, wait: 'next', due_on: '2026-03-16' }, { ...held, day: null, wait: 'next' }, { ...held, day: null, wait: 'limit' }, { ...held, day: null, wait: 'halt' },
    { ...held, problem: 'no bar on that day', sold_part: true }, { ...held, old_rule: '2026-03-11', bought_by_rule: false, later_sale: true },
    ...['fallen', 'true_again', 'later'].map((kind) => now(null, { again: { on: '2026-03-10', kind, pct: '8' } })),
  ];
  const trades = [bought, { ...bought, sale: held }, { ...bought, asks_sale: false, code: 'sold_since', last_signal: null }, ...['no_signal', 'adding', 'cooldown', 'sold_since', 'late'].map((code) => ({ ...bought, asks_sale: false, code, rule_day: '2026-03-10' })), { ...bought, kind: 'sale', code: 'early' }];
  const texts = [
    ...requests.flatMap((request) => [requestTitle(askedStocks([request])[0]), requestShares(request), ...requestLines(request, TODAY), ...requestDetails(request, TODAY), addedText(request, TODAY) ?? '', sinceText(request, TODAY)]),
    ...trades.map((trade) => deviationText(trade, TODAY)), restsOn(), requestTitle(askedStocks([held, held])[0]), ...['stop', 'target', 'trailing', 'max_hold', 'rule'].map((reason) => wakesText({ reason, level: level('buy') })),
    ...[[true], [false], [true, false]].map((all) => requestsHead(askedStocks(all.map((fresh, at) => ({ ...held, ticker: `SHA:${at}`, new: fresh, answers: [] }))))), quietText({ ...held, why: 'not_true' }, TODAY), quietText({ ...held, why: 'on_purpose' }, TODAY),
    ...unwatchedLines([{ name: 'Demo Estates', ticker: 'SHA:609990', reason: 'no price' }]), closesText([{ market: 'a_share', to: TODAY }, { market: 'hk', to: '2026-03-12' }, { market: 'us', to: '2026-03-11' }], TODAY),
    ...askLines({ requests: ['A', 'B', 'C'].map((ticker) => ({ ...held, ticker })), news: [] }, TODAY).map((line) => line.text),
  ];
  assert.ok(texts.length > 60);
  for (const text of texts) assert.doesNotMatch(text, /[\u3000-\u303f\u3400-\u9fff\uff00-\uffef]|undefined|null/);
});

test('the strip, the dialogs and the line before a purchase', () => {
  const at = (day, us = day) => ({ a_share: day, hk: day, us });
  const [line] = state.versions;
  const next = { ...state.rule, id: 2, sentence: 'Stop at a loss of 8%.', starts: at('2026-03-16', '2026-03-13') };
  const [taken, going] = ['GET /api/my-rule/preview (first)', 'GET /api/my-rule/preview (change)'].map((name) => JSON.parse(raw)[name]);
  assert.equal(rule.mineText({ ...state, next }, TODAY),
    'My rule, from Mar 2 on, for 2 stocks. To come, from the next trading day on (A-shares, Hong Kong Mar 16, US in the evening of Mar 13): Stop at a loss of 8%.');
  assert.equal(rule.startsText(next.starts, TODAY), 'from the next trading day on (A-shares, Hong Kong Mar 16, US in the evening of Mar 13).');
  assert.equal(rule.wouldAskText(taken.would_ask), 'Had it been set 60 trading days ago, it would have asked to sell 1 of the 2 stocks you hold now.');
  const sentence = 'Stop at a loss of 8%.';
  const versions = [{ ...line, sentence: 'Stop at a loss of 9%.', id: 3, starts: at('2026-03-20') }, { ...line, sentence }];
  const stopped = { ...line, sentence, id: 4, stopped: true, starts: at('2026-03-24') };
  const spans = [{ from: '2026-03-02', until: '2026-03-10' }, { from: '2026-03-11', until: '2026-03-11' }, { from: '2026-03-12', until: null }];
  const open = taken.holdings.map((row) => ({ ...row, settled: false }));
  const texts = [
    rule.mineText({ ...state, rule: null, next, spans: [] }, TODAY), rule.mineText({ ...state, spans }, TODAY), rule.checkedText(state, TODAY), rule.goesOnText(['stop', 'target', 'trailing', 'max_hold']),
    rule.stoppedText({ spans }, TODAY), rule.stoppedText({ spans: [] }, TODAY), rule.versionText(stopped, versions[0], TODAY), rule.versionText(versions[0], versions[1], TODAY), rule.versionText(versions[1], undefined, TODAY), rule.stopText(state),
    rule.stopText({ requests: [held], quiet: [], news: [] }), rule.startsText(at(TODAY), TODAY), rule.takenHead(taken.holdings, TODAY), rule.takenHead(open, TODAY), rule.unsettledText(open, TODAY),
    ...rule.beforeBuyLines({ lines: [], more: 1, missing: ['NASDAQ:NVDA'] }, []), ...rule.beforeBuyLines({ lines: [], more: 2, missing: [] }, []),
  ];
  assert.equal(rule.unsettledText(going.holdings, TODAY), null);
  for (const text of texts) assert.doesNotMatch(text, /[\u3000-\u303f\u3400-\u9fff\uff00-\uffef{}]|undefined|null/);
});

test('looking back and two rules side by side', async () => {
  const looking = await import('../src/features/myRule/reflect.ts');
  const { 'GET /api/my-rule/reflection': back, 'GET /api/my-rule/compare': both, 'GET /api/my-rule/earlier': months, 'GET /api/my-rule/why': why } = JSON.parse(raw);
  const [first, second] = looking.reflectionRows(back);
  assert.deepEqual([first.head, first.against, second.head, second.cells[0].text, second.cells[1].note], ['By the rule: 2', 'against holding for another 20 trading days', 'Not by the rule: 5', 'more: 1', 'discipline']);
  assert.equal(looking.toldText(why['SHA:609999|a1|2'].told, true, TODAY),
    'You were told in the evenings from Mar 6 to Mar 25. The last time it said: “Mar 6: closed at 9.4, close below 9.5; 12 trading days have passed. Now 9.1, and the sell condition is still met.”');
  assert.equal(looking.earlierText(months), 'With this one: better 35 times, worse 108 times, the same 73 times. These are not your trades. Months next to each other went through the same market, so they are not that many separate tries.');
  const states = ['better', 'worse', 'open', 'more', 'less'];
  const named = back.cases.map((one) => ({ ...one, name: 'Demo' }));
  const texts = [
    ...looking.columnHeads(), ...[first, second].flatMap((row) => [row.head, row.against, ...row.cells.flatMap(({ text, note }) => [text, note ?? ''])]),
    ...looking.reflectionRows({ ...back, followed: { ...back.followed, better: { count: 1, cny: '1' }, worse: { count: 2, cny: '-1' }, even: 1 } })[0].cells.map(({ note }) => note), looking.reflectionRows({ ...back, followed: { ...back.followed, even: 1 } })[0].even,
    ...[true, false].flatMap((followed) => [{ followed }, ...states.map((state) => ({ followed, state }))]).map((pick) => looking.pickTitle(pick, 2, 20)), looking.pickTitle({}, 2, 20), looking.pickTitle({ reason: back.reasons[0] }, 1, 20),
    ...named.flatMap((one) => Object.values(looking.caseText(one, true, TODAY))), looking.reasonText(back.reasons[0]), looking.toldText(null, true, TODAY), looking.toldText({ first_on: TODAY, last_on: TODAY, said: null }, false, TODAY),
    looking.toldText({ first_on: TODAY, last_on: TODAY, said: held }, false, TODAY), ...looking.versusRows({ old: both.old, new: { ...both.new, not_bought: null } }).flatMap(Object.values), looking.versusTrades(both, true, TODAY),
    ...looking.leftLines([1, 2, 3, 4].map((ticker) => ({ ticker: `SHA:${ticker}`, name: `Demo ${ticker}`, reason: 'no bar' }))), looking.earlierHead(months), ...looking.earlierRow(months),
  ].filter(Boolean);
  assert.ok(texts.length > 60);
  for (const text of texts) assert.doesNotMatch(text, /[\u3000-\u303f\u3400-\u9fff\uff00-\uffef{}]|undefined|null/);
});
