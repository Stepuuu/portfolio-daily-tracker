// "第 3 笔，共 4 笔": which of his trades of this stock the card is about, and all of them by year, the newest first.
import { ChevronDown } from 'lucide-react'
import { Popover, ScrollBox, cx, focusRing, numeric } from '@/components/ui'
import type { Timeline, Trade } from '@/features/facts/types'
import { tradeText } from '@/features/facts/words'
import { t } from '@/lib/i18n'

export function TradeMenu({ facts, trades, trade, onChoose }: { facts: Timeline; trades: Trade[]; trade: Trade; onChoose: (trade: Trade) => void }) {
  const years = [...new Set(trades.map((item) => item.day.slice(0, 4)))].reverse()
  return (
    <Popover
      label={t('选一笔买卖')}
      className="w-80 p-1"
      trigger={(
        <button type="button" className={cx('inline-flex items-center gap-1 rounded-md px-1 py-0.5 text-table text-fg-2 hover:text-fg coarse:min-h-11', numeric, focusRing)}>
          {t('第 {number} 笔，共 {count} 笔', { number: trades.indexOf(trade) + 1, count: trades.length })}
          <ChevronDown size={14} aria-hidden />
        </button>
      )}
    >
      {(close) => (
        <ScrollBox label={t('选一笔买卖')} className="max-h-80">
          {years.map((year) => (
            <section key={year} aria-label={year}>
              <h3 className={cx('px-2 pb-1 pt-2 text-caption text-fg-3', numeric)}>{year}</h3>
              <ul>
                {trades.filter((item) => item.day.startsWith(year)).reverse().map((item) => (
                  <li key={item.id}>
                    <button
                      type="button"
                      aria-current={item === trade || undefined}
                      onClick={() => { close(); onChoose(item) }}
                      className={cx('flex w-full flex-wrap gap-x-2 rounded-md px-2 py-1.5 text-left text-table hover:bg-surface-2 coarse:py-3', item === trade && 'bg-surface-2 font-medium', numeric, focusRing)}
                    >
                      <span className="text-fg-3">{item.day.slice(5)}</span><span>{tradeText(item, facts)}</span><span className="min-w-0 font-normal text-fg-3 [overflow-wrap:anywhere]">{item.account}</span>
                    </button>
                  </li>
                ))}
              </ul>
            </section>
          ))}
        </ScrollBox>
      )}
    </Popover>
  )
}
