// What the editor offers while one types: the names a strategy can use, from the table of 说明, with their explanation; the strategy's own names;
// and nothing inside a text or a comment. Pure TypeScript so node tests can load it; the CodeMirror part is in editorSetup.ts.
import { t } from '../../../lib/i18n.ts'
import type { Entry, Owner } from './reference.ts'

export interface Offer {
  label: string
  /** Beside the name in the list: 均线. */
  detail: string
  /** What is put in. `${2:20}` is the second value, ready to be typed over: Tab goes to the next. */
  insert: string
  kind: 'function' | 'value' | 'part' | 'own' | 'word'
  entry: Entry | null
}

const NAME = '[\\p{L}_][\\p{L}\\p{N}_]*'
const OWNED = new RegExp(`((?:self|bars)(?:\\.(?:data|I|position|p))?)\\.(${NAME})?$`, 'u')
const COLUMN = new RegExp(`(?:bars\\.\\w+|\\w+\\([^()]*\\)|${NAME})\\.(${NAME})?$`, 'u')
const WORD = new RegExp(`(?:^|[^.\\p{L}\\p{N}_])(${NAME})$`, 'u')

/** The names a class gives itself: self.ma = … */
export const ownNames = (code: string): string[] =>
  [...new Set([...code.matchAll(new RegExp(`self\\.(${NAME})(?=\\s*(?:,\\s*self\\.${NAME}\\s*)*=(?!=))`, 'gu'))].map((match) => match[1]))]
/** Its parameters: days = Param(…), or days=Param(…) between the brackets of position. */
export const paramNames = (code: string): string[] =>
  [...new Set([...code.matchAll(new RegExp(`(${NAME})\\s*=\\s*(?:Param|参数)\\(`, 'gu'))].map((match) => match[1]))] // zh-ok: names of the strategy language

/** The brackets the cursor stands in: `buy(` or `sell(`, when they are the innermost open ones. */
function callAround(line: string): Owner | null {
  let depth = 0
  for (let at = line.length - 1; at >= 0; at -= 1) {
    if (line[at] === ')') depth += 1
    else if (line[at] === '(') {
      if (depth === 0) return /self\.buy$/.test(line.slice(0, at)) ? 'buy(' : /self\.sell$/.test(line.slice(0, at)) ? 'sell(' : null
      depth -= 1
    }
  }
  return null
}

/** "(bars.close, 20)" with each value a field: `${1:bars.close}`, `${2:20}`; a value only the person knows is left empty. The last Tab leaves the brackets. */
function asFields(inside: string): string {
  let place = 0
  const field = (value: string) => '${' + `${(place += 1)}:${value}}`
  const fields = inside.replace(/[^(),\s][^(),]*/g, (value) => field(/…|^(a|b|enter|leave)$/.test(value.trim()) ? '' : value.trim()))
  return place ? fields + field('') : fields
}

const offerOf = (entry: Entry): Offer => {
  const { owner, word, shown, label: detail } = entry
  if (owner === 'buy(' || owner === 'sell(') return { label: `${word}=`, detail, entry, kind: 'part', insert: `${word}=` }
  if (owner === 'column') return { label: word, detail, entry, kind: 'function', insert: word + asFields('(…)') }
  const at = shown.indexOf('(', shown.lastIndexOf(word))
  const call = at >= 0 && owner !== 'def'
  return { label: word, detail, entry, kind: call ? 'function' : 'value', insert: call ? word + asFields(shown.slice(at)) : word }
}

const PYTHON = ['if', 'elif', 'else:', 'and', 'or', 'not', 'return', 'for', 'in', 'def', 'class', 'True', 'False', 'None', 'import', 'from', 'while', 'pass']

/**
 * What fits before the cursor: `from` counts back from it. `asked`: the person called for the list; otherwise a word of its own needs a
 * letter first. Null: nothing to offer.
 */
export function offersAt(line: string, code: string, entries: Entry[], asked = false): { length: number; offers: Offer[] } | null {
  const own = (names: string[], detail: string): Offer[] => names.map((label) => ({ label, detail, insert: label, kind: 'own', entry: null }))
  const of = (owner: Owner) => entries.filter((entry) => entry.owner === owner && entry.word && entry.group !== 'forms').map(offerOf)
  const owned = OWNED.exec(line)
  if (owned) {
    const owner = owned[1] as Owner
    const offers = owner === 'self.p' ? own(paramNames(code), t('参数'))
      : [...(owner === 'self' ? [...own(paramNames(code), t('参数')), ...own(ownNames(code).filter((name) => !paramNames(code).includes(name)), t('自己的'))] : []), ...of(owner)]
    return offers.length ? { length: owned[2]?.length ?? 0, offers } : null
  }
  const column = COLUMN.exec(line)
  if (column && !/\d\.$/.test(line)) {
    const offers = entries.some(({ form }) => form === 'function') ? of('column') : []
    return offers.length ? { length: column[1]?.length ?? 0, offers } : null
  }
  const word = WORD.exec(line)
  const call = callAround(line)
  if (!word && !asked && !(call && /[(,]\s*$/.test(line))) return null
  const parts = call && /[(,]\s*[\p{L}_]*$/u.test(line) ? of(call) : []
  if (call && parts.length && !word) return { length: 0, offers: parts }
  const roots: Offer[] = entries.some(({ form, group }) => form === 'class' && group === 'orders')
    ? [{ label: 'self', detail: t('这个策略'), insert: 'self.', kind: 'value', entry: null }]
    : [{ label: 'bars', detail: t('行情'), insert: 'bars.', kind: 'value', entry: null }]
  return {
    length: word?.[1].length ?? 0,
    offers: [...parts, ...roots, ...own(paramNames(code), t('参数')), ...of(''), ...PYTHON.map((label): Offer => ({ label, detail: '', insert: label, kind: 'word', entry: null }))],
  }
}
