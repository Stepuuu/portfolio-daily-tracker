// 需要处理: what the owner should look at now, each line leading to the place that settles it. It says 今天没有
// 需要处理的事 only when everything it speaks about was read; a list that is loading or failed is named instead.
// Ledger entries waiting for confirmation are a region of their own (`待确认账本方案`, links `核对方案`), which
// tests/browser_smoke.py and tests/browser_today_smoke.py look for; other proposals are one line that opens the tray.
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { AlertTriangle, Bell, CalendarClock, ChevronRight, FileCheck, ListChecks, type LucideIcon } from 'lucide-react'
import { Button, Skeleton, cx, focusRing, numeric } from '@/components/ui'
import { attentionItems, type AttentionItem, type AttentionKind } from '@/features/today/attention'
import { BLOCK_HREF, askLines } from '@/features/myRule/rule'
import { useMyRule } from '@/components/myRule/useMyRule'
import { beijingToday } from '@/lib/days'
import { describeLedgerProposal } from '@/features/pending/proposals'
import { usePending } from '@/components/shell/usePending'
import { useShell } from '@/components/shell/shellStore'
import { stockHref } from '@/components/stock'
import type { TodayPayload } from '@/services/today'
import type { Agenda } from './TodayAgenda'
import type { AlertsFeed } from './TodayAlerts'
import { atLeast, useLastHeight } from './useLastHeight'
import { t, tc } from '@/lib/i18n'
import { tx } from '@/lib/i18nRich'

const ICON: Record<AttentionKind, LucideIcon> = { rule: ListChecks, alert: Bell, due: CalendarClock, pending: FileCheck, quote: AlertTriangle }
const PENDING_SHOWN = 3
const SHOWN = 5

const rowClass = 'relative -mx-2 flex min-h-7 items-start gap-2 rounded-md px-2 py-1 transition-colors duration-[120ms] focus-within:bg-surface-2 hover:bg-surface-2 coarse:min-h-11 coarse:items-center'

function Row({ item, action }: { item: AttentionItem; action?: string }) {
  const Icon = ICON[item.kind]
  const link = cx('min-w-0 rounded-sm text-fg after:absolute after:inset-0 after:content-[""]', focusRing)
  const words = (
    <>
      {item.text}
      {item.detail && <span className={cx('ml-1.5 text-fg-3', numeric)}>{item.detail}</span>}
    </>
  )
  return (
    <li className={rowClass}>
      <Icon size={14} aria-hidden className={cx('mt-[3px] shrink-0 coarse:mt-0', item.warn ? 'text-warn' : 'text-fg-3')} />
      {action ? (
        <>
          <span className="min-w-0 flex-1 break-words text-fg">{words}</span>
          <Link to={item.href} aria-label={t('{action}：{text}', { action, text: item.text })} className={cx('shrink-0 rounded-sm font-medium text-accent after:absolute after:inset-0 after:content-[""]', focusRing)}>{action}</Link>
        </>
      ) : (
        <>
          {item.href.startsWith('#')
            ? <a href={item.href} className={cx(link, 'flex-1 break-words')}>{words}</a>
            : <Link to={item.href} className={cx(link, 'flex-1 break-words')}>{words}</Link>}
          <ChevronRight size={14} aria-hidden className="mt-[3px] shrink-0 text-fg-3 coarse:mt-0" />
        </>
      )}
    </li>
  )
}

export interface AttentionProps {
  data: TodayPayload | undefined
  /** The page's date (Beijing); null until /today has answered. */
  today: string | null
  agenda: Agenda
  alerts: AlertsFeed
}

export function Attention({ data, today, agenda, alerts }: AttentionProps) {
  const { current, ledger, generic, count } = usePending()
  const openTray = useShell((state) => state.setTrayOpen)
  const [all, setAll] = useState(false)
  const myRule = useMyRule()
  const fired = alerts.list(today)
  const items = attentionItems({
    payload: data,
    fired: fired.fired,
    plans: agenda.plans,
    notes: agenda.due,
    pending: current.map((proposal) => ({ id: proposal.id, text: describeLedgerProposal(proposal) })),
    rule: myRule.state && { lines: askLines(myRule.state, today ?? beijingToday()), href: BLOCK_HREF },
    stockHref,
  })
  const waiting = items.filter((item) => item.kind === 'pending')
  const others = items.filter((item) => item.kind !== 'pending')
  // What the assistant proposed (a rule, a plan, a listing to watch) and outdated previews wait in the same tray.
  const more = count > current.length ? count - current.length : 0
  const loading = !data || agenda.loading || alerts.loading || ledger.isPending || generic.isPending || myRule.isPending
  const unread = [
    ledger.isError || generic.isError ? t('待确认的方案') : '',
    myRule.failed ? tc('mine', '我的规则') : '',
    alerts.failed ? t('提醒') : '',
    agenda.unavailable !== null ? t('笔记') : '',
    agenda.plansUnavailable !== null ? t('计划') : '',
  ].filter(Boolean)
  const shown = all ? others : others.slice(0, SHOWN)
  const [box, last] = useLastHeight('attention', !loading)
  // On a phone, one below the other, what waits for him stands above the stocks that moved most.
  const first = items.length > 0 || more > 0 || unread.length > 0
  return (
    <section aria-label={t('需要处理')} className={cx('flex min-w-0 flex-col gap-1.5', first && 'max-md:order-first')}>
      <h2 className="text-table font-medium text-fg-2">{t('需要处理')}</h2>
      <div ref={box} style={atLeast(last)} className="flex min-w-0 flex-col text-table">
        {waiting.length > 0 && (
          <section aria-label={t('待确认账本方案')}>
            <ul>{waiting.slice(0, PENDING_SHOWN).map((item) => <Row key={item.key} item={item} action={t('核对方案')} />)}</ul>
            {waiting.length > PENDING_SHOWN && (
              <Button size="sm" variant="ghost" className="-ml-2" onClick={() => openTray(true)}>{tx('全部 {count} 个待确认方案', { count: waiting.length })}</Button>
            )}
          </section>
        )}
        {more > 0 && (
          <div className={rowClass}>
            <FileCheck size={14} aria-hidden className="mt-[3px] shrink-0 text-fg-3 coarse:mt-0" />
            <button type="button" onClick={() => openTray(true)}
              className={cx('min-w-0 flex-1 rounded-sm text-left text-fg after:absolute after:inset-0 after:content-[""]', focusRing)}>
              {tx('{countPart}{more} 个方案等你确认', { countPart: waiting.length > 0 ? t('另有 ') : '', more })}<span className="ml-1.5 text-fg-3">{t('确认之前不会生效')}</span>
            </button>
            <ChevronRight size={14} aria-hidden className="mt-[3px] shrink-0 text-fg-3 coarse:mt-0" />
          </div>
        )}
        {shown.length > 0 && <ul>{shown.map((item) => <Row key={item.key} item={item} />)}</ul>}
        {others.length > SHOWN && (
          <Button size="sm" variant="ghost" className="-ml-2 self-start" aria-expanded={all} onClick={() => setAll((value) => !value)}>
            {all ? t('收起') : t('还有 {count} 项', { count: others.length - SHOWN })}
          </Button>
        )}
        {unread.length > 0 && <p className="py-1 text-warn">{tx('{list}暂时读不到，这里可能不全。', { list: unread.join(t('、')) })}</p>}
        {items.length === 0 && more === 0 && unread.length === 0 && (loading
          ? <p role="status" className="flex h-7 items-center text-fg-3"><span className="sr-only">{t('正在读取需要处理的事')}</span><Skeleton w="60%" /></p>
          : <p className="py-1 text-fg-3">{t('今天没有需要处理的事。')}</p>)}
      </div>
    </section>
  )
}
