// 指标: the lines that can be drawn over or under the bars, each with its numbers. A change is drawn at once and remembered.
import { useEffect, useState } from 'react'
import { LineChart } from 'lucide-react'
import { Button, Checkbox, Input, Popover, cx, numeric } from '@/components/ui'
import { LINE_KINDS, lineProblem, linesOn, type LineKind } from '@/features/backtest/bars3'
import { t } from '@/lib/i18n'
import { useChartSettings } from './chartSettings'

const FIELD = cx('h-7 px-2 text-table coarse:h-9', numeric)
const numbersOf = (texts: string[]) => texts.map((text) => (text.trim() === '' ? NaN : +text))

/** The numbers of one kind of line: they count as soon as they make sense; what does not is said and changes nothing. */
function Numbers({ kind }: { kind: LineKind }) {
  const { lines, setLine } = useChartSettings()
  const { on, numbers } = lines[kind.id]
  const [texts, setTexts] = useState<string[]>(() => (kind.many ? [numbers.join(' ')] : numbers.map(String)))
  // Put back from elsewhere (用平常的).
  useEffect(() => {
    const now = kind.many ? numbersOf(texts[0].split(/[\s,，、/]+/).filter(Boolean)) : numbersOf(texts)
    if (now.join() !== numbers.join() && lineProblem(kind.id, now) === null) setTexts(kind.many ? [numbers.join(' ')] : numbers.map(String))
  }, [numbers])
  const type = (next: string[]) => {
    setTexts(next)
    const values = kind.many ? numbersOf(next[0].split(/[\s,，、/]+/).filter(Boolean)) : numbersOf(next)
    if (lineProblem(kind.id, values) === null) setLine(kind.id, { numbers: values, on: true })
  }
  const typed = kind.many ? numbersOf(texts[0].split(/[\s,，、/]+/).filter(Boolean)) : numbersOf(texts)
  const problem = lineProblem(kind.id, typed)
  return (
    <div className="flex min-w-0 flex-col items-end gap-1">
      <div className="flex gap-1">
        {kind.many ? (
          <Input value={texts[0]} aria-label={t('{name}：天数，用空格隔开', { name: kind.name })} aria-invalid={problem !== null || undefined} onChange={(event) => type([event.target.value])} className={cx(FIELD, 'w-[7.75rem] text-right', !on && 'text-fg-3')} />
        ) : kind.numbers.map((number, at) => (
          <Input
            key={number.label} value={texts[at]} inputMode="decimal" title={number.label} aria-label={`${kind.name} ${number.label}`} aria-invalid={problem !== null || undefined}
            onChange={(event) => type(texts.map((text, place) => (place === at ? event.target.value : text)))} className={cx(FIELD, 'w-[2.75rem] text-right', !on && 'text-fg-3')}
          />
        ))}
      </div>
      {problem && <p role="alert" className="text-caption text-warn">{problem}</p>}
    </div>
  )
}

export function IndicatorMenu({ compact = false }: { compact?: boolean }) {
  const { lines, setLine } = useChartSettings()
  const count = linesOn(lines)
  return (
    <Popover
      align="end" label={t('图上的指标')} className="max-h-[min(560px,calc(100dvh-120px))] w-[min(22rem,calc(100vw-16px))] overflow-y-auto p-2"
      trigger={(
        <Button size="sm" icon={compact ? undefined : LineChart} title={t('在图上加均线、布林带、MACD 这些线')}>
          {t('指标')}{count > 0 && <span className={cx('rounded-full bg-fg/[.08] px-1.5 text-caption text-fg-2', numeric)}>{count}</span>}
        </Button>
      )}
    >
      <ul className="flex flex-col">
        {LINE_KINDS.map((kind) => (
          <li key={kind.id} data-line={kind.id} className="flex min-w-0 items-start justify-between gap-3 rounded-md px-2 py-0.5 hover:bg-surface-2">
            <Checkbox
              className="min-w-0 pt-1" checked={lines[kind.id].on} onChange={(event) => setLine(kind.id, { on: event.target.checked })}
              label={<span className="text-table font-medium" title={kind.says}>{kind.name}</span>}
            />
            <Numbers kind={kind} />
          </li>
        ))}
      </ul>
      <p className="px-2 pb-1 pt-2 text-caption text-fg-3">{t('都按日线算，和策略在那一天看到的一样。')}</p>
    </Popover>
  )
}
