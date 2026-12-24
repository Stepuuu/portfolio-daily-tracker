// 记一笔: the one place a trade, dividend or cash movement is entered (plan EN-1). Opened by the shell from
// the header button, the N key, the bottom bar, a holdings row's 买 / 卖 (prefilled), an alert or a plan.
// Two steps in the same dialog: the form, then 核对入账 (the backend's preview). Enter moves forward each
// time: 预览入账, then 确认入账, each from its own key press. Nothing is booked before that second press.
//
// Each opening is a session: a preview that answers after the dialog was closed or reopened belongs to no
// form and is discarded, never shown. A preview left behind (返回修改, 取消, closing the tab) is discarded
// with a request that outlives the page; one that cannot be discarded is retried later, and the backend
// lets an abandoned manual preview expire after 2 hours.
//
// 更正 opens the same dialog on a booked event (`corrects`): one preview then holds the reversal of that event and
// the corrected one, so both are booked or neither (features/ledger/correction.ts).
import { useEffect, useId, useLayoutEffect, useRef, useState } from 'react'
import { Eye } from 'lucide-react'
import { Button, Dialog, InlineAlert, LongValue, Skeleton, numeric } from '@/components/ui'
import { getApiErrorMessage } from '@/services/api'
import { abandonLedgerProposal, proposeEvents } from '@/services/ledger'
import { browserStorage, rememberEntry } from '@/lib/entryDefaults'
import { correctionTitle } from '@/features/ledger/correction'
import { KIND_FIELDS, entryCurrency, parseTicker, type EntryValues, type EventInput } from '@/features/ledger/entry'
import { sourceLabel, tickerNames } from '@/features/ledger/events'
import { kindLabel } from '@/features/ledger/kinds'
import { correctionRefusal, eventLineShown, ledgerErrorText } from '@/features/ledger/review'
import type { LedgerEvent, Proposal } from '@/features/ledger/types'
import { useAppMode } from '@/components/shell/useAppMode'
import { useShell } from '@/components/shell/shellStore'
import { EntryForm } from './EntryForm'
import { NO_PROPOSAL, ProposalReview, ProposalReviewActions, useProposalReview } from './ProposalReview'
import { useLedgerEvents } from './useLedger'
import { t } from '@/lib/i18n'
import { tx } from '@/lib/i18nRich'

/**
 * What the dialog opens with (plan `EntryPrefill`). Every field is optional; what is given wins over the
 * remembered defaults. Amounts are decimal strings.
 */
export interface EntryDraft {
  /** Ledger event kind: buy, sell, dividend, deposit, withdrawal, fx, transfer, split, fee, interest, fund_*, opening. */
  kind?: string
  /** Ledger ticker, e.g. SHA:600519. */
  ticker?: string
  /** Display name of the ticker. */
  name?: string
  account?: string
  /** Currency of a cash entry (trades take their market's). */
  currency?: string
  quantity?: string
  price?: string
  /** The fee of a trade; left out, the estimate is offered. */
  fee?: string
  /** Of a cash entry. */
  amount?: string
  fxRate?: string
  toAccount?: string
  toCurrency?: string
  receivedAmount?: string
  allowMargin?: boolean
  /** YYYY-MM-DD. */
  date?: string
  note?: string
  /** 更正: the id of the booked event this entry replaces (features/ledger/correction.ts `correctionDraft`). */
  corrects?: string
  /** The trade plan the entry comes from (shown; the preview checks plans by ticker on its own). */
  planId?: string | number
  /** Where it was opened: `import`, `screenshot` and `assistant` become the events' `source`. */
  source?: 'today' | 'alert' | 'plan' | 'assistant' | 'import' | 'screenshot'
}

/** The plan's name for the same thing. */
export type EntryPrefill = EntryDraft

export interface EntryDialogProps {
  open: boolean
  onClose: () => void
  /** Prefill from where the dialog was opened (a holdings row's 买 / 卖), else empty. */
  draft?: EntryDraft | null
}

// Previews this page left behind whose discard did not reach the backend; tried again on the next preview.
const unreconciled = new Set<string>()

async function abandon(id: string): Promise<void> {
  if (await abandonLedgerProposal(id)) unreconciled.delete(id)
  else unreconciled.add(id)
}

function retryAbandoned(): void {
  for (const id of [...unreconciled]) void abandon(id)
}

export function EntryDialog({ open, onClose, draft }: EntryDialogProps) {
  const formId = useId()
  const { readOnlyReason } = useAppMode()
  const [proposal, setProposal] = useState<Proposal | null>(null)
  const [values, setValues] = useState<EntryValues | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [session, setSession] = useState({ open, draft, count: 0 })
  const confirmRef = useRef<HTMLButtonElement>(null)
  // 更正: the event as booked, whatever the draft says.
  const corrects = open ? draft?.corrects : undefined
  const history = useLedgerEvents(Boolean(corrects))
  const original = corrects ? history.data?.find((event) => event.id === corrects) : undefined
  const lastField = useRef<HTMLElement | null>(null)
  // The session whose answers may still land: changes when the dialog closes or opens again.
  const live = useRef<number | null>(open ? session.count : null)

  // A new opening (or a new draft) starts from scratch.
  if (session.open !== open || session.draft !== draft) {
    setSession({ open, draft, count: session.count + (open ? 1 : 0) })
    if (open) {
      setProposal(null)
      setValues(null)
      setError(null)
      setBusy(false)
    }
  }
  useLayoutEffect(() => {
    live.current = open ? session.count : null
  }, [open, session.count])

  const finish = () => {
    // A correction says nothing about what is entered next.
    if (values && !corrects) {
      rememberEntry(browserStorage(), {
        account: values.account, kind: values.kind,
        currency: KIND_FIELDS[values.kind].currency === 'choose' ? values.currency : undefined,
      })
    }
    setProposal(null)
    onClose()
  }
  const review = useProposalReview(proposal ?? NO_PROPOSAL, {
    onConfirmed: finish,
    toastAction: () => {
      if (!values || corrects) return undefined
      const next = { account: values.account, date: values.date, kind: values.kind === 'opening' ? undefined : values.kind }
      return { label: t('再记一笔'), onClick: () => useShell.getState().openEntry(next) }
    },
  })

  // Before paint, so a fresh Enter right after the review appears confirms it (a held one does not).
  useLayoutEffect(() => {
    if (proposal) confirmRef.current?.focus()
  }, [proposal])

  // Closing the tab while reviewing leaves nothing waiting in 待确认.
  const pending = proposal && !review.done ? proposal.id : null
  useEffect(() => {
    if (!pending) return
    const leave = () => void abandon(pending)
    window.addEventListener('pagehide', leave)
    return () => window.removeEventListener('pagehide', leave)
  }, [pending])

  const token = session.count
  const preview = async (events: EventInput[], entered: EntryValues, current: () => boolean) => {
    setError(null)
    retryAbandoned()
    try {
      const result = await proposeEvents(events, { transient: true })
      // Closed or reopened meanwhile: this answer belongs to no form on screen.
      if (live.current !== token) {
        void abandon(result.id)
        return true
      }
      // What was changed while it was made is not in it: never confirm one thing with another on the form.
      if (!current()) {
        void abandon(result.id)
        return false
      }
      setValues(entered)
      setProposal(result)
    } catch (exc) {
      if (live.current === token) setError((corrects ? correctionRefusal : ledgerErrorText)(getApiErrorMessage(exc)))
    }
    return true
  }

  /** Leaving the review without booking drops the preview, so it does not wait in 待确认. */
  const dropPreview = () => {
    if (proposal && !review.done) void abandon(proposal.id)
  }
  const back = () => {
    dropPreview()
    setProposal(null)
    window.requestAnimationFrame(() => {
      const form = document.getElementById(formId)
      const field = lastField.current
      const target = field && form?.contains(field) && !field.matches(':disabled')
        ? field
        : form?.querySelector<HTMLElement>('input:not([type=hidden]):not([disabled]), select')
      target?.focus()
    })
  }
  const close = () => {
    dropPreview()
    onClose()
  }

  const reviewing = proposal !== null
  const footer = reviewing ? (
    <ProposalReviewActions ref={confirmRef} review={review} onBack={back} />
  ) : (
    <>
      <Button variant="ghost" onClick={close}>{t('取消')}</Button>
      <Button
        type="submit"
        form={formId}
        variant="primary"
        icon={Eye}
        loading={busy}
        disabledReason={readOnlyReason ?? (corrects && !original ? t('还没有读到要更正的记录') : undefined)}
        tipAlign="end"
        aria-keyshortcuts="Enter"
      >
        {t('预览入账')}
      </Button>
    </>
  )

  return (
    <Dialog
      open={open}
      onClose={close}
      title={reviewing ? t('核对入账') : corrects ? correctionTitle({ kind: draft?.kind ?? '', date: draft?.date ?? '' }) : t('记一笔')}
      description={reviewing && values ? `${corrects ? t('更正 · ') : ''}${subtitle(values)}` : corrects ? t('原记录会被冲销，改好的记录按新的一笔入账；两步一起确认，要么都入账，要么都不入账。') : undefined}
      size="md"
      closeOnBackdrop={false}
      askBeforeDiscard
      footer={footer}
    >
      <div hidden={reviewing}>
        {error && <InlineAlert tone="warn" title={t('无法预览')} className="mb-4">{error}</InlineAlert>}
        {corrects && <Replaced event={original} loading={history.isPending} error={history.isError ? getApiErrorMessage(history.error) : null} events={history.data} />}
        {(!corrects || original) && (
        <EntryForm
          key={session.count}
          id={formId}
          draft={draft ?? {}}
          original={original}
          onPreview={preview}
          onBusyChange={(next) => {
            if (live.current === token) setBusy(next)
          }}
          onClose={close}
          lastFieldRef={lastField}
        />
        )}
      </div>
      {proposal && <ProposalReview proposal={proposal} review={review} onBack={back} />}
    </Dialog>
  )
}

/** The booked event a correction starts from, or why it is not there. */
function Replaced({ event, events, loading, error }: { event: LedgerEvent | undefined; events: LedgerEvent[] | undefined; loading: boolean; error: string | null }) {
  if (event) {
    return (
      <p className="mb-4 rounded-md bg-surface-2 px-3 py-2 text-table text-fg-2">
        <span className="mr-2 text-fg-3">{t('原记录')}</span>
        <span className={numeric}><LongValue value={eventLineShown(event, undefined, tickerNames(events ?? []))} /></span>
        <span className="text-fg-3">{' '}{tx('· 来源 {sourceLabel}', { sourceLabel: sourceLabel(event.source) })}</span>
      </p>
    )
  }
  if (loading) return <div role="status" aria-label={t('正在读取原记录')} className="mb-4"><Skeleton lines={3} /></div>
  return <InlineAlert tone="warn" title={t('读不到要更正的记录')} className="mb-4">{error ?? t('流水里已经没有这笔记录，请关闭后重新打开流水。')}</InlineAlert>
}

function subtitle(values: EntryValues): string {
  const ticker = parseTicker(values.ticker)
  const currency = entryCurrency(values, ticker)
  return [kindLabel(values.kind), values.account, values.date, currency && KIND_FIELDS[values.kind].currency === 'choose' ? currency : '']
    .filter(Boolean).join(' · ')
}

export default EntryDialog
