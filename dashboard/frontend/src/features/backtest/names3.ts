// The names the service keeps are the Chinese ones, also those of American companies: 苹果 for AAPL. On an English page such a stock goes by
// its code. Nothing the person wrote himself is touched: no strategy text, no name of a strategy, no note.
// Pure TypeScript so node tests can load it.
import { language } from '../../lib/i18n.ts'

type Json = null | string | number | boolean | Json[] | { [key: string]: Json }

const CHINESE = /[\u3400-\u9fff]/
/** Sentences and titles of the service, in which a stock's name can stand. */
const TEXTS = new Set(['title', 'text', 'detail', 'message', 'summary', 'note', 'end_note', 'label', 'dividends_note', 'data_note', 'reason', 'save_note', 'stage_text', 'hold_note', 'counts_text'])
/** Lists of such sentences. */
const LISTS = new Set(['warnings', 'caveats', 'notes'])
/** What the person wrote, and what is sent back as it came. */
const OWN = new Set(['code', 'rule', 'source', 'request', 'params', 'python'])

const isStock = (item: { [key: string]: Json }): item is { ticker: string; name: string } =>
  typeof item.ticker === 'string' && item.ticker.startsWith('US:') && typeof item.name === 'string' && CHINESE.test(item.name)

/** The answer with the American stocks by their codes: no name, and the code in the sentences. The same object when there are none. */
export function englishNames<T>(answer: T): T {
  const names = new Map<string, string>()
  const look = (value: Json) => {
    if (Array.isArray(value)) { if (typeof value[0] === 'object') value.forEach(look); return }
    if (!value || typeof value !== 'object') return
    if (isStock(value)) names.set(value.name, value.ticker.slice(3))
    for (const [key, item] of Object.entries(value)) if (!OWN.has(key)) look(item)
  }
  look(answer as Json)
  if (!names.size) return answer
  // The longer name first: one can begin with another.
  const known = [...names].sort((a, b) => b[0].length - a[0].length)
  const said = (text: string) => known.reduce((rest, [name, code]) => rest.split(name).join(code), text)
  const turn = (value: Json, key: string): Json => {
    if (typeof value === 'string') return TEXTS.has(key) ? said(value) : value
    // A row of a comparison, one cell to a run: the stock stands there alone. What only has the name in it can be the person's own.
    if (key === 'values' && Array.isArray(value)) return value.map((item) => (typeof item === 'string' ? names.get(item) ?? item : item))
    if (Array.isArray(value)) return typeof value[0] === 'object' ? value.map((item) => turn(item, key)) : LISTS.has(key) ? value.map((item) => (typeof item === 'string' ? said(item) : item)) : value
    if (!value || typeof value !== 'object') return value
    const out = Object.fromEntries(Object.entries(value).map(([own, item]) => [own, OWN.has(own) ? item : turn(item, own)]))
    return isStock(value) ? { ...out, name: null } : out
  }
  return turn(answer as Json, '') as T
}

/** The name of a stock for this page: null where its code is to stand for it. */
export const nameFor = (ticker: string, name: string | null | undefined, english = language() === 'en'): string | null =>
  (!name || (english && ticker.startsWith('US:') && CHINESE.test(name)) ? null : name)
