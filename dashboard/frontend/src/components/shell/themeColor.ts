import { subscribeTheme, tokenHex } from '@/lib/theme'

/**
 * Keeps the browser's own bar (a phone's status bar) in the page's background colour. index.html gives both colours
 * by the system's preference; once the app runs, the theme it shows counts, also when it was chosen by hand.
 */
export function followThemeColor(): void {
  const apply = () => {
    for (const meta of document.querySelectorAll<HTMLMetaElement>('meta[name="theme-color"]')) meta.content = tokenHex('bg', meta.content)
  }
  subscribeTheme(apply)
  apply()
}
