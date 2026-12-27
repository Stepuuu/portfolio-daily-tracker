// 日志: what the strategy wrote, found by a word or by its warnings. The day of a line leads to the chart, its line number to the code.
import { useState } from 'react'
import { Button, Checkbox, Input, cx, focusRing, numeric } from '@/components/ui'
import type { RunResult3 } from '@/features/backtest/contract'
import { logsWith } from '@/features/backtest/result3'
import { EMPTY_WORDS } from '@/features/backtest/words3'
import { t, tc } from '@/lib/i18n'
import type { Jump } from './jump'
import { Alone, Missing, Part } from './parts'

const FIRST_LINES = 200

export function Log({ result, jump, onLine }: { result: RunResult3; jump: Jump; onLine?: (line: number) => void }) {
  const { logs, logs_dropped, source } = result
  const [words, setWords] = useState('')
  const [warnings, setWarnings] = useState(false)
  const [count, setCount] = useState(FIRST_LINES)
  if (!logs.length) return <Alone>{source?.kind === 'code' ? EMPTY_WORDS.log : t('这个方法不写日志。')}</Alone>
  const found = logsWith(logs, words, warnings)
  const days = new Set(result.series.dates)
  return (
    <Part
      title={tc('view', '日志')} note={[t('{count} 行', { count: found.length }), ...(logs_dropped ? [t('还有 {count} 行太多，没有留下', { count: logs_dropped })] : [])].join(' · ')}
      actions={(
        <div className="flex items-center gap-4">
          {logs.some(({ level }) => level === 'warn') && <Checkbox label={t('只看提醒')} checked={warnings} onChange={(event) => setWarnings(event.target.checked)} />}
          <Input size="sm" type="search" className="w-48" aria-label={t('在日志里找')} placeholder={t('找字，或 2026-03')} value={words} onChange={(event) => { setWords(event.target.value); setCount(FIRST_LINES) }} />
        </div>
      )}
    >
      <ul className={cx('border-t border-line text-table', numeric)}>
        {found.slice(0, count).map((item, index) => (
          <li key={index} className="flex min-h-7 min-w-0 items-baseline gap-4 border-b border-line py-1">
            {item.date && days.has(item.date)
              ? <button type="button" onClick={() => jump.days({ from: item.date!, to: item.date!, label: `${item.date} · ${item.text}` })} className={cx('w-20 shrink-0 rounded-sm text-left text-fg-3 hover:text-fg hover:underline', focusRing)}>{item.date}</button>
              : <span className="w-20 shrink-0 text-fg-3">{item.date ?? '—'}</span>}
            <span className={cx('min-w-0 flex-1 [overflow-wrap:anywhere]', item.level === 'warn' ? 'text-warn' : 'text-fg-2')}>{item.text}</span>
            {item.line !== null && (source?.kind === 'code' && onLine
              ? <button type="button" onClick={() => onLine(item.line!)} className={cx('shrink-0 rounded-sm text-caption text-fg-3 hover:text-fg hover:underline', focusRing)}>{t('第 {line} 行', { line: item.line })}</button>
              : <span className="shrink-0 text-caption text-fg-3">{t('第 {line} 行', { line: item.line })}</span>)}
          </li>
        ))}
      </ul>
      {!found.length && <Missing>{t('没有这样的日志。')}</Missing>}
      {found.length > count && <Button size="sm" className="self-start" onClick={() => setCount(count + 5 * FIRST_LINES)}>{t('再看 {count} 行', { count: Math.min(5 * FIRST_LINES, found.length - count) })}</Button>}
    </Part>
  )
}
