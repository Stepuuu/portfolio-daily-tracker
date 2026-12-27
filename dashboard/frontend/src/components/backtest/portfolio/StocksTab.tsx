// 每只股票: what each stock made or lost for the account, everything counted in, the most first. The sum is the profit. Win rates do not belong here: a
// stock of a list is bought and sold in parts.
import { cx, numeric } from '@/components/ui'
import type { PortfolioResult, PortfolioStock } from '@/features/backtest/portfolio/contract'
import { stockWord } from '@/features/backtest/portfolio/words'
import { fmtMoney, fmtPct } from '@/lib/format'
import { pnlTextClass } from '@/lib/pnlColor'
import { t } from '@/lib/i18n'
import { CELL, Part, Table, Th } from '../result/parts'
import { useSpace } from '../shared/space'

const share = (value: number) => fmtPct(value, { ratio: true, digits: 1 }) // exact-ok: a share read at a glance

export function StocksTab({ result }: { result: PortfolioResult }) {
  const phone = useSpace() === 'phone'
  const { home, stocks, core, series, costs } = result
  const rows = [...stocks].sort((a, b) => b.earned - a.earned)
  const money = (value: number, signed = false) => fmtMoney(value, home, { digits: 0, signed }) // exact-ok: whole units for reading
  const earned = (value: number) => <span className={cx('font-medium', pnlTextClass(value))}>{money(value, true)}</span>
  const total = (core.strategy.final_value ?? series.equity[series.equity.length - 1]) - series.capital
  const name = ({ ticker, name: said, note }: PortfolioStock) => (
    <><span className="font-medium text-fg">{stockWord(ticker, said)}</span>{note && <span className="mt-0.5 block whitespace-normal text-caption text-fg-3">{note}</span>}</>
  )
  const says = t('赚了多少已经含汇率涨跌、分红和所有费用。')
  if (phone) {
    return (
      <Part title={t('每只股票')}>
        <p className="text-table text-fg-3">{says}</p>
        <ul data-stocks="" className={cx('divide-y divide-line border-t border-line text-table', numeric)}>
          {rows.map((row) => (
            <li key={row.ticker} className="py-2">
              <div className="flex items-start justify-between gap-3"><div className="min-w-0">{name(row)}</div><span className="shrink-0">{earned(row.earned)}</span></div>
              <p className="mt-0.5 text-caption text-fg-3">{t('平均占 {average} · 现在 {now} · 目标 {target} · 成本 {costs}', { average: share(row.average), now: share(row.weight), target: share(row.target), costs: money(row.costs) })}</p>
            </li>
          ))}
          <li className="flex items-center justify-between py-2 font-medium text-fg"><span>{t('一共')}</span>{earned(total)}</li>
        </ul>
      </Part>
    )
  }
  return (
    <Part title={t('每只股票')} note={says}>
      <Table
        label={t('每只股票')}
        head={(
          <>
            <Th left>{t('股票')}</Th><Th>{t('赚了多少')}</Th><Th says={t('从第一天到最后一天，平均每天占账户的多少。')}>{t('平均占比')}</Th><Th says={t('最后一天收盘时占账户的多少。')}>{t('现在占比')}</Th>
            <Th says={t('最后一次调仓时想让它占多少。')}>{t('目标占比')}</Th><Th says={t('佣金、印花税等费用，点差和冲击，分红的税，还有换汇。')}>{t('花掉的成本')}</Th>
          </>
        )}
      >
        {rows.map((row) => (
          <tr key={row.ticker} data-stock={row.ticker} className="border-t border-line align-top [&>td]:py-1.5">
            <td className="text-left">{name(row)}</td><td className={CELL}>{earned(row.earned)}</td>
            {[share(row.average), share(row.weight), share(row.target), money(row.costs)].map((text, at) => <td key={at} className={cx(CELL, 'text-fg-2')}>{text}</td>)}
          </tr>
        ))}
        <tr className="border-t border-line-input/60 font-medium text-fg [&>td]:py-1.5">
          <td className="text-left">{t('一共')}</td><td className={CELL}>{earned(total)}</td>
          {[core.strategy.exposure === null ? '' : share(core.strategy.exposure), share(series.position[series.position.length - 1]), share(stocks.reduce((sum, { target }) => sum + target, 0)), money(costs.total)].map((text, at) => <td key={at} className={CELL}>{text}</td>)}
        </tr>
      </Table>
    </Part>
  )
}
