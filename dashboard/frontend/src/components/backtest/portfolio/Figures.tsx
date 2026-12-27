// The table of figures of several stocks: that of one stock (shared/CoreTable) without the closed trades, which an account of several stocks does not
// count, and with what its rows and figures are here.
import type { PortfolioResult } from '@/features/backtest/portfolio/contract'
import { t } from '@/lib/i18n'
import { CoreTable, type CoreKey, type CoreSays } from '../shared/CoreTable'

const HIDE: CoreKey[] = ['closed_trades']
const SAYS: CoreSays = {
  hold: t('名单里每一只都按开始时的份额买，买了就不再动，分红留作现金。费用、税和换汇都一样算。'),
  stock: t('这些股票自己涨跌了多少：份额一样，分红算进去，不算整手和费用。'),
  same_exposure: t('每天拿着和这个方法一样多的股票，但是不挑：名单里每一只都拿。比它好，才说明挑得有用。'),
  total_return: t('从第一天前的收盘到最后一天的收盘，本金一共变化多少。含分红，扣了所有费用。最后还拿着的股票按收盘价算，没有扣卖出的费用和税。'),
  costs: t('买卖一共花掉的钱：佣金、印花税等费用，点差和冲击（估计），分红要交的税，还有换汇。收益里已经扣掉。'),
}

export function Figures({ core, home }: { core: PortfolioResult['core']; home: string }) {
  return <CoreTable core={core} currency={home} notes={!core.hold.usable && core.hold.note ? [core.hold.note] : []} hide={HIDE} says={SAYS} />
}
