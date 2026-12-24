// The defaults of every query (main.tsx). A request is repeated once when the network failed or the server had a
// problem of its own (5xx, a timeout); never when the server refused it (4xx): the answer would be the same, and
// the person would wait longer for the reason.
import type { DefaultOptions } from '@tanstack/react-query'
import { httpStatus } from '@/services/api'

export function retryOnce(failures: number, error: unknown): boolean {
  if (failures >= 1) return false
  const status = httpStatus(error)
  return status === undefined || status >= 500
}

export const queryDefaults: DefaultOptions = {
  queries: { staleTime: 30_000, refetchOnWindowFocus: false, retry: retryOnce },
}
