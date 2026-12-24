// Run from the repository root: node --experimental-strip-types --test "dashboard/frontend/tests/*.test.mjs"
// 对话历史: the words of a saved day and the messages a continued day puts back into the chat.
import assert from 'node:assert/strict';
import test from 'node:test';
import { conversationDay, conversationTime, fileSize, resumedMessages } from '../src/lib/conversationHistory.ts';

test('a saved day is named by its own date in every time zone', () => {
  const zone = process.env.TZ;
  try {
    for (const where of ['Asia/Shanghai', 'America/Los_Angeles', 'UTC']) {
      process.env.TZ = where;
      assert.equal(conversationDay('2026-12-22'), '2026年12月22日星期二', where);
    }
  } finally {
    if (zone === undefined) delete process.env.TZ;
    else process.env.TZ = zone;
  }
  assert.equal(conversationDay('notes'), 'notes', 'a file that is not named after a day keeps its name');
});

test('a turn without a readable time shows none, and sizes are short', () => {
  assert.equal(conversationTime('2026-12-22T10:05:00'), '10:05');
  assert.equal(conversationTime(''), '');
  assert.deepEqual([512, 2048, 3 * 1024 * 1024].map(fileSize), ['512 B', '2.0 KB', '3.0 MB']);
});

test('a continued day comes back as questions with their pictures, and answers', () => {
  const at = '2026-12-22T10:05:00';
  assert.deepEqual(resumedMessages([
    { timestamp: at, user: '这是什么', assistant: '一张图', image_paths: ['a.png', 'b.png'] },
    { timestamp: at, user: '谢谢', assistant: '不客气', image_paths: [] },
  ]), [
    { role: 'user', content: '这是什么', timestamp: at, images: ['/api/chat/conversation-images/a.png', '/api/chat/conversation-images/b.png'] },
    { role: 'assistant', content: '一张图', timestamp: at },
    { role: 'user', content: '谢谢', timestamp: at },
    { role: 'assistant', content: '不客气', timestamp: at },
  ]);
});
