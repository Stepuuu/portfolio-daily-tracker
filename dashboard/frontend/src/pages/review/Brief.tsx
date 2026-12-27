// 计划与复盘 › 今日简报 (/review): the pre-market and post-market brief of a trading day, as the backend
// generated them. Each column leads with a strip of figures, then what needs attention, then what happened;
// what is zero and what is not known fold into one line each (features/briefs/view.ts `briefDigest`), so nothing
// is left out: every fact keeps its source and time, unknown values say 不可用 and why, estimated and intraday
// values carry their own amber marks. Model commentary, when switched on, is a separate, labelled block. Data:
// GET /api/briefs (contract in backend/api/briefs.py and core/routines/briefs.py); 生成 / 重新生成 is the
// scheduler's manual run (POST /api/routines/{kind}/run), offered only when the backend says it would be
// accepted. `?date=` picks the day and stays in the URL once chosen; while another day loads, the shown day
// stays (and the date controls keep keyboard focus).
import { useEffect, useId, useMemo, useRef, useState, type ReactNode } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { keepPreviousData, useQuery, useQueryClient } from '@tanstack/react-query'
import { AlertTriangle, ChevronLeft, ChevronRight, FileText, RefreshCw } from 'lucide-react'
import {
  Badge, BarList, Button, EmptyState, IconButton, InlineAlert, LongValue, MethodNote, Page, Panel, Skeleton, StatStrip, TipBubble, cx,
  focusRing, numeric, toast, touchArea, useMediaQuery, type StatProps,
} from '@/components/ui'
import { language, t } from '@/lib/i18n'
import { tx } from '@/lib/i18nRich'
import { pnlTextClass } from '@/lib/pnlColor'
import { getApiErrorMessage } from '@/services/api'
import { BRIEFS_KEY, briefsKey, fetchBriefs, runBrief } from '@/services/briefs'
import { PAGE_PATHS } from '@/components/shell/pagePaths'
import { useAppMode } from '@/components/shell/useAppMode'
import { TodayBlock } from '@/components/myRule/TodayBlock'
import type { Chip } from '@/features/today/quoteStatus'
import { sourceHref } from '@/features/briefs/link'
import type { Brief, BriefDay, BriefItem, BriefKind, Commentary, Fact, FactItem } from '@/features/briefs/types'
import {
  KINDS, KIND_TITLE, briefDigest, calendarMark, columnState, commonMeta, dateLabel, demoJump, detailParts, factChips, factDetail,
  factMeta, factValue, headerQuality, isWarning, itemText, newestText, noticesOf, pnlRows, pollInterval, refTarget, timeLabel, withoutLevels,
  type BriefDigest, type DigestSection, type FoldedGroup, type Target,
} from '@/features/briefs/view'

const ROUTES: ReadonlySet<string> = new Set(PAGE_PATHS)
const linkClass = cx('rounded-sm text-accent underline-offset-4 hover:underline', focusRing)
/** A fact's label that leads somewhere: quiet (dotted underline) so a list of links does not shout. */
const labelLinkClass = cx(
  'rounded-sm text-fg underline decoration-line-input/60 decoration-dotted underline-offset-4 hover:text-accent hover:decoration-accent',
  touchArea, focusRing,
)

/** The day and the moment of the brief a row belongs to: a source's time is said only when it is another one. */
interface Moment {
  day: string
  at: string
}

/** A chip whose reason shows on hover and on keyboard focus. */
function ReasonChip({ chip, align = 'end' }: { chip: Chip; align?: 'start' | 'end' }) {
  const id = useId()
  if (!chip.title) return <Badge tone={chip.tone}>{chip.label}</Badge>
  return (
    <span className="group/tip relative inline-flex">
      <span tabIndex={0} aria-describedby={id} className={cx('inline-flex rounded-full', focusRing)}>
        <Badge tone={chip.tone}>{chip.label}</Badge>
      </span>
      <TipBubble id={id} align={align}>{chip.title}</TipBubble>
    </span>
  )
}

/** A line that opens: the native element, so what is inside stays in the page for search and assistive technology. */
function Fold({ summary, tone = 'quiet', children }: { summary: ReactNode; tone?: 'quiet' | 'warn'; children: ReactNode }) {
  return (
    <details className={cx('group/fold rounded-md', tone === 'warn' && 'bg-warn/10')}>
      <summary
        className={cx(
          'flex cursor-pointer list-none items-start gap-1.5 rounded-md text-table [&::-webkit-details-marker]:hidden coarse:py-2',
          tone === 'warn' ? 'px-3 py-2 text-fg' : 'text-fg-2 hover:text-fg', focusRing,
        )}
      >
        <ChevronRight size={14} aria-hidden className="mt-[3px] shrink-0 text-fg-3 transition-transform duration-[120ms] group-open/fold:rotate-90" />
        <span className="min-w-0">{summary}</span>
      </summary>
      <div className={cx(tone === 'warn' ? 'px-3 pb-3' : 'pt-2', 'pl-5 max-sm:pl-3')}>{children}</div>
    </details>
  )
}

function Label({ text, target }: { text: string; target: Target | null }) {
  if (!target) return <span className="text-fg">{text}</span>
  return <Link to={target.href} title={target.label} className={labelLinkClass}>{text}</Link>
}

function Value({ fact }: { fact: Fact }) {
  const value = factValue(fact)
  return (
    <span className={cx('shrink-0 text-right', numeric, value.missing ? 'text-fg-3' : value.tone ? pnlTextClass(value.tone) : isWarning(fact) ? 'text-warn' : 'text-fg')}>
      <LongValue value={value} />
    </span>
  )
}

function Meta({ chips, meta }: { chips: Chip[]; meta: string | null }) {
  if (!meta && !chips.length) return null
  return (
    <span className={cx('flex min-w-0 max-w-full flex-wrap items-center gap-1.5 text-caption text-fg-3', numeric)}>
      {chips.map((chip) => <ReasonChip key={chip.label} chip={chip} />)}
      {meta && <span className="[overflow-wrap:anywhere]">{meta}</span>}
    </span>
  )
}

/** The backend's sentence; an alert's text shows its first line and opens for the rest. */
function Detail({ text, muted }: { text: string; muted: boolean }) {
  const { first, note, more } = detailParts(text)
  return (
    <div className={cx('min-w-0 flex-1 basis-56 text-caption [overflow-wrap:anywhere]', muted ? 'text-fg-3' : 'text-fg-2')}>
      <p>{first}</p>
      {note && <p className="text-fg">{note}</p>}
      {more && <Fold summary={<span className="text-caption">{t('提醒全文')}</span>}><p className="whitespace-pre-line">{more}</p></Fold>}
    </div>
  )
}

/** An announcement: when it was published, the program's word for its kind, its title as the source has it, and the source's page. */
function NoticeRow({ item }: { item: FactItem }) {
  const title = item.title?.untrusted_text
  const href = sourceHref(item.url)
  return (
    <li className="text-table text-fg-2 [overflow-wrap:anywhere] coarse:py-1.5">
      {item.text && <span className={cx('mr-2', numeric, title && 'text-caption text-fg-3')}>{item.text}</span>}
      {item.label && <span className="mr-2 inline-block text-caption">{item.label}</span>}
      {title && (
        <span lang={language() === 'en' && /[\u3400-\u9fff]/.test(title) ? 'zh-CN' : undefined} title={t('第三方网站的原文，仅供查阅')} className="mr-2 text-fg">
          {title}
        </span>
      )}
      {href && (
        <a href={href} target="_blank" rel="noopener noreferrer" aria-label={title ? t('原文：{title}', { title }) : undefined}
           className={cx('whitespace-nowrap text-caption', linkClass, touchArea)}>
          {t('原文')}
        </a>
      )}
    </li>
  )
}

function SubRow({ item }: { item: FactItem }) {
  if (item.label || item.url) return <NoticeRow item={item} />
  const shown = itemText(item)
  const target = refTarget(item.ref, ROUTES)
  const flagged = item.level === 'warning'
  return (
    <li className={cx('text-table [overflow-wrap:anywhere]', flagged ? 'text-fg' : 'text-fg-2')}>
      {flagged && <AlertTriangle size={12} aria-label={t('需要注意')} className="mr-1 inline -translate-y-px text-warn" />}
      {shown.thirdParty && (
        <span className={cx('mr-1.5 text-caption text-fg-3', numeric)} title={t('第三方网站的原文，仅供查阅')}>
          {shown.when ? `${shown.when.slice(5, 16)} ` : ''}{t('第三方')}
        </span>
      )}
      {shown.text}
      {target?.href.startsWith('/plans') && (
        <Link to={target.href} className={cx('ml-2 whitespace-nowrap text-caption', linkClass)}>{target.label}</Link>
      )}
    </li>
  )
}

/** The sub-rows of a fact, or 看标题 when they can wait. */
function SubRows({ fact }: { fact: Fact }) {
  if (!fact.items?.length) return null
  const rows = (
    <ul className="mt-1 flex flex-col gap-0.5 border-l border-line pl-3">
      {fact.items.map((item, index) => <SubRow key={index} item={item} />)}
    </ul>
  )
  return fact.fold ? <Fold summary={t('看标题')}>{rows}</Fold> : rows
}

/** One fact: its name and value, and under them what the backend says about it and where it is from. */
function FactRow({ fact, moment, common = null, note }: { fact: Fact; moment: Moment; common?: string | null; note?: string }) {
  const detail = factDetail(fact)
  const meta = factMeta(fact, moment.at, moment.day)
  const chips = factChips(fact, moment.day)
  const missing = factValue(fact).missing
  return (
    <li data-fact className="py-1.5">
      <div className="flex items-baseline justify-between gap-3">
        <span className="flex min-w-0 items-baseline gap-1.5 text-table [overflow-wrap:anywhere]">
          {isWarning(fact) && <AlertTriangle size={14} aria-label={t('需要注意')} className="shrink-0 translate-y-0.5 self-start text-warn" />}
          <Label text={fact.label} target={refTarget(fact.ref, ROUTES)} />
          {note && <MethodNote><p>{note}</p></MethodNote>}
        </span>
        <Value fact={fact} />
      </div>
      {(detail || chips.length > 0 || (meta && meta !== common)) && (
        <div className="flex flex-wrap items-start justify-between gap-x-3 gap-y-0.5">
          {detail && <Detail text={detail} muted={missing} />}
          <Meta chips={chips} meta={meta === common ? null : meta} />
        </div>
      )}
      <SubRows fact={fact} />
    </li>
  )
}

const COMPANY_EVENTS = 'company_events'

/** A fact of 财报日与公司大事 reads as its name and its sentence, both the backend's: "示例电子 2 件", "其余 6 只（…）没有公告。". */
function EventFact({ fact }: { fact: Fact }) {
  const label = <Label text={fact.label} target={refTarget(fact.ref, ROUTES)} />
  const gap = fact.metric === 'quiet_company_count' && language() !== 'en' ? '' : ' ' // "9 只持仓都没有公告" is one sentence
  return (
    <li data-fact className="py-1.5">
      {fact.items?.length && !fact.fold ? (
        <div className="flex items-baseline justify-between gap-3 text-table">
          <span className="min-w-0 [overflow-wrap:anywhere]">{label}</span>
          <span className={cx('shrink-0 text-fg-2', numeric)}>{fact.text}</span>
        </div>
      ) : (
        <p className={cx('text-table text-fg-2 [overflow-wrap:anywhere]', numeric)}>{label}{gap}{fact.text}</p>
      )}
      <SubRows fact={fact} />
    </li>
  )
}

/** 今日贡献 (the word the Today page uses): what each holding added or took, as bars; the sentence, source, time and rate of every row one tap away. */
function PnlFacts({ facts, moment }: { facts: Fact[]; moment: Moment }) {
  const rows = pnlRows(facts, moment.day, ROUTES)
  const total = facts.find((fact) => fact.metric === 'day_pnl_total')
  const others = facts.filter((fact) => fact !== total && fact.metric !== 'day_pnl_cny')
  const chips = total ? factChips(total, moment.day) : []
  const totalLabel = total && (
    <span className="flex flex-wrap items-center gap-x-2 gap-y-1">
      {total.label}
      {chips.map((chip) => <ReasonChip key={chip.label} chip={chip} align="start" />)}
    </span>
  )
  return (
    <>
      {rows.length > 0 ? (
        <BarList
          caption={t('今日贡献')}
          mode="signed"
          className="mt-1"
          items={rows.map((row, index) => ({
            key: String(index), label: row.name, display: row.value, size: row.size, href: row.href ?? undefined,
            // The list keeps this line on one line; the amount in the stock's own currency goes on a second one instead
            // of being cut.
            sub: (
              <span className="flex flex-wrap gap-x-1.5" title={[row.account, row.native].filter(Boolean).join(' · ')}>
                {row.marks.map((mark) => <span key={mark.label} title={mark.title} className="text-warn">{mark.label}</span>)}
                {row.account && <span className="truncate">{row.account}</span>}
                {row.native && <span>{row.native}</span>}
              </span>
            ),
          }))}
          total={total && { label: totalLabel, display: factValue(total) }}
        />
      ) : total && (
        <p className="flex items-baseline justify-between gap-3 py-1.5 text-table">{totalLabel}<Value fact={total} /></p>
      )}
      {others.length > 0 && <ul className="divide-y divide-line">{others.map((fact, index) => <FactRow key={index} fact={fact} moment={moment} />)}</ul>}
      <Fold summary={t('每行的算法、来源、时间和汇率')}>
        <ul className="divide-y divide-line">
          {[...(total ? [total] : []), ...rows.map((row) => row.fact)].map((fact, index) => (
            <li key={index} data-fact className="py-1.5 text-caption text-fg-2 [overflow-wrap:anywhere]">
              <p className="text-fg">{fact.label}</p>
              <p className={numeric}>{fact.text}</p>
              <p className={cx('text-fg-3', numeric)}>{factMeta(fact, moment.at, moment.day)}</p>
            </li>
          ))}
        </ul>
      </Fold>
    </>
  )
}

/** The holdings without a stop or target, by account: a name starts its plan. */
function BareFact({ fact, moment, common }: { fact: Fact; moment: Moment; common: string | null }) {
  const groups = withoutLevels(fact)
  const listed = groups.reduce((sum, group) => sum + group.items.length, 0)
  const meta = factMeta(fact, moment.at, moment.day)
  return (
    <li data-fact className="py-1.5">
      <div className="flex items-baseline justify-between gap-3 text-table">
        <span className="text-fg">{fact.label}</span>
        <Value fact={fact} />
      </div>
      <div className="flex flex-wrap items-baseline justify-between gap-x-3">
        <p className="text-caption text-fg-2">
          {fact.value !== listed ? t('点名称写计划，设好止损后会自动核对；只列出前 {listed} 只', { listed }) : t('点名称写计划，设好止损后会自动核对')}
        </p>
        <Meta chips={factChips(fact, moment.day)} meta={meta === common ? null : meta} />
      </div>
      {groups.map((group) => (
        <div key={group.account ?? ''} className="mt-1.5 flex items-baseline gap-3 max-sm:flex-col max-sm:gap-0.5">
          <span className="w-16 shrink-0 text-caption text-fg-3 [overflow-wrap:anywhere] max-sm:w-auto">{group.account ?? (groups.length > 1 ? t('自选等') : '')}</span>
          <ul className="flex min-w-0 flex-wrap gap-x-4 gap-y-1 text-table coarse:gap-y-0">
            {group.items.map((item) => (
              <li key={item.ticker} className="min-w-0 max-w-full truncate">
                <Link to={item.href} title={t('为{name}（{ticker}）写计划', { name: item.name, ticker: item.ticker })} className={cx(labelLinkClass, 'coarse:inline-block coarse:py-2.5')}>{item.name}</Link>
              </li>
            ))}
          </ul>
        </div>
      ))}
    </li>
  )
}

function SectionBlock({ part, moment }: { part: DigestSection; moment: Moment }) {
  const id = useId()
  const { section, lead, facts } = part
  const pnl = section.id === 'pnl'
  const all = lead ? [lead, ...facts] : facts
  const common = pnl ? null : commonMeta(all, moment.at, moment.day)
  const leadDetail = lead && factDetail(lead)
  const leadMeta = lead && factMeta(lead, moment.at, moment.day)
  return (
    <section aria-labelledby={id} className="py-3 first:pt-0 last:pb-0">
      <div data-fact={lead ? true : undefined}>
        <div className="flex items-baseline justify-between gap-3">
          <div className="flex min-w-0 flex-wrap items-baseline gap-x-2">
            {lead && isWarning(lead) && <AlertTriangle size={14} aria-label={t('需要注意')} className="shrink-0 translate-y-0.5 self-start text-warn" />}
            <h3 id={id} className="text-body font-medium text-fg">{section.title}</h3>
            {common && <span className={cx('text-caption text-fg-3', numeric)}>{common}</span>}
            {section.note && <MethodNote><p>{section.note}</p></MethodNote>}
            {section.status && (
              <ReasonChip chip={{ label: section.status.code === 'not_queried' ? t('数据源不可用') : t('不可用'), tone: 'warn', title: section.status.reason }} align="start" />
            )}
          </div>
          {lead && <span className="text-body font-medium"><Value fact={lead} /></span>}
        </div>
        {lead && (leadDetail || factChips(lead, moment.day).length > 0 || leadMeta !== common) && (
          <div className="flex flex-wrap items-start justify-between gap-x-3">
            {leadDetail && <Detail text={leadDetail} muted={factValue(lead).missing} />}
            <Meta chips={factChips(lead, moment.day)} meta={leadMeta === common ? null : leadMeta} />
          </div>
        )}
      </div>
      {pnl ? <PnlFacts facts={facts} moment={moment} /> : facts.length > 0 && (
        <ul className="divide-y divide-line">
          {facts.map((fact, index) => (section.id === COMPANY_EVENTS ? <EventFact key={index} fact={fact} />
            : fact.metric === 'without_levels_count' ? <BareFact key={index} fact={fact} moment={moment} common={common} />
              : <FactRow key={index} fact={fact} moment={moment} common={common} />))}
        </ul>
      )}
    </section>
  )
}

/** What a folded line calls a group. The names of companies alone would not say what of them is not known. */
function foldedName({ section, label, facts }: FoldedGroup): string {
  if (section.id !== COMPANY_EVENTS || label === section.title) return label
  return t('{section}（{names}）', { section: section.title, names: [...new Set(facts.map((fact) => fact.label))].join(t('、')) })
}

/** The facts behind a folded line, by section. */
function FoldedFacts({ groups, moment }: { groups: FoldedGroup[]; moment: Moment }) {
  return (
    <div className="flex flex-col gap-1.5">
      {groups.map((group) => {
        // One row needs no heading of its own; how its section is worked out stands beside it.
        const alone = group.facts.length === 1
        const note = group.facts.length === group.section.facts.length ? group.section.note : undefined
        const reason = group.section.status?.reason
        return (
          <div key={group.section.id} role="group" aria-label={group.section.title}>
            {!alone && (
              <p className="flex flex-wrap items-baseline gap-x-2 text-caption font-medium text-fg-2">
                {group.section.title}
                {note && <MethodNote><p>{note}</p></MethodNote>}
              </p>
            )}
            {reason && !group.facts.some((fact) => fact.text.includes(reason)) && <p className="text-caption text-fg-2">{reason}</p>}
            <ul>{group.facts.map((fact, index) => <FactRow key={index} fact={fact} moment={moment} note={alone ? note : undefined} />)}</ul>
          </div>
        )
      })}
    </div>
  )
}

function DigestStats({ title, digest, moment }: { title: string; digest: BriefDigest; moment: Moment }) {
  if (digest.stats.length === 0) return null
  const items = digest.stats.map((stat): StatProps => {
    const value = factValue(stat.fact)
    const chips = factChips(stat.fact, moment.day)
    return {
      label: isWarning(stat.fact) ? (
        <span className="inline-flex items-center gap-1.5"><AlertTriangle size={14} aria-label={t('需要注意')} className="text-warn" />{stat.label}</span>
      ) : stat.label,
      value: value.missing ? null : value,
      tone: value.tone ?? 'flat',
      sub: stat.sub ?? undefined,
      subTone: 'auto',
      size: 'lg',
      note: chips.length || stat.note ? (
        <span className="flex flex-wrap items-center gap-1.5">
          {chips.map((chip) => <ReasonChip key={chip.label} chip={chip} align="start" />)}
          {stat.note}
        </span>
      ) : undefined,
    }
  })
  return <StatStrip items={items} ariaLabel={t('{title}概览', { title })} />
}

function CommentaryBlock({ commentary }: { commentary: Commentary }) {
  const id = useId()
  // The model answers the Chinese prompt in Chinese; the comment is stored as it was written.
  const foreign = language() === 'en' && commentary.status === 'ok' && /[\u3400-\u9fff]/.test(commentary.text ?? '')
  return (
    <section aria-labelledby={id} className="py-3 first:pt-0 last:pb-0">
      <div className="flex flex-wrap items-center gap-2">
        <h3 id={id} className="text-body font-medium text-fg">{t('模型点评')}</h3>
        {commentary.model && <Badge>{commentary.model}</Badge>}
        <Badge tone="warn">{t('不是事实')}</Badge>
      </div>
      <p className="mt-0.5 text-caption text-fg-3">{t('由模型根据上方事实写成，仅供参考；数字以上方事实为准。')}{foreign && ` ${t('点评用中文写成。')}`}</p>
      {commentary.status === 'ok' && commentary.text ? (
        <p lang={foreign ? 'zh-CN' : undefined} className="mt-2 whitespace-pre-line text-body text-fg-2">{commentary.text}</p>
      ) : (
        <p className="mt-2 text-table text-fg-3">{commentary.error ?? t('没有生成点评。')}</p>
      )}
      {commentary.grounding_note && <p className="mt-1 text-caption text-warn">{commentary.grounding_note}</p>}
    </section>
  )
}

function BriefBody({ brief, digest }: { brief: Brief; digest: BriefDigest }) {
  const moment = { day: brief.trading_date, at: brief.generated_at }
  const { unavailable, quiet, sections } = digest
  const notices = noticesOf(brief).shown
  const warnings = sections.filter((part) => part.weight === 'warning')
  const others = sections.filter((part) => part.weight !== 'warning')
  return (
    <>
      <DigestStats title={brief.title} digest={digest} moment={moment} />
      <Panel as="div">
        <div className="flex flex-col gap-3">
          {/* What needs attention, then what is not known, then what happened, then what is nothing to handle. */}
          {warnings.length > 0 && (
            <div className="divide-y divide-line">
              {warnings.map((part) => <SectionBlock key={part.section.id} part={part} moment={moment} />)}
            </div>
          )}
          {unavailable.count > 0 && (
            <Fold tone="warn" summary={tx('{count}：{names}', {
              count: <span className="font-medium">{t('{count} 项不可用', { count: unavailable.count })}</span>,
              names: unavailable.groups.map(foldedName).join(t('、')),
            })}>
              <FoldedFacts groups={unavailable.groups} moment={moment} />
            </Fold>
          )}
          {notices.length > 0 && (
            <ul className="flex flex-col gap-1 text-table text-fg-2">
              {notices.map((notice, index) => <li key={index} className={cx(notice.status === 'failed' && 'text-warn')}>{notice.text}</li>)}
            </ul>
          )}
          {(others.length > 0 || brief.commentary) && (
            <div className={cx('divide-y divide-line', warnings.length > 0 && !unavailable.count && !notices.length && 'border-t border-line pt-3')}>
              {others.map((part) => <SectionBlock key={part.section.id} part={part} moment={moment} />)}
              {brief.commentary && <CommentaryBlock commentary={brief.commentary} />}
            </div>
          )}
          {quiet.groups.length > 0 && (
            <div className={cx((sections.length > 0 || brief.commentary) && 'border-t border-line pt-3')}>
              <Fold summary={<><span className="text-fg-3">{t('无需处理（均为 0）：')}</span>{quiet.groups.map((group) => group.label).join(t('、'))}</>}>
                <FoldedFacts groups={quiet.groups} moment={moment} />
              </Fold>
            </div>
          )}
        </div>
      </Panel>
    </>
  )
}

function BriefColumn({ item, demo, readOnlyReason, busy, onRun }: {
  item: BriefItem; demo: boolean; readOnlyReason: string | undefined; busy: boolean; onRun: (kind: BriefKind) => void
}) {
  const id = useId()
  const state = columnState(item, demo)
  const brief = item.brief
  const digest = useMemo(() => brief && briefDigest(brief), [brief])
  // The notice of the evening leads to the page of the next brief: what it is about stands here before that brief is made.
  const soFar = !brief && item.so_far ? item.so_far : null
  const soFarDigest = useMemo(() => soFar && briefDigest(soFar), [soFar])
  const quality = brief && digest ? headerQuality(brief, digest) : null
  const method = brief ? noticesOf(brief).method : []
  const working = state.tone === 'busy' || busy
  // Offered only when the backend would accept the run; otherwise its reason is said instead.
  const action = state.action && (
    <Button
      size="sm"
      variant={state.action === 'rerun' ? 'secondary' : 'primary'}
      icon={RefreshCw}
      loading={working}
      disabledReason={readOnlyReason}
      tipAlign="end"
      onClick={() => onRun(item.kind)}
    >
      {state.action === 'rerun' ? t('重新生成') : t('生成')}
    </Button>
  )
  // Without a brief, a quiet state (尚未生成, 非交易日 ...) is said once, in the empty state below.
  const quiet = !brief && state.tone === 'neutral'
  return (
    <section aria-labelledby={id} className="flex min-w-0 flex-col gap-3">
      <div className="flex min-h-7 flex-wrap items-center justify-between gap-x-4 gap-y-2">
        <div className="flex min-w-0 flex-wrap items-center gap-x-3 gap-y-1">
          <h2 id={id} className="text-title text-fg">{item.title}</h2>
          {!quiet && <span className={cx('text-table', state.tone === 'warn' ? 'text-warn' : 'text-fg-3', numeric)}>{state.status}</span>}
          {quality && <ReasonChip align="start" chip={{ label: quality, tone: 'warn', title: t('估算的数字标有「估算」，盘中价（非收盘价）标有「盘中价」，悬停可看原因。') }} />}
          {method.length > 0 && <MethodNote>{method.map((notice, index) => <p key={index}>{notice.text}</p>)}</MethodNote>}
        </div>
        {action}
      </div>
      {state.actionBlocked && <p className="text-caption text-fg-3">{t('不能手动生成：{reason}', { reason: state.actionBlocked })}</p>}
      {state.reason && (state.tone === 'warn' ? (
        <InlineAlert tone="warn" title={t('生成失败')}>{brief ? t('{reason}。下面是失败时已生成的内容。', { reason: state.reason }) : state.reason}</InlineAlert>
      ) : brief && <p className="text-table text-fg-3">{state.reason}</p>)}
      {!brief && state.tone === 'busy' && (
        <Panel as="div"><div role="status" aria-label={t('正在生成')}><Skeleton lines={4} /></div></Panel>
      )}
      {quiet && <Panel as="div"><EmptyState icon={FileText} title={state.status} description={state.reason ?? undefined} /></Panel>}
      {brief && digest && <BriefBody brief={brief} digest={digest} />}
      {soFar && soFarDigest && (
        <>
          <p className="text-table text-fg-2">{t('到现在为止看到的公告和业绩日：')}</p>
          <BriefBody brief={soFar} digest={soFarDigest} />
        </>
      )}
    </section>
  )
}

function DateControl({ day, loading, onGo }: { day: BriefDay; loading: boolean; onGo: (date: string) => void }) {
  const current = day.current_trading_date
  const mark = calendarMark(day, day.date)
  const around = (date: string) => (calendarMark(day, date) ? t('{date}（日历未核实）', { date }) : date)
  return (
    <div role="group" aria-label={t('选择交易日')} aria-busy={loading || undefined} className="flex flex-wrap items-center gap-1">
      <IconButton icon={ChevronLeft} label={t('上一个交易日 {date}', { date: around(day.previous_date) })}
                  onClick={() => onGo(day.previous_date)} />
      <span id="brief-date" tabIndex={-1} className={cx('min-w-[9.5rem] rounded-sm px-1 text-center text-title text-fg', numeric, focusRing)}
            aria-live="polite">
        {dateLabel(day.date)}
      </span>
      <IconButton
        icon={ChevronRight}
        label={day.next_date ? t('下一个交易日 {date}', { date: around(day.next_date) }) : t('下一个交易日')}
        disabledReason={day.next_date ? undefined : t('已是最近的交易日')}
        onClick={() => day.next_date && onGo(day.next_date)}
      />
      {mark && <ReasonChip chip={{ label: mark, tone: 'warn', title: t('该年的 A 股节假日表未收录：这一天按工作日当作交易日，可能是休市日。') }} />}
      {day.date !== current && (
        <Button size="sm" variant="ghost" onClick={() => onGo(current)}>{t('回到最近交易日')}</Button>
      )}
    </div>
  )
}

export default function BriefPage() {
  const [params, setParams] = useSearchParams()
  const raw = params.get('date')
  const explicit = raw && /^\d{4}-\d{2}-\d{2}$/.test(raw) ? raw : null
  const { demo, readOnlyReason } = useAppMode()
  const client = useQueryClient()
  const [busy, setBusy] = useState<BriefKind | null>(null)
  const query = useQuery({
    queryKey: briefsKey(explicit),
    queryFn: () => fetchBriefs(explicit),
    refetchInterval: (current) => pollInterval(current.state.data),
    // The day shown stays (and its date controls stay mounted, keeping focus) until the next one has loaded.
    placeholderData: keepPreviousData,
  })
  const day = query.data
  const loading = query.isPlaceholderData

  useEffect(() => {
    const jump = demoJump(query.isPlaceholderData ? undefined : day, explicit)
    if (jump) setParams({ date: jump }, { replace: true })
  }, [day, explicit, setParams, query.isPlaceholderData])

  // A date the person chose stays in the URL (going back to the latest day included), so nothing jumps away
  // from it. When the control used disappears on arrival (回到最近交易日), focus goes to the date itself.
  const moved = useRef(false)
  const go = (date: string) => {
    moved.current = true
    setParams({ date })
  }
  useEffect(() => {
    if (!moved.current || loading) return
    moved.current = false
    const active = document.activeElement
    if (!active || active === document.body) document.getElementById('brief-date')?.focus()
  }, [day?.date, loading])

  const run = async (kind: BriefKind) => {
    setBusy(kind)
    try {
      const result = await runBrief(kind)
      toast.success(result.accepted ? t('已开始生成，完成后在这里显示。') : result.message)
      await client.invalidateQueries({ queryKey: BRIEFS_KEY })
    } catch (exc) {
      toast.warn(getApiErrorMessage(exc))
      await client.invalidateQueries({ queryKey: BRIEFS_KEY })
    } finally {
      setBusy(null)
    }
  }

  // One column: the newest brief comes first, so that in the evening the day's result is not under the morning's.
  const stacked = useMediaQuery('(max-width: 1023px)')
  const kinds = stacked && day?.items.postmarket.brief ? [...KINDS].reverse() : KINDS
  const newest = day && !demo ? newestText(day) : null

  return (
    <Page className="gap-4 text-body text-fg">
      <h1 className="sr-only">{t('今日简报')}</h1>
      {day ? (
        <div className="flex flex-wrap items-center justify-between gap-x-6 gap-y-2">
          <DateControl day={day} loading={loading} onGo={go} />
          <p className="text-caption text-fg-3">
            {demo || day.mode === 'demo'
              ? <Badge tone="accent">{t('演示数据，只读')}</Badge>
              : !day.scheduler_alive && day.date === day.current_trading_date
                ? t('后台调度器未运行：简报只在后端运行期间自动生成。')
                : t('每个交易日 {pre} 盘前、{post} 盘后自动生成 · 刷新于 {time}', {
                  pre: day.items.premarket.time, post: day.items.postmarket.time, time: timeLabel(day.now, null, true),
                })}
          </p>
        </div>
      ) : !query.isError && <Skeleton w={240} h={28} />}

      {query.isError && !day && (
        <InlineAlert tone="warn" title={t('无法读取简报')} action={<Button size="sm" variant="secondary" onClick={() => void query.refetch()}>{t('重试')}</Button>}>
          {getApiErrorMessage(query.error)}
        </InlineAlert>
      )}

      {newest && (
        <InlineAlert tone="info" action={<Button size="sm" variant="secondary" onClick={() => go(day?.latest_date as string)}>{t('查看')}</Button>}>{newest}</InlineAlert>
      )}

      {day && day.date >= (day.latest_date ?? day.date) && <TodayBlock expected={day.rule_block} />}

      {day ? (
        <div className={cx('grid items-start gap-6 lg:grid-cols-2', loading && 'opacity-60')} aria-busy={loading || undefined}>
          {kinds.map((kind) => (
            <BriefColumn key={kind} item={day.items[kind]} demo={demo || day.mode === 'demo'} readOnlyReason={readOnlyReason}
                         busy={busy === kind} onRun={(which) => void run(which)} />
          ))}
        </div>
      ) : !query.isError && (
        <div className="grid items-start gap-6 lg:grid-cols-2">
          {KINDS.map((kind) => (
            <Panel key={kind} title={KIND_TITLE[kind]}>
              <div role="status" aria-label={t('正在加载')}><Skeleton lines={6} /></div>
            </Panel>
          ))}
        </div>
      )}
    </Page>
  )
}
