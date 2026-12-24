// 计划与复盘 › 笔记 (/notes): research notes written for later review (`/api/ledger/journal`): the thesis, what would
// prove it wrong, and a date to look again. Notes are append-only and travel with the ledger backup; due ones show
// on 今日. The list comes first; the form stands on the page only while there is no note, and opens from 写笔记
// afterwards (closing it keeps what was typed). `/notes?note=<id>` scrolls to that note. Reading never creates the
// ledger file or its table (demo included); "due" counts by the backend's today. A save without an answer is looked
// up in the list before anything is said or sent again, since a note stored twice cannot be removed.
import { useEffect, useId, useRef, useState, type FormEvent } from 'react'
import { useSearchParams } from 'react-router-dom'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { PencilLine } from 'lucide-react'
import {
  Badge, Button, DateInput, Dialog, Field, InlineAlert, Page, Panel, Skeleton, Textarea, cx, numeric, toast,
} from '@/components/ui'
import { TickerInput } from '@/components/inputs/TickerInput'
import { StockLink } from '@/components/stock'
import { getApiErrorMessage, httpStatus } from '@/services/api'
import { addJournalEntry, LEDGER_JOURNAL_KEY } from '@/services/ledger'
import { fetchJournal, type JournalEntry } from '@/services/today'
import { fmtDate } from '@/lib/format'
import { t } from '@/lib/i18n'
import { parseTicker } from '@/features/ledger/entry'
import { ledgerErrorText } from '@/features/ledger/review'
import { REVIEW_DAYS, addDays } from '@/features/plans/form'
import { useTodayLookup } from '@/features/plans/hooks'
import { UnknownOutcome, lostAnswer, notConfirmed, readBack, sameNote, storedNote, type NoteBody } from '@/features/plans/readBack'
import { listingKey } from '@/features/plans/view'
import { useAppMode } from '@/components/shell/useAppMode'
import { useLedgerCalendar } from '@/components/ledger/useLedger'

/** `review_on` is null until it is chosen: a month from today then. */
const EMPTY = { ticker: '', thesis: '', invalidation: '', review_on: null as string | null }
const INTRO = t('保留当时的判断，到期复查；写下后不能修改，随账本一起备份。')
const SAVE = t('保存笔记')

/** The earlier save was stored after all, and the form has been changed since. */
class StoredEarlier extends Error {}

const errorTitle = (error: Error) => (error instanceof UnknownOutcome ? t('结果未知') : error instanceof StoredEarlier ? t('上一次的内容已经存入') : t('没有保存'))

function Note({ entry, name, due, marked }: { entry: JournalEntry; name: string | undefined; due: boolean; marked: boolean }) {
  const ticker = parseTicker(entry.ticker)
  return (
    <li
      data-note={entry.id}
      tabIndex={-1}
      className={cx(
        'px-4 py-4 outline-none transition-colors duration-[120ms] first:rounded-t-lg last:rounded-b-lg',
        marked && 'bg-surface-2 shadow-[inset_2px_0_0_rgb(var(--accent))]',
      )}
    >
      <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
        <h3 className="flex min-w-0 flex-wrap items-baseline gap-x-2 text-body">
          {ticker ? <StockLink ticker={ticker} name={name} /> : <span className="font-medium text-fg">{entry.ticker}</span>}
          {ticker && <span className={cx('text-caption font-normal text-fg-3', numeric)}>{ticker}</span>}
        </h3>
        <span className={cx('flex items-center gap-2 text-caption text-fg-3', numeric)}>
          {t('写于 {date}', { date: fmtDate(entry.created_at) })}
          {due ? <Badge tone="warn">{t('复查到期 {date}', { date: entry.review_on })}</Badge> : <span>{t('复查 {date}', { date: entry.review_on })}</span>}
        </span>
      </div>
      <div className="mt-2 grid gap-x-8 gap-y-3 md:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
        <div className="min-w-0">
          <p className="text-caption text-fg-3">{t('投资逻辑 / 复盘结论')}</p>
          <p className="whitespace-pre-wrap text-body text-fg [overflow-wrap:anywhere]">{entry.thesis}</p>
        </div>
        <div className="min-w-0">
          <p className="text-caption text-fg-3">{t('判断失效条件')}</p>
          <p className="whitespace-pre-wrap text-body text-fg-2 [overflow-wrap:anywhere]">{entry.invalidation}</p>
        </div>
      </div>
    </li>
  )
}

export default function Notes() {
  const client = useQueryClient()
  const formId = useId()
  const { readOnlyReason } = useAppMode()
  const journal = useQuery({ queryKey: LEDGER_JOURNAL_KEY, queryFn: fetchJournal })
  const names = useTodayLookup().names
  const [params, setParams] = useSearchParams()
  const [form, setForm] = useState(EMPTY)
  const [submitted, setSubmitted] = useState(false)
  const [writing, setWriting] = useState(false)
  const [marked, setMarked] = useState<string | null>(null)
  const today = useLedgerCalendar().calendar?.today ?? null
  const reviewOn = form.review_on ?? (today ? addDays(today, REVIEW_DAYS) : null) ?? ''
  const entries = journal.data?.entries
  /** The last save that got no answer: what was sent, and the notes there were before it. */
  const lost = useRef<{ sent: NoteBody; known: ReadonlySet<string> } | null>(null)
  const [checking, setChecking] = useState(false)
  const save = useMutation({
    mutationFn: async (sent: NoteBody) => {
      const before = lost.current
      const known = before?.known ?? new Set((entries ?? []).map((entry) => entry.id))
      const look = async (note: NoteBody, waits?: number[]) => {
        setChecking(true)
        const found = await readBack(async () => storedNote((await fetchJournal()).entries, note, known), waits)
        setChecking(false)
        return found
      }
      if (before) {
        const found = await look(before.sent, [0])
        if (found.state === 'unreadable') throw new UnknownOutcome(notConfirmed(found.state, t('条笔记'), SAVE))
        if (found.state === 'stored') {
          lost.current = null
          if (sameNote(before.sent, sent)) return
          void client.invalidateQueries({ queryKey: LEDGER_JOURNAL_KEY })
          throw new StoredEarlier(t('没有收到回答的那一次已经存为一条笔记，笔记不能修改。现在的内容与它不同：再按「{save}」会另存一条。', { save: SAVE }))
        }
      }
      try {
        await addJournalEntry(sent)
      } catch (error) {
        if (!lostAnswer(httpStatus(error))) throw error
        lost.current = { sent, known }
        const found = await look(sent)
        if (found.state !== 'stored') throw new UnknownOutcome(notConfirmed(found.state, t('条笔记'), SAVE))
      }
      lost.current = null
    },
    onSuccess: async () => {
      setForm(EMPTY)
      setSubmitted(false)
      setWriting(false)
      toast.success(t('笔记已保存'))
      await client.invalidateQueries({ queryKey: LEDGER_JOURNAL_KEY })
    },
  })

  // `?note=<id>`: the note comes to the top of the page and stays marked. The address is then plain again, so going
  // back returns to where the page was left.
  const list = useRef<HTMLUListElement>(null)
  const followed = useRef<URLSearchParams | null>(null)
  useEffect(() => {
    const wanted = params.get('note')
    // One link is followed once: this runs again when the notes are read anew before the address changes.
    if (wanted === null || !entries || followed.current === params) return
    followed.current = params
    const next = new URLSearchParams(params)
    next.delete('note')
    setParams(next, { replace: true })
    const main = document.getElementById('main')
    const target = Array.from(list.current?.children ?? []).find((item) => item instanceof HTMLElement && item.dataset.note === wanted) as HTMLElement | undefined
    if (!target || !main) {
      toast.info(t('没有找到这条笔记，可能属于另一份账本。'))
      return
    }
    setMarked(wanted)
    main.scrollTop += target.getBoundingClientRect().top - main.getBoundingClientRect().top - 16
    target.focus({ preventScroll: true })
  }, [params, entries, setParams])

  const errors = submitted ? {
    ticker: form.ticker.trim() ? undefined : t('请从列表中选择标的（可输入代码或名称搜索）。'),
    thesis: form.thesis.trim() ? undefined : t('请写下投资逻辑或复盘结论'),
    invalidation: form.invalidation.trim() ? undefined : t('请写下判断失效的条件'),
    review_on: reviewOn ? undefined : t('请选择复查日期'),
  } : {}
  const submit = (event: FormEvent) => {
    event.preventDefault()
    setSubmitted(true)
    if (readOnlyReason || save.isPending || !form.ticker.trim() || !form.thesis.trim() || !form.invalidation.trim() || !reviewOn) return
    save.mutate({ ticker: form.ticker.trim(), thesis: form.thesis, invalidation: form.invalidation, review_on: reviewOn })
  }
  const fields = (
    <form id={formId} onSubmit={submit} noValidate className="flex flex-col gap-4">
      <Field label={t('标的')} required error={errors.ticker}>
        <TickerInput value={form.ticker} onChange={(ticker) => setForm((f) => ({ ...f, ticker }))} onSelect={(choice) => choice.ticker && setForm((f) => ({ ...f, ticker: choice.ticker! }))} />
      </Field>
      <Field label={t('投资逻辑 / 本次复盘结论')} required error={errors.thesis}>
        <Textarea rows={4} maxLength={4000} value={form.thesis} onChange={(event) => setForm((f) => ({ ...f, thesis: event.target.value }))} />
      </Field>
      <Field label={t('什么情况说明判断失效？')} required error={errors.invalidation}>
        <Textarea rows={3} maxLength={4000} value={form.invalidation} onChange={(event) => setForm((f) => ({ ...f, invalidation: event.target.value }))} />
      </Field>
      <Field label={t('计划复查日期')} required error={errors.review_on} hint={form.review_on === null && reviewOn ? t('默认 {days} 天后，到期时列在今日页', { days: REVIEW_DAYS }) : undefined}>
        <DateInput value={reviewOn} onChange={(event) => setForm((f) => ({ ...f, review_on: event.target.value }))} />
      </Field>
      {checking && <p role="status" className="text-table text-fg-2">{t('没有收到后端的回答，正在核对是否已经存入…')}</p>}
      {save.error && <InlineAlert tone="warn" title={errorTitle(save.error)}>{ledgerErrorText(getApiErrorMessage(save.error))}</InlineAlert>}
    </form>
  )
  const saveButton = (
    <Button type="submit" form={formId} variant="primary" loading={save.isPending} disabledReason={readOnlyReason} tipAlign={writing ? 'end' : 'start'}>
      {SAVE}
    </Button>
  )

  return (
    <Page className="gap-4 text-body text-fg">
      <h1 className="sr-only">{t('笔记')}</h1>
      {journal.isError && !entries && (
        <InlineAlert tone="warn" title={t('笔记读取失败')} action={<Button size="sm" onClick={() => void journal.refetch()}>{t('重试')}</Button>}>
          {getApiErrorMessage(journal.error)}
        </InlineAlert>
      )}
      {journal.isPending && <Panel aria-label={t('研究笔记')}><div role="status" aria-label={t('正在读取笔记')}><Skeleton lines={4} /></div></Panel>}
      {entries?.length === 0 && (
        <Panel title={t('写第一条笔记')} description={INTRO} className="max-w-[720px]">
          {fields}
          <div className="mt-4">{saveButton}</div>
        </Panel>
      )}
      {entries && entries.length > 0 && (
        <>
          <div className="flex flex-wrap items-center justify-between gap-3">
            <p className={cx('text-table text-fg-3', numeric)}>{t('共 {count} 条，新的在前', { count: entries.length })}</p>
            <Button variant="primary" icon={PencilLine} disabledReason={readOnlyReason} tipAlign="end" onClick={() => setWriting(true)}>{t('写笔记')}</Button>
          </div>
          <Panel aria-label={t('研究笔记')} padding="none">
            <ul ref={list} className="divide-y divide-line">
              {entries.map((entry) => (
                <Note
                  key={entry.id}
                  entry={entry}
                  name={names.get(listingKey(entry.ticker))}
                  due={today !== null && entry.review_on <= today}
                  marked={marked === entry.id}
                />
              ))}
            </ul>
          </Panel>
          <Dialog open={writing} onClose={() => setWriting(false)} size="md" closeOnBackdrop={false} askBeforeDiscard title={t('写给未来的自己')} description={INTRO}
            footer={<><Button variant="ghost" onClick={() => setWriting(false)}>{t('取消')}</Button>{saveButton}</>}>
            {fields}
          </Dialog>
        </>
      )}
    </Page>
  )
}
