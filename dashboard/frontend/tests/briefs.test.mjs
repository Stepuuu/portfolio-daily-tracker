// Run from the repository root: node --experimental-strip-types --test "dashboard/frontend/tests/*.test.mjs"
// The 今日简报 page's decisions: which state a column is in, how a fact's value, chip and source line
// read, where references lead, when to ask again. Payloads follow backend/api/briefs.py.
import assert from 'node:assert/strict';
import { readFileSync, readdirSync } from 'node:fs';
import test from 'node:test';
import {
  KINDS, POLL_BUSY_MS, POLL_TODAY_MS, briefDigest, calendarMark, columnState, commonMeta, dateLabel, demoJump, detailParts, factChips,
  factDetail, factMeta, factValue, headerQuality, itemText, newestText, noticesOf, pnlRows, pollInterval, qualityNote, refTarget, sectionWeight,
  timeLabel, withoutLevels,
} from '../src/features/briefs/view.ts';
import { newPlanHref } from '../src/features/plans/link.ts';
import { setLanguage, t } from '../src/lib/i18n.ts';

const DAY = '2026-11-17';
const GENERATED = '2026-11-17T15:45:00+08:00';

function fact(overrides = {}) {
  return {
    label: '示例', value: '1.00', unit: 'pct', text: '示例文字', source: 'fake', as_of: GENERATED, status: null,
    ref: null, metric: 'distance_pct', ...overrides,
  };
}

function item(state, overrides = {}) {
  return {
    kind: 'premarket', title: '盘前简报', trading_date: DAY, enabled: true, time: '08:45',
    due_at: `${DAY}T08:45:00+08:00`, state, state_text: state, reason: null, run: null, brief: null, can_run: false,
    run_refusal: null, ...overrides,
  };
}

function brief(overrides = {}) {
  return {
    kind: 'premarket', title: '盘前简报', trading_date: DAY, generated_at: '2026-11-17T08:45:12+08:00', sections: [],
    quality: { level: 'complete', estimated: 0, unavailable: 0, text: '所有数字都有来源且已核实' }, notices: [],
    commentary: null, version: 1, ...overrides,
  };
}

function day(pre, post, overrides = {}) {
  return {
    date: DAY, current_trading_date: DAY, is_trading_day: true, previous_date: '2026-11-16', next_date: null,
    latest_date: null, now: `${DAY}T16:00:00+08:00`, mode: 'normal', scheduler_alive: true,
    items: { premarket: pre, postmarket: post }, ...overrides,
  };
}

test('dates and times read in Beijing time', () => {
  assert.equal(dateLabel('2026-11-17'), '2026-11-17 周二');
  assert.equal(dateLabel('2026-11-22'), '2026-11-22 周日');
  assert.equal(dateLabel('bad'), 'bad');
  assert.equal(timeLabel('2026-11-17T08:45:12+08:00', DAY), '08:45');
  assert.equal(timeLabel('2026-11-17T00:45:12Z', DAY, true), '08:45:12');
  assert.equal(timeLabel('2026-11-16T15:00:00+08:00', DAY), '11-16 15:00');
  assert.equal(timeLabel(null, DAY), '');
  assert.deepEqual(KINDS, ['premarket', 'postmarket']);
});

test('a day without a brief names the newest one; of a day whose brief is to come it does not say that there is none', () => {
  const at = (soFar, overrides = {}) => newestText(day(item('scheduled', { so_far: soFar }), item('scheduled'), { latest_date: '2026-11-16', ...overrides }));
  assert.equal(at(null), '2026-11-17 没有简报，最近一期是 2026-11-16。');
  assert.equal(at(brief()), '2026-11-17 的简报还没有生成，最近一期是 2026-11-16。');
  assert.equal(at(brief(), { latest_date: null }), null);
  assert.equal(at(brief(), { latest_date: DAY }), null);
  assert.equal(newestText(day(item('ok', { brief: brief() }), item('scheduled'), { latest_date: '2026-11-18' })), null);
});

test('each state of a column says what is going on and offers the right action', () => {
  const generated = columnState(item('ok', { brief: brief() }), false);
  assert.deepEqual(generated, { status: '08:45 生成', tone: 'neutral', reason: null, showBrief: true, action: null, actionBlocked: null });
  assert.equal(columnState(item('scheduled'), false).status, '尚未生成 · 08:45 自动生成');
  assert.equal(columnState(item('running'), false).tone, 'busy');
  assert.equal(columnState(item('pending'), false).status, '等待生成');
  // Waiting for the announcements is not being made: what is there stands, with what is still to come.
  const run = { status: 'pending', error_category: 'waiting', next_attempt_at: `${DAY}T09:00:00+08:00` };
  const again = columnState(item('pending', { run, brief: brief(), reason: '有公告还没有读到，读到后会再生成一次' }), false);
  assert.deepEqual([again.status, again.tone, again.reason, again.showBrief], ['08:45 生成', 'neutral', '有公告还没有读到，读到后会再生成一次', true]);
  const first = columnState(item('pending', { run, reason: '公告还在读取，读完就生成' }), false);
  assert.deepEqual([first.status, first.tone, first.reason], ['等待生成', 'neutral', '公告还在读取，读完就生成']);
  const failed = columnState(item('failed', { reason: '行情全部不可用', can_run: true, brief: brief() }), false);
  assert.deepEqual([failed.status, failed.tone, failed.reason, failed.action, failed.actionBlocked, failed.showBrief],
    ['失败', 'warn', '行情全部不可用', 'rerun', null, true]);
  const blocked = columnState(item('failed', { reason: 'x', can_run: false, run_refusal: '后台调度器未运行，不能生成。' }), false);
  assert.deepEqual([blocked.action, blocked.actionBlocked], [null, '后台调度器未运行，不能生成。'], 'offered only when can_run');
  const due = columnState(item('due', { reason: '已到 08:45，等待后台调度器生成。', can_run: true }), false);
  assert.deepEqual([due.status, due.action], ['尚未生成', 'run']);
  const demo = columnState(item('demo', { brief: brief() }), true);
  assert.deepEqual([demo.status, demo.action], ['演示数据 · 08:45 生成', null]);
  assert.equal(columnState(item('failed', { reason: 'x', can_run: false }), true).action, null, 'the demo offers no run');
  assert.equal(columnState(item('not_trading_day', { state_text: '非交易日' }), false).status, '非交易日');
  const off = columnState(item('skipped', { state_text: '已跳过', reason: '已关闭（TRACKER_PREMARKET=0）', can_run: false,
    run_refusal: '盘前简报已关闭（TRACKER_PREMARKET=0），不能生成。' }), false);
  assert.deepEqual([off.action, off.actionBlocked], [null, '盘前简报已关闭（TRACKER_PREMARKET=0），不能生成。']);
  assert.equal(columnState(item('skipped', { state_text: '已跳过', can_run: true }), false).action, 'rerun');
});

test('values: money and counts keep every digit, a percentage shows two places with its full value; null is 不可用', () => {
  assert.deepEqual(factValue(fact({ value: '0.52', signed: true })), { text: '+0.52%', tone: 'up', missing: false });
  assert.deepEqual(factValue(fact({ value: '-2.22' })), { text: '-2.22%', tone: null, missing: false });
  assert.deepEqual(factValue(fact({ value: '-55.00', unit: 'CNY', signed: true })), { text: '-¥55.00', tone: 'down', missing: false });
  assert.equal(factValue(fact({ value: '16500.00', unit: 'CNY' })).text, '¥16,500.00');
  assert.equal(factValue(fact({ value: '10.00', unit: 'USD', signed: true })).text, '+$10.00');
  assert.equal(factValue(fact({ value: 4, unit: 'count', text: '4 笔（买入 3，卖出 1）' })).text, '4');
  assert.equal(factValue(fact({ value: 2, unit: 'count', text: '成交 4 笔：偏离计划 2 笔，按计划 1 笔，未核对 1 笔' })).text, '2');
  assert.equal(factValue(fact({ value: 1, unit: 'count', text: '买入价 62 高于计划入场区间 58–61。' })).text, '1');
  assert.equal(factValue(fact({ value: 1, unit: 'count', text: '示例研究标的' })).text, '1');
  assert.equal(factValue(fact({ value: 12, unit: 'count', text: '1 笔' })).text, '12', 'the phrase must be the count');
  assert.equal(factValue(fact({ value: 0, unit: 'count', text: '没有到期的复查' })).text, '0', 'a zero stays 0');
  assert.equal(factValue(fact({ value: 0, unit: 'count', text: '今日 3 项' })).text, '0');
  assert.equal(factValue(fact({ value: '2026-11-10', unit: 'date' })).text, '2026-11-10');
  assert.deepEqual(factValue(fact({ value: null, text: '不可用：缺少 USD 汇率' })), { text: '不可用', tone: null, missing: true });
  const notAsked = fact({ value: null, unit: 'count', text: '未查询：只支持 A 股', status: { code: 'not_queried', reason: '只支持 A 股', estimated: false } });
  assert.equal(factValue(notAsked).text, '不可用', 'the value position never holds a sentence');
  assert.equal(factValue(fact({ value: '10.005', unit: 'HKD' })).text, 'HK$10.005', 'the backend digits, not re-rounded');
  assert.equal(factValue(fact({ value: '54.004', unit: 'HKD', signed: true })).text, '+HK$54.004');
  assert.deepEqual(factValue(fact({ value: '-2.226', unit: 'pct' })),
    { text: '-2.23%', full: '-2.226%', label: '-2.23%，完整值 -2.226%', tone: null, missing: false });
  assert.equal(factValue(fact({ value: '5', unit: 'pct' })).text, '5.00%');
  assert.equal(factValue(fact({ value: '0.004', unit: 'pct', signed: true })).text, '+0.004%', 'what is not zero never reads as zero');
  assert.equal(factValue(fact({ value: '0.00', signed: true })).tone, 'flat');
  assert.deepEqual(factValue(fact({ value: '57.901495', unit: 'pct' })),
    { text: '57.90%', full: '57.901495%', label: '57.90%，完整值 57.901495%', tone: null, missing: false });
});

test('the detail line is the backend sentence; for a null value it is the reason', () => {
  assert.equal(factDetail(fact({ text: '11-16 收盘价 10.50，距止损还有 6.67%' })), '11-16 收盘价 10.50，距止损还有 6.67%');
  assert.equal(factDetail(fact({ value: null, text: '不可用：fake：fake_quotes.json 中没有该代码' })), 'fake：fake_quotes.json 中没有该代码');
  assert.equal(factDetail(fact({ value: null, text: '未查询：公告与新闻数据源只支持 A 股' })), '未查询：公告与新闻数据源只支持 A 股');
  assert.equal(factDetail(fact({ value: 3, unit: 'count', text: '3 项' })), null, 'the value already says it');
  assert.equal(factDetail(fact({ value: 0, unit: 'count', text: '没有到期的复查' })), '没有到期的复查', 'the sentence moves here');
  // What stands on the right of the row is not said again on the left.
  assert.equal(factDetail(fact({ value: 4, unit: 'count', text: '4 笔（买入 3，卖出 1）' })), '买入 3，卖出 1');
  assert.equal(factDetail(fact({ value: 2, unit: 'count', text: '2 条；其中 1 条通知未读' })), '其中 1 条通知未读');
  assert.equal(factDetail(fact({ value: 1, unit: 'count', text: '12 笔（买入 12）' })), '12 笔（买入 12）', 'another number');
  assert.equal(factDetail(fact({ value: '480.00', unit: 'CNY', signed: true, text: '+¥480.00（A股 11-17 收盘）' })), 'A股 11-17 收盘');
  assert.equal(factDetail(fact({ value: '480.00', unit: 'CNY', signed: true, text: '+¥480.00' })), null);
  assert.equal(factDetail(fact({ value: '-90.00', unit: 'CNY', signed: true, text: '-¥90.00（-0.70%），含盘中价，收盘后会变' })), '（-0.70%），含盘中价，收盘后会变');
  assert.equal(factDetail(fact({ value: '3584.59', unit: 'CNY', signed: true, text: '+HK$3,960.00 ≈ +¥3,584.59（香港 11-17 盘中价）' })),
    '+HK$3,960.00 ≈ +¥3,584.59（香港 11-17 盘中价）', 'the amount in its own currency stays');
  assert.equal(factDetail(fact({ value: '0.50', signed: true, text: '6,050.12 点 +0.50%（纽约 11-16 收盘价）' })), '6,050.12 点（纽约 11-16 收盘价）');
  assert.equal(factDetail(fact({ value: 2, unit: 'count', text: '成交 4 笔：偏离计划 2 笔' })), '成交 4 笔：偏离计划 2 笔');
  const group = fact({ value: 1, unit: 'count', text: '买入价 62 高于计划入场区间 58–61。',
    items: [{ text: '买入 示例宽基 100 股 @ 62.00：买入价 62 高于计划入场区间 58–61。' }] });
  assert.equal(factDetail(group), null, 'the trade row says it');
  const names = fact({ value: 2, unit: 'count', text: '示例一号、示例二号',
    items: [{ text: '示例一号（SHA:600001）' }, { text: '示例二号（SHA:600002）' }] });
  assert.equal(factDetail(names), null);
  const unchecked = fact({ value: 1, unit: 'count', text: '确认这些成交时还没有任何交易计划', items: [{ text: '卖出 示例港股 50 股 @ 51.50' }] });
  assert.equal(factDetail(unchecked), '确认这些成交时还没有任何交易计划');
});

test('chips mark what is not a verified figure, each mark on its own, with the reason for hover and focus', () => {
  const labels = (status, more = {}) => factChips(fact({ status, ...more }), DAY).map((chip) => chip.label);
  assert.deepEqual(labels({ code: 'closed', reason: null, estimated: false }), []);
  assert.deepEqual(labels({ code: 'live', reason: null, estimated: false }), []);
  const [stale, staleEstimate] = factChips(fact({ as_of: '2026-11-17T14:10:00+08:00', status: { code: 'stale', reason: '行情停在 14:10', estimated: true } }), DAY);
  assert.deepEqual(stale, { label: '已过期 14:10', tone: 'warn', title: '行情停在 14:10' });
  assert.deepEqual(staleEstimate, { label: '估算', tone: 'warn', title: '行情停在 14:10' });
  const [close] = factChips(fact({ as_of: '2026-11-16T16:08:00+08:00', status: { code: 'closed', reason: '未核实', estimated: true } }), DAY);
  assert.deepEqual(close, { label: '收盘价 11-16 16:08', tone: 'warn', title: '未核实' });
  assert.deepEqual(factChips(fact({ status: { code: 'estimated', reason: '汇率 USD：已过期', estimated: true } }), DAY),
    [{ label: '估算', tone: 'warn', title: '汇率 USD：已过期' }]);
  assert.deepEqual(labels({ code: 'delayed', reason: '约 3 分钟', estimated: false }), ['延迟']);
  // A live Hong Kong price converted at a stale rate: the quote needs no chip, the estimate still shows.
  assert.deepEqual(factChips(fact({ unit: 'CNY', status: { code: 'live', reason: '汇率未经核实为最新', estimated: true } }), DAY),
    [{ label: '估算', tone: 'warn', title: '汇率未经核实为最新' }]);
  // An intraday price of a session still trading: its own amber mark, estimated or not.
  assert.deepEqual(labels({ code: 'live', reason: '香港 11-17 盘中价 15:44（非收盘价，16:00 收盘）', estimated: false, provisional: true }), ['盘中价']);
  assert.deepEqual(labels({ code: 'estimated', reason: '含港股盘中价', estimated: true, provisional: true }), ['估算', '盘中价']);
  assert.deepEqual(labels({ code: 'provisional', reason: '含港股盘中价', estimated: false, provisional: true }), ['盘中价']);
  assert.deepEqual(factChips(fact({ value: null, text: '未查询：x', status: { code: 'not_queried', reason: 'x', estimated: false } }), DAY),
    [{ label: '未查询', tone: 'warn', title: 'x' }]);
});

test('the quiet source line: quote source and its own time; the brief time is not repeated', () => {
  assert.equal(factMeta(fact({ as_of: '2026-11-17T15:00:00+08:00' }), GENERATED, DAY), '模拟行情 15:00');
  assert.equal(factMeta(fact({ source: 'eastmoney', as_of: '2026-11-16T15:00:00+08:00' }), GENERATED, DAY), '东财 11-16 15:00');
  assert.equal(factMeta(fact({ source: '账本（版本 7）' }), GENERATED, DAY), '账本（版本 7）');
  assert.equal(factMeta(fact({ source: null, as_of: GENERATED }), GENERATED, DAY), '');
  const converted = fact({ source: 'fake', as_of: '2026-11-17T05:00:00+08:00', unit: 'CNY',
    fx: { currency: 'USD', rate: '7.1', source: 'fake', as_of: '2026-11-17T15:44:55+08:00', status: 'live', reason: null, estimated: false } });
  assert.equal(factMeta(converted, GENERATED, DAY), '模拟行情 05:00 · 汇率 USD 7.1 模拟行情 15:44');
});

test('references become links only to routes that exist', () => {
  const routes = new Set(['/', '/market', '/stock', '/plans', '/ledger']);
  assert.deepEqual(refTarget({ plan_id: 2, ticker: 'SHA:DEMO' }, routes), { href: '/plans?plan=2', label: '查看计划 #2' });
  assert.equal(refTarget({ plan_id: 2 }, new Set(['/'])), null);
  assert.equal(refTarget({ alert_event_id: 7, alert_rule_id: 3 }, routes), null, 'no /alerts page in this build');
  assert.deepEqual(refTarget({ alert_event_id: 7 }, new Set([...routes, '/alerts'])), { href: '/alerts', label: '查看提醒' });
  assert.deepEqual(refTarget({ ticker: 'SHA:DEMO' }, routes), { href: '/stock?ticker=SHA:DEMO', label: '查看走势和持仓' });
  assert.equal(refTarget({ ticker: 'IDX:000001' }, routes).href, '/stock?ticker=IDX:000001');
  assert.equal(refTarget({ ticker: null, ledger_event_id: 'e1' }, routes), null, 'a null in the payload is no reference');
  assert.equal(refTarget({ plan_id: null, alert_rule_id: null, ticker: 'SHA:DEMO' }, routes).href, '/stock?ticker=SHA:DEMO');
  assert.equal(refTarget({ journal_id: 'j1' }, routes), null);
  assert.deepEqual(refTarget({ journal_id: 'j 1' }, new Set(['/notes'])), { href: '/notes?note=j%201', label: '查看笔记' });
  assert.equal(refTarget(null, routes), null);
});

test('headlines are third-party text shown as such; other sub-rows as written', () => {
  assert.deepEqual(itemText({ title: { untrusted_text: '示例公告' }, published: '2026-11-16' }),
    { text: '示例公告', thirdParty: true, when: '2026-11-16' });
  assert.deepEqual(itemText({ text: '买入 示例二号：买入价 11 高于计划入场区间', level: 'warning' }),
    { text: '买入 示例二号：买入价 11 高于计划入场区间', thirdParty: false, when: null });
});

test('ask again every 2 s while generating, once a minute while today is still to come, else never', () => {
  assert.equal(pollInterval(undefined), false);
  assert.equal(pollInterval(day(item('running'), item('scheduled'))), POLL_BUSY_MS);
  assert.equal(pollInterval(day(item('ok'), item('scheduled'))), POLL_TODAY_MS);
  assert.equal(pollInterval(day(item('ok'), item('ok'))), false);
  assert.equal(pollInterval(day(item('missing'), item('scheduled'), { date: '2026-11-16' })), false);
  // Pre-market done, post-market failed with a retry at 16:00: keep asking, or the page shows the old failure.
  const retrying = item('failed', { kind: 'postmarket', run: { status: 'failed', next_attempt_at: `${DAY}T16:00:00+08:00` } });
  assert.equal(pollInterval(day(item('ok'), retrying)), POLL_TODAY_MS);
  assert.equal(pollInterval(day(item('ok'), retrying, { date: '2026-11-16', current_trading_date: DAY })), POLL_TODAY_MS);
  const waiting = item('pending', { run: { status: 'pending', error_category: 'waiting', next_attempt_at: `${DAY}T09:00:00+08:00` } });
  assert.equal(pollInterval(day(waiting, item('scheduled'))), POLL_TODAY_MS, 'nothing happens before the next minute');
  const final = item('failed', { kind: 'postmarket', run: { status: 'failed', next_attempt_at: null } });
  assert.equal(pollInterval(day(item('ok'), final)), false);
});

test('a day whose calendar is only the weekday fallback is marked', () => {
  const unknown = day(item('scheduled'), item('scheduled'), { calendar: { '2027-01-04': 'weekday_only', '2026-12-31': 'calendar' } });
  assert.equal(calendarMark(unknown, '2027-01-04'), '交易日历未核实（按工作日推算）');
  assert.equal(calendarMark(unknown, '2026-12-31'), null);
  assert.equal(calendarMark(day(item('ok'), item('ok')), DAY), null, 'no calendar map: nothing to say');
});

test('the demo opens on its newest brief when today has none; elsewhere the page stays put', () => {
  const empty = day(item('demo'), item('demo'), { mode: 'demo', latest_date: '2026-11-16' });
  assert.equal(demoJump(empty, null), '2026-11-16');
  assert.equal(demoJump(empty, '2026-11-17'), null, 'a date the person chose');
  assert.equal(demoJump({ ...empty, mode: 'normal' }, null), null);
  assert.equal(demoJump(day(item('demo', { brief: brief() }), item('demo'), { mode: 'demo', latest_date: DAY }), null), null);
});

test('the quality note names what is unknown or estimated', () => {
  assert.equal(qualityNote(brief()), null);
  assert.equal(qualityNote(brief({ quality: { level: 'incomplete', estimated: 1, unavailable: 3, text: '3 项不可用；1 项为估算' } })),
    '3 项不可用；1 项为估算');
});

// -- the digest --------------------------------------------------------------------------------------------

const count = (label, value, metric, more = {}) => fact({ label, value, unit: 'count', metric, text: value === null ? '不可用：示例原因' : `${value} 项`, ...more });
const section = (id, title, facts, more = {}) => ({ id, title, facts, ...more });
const placed = (digest) => [
  ...digest.sections.flatMap((part) => [...(part.lead ? [part.lead] : []), ...part.facts]),
  ...digest.unavailable.groups.flatMap((group) => group.facts),
  ...digest.quiet.groups.flatMap((group) => group.facts),
];
/** Every fact of the brief stands in exactly one place, as the same object. */
function nothingLost(value, message) {
  const facts = value.sections.flatMap((part) => part.facts);
  const found = placed(briefDigest(value));
  assert.equal(found.length, facts.length, message);
  assert.deepEqual(new Set(found), new Set(facts), message);
}

const pnlRow = (name, account, value, more = {}) => fact({
  label: `${name}（${account}）`, value, unit: 'CNY', signed: true, metric: 'day_pnl_cny', text: `${value}（A股 11-17 收盘）`,
  ref: { ticker: 'SHA:DEMO', account }, status: { code: 'closed', reason: null, estimated: false }, figures: { day_pnl: value }, ...more,
});
const PNL = [
  fact({ label: '今日盈亏合计', value: '-80.00', unit: 'CNY', signed: true, metric: 'day_pnl_total', figures: { day_pnl_pct: '-0.70' },
    status: { code: 'provisional', reason: '含港股盘中价', estimated: false, provisional: true }, text: '-¥80.00（-0.70%），含盘中价，收盘后会变' }),
  pnlRow('示例一号', '示例账户', '20.00'),
  pnlRow('示例港股', '示例账户', '-100.00', {
    figures: { day_pnl: '-110.47' }, fx: { currency: 'HKD', rate: '0.9052', source: 'fake', as_of: GENERATED, status: 'live', reason: null, estimated: false },
    status: { code: 'live', reason: '香港 11-17 盘中价 15:44', estimated: false, provisional: true },
  }),
  pnlRow('示例二号', '示例账户', null, { text: '不可用：没有行情', status: { code: 'unavailable', reason: '没有行情', estimated: false } }),
];
const POST = brief({
  kind: 'postmarket', title: '盘后简报', sections: [
    section('trades', '今日成交', [count('今日成交', 2, 'trade_count', { text: '2 笔（买入 1，卖出 1）' }), fact({ label: '买入 示例一号', value: '100.00', unit: 'CNY', metric: 'trade_amount' })]),
    section('plan_check', '计划核对', [count('偏离计划的成交', 0, 'deviation_trade_count'), count('未核对', 2, 'unchecked_count', { items: [{ text: '买入 示例一号' }] })]),
    section('pnl', '今日贡献', PNL),
    section('alerts', '今日触发的提醒', [count('今日触发', 1, 'alert_count'), fact({ label: '示例一号 止损', value: '49.95', unit: 'CNY', metric: 'alert_value', level: 'warning' })]),
    section('levels', '越过止损或目标的持仓', [count('越过止损或目标', 0, 'levels_reached_count')]),
    section('lessons', '待确认的教训', [count('待确认教训', null, 'lesson_count')]),
  ],
});

test('the digest puts warnings first, folds certain zeros and what is unknown apart, and loses nothing', () => {
  const digest = briefDigest(POST);
  assert.deepEqual(digest.sections.map((part) => [part.section.id, part.weight]),
    [['alerts', 'warning'], ['trades', 'content'], ['plan_check', 'content'], ['pnl', 'content']]);
  assert.equal(digest.sections[0].lead.label, '今日触发', "the section's own count stands beside its title");
  assert.deepEqual(digest.quiet.groups.map((group) => group.label), ['偏离计划的成交', '越过止损或目标的持仓']);
  assert.equal(digest.quiet.count, 2);
  assert.deepEqual(digest.unavailable.groups.map((group) => group.label), ['示例二号（示例账户）', '待确认的教训']);
  assert.equal(digest.unavailable.count, 2);
  nothingLost(POST);
});

test('0 and 不可用 are never in the same line, whatever a section mixes', () => {
  const zero = { value: 0, unit: 'count' };
  const variants = [
    zero, { value: null, unit: 'count' }, { value: 3, unit: 'count' }, { value: null, unit: 'pct', level: 'warning' }, { value: '0.00', unit: 'pct' },
    { value: '0.00', unit: 'CNY', signed: true }, { ...zero, level: 'warning' }, { ...zero, status: { code: 'estimated', reason: 'x', estimated: true } },
    { ...zero, status: { code: 'provisional', reason: 'x', estimated: false, provisional: true } }, { ...zero, items: [{ text: 'x' }] },
    { value: null, unit: 'count', status: { code: 'not_queried', reason: 'x', estimated: false } }, { value: '0', unit: 'count' },
  ];
  // Every pair of facts, in one section and in two, in both kinds of brief.
  for (const kind of KINDS) {
    for (const a of variants) {
      for (const b of variants) {
        const [first, second] = [fact({ ...a, label: 'a', metric: 'review_due_count' }), fact({ ...b, label: 'b' })];
        for (const sections of [[section('s', 'S', [first, second])], [section('s', 'S', [first]), section('t', 'T', [second])]]) {
          const value = brief({ kind, sections });
          const digest = briefDigest(value);
          nothingLost(value, JSON.stringify([a, b]));
          for (const group of digest.quiet.groups) for (const item of group.facts) assert.equal(Number(item.value), 0, 'only zeros here');
          for (const group of digest.quiet.groups) for (const item of group.facts) assert.notEqual(item.value, null, 'never an unknown among the zeros');
          for (const group of digest.unavailable.groups) for (const item of group.facts) assert.equal(item.value, null, 'only unknowns here');
          const open = digest.sections.flatMap((part) => [part.lead, ...part.facts]).filter(Boolean);
          for (const item of [first, second]) if (item.level === 'warning') assert.ok(open.includes(item), 'a warning is never folded');
          // A zero that rests on an unverified price is not "nothing to handle".
          for (const item of [first, second]) if (item.status?.estimated || item.status?.provisional) assert.ok(open.includes(item));
        }
      }
    }
  }
});

test('what a section weighs', () => {
  assert.equal(sectionWeight(section('s', 'S', [count('a', 0, 'm'), count('b', 1, 'm', { level: 'warning' })])), 'warning');
  assert.equal(sectionWeight(section('s', 'S', [count('a', 1, 'm', { items: [{ text: 'x', level: 'warning' }] })])), 'warning');
  assert.equal(sectionWeight(section('s', 'S', [count('a', null, 'm', { level: 'warning' })])), 'warning', 'an unknown can be a warning');
  assert.equal(sectionWeight(section('s', 'S', [count('a', 0, 'm'), count('b', 1, 'm')])), 'content');
  assert.equal(sectionWeight(section('s', 'S', [count('a', 0, 'm'), count('b', null, 'm')])), 'unavailable');
  assert.equal(sectionWeight(section('s', 'S', [count('a', 0, 'm')])), 'zero');
  assert.equal(sectionWeight(section('s', 'S', [])), 'zero');
  assert.deepEqual(briefDigest(brief({ sections: [section('s', '到期复查', [])] })).quiet.groups.map((group) => group.label), ['到期复查'], 'an empty section is named');
});

test('the strip of the day after: result, trades, alerts, levels; an unknown result stays in it', () => {
  const stats = briefDigest(POST).stats;
  assert.deepEqual(stats.map((stat) => [stat.label, factValue(stat.fact).text, stat.sub, stat.note]), [
    ['今日盈亏', '-¥80.00', '-0.70%', null], ['成交', '2', null, '买入 1，卖出 1'], ['触发提醒', '1', null, null], ['越过止损或目标', '0', null, '计划和提醒里的'],
  ]);
  const unknown = brief({ kind: 'postmarket', sections: [section('pnl', '今日贡献', [fact({ value: null, unit: 'CNY', metric: 'day_pnl_total', text: '不可用：账本不可读' })])] });
  assert.equal(factValue(briefDigest(unknown).stats[0].fact).text, '不可用');
});

test('the strip before the opening: New York, the nearest stop, alerts, reviews', () => {
  const distance = (label, value, more = {}) => fact({ label, value, metric: 'distance_pct', ...more });
  const value = brief({ sections: [
    section('overnight', '隔夜与上一交易日行情', [
      fact({ label: '纳斯达克综合指数', value: '0.56', signed: true, metric: 'index_change_pct', ref: { ticker: 'IDX:IXIC' } }),
      fact({ label: '标普500', value: '0.50', signed: true, metric: 'index_change_pct', ref: { ticker: 'IDX:SPX' } }),
    ]),
    section('levels', '止损与目标距离', [
      distance('示例一号（示例账户） 止损 54.00', '10.00'), distance('示例二号（示例账户） 目标 9.00', '1.00'),
      distance('示例三号（示例账户） 止损 1,054.00', '9.5'), distance('示例四号 止损 7', null, { text: '不可用：没有行情' }), count('未设止损或目标', 3, 'without_levels_count'),
    ]),
    section('reviews', '到期复查', [count('到期复查', 0, 'review_due_count')]),
    section('alerts', '最近触发的提醒', [count('最近触发的提醒', 1, 'recent_alert_count', { level: 'warning' })]),
    section('pending', '待确认', [count('待确认方案', 0, 'pending_count')]),
  ] });
  // The distance to a stop reads as on the plans and alerts pages: signed, two places.
  assert.deepEqual(briefDigest(value).stats.map((stat) => [stat.label, factValue(stat.fact).text, stat.note]), [
    ['标普500', '+0.50%', null], ['距止损最近', '-9.50%', '示例三号（示例账户）'], ['触发提醒', '1', null], ['到期复查', '0', null],
  ]);
  const shown = (label, percent) => factValue(distance(label, percent)).text;
  assert.deepEqual([shown('示例一号 目标 66.00', '8.55'), shown('示例一号 目标 66.00', '-0.2'), shown('示例一号 止损 54.00', '-1.31'), shown('示例一号 止损 54.00', '0')],
    ['+8.55%', '已达到目标', '已触及止损', '已触及止损']);
  assert.equal(factValue(distance('示例一号 止损 54.00', '11.18')).tone, null, 'a distance is not a gain or a loss');
  nothingLost(value);
  // No quote for any index and no stop anywhere: the strip shows what is known, the unavailable line the rest.
  const bare = brief({ sections: value.sections.map((part) => ({ ...part, facts: part.facts.filter((item) => item.metric !== 'distance_pct')
    .map((item) => (item.metric === 'index_change_pct' ? { ...item, value: null } : item)) })) });
  assert.deepEqual(briefDigest(bare).stats.map((stat) => stat.label), ['未设止损或目标', '触发提醒', '到期复查', '待确认方案']);
  assert.equal(briefDigest(bare).unavailable.count, 2);
});

test('今日贡献 lists the largest result first, with its account, its own currency and its marks', () => {
  const rows = pnlRows(briefDigest(POST).sections.find((part) => part.section.id === 'pnl').facts, DAY, new Set(['/stock']));
  assert.deepEqual(rows.map((row) => [row.name, row.account, row.value.text, row.native, row.marks.map((mark) => mark.label), row.size]), [
    ['示例港股', '示例账户', '-¥100.00', '-HK$110.47', ['盘中价'], -100], ['示例一号', '示例账户', '+¥20.00', null, [], 20],
  ]);
  assert.equal(rows[0].href, '/stock?ticker=SHA:DEMO');
});

test('a holding without a stop or target leads to its plan, by account', () => {
  const bare = count('未设止损或目标', 3, 'without_levels_count', { items: [
    { text: '示例一号（示例账户）（SHA:DEMO）', ref: { ticker: 'SHA:DEMO', account: '示例账户' } },
    { text: '示例类股（NYSE:DEMO.B）', ref: { ticker: 'NYSE:DEMO.B', account: null } },
    { text: '示例二号（示例账户）（SHA:DEMO2）', ref: { ticker: 'SHA:DEMO2', account: '示例账户' } }, { text: '没有代码' },
  ] });
  const groups = withoutLevels(bare);
  assert.deepEqual(groups.map((group) => [group.account, group.items.map((item) => item.name)]), [['示例账户', ['示例一号', '示例二号']], [null, ['示例类股']]]);
  const link = new URL(groups[0].items[0].href, 'http://app.invalid');
  assert.deepEqual([link.pathname, link.searchParams.get('new'), link.searchParams.get('account')], ['/plans', 'SHA:DEMO', '示例账户']);
  assert.equal(groups[1].items[0].href, '/plans?new=NYSE:DEMO.B');
  assert.equal(new URL(newPlanHref('SHA:DEMO', 'A&B 账户'), 'http://app.invalid').searchParams.get('account'), 'A&B 账户');
});

test('an alert of several lines: the first line and whether it was read, the rest on request', () => {
  assert.deepEqual(detailParts('11-16 10:42 示例一号约占组合 57.90%。\n行情来源：fake。\n这只是提醒。（通知未读；仍处于触发状态）'),
    { first: '11-16 10:42 示例一号约占组合 57.90%。', note: '通知未读；仍处于触发状态', more: '行情来源：fake。\n这只是提醒。' });
  assert.deepEqual(detailParts('一句话（没有别的）'), { first: '一句话（没有别的）', note: null, more: null });
  assert.deepEqual(detailParts('第一行\n第二行'), { first: '第一行', note: null, more: '第二行' });
});

test('a source all rows share is said once; the quality chip leaves out what the unavailable line counts', () => {
  const ledger = (label) => fact({ label, source: '账本（版本 7）' });
  assert.equal(commonMeta([ledger('a'), ledger('b')], GENERATED, DAY), '账本（版本 7）');
  assert.equal(commonMeta([ledger('a'), fact()], GENERATED, DAY), null);
  assert.equal(commonMeta([], GENERATED, DAY), null);
  const mixed = { ...POST, quality: { level: 'incomplete', estimated: 1, unavailable: 2, text: '2 项不可用；1 项为估算' } };
  assert.equal(headerQuality(mixed, briefDigest(mixed)), '1 项为估算');
  assert.equal(headerQuality({ ...mixed, quality: { ...mixed.quality, text: '3 项不可用' } }, briefDigest(mixed)), '3 项不可用', 'one more than the line counts: said');
  assert.equal(headerQuality(POST, briefDigest(POST)), null);
});

test('a hint about dates goes behind 口径; a snapshot that did not run or failed stays in the open', () => {
  const { shown, method } = noticesOf({ notices: [
    { kind: 'close_snapshot', text: 'a', status: 'failed' }, { kind: 'exchange_local_dates', text: 'b' }, { kind: 'calendar', text: 'c' }, { kind: 'something_new', text: 'd' },
  ] });
  assert.deepEqual([shown.map((notice) => notice.text), method.map((notice) => notice.text)], [['a', 'c', 'd'], ['b']]);
});

// -- an English page ----------------------------------------------------------------------------
// The backend sends its sentences in English then (core/texts_en.py and core/texts_en_backtest/), and they are cut at the same places. The sentences
// are taken from there, so that a new wording which this page cannot cut fails here.

const literal = `(?:'(?:[^'\\\\]|\\\\.)*'|"(?:[^"\\\\]|\\\\.)*")`;
const unquoted = (text) => [...text.matchAll(new RegExp(literal, 'g'))]
  .map(([part]) => part.slice(1, -1).replace(/\\(.)/g, (_, char) => (char === 'n' ? '\n' : char))).join('');
const CORE = new URL('../../core/', import.meta.url);
const TEXTS = ['texts_en.py', ...readdirSync(new URL('texts_en_backtest/', CORE)).filter((name) => name.endsWith('.py')).map((name) => `texts_en_backtest/${name}`)];
const backend = Object.fromEntries([...TEXTS.map((name) => readFileSync(new URL(name, CORE), 'utf8')).join('\n')
  .matchAll(new RegExp(`^ {4}(${literal}):\\s*(${literal}(?:\\s*${literal})*),$`, 'gm'))].map(([, key, text]) => [unquoted(key), unquoted(text)]));

/** What the backend says to an English page for its Chinese template. */
function said(key, values = {}) {
  assert.ok(key in backend, `no English for ${key}`);
  setLanguage('en', { [key]: backend[key] });
  return t(key, values);
}

const EN = new URL('../src/i18n/en/', import.meta.url);
const words = Object.assign({}, ...await Promise.all(readdirSync(EN).filter((name) => name !== 'index.ts')
  .map(async (name) => (await import(new URL(name, EN))).default)));

/** Runs `body` as on an English page: the words of the page itself from src/i18n/en. */
function inEnglish(body) {
  return () => {
    setLanguage('en', words);
    try {
      body((key, values) => {
        const text = said(key, values);
        setLanguage('en', words);
        return text;
      });
    } finally {
      setLanguage('zh');
    }
  };
}

test('in English, a sentence is cut where the value or the bracket ends', inEnglish((from) => {
  const count = (value, text, more = {}) => factDetail(fact({ value, unit: 'count', text, ...more }));
  assert.equal(count(4, from('{count} 笔（买入 {buys}，卖出 {sells}）', { count: 4, buys: 3, sells: 1 })), '3 bought, 1 sold');
  assert.equal(count(1, from('{count} 笔（买入 {buys}，卖出 {sells}）', { count: 1, buys: 1, sells: 0 })), '1 bought, 0 sold');
  assert.equal(count(3, from('{count} 项', { count: 3 })), null);
  assert.equal(count(1, from('{count} 项', { count: 1 })), null);
  assert.equal(count(2, from('{count} 项（{kinds}）', { count: 2, kinds: 'Lesson: 2' })), 'Lesson: 2');
  assert.equal(count(0, from('{count} 项（{reason}：{names}）', { count: 0, reason: 'price stale', names: 'A (SHA:600001)' })), 'Price stale: A (SHA:600001)');
  assert.equal(count(2, from('{count} 条；{read}', { count: 2, read: from('通知都已读') })), 'All notifications read');
  assert.match(count(2, from('{count} 条：上一交易日（{day}）以来触发 {fired} 条，更早触发、仍处于触发状态 {older} 条；{read}',
    { count: 2, day: '11-16', fired: 1, older: 1, read: from('其中 {unread} 条通知未读', { unread: 1 }) })), /^1 fired since .*\(11-16\), .* 1 notification unread$/);
  assert.match(count(2, from('{count} 条：上一交易日（{day}）以来触发 {fired} 条；{read}', { count: 2, day: '11-16', fired: 2, read: 'x' })), /^2 fired since/);
  assert.equal(count(1, from('{count} 条等你核对', { count: 1 })), 'Waiting for your review');
  assert.equal(count(2, from('{count} 个预览尚未确认入账', { count: 2 })), 'Not confirmed yet');
  assert.equal(count(3, from('{count} 条（自 {day} 收盘）', { count: 3, day: '11-16' })), 'Since the close of 11-16');
  for (const key of ['没有到期的复查', '没有待确认的方案', '今日没有触发提醒', '没有持仓越过止损或目标', '今日没有已确认的成交']) assert.equal(count(0, from(key)), from(key));
  const checked = from('成交 {count} 笔：偏离计划 {deviated} 笔，按计划 {followed} 笔', { count: 4, deviated: 4, followed: 0 });
  assert.equal(count(4, checked), checked, 'the number of trades, not the value of this row');
  assert.equal(count(1, '12 trades (12 bought, 0 sold)'), '12 trades (12 bought, 0 sold)', 'another number');
  // A brief stored before there was English: its Chinese sentences are cut as in Chinese.
  assert.equal(count(4, '4 笔（买入 3，卖出 1）'), '买入 3，卖出 1');
  assert.equal(factDetail(fact({ value: null, text: '不可用：缺少汇率' })), '缺少汇率');
}));

test('in English, an amount, a change and a reason are cut the same way', inEnglish((from) => {
  const money = (value, text) => factDetail(fact({ value, unit: 'CNY', signed: true, text }));
  const amount = '+¥480.00';
  assert.equal(money('480.00', from('{amount}（{detail}）', { amount, detail: 'A-shares 11-17 close' })), 'A-shares 11-17 close');
  assert.equal(money('480.00', from('{amount}（{detail}）', { amount, detail: 'X (now) close' })), 'X (now) close');
  assert.equal(money('480.00', amount), null);
  const total = from('{amount}（{percent}%）', { amount, percent: '+0.20' });
  assert.equal(money('480.00', total), '+0.20%');
  assert.equal(money('480.00', total + from('，含盘中价，收盘后会变')), '(+0.20%), with intraday prices; it changes until the close');
  assert.equal(money('480.00', '+¥480.005 (x)'), '+¥480.005 (x)', 'a digit goes on');
  assert.equal(money('480.00', amount + from('，含盘中价，收盘后会变')), 'With intraday prices; it changes until the close');
  const index = from('{close} 点 {change}（{phrase}）', { close: '6,050.12', change: '+0.50%', phrase: 'New York 11-16 close' });
  assert.equal(factDetail(fact({ value: '0.50', signed: true, text: index })), '6,050.12 points (New York 11-16 close)');
  assert.equal(factDetail(fact({ value: null, text: from('不可用：{reason}', { reason: 'simulated quotes' }) })), 'Simulated quotes');
  const names = ['A Co', 'B, Inc.'];
  const listed = fact({ value: 2, unit: 'count', text: names.join(from('、')), items: names.map((name) => ({ text: from('{name}（{account}）', { name, account: 'SHA:1' }) })) });
  assert.equal(factDetail(listed), null, 'the rows say it');
}));

test('in English, a level, an account in brackets and the note of an alert are found', inEnglish((from) => {
  const name = from('{name}（{account}）', { name: 'Sample ETF', account: 'Main' });
  const level = (key, value) => fact({ metric: 'distance_pct', value, label: from(key, { name, price: '54.00' }), text: 'x' });
  assert.equal(factValue(level('{name} 止损 {price}', '10.00')).text, '-10.00%');
  assert.equal(factValue(level('{name} 目标 {price}', '10.00')).text, '+10.00%');
  assert.equal(factValue(level('{name} 止损 {price}', '-1.00')).text, 'Stop reached');
  assert.equal(factValue(level('{name} 目标 {price}', '0')).text, 'Target reached');
  const { stats } = briefDigest(brief({ sections: [{ id: 'levels', title: 'x', facts: [level('{name} 目标 {price}', '1'), level('{name} 止损 {price}', '10.00')] }] }));
  assert.deepEqual([stats[0].label, stats[0].note], ['Closest to a stop', 'Sample ETF (Main)']);

  const [row] = pnlRows([fact({ metric: 'day_pnl_cny', unit: 'CNY', label: name, ref: { ticker: 'SHA:1', account: 'Main' } })], DAY, new Set());
  assert.deepEqual([row.name, row.account], ['Sample ETF', 'Main']);
  const text = from('{name}（{account}）', { name, account: 'SHA:1' });
  const [group] = withoutLevels(fact({ items: [{ text, ref: { ticker: 'SHA:1', account: 'Main' } }] }));
  assert.deepEqual([group.account, group.items[0].name], ['Main', 'Sample ETF']);

  const alert = from('{text}（{state}）', { text: '11-17 10:05 fell below 9.8\nQuote source: x', state: from('通知未读') });
  assert.deepEqual(detailParts(alert), { first: '11-17 10:05 fell below 9.8', note: 'Notification unread', more: 'Quote source: x' });
}));

test('in English, the page says its own words; the quality comes from the numbers, for an earlier brief too', inEnglish(() => {
  const old = brief({ quality: { level: 'incomplete', estimated: 1, unavailable: 2, provisional: 3, text: '2 项不可用；1 项为估算；3 项为盘中价（非收盘价）' } });
  const missing = { id: 'x', title: 'X', facts: [fact({ value: null }), fact({ value: null })] };
  assert.equal(headerQuality(old, briefDigest(old)), '2 unavailable; 1 estimated; 3 at an intraday price (not a close)');
  assert.equal(headerQuality(old, briefDigest({ ...old, sections: [missing] })), '1 estimated; 3 at an intraday price (not a close)');
  assert.equal(headerQuality(brief(), briefDigest(brief())), null);
  assert.equal(columnState(item('ok', { brief: brief() }), false).status, 'Made at 08:45');
  assert.equal(columnState(item('disabled', { state_text: '已关闭' }), false).status, 'Switched off');
  assert.equal(factMeta(fact({ unit: 'CNY', source: null, fx: { currency: 'USD', rate: '7.1', source: null, as_of: null } }), GENERATED, DAY), 'Rate USD 7.1');
  assert.equal(calendarMark(day(item('ok'), item('ok'), { calendar: { [DAY]: 'weekday_only' } }), DAY), 'Trading calendar not verified (weekdays only)');
}));
