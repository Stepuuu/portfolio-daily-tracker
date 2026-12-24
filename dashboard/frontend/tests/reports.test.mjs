// Run from the repository root: node --experimental-strip-types --test "dashboard/frontend/tests/*.test.mjs"
// The report library and the reader. Every company and text here is made up.
import assert from 'node:assert/strict';
import { readFileSync, readdirSync } from 'node:fs';
import test from 'node:test';
import {
  NO_FILTERS, byCompany, companyCount, feishuHref, feishuState, filterReports, firstSentence, gistOf, industriesOf, libraryLine, libraryState, missingItems,
  newestFirst, readFilters, realSummary, reportDay, reportTicker, reportsOf, summaryLine, writeFilters,
} from '../src/features/reports/library.ts';
import {
  barsNeeded, currentIndex, hasQuote, listedHeadings, neighbours, priceSince, readerSections, sectionBody, sourceLinks,
} from '../src/features/reports/reader.ts';

import { cleanDetail, cleanReport, cleanReports } from '../src/features/reports/clean.ts';
import { setLanguage } from '../src/lib/i18n.ts';
import words from '../src/i18n/en/reports.ts';

const report = (id, symbol, day, more = {}) => ({
  report_id: id, title: `[示例行业] 示例公司${symbol} 深度研究${day ? ` ${day}` : ''}`, symbol, company_name: `示例公司${symbol}`,
  industry_name: '示例行业', summary: '- **核心：** 示例摘要', sections_json: [], metadata_json: null, charts_json: null,
  publish_status: 'not_published', feishu_doc_url: null, created_at: '2020-01-01T00:00:00Z', ...more,
});
const TODAY = '2026-03-10';
const LIST = [
  report('a', '600001', '2026-03-01'),
  report('b', '000002', '2026-03-09', { industry_name: '另一行业' }),
  report('c', '600001', '2025-12-20', { sections_json: [
    { step_id: 'risk_countercase', title: '风险与反证', content: '# 风险与反证\n\n**应收账款** 周转变慢，' + '后文'.repeat(60) },
  ] }),
  report('d', 'ABCD', null),
];
const ids = (found) => found.map(({ item }) => item.report_id);
const find = (part, held = null) => filterReports(LIST, { ...NO_FILTERS, ...part }, { today: TODAY, held });

test('the day of a report is the end of its title, never when the row was written', () => {
  assert.equal(reportDay('[行业] 公司 深度研究 2026-03-01'), '2026-03-01');
  for (const title of ['深度研究', '2026-03-01 深度研究', '深度研究 2026-02-30', '深度研究 2026-13-01']) assert.equal(reportDay(title), null, title);
  assert.deepEqual(newestFirst(LIST).map((item) => item.report_id), ['b', 'a', 'c', 'd']);
});

test('the summary line is its first words without marks', () => {
  assert.equal(summaryLine('\n- **核心：** [示例](https://example.com) `值`\n- 二'), '核心： 示例 值');
  assert.equal(summaryLine(null), '');
});

const STAND_IN = '本次研究已完成，但摘要生成不足，请直接阅读全文。';

test('the sentence that stands in for a summary is none: the first words of the report do instead, or nothing', () => {
  for (const text of [STAND_IN, `- ${STAND_IN}`, `**${STAND_IN}**\n`, null, '', ' \n']) assert.equal(realSummary(text), '', String(text));
  assert.equal(realSummary(`${STAND_IN}\n\n- 示例要点`), '- 示例要点');
  assert.equal(summaryLine(`${STAND_IN}\n- 示例要点`), '示例要点');
  const section = (content) => [{ step_id: 'one', title: '公司概况', content }, { step_id: 'two', title: '风险', content: '第二节的一句示例话。' }];
  assert.deepEqual(gistOf({ summary: '- **核心：** 示例摘要', sections_json: section('示例公司生产示例零件。') }), { text: '核心： 示例摘要', section: null });
  assert.deepEqual(gistOf({ summary: STAND_IN, sections_json: section('# 公司概况\n\n示例公司生产**示例零件**，客户分散。第二句。') }),
    { text: '示例公司生产示例零件，客户分散。', section: '公司概况' });
  assert.equal(gistOf({ summary: STAND_IN, sections_json: section('# 只有标题\n\n| 表 | 头 |\n| --- | --- |') }), null, 'only the first section speaks for the report');
  assert.equal(gistOf({ summary: STAND_IN, sections_json: [] }), null);
  assert.equal(gistOf({ summary: null, sections_json: null }), null);
  const [found] = filterReports([report('z', '600003', '2026-03-01', { summary: STAND_IN })], { ...NO_FILTERS, q: '摘要生成不足' }, { today: TODAY, held: null });
  assert.equal(found, undefined, 'nobody looks for the stand-in');
});

test('the first sentence skips headings, tables, pictures and code', () => {
  assert.equal(firstSentence('## 一、概况\n---\n![图](https://example.com/a.png)\n| 甲 | 乙 |\n```\n不是正文。\n```\n- 核心结论：\n1. 示例公司的收入来自两个地区。其余从略。'), '示例公司的收入来自两个地区。');
  assert.equal(firstSentence('没有句号的一行'), '');
  assert.equal(firstSentence(''), '');
});

test('missing materials: none, some and not recorded are three things', () => {
  assert.equal(missingItems({ metadata_json: null }), null);
  assert.deepEqual(missingItems({ metadata_json: { coverage: { missing_items: [] } } }), []);
  assert.deepEqual(missingItems({ metadata_json: { coverage: { missing_items: ['年报'] } } }), ['年报']);
});

test('only a real Feishu address is offered', () => {
  for (const url of ['https://example.feishu.cn/docx/abc', 'https://feishu.cn/docx/abc', 'https://a.larksuite.com/x']) assert.equal(feishuHref(url), url);
  for (const url of [
    null, '', 'http://example.feishu.cn/x', 'https://feishu.cn.attacker.example/x', 'https://notfeishu.cn/x', 'javascript:alert(1)//feishu.cn',
    'https://user:pass@feishu.cn/x', 'https://feishu.cn:8443/x', 'https://attacker.example/#feishu.cn', '//feishu.cn/x',
  ]) assert.equal(feishuHref(url), null, String(url));
  assert.equal(feishuState({ publish_status: 'failed' }), '发布失败');
  assert.equal(feishuState({ publish_status: 'something new' }), '未发布');
});

test('filters narrow by industry, period, holdings and words', () => {
  assert.deepEqual(ids(find({})), ['b', 'a', 'c', 'd']);
  assert.deepEqual(ids(find({ industry: '另一行业' })), ['b']);
  assert.deepEqual(ids(find({ period: '30' })), ['b', 'a']);
  assert.deepEqual(ids(find({ period: '90' })), ['b', 'a', 'c']);
  assert.deepEqual(ids(find({ held: true }, ['SHA:600001'])), ['a', 'c']);
  // Holdings that are not known filter nothing rather than everything.
  assert.equal(find({ held: true }, null).length, 4);
  assert.deepEqual(ids(find({ q: '000002' })), ['b']);
  assert.deepEqual(ids(find({ q: '没有的词' })), []);
});

test('words found only in a section name the section and show the place', () => {
  const [found, ...rest] = find({ q: '应收账款 周转' });
  assert.equal(rest.length, 0);
  assert.equal(found.item.report_id, 'c');
  assert.equal(found.hit.section, '风险与反证');
  assert.equal(found.hit.match, '应收账款');
  assert.ok(found.hit.after.startsWith(' 周转变慢') && found.hit.after.endsWith('…'));
  // A hit in the name comes first and needs no excerpt, even when it is older.
  const list = [report('new', '1', '2026-03-09', { sections_json: [{ step_id: 'x', title: '一节', content: '提到示例公司600009' }] }), report('old', '600009', '2025-01-01')];
  const both = filterReports(list, { ...NO_FILTERS, q: '600009' }, { today: TODAY, held: null });
  assert.deepEqual(both.map(({ item, hit }) => [item.report_id, hit?.section ?? null]), [['old', null], ['new', '一节']]);
});

test('the filters survive the address, and a wrong address falls back', () => {
  const filters = { q: '周转 天数', industry: '示例行业', period: '90', held: true, order: 'company' };
  assert.deepEqual(readFilters(new URLSearchParams(writeFilters(filters).toString())), filters);
  assert.equal(writeFilters(NO_FILTERS).toString(), '');
  assert.deepEqual(readFilters(new URLSearchParams('period=7&held=yes&by=x')), NO_FILTERS);
});

test('one entry per company, its reports newest first', () => {
  const groups = byCompany(find({}));
  assert.deepEqual(groups.map(({ symbol, latest, earlier }) => [symbol, latest.item.report_id, earlier.map(({ item }) => item.report_id)]),
    [['000002', 'b', []], ['600001', 'a', ['c']], ['ABCD', 'd', []]]);
  assert.equal(companyCount(LIST), 3);
  assert.deepEqual(industriesOf(LIST)[0], { name: '示例行业', count: 3 });
});

test('a bare code leads to its listing; an unknown one only through the ledger', () => {
  assert.equal(reportTicker('600001'), 'SHA:600001');
  assert.equal(reportTicker('ZZ123'), null);
  assert.equal(reportTicker('ZZ123', ['SHA:ZZ123']), 'SHA:ZZ123');
  assert.deepEqual(reportsOf(LIST, 'SHA:600001').map((item) => item.report_id), ['a', 'c']);
  assert.deepEqual(reportsOf(LIST, 'SHE:000002').map((item) => item.report_id), ['b']);
});

test('the page claims only what has been read', () => {
  const sizes = { first: 2, max: 4 };
  const idle = { data: undefined, isError: false, isFetching: true };
  const line = (state, filtering = false) => libraryLine(state, 1, filtering);
  const first = libraryState({ data: LIST.slice(0, 2) }, idle, sizes);
  assert.ok(first.loadingRest && !first.complete && !first.restFailed);
  assert.equal(line(first), '先显示最近 2 份');
  assert.equal(line(first, true), '已读到的 2 份里筛出 1 份');
  const failed = libraryState({ data: LIST.slice(0, 2) }, { ...idle, isError: true, isFetching: false }, sizes);
  assert.ok(failed.restFailed && failed.items.length === 2 && !failed.complete);
  const all = libraryState({ data: LIST.slice(0, 2) }, { data: LIST.slice(0, 3), isError: false, isFetching: false }, sizes);
  assert.ok(all.complete && !all.capped);
  assert.equal(line(all), '共 3 份 · 2 家公司');
  assert.ok(libraryState({}, { data: LIST, isError: false, isFetching: false }, sizes).capped);
  // Fewer than were asked for is all there is.
  assert.ok(libraryState({ data: LIST.slice(0, 1) }, idle, sizes).complete);
  assert.equal(libraryState({}, idle, sizes).items, undefined);
});

test('sections: a heading that repeats the title is dropped, ids are unique, an empty one stays', () => {
  assert.equal(sectionBody('# 任何标题\n\n正文', '行业扫描'), '正文');
  assert.equal(sectionBody('## 行业扫描\n正文', '行业扫描'), '正文');
  assert.equal(sectionBody('## 核心结论\n正文', '行业扫描'), '## 核心结论\n正文');
  assert.equal(sectionBody('#不是标题\n正文', '行业扫描'), '#不是标题\n正文');
  const sections = readerSections({ sections_json: [
    { step_id: 'a', title: '一', content: '甲' }, { step_id: 'a', title: '二', content: '# 二' }, { step_id: '价"> <b', title: '三', content: '丙' },
  ] });
  assert.deepEqual(sections.map(({ id, body }) => [id, body]), [['s-a', '甲'], ['s-a-2', ''], ['s--b', '丙']]);
  assert.deepEqual(readerSections({ sections_json: null }), []);
});

test('the contents list the largest sub-headings and follow the scroll', () => {
  const h = (id, level) => ({ id, text: id, level });
  assert.deepEqual(listedHeadings([h('a', 3), h('b', 4), h('c', 3)]).map(({ id }) => id), ['a', 'c']);
  assert.deepEqual(listedHeadings([h('a', 3), h('b', 4), h('c', 4)]).map(({ id }) => id), ['a', 'b', 'c']);
  assert.equal(currentIndex([10, 500, 900], 600), 1);
  assert.equal(currentIndex([10, 500, 900], 0), 0);
});

test('previous and next stay with one company', () => {
  const near = neighbours(LIST, 'a');
  assert.equal(near.older.report_id, 'c');
  assert.equal(near.newer, null);
  assert.equal(neighbours(LIST, 'zz'), null);
  assert.equal(neighbours(undefined, 'a'), null);
});

test('sources: each web address once, nothing else becomes a link', () => {
  const links = sourceLinks(['https://www.example.com/a', 'https://www.example.com/a', 'javascript:alert(1)', 'https://u:p@example.com', 'ftp://example.com', '文字', 'http://example.org/']);
  assert.deepEqual(links, [
    { href: 'https://www.example.com/a', host: 'example.com', path: '/a' }, { href: 'http://example.org/', host: 'example.org', path: '' },
  ]);
  assert.deepEqual(sourceLinks(undefined), []);
});

test('a quote with no figure is no quote', () => {
  assert.equal(hasQuote(undefined), false);
  assert.equal(hasQuote({ timestamp: 'x', price: null }), false);
  assert.equal(hasQuote({ price: 1 }), true);
});

test('the price since compares closes of one series, from the report’s day or the session before it', () => {
  const bars = [{ date: '2026-03-05', close: 9 }, { date: '2026-03-06', close: 10 }, { date: '2026-03-09', close: null }, { date: '2026-03-10', close: 11 }];
  const since = priceSince(bars, '2026-03-08');
  assert.deepEqual([since.from.date, since.to.date, since.change], ['2026-03-06', '2026-03-10', '0.10000000']);
  assert.equal(priceSince(bars, '2026-03-01'), null);
  assert.equal(priceSince(bars, '2026-03-10'), null);
  assert.equal(barsNeeded('2026-03-01', TODAY), 17);
  assert.equal(barsNeeded('2024-01-01', TODAY), null);
  assert.equal(barsNeeded('2026-04-01', TODAY), null);
});

test('no page or part of the reports names a private field or writes to the console', () => {
  const src = new URL('../src/', import.meta.url);
  const files = ['pages/reports/', 'components/reports/', 'features/reports/'].flatMap((dir) => readdirSync(new URL(dir, src)).map((name) => new URL(dir + name, src)));
  files.push(new URL('services/reports.ts', src));
  assert.ok(files.length > 10);
  for (const file of files) {
    // The comments of the types may name them, to say that they are never shown.
    const code = readFileSync(file, 'utf8').replace(/\/\*[\s\S]*?\*\/|(?<!:)\/\/.*$/gm, '');
    assert.doesNotMatch(code, /cache_path|run_dir|debug_log_path|session_id|folder_token|console\.|dangerouslySetInnerHTML/, file.pathname);
  }
});

test('one malformed report leaves the others readable: a field that cannot be used is missing', () => {
  const [fine] = LIST;
  const rows = cleanReports([
    { ...fine, extra: 1 },
    { report_id: 'odd', symbol: null, company_name: null, title: null, summary: 7, sections_json: [{ step_id: null, title: '风险', content: null }, 'text', null],
      charts_json: { peer_quotes: [null, { symbol: 600001, name: '同业', price: '12' }] }, metadata_json: { coverage: { missing_items: '年报没有取到' }, quote: { price: 'x', pe: 9 } } },
    { report_id: 'json', symbol: '600001', title: '深度研究 2026-03-02', sections_json: '[{"step_id":"a","title":"概况","content":"正文"}]', metadata_json: '{"coverage":{"missing_items":["年报"]}}' },
    { report_id: 'broken', symbol: '600001', title: '深度研究', sections_json: '[{', metadata_json: 'no', charts_json: 3 },
    { symbol: '600001' }, null, 'text',
  ]);
  assert.deepEqual(rows.map((item) => item.report_id), ['a', 'odd', 'json', 'broken'], 'only a row without an id is left out');
  const [, odd, json, broken] = rows;
  assert.deepEqual([odd.symbol, odd.company_name, odd.title, odd.summary], ['', '未写明公司', '', '7']);
  assert.deepEqual(odd.sections_json, [{ step_id: '', title: '风险', content: '' }]);
  assert.deepEqual(missingItems(odd), ['年报没有取到']);
  assert.deepEqual(odd.charts_json.peer_quotes, [{ symbol: '600001', name: '同业', price: null, change_pct: null, pe: null, turnover: null }]);
  assert.deepEqual(odd.metadata_json.quote, { pe: 9 });
  assert.equal(json.sections_json[0].content, '正文');
  assert.deepEqual(missingItems(json), ['年报']);
  assert.deepEqual([broken.sections_json, broken.metadata_json, missingItems(broken)], [[], null, null]);
  // Everything the page does with a list goes through: the filters, the groups, the reader's sections.
  const found = filterReports(rows, { ...NO_FILTERS, q: '正文' }, { today: TODAY, held: null });
  assert.deepEqual(ids(found), ['json']);
  const all = filterReports(rows, NO_FILTERS, { today: TODAY, held: null });
  assert.equal(all.length, 4);
  assert.deepEqual(byCompany(all).map((company) => company.name).sort(), ['600001', '未写明公司'].sort());
  assert.equal(readerSections(odd)[0].id, 's-1');
  // An answer without a list or a report is an error the page reports, not an empty library.
  assert.throws(() => cleanReports(undefined));
  assert.throws(() => cleanDetail(null, 'a'));
  assert.equal(cleanDetail({ ...fine, markdown: null }, 'a').markdown, '');
  assert.equal(cleanDetail({ title: '深度研究' }, 'asked').report_id, 'asked');
  assert.equal(cleanReport({ ...fine }).metadata_json, null);
});

test('a well-formed answer comes through as it is', () => {
  const fixture = JSON.parse(readFileSync(new URL('./fixtures/reports.json', import.meta.url), 'utf8'));
  for (const item of cleanReports(fixture.list.items)) {
    const raw = fixture.list.items.find((other) => other.report_id === item.report_id);
    for (const key of ['symbol', 'company_name', 'title', 'summary', 'industry_name', 'sections_json', 'publish_status']) assert.deepEqual(item[key], raw[key], key);
    assert.deepEqual(missingItems(item), missingItems(raw));
    // A figure the report does not have is null in the answer and left out here; the page reads both as missing.
    const known = Object.entries(raw.metadata_json?.quote ?? {}).filter(([, value]) => value !== null);
    assert.deepEqual(item.metadata_json?.quote ?? {}, Object.fromEntries(known));
  }
});

test('in English the words around a report change, the report does not', () => {
  setLanguage('en', words);
  try {
    const [found, ...others] = find({ q: '周转' });
    assert.deepEqual([ids([found]), others], [['c'], []]);
    assert.equal(found.item, LIST[2]);
    assert.deepEqual(gistOf(LIST[0]), { text: '核心： 示例摘要', section: null });
    assert.equal(realSummary(STAND_IN), '', 'the sentence that stands in for a summary is still known');
    const [bare] = cleanReports([{ ...LIST[0], company_name: null, symbol: null }]);
    assert.equal(bare.company_name, 'Company not stated');
    assert.equal(bare.title, LIST[0].title);
  } finally {
    setLanguage('zh');
  }
});
