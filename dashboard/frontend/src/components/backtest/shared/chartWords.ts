// Numbers and days as the linked chart writes them: on its axes, in the readout, in the table and for a screen reader.
import { axisNumber, axisRatio, fmtCompact, fmtMoney, fmtNumber, fmtPct, priceDigits, type InstrumentKind } from '@/lib/format'
import { language, monthWord, t } from '@/lib/i18n'
import { dayLabel } from '@/components/ui'
import type { ChartWords } from './chartEngine'

const NONE = '—'

/** A price as traded, in the digits of its market; four places at most for a derived one. */
export const priceText = (value: number | null | undefined, digits: number): string => (value === null || value === undefined ? NONE : fmtNumber(value, { digits, exact: digits >= 3 }))
/** A change as a percentage, two places, always with its sign. */
export const changeText = (value: number | null | undefined): string => (value === null || value === undefined ? NONE : fmtPct(value, { ratio: true, signed: true, digits: 2 })) // exact-ok: a change read off the chart
export const shareText = (value: number | null | undefined): string => (value === null || value === undefined ? NONE : fmtPct(value, { ratio: true, digits: 0 })) // exact-ok: a share of the money read off the chart
export const amountText = (value: number | null | undefined, currency: string): string => (value === null || value === undefined ? NONE : fmtMoney(value, currency, { digits: 0 })) // exact-ok: the table and the trades keep the cents
export const volumeText = (value: number | null | undefined): string => (value === null || value === undefined ? NONE : fmtCompact(value))
/** An indicator without a unit (RSI, MACD). */
export const plainText = (value: number | null | undefined): string => (value === null || value === undefined ? NONE : fmtNumber(value, { digits: 2 })) // exact-ok: read off the chart

/** The places of a price: a fund on a mainland exchange has three. `kind` as the service says it. */
export const digitsOf = (currency: string, kind: string | null | undefined): number => priceDigits(currency, (kind ?? undefined) as InstrumentKind | undefined)

export function chartWords(dates: () => string[], currency: string, kind?: string | null): ChartWords {
  const digits = digitsOf(currency, kind)
  const day = (index: number) => dates()[index] ?? ''
  const round = (value: number) => Number(value.toPrecision(12)) // exact-ok: a mark of an axis, without the dust of binary numbers
  return {
    // Not `exact`: a place on the axis is no price, and the library keeps room there for every digit it is given ("4.11111111111111").
    price: (value) => fmtNumber(value, { digits }), // exact-ok: a place on the axis
    priceMark: (value) => (value > 0 ? axisNumber(round(value)) : ''),
    mark: (value) => axisNumber(round(value)),
    net: (value) => changeText(value / 100 - 1),
    netMark: (value) => (value < 0 ? '' : axisRatio(round(value / 100 - 1), { signed: true })),
    percent: (value) => changeText(value / 100).replace('+', ''),
    percentMark: (value) => (value > 0 || value < -100 ? '' : axisRatio(round(value / 100))),
    number: plainText,
    volume: volumeText,
    day: (index) => (day(index) ? dayLabel(day(index)) : ''),
    tick: (index, weight) => {
      const [year, month, date] = day(index).split('-')
      if (!year) return ''
      if (weight === 'year') return year
      if (weight === 'day') return `${month}-${date}`
      return language() === 'en' ? monthWord(month) : t('{month}月', { month: monthWord(month) })
    },
  }
}
