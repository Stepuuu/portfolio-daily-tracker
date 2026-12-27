// How the strategies of two runs differ, line by line: − stands before a line that only the first has, + before one that only the second
// has, and the changed part of a line is marked. A strategy made of rules is told in a sentence; its lines are those of the same thing as code.
import { useMemo, useState, type ReactNode } from 'react'
import { useQueries } from '@tanstack/react-query'
import { Button, Select, Skeleton, cx, focusRing, numeric } from '@/components/ui'
import type { Overlay, SourceBody } from '@/features/backtest/contract'
import { diffLines, foldedDiff, textsOf, type DiffLine } from '@/features/backtest/records'
import { BACKTEST_KEY, checkStrategy, refusal } from '@/services/backtest'
import { t } from '@/lib/i18n'
import { SHEET } from '../shared/edge'
import { LookKey } from '../shared/ChartReadout'
import { CODE_FONT } from '../shared/ProblemNote'
import { lookOf } from './OverlayChart'

interface Told { text: string | null; sentence: string | null; problem: string | null; pending: boolean }

/** The code of each strategy, and the sentence of a rule: the service writes both. */
function useTold(sources: SourceBody[]): Told[] {
  const answers = useQueries({
    queries: sources.map((source) => ({
      queryKey: [...BACKTEST_KEY, 'told', source] as const, enabled: source.kind === 'rule', staleTime: Infinity, retry: false,
      queryFn: ({ signal }: { signal: AbortSignal }) => checkStrategy(source, signal),
    })),
  })
  return sources.map((source, index) => {
    if (source.kind === 'code') return { text: source.code, sentence: null, problem: null, pending: false }
    const { data, isError, error, isPending } = answers[index]
    return { text: data?.python ?? null, sentence: data?.sentence ?? null, problem: isError ? refusal(error).message : null, pending: isPending }
  })
}

export function CodeDiff({ runs, names }: { runs: Overlay['runs']; names: string[] }) {
  const texts = useMemo(() => textsOf(runs), [runs])
  const told = useTold(texts.map(({ source }) => source))
  const [pair, setPair] = useState<[number, number]>([0, 1])
  if (texts.length < 2) return null
  const [a, b] = pair.every((at) => at < texts.length) ? pair : [0, 1]
  const [before, after] = [told[a], told[b]]
  const rules = texts.some(({ source }) => source.kind === 'rule')
  const problem = before.problem ?? after.problem
  const options = texts.map(({ index }, at) => ({ value: String(at), label: names[index] }))
  const pick = (side: 0 | 1, value: string) => {
    const at = options.findIndex((option) => option.value === value)
    setPair(side ? [a === at ? b : a, at] : [at, b === at ? a : b])
  }
  const lines = before.text !== null && after.text !== null ? <Lines key={`${a}-${b}`} before={before.text} after={after.text} /> : null
  // Which run each sign stands for.
  const signs = (
    <span className="flex min-w-0 flex-wrap items-center gap-x-4 gap-y-1 text-table text-fg-2">
      {[a, b].map((at, side) => (
        <span key={side} className="inline-flex min-w-0 items-center gap-1.5"><span aria-hidden className={cx('grid h-4 w-4 place-items-center rounded text-caption text-fg', side ? 'bg-accent/20' : 'bg-fg/10')}>{side ? '+' : '−'}</span><LookKey look={lookOf(texts[at].index)} /><span className="truncate">{names[texts[at].index]}</span></span>
      ))}
    </span>
  )
  return (
    <section aria-label={t('策略哪里不一样')} className={SHEET}>
      <div className="flex min-h-8 flex-wrap items-center gap-x-4 gap-y-2">
        <h2 className="text-title text-fg">{t('策略哪里不一样')}</h2>
        {texts.length > 2 ? (
          <span className="flex min-w-0 items-center gap-2 max-sm:w-full max-sm:flex-col max-sm:items-stretch">
            <Select size="sm" aria-label={t('先看哪一个')} value={String(a)} options={options} onChange={(event) => pick(0, event.target.value)} className="w-56 max-sm:w-full" />
            <span className="text-table text-fg-3 max-sm:hidden">{t('和')}</span>
            <Select size="sm" aria-label={t('和哪一个比')} value={String(b)} options={options} onChange={(event) => pick(1, event.target.value)} className="w-56 max-sm:w-full" />
          </span>
        ) : null}
        {!rules && signs}
      </div>
      {(before.pending || after.pending) && <div role="status" aria-label={t('正在读取策略')} className="mt-2"><Skeleton lines={4} /></div>}
      {problem && <p role="alert" className="mt-2 text-table text-warn">{t('读不出策略：{message}', { message: problem })}</p>}
      {rules && (
        <dl className="mt-2 flex max-w-4xl flex-col gap-2 text-body">
          {[a, b].map((at) => (told[at].sentence ?? (texts[at].source.kind === 'code' ? t('用代码写的，点开下面逐行比。') : null)) && (
            <div key={at} className="flex items-baseline gap-2"><dt className="shrink-0"><LookKey look={lookOf(texts[at].index)} /><span className="sr-only">{names[texts[at].index]}</span></dt><dd className={told[at].sentence ? 'text-fg' : 'text-fg-2'}>{told[at].sentence ?? t('用代码写的，点开下面逐行比。')}</dd></div>
          ))}
        </dl>
      )}
      {lines && (rules
        ? <details className="mt-2"><summary className={cx('w-fit cursor-pointer rounded-sm text-table text-fg-3 hover:text-fg-2', focusRing)}>{t('写成代码，逐行比')}</summary><div className="mt-2">{signs}</div>{lines}</details>
        : lines)}
    </section>
  )
}

function Lines({ before, after }: { before: string; after: string }) {
  const parts = useMemo(() => foldedDiff(diffLines(before, after)), [before, after])
  const [open, setOpen] = useState<ReadonlySet<number>>(new Set())
  if (parts.every(({ lines }) => lines.every(({ kind }) => kind === 'same'))) return <p className="mt-2 text-table text-fg-2">{t('每一行都一样。')}</p>
  return (
    <div data-diff="" tabIndex={0} role="group" aria-label={t('两份策略逐行比较')} className={cx('relative mt-2 max-h-[560px] overflow-auto rounded-lg border border-line bg-surface py-1.5 text-table', focusRing)}>
      <div className="w-max min-w-full">
        {parts.map(({ lines, folded }, index) => (folded && !open.has(index)
          ? (
            <div key={index} className="border-y border-line bg-surface-2/50 pl-2 first:border-t-0 last:border-b-0">
              <Button size="sm" variant="ghost" className={numeric} onClick={() => setOpen(new Set([...open, index]))}>{t('这里有 {count} 行一样，点开看', { count: lines.length })}</Button>
            </div>
          )
          : lines.map((line) => <Line key={`${line.kind}-${line.left}-${line.right}`} line={line} />)))}
      </div>
    </div>
  )
}

/** The line with its changed words marked. */
function marked(text: string, marks: [number, number][], className: string): ReactNode[] {
  const parts: ReactNode[] = []
  let at = 0
  for (const [from, to] of marks) {
    parts.push(text.slice(at, from), <mark key={from} className={cx('rounded-sm text-fg', className)}>{text.slice(from, to)}</mark>)
    at = to
  }
  return [...parts, text.slice(at)]
}

function Line({ line }: { line: DiffLine }) {
  const { kind, left, right, text, marks = [] } = line
  const strong = kind === 'gone' ? 'bg-fg/[.12]' : 'bg-accent/30'
  return (
    <div data-line={kind} className={cx('flex min-h-5 leading-5', kind === 'gone' && 'bg-fg/[.06] text-fg-2', kind === 'new' && 'bg-accent/10 text-fg', kind === 'same' && 'text-fg-2')} style={{ fontFamily: CODE_FONT }}>
      <span aria-hidden className="w-10 shrink-0 select-none pr-2 text-right text-fg-3">{left}</span>
      <span aria-hidden className="w-10 shrink-0 select-none pr-2 text-right text-fg-3">{right}</span>
      <span aria-hidden className="w-5 shrink-0 select-none text-center">{kind === 'gone' ? '−' : kind === 'new' ? '+' : ''}</span>
      {kind !== 'same' && <span className="sr-only">{kind === 'gone' ? t('只在前一个：') : t('只在后一个：')}</span>}
      <code className="whitespace-pre pr-4" style={{ fontFamily: CODE_FONT }}>
        {marks.length ? marked(text, marks, strong) : text || ' '}
      </code>
    </div>
  )
}
