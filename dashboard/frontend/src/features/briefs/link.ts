// The only place outside this app that a brief leads to: an announcement on the page of its source. The address comes out of a stored
// record, so it is looked at here once more; any other one is shown as no link at all. Pure TypeScript (node tests).
const SOURCE = 'https://data.eastmoney.com'

export function sourceHref(url: unknown): string | null {
  if (typeof url !== 'string' || !url.startsWith(`${SOURCE}/`)) return null
  try {
    const address = new URL(url)
    return address.origin === SOURCE ? address.href : null
  } catch {
    return null
  }
}
