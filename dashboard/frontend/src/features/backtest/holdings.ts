// The person's own holdings as things to backtest: one entry per stock whatever the number of accounts, the
// largest first, and whether the service can backtest it (GET /defaults answers or refuses with a reason).
// Also the questions the page offers on one of them. Pure TypeScript so node tests can load it.
import { decAdd, decCmp, decMul, decPositive } from '../ledger/decimal.ts'
import type { TodayPayload } from '../today/types.ts'
import { compareHref } from './compare.ts'
import { backtestHref } from './model.ts'
import { MAX_TICKERS, sweepForm, sweepHref } from './sweep.ts'
import { t } from '../../lib/i18n.ts'

export interface Holding {
  ticker: string
  name: string
  currency: string
  /** Market value in CNY over all accounts, for the order only; null when no account has it. */
  value: string | null
  price: string | null
}

/** Every stock held, once, the largest first; one without a value comes last. */
export function holdingsOf(payload: Pick<TodayPayload, 'accounts'> | null | undefined): Holding[] {
  const found = new Map<string, Holding>()
  for (const row of (payload?.accounts ?? []).flatMap((account) => account.positions)) {
    if (!row.ticker || !decPositive(row.quantity)) continue
    const known = found.get(row.ticker)
    if (!known) {
      found.set(row.ticker, { ticker: row.ticker, name: row.name || row.ticker, currency: row.currency, value: row.market_value_cny, price: row.price })
    } else {
      known.value = known.value === null ? row.market_value_cny : row.market_value_cny === null ? known.value : decAdd(known.value, row.market_value_cny)
      known.price ??= row.price
    }
  }
  return [...found.values()].sort((a, b) => (a.value === null ? 1 : b.value === null ? -1 : -(decCmp(a.value, b.value) ?? 0)))
}

/** What GET /defaults said about a holding: its lot size, or why it cannot be backtested. */
export interface Support {
  lot: number | null
  /** The service's sentence; null when the holding can be backtested. */
  refused: string | null
}

export interface HoldingChoice extends Holding, Support {}

/** Holdings the service takes, and those it does not with the reason. One still being asked about is in neither. */
export function splitSupport(holdings: Holding[], support: Record<string, Support | undefined>): { usable: HoldingChoice[]; refused: HoldingChoice[]; pending: number } {
  const usable: HoldingChoice[] = []
  const refused: HoldingChoice[] = []
  let pending = 0
  for (const holding of holdings) {
    const answer = support[holding.ticker]
    if (!answer) pending += 1
    else (answer.refused === null ? usable : refused).push({ ...holding, ...answer })
  }
  return { usable, refused, pending }
}

const DEFAULT_CAPITAL = '100000'
const STEPS = ['200000', '500000', '1000000', '2000000', '5000000', '10000000']

/**
 * 本金 for a question about these holdings: '' (the service's 100,000) while two lots of each fit in it, else the
 * next round amount in which they do. A stock whose one lot costs more than the capital answers nothing.
 */
export function capitalFor(holdings: Pick<HoldingChoice, 'price' | 'lot'>[]): string {
  let capital = ''
  for (const { price, lot } of holdings) {
    const need = price && lot ? decMul(price, String(lot * 2)) : null
    if (need === null || decCmp(need, capital || DEFAULT_CAPITAL) !== 1) continue
    capital = STEPS.find((step) => decCmp(need, step) !== 1) ?? STEPS[STEPS.length - 1]
  }
  return capital
}

export interface Question {
  id: 'timing' | 'stop' | 'period' | 'methods' | 'portfolio'
  title: string
  /** What the link fills in, so the answer is no surprise. */
  text: string
  href: string
}

/** The questions the page opens with. Each is a filled form about `holding`; none runs by itself. */
export function questionsFor(holding: Pick<HoldingChoice, 'ticker' | 'price' | 'lot'>, all: Pick<HoldingChoice, 'ticker' | 'price' | 'lot'>[]): Question[] {
  const ticker = holding.ticker
  const capital = capitalFor([holding])
  const several = all.slice(0, MAX_TICKERS)
  const out: Question[] = [
    {
      id: 'methods', title: t('几种方法哪个更适合它？'), text: t('一直持有、均线趋势、超跌反弹、突破，同一段时间、同样本金和费用，放在一起比。'),
      href: compareHref({ tickers: [ticker], period: '3y', capital }),
    },
    {
      id: 'timing', title: t('均线择时比一直拿着强吗？'), text: t('站上 20 日均线买入，跌破卖出，近 3 年；和一直拿着比。'),
      href: backtestHref({ ticker, preset: 'ma_trend', from: 'holding', period: '3y', capital }),
    },
    {
      id: 'stop', title: t('这只设止损有用吗？'), text: t('3 年前买入，亏 8% 就卖，不设止盈，卖出后不再买回；和一直拿着比。'),
      href: backtestHref({ ticker, preset: 'stop_target', stop_pct: 8, target_pct: 0, trailing_pct: 0, from: 'holding', period: '3y', capital }),
    },
    {
      id: 'period', title: t('哪个均线天数更稳？'), text: t('用近 5 年的前 70% 挑天数，后 30% 只用来检验挑得对不对。'),
      href: sweepHref(sweepForm('ma_trend', { tickers: ticker, capital })),
    },
  ]
  if (several.length > 1) {
    out.push({
      id: 'portfolio', title: t('几种方法用在我的持仓上？'), text: several.length === all.length
        ? t('全部 {count} 只，每只各跑四种方法，看哪些格子跑赢一直持有。', { count: several.length })
        : t('市值最大的 {count} 只，每只各跑四种方法，看哪些格子跑赢一直持有。', { count: several.length }),
      href: compareHref({ tickers: several.map((item) => item.ticker), period: '3y', capital: capitalFor(several) }),
    })
  }
  return out
}
