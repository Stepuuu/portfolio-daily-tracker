// The saved days behind 收益与回撤 (backend/api/portfolio_tracker.py): which days have a record, and one evening's
// snapshot. The figures of a period come from services/performance.ts.
import type { SnapshotDay } from '@/features/performance/holdings'
import api from './api'

export const trackerService = {
  /** Every day with a snapshot or a row in the daily records, newest first. */
  async getDates(): Promise<{ dates: string[]; count: number }> {
    return (await api.get('/tracker/dates')).data
  },

  /** `synthetic` when only the day's totals were saved. */
  async getSnapshot(date: string): Promise<SnapshotDay> {
    return (await api.get('/tracker/snapshot', { params: { date } })).data
  },
}
