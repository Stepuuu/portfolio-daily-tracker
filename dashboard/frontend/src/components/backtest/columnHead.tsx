// The head of a table column. English names are longer than the figures under them, so they may take two lines.
import { language } from '@/lib/i18n'

export const columnHead = (text: string) => (language() === 'en'
  ? { header: <span className={`inline-block max-w-[8.5rem] whitespace-normal align-middle leading-4 ${text.length > 14 ? 'min-w-[5rem]' : ''}`}>{text}</span>, label: text }
  : { header: text })
