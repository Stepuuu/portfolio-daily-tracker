// Run from the repository root: node --experimental-strip-types --test "dashboard/frontend/tests/*.test.mjs"
// 收益与回撤: the address, the lines and marks of the chart, the sources that add up, the sentence, one day's holdings
// and the daily records, on the fictional answers of tests/fixtures/performance.json.
import assert from 'node:assert/strict';
import { readFileSync, readdirSync } from 'node:fs';
import { dirname, join } from 'node:path';
import test from 'node:test';
import { fileURLToPath } from 'node:url';
import { decNeg, decSum } from '../src/features/ledger/decimal.ts';
import { causesOf, dayEstimates } from '../src/features/performance/estimates.ts';
import { MARKET_NAME, UNEXPLAINED, allEstimatedText, headline, lateDays, sourceEstimates, sourceRows, unexplainedPart } from '../src/features/performance/sources.ts';
import {
  benchmarkSeries, dailyRecords, dayDetails, dayMarks, endsNow, estimatedMonths, flowText, hasDebt, performanceSeries, pointsText, qualityNotes, returnOf, wholeMonth,
} from '../src/features/performance/series.ts';
import { DEFAULT_VIEW, isMonth, monthEnd, monthKey, monthText, periodWords, queryOf, rangeWords, readView, writeView } from '../src/features/performance/view.ts';
import { dayHoldings, holdingEstimates, neighbours, noResultReason, recordDays, recordOf, tradingDay } from '../src/features/performance/holdings.ts';
import { dismissRenameNote, noteRename, renameNoteShown } from '../src/features/performance/renamed.ts';

const HERE = dirname(fileURLToPath(import.meta.url));
const SRC = join(HERE, '..', 'src');
const { performance, benchmark, contribution } = JSON.parse(readFileSync(join(HERE, 'fixtures', 'performance.json'), 'utf8'));

// ------------------------------------------------------------------------------------------ the new name

/** A browser's storage with something in it. */
function storage(entries = {}) {
  const map = new Map(Object.entries(entries));
  return { get length() { return map.size; }, key: (index) => [...map.keys()][index] ?? null, getItem: (key) => map.get(key) ?? null, setItem: (key, value) => map.set(key, String(value)) };
}

test('only a browser an earlier version was used in is told about the new name, and once', () => {
  const fresh = storage({ 'other.app': '1' });
  noteRename(fresh);
  fresh.setItem('pdt.theme', 'dark');      // what this version stores later says nothing about the past
  noteRename(fresh);
  assert.equal(renameNoteShown(fresh), false);
  const old = storage({ 'pdt.entry.account': '长期账户' });
  noteRename(old);
  assert.equal(renameNoteShown(old), true);
  dismissRenameNote(old);
  noteRename(old);
  assert.equal(renameNoteShown(old), false);
  const workbench = storage({ 'portfolio-research-draft-v1': '{}' });
  noteRename(workbench);
  assert.equal(renameNoteShown(workbench), true, 'the workbench kept its draft under a name of its own');
  const refuses = { length: 1, key: () => 'pdt.theme', getItem: () => { throw new Error('no storage'); }, setItem: () => { throw new Error('no storage'); } };
  for (const store of [refuses, null]) {
    noteRename(store);
    dismissRenameNote(store);
    assert.equal(renameNoteShown(store), false);
  }
});

// ---------------------------------------------------------------------------------------------- the address

const read = (text) => readView(new URLSearchParams(text));
const write = (text, change) => writeView(new URLSearchParams(text), change).toString();

test('the address holds the period, the account, the index and the day, and reads back the same', () => {
  assert.deepEqual(read(''), DEFAULT_VIEW);
  assert.deepEqual([DEFAULT_VIEW.range, DEFAULT_VIEW.bench], ['ytd', 'IDX:000300']);
  const view = { range: '2026-11', account: '长持账户', bench: 'IDX:HSI', date: '2026-11-28', chart: 'assets' };
  const address = write('', view);
  assert.deepEqual(read(address), view);
  assert.equal(decodeURIComponent(address), 'range=2026-11&account=长持账户&bench=HSI&date=2026-11-28&chart=assets');
  assert.deepEqual(read(write(address, { bench: 'none' })), { ...view, bench: 'none' });
});

test('defaults leave the address, other parameters stay, and nonsense reads as the default', () => {
  assert.equal(write('range=3m&date=2026-11-28&x=1', { range: 'ytd', date: null }), 'x=1');
  assert.equal(write('range=3m', { account: '长持账户' }), `range=3m&account=${encodeURIComponent('长持账户')}`, 'a change keeps the rest');
  assert.deepEqual(read('range=2w&bench=NDX&date=2026-13-40&chart=pie&account='), DEFAULT_VIEW);
  assert.equal(read('range=2026-13').range, 'ytd');
});

test('a month asks for its first to its last day; the server\'s ranges go as they are', () => {
  assert.deepEqual(queryOf({ range: '2026-02', account: null }), { from: '2026-02-01', to: '2026-02-28' });
  assert.equal(monthEnd('2028-02'), '2028-02-29');
  assert.deepEqual(queryOf({ range: '3m', account: '波段账户' }), { range: '3m', account: '波段账户' });
  assert.equal(monthKey(2026, 3), '2026-03');
  assert.ok(isMonth('2026-03') && !isMonth('ytd') && !isMonth('2026-3'));
  assert.deepEqual(['ytd', '3m', 'all', '2026-03'].map(rangeWords), ['今年', '近 3 个月', '有记录以来', '2026 年 3 月']);
  assert.equal(monthText('2026-11'), '2026 年 11 月');
});

// ---------------------------------------------------------------------------------------------- the chart

test('the lines are the API\'s own figures: positions as numbers, texts from the strings', () => {
  const { points } = performance;
  const series = performanceSeries(points);
  assert.deepEqual(series.dates, points.map((point) => point.date));
  assert.equal(series.returns.display[0], '0.00%');
  assert.equal(series.returns.display.at(-1), '-2.13%');
  assert.ok(Math.abs(series.returns.values.at(-1) - Number(performance.summary.twr.value)) < 1e-9);
  assert.equal(series.drawdown.display.at(-1), '-2.68%');
  assert.equal(series.value.display.at(-1), '¥310,741.79');
  assert.equal(series.contributed.display.at(-1), '¥315,000.00');
  assert.equal(returnOf('0.9786981812'), '-0.0213018188', 'exactly');
  assert.equal(returnOf(null), null);
});

test('an unknown day breaks the line and is said to be unavailable', () => {
  const points = structuredClone(performance.points.slice(0, 3));
  Object.assign(points[1], { index: null, return: null, pnl: null, drawdown: null });
  const series = performanceSeries(points);
  assert.equal(series.returns.values[1], null);
  assert.equal(series.returns.display[1], '不可用');
  assert.deepEqual(dayDetails(points[1], false).map((row) => row.value), ['不可用', '不可用']);
});

test('a deposit is a mark and moves 累计净投入, not the return', () => {
  const day = (date, extra) => ({ date, source_date: date, estimated: false, sessions: 1, drawdown: '0', pnl: '0', return: '0', flow: '0', index: '1.05', ...extra });
  const points = [
    day('2026-11-02', { value: '105000', contributed: '100000' }),
    day('2026-11-03', { value: '165000', contributed: '160000', flow: '60000' }),
    day('2026-11-04', { value: '145000', contributed: '140000', flow: '-20000.50', estimated: true }),
  ];
  const series = performanceSeries(points);
  assert.deepEqual(new Set(series.returns.values).size, 1, 'the return line stays level');
  assert.deepEqual(series.contributed.values, [100000, 160000, 140000]);
  assert.deepEqual(dayMarks(points), [
    { index: 1, kind: 'flow', label: '入金 ¥60,000.00' },
    { index: 2, kind: 'flow', label: '出金 ¥20,000.50' },
    { index: 2, kind: 'estimated', label: '含估算' },
  ]);
  assert.equal(flowText('0.00'), null);
  assert.equal(flowText(null), null);
});

test('a day not known to be an estimate gets no mark; a moved row names its real day; missed sessions are counted', () => {
  const marks = dayMarks(performance.points).filter((mark) => mark.kind === 'estimated').map((mark) => performance.points[mark.index].date);
  assert.deepEqual(marks, performance.quality.estimated_days);
  const moved = performance.points.find((point) => point.source_date !== point.date);
  assert.deepEqual(dayDetails(moved, false).find((row) => row.label === '记录日期')?.value, moved.source_date);
  const long = performance.points.find((point) => point.sessions > 1);
  assert.equal(dayDetails(long, false).at(-1).value, `${long.sessions} 天`);
  assert.equal(dayDetails(performance.points[0], true).length, 1, 'the base row has no result of its own');
});

test('the index lies on the portfolio\'s own days, and not at all when the two are about different periods', () => {
  const index = benchmarkSeries(benchmark, performance.points);
  assert.equal(index.display[0], '0.00%');
  assert.equal(index.display.at(-1), '+1.01%');
  assert.equal(benchmarkSeries(benchmark, performance.points.slice(3)), null);
  assert.equal(benchmarkSeries({ ...benchmark, points: [], reason: '没有响应' }, performance.points), null);
  assert.equal(benchmarkSeries(undefined, performance.points), null);
  const short = benchmarkSeries({ ...benchmark, points: benchmark.points.slice(0, -1) }, performance.points);
  assert.equal(short.values.at(-1), null, 'never extended past its last day');
  assert.equal(pointsText(benchmark.excess), '-3.14');
});

test('what the records lack is said, for the days of the period only', () => {
  assert.deepEqual(qualityNotes(performance), [
    '缺 1 个交易日的记录（2026-11-19），那几天的结果并在后一条里', '1 天记下的资金进出有误，已按累计净投入重算', '1 天含估算',
  ]);
  const december = { ...performance, range: { key: 'custom', from: '2026-12-16', to: '2026-12-23', base_date: '2026-12-15' } };
  assert.deepEqual(qualityNotes(december), []);
});

test('debt is a positive figure; zero and unknown are not debt', () => {
  assert.deepEqual(['30318.76', '0', '0.00', null].map(hasDebt), [true, false, false, false]);
});

// ---------------------------------------------------------------------------------------------- the sources

const sum = (rows) => decSum(rows.filter((row) => !row.indent).map((row) => row.amount));
const cents = (value) => decSum([value]);

test('the rows add up to the result in every grouping, open or closed, and end with 基金, 其他 and the uncovered part', () => {
  for (const by of ['holding', 'account', 'market']) {
    for (const open of [false, true]) {
      const rows = sourceRows(contribution, { by, all: open, other: open });
      assert.equal(sum(rows), cents(contribution.total), `${by} ${open}`);
      assert.deepEqual(rows.filter((row) => !row.indent).slice(-3).map((row) => row.label), ['基金', '其他', '2026-11-12 以前（没有持仓记录）']);
      const parts = rows.filter((row) => row.key.startsWith('other:'));
      if (open) assert.equal(decSum(parts.map((row) => row.amount)), cents(contribution.other.total));
      else assert.equal(parts.length, 0);
    }
  }
  assert.deepEqual(sourceRows(contribution, { by: 'market' }).slice(0, 3).map((row) => row.label), [MARKET_NAME.US, MARKET_NAME.HK, MARKET_NAME.CN]);
});

/** `count` fictional holdings from -count/2 on, in steps of 1000. */
const many = (count, shift = 0) => {
  const rows = Array.from({ length: count }, (_, i) => ({
    ...contribution.rows[0], key: `长持账户|SHA:DEMO${i}`, ticker: `SHA:DEMO${i}`, name: `示例${i}`, pnl: `${(i - count / 2) * 1000 + shift}.10`.replace('--', '-'),
  }));
  const total = decSum([...rows.map((row) => row.pnl), contribution.fund.pnl, contribution.other.total]);
  return { ...contribution, rows, total, uncovered: null };
};

test('ten stocks stand in the closed list, the largest of either sign, and the rest is one row that opens', () => {
  const data = many(24, -200);
  const closed = sourceRows(data, { by: 'holding' });
  assert.equal(sum(closed), cents(data.total));
  const stocks = closed.filter((row) => row.ticker);
  assert.equal(stocks.length, 10);
  assert.deepEqual([stocks[0].label, stocks[9].label], ['示例0', '示例23'], 'worst first, best last');
  assert.deepEqual([closed[10].opens, closed[10].label], ['rest', '展开全部（其余 14 项）']);
  const open = sourceRows(data, { by: 'holding', all: true });
  assert.equal(open.filter((row) => row.ticker).length, 24);
  assert.equal(sum(open), cents(data.total));
  assert.equal(decSum(open.filter((row) => row.indent).map((row) => row.amount)), open.find((row) => row.opens === 'rest').amount);
});

test('after a gain the best stand first; the best one is in the list however small, and nothing larger is left out', () => {
  const gain = many(24, 60000);
  assert.equal(sourceRows(gain, { by: 'holding' })[0].label, '示例23');
  const losses = many(24, -11500);
  const shown = sourceRows(losses, { by: 'holding' }).filter((row) => row.ticker);
  assert.deepEqual([shown.length, shown[0].label, shown[9].label], [10, '示例0', '示例23']);
  assert.deepEqual(shown.slice(0, 9).map((row) => row.label), Array.from({ length: 9 }, (_, i) => `示例${i}`));
  assert.equal(sourceRows(many(11), { by: 'holding' }).filter((row) => row.ticker).length, 11, 'no row for a rest of one');
});

test('a row says whose it is, whether it was sold, and whether it is an estimate', () => {
  const rows = sourceRows(contribution, { by: 'holding' });
  assert.equal(rows.find((row) => row.ticker === 'SHE:309999').sub, '长持账户 · 已清仓 · 含估算');
  assert.equal(rows.find((row) => row.ticker === 'SHA:DEMOR').sub, '长持账户');
  const one = sourceRows(contribution, { by: 'holding', oneAccount: true });
  assert.equal(one.find((row) => row.ticker === 'SHE:309999').sub, '已清仓 · 含估算');
  assert.equal(one.find((row) => row.ticker === 'SHA:DEMOR').sub, undefined);
  assert.deepEqual(sourceEstimates(contribution), {
    lines: ['含估算 1 只：账本以前的买卖按快照价估算，没有手续费'], details: [{ reason: '账本开始前的买卖按当日快照价估算', names: ['示例医药'] }],
  });
  assert.deepEqual(sourceEstimates({ ...contribution, rows: contribution.rows.filter((row) => !row.estimated) }), { lines: [], details: [] });
});

const LEDGER = '账本开始记账以前的买卖按快照价估算，不含手续费';
const AT_ENDS = '区间起止日的价格取自保存快照时的行情，没有核对收盘价';
/** The rows of the fixture, all estimates, each with the minute of its own quote in the full text. */
const everyRow = (reasons = [LEDGER, AT_ENDS]) => ({
  ...contribution,
  rows: contribution.rows.map((row, index) => ({
    ...row, estimated: true, estimated_reason: reasons.join('；'), estimated_detail: `${LEDGER}；区间终点的价格或汇率是估算：行情时间 12-23 15:0${index}（北京时间）`,
  })),
});

test('when every stock is an estimate the panel says it once and no row repeats it', () => {
  const data = everyRow();
  assert.equal(allEstimatedText(data), '每只股票的金额都含估算');
  assert.equal(allEstimatedText({ ...data, fund: { pnl: '1', estimated: true } }), '每只股票和基金的金额都含估算');
  assert.equal(allEstimatedText(contribution), null);
  assert.equal(allEstimatedText({ ...data, rows: data.rows.slice(0, 1) }), null, 'one row says it itself');
  const rows = sourceRows({ ...data, fund: { ...data.fund, estimated: true } }, { by: 'holding', all: true, other: true });
  assert.ok(rows.every((row) => !row.sub?.includes('含估算')));
  assert.equal(rows.find((row) => row.ticker === 'SHE:309999').sub, '长持账户 · 已清仓', 'a status stays');
});

test('the reasons are at most two lines by cause, however many quotes stand behind them', () => {
  const { lines, details } = sourceEstimates(everyRow());
  assert.deepEqual(lines, ['账本以前的买卖按快照价估算，没有手续费', '期初或期末的价格取自保存快照时的行情，不是交易所公布的收盘价']);
  assert.equal(details.length, contribution.rows.length, 'every quote time is behind 详情');
  assert.match(details[0].reason, /行情时间 12-23 15:0\d/);
  // Without the short texts (an older server) the times are read out of the reasons themselves.
  const older = everyRow();
  older.rows = older.rows.map(({ estimated_detail: reason, ...row }) => ({ ...row, estimated_reason: reason }));
  assert.equal(sourceEstimates(older).lines.length, 2);
  // Six causes are still two lines.
  const many = everyRow();
  const causes = [LEDGER, AT_ENDS, '区间起止日的汇率未经核实', '有数量变化和账本的买卖对不上，待核对', '示例原因甲', '示例原因乙'];
  many.rows = many.rows.map((row, index) => ({ ...row, estimated_reason: causes[index % causes.length] }));
  assert.equal(sourceEstimates(many).lines.length, 2);
  assert.match(sourceEstimates(many).lines[1], /^\d 只股票有别的原因，见详情$/);
  for (const line of [...lines, ...sourceEstimates(many).lines]) assert.doesNotMatch(line, /\d{2}:\d{2}|。$/);
});

test('the causes in a reason: when the quote was taken decides what the price is', () => {
  const cause = (reason, ticker = 'SHA:DEMO', session = '2026-12-22') => causesOf(reason, { ticker, day: '2026-12-22', session }).map((item) => item.cause.key);
  assert.deepEqual(cause('行情时间 12-22 15:01（北京时间）'), ['after']);
  assert.deepEqual(cause('行情时间 12-22 14:59（北京时间）'), ['quote']);
  assert.deepEqual(cause('行情时间 12-21 15:01（北京时间）'), ['earlier'], 'no new price that day');
  assert.deepEqual(cause('行情时间 12-22 15:30（北京时间）', 'HKG:DEMO'), ['quote'], 'Hong Kong closes at 16:00');
  assert.deepEqual(cause('行情时间 12-22 05:00（北京时间）', 'NYSE:DEMO'), ['after'], '16:00 in New York');
  assert.deepEqual(cause('沿用快照 12-21 16:40（北京时间）'), ['carried']);
  assert.deepEqual(cause('行情时间 12-22 16:08（北京时间）；汇率 HKD/CNY：行情时间 12-22 16:33（北京时间）', 'HKG:DEMO'), ['after'], 'the price is said, not also its rate');
  assert.deepEqual(cause('汇率 USD/CNY：行情时间 12-22 16:33（北京时间）', 'NYSE:DEMO'), ['rate']);
  // A reason nobody has seen yet keeps its own words, without its minute.
  assert.deepEqual(causesOf('示例的新原因（行情时间 12-22 09:31（北京时间））', { ticker: 'SHA:DEMO', day: '2026-12-22' }).map((item) => /\d{2}:\d{2}/.test(item.cause.text)), [false]);
});

test('what is not explained is named in the closed list when it is large, and only then', () => {
  assert.equal(unexplainedPart(contribution), null, 'cents and a small share stay behind the row');
  assert.equal(sourceRows(contribution, { by: 'holding' }).find((row) => row.key === 'other').sub, '现金汇率、分红和费用、未能解释');
  const other = (unexplained, cash_fx = '-88.41', dividends_fees = '-26.75') => ({
    ...contribution, other: { total: decSum([unexplained, cash_fx, dividends_fees]), cash_fx, dividends_fees, unexplained },
  });
  assert.equal(unexplainedPart(other('115.16')), '115.16', 'as large as the rest of 其他');
  assert.equal(unexplainedPart(other('115.15')), null);
  // The rows are 21,229.11 together without their signs: 1% of it is 212.2911.
  const large = ['-9000', '9000'];
  assert.equal(unexplainedPart(other('-212.30', ...large)), '-212.30');
  assert.equal(unexplainedPart(other('-212.29', ...large)), null);
  assert.equal(unexplainedPart(other('0.40', '0', '0')), null, 'rounding is not a finding');
  const closed = sourceRows(other('-1200.5'), { by: 'holding' });
  assert.equal(closed.find((row) => row.key === 'other').sub, '其中未能解释 -¥1,200.50');
  assert.equal(sourceRows(other('-1200.5'), { by: 'holding', other: true }).find((row) => row.key === 'other').sub, undefined, 'the open row lists its parts');
  assert.match(UNEXPLAINED, /账本以前/);
});

test('a stock without a name is its code, also when the ticker came as its name', () => {
  const rows = contribution.rows.map((row) => (row.ticker === 'SHA:609999' ? { ...row, name: row.ticker } : row));
  assert.equal(sourceRows({ ...contribution, rows }, { by: 'holding' }).find((row) => row.ticker === 'SHA:609999').label, '609999');
  // One account knows the name.
  const both = [...rows, { ...contribution.rows.find((row) => row.ticker === 'SHA:609999'), account: '长持账户', key: '长持账户|SHA:609999' }];
  assert.equal(sourceRows({ ...contribution, rows: both }, { by: 'holding' }).find((row) => row.ticker === 'SHA:609999').label, '示例科技');
});

test("a day's prices are one line, and only the rows that differ carry a mark", () => {
  const row = (key, estimated) => ({ key, ticker: `SHA:DEMO${key}`, name: `示例${key}`, estimated });
  const after = (minute) => `行情时间 12-22 15:0${minute}（北京时间）`;
  const same = dayEstimates([row('1', after(1)), row('2', after(2)), row('3', after(3))], [], '2026-12-22');
  assert.deepEqual(same.lines, ['价格取自收盘后的行情，不是交易所公布的最终价']);
  assert.equal(same.marks.size, 0);
  assert.equal(same.details.length, 3);
  const one = dayEstimates([row('1', after(1)), row('2', after(1)), row('3', '沿用快照 12-21 16:40（北京时间）')], [], '2026-12-22');
  assert.deepEqual(one.lines, ['2 只的价格取自收盘后的行情，不是交易所公布的最终价；另有 1 只不同，表里已标出']);
  assert.deepEqual([...one.marks], [['3', { label: '沿用旧价', title: '沿用快照 12-21 16:40（北京时间）' }]]);
  const plain = dayEstimates([row('1', null), row('2', null), row('3', after(1))], [], '2026-12-22');
  assert.deepEqual(plain.lines, ['1 只的数字含估算，表里已标出']);
  assert.deepEqual([...plain.marks.keys()], ['3']);
  assert.deepEqual(dayEstimates([row('1', null)], [], '2026-12-22').lines, []);
  const rate = dayEstimates([row('1', null)], ['汇率 USD/CNY：行情时间 12-22 16:33（北京时间）'], '2026-12-22');
  assert.deepEqual(rate.lines, ['汇率取自保存快照时的行情，未经核实']);
  // The day's own list repeats what a row says about its rate: once is enough.
  const [HKD, USD] = ['HKD', 'USD'].map((name) => `汇率 ${name}/CNY：行情时间 12-22 16:33（北京时间）`);
  const both = dayEstimates([row('1', `${after(1)}；${HKD}`), row('2', after(1))], [HKD, USD], '2026-12-22');
  assert.deepEqual(both.details.map(({ reason }) => reason), [`${after(1)}；${HKD}`, after(1), USD]);
});

test('a month whose days are all estimates says so once', () => {
  const day = (date, estimated) => ({ date, estimated });
  assert.deepEqual([...estimatedMonths([
    day('2026-12-22', true), day('2026-12-21', true), day('2026-11-30', true), day('2026-11-27', false), day('2026-10-30', true),
    day('2026-09-30', true), day('2026-09-29', null)])], ['2026-12']);
});

test('an estimated snapshot whose reasons are unknown still says that it is one', () => {
  const position = { ticker: 'SHA:DEMO', name: '示例', currency: 'CNY', quantity: 100, current_price: 10, market_value_cny: 1000 };
  const snapshot = (summary) => ({ date: '2026-12-22', summary, groups: { 长持账户: { positions: [position] } } });
  const estimates = (day) => holdingEstimates(day, dayHoldings(day, undefined, null));
  assert.deepEqual(estimates(snapshot({ estimated: false })).lines, []);
  assert.deepEqual(estimates(snapshot({ estimated: true })).lines, ['这一天的快照含估算，没有写明是哪一项']);
});

test('a period without any snapshot is one row, and still adds up', () => {
  const data = { ...contribution, rows: [], total: '-812.5', uncovered: { amount: '-812.50', until: '2026-01-30', reason: '没有持仓快照' }, reason: '没有持仓快照' };
  const rows = sourceRows(data, { by: 'holding' });
  assert.deepEqual(rows.map((row) => [row.label, row.amount]), [['2026-01-30 以前（没有持仓快照）', '-812.50']]);
  assert.equal(sum(rows), '-812.5');
});

test('a stock held in two accounts is one row with what each account made', () => {
  const twice = { ...contribution, rows: [...contribution.rows, { ...contribution.rows[4], key: '长持账户|NASDAQ:DEMOB', account: '长持账户', pnl: '-571.48' }] };
  const rows = sourceRows(twice, { by: 'holding' }).filter((row) => row.ticker === 'NASDAQ:DEMOB');
  assert.deepEqual(rows.map((row) => [row.amount, row.sub]), [['-10000', '波段账户 -¥9,428.52，长持账户 -¥571.48']]);
  assert.equal(sum(sourceRows(twice, { by: 'holding' })), decSum([contribution.total, '-571.48']));
});

test('days at the end without a holdings snapshot are a row of their own, not something unexplained', () => {
  const last = performance.points.at(-1);
  const before = performance.points.at(-3);
  // The last two days have a record, and the snapshots end the day before them.
  const cut = { ...performance, range: { ...performance.range, from: contribution.from, to: contribution.to }, exposure: { ...performance.exposure, as_of: before.source_date } };
  const late = lateDays(cut, contribution);
  assert.deepEqual([late.from, late.to], [performance.points.at(-2).source_date, last.source_date]);
  assert.equal(late.amount, decSum([performance.points.at(-2).pnl, last.pnl]));
  const rows = sourceRows(contribution, { by: 'holding', other: true, late });
  assert.equal(sum(rows), cents(contribution.total), 'and everything still adds up');
  assert.equal(rows.at(-1).label, `${late.from} 至 ${late.to} 没有持仓快照`);
  assert.equal(rows.find((row) => row.key === 'other:rest').amount, decSum([contribution.other.unexplained, decNeg(late.amount)]));
  // Only for the same period, and only when there are such days.
  assert.equal(lateDays(performance, contribution), null);
  assert.equal(lateDays({ ...cut, range: { ...cut.range, from: '2026-12-01' } }, contribution), null);
  assert.equal(lateDays(undefined, contribution), null);
});

test('no record of holdings yet, and only this day without a snapshot, are told apart', () => {
  const label = (reason) => sourceRows({ ...contribution, uncovered: { ...contribution.uncovered, reason } }, { by: 'holding' }).at(-1).label;
  assert.equal(label('这一天以前没有持仓记录'), '2026-11-12 以前（没有持仓记录）');
  assert.equal(label('起点那天没有持仓快照'), '2026-11-12 以前（没有持仓快照）');
});

// ---------------------------------------------------------------------------------------------- the sentence

const words = (data, period = '今年') => headline(data, period)?.map((part) => (part.kind === 'text' ? part.text : part.kind === 'stock' ? part.name : part.bare ? part.value.replace('-', '') : part.value)).join('') ?? null;

test('the sentence names the result, at most three stocks as its cause, the best one, and says what is estimated', () => {
  assert.equal(words(contribution),
    '今年亏损 6708.39，主要来自 Example Networks Holdings、示例医药、示例能源（合计 -14810.44）；赚得最多的是 Example Devices（3567.77）。示例医药的金额含估算。');
  const parts = headline(contribution, '今年');
  assert.deepEqual(parts.filter((part) => part.kind === 'stock').map((part) => part.ticker), ['NASDAQ:DEMOB', 'SHE:309999', 'HKG:DEMOH', 'NASDAQ:DEMOA']);
});

test('after a gain it is the other way round; one cause has no 合计; nothing on the other side is not mentioned', () => {
  const [a, , , b] = contribution.rows;
  const gain = { ...contribution, total: '5886.17', rows: [a, { ...b, pnl: '3567.77' }], uncovered: null };
  assert.equal(words(gain, '近 3 个月'), '近 3 个月盈利 5886.17，主要来自 Example Devices、示例红利（合计 5886.17）。');
  assert.equal(words({ ...gain, rows: [a], total: '2318.40' }), '今年盈利 2318.40，主要来自 示例红利（2318.4）。');
  assert.equal(words({ ...gain, total: '0', rows: [a, { ...contribution.rows[1] }] }), '今年不赚不亏，亏得最多的是 示例能源（-1476.92）；赚得最多的是 示例红利（2318.4）。');
});

test('a large part before the first snapshot is said first; a small one, or one that went the other way, is left to the list', () => {
  const data = { ...contribution, uncovered: { ...contribution.uncovered, amount: '-3000.00' } };
  assert.match(words(data), /^今年亏损 6708\.39，其中 -3000\.00 发生在 2026-11-12 以前，没有持仓记录；之后主要来自 Example Networks Holdings、/);
  assert.doesNotMatch(words({ ...data, uncovered: { ...data.uncovered, amount: '-900.00' } }), /以前/);
  assert.doesNotMatch(words(contribution), /以前/);
});

test('when the time after the uncovered part went the other way, it gets its own result and its own causes', () => {
  const [a, b, c, d] = contribution.rows;
  // 65,557.53 lost, of which 74,913.85 before the first snapshot: 9,356.32 was made after it.
  const data = {
    ...contribution, total: '-65557.53', uncovered: { ...contribution.uncovered, amount: '-74913.85' },
    rows: [{ ...a, pnl: '21000.00' }, { ...b, pnl: '-9000.00' }, { ...c, pnl: '-3000.00', estimated: false }, { ...d, pnl: '356.32' }],
    fund: { pnl: '0', estimated: false }, other: { total: '0', cash_fx: '0', dividends_fees: '0', unexplained: '0' },
  };
  assert.equal(words(data, '2026 年 3 月'),
    '2026 年 3 月亏损 65557.53，其中 -74913.85 发生在 2026-11-12 以前，没有持仓记录；之后盈利 9356.32，主要来自 示例红利（21000）；亏得最多的是 示例能源（-9000）。');
  const level = { ...data, total: data.uncovered.amount, rows: [{ ...a, pnl: '9000.00' }, { ...b, pnl: '-9000.00' }] };
  assert.match(words(level), /；之后不赚不亏，亏得最多的是 示例能源（-9000）；赚得最多的是 示例红利（9000）。$/);
});

test('主要来自 is said of the fund, currencies or an unexplained rest too, and only of what made at least half of the result', () => {
  const [a, b] = contribution.rows;
  const none = { total: '0', cash_fx: '0', dividends_fees: '0', unexplained: '0' };
  const base = { ...contribution, uncovered: null, fund: { pnl: '0', estimated: false }, other: none };
  assert.equal(words({ ...base, total: '20500', rows: [{ ...a, pnl: '500' }], fund: { pnl: '20000', estimated: false } }),
    '今年盈利 20500，主要来自 基金（20000）。');
  assert.equal(words({ ...base, total: '4600', rows: [{ ...a, pnl: '400' }], fund: { pnl: '100', estimated: false }, other: { ...none, total: '4100', unexplained: '4100' } }),
    '今年盈利 4600，主要来自 未能解释的差额（4100）。');
  // Five equal gains: the three largest are 3/5 of the result. Twelve: a quarter, so none of them is called the cause.
  const equal = (count) => ({ ...base, total: String(count * 100), rows: Array.from({ length: count }, (_, i) => ({ ...a, key: `k${i}`, ticker: `SHA:DEMO${i}`, name: `示例${i}`, pnl: '100' })) });
  assert.match(words(equal(5)), /主要来自 示例0、示例1、示例2（合计 300）/);
  const many = words({ ...equal(12), total: '1500', fund: { pnl: '300', estimated: false } });
  assert.doesNotMatch(many, /主要来自/);
  assert.match(many, /^今年盈利 1500，其中股票合计 1200，基金 300；赚得最多的是 示例/);
  // The parts that are no stock's never outrank a loss they had no part in.
  assert.match(words({ ...base, total: '-9000', rows: [{ ...b, pnl: '-9500' }], fund: { pnl: '500', estimated: false } }), /^今年亏损 9000，主要来自 示例能源（-9500）。$/);
});

test('the period is named by its first record when the records do not reach back to its start', () => {
  const range = (from, base) => ({ key: 'custom', from, to: '2026-12-23', base_date: base });
  assert.equal(periodWords('1y', range('2026-03-13', '2026-03-13')), '从 2026-03-13 有记录以来');
  assert.equal(periodWords('ytd', range('2026-03-13', '2026-03-13')), '从 2026-03-13 有记录以来');
  assert.equal(periodWords('2026-03', range('2026-03-13', '2026-03-13')), '2026 年 3 月（2026-03-13 起才有记录）');
  // The base is the last record before the period: it is covered.
  assert.equal(periodWords('ytd', range('2027-01-01', '2026-12-31')), '今年');
  assert.equal(periodWords('all', range('2026-03-13', '2026-03-13')), '有记录以来');
  assert.equal(periodWords('ytd', undefined), '今年');
});

test('the same stock in two accounts is one cause', () => {
  const twice = { ...contribution, rows: [...contribution.rows, { ...contribution.rows[4], key: '长持账户|NASDAQ:DEMOB', account: '长持账户', pnl: '-571.48' }] };
  const named = headline(twice, '今年').filter((part) => part.kind === 'stock').map((part) => part.ticker);
  assert.equal(new Set(named).size, named.length);
  assert.match(words(twice), /合计 -15381\.92/);
});

test('without a contribution, or without a reason to name one, the sentence says nothing', () => {
  assert.equal(headline(undefined, '今年'), null);
  assert.equal(headline({ ...contribution, total: null }, '今年'), null);
  assert.equal(headline({ ...contribution, rows: [], reason: '没有持仓快照' }, '今年'), null);
});

// ---------------------------------------------------------------------------------------------- one day

const position = (ticker, value, extra = {}) => ({
  ticker, name: `名 ${ticker}`, quantity: 100, current_price: 10, currency: 'CNY', market_value_cny: value, weight_in_group: 12.5, profit_cny: 9999.99, ...extra,
});
const snapshot = {
  date: '2026-11-28', summary: {},
  groups: { 长持账户: { positions: [position('SHA:DEMOR', 1000), position('HKG:700', 3000)], fund: 0 }, 波段账户: { positions: [position('SHA:609999', 500)] } },
};
const dayResult = {
  ...contribution, uncovered: null,
  rows: [
    { ...contribution.rows[0], pnl: '12.30' },
    { ...contribution.rows[1], key: '长持账户|HKG:00700', ticker: 'HKG:00700', pnl: '-45.60' },
    { ...contribution.rows[2], pnl: '-7.80', still_held: false },
  ],
};

test('a day lists its holdings by account, largest first, each with that day\'s result, then what was sold out', () => {
  const rows = dayHoldings(snapshot, dayResult, null);
  assert.deepEqual(rows.map((row) => [row.account, row.ticker, row.quantity, row.pnl]), [
    ['长持账户', 'HKG:700', 100, '-45.60'], ['长持账户', 'SHA:DEMOR', 100, '12.30'], ['长持账户', 'SHE:309999', null, '-7.80'], ['波段账户', 'SHA:609999', 100, null],
  ]);
  assert.deepEqual(dayHoldings(snapshot, dayResult, '波段账户').map((row) => row.ticker), ['SHA:609999']);
});

test('without the snapshot before it the day has no result per holding, and never the total profit instead', () => {
  const uncovered = { ...dayResult, uncovered: { amount: '-41.10', until: '2026-11-28', reason: '没有持仓快照' } };
  const rows = dayHoldings(snapshot, uncovered, null);
  assert.ok(rows.length === 3 && rows.every((row) => row.pnl === null));
  assert.ok(!JSON.stringify(rows).includes('9999.99'));
  assert.match(noResultReason(uncovered), /没有持仓快照/);
  assert.equal(noResultReason({ ...dayResult, reason: '账本读取失败' }), '账本读取失败');
  assert.equal(noResultReason(dayResult), null);
  assert.ok(dayHoldings(snapshot, undefined, null).every((row) => row.pnl === null), 'not read yet');
});

test('a holding\'s weight is of the holdings and the fund, as in 账户对比; without that sum it is not known', () => {
  const weights = (group) => dayHoldings({ ...snapshot, groups: { 长持账户: { ...snapshot.groups.长持账户, ...group } } }, dayResult, null).map((row) => row.weight);
  assert.deepEqual(weights({ positions_value: 4000, fund: 1000 }), [0.6, 0.2, null]);
  assert.deepEqual(weights({}), [null, null, null]);
});

test('a weekend record is shown as the Friday it stands for', () => {
  assert.deepEqual(['2026-11-28', '2026-11-29', '2026-11-27', '2026-11-30'].map(tradingDay), ['2026-11-27', '2026-11-27', '2026-11-27', '2026-11-30']);
});

test('only a period that ends with the newest record is compared with 今日', () => {
  assert.equal(endsNow(performance), true);
  const month = (key, last) => ({ ...performance, range: { key: 'custom', from: `${key}-01`, to: monthEnd(key), base_date: null }, as_of: last });
  assert.equal(endsNow(month('2026-11', '2026-11-30')), false);
  assert.equal(endsNow(month('2026-12', '2026-12-23')), true);
});

test('the day before and after, among the recorded days only', () => {
  const days = ['2026-11-30', '2026-11-28', '2026-11-26'];
  assert.deepEqual(neighbours(days, '2026-11-28'), { at: '2026-11-28', earlier: '2026-11-26', later: '2026-11-30' });
  assert.deepEqual(neighbours(days, '2026-11-29'), { at: null, earlier: '2026-11-28', later: '2026-11-30' });
  assert.deepEqual(neighbours(days, '2026-11-30'), { at: '2026-11-30', earlier: '2026-11-28', later: null });
  assert.deepEqual(neighbours(days, '2026-11-01'), { at: null, earlier: null, later: '2026-11-26' });
  assert.deepEqual(neighbours([], '2026-11-01'), { at: null, earlier: null, later: null });
});

test('a Friday whose record a weekend one replaced is that weekend record', () => {
  const days = recordDays(['2026-12-07', '2026-12-05', '2026-12-04', '2026-12-03', '2026-11-29', '2026-11-28', '2026-11-27', '2026-11-20']);
  assert.deepEqual(days, ['2026-12-07', '2026-12-05', '2026-12-03', '2026-11-29', '2026-11-20']);
  assert.deepEqual(['2026-12-04', '2026-12-05', '2026-11-27', '2026-11-20', '2026-12-02'].map((day) => recordOf(days, day)),
    ['2026-12-05', '2026-12-05', '2026-11-29', '2026-11-20', '2026-12-02']);
  assert.equal(neighbours(days, '2026-12-07').earlier, '2026-12-05');
  assert.equal(neighbours(days, '2026-12-05').earlier, '2026-12-03');
});

// ---------------------------------------------------------------------------------------------- the records

test('the records are the days of the period, newest first; the base row only when it is the first record', () => {
  assert.equal(dailyRecords(performance).length, performance.points.length);
  assert.equal(dailyRecords(performance)[0].date, '2026-12-23');
  const later = { ...performance, first_date: '2025-01-02' };
  assert.equal(dailyRecords(later).at(-1).date, '2026-10-29');
});

test('a month shows its own result only when all of it is in the period', () => {
  const from = (start) => ({ ...performance, range: { ...performance.range, from: start } });
  assert.equal(wholeMonth('2026-11', from('2026-11-23')), false);
  assert.equal(wholeMonth('2026-12', from('2026-11-23')), true);
  assert.equal(wholeMonth('2026-11', from('2026-11-01')), true);
});

// ---------------------------------------------------------------------------------------------- house rules

test('every figure of the page is the API\'s: no unmarked conversion, rounding or second formatter', () => {
  const files = [
    ...['components', 'features'].flatMap((dir) => readdirSync(join(SRC, dir, 'performance')).map((name) => [dir, 'performance', name])),
    ['pages', 'PortfolioTracker.tsx'], ['services', 'performance.ts'], ['services', 'tracker.ts'], ['lib', 'trackerFormat.ts'],
  ];
  const offenders = [];
  for (const parts of files) {
    const lines = readFileSync(join(SRC, ...parts), 'utf8').split('\n');
    lines.forEach((line, index) => {
      if (/^\s*(\/\/|\*|\/\*)/.test(line)) return;
      const risky = /\bparseFloat\(|\.toFixed\(|\.toPrecision\(|\bNumber\((?!\.)|\bMath\.(round|floor|ceil|trunc)\(|\bdigits:\s*\d|≈|\+(?:row|point|data|metric)\./.test(line);
      const justified = /exact-ok:/.test(line) || /exact-ok:/.test(lines[index - 1] ?? '');
      if (risky && !justified) offenders.push(`${parts.join('/')}:${index + 1}: ${line.trim()}`);
    });
  }
  assert.deepEqual(offenders, []);
});

test('the day\'s holdings never read a total profit from the snapshot', () => {
  for (const parts of [['features', 'performance', 'holdings.ts'], ['components', 'performance', 'Day.tsx']]) {
    assert.doesNotMatch(readFileSync(join(SRC, ...parts), 'utf8'), /profit_cny|profit_pct/);
  }
});
