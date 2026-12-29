import { test } from 'node:test'
import assert from 'node:assert/strict'
import { citedWeight, mentions, universe } from '../src/features/portfolioResearch/model.ts'

const holdings = [
  { ticker: 'HKG:01234', name: 'Example', account: 'A', weight_pct: 20, account_weight_pct: 50 },
  { ticker: 'HKG:1234', name: 'Example', account: 'B', weight_pct: 15, account_weight_pct: 25 },
  { ticker: 'NASDAQ:EXAMPLE', name: 'Another', account: 'B', weight_pct: 45, account_weight_pct: 75 },
  { ticker: 'NYSE:ABC', name: 'ABC', account: 'A', weight_pct: 20, account_weight_pct: 50 },
]

test('a cross-account position is offered once, with the denominator of the selected scope', () => {
  const rows = universe({ holdings }, null)
  assert.equal(rows.length, 3)
  assert.deepEqual(rows.map((item) => item.weight_pct), [45, 35, 20])
  assert.deepEqual(universe({ holdings }, 'B').map((item) => item.weight_pct), [75, 25])
  const point = { tickers: ['HKG:1234', 'HKG:01234', 'NYSE:ABC'] }
  assert.equal(citedWeight(point, rows), 55)
  assert.equal(mentions(point, 'HKG:01234'), true)
  assert.equal(mentions(point, 'NASDAQ:EXAMPLE'), false)
})

test('an unpriced or unidentified exposure cannot be shown as a smaller known one', () => {
  const rows = universe({ holdings: [...holdings, { ticker: 'HKG:1234', account: 'C', weight_pct: null }] }, null)
  assert.equal(citedWeight({ tickers: ['NYSE:ABC', 'HKG:1234'] }, rows), null)
  assert.equal(citedWeight({ tickers: ['NYSE:ABC', 'NYSE:UNKNOWN'] }, rows), null)
  assert.equal(citedWeight({ tickers: [] }, rows), null)
})
