// Amounts in 万 for 收益与回撤, where many large figures stand side by side or inside a sentence. Under 1万 the full
// amount is shown, and the full value is always one tap away (`full`, for LongValue). Decimal strings are formatted digit
// by digit by lib/format.ts; a missing value is "不可用", never a zero.
import { UNAVAILABLE, fmtAmount, fmtCompact, type NumericInput, type Shown } from './format.ts'

/** What lib/format.ts puts after a figure it shortened. */
const SHORTENED = /[万亿KMB]$/ // zh-ok: units

/** "¥1,310.17万", "¥9,812.40"; signed "+¥44.83万". */
export function fmtWan(value: NumericInput, options: { signed?: boolean } = {}): Shown {
  const exact = fmtAmount(value, 'CNY', options)
  const text = fmtCompact(value, 'CNY', options)
  if (text === UNAVAILABLE || !SHORTENED.test(text)) return exact
  const full = exact.full ?? exact.text
  return { text, full, label: full }
}

/**
 * A formatter for amounts that stand under each other: one unit for all of them, 万 as soon as one of them has five
 * digits before the point ("¥0.98万" beside "¥3.94万"), else the full amounts. With `full` (a wide screen) always the
 * full amounts.
 */
export function wanColumn(values: NumericInput[], full = false): (value: NumericInput, options?: { signed?: boolean }) => Shown {
  const wan = !full && values.some((value) => SHORTENED.test(fmtCompact(value)))
  return (value, options = {}) => {
    const exact = fmtAmount(value, 'CNY', options)
    if (!wan || exact.text === UNAVAILABLE) return exact
    const whole = exact.full ?? exact.text
    const text = fmtCompact(value, 'CNY', { ...options, column: true })
    // A few yuan would read as nothing.
    if (/\D0\.00[万K]$/.test(text)) return exact // zh-ok: a unit
    return { text, full: whole, label: whole }
  }
}

/** `fmtWan` with "+" before a gain. */
export const fmtSignedWan = (value: NumericInput): Shown => fmtWan(value, { signed: true })
