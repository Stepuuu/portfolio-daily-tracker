// The language of the interface. The Chinese text stays in the code and is the key: `t('总资产')` gives it back unchanged
// in Chinese and looks the English up in src/i18n/en. Pure TypeScript (no React, no `@/` imports) so node tests can load
// it; there, without a page, the language is Chinese. For a sentence with elements in it see lib/i18nRich.ts.
//
// The language is settled once, before any other module of the app is read (index.html chooses it, main.tsx loads the
// dictionary), and a change reloads the page. So labels in module-level tables can use `t` like everything else.
//
// - Put whole sentences in one call, with `{name}` where a value goes: `t('还有 {left} 条', { left })`. English may order
//   them differently, and may choose a word by a number: '{left} more {left:row|rows}'.
// - Where one Chinese word needs two English ones, say which: `tc('verb', '提醒')` looks up 'verb|提醒'.
// - Never pass what a person wrote (names, notes) as the text: only as a value.
export type Language = 'zh' | 'en'
/** What is saved: a language, or 'browser' to follow the browser's. */
export type LanguagePreference = Language | 'browser'
export type Dictionary = Record<string, string>
export type TextValues = Record<string, string | number | null | undefined>

export const LANGUAGE_STORAGE_KEY = 'pdt.language'
/** 'show' while somebody who used the app in Chinese before has not been told that there is an English interface. */
export const LANGUAGE_NOTE_KEY = 'pdt.language-note'
/** Sent with every request when the interface is English; without it the backend answers in Chinese. */
export const LANGUAGE_HEADER = 'X-Tracker-Language'

const page = () => (typeof document === 'undefined' ? null : document.documentElement)

let shown: Language = page()?.lang === 'en' ? 'en' : 'zh'
let dictionary: Dictionary = {}

export function language(): Language {
  return shown
}

/** The locale for sorting names and for the browser's own date formats. */
export function locale(): 'zh-CN' | 'en' {
  return shown === 'en' ? 'en' : 'zh-CN'
}

/** The month in a label, from 10 or '10': its number, as in 10月, or "Oct" in English. */
export function monthWord(month: number | string): string {
  const number = Number(month)
  return (shown === 'en' && 'Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec'.split(' ')[number - 1]) || String(number)
}

/** main.tsx calls it once, before the app is loaded; tests call it to read a module's text in English. */
export function setLanguage(next: Language, words: Dictionary = {}): void {
  shown = next
  dictionary = words
}

/** `{name}`, or `{name:one|many}`: a word chosen by whether the value is 1. */
const SLOT = /\{(\w+)(?::([^{}|]*)\|([^{}|]*))?\}/g

export interface Slot {
  name: string
  /** The words of `{name:one|many}`. */
  words?: [string, string]
}

/** The text cut at its slots. */
export function pieces(text: string): (string | Slot)[] {
  const out: (string | Slot)[] = []
  let from = 0
  for (const match of text.matchAll(SLOT)) {
    if (match.index > from) out.push(text.slice(from, match.index))
    out.push(match[2] === undefined ? { name: match[1] } : { name: match[1], words: [match[2], match[3]] })
    from = match.index + match[0].length
  }
  if (from < text.length) out.push(text.slice(from))
  return out
}

export const isOne = (value: unknown): boolean => value === 1 || value === '1'

/** The text in the shown language, slots and all. A text the dictionary lacks stays Chinese. */
export function lookup(text: string, key = text): string {
  return shown === 'zh' ? text : dictionary[key] ?? text
}

function fill(text: string, values?: TextValues): string {
  if (!values) return text
  return pieces(text)
    .map((piece) => {
      if (typeof piece === 'string') return piece
      const value = values[piece.name]
      return piece.words ? piece.words[isOne(value) ? 0 : 1] : String(value)
    })
    .join('')
}

export function t(text: string, values?: TextValues): string {
  return fill(lookup(text), values)
}

/** `t` for a Chinese text that has another meaning elsewhere. */
export function tc(context: string, text: string, values?: TextValues): string {
  return fill(lookup(text, `${context}|${text}`), values)
}

/**
 * Marks a Chinese text for the dictionary without translating it: one that is stored in the owner's data (always in Chinese,
 * whatever the language) and shown through `t` later.
 */
export const zh = (text: string): string => text

/** The language header for a request, empty in Chinese. */
export function languageHeaders(): Record<string, string> {
  return shown === 'zh' ? {} : { [LANGUAGE_HEADER]: shown }
}

// ---------------------------------------------------------------------------------------------
// The choice

type Store = Pick<Storage, 'getItem' | 'setItem'>

function browserStore(): Store | null {
  try {
    return globalThis.localStorage ?? null
  } catch {
    return null
  }
}

export function readLanguagePreference(store: Store | null = browserStore()): LanguagePreference {
  try {
    const kept = store?.getItem(LANGUAGE_STORAGE_KEY)
    return kept === 'zh' || kept === 'en' ? kept : 'browser'
  } catch {
    return 'browser'
  }
}

/** Saves the choice; the caller reloads the page, which index.html then opens in that language. */
export function saveLanguagePreference(preference: LanguagePreference, store: Store | null = browserStore()): boolean {
  try {
    store?.setItem(LANGUAGE_STORAGE_KEY, preference)
    store?.setItem(LANGUAGE_NOTE_KEY, 'seen')
    return store?.getItem(LANGUAGE_STORAGE_KEY) === preference
  } catch {
    return false
  }
}

export function languageNoteShown(store: Store | null = browserStore()): boolean {
  try {
    return store?.getItem(LANGUAGE_NOTE_KEY) === 'show'
  } catch {
    return false
  }
}

export function dismissLanguageNote(store: Store | null = browserStore()): void {
  try {
    store?.setItem(LANGUAGE_NOTE_KEY, 'seen')
  } catch {
    // It comes back on the next visit.
  }
}
