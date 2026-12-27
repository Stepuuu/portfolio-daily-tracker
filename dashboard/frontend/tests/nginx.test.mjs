// Run from the repository root: node --experimental-strip-types --test "dashboard/frontend/tests/*.test.mjs"
// What the built application's nginx (nginx.conf, used by the Dockerfile) sends: the security headers on every
// answer, compressed files that a browser may keep, an index.html it must ask for, and chat replies untouched.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';

const read = (name) => readFileSync(new URL(`../${name}`, import.meta.url), 'utf8');

/** The directives of a block, each as its words, and the blocks inside it by their head ("location /api/"). */
function parse(text) {
  const words = text.replace(/^\s*#.*$/gm, '').match(/"[^"]*"|'[^']*'|[{};]|[^\s{};"']+/g);
  const block = () => {
    const found = { directives: [], blocks: new Map() };
    let line = [];
    while (words.length) {
      const word = words.shift();
      if (word === '}') return found;
      if (word === ';') found.directives.push(line);
      else if (word === '{') found.blocks.set(line.join(' '), block());
      if (word === ';' || word === '{') line = [];
      else line.push(word.replace(/^(["'])(.*)\1$/, '$2'));
    }
    return found;
  };
  return block();
}

const server = parse(read('nginx.conf')).blocks.get('server');
const named = (block, name) => block.directives.filter((line) => line[0] === name).map((line) => line.slice(1));
/** nginx's rule: a block with any add_header of its own inherits none. */
const headers = (block) => {
  const own = named(block, 'add_header');
  return new Map((own.length ? own : named(server, 'add_header')).map(([name, ...rest]) => [name, rest]));
};
/** A directive that a block inherits from the server unless it has its own. */
const setting = (block, name) => (named(block, name)[0] ?? named(server, name)[0])?.join(' ');
const location = (path) => server.blocks.get(`location ${path}`);

const SECURITY = [
  ['X-Frame-Options', 'DENY'], ['Content-Security-Policy', "frame-ancestors 'none'"],
  ['X-Content-Type-Options', 'nosniff'], ['Referrer-Policy', 'same-origin'],
];

test('every answer carries the security headers, errors too', () => {
  assert.deepEqual([...server.blocks.keys()], ['location /api/', 'location /assets/', 'location /']);
  for (const [head, block] of [['server', server], ...server.blocks]) {
    for (const [name, value] of SECURITY) assert.deepEqual(headers(block).get(name), [value, 'always'], `${head}: ${name}`);
  }
});

test('the development server sends the same ones', () => {
  const config = read('vite.config.ts');
  for (const [name, value] of SECURITY) {
    assert.ok(config.includes(`'${name}': '${value}'`) || config.includes(`'${name}': "${value}"`), name);
  }
});

test('scripts and styles are compressed and kept; index.html is asked for every time', () => {
  assert.equal(setting(location('/assets/'), 'gzip'), 'on');
  const types = named(server, 'gzip_types')[0];
  for (const type of ['text/css', 'application/javascript', 'text/javascript', 'image/svg+xml']) assert.ok(types.includes(type), type);
  // Not `always`: a 404 for a file that is gone must not be kept.
  assert.deepEqual(headers(location('/assets/')).get('Cache-Control'), ['public, max-age=31536000, immutable']);
  assert.deepEqual(named(location('/assets/'), 'try_files'), [['$uri', '=404']]);
  assert.deepEqual(headers(location('/')).get('Cache-Control'), ['no-cache']);
  assert.deepEqual(named(location('/'), 'try_files'), [['$uri', '$uri/', '/index.html']]);
});

test('chat replies pass through as they are written', () => {
  const api = location('/api/');
  assert.equal(setting(api, 'proxy_buffering'), 'off');
  assert.equal(setting(api, 'gzip'), 'off');
  assert.equal(setting(api, 'proxy_cache'), 'off');
  assert.equal(headers(api).has('Cache-Control'), false, 'the backend says what may be kept');
  assert.ok(!named(server, 'gzip_types')[0].includes('text/event-stream'));
});

test('nginx lets through every upload the backend accepts', () => {
  const constant = (file, name) => {
    const words = readFileSync(new URL(`../../backend/api/${file}`, import.meta.url), 'utf8').match(new RegExp(`^${name} = ([\\d *_]+)`, 'm'))[1];
    return words.replaceAll('_', '').split('*').reduce((product, factor) => product * Number(factor), 1);
  };
  const [size] = named(server, 'client_max_body_size')[0];
  const limit = Number(size.slice(0, -1)) * 1024 * 1024;
  assert.equal(size.at(-1), 'm');
  const pictures = constant('chat.py', 'MAX_IMAGES') * constant('chat.py', 'MAX_IMAGE_BYTES');
  const overhead = 1024 * 1024;    // the form around the files
  assert.ok(pictures >= 80 * 1024 * 1024 && limit > pictures + overhead, 'the pictures of one chat message');
  assert.ok(limit > constant('backtest_data.py', 'MAX_CSV_BYTES') + overhead, 'a file of daily bars');
});
