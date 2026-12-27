// Orders the market did not fill, with the reason: a result that leaves them out would look better than it could have been.
import { useState } from 'react'
import { Button, cx } from '@/components/ui'
import { fmtQty } from '@/lib/format'
import type { Unfilled as Order } from '@/features/backtest/types'
import { directionText, unfilledOutcome, unfilledReason } from '@/features/backtest/result'
import { unfilledRows } from '@/features/backtest/result3'
import { t } from '@/lib/i18n'
import { useSpace } from '../shared/space'
import type { Jump } from './jump'
import { CELL, Part, ROW, Table, Th } from './parts'

const FIRST_ROWS = 10

export function Unfilled({ unfilled, jump }: { unfilled: Order[]; jump: Jump }) {
  const [all, setAll] = useState(false)
  const phone = useSpace() === 'phone'
  if (!unfilled.length) return null
  const rows = unfilledRows(unfilled)
  return (
    <Part title={t('没有成交的委托')} note={t('{count} 个 · 图上空心的三角是最后也没有成交的', { count: unfilled.length })}>
      <Table label={t('没有成交的委托')} head={<><Th left>{t('日期')}</Th><Th>{t('想做什么')}</Th>{!phone && <Th>{t('股数')}</Th>}<Th left>{t('为什么没有成交')}</Th><Th left>{t('后来')}</Th></>} className={phone ? '[&_td:nth-child(n+3)]:pl-4 [&_th:nth-child(n+3)]:pl-4' : '[&_td:nth-child(n+4)]:pl-6 [&_th:nth-child(n+4)]:pl-6'}>
        {(all ? rows : rows.slice(0, FIRST_ROWS)).map((order, index) => {
          const day = order.date ?? order.signal_date
          return (
            <tr key={index} onClick={day ? () => jump.days({ from: day, to: day, label: `${day} · ${directionText(order.direction)} · ${unfilledReason(order)}` }) : undefined} className={cx(ROW, day && 'cursor-pointer hover:bg-surface-2')}>
              <td className="text-left text-fg">{day ?? '—'}</td>
              <td className={cx(CELL, 'text-fg-2')}>{directionText(order.direction)}</td>
              {!phone && <td className={cx(CELL, 'text-fg-2')}>{typeof order.quantity === 'number' ? fmtQty(order.quantity) : '—'}</td>}
              <td className="w-full whitespace-normal text-left text-fg">{unfilledReason(order)}</td>
              <td className="text-left text-fg-2">{order.outcome ? unfilledOutcome(order) : '—'}</td>
            </tr>
          )
        })}
      </Table>
      {!all && rows.length > FIRST_ROWS && <Button size="sm" className="self-start" onClick={() => setAll(true)}>{t('全部 {count} 个', { count: rows.length })}</Button>}
    </Part>
  )
}
