import { Fragment } from 'react'
import { LongValue, cx, numeric } from '@/components/ui'
import { pnlTextClass } from '@/lib/pnlColor'
import { sentenceText, type Fact, type Part } from '@/features/trades/model'
import { language } from '@/lib/i18n'

/** One sentence written by the code, its amount in the colour of its direction. */
export function Sentence({ parts, className }: { parts: Part[]; className?: string }) {
  return (
    <p data-sentence={sentenceText(parts)} className={cx('max-w-[72rem] text-body leading-6 text-fg', className)}>
      {parts.map((part, index) => (part.kind === 'text' ? <Fragment key={index}>{part.text}</Fragment> : (
        <span key={index} className={cx('font-medium', numeric, pnlTextClass(part.sign))}><LongValue value={part.shown} /></span>
      )))}
    </p>
  )
}

/** What the sentence rests on. Warnings stay in sight, in their own colour. */
export function Facts({ facts }: { facts: Fact[] }) {
  if (!facts.length) return null
  return (
    <p className={cx('max-w-[72rem] text-table text-fg-3', numeric)}>
      {facts.map((fact, index) => (
        <Fragment key={fact.text}>
          {index > 0 && language() === 'en' && ' '}
          <span className={fact.warn ? 'text-warn' : undefined}>{fact.text}</span>
        </Fragment>
      ))}
    </p>
  )
}
