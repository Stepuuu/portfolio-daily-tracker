// How a record's figures are written, the same in the list, on a card, under a re-run and in a comparison.
import { AlertTriangle } from 'lucide-react'
import { cx } from '@/components/ui'
import { fmtNumber, toneOf } from '@/lib/format'
import { pnlTextClass } from '@/lib/pnlColor'
import type { HistoryRow3, Trust } from '@/features/backtest/contract'
import { marksOf } from '@/features/backtest/records'
import { verdictWord } from '@/features/backtest/words3'
import { t } from '@/lib/i18n'
import { changeText } from '../shared/chartWords'
import { StatusIcon } from '../shared/TrustPanel'

export const NONE = '—'

/** A change with its colour; `quiet`: a figure nobody should go by has none. */
export function Change({ value, tone = true, quiet = false }: { value: number | null | undefined; tone?: boolean; quiet?: boolean }) {
  const text = changeText(value)
  return <span className={text === NONE || quiet ? 'text-fg-3' : tone ? pnlTextClass(toneOf(text)) : 'text-fg'}>{text}</span>
}

export const ratioText = (value: number | null | undefined): string => (value === null || value === undefined ? NONE : fmtNumber(value, { digits: 2 })) // exact-ok: two places for reading; the result page has the rest

export const LEGACY_WHY = t('当时用的是数据商调整过的价格，收益不可靠。')

export function Marks({ row }: { row: HistoryRow3 }) {
  return (
    <>
      {marksOf(row).map(({ text, says, warn }) => (
        <span key={text} data-mark="" title={says} className={cx('inline-flex h-[18px] shrink-0 items-center self-center rounded border px-1 text-caption', warn ? 'border-warn/50 text-warn' : 'border-line text-fg-3')}>{text}</span>
      ))}
    </>
  )
}

/** What the checks said, in the least room: a sign for the usual, words for what must not be passed over. */
export function Verdict({ trust, era }: { trust: Trust['verdict'] | null; era: HistoryRow3['era'] }) {
  if (era === 'legacy') return <span title={LEGACY_WHY} className="inline-flex h-5 items-center rounded border border-warn/50 px-1 align-middle text-caption text-warn">{t('旧算法')}</span>
  const word = verdictWord(trust)
  if (trust === 'bad' || trust === 'warn') {
    return <span className={cx('inline-flex h-5 items-center gap-1 whitespace-nowrap align-middle text-caption', trust === 'bad' ? 'font-medium text-fg' : 'text-fg-2')}><AlertTriangle size={13} aria-hidden className="shrink-0 text-warn" />{word}</span>
  }
  return <span title={word} className="inline-flex h-5 items-center align-middle"><StatusIcon status={trust ?? 'skipped'} /><span className="sr-only">{word}</span></span>
}
