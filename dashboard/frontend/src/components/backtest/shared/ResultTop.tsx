// The first screen of a result: figures and checks on one sheet, side by side where there is room, under each other where there is not, and the
// chart with every pane below them. The pages that show a finished run use it as it is.
import { useMemo, type ReactNode } from 'react'
import type { RunResult3 } from '@/features/backtest/contract'
import { comparedLabels, comparedSeries, levelsOf, notesOf } from '@/features/backtest/result3'
import { stockTitle } from '@/features/backtest/run3'

import { CoreTable } from './CoreTable'
import { LinkedChart, type LinkedChartProps } from './LinkedChart'
import { useSpace } from './space'
import { TrustPanel, type TrustPanelProps } from './TrustPanel'

export interface ResultTopProps extends Pick<LinkedChartProps, 'previous' | 'selected' | 'onSelect' | 'stretch' | 'onStretchEnd' | 'tools'> {
  result: RunResult3
  /** Where an open check is answered (TrustPanel). */
  next?: TrustPanelProps['next']
  /** The checks that were cut short can be made up (TrustPanel). */
  onChecks?: TrustPanelProps['onChecks']
  /** The change a check offers is run (TrustPanel). */
  onFix?: TrustPanelProps['onFix']
  /** Between the figures and the chart. */
  children?: ReactNode
}

export function ResultTop({ result, next, onChecks, onFix, children, ...chart }: ResultTopProps) {
  const wide = useSpace() === 'wide'
  const { core, facts, currency, trades, events, unfilled, trust, costs } = result
  const series = useMemo(() => comparedSeries(result), [result])
  const levels = useMemo(() => levelsOf(result), [result])
  return (
    <>
      <div className={wide ? 'grid min-w-0 grid-cols-[minmax(0,1fr)_336px] rounded-lg border border-line bg-surface' : 'flex min-w-0 flex-col-reverse rounded-lg border border-line bg-surface'}>
        <div className="min-w-0 px-4 pb-2 pt-1"><CoreTable core={core} currency={currency} spent={costs.text ?? undefined} notes={notesOf(result)} /></div>
        <TrustPanel trust={trust} next={next} onChecks={onChecks} onFix={onFix} className={wide ? 'border-l border-line px-4 py-3' : 'border-b border-line px-4 py-3'} />
      </div>
      {children}
      <LinkedChart
        input={series} name={stockTitle(facts)} currency={currency} kind={facts.kind} trades={trades} events={events} unfilled={unfilled} levels={levels}
        labels={comparedLabels(core)} note={series.end_note} {...chart}
      />
    </>
  )
}
