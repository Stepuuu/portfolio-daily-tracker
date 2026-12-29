// The small parts that the card, the lists and the lines under the picture of 买卖当时 share: a line with its links, and one announcement.
import { cx, focusRing, numeric, touchArea } from '@/components/ui'
import { sourceHref } from '@/features/briefs/link'
import type { FactEvent, Level, Timeline } from '@/features/facts/types'
import { nameOf, stampText, titleLang, type Line } from '@/features/facts/words'
import { t } from '@/lib/i18n'

const link = cx('rounded-sm text-accent underline-offset-4 hover:underline', focusRing, touchArea)

export function LineParts({ line, onTitles }: { line: Line; onTitles?: (level: Level) => void }) {
  return (
    <>
      {line.map((piece, at) => {
        if (piece.titles !== undefined) {
          return <button key={at} type="button" onClick={() => onTitles?.(piece.titles!)} className={cx('whitespace-nowrap', link)}>{piece.text}</button>
        }
        const lang = titleLang(piece.text)
        if (!piece.url) return <span key={at} lang={lang}>{piece.text}</span>
        return (
          <a key={at} href={piece.url} target="_blank" rel="noopener noreferrer" lang={lang} className={link}
             aria-label={piece.about && piece.about !== piece.text && piece.text === t('原文') ? t('原文：{title}', { title: piece.about }) : undefined}>
            {piece.text}
          </a>
        )
      })}
    </>
  )
}

/** An announcement in a list: when it was published, the program's word for its kind, its title as the source has it, and the source's page. */
export function NoticeRow({ item, market }: { item: FactEvent; market: Timeline['market'] }) {
  const href = sourceHref(item.url)
  return (
    <li className="py-1.5 text-table text-fg-2 [overflow-wrap:anywhere]">
      <span className={cx('mr-2 text-caption text-fg-3', numeric)}>{stampText(item.published, market)}</span>
      <span className="mr-2 inline-block text-caption">{item.form ? nameOf(item) : item.label}</span>
      <span lang={titleLang(item.title)} title={t('第三方网站的原文，仅供查阅')} className="mr-2 text-fg">{item.title}</span>
      {href && (
        <a href={href} target="_blank" rel="noopener noreferrer" aria-label={t('原文：{title}', { title: item.title })} className={cx('whitespace-nowrap text-caption', link)}>
          {t('原文')}
        </a>
      )}
    </li>
  )
}
