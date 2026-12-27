// 代码: the exact text that made this result, whatever the file says today, with numbered lines and a way into the editor. A rule is told in a
// sentence, with the same rule as code under it. A ready-made method has no code of its own, but can be made into one.
import { useEffect, useMemo, useRef } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { Check, Copy, PencilLine } from 'lucide-react'
import { useState } from 'react'
import { Button, ScrollBox, buttonClass, cx } from '@/components/ui'
import type { LibraryItem, RunResult3 } from '@/features/backtest/contract'
import { codeLines, type CodePart } from '@/features/backtest/result3'
import { draftId, isDraft } from '@/features/backtest/own3'
import { LIBRARY_KEY, checkStrategy, fetchLibrary } from '@/services/backtest'
import { t } from '@/lib/i18n'
import { openText, useWrite } from '../write/drafts'
import { CODE_FONT } from '../shared/ProblemNote'
import { Missing, Part } from './parts'

const LOOK: Record<CodePart['kind'], string | undefined> = { plain: undefined, word: 'text-accent', text: 'text-fg-2', note: 'text-fg-3', number: 'text-fg-2' }

/** The write page with this strategy open, at a line of it. */
export const editorHref = (id: string, line?: number | null): string =>
  `/backtest/write?file=${encodeURIComponent(id)}${line ? `&line=${line}` : ''}`

/** Opens the text of a run in 写策略: where it was written, when that is this browser and it was not changed since, else as a new strategy. */
export function useEditText(): (text: { source: RunResult3['source']; name: string | null | undefined; run_id: string }, line?: number | null) => void {
  const navigate = useNavigate()
  const { data: library } = useQuery({ queryKey: LIBRARY_KEY, queryFn: ({ signal }) => fetchLibrary(signal), staleTime: 60_000 })
  return ({ source, name, run_id }, line) => {
    if (!source) return
    const { runs, works } = useWrite.getState()
    const there = Object.keys(works).find((id) => runs[id]?.id === run_id)
    navigate(editorHref(there ?? openText(source, name || t('没有名字的策略'), library), line))
  }
}

/** The template of the write page that trades as a ready-made method does: what one begins with to change it. */
const TEMPLATES: Record<string, string> = {
  buy_and_hold: 'hold', ma_trend: 'sma', rsi_rebound: 'rsi', breakout: 'channel', sma_cross: 'two_sma', dual_ma: 'two_sma', rsi_mean_reversion: 'rsi',
}

export function Code({ result, method, line }: { result: RunResult3; method: LibraryItem | null; line: number | null }) {
  const { source, file_id, source_sha256 } = result
  const rule = source?.kind === 'rule' ? source.rule : null
  const said = useQuery({ queryKey: ['backtest', 'sentence', source_sha256, rule], queryFn: ({ signal }) => checkStrategy({ kind: 'rule', rule: rule! }, signal), enabled: rule !== null, staleTime: Infinity, retry: 1 })
  const unsaved = draftId(result) !== null
  const id = unsaved ? null : file_id ?? (method && !method.builtin && !isDraft(method.id) ? method.id : null)
  const edit = useEditText()
  if (!source) {
    return (
      <Part title={method?.name ?? t('现成的方法')}>
        <p className="max-w-prose text-body text-fg-2">{method?.summary ?? t('现成的方法，没有自己的代码。')}</p>
        {method && TEMPLATES[method.id] && <Link to={`/backtest/write?template=${TEMPLATES[method.id]}`} className={cx(buttonClass({ size: 'sm' }), 'self-start')}><PencilLine size={14} aria-hidden />{t('从它改出自己的策略')}</Link>}
      </Part>
    )
  }
  const text = source.kind === 'code' ? source.code : said.data?.python ?? null
  const newer = method && !method.builtin && method.sha256 !== null && source_sha256 !== null && method.sha256 !== source_sha256
  return (
    <Part
      title={source.kind === 'rule' ? source.rule.name : method?.name ?? t('这次运行的代码')}
      note={unsaved ? file_id ? t('这段文字没有保存，和存着的那一版不同') : t('这段文字没有保存成策略') : newer ? t('文件后来改过，这里是当时运行的那一版') : t('这次运行用的就是这一版')}
      actions={(
        <div className="flex gap-2">
          {text && <CopyButton text={text} />}
          {id && <Link to={editorHref(id)} className={buttonClass({ size: 'sm' })}><PencilLine size={14} aria-hidden />{t('去改')}</Link>}
          {!id && <Button size="sm" icon={PencilLine} onClick={() => edit({ source, name: result.facts.strategy?.name, run_id: result.run_id })}>{t('放进写策略里改')}</Button>}
        </div>
      )}
    >
      {source.kind === 'rule' && said.data?.sentence && <p className="max-w-prose text-body text-fg">{said.data.sentence}</p>}
      {text ? <Listing text={text} line={source.kind === 'code' ? line : null} /> : source.kind === 'rule' && said.isError ? <Missing>{t('读不到这条规则的说明。')}</Missing> : null}
    </Part>
  )
}

function CopyButton({ text }: { text: string }) {
  const [done, setDone] = useState(false)
  useEffect(() => {
    if (!done) return
    const timer = window.setTimeout(() => setDone(false), 1500)
    return () => window.clearTimeout(timer)
  }, [done])
  return <Button size="sm" variant="ghost" icon={done ? Check : Copy} onClick={() => void navigator.clipboard?.writeText(text).then(() => setDone(true), () => {})}>{done ? t('已复制') : t('复制')}</Button>
}

function Listing({ text, line }: { text: string; line: number | null }) {
  const lines = useMemo(() => codeLines(text.replace(/\n+$/, '')), [text])
  const marked = useRef<HTMLSpanElement>(null)
  useEffect(() => { marked.current?.scrollIntoView({ block: 'nearest' }) }, [line])
  return (
    <ScrollBox label={t('代码')} className="max-h-[560px] rounded-lg border border-line bg-surface">
      <pre className="w-max min-w-full py-2 text-table text-fg" style={{ fontFamily: CODE_FONT }}>
        {lines.map((parts, index) => {
          const here = index + 1 === line
          return (
            <span key={index} ref={here ? marked : undefined} className={cx('flex pr-4', here && 'bg-accent/10')}>
              <span aria-hidden className="sticky left-0 w-12 shrink-0 select-none bg-surface pr-3 text-right text-fg-3">{index + 1}</span>
              <code className="whitespace-pre" style={{ fontFamily: CODE_FONT }}>{parts.length ? parts.map((part, at) => <span key={at} className={LOOK[part.kind]}>{part.text}</span>) : ' '}</code>
            </span>
          )
        })}
      </pre>
    </ScrollBox>
  )
}
