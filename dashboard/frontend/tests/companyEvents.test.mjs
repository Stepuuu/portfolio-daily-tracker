// 财报日与公司大事 on the page of the brief, drawn from what the backend really gives (fixtures/companyEvents.json, held to it by
// tests/facts/test_brief.py): the sentences word for word, titles as text and never as markup, links to one address only.
import test, { after } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { register } from 'node:module';
import { createElement as h } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { MemoryRouter } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { setLanguage } from '../src/lib/i18n.ts';
import { sourceHref } from '../src/features/briefs/link.ts';
import { routineRows } from '../src/features/settings/routines.ts';

register('./renderHooks.mjs', import.meta.url);
const { default: BriefPage } = await import('../src/pages/review/Brief.tsx');
const { briefsKey } = await import('../src/services/briefs.ts');
const { default: common } = await import('../src/i18n/en/common.ts');
const { default: today } = await import('../src/i18n/en/today.ts');
const { default: review } = await import('../src/i18n/en/review.ts');
const examples = JSON.parse(readFileSync(new URL('./fixtures/companyEvents.json', import.meta.url), 'utf8'));
after(() => setLanguage('zh'));

const clone = (value) => JSON.parse(JSON.stringify(value));

/** The page with one pre-market brief that holds this section only; `as`: the item it stands in, by default one that is made. */
function draw(section, as = (brief) => ({ state: 'ok', brief })) {
  const day = (section.facts.find((fact) => fact.as_of) ?? {}).as_of.slice(0, 10);
  const unavailable = section.facts.filter((fact) => fact.value === null).length;
  const brief = {
    kind: 'premarket', title: '盘前简报', trading_date: day, generated_at: `${day}T08:45:00+08:00`, sections: [section], notices: [], commentary: null, version: 1,
    quality: { level: unavailable ? 'incomplete' : 'complete', estimated: 0, unavailable, text: `${unavailable} 项不可用` },
  };
  const item = (kind, more) => ({
    kind, title: kind, trading_date: day, enabled: true, time: '08:45', due_at: null, state: 'scheduled', state_text: '', reason: null, run: null, brief: null,
    can_run: false, run_refusal: null, ...more,
  });
  const client = new QueryClient({ defaultOptions: { queries: { staleTime: Infinity } } });
  client.setQueryData(briefsKey(null), {
    date: day, current_trading_date: day, is_trading_day: true, previous_date: null, next_date: null, latest_date: day, now: `${day}T09:00:00+08:00`,
    mode: 'normal', scheduler_alive: true, items: { premarket: item('premarket', as(brief)), postmarket: item('postmarket') },
  });
  return renderToStaticMarkup(h(QueryClientProvider, { client }, h(MemoryRouter, null, h(BriefPage))));
}

/** Only the section, without the head of the brief and the other column. */
function drawSection(section) {
  const part = draw(section).match(/<section[^>]*>(?:(?!<section)[\s\S])*?<\/section>/g).find((html) => words(html).startsWith(section.title));
  assert.ok(part, 'the section is there');
  return part;
}

const words = (html) => html.replace(/<(style|svg)[\s\S]*?<\/\1>/g, '').replace(/<[^>]+>/g, ' ').replace(/&lt;/g, '<').replace(/&gt;/g, '>')
  .replace(/&quot;/g, '"').replace(/&amp;/g, '&').replace(/\s+/g, ' ').trim();
/** What is behind a summary: its text, and the text inside. */
const folds = (html) => [...html.matchAll(/<details[\s\S]*?<\/details>/g)].map(([part]) => {
  const [summary, inside] = part.split('</summary>');
  return [words(summary), words(inside)];
});
const links = (html) => [...html.matchAll(/<a ([^>]*)>([\s\S]*?)<\/a>/g)].filter(([, , text]) => words(text) === '原文').map(([, attributes]) => attributes);

test('the morning of the design, in its words and in its order', () => {
  setLanguage('zh');
  const html = drawSection(examples.zh.morning);
  const text = words(html);
  let from = -1;
  for (const part of [
    '财报日与公司大事 东财 08:15',
    '示例电子 2 件 01-27 19:32 业绩预告 2026年度业绩预告 原文 01-27 18:05 增减持 关于持股5%以上股东减持股份计划的公告 原文',
    '示例控股 1 件 01-27 17:48 业绩预告 盈利警告 原文',
    '示例软件 1 件 01-27 16:21（纽约） 业绩公布（8-K 2.02） Current report, items 2.02 and 9.01 原文',
    '快公布业绩 2 只 示例控股 2 月 3 日（公司已公告董事会日期） 示例银行 2 月 3 日晚上前后（年报，预约披露日 2 月 4 日，可能改期） 没有新公告 美股哪天公布业绩，程序目前查不到。',
    '其余 6 只（1 月 27 日 8:45 到今天 8:15） 有公告，但程序看标题没有判断为重要：示例医药 3 条、示例能源 1 条（可能判断错，点开看标题）。另外 4 只没有公告。 看标题',
  ]) {
    const at = text.indexOf(part);
    assert.ok(at > from, `${part}\n--- in ---\n${text}`);
    from = at;
  }
  const [[summary, inside]] = folds(html);
  assert.equal(summary, '看标题');
  assert.match(inside, /^示例能源 01-27 20:11 其他 法律意见书 原文 示例医药 01-27 18:02 分红 示例公告之2 原文/);
  assert.ok(html.includes('href="/stock?'), 'the name of a company leads to its page');
  assert.doesNotMatch(html, /text-(up|down)|bg-(up|down)|text-warn/, 'red and green are for money, amber for a fault');
});

test('a day without anything is one line, and a silent source is one of the things not known', () => {
  setLanguage('zh');
  assert.match(words(drawSection(examples.zh.nothing)), /财报日与公司大事 东财 08:15 .*3 只持仓 ?都没有公告，14 天内也没有公布业绩的（1 月 28 日 8:45 到今天 8:15）$/);
  const html = drawSection(examples.zh.silent);
  const text = words(html);
  assert.match(text, /示例电子 1 件 01-28 19:00 监管、问询 关于收到监管函的公告 原文 另有其他公告 示例电子 1 条 看标题/);
  assert.doesNotMatch(text, /其余|没有公告/, 'nobody is called quiet whose list was not read');
});

test('before the brief is made its page shows what was seen so far, and says that it is not the brief', () => {
  setLanguage('zh');
  const html = draw(examples.zh.morning, (brief) => ({ state: 'scheduled', reason: '08:45 自动生成。', so_far: brief }));
  assert.match(words(html), /尚未生成 · 08:45 自动生成 到现在为止看到的公告和业绩日： 财报日与公司大事 东财 08:15 口径 示例电子 2 件 .* 看标题/);
  assert.equal(links(html).length, 8, 'with the links, as the notice promises');
  const made = draw(examples.zh.morning, (brief) => ({ state: 'ok', brief, so_far: brief }));
  assert.doesNotMatch(words(made), /到现在为止看到的/, 'once');
  const none = draw(examples.zh.morning, () => ({ state: 'scheduled', so_far: null }));
  assert.doesNotMatch(words(none), /到现在为止看到的|财报日/);
});

test('the line of what is not known names the section and the companies', () => {
  setLanguage('zh');
  const [[summary, inside]] = folds(draw(examples.zh.silent));
  assert.equal(summary, '1 项不可用 ：财报日与公司大事（示例医药、示例能源）');
  assert.match(inside, /示例医药、示例能源 .*1 月 29 日 8:15 以后没有取到公告：数据源连接失败/);
});

test('only an address of the source is a link, and it opens beside the app', () => {
  setLanguage('zh');
  const good = 'https://data.eastmoney.com/notices/detail/600001/AN1.html';
  assert.equal(sourceHref(good), good);
  for (const url of ['http://data.eastmoney.com/x', 'https://data.eastmoney.com', 'https://data.eastmoney.com.example.org/x', 'https://data.eastmoney.com@example.org/x',
    'https://data.eastmoney.com:8443/x', '//data.eastmoney.com/x', 'https://example.org/https://data.eastmoney.com/', 'javascript:alert(1)//https://data.eastmoney.com/',
    ' https://data.eastmoney.com/x', '', null, undefined, 7, {}]) {
    assert.equal(sourceHref(url), null, String(url));
  }
  const all = links(drawSection(examples.zh.morning));
  assert.equal(all.length, 8);
  for (const attributes of all) assert.match(attributes, /^href="https:\/\/data\.eastmoney\.com\/notices\/detail\/\w+\/AN\d+\.html" target="_blank" rel="noopener noreferrer" aria-label="原文：/);
  const section = clone(examples.zh.morning);
  section.facts[0].items[0].url = 'https://example.org/AN1.html';
  section.facts[0].items[1].url = 'javascript:alert(1)';
  const html = drawSection(section);
  assert.equal(links(html).length, 6);
  assert.ok(!html.includes('example.org') && !html.includes('javascript:'));
});

test('a title is text, whatever is written in it', () => {
  setLanguage('zh');
  const section = clone(examples.zh.morning);
  section.facts[0].items[0].title.untrusted_text = '<img src=x onerror=alert(1)><b>示例</b>&amp;';
  const html = drawSection(section);
  assert.ok(html.includes('&lt;img src=x onerror=alert(1)&gt;&lt;b&gt;示例&lt;/b&gt;&amp;amp;') && !html.includes('<img'));
});

test('in English everything but the titles and the names is English', () => {
  setLanguage('en', { ...common, ...today, ...review });
  const html = drawSection(examples.en.morning);
  const text = words(html);
  assert.match(text, /示例软件 1 item 01-27 16:21 \(New York\) Results released \(8-K 2\.02\) Current report, items 2\.02 and 9\.01 Original/);
  assert.match(text, /Results soon 2 stocks 示例控股: Feb 3 \(board meeting day announced by the company\) 示例银行: around the evening of Feb 3 \(annual report, booked for Feb 4, may still be moved\)\. No new announcements The program cannot find out yet when US stocks report results\./);
  assert.match(text, /The other 6 \(Jan 27, 8:45 to today, 8:15\) There are announcements, but by their titles .* Another 4 have no announcements\. Show the titles/);
  assert.match(words(drawSection(examples.en.nothing)), /3 holdings have no announcements, and none has results due within 14 days \(Jan 28, 8:45 to today, 8:15\)$/);
  assert.ok(html.includes('lang="zh-CN"'), 'a screen reader is told that a title is Chinese');
  setLanguage('zh');
});

test('both looks of the day stand among the routines in the order of the day', () => {
  const kinds = ['facts_evening', 'postmarket', 'premarket', 'close_snapshot', 'facts_morning'];
  assert.deepEqual(routineRows({ routines: kinds.map((kind) => ({ kind, title: kind })) }).map((row) => row.kind),
    ['facts_morning', 'premarket', 'close_snapshot', 'postmarket', 'facts_evening']);
});
