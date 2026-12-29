// Run from the repository root: node --experimental-strip-types --test "dashboard/frontend/tests/*.test.mjs"
// 按规则对账: the address, what the browser remembers, the sentences for each sign and kind, the figures that add up, and how each amount
// was worked out, on the invented answer of tests/fixtures/ruleCheck.json and changed copies of it.
import assert from 'node:assert/strict';
import { existsSync, readFileSync, readdirSync } from 'node:fs';
import { dirname, join } from 'node:path';
import test from 'node:test';
import { fileURLToPath } from 'node:url';
import { decAdd, decSub, decSum } from '../src/features/ledger/decimal.ts';
import { sentenceText } from '../src/features/trades/model.ts';
import {
  answerFigures, answerNotes, answerSentence, askedText, beginsText, buyWorking, changeText, comparedAmount, currencyLine, departedLine, departures, firstSentence, groundLine, heldRows, heldText, isHypothetical,
  keepMemory, keepView, lastView, leaveOut, marksOld, mostlyUnjudged, notBoughtSale, notHisLine, notJudged, notJudgedName, otherPurchases, pageView, partSum, passedText,
  partWith, plainPrice, pricesInDoubt, purchaseText, readMemory, readRuleView, readyStocks, ruleCell, ruleInUse, ruleName, saleEnded, saleParts, saleRows, saleWorking, soldSince, stageOf, statusWord, stocksLabel,
  stocksToFetch, switchView, whyBought, writeRuleView, yourCell,
} from '../src/features/trades/rule.ts';

const HERE = dirname(fileURLToPath(import.meta.url));
const SRC = join(HERE, '..', 'src');
const read = (name) => JSON.parse(readFileSync(join(HERE, 'fixtures', name), 'utf8'));
const answer = read('ruleCheck.json');
const list = read('ruleCheckRules.json');
const said = (parts) => (parts === null ? null : sentenceText(parts));
/** A copy of the fixture, changed by hand. */
const changed = (change) => { const copy = structuredClone(answer); change(copy); return copy; };
const row = (id, change = {}) => ({ ...structuredClone(answer.rows.find((item) => item.id === id)), ...change });
const [SOLD_BACK, EARLY, ON_TIME, HELD, LATE, RULE_BACK, UNCOUNTED] = ['SHA:609999|a1|1', 'SHA:609999|a1|2', 'SHA:609998|c1|1', 'SHA:609999|a1|4', 'SHE:309999|b1|1', 'SHE:309999|b3|1', 'SHA:609999|a3|1'];
const stock = (ticker) => answer.stocks.find((item) => item.ticker === ticker);

// ---------------------------------------------------------------------------------------------- the address and the browser

test('the address holds the rule, the period and the account, there and back; never a stock', () => {
  const back = (params) => readRuleView(new URLSearchParams(params.toString()));
  const view = { rule: 'custom:s_1a2b3c4d', range: '3m', account: '研究账户' };
  const written = writeRuleView(new URLSearchParams('x=1'), view);
  assert.deepEqual(back(written), view);
  assert.equal(written.get('view'), 'rule');
  assert.equal(written.get('x'), '1', 'other parameters stay');
  assert.equal(writeRuleView(written, { range: 'all', account: null }).toString(), 'x=1&view=rule&rule=custom%3As_1a2b3c4d', 'defaults leave the address');
  assert.deepEqual(back(writeRuleView(written, { rule: 'template:sma' })), { ...view, rule: 'template:sma' }, 'another rule keeps the period and the account');
  assert.doesNotMatch(writeRuleView(written, view).toString(), /skip|SH[AE]/);
  assert.deepEqual(readRuleView(new URLSearchParams('range=2w&rule=')), { rule: null, range: 'all', account: null });
});

test('the switch keeps the period and the account, and 后退 leads back to the other half', () => {
  const at = new URLSearchParams('range=6m&account=a&rule=template%3Asma');
  assert.equal(switchView(at, 'rule').toString(), 'range=6m&account=a&rule=template%3Asma&view=rule');
  assert.equal(pageView(switchView(at, 'compare'), 'rule'), 'compare', 'the address says more than the last visit');
  assert.equal(pageView(new URLSearchParams(''), 'rule'), 'rule', 'without one the half used last');
  assert.equal(pageView(new URLSearchParams(''), null), 'compare');
  assert.equal(pageView(new URLSearchParams('view=x'), null), 'compare');
});

const storage = (kept = {}, broken = false) => ({
  getItem: (key) => { if (broken) throw new Error('blocked'); return kept[key] ?? null; },
  setItem: (key, value) => { if (broken) throw new Error('blocked'); kept[key] = value; },
  kept,
});

test('the browser remembers the half, the rule and the stocks left out for each rule', () => {
  const store = storage();
  assert.equal(lastView(store), null);
  keepView('rule', store);
  assert.equal(lastView(store), 'rule');
  let memory = readMemory(store);
  assert.deepEqual(memory, { rule: null, skip: {} });
  memory = leaveOut({ ...memory, rule: 'a' }, 'a', ['SHE:309999', 'SHA:510300']);
  memory = leaveOut(memory, 'b', ['SHA:510300']);
  keepMemory(memory, store);
  assert.deepEqual(readMemory(store), { rule: 'a', skip: { a: ['SHA:510300', 'SHE:309999'], b: ['SHA:510300'] } });
  assert.deepEqual(JSON.parse(store.kept['pdt.trades.rule']), readMemory(store), 'as section 5.2 has it');
  assert.deepEqual(leaveOut(memory, 'a', []).skip, { b: ['SHA:510300'] }, 'nothing left out leaves nothing behind');
  for (const junk of ['', '{', '7', '[]', 'null', '{"rule":5,"skip":{"a":"x","b":[1]}}']) {
    assert.deepEqual(readMemory(storage({ 'pdt.trades.rule': junk })).rule, null, junk);
  }
  const blocked = storage({}, true);
  keepView('rule', blocked);
  keepMemory(memory, blocked);
  assert.deepEqual([lastView(blocked), readMemory(blocked)], [null, { rule: null, skip: {} }]);
});

test('the rule: of the address, else the last one while it can be used, else the service\'s', () => {
  assert.equal(ruleInUse('gone', 'template:sma', undefined), 'gone', 'the address is asked for at once, and the service says what became of it');
  assert.equal(ruleInUse(null, 'template:sma', undefined), null, 'the list first');
  assert.equal(ruleInUse(null, 'template:sma', list), 'template:sma');
  assert.equal(ruleInUse(null, 'template:hold', list), 'custom:s_1a2b3c4d', 'one that never asks for a sale is not used');
  assert.equal(ruleInUse(null, 'gone', list), 'custom:s_1a2b3c4d');
  assert.equal(ruleInUse(null, null, { ...list, default: null }), null, 'the first visit');
});

// ---------------------------------------------------------------------------------------------- the sentence

/** His own rule, all of it from before the first trade, unless `before` says how many departures are older. */
const money = (value, before = 0) => changed((copy) => { copy.total.difference_cny = value; copy.counts.before_rule = before; });
const counts = (parts, more = () => {}) => changed((copy) => {
  for (const name of Object.keys(copy.total.parts)) copy.total.parts[name] = { count: parts[name] ?? 0, difference_cny: '0.00' };
  copy.total.departed_cny = copy.total.difference_cny = '0.00';
  copy.purchases = { asked: 0, late: 0, not_asked: 0, back: 0, unknown: 0 };
  copy.counts.before_rule = 0;
  more(copy);
});

test('one sentence says how often he departed from the rule, and what it came to', () => {
  assert.equal(departures(answer), 6);
  assert.equal(said(answerSentence(money('-976.04'))), '你有 6 次没按规则做。偏离规则的买卖合计 -¥549.76。按时卖（2）差额 -¥426.28。全部差额 -¥976.04。');
  const amounts = answerSentence(answer).filter((part) => part.kind === 'amount');
  assert.deepEqual(amounts.map((part) => part.sign), [-1, -1, -1]);
  const zero = changed((copy) => {
    copy.total.difference_cny = '0.00';
    copy.total.parts.on_time.difference_cny = '549.76';
  });
  assert.deepEqual(answerSentence(zero).filter((part) => part.kind === 'amount').map((part) => part.sign), [-1, 1, 0]);
  const unknown = changed((copy) => { copy.total.difference_cny = null; copy.total.reason = '没有可用的 HKD 汇率。'; copy.counts.before_rule = 0; });
  assert.equal(said(answerSentence(unknown)), '你有 6 次没按规则做。和完全照做差多少钱，现在算不出来：没有可用的 HKD 汇率。');
  assert.doesNotMatch(said(answerSentence(changed((copy) => { copy.total.difference_cny = null; }))), /null|0\.00/);
});

test('more or less than by the rule is the whole difference, also where the departures alone have the other sign', () => {
  // The tour with 单均线: the rule was out and soon back 69 times while he held on, which is no departure and brought him the most.
  const tour = changed((copy) => {
    copy.rule = { ...copy.rule, kind: 'ready', saved_at: null };
    copy.counts.before_rule = 0;
    Object.assign(copy.total, { departed_cny: '-762328.44', difference_cny: '27289.08' });
    copy.total.parts.brief = { count: 69, difference_cny: '784713.44' };
  });
  assert.equal(said(answerSentence(tour)), '和从头到尾都照这条规则做相比，你现在多拿了 ¥27,289.08。');
  assert.equal(answerSentence(tour).find((part) => part.kind === 'amount').sign, 1);
  assert.deepEqual(answerFigures(tour).filter(({ part }) => part === 'brief').map(({ label, note }) => [label, note]), [['规则很快又买回', '69 次']]);
  assert.ok(notes(tour).includes('「规则很快又买回」：规则卖了，3 个交易日以内又买回，你一直拿着。'));
  assert.equal(said(departedLine(tour)), '其中没卖、卖晚了、卖早了和买入不同，合起来是 -¥762,328.44。');
});

test('a rule that is younger than a part of the trades: only what came after it is something he did not keep to', () => {
  assert.equal(said(answerSentence(answer)), '规则存下以后，你有 1 次没按它做；存下之前还有 5 次和它不一样。偏离规则的买卖合计 -¥549.76。按时卖（2）差额 -¥426.28。全部差额 -¥976.04。');
  assert.equal(firstSentence(answer), '买入有 2 次和规则不同，规则存下以后的第一次是 2026-03-24 买入示例电子 1,000 股。其中 1 批规则后来已经要求卖，你还拿着，盈亏算在买入里。');
  const later = changed((copy) => { copy.rows.find(({ id }) => id === LATE).before_rule = false; });
  assert.equal(firstSentence(later), '规则存下以后，第一次没按它卖：示例电子，规则 2026-03-09 要求卖，你 2026-03-12 才卖。');
  assert.equal(notHisLine(answer), '规则是 2026-03-15 存下的，之前的 5 次只是往回看，不算你没守规则。');
  assert.equal(notHisLine(money('-976.04')), null, 'it was his all the time');
});

test('a rule he did not have at the time makes it a supposition, not a reproach', () => {
  const ready = (value) => changed((copy) => { copy.rule.kind = 'ready'; copy.rule.saved_at = null; copy.total.difference_cny = value; copy.counts.before_rule = 0; });
  const start = '和从头到尾都照这条规则做相比，你现在';
  assert.equal(said(answerSentence(ready('-976.04'))), `${start}少拿了 ¥976.04。`);
  assert.equal(said(answerSentence(ready('976.04'))), `${start}多拿了 ¥976.04。`);
  assert.equal(said(answerSentence(ready('0'))), `${start}的结果一样。`);
  assert.equal(said(answerSentence(changed((copy) => { copy.rule.kind = 'ready'; copy.total.difference_cny = null; copy.total.reason = '缺汇率'; }))), '和完全照做差多少钱，现在算不出来：缺汇率。');
  assert.equal(isHypothetical(answer), false, '5 of 6 were before the rule');
  const all = changed((copy) => { copy.counts.before_rule = 6; });
  assert.ok(isHypothetical(all) && said(answerSentence(all)).startsWith('和从头到尾'));
  assert.deepEqual([marksOld(answer), marksOld(all)], [true, false], 'a mark that every row would have is said once');
  // No text about it blames him: not the sentence, not the first departure, not the figures.
  const first = (kind, id) => firstSentence({ ...ready('1'), first: { kind, id, day: '' } });
  assert.equal(first('sale', EARLY), '比如示例银行：你 2026-03-05 卖了 100 股，规则那时还不会卖。');
  assert.equal(first('sale', LATE), '比如示例电子：规则会在 2026-03-09 卖，你是 2026-03-12 卖的。');
  assert.equal(first('sale', HELD), '比如示例银行：规则会在 2026-03-09 卖，有 200 股你还拿着。');
  assert.equal(first('sale', RULE_BACK), '比如示例电子：规则会在 2026-03-09 卖，有 500 股你一直拿着。');
  assert.equal(notHisLine(ready('1')), '这是现成的规则，不是你当时给自己定的，只能当参照。');
  const texts = [said(answerSentence(ready('1'))), first('sale', LATE), ...answerFigures(ready('1')).flatMap(({ label, note }) => [label, note])];
  assert.ok(texts.every((text) => !/没按规则|你没卖|才卖|没守/.test(text)), texts.join(' / '));
});

/** 我的规则, in force since 2026-03-02. */
const SINCE = [{ from: '2026-03-02', until: null }];
const standing = (change = () => {}) => changed((copy) => { Object.assign(copy.rule, { id: 'mine', kind: 'mine', saved_at: '2026-03-02', spans: SINCE }); copy.counts.before_rule = 0; change(copy); });

test('his standing rule counts from the day it began, and says so', () => {
  assert.equal(said(answerSentence(standing())), '从 3 月 2 日定下规则起，你有 6 次没按规则做。偏离规则的买卖合计 -¥549.76。按时卖（2）差额 -¥426.28。全部差额 -¥976.04。');
  assert.ok(said(answerSentence(standing((copy) => { copy.rule.spans = [{ from: '2025-12-30', until: null }]; }))).startsWith('从 2025 年 12 月 30 日定下规则起，你有'));
  const mine = (copy) => Object.assign(copy.rule, { id: 'mine', kind: 'mine', saved_at: '2026-03-02', spans: SINCE });
  assert.equal(said(answerSentence(counts({ on_time: 1 }, mine))), '从 3 月 2 日定下规则起，核对过的买卖都和规则一样。');
  assert.equal(said(answerSentence(counts({}, (copy) => { mine(copy); copy.counts.older = 1; }))), '从 3 月 2 日定下规则起，规则还没有要求过你卖。', 'one way to write a day in one sentence');
  assert.equal(notHisLine(standing()), null, 'it was his from its first day');
  assert.equal(isHypothetical(standing()), false);
  assert.ok(notes(standing()).some((note) => note.startsWith('规则开始时就拿着的，从接手价')));
  assert.ok(!notes(answer).some((note) => note.startsWith('规则开始时')));
});

test('stopped and begun again: the sentence names both times, never only the first or only the last', () => {
  const twice = [{ from: '2026-03-02', until: '2026-03-10' }, { from: '2026-03-12', until: null }];
  const sentence = (spans) => said(answerSentence(standing((copy) => { copy.rule.spans = spans; }))).split('。')[0];
  assert.equal(sentence(twice), '按规则的日子里（3 月 2 日到 3 月 10 日，3 月 12 日起），你有 6 次没按规则做');
  assert.equal(sentence([twice[0]]), '按规则的日子里（3 月 2 日到 3 月 10 日），你有 6 次没按规则做', 'stopped, and not begun again');
});

test('before its first close the page says from which day the rule counts and what it looks after', () => {
  const fresh = (change = {}) => standing((copy) => { Object.assign(copy, { stocks: [], rows: [], bought: [], not_judged: [], to: null, waiting: { stocks: 6, starts: { a_share: '2026-03-16', hk: '2026-03-16', us: '2026-03-13' } }, quotes: { ...copy.quotes, behind: [] } }, change); });
  assert.equal(stageOf(fresh(), false), 'begins');
  assert.deepEqual(beginsText(fresh(), '2026-03-13'), { title: '你的规则：下个交易日起（A 股、港股 3 月 16 日，美股 3 月 13 日晚上）算，那天收盘后来看', description: '现在拿着的 6 只从接手价算起。' });
  const same = fresh({ waiting: { stocks: 2, starts: { a_share: '2026-03-16' } } });
  assert.equal(beginsText(same, '2026-03-13').title, '你的规则：3 月 16 日起算，那天收盘后来看');
  assert.deepEqual(beginsText(fresh({ waiting: { stocks: 0, starts: {} } }), '2026-03-13'), { title: '你的规则：3 月 2 日起算，那天收盘后来看', description: '手里现在没有股票；以后买的，从买入价算起。' });
  assert.deepEqual(beginsText({ ...fresh(), rule: { spans: [{ from: '2026-03-02', until: '2026-03-03' }] } }, '2026-03-13'), { title: '规则停用了，没有可以核对的', description: '用过：3 月 2 日到 3 月 3 日。' });
  assert.equal(stageOf({ ...fresh(), rule: { ...answer.rule, kind: 'own' } }, false), 'nothing', 'only his standing rule begins');
});

test('the names in the list: his rule with its days, the same one over all trades, his own beside a ready-made one', () => {
  const [his, ready] = list.rules;
  const mine = { ...his, id: 'mine', kind: 'mine', saved_at: '2026-03-02', spans: SINCE };
  const name = (rule, rules, today = '2026-03-13') => ruleName(rule, rules, today);
  assert.equal(name(mine, [mine, his]), '我的规则：跌破就走（3 月 2 日起）');
  const twice = [{ from: '2026-03-02', until: '2026-03-04' }, { from: '2026-03-06', until: '2026-03-10' }];
  assert.equal(name({ ...mine, until: '2026-03-10', spans: twice }, [mine]), '跌破就走（3 月 2 日到 3 月 4 日，3 月 6 日到 3 月 10 日）', 'it stands under 用过的');
  assert.equal(name({ ...mine, spans: [twice[0], { from: '2026-03-06', until: null }] }, [mine]), '我的规则：跌破就走（3 月 6 日起）');
  assert.equal(name(mine, [mine], '2027-01-04'), '我的规则：跌破就走（2026 年 3 月 2 日起）');
  assert.equal(name(his, [mine, his]), '跌破就走（假如一直用它）');
  assert.equal(name({ ...his, sentence: '收盘价小于 9 时卖出。' }, [mine, his]), '跌破就走', 'changed since');
  assert.equal(name(his, [his, { ...ready, name: his.name }]), '跌破就走（我的）');
  assert.equal(name(ready, [mine, his, ready]), ready.name);
});

test('without a departure the sentence says what there was instead', () => {
  assert.equal(said(answerSentence(counts({ on_time: 1 }))), '核对过的买卖都和规则一样。');
  assert.equal(said(answerSentence(counts({}, (copy) => { copy.purchases.asked = 2; }))), '核对过的买卖都和规则一样。');
  const brief = '规则卖出过 4 次，都在 3 个交易日以内又买回，你一直拿着。';
  assert.equal(said(answerSentence(counts({ brief: 4 }))), brief, 'he did not do what the rule did, so it is not said that he did');
  const both = counts({ brief: 4, on_time: 2 }, (copy) => { copy.total.difference_cny = '-120.00'; });
  assert.equal(said(answerSentence(both)), `${brief}其他核对过的买卖都和规则一样。`);
  assert.equal(said(answerSentence(counts({ due: 1 }))), '规则刚要求卖，还没过 3 个交易日。');
  assert.equal(said(answerSentence(counts({ on_time: 1, due: 1 }))), '核对过的买卖都和规则一样。规则刚要求卖，还没过 3 个交易日。');
  assert.equal(said(answerSentence(counts({}))), '到 2026-03-25 为止，规则还没有要求你卖。');
  assert.equal(said(answerSentence(counts({}, (copy) => { copy.purchases = null; }))), '到 2026-03-25 为止，规则还没有要求你卖。');
  assert.equal(said(answerSentence(counts({}, (copy) => { copy.counts.older = 1; }))), '到 2026-03-25 为止，这段时间买的规则还没有要求你卖。', 'it did ask for older shares');
});

test('the first departure: sales before purchases, in the words of its kind', () => {
  const own = money('-976.04');
  assert.equal(firstSentence(own), '第一次没按规则卖：2026-03-05 卖出示例银行 500 股，规则那时还没有要求卖。');
  const first = (kind, id) => firstSentence({ ...own, first: { kind, id, day: '' } });
  assert.equal(first('sale', LATE), '第一次没按规则卖：示例电子，规则 2026-03-09 要求卖，你 2026-03-12 才卖。');
  assert.equal(first('sale', HELD), '第一次没按规则卖：示例银行，规则 2026-03-09 要求卖，有 200 股你还拿着。', 'he sold the others of that purchase');
  assert.equal(first('sale', RULE_BACK), '第一次没按规则卖：示例电子，规则 2026-03-09 要求卖，有 500 股你一直拿着。');
  assert.equal(first('buy', 'SHE:309999|b2'), '买入有 2 次和规则不同，最早是 2026-03-24 买入示例电子 1,000 股。其中 1 批规则后来已经要求卖，你还拿着，盈亏算在买入里。');
  const asked = { ...own, rows: own.rows.filter(({ counted }) => counted), first: { kind: 'buy', id: 'SHE:309999|b2', day: '' } };
  assert.equal(firstSentence(asked), '买入有 2 次和规则不同，最早是 2026-03-24 买入示例电子 1,000 股。');
  assert.equal(firstSentence({ ...own, first: null }), null);
  assert.equal(first('sale', 'gone'), null);
});

/** 怎么算的, a line for each note. */
const notes = (data) => answerNotes(data).map(sentenceText);

test('one line under the sentence: how much was compared, up to when, and what was not', () => {
  assert.equal(groundLine(answer, false), '核对了 6 批持股，到 2026-03-25 收盘；刚记的 1 笔买卖，等收盘价出来再核对；2 项没有核对。');
  const other = changed((copy) => { copy.not_judged = []; copy.stocks[0].doubt = '缺 2 个交易日'; });
  assert.equal(groundLine(other, false), '核对了 6 批持股，到 2026-03-25 收盘；刚记的 1 笔买卖，等收盘价出来再核对；1 只的行情有疑点。', 'the figures rest on these prices, so it is not one click away');
  other.stocks[0].skipped = true;
  assert.equal(groundLine(other, false), '核对了 6 批持股，到 2026-03-25 收盘；刚记的 1 笔买卖，等收盘价出来再核对。');
});

test('everything else is one click away, and nothing of it is lost', () => {
  assert.deepEqual(notes(answer), [
    firstSentence(answer),
    '每买一次算一批持股。',
    '其中没卖、卖晚了、卖早了和买入不同，合起来是 -¥549.76。',
    '「按时卖」的差额，只来自成交的日子和价格。',
    '还有 2 批，你和规则现在都拿着。',
    '买入里，规则要求的有 4 笔。1 笔是把卖掉的买回来，算在卖出里。',
    '规则要求买、你没买的有 1 次，不知道会买多少，没有算在里面。',
    '合计和每笔的说法都用另一套程序从账本重新算过一遍，结果一致。',
  ]);
  const other = changed((copy) => {
    Object.assign(copy, { to_oldest: '2026-03-20', from: '2025-12-26', later: [], not_judged: [], funds: true, purchases: null, first: null });
    copy.rule = { ...copy.rule, kind: 'ready', saved_at: null, judges_entry: false, entry_reason: '这条规则没有买入条件，只核对卖出' };
    copy.counts = { ...copy.counts, estimated: 3, not_bought: 0, before_rule: 0, holding: 2 };
    copy.total.departed_cny = copy.total.difference_cny;
    copy.total.parts.on_time.count = 0;
    copy.total.parts.due.count = 1;
    copy.total.by_currency.push({ currency: 'HKD', departed: '998.67', difference: '998.67' });
    copy.stocks[0].skipped = true;
    copy.proof = { checked: 5, withheld: 1 };
  });
  assert.deepEqual(notes(other), [
    '只看 2025-12-26 起买入的；更早买、这段时间才卖的不在里面。',
    '每买一次算一批持股。各只股票算到各自最近的收盘，最早的是 2026-03-20。',
    '这些持股的买卖里，有 3 笔来自账本之前的每日快照，按当日收盘价估算，费用两边都没有算。',
    '只看了 3 只，你去掉了 1 只。',
    '「规则刚要求卖」：还没过 3 个交易日，不算你没卖。',
    '还有 2 批，你和规则现在都拿着。',
    '分币种：CNY -976.04 · HKD +998.67',
    '这条规则没有买入条件，只核对卖出。',
    '场外基金只记了总金额，没有每笔的价格，不在核对范围里。',
    '合计和每笔的说法都用另一套程序从账本重新算过一遍，结果一致。1 只股票两种算法对不上，没有给出金额。',
  ]);
  other.total.difference_cny = null;
  assert.ok(!notes(other).some((note) => note.startsWith('分币种')), 'without a total they are the figures there are, and stand on the page');
  other.proof = { checked: 0, withheld: 0 };
  assert.ok(!notes(other).some((note) => /重新算过/.test(note)));
});

test('prices in doubt are named, but not those of a stock left out', () => {
  assert.deepEqual(pricesInDoubt(answer), []);
  const two = changed((copy) => { copy.stocks[0].doubt = copy.stocks[1].doubt = '缺 2 个交易日'; copy.stocks[1].skipped = true; });
  assert.deepEqual(pricesInDoubt(two).map(({ ticker }) => ticker), [answer.stocks[0].ticker]);
});

test('more left out than compared is said over the sentence, and once', () => {
  assert.equal(mostlyUnjudged(answer, false), null);
  const poor = changed((copy) => { copy.counts.judged = 1; });
  assert.equal(mostlyUnjudged(poor, false), '能核对的只有 1 批，另外 2 项没法核对，原因在最下面。');
  assert.equal(groundLine(poor, false), '核对了 1 批持股，到 2026-03-25 收盘；刚记的 1 笔买卖，等收盘价出来再核对。');
});

// ---------------------------------------------------------------------------------------------- the figures

test('the figures: every part that comes to something, which add up to the difference of the sentence', () => {
  const figures = answerFigures(answer);
  assert.deepEqual(figures.map(({ part, label, value, note }) => [part, label, value, note]), [
    ['missed', '没卖', '458.46', '2 次'], ['late', '卖晚了', '-349.73', '1 笔'],
    ['early', '卖早了', '2.95', '1 笔'], ['bought', '买入和规则不同', '-661.44', '2 笔'], ['on_time', '按时卖', '-426.28', '2 笔'],
  ]);
  const more = changed((copy) => {
    copy.total.parts.brief = { count: 2, difference_cny: '500.00' };
    copy.total.parts.due = { count: 1, difference_cny: '0.10' };
    copy.total.difference_cny = '-475.94';
  });
  assert.deepEqual(answerFigures(more).slice(4).map(({ label, note }) => [label, note]), [
    ['规则很快又买回', '2 次'], ['按时卖', '2 笔'], ['规则刚要求卖', '1 次']]);
  for (const data of [answer, more]) assert.equal(decSum(answerFigures(data).map((figure) => figure.value)), data.total.difference_cny, 'nothing of the whole stands outside');
  const some = changed((copy) => {
    copy.total.parts.missed = { count: 0, difference_cny: '0.00' };
    copy.total.parts.early = { count: 3, difference_cny: '0.00' };
    copy.total.parts.late = { count: 1, difference_cny: null };
  });
  assert.deepEqual(answerFigures(some).map(({ part }) => part), ['late', 'bought', 'on_time'], 'no part of ¥0.00, and one that is not known does not vanish');
});

test('one part alone is told in the grey line, and the amount stands once', () => {
  const only = changed((copy) => {
    for (const name of Object.keys(copy.total.parts)) copy.total.parts[name] = { count: 0, difference_cny: '0.00' };
    copy.total.parts.missed = { count: 2, difference_cny: '-976.04' };
  });
  assert.deepEqual(answerFigures(only).map(({ part }) => part), ['missed']);
  assert.equal(groundLine(only, false), '都来自「没卖」（2 次）；核对了 6 批持股，到 2026-03-25 收盘；刚记的 1 笔买卖，等收盘价出来再核对；2 项没有核对。');
});

test('the departures alone have a line of their own, while the whole has more in it', () => {
  const { total } = answer;
  assert.equal(decSum(['bought', 'missed', 'late', 'early'].map((name) => total.parts[name].difference_cny)), total.departed_cny);
  assert.equal(said(departedLine(answer)), '其中没卖、卖晚了、卖早了和买入不同，合起来是 -¥549.76。');
  assert.equal(said(departedLine({ ...answer, purchases: null })), '其中没卖、卖晚了和卖早了，合起来是 -¥549.76。');
  assert.equal(departedLine(changed((copy) => { copy.total.departed_cny = copy.total.difference_cny; })), null, 'it would be the same figure twice');
  assert.equal(departedLine(changed((copy) => { copy.total.departed_cny = null; })), null);
});

test('several currencies, or one without a rate, are also given in their own', () => {
  assert.equal(currencyLine(answer), null);
  const two = changed((copy) => { copy.total.by_currency.push({ currency: 'HKD', departed: '998.67', difference: '998.67' }); });
  assert.equal(currencyLine(two), '分币种：CNY -976.04 · HKD +998.67', 'of the figure at the top');
  two.total.difference_cny = null;
  Object.assign(two.stocks[3], { difference: '998.67', difference_cny: null });
  assert.equal(currencyLine(two), '分币种：CNY -976.04 · HKD +998.67；没有可用的 HKD 汇率，合计先不给出。');
  two.stocks[3].skipped = true;
  assert.equal(currencyLine(two), '分币种：CNY -976.04 · HKD +998.67', 'a stock left out needs no rate');
  assert.deepEqual(comparedAmount('998.67', '918.78', 'HKD'), { value: '918.78', currency: 'CNY' });
  assert.deepEqual(comparedAmount('998.67', null, 'HKD'), { value: '998.67', currency: 'HKD' });
  assert.equal(comparedAmount(null, null, 'HKD'), null);
});

// ---------------------------------------------------------------------------------------------- the rows

const BRIEF = 'SHA:609999|a1|3';

test('both tables together hold every row unlike the rule once', () => {
  const brief = changed((copy) => { copy.rows.find(({ id }) => id === LATE).status = 'brief'; });
  assert.deepEqual(heldRows(answer).map((item) => item.id), [HELD, UNCOUNTED]);
  assert.deepEqual(saleRows(answer).map((item) => item.id), [SOLD_BACK, EARLY, LATE, RULE_BACK]);
  assert.deepEqual(saleRows(brief).map((item) => item.id), [SOLD_BACK, EARLY, LATE, RULE_BACK], 'the rule out and soon back is unlike what he did');
  const all = [...heldRows(answer), ...saleRows(answer), ...saleRows(answer, 'on_time')].map((item) => item.id);
  assert.deepEqual([...all].sort(), answer.rows.map((item) => item.id).sort(), 'none twice, none lost');
});

test('behind every figure stand exactly the rows it is made of', () => {
  assert.deepEqual(saleParts(answer), ['missed', 'late', 'early', 'on_time']);
  for (const part of saleParts(answer)) {
    assert.equal(decSum(saleRows(answer, part).map((item) => item.difference_cny)), answer.total.parts[part].difference_cny, part);
  }
  assert.deepEqual(saleRows(answer, 'missed').map((item) => item.id), [HELD, RULE_BACK], 'with those of the table above, without the one that counts as a purchase');
  assert.equal(said(partSum(answer, 'missed')), '每批买入一行，共 2 行，合计 +¥458.46。');
  assert.equal(said(partSum(answer, 'on_time')), '每批买入一行，共 2 行，合计 -¥426.28。');
  const unknown = changed((copy) => { copy.total.parts.late.difference_cny = null; });
  assert.equal(said(partSum(unknown, 'late')), '每批买入一行，共 1 行。');
});

test('what was asked for before the rule was stopped leaves the panel of what it asks for, and stays among the rows with its days', () => {
  const ended = { day: '2026-03-13', close: '9.1', from: '2026-03-02', until: '2026-03-13', stopped: true };
  const stopped = changed((copy) => { copy.rows.find(({ id }) => id === HELD).ended = ended; });
  assert.deepEqual(heldRows(stopped).map((item) => item.id), [UNCOUNTED]);
  assert.ok(saleRows(stopped).some((item) => item.id === HELD));
  assert.equal(saleEnded(stopped.rows.find(({ id }) => id === HELD)), '停用前：2026-03-02 到 2026-03-13');
  assert.equal(saleEnded(row(HELD, { ended: { ...ended, stopped: false } })), '不归它管以前：2026-03-02 到 2026-03-13');
  const all = [...heldRows(stopped), ...saleRows(stopped), ...saleRows(stopped, 'on_time')].map((item) => item.id);
  assert.deepEqual([...all].sort(), stopped.rows.map((item) => item.id).sort(), 'none twice, none lost');
});

test('rows of one stock and one day are told apart by the purchase', () => {
  assert.equal(purchaseText(row(LATE)), '2026-03-03 买入');
  assert.equal(purchaseText({ buy: { event_id: null, day: null, quantity: '300', price: null } }), '记录开始时就有');
});

test('the cells of the sales', () => {
  assert.deepEqual(saleRows(answer).map((item) => [item.day, statusWord(item), ruleCell(item), yourCell(item)]), [
    ['2026-03-05', '卖了又买回', ['一直拿着'], ['2026-03-05 · 500 股 @ 9.75', '2026-03-05 @ 9.8 又买回']],
    ['2026-03-05', '卖早了', ['2026-03-09 @ 9.35'], ['2026-03-05 · 100 股 @ 9.75']],
    ['2026-03-09', '卖晚了 3 个交易日', ['2026-03-09 @ 9.35'], ['2026-03-12 · 1,000 股 @ 9']],
    ['2026-03-09', '没卖', ['2026-03-09 @ 9.35', '2026-03-18 @ 10.35 又买回'], ['500 股一直拿着']],
  ]);
  const [, early] = saleRows(answer);
  assert.deepEqual(ruleCell({ ...early, rule: { ...early.rule, decided: null, day: null } }), ['还没有要求卖']);
  assert.deepEqual(['on_time', 'brief', 'due'].map((status) => statusWord({ ...early, status })), ['按时卖', '规则很快又买回', '规则刚要求卖']);
  // Two currencies in one column, and shares that were split in between: the cell itself says so.
  const dollars = { ...early, currency: 'USD', again: { by: 'rule', event_id: null, day: '2026-03-18', price: '10.35', fee: null } };
  assert.deepEqual([ruleCell(dollars), yourCell(dollars)], [['2026-03-09 @ $9.35', '2026-03-18 @ $10.35 又买回'], ['2026-03-05 · 100 股 @ $9.75']]);
  assert.deepEqual(yourCell({ ...early, shares: { rule: '100', actual: '180' } }), ['2026-03-05 · 180 股 @ 9.75', '中间拆过股或送过股']);
});

test('what he still holds: since when, why and for how long', () => {
  const held = row(HELD);
  assert.deepEqual([askedText(held), held.rule.because, passedText(held, 3), yourCell(held)], ['2026-03-09 @ 9.35', ['收盘价小于 9.5'], '12 个交易日', ['200 股还拿着']]);
  const due = (sessions, day = '2026-03-24') => ({ ...held, status: 'due', sessions, rule: { ...held.rule, decided: '2026-03-23', day } });
  assert.equal(passedText(due(0), 3), '就是最近一个交易日');
  assert.equal(passedText(due(2), 3), '2 个交易日，还在 3 个交易日以内');
  assert.equal(passedText(due(null, null), 3), '还没到，是下一个交易日');
  assert.equal(askedText(due(null, null)), '2026-03-23 起，还没有成交');
});

test('a sale booked since the last close: which rows it takes shares of, and when it is compared', () => {
  const [sale] = answer.later.filter(({ side }) => side === 'sell');
  const told = (later) => { const sold = soldSince({ ...answer, later }); return [HELD, UNCOUNTED].map((id) => heldText(row(id), sold.get(id)).join('，')); };
  assert.deepEqual(told([]), ['200 股', '300 股']);
  assert.deepEqual(told([{ ...sale, quantity: '200' }]), [`200 股，${sale.day} 已记卖出，收盘后核对`, '300 股'], 'the other request is of the other account');
  assert.deepEqual(told([{ ...sale, quantity: '50' }])[0], `200 股，其中 50 股 ${sale.day} 已记卖出，收盘后核对`);
  assert.deepEqual(told([{ ...sale, quantity: '50' }, { ...sale, quantity: '150' }])[0], `200 股，${sale.day} 已记卖出，收盘后核对`);
  // Shares of a second request of the same stock and account: the earlier one first, as the service deals them out.
  const older = row(HELD, { id: 'older', rule: { ...row(HELD).rule, day: '2026-03-04' } });
  const both = soldSince({ rows: [row(HELD), older], later: [{ ...sale, quantity: '250' }] });
  assert.deepEqual([both.get('older')?.quantity, both.get(HELD)?.quantity], ['200', '50']);
});

test('a purchase that was not asked for has no amounts here: said, neither 0 nor a dash', () => {
  const uncounted = row(UNCOUNTED);
  assert.equal(uncounted.reason, '算在买入里');
  assert.equal(comparedAmount(uncounted.difference, uncounted.difference_cny, 'CNY'), null);
  const lines = saleWorking(uncounted, stock('SHA:609999'));
  assert.ok(lines.every((line) => line.steps === undefined && line.result === undefined));
  assert.match(lines.at(-1).text, /都算在「和规则不一样的买入」里，这里不再算一次/);
  assert.doesNotMatch(JSON.stringify(lines), /0\.00|不可用|null/);
});

test('purchases unlike the rule: why, and what the others were', () => {
  const [none, late] = answer.bought;
  assert.equal(whyBought(none), '那几天买入条件都不成立；上一次成立是 2026-03-04，在 7 个交易日之前');
  assert.equal(whyBought({ ...none, last_signal: null, sessions: null }), '那几天买入条件都不成立');
  assert.equal(whyBought(late), '规则 2026-03-18 就要求买，你晚了 4 个交易日');
  assert.equal(whyBought({ ...none, why: 'adding' }), '规则手里还有货，不会再买');
  assert.equal(whyBought({ ...none, why: 'cooldown' }), '规则刚卖出，还在间隔期');
  assert.equal(whyBought({ ...none, why: 'sold_since', last_signal: '2026-03-04', sessions: 3 }), '买入条件上一次成立是 2026-03-04，那时规则手里还有货，后来才卖出');
  assert.equal(whyBought({ ...none, why: 'sold_since', last_signal: null, sessions: null }), '规则手里本来就有货，后来卖出了，买入条件没有再成立过', 'shares it began with: there was no such day');
  assert.deepEqual(otherPurchases(answer), ['买入里，规则要求的有 4 笔。', '1 笔是把卖掉的买回来，算在卖出里。']);
  assert.deepEqual(otherPurchases({ purchases: { ...answer.purchases, back: 0, unknown: 2 } }), ['买入里，规则要求的有 4 笔。', '2 笔说不准：期初那部分股票规则可能还拿着，先按规则要求的算。']);
  assert.deepEqual(otherPurchases({ purchases: null }), []);
});

test('what he did not buy has a percentage and never an amount', () => {
  const [item] = answer.not_bought;
  assert.deepEqual([notBoughtSale(item), changeText(item)], ['还拿着，收盘 11.3', '+9.18%']);
  assert.equal(notBoughtSale({ ...item, sold: '2026-03-20', sold_price: '10.6' }), '2026-03-20 @ 10.6');
  assert.equal(notBoughtSale({ ...item, currency: 'HKD' }), '还拿着，收盘 HK$11.3');
});

test('prices are as recorded; one from a calculation is rounded and keeps its digits', () => {
  assert.deepEqual([plainPrice('9.8'), plainPrice('1.3295'), plainPrice('1204.5')], [{ text: '9.8' }, { text: '1.3295' }, { text: '1,204.5' }]);
  assert.deepEqual(plainPrice('12.60000038'), { text: '12.6', full: '12.60000038' });
  assert.deepEqual(plainPrice('110.00001'), { text: '110', full: '110.00001' });
  assert.deepEqual([plainPrice('9.8', 'USD'), plainPrice('12.60000038', 'HKD')], [{ text: '$9.8' }, { text: 'HK$12.6', full: 'HK$12.60000038' }]);
  assert.equal(plainPrice(null).text, '不可用');
  assert.equal(stocksLabel(4, 0), '全部 4 只');
  assert.equal(stocksLabel(4, 1), '去掉了 1 只');
  assert.equal(notJudgedName(answer.not_judged[1]), '示例银行 · 研究账户 · 300 股');
  assert.equal(notJudgedName(answer.not_judged[0]), '示例地产 · 长期账户');
});

// ---------------------------------------------------------------------------------------------- how it was worked out

const shown = (lines) => lines.map(({ who, text, steps, result, notes }) => [who, text, [steps, result].filter(Boolean).join(' '), ...(notes ?? [])].filter(Boolean).join(' | '));
/** The steps of a line as a sum: "1,000 × 9.35 = 9,350.00 − 费用 9.77 = 9,340.23". */
function comesOut({ steps, result }) {
  const terms = steps.replace(/^[^=]*× [^=]*= /, '').replace(/ =$/, '').replaceAll(',', '');
  if (/×/.test(terms)) return true;
  let total = '0';
  let sign = '+';
  for (const piece of terms.split(/ (?=[+−] )| (?=\d)/)) {
    const number = /-?[\d.]+$/.exec(piece)?.[0];
    if (/^[+−]/.test(piece)) sign = piece[0];
    if (number) total = sign === '+' ? decAdd(total, number) : decSub(total, number);
  }
  return decSub(total, result.replaceAll(',', '').replace('+', '')) === '0';
}
const addsUp = (lines) => {
  const sums = lines.filter((line) => line.steps);
  assert.ok(sums.length > 0);
  for (const line of sums) assert.ok(comesOut(line), `${line.steps} ${line.result}`);
};

test('a late sale is followed from the purchase to the difference', () => {
  const lines = saleWorking(row(LATE), stock('SHE:309999'));
  assert.deepEqual(shown(lines), [
    '买入 | 2026-03-03 买入 1,000 股 @ 10.1',
    '规则 | 2026-03-06 收盘 9.4，收盘价小于 9.5 → 2026-03-09 开盘 9.35 卖出 | 1,000 × 9.35 = 9,350.00 − 费用 9.77 = 9,340.23',
    '你 | 2026-03-12 卖出 1,000 股 @ 9 | 1,000 × 9 = 9,000.00 − 费用 9.50 = 8,990.50',
    '差额 | 8,990.50 − 9,340.23 = -349.73',
  ]);
  addsUp(lines);
});

test('who came back ends the row: he, or the rule', () => {
  const own = saleWorking(row(SOLD_BACK), stock('SHA:609999'));
  assert.deepEqual(shown(own).slice(1), [
    '规则 | 一直拿着 | 500 × 9.8 = 4,900.00 | 规则那边按 9.8 算。',
    '你 | 2026-03-05 卖出 500 股 @ 9.75 | 500 × 9.75 = 4,875.00 − 费用 11.70 = 4,863.30 | 你 2026-03-05 又按 9.8 买回（费用 5.05 已算在内），从那天起两边一样，所以只算到那天。',
    '差额 | 4,863.30 − 4,900.00 = -36.70',
  ]);
  const rule = saleWorking(row(RULE_BACK), stock('SHE:309999'));
  assert.deepEqual(shown(rule).slice(1), [
    '规则 | 2026-03-06 收盘 9.4，收盘价小于 9.5 → 2026-03-09 开盘 9.35 卖出 | 500 × 9.35 = 4,675.00 − 费用 12.44 = 4,662.56 | 规则 2026-03-18 开盘 10.35 又买回（费用 5.05 已算在内），从那天起两边一样，所以只算到那天。',
    '你 | 500 股一直拿着 | 500 × 10.35 = 5,175.00 | 你这边按 10.35 算。',
    '差额 | 5,175.00 − 4,662.56 = +512.44',
  ]);
  for (const lines of [own, rule]) addsUp(lines);
});

test('every counted row of the answer adds up in its working', () => {
  for (const item of answer.rows) if (item.counted) addsUp(saleWorking(item, stock(item.ticker)));
  for (const item of answer.bought) addsUp(buyWorking(item));
});

test('what is still held is counted at the last close, on both sides', () => {
  assert.equal(shown(saleWorking(row(HELD), stock('SHA:609999')))[2], '你 | 200 股还拿着，按 2026-03-25 收盘 9.1 算，费用是估算 | 200 × 9.1 = 1,820.00 − 费用 5.93 = 1,814.07');
  const early = row(EARLY);
  const stopped = row(HELD, { ended: { day: '2026-03-13', close: '9.1' } });
  assert.match(shown(saleWorking(stopped, { last_day: '2026-03-25', last_close: '8.2' }))[2], /按 2026-03-13 收盘 9\.1 算.* 200 × 9\.1 = /, 'where the rule ended, not the last close of the stock');
  assert.deepEqual([saleEnded(stopped), saleEnded(row(HELD)), saleEnded({ ...row(LATE), ended: stopped.ended })], ['只算到 2026-03-13', null, null], 'a sale that is done counts to its own day');
  const never = { ...early, rule: { ...early.rule, decided: null, day: null, reason: null, because: [], close: null, price: '9.1', gross: '910.00', fee: '0.96', net: '909.04' }, difference: '64.63', difference_cny: '64.63' };
  assert.equal(shown(saleWorking(never, stock('SHA:609999')))[1], '规则 | 还没有要求卖，按 2026-03-25 收盘 9.1 算，费用是估算 | 100 × 9.1 = 910.00 − 费用 0.96 = 909.04');
  addsUp(saleWorking(never, stock('SHA:609999')));
  const due = row(HELD, { status: 'due' });
  due.rule = { ...due.rule, decided: '2026-03-25', day: null, reason: 'max_hold', because: ['持有满 3 个交易日'], close: '9.1', price: '9.1' };
  assert.match(shown(saleWorking(due, stock('SHA:609999')))[1], /^规则 \| 2026-03-25 收盘 9\.1，持有满 3 个交易日 → 还没有成交，按 2026-03-25 收盘 9\.1 算，费用是估算/);
});

test('what the conditions read, and a level that was reached', () => {
  const rule = (change) => shown(saleWorking({ ...row(LATE), rule: { ...row(LATE).rule, ...change } }, stock('SHE:309999')))[1].split(' | ')[1];
  assert.equal(rule({ seen: [{ label: '20 日均线', value: '9.52' }] }), '2026-03-06 收盘 9.4，20 日均线 9.52，收盘价小于 9.5 → 2026-03-09 开盘 9.35 卖出');
  assert.equal(rule({ reason: 'stop', because: ['跌 5%'], decided: '2026-03-06', day: '2026-03-06', price: '9.5' }), '2026-03-06 跌到 9.5，跌 5%，当天按这个价卖出');
  assert.equal(rule({ reason: 'trailing', because: ['从最高点回落 6%'], day: '2026-03-06', price: '9.77' }), '2026-03-06 跌到 9.77，从最高点回落 6%，当天按这个价卖出');
  assert.equal(rule({ reason: 'target', because: ['涨 4%'], day: '2026-03-06', price: '10.4' }), '2026-03-06 涨到 10.4，涨 4%，当天按这个价卖出');
  assert.equal(rule({ reason: 'stop', because: ['跌 8%'], close: '8.82', day: '2026-03-10', price: '7.6' }), '2026-03-06 就跌到 8.82，跌 8%，一字跌停卖不掉 → 2026-03-10 开盘 7.6 卖出');
  assert.equal(rule({ reason: 'stop', because: ['跌 8%'], close: '8.82', day: null }), '2026-03-06 就跌到 8.82，跌 8%，一字跌停卖不掉 → 还没有成交，按 2026-03-25 收盘 11.3 算，费用是估算');
  assert.ok(shown(saleWorking(row(LATE, { buy: { ...row(LATE).buy, day: '2026-03-06' } }), undefined))[1].endsWith('买的那天卖出条件已经成立。'));
  assert.match(rule({ reason: 'stop', because: ['止损 8%'], level: '9.2', close: '8.82', day: '2026-03-10', price: '7.6' }), /^2026-03-06 就跌到 9\.2，止损 8%，一字跌停卖不掉/, 'the line itself where the service gives it');
});

test('shares held when the rule began: from the close at which it took over', () => {
  const taken = (change = {}) => row(LATE, { buy: { event_id: 'b1', day: '2026-02-20', quantity: '1000', price: null, taken: { day: '2026-02-27', price: '9.9' } }, ...change });
  assert.equal(saleWorking(taken(), stock('SHE:309999'))[0].text, '规则开始时就拿着 1,000 股，按 2026-02-27 收盘 9.9 接手');
  assert.equal(purchaseText(taken()), '2026-02-20 买入', 'the day of the real purchase tells the rows apart');
  const text = (reason, own = null) => saleWorking(taken({ rule: { ...row(LATE).rule, reason, own } }), stock('SHE:309999')).flatMap(({ notes: under }) => under ?? []).join(' ');
  assert.match(text('stop'), /这个价位从接手价算起。/);
  assert.match(text('max_hold'), /持有天数从规则开始那天算起。/);
  assert.doesNotMatch(text('stop', { day: '2026-03-18', price: '10.35' }), /接手/, 'the rule has bought them itself since');
  assert.doesNotMatch(text('signal'), /接手|规则开始/);
});

test('a level counts from the rule\'s own purchase, and the row says from which', () => {
  const texts = (reason, own = { day: '2026-03-18', price: '10.35' }) =>
    saleWorking({ ...row(LATE), rule: { ...row(LATE).rule, reason, own, because: ['涨 4%'], day: '2026-03-20', decided: '2026-03-20', price: '10.77' } }, stock('SHE:309999')).map(({ text, notes }) => [text, ...(notes ?? [])].join(' ')).join('\n');
  for (const reason of ['stop', 'target', 'trailing']) assert.match(texts(reason), /规则手里这些是它自己 2026-03-18 按 10\.35 买的，这个价位从那次算起。/);
  assert.match(texts('max_hold'), /规则手里这些是它自己 2026-03-18 按 10\.35 买的，持有天数从那天算起。/);
  assert.doesNotMatch(texts('signal'), /它自己/, 'a condition reads the market and no purchase');
  assert.doesNotMatch(texts('target', null), /它自己/, 'it still has the shares since his purchase');
});

test('shares that were split between the two sides: when, and that the numbers are the same thing', () => {
  const split = row(LATE, { splits: [{ day: '2026-03-10', ratio: '1.8' }], shares: { rule: '1000', actual: '1800' } });
  const texts = saleWorking(split, stock('SHE:309999')).map(({ text }) => text);
  assert.ok(texts.includes('2026-03-10 起 1 股变 1.8 股：规则那边的 1,000 股就是你这边的 1,800 股。'), texts.join('\n'));
  assert.ok(saleWorking({ ...split, shares: { rule: '1800', actual: '1800' } }, undefined).some(({ text }) => text === '2026-03-10 起 1 股变 1.8 股。'));
  assert.ok(buyWorking({ ...answer.bought[1], splits: split.splits }).some(({ text }) => text === '2026-03-10 起 1 股变 1.8 股。'));
});

test('tax on dividends of earlier rows is explained where it is, and only there', () => {
  const note = '红利税按买入以来的全部分红算，前面几行已经算过的分红也在内。';
  const under = (dividends, tax) => {
    const paid = row(LATE);
    Object.assign(paid.actual, { dividends, tax });
    return saleWorking(paid, undefined).flatMap((line) => line.notes ?? []);
  };
  assert.ok(under('0.00', '37.50').includes(note));
  assert.ok(under('100.00', '37.50').includes(note));
  for (const [dividends, tax] of [['0.00', '0.00'], ['100.00', '20.00'], ['100.03', '20.01'], ['100.00', '10.00'], ['0.00', null]]) assert.ok(!under(dividends, tax).includes(note), `${dividends} ${tax}`);
});

test('dividends and their tax are in the sum; what is not known is said, never a zero', () => {
  const side = { gross: '19300.00', fee: '14.84', dividends: '1000.00', tax: '200.00', net: '20085.16' };
  const other = { gross: '19400.00', fee: '14.89', dividends: '1000.00', tax: '200.00', net: '20185.11' };
  const paid = row(LATE, { difference: '-99.95', difference_cny: '-99.95' });
  Object.assign(paid.actual, side, { price: '19.3' });
  Object.assign(paid.rule, other, { price: '19.4' });
  const lines = saleWorking(paid, stock('SHE:309999'));
  assert.match(lines[2].steps, /^1,000 × 19\.3 = 19,300\.00 − 费用 14\.84 \+ 分红 1,000\.00 − 红利税 200\.00 =$/);
  addsUp(lines);

  const free = row(LATE, { difference: '-350.00', difference_cny: '-350.00', estimated: true });
  Object.assign(free.actual, { fee: null, net: '9000.00' });
  Object.assign(free.rule, { fee: null, net: '9350.00' });
  const without = saleWorking(free, stock('SHE:309999'));
  assert.deepEqual(shown(without).slice(1, 4).map((line) => line.split(' | ').at(-1)), ['1,000 × 9.35 = 9,350.00', '1,000 × 9 = 9,000.00', '这个账户里有估算的买卖，费用两边都没有算。']);
  addsUp(without);

  const opening = row(HELD);
  opening.buy = { event_id: null, day: null, quantity: '300', price: null };
  opening.rule.tax = null;
  opening.actual.tax = null;
  const beginning = shown(saleWorking(opening, stock('SHA:609999')));
  assert.equal(beginning[0], '买入 | 记录开始时就有的 300 股，不知道哪天、多少钱买的');
  assert.ok(beginning.includes('不知道哪天买的，红利税两边都没有算。'));
  assert.doesNotMatch(beginning.join('\n'), /null|不可用|费用 0\.00|红利税 0/);
});

test('a stock in another currency: worked out in its own, then in CNY', () => {
  const foreign = row(LATE, { currency: 'HKD', difference_cny: '-321.75' });
  assert.deepEqual(shown(saleWorking(foreign, stock('SHE:309999'))).slice(-2), ['差额 | 8,990.50 − 9,340.23 = -349.73 | 以上金额单位是港元。', '按现在的汇率折成人民币 -¥321.75']);
  assert.equal(shown(saleWorking({ ...foreign, difference_cny: null, reason: '没有可用的 HKD 汇率' }, stock('SHE:309999'))).at(-1), '还折不成人民币：没有可用的 HKD 汇率。');
});

test('a purchase: its cost, what became of it, or what the rule paid', () => {
  const [none, late] = answer.bought;
  assert.deepEqual(shown(buyWorking(none)), [
    '你 | 2026-03-13 买入 300 股 @ 9.1 | 300 × 9.1 = 2,730.00 + 费用 5.03 = 2,735.03',
    '规则 | 没有买这一笔，所以它到现在赚的、亏的都算进来',
    '你 | 300 股还拿着，按 2026-03-25 收盘 9.1 算，费用是估算 | 300 × 9.1 = 2,730.00 − 费用 6.40 = 2,723.60',
    '差额 | 2,723.60 − 2,735.03 = -11.43',
  ]);
  assert.deepEqual(shown(buyWorking(late)), [
    '规则 | 2026-03-17 收盘，收盘价大于 10.1 → 2026-03-18 开盘 10.35 买入 | 1,000 × 10.35 = 10,350.00 + 费用 5.10 = 10,355.10',
    '你 | 2026-03-24 买入 1,000 股 @ 11 | 1,000 × 11 = 11,000.00 + 费用 5.11 = 11,005.11',
    '差额 | 10,355.10 − 11,005.11 = -650.01',
  ]);
  // The rule bought a part of them too, a part was sold: G14 and G26.
  const mixed = {
    ...none, quantity: '1500', shares: '1000', cost: '9105.09', fee: '5.09', result: '823.07', result_cny: '823.07',
    parts: [
      { kind: 'sold', event_id: 's', day: '2026-03-16', shares: '400', price: '9.3', gross: '3720.00', fee: '6.90', dividends: '0.00', tax: '0.00', net: '3713.10' },
      { kind: 'rule', event_id: null, day: '2026-03-18', shares: '600', price: '10.35', gross: '6210.00', fee: '5.06', dividends: '0.00', tax: '0.00', net: '6215.06' },
    ],
  };
  const lines = buyWorking(mixed);
  assert.equal(lines[0].text, '2026-03-13 买入 1,500 股 @ 9.1，其中 1,000 股算在这里，其余是把卖掉的买回来');
  assert.equal(lines[1].text, '那天不会买', 'it did later, so not everything the purchase made counts');
  assert.equal(lines[3].text, '2026-03-18 才按 10.35 也买了 600 股，从那天起两边一样，所以只算到那天');
  assert.equal(lines.at(-1).steps, '3,713.10 + 6,215.06 − 9,105.09 =');
  addsUp([lines[0], lines[2], lines.at(-1)]);
  // A split between the rule's purchase and his: its price goes with its own number of shares; without that only the cost is given.
  const split = { ...late, shares: '2000', quantity: '2000', price: '5.5' };
  const counted = buyWorking({ ...split, rule: { ...late.rule, quantity: '1000' } });
  assert.deepEqual([counted[0].steps, counted[0].result, counted[1].steps], ['1,000 × 10.35 = 10,350.00 + 费用 5.10 =', '10,355.10', '2,000 × 5.5 = 11,000.00 + 费用 5.11 =']);
  const old = buyWorking({ ...split, rule: { ...late.rule, quantity: null } });
  assert.deepEqual([old[0].steps, old[0].result], [undefined, '10,355.10']);
  const unpaid = shown(buyWorking({ ...none, fee: null, cost: '2730.00', parts: [{ ...none.parts[0], fee: null, net: '2730.00' }], result: '0.00', result_cny: '0.00' }));
  assert.ok(unpaid.includes('这个账户里有估算的买卖，费用两边都没有算。'));
  assert.equal(unpaid[2], '你 | 300 股还拿着，按 2026-03-25 收盘 9.1 算 | 300 × 9.1 = 2,730.00');
});

// ---------------------------------------------------------------------------------------------- prices on their way

const waiting = (change = () => {}) => changed((copy) => {
  copy.quotes = { behind: [{ ticker: 'HKG:09999', last_day: null }], update: { tickers: ['HKG:09999'], start: '2025-06-01' } };
  change(copy);
});

test('a stock is asked for once a visit, one that failed never again', () => {
  const { quotes } = waiting();
  const none = new Set();
  assert.deepEqual(stocksToFetch(answer.quotes, new Map(), none), []);
  assert.deepEqual(stocksToFetch(quotes, new Map(), none), ['HKG:09999']);
  assert.deepEqual(stocksToFetch(quotes, new Map([['HKG:09999', '2025-06-01']]), none), []);
  assert.deepEqual(stocksToFetch(quotes, new Map([['HKG:09999', '2025-09-01']]), none), ['HKG:09999'], 'another rule looks further back');
  assert.deepEqual(stocksToFetch(quotes, new Map([['HKG:09999', null]]), none), ['HKG:09999']);
  assert.deepEqual(stocksToFetch(quotes, new Map([['HKG:09999', '2025-09-01']]), new Set(['HKG:09999'])), []);
  const american = { behind: [], update: { tickers: ['NASDAQ:XX'], start: '2025-06-01' } };
  assert.deepEqual(stocksToFetch(american, new Map([['NASDAQ:XX', '2025-09-01']]), new Set(['US:XX'])), [], 'the download names it in its own way');
  const more = { behind: [], update: { tickers: ['A:1', 'A:2'], start: null } };
  assert.deepEqual(stocksToFetch(more, new Map([['A:1', null]]), none), ['A:2'], 'the ones after the first fifty');
});

test('while prices are on their way a stock that waits for them is not refused', () => {
  const data = waiting();
  assert.equal(notJudged(data, false).length, 2);
  assert.deepEqual(notJudged(data, true).map((item) => item.ticker), ['SHA:609999']);
  assert.match(groundLine(data, true), /；1 项没有核对。$/);
  const poor = waiting((copy) => { copy.counts.judged = 1; });
  assert.deepEqual([mostlyUnjudged(poor, true), mostlyUnjudged(poor, false) !== null], [null, true]);
  assert.equal(readyStocks(data), 3);
});

test('what the page shows: an answer, or why there is none', () => {
  const empty = (range, change = () => {}) => changed((copy) => {
    Object.assign(copy, { range, stocks: [], rows: [], bought: [], not_judged: [], not_bought: [], first: null });
    copy.counts.judged = 0;
    change(copy);
  });
  assert.equal(stageOf(answer, false), 'answer');
  assert.equal(stageOf(empty('all'), false), 'nothing');
  assert.equal(stageOf(empty('3m'), false), 'period');
  assert.equal(stageOf(changed((copy) => { copy.stocks.forEach((item) => { item.skipped = true; }); copy.counts.judged = 0; }), false), 'skipped');
  const first = waiting((copy) => { copy.counts.judged = 0; });
  assert.equal(stageOf(first, true), 'waiting');
  assert.equal(stageOf(first, false), 'unjudged', 'the download has ended without them');
});

// ---------------------------------------------------------------------------------------------- the rules for the pages

test('no text says what to do, and no figure becomes a binary number', () => {
  const folder = join(SRC, 'components', 'trades', 'rule');
  const files = ['features/trades/rule.ts', 'pages/trades/RuleCheck.tsx', ...(existsSync(folder) ? readdirSync(folder).map((name) => `components/trades/rule/${name}`) : [])].filter((name) => existsSync(join(SRC, name)));
  for (const name of files) {
    const source = readFileSync(join(SRC, name), 'utf8');
    assert.doesNotMatch(source, /应该|建议|赶紧|尽快|马上卖|立即卖|目标价|仓位|该卖了|违反|违规/, name);
    source.split('\n').forEach((line, index, lines) => {
      if (!/parseFloat|\bNumber\(|toFixed|Math\.round|digits:\s*\d/.test(line)) return;
      assert.ok(/exact-ok:/.test(line) || /exact-ok:/.test(lines[index - 1] ?? ''), `${name}:${index + 1} turns a figure into a binary number`);
    });
  }
});

test('我的规则: a sale in time says whether it was a good one, beside the difference and not in it', () => {
  const sold = answer.rows.find((one) => one.status === 'on_time' && one.counted);
  const lines = saleWorking(sold, stock(sold.ticker));
  assert.deepEqual(saleWorking({ ...sold, held_on: null }, stock(sold.ticker)).slice(lines.length), [{ who: '', text: '按时卖的。卖了还不到 20 个交易日，还看不出卖得好不好。' }]);
  const [held] = saleWorking({ ...sold, held_on: { until: '2026-04-08', net: '4642.25', difference: '-1699.13', difference_cny: '-1699.13' } }, stock(sold.ticker)).slice(lines.length);
  assert.deepEqual([held.text, held.result], ['要是没卖，拿到 2026-04-08 是 4,642.25；你按时卖了，和那样比', '-1,699.13']);
  assert.ok(held.steps.endsWith('− 4,642.25 ='));
  const late = answer.rows.find((one) => one.status === 'late');
  assert.deepEqual(saleWorking({ ...late, held_on: null }, stock(late.ticker)), saleWorking(late, stock(late.ticker)), 'only what was sold in time');
  const extra = answer.bought.find((one) => one.parts.length);
  const parts = extra.parts.map((part) => ({ ...part, held_on: { until: '2026-04-08', net: '1', difference: '2', difference_cny: '2' } }));
  assert.equal(buyWorking({ ...extra, parts }).length, buyWorking(extra).length + parts.length);
});

test('from a case to the table that has its row', () => {
  const by = (status) => answer.rows.find((one) => one.status === status && one.counted);
  assert.equal(partWith(answer, by('late'), null), null);
  assert.equal(partWith(answer, by('late'), 'late'), 'late');
  assert.equal(partWith(answer, by('late'), 'early'), null, 'the table shows other rows now');
  assert.equal(partWith(answer, by('on_time'), 'late'), 'on_time');
});
