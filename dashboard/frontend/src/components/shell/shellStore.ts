// Shell-wide UI state: the 记一笔 dialog, the assistant dock and the 待确认 tray. Any page opens them
// through these actions (e.g. a holdings row's 买 / 问助手), so they live outside the React tree.
import { create } from 'zustand'
import type { EntryDraft } from '@/components/ledger/EntryDialog'
import { parseTicker } from '@/features/ledger/entry'
import { t } from '@/lib/i18n'

/**
 * What 问助手 puts in the assistant's input for an instrument: "关于 SHA:600519：", with the exchange code
 * only, checked against the ledger's ticker rule. Never a name: names come from imports, the ledger or a
 * quote provider, and typed into the input they would reach the model as the person's own words.
 * Undefined when `ticker` is not a valid code (the assistant then opens empty).
 * Use: `openAssistant(assistantPrefillFor(ticker))`.
 */
export function assistantPrefillFor(ticker: string | null | undefined): string | undefined {
  const code = parseTicker(ticker)
  return code ? t('关于 {code}：', { code }) : undefined
}

interface ShellState {
  entry: EntryDraft | null
  /** What 记一笔 starts from on the open page (a stock's page: that stock); null for an empty form. */
  pageEntry: EntryDraft | null
  assistantOpen: boolean
  /** Text to put in the assistant's input when it opens; `prefillId` changes on every request. */
  assistantPrefill: string | null
  prefillId: number
  trayOpen: boolean
  moreOpen: boolean
  shortcutsOpen: boolean
  /** What the open page shows, for the tab title and the header (`usePageTitle`); null for the route's label. */
  pageTitle: string | null
  /** Without a draft (the header, the bottom bar, N) the entry is about what the open page shows. */
  openEntry: (draft?: EntryDraft) => void
  setPageEntry: (draft: EntryDraft | null) => void
  closeEntry: () => void
  openAssistant: (prefill?: string) => void
  closeAssistant: () => void
  toggleAssistant: () => void
  setTrayOpen: (open: boolean) => void
  setMoreOpen: (open: boolean) => void
  setShortcutsOpen: (open: boolean) => void
  setPageTitle: (title: string | null) => void
}

export const useShell = create<ShellState>((set) => ({
  entry: null,
  pageEntry: null,
  assistantOpen: false,
  assistantPrefill: null,
  prefillId: 0,
  trayOpen: false,
  moreOpen: false,
  shortcutsOpen: false,
  pageTitle: null,
  openEntry: (draft) => set((state) => ({ entry: draft ?? state.pageEntry ?? {}, trayOpen: false, moreOpen: false })),
  setPageEntry: (draft) => set({ pageEntry: draft }),
  closeEntry: () => set({ entry: null }),
  openAssistant: (prefill) =>
    set((state) => ({ assistantOpen: true, assistantPrefill: prefill ?? null, prefillId: state.prefillId + 1, moreOpen: false })),
  closeAssistant: () => set({ assistantOpen: false }),
  toggleAssistant: () => set((state) => ({ assistantOpen: !state.assistantOpen, assistantPrefill: null })),
  setTrayOpen: (open) => set({ trayOpen: open }),
  setMoreOpen: (open) => set({ moreOpen: open }),
  setShortcutsOpen: (open) => set({ shortcutsOpen: open }),
  setPageTitle: (title) => set({ pageTitle: title }),
}))
