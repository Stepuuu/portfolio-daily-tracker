// 研究 › 回测 › 测策略 (/backtest): "would this method have worked on this stock, and how sure can I be?" The bar holds what a run is made
// with, the page the stock, the methods and the last runs; 运行 opens the result at its own address (BacktestResult.tsx).
// Addresses of the older page (?tab=, ?run=, ?sweep=, ?methods=1) lead to the places they became (features/backtest/model.ts). A link from
// a holding, a plan or a stock fills the bar, says where it came from, and never runs by itself; it is then taken out of the address, so
// that coming back finds the bar as it was left and not as the link had it.
import { useEffect, useState } from 'react'
import { Navigate, useNavigate, useSearchParams } from 'react-router-dom'
import { InlineAlert } from '@/components/ui'
import { useDraft } from '@/features/backtest/draft'
import type { Prefill3 } from '@/features/backtest/form3'
import { hasPrefill, newAddress, parseLink } from '@/features/backtest/model'
import { formFromLink } from '@/features/backtest/result3'
import { BacktestFrame } from '@/components/backtest/shared/BacktestFrame'
import { RunBar } from '@/components/backtest/shared/RunBar'
import { useRunControl } from '@/components/backtest/shared/useRunControl'
import { Start } from '@/components/backtest/result/Start'
import { t } from '@/lib/i18n'

export default function Backtest() {
  const [params] = useSearchParams()
  const moved = newAddress(params)
  return moved !== null ? <Navigate to={moved} replace /> : <TryOut />
}

function TryOut() {
  const [params] = useSearchParams()
  const navigate = useNavigate()
  const [from, setFrom] = useState<Omit<Prefill3, 'form'> | null>(null)
  const control = useRunControl({ linkProblem: from?.blocked })
  const { library, form } = control
  const link = parseLink(params)
  const waiting = hasPrefill(link)
  useEffect(() => {
    if (!waiting || !library.length) return
    const { form: filled, ...rest } = formFromLink(link, library, useDraft.getState().form)
    useDraft.getState().replace(filled)
    setFrom(rest)
    navigate('/backtest', { replace: true })
  }, [params, library])
  // Another method was chosen: what was wrong with the link's is settled.
  const blocked = from?.blocked && !form.method ? from.blocked : null
  const said = from ? [...from.notes, ...Object.values(from.conversions)] : []
  return (
    <BacktestFrame place="run" bar={<RunBar control={control} />}>
      <h1 className="sr-only">{t('回测')}</h1>
      {blocked && <InlineAlert tone="warn">{blocked}</InlineAlert>}
      {said.length > 0 && <p className="text-table text-fg-3">{said.join(' · ')}</p>}
      <Start control={control} waiting={waiting} />
    </BacktestFrame>
  )
}
