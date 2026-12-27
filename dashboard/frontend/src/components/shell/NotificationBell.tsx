// The bell: a number for unread warnings and critical notices, a dot when only information is unread, and the
// list (newest first, older pages on request): a panel under the bell, on phones a sheet over the whole
// screen. A row opens what it is about (features/notifications/target.ts), marks itself read and closes the
// list; one that leads nowhere opens its full text. Nothing is marked read by itself, and nothing at all in
// the demo. The polling and the read marks are in useInbox.ts.
import { useLayoutEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { AlertTriangle, Bell, Info } from 'lucide-react'
import { Button, Drawer, Popover, Skeleton, cx, focusRing, numeric, useMediaQuery } from '@/components/ui'
import { fmtDateTime, fmtRelative } from '@/lib/format'
import { bellOf, isUrgent, shortBody, type Notification } from '@/features/notifications/inbox'
import { notificationTarget } from '@/features/notifications/target'
import { PAGE_PATHS } from './pagePaths'
import { useAppMode } from './useAppMode'
import { useInbox, type InboxFeed } from './useInbox'
import { t } from '@/lib/i18n'
import { tx } from '@/lib/i18nRich'

/** The first and the last line of the text, each in two at most, and 展开 when there is more. */
function ItemBody({ text, open, onToggle }: { text: string; open: boolean; onToggle: () => void }) {
  const box = useRef<HTMLDivElement>(null)
  const [cut, setCut] = useState(false)
  const { first, last, more } = shortBody(text)
  useLayoutEffect(() => {
    const element = box.current
    if (!element || open) return
    const measure = () => setCut(more || [...element.children].some((line) => line.scrollHeight > line.clientHeight + 1))
    measure()
    const observer = new ResizeObserver(measure)       // on a phone the sheet opens after this: nothing in it has a height yet
    observer.observe(element)
    return () => observer.disconnect()
  }, [text, open, more])
  return (
    <>
      <div ref={box} className="mt-0.5 text-table text-fg-2 [overflow-wrap:anywhere]">
        {open ? <p className="whitespace-pre-line">{text}</p> : <><p className="line-clamp-2">{first}</p>{last && <p className="line-clamp-2">{last}</p>}</>}
      </div>
      {(cut || open) && (
        <button
          type="button"
          aria-expanded={open}
          onClick={onToggle}
          // Above the row's own link, which covers the row.
          className={cx('relative z-10 mt-0.5 rounded-sm text-caption text-accent underline-offset-4 hover:underline coarse:py-2', focusRing)}
        >
          {open ? t('收起') : t('展开')}
        </button>
      )}
    </>
  )
}

function Item({ item, readOnly, onRead, close }: { item: Notification; readOnly: boolean; onRead: (seq: number) => void; close: () => void }) {
  const [open, setOpen] = useState(false)
  const unread = !item.read_at
  const urgent = isUrgent(item)
  const target = notificationTarget(item, PAGE_PATHS)
  const Icon = urgent ? AlertTriangle : Info
  const markRead = () => {
    if (unread && !readOnly) onRead(item.seq)
  }
  // The link or button covers the whole row, so a click anywhere on it counts.
  const cover = cx(
    'line-clamp-2 min-w-0 text-left text-body [overflow-wrap:anywhere] after:absolute after:inset-0 after:content-[""]',
    'focus-visible:outline-none focus-visible:after:outline focus-visible:after:outline-2 focus-visible:after:-outline-offset-2 focus-visible:after:outline-accent',
    unread ? 'font-medium text-fg' : 'text-fg-2',
  )
  return (
    <li className="relative flex gap-3 px-4 py-3 transition-colors duration-[120ms] hover:bg-surface-2">
      <Icon size={16} aria-hidden className={cx('mt-[3px] shrink-0', urgent ? 'text-warn' : 'text-fg-3')} />
      <div className="min-w-0 flex-1">
        <div className="flex items-baseline justify-between gap-3">
          {target ? (
            <Link to={target} onClick={() => { markRead(); close() }} className={cover}>{item.title}</Link>
          ) : (
            <button type="button" onClick={() => { markRead(); setOpen((value) => !value) }} className={cover}>{item.title}</button>
          )}
          <time dateTime={item.created_at} title={fmtDateTime(item.created_at)} className={cx('shrink-0 text-caption text-fg-3', numeric)}>{fmtRelative(item.created_at)}</time>
        </div>
        {item.body && <ItemBody text={item.body} open={open} onToggle={() => setOpen((value) => !value)} />}
      </div>
      <span className="mt-2 h-1.5 w-1.5 shrink-0">
        {unread && (
          <>
            <span aria-hidden className="block h-1.5 w-1.5 rounded-full bg-accent" />
            <span className="sr-only">{t('未读')}</span>
          </>
        )}
      </span>
    </li>
  )
}

function List({ feed, readOnly, close, className }: { feed: InboxFeed; readOnly: boolean; close: () => void; className?: string }) {
  const { inbox, error, markError } = feed
  return (
    <>
      {markError && <p role="alert" className="border-b border-line px-4 py-2 text-table text-warn">{markError}</p>}
      {error && <p className="border-b border-line px-4 py-2 text-table text-warn">{tx('暂时无法读取通知：{error}', { error })}</p>}
      {!inbox && !error && <div role="status" aria-label={t('正在读取通知')} className="p-4"><Skeleton lines={4} /></div>}
      {inbox && inbox.items.length === 0 ? (
        <p className="px-4 py-8 text-center text-table text-fg-3">{t('暂无通知。提醒触发、快照完成或失败时会出现在这里。')}</p>
      ) : inbox && (
        <ul className={cx('divide-y divide-line', className)}>
          {inbox.items.map((item) => <Item key={item.seq} item={item} readOnly={readOnly} onRead={(seq) => void feed.read(seq)} close={close} />)}
        </ul>
      )}
      {inbox?.hasOlder && (
        <div className="border-t border-line p-2">
          <Button size="sm" variant="ghost" className="w-full" onClick={() => void feed.loadOlder()}>{t('加载更早的通知')}</Button>
        </div>
      )}
    </>
  )
}

export function NotificationBell() {
  const { mode, readOnly, readOnlyReason } = useAppMode()
  const feed = useInbox(mode !== undefined && mode !== 'lab')
  const phone = useMediaQuery('(max-width: 639px)')
  const [sheet, setSheet] = useState(false)
  const { count, dot, label } = bellOf(feed.inbox)

  const bell = (onClick?: () => void) => (
    <button
      type="button"
      onClick={onClick}
      aria-label={label}
      title={t('通知')}
      className={cx(
        'relative inline-flex h-8 w-8 items-center justify-center rounded-md text-fg-2 transition-colors duration-[120ms] hover:bg-fg/[.06] hover:text-fg coarse:h-10 coarse:w-10',
        focusRing,
      )}
    >
      <Bell size={16} aria-hidden />
      {count && (
        <span className={cx('absolute -right-0.5 -top-0.5 flex h-4 min-w-[16px] items-center justify-center rounded-full bg-accent px-1 text-caption font-medium leading-none text-accent-fg ring-2 ring-bg', numeric)}>
          {count}
        </span>
      )}
      {dot && <span aria-hidden data-bell-dot className="absolute right-1.5 top-1.5 h-2 w-2 rounded-full bg-accent ring-2 ring-bg coarse:right-2.5 coarse:top-2.5" />}
    </button>
  )
  const readAll = (
    <Button
      size="sm"
      variant="ghost"
      onClick={() => void feed.readAll()}
      disabled={!feed.inbox?.unread}
      disabledReason={readOnlyReason}
      tipAlign="end"
    >
      {t('全部已读')}
    </Button>
  )

  if (phone) {
    const close = () => {
      setSheet(false)
      feed.release()
    }
    return (
      <>
        {bell(() => setSheet(true))}
        <Drawer open={sheet} onClose={close} title={t('通知')} footer={readAll}>
          <div className="-mx-4 -my-4"><List feed={feed} readOnly={readOnly} close={close} /></div>
        </Drawer>
      </>
    )
  }
  return (
    <Popover align="end" label={t('通知列表')} className="w-[400px] p-0" onOpenChange={(open) => { if (!open) feed.release() }} trigger={bell()}>
      {(close) => (
        <div className="flex flex-col">
          <div className="flex items-center justify-between gap-3 border-b border-line px-4 py-2">
            <h2 className="text-title text-fg">{t('通知')}</h2>
            {readAll}
          </div>
          <List feed={feed} readOnly={readOnly} close={close} className="max-h-[min(520px,65vh)] overflow-y-auto" />
        </div>
      )}
    </Popover>
  )
}
