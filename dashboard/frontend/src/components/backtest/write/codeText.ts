// What the page has to know about the text of a strategy without asking the service: the name it gives itself, whether it is written as a
// function or as a class, and the number of a parameter. Pure TypeScript so node tests can load it.
export type Form = 'function' | 'class'

/** 名称 = "…" on a line of its own, as the service finds it (strategies/library.py `_named`). */
const NAME = /^([ \t]*(?:名称|name)[ \t]*=[ \t]*)(["'])([^"'\n]*)\2/m // zh-ok: a name of the strategy language

/** The name the text gives itself; null when it has none. */
export const nameIn = (code: string): string | null => NAME.exec(code)?.[3].trim() || null

/** The text under another name. One without a name gets the line after its imports. */
export function renamed(code: string, name: string): string {
  const text = JSON.stringify(name)
  if (NAME.test(code)) return code.replace(NAME, (_all, before: string) => `${before}${text}`)
  const lines = code.split('\n')
  let at = 0
  lines.forEach((line, index) => { if (/^(from|import)\s/.test(line)) at = index + 1 })
  lines.splice(at, 0, ...(at ? [''] : []), `名称 = ${text}`, ...(at || !lines[0]?.trim() ? [] : [''])) // zh-ok: a name of the strategy language
  return lines.join('\n')
}

export const formIn = (code: string): Form => (/^\s*class\s+[^\s(:]+\s*\(\s*\w*Strategy\b/m.test(code) ? 'class' : 'function')

/** `fast=Param(10, …)`: the first number of the parameter, or its `default=`. */
const paramAt = (key: string) => new RegExp(`(\\b${key.replace(/[^\p{L}\p{N}_]/gu, '')}\\s*=\\s*(?:Param|参数)\\(\\s*(?:(?:default|默认)\\s*=\\s*)?)([^,)\\s]+)`, 'u') // zh-ok: names of the strategy language

/** The text with another default for a parameter; null when it is not written as Param(…) there. */
export function withDefault(code: string, key: string, value: string): string | null {
  const pattern = paramAt(key)
  return pattern.test(code) ? code.replace(pattern, (_all, before: string) => `${before}${value}`) : null
}

export interface Change { from: number; to: number; insert: string }

/** The one stretch in which two texts differ, so that an editor changes only that and the cursor stays where it is. */
export function difference(before: string, after: string): Change | null {
  if (before === after) return null
  const most = Math.min(before.length, after.length)
  let from = 0
  while (from < most && before[from] === after[from]) from += 1
  let end = 0
  while (end < most - from && before[before.length - 1 - end] === after[after.length - 1 - end]) end += 1
  return { from, to: before.length - end, insert: after.slice(from, after.length - end) }
}

/** The text a file is saved with: one line end at the end, as the service writes it. */
export const asSaved = (code: string): string => (code === '' || code.endsWith('\n') ? code : `${code}\n`)

/** Offsets of a place given by line and column (1-based), held inside the text; without a column the words of the line. */
export function rangeOf(code: string, line: number | null, column: number | null, end: number | null): { from: number; to: number } | null {
  if (line === null) return null
  const lines = code.split('\n')
  const row = Math.min(Math.max(line, 1), lines.length) - 1
  const start = lines.slice(0, row).reduce((sum, text) => sum + text.length + 1, 0)
  const text = lines[row]
  if (column === null) {
    const indent = text.length - text.trimStart().length
    return { from: start + indent, to: start + Math.max(text.trimEnd().length, indent) }
  }
  const from = Math.min(column - 1, text.length)
  return { from: start + from, to: start + Math.min(Math.max(end === null ? from + 1 : end - 1, from + 1), Math.max(text.length, from)) }
}

/** The text without the name it gives itself: another name is not another strategy. */
export const nameless = (code: string): string => code.replace(NAME, (_all, before: string) => `${before}""`)

/**
 * What is pasted, as the editor takes it: tabs and the spaces of web pages become plain ones, and what only marks the text as code is left out:
 * the ``` around a block, and the >>> of an example.
 */
export function pasted(text: string): string {
  const plain = text.replace(/\r\n?/g, '\n').replace(/\t/g, '    ').replace(/[\u00a0\u2002\u2003\u202f]/g, ' ').replace(/[\u200b\ufeff]/g, '').replace(/^[ \u3000]+/gm, (indent) => indent.replace(/\u3000/g, '  '))
  const block = /^\s*```[\w+-]*[ ]*\n([\s\S]*?)\n?```\s*$/.exec(plain)
  const code = block && !block[1].includes('```') ? `${block[1]}\n` : plain
  const lines = code.split('\n')
  const marked = lines.filter((line) => line.trim())
  return marked.length && marked.every((line) => /^(>>>|\.\.\.)( |$)/.test(line)) ? lines.map((line) => line.replace(/^(>>>|\.\.\.) ?/, '')).join('\n') : code
}

/** A short name for a text, to tell two apart (not a secret). */
export function shortHash(text: string): string {
  let [a, b] = [0xdeadbeef, 0x41c6ce57]
  for (let at = 0; at < text.length; at += 1) {
    const code = text.charCodeAt(at)
    a = Math.imul(a ^ code, 2654435761)
    b = Math.imul(b ^ code, 1597334677)
  }
  a = Math.imul(a ^ (a >>> 16), 2246822507) ^ Math.imul(b ^ (b >>> 13), 3266489909)
  b = Math.imul(b ^ (b >>> 16), 2246822507) ^ Math.imul(a ^ (a >>> 13), 3266489909)
  return ((b >>> 0).toString(36) + (a >>> 0).toString(36))
}
