// What the service says about a list or a run that failed, with the buttons that would settle it: its own change, and the stocks it is about taken off.
import { Button } from '@/components/ui'
import type { PortfolioNote } from '@/features/backtest/portfolio/contract'
import { LEAST } from '@/features/backtest/portfolio/form'
import { t } from '@/lib/i18n'
import { StatusIcon } from '../shared/TrustPanel'

export function Remedies({ tickers, fix, name, onFix, onDrop, busy, plain = false }: {
  tickers: string[]; fix: PortfolioNote['fix']
  name: (ticker: string) => string
  onFix: (set: NonNullable<PortfolioNote['fix']>['set']) => void
  onDrop?: (tickers: string[]) => void
  busy?: boolean
  /** The sentence beside it says already which stock: 去掉它. */
  plain?: boolean
}) {
  return (
    <>
      {fix && <Button size="sm" disabled={busy} onClick={() => onFix(fix.set)}>{fix.label}</Button>}
      {onDrop && tickers.length > 0 && (
        <Button size="sm" disabled={busy} onClick={() => onDrop(tickers)}>
          {tickers.length > 1 ? t('去掉这 {count} 只', { count: tickers.length }) : plain ? t('去掉它') : t('去掉{name}', { name: name(tickers[0]) })}
        </Button>
      )}
    </>
  )
}

/** The notes of the preflight, each with its buttons. `count`: how many stocks there are; stocks that cannot be paid are not offered to be taken off when
 *  no list would be left. */
export function Notes({ notes, count, name, onFix, onDrop }: { notes: PortfolioNote[]; count: number } & Pick<Parameters<typeof Remedies>[0], 'name' | 'onFix'> & { onDrop: (tickers: string[]) => void }) {
  if (!notes.length) return null
  return (
    <ul aria-label={t('测之前要知道的')} data-notes="" className="flex min-w-0 flex-col gap-2">
      {notes.map(({ id, status, text, tickers, fix }) => (
        <li key={`${id}${text}`} data-note={id} className="flex min-w-0 items-start gap-2 text-table text-fg">
          <span className="flex h-7 shrink-0 items-center"><StatusIcon status={status} /></span>
          <div className="flex min-h-7 min-w-0 flex-1 flex-wrap items-center gap-x-3 gap-y-1.5"><p className="min-w-0">{text}</p><Remedies tickers={tickers} fix={fix} name={name} onFix={onFix} onDrop={id === 'lot' && count - tickers.length < LEAST ? undefined : onDrop} /></div>
        </li>
      ))}
    </ul>
  )
}
