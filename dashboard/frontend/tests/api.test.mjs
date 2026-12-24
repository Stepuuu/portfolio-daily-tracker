// Run from the repository root: node --experimental-strip-types --test "dashboard/frontend/tests/*.test.mjs"
// The API client: an answer that is not data is an error in Chinese instead of a page that breaks on it, and what
// the web framework or axios says in English never reaches the person.
import assert from 'node:assert/strict';
import test from 'node:test';
import api, { getApiErrorMessage, httpStatus } from '../src/services/api.ts';

const answering = (status, data, headers = {}) => async (config) => {
  const response = { status, statusText: '', headers, config, data };
  if (status < 400) return response;
  throw Object.assign(new Error(`Request failed with status code ${status}`), { isAxiosError: true, code: 'ERR_BAD_REQUEST', config, response });
};

const quiet = async (task) => {
  const { error } = console;
  console.error = () => {};
  try { return await task(); } finally { console.error = error; }
};

const failure = (adapter, options = {}) => quiet(() => api.get('/today', { adapter, ...options }).then(() => assert.fail('no error'), (error) => error));

test('a 200 answer that is not data is an error with a Chinese message, and its outcome is unknown', async () => {
  for (const body of ['<!doctype html><title>login</title>', '']) {
    const error = await failure(answering(200, body, { 'content-type': 'text/html' }));
    assert.match(getApiErrorMessage(error), /^后端返回的不是数据/);
    assert.equal(httpStatus(error), undefined, 'a write behind it is not taken as refused');
  }
  // Data, a null, an empty 204 and a file asked for as one are answers.
  assert.deepEqual((await api.get('/x', { adapter: answering(200, '{"items":[]}') })).data, { items: [] });
  assert.equal((await api.get('/x', { adapter: answering(200, 'null') })).data, null);
  assert.equal((await api.delete('/x', { adapter: answering(204, '') })).status, 204);
  assert.equal((await api.get('/x', { adapter: answering(200, 'a,b'), responseType: 'text' })).data, 'a,b');
});

test('no English from the framework or from axios in a message', async () => {
  const message = async (status, data) => getApiErrorMessage(await failure(answering(status, data)));
  assert.match(await message(404, { detail: 'Not Found' }), /^没有找到.*404/);
  assert.match(await message(404, '<html>Not Found</html>'), /^没有找到.*404/);
  assert.equal(await message(404, { detail: '交易计划不存在。请刷新列表。' }), '交易计划不存在。请刷新列表。', 'the backend\'s own words stay');
  assert.equal(await message(405, { detail: 'Method Not Allowed' }), '请求失败（405），请稍后重试');
  assert.equal(await message(413, '<html>413 Request Entity Too Large</html>'), '上传的内容太大，请减少或缩小文件后再试');
  assert.equal(await message(413, { detail: '单张图片不能超过 10 MB。' }), '单张图片不能超过 10 MB。');
  assert.equal(await message(500, { detail: 'Internal Server Error' }), '服务器出错（500），请稍后再试');
  assert.equal(await message(409, {}), '请求失败（409），请稍后重试');
  assert.equal(getApiErrorMessage(Object.assign(new Error('Network Error'), { code: 'ERR_NETWORK' })), '连接不上后端，请检查网络后重试');
  assert.equal(getApiErrorMessage(Object.assign(new Error('timeout of 10000ms exceeded'), { code: 'ECONNABORTED' })), '请求超时，请稍后重试');
  assert.equal(getApiErrorMessage(new Error('结果未知的说明')), '结果未知的说明', 'an error of the page\'s own keeps its text');
});
