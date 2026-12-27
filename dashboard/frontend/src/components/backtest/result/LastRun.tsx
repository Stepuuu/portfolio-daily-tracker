// What the page adds to the controls of the chart. After a run with another setting: what was changed and what it did to the figures, beside
// the thin line of the run before, until it is closed. With a trade marked: the trades before and after it, and the way back to the table.
import { ArrowDown, ChevronLeft, ChevronRight, X } from 'lucide-react'
import { Button, IconButton, cx, numeric } from '@/components/ui'
import { toneOf } from '@/lib/format'
import { pnlTextClass } from '@/lib/pnlColor'
import type { RunResult3 } from '@/features/backtest/contract'
import { changesSince } from '@/features/backtest/result3'
import { t, tc } from '@/lib/i18n'
import { changeText, plainText } from '../shared/chartWords'

/** Changes named one by one; more of them are counted. */
const NAMED = 2

/** Beside the controls of the chart where there is room, else (`own`) on a line of its own above them. */
export function LastRun({ now, before, onClose, own: line = false, phone = false }: { now: RunResult3; before: RunResult3; onClose: () => void; own?: boolean; phone?: boolean }) {
  const changes = changesSince(now, before)
  const [own, old] = [now.core.strategy, before.core.strategy]
  const figures = [
    { name: tc('core', '收益'), from: changeText(old.total_return), to: changeText(own.total_return), tone: true },
    { name: tc('last', '回撤'), from: changeText(old.max_drawdown), to: changeText(own.max_drawdown) },
    { name: tc('core', '夏普'), from: plainText(old.sharpe), to: plainText(own.sharpe) },
  ]
  const what = changes.length === 0 ? t('设定一样') : changes.length > NAMED ? t('改了 {count} 项', { count: changes.length }) : changes.map(({ label, from, to }) => `${label} ${from} → ${to}`).join(t('，'))
  return (
    <div
      role="status" data-last-run="" title={changes.map(({ label, from, to }) => `${label}${t('：')}${from} → ${to}`).join('\n') || undefined}
      className={cx('flex min-w-0 items-center gap-x-3 whitespace-nowrap text-caption text-fg-2', numeric, line ? 'border-l-2 border-line pl-3' : 'grow-[99] basis-0 justify-end overflow-hidden', phone && 'flex-wrap gap-y-0.5')}
    >
      <span className={cx('text-fg', phone ? 'min-w-0 flex-1 truncate' : 'truncate')}>{t('和上一次比：{what}', { what })}</span>
      {phone && <IconButton icon={X} label={t('不再和上一次比')} size="sm" onClick={onClose} />}
      {/* The phone has the new figures large just above, and room for the old ones only. */}
      <span className={cx('flex shrink-0 items-center gap-x-3', phone && 'w-full')}>
        {phone && <span className="text-fg-3">{t('上一次')}</span>}
        {figures.map(({ name, from, to, tone }) => (
          <span key={name}><span className="text-fg-3">{name}</span> {from}{!phone && <> → <span className={cx('font-medium', tone ? pnlTextClass(toneOf(to)) : 'text-fg')}>{to}</span></>}</span>
        ))}
      </span>
      {!phone && <IconButton icon={X} label={t('不再和上一次比')} size="sm" tipAlign="end" onClick={onClose} className="h-6 w-6" />}
    </div>
  )
}

/** The marked trade among the others, and back to the row it was chosen from. */
export function TradeSteps({ result, selected, onSelect, back, phone }: { result: RunResult3; selected: number; onSelect: (no: number) => void; back: (() => void) | null; phone: boolean }) {
  const numbers = result.trades.map(({ no }) => no).sort((a, b) => a - b)
  const at = numbers.indexOf(selected)
  return (
    <div className={cx('flex shrink-0 items-center gap-1 text-caption text-fg-2', numeric)}>
      <IconButton icon={ChevronLeft} label={t('上一笔')} size="sm" disabled={at <= 0} onClick={() => onSelect(numbers[at - 1])} className="h-7 w-7" />
      <span className="whitespace-nowrap">{phone ? `${at + 1} / ${numbers.length}` : t('第 {no} 笔，共 {count} 笔', { no: at + 1, count: numbers.length })}</span>
      <IconButton icon={ChevronRight} label={t('下一笔')} size="sm" disabled={at < 0 || at === numbers.length - 1} onClick={() => onSelect(numbers[at + 1])} className="h-7 w-7" />
      {back && <BackDown back={back} phone={phone} />}
    </div>
  )
}

export function BackDown({ back, phone }: { back: () => void; phone: boolean }) {
  return phone ? <IconButton icon={ArrowDown} label={t('回到下面')} size="sm" onClick={back} /> : <Button size="sm" variant="ghost" icon={ArrowDown} onClick={back}>{t('回到下面')}</Button>
}
