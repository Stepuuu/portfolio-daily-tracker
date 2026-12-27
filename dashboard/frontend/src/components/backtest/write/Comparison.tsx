// Two texts of one strategy beside each other: an older version against the present one, or this page's against another tab's. Code is compared line by
// line; a rule by its sentence, one part on each line, which is how one thinks about it.
import { useEffect, useRef, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Button, Dialog, InlineAlert, Skeleton, cx, numeric } from '@/components/ui'
import { focusRingInset } from '@/components/ui/cx'
import type { SourceBody } from '@/features/backtest/contract'
import { specOf, type Table } from '@/features/backtest/rules3'
import { checkStrategy, fetchVersion, fetchVersions, refusal, versionsKey } from '@/services/backtest'
import { t } from '@/lib/i18n'
import { useSpace } from '../shared/space'
import { asSaved } from './codeText'
import type { Work } from './drafts'
import type { Conflict, Writer } from './useWriter'
import { savedTime } from './words'

/** The sentence of a rule, one part on each line. */
export const inLines = (sentence: string): string => sentence.replace(/([；;])\s*/g, '$1\n').replace(/(，并且|，或者|, and |, or )/g, '$1\n  ') // zh-ok: the words of the service's sentence

/** A text as it is compared. */
function useWords(source: SourceBody | null): { text: string | null; problem: string | null } {
  // Only these two: a stored file carries more, which the check does not take.
  const rule = source?.kind === 'rule' ? { kind: source.kind, rule: source.rule } : null
  const said = useQuery({ queryKey: ['backtest', 'check', rule] as const, queryFn: ({ signal }) => checkStrategy(rule!, signal), enabled: rule !== null, staleTime: Infinity, retry: false })
  if (!source) return { text: null, problem: null }
  if (source.kind === 'code') return { text: asSaved(source.code), problem: null }
  return { text: said.data ? inLines(said.data.sentence ?? JSON.stringify(source.rule, null, 2)) : null, problem: said.isError ? refusal(said.error).message : null }
}

export function Compared({ before, after, labels, className }: { before: SourceBody | null; after: SourceBody | null; labels: [string, string]; className?: string }) {
  const [a, b] = [useWords(before), useWords(after)]
  const host = useRef<HTMLDivElement>(null)
  const space = useSpace()
  const narrow = space === 'phone' || space === 'slim'
  const [failed, setFailed] = useState(false)
  const kind = before?.kind === 'code' ? 'code' : 'words'
  const [left, right] = [a.text, b.text]
  useEffect(() => {
    if (left === null || right === null || left === right) return
    let [on, end] = [true, () => {}]
    import('./mergeSetup').then(({ drawComparison }) => { if (on && host.current) end = drawComparison(host.current, { before: left, after: right, kind, labels, narrow }) }, () => on && setFailed(true))
    return () => { on = false; end() }
  }, [left, right, kind, narrow, labels[0], labels[1]])
  const problem = a.problem ?? b.problem ?? (failed ? t('比较没有打开。') : null)
  return (
    <div className={cx('flex min-h-0 min-w-0 flex-col', className)}>
      {!narrow ? <div className="grid grid-cols-2 border-b border-line text-caption text-fg-3">{labels.map((label) => <p key={label} className="px-3 py-1.5">{label}</p>)}</div>
        : left !== right && !problem && (
          <p className="flex flex-wrap gap-x-4 border-b border-line px-3 py-1.5 text-caption text-fg-2">
            {labels.map((label, index) => <span key={label} className="inline-flex items-center gap-1.5"><span aria-hidden className={cx('h-3 w-[3px]', index ? 'bg-accent' : 'bg-fg-3')} />{label}</span>)}
          </p>
        )}
      {problem ? <p role="alert" className="p-3 text-table text-warn">{problem}</p> : left === null || right === null ? <div className="p-3"><Skeleton lines={6} /></div>
        : left === right ? <p className="p-3 text-table text-fg-2">{t('两边一样。')}</p> : <div ref={host} data-comparison={kind} className="min-h-0 flex-1 overflow-auto [&_.cm-mergeView]:min-w-0" />}
    </div>
  )
}

const bodyOf = (work: Work, table: Table): SourceBody | null => {
  if (work.kind === 'code') return { kind: 'code', code: work.code }
  const spec = work.rule && specOf(work.rule, table).spec
  return spec ? { kind: 'rule', rule: spec } : null
}

/** Every saved text of a strategy, newest first; the one chosen beside the text on the page. */
export function VersionsDialog({ writer, open, onClose }: { writer: Writer; open: boolean; onClose: () => void }) {
  return <Dialog open={open} onClose={onClose} title={t('以前的版本')} size="lg" className="max-w-[1080px]">{open && writer.work && <Versions writer={writer} work={writer.work} onClose={onClose} />}</Dialog>
}

function Versions({ writer, work, onClose }: { writer: Writer; work: Work; onClose: () => void }) {
  const versions = useQuery({ queryKey: versionsKey(work.id), queryFn: ({ signal }) => fetchVersions(work.id, signal), staleTime: 0 })
  const items = versions.data?.items ?? []
  const [chosen, setChosen] = useState<string | null>(null)
  const sha = chosen ?? items.find(({ sha256 }) => sha256 !== work.base?.sha256)?.sha256 ?? items[0]?.sha256 ?? null
  const version = useQuery({ queryKey: [...versionsKey(work.id), sha], queryFn: ({ signal }) => fetchVersion(work.id, sha!, signal), enabled: sha !== null, staleTime: Infinity })
  const item = items.find(({ sha256 }) => sha256 === sha)
  if (versions.isPending) return <Skeleton lines={5} h={16} />
  if (versions.isError) return <InlineAlert tone="warn" title={t('读不到以前的版本')} action={<Button size="sm" onClick={() => void versions.refetch()}>{t('重试')}</Button>}>{refusal(versions.error).message}</InlineAlert>
  return (
    <div className="grid min-h-0 gap-4 md:h-[min(560px,65dvh)] md:grid-cols-[13rem_minmax(0,1fr)]">
      <ul aria-label={t('版本')} className="flex min-w-0 flex-col overflow-y-auto max-md:max-h-40">
        {items.map(({ sha256, created_at, note, runs }) => {
          const now = sha256 === work.base?.sha256
          return (
            <li key={sha256 + created_at}>
              <button type="button" aria-pressed={sha256 === sha} onClick={() => setChosen(sha256)} className={cx('flex w-full min-w-0 flex-col rounded-md px-2.5 py-1.5 text-left hover:bg-surface-2', sha256 === sha && 'bg-fg/[.08] hover:bg-fg/[.08]', focusRingInset)}>
                <span className={cx('text-table text-fg', numeric)}>{savedTime(created_at)}{now && <span className="text-fg-3"> · {t('现在这一版')}</span>}</span>
                {(note || runs > 0) && <span className="truncate text-caption text-fg-3">{[note, runs > 0 && t('回测过 {count} 次', { count: runs })].filter(Boolean).join(' · ')}</span>}
              </button>
            </li>
          )
        })}
      </ul>
      <div className="flex min-h-[16rem] min-w-0 flex-col overflow-hidden rounded-lg border border-line">
        <Compared className="flex-1" before={version.data ?? null} after={bodyOf(work, writer.table)} labels={[item ? t('{time} 的版本', { time: savedTime(item.created_at) }) : '', t('现在页面上的')]} />
        <div className="flex items-center justify-end gap-3 border-t border-line px-3 py-2">
          <span className="mr-auto text-table text-fg-3">{t('恢复也是新存一版，现在的不会丢。')}</span>
          <Button variant="primary" loading={writer.saving} disabledReason={writer.readOnlyReason ?? (!version.data ? t('正在读取这一版') : item?.sha256 === work.base?.sha256 && !writer.dirty ? t('这就是现在的版本') : undefined)} tipAlign="end" onClick={() => { writer.restore(version.data!); onClose() }}>{t('恢复这一版')}</Button>
        </div>
      </div>
    </div>
  )
}

/** Another tab or program has saved the same file since: both texts, and what to keep. */
export function ConflictDialog({ writer }: { writer: Writer }) {
  const { conflict, resolve } = writer
  return (
    <Dialog
      open={conflict !== null} onClose={() => resolve('later')} size="lg" className="max-w-[1080px]" closeOnBackdrop={false} title={t('这个策略在别处也改过了')}
      description={t('可能是另一个标签页存的。选一份留在策略里，或者两份都留。')}
      footer={(
        <>
          <Button variant="ghost" className="mr-auto" onClick={() => resolve('both')}>{t('两份都留：把我的另存一份')}</Button>
          <Button onClick={() => resolve('theirs')}>{t('用那边的')}</Button>
          <Button variant="primary" onClick={() => resolve('mine')}>{t('用我这里的')}</Button>
        </>
      )}
    >
      {conflict && <ConflictTexts conflict={conflict} writer={writer} />}
    </Dialog>
  )
}

function ConflictTexts({ conflict, writer }: { conflict: Conflict; writer: Writer }) {
  const mine = writer.works[conflict.id]
  if (!mine) return null
  return (
    <div className="flex h-[min(480px,55dvh)] flex-col overflow-hidden rounded-lg border border-line">
      <Compared className="flex-1" before={conflict.current} after={bodyOf(mine, writer.table)} labels={[t('那边的，{time} 存的', { time: savedTime(conflict.current.updated_at) }), t('我这里的，还没存')]} />
    </div>
  )
}
