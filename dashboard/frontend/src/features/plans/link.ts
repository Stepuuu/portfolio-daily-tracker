/**
 * The address that opens 新建计划 for a holding: `/plans?new=SHA:600519&account=示例账户`. The form is filled in with
 * the ticker, the account and the quantity held there, nothing else, and nothing is saved until it is submitted.
 * Without an account the form takes the only account that holds the ticker.
 */
export function newPlanHref(ticker: string, account?: string | null): string {
  // A colon is allowed in a query as it is; keeping it leaves the address readable (as in stockHref).
  const target = `/plans?new=${encodeURIComponent(ticker.trim()).replace(/%3A/gi, ':')}`
  return account ? `${target}&account=${encodeURIComponent(account)}` : target
}
