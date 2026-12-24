import { useState } from 'react'
import { useLocation } from 'react-router-dom'
import { Button } from '@/components/ui'
import { FIRST_ROWS } from '@/features/reports/library'

/** How far each list was opened, by its address: the way back from a report leads to the same row. */
const opened = new Map<string, number>()

/** The first rows of a long list, and the button that shows more of it. */
export function useMore(total: number, unit: string): { limit: number; button: JSX.Element | undefined } {
  const { search } = useLocation()
  const [, redraw] = useState(0)
  const limit = opened.get(search) ?? FIRST_ROWS
  const left = total - limit
  const more = () => {
    opened.set(search, limit + FIRST_ROWS)
    redraw((count) => count + 1)
  }
  return {
    limit,
    button: left > 0 ? (
      <Button size="sm" variant="ghost" className="-ml-2" onClick={more}>
        再显示 {Math.min(FIRST_ROWS, left)} {unit}{left > FIRST_ROWS && `（还有 ${left} ${unit}）`}
      </Button>
    ) : undefined,
  }
}
