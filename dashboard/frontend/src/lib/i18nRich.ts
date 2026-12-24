// `t` for a sentence with elements or other nodes in it: tx('建议 {value}（{label}）', { value: <LongValue … />, label }).
// In Chinese the page gets the same text and elements, in the same order, as the sentence written out in JSX.
import { Fragment, createElement, type ReactNode } from 'react'
import { isOne, lookup, pieces } from './i18n.ts'

export function tx(text: string, values: Record<string, ReactNode>): ReactNode {
  const nodes = pieces(lookup(text)).map((piece) => {
    if (typeof piece === 'string') return piece
    return piece.words ? piece.words[isOne(values[piece.name]) ? 0 : 1] : values[piece.name]
  })
  return createElement(Fragment, null, ...nodes)
}
