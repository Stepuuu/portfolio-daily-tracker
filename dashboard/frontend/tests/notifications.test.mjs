// Run from the repository root: node --experimental-strip-types --test "dashboard/frontend/tests/*.test.mjs"
// The bell's paging over GET /api/notifications: first page newest first, polls with after=<cursor>
// (oldest first), older pages with before=<oldest shown>. Nothing is skipped or shown twice.
import assert from 'node:assert/strict';
import test from 'node:test';
import {
  FIRST_PAGE, MAX_KEPT, POLL_MS, POLL_PAGE, addNewer, addOlder, badgeCount, firstPage, markAllRead, markRead, nextPollDelay,
  oldestSeq, rollbackRead, shortBody,
} from '../src/features/notifications/inbox.ts';

const item = (seq, read = false) => ({
  seq, kind: 'alert', level: 'warning', title: `#${seq}`, body: '', data: null, created_at: '2026-11-17T02:00:00Z',
  read_at: read ? '2026-11-17T03:00:00Z' : null,
});

test('of a long text the first and the last line stay in sight', () => {
  // The notification of an evening: news of three companies, then the sale his rule asks for.
  const evening = '示例酒业：18:30 监管问询；示例电子：19:05 业绩预告；示例互联：17:55 停复牌。点开可看标题和原文。\n你的规则要求卖：示例地产。';
  assert.deepEqual(shortBody(evening), { first: evening.split('\n')[0], last: '你的规则要求卖：示例地产。', more: false });
  assert.deepEqual(shortBody('one'), { first: 'one', last: null, more: false });
  assert.deepEqual(shortBody('one\n\ntwo\nthree\n'), { first: 'one', last: 'three', more: true });
  assert.deepEqual(shortBody(''), { first: '', last: null, more: false });
});

test('the first page sets the cursor to the newest seq in the inbox', () => {
  const inbox = firstPage({ items: [item(9), item(7), item(3)], unread: 3, last_seq: 9 });
  assert.deepEqual(inbox.items.map((entry) => entry.seq), [9, 7, 3]);
  assert.equal(inbox.cursor, 9);
  assert.equal(inbox.unread, 3);
  assert.equal(inbox.hasOlder, false);
  // An empty inbox polls from its last seq (rows may have been pruned).
  assert.equal(firstPage({ items: [], unread: 0, last_seq: 12 }).cursor, 12);
  assert.equal(firstPage({ items: Array.from({ length: FIRST_PAGE }, (_, i) => item(100 - i)), unread: 0, last_seq: 100 }).hasOlder, true);
});

test('newer pages arrive oldest first; the cursor moves to the last item; a full page asks again', () => {
  let inbox = firstPage({ items: [item(5)], unread: 1, last_seq: 5 });
  let result = addNewer(inbox, { items: [item(6), item(8)], unread: 3, last_seq: 8 });
  inbox = result.inbox;
  assert.deepEqual(inbox.items.map((entry) => entry.seq), [8, 6, 5]);
  assert.equal(inbox.cursor, 8);
  assert.equal(inbox.unread, 3);
  assert.equal(result.more, false);
  const full = Array.from({ length: POLL_PAGE }, (_, i) => item(9 + i));
  result = addNewer(inbox, { items: full, unread: 203, last_seq: 500 });
  assert.equal(result.more, true);
  assert.equal(result.inbox.cursor, 9 + POLL_PAGE - 1, 'continues from the last item, not from last_seq');
  // An empty poll keeps the cursor; a repeated item is not shown twice.
  assert.equal(addNewer(inbox, { items: [], unread: 3, last_seq: 8 }).inbox.cursor, 8);
  assert.equal(addNewer(inbox, { items: [item(8)], unread: 3, last_seq: 8 }).inbox.items.length, 3);
});

test('a notification that takes the place of another marks it as read on an open page too', () => {
  const inbox = firstPage({ items: [item(6), item(5), item(4)], unread: 3, unread_by_level: { info: 0, warning: 3, critical: 0 }, last_seq: 6 });
  const joined = { ...item(8), created_at: '2026-11-17T13:43:00Z', data: { trading_date: '2026-11-17', replaces: [6, 2] } };
  const { inbox: now } = addNewer(inbox, { items: [joined], unread: 3, unread_by_level: { info: 0, warning: 3, critical: 0 }, last_seq: 8 });
  assert.deepEqual(now.items.map((entry) => [entry.seq, entry.read_at]), [[8, null], [6, '2026-11-17T13:43:00Z'], [5, null], [4, null]]);
  assert.deepEqual([now.unread, now.urgent], [3, 3], 'the counts are those of the server');
  // One he has read keeps its own time, and a damaged field changes nothing.
  assert.equal(addNewer(firstPage({ items: [item(6, true)], unread: 0, last_seq: 6 }), { items: [joined], unread: 1, last_seq: 8 }).inbox.items[1].read_at, '2026-11-17T03:00:00Z');
  assert.equal(addNewer(inbox, { items: [{ ...joined, data: { replaces: 6 } }], unread: 4, last_seq: 8 }).inbox.items[1].read_at, null);
});

test('older pages go below, until a short page', () => {
  const inbox = firstPage({ items: Array.from({ length: FIRST_PAGE }, (_, i) => item(40 - i)), unread: 0, last_seq: 40 });
  assert.equal(oldestSeq(inbox), 21);
  const older = addOlder(inbox, { items: [item(20), item(18)], unread: 0, last_seq: 40 });
  assert.deepEqual(older.items.slice(-2).map((entry) => entry.seq), [20, 18]);
  assert.equal(older.hasOlder, false);
  assert.equal(oldestSeq(firstPage({ items: [], unread: 0, last_seq: 0 })), null);
});

test('marking read updates the item and the unread count', () => {
  const inbox = firstPage({ items: [item(3), item(2), item(1, true)], unread: 2, last_seq: 3 });
  const one = markRead(inbox, 3);
  assert.ok(one.items[0].read_at);
  assert.equal(one.unread, 1);
  assert.equal(markRead(one, 3).unread, 1, 'reading twice changes nothing');
  const all = markAllRead(inbox, 2);
  assert.deepEqual(all.items.map((entry) => Boolean(entry.read_at)), [false, true, true]);
  assert.equal(all.unread, 1);
});

test('badge count', () => {
  assert.equal(badgeCount(0), null);
  assert.equal(badgeCount(-1), null);
  assert.equal(badgeCount(7), '7');
  assert.equal(badgeCount(100), '99+');
});

test('a mark-read the server refused is undone: the rows are unread again, so a click retries', () => {
  const inbox = firstPage({ items: [item(3), item(2), item(1, true)], unread: 2, last_seq: 3 });
  const at = '2026-11-17T03:00:00.000Z';
  const marked = markRead(inbox, 3, at);
  assert.equal(marked.unread, 1);
  const undone = rollbackRead(marked, [3], at, marked);
  assert.equal(undone.items[0].read_at, null, 'unread again');
  assert.equal(undone.unread, 2, 'the badge counts it again');
  // Only the rows this attempt marked: one read earlier stays read.
  assert.ok(undone.items[2].read_at);
  // A server count that arrived meanwhile is already the truth (the server never marked it): kept as is.
  const polled = addNewer(marked, { items: [item(4)], unread: 3, last_seq: 4 }).inbox;
  const afterPoll = rollbackRead(polled, [3], at, marked);
  assert.equal(afterPoll.unread, 3);
  assert.equal(afterPoll.items.find((entry) => entry.seq === 3).read_at, null);
  // Read-all is undone the same way.
  const all = markAllRead(inbox, 3, at);
  const allUndone = rollbackRead(all, [3, 2, 1], at, all);
  assert.deepEqual(allUndone.items.map((entry) => Boolean(entry.read_at)), [false, false, true]);
  assert.equal(allUndone.unread, 2);
});

test('polling backs off on repeated failures, up to five minutes', () => {
  assert.equal(nextPollDelay(0), POLL_MS);
  assert.equal(POLL_MS, 15_000);
  assert.deepEqual([1, 2, 3, 4, 5, 20].map(nextPollDelay), [30_000, 60_000, 120_000, 240_000, 300_000, 300_000]);
});

test('polling keeps a bounded list: the oldest go, and can be loaded again', () => {
  let inbox = firstPage({ items: [item(1)], unread: 0, last_seq: 1 });
  for (let start = 2; start < 2 + 3 * POLL_PAGE; start += POLL_PAGE) {
    const page = Array.from({ length: POLL_PAGE }, (_, i) => item(start + i, true));
    inbox = addNewer(inbox, { items: page, unread: 0, last_seq: start + POLL_PAGE - 1 }).inbox;
  }
  assert.equal(inbox.items.length, MAX_KEPT);
  assert.equal(inbox.items[0].seq, 1 + 3 * POLL_PAGE, 'the newest are kept');
  assert.equal(inbox.hasOlder, true, 'what was dropped is reachable through 加载更早的通知');
  assert.equal(inbox.cursor, 1 + 3 * POLL_PAGE);
});

// Functions added with the reconciliation below; read through the module so the rest of this file runs
// even where they are missing.
const inboxModule = await import('../src/features/notifications/inbox.ts');

test('overlapping reads end as the server confirmed them: a mark-one failing after a mark-all leaves every row read', () => {
  const { confirmRead } = inboxModule;
  const inbox = firstPage({ items: [item(2), item(1)], unread: 2, last_seq: 2 });
  const T1 = '2026-11-17T03:00:00.001Z';
  const T2 = '2026-11-17T03:00:00.002Z';
  const one = markRead(inbox, 1, T1);            // click row 1
  const all = markAllRead(one, 2, T2);           // then 全部已读
  // Mark-all succeeds first, then the single read fails: the server has both rows read.
  const confirmed = confirmRead(all, { upTo: 2 }, { unread: 0 });
  const failedLater = rollbackRead(confirmed, [1], T1, one);
  assert.deepEqual(failedLater.items.map((entry) => Boolean(entry.read_at)), [true, true]);
  assert.equal(failedLater.unread, 0, 'the badge agrees with the rows');
  // The other order: the single read fails first (row 1 unread again), then mark-all is confirmed.
  const failedFirst = rollbackRead(all, [1], T1, one);
  assert.equal(failedFirst.items.find((entry) => entry.seq === 1).read_at, null);
  const settled = confirmRead(failedFirst, { upTo: 2 }, { unread: 0 });
  assert.deepEqual(settled.items.map((entry) => Boolean(entry.read_at)), [true, true]);
  assert.equal(settled.unread, 0);
  // A confirmed single read is not undone by a read-all that failed after it.
  const single = confirmRead(one, { seq: 1 }, { unread: 1 });
  const allOnTop = markAllRead(single, 2, T2);
  const allFailed = rollbackRead(allOnTop, [2, 1], T2, allOnTop);
  assert.deepEqual(allFailed.items.map((entry) => [entry.seq, Boolean(entry.read_at)]), [[2, false], [1, true]]);
  assert.equal(allFailed.unread, 1);
  // Everything still unread when both fail.
  const bothFailed = rollbackRead(rollbackRead(all, [2], T2, all), [1], T1, one);
  assert.deepEqual(bothFailed.items.map((entry) => Boolean(entry.read_at)), [false, false]);
  assert.equal(bothFailed.unread, 2);
});

test('rows loaded with 加载更早的通知 stay through later polls until the panel closes; then the list is bounded again', () => {
  const { releaseOlder } = inboxModule;
  // The newest MAX_KEPT from polling (older ones exist on the server).
  let inbox = firstPage({ items: Array.from({ length: FIRST_PAGE }, (_, i) => item(300 - i, true)), unread: 0, last_seq: 300 });
  inbox = addOlder(inbox, { items: Array.from({ length: MAX_KEPT - FIRST_PAGE }, (_, i) => item(280 - i, true)), unread: 0, last_seq: 300 }, MAX_KEPT - FIRST_PAGE);
  assert.equal(inbox.items.length, MAX_KEPT);
  // The user asks for older ones: twenty more, below the bound.
  inbox = addOlder(inbox, { items: Array.from({ length: FIRST_PAGE }, (_, i) => item(100 - i, true)), unread: 0, last_seq: 300 });
  assert.equal(inbox.items.length, MAX_KEPT + FIRST_PAGE);
  // A poll brings one new notification: nothing the user loaded disappears.
  inbox = addNewer(inbox, { items: [item(301)], unread: 1, last_seq: 301 }).inbox;
  assert.equal(inbox.items.length, MAX_KEPT + FIRST_PAGE + 1);
  assert.equal(oldestSeq(inbox), 81, 'the oldest loaded row is still there');
  // Closing the panel bounds the list again; what was dropped can be loaded again.
  const closed = releaseOlder(inbox);
  assert.equal(closed.items.length, MAX_KEPT);
  assert.equal(closed.items[0].seq, 301);
  assert.equal(closed.hasOlder, true);
  // Later polls bound it as before.
  const polled = addNewer(closed, { items: [item(302)], unread: 2, last_seq: 302 }).inbox;
  assert.equal(polled.items.length, MAX_KEPT);
  // Releasing a list that was never extended changes nothing.
  const small = firstPage({ items: [item(3), item(2)], unread: 0, last_seq: 3 });
  assert.deepEqual(releaseOlder(small).items, small.items);
});

// -- what the bell shows ----------------------------------------------------------------------------------

const { bellOf, confirmRead, releaseOlder } = inboxModule;
const levels = (info, warning = 0, critical = 0) => ({ info, warning, critical });
const of = (seq, level, read = false) => ({ ...item(seq, read), level });

test('information is a dot, warnings and critical notices are a number', () => {
  // Forty-eight briefs that are ready: nothing to count.
  const briefs = Array.from({ length: FIRST_PAGE }, (_, i) => of(48 - i, 'info'));
  const quiet = firstPage({ items: briefs, unread: 48, unread_by_level: levels(48), last_seq: 48 });
  assert.deepEqual(bellOf(quiet), { count: null, dot: true, label: '通知，48 条未读' });
  // A stop-loss alert among them is counted, also when it is not on the page that was loaded.
  const stop = addNewer(quiet, { items: [of(49, 'critical')], unread: 49, unread_by_level: levels(48, 0, 1), last_seq: 49 }).inbox;
  assert.deepEqual(bellOf(stop), { count: '1', dot: false, label: '通知，49 条未读，其中 1 条需要留意' });
  const older = firstPage({ items: briefs, unread: 50, unread_by_level: levels(48, 1, 1), last_seq: 50 });
  assert.equal(bellOf(older).count, '2');
  assert.equal(bellOf(firstPage({ items: [], unread: 300, unread_by_level: levels(0, 300), last_seq: 1 })).count, '99+');
  assert.deepEqual(bellOf(firstPage({ items: [], unread: 0, unread_by_level: levels(0), last_seq: 1 })), { count: null, dot: false, label: '通知' });
  assert.deepEqual(bellOf(null), { count: null, dot: false, label: '通知' });
});

test('reading a row moves the count of its own level, and undoing it moves it back', () => {
  const at = '2026-11-17T03:00:00.000Z';
  const inbox = firstPage({ items: [of(3, 'critical'), of(2, 'info'), of(1, 'warning')], unread: 3, unread_by_level: levels(1, 1, 1), last_seq: 3 });
  assert.equal(bellOf(markRead(inbox, 2)).count, '2', 'information was never in the number');
  const stop = markRead(inbox, 3, at);
  assert.deepEqual([stop.unread, stop.urgent], [2, 1]);
  const undone = rollbackRead(stop, [3], at, stop);
  assert.deepEqual([undone.unread, undone.urgent], [3, 2]);
  const all = markAllRead(inbox, 3, at);
  assert.deepEqual([all.unread, all.urgent], [0, 0]);
  const kept = rollbackRead(all, [3, 2, 1], at, all);
  assert.deepEqual([kept.unread, kept.urgent], [3, 2]);
  // The server's own counts win as soon as they arrive.
  const confirmed = confirmRead(stop, { seq: 3 }, { unread: 9, unread_by_level: levels(8, 1) });
  assert.deepEqual([confirmed.unread, confirmed.urgent], [9, 1]);
  assert.equal(releaseOlder(confirmed).urgent, 1);
});

test('a backend that does not count by level yet: the rows at hand are counted', () => {
  const inbox = firstPage({ items: [of(3, 'critical'), of(2, 'info'), of(1, 'warning', true)], unread: 2, last_seq: 3 });
  assert.deepEqual([inbox.unread, inbox.urgent], [2, 1]);
});

// -- where a notification leads ---------------------------------------------------------------------------

const { inAppHref, notificationTarget } = await import('../src/features/notifications/target.ts');
const PAGES = ['/', '/stock', '/alerts', '/review', '/plans', '/reports', '/reports/:id', '/settings/:section'];
const to = (kind, data) => notificationTarget({ kind, data }, PAGES);

test('an alert opens the stock it is about, a brief notice opens its day', () => {
  assert.equal(to('alert', { ticker: 'SHA:600519', account: '示例账户', rule_id: 3, link: '/alerts' }), '/stock?ticker=SHA:600519');
  assert.equal(to('alert', { ticker: 'NYSE:BRK.B', link: '/alerts' }), '/stock?ticker=NYSE:BRK.B');
  assert.equal(to('routine.premarket', { href: '/review?date=2026-11-17', trading_date: '2026-11-17' }), '/review?date=2026-11-17');
  assert.equal(to('routine.postmarket', { kind: 'postmarket', trading_date: '2026-11-17', run_id: 4 }), '/review?date=2026-11-17', 'a failed run names no address');
  assert.equal(to('routine.postmarket', { trading_date: '2026-11-17&x=1' }), '/review');
});

test('an alert without a stock opens the alerts, and a notice about nothing opens nothing', () => {
  assert.equal(to('alert.digest', { link: '/alerts' }), '/alerts');
  assert.equal(to('alert.monitor', null), '/alerts');
  assert.equal(to('alert', { ticker: 'not a ticker', link: '/alerts' }), '/alerts');
  assert.equal(to('alert', { ticker: 'SHA:600519"><b>' }), '/alerts');
  assert.equal(to('routine.close_snapshot', { kind: 'close_snapshot', trading_date: '2026-11-17' }), null);
  assert.equal(to('something.new', { ticker: 'SHA:600519' }), null);
  assert.equal(to('something.new', { href: '/reports/a-1#risk' }), '/reports/a-1#risk');
});

test('an address outside the app, or one no page exists for, is refused', () => {
  const refused = [
    'https://example.invalid/', 'http://example.invalid', '//example.invalid/alerts', '///example.invalid', '/\\example.invalid', '\\\\example.invalid',
    'javascript:alert(1)', 'data:text/html,x', ' /alerts', '/ale rts', '/\t/example.invalid', '/\n/example.invalid', '/alerts\u0000', 'alerts', '', '?date=1',
    '/nothing-here', '/api/notifications', '/reports/a/b', '/review/../../nothing-here', '/.//example.invalid', '/..//example.invalid', 7, null, undefined, {},
  ];
  for (const href of refused) {
    assert.equal(inAppHref(href, PAGES), null, JSON.stringify(href));
    assert.equal(to('something.new', { href }), null, JSON.stringify(href));
    assert.equal(to('something.new', { link: href }), null, JSON.stringify(href));
    // A refused address never hides the page the kind stands for.
    assert.equal(to('alert', { href, link: href, ticker: 'SHA:600519' }), '/stock?ticker=SHA:600519');
  }
  assert.equal(inAppHref('/review/../alerts?x=1', PAGES), '/alerts?x=1', 'resolved first, then matched');
  assert.equal(inAppHref('/?a=1', PAGES), '/?a=1');
  assert.equal(to('something.new', { href: 'https://example.invalid/', link: '/plans?plan=2' }), '/plans?plan=2');
});
