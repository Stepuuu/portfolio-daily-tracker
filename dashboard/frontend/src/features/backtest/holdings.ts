// The person's own holdings as things to backtest: one entry per stock whatever the number of accounts, the
// largest first, and whether the service can backtest it (GET /defaults answers or refuses with a reason).
// Pure TypeScript so node tests can load it.
import { decAdd, decCmp, decPositive } from '../ledger/decimal.ts'
import type { TodayPayload } from '../today/types.ts'

export interface Holding {
  ticker: string
  name: string
  currency: string
  /** Market value in CNY over all accounts, for the order and for today's parts of a list; null when no account has it. */
  value: string | null
  /** Shares over all accounts. They leave the page only in the question what to hold now (features/backtest/portfolio), and nothing keeps them. */
  quantity: string
}

/** Every stock held, once, the largest first; one without a value comes last. */
export function holdingsOf(payload: Pick<TodayPayload, 'accounts'> | null | undefined): Holding[] {
  const found = new Map<string, Holding>()
  for (const row of (payload?.accounts ?? []).flatMap((account) => account.positions)) {
    if (!row.ticker || !decPositive(row.quantity)) continue
    const known = found.get(row.ticker)
    if (!known) {
      found.set(row.ticker, { ticker: row.ticker, name: row.name || row.ticker, currency: row.currency, value: row.market_value_cny, quantity: row.quantity! })
    } else {
      known.quantity = decAdd(known.quantity, row.quantity) ?? known.quantity
      known.value = known.value === null ? row.market_value_cny : row.market_value_cny === null ? known.value : decAdd(known.value, row.market_value_cny)
    }
  }
  return [...found.values()].sort((a, b) => (a.value === null ? 1 : b.value === null ? -1 : -(decCmp(a.value, b.value) ?? 0)))
}

/** What GET /defaults said about a holding: null when it can be backtested, else the service's reason. */
export interface Support { refused: string | null }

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


