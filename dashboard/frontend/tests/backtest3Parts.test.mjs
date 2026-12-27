// The shared parts of the backtest pages drawn to text: a missing figure is a dash with its reason, never a zero; every check says its
// state in words and not by colour alone; an error names its line and its day; and the shell adds no second row of tabs.
import test from 'node:test';
import assert from 'node:assert/strict';
import { register } from 'node:module';
import { createElement as h } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { MemoryRouter } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { comparedLabels, comparedSeries, comparedValues, comparedWith, notesOf, received } from '../src/features/backtest/result3.ts';
import { paneSizes, plotHeight } from '../src/components/backtest/shared/chartTheme.ts';
import { makeRun, snapshotOf, stillChecking, withoutTrades } from '../src/pages/dev/backtest3Run.ts';
import { examples } from '../src/pages/dev/backtest3Examples.ts';

register('./renderHooks.mjs', import.meta.url);
const shared = (name) => import(`../src/components/backtest/shared/${name}.tsx`);
const { CoreTable } = await shared('CoreTable');
const { SpaceFixed, spaceOf, tallOf } = await shared('space');
const { ResultTop } = await shared('ResultTop');
const { YearTable } = await import('../src/components/backtest/result/YearTable.tsx');
const { ImportedChoice } = await import('../src/components/backtest/data/ImportedChoice.tsx');
const { DayChips } = await import('../src/components/backtest/data/QualityList.tsx');
const { Refused, SpanTable, YearBars, YieldLine } = await import('../src/components/backtest/data/HoldingFigures.tsx');
const { Assumptions } = await import('../src/components/backtest/result/Assumptions.tsx');
const { TrustPanel } = await shared('TrustPanel');
const { NoBars, NoTradesNote } = await shared('PageStates');
const { ProblemNote, codeAround, placeText } = await shared('ProblemNote');
const { RunFailed, stageText } = await shared('RunState');

const run = makeRun({ years: 3, seed: 53 });
const draw = (element, space = 'wide') => renderToStaticMarkup(h(QueryClientProvider, { client: new QueryClient() }, h(MemoryRouter, null, h(SpaceFixed, { value: space }, element))));
const words = (html) => html.replace(/<(style|svg)[\s\S]*?<\/\1>/g, '').replace(/<[^>]+>/g, ' ').replace(/&quot;/g, '"').replace(/&#x27;/g, "'").replace(/\s+/g, ' ').trim();

test('the room decides the layout, not the window', () => {
  assert.deepEqual([1168, 1120, 1119, 800, 799, 600, 599, 358].map(spaceOf), ['wide', 'wide', 'mid', 'mid', 'slim', 'slim', 'phone', 'phone']);
});

test('a high window gives its room to the price and the net value, a phone and a window of 900 px have none to give', () => {
  assert.deepEqual([700, 900, 919, 1000, 1080, 2000].map(tallOf), [0, 0, 0, 100, 180, 260]);
  const [low, high] = [paneSizes('result', false, false), paneSizes('result', false, false, 180)];
  assert.equal(plotHeight(high) - plotHeight(low), 180);
  assert.deepEqual(high.map(({ id, height }, at) => [id, height - low[at].height]), [['price', 126], ['net', 54], ['drawdown', 0], ['position', 0]]);
  assert.equal(plotHeight(paneSizes('data', false, false, 180)) - plotHeight(paneSizes('data', false, false)), 180);
});

test('the figures stand in rows of the same columns, the strategy first', () => {
  const text = words(draw(h(CoreTable, { core: run.core, currency: 'CNY' })));
  assert.match(text, /收益 年化 最大回撤 波动 夏普 仓位 笔数 · 胜率 成本 这个策略 \+20\.38%/);
  assert.match(text, /一直持有 \+14\.60%/);
  const slim = words(draw(h(CoreTable, { core: run.core, currency: 'CNY' }), 'slim'));
  assert.ok(!slim.includes('波动') && !slim.includes('成本') && slim.includes('最大回撤'), slim);
  // One total: the same figure as in the tab 成本, its parts on the value itself.
  assert.match(draw(h(CoreTable, { core: run.core, currency: 'CNY', spent: run.costs.text })), new RegExp(`title="${run.costs.text}"[^>]*>¥${Math.round(run.costs.total).toLocaleString('en-US')}<`));
  const phone = words(draw(h(CoreTable, { core: run.core, currency: 'CNY' }), 'phone'));
  assert.match(phone, /收益 \+20\.38% 一直持有 \+14\.60%/);
  assert.match(phone, /全部数字/);
});

test('a page about several stocks hides a figure and says what the rows mean there', () => {
  const more = { core: run.core, currency: 'CNY', hide: ['closed_trades'], says: { hold: '每只股票各买一份，之后不动。', total_return: '最后一天按收盘价算。' } };
  const wide = words(draw(h(CoreTable, more)));
  assert.match(wide, /夏普 仓位 成本 这个策略/);
  assert.doesNotMatch(wide, /胜率/);
  const phone = words(draw(h(CoreTable, more), 'phone'));
  assert.doesNotMatch(phone, /笔数|胜率/);
  assert.match(phone, /夏普 .* 成本 ¥[\d,]+ 一直持有 ¥[\d,]+/, 'another figure in its place');
});

test('a figure that does not exist is a dash with its reason', () => {
  const none = words(draw(h(CoreTable, { core: withoutTrades(run).core, currency: 'CNY' })));
  assert.doesNotMatch(none.split('一直持有')[0], /0\.00%/, 'no trades is not a return of 0');
  assert.match(none, /这个策略 — 一次都没有买入/);
  assert.match(none, /— 收益、年化、最大回撤、波动、夏普：一次都没有买入/);
  const short = words(draw(h(CoreTable, { core: examples['GET /runs/{id}?view=page'].result.core, currency: 'CNY' })));
  assert.match(short, /年化、波动、夏普：只有 4 个交易日，算不出来/);
});

test('each check says its state in words, and what is running or not checked is not passed over', () => {
  const html = draw(h(TrustPanel, { trust: stillChecking(run, 3, 12).trust }));
  const text = words(html);
  assert.match(text, /^还在检查 数字已经算好/, 'the state first, then what it means');
  assert.match(text, /未来数据 ，正在检查/);
  assert.match(text, /样本外 ，没有检查/);
  assert.match(text, /数据 ，没有发现问题/);
  assert.doesNotMatch(html, /text-(up|down)|bg-(up|down)/, 'red and green are for money');
  const bad = { ...run.trust, verdict: 'bad', title: '不能用', checks: run.trust.checks.map((check) => (check.id === 'lookahead' ? { ...check, status: 'bad' } : check)) };
  assert.match(words(draw(h(TrustPanel, { trust: bad }))), /未来数据 不能用/, 'said on the chip itself');
});

test('an error names the line and the day, marks the place and shows the log', () => {
  const failed = examples['GET /runs/{id}  (failed)'];
  const code = Array.from({ length: 20 }, (_, at) => `line_${at + 1} = value[${at}]`).join('\n');
  const problem = { ...failed.problem, line: 12, column: 11, end_column: 20, bar_date: '2024-02-05' };
  const html = draw(h(ProblemNote, { problem, code, logs: [{ date: '2024-02-02', level: 'info', text: '准备买入', line: 9 }], onLine() {} }));
  const text = words(html);
  assert.match(text, /第 12 行，算到 2024-02-05 时/);
  assert.match(text, /去第 12 行/);
  assert.match(text, /line_10.*line_14/);
  assert.doesNotMatch(text, /line_9 |line_15/);
  assert.match(html, /<mark[^>]*>value\[11\]<\/mark>/);
  assert.match(text, /准备买入/);
  assert.deepEqual(codeAround('a\nb\nc', 1), [{ line: 1, text: 'a' }, { line: 2, text: 'b' }, { line: 3, text: 'c' }]);
  assert.equal(placeText({ line: null, bar_date: null }), '');
});

test('a mark that reaches past the line, or stands on an empty one, is still drawn', () => {
  const problem = { ...examples['GET /runs/{id}  (failed)'].problem, line: 2, column: 4, end_column: 40, bar_date: null, frames: [] };
  assert.match(draw(h(ProblemNote, { problem, code: 'a\nabcdef\nc' })), /abc<mark[^>]*>def<\/mark>/);
  assert.match(draw(h(ProblemNote, { problem, code: 'a\n\nc' })), /<mark[^>]*> <\/mark>/);
  assert.match(draw(h(ProblemNote, { problem: { ...problem, column: null, end_column: null }, code: 'a\nb\nc' })), /class="whitespace-pre"[^>]*>b</);
});

test('a run that failed says why and what to do next', () => {
  const fail = (code, more = {}) => ({ ...snapshotOf(run), status: 'failed', result: null, error: { status: 422, message: '原因', code, fix: null }, ...more });
  const say = (snapshot) => words(draw(h(RunFailed, { snapshot, onRetry() {}, onFix() {}, onData() {}, onCode() {} })));
  assert.match(say(fail('data')), /行情有问题，没有跑完 看数据 重试 原因/);
  assert.match(say(fail('timeout')), /看代码/);
  assert.match(say(fail('lot', { error: { status: 422, message: '原因', code: 'lot', fix: { label: '改成 ¥500,000', set: { capital: 500000 } } } })), /改成 ¥500,000，并运行/);
  assert.match(say({ ...fail('internal'), status: 'cancelled' }), /已经停止，没有结果。/);
  assert.equal(stageText({ status: 'running', stage_label: '模拟交易', stage_detail: null, progress: 0.4 }), '模拟交易 40%');
  assert.match(stageText({ status: 'queued', stage_label: null, stage_detail: null, progress: null }), /排队/);
});

test('no trades: the conditions tell which one never held', () => {
  const none = withoutTrades(run);
  assert.match(words(draw(h(NoTradesNote, { conditions: none.conditions, unfilled: 0 }))), /每个条件各有几天成立： 成交量大于 20 日均量的 1\.5 倍 0 天 共 726 天 收盘价上穿 20 日均线 12 天/, 'the rarest first');
  assert.match(words(draw(h(NoTradesNote, { conditions: [], unfilled: 2 }))), /下过 2 个委托，都没有成交/);
  assert.match(words(draw(h(NoTradesNote, { conditions: [], unfilled: 0 }))), /没有下过买入委托/);
  assert.match(words(draw(h(NoBars, { name: '贵州茅台', onRun() {}, onDownload() {} }))), /还没有贵州茅台的行情。.*运行 只下载行情/);
});

test('holding that could not be filled says so, and the stock by itself takes its place in every comparison', () => {
  const { core } = run;
  const stock = { ...core.same_exposure, label: '价格（含分红）', total_return: 0.4231 };
  const filled = { ...run, core: { ...core, hold: { ...core.hold, usable: true, note: null }, stock }, caveats: [] };
  assert.equal(comparedWith(filled.core), filled.core.hold);
  assert.deepEqual(notesOf(filled), []);
  const why = '20 个交易日以后还有四成的钱没有买进去：这只股票成交太少。';
  const short = { ...filled, core: { ...filled.core, hold: { ...core.hold, label: '一直持有（没买够）', usable: false, note: why } },
    caveats: [{ code: 'in_sample', level: 'info', text: '只来自一段历史。' }, { code: 'few_trades', level: 'warning', text: '只有 8 笔。' }, { code: 'interest_above_market', level: 'warning', text: '光利息就有 3 个百分点。' }] };
  assert.equal(comparedWith(short.core), stock);
  assert.deepEqual(notesOf(short), [why, '光利息就有 3 个百分点。'], 'what a check says already is not said twice');
  const text = words(draw(h(ResultTop, { result: short })));
  assert.match(text, /一直持有（没买够） .*价格（含分红） \+42\.31%/, 'both rows, one under the other');
  assert.match(text, new RegExp(why));
  // The months are set against the same row: the price with its dividends, from the close before the first day.
  assert.equal(comparedValues(filled), run.series.hold);
  const line = comparedValues({ ...short, series: { ...run.series, dates: ['2026-01-05', '2026-01-06', '2026-01-07', '2026-01-08'], window: 2, capital: 1000, close: [9, 10, null, 11], factor: [1, 1, 1, 1.1] } });
  assert.deepEqual(line.map((value) => value && Number(value.toFixed(6))), [null, 1000, 1000, 1210], 'a day without a trade keeps the close before');
  const drawn = comparedSeries({ ...short, series: { ...run.series, dates: ['2026-01-05', '2026-01-06', '2026-01-07'], window: 1, capital: 1000, close: [10, 8, 12], factor: [1, 1, 1] } });
  assert.deepEqual([drawn.hold, drawn.hold_drawdown], [[1000, 800, 1200], [0, 800 / 1000 - 1, 0]], 'its falls go with it');
  assert.equal(comparedSeries(filled), run.series);
  assert.deepEqual(comparedLabels(short.core), { hold: '价格（含分红）', held: '价格（含分红）', price: '价格（含分红）', fall: '价格的回撤', money: '同样本金按价格（含分红）', index: core.index?.label });
  const years = words(draw(h(YearTable, { result: short, jump: { trade() {}, days() {} } })));
  assert.match(years, /年份 .* 策略 价格（含分红） /);
  assert.doesNotMatch(years, /一直持有/);
  // Nobody knows the dividends: the row of the service has another name, and with it every place that names the line.
  const bare = { ...short, core: { ...short.core, stock: { ...stock, label: '价格（不含分红）' } } };
  assert.deepEqual(Object.values(comparedLabels(bare.core)).filter((label) => label?.includes('价格（')), ['价格（不含分红）', '价格（不含分红）', '价格（不含分红）', '同样本金按价格（不含分红）']);
  for (const place of [h(YearTable, { result: bare, jump: { trade() {}, days() {} } }), h(ResultTop, { result: bare })]) {
    assert.match(words(draw(place)), /价格（不含分红）/);
    assert.doesNotMatch(words(draw(place)), /价格（含分红）/);
  }
  // A service without the new row: holding stays what it is compared with.
  assert.equal(comparedWith(core), core.hold);
  // Everything the service has to say is in 假设与数据, the warnings first.
  const all = words(draw(h(Assumptions, { result: short, jump: { trade() {}, days() {} } })));
  assert.ok(all.indexOf('光利息就有 3 个百分点。') > 0 && all.indexOf('光利息就有 3 个百分点。') < all.indexOf('只来自一段历史。'));
});

test('of the imported and the downloaded prices the one that is advised is the main button, and stands last', () => {
  const buttons = (imported) => [...draw(h(ImportedChoice, { ticker: 'SHE:000858', name: '五粮液', imported: { days: 300, first: '2025-09-01', last: '2026-12-25', status: 'bad', text: '多半是另一只股票的文件。', keep: null, choose: true, can_keep: true, ...imported } }))
    .matchAll(/<button[^>]*class="([^"]*)"[^>]*>(.*?)<\/button>/g)].map(([, look, text]) => [words(text), /(^| )bg-accent( |$)/.test(look)]);
  assert.deepEqual(buttons({ advice: 'download', other_stock: true }), [['用导入的', false], ['换成下载的', true]]);
  assert.deepEqual(buttons({ advice: 'import' }), [['换成下载的', false], ['用导入的', true]]);
  assert.deepEqual(buttons({ advice: null }), [['换成下载的', false], ['用导入的', false]], 'no advice, no main button');
  assert.deepEqual(buttons({ can_keep: false }), [['换成下载的', true]], 'the only way out');
});

test('a span says from which day it counts, and a figure over a day in doubt is a dash with the reason', () => {
  const why = '2025-02-03 跌了 62%，没有查到拆合股。';
  const none = { total_return: null, annualized_return: null, volatility: null, max_drawdown: null, sharpe: null };
  const stats = {
    ticker: 'SHA:601318', currency: 'CNY', last: '2026-12-25', dividends_12m: null, dividend_yield: null,
    spans: [{ key: '1y', start: '2025-12-25', total_return: 0.1, annualized_return: 0.1, volatility: 0.2, max_drawdown: -0.1, sharpe: 0.5 }, { key: '3y', start: '2023-12-25', ...none, problem: why }],
    yearly: [{ year: 2025, partial: false, total_return: null, max_drawdown: null, problem: why }, { year: 2026, partial: true, total_return: -0.05, max_drawdown: -0.1 }],
  };
  const spans = words(draw(h(SpanTable, { stats })));
  assert.match(spans, /1年 2025-12-25 起 \+10\.00% — /, 'no empty cell: the return of a year is what it is a year');
  assert.match(spans, /3年 2023-12-25 起 — — — —/);
  const years = draw(h(YearBars, { stats }));
  assert.match(words(years), /2025 — —/);
  assert.doesNotMatch(years + spans, /NaN|null|undefined|\+0\.00/);
  assert.equal(words(draw(h(Refused, { stats }))), why, 'said once');
  assert.equal(draw(h(Refused, { stats: { ...stats, spans: [stats.spans[0]], yearly: [] } })), '');
  // Cash of the last year is not known either then; it is not nothing.
  const paid = [{ date: '2026-06-26', cash_per_share: 0.34, share_ratio: 0, text: '每股派 0.34 元' }];
  assert.equal(draw(h(YieldLine, { stats, events: paid })), '');
  assert.match(words(draw(h(YieldLine, { stats: { ...stats, dividends_12m: 0 }, events: paid }))), /没有派过现金/);
});

test('a check that names only the first of its days says so', () => {
  const chips = (unlisted) => words(draw(h(DayChips, { days: ['2025-06-03', '2025-06-04'], onDay() {}, unlisted })));
  assert.match(chips(184), /只标了最早的 2 天，后面还有 184 天/);
  assert.doesNotMatch(chips(0), /只标了/);
});

test('what companies paid stands apart from the shares of other companies they handed out', () => {
  const run = makeRun({ years: 1 });
  assert.deepEqual(received(run), { dividends: run.costs.dividends, shares: 0 }, 'without a spin-off the figure of the service');
  const event = { ...run.events[0], date: '2024-04-02', kind: 'spin_off', text: '分拆：每股约值 35.7125 美元', child: 'GE Vernova', cash_per_share: 35.7125, shares_held: 100, received: 3571.25 };
  const spun = { costs: { ...run.costs, dividends: 3599.25 }, events: [event, { ...event, date: '2024-04-12', kind: 'cash', child: null, received: 28 }] };
  assert.deepEqual(received(spun), { dividends: 28, shares: 3571.25 });
});
