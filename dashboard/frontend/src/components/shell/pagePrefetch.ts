// Once the open page stands, the files of the other pages are read one after another while the browser is idle. Going
// to another page then never waits for its file behind the data requests of the open one, and a tab that stays open
// over an update already has its pages. Pure functions, so node tests can check the order and the stops.

type Load = () => Promise<unknown>

/** The browser's network hint (`navigator.connection`; Chrome and Edge only). */
export interface Connection {
  saveData?: boolean
  effectiveType?: string
}

/** Not on a connection the person pays for or waits on. */
export function mayPrefetch(connection: Connection | undefined): boolean {
  return !connection?.saveData && !/2g|3g/.test(connection?.effectiveType ?? '')
}

/**
 * Reads `loads` in order, each after `idle` says to go on (false: stop). The first file that cannot be read ends it:
 * the page that needs it says so when it is opened.
 */
export async function prefetchPages(loads: Load[], idle: () => Promise<boolean>): Promise<number> {
  let read = 0
  for (const load of loads) {
    if (!(await idle())) break
    try {
      await load()
    } catch {
      break
    }
    read += 1
  }
  return read
}

/** The browser's next idle moment; a short wait where it does not tell (Safari). */
export function idleMoment(): Promise<void> {
  return new Promise((resolve) => {
    if (typeof window.requestIdleCallback === 'function') window.requestIdleCallback(() => resolve(), { timeout: 5_000 })
    else window.setTimeout(resolve, 200)
  })
}
