// The pages 测策略 and 一次结果: what they work out from the answers of the service (features/backtest/result3.ts), and every detail tab
// drawn to text in every state of a result: finished, still being checked, without trades, too short, an old record.
import test from 'node:test';
import assert from 'node:assert/strict';
import { register } from 'node:module';
import { createElement as h } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { MemoryRouter } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { legacyRun, makeRun, snapshotOf, stillChecking, withoutTrades } from '../src/pages/dev/backtest3Run.ts';
import { examples } from '../src/pages/dev/backtest3Examples.ts';
import { EMPTY_FORM3, changedChips, sameStock } from '../src/features/backtest/form3.ts';
import { parseLink } from '../src/features/backtest/model.ts';
import { askedKey, leadsBack } from '../src/features/backtest/run3.ts';
import {
  changesSince, codeLines, formFromLink, less, levelsFor, levelsOf, linesFor, logsWith, monthsOf, nextOrder, periodStart, sameMarket, settingGroups, sortTrades, spanOf, tradesIn, unfilledRows,
  costInOneLine, costSentence, yearsLong,
} from '../src/features/backtest/result3.ts';

register('./renderHooks.mjs', import.meta.url);
const part = (name) => import(`../src/components/backtest/result/${name}.tsx`);
const { SpaceFixed } = await import('../src/components/backtest/shared/space.tsx');
const { RunFailed } = await import('../src/components/backtest/shared/RunState.tsx');
const { useDraft } = await import('../src/features/backtest/draft.ts');
const { Details } = await part('Details');
const { Costs } = await part('Costs');
const { LastRun, TradeSteps } = await part('LastRun');
const { ReadingPart } = await part('Reading');
const { StockStrip, seenStocks } = await part('StockStrip');

const run = makeRun({ years: 3, seed: 53 });
const ten = makeRun({ years: 10, seed: 7 });
const sized = makeRun({ years: 3, seed: 53, capital: 80_000_000, costModel: 'size' });
const few = examples['GET /runs/{id}?view=page'].result;
const draw = (element, { space = 'wide', at = '/' } = {}) => renderToStaticMarkup(
  h(QueryClientProvider, { client: new QueryClient() }, h(MemoryRouter, { initialEntries: [at] }, h(SpaceFixed, { value: space }, element))));
const snapshotFailed = (more) => ({ run_id: 'b', status: 'failed', result: null, problem: null, logs: [], checks: null, ...more });
const words = (html) => html.replace(/<(style|svg)[\s\S]*?<\/\1>/g, '').replace(/<[^>]+>/g, ' ').replace(/&quot;/g, '"').replace(/&#x27;/g, "'").replace(/\s+/g, ' ').trim();
const tab = (result, view, more = {}, options = {}) => words(draw(h(Details, { result, selected: null, onSelect() {}, onDays() {}, ...more }), { ...options, at: `/?view=${view}` }));

test('the months of a year multiply to the year the service worked out', () => {
  for (const result of [run, ten]) {
    for (const line of ['strategy', 'hold']) {
      const years = monthsOf(result.series, line);
      assert.deepEqual(years.map(({ year }) => year), [...result.yearly].map(({ year }) => year).sort((a, b) => b - a), 'newest first, none missing');
      for (const { year, months } of years) {
        const whole = months.reduce((product, { value }) => product * (1 + value), 1) - 1;
        const said = result.yearly.find((row) => row.year === year)[line];
        assert.ok(Math.abs(whole - said) < 2e-6, `${line} ${year}: ${whole} against ${said}`);
      }
    }
  }
});

test('two requests that get the same answer have one key, and a remedy that was refused is not offered again', () => {
  const asked = { ticker: 'US:SMOK', preset: 'ma_trend', params: { period: 20, stop: 8 }, period: '3y' };
  const key = askedKey(asked);
  assert.equal(askedKey({ ...asked, adjust: 'real', params: { stop: 8, period: 20 }, save: false, replaces: 'other', capital: undefined }), key, 'how it is kept and what it replaces is no other question');
  for (const other of [{ adjust: 'none' }, { period: '5y' }, { params: { period: 30, stop: 8 } }, { capital: 5000 }]) assert.notEqual(askedKey({ ...asked, ...other }), key);

  const failed = (request, set, label) => snapshotFailed({ request, error: { status: 422, code: 'data', message: '行情有问题。', fix: { label, set } } });
  const shown = (snapshot) => words(draw(h(RunFailed, { snapshot, onFix() {}, onData() {}, onRetry() {} })));
  const [first, second] = [failed(asked, { adjust: 'none' }, '先不算分红和拆股'), failed({ ...asked, adjust: 'none', replaces: 'a' }, { adjust: 'real' }, '改用真实价格')];
  assert.match(shown(first), /看数据 先不算分红和拆股，并运行/);
  assert.match(shown(second), /改用真实价格，并运行/);
  const back = () => leadsBack(second.request, second.error.fix.set, useDraft.getState().refused);
  assert.equal(back(), false);
  useDraft.getState().refuse(key);
  assert.equal(back(), true, 'it would lead back to what was refused');
  useDraft.getState().refuse(null);
  assert.equal(back(), false, 'somebody went to change the data');
});

test('a month knows its first and last session and whether the run cuts it', () => {
  const { dates, window } = run.series;
  const cells = monthsOf(run.series, 'strategy').flatMap(({ year, months }) => months.map((cell) => ({ year, ...cell }))).reverse();
  assert.equal(cells.reduce((sum, { from, to }) => sum + dates.indexOf(to) - dates.indexOf(from) + 1, 0), dates.length - window, 'every session once');
  for (const { year, month, from, to } of cells) {
    const name = `${year}-${String(month).padStart(2, '0')}`;
    assert.ok(from.startsWith(name) && to.startsWith(name), name);
  }
  const ahead = monthsOf(run.series, 'ahead')[1].months[3];
  assert.equal(ahead.value, monthsOf(run.series, 'strategy')[1].months[3].value - monthsOf(run.series, 'hold')[1].months[3].value);

  const line = (days, values) => monthsOf({ dates: days, window: 1, capital: 100, equity: values, hold: values }, 'strategy').flatMap(({ months }) => months);
  const [first, second] = line(['2026-01-30', '2026-02-02', '2026-02-27', '2026-03-02'], [100, 110, 121, null]);
  assert.deepEqual([first.value, first.partial], [-1 + 121 / 100, false].map((value) => value), 'the whole of February, from the capital');
  assert.deepEqual([second.value, second.partial], [null, true], 'no value is no change of 0; March has more sessions');
  assert.equal(line(['2026-01-15', '2026-01-16', '2026-01-30'], [100, 101, 102])[0].partial, true, 'begun in the middle of January');
  assert.deepEqual(monthsOf({ dates: ['2026-01-15'], window: 1, capital: 100, equity: [100], hold: [100] }, 'strategy'), [], 'nothing traded yet');
});

test('a difference is exact, and missing when a side is', () => {
  assert.equal(less(0.3, 0.1), 0.2);
  assert.equal(less(0.2038, 0.146), 0.0578);
  assert.equal(less(null, 0.1), null);
  assert.equal(less(0.1, undefined), null);
});

test('trades sort by any column, one without a value last either way', () => {
  const trades = [{ no: 1, return: 0.1, sell_date: '2026-01-05' }, { no: 2, return: -0.2, sell_date: null }, { no: 3, return: 0.1, sell_date: '2026-03-05' }];
  const order = (key, down) => sortTrades(trades, { key, down }).map(({ no }) => no);
  assert.deepEqual(order('return', true), [3, 1, 2]);
  assert.deepEqual(order('return', false), [2, 1, 3]);
  assert.deepEqual(order('sell_date', true), [3, 1, 2]);
  assert.deepEqual(order('sell_date', false), [1, 3, 2]);
  assert.deepEqual(trades.map(({ no }) => no), [1, 2, 3], 'the answer of the service is left as it is');
  assert.deepEqual(nextOrder({ key: 'no', down: true }, 'no'), { key: 'no', down: false });
  assert.deepEqual(nextOrder({ key: 'no', down: true }, 'pnl'), { key: 'pnl', down: true }, 'the largest first');
  assert.deepEqual(nextOrder({ key: 'no', down: true }, 'mae'), { key: 'mae', down: false }, 'the worst first');
});

test('the columns of the histogram hold every closed trade once, as many as the service counted', () => {
  for (const { trades, trade_stats: { bins } } of [run, ten]) {
    const found = bins.map((_, at) => tradesIn(trades, bins, at));
    assert.deepEqual(found.map((list) => list.length), bins.map(({ count }) => count));
    assert.equal(new Set(found.flat().map(({ no }) => no)).size, trades.filter(({ open }) => !open).length);
  }
  assert.deepEqual(tradesIn(run.trades, run.trade_stats.bins, 99), []);
  assert.deepEqual(unfilledRows([{ date: '2026-01-02' }, { signal_date: '2026-03-01' }, {}]), [{ signal_date: '2026-03-01' }, { date: '2026-01-02' }, {}]);
});

test('every setting is in one group, and what changed since the run before is named', () => {
  const groups = settingGroups(run.settings);
  assert.equal(groups.flatMap(({ items }) => items).length, run.settings.length);
  assert.equal(groups[0].title, '方法');
  const before = makeRun({ years: 3, seed: 53, fast: 20, slow: 60 });
  const changes = changesSince(run, before);
  assert.deepEqual(changes.map(({ label, from, to }) => `${label} ${from} ${to}`), ['快线 20 日 10 日', '慢线 60 日 30 日']);
  assert.deepEqual(changesSince(run, run), []);
  const derived = (result, text) => ({ ...result, settings: result.settings.map((item) => (item.key === 'warmup' ? { ...item, text, default: true } : item)) });
  assert.deepEqual(changesSince(derived(run, '65 个交易日'), derived(run, '60 个交易日')), [], 'a default that follows from another number was not changed by anybody');
  const other = { ...run, facts: { ...run.facts, ticker: 'HKG:00700', name: '腾讯控股', strategy: { ...run.facts.strategy, name: '突破' } } };
  assert.deepEqual(changesSince(other, before).map(({ label }) => label), ['股票', '方法'], 'the numbers of another method are not compared');
  assert.deepEqual(changesSince({ ...run, source_sha256: 'b' }, { ...run, source_sha256: 'a' }).map(({ label }) => label), ['代码']);
});

test('the lines in the pane of an indicator are the numbers the method acts on, and there are none where nobody knows them', () => {
  const rsi = (op, right, more = {}) => ({ rule: 'compare', left: { indicator: 'rsi', period: 14, ...more }, op, right });
  const cross = { rule: 'compare', left: { indicator: 'macd_dif' }, op: 'cross_above', right: { indicator: 'macd_dea' } };
  const run = (rule, price_mode = 'real') => ({ price_mode, source: { kind: 'rule', rule: { version: 2, name: 'x', position_pct: 100, exits: [], ...rule } } });
  assert.deepEqual(levelsOf(run({ entry: rsi('<', 25), exits: [rsi('>', 80)] })), [{ group: 'rsi', value: 25 }, { group: 'rsi', value: 80 }]);
  // Inside groups, and as a multiple of the indicator.
  assert.deepEqual(levelsOf(run({ entry: { all: [cross, { any: [rsi('<', 30), rsi('<', 60, { times: 2 })] }] }, exits: [] })), [{ group: 'rsi', value: 30 }, { group: 'rsi', value: 30 }]);
  // A price has its place on the price itself, and two indicators have no number between them.
  assert.deepEqual(levelsOf(run({ entry: { all: [cross, { rule: 'compare', left: { indicator: 'close' }, op: '<', right: 100 }] } })), []);
  // Money and shares of adjusted prices are not those the pane shows; zero is zero on all of them.
  const macd = (right) => ({ entry: { rule: 'compare', left: { indicator: 'macd_hist' }, op: '>', right } });
  assert.deepEqual([levelsOf(run(macd(0.5))), levelsOf(run(macd(0.5), 'qfq')), levelsOf(run(macd(0), 'qfq'))], [[{ group: 'macd', value: 0.5 }], [], [{ group: 'macd', value: 0 }]]);
  assert.deepEqual([levelsOf(run({ entry: { rule: 'always' } })), levelsOf({ price_mode: 'real', source: { kind: 'code', code: 'rsi < 30' } }), levelsOf({ price_mode: 'real', source: null })], [[], [], []]);
  // Before a run: the numbers in the bar, as they are typed.
  const number = (key, value) => ({ key, label: key, type: 'integer', unit: '点', default: value, min: 0, max: 100, step: 1, choices: null });
  const rebound = { id: 'rsi_rebound', params: [number('buy_below', 30), number('sell_above', 70)] };
  assert.deepEqual(levelsFor(rebound, {}).map(({ value }) => value), [30, 70]);
  assert.deepEqual(levelsFor(rebound, { buy_below: '22', sell_above: 'x' }).map(({ value }) => value), [22]);
  assert.deepEqual([levelsFor({ ...rebound, id: 'custom:own' }, {}), levelsFor({ ...rebound, params: [] }, {}), levelsFor(null, {})], [[], [], []]);
});

test('before a run the chart shows the days the run will use, with the lines the method looks at', () => {
  assert.deepEqual(periodStart({ period: '3y', start: '', end: '' }, '2026-12-24'), { start: '2023-12-24' });
  assert.deepEqual(periodStart({ period: '3y', start: '', end: '' }, '2028-02-29'), { start: '2025-02-28' });
  assert.deepEqual(periodStart({ period: 'custom', start: '2024-01-01', end: '' }, '2026-12-24'), { start: '2024-01-01', end: undefined });
  assert.deepEqual(['1y', '10y', 'custom'].map(spanOf), ['1y', '10y', null]);
  const number = (key, value) => ({ key, label: key, type: 'integer', unit: '日', default: value, min: 0, max: 250, step: 1, choices: null });
  const trend = { id: 'ma_trend', params: [number('period', 20)] };
  assert.equal(linesFor(trend, {}), 'sma:20', 'its own number until another is typed');
  assert.equal(linesFor(trend, { period: '60' }), 'sma:60');
  for (const typed of ['0', '2.5', 'x', '-3']) assert.equal(linesFor(trend, { period: typed }), '', `${typed} is not sent`);
  assert.equal(linesFor({ id: 'SMACross', params: [] }, {}), '');
  assert.equal(linesFor({ id: 'sma_cross', params: [number('fast_period', 10), number('slow_period', 30)] }, { fast_period: '5' }), 'sma:5,sma:30');
  assert.equal(linesFor({ id: 'rsi_rebound', params: [] }, {}), 'rsi:14');
  assert.equal(linesFor({ id: 'custom:s_1', params: [number('period', 20)] }, {}), '');
  assert.equal(linesFor(null, {}), '');
});

test('coloured code is the same text, in the pieces of Python', () => {
  const code = 'def 每天(天):\n    """两行\n    的说明"""\n    if 天.持有 and x > 1.5e3:  # 数 "不是字"\n        天.记(f"跌破 {x}")\n    y = "# 不是注释"\n\nclass_ = None';
  const lines = codeLines(code);
  assert.equal(lines.map((parts) => parts.map(({ text }) => text).join('')).join('\n'), code);
  // The pieces of one kind beside each other are one text to the eye.
  const kinds = (at) => lines[at].reduce((out, { kind, text }) => (kind === 'plain' ? [...out, null] : out.at(-1)?.[0] === kind ? [...out.slice(0, -1), [kind, out.at(-1)[1] + text]] : [...out, [kind, text]]), [])
    .filter(Boolean).map((piece) => piece.join(':'));
  assert.deepEqual(kinds(0), ['word:def']);
  assert.deepEqual([kinds(1), kinds(2)], [['text:"""两行'], ['text:    的说明"""']]);
  assert.deepEqual(kinds(3), ['word:if', 'word:and', 'number:1.5e3', 'note:# 数 "不是字"']);
  assert.deepEqual(kinds(4), ['text:f"跌破 {x}"']);
  assert.deepEqual(kinds(5), ['text:"# 不是注释"']);
  assert.deepEqual(kinds(7), ['word:None'], 'class_ is a name');
  assert.deepEqual(codeLines('a\r\nb').length, 2);
});

test('the log is found by words and days, or by its warnings', () => {
  const lines = [{ date: '2026-03-02', level: 'info', text: '准备买入 100 股' }, { date: '2026-03-09', level: 'warn', text: '停牌' }, { date: null, level: 'info', text: 'Start' }];
  assert.equal(logsWith(lines, '', false).length, 3);
  assert.deepEqual(logsWith(lines, '2026-03 买入', false), [lines[0]]);
  assert.deepEqual(logsWith(lines, 'start', false), [lines[2]]);
  assert.deepEqual(logsWith(lines, '', true), [lines[1]]);
  assert.ok(Math.abs(yearsLong(ten.series) - 10) < 0.05);
});

test('a link about a stock keeps what was there; one that names a method brings its own', () => {
  const number = (key, value) => ({ key, label: key, type: 'integer', unit: '日', default: value, min: 1, max: 250, step: 1, choices: null });
  const library = [
    { id: 'ma_trend', kind: 'preset', builtin: true, name: '均线趋势', params: [number('period', 20)], problem: null },
    { id: 'breakout', kind: 'preset', builtin: true, name: '突破', params: [number('high_days', 20)], problem: null },
  ];
  const old = { ...EMPTY_FORM3, ticker: 'SHA:600519', name: '贵州茅台', method: { kind: 'preset', id: 'breakout' }, params: { high_days: '55' }, period: '5y', capital: '500000' };
  const fill = (query, form = old) => formFromLink(parseLink(query), library, form);
  const near = fill('ticker=SHE:000001').form;
  assert.deepEqual([near.ticker, near.name, near.method.id, near.params, near.period, near.capital], ['SHE:000001', null, 'breakout', { high_days: '55' }, '5y', '500000']);
  assert.equal(fill('ticker=HKG:00700').form.capital, '', 'yuan are not Hong Kong dollars');
  const named = fill('ticker=SHA:600519&preset=ma_trend&p.period=60&period=1y').form;
  assert.deepEqual([named.method.id, named.params, named.period, named.name], ['ma_trend', { period: '60' }, '1y', '贵州茅台']);
  const gone = fill('ticker=SHA:600519&strategy=my_old');
  assert.ok(gone.blocked && gone.form.method === null, 'a method that is gone is not replaced by another');
  assert.equal(fill('ticker=SHA:600519', EMPTY_FORM3).form.method.id, 'ma_trend', 'a first visit has a method to run');
});

test('a stock held and the same stock in the backtest are one', () => {
  assert.ok(sameStock('NASDAQ:AAPL', 'US:AAPL') && sameStock('nyse:ko', 'US:KO') && !sameStock('SHA:000001', 'SHE:000001'));
  assert.ok(sameMarket('SHA:600519', 'SHE:000001') && sameMarket('NASDAQ:AAPL', 'US:KO') && !sameMarket('SHA:600519', 'HKG:00700'));
  assert.ok(!changedChips({ ...EMPTY_FORM3, ticker: 'NASDAQ:AAPL' }, { ...EMPTY_FORM3, ticker: 'US:AAPL' }, []).has('ticker'), 'the bar does not call it another stock than the result');
  const items = [
    { ticker: 'US:AAPL', name: '苹果', kind: 'stock', fetched_at: '2026-12-03' }, { ticker: 'IDX:SPX', name: '标普500', kind: 'index', fetched_at: '2026-12-09' },
    { ticker: 'SHA:510300', name: '沪深300ETF', kind: 'etf', fetched_at: '2026-12-02' }, { ticker: 'HKG:00700', name: null, kind: 'stock', fetched_at: '2026-12-05' },
  ];
  const seen = seenStocks(items, ['NASDAQ:AAPL']);
  assert.deepEqual(seen.map(({ ticker }) => ticker), ['HKG:00700', 'SHA:510300'], 'no index, no holding, the last downloaded first');
  const html = draw(h(StockStrip, { holdings: [{ ticker: 'NASDAQ:AAPL', name: '苹果' }], seen, chosen: 'US:AAPL', onPick() {} }));
  assert.match(html, /aria-pressed="true"[^>]*title="AAPL"/);
  assert.match(words(html), /持仓 苹果 看过的 00700 沪深300ETF/);
  assert.equal(draw(h(StockStrip, { holdings: [], seen: [], chosen: '', onPick() {} })), '');
});

const VIEWS = ['overview', 'trades', 'costs', 'robust', 'data', 'code', 'log'];
const STATES = { finished: run, long: ten, checking: stillChecking(run, 3, 12), none: withoutTrades(run), legacy: legacyRun(run), few, sized, free: makeRun({ years: 3, seed: 53, costModel: 'none' }) };

test('every tab of every kind of result is drawn, in every room, without a broken figure', () => {
  for (const [state, result] of Object.entries(STATES)) {
    for (const space of ['wide', 'mid', 'slim', 'phone']) {
      for (const view of VIEWS) {
        const text = tab(result, view, { checking: state === 'checking' }, { space });
        assert.doesNotMatch(text, /NaN|undefined|Infinity|\[object|null/, `${state} ${view} ${space}`);
        assert.ok(text.replace(/^概览.*?日志( 导出)?/, '').trim().length > 5, `${state} ${view} ${space}: ${text}`);
      }
    }
  }
});

test('the figures of the trades are those of the service', () => {
  const text = tab(run, 'trades');
  assert.match(text, /做完的笔数 12 .*胜率 50% 25% 到 75% .*平均一笔 \+1\.98% 中间的一笔 -0\.38%/);
  assert.match(text, /盈亏比 2\.15 倍 总赚比总亏 2\.10 倍 平均拿几天 36 天/);
  assert.match(text, /第几笔 买入日 买入价 卖出日 卖出价 股数 天数 收益 盈亏 最差 最好 分红 费用 为什么卖 12 2026-11-06 1,390\.70/, 'the newest first');
  assert.match(text, /本金 ¥500,000\.00，12 笔合计 \+¥101,923\.68，最后 ¥601,923\.68。/, 'the sum the page rests on');
  assert.match(text, /没有成交的委托 1 个/);
  assert.match(tab(ten, 'trades'), /另有 1 笔还拿着/);
  assert.match(tab(ten, 'trades'), /还拿着的一笔按最后收盘价算，已经扣掉卖出要付的费用和税。/);
});

test('without trades nothing is called a result', () => {
  const none = STATES.none;
  const overview = tab(none, 'overview');
  assert.match(overview, /没有买入，净值一直没有变。/);
  assert.doesNotMatch(overview, /不满一年，没有/, 'three years are a year');
  assert.match(tab(none, 'trades'), /一次都没有买入/);
  assert.match(tab(none, 'costs'), /没有买卖，就没有成本。/);
  assert.match(tab(none, 'robust'), /没有交易，就没有什么可以检验。/);
});

test('what is still being worked out says so, and what an old record lacks too', () => {
  assert.match(tab(STATES.checking, 'robust', { checking: true }), /正在算，几秒钟后出现在这里。/);
  assert.match(tab(STATES.checking, 'robust', { checking: false }), /没有算完，没有结论。/);
  assert.match(tab(STATES.checking, 'costs', { checking: false }), /没有用别的滑点重跑过。/);
  assert.match(tab(STATES.legacy, 'costs'), /旧记录里没有这一项。/);
});

test('robustness says what was counted and claims no more', () => {
  const text = tab(run, 'robust');
  assert.match(text, /随机挑日子 1,000 次，71% 的次数不如这个策略。/);
  assert.match(text, /这个策略 0\.39 -0\.75 到 1\.53/);
  assert.match(text, /去掉最好的 1 笔 \+0\.90% 去掉最好的 3 笔 -15\.05% 一直持有 \+14\.60%/);
  assert.match(text, /试过几次 6 次/);
  assert.match(text, /比同样仓位好的把握 5\d%/);
  assert.match(text, /把握不到 95%：可能只是碰巧。/);
  const many = { ...run, robust: { ...run.robust, dsr: 0.97 } };
  assert.match(tab(many, 'robust'), /把握 97%.*把握到了 95%。只说明这段历史。/);
  assert.match(tab({ ...run, robust: { ...run.robust, dsr: 0.9499 } }, 'robust'), /把握 94%.*把握不到 95%/, 'not rounded up to what it did not reach');
  const alone = tab({ ...run, robust: { ...run.robust, tries: 1, min_years: 751.3 } }, 'robust');
  assert.match(alone, /试过几次 1 次 比存利息强的把握.*比同样仓位好的把握/, 'a first try may be luck too');
  assert.doesNotMatch(alone, /751|只股票/);
  assert.match(tab({ ...run, robust: { ...run.robust, other_stocks: 4 } }, 'robust'), /试过几次 6 次 另外还有 4 只股票/);
  const lacking = { ...run, robust: { ...run.robust, random_entry: null, psr: null, dsr: null, min_years: null, missing: { random_entry: '只有 2 笔交易', psr: '太短', dsr: '太短', min_years: '太短' } } };
  assert.match(tab(lacking, 'robust'), /只有 2 笔交易.*试过几次 6 次 太短$/, 'each reason once');
});

test('costs: the break-even is said only where there is one', () => {
  const costs = (more) => tab({ ...run, costs: { ...run.costs, ...more } }, 'costs');
  const break_even_text = '每边滑点到 0.31% 时，就和一直持有打平。';
  assert.match(costs({ break_even_slippage: 0.0031, break_even_text }), /每边滑点到 0\.31% 时，就和一直持有打平。/);
  assert.doesNotMatch(costs({}), /打平/, 'the service said nothing: nothing is claimed');
  const only = { ...run, core: { ...run.core, hold: { ...run.core.hold, total_return: run.core.strategy.total_return } }, costs: { ...run.costs, break_even_text } };
  assert.doesNotMatch(tab(only, 'costs'), /打平/, 'a method that only holds has nothing to be level with');
  assert.match(costs({}), new RegExp(`${run.costs.parts.map(({ label }) => `${label.replace(/[（）]/g, '.')} ¥[\\d,.]+`).join(' ')} 一共 ¥12,663\\.32`), 'every part as the service names it, the largest first, and one total');
});

test('costs that know the size of the order: two rows beside the fees, the run again without, with half and with twice of them', () => {
  const text = tab(sized, 'costs');
  assert.match(text, /冲击（估计） ¥[\d,.]+ .*点差（估计） ¥[\d,.]+/);
  assert.match(text, /点差和冲击是估计，另外记在费用旁边，成交价就是当天真的有过的价格。/);
  assert.match(text, /不计 \S+% 一半 \S+% 照估计 \S+% 两倍 \S+% 一直持有/);
  assert.match(text, /最大的一笔占平时一天成交额的 \d\.\d%。超过 1% 的单子，真实成交可能差得多，最好分几天买卖。/);
  assert.doesNotMatch(text, /滑点/);
  // The bars go by the estimate, and the run itself is the one that stands out.
  const twice = makeRun({ years: 3, seed: 53, capital: 80_000_000, costModel: 'size', costTimes: 2 });
  const own = (result) => /font-medium text-fg [^"]*">([^<]+)</.exec(draw(h(Costs, { result, checking: false })).split('role="group"')[1])[1];
  assert.match(tab(twice, 'costs'), /不计 \S+% 一半 \S+% 照估计 \S+% 两倍 \S+%/);
  assert.deepEqual([sized, twice, run].map(own), ['照估计', '两倍', '这次的滑点']);
  const early = { ...sized, costs: { ...sized.costs, by_slippage: null } };
  assert.match(tab(early, 'costs', { checking: true }), /正在按不同的代价重跑。/);
  assert.match(tab(early, 'costs'), /没有按别的代价重跑过。/);
  const said = '按这段时间估算，本金到 ¥3,000 万 左右，比一直持有多赚的部分就被成本吃光了。只能看个大概。';
  assert.ok(tab({ ...sized, costs: { ...sized.costs, break_even_text: said } }, 'costs').includes(said));
  const free = tab(STATES.free, 'costs');
  assert.match(free, /这次没有算点差和冲击/);
  assert.doesNotMatch(free, /成交得更差会怎样|滑点/, 'nothing to have more or less of');
  assert.match(tab(run, 'costs'), /滑点是估计：成交价会比开盘价差多少。.*没有滑点 \S+% 这次的滑点/, 'a run from before keeps its words');
});

test('a trade says what 点差 and 冲击 came to, in the money of its stock', () => {
  assert.equal(costSentence(50, 63.2, 100000, 'CNY'), '点差 50.00 元 + 冲击 63.20 元 = 113.20 元（0.11%）');
  assert.equal(costSentence(1234.5, 0.1, 1000000, 'HKD'), '点差 1,234.50 港元 + 冲击 0.10 港元 = 1,234.60 港元（0.12%）');
  assert.equal(costSentence(0, 0, 0, 'USD'), '点差 0.00 美元 + 冲击 0.00 美元 = 0.00 美元（—）');
  assert.match(tab(sized, 'trades'), /分红 费用 点差和冲击 为什么卖/);
  assert.doesNotMatch(tab(run, 'trades'), /点差/, 'no column without them');
  const sentence = /点差 [\d,.]+ 元 \+ 冲击 [\d,.]+ 元 = [\d,.]+ 元（0\.\d\d%）/g;
  assert.equal(tab(sized, 'trades').match(sentence), null, 'in the table on the value itself, and under the chosen row');
  assert.equal(tab(sized, 'trades', { selected: 3 }, { space: 'slim' }).match(sentence).length, 1);
  assert.equal(tab(sized, 'trades', {}, { space: 'phone' }).match(sentence).length, sized.trades.length);
});

test('the setting is one line, whatever the run was made with', () => {
  const lines = (settings, paid, spec = {}) => costInOneLine({ settings, manifest: { spec } }, paid).filter(({ group }) => group === 'cost').map(({ label, text, default: usual }) => `${label} ${text} ${usual}`);
  const row = (key, value, text, usual = false) => ({ key, label: key, value, text, default: usual, group: 'cost' });
  const slip = row('slippage_pct', 0.0005, '每边 0.05%', true);
  assert.deepEqual(lines([slip]), ['买卖的代价 固定比例，每边 0.05% true']);
  assert.deepEqual(lines([row('cost_model', 'fixed', '固定比例'), slip]), ['买卖的代价 固定比例，每边 0.05% true'], 'said once');
  assert.deepEqual(lines([slip], '每边 0.05%；这次实际平均 0.06%'), ['买卖的代价 固定比例，每边 0.05%；这次实际平均 0.06% true']);
  assert.deepEqual(lines([row('cost_model', 'size', '按单子大小估'), slip]), ['cost_model 按单子大小估 true'], 'the page sent it by itself');
  assert.deepEqual(lines([row('cost_model', 'size', '按单子大小估，两倍')], null, { cost_model: 'size', cost_times: 2 }), ['cost_model 按单子大小估，两倍 false'], 'that was chosen');
  assert.deepEqual(lines([row('cost_model', 'none', '不计')]), ['cost_model 不计 false']);
  assert.match(tab(run, 'data'), /买卖的代价 固定比例，每边 0\.05% 默认/);
  assert.match(tab(sized, 'data'), /买卖的代价 按单子大小估（往高里估的） 默认/);
  // An older run beside a new one: nobody chose the costs either time, and they are why the figures differ.
  assert.deepEqual(changesSince(sized, { ...run, settings: run.settings.map((item) => (item.key === 'capital' ? sized.settings.find(({ key }) => key === 'capital') : item)) }).map(({ label, from, to }) => `${label}：${from} → ${to}`),
    ['买卖的代价：固定比例，每边 0.05% → 按单子大小估（往高里估的）']);
});

test('a setting nobody chose is marked, a chosen one stands out, and evidence can be opened', () => {
  const text = tab(run, 'data');
  assert.match(text, /自己选的 1 项，其余 10 项是默认/);
  assert.match(text, /快线 10 日 默认/);
  assert.match(text, /本金 ¥500,000 闲置/, 'no 默认 behind it');
  assert.match(text, /2024-06-24 每股分红 23\.06 元 300 ¥6,918\.00/);
  const trust = { ...run.trust, checks: run.trust.checks.map((check, at) => (at ? check : { ...check, evidence: [{ date: '2024-06-24', text: '两处来源一致' }] })) };
  assert.match(tab({ ...run, trust }, 'data'), /1 条依据/);
  const from = { ...run, manifest: { ...run.manifest, coverage: [{ ticker: 'SHA:600519', adjust: 'none', source: 'tencent.newfqkline' }, { ticker: 'IDX:H00300', adjust: 'none', source: 'csindex.perf' }] } };
  assert.match(tab(from, 'data'), /600519 腾讯财经 .*H00300 中证指数公司/, 'who, not which address');
  // The index with dividends could not be had: the list names the one that was used, like the table above.
  const without = { ...run, core: { ...run.core, index: { ...run.core.index, label: '标普500（不含分红）' } }, settings: [{ key: 'benchmark', label: '对比指数', value: 'IDX:SPX', text: '标普500（含分红）', default: true, group: 'price' }] };
  assert.match(tab(without, 'data'), /对比指数 标普500（不含分红） 默认/);
  assert.match(tab({ ...without, core: { ...run.core, index: null } }, 'data'), /对比指数 标普500（含分红） 默认/, 'no index at all: what was asked for');
  // A check that goes through several days has a line for each; a spin-off names its company in the list of events.
  const long = { ...run.trust, checks: [{ ...run.trust.checks[0], status: 'warn', text: '有 2 处要留意。2019-02-26：公司分拆了甲。按现金计算。 2023-01-04：公司分拆了乙。按现金计算。' }] };
  const markup = draw(h(Details, { result: { ...run, trust: long }, selected: null, onSelect() {}, onDays() {} }), { at: '/?view=data' });
  assert.equal(markup.match(/data-dated=/g).length, 2);
  assert.equal(words(markup).match(/按现金计算。/g).length, 1, 'said once');
  const merged = { ...run, events: [{ ...run.events[0], kind: 'split', text: '合并：8 股变 1 股', shares_held: 3133, received: 64.75, shares_added: -2742 }, { ...run.events[0], date: '2024-07-01', kind: 'bonus', text: '10送3', received: 0, shares_added: 90 }] };
  assert.match(tab(merged, 'data'), /合并：8 股变 1 股 3,133 ¥64\.75，−2,742 股/);
  assert.match(tab(merged, 'data'), /10送3 \S+ \+90 股/);
  const spun = { ...run, events: [{ ...run.events[0], kind: 'spin_off', text: '分拆：每股约值 35.7125 美元', child: 'GE Vernova' }] };
  assert.match(tab(spun, 'data'), /分拆：每股约值 35.7125 美元 分出 GE Vernova，按收到现金记账/);
});

test('the code is the text that ran, with the way into the editor', () => {
  const own = { ...run, source: { kind: 'code', code: 'x = 1\n# 说明\n' }, file_id: 'custom:s_1', source_sha256: 'old' };
  const item = { id: 'custom:s_1', kind: 'code', builtin: false, name: '我的', summary: '', params: [], problem: null, sha256: 'new' };
  const html = draw(h(Details, { result: own, selected: null, onSelect() {}, method: item }), { at: '/?view=code&line=2' });
  assert.match(words(html), /我的 文件后来改过，这里是当时运行的那一版 复制 去改 1 x = 1 2 # 说明$/);
  assert.match(html, /href="\/backtest\/write\?file=custom%3As_1"/);
  assert.match(html, /bg-accent\/10"><span aria-hidden="true"[^>]*>2</, 'the line asked for is marked');
  assert.match(tab({ ...own, source_sha256: 'new' }, 'code', { method: item }), /这次运行用的就是这一版/);
});

test('a second run says what was changed and what that did', () => {
  const before = makeRun({ years: 3, seed: 53, fast: 20, slow: 30 });
  const text = words(draw(h(LastRun, { now: run, before, onClose() {} })));
  assert.match(text, /^和上一次比：快线 20 日 → 10 日 收益 [+-][\d.]+% → \+20\.38% 回撤 -[\d.]+% → -18\.92% 夏普 -?[\d.]+ → 0\.39 /);
  const more = { ...before, settings: before.settings.map((item) => ({ ...item, text: `${item.text}?`, default: false })) };
  assert.match(words(draw(h(LastRun, { now: run, before: more, onClose() {} }))), /和上一次比：改了 \d+ 项/);
  const steps = draw(h(TradeSteps, { result: run, selected: 1, onSelect() {}, back() {}, phone: false }));
  assert.match(words(steps), /第 1 笔，共 12 笔.*回到下面/);
  assert.match(steps, /disabled=""[^>]*aria-label="上一笔"|aria-label="上一笔"[^>]*disabled=""/);
});

test('a finished reading is shown as text and called an opinion', () => {
  const say = (view) => draw(h(ReadingPart, { view: { result: null, message: null, ...view }, starting: false, onStart() {} }));
  const html = say({ status: 'completed', result: { source: 'llm', analysis: '**一笔**赚了 <b>大半</b>', lessons: ['只有一笔'], improvements: [] } });
  assert.match(words(html), /^AI 解读 模型的看法，不是事实 一笔赚了 &lt;b&gt;大半&lt;\/b&gt; 要点 只有一笔$/);
  assert.ok(!html.includes('<b>'), 'markup of a model is never markup of the page');
  assert.match(words(say({ status: 'completed', result: { source: 'rules', analysis: '一句' } })), /按规则生成（没有用模型）/);
  assert.match(words(say({ status: 'none' })), /生成 AI 解读/);
  assert.match(words(say({ status: 'pending' })), /正在写，大约半分钟/);
  assert.match(words(say({ status: 'failed', message: '连不上模型' })), /再生成一次 连不上模型/);
  assert.doesNotMatch(tab(STATES.none, 'overview', { snapshot: snapshotOf(STATES.none) }), /AI 解读/, 'nothing to read without trades');
});

test('看数据: a spin-off names its company, the years leave it out, and what is true of every US stock stands last', async () => {
  const { EventsTable } = await import('../src/components/backtest/data/EventsTable.tsx');
  const { QualityList } = await import('../src/components/backtest/data/QualityList.tsx');
  const event = { kind: 'cash', share_ratio: 0, price_factor: 0.998, paid_on: null, checked: true, child: null };
  const events = [
    { ...event, date: '2024-04-02', kind: 'spin_off', text: '分拆：每股约值 35.7125 美元', child: 'GE Vernova', cash_per_share: 35.7125, price_factor: 0.8 },
    { ...event, date: '2024-04-12', text: '每股分红 0.28 美元', cash_per_share: 0.28 },
  ];
  const series = { ticker: 'US:GE', currency: 'USD', dates: ['2024-04-01', '2024-04-02', '2024-04-12'], close: [175.35, 136.5, 154], factor: [1, 1.25, 1.25], share_factor: [1, 1, 1], events };
  const table = words(draw(h(EventsTable, { series, onDay() {} })));
  assert.match(table, /分拆：每股约值 35\.7125 美元 分出 GE Vernova，按收到现金记账/);
  assert.match(table, /2024 \$0\.280? 1 次/);
  assert.doesNotMatch(table, /35\.99/);
  const general = '公司分拆按公司公告整理的表计算（171 家公司，整理于 2026-12-26），表里没有的分拆会被当成下跌。';
  const quality = { ticker: 'US:AAPL', status: 'ok', checked_at: null, checks: [
    { id: 'events', status: 'ok', title: '分红和拆合股', text: `41 次分红，每次都至少有两处来源一致。 ${general}`, dates: [] }, { id: 'scale', status: 'ok', title: '成交量的单位', text: '成交额和成交量对得上。', dates: [] }] };
  const list = words(draw(h(QualityList, { quality, onDay() {} })));
  assert.ok(list.endsWith(general), list);
  assert.equal(list.split(general).length, 2, 'once');
});
