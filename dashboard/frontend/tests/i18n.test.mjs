// The two languages of the interface: every text the code shows has its English, nothing Chinese is shown past the
// dictionary on a translated page, and the page opens in the language it should. The Chinese text in the code is the
// key (src/lib/i18n.ts), so the code itself is read here, with the TypeScript parser.
import test, { after } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync, readdirSync, statSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { join, relative } from 'node:path';
import { runInNewContext } from 'node:vm';
import ts from 'typescript';
import {
  LANGUAGE_HEADER, LANGUAGE_NOTE_KEY, LANGUAGE_STORAGE_KEY, dismissLanguageNote, languageHeaders, languageNoteShown,
  pieces, readLanguagePreference, saveLanguagePreference, setLanguage, t, tc, zh,
} from '../src/lib/i18n.ts';

const FRONTEND = fileURLToPath(new URL('..', import.meta.url));
const SRC = join(FRONTEND, 'src');
const CHINESE = /[\u3400-\u9fff]/;
const files = (dir) => readdirSync(dir).flatMap((name) => {
  const path = join(dir, name);
  return statSync(path).isDirectory() ? files(path) : /\.tsx?$/.test(name) ? [path] : [];
});
const sources = files(SRC).map((path) => ({ path: relative(SRC, path).replaceAll('\\', '/'), code: readFileSync(path, 'utf8') }))
  .filter(({ path }) => !path.startsWith('i18n/'));

const areas = readdirSync(join(SRC, 'i18n/en')).filter((name) => name !== 'index.ts');
const dictionaries = await Promise.all(areas.map(async (name) => [name, (await import(`../src/i18n/en/${name}`)).default]));
const english = Object.assign({}, ...dictionaries.map(([, words]) => words));
after(() => setLanguage('zh'));

/**
 * Not translated yet: these pages say so at their top in English (`chineseOnly` in routes.tsx). A file leaves this list
 * when its Chinese goes through `t`; the list may only become shorter.
 */
const CHINESE_ONLY = JSON.parse(readFileSync(join(FRONTEND, 'tests/chineseOnly.json'), 'utf8')).files;

const MARKS = new Set(['t', 'tx', 'tc', 'zh']);

/** The texts a file hands to the dictionary, and the Chinese it holds outside of it. */
function read({ path, code }) {
  const tree = ts.createSourceFile(path, code, ts.ScriptTarget.Latest, true, path.endsWith('x') ? ts.ScriptKind.TSX : ts.ScriptKind.TS);
  const lines = code.split('\n');
  const keys = [];
  const bare = [];
  const literal = (node) => (node && (ts.isStringLiteral(node) || ts.isNoSubstitutionTemplateLiteral(node)) ? node.text : null);
  const visit = (node) => {
    let skip = 0;
    if (ts.isCallExpression(node) && ts.isIdentifier(node.expression) && MARKS.has(node.expression.text)) {
      const [first, second] = node.arguments;
      if (node.expression.text === 'tc' && literal(first) !== null && literal(second) !== null) {
        keys.push(`${literal(first)}|${literal(second)}`);
        skip = 2;
      } else if (node.expression.text !== 'tc' && literal(first) !== null) {
        keys.push(literal(first));
        skip = 1;
      }
    }
    const text = ts.isStringLiteral(node) || ts.isJsxText(node) || ts.isNoSubstitutionTemplateLiteral(node)
      || ts.isTemplateHead(node) || ts.isTemplateMiddle(node) || ts.isTemplateTail(node) || ts.isRegularExpressionLiteral(node)
      ? node.text : ts.isPropertyAssignment(node) && ts.isIdentifier(node.name) ? node.name.text : '';
    if (CHINESE.test(text)) {
      const line = tree.getLineAndCharacterOfPosition(node.getStart(tree)).line;
      // `// zh-ok: why` on the line or the one above: Chinese that is matched or stored, not shown.
      if (!/zh-ok/.test(lines[line]) && !/^\s*\/\/ zh-ok/.test(lines[line - 1] ?? '')) bare.push(`${path}:${line + 1} ${text.trim().slice(0, 40)}`);
    }
    const args = skip ? new Set(node.arguments.slice(0, skip)) : null;
    ts.forEachChild(node, (child) => { if (!args?.has(child)) visit(child); });
  };
  visit(tree);
  return { path, keys, bare };
}

const found = sources.map(read);
const used = new Set(found.flatMap(({ keys }) => keys));
const slots = (text) => [...new Set(pieces(text).filter((piece) => typeof piece !== 'string').map((slot) => slot.name))].sort();

test('every text of the code has its English, and the dictionary has no other', () => {
  assert.deepEqual([...used].filter((key) => !Object.hasOwn(english, key)), [], 'no English in src/i18n/en');
  assert.deepEqual(Object.keys(english).filter((key) => !used.has(key)), [], 'in src/i18n/en but not in the code');
  const seen = new Map();
  for (const [name, words] of dictionaries) {
    for (const key of Object.keys(words)) {
      assert.ok(!seen.has(key), `${key} is in ${seen.get(key)} and ${name}`);
      seen.set(key, name);
    }
  }
  assert.ok(used.size > 1500, 'the texts were read from the code');
});

test('an English text keeps the values of the Chinese one and has no Chinese in it', () => {
  for (const [key, text] of Object.entries(english)) {
    assert.deepEqual(slots(text), slots(key), key);
    assert.doesNotMatch(text, /[\u3000-\u303f\u3400-\u9fff\uff00-\uffef]/, key);
    assert.ok(text.trim() || !key.trim(), `${key} has no text`);
    // A brace that is not a slot is a slot written wrongly.
    assert.doesNotMatch(pieces(text).filter((piece) => typeof piece === 'string').join(''), /[{}]/, key);
  }
});

test('a translated file shows no Chinese past the dictionary; the others are listed', () => {
  const listed = new Set(CHINESE_ONLY);
  assert.deepEqual(found.filter(({ path }) => !listed.has(path)).flatMap(({ bare }) => bare), [], 'wrap it in t(), or say `// zh-ok: why`');
  const clean = new Map(found.map(({ path, bare }) => [path, bare.length === 0]));
  assert.deepEqual(CHINESE_ONLY.filter((path) => clean.get(path) !== false), [], 'translated or gone: take it off tests/chineseOnly.json');
});

test('a page whose file is not translated says so, and only such a page', () => {
  const routes = sources.find(({ path }) => path === 'routes.tsx').code;
  const pages = [...routes.matchAll(/\{ path: '([^']+)',(.*?)import\('\.\/([^']+)'\)(.*)\}/g)].map(([, path, before, file, behind]) => ({
    path, file: `${file}.tsx`, says: /chineseOnly: true/.test(before + behind),
  }));
  assert.ok(pages.length > 12, 'the pages were read');
  const listed = new Set(CHINESE_ONLY);
  for (const { path, file, says } of pages) if (listed.has(file) && !file.startsWith('pages/dev/')) assert.ok(says, `${path} is Chinese only and does not say so`);
});

test('t fills in the values, and an English word can follow a number', () => {
  setLanguage('zh', english);
  assert.equal(t('总资产'), '总资产');
  assert.equal(t('还有 {count} 项', { count: 3 }), '还有 3 项');
  setLanguage('en', {
    总资产: 'Total assets', '还有 {left} 条': '{left} more {left:row|rows}', 'verb|提醒': 'Alert me', '{a}在{b}': '{b}: {a}',
  });
  assert.equal(t('总资产'), 'Total assets');
  assert.equal(t('还有 {left} 条', { left: 1 }), '1 more row');
  assert.equal(t('还有 {left} 条', { left: 2 }), '2 more rows');
  assert.equal(t('{a}在{b}', { a: '{b}', b: 'x' }), 'x: {b}', 'a value is never read as a slot');
  assert.equal(tc('verb', '提醒'), 'Alert me');
  assert.equal(t('没有英文'), '没有英文', 'a text without English stays Chinese');
  assert.equal(zh('总资产'), '总资产', 'marked only');
  assert.deepEqual(languageHeaders(), { [LANGUAGE_HEADER]: 'en' });
  setLanguage('zh');
  assert.deepEqual(languageHeaders(), {}, 'without the header the backend answers in Chinese');
});

const storage = (kept = {}, broken = false) => {
  const map = new Map(Object.entries(kept));
  const guard = (run) => (...args) => { if (broken) throw new Error('blocked'); return run(...args); };
  return {
    get length() { if (broken) throw new Error('blocked'); return map.size; },
    key: guard((index) => [...map.keys()][index] ?? null),
    getItem: guard((key) => map.get(key) ?? null),
    setItem: guard((key, value) => void map.set(key, String(value))),
    kept: () => Object.fromEntries(map),
  };
};

test('the page opens in the saved language, else in the browser\'s; an earlier user keeps Chinese and is told once', () => {
  const head = readFileSync(join(FRONTEND, 'index.html'), 'utf8').split('</head>')[0];
  const script = /<script>\s*(\/\/ Language bootstrap[\s\S]*?)<\/script>/.exec(head)[1];
  assert.ok(head.includes(`'${LANGUAGE_STORAGE_KEY}'`) && head.includes(`'${LANGUAGE_NOTE_KEY}'`), 'the keys of lib/i18n.ts');
  const open = (browser, store) => {
    const document = { documentElement: { lang: 'zh-CN' }, title: '交易助手' };
    runInNewContext(script, { document, navigator: { language: browser }, localStorage: store });
    return [document.documentElement.lang, document.title];
  };
  const ZH = ['zh-CN', '交易助手'];
  const EN = ['en', 'Portfolio Daily Tracker'];
  for (const browser of ['zh-CN', 'zh', 'zh-TW', 'ZH-hk']) assert.deepEqual(open(browser, storage()), ZH, browser);
  for (const browser of ['en-US', 'de', 'ja', '', 'zhx']) assert.deepEqual(open(browser, storage()), EN, browser);
  assert.deepEqual(open('en-US', storage({ [LANGUAGE_STORAGE_KEY]: 'zh' })), ZH);
  assert.deepEqual(open('zh-CN', storage({ [LANGUAGE_STORAGE_KEY]: 'en' })), EN);

  // New here: follows the browser, and still does on the next visit although other choices are saved by then.
  const fresh = storage();
  open('en-US', fresh);
  assert.equal(readLanguagePreference(fresh), 'browser');
  assert.equal(languageNoteShown(fresh), false);
  fresh.setItem('pdt.theme', 'dark');
  assert.deepEqual(open('en-US', fresh), EN);

  const earlier = storage({ 'pdt.theme': 'dark' });
  assert.deepEqual(open('en-US', earlier), ZH);
  assert.equal(languageNoteShown(earlier), true);
  assert.equal(readLanguagePreference(earlier), 'zh');
  dismissLanguageNote(earlier);
  assert.deepEqual(open('en-US', earlier), ZH);
  assert.equal(languageNoteShown(earlier), false);
  const chinese = storage({ 'pdt.theme': 'dark' });
  assert.deepEqual(open('zh-CN', chinese), ZH);
  assert.equal(languageNoteShown(chinese), false, 'nothing to tell a reader of Chinese');

  assert.deepEqual(open('en-US', storage({}, true)), EN, 'a browser that keeps nothing still gets its language');
  assert.equal(readLanguagePreference(storage({}, true)), 'browser');
  assert.equal(saveLanguagePreference('en', storage({}, true)), false);
  const chosen = storage({ [LANGUAGE_NOTE_KEY]: 'show' });
  assert.equal(saveLanguagePreference('en', chosen), true);
  assert.deepEqual(open('zh-CN', chosen), EN);
  assert.equal(languageNoteShown(chosen), false, 'who has chosen needs no note');
});
