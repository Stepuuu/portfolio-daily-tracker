// Small words of the workspace: times as one says them, and what happened between two results.
import { fmtDate, fmtTime } from '@/lib/format'
import { tc } from '@/lib/i18n'

const DAY = 86_400_000
/** As everywhere in the app: Beijing time, wherever the browser is. */
const ZONE = { timeZone: 'Asia/Shanghai' }

/** "14:02" today, "昨天 14:02", else the day: "12-24 14:02", and the year when it is another one. */
export function savedTime(at: string, now = new Date()): string {
  const time = fmtTime(at, { ...ZONE, seconds: false })
  const [day, today] = [fmtDate(at, ZONE), fmtDate(now, ZONE)]
  if (day === today) return time
  if (day === fmtDate(new Date(now.getTime() - DAY), ZONE)) return tc('saved', '昨天 {time}', { time })
  return day.slice(0, 4) === today.slice(0, 4) ? `${day.slice(5)} ${time}` : `${day} ${time}`
}
