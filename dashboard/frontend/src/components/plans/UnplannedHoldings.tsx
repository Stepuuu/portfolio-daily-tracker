// The holdings that no draft or active plan covers, the heaviest first, each with 写计划: the form opens with the
// ticker, the account and the quantity filled in, and nothing is saved until it is submitted.
import { PencilLine } from 'lucide-react'
import { Badge, Button, DataTable, LongValue, type Column } from '@/components/ui'
import { StockLink } from '@/components/stock'
import { useAppMode } from '@/components/shell/useAppMode'
import { fmtRatio, toneOf } from '@/lib/format'
import { pnlTextClass } from '@/lib/pnlColor'
import { decShift } from '@/features/ledger/decimal'
import { presetOf, type UnplannedHolding } from '@/features/plans/holdings'
import { usePlanUi } from '@/features/plans/store'
import { t } from '@/lib/i18n'

const percent = (value: string | null, signed = false) => fmtRatio(decShift(value, -2), { signed })

function Weight({ holding, marked }: { holding: UnplannedHolding; marked: boolean }) {
  if (holding.weight === null) return <span className="text-fg-3">{t('不可用')}</span>
  return (
    <span className="inline-flex items-center gap-1.5">
      {marked && holding.estimated && <Badge tone="warn" title={holding.estimated}>{t('估算')}</Badge>}
      <LongValue value={percent(holding.weight)} />
    </span>
  )
}

function Pnl({ holding }: { holding: UnplannedHolding }) {
  if (holding.pnlPct === null) return <span className="text-fg-3">{t('不可用')}</span>
  return <span className={pnlTextClass(toneOf(holding.pnlPct))}><LongValue value={percent(holding.pnlPct, true)} /></span>
}

export function UnplannedHoldings({ holdings, loading = false }: { holdings: UnplannedHolding[]; loading?: boolean }) {
  const { readOnlyReason } = useAppMode()
  const openForm = usePlanUi((state) => state.openForm)
  // Where every price is an estimate one line under the table says so instead of a badge on each row.
  const every = holdings.length > 1 && holdings.every((holding) => holding.estimated !== null)
  const name = (holding: UnplannedHolding) => (
    <StockLink ticker={holding.ticker} name={holding.name} sub={`${holding.ticker} · ${holding.account}`} />
  )
  const write = (holding: UnplannedHolding) => (
    <Button
      size="sm"
      icon={PencilLine}
      tipAlign="end"
      disabledReason={readOnlyReason}
      aria-label={t('为{name}（{account}）写计划', { name: holding.name ?? holding.ticker, account: holding.account })}
      onClick={() => openForm({ mode: 'new', preset: presetOf(holding) })}
    >
      {t('写计划')}
    </Button>
  )
  const columns: Column<UnplannedHolding>[] = [
    { key: 'name', header: t('标的'), render: name },
    { key: 'weight', header: t('占比'), numeric: true, width: 140, render: (holding) => <Weight holding={holding} marked={!every} /> },
    { key: 'pnl', header: t('收益率'), numeric: true, width: 140, render: (holding) => <Pnl holding={holding} /> },
    { key: 'write', header: <span className="sr-only">{t('写计划')}</span>, label: t('写计划'), align: 'right', width: 120, render: write },
  ]
  return (
    <DataTable
      caption={t('没有计划的持仓')}
      columns={columns}
      rows={holdings}
      rowKey={(holding) => `${holding.account}:${holding.ticker}`}
      loading={loading}
      footer={every ? t('价格或汇率都未经核实，占比都是估算。') : undefined}
      mobile="cards"
      card={(holding) => (
        <div className="flex items-center justify-between gap-3">
          <div className="min-w-0">
            <StockLink ticker={holding.ticker} name={holding.name} />
            <p className="flex flex-wrap items-center gap-x-2 text-caption tabular-nums text-fg-3">
              <span>{holding.account}</span>
              <span className="text-fg-2">{t('占比')}{' '}<Weight holding={holding} marked={!every} /></span>
              <span className="text-fg-2">{t('收益率')}{' '}<Pnl holding={holding} /></span>
            </p>
          </div>
          {write(holding)}
        </div>
      )}
    />
  )
}
