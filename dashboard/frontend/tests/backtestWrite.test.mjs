// 写策略 without a browser: a rule goes from the form to its specification and back without a change, every problem finds its field, the text of
// a strategy is changed only where it has to be, what was typed survives a reload, and what the page explains is what Python knows.
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { register } from 'node:module';
import { examples } from '../src/pages/dev/backtest3Examples.ts';
import {
  alike, conditionIds, conditionOn, emptyRule, formFromText, formOf, formText, indicatorTable, nextCondition, placeKey, placeOf, problemsByPlace, specOf, withArg, withLeft, withRight,
} from '../src/features/backtest/rules3.ts';
import { asSaved, difference, formIn, nameIn, nameless, pasted, rangeOf, renamed, shortHash, withDefault } from '../src/components/backtest/write/codeText.ts';
import { inShort, whatChanged } from '../src/components/backtest/write/whatChanged.ts';
import { offersAt, ownNames, paramNames } from '../src/components/backtest/write/completions.ts';
import { INDICATOR_SAYS, entryAt, reference, ruleReference, searched } from '../src/components/backtest/write/reference.ts';

register('./tsxHooks.mjs', import.meta.url);
const drafts = await import('../src/components/backtest/write/drafts.ts');
const { savedTime } = await import('../src/components/backtest/write/words.ts');

test('the time something was saved is that of Beijing, as in the records, wherever the browser is', () => {
  const zone = process.env.TZ;
  try {
    for (const TZ of ['Europe/Berlin', 'America/New_York', 'Asia/Shanghai']) {
      process.env.TZ = TZ;
      assert.equal(savedTime('2026-12-27T01:48:00Z', new Date('2026-12-27T02:00:00Z')), '09:48', TZ);
      assert.equal(savedTime('2026-12-26T15:30:00Z', new Date('2026-12-26T16:30:00Z')), '昨天 23:30', `${TZ}: past midnight in Beijing`);
      assert.equal(savedTime('2025-12-31T16:30:00Z', new Date('2026-12-27T02:00:00Z')), '01-01 00:30', TZ);
    }
  } finally { if (zone === undefined) delete process.env.TZ; else process.env.TZ = zone; }
});

const python = (name) => readFileSync(new URL(`../../backtesting/${name}`, import.meta.url), 'utf8');
const names = (text, name) => [...new RegExp(`^${name}\\b[^=\\n]*= ?[({\\[]([\\s\\S]*?)[)}\\]]\\n`, 'm').exec(text)[1].matchAll(/"([\p{L}\w]+)"/gu)].map((match) => match[1]);
const table = indicatorTable([]);
const listed = Object.values(table);
const compare = (left, op, right) => ({ rule: 'compare', left, op, right });

// ---- rules ------------------------------------------------------------------------------------------------------------------

const FULL = {
  version: 2, name: '试试', position_pct: 80, stop_pct: 8, trailing_pct: 12.5, max_hold_days: 20, cooldown_days: 3,
  entry: { all: [
    compare({ indicator: 'close' }, 'cross_above', { indicator: 'sma', period: 20 }),
    { any: [compare({ indicator: 'volume' }, '>', { indicator: 'volume_sma', period: 20, times: 1.5 }), compare({ indicator: 'rsi', period: 14, offset: 1 }, '<', 30)] },
  ] },
  exits: [compare({ indicator: 'macd_dif', args: { fast: 12, slow: 26, signal: 9 } }, '<', { indicator: 'macd_dea', args: { fast: 12, slow: 26, signal: 9 } })],
};

test('a rule read into the form and written again is the same rule', () => {
  assert.deepEqual(specOf(formOf(FULL, table), table).spec, FULL);
  const { rule } = examples['GET /strategies/files/{id}'];
  const again = specOf(formOf(rule, table), table).spec;
  assert.deepEqual(specOf(formOf(again, table), table).spec, again);
  const single = { version: 2, name: '', entry: compare({ indicator: 'close' }, '>', { indicator: 'sma', period: 20 }), exits: [], position_pct: 100 };
  assert.deepEqual(specOf(formOf(single, table), table).spec, single, 'one condition needs no group');
  const dated = { version: 2, name: '', entry: { rule: 'always' }, entry_date: '2024-03-01', exits: [], position_pct: 100 };
  assert.equal(formOf(dated, table).start, 'date');
  assert.deepEqual(specOf(formOf(dated, table), table).spec, dated);
  const turned = { version: 2, name: '', entry: compare(30, '>', { indicator: 'rsi', period: 14 }), exits: [], position_pct: 100 };
  assert.deepEqual(specOf(formOf(turned, table), table).spec.entry, compare({ indicator: 'rsi', period: 14 }, '<', 30), 'the number goes to the right');
});

test('a number that is missing stops the rule, and says where', () => {
  const form = formOf(FULL, table);
  form.entry.items[0].right.args.period = '';
  form.numbers.max_hold_days = '2.5';
  const { spec, wrong } = specOf(form, table);
  assert.equal(spec, null);
  assert.deepEqual([...wrong], [[`${form.entry.items[0].id}.right.period`, '还缺一个数字'], ['rule.max_hold_days', '要填整数']]);
  assert.deepEqual([...specOf({ ...form, start: 'when', entry: { ...form.entry, items: [] } }, table).wrong.keys()][0], 'rule.entry');
});

test('a problem of the service finds its field in the form', () => {
  const form = formOf(FULL, table);
  const { places } = specOf(form, table);
  const [first, group] = form.entry.items;
  const at = (path) => { const place = placeOf(places, path); return place && placeKey(place); };
  assert.equal(at('/entry/all/0/right/period'), `${first.id}.right.period`);
  assert.equal(at('/entry/all/1/any/1/left/offset'), `${group.items[1].id}.left.offset`);
  assert.equal(at('/exits/0/left/args/fast'), `${form.exits[0].id}.left.fast`);
  assert.equal(at('/exits/0/op'), form.exits[0].id, 'the nearest part above it');
  assert.equal(at('/stop_pct'), 'rule.stop_pct');
  assert.equal(at(null), null);
  const problem = { path: '/stop_pct', message: 'x' };
  assert.deepEqual([...problemsByPlace([problem, { path: null, message: 'y' }], places).keys()], ['rule.stop_pct', '']);
  assert.deepEqual(conditionIds(form).map(({ buy }) => buy), [true, true, true, false]);
});

test('what is put in means something before it is changed', () => {
  const rule = emptyRule(table, '我的策略');
  const { spec } = specOf(rule, table);
  assert.deepEqual(spec.entry, compare({ indicator: 'close' }, 'cross_above', { indicator: 'sma', period: 20 }));
  assert.deepEqual(spec.exits, [compare({ indicator: 'close' }, 'cross_below', { indicator: 'sma', period: 20 })]);
  assert.equal(nextCondition(table, rule.entry.items).left.indicator, 'volume', 'not the same condition again');
  for (const { id } of listed) {
    for (const selling of [false, true]) {
      const item = conditionOn(table, id, selling);
      assert.ok(specOf({ ...rule, entry: { ...rule.entry, items: [item] } }, table).spec, `${id} can be tried as it is`);
    }
  }
  const buy = withLeft(table, rule.entry.items[0], 'rsi');
  assert.deepEqual([buy.op, buy.right.number], ['<', '30']);
  const sell = withLeft(table, rule.exits[0], 'rsi', true);
  assert.deepEqual([sell.op, sell.right.number], ['>', '70'], 'a sale at the other end of the scale');
});

test('the lines of one MACD keep the same numbers, and a number that stands twice is changed twice when one asks for it', () => {
  const macd = conditionOn(table, 'macd_dif');
  assert.equal(withArg(macd, 'left', 'fast', '8').right.args.fast, '8');
  assert.equal(withRight(table, withArg(macd, 'left', 'fast', '8'), 'macd_hist').right.args.fast, '8');
  const rule = emptyRule(table, '');
  const [item] = rule.entry.items;
  const next = { ...rule, entry: { ...rule.entry, items: [withArg(item, 'right', 'period', '60')] } };
  const { rule: both, count } = alike(next, { id: item.id, side: 'right', key: 'period', from: '20', to: '60' });
  assert.equal(count, 1);
  assert.equal(both.exits[0].right.args.period, '60');
  assert.equal(alike(next, { id: item.id, side: 'right', key: 'period', from: '10', to: '60' }).count, 0, 'another average stays what it is');
});

test('a form is kept as text and read again', () => {
  const form = formOf(FULL, table);
  const again = formFromText(JSON.stringify(form));
  assert.equal(formText(again), formText(form));
  assert.notEqual(again.exits[0].id, form.exits[0].id);
  assert.equal(formFromText('{"a":1}'), null);
  assert.equal(formFromText('not json'), null);
});

// ---- code -------------------------------------------------------------------------------------------------------------------

const CODE = 'from backtesting.write import *\n\n\ndef position(bars, days=Param(20, 2, 250, "天数")):\n    return bars.close > sma(bars.close, days)\n';

test('a name and a number are changed in place, nothing else', () => {
  assert.equal(nameIn(CODE), null);
  const named = renamed(CODE, '单均线');
  assert.equal(nameIn(named), '单均线');
  assert.equal(renamed(named, '另一个'), named.replace('单均线', '另一个'));
  assert.equal(nameless(named), nameless(renamed(named, '另一个')), 'another name is not another strategy');
  assert.equal(shortHash(CODE), shortHash(CODE));
  assert.notEqual(shortHash(CODE), shortHash(named));
  assert.equal(withDefault(CODE, 'days', '60'), CODE.replace('Param(20', 'Param(60'));
  assert.equal(withDefault('days = 参数(默认=20)', 'days', '60'), 'days = 参数(默认=60)');
  assert.equal(withDefault(CODE, 'slow', '60'), null);
  assert.equal(formIn(CODE), 'function');
  assert.equal(formIn('class Mine(Strategy):\n    pass'), 'class');
});

test('a text is replaced only where it differs, so the cursor stays', () => {
  assert.equal(difference('abc', 'abc'), null);
  for (const [before, after] of [['abcdef', 'abXdef'], ['aa', 'aaa'], ['', 'x'], ['x', ''], ['abab', 'ab']]) {
    const { from, to, insert } = difference(before, after);
    assert.equal(before.slice(0, from) + insert + before.slice(to), after);
  }
  assert.equal(asSaved('x'), 'x\n');
  assert.equal(asSaved('x\n'), 'x\n');
});

test('a line and a column become a place in the text, also when the text is shorter by now', () => {
  const text = 'ab\n    cd = 1\n';
  assert.deepEqual(rangeOf(text, 2, 5, 7), { from: 7, to: 9 });
  assert.deepEqual(rangeOf(text, 2, null, null), { from: 7, to: 13 }, 'the words of the line');
  assert.equal(rangeOf(text, null, 3, 4), null);
  const { from, to } = rangeOf('ab', 9, 99, 120);
  assert.ok(from <= to && to <= 2);
});

// ---- what was typed ---------------------------------------------------------------------------------------------------------

function browserStore() {
  const kept = new Map();
  return { getItem: (key) => kept.get(key) ?? null, setItem: (key, value) => kept.set(key, value), removeItem: (key) => kept.delete(key), key: (at) => [...kept.keys()][at] ?? null, get length() { return kept.size; } };
}

test('what is typed survives a reload; each tab keeps its own; what is saved is forgotten', () => {
  const store = browserStore();
  const file = { ...examples['GET /strategies/files/{id}'], kind: 'code', code: CODE, rule: undefined, id: 'custom:s_1', name: '单均线' };
  const work = drafts.workFromFile(file, table);
  assert.equal(drafts.isDirty(work), false);
  drafts.keepWork(work, store, 'one');
  assert.equal(store.length, 0, 'a file as it is needs no copy');
  const mine = { ...work, code: `${CODE}# mine\n`, touched: true, changed_at: 1 };
  drafts.keepWork(mine, store, 'one');
  drafts.keepWork({ ...mine, code: `${CODE}# other\n`, changed_at: 2 }, store, 'two');
  assert.deepEqual(drafts.keptWorks(store, 'one').map(({ code }) => code.trim().split('\n').pop()), ['# mine', '# other'], 'this tab first');
  assert.deepEqual(drafts.keptWorks(store, 'three').map(({ code }) => code.trim().split('\n').pop()), ['# other', '# mine'], 'then the newest');
  drafts.forgetWork('custom:s_1', drafts.textOf(mine), store, 'one');
  assert.deepEqual(drafts.keptWorks(store, 'one').map(({ tab }) => tab), ['two'], 'the other tab has not saved its own');
  drafts.keepWork(work, store, 'two');
  assert.equal(store.length, 0);
  store.setItem('pdt.backtest.write.custom:s_9|one', '{broken');
  assert.deepEqual(drafts.keptWorks(store, 'one'), []);
});

test('a template is a strategy at once and leaves nothing behind until it is changed', () => {
  const store = browserStore();
  const [template] = examples['GET /strategies/library'].templates;
  const work = drafts.workFromTemplate(template, 'rule', drafts.freeName(template.name, [template.name, `${template.name} 2`]), table);
  assert.equal(drafts.nameOf(work), `${template.name} 3`);
  assert.ok(drafts.isNew(work) && !drafts.isDirty(work));
  drafts.keepWork(work, store, 'one');
  assert.equal(store.length, 0);
  const code = drafts.workFromTemplate({ ...template, code: CODE }, 'code', '我的', table);
  assert.equal(nameIn(code.code), '我的');
  assert.equal(drafts.workFromTemplate({ ...template, rule: null, code: CODE }, 'rule', '我的', table).kind, 'code', 'one that cannot be a rule');
});

// ---- what the page explains -------------------------------------------------------------------------------------------------

test('the help knows every name a strategy can use, and no other', () => {
  const [authoring, columns, write, feed] = ['strategies/authoring.py', 'strategies/columns.py', 'write.py', 'data/feed.py'].map(python);
  const calendar = names(feed, 'CALENDAR_COLUMNS');
  const [inFunction, inClass] = ['function', 'class'].map((form) => reference(listed, form));
  const of = (entries, owner) => new Set(entries.filter((entry) => entry.owner === owner && entry.word).map(({ word }) => word));
  const same = (entries, owner, wanted) => assert.deepEqual([...of(entries, owner)].sort(), [...wanted].sort(), owner);
  const data = names(authoring, 'DATA_COLUMNS').filter((name) => !['price', 'shares', 'none'].includes(name));
  assert.deepEqual(data, ['close', 'open', 'high', 'low', 'volume', 'amount']);
  same(inFunction, 'bars', [...data, ...names(columns, 'BAR_NAMES'), ...calendar]);
  same(inClass, 'self.data', [...data, ...names(authoring, '_MORE_COLUMNS'), ...calendar, 'history', 'date']);
  same(inClass, 'self', names(authoring, 'STRATEGY_NAMES'));
  same(inClass, 'self.position', names(authoring, 'HOLDING_NAMES'));
  same(inClass, 'buy(', names(authoring, '_BUY_KEYS'));
  same(inClass, 'sell(', names(authoring, '_SELL_KEYS'));
  const imported = names(write, '__all__').filter((name) => name !== '参数' && name !== 'Strategy');
  same(inFunction, '', imported);
  same(inClass, '', ['Param', 'cross_above', 'cross_below']);
  const indicators = listed.filter(({ args }) => args.length).map(({ id }) => id);
  same(inClass, 'self.I', [...indicators, 'macd', 'boll', 'kdj']);
  for (const entry of [...inFunction, ...inClass]) assert.ok(entry.label && entry.says && entry.shown, entry.id);
  assert.equal(new Set([...inFunction, ...inClass].map(({ id }) => id)).size, inFunction.length + inClass.length, 'each has its own id');
  assert.deepEqual(Object.keys(INDICATOR_SAYS).sort(), listed.map(({ id }) => id).sort());
  assert.equal(ruleReference(listed).length, listed.length);
});

test('the help is found by a word of either language and by what the cursor stands on', () => {
  const entries = reference(listed, 'class');
  const stops = searched(entries, '止损');
  assert.equal(stops[0].group, 'recipes', 'how it is done comes first');
  for (const name of ['stop_pct', 'set_stop']) assert.ok(stops.slice(0, 4).some(({ word }) => word === name), name);
  assert.ok(searched(entries, 'sma').some(({ word }) => word === 'sma'));
  assert.deepEqual(searched(entries, 'xyzzy'), []);
  assert.equal(entryAt(entries, '        self.set_st', 'op(3)').word, 'set_stop');
  assert.equal(entryAt(entries, '        self.data.clo', 'se').owner, 'self.data');
  assert.equal(entryAt(entries, 'x = something', ''), null);
});

const labels = (found) => found?.offers.map(({ label }) => label) ?? [];

test('the help says how long an order with a limit waits, as the program does it', () => {
  assert.match(JSON.stringify(reference(listed, 'class')), /不高于这个价格才买，只在第二天有效。/);
  assert.match(JSON.stringify(reference(listed, 'class')), /不低于这个价格才卖，最多等 20 个有交易的日子。/);
});

test('the editor offers what fits before the cursor', () => {
  const code = 'class A(Strategy):\n    days = Param(20)\n    def init(self):\n        self.ma, self.top = self.I.sma(1), 2\n        if self.x == 3: pass\n';
  const [cls, fun] = ['class', 'function'].map((form) => reference(listed, form));
  assert.deepEqual(ownNames(code), ['ma', 'top']);
  assert.deepEqual(paramNames(code), ['days']);
  const self = labels(offersAt('        self.', code, cls));
  for (const name of ['days', 'ma', 'top', 'buy', 'position', 'data', 'I']) assert.ok(self.includes(name), name);
  assert.ok(labels(offersAt('        self.data.cl', code, cls)).includes('close'));
  assert.deepEqual(labels(offersAt('        self.data.', code, cls)).slice(0, 4), ['close', 'open', 'high', 'low'], 'in the order one thinks of them');
  assert.deepEqual(labels(offersAt('        self.p.', code, cls)), ['days']);
  assert.ok(labels(offersAt('        self.buy(', code, cls)).includes('stop_pct='));
  assert.ok(labels(offersAt('        self.buy(stop_pct=8, ', code, cls)).includes('target_pct='));
  assert.ok(!labels(offersAt('        self.log(', code, cls)).includes('stop_pct='));
  assert.ok(labels(offersAt('    return bars.', CODE, fun)).includes('real_close'));
  assert.ok(labels(offersAt('    x = sma(bars.close, 20).', CODE, fun)).includes('shift'));
  assert.equal(offersAt('    x = 3.', CODE, fun), null, 'a number');
  assert.equal(offersAt('    x = ', CODE, fun), null, 'nothing is offered before a letter');
  assert.ok(labels(offersAt('    x = ', CODE, fun, true)).includes('sma'), 'unless it is asked for');
  const { offers } = offersAt('    x = sm', CODE, fun);
  assert.equal(offers.find(({ label }) => label === 'sma').insert, 'sma(${1:bars.close}, ${2:20})${3:}', 'its values ready to be typed over');
  assert.equal(labels(offersAt('self.I.hi', code, cls)).filter((label) => label.startsWith('highest'))[0], 'highest');
});

test('the colours of the code can be read as text: 4.5:1 in both themes', () => {
  const css = readFileSync(new URL('../src/styles/tokens.css', import.meta.url), 'utf8');
  const setup = readFileSync(new URL('../src/components/backtest/write/editorSetup.ts', import.meta.url), 'utf8');
  const [, words, texts] = /INK = \{ words: \['chart-2', (\d+)\], texts: \['chart-3', (\d+)\] \}/.exec(setup);
  const block = (theme) => css.slice(css.indexOf(`[data-theme='${theme}']`)).split('}')[0];
  const channel = (value) => (value / 255 <= 0.03928 ? value / 255 / 12.92 : ((value / 255 + 0.055) / 1.055) ** 2.4);
  const light = (rgb) => rgb.map(channel).reduce((sum, value, at) => sum + value * [0.2126, 0.7152, 0.0722][at], 0);
  for (const theme of ['light', 'dark']) {
    const token = (name) => new RegExp(`--${name}:\\s*(\\d+) (\\d+) (\\d+)`).exec(block(theme)).slice(1).map(Number);
    for (const [name, share] of [['chart-2', words], ['chart-3', texts]]) {
      const ink = token(name).map((value, at) => (value * share + token('text')[at] * (100 - share)) / 100);
      const [a, b] = [light(ink), light(token('surface'))].sort((x, y) => y - x);
      assert.ok((a + 0.05) / (b + 0.05) >= 4.5, `${name} in ${theme}: ${((a + 0.05) / (b + 0.05)).toFixed(2)}`);
    }
  }
});

// ---- why the figures are others --------------------------------------------------------------------------------------------------

const DAYS = ['2026-12-21', '2026-12-22', '2026-12-23', '2026-12-24', '2026-12-25'];
const setting = (key, label, text, group = 'strategy') => ({ key, label, value: text, text, default: false, group });
const RULE = { version: 2, name: '均线趋势', entry: { rule: 'compare', left: { indicator: 'close' }, op: '>', right: { indicator: 'sma', period: 20 } }, exits: [], position_pct: 100 };
const made = (more = {}) => ({
  facts: { ticker: 'SHA:600519' }, series: { dates: DAYS.slice(0, 4), window: 1 }, source: { kind: 'rule', rule: RULE }, manifest: { engine_version: '3.0.0', data_sha256: 'a' },
  settings: [setting('/entry/right/period', '买入条件 1 · 均线天数', '20 日'), setting('dates', '区间', '3y', 'period'), setting('capital', '本金', '¥100,000', 'account'), setting('slippage_pct', '滑点', '每边 0.05%', 'cost')], ...more,
});
const withRule = (rule, settings) => made({ source: { kind: 'rule', rule: { ...RULE, ...rule } }, settings: [...settings, ...made().settings.filter(({ key }) => !settings.some((item) => item.key === key))] });

test('what is different about two runs is told in the words of their settings', () => {
  assert.deepEqual(whatChanged(made(), made()), [], 'nothing');
  assert.equal(whatChanged(made(), made({ facts: { ticker: 'US:AAPL' } })), null, 'another stock is another question');
  const right = { ...RULE.entry.right, period: 30 };
  const thirty = withRule({ entry: { ...RULE.entry, right } }, [setting('/entry/right/period', '买入条件 1 · 均线天数', '30 日')]);
  assert.deepEqual(whatChanged(thirty, made()), ['买入条件 1 · 均线天数 20 日 → 30 日']);
  const stop = withRule({ stop_pct: 8 }, [setting('/stop_pct', '亏损多少止损（0 表示不用）', '8%')]);
  assert.deepEqual(whatChanged(stop, made()), ['亏损多少止损 不用 → 8%']);
  assert.deepEqual(whatChanged(made(), stop), ['亏损多少止损 8% → 不用']);
  assert.deepEqual(whatChanged(withRule({ exits: [RULE.entry] }, [setting('/exits/0/right/period', '卖出条件 1 · 均线天数', '20 日')]), made()), ['卖出条件改过']);
  assert.deepEqual(whatChanged(withRule({ entry: { ...RULE.entry, op: '<' } }, []), made()), ['规则改过'], 'no setting says it');
  assert.deepEqual(whatChanged(withRule({ name: '另一个名字' }, []), made()), [], 'a name is not another strategy');
  assert.deepEqual(whatChanged(made({ settings: made().settings.map((item) => (item.key === 'capital' ? { ...item, text: '¥500,000' } : item)) }), made()), ['本金 ¥100,000 → ¥500,000']);
});

test('code, more prices, other prices and another version of the program are told too', () => {
  const code = (text) => made({ source: { kind: 'code', code: text }, settings: made().settings.slice(1) });
  assert.deepEqual(whatChanged(code('x = 1\n'), code('x = 2\n')), ['代码改过']);
  assert.deepEqual(whatChanged(code('名称 = "a"\nx = 1\n'), code('名称 = "b"\nx = 1\n')), []);
  assert.deepEqual(whatChanged(made({ series: { dates: DAYS, window: 1 } }), made()), ['多了 1 个交易日的行情，到 2026-12-25']);
  assert.deepEqual(whatChanged(made({ series: { dates: DAYS.slice(1), window: 1 } }), made()), ['区间往后挪了 1 个交易日，到 2026-12-25']);
  const five = made({ series: { dates: DAYS, window: 0 }, settings: made().settings.map((item) => (item.key === 'dates' ? { ...item, value: '5y' } : item)) });
  assert.deepEqual(whatChanged(five, made()), ['区间换成 2026-12-21 至 2026-12-25']);
  assert.deepEqual(whatChanged(made({ manifest: { engine_version: '3.0.1', data_sha256: 'b' } }), made()), ['程序从 3.0.0 换成 3.0.1']);
  assert.deepEqual(whatChanged(made({ manifest: { engine_version: '3.0.0', data_sha256: 'b' } }), made()), ['存着的行情换过，有几天的价格不一样']);
  assert.equal(inShort(['a', 'b', 'c', 'd', 'e']), 'a；b；c；还有 2 处');
  assert.equal(inShort(['a', 'b']), 'a；b');
});

// ---- what is pasted ------------------------------------------------------------------------------------------------------------

test('a paste brings the code and leaves what only marks it as code', () => {
  assert.equal(pasted(CODE), CODE);
  assert.equal(pasted(`\`\`\`python\n${CODE}\`\`\``), CODE);
  assert.equal(pasted(`\n\`\`\`\n${CODE}\n\`\`\`\n`).trimEnd(), CODE.trimEnd());
  const two = '```\na\n```\nwords\n```\nb\n```';
  assert.equal(pasted(two), two, 'two blocks with words between them are left to the check');
  assert.equal(pasted('>>> x = 1\n>>> for i in x:\n...     pass\n'), 'x = 1\nfor i in x:\n    pass\n');
  assert.equal(pasted('>>> x = 1\n1\n'), '>>> x = 1\n1\n', 'an answer between them would be lost');
  assert.equal(pasted('if x:\n\tpass\r\n\u00a0\u00a0y\u200b\n\u3000\u3000z'), 'if x:\n    pass\n  y\n    z');
});
