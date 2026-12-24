import { useState } from 'react'
import { List } from 'lucide-react'
import { Button, Drawer, cx, focusRing } from '@/components/ui'
import { listedHeadings, type ReaderSection, type SubHeading } from '@/features/reports/reader'
import { t } from '@/lib/i18n'

export interface ReportContentsProps {
  sections: ReaderSection[]
  /** Index of the section being read. */
  current: number
  /** The sub-headings of that section; no other section shows any. */
  headings: SubHeading[]
  onGo: (id: string) => void
}

const ITEM = cx('block w-full rounded-sm py-1 pr-2 text-left text-table transition-colors duration-[120ms] hover:text-fg coarse:py-2.5', focusRing)

/** 目录: the report's sections, and the sub-headings of the one being read. */
export function ReportContents({ sections, current, headings, onGo }: ReportContentsProps) {
  const link = (id: string, text: string, className: string, here = false) => (
    <a
      href={`#${id}`}
      aria-current={here ? 'location' : undefined}
      onClick={(event) => {
        // A click with a modifier opens a tab, as on any link.
        if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return
        event.preventDefault()
        onGo(id)
      }}
      className={cx(ITEM, className)}
    >
      {text}
    </a>
  )
  return (
    <nav aria-label={t('目录')}>
      <ol className="border-l border-line">
        {sections.map((section, index) => {
          const here = index === current
          const subs = here ? listedHeadings(headings) : []
          return (
            <li key={section.id}>
              {link(section.id, section.title, cx('-ml-px border-l-2 pl-3', here ? 'border-accent font-medium text-fg' : 'border-transparent text-fg-2'), here)}
              {subs.length > 0 && (
                <ol>
                  {subs.map((heading) => (
                    <li key={heading.id}>{link(heading.id, heading.text, cx('truncate text-fg-3', heading.level > 3 ? 'pl-9' : 'pl-6'))}</li>
                  ))}
                </ol>
              )}
            </li>
          )
        })}
      </ol>
    </nav>
  )
}

/** Below 1024 px: a bar that stays at the top with the section being read, and the contents in a drawer. */
export function ContentsBar(props: ReportContentsProps) {
  const [open, setOpen] = useState(false)
  const section = props.sections[props.current]
  if (!section) return null
  return (
    <div className="sticky top-0 z-10 -mx-4 flex items-center gap-3 border-b border-line bg-bg px-4 py-1.5 md:-mx-6 md:px-6 lg:hidden">
      <Button size="sm" icon={List} aria-haspopup="dialog" onClick={() => setOpen(true)}>{t('目录')}</Button>
      <span className="min-w-0 truncate text-table text-fg-2">{section.title}</span>
      <Drawer open={open} onClose={() => setOpen(false)} title={t('目录')}>
        <ReportContents
          {...props}
          onGo={(id) => {
            setOpen(false)
            // After the drawer has given the focus back to its button.
            requestAnimationFrame(() => props.onGo(id))
          }}
        />
      </Drawer>
    </div>
  )
}
