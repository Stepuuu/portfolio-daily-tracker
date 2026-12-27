// The list of records as the page scrolls through it: only the pages of the rows in view are asked for, and a change of one record
// (a star, a note) is shown at once in every list that holds it.
import { useCallback, useLayoutEffect, useMemo, useState, type RefObject } from 'react'
import { keepPreviousData, useQueries, useQuery, useQueryClient, type QueryClient } from '@tanstack/react-query'
import type { HistoryList3, HistoryRow3 } from '@/features/backtest/contract'
import { PAGE, canRerun, pagesOf, queryOf, windowOf, type Extra, type RecordFilter, type RowWindow } from '@/features/backtest/records'
import { CATALOG_KEY, HISTORY_KEY, LIBRARY_KEY, fetchCatalog, fetchLibrary, fetchRecords, recordsKey, refusal, saveNote, toggleStar, type ApiRefusal } from '@/services/backtest'
import type { Facets } from './RecordsBar'

const RECORDS = [...HISTORY_KEY, 'records'] as const
const FRESH = 15_000

export interface RecordsHead {
  /** The first page, with the counts; that of the filter before until the new one is there. */
  data: HistoryList3 | null
  older: boolean
  pending: boolean
  error: ApiRefusal | null
  retry: () => void
}

export function useRecordsHead(filter: RecordFilter): RecordsHead {
  const query = queryOf(filter, 0)
  // Read again whenever the page is opened: a run that was left while it was made may have come to its end meanwhile.
  const head = useQuery({ queryKey: recordsKey(query), queryFn: ({ signal }) => fetchRecords(query, signal), staleTime: FRESH, refetchOnMount: 'always', placeholderData: keepPreviousData })
  return { data: head.data ?? null, older: head.isPlaceholderData, pending: head.isPending, error: head.isError ? refusal(head.error) : null, retry: () => void head.refetch() }
}

export interface RecordsPages {
  row: (index: number) => HistoryRow3 | null
  error: ApiRefusal | null
  retry: () => void
}

/** The rows of the pages in view, beyond the first. */
export function useRecordsPages(filter: RecordFilter, head: RecordsHead, view: Pick<RowWindow, 'first' | 'last'>): RecordsPages {
  const pages = head.older ? [] : pagesOf(view).filter((page) => page > 0)
  const answers = useQueries({
    queries: pages.map((page) => {
      const wanted = queryOf(filter, page)
      return { queryKey: recordsKey(wanted), queryFn: ({ signal }: { signal: AbortSignal }) => fetchRecords(wanted, signal), staleTime: FRESH }
    }),
  })
  const found = new Map(pages.map((page, index) => [page, answers[index]?.data]))
  const failed = answers.filter(({ isError }) => isError)
  return {
    row: (index) => {
      const page = (index - (index % PAGE)) / PAGE
      return (page === 0 ? head.data : found.get(page))?.runs[index % PAGE] ?? null
    },
    error: failed.length ? refusal(failed[0].error) : null,
    retry: () => { for (const one of failed) void one.refetch() },
  }
}

/** Where records stand in the list, as far as it has been read: also on pages that are not in view. */
export function usePlaces(filter: RecordFilter, total: number, ids: ReadonlySet<string>): Map<string, number> {
  const client = useQueryClient()
  const places = new Map<string, number>()
  if (!ids.size) return places
  for (let page = 0; page * PAGE < total; page += 1) {
    client.getQueryData<HistoryList3>(recordsKey(queryOf(filter, page)))?.runs.forEach(({ run_id }, index) => { if (ids.has(run_id)) places.set(run_id, page * PAGE + index) })
  }
  return places
}

/**
 * What the lists of the bar offer. The service counts it over all records; an older one does not, and then every stock with a run and
 * every method there is stand in the lists.
 */
export function useFacets(head: HistoryList3 | null): Pick<Facets, 'tickers' | 'strategies'> | null {
  const without = head !== null && !head.facets
  const catalog = useQuery({ queryKey: CATALOG_KEY, queryFn: ({ signal }) => fetchCatalog(signal), staleTime: 60_000, enabled: without })
  const library = useQuery({ queryKey: LIBRARY_KEY, queryFn: ({ signal }) => fetchLibrary(signal), staleTime: 60_000, enabled: without })
  return useMemo(() => head?.facets ?? (without ? {
    tickers: (catalog.data?.items ?? []).filter(({ runs }) => runs > 0).map(({ ticker, name, runs }) => ({ ticker, name, runs })),
    strategies: (library.data?.items ?? []).map(({ id, name }) => ({ id, name, runs: 0 })),
  } : null), [head?.facets, without, catalog.data, library.data])
}

/** Every record of the old method that can be run again, page after page. */
export async function legacyRecords(client: QueryClient, hidden: ReadonlySet<string>): Promise<HistoryRow3[]> {
  const rows: HistoryRow3[] = []
  for (let page = 0; ; page += 1) {
    const query = { era: 'legacy' as const, sort: '-created' as const, limit: PAGE, offset: page * PAGE }
    const answer = await client.fetchQuery({ queryKey: recordsKey(query), queryFn: ({ signal }) => fetchRecords(query, signal), staleTime: 0 })
    rows.push(...answer.runs.filter((row) => row.era === 'legacy' && canRerun(row) && !hidden.has(row.run_id)))
    if (!answer.runs.length || (page + 1) * PAGE >= answer.total) return rows
  }
}

/** Changes one record in every list that has it; returns how to change it back. */
function patchRow(client: QueryClient, id: string, change: (row: HistoryRow3) => Partial<HistoryRow3>): () => void {
  const before = client.getQueriesData<HistoryList3>({ queryKey: RECORDS })
  client.setQueriesData<HistoryList3>({ queryKey: RECORDS }, (list) =>
    (list?.runs.some(({ run_id }) => run_id === id) ? { ...list, runs: list.runs.map((row) => (row.run_id === id ? { ...row, ...change(row) } : row)) } : list))
  return () => { for (const [key, data] of before) client.setQueryData(key, data) }
}

export function useRecordActions() {
  const client = useQueryClient()
  return useMemo(() => ({
    /** Shown at once; the service has the last word. */
    star: async (id: string) => {
      const back = patchRow(client, id, ({ starred }) => ({ starred: !starred }))
      try {
        const answer = await toggleStar(id)
        patchRow(client, id, () => ({ starred: answer.starred }))
      } catch (exc) {
        back()
        throw new Error(refusal(exc).message)
      }
    },
    note: async (id: string, notes: string) => {
      try {
        await saveNote(id, notes)
        patchRow(client, id, () => ({ notes }))
      } catch (exc) {
        throw new Error(refusal(exc).message)
      }
    },
  }), [client])
}

/** The rows of `box` that are in view while `main` scrolls. Before it is measured: the first screen. */
export function useWindow(box: RefObject<HTMLElement>, count: number, height: number, extras: Extra[]): RowWindow {
  const [view, setView] = useState({ top: 0, room: 900 })
  const read = useCallback(() => {
    const list = box.current
    const main = list?.closest('main')
    if (!list || !main) return
    const top = main.getBoundingClientRect().top - list.getBoundingClientRect().top
    // By whole rows: a scroll within one draws nothing new.
    const step = Math.floor(top / height) * height // exact-ok: pixels
    setView((old) => (old.top === step && old.room === main.clientHeight ? old : { top: step, room: main.clientHeight }))
  }, [box, height])
  const some = count > 0
  useLayoutEffect(() => {
    const main = box.current?.closest('main')
    if (!main) return
    read()
    main.addEventListener('scroll', read, { passive: true })
    const observer = new ResizeObserver(read)
    observer.observe(main)
    return () => {
      main.removeEventListener('scroll', read)
      observer.disconnect()
    }
  }, [box, read, some])
  return windowOf(view.top, view.room + height, count, height, extras)
}
