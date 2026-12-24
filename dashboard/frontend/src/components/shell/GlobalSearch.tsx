// The global ticker search in the header (plan EN-2): ⌘K or / focuses it, type a code or a name, pick
// a result and its stock page opens. From 1024 px it is a field in the header; below that an icon that
// opens the same field in a dialog. It also hosts the overlays that any page can open (MarketOverlays).
import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Search } from 'lucide-react'
import { Dialog, IconButton } from '@/components/ui'
import { InstrumentCombobox } from '@/components/inputs/InstrumentCombobox'
import { MarketOverlays } from '@/components/market/MarketOverlays'
import { stockHref } from '@/components/stock'
import { searchKeys } from '@/features/market/searchShortcut'
import type { InstrumentResult } from '@/lib/instrument'
import { t } from '@/lib/i18n'

export const SEARCH_ID = 'global-search'

/** Focuses the search field (keyboard shortcut ⌘K or /); on narrow screens opens the search sheet. */
export function focusSearch() {
  for (const id of [SEARCH_ID, `${SEARCH_ID}-icon`]) {
    const element = document.getElementById(id)
    if (element && element.getClientRects().length > 0) {
      element.focus()
      if (id !== SEARCH_ID) element.click()
      return
    }
  }
}

const PLACEHOLDER = t('搜索代码 / 名称')

function Shortcut() {
  return <kbd className="rounded border border-line px-1 font-sans text-caption text-fg-3">{searchKeys(navigator.platform)}</kbd>
}

export function GlobalSearch() {
  const navigate = useNavigate()
  const [text, setText] = useState('')
  const [sheet, setSheet] = useState(false)
  const [sheetText, setSheetText] = useState('')
  const pick = (choice: InstrumentResult) => {
    setText('')
    setSheetText('')
    setSheet(false)
    if (!choice.ticker) return
    // The keyboard goes with the reader: space and the arrows scroll the page that opens.
    ;(document.activeElement as HTMLElement | null)?.blur()
    navigate(stockHref(choice.ticker))
  }
  return (
    <>
      <span className="hidden lg:inline-flex">
        <InstrumentCombobox
          id={SEARCH_ID}
          value={text}
          onValueChange={setText}
          onPick={pick}
          pickFirstOnEnter
          onEscape={() => (text ? setText('') : (document.activeElement as HTMLElement | null)?.blur())}
          size="sm"
          ariaLabel={PLACEHOLDER}
          placeholder={PLACEHOLDER}
          prefix={<Search size={14} aria-hidden />}
          suffix={text ? undefined : <Shortcut />}
          className="w-[min(14rem,22vw)] xl:w-[min(12rem,22vw)] min-[1440px]:w-[min(14rem,22vw)]"
          listMinWidth={400}
          align="end"
        />
      </span>
      <span className="lg:hidden">
        <IconButton id={`${SEARCH_ID}-icon`} icon={Search} label={PLACEHOLDER} tipSide="bottom" tipAlign="end" onClick={() => setSheet(true)} />
      </span>
      <Dialog open={sheet} onClose={() => setSheet(false)} title={t('搜索代码 / 名称')} description={t('选中后打开股票页')}>
        <InstrumentCombobox
          value={sheetText}
          onValueChange={setSheetText}
          onPick={pick}
          pickFirstOnEnter
          ariaLabel={PLACEHOLDER}
          placeholder={t('代码或名称，如 600519 / 茅台 / 00700')}
          prefix={<Search size={16} aria-hidden />}
        />
      </Dialog>
      <MarketOverlays />
    </>
  )
}
