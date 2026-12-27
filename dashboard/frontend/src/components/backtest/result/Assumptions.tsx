// 假设与数据: everything the result rests on, in the order one would doubt it: what was set (and what nobody chose), what was looked at to
// believe it, the dividends and splits that were booked, and where the prices came from.
import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { ChevronRight } from 'lucide-react'
import { Button, cx, focusRing, numeric } from '@/components/ui'
import { fmtDateTime, fmtMoney, fmtNumber, fmtQty } from '@/lib/format'
import type { RunResult3, Setting, Trust } from '@/features/backtest/contract'
import type { Coverage } from '@/features/backtest/types'
import { codeOf } from '@/features/backtest/bars3'
import { coverageProblems } from '@/features/backtest/result'
import { providerText, settingGroups } from '@/features/backtest/result3'
import { STATUS_WORD } from '@/features/backtest/words3'
import { SELFCHECK_KEY, fetchSelfCheck } from '@/services/backtest'
import { t, tc } from '@/lib/i18n'
import { priceText } from '../shared/chartWords'
import { Dated } from '../shared/Dated'
import { useSpace } from '../shared/space'
import { StatusIcon } from '../shared/TrustPanel'
import type { Jump } from './jump'
import { CELL, Missing, Pair, Part, ROW, Table, Th } from './parts'

export function Assumptions({ result, jump }: { result: RunResult3; jump: Jump }) {
  return (
    <div className="flex min-w-0 flex-col gap-4">
      <Settings settings={asUsed(result)} slippage={result.costs.slippage_text ?? null} />
      <Caveats caveats={result.caveats} />
      <Pair wide>
        <Checks trust={result.trust} jump={jump} />
        <Events result={result} jump={jump} />
      </Pair>
      <Sources result={result} />
      <OwnCheck />
    </div>
  )
}

/** The settings with the index that is on the page. Asked for is the one with dividends; where there is none to be had, the run takes the one
 *  without, and the list must not name another one than the table above. */
export function asUsed({ settings, core }: Pick<RunResult3, 'settings' | 'core'>): Setting[] {
  const label = core?.index?.label
  return label ? settings.map((item) => (item.key === 'benchmark' && item.text !== label ? { ...item, text: label } : item)) : settings
}

/** What the program has checked of itself, on examples whose answers are known: once for each version, not for this run. */
function OwnCheck() {
  const { data } = useQuery({ queryKey: SELFCHECK_KEY, queryFn: ({ signal }) => fetchSelfCheck(signal), staleTime: 300_000, retry: false })
  // A version that has not been checked here yet says nothing about the run: there is nothing to do about it on this page.
  if (!data?.ran_at) return null
  const { engine_version: version, ran_at: at, items } = data
  return (
    <Part
      title={t('程序自己核对过什么')} says={t('用答案已知的例子核对回测程序本身，每个版本一次。它不说明这个策略好不好。')}
      note={t('版本 {version}，{at}', { version, at: fmtDateTime(at, { timeZone: 'Asia/Shanghai' }) })}
    >
      <ul data-own-check="" className="border-t border-line">
        {items.map(({ id, status, title, text }) => (
          <li key={id} className="flex items-start gap-2 border-b border-line py-2 text-table">
            <span className="mt-[3px]"><StatusIcon status={status} /></span>
            <p className="min-w-0 flex-1 text-fg-2"><span className="font-medium text-fg">{title}</span><span className="mx-1.5 text-fg-3">{STATUS_WORD[status]}</span>{text}</p>
          </li>
        ))}
      </ul>
    </Part>
  )
}

/** What the service has to say about this run: the warnings, which stand beside the figures too, then what it assumed. */
function Caveats({ caveats }: { caveats: RunResult3['caveats'] }) {
  if (!caveats?.length) return null
  const [first, rest] = [caveats.filter(({ level }) => level === 'warning'), caveats.filter(({ level }) => level !== 'warning')]
  return (
    <Part title={t('还要知道的')}>
      <ul data-caveats="" className="gap-x-10 border-t border-line text-table text-fg-2 xl:columns-2">
        {[...first, ...rest].map(({ code, level, text }) => (
          <li key={`${code}${text}`} className="flex break-inside-avoid items-start gap-2 border-b border-line py-1.5">
            <span className="mt-[3px]">{level === 'warning' ? <StatusIcon status="warn" /> : <span aria-hidden className="mx-[5px] mt-[5px] block h-1 w-1 rounded-full bg-fg-3" />}</span><span className="min-w-0">{text}</span>
          </li>
        ))}
      </ul>
    </Part>
  )
}

/** `slippage`: what the slippage came to in this run; on a cheap stock the least step of the price is more than the rate that was set. */
function Settings({ settings, slippage }: { settings: Setting[]; slippage: string | null }) {
  const own = settings.filter((item) => !item.default).length
  return (
    <Part title={t('这次用的设定')} note={t('自己选的 {own} 项，其余 {rest} 项是默认', { own, rest: settings.length - own })}>
      <div className="gap-x-10 sm:columns-2 xl:columns-3">
        {settingGroups(settings).map(({ id, title, items }) => (
          <div key={id} className="mb-4 break-inside-avoid">
            <h3 className="flex h-7 items-center text-caption text-fg-3">{title}</h3>
            <dl className={cx('text-table', numeric)}>
              {items.map((item) => (
                <div key={item.key} className="flex min-h-7 items-baseline justify-between gap-4 border-t border-line py-1">
                  <dt className="shrink-0 text-fg-2">{item.label}</dt>
                  <dd className={cx('min-w-0 text-right', item.default ? 'text-fg-2' : 'font-medium text-fg')}>{item.key === 'slippage_pct' && slippage ? slippage : item.text}{item.default && <span className="ml-1.5 text-caption text-fg-3">{t('默认')}</span>}</dd>
                </div>
              ))}
            </dl>
          </div>
        ))}
      </div>
    </Part>
  )
}

/** What each check looked at and found; its evidence opens under it. */
function Checks({ trust, jump }: { trust: Trust; jump: Jump }) {
  const [open, setOpen] = useState<string | null>(null)
  return (
    <Part title={t('做过的检查')}>
      <ul className="border-t border-line">
        {trust.checks.map(({ id, status, title, text, evidence }) => {
          const shown = open === id
          return (
            <li key={id} className="border-b border-line py-2">
              <div className="flex items-start gap-2 text-table">
                <span className="mt-[3px]"><StatusIcon status={status} /></span>
                <p className="min-w-0 flex-1 text-fg-2"><span className="font-medium text-fg">{title}</span><span className="mx-1.5 text-fg-3">{STATUS_WORD[status]}</span><Dated text={text} onDay={(day) => jump.days({ from: day, to: day, label: `${day} · ${title}` })} /></p>
                {evidence.length > 0 && (
                  <button type="button" aria-expanded={shown} onClick={() => setOpen(shown ? null : id)} className={cx('inline-flex shrink-0 items-center gap-0.5 rounded-sm text-fg-2 hover:text-fg', focusRing)}>
                    {t('{count} 条依据', { count: evidence.length })}<ChevronRight size={13} aria-hidden className={cx('transition-transform', shown && 'rotate-90')} />
                  </button>
                )}
              </div>
              {shown && (
                <ul className={cx('ml-[22px] mt-1.5 flex flex-col gap-1 text-caption text-fg-2', numeric)}>
                  {evidence.map((item, index) => <li key={index} className="flex gap-3">{item.date && <span className="shrink-0 text-fg-3">{item.date}</span>}<span className="min-w-0">{item.text}</span></li>)}
                </ul>
              )}
            </li>
          )
        })}
      </ul>
    </Part>
  )
}

/** Of a long list this many are shown at first. */
const EVENTS_SEEN = 12

function Events({ result: { events, currency, era }, jump }: { result: RunResult3; jump: Jump }) {
  const phone = useSpace() === 'phone'
  const [all, setAll] = useState(false)
  const shown = all || events.length <= EVENTS_SEEN + 3 ? events : events.slice(0, EVENTS_SEEN)
  const held = events.filter(({ shares_held }) => shares_held > 0).length
  const paid = !phone && events.some(({ paid_on }) => paid_on !== null)
  return (
    <Part title={t('分红和拆股')} says={t('除权那天价格会自己往下调，这不是亏。账上按当时拿着的股数记分红、加股数。')} note={events.length ? t('{count} 次，其中 {held} 次拿着股票', { count: events.length, held }) : undefined}>
      {!events.length ? <Missing>{era === 'legacy' ? t('旧记录里没有这一项。') : t('这段时间没有分红，也没有送股。')}</Missing> : (
        <>
        <Table label={t('分红和拆股')} head={<><Th left>{t('除权日')}</Th><Th left>{t('发生了什么')}</Th><Th>{t('当时拿着')}</Th><Th>{t('账上多了')}</Th>{paid && <Th>{t('到账日')}</Th>}</>} className="[&_td:nth-child(2)]:pl-4 [&_th:nth-child(2)]:pl-4">
          {shown.map((event) => (
            <tr key={`${event.date}${event.kind}`} onClick={() => jump.days({ from: event.date, to: event.date, label: `${event.date} · ${event.text}` })} className={cx(ROW, 'cursor-pointer hover:bg-surface-2')}>
              <td className="text-left"><button type="button" className={cx('rounded-sm text-fg', focusRing)}>{event.date}</button></td>
              <td title={t('除权前一天的收盘价乘以 {factor}，就是新的参考价', { factor: priceText(event.reference_factor ?? event.price_factor, 4) })} className="whitespace-normal text-left text-fg-2">{event.text}{event.child && <span className="ml-1.5 text-fg-3">{t('分出 {child}，按收到现金记账', { child: event.child })}</span>}</td>
              <td className={cx(CELL, 'text-fg-2')}>{event.shares_held ? fmtQty(event.shares_held) : '—'}</td>
              <td className={cx(CELL, 'text-fg')}>{[event.received ? fmtMoney(event.received, currency, { digits: 2, exact: true }) : '', event.shares_added ? t('{count} 股', { count: `${event.shares_added > 0 ? '+' : '−'}${fmtQty(Math.abs(event.shares_added))}` }) : ''].filter(Boolean).join(t('，')) || <span className="text-fg-3">—</span>}</td>
              {paid && <td className={cx(CELL, 'text-fg-2')}>{event.paid_on ?? '—'}</td>}
            </tr>
          ))}
        </Table>
        {shown.length < events.length && <Button size="sm" variant="ghost" className="mt-2" onClick={() => setAll(true)}>{t('列出全部 {count} 次', { count: events.length })}</Button>}
        </>
      )}
    </Part>
  )
}

function Sources({ result }: { result: RunResult3 }) {
  const phone = useSpace() === 'phone'
  const { manifest, facts, created_at } = result
  const coverage = manifest.coverage ?? []
  const said = [
    ...(manifest.engine_version ? [{ name: t('回测程序'), value: tc('version', '版本 {version}', { version: manifest.engine_version }) }] : []),
    ...(manifest.fee_schedule_version ? [{ name: t('费率表'), value: manifest.fee_schedule_version }] : []),
    ...(created_at ? [{ name: t('运行时间'), value: fmtDateTime(created_at, { timeZone: 'Asia/Shanghai' }) }] : []),
    ...(manifest.data_sha256 ? [{ name: t('行情指纹'), value: manifest.data_sha256.slice(0, 12) }] : []),
  ]
  if (!coverage.length && !said.length && !facts.source) return null
  return (
    <Part title={t('行情从哪里来')} says={t('行情指纹一样，就是同一份行情；行情、设定和代码都一样，再跑一次结果就一样。')}>
      {coverage.length > 0 ? (
        <Table label={t('行情从哪里来')} head={<><Th left>{t('代码')}</Th><Th left>{t('来源')}</Th><Th left>{t('从')}</Th><Th left>{tc('column', '到')}</Th>{!phone && <><Th>{t('天数')}</Th><Th left>{t('下载时间')}</Th><Th left>{tc('column', '提醒')}</Th></>}</>} className="[&_td:nth-child(n+2)]:pl-6 [&_th:nth-child(n+2)]:pl-6">
          {coverage.map((item) => <CoverageRow key={`${item.ticker}${item.adjust}`} item={item} phone={phone} />)}
        </Table>
      ) : facts.source ? <p className="text-table text-fg-2">{providerText(facts.source)}</p> : null}
      {phone && coverage.flatMap(coverageProblems).map((problem) => <p key={problem} className="text-table text-fg-2">{problem}</p>)}
      <dl className={cx('flex flex-wrap gap-x-8 gap-y-1 text-table', numeric)}>
        {said.map(({ name, value }) => <div key={name} className="flex gap-2"><dt className="text-fg-3">{name}</dt><dd className="text-fg-2">{value}</dd></div>)}
      </dl>
    </Part>
  )
}

function CoverageRow({ item, phone }: { item: Coverage; phone: boolean }) {
  const problems = coverageProblems(item)
  return (
    <tr className={ROW}>
      <td className="text-left text-fg" title={item.ticker}>{codeOf(item.ticker)}</td>
      <td className="text-left text-fg-2">{item.source ? providerText(item.source) : '—'}</td>
      <td className="text-left text-fg-2">{item.first ?? '—'}</td>
      <td className="text-left text-fg-2">{item.last ?? '—'}</td>
      {!phone && (
        <>
          <td className={cx(CELL, 'text-fg-2')}>{typeof item.rows === 'number' ? fmtNumber(item.rows, { digits: 0, exact: true }) : '—'}</td>
          <td className="text-left text-fg-2">{item.fetched_at ? fmtDateTime(item.fetched_at, { timeZone: 'Asia/Shanghai' }) : '—'}</td>
          <td className="w-full whitespace-normal text-left text-fg-2">{problems.length ? problems.join(t('；')) : '—'}</td>
        </>
      )}
    </tr>
  )
}
