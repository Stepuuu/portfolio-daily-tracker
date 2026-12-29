import test, { after } from 'node:test'
import assert from 'node:assert/strict'
import { setLanguage } from '../src/lib/i18n.ts'
import english from '../src/i18n/en/microstructure.ts'
import {
  active, defaults, draftOf, eventWarning, limits, mappingProblem, optional, parsed, readColumns, required,
} from '../src/features/microstructure.ts'

after(() => setLanguage('zh'))

test('training settings preserve the selected model and zero costs on round trips', () => {
  const params = { ...defaults, model: 'linear', seed: 0, fee_bps: 0, threshold_bps: 0, slippage_bps: 0 }
  assert.deepEqual(parsed(draftOf(params)), { params, errors: {} })
  assert.equal(parsed(draftOf()).params.model, 'sequence')
  assert.deepEqual(parsed(draftOf()).errors, {})
})

test('all numeric training fields reject missing and out-of-range values', () => {
  for (const [key, [min, max, integer]] of Object.entries(limits)) {
    const error = (value) => parsed({ ...draftOf(), [key]: String(value) }).errors[key]
    for (const value of [min, max]) assert.equal(error(value), undefined, key)
    for (const value of ['', ' ', '-1', 'Infinity', '1e3', 'NaN', min - 0.1, max + 1]) assert.ok(error(value), key)
    if (integer) assert.ok(error(min + 0.2), key)
  }
})

test('inspect the first record only, preserving commas, escaped quotes and local column names', () => {
  assert.deepEqual(readColumns('\uFEFFsymbol,"time, local","price ""raw""",数量\r\nDEMO,1,2,3'), ['symbol', 'time, local', 'price "raw"', '数量'])
  for (const header of ['symbol,SYMBOL', 'ask, ask ', '"unclosed', '', 'price,,timestamp', 'x'.repeat(101), Array.from({ length: 65 }, (_, i) => i).join(',')]) {
    assert.deepEqual(readColumns(header), [])
  }
})

test('mappings require complete event columns and paired depth, allowing explicitly ignored fields', () => {
  const map = Object.fromEntries([...required, ...optional].map((key) => [key, required.includes(key) ? key : '']))
  assert.equal(mappingProblem(map), null)
  assert.ok(mappingProblem({ ...map, ticker: '' }))
  assert.ok(mappingProblem({ ...map, ticker: 'price' }))
  assert.ok(mappingProblem({ ...map, bid_size: 'BidQty' }))
  assert.equal(mappingProblem({ ...map, bid_size: 'BidQty', ask_size: 'AskQty' }), null)
})

test('only queued or running experiments need polling, data quality warnings follow the UI language', () => {
  assert.deepEqual(['queued', 'running', 'cancelled', 'failed', 'completed'].map((status) => active({ status })), [true, true, false, false, false])
  setLanguage('en', english)
  assert.match(eventWarning('序号存在缺口，样本不会跨越这些缺口。'), /gaps/)
  assert.equal(eventWarning('uncategorized warning'), 'uncategorized warning')
})
