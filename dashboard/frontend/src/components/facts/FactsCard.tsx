// The chosen trade in words: two columns, what had been published that day and what came later, and over them what is open. It says the same
// as the picture, so it is also the picture's text for a screen reader.
import { useEffect, useRef, useState } from 'react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Button, cx, numeric, toast } from '@/components/ui'
import type { Level, Timeline, Trade, UsDays } from '@/features/facts/types'
import { boxOf, cardRows, fillsText, tradeText, type Cell } from '@/features/facts/words'
import { getApiErrorMessage } from '@/services/api'
import { FACTS_KEY, sayUsDays, timelineKey } from '@/services/facts'
import { t } from '@/lib/i18n'
import { LineParts } from './lines'
import { TradeMenu } from './TradeMenu'

export interface FactsCardProps {
  facts: Timeline
  /** Those that can be chosen, the oldest first. */
  trades: Trade[]
  trade: Trade
  /** His price is not among those of that day: the line is adjusted. */
  adjusted: boolean
  narrow: boolean
  onChoose: (trade: Trade) => void
  onTitles: (level: Level) => void
}

function Field({ cell, onTitles }: { cell: Cell; onTitles: (level: Level) => void }) {
  return (
    <>
      {cell.head.length > 0 && <p className={cx('text-table text-fg', cell.strong && 'font-semibold')}><LineParts line={cell.head} onTitles={onTitles} /></p>}
      {cell.small.map((line, at) => <p key={at} className="text-caption text-fg-3"><LineParts line={line} onTitles={onTitles} /></p>)}
    </>
  )
}

/** What came out in the days of the trade, and the question whose days his ledger has. */
function OpenBox({ facts, trade }: { facts: Timeline; trade: Trade }) {
  const { lines, days } = boxOf(trade, facts)
  const client = useQueryClient()
  const box = useRef<HTMLDivElement>(null)
  const [again, setAgain] = useState(false)
  useEffect(() => setAgain(false), [trade.account])
  const say = useMutation({
    mutationFn: (answer: UsDays) => sayUsDays(trade.account, answer),
    onSuccess: async () => {
      // The sides are the server's: the picture moves with its answer.
      await client.invalidateQueries({ queryKey: timelineKey(facts.ticker) })
      setAgain(false)
      void client.invalidateQueries({ queryKey: FACTS_KEY })
      box.current?.focus({ preventScroll: true })
    },
    onError: (error) => toast.warn(getApiErrorMessage(error)),
  })
  if (!lines.length) return null
  const asks = days === 'ask' || again
  const answer = (value: UsDays, text: string) => (
    <Button size="sm" loading={say.isPending && say.variables === value} disabled={say.isPending} onClick={() => say.mutate(value)}>{text}</Button>
  )
  return (
    <div ref={box} tabIndex={-1} role="group" aria-label={t('先后不明')} className="flex flex-col gap-1 rounded-md border border-line px-3 py-2 text-table text-fg outline-none">
      {lines.map((line, at) => (
        <p key={at} className="[overflow-wrap:anywhere]">
          <LineParts line={line} />
          {at === lines.length - 1 && days === 'said' && !again && (
            <Button size="sm" variant="ghost" className="ml-1 text-accent" aria-label={t('改：账本记的是纽约还是北京的日期')} onClick={() => setAgain(true)}>{t('改')}</Button>
          )}
        </p>
      ))}
      {asks && (
        <p className="flex flex-wrap items-center gap-2">
          <span>{t('你记的是？')}</span>{answer('new_york', t('纽约'))}{answer('shanghai', t('北京'))}
        </p>
      )}
    </div>
  )
}

export function FactsCard({ facts, trades, trade, adjusted, narrow, onChoose, onTitles }: FactsCardProps) {
  const rows = cardRows(trade, facts)
  const at = trades.indexOf(trade)
  const fills = fillsText(trade, facts)
  const step = (to: number, text: string) => (
    <Button size="sm" className="coarse:h-11 coarse:px-3" disabled={!trades[to]} onClick={() => onChoose(trades[to])}>{text}</Button>
  )
  const head = 'text-left text-table font-semibold text-fg-2'
  const known = <th scope="col" className={cx(head, narrow ? 'w-1/2 pb-1 pr-3' : 'w-[45%] py-1.5 pr-4')}>{t('那天已经公布')}</th>
  const later = <th scope="col" className={cx(head, narrow ? 'pb-1' : 'py-1.5')}>{t('后来到现在')}</th>
  return (
    <div role="group" aria-label={t('选中的买卖')} className="flex min-w-0 flex-col gap-2 border-t border-line pt-3">
      <div className="flex min-w-0 flex-wrap items-center gap-x-3 gap-y-1">
        <h3 aria-live="polite" className={cx('text-body font-semibold text-fg', numeric)}>{trade.day} {tradeText(trade, facts)}</h3>
        <span className="min-w-0 text-caption text-fg-3 [overflow-wrap:anywhere]">{trade.account}</span>
        {fills && <span className={cx('text-caption text-fg-3', numeric)}>{fills}</span>}
        <div className="ml-auto flex flex-wrap items-center gap-2 max-sm:ml-0">
          <TradeMenu facts={facts} trades={trades} trade={trade} onChoose={onChoose} />
          {trades.length > 1 && <>{step(at - 1, t('上一笔'))}{step(at + 1, t('下一笔'))}</>}
        </div>
      </div>
      {adjusted && <p className="text-caption text-fg-3">{t('价格线按分红和拆股调整过，和你的成交价会有差别')}</p>}
      <OpenBox facts={facts} trade={trade} />
      {rows.length > 0 && (
        <table className={cx('w-full table-fixed border-collapse [overflow-wrap:anywhere]', numeric)}>
          <thead><tr>{!narrow && <td className="w-[170px]" />}{known}{later}</tr></thead>
          {rows.map((row) => {
            const cells = [row.left, row.right].map((cell, side) => (
              <td key={side} className={cx('align-top', narrow ? 'pb-2' : 'py-2', side === 0 && (narrow ? 'pr-3' : 'pr-4'))}><Field cell={cell} onTitles={onTitles} /></td>
            ))
            return narrow ? (
              <tbody key={row.id} className="border-t border-line">
                <tr><th scope="rowgroup" colSpan={2} className="pb-0.5 pt-2 text-left text-caption font-normal text-fg-3">{row.name}</th></tr>
                <tr>{cells}</tr>
              </tbody>
            ) : (
              <tbody key={row.id} className="border-t border-line">
                <tr><th scope="row" className="py-2 pr-4 text-left align-top text-caption font-normal leading-5 text-fg-3">{row.name}</th>{cells}</tr>
              </tbody>
            )
          })}
        </table>
      )}
    </div>
  )
}
