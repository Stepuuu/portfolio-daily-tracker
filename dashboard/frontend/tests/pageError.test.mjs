// Run from the repository root: node --experimental-strip-types --test "dashboard/frontend/tests/*.test.mjs"
// A page whose file is gone after an update: which errors mean that, and the guard that keeps the automatic reload
// from repeating (src/components/shell/pageError.ts). Also what the frame remembers for 返回 (scrollMemory.ts) and
// which requests are repeated (queryDefaults.ts).
import assert from 'node:assert/strict';
import { register } from 'node:module';
import test from 'node:test';
import { RELOAD_AGAIN_MS, RELOAD_KEY, claimReload, isChunkError } from '../src/components/shell/pageError.ts';

register('./tsxHooks.mjs', import.meta.url);
const { MAX_POSITIONS, remember, startingTop } = await import('../src/components/shell/scrollMemory.ts');

function storage(initial = {}) {
  const values = new Map(Object.entries(initial));
  return { getItem: (key) => values.get(key) ?? null, setItem: (key, value) => void values.set(key, String(value)), values };
}

const NOW = Date.parse('2026-11-17T02:00:00Z');

test('a page file that cannot be loaded is told from a page that failed while it was drawn', () => {
  for (const message of [
    'Failed to fetch dynamically imported module: http://app.invalid/assets/Brief-B1a2.js',   // Chrome, Edge
    'error loading dynamically imported module: http://app.invalid/assets/Brief-B1a2.js',     // Firefox
    'Importing a module script failed.',                                                      // Safari
    "'text/html' is not a valid JavaScript MIME type.",                                     // Safari, a page instead of the file
    'Unable to preload CSS for /assets/Brief-B1a2.css',                                       // Vite
  ]) assert.equal(isChunkError(new TypeError(message)), true, message);
  for (const error of [new TypeError("Cannot read properties of undefined (reading 'items')"), new Error('Failed to fetch'), 'text', null, undefined]) {
    assert.equal(isChunkError(error), false, String(error));
  }
});

test('the app reloads itself once: the next failure within the hour shows the message instead', () => {
  const store = storage();
  assert.equal(claimReload(store, NOW, false), true);
  assert.equal(store.values.get(RELOAD_KEY), String(NOW), 'written down before the reload');
  // The page fails again right after the reload, and again, and again: no loop.
  for (const later of [0, 1, 1000, 60_000, RELOAD_AGAIN_MS - 1]) assert.equal(claimReload(store, NOW + later, false), false, `${later} ms later`);
  // Another update some hours later is a new case.
  assert.equal(claimReload(store, NOW + RELOAD_AGAIN_MS, false), true);
  assert.equal(claimReload(store, NOW + RELOAD_AGAIN_MS + 1, false), false);
});

test('never over an open dialog or a message being written, and that uses nothing up', () => {
  const store = storage();
  assert.equal(claimReload(store, NOW, true), false);
  assert.equal(store.values.size, 0);
  assert.equal(claimReload(store, NOW, false), true);
});

test('when the note cannot be kept there is no reload: it could repeat for ever', () => {
  assert.equal(claimReload(undefined, NOW, false), false);
  assert.equal(claimReload({ getItem: () => { throw new Error('denied'); }, setItem: () => {} }, NOW, false), false);
  assert.equal(claimReload({ getItem: () => null, setItem: () => { throw new Error('full'); } }, NOW, false), false);
  assert.equal(claimReload({ getItem: () => null, setItem: () => {} }, NOW, false), false, 'a storage that forgets');
  // A note that cannot be read, or one from the future (the clock was set back), counts as recent.
  assert.equal(claimReload(storage({ [RELOAD_KEY]: 'soon' }), NOW, false), false);
  assert.equal(claimReload(storage({ [RELOAD_KEY]: String(NOW + 5) }), NOW, false), false);
});

test('back returns to where the page was left; a link opens a page at its top', () => {
  assert.equal(startingTop('POP', false, 640), 640);
  assert.equal(startingTop('POP', false, undefined), 0);
  assert.equal(startingTop('PUSH', false, 640), 0);
  assert.equal(startingTop('REPLACE', false, 640), 0);
  // A filter or a tab in the address of the same page: nothing moves.
  for (const navigation of ['PUSH', 'REPLACE', 'POP']) assert.equal(startingTop(navigation, true, 640), null);
});

test('positions are kept for a bounded number of history entries, the latest used stay', () => {
  const positions = new Map();
  for (let index = 0; index < MAX_POSITIONS; index += 1) remember(positions, `k${index}`, index);
  remember(positions, 'k0', 7);
  remember(positions, 'new', 1);
  assert.equal(positions.size, MAX_POSITIONS);
  assert.equal(positions.get('k0'), 7);
  assert.equal(positions.has('k1'), false);
});

test('a request is repeated once after a network failure or a server error, never after a refusal', async () => {
  const { retryOnce } = await import('../src/components/shell/queryDefaults.ts');
  const answer = (status) => ({ response: { status } });
  assert.equal(retryOnce(0, new Error('Network Error')), true);
  for (const status of [500, 502, 503, 504]) assert.equal(retryOnce(0, answer(status)), true, String(status));
  for (const status of [400, 401, 403, 404, 409, 422, 429]) assert.equal(retryOnce(0, answer(status)), false, String(status));
  assert.equal(retryOnce(1, new Error('Network Error')), false, 'once');
  assert.equal(retryOnce(1, answer(503)), false, 'once');
});
