// 研究 › 回测 › 看数据: the stored stocks (/backtest/data), one of them (?ticker=) or two to six beside each other (?tickers=a,b). Reading never
// downloads: a code that is typed here and not stored is, because the person asked for it.
import { useEffect, useMemo, useState } from 'react'
import { useNavigate, useSearchParams } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { Skeleton } from '@/components/ui'
import { useAppMode } from '@/components/shell/useAppMode'
import { Catalog } from '@/components/backtest/data/Catalog'
import { ImportDialog } from '@/components/backtest/data/ImportDialog'
import { StockPage } from '@/components/backtest/data/StockPage'
import { StocksBeside } from '@/components/backtest/data/StocksBeside'
import { UpdateStrip } from '@/components/backtest/data/UpdateStrip'
import { MOST_BESIDE, stockPath } from '@/components/backtest/data/paths'
import { useUpdateJob, useUpdates } from '@/components/backtest/data/updates'
import { BacktestFrame } from '@/components/backtest/shared/BacktestFrame'
import { ResultNotice, Unreachable } from '@/components/backtest/shared/PageStates'
import { useDraft } from '@/features/backtest/draft'
import { allHeardHere, listOrder, nameOf, sameStock } from '@/features/backtest/bars3'
import { linkTickers } from '@/features/backtest/search3'
import { CATALOG_KEY, fetchCatalog, refusal } from '@/services/backtest'
import { t } from '@/lib/i18n'

/** Outside the page: coming back from a stock, the list opens on it. */
let opened: string | null = null

export default function BacktestData() {
  const [params] = useSearchParams()
  const navigate = useNavigate()
  const { mode, readOnlyReason } = useAppMode()
  const catalog = useQuery({ queryKey: CATALOG_KEY, queryFn: ({ signal }) => fetchCatalog(signal), staleTime: 30_000 })
  const running = useUpdateJob()
  const { start } = useUpdates()
  const [importing, setImporting] = useState(false)
  const tickers = linkTickers(params).slice(0, MOST_BESIDE)
  // The service sends a reader here for what can be done here: on this page its sentences do not name the page.
  const alone = tickers.length === 1
  const job = useMemo(() => running && allHeardHere(running, alone), [running, alone])
  const items = listOrder(catalog.data?.items ?? [])
  const names = new Map(items.map((item) => [item.ticker, nameOf(item)]))
  const desk = mode === 'full' || mode === 'demo'
  useEffect(() => { if (tickers.length === 1) opened = tickers[0] }, [tickers[0]])

  // What was refused may run once something is changed here: every remedy is offered again.
  useEffect(() => useDraft.getState().refuse(null), [])

  /** A stock to look at: one that is not stored is downloaded at once, unless nothing may be written here. */
  const open = (ticker: string) => {
    navigate(stockPath(ticker))
    if (!readOnlyReason && catalog.data && !items.some((item) => sameStock(item.ticker, ticker))) void start([ticker])
  }
  const notes = (
    <>
      {catalog.data?.kept === false && <ResultNotice title={t('演示用的行情，是编出来的')}>{t('不下载，也不保存。自己安装后，这里是真实的行情。')}</ResultNotice>}
      {/* A stock without bars says itself what its download is doing. */}
      {(tickers.length !== 1 || items.some((item) => sameStock(item.ticker, tickers[0]))) && <UpdateStrip job={job} names={names} readOnlyReason={readOnlyReason} />}
    </>
  )
  const shared = { items, desk, job, readOnlyReason, notes }
  if (tickers.length > 1) return <StocksBeside tickers={tickers} {...shared} />
  if (tickers.length === 1) return <StockPage ticker={tickers[0]} onOpen={open} {...shared} />
  if (!catalog.data) {
    return (
      <BacktestFrame place="data">
        <h1 className="sr-only">{t('看数据')}</h1>
        {catalog.isError ? <Unreachable what={t('读不到存过的行情')} error={refusal(catalog.error)} onRetry={() => void catalog.refetch()} />
          : <div role="status" aria-label={t('正在读取行情')} className="pt-11"><Skeleton lines={8} h={20} /></div>}
      </BacktestFrame>
    )
  }
  return (
    <>
      <Catalog answer={catalog.data} desk={desk} job={job} readOnlyReason={readOnlyReason} opened={opened} onAdd={open} onImport={() => setImporting(true)} notes={notes} />
      <ImportDialog open={importing} onClose={() => setImporting(false)} onDone={(ticker) => { setImporting(false); navigate(stockPath(ticker)) }} />
    </>
  )
}
