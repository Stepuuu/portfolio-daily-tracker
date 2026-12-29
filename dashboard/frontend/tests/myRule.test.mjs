// Run from the repository root: node --experimental-strip-types --test "dashboard/frontend/tests/*.test.mjs"
// 我的规则: every sentence of the evening for each kind, dates, what is shown and what is not, the line on 今日 and the words before a change,
// on the invented answers of tests/fixtures/myRule.json and changed copies of them.
import assert from 'node:assert/strict';
import { readFileSync, readdirSync } from 'node:fs';
import { dirname, join } from 'node:path';
import test from 'node:test';
import { fileURLToPath } from 'node:url';
import { attentionItems } from '../src/features/today/attention.ts';
import { dayWords, momentWords } from '../src/lib/days.ts';
import {
  BLOCK_HREF, addedText, answerText, askLines, askedStocks, blockRequests, checkedText, closesText, deviationText, ends, fileToEdit, goesOnText, hasNews, quietText, requestDetails, requestLines, requestShares,
  requestTitle, requestsHead, restsOn, accountsOf, beforeBuyLines, mineText, sameLeftOut, sinceText, spansText, standing, startsText, startsWords, stocksUnder, stopText, stoppedText, stripKind, takenHead, toggled,
  unsettledText, unwatchedLines, versionText, wakesText, withAnswers, wouldAskText, writings,
} from '../src/features/myRule/rule.ts';
import {
  caseText, earlierHead, earlierRow, earlierText, fileOfText, leftLines, pickTitle, picked, reasonText, reflectionRows, saidOf, samePick, toldText, versusRows, versusTrades,
} from '../src/features/myRule/reflect.ts';

const HERE = dirname(fileURLToPath(import.meta.url));
const SRC = join(HERE, '..', 'src');
const examples = JSON.parse(readFileSync(join(HERE, 'fixtures', 'myRule.json'), 'utf8'));
const state = examples['GET /api/my-rule'];
const [held] = state.requests;
const [bought] = state.news;
const TODAY = '2026-03-13';
/** A copy of the request of the example with other values. */
const request = (change = {}) => ({ ...structuredClone(held), ...change });
const text = (change) => requestLines(request(change), TODAY).join('');
const how = (change) => requestDetails(request(change), TODAY);
const change = (edit) => { const copy = structuredClone(state); edit(copy); return copy; };

// ---------------------------------------------------------------------------------------------- days

test('a day has its year only when it is not this one', () => {
  assert.equal(dayWords('2026-03-06', TODAY), '3 月 6 日');
  assert.equal(dayWords('2025-12-30', '2026-01-05'), '2025 年 12 月 30 日');
  assert.equal(dayWords('2026-10-30', TODAY), '10 月 30 日');
  assert.equal(momentWords('2026-03-13T17:30:41+08:00', TODAY), '3 月 13 日 17:30');
  assert.equal(momentWords('2026-03-13T18:30:00-04:00', TODAY), '3 月 14 日 06:30', 'in Beijing, wherever the time was written down');
});

// ---------------------------------------------------------------------------------------------- a request

test('one stock is one item, with the account and the shares of each of its requests', () => {
  const other = request({ id: 'ask:2', account: '研究账户', shares: '200', sold_part: true });
  assert.equal(requestTitle(askedStocks([held])[0]), '规则要求卖：示例银行 · 长期账户，600 股');
  assert.equal(requestTitle(askedStocks([request({ sold_part: true })])[0]), '规则要求卖：示例银行 · 长期账户，还有 600 股');
  const stocks = askedStocks([held, request({ id: 'ask:3', ticker: 'SHA:1' }), other]);
  assert.deepEqual(stocks.map(({ ticker, requests }) => [ticker, requests.map(({ id }) => id)]), [[held.ticker, [held.id, 'ask:2']], ['SHA:1', ['ask:3']]]);
  assert.equal(requestTitle(stocks[0]), '规则要求卖：示例银行');
  assert.deepEqual(stocks[0].requests.map(requestShares), ['长期账户，600 股', '研究账户，还有 200 股']);
});

test('two short sentences: what was reached and when, and where the price is now against that line', () => {
  const now = (close, pct) => ({ day: TODAY, close, pct });
  assert.equal(text({ now: now('9.4', null), still: true }), '3 月 6 日收盘 9.4，收盘价小于 9.5，已经过了 4 个交易日。现在 9.4，卖出条件还成立。');
  assert.equal(text({ now: now('9.8', null), still: false, sessions: 0 }), '3 月 6 日收盘 9.4，收盘价小于 9.5。现在 9.8，卖出条件不成立了。');
  const kind = (reason, level, more = {}) => text({ reason, level, sessions: 1, ...more });
  const at = (from, price, line) => ({ pct: '8', from, price, line, now: line });
  assert.equal(kind('stop', at('buy', '10', '9.2'), { now: now('9', '-2.2') }), '3 月 6 日到了止损价 9.2，已经过了 1 个交易日。现在 9，比止损价低 2.2%。');
  assert.equal(kind('stop', at('buy', '10', '9.2'), { now: now('9.5', '3.3') }), '3 月 6 日到了止损价 9.2，已经过了 1 个交易日。现在 9.5，比止损价高 3.3%。');
  assert.equal(kind('stop', at('buy', '10', '9.2'), { now: now('9.2', '0') }).split('。')[1], '现在 9.2，正在止损价上');
  assert.equal(kind('target', at('buy', '10', '12'), { now: now('12.6', '5') }), '3 月 6 日到了止盈价 12，已经过了 1 个交易日。现在 12.6，比止盈价高 5%。');
  assert.equal(kind('target', at('buy', '10', '12'), { now: now('11.4', '-5') }).split('。')[1], '现在 11.4，比止盈价低 5%');
  assert.equal(kind('trailing', { ...at('high', '10', '8.8'), pct: '12' }, { now: now('8.6', '-2.3') }), '3 月 6 日从最高价回落 12%，到了 8.8，已经过了 1 个交易日。现在 8.6，比回落线低 2.3%。');
  assert.equal(kind('max_hold', null, { because: ['持有满 20 个交易日'], now: now('9.4', null) }), '3 月 6 日收盘，持有满 20 个交易日，已经过了 1 个交易日。现在 9.4。');
  assert.equal(kind('stop', at('buy', '61.5', '56.58'), { ticker: 'HKG:09999', now: now('55', '-2.8') }).split('，')[0], '3 月 6 日到了止损价 HK$56.58', 'another currency has its sign');
  // Every kind, also the longest, is at most two sentences.
  for (const more of [{}, { old_rule: TODAY, bought_by_rule: false, later_sale: true, sold_part: true }, { again: { on: '2026-03-10', kind: 'fallen', pct: '8.8' }, now: now('8', null) }]) {
    assert.ok(requestLines(request(more), TODAY).length <= 2);
  }
});

test('instead of the price: the open that is still to come, or why it cannot be sold', () => {
  const when = (values) => text({ day: null, price: null, sessions: null, ...values }).replace(/^[^。]*。/, '');
  assert.equal(when({ wait: 'next', due_on: '2026-03-16' }), '按规则，3 月 16 日开盘卖。');
  assert.equal(when({ wait: 'next', due_on: null }), '按规则，下一个交易日开盘卖。');
  assert.equal(when({ wait: 'limit' }), '一字跌停，那天卖不掉；能卖的那天开盘卖。');
  assert.equal(when({ wait: 'halt' }), '停牌，卖不掉；复牌那天开盘卖。');
  assert.equal(when({ wait: 'missing', due_on: TODAY }), '3 月 13 日的收盘价还没有，可能停牌；能卖的那天开盘卖。', 'the first evening without a price is not yet a halt');
});

test('shares that are not all due on one day are told apart', () => {
  const parts = [{ day: '2026-03-06', sessions: 1, shares: '400' }, { day: null, sessions: null, shares: '200' }];
  assert.equal(text({ parts, reason: 'stop', level: { pct: '8', from: 'buy', price: '10', line: '9.2', now: '9.2' }, sessions: 0 }), '3 月 6 日到了止损价 9.2。按规则，400 股当天就该卖，200 股下一个交易日开盘卖。');
  const past = [parts[0], { ...parts[1], day: '2026-03-09', sessions: 0 }];
  assert.match(text({ parts: past, now: { day: TODAY, close: '9.4', pct: null } }), /现在 9\.4/, 'once all of them are due the price is told');
  assert.ok(how({ parts: past }).includes('不是同一天该卖：400 股当天就该卖，200 股 3 月 9 日开盘该卖。'));
});

test('a split since then is said, with the line in the shares of now', () => {
  const split = { splits: [{ day: '2026-03-10', ratio: '2' }], now: { day: TODAY, close: '4.4', pct: '-4.3' } };
  assert.equal(text({ ...split, reason: 'stop', level: { pct: '8', from: 'buy', price: '10', line: '9.2', now: '4.6' }, sessions: 4 }),
    '3 月 6 日到了止损价 9.2，已经过了 4 个交易日。现在 4.4，比止损价低 4.3%（之后 1 股变成 2 股，那个价合现在的 4.6）。');
  assert.ok(text({ ...split, still: true, now: { ...split.now, pct: null } }).endsWith('现在 4.4，卖出条件还成立（之后 1 股变成 2 股）。'));
});

test('怎么算的: from which price, what the conditions read, when it was due, and what is peculiar', () => {
  const level = (from, price) => ({ pct: '8', from, price, line: '9.2', now: '9.2' });
  assert.equal(how({ reason: 'stop', level: level('buy', '10.1') })[0], '止损 8%，从买入价 10.1 算。');
  assert.equal(how({ reason: 'stop', level: level('taken', '9.9') })[0], '止损 8%，从接手价 9.9 算。');
  assert.equal(how({ reason: 'target', level: level('buy', '10.1') })[0], '止盈 8%，从买入价 10.1 算。');
  assert.equal(how({ reason: 'target', level: level('taken', '9.9') })[0], '止盈 8%，从接手价 9.9 算。');
  assert.equal(how({ reason: 'trailing', level: level('high', '10.4') })[0], '从最高价 10.4 回落 8% 算。');
  assert.deepEqual(how({}), ['按规则，3 月 9 日开盘该卖（9.35）。']);
  assert.deepEqual(how({ reason: 'stop', level: level('buy', '10'), day: '2026-03-06', price: '9.2' }).slice(1), ['按规则，当天 9.2 就该卖。']);
  assert.equal(how({ reason: 'stop', level: level('buy', '10'), day: '2026-03-10', price: '7.6' })[1], '按规则，3 月 10 日开盘该卖（7.6）。', 'a level that could not be sold at on its day');
  assert.equal(how({ seen: [{ label: '20 日均线', value: '9.52' }] })[0], '3 月 6 日：20 日均线 9.52。');
  const all = how({ old_rule: '2026-03-11', bought_by_rule: false, later_sale: true });
  assert.deepEqual(all.slice(1), ['是 3 月 11 日以前的规则要求的。', '这批买入规则本来就没有要求。', '之后又卖过，等收盘价出来再算。']);
  assert.equal(addedText(request({ added: { day: '2026-03-10', shares: '300', new: true } }), TODAY), '3 月 10 日又买的 300 股不在里面，从买入价另算。');
  assert.equal(addedText(held, TODAY), null);
});

test('awake again, and what cannot be checked', () => {
  const again = (kind, pct = null) => requestLines(request({ again: { on: '2026-03-10', kind, pct }, now: { day: TODAY, close: '8.6', pct: null } }), TODAY)[1];
  assert.equal(again('fallen', '8.8'), '现在 8.6，从你上次说不按规则起又跌了 8.8%。');
  assert.equal(again('true_again'), '现在 8.6，卖出条件又成立了。');
  assert.equal(again('later'), '现在 8.6，过了 20 个交易日，卖出条件还成立。');
  const woken = request({ new: false, still: true, woken: { on: TODAY, day: TODAY }, now: { day: TODAY, close: '9.1', pct: null } });
  assert.equal(requestLines(woken, TODAY)[1], '现在 9.1，卖出条件又成立了。', 'its condition was not true for a while');
  assert.equal(requestsHead(askedStocks([woken, request({ id: 'ask:o', ticker: 'SHA:o', new: false })])), '规则要求卖 2 只：新的 1 只，以前的 1 只');
  assert.equal(text({ problem: '3 月 12 日的成交价不在当天的高低之间。' }), '3 月 6 日规则要求卖，还没有了结。现在核对不了：3 月 12 日的成交价不在当天的高低之间。', 'as it was last said, without a count that rests on nothing');
});

test('after 想好了 it says when it speaks again, never that it does not', () => {
  const level = { pct: '8' };
  assert.equal(wakesText({ reason: 'stop', level }), '再跌 8%，或者涨回去又跌破，会再说。');
  assert.equal(wakesText({ reason: 'trailing', level: { pct: '12' } }), '再跌 12%，或者涨回去又跌破，会再说。');
  assert.equal(wakesText({ reason: 'target', level }), '跌回去又涨到，会再说。');
  assert.equal(wakesText({ reason: 'max_hold', level: null }), '20 个交易日以后会再说。');
  assert.equal(wakesText({ reason: 'rule', level: null }), '条件再次成立，或者过 20 个交易日还成立，会再说。');
  const source = readFileSync(join(SRC, 'components', 'myRule', 'Reasons.tsx'), 'utf8');
  assert.doesNotMatch(source, /不再提醒/);
});

test('one line each when there are more than two', () => {
  assert.equal(sinceText(request({ sessions: 1 }), TODAY), '3 月 6 日起，过了 1 个交易日');
  assert.equal(sinceText(request({ sessions: 0 }), TODAY), '3 月 6 日起');
  assert.equal(sinceText(request({ day: null, sessions: null, wait: 'next', due_on: '2026-03-16' }), TODAY), '3 月 6 日起，规则在 3 月 16 日开盘卖');
  assert.equal(sinceText(request({ day: null, sessions: null, wait: 'limit' }), TODAY), '3 月 6 日起，一字跌停卖不掉');
  assert.equal(sinceText(request({ day: null, sessions: null, wait: 'halt' }), TODAY), '3 月 6 日起，停牌');
  assert.equal(sinceText(request({ day: null, sessions: null, wait: 'missing' }), TODAY), '3 月 6 日起，可能停牌');
  const of = (count, values) => Array.from({ length: count }, (_, at) => request({ id: `ask:${values.new}${at}`, ticker: `SHA:${values.new}${at}`, answers: [], ...values }));
  const some = (fresh, old, more = []) => requestsHead(askedStocks([...of(fresh, { new: true }), ...of(old, { new: false }), ...more]));
  assert.equal(some(4, 2), '规则要求卖 6 只：新的 4 只，以前的 2 只');
  assert.equal(some(0, 3), '规则要求卖 3 只，都是以前的');
  assert.equal(some(3, 0), '规则要求卖 3 只，都是新的');
  const aside = { code: 'on_purpose', label: '想好了，这次不按规则', on: TODAY };
  assert.equal(some(0, 3, [request({ id: 'ask:x', ticker: 'SHA:x', answers: [aside] })]), '规则要求卖 3 只，都是以前的', 'one he has set aside is not asked for');
  assert.equal(some(0, 3, [request({ id: 'ask:y', ticker: 'SHA:false0', account: '研究账户' })]), '规则要求卖 3 只，都是以前的', 'the second account is no other stock');
  assert.equal(some(0, 2, [request({ id: 'ask:x', ticker: 'SHA:x', answers: [aside], again: { on: '2026-03-10', kind: 'later', pct: null } })]), '规则要求卖 3 只：新的 1 只，以前的 2 只', 'awake again counts as new');
});

// ---------------------------------------------------------------------------------------------- what he did unlike the rule

test('a trade unlike the rule is told as it was, and asked about', () => {
  const told = (values) => deviationText({ ...bought, ...values }, '2026-03-24').replace(/当时怎么想的？$/, '');
  assert.equal(deviationText({ ...bought, sale: request({ decided: '2026-03-13', because: ['收盘价小于 9.5'] }) }, TODAY),
    '你 3 月 13 日买了示例能源 500 股，规则没有要求买，而且现在就满足卖出条件（收盘价小于 9.5）。当时怎么想的？');
  assert.equal(told({}), '你 3 月 13 日买了示例能源 500 股，规则没有要求买，而且现在就满足卖出条件。', 'without the request that goes with it');
  assert.equal(told({ asks_sale: false }), '你 3 月 13 日买了示例能源 500 股，规则没有要求买：那几天买入条件都不成立。');
  assert.equal(told({ asks_sale: false, code: 'adding' }), '你 3 月 13 日买了示例能源 500 股，规则没有要求买：它手里还有货，不会再买。');
  assert.equal(told({ asks_sale: false, code: 'cooldown' }), '你 3 月 13 日买了示例能源 500 股，规则没有要求买：它刚卖出，还在间隔期。');
  assert.equal(told({ asks_sale: false, code: 'sold_since' }), '你 3 月 13 日买了示例能源 500 股，规则没有要求买：买入条件上一次成立是 3 月 4 日，那时它手里还有货。');
  assert.equal(told({ asks_sale: false, code: 'sold_since', last_signal: null }), '你 3 月 13 日买了示例能源 500 股，规则没有要求买：它手里本来就有货，后来卖出了，买入条件没有再成立过。');
  assert.equal(told({ asks_sale: false, code: 'late', name: '示例电子', shares: '1000', day: '2026-03-24', rule_day: '2026-03-18', sessions: 4 }),
    '你 3 月 24 日买了示例电子 1,000 股，规则 3 月 18 日就买了，晚了 4 个交易日。');
  assert.equal(told({ asks_sale: false, kind: 'sale', code: 'early', name: '示例医药', shares: '800', day: '2026-03-04' }), '你 3 月 4 日卖了示例医药 800 股，规则还没有要求卖。');
});

test('the last answer counts; 想好了 ends a request for this time and nothing else', () => {
  assert.deepEqual([standing(held).label, standing({ answers: [] })], ['怕卖完又涨', null]);
  assert.equal(answerText(standing(held), TODAY), '3 月 12 日：怕卖完又涨');
  const thought = { code: 'on_purpose', label: '想好了，这次不按规则', on: TODAY };
  assert.deepEqual([ends(held.id, thought), ends(bought.id, thought), ends(held.id, held.answers[0]), ends(held.id, null)], [true, false, false, false]);
});

// ---------------------------------------------------------------------------------------------- the block

const quiet = (id, on, why = 'on_purpose') => ({ ...request({ id }), why, answers: why === 'on_purpose' ? [{ code: 'on_purpose', label: '想好了，这次不按规则', on }] : [] });

test('with nothing to say there is nothing', () => {
  const none = change((copy) => Object.assign(copy, { requests: [], news: [] }));
  assert.equal(hasNews(state, TODAY), true);
  assert.equal(hasNews(none, TODAY), false);
  assert.equal(hasNews({ ...none, quiet: [quiet('ask:a', '2026-03-12'), quiet('ask:b', null, 'not_true')] }, TODAY), false, 'what only rests makes no block');
  assert.equal(hasNews({ ...none, unwatched: [{ ticker: 'SHA:609990', name: '示例地产', account: 'a', reason: 'x', last_day: null, new: false }] }, TODAY), false);
  assert.equal(hasNews({ ...none, unwatched: [{ ticker: 'SHA:609990', name: '示例地产', account: 'a', reason: 'x', last_day: null, new: true }] }, TODAY), true);
  assert.equal(hasNews({ ...none, notes: [{ code: 'back' }] }, TODAY), true);
});

test('new and awake first, then those in time, then the longest open; one set aside today stays where it was until tomorrow', () => {
  const first = blockRequests({ requests: [request({ id: 'ask:a', in_time: true, new: false }), request({ id: 'ask:b', new: false, again: { on: TODAY, kind: 'later', pct: null } }), request({ id: 'ask:c', new: true })], quiet: [] }, TODAY);
  assert.deepEqual(first.shown.map(({ id }) => id).at(-1), 'ask:a');
  const at = (id, decided, inTime) => request({ id, decided, in_time: inTime });
  const some = { requests: [at('ask:late', '2026-03-10', false), at('ask:old', '2026-03-02', false), at('ask:fresh', '2026-03-13', true)], quiet: [{ ...quiet('ask:aside', TODAY), decided: '2026-03-04', in_time: false }, quiet('ask:before', '2026-03-12')] };
  assert.deepEqual(blockRequests(some, TODAY).shown.map(({ id }) => id), ['ask:fresh', 'ask:old', 'ask:aside', 'ask:late']);
  assert.deepEqual(blockRequests(some, TODAY).rest.map(({ id }) => id), ['ask:before']);
  assert.deepEqual(blockRequests(some, '2026-03-14').rest.map(({ id }) => id), ['ask:aside', 'ask:before'], 'the next day it rests with the others');
  assert.equal(quietText(some.quiet[1], TODAY), '3 月 12 日：想好了，这次不按规则。条件再次成立，或者过 20 个交易日还成立，会再说。');
  assert.equal(quietText(quiet('ask:x', null, 'not_true'), TODAY), '3 月 6 日的卖出条件现在不成立，再成立会再说。');
});

test('an answer is seen before the service is asked again, and one taken back speaks at once', () => {
  const answers = [{ code: 'on_purpose', label: '想好了，这次不按规则', on: TODAY }];
  const aside = withAnswers(state, held.id, answers);
  assert.deepEqual([aside.requests[0].answers, aside.news], [answers, state.news]);
  assert.deepEqual(state.requests[0].answers, held.answers, 'the old state is left as it was');
  const resting = { ...state, requests: [], quiet: [quiet(held.id, '2026-03-10')] };
  const back = withAnswers(resting, held.id, []);
  assert.deepEqual([back.quiet, back.requests.map(({ id, why }) => [id, why])], [[], [[held.id, undefined]]]);
  assert.deepEqual(withAnswers(state, bought.id, [{ code: 'fear', label: '怕错过', on: TODAY }]).news[0].answers.length, 1);
  const awake = { ...state, requests: [request({ again: { on: '2026-03-10', kind: 'later', pct: null } })] };
  assert.equal(withAnswers(awake, held.id, answers).requests[0].again, null, 'answered anew it is quiet again');
});

test('the close it rests on is named, for each market its own', () => {
  assert.equal(closesText(state.closes, TODAY), '到 3 月 13 日收盘');
  const two = [{ market: 'a_share', to: '2026-03-13', expected: '2026-03-13' }, { market: 'us', to: '2026-03-12', expected: '2026-03-12' }];
  assert.equal(closesText(two, TODAY), '到 A 股 3 月 13 日、美股 3 月 12 日收盘');
  assert.equal(closesText([{ market: 'hk', to: null, expected: TODAY }], TODAY), null);
  assert.deepEqual(unwatchedLines([{ ticker: 'SHA:609990', name: '示例地产', reason: '3 月 12 日没有日线。' }]), ['示例地产现在没法替你看着：3 月 12 日没有日线。']);
  const without = ['SHA:1', 'SHA:2', 'SHA:2', 'SHA:3', 'SHA:4'].map((ticker) => ({ ticker, name: ticker, reason: '还没有存过它的行情' }));
  assert.deepEqual(unwatchedLines(without), ['1、2、3 等 4 只现在没法替你看着：还没有存过它的行情。'], 'one line, and a stock once');
});

// ---------------------------------------------------------------------------------------------- 今日

test('the line on 今日: one for each stock, and one for all when there are more than two', () => {
  assert.deepEqual(askLines(state, TODAY), [
    { key: `rule:${bought.ticker}`, text: '规则要求卖：示例能源', detail: '3 月 13 日起' }, { key: `rule:${held.ticker}`, text: '规则要求卖：示例银行', detail: '3 月 6 日起，过了 4 个交易日' }]);
  assert.deepEqual(askLines({ requests: [], news: [{ ...bought, asks_sale: false }] }, TODAY), [], 'a trade unlike the rule asks for nothing');
  const other = request({ id: 'ask:2', account: '研究账户' });
  assert.deepEqual(askLines({ requests: [held, other], news: [] }, TODAY).map((line) => line.text), ['规则要求卖：示例银行'], 'two accounts, one stock');
  const of = (ticker, name) => request({ id: `ask:${ticker}`, ticker, name });
  const many = { requests: [of('SHE:1', '示例电子'), of('SHE:2', '示例银行'), of('SHE:3', '示例能源'), of('SHE:309999', '')], news: [] };
  assert.deepEqual(askLines(many, TODAY), [{ key: 'rule:asks', text: '规则要求卖：示例电子、示例银行 等 4 只' }]);
  assert.deepEqual(askLines({ ...many, requests: many.requests.slice(2) }, TODAY).map((line) => line.text), ['规则要求卖：示例能源', '规则要求卖：309999'], 'without a name its code');
});

test('需要处理 has the rule in front, in amber, and without a rule nothing changes', () => {
  const input = { payload: undefined, fired: [], plans: [{ id: 1, ticker: 'SHA:510300', review_on: TODAY }], notes: [], pending: [], stockHref: (ticker) => `/stock/${ticker}` };
  const items = attentionItems({ ...input, rule: { lines: askLines(state, TODAY), href: BLOCK_HREF } });
  assert.deepEqual(items.map(({ kind, warn, href }) => [kind, warn, href]), [['rule', true, '/review'], ['rule', true, '/review'], ['due', false, '/plans?plan=1']]);
  assert.deepEqual(attentionItems({ ...input, rule: { lines: [], href: BLOCK_HREF } }), attentionItems(input));
});

// ---------------------------------------------------------------------------------------------- what no text may do

test('no text tells him to sell, none says 今天, and outside 按规则对账 none has an amount', () => {
  const kinds = [{}, { sessions: 0 }, { wait: 'next', day: null, due_on: '2026-03-16' }, { wait: 'limit', day: null }, { wait: 'halt', day: null }, { problem: 'x' }, { again: { on: TODAY, kind: 'fallen', pct: '8' } }];
  const texts = [...kinds.flatMap((values) => [text(values), sinceText(request(values), TODAY)]), deviationText(bought, TODAY), restsOn(), ...askLines(state, TODAY).map((line) => line.text)];
  for (const said of texts) assert.doesNotMatch(said, /应该|建议|赶紧|尽快|立即|马上|今天|¥|null|undefined/, said);
  const files = ['features/myRule/rule.ts', ...readdirSync(join(SRC, 'components', 'myRule')).map((name) => `components/myRule/${name}`)];
  for (const name of files) {
    const source = readFileSync(join(SRC, name), 'utf8');
    assert.doesNotMatch(source, /应该|建议|赶紧|尽快|立即卖|马上卖|该卖了|违反|违规|没纪律/, name);
    source.split('\n').forEach((line, index, lines) => {
      if (!/parseFloat|\bNumber\(|toFixed|Math\.round|digits:\s*\d/.test(line)) return;
      assert.ok(/exact-ok:/.test(line) || /exact-ok:/.test(lines[index - 1] ?? ''), `${name}:${index + 1} turns a figure into a binary number`);
    });
  }
});

// ---------------------------------------------------------------------------------------------- the strip

const [version] = state.versions;
const own = { id: 'custom:s_1a2b3c4d', sentence: version.sentence };
const other = { id: 'ready:stop_8', sentence: '亏 8% 止损。' };
const mine = { id: 'mine', sentence: version.sentence };
const line = (id, day, values = {}) => ({ ...structuredClone(version), id, starts: { a_share: day, hk: day, us: day }, ...values });
const later = { ...structuredClone(state.rule), id: 2, sentence: '收盘价小于 9.5 时卖出；亏 8% 止损。', starts: { a_share: '2026-03-16', hk: '2026-03-16', us: '2026-03-13' } };

test('what the strip is about: no rule yet, his own, another one, the same one, a stopped one', () => {
  const none = { rule: null, next: null, versions: [] };
  const stopped = { rule: null, next: null, versions: [line(2, '2026-03-11', { stopped: true }), version] };
  assert.equal(stripKind(none, other), 'offer');
  assert.equal(stripKind(none, undefined), null, 'the list is still on its way');
  assert.equal(stripKind(none, mine), null, 'an old address, with nothing behind it');
  assert.equal(stripKind(state, mine), 'mine');
  assert.equal(stripKind(state, other), 'change');
  assert.equal(stripKind(state, own), 'chosen');
  assert.equal(stripKind({ ...state, next: later }, own), 'change', 'the one that is coming counts');
  assert.equal(stripKind({ ...none, next: later, versions: [line(2, '2026-03-16')] }, { id: 'x', sentence: later.sentence }), 'chosen', 'confirmed, and not begun yet');
  assert.equal(stripKind(stopped, mine), 'stopped');
  assert.equal(stripKind(stopped, other), 'offer');
});

test('his rule in one line, with every time it was in use and what is coming', () => {
  assert.equal(mineText(state, TODAY), '我的规则 3 月 2 日起，管着 2 只。');
  assert.equal(mineText({ ...state, next: later }, TODAY), '我的规则 3 月 2 日起，管着 2 只。下个交易日起（A 股、港股 3 月 16 日，美股 3 月 13 日晚上）换成：收盘价小于 9.5 时卖出；亏 8% 止损。');
  assert.equal(mineText({ ...state, next: { ...later, sentence: state.rule.sentence } }, TODAY), '我的规则 3 月 2 日起，管着 2 只。', 'only what is left out has changed');
  assert.equal(mineText({ ...state, rule: null, next: later, spans: [] }, TODAY), '我的规则 3 月 13 日起，管着 2 只。');
  const twice = [{ from: '2026-03-02', until: '2026-03-10' }, { from: '2026-03-12', until: null }];
  assert.equal(mineText({ ...state, spans: twice }, TODAY), '我的规则：3 月 2 日到 3 月 10 日，3 月 12 日起。管着 2 只。', 'stopped and begun again: both, never only one of them');
  assert.equal(spansText([{ from: '2026-03-10', until: '2026-03-10' }], TODAY), '3 月 10 日一天');
  assert.equal(checkedText(state, TODAY), '上次看是 3 月 13 日 17:30。');
  assert.equal(checkedText({ checked_at: null }, TODAY), null);
  const versions = [line(3, '2026-03-16', { sentence: 'C' }), line(2, '2026-03-11', { sentence: 'B' }), version];
  // Only what is left out was changed, and two writings on one evening: the first of them never held.
  assert.deepEqual(writings([line(5, '2026-03-16', { sentence: 'D' }), line(4, '2026-03-16', { sentence: 'C' }), line(3, '2026-03-12', { sentence: 'B' }), versions[1], version]).map(({ id }) => id), [5, 2, 1]);
  assert.equal(stoppedText({ spans: [{ from: '2026-03-02', until: '2026-03-10' }] }, TODAY), '我的规则已经停用，用过：3 月 2 日到 3 月 10 日。');
  assert.equal(stoppedText({ spans: [] }, TODAY), '我的规则已经停用。', 'stopped before it had begun');
  // The history goes by the days on which he clicked: a change on the 10th that counts from the 11th is one of the 10th.
  const at = (day) => ({ confirmed_at: `${day}T21:00:00+08:00` });
  const lines = [line(4, '2026-03-13', { ...at('2026-03-12'), sentence: 'D' }), line(3, '2026-03-12', { ...at('2026-03-11'), stopped: true }), line(2, '2026-03-11', { ...at('2026-03-10'), sentence: 'B' }), line(1, '2026-03-02', { ...at('2026-03-01'), sentence: 'A' })];
  assert.deepEqual(lines.map((item, place) => versionText(item, lines[place + 1], TODAY)), ['3 月 12 日定下：D', '3 月 11 日停用', '3 月 10 日换成：B', '3 月 1 日定下：A']);
});

test('改规则 opens the file the rule came from, or the copy that was made before, and never makes a second one', () => {
  const rule = { source: 'custom:a', sentence: '亏 5% 止损。', name: '我的规则：亏 5% 就走' };
  const own = (id, name, sentence, kind = 'own') => ({ id, name, sentence, kind });
  assert.equal(fileToEdit(rule, [own('custom:a', '别的', '别的。')], null), 'custom:a', 'also when he has changed it since');
  const ready = { ...rule, source: 'ready:stop' };
  assert.equal(fileToEdit(ready, [own('ready:stop', '亏 5% 就走', rule.sentence, 'ready')], null), null, 'a ready-made one needs a copy');
  assert.equal(fileToEdit(ready, [own('custom:b', rule.name, '改过。')], 'custom:b'), 'custom:b');
  assert.equal(fileToEdit(ready, [own('custom:c', `${rule.name} 2`, rule.sentence)], null), 'custom:c');
  assert.equal(fileToEdit(ready, [own('custom:d', '另一条', rule.sentence)], null), null, 'one of his own that only says the same is not opened');
});

test('stopping says once how many it leaves open, and which of them can still be sold in time', () => {
  const all = { ...state, requests: [held], quiet: [{ ...request({ id: 'ask:q', name: '示例电子', ticker: 'SHE:309999', in_time: false }), why: 'on_purpose' }] };
  assert.equal(stopText(all), '停用以后不再提醒，以前的记录都还在。规则要求过、你还拿着的 3 只，也留在按规则对账里。其中 1 只刚要求不久，3 个交易日以内卖掉算按时。以后再定规则，从那时的收盘价重新算。');
  assert.equal(stopText({ requests: [], quiet: [], news: [] }), '停用以后不再提醒，以前的记录都还在。以后再定规则，从那时的收盘价重新算。');
});

// ---------------------------------------------------------------------------------------------- the dialog

test('the first days of each market, and the evening of New York', () => {
  const first = examples['GET /api/my-rule/preview (first)'];
  const next = examples['GET /api/my-rule/preview (change)'];
  assert.equal(startsText(first.starts, '2026-03-01'), '3 月 2 日起。', 'one day needs no markets');
  assert.equal(startsText(next.starts, TODAY), '下个交易日起（A 股、港股 3 月 16 日，美股 3 月 13 日晚上）。');
  assert.equal(startsText({ a_share: '2027-01-04', hk: '2026-12-31', us: '2026-12-31' }, '2026-12-30'), '下个交易日起（A 股 2027 年 1 月 4 日，港股、美股 12 月 31 日）。');
  assert.equal(startsWords({ hk: '2026-03-16' }, TODAY), '3 月 16 日起');
});

test('what goes on counting after a change is told of what the new rule still has', () => {
  assert.equal(goesOnText(['stop']), '手里的股票：止损还从原来的买入价或接手价算。');
  assert.equal(goesOnText(['stop', 'target', 'trailing', 'max_hold']), '手里的股票：止损、止盈还从原来的买入价或接手价算，回落还从原来的最高价算，持有天数接着算。');
  assert.equal(goesOnText([]), null);
});

test('what he holds already: how many, at which close, and when that is not there yet', () => {
  const { holdings, would_ask: would } = examples['GET /api/my-rule/preview (first)'];
  assert.equal(stocksUnder(holdings), 2);
  assert.equal(stocksUnder([...holdings, { ...holdings[0], account: '研究账户' }, { ...holdings[0], ticker: 'SHA:1', under: false }]), 2, 'stocks, not rows');
  assert.equal(takenHead(holdings, TODAY), '接手价（2 月 27 日收盘）');
  assert.equal(unsettledText(holdings, TODAY), null);
  const open = holdings.map((row) => ({ ...row, day: '2026-03-16', settled: false }));
  assert.equal(takenHead(open, TODAY), '接手价');
  assert.equal(unsettledText(open, TODAY), '接手价以 3 月 16 日收盘价为准，现在写的是最近一个收盘价。');
  assert.equal(takenHead([holdings[0], { ...holdings[1], day: '2026-02-26' }], TODAY), '接手价');
  assert.equal(unsettledText(examples['GET /api/my-rule/preview (change)'].holdings, TODAY), null, 'shares that go on from before are not taken over');
  assert.equal(wouldAskText(would), '假如 60 个交易日前就定了它，你现在拿着的 2 只里，它会要求卖 1 只。');
});

test('leaving out: a stock, an account, and nothing changed', () => {
  assert.deepEqual(toggled(toggled([], 'SHE:1'), 'SHA:1'), ['SHA:1', 'SHE:1']);
  assert.deepEqual(toggled(['SHA:1', 'SHE:1'], 'SHA:1'), ['SHE:1']);
  assert.ok(sameLeftOut({ accounts: ['b', 'a'], tickers: [] }, { accounts: ['a', 'b'], tickers: [] }));
  assert.ok(!sameLeftOut({ accounts: [], tickers: ['a'] }, { accounts: ['a'], tickers: [] }));
  assert.deepEqual(accountsOf([{ account: 'b' }, { account: 'a' }, { account: 'b' }], { accounts: ['c'], tickers: [] }), ['a', 'b', 'c'], 'an account that is left out can be taken back');
});

test('before a purchase: three lines at most and how many more, and the stocks without prices by their names', () => {
  const answer = examples['GET /api/my-rule/purchase'];
  const events = [{ kind: 'buy', ticker: 'SHA:609997', name: '示例能源' }, { kind: 'buy', ticker: 'NASDAQ:NVDA' }];
  assert.deepEqual(beforeBuyLines(answer, events), [answer.lines[0].text]);
  assert.deepEqual(beforeBuyLines({ ...answer, lines: [] }, events), [], 'the rule asks for it as well');
  const lines = ['一', '二', '三', '四'].map((text) => ({ ...answer.lines[0], text }));
  assert.deepEqual(beforeBuyLines({ ...answer, lines, more: 2 }, events), ['一', '二', '三', '还有 3 笔，规则也没有要求买。']);
  assert.deepEqual(beforeBuyLines({ ...answer, lines: [], missing: ['SHA:609997', 'NASDAQ:NVDA', 'NASDAQ:NVDA'] }, events), ['还没有示例能源的行情，先看不了规则。', '还没有NVDA的行情，先看不了规则。']);
});

// ---------------------------------------------------------------------------------------------- looking back
const back = examples['GET /api/my-rule/reflection'];
const cells = (answer) => reflectionRows(answer).map(({ head, against, even, cells: row }) => [head, against, even, ...row.map(({ text, amount, note }) => [text, amount, note].filter(Boolean).join(' '))]);

test('回看: two rows of three cells, as the design prints them', () => {
  assert.deepEqual(cells(back), [
    ['照做 2 次', '和再拿 20 个交易日比', null, '0 次', '0 次', '2 次 卖了还不到 20 个交易日'],
    ['没照做 5 次', '和照做比', null, '多拿 1 次 +¥679.65 已结算', '少拿 2 次 -¥999.83 纪律', '2 次 -¥164.30 还拿着'],
  ]);
  const later = { ...back, followed: { count: 3, better: { count: 1, cny: '199.89' }, worse: { count: 1, cny: '-1699.13' }, even: 1, open: { count: 0, cny: null } }, departed: { ...back.departed, less: { count: 2, cny: null } } };
  assert.deepEqual(cells(later)[0], ['照做 3 次', '和再拿 20 个交易日比', '其中 1 次不多不少', '1 次 +¥199.89 卖了以后更低', '1 次 -¥1,699.13 卖了以后更高', '0 次']);
  assert.equal(cells(later)[1][4], '少拿 2 次 不可用 纪律', 'without a rate the count stays');
});

test('回看: a sentence, a cell and a reason lead to exactly the cases they count', () => {
  for (const row of reflectionRows(back)) {
    assert.equal(picked(back, { followed: row.followed }).length, row.count);
    for (const cell of row.cells) assert.equal(picked(back, { followed: row.followed, state: cell.state }).length, cell.count, `${row.head} ${cell.state}`);
  }
  assert.equal(picked(back, saidOf('few')).length, back.cases.length);
  assert.deepEqual(['departed_less', 'followed_more', 'all_kept', 'none', 'no_rate'].map(saidOf), [{ followed: false }, { followed: true }, { followed: true }, null, null]);
  for (const reason of back.reasons) assert.equal(picked(back, { reason }).length, reason.count, reason.label);
  // The same word about a purchase is another reason, and what he did as asked is nobody's reason.
  const [fear, missed] = back.reasons.filter(({ code }) => code === 'fear');
  assert.notDeepEqual(picked(back, { reason: fear }), picked(back, { reason: missed }));
  assert.equal(picked({ cases: [{ ...back.cases[2], answer: back.cases[5].answer }] }, { reason: fear }).length, 0);
  assert.ok(samePick({ followed: true }, { followed: true }) && !samePick({ followed: true }, { followed: false }) && !samePick(null, {}) && !samePick({ reason: fear }, { reason: missed }));
  assert.deepEqual(back.reasons.map(reasonText), ['下不了手 1 次', '怕卖完又涨 1 次', '怕错过 1 次']);
  assert.deepEqual([pickTitle({}, 7, 20), pickTitle({ followed: true }, 2, 20), pickTitle({ followed: true, state: 'open' }, 2, 20), pickTitle({ followed: false, state: 'less' }, 2, 20), pickTitle({ reason: fear }, 1, 20)],
    ['全部 7 次', '照做的 2 次', '照做，卖了还不到 20 个交易日的 2 次', '没照做，比照做少拿的 2 次', '你说“怕卖完又涨”的 1 次']);
});

test('回看: one case in words', () => {
  const words = (one, several = true) => Object.values(caseText(one, several, '2026-03-25')).filter(Boolean).join(' · ');
  assert.deepEqual(back.cases.map((one) => words(one)), [
    '3 月 24 日 · 示例电子 · 研究账户 · 买入和规则不同 · -¥650.01 · 你说：怕错过', '3 月 13 日 · 示例能源 · 研究账户 · 买入和规则不同 · -¥12.38',
    '3 月 10 日 · 示例银行 · 长期账户 · 按时卖', '3 月 10 日 · 示例食品 · 研究账户 · 按时卖', '3 月 6 日 · 示例电子 · 研究账户 · 卖晚了 · -¥349.82 · 你说：下不了手',
    '3 月 6 日 · 示例银行 · 长期账户 · 没卖，还拿着 · -¥151.92 · 你说：怕卖完又涨', '3 月 4 日 · 示例医药 · 长期账户 · 卖早了 · +¥679.65']);
  assert.equal(words({ ...back.cases[5], state: 'less', answer: null }, false), '3 月 6 日 · 示例银行 · 没卖 · -¥151.92');
});

test('a row says what the evenings said, and that they said nothing', () => {
  const { told } = examples['GET /api/my-rule/why']['SHA:609999|a1|2'];
  assert.equal(toldText(told, true, TODAY), '3 月 6 日到 3 月 25 日，晚上提醒过你。最后一次说的是：“3 月 6 日收盘 9.4，收盘价小于 9.5，已经过了 12 个交易日。现在 9.1，卖出条件还成立。”');
  assert.match(toldText({ ...told, last_on: told.first_on }, true, TODAY), /^3 月 6 日晚上提醒过你：“3 月 6 日收盘 9\.4/);
  assert.equal(toldText({ first_on: '2026-03-04', last_on: '2026-03-04', said: null }, false, TODAY), '3 月 4 日晚上问过你这一笔。');
  assert.deepEqual([toldText(null, true, TODAY), toldText(null, false, TODAY), toldText(undefined, true, TODAY)], ['那时候晚上没有提醒过这一次。', null, null], 'an older service knows nothing of it');
});

test('和我的规则比: old and new side by side, and the assumed purchases', () => {
  const both = examples['GET /api/my-rule/compare'];
  assert.deepEqual(versusRows(both).map(({ label, old, new: other }) => [label, old, other]), [['完全照做，比你实际', '+¥297.30', '+¥411.25'], ['规则要求卖', '5 次', '5 次'], ['规则不会买的', '3 笔', '3 笔']]);
  assert.deepEqual(versusRows({ old: { ...both.old, own_cny: null }, new: { ...both.new, not_bought: null } }).map(({ old, new: other }) => [old, other]), [['不可用', '+¥411.25'], ['5 次', '5 次'], ['3 笔', '不看买入']]);
  assert.equal(versusRows({ old: { ...both.old, not_bought: null }, new: { ...both.new, not_bought: null } }).length, 2, 'two that only sell');
  assert.equal(versusTrades(both, false, TODAY), '在你自己的买卖上，从 2 月 27 日第一笔算起。');
  assert.equal(versusTrades({ since: null }, true, TODAY), '在你自己的买卖上。全部账户和股票都在里面，不看上面选的。');
  const left = (name, reason) => ({ ticker: `SHA:${name}`, name, reason });
  assert.deepEqual(leftLines([left('甲', '停牌太久。'), left('乙', '没有日线'), left('丙', '停牌太久。'), left('丁', '停牌太久。'), left('戊', '停牌太久。')]),
    ['没有算进来：甲、丙、丁 等 4 只。停牌太久。', '没有算进来：乙。没有日线。']);
  const months = examples['GET /api/my-rule/earlier'];
  assert.deepEqual([earlierHead(months), ...earlierRow(months)], ['假定每个月第一天买入，216 次', '+2.46%', '+3.71%', '+7.52%']);
  assert.equal(earlierText(months), '换成这条，35 次更好，108 次更差，73 次一样。这不是你的买卖。挨着的几个月走的是同一段行情，算不上很多次机会。');
});

test('to run it on other quotes his rule is a file with exactly its text', () => {
  const version = { source: 'custom:a', sentence: 'S' };
  const rules = [{ id: 'mine', sentence: 'S' }, { id: 'ready:stop_8', sentence: 'S' }, { id: 'custom:a', sentence: 'changed since' }];
  assert.equal(fileOfText(version, rules, null), null, 'the file has been changed, without taking it: a copy has to be made');
  assert.equal(fileOfText(version, [...rules, { id: 'custom:b', sentence: 'S' }, { id: 'custom:c', sentence: 'S' }], 'custom:c'), 'custom:c');
  assert.equal(fileOfText(version, [...rules, { id: 'template:sma', sentence: 'S' }], 'custom:c'), 'template:sma');
  assert.equal(fileOfText({ ...version, sentence: 'changed since' }, rules, null), 'custom:a');
});
