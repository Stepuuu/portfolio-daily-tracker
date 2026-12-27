// 概览: when it was good and when it was not. Years and months, the deepest falls, the year before each week, and a model's reading.
import type { RunResult3, RunSnapshot3 } from '@/features/backtest/contract'
import { Drawdowns } from './Drawdowns'
import type { Jump } from './jump'
import { Pair } from './parts'
import { Reading } from './Reading'
import { Rolling } from './Rolling'
import { YearTable } from './YearTable'

export function Overview({ result, jump, snapshot }: { result: RunResult3; jump: Jump; snapshot?: RunSnapshot3 | null }) {
  return (
    <div className="flex min-w-0 flex-col gap-4">
      <YearTable result={result} jump={jump} />
      <Pair>
        <Drawdowns result={result} jump={jump} />
        <Rolling result={result} jump={jump} />
      </Pair>
      {snapshot?.result && result.trades.length > 0 && <Reading key={snapshot.run_id} snapshot={snapshot} />}
    </div>
  )
}
