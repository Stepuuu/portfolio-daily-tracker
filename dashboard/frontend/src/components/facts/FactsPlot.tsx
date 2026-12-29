// The picture of 买卖当时: the closing price with the owner's trades, the growth of revenue and the company's announcements on one time axis,
// and a line through all of them at the chosen trade. Filled is what was known that day, hollow and faded what came later, a ring in the
// accent colour what is open. No other colour: red and green mean gain and loss here, amber means a fault. The places come from
// features/facts/model.ts; the card under the picture says the same in words.
import { memo, useMemo, useRef, useState, type MouseEvent } from 'react'
import { ChartTip, ChartTipRow, Popover, ScrollBox, cx, dayLabel, focusRing, numeric, useCrosshair, useMediaQuery } from '@/components/ui'
import { MarkKey } from '@/components/market/PriceCandles'
import { crisp } from '@/lib/chart'
import { fmtNumber } from '@/lib/format'
import { t } from '@/lib/i18n'
import { currencyOf, tickerPriceDigits } from '@/features/market/format'
import { eventsNear, onDay, pictureOf, tradeNear, type EventMark, type Picture, type Prices, type Side, type TradeMark } from '@/features/facts/model'
import type { FactEvent, Timeline, Trade } from '@/features/facts/types'
import { nameOf, titleLang, tradeText, stampText } from '@/features/facts/words'
import { NoticeRow } from './lines'

const FILL: Record<Side, string> = { known: 'fill-fg-2 stroke-surface', later: 'fill-surface stroke-fg-3', same_day: 'fill-surface stroke-accent' }
const NUMBER: Record<Side, string> = { known: 'fill-surface', later: 'fill-fg-3', same_day: 'fill-accent' }

function Dot({ mark }: { mark: EventMark }) {
  return (
    <g data-side={mark.side}>
      <circle cx={mark.x} cy={mark.y} r={mark.r} strokeWidth={mark.side === 'later' ? 1.5 : 2} className={FILL[mark.side]} />
      {mark.items.length > 1 && <text x={mark.x} y={mark.y + 4} textAnchor="middle" className={NUMBER[mark.side]}>{mark.items.length}</text>}
    </g>
  )
}

function Triangle({ mark }: { mark: TradeMark }) {
  const [trade] = mark.trades
  if (mark.trades.length > 1) {
    return (
      <g data-trades={mark.trades.length}>
        <rect x={mark.x - 8} y={mark.y - 7} width={16} height={14} rx={3} className="fill-surface stroke-accent" />
        <text x={mark.x} y={mark.y + 4} fontSize={10} textAnchor="middle" className="fill-accent">{mark.trades.length}</text>
        {mark.trades.some((item) => item.side === 'buy') && <path d={`M${mark.x} ${mark.y + 8}l4 6h-8z`} className="fill-accent" />}
        {mark.trades.some((item) => item.side === 'sell') && <path d={`M${mark.x} ${mark.y - 8}l4 -6h-8z`} className="fill-accent" />}
      </g>
    )
  }
  const buy = trade.side === 'buy'
  const size = mark.chosen ? 1.25 : 1
  const shape = `M${mark.x} ${mark.y + (buy ? 6 : -6)}l${5 * size} ${(buy ? 9 : -9) * size}h${-10 * size}z`
  return (
    <path data-trades={1} data-chosen={mark.chosen || undefined} d={shape} strokeWidth={trade.estimated ? 1.5 : 2} style={{ paintOrder: 'stroke' }}
          className={trade.estimated ? 'fill-surface stroke-accent' : 'fill-accent stroke-surface'} />
  )
}

const UNIT = { CN: t('元'), HK: t('港元'), US: t('美元') }
const LANE = { growth: { name: t('收入增速'), small: t('年初至期末，同比') }, events: { name: t('公司大事'), small: t('数字是几条') } }

/** Everything but the day being read: it stays as it is while the pointer moves. */
const Drawing = memo(function Drawing({ picture, market, label }: { picture: Picture; market: Timeline['market']; label: string }) {
  const { left, plot, line, floor, veil, price } = picture
  const right = left + plot
  const values = (front: boolean) => picture.values.filter((value) => value.front === front).map((value) => (
    <text key={`${value.x}`} x={value.x} y={value.y} strokeWidth={3} style={{ paintOrder: 'stroke' }} className={cx('stroke-surface', value.proven ? 'fill-fg' : 'fill-fg-3')}>{value.text}</text>
  ))
  const later = (mark: EventMark) => mark.side === 'later'
  return (
    <svg role="img" aria-label={label} width={picture.width} height={picture.height} className={cx('block overflow-visible text-caption', numeric)}>
      {price.axis.map((tick) => <line key={tick.label} x1={left} x2={right} y1={crisp(tick.y)} y2={crisp(tick.y)} className="stroke-line" />)}
      {picture.rules.map((y) => <line key={y} x1={left} x2={right} y1={crisp(y)} y2={crisp(y)} className="stroke-line" />)}
      <path d={price.path} fill="none" strokeWidth={1.5} strokeLinejoin="round" className="stroke-fg-2" />
      {picture.steps.map((step) => (
        <g key={step.path}>
          <path d={step.path} fill="none" strokeWidth={step.proven ? 2 : 1.5} strokeDasharray={step.proven ? undefined : '4 3'} className={step.proven ? 'stroke-fg' : 'stroke-fg-3'} />
          {step.dot && <circle cx={step.dot.x} cy={step.dot.y} r={3.5} strokeWidth={1.5} className="fill-surface stroke-fg-3" />}
        </g>
      ))}
      {values(false)}
      {picture.events.filter(later).map((mark) => <Dot key={mark.items[0].event.id} mark={mark} />)}
      {picture.quiet && <text x={picture.quiet.x} y={picture.quiet.y} className="fill-fg-3">{t('这一年按标题没有认出重要公告')}</text>}
      {line !== null && veil !== null && (
        <>
          <rect x={veil} y={0} width={Math.max(0, picture.width - veil)} height={floor} opacity={0.62} className="fill-surface" />
          <line x1={line} x2={line} y1={4} y2={floor} strokeWidth={1.5} className="stroke-accent" />
        </>
      )}
      {values(true)}
      {picture.events.filter((mark) => !later(mark)).map((mark) => <Dot key={mark.items[0].event.id} mark={mark} />)}
      {[...picture.trades].sort((a, b) => (a.chosen === b.chosen ? 0 : a.chosen ? 1 : -1)).map((mark) => <Triangle key={mark.trades[0].id} mark={mark} />)}
      {price.axis.map((tick) => <text key={tick.label} x={right + 6} y={tick.y + 4} className="fill-fg-3">{tick.label}</text>)}
      {!picture.narrow && <><text x={0} y={15} className="fill-fg-2">{t('收盘价')}</text><text x={0} y={31} className="fill-fg-3">{UNIT[market]}</text></>}
      {picture.lanes.map(({ id, name, small }) => (picture.narrow
        ? <text key={id} x={name.x} y={name.y} strokeWidth={3} style={{ paintOrder: 'stroke' }} className="fill-fg-2 stroke-surface">{LANE[id].name}<tspan dx={10} className="fill-fg-3">{LANE[id].small}</tspan></text>
        : <g key={id}><text x={name.x} y={name.y} className="fill-fg-2">{LANE[id].name}</text><text x={small.x} y={small.y} className="fill-fg-3">{LANE[id].small}</text></g>))}
      {picture.ticks.map((tick) => <text key={tick.label} x={tick.x} y={tick.y} textAnchor={tick.anchor} className="fill-fg-3">{tick.label}</text>)}
    </svg>
  )
})

/** What every mark in the picture means; only those that are there. */
function Keys({ picture }: { picture: Picture }) {
  const has = (side: Side) => picture.events.some((mark) => mark.side === side)
  const dot = (side: Side, text: string) => (
    <li className="inline-flex items-center gap-1.5">
      <svg aria-hidden width={12} height={12} className="shrink-0"><circle cx={6} cy={6} r={side === 'known' ? 5 : 4.5} strokeWidth={side === 'known' ? 0 : 1.5} className={FILL[side]} /></svg>{text}
    </li>
  )
  const chosen = picture.line !== null
  const { placed } = picture
  if (!placed.length && !picture.events.length) return null
  return (
    <ul aria-label={t('标记')} className="flex flex-wrap gap-x-4 gap-y-1 text-caption text-fg-3">
      {placed.length > 0 && <li className="inline-flex items-center gap-1.5"><MarkKey kind="buy" />{t('买入')}</li>}
      {placed.length > 0 && <li className="inline-flex items-center gap-1.5"><MarkKey kind="sell" />{t('卖出')}</li>}
      {picture.trades.some((mark) => mark.trades.length > 1) && <li>{t('方框内为合并笔数，▲ 买入，▼ 卖出')}</li>}
      {placed.some((item) => item.trade.estimated) && <li className="inline-flex items-center gap-1.5"><MarkKey kind="buy" estimated />{t('由快照推算')}</li>}
      {picture.events.length > 0 && dot('known', chosen ? t('公告，那天已经公布') : t('公告'))}
      {picture.events.length > 0 && chosen && dot('later', t('后来才有'))}
      {has('same_day') && dot('same_day', t('先后不明'))}
    </ul>
  )
}

interface Opened { key: number; x: number; y: number; events: FactEvent[]; trades: Trade[] }

/** What lies under one mark: several trades to choose from, or the announcements near it. */
function MarkList({ opened, facts, onChoose, onClose }: { opened: Opened; facts: Timeline; onChoose: (trade: Trade) => void; onClose: () => void }) {
  const { trades, events } = opened
  return (
    <div className="absolute" style={{ left: opened.x, top: opened.y }}>
      <Popover key={opened.key} defaultOpen align="center" label={trades.length ? t('这里的几笔买卖') : t('这里的公告')} onOpenChange={(open) => { if (!open) onClose() }}
               trigger={<span aria-hidden className="block h-px w-px" />} className="max-w-[min(26rem,calc(100vw-16px))]">
        {(close) => (
          <ScrollBox label={trades.length ? t('这里的几笔买卖') : t('这里的公告')} className="max-h-72">
            {trades.length ? (
              <ul className="flex flex-col">
                {trades.map((trade) => (
                  <li key={trade.id}>
                    <button type="button" onClick={() => { close(); onChoose(trade) }}
                            className={cx('w-full rounded-md px-2 py-1.5 text-left text-table hover:bg-surface-2 coarse:py-3', numeric, focusRing)}>
                      {trade.day} {tradeText(trade, facts)} <span className="text-fg-3">{trade.account}</span>
                    </button>
                  </li>
                ))}
              </ul>
            ) : <ul className="divide-y divide-line">{events.map((event) => <NoticeRow key={event.id} item={event} market={facts.market} />)}</ul>}
          </ScrollBox>
        )}
      </Popover>
    </div>
  )
}

export interface FactsPlotProps {
  facts: Timeline
  prices: Prices
  trade: Trade | null
  /** The room for the picture, in pixels. */
  width: number
  long: boolean
  name: string
  onChoose: (trade: Trade) => void
}

/** The height before there is anything to draw, as most pictures have it, with what stands over them. */
export const plotHeight = (narrow: boolean) => (narrow ? 424 : 364)

export function FactsPlot({ facts, prices, trade, width, long, name, onChoose }: FactsPlotProps) {
  const phone = useMediaQuery('(max-width: 639px)')
  const picture = useMemo(() => pictureOf({ facts, prices, trade, width, long }), [facts, prices, trade, width, long])
  const [opened, setOpened] = useState<Opened | null>(null)
  const slider = useRef<HTMLDivElement>(null)
  const count = picture?.slots ?? 0
  const line = picture?.placed.find((item) => item.trade === trade)?.at ?? null
  const cross = useCrosshair({
    count, width: picture?.plot ?? 0, band: true, start: line,
    // The keyboard's Enter; a click looks at the place itself (below).
    onSelect: (slot) => {
      const mark = picture && tradeNear(picture, picture.x(slot), Infinity)
      if (mark) choose(mark)
    },
  })
  if (!picture) return <p className="py-8 text-center text-table text-fg-2">{t('日线不足两天，画不出走势。')}</p>

  const choose = (mark: TradeMark) => {
    if (mark.trades.length === 1) onChoose(mark.trades[0])
    else setOpened({ key: Date.now(), x: mark.x, y: mark.y + 10, events: [], trades: mark.trades })
  }
  const onClick = (event: MouseEvent<Element>) => {
    const area = event.currentTarget.getBoundingClientRect()
    const x = event.clientX - area.left + picture.left
    const y = event.clientY - area.top
    if (picture.band && y >= picture.band[0] && y <= picture.band[1]) {
      const events = eventsNear(picture, x)
      if (events.length) setOpened({ key: Date.now(), x, y: picture.band[1] - 4, events, trades: [] })
      return
    }
    const mark = tradeNear(picture, x)
    if (mark) choose(mark)
  }

  const read = cross.index ?? (phone ? line ?? picture.days.length - 1 : null)
  const dayOf = (slot: number) => picture.days[slot] ?? t('下一个交易日')
  const closeOf = (slot: number) => {
    const close = picture.price.closes[slot]
    return close === null || close === undefined ? null : fmtNumber(close, { digits: facts.kind === 'fund' ? 3 : tickerPriceDigits(facts.ticker, currencyOf(facts.ticker)) })
  }
  /** The day in words: its close, his trades and the announcements that were new on it. */
  const spoken = (slot: number) => {
    const { events, trades } = onDay(picture, slot)
    return [
      dayLabel(dayOf(slot)), t('收盘价 {price}', { price: closeOf(slot) ?? '—' }), ...trades.map((item) => tradeText(item, facts)),
      events.length > 0 && t('新公告：{list}', { list: events.map((event) => nameOf(event) + ' · ' + stampText(event.published, facts.market)).join(t('；')) }),
    ].filter(Boolean).join(t('，'))
  }
  const news = read === null ? [] : onDay(picture, read).events
  const labels = [...new Set(news.map((event) => event.label + ' · ' + stampText(event.published, facts.market)))].join(t('、'))
  const tip = read !== null && (
    <ChartTip x={picture.x(read)} plotWidth={picture.left + picture.plot} width={picture.width} date={dayOf(read)}
              footer={labels ? <span lang={titleLang(labels)}>{t('新公告：{list}', { list: labels })}</span> : undefined}>
      <ChartTipRow label={t('收盘价')} value={closeOf(read) ?? '—'} />
    </ChartTip>
  )
  const start = line ?? picture.days.length - 1
  return (
    <div className="flex min-w-0 flex-col gap-2">
      <Keys picture={picture} />
      <div className="min-w-0">
        {phone && tip}
        <div className="relative" style={{ height: picture.height }}>
          {!phone && tip}
          <Drawing picture={picture} market={facts.market}
                   label={t('{name}，{from} 至 {to}：收盘价、你的买卖和公布过的事。下面用文字写着同样的内容。', { name, from: picture.days[0], to: picture.days[picture.days.length - 1] })} />
          {cross.index !== null && (
            <svg aria-hidden className="pointer-events-none absolute inset-0" width={picture.width} height={picture.height}>
              <line x1={picture.x(cross.index)} x2={picture.x(cross.index)} y1={4} y2={picture.floor} className="stroke-fg-3" />
            </svg>
          )}
          <div className="absolute inset-y-0" style={{ left: picture.left, width: picture.plot }}>
            <div ref={slider} {...cross.bind} onClick={onClick} aria-label={t('一天一天地看，回车选最近的一笔买卖')} aria-valuetext={spoken(cross.index ?? start)} />
          </div>
          {opened && (
            <MarkList opened={opened} facts={facts} onChoose={onChoose} onClose={() => {
              setOpened(null)
              // Closed with the keyboard: the focus has nowhere else to go.
              if (document.activeElement === document.body) slider.current?.focus({ preventScroll: true })
            }} />
          )}
        </div>
      </div>
    </div>
  )
}
