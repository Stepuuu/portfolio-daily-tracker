import type { ReactNode } from 'react'

/** A day ("2026-03-13", "03-13") or a span of them must not break at its hyphens. */
const DAY = /(\d{4}-\d{2}-\d{2}|(?<![\d-])\d{2}-\d{2}(?![\d-]))/

/**
 * Text for a line that may wrap: a date stays in one piece, and a " · " goes to the next line together with what
 * follows it, instead of ending a line on its own. Anything that is not plain text comes back as it is.
 */
export function wrapText(text: ReactNode): ReactNode {
  if (typeof text !== 'string') return text
  const parts = text.replace(/ · /g, ' ·\u00a0').split(DAY)
  if (parts.length === 1) return parts[0]
  return parts.map((part, index) => (index % 2 ? <span key={index} className="whitespace-nowrap">{part}</span> : part))
}
