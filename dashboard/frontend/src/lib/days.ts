// A day in a sentence: "3 月 6 日", in English "Mar 6". Tables and figures keep 2026-03-06. Pure TypeScript.
import { fmtDate, fmtTime } from './format.ts'
import { monthWord, t } from './i18n.ts'

/** "3 月 6 日"; of another year than that of `today` "2025 年 12 月 30 日". */
export function dayWords(day: string, today: string): string {
  const [year, month, date] = day.split('-')
  const values = { month: monthWord(month), day: date.replace(/^0/, '') }
  return year === today.slice(0, 4) ? t('{month} 月 {day} 日', values) : t('{year} 年 {month} 月 {day} 日', { year, ...values })
}

const BEIJING = { timeZone: 'Asia/Shanghai' }
/** Today in Beijing. */
export const beijingToday = () => fmtDate(new Date(), BEIJING)
/** "3 月 13 日 17:30", in Beijing. */
export const momentWords = (moment: string, today: string) => `${dayWords(fmtDate(moment, BEIJING), today)} ${fmtTime(moment, { ...BEIJING, seconds: false })}`
