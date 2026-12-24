/**
 * The page of one stock (or `IDX:` index): the only address a stock name, a holdings row, a search result
 * or an alert leads to. The ticker travels in the query because static servers and proxies take a path whose
 * last part contains a dot (`NYSE:BRK.B`) for a file and answer 404.
 */
export function stockHref(ticker: string): string {
  // A colon is allowed in a query as it is; keeping it leaves the address readable.
  return `/stock?ticker=${encodeURIComponent(ticker.trim()).replace(/%3A/gi, ':')}`
}
