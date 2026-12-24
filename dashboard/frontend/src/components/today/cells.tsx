// Small renderers shared by the Today components: native-currency money, signed colour, 不可用.
import type { ReactNode } from 'react'
import { UNAVAILABLE, fmtMoney, toneOf } from '@/lib/format'
import { pnlTextClass } from '@/lib/pnlColor'

/** "不可用" in the muted colour: the value is unknown, never 0. */
export const Unavailable = ({ title }: { title?: string }) => <span title={title} className="text-fg-3">{UNAVAILABLE}</span>

/**
 * An amount in its own currency, with its symbol as on every other page; every digit the backend sent (at least
 * two). A price per share in yuan stays a plain number (`fmtPrice`).
 */
export function money(value: string | null | undefined, currency: string, signed = false, title?: string): ReactNode {
  if (value === null || value === undefined) return <Unavailable title={title} />
  return fmtMoney(value, currency, { signed, exact: true })
}

/** A signed figure coloured by direction (red up, green down); null stays 不可用. */
export function signed(text: ReactNode, value: string | null | undefined, title?: string): ReactNode {
  if (value === null || value === undefined) return <Unavailable title={title} />
  return <span className={pnlTextClass(toneOf(value))}>{text}</span>
}

/** Separator dot for one-line lists. */
export const Dot = () => <span aria-hidden className="text-fg-3">·</span>
