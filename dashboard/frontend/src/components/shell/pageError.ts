// What happens when a page cannot be shown. After an update the files of the old build are gone: a page opened
// for the first time then fails to load, and only a reload brings the new build. That reload is done for the
// person once; a second failure soon after is not an old build, and reloading again would never end. Pure
// functions over an injected storage, so the guard is tested.

/** Where the time of the last automatic reload is kept: this tab only, across the reload. */
export const RELOAD_KEY = 'pdt.page-reload'
/** A failure within this time of an automatic reload is not answered with another one. */
export const RELOAD_AGAIN_MS = 60 * 60_000

type Storage = Pick<globalThis.Storage, 'getItem' | 'setItem'>

// Chrome, Edge and Firefox; Safari, also when the server answers a missing file with a page; and Vite's own error for a
// page's style sheet.
const CHUNK_ERROR = /dynamically imported module|Importing a module script failed|not a valid JavaScript MIME type|Unable to preload CSS/i

/** The file of a page could not be loaded (as opposed to a page that failed while it was drawn). */
export function isChunkError(error: unknown): boolean {
  return CHUNK_ERROR.test(error instanceof Error ? error.message : String(error ?? ''))
}

/**
 * Whether the page may be reloaded now without being asked; it is noted in `storage` before the answer is yes.
 * No when something the person is writing would be lost (`busy`), when it was done less than an hour ago (or
 * at a time the clock no longer agrees with), and when that cannot be written down: without the note the
 * reload could repeat for ever.
 */
export function claimReload(storage: Storage | undefined, now: number, busy: boolean): boolean {
  if (busy || !storage) return false
  try {
    const last = storage.getItem(RELOAD_KEY)
    if (last !== null && !(now - Number(last) >= RELOAD_AGAIN_MS)) return false // exact-ok: a time in ms
    storage.setItem(RELOAD_KEY, String(now))
    return storage.getItem(RELOAD_KEY) === String(now)
  } catch {
    return false
  }
}
