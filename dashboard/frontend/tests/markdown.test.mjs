// Run from the repository root: node --experimental-strip-types --test "dashboard/frontend/tests/*.test.mjs"
// SafeMarkdown as it is drawn: model output is untrusted, and reports and replies write Markdown loosely.
import assert from 'node:assert/strict';
import { register } from 'node:module';
import test from 'node:test';
import { createElement } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';

register('./renderHooks.mjs', import.meta.url);
const { default: SafeMarkdown } = await import('../src/components/SafeMarkdown.tsx');

const draw = (children, props = {}) => renderToStaticMarkup(createElement(SafeMarkdown, props, children));
const count = (html, pattern) => (html.match(pattern) ?? []).length;

test('a script address is no link, raw HTML stays text and no remote image is requested', () => {
  const html = draw([
    '[点我](javascript:alert(1)) [再点](JaVaScRiPt:alert(1)) [数据](data:text/html,x)',
    '<script>window.pwned = 1</script>',
    '<img src="https://attacker.example/a.png" onerror="alert(1)">',
    '![远程](https://attacker.example/pixel.png)',
  ].join('\n\n'));
  assert.equal(count(html, /href="(?!https:\/\/attacker\.example\/pixel\.png")/g), 0, html);
  assert.equal(count(html, /<script|<img/g), 0, html);
  assert.match(html, /&lt;script&gt;/);
  assert.match(html, /点我/);
});

test('the app’s own images are drawn', () => {
  assert.match(draw('![图](/api/chat/conversation-images/a.png)'), /<img[^>]+src="\/api\/chat\/conversation-images\/a\.png"/);
});

test('an outside link opens apart from the app and says nothing about it; an inside one stays', () => {
  const outside = draw('[公告](https://example.com/a)');
  for (const part of ['target="_blank"', 'rel="noopener noreferrer nofollow"', 'referrerPolicy="no-referrer"']) assert.ok(outside.includes(part), `${part}: ${outside}`);
  assert.match(draw('[公告](//example.com/a)'), /target="_blank"/);
  assert.doesNotMatch(draw('[持仓](/positions)'), /target=/);
});

test('a bare address ends where Chinese text begins', () => {
  const html = draw('见 https://example.com/a?x=1，后续核对。另见https://example.com/b（虚构）');
  assert.match(html, /href="https:\/\/example\.com\/a\?x=1"/);
  assert.match(html, /<\/a>，后续核对/);
  assert.match(html, /href="https:\/\/example\.com\/b"/);
  // Several without a space between them are one address to the parser: each is its own link.
  assert.deepEqual([...draw('见https://example.com/b、https://example.org/c.，完').matchAll(/href="([^"]+)"/g)].map(([, href]) => href), ['https://example.com/b', 'https://example.org/c']);
  // The words of a written link are kept whole, and so is its address.
  assert.match(draw('[见公告，全文](https://example.com/c)'), /href="https:\/\/example\.com\/c"[^>]*>见公告，全文/);
});

test('bold that touches Chinese punctuation is bold; code and lone stars are left as typed', () => {
  assert.match(draw('**事实：**收入增长'), /<strong[^>]*>事实：<\/strong>收入增长/);
  assert.match(draw('前**“引号”**后，**普通** 文字'), /<strong[^>]*>“引号”<\/strong>后/);
  const code = draw('`a**b：**c` 与\n\n```\nx **y：**z\n```');
  assert.equal(count(code, /<strong/g), 0, code);
  assert.match(code, /a\*\*b：\*\*c/);
  assert.match(draw('2 ** 3 与 4 ** 5'), /2 \*\* 3 与 4 \*\* 5/);
});

test('a range written with one tilde is not struck out', () => {
  assert.doesNotMatch(draw('毛利率30~40%，费用率10~12%'), /<del/);
  assert.match(draw('~~作废~~'), /<del/);
});

test('lists, tables and headings are drawn, and a table scrolls inside itself', () => {
  const html = draw('# 标题\n\n- 一\n- 二\n\n1. 甲\n\n| 指标 | 值 |\n| --- | ---: |\n| 市盈率 | 21.5 |');
  assert.match(html, /<h2[^>]*>标题/);
  assert.equal(count(html, /<h1/g), 0);
  assert.match(html, /<ul[^>]*>[\s\S]*<ol[^>]*>/);
  assert.match(html, /overflow-auto[\s\S]*<table/);
  assert.match(html, /text-align:right[^>]*>21\.5/);
});

test('headings of a report section start at h3 and two with the same words have different ids', () => {
  const html = draw('## 核心结论\n\n### 反证\n\n甲\n\n### 反证\n\n乙', { density: 'reading', headingId: 's-risk' });
  const headings = [...html.matchAll(/<h(\d)[^>]*id="([^"]+)"/g)].map(([, level, id]) => [level, id]);
  assert.deepEqual(headings, [['3', 's-risk-h1'], ['4', 's-risk-h2'], ['4', 's-risk-h3']]);
  // A section that starts lower is lifted to h3 as well.
  assert.match(draw('#### 小标题', { density: 'reading', headingId: 's-x' }), /<h3/);
});

test('a reply that is still arriving keeps the shape of what is already there', () => {
  const reply = '# 结论\n\n**要点：**第一条\n\n- 一\n- 二\n\n| 甲 | 乙 |\n| - | - |\n| 1 | 2 |\n';
  for (let end = 1; end <= reply.length; end += 1) draw(reply.slice(0, end));
  assert.ok(draw(reply).startsWith(draw('# 结论\n\n**要点：**第一条').replace(/(<\/[a-z]+>)+$/, '')));
});
