import { useId, type HTMLAttributes, type ReactNode } from 'react'
import { ChevronRight } from 'lucide-react'
import { cx, focusRing } from './cx'
import { Tabs, type TabItem } from './Tabs'
import { wrapText } from './wrapText'

export interface PanelFold {
  open: boolean
  onToggle: () => void
  /** What the closed panel says: its key figure. */
  summary?: ReactNode
}

export interface PanelProps extends Omit<HTMLAttributes<HTMLElement>, 'title'> {
  title?: ReactNode
  description?: ReactNode
  /** Buttons on the right of the title. */
  actions?: ReactNode
  /** 'md' pads the content by 16 px; 'none' lets a table run edge to edge. */
  padding?: 'none' | 'md'
  /** The title opens and closes the panel (long parts of a page on a phone). Closed, the content is not there at all. */
  fold?: PanelFold
  as?: 'section' | 'div'
  children: ReactNode
}

/**
 * The one container: a flat surface with a 1 px border. Do not nest panels; inside a panel, separate
 * groups with headings, spacing or a divider.
 */
export function Panel({
  title, description, actions, padding = 'md', fold, as: Tag = 'section', className, children, ...rest
}: PanelProps) {
  const titleId = useId()
  const hasHeader = Boolean(title || description || actions)
  const closed = fold !== undefined && !fold.open
  return (
    <Tag
      aria-labelledby={title && !rest['aria-label'] ? titleId : undefined}
      className={cx(
        'min-w-0 rounded-lg border border-line bg-surface text-fg',
        // Clip (not hidden) keeps a table's corners inside the radius without breaking its sticky header.
        padding === 'none' && 'overflow-clip',
        className,
      )}
      {...rest}
    >
      {hasHeader && (
        <div className={cx('flex flex-wrap items-start justify-between gap-x-4 gap-y-2 px-4 pt-3', padding === 'none' || closed ? 'pb-3' : 'pb-1', fold && 'relative')}>
          <div className={cx('min-w-0', closed && 'flex flex-1 flex-wrap items-baseline justify-between gap-x-4')}>
            {title && (
              <h2 id={titleId} className="text-title text-fg">
                {fold ? (
                  // The whole header answers while closed; open, its other controls need their own room.
                  <button
                    type="button"
                    aria-expanded={fold.open}
                    onClick={fold.onToggle}
                    className={cx('flex items-center gap-1 rounded-sm text-left coarse:-my-2.5 coarse:min-h-11', focusRing, closed && 'after:absolute after:inset-0 after:content-[""]')}
                  >
                    <ChevronRight size={16} aria-hidden className={cx('-ml-1 shrink-0 text-fg-3 transition-transform duration-[120ms]', fold.open && 'rotate-90')} />
                    {title}
                  </button>
                ) : title}
              </h2>
            )}
            {closed ? fold.summary && <div className="text-table text-fg-2">{fold.summary}</div>
              : description && <p className="text-table text-fg-3">{wrapText(description)}</p>}
          </div>
          {actions && !closed && <div className="flex shrink-0 flex-wrap items-center gap-2">{actions}</div>}
        </div>
      )}
      {!closed && <div className={cx(padding === 'md' && 'p-4', padding === 'md' && hasHeader && 'pt-3')}>{children}</div>}
    </Tag>
  )
}

export interface PageHeaderProps {
  title: ReactNode
  /** One sentence at most. */
  description?: ReactNode
  /** Page actions, primary last. */
  actions?: ReactNode
  /** Section tabs; give `href` for route tabs. */
  tabs?: TabItem[]
  /** Selected tab for in-page tabs (route tabs follow the URL). */
  tab?: string
  onTabChange?: (id: string) => void
  /** Accessible name of the tab list; defaults to the title when it is text. */
  tabsLabel?: string
  /** The title only for screen readers: the header above the page already shows it. */
  titleShown?: boolean
  className?: string
}

/** Page title, optional one-line description, actions on the right and section tabs underneath. */
export function PageHeader({ title, description, actions, tabs, tab, onTabChange, tabsLabel, titleShown = true, className }: PageHeaderProps) {
  return (
    <header className={cx('flex min-w-0 flex-col gap-3', className)}>
      <div className="flex flex-wrap items-center justify-between gap-x-6 gap-y-3">
        <div className="min-w-0">
          <h1 className={titleShown ? 'text-page text-fg' : 'sr-only'}>{title}</h1>
          {description && <div className={cx(titleShown && 'mt-1', 'text-body text-fg-2')}>{description}</div>}
        </div>
        {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
      </div>
      {tabs && tabs.length > 0 && (
        <Tabs
          items={tabs}
          value={tab}
          onChange={onTabChange}
          ariaLabel={tabsLabel ?? (typeof title === 'string' ? title : undefined)}
        />
      )}
    </header>
  )
}
