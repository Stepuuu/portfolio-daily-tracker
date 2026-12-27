// 研究 › 回测 › 找参数: which numbers for one method (/backtest/search), or which of several methods (?mode=methods). The first picks on a part of
// the history and checks on the rest, so that a lucky setting is not taken for a good one.
import { useSearchParams } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { useAppMode } from '@/components/shell/useAppMode'
import { MethodsTab } from '@/components/backtest/search/MethodsTab'
import { SearchTab } from '@/components/backtest/search/SearchTab'
import { useStocks } from '@/components/backtest/search/StockSet'
import { LIBRARY_KEY, fetchLibrary, refusal } from '@/services/backtest'

export default function BacktestSearch() {
  const [params] = useSearchParams()
  const { mode } = useAppMode()
  const desk = mode === 'full' || mode === 'demo'
  const stocks = useStocks(desk)
  const library = useQuery({ queryKey: LIBRARY_KEY, queryFn: ({ signal }) => fetchLibrary(signal), staleTime: 60_000 })
  const Tab = params.get('mode') === 'methods' ? MethodsTab : SearchTab
  return (
    <Tab
      library={library.data?.items ?? []} libraryProblem={library.isError && !library.data ? refusal(library.error).message : null} retryLibrary={() => void library.refetch()}
      stocks={stocks} desk={desk}
    />
  )
}
