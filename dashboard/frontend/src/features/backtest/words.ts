// Words of the backtest page that stand within a sentence. Pure TypeScript so node tests can load it.
import { language, tc } from '../../lib/i18n.ts'

/** The currency behind an amount. */
export const UNITS: Record<string, string> = { CNY: tc('unit', '元'), HKD: tc('unit', '港元'), USD: tc('unit', '美元') }

export const FEE_NAMES: Record<string, string> = {
  commission: tc('fee', '佣金'), stamp_duty: tc('fee', '印花税'), transfer_fee: tc('fee', '过户费'), trading_fee: tc('fee', '交易费'),
  sfc_levy: tc('fee', '证监会征费'), afrc_levy: tc('fee', '会财局征费'), sec_fee: tc('fee', 'SEC 费'),
}

/** What a tax is charged on, by DefaultsTax.sides. */
export const SIDES: Record<string, string> = { buy: tc('sides', '买入'), sell: tc('sides', '卖出'), 'buy/sell': tc('sides', '双边') }

/**
 * The words for a code: in Chinese the service's when it sent some. In English ours come first, because a run
 * saved by an older version keeps only the service's Chinese words beside its codes.
 */
export function worded(service: string | null | undefined, own: string | null | undefined): string | null {
  return (language() === 'en' ? own || service : service || own) || null
}
