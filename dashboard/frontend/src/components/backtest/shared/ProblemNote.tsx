// Where a strategy went wrong, so that the place can be found without a search: the sentence with line and day, the lines around it with
// the wrong part marked, the calls that led there, and what the strategy had logged until then.
import { useState } from 'react'
import { AlertTriangle, ChevronRight } from 'lucide-react'
import { Button, cx, focusRing, numeric } from '@/components/ui'
import type { LogLine, Problem } from '@/features/backtest/contract'
import { t } from '@/lib/i18n'

const AROUND = 2
/** Log lines shown first: the last ones before the failure. */
const LAST_LINES = 5
export const CODE_FONT = 'ui-monospace, "SF Mono", Menlo, Consolas, monospace'

/** The lines around the wrong one, numbered as in the file. */
export function codeAround(code: string, line: number, around = AROUND): { line: number; text: string }[] {
  const lines = code.split('\n')
  const from = Math.max(1, line - around)
  return lines.slice(from - 1, line + around).map((text, index) => ({ line: from + index, text }))
}

/** "第 12 行", "第 12 行，2026-03-02 那天" or nothing: the place in words. */
export function placeText({ line, bar_date }: Pick<Problem, 'line' | 'bar_date'>): string {
  if (line !== null && bar_date) return t('第 {line} 行，算到 {day} 时', { line, day: bar_date })
  if (line !== null) return t('第 {line} 行', { line })
  return bar_date ? t('算到 {day} 时', { day: bar_date }) : ''
}

function CodeLines({ code, problem }: { code: string; problem: Problem }) {
  const { line, column, end_column } = problem
  if (line === null) return null
  return (
    <pre tabIndex={0} aria-label={t('出错的地方附近的代码')} style={{ fontFamily: CODE_FONT }} className={cx('overflow-x-auto rounded-md border border-line bg-surface py-1.5 text-table text-fg', focusRing)}>
      {codeAround(code, line).map((item) => {
        const here = item.line === line
        const from = here && column ? Math.min(column - 1, item.text.length) : 0
        const to = here && column ? Math.max(from + 1, Math.min((end_column ?? column + 1) - 1, Math.max(item.text.length, from + 1))) : 0
        return (
          <span key={item.line} className={cx('flex w-max min-w-full pr-3', here && 'bg-warn/10')}>
            <span aria-hidden className={cx('w-10 shrink-0 select-none pr-3 text-right text-fg-3', here && 'text-warn')}>{item.line}</span>
            <code className="whitespace-pre" style={{ fontFamily: CODE_FONT }}>
              {to > 0 ? <>{item.text.slice(0, from)}<mark className="bg-transparent text-fg underline decoration-warn decoration-wavy underline-offset-4">{item.text.slice(from, to) || ' '}</mark>{item.text.slice(to)}</> : item.text || ' '}
            </code>
          </span>
        )
      })}
    </pre>
  )
}

export interface ProblemNoteProps {
  problem: Problem
  /** The text of the strategy that ran; without it the frames still name their lines. */
  code?: string | null
  logs?: LogLine[]
  /** Opens the line in the editor. */
  onLine?: (line: number) => void
  className?: string
}

export function ProblemNote({ problem, code, logs = [], onLine, className }: ProblemNoteProps) {
  const [allLogs, setAllLogs] = useState(false)
  const { message, hint, line, frames, level } = problem
  const place = placeText(problem)
  const shown = allLogs ? logs : logs.slice(-LAST_LINES)
  return (
    <section aria-label={level === 'error' ? t('策略出错') : t('策略可能有问题')} className={cx('flex min-w-0 flex-col gap-3', className)}>
      <div className="flex items-start gap-2">
        <AlertTriangle size={16} aria-hidden className="mt-[3px] shrink-0 text-warn" />
        <div className="min-w-0 flex-1 text-body">
          <p className="text-fg">{place && <span className={cx('font-medium', numeric)}>{t('{title}：', { title: place })}</span>}{message}</p>
          {hint && <p className="text-fg-2">{hint}</p>}
        </div>
        {line !== null && onLine && <Button size="sm" onClick={() => onLine(line)} className="shrink-0">{t('去第 {line} 行', { line })}</Button>}
      </div>
      {code && <CodeLines code={code} problem={problem} />}
      {frames.length > 1 && (
        <ol aria-label={t('经过的地方')} className="flex flex-col gap-1 text-table">
          {frames.map((frame, index) => (
            <li key={index} className="flex min-w-0 items-baseline gap-2">
              <button type="button" disabled={!onLine} onClick={() => onLine?.(frame.line)} className={cx('shrink-0 rounded-sm text-fg-3 enabled:hover:text-fg enabled:hover:underline', numeric, focusRing)}>{t('第 {line} 行', { line: frame.line })}</button>
              <span className="shrink-0 text-fg-2">{frame.name}</span>
              <code style={{ fontFamily: CODE_FONT }} className="truncate text-fg-3">{frame.text}</code>
            </li>
          ))}
        </ol>
      )}
      {logs.length > 0 && (
        <div className="flex flex-col gap-1 border-t border-line pt-3">
          <p className="text-table text-fg-2">{t('出错前策略写的日志')}</p>
          <LogLines lines={shown} onLine={onLine} />
          {logs.length > LAST_LINES && !allLogs && (
            <button type="button" onClick={() => setAllLogs(true)} className={cx('inline-flex items-center gap-1 self-start rounded-sm text-table text-accent hover:underline', focusRing)}>
              <ChevronRight size={14} aria-hidden />{t('全部 {count} 行', { count: logs.length })}
            </button>
          )}
        </div>
      )}
    </section>
  )
}

/** What a strategy wrote, one line each: day, text, and the line of code that wrote it. */
export function LogLines({ lines, onLine }: { lines: LogLine[]; onLine?: (line: number) => void }) {
  return (
    <ul className={cx('flex flex-col text-table', numeric)}>
      {lines.map((item, index) => (
        <li key={index} className="flex min-w-0 items-baseline gap-3 py-0.5">
          <span className="w-20 shrink-0 text-fg-3">{item.date ?? '—'}</span>
          <span className={cx('min-w-0 flex-1 [overflow-wrap:anywhere]', item.level === 'warn' ? 'text-warn' : 'text-fg-2')}>{item.text}</span>
          {item.line !== null && (onLine
            ? <button type="button" onClick={() => onLine(item.line!)} className={cx('shrink-0 rounded-sm text-caption text-fg-3 hover:text-fg hover:underline', focusRing)}>{t('第 {line} 行', { line: item.line })}</button>
            : <span className="shrink-0 text-caption text-fg-3">{t('第 {line} 行', { line: item.line })}</span>)}
        </li>
      ))}
    </ul>
  )
}
