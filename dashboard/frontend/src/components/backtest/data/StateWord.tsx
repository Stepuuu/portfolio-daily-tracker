// The state of a stock's stored days in two or three words, for the list and for the bar of the stock.
import { cx, numeric } from '@/components/ui'
import type { StockItem } from '@/features/backtest/bars3'
import type { DataQuality } from '@/features/backtest/contract'
import { STATUS_WORD } from '@/features/backtest/words3'
import { t } from '@/lib/i18n'
import { StatusIcon } from '../shared/TrustPanel'

type State = Pick<StockItem, 'status' | 'problems' | 'word'>

/** `word`: the service's own beside a neutral mark. */
export function stateText({ status, problems, word }: State): string {
  if (status === 'bad') return STATUS_WORD.bad
  if (status === 'warn') return t('{count} 处疑问', { count: problems })
  return word ?? (status === 'unknown' || status === 'skipped' ? t('没有核对过') : STATUS_WORD[status])
}

/** An index is kept to compare with; most of the checks of a stock do not apply to it. */
export const INDEX_WORDS = t('指数，用来对比')

export const problemsOf = (quality: Pick<DataQuality, 'checks'>): number => quality.checks.filter(({ status }) => status === 'warn' || status === 'bad').length

/** `quiet`: in a list, a stock without a doubt has only the tick, so that the others are seen. */
export function StateWord({ status, problems, word, quiet, className }: State & { quiet?: boolean; className?: string }) {
  const doubtful = status === 'warn' || status === 'bad'
  const text = stateText({ status, problems, word })
  const plain = quiet && status === 'ok' && !word
  return (
    <span title={plain ? text : undefined} className={cx('inline-flex items-center gap-1.5 whitespace-nowrap', doubtful ? 'text-fg' : 'text-fg-3', status === 'bad' && 'font-medium', numeric, className)}>
      <StatusIcon status={status} />{plain ? <span className="sr-only">{text}</span> : text}
    </span>
  )
}
