// The holdings that no plan covers yet, and what a new plan's form starts with. Pure functions over the Today
// payload and the plan list.
import { decCmp, decPositive } from '../ledger/decimal.ts'
import { parseTicker } from '../ledger/entry.ts'
import type { TodayPayload } from '../today/types.ts'
import type { PlanForm } from './form.ts'
import type { Plan } from './types.ts'
import { isEnded, plansOfListing, sameListing } from './view.ts'
import { t } from '../../lib/i18n.ts'

export interface UnplannedHolding {
  ticker: string
  name: string | null
  account: string
  quantity: string | null
  /** Percent of the whole portfolio; null when it is not known. */
  weight: string | null
  /** The weight rests on a price or rate that is not verified, and why. */
  estimated: string | null
  /** Percent of the cost; null when it is not known. */
  pnlPct: string | null
}

type Accounts = Pick<TodayPayload, 'accounts'>

/**
 * The holdings without a draft or active plan for their listing (any spelling) and account, the heaviest first:
 * where a missing plan costs the most. A weight that is not known comes last, never as 0.
 */
export function unplannedHoldings(today: Accounts, plans: Pick<Plan, 'ticker' | 'account' | 'status'>[]): UnplannedHolding[] {
  const open = plans.filter((plan) => !isEnded(plan.status))
  return today.accounts.flatMap((account) => account.positions
    .filter((row) => !plansOfListing(open, row.ticker, account.name).length)
    .map((row) => ({
      ticker: row.ticker,
      name: row.name && row.name !== row.ticker ? row.name : null,
      account: account.name,
      quantity: row.quantity,
      weight: row.weight_pct,
      estimated: row.estimated ? row.estimated_reason ?? t('价格或汇率未经核实') : null,
      pnlPct: row.total_pnl_pct,
    })))
    .sort((a, b) => (a.weight === null || b.weight === null
      ? Number(a.weight === null) - Number(b.weight === null) // exact-ok: 0 or 1, unknown weights last
      : -(decCmp(a.weight, b.weight) ?? 0)))
}

/** The first values of the form for a holding: the ticker, the account and the quantity held there, nothing else. */
export function presetOf(holding: Pick<UnplannedHolding, 'ticker' | 'account' | 'quantity'>): Partial<PlanForm> {
  const preset: Partial<PlanForm> = { ticker: holding.ticker, account: holding.account }
  return decPositive(holding.quantity) ? { ...preset, sizeMode: 'quantity', size: holding.quantity! } : preset
}

/**
 * The first values of the form for `/plans?new=<ticker>&account=<name>`; null when the ticker is not one. An account
 * the ledger does not have is ignored; without one the only account that holds the ticker is taken.
 */
export function presetFromLink(ticker: string | null, account: string | null, today: Accounts | undefined): Partial<PlanForm> | null {
  const wanted = parseTicker(ticker)
  if (!wanted) return null
  const accounts = today?.accounts ?? []
  const holding = accounts.map((item) => ({ account: item.name, row: item.positions.find((row) => sameListing(row.ticker, wanted)) })).filter((item) => item.row)
  const chosen = accounts.some((item) => item.name === account) ? account : null
  const held = chosen === null ? (holding.length === 1 ? holding[0] : undefined) : holding.find((item) => item.account === chosen)
  if (held?.row) return presetOf({ ticker: held.row.ticker, account: held.account, quantity: held.row.quantity })
  return chosen === null ? { ticker: wanted } : { ticker: wanted, account: chosen }
}
