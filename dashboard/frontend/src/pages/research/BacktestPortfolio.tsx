// 研究 › 回测 › 测策略 › 几只股票 (/backtest/portfolio): several stocks in one account. What is tested on top, the runs made last under it; a run opens
// at its own address (BacktestPortfolioResult.tsx).
import { BacktestFrame } from '@/components/backtest/shared/BacktestFrame'
import { Ask } from '@/components/backtest/portfolio/Ask'
import { OneOrSeveral } from '@/components/backtest/portfolio/OneOrSeveral'
import { Recent } from '@/components/backtest/portfolio/Recent'
import { t } from '@/lib/i18n'

export default function BacktestPortfolio() {
  return (
    <BacktestFrame place="run" className="pb-6">
      <h1 className="sr-only">{t('几只股票')}</h1>
      <OneOrSeveral value="several" />
      <Ask />
      <Recent />
    </BacktestFrame>
  )
}
