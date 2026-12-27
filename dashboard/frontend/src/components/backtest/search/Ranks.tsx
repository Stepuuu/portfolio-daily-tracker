// Did the order hold? Each setting is a dot: its place in the part that picks across, its place in the part that checks down. When picking is
// worth something the dots lie along the line; a cloud says that the first place was an accident.
import { cx, numeric } from '@/components/ui'
import type { Param } from '@/features/backtest/contract'
import { beating, carried, settingText, type FullStock, type SearchResult, type TriedRow } from '@/features/backtest/search3'
import { t } from '@/lib/i18n'

const SIZE = 200
const LEFT = 26
const BELOW = 22
const EDGE = 8

export function Ranks({ stock, result, params, selected, onSelect }: { stock: FullStock; result: SearchResult; params: Param[]; selected: TriedRow; onSelect: (row: TriedRow) => void }) {
  const { rows } = stock
  const found = carried(rows)
  const ahead = beating(rows)
  if (!found) return null
  const count = rows.length
  const x = (place: number) => LEFT + EDGE + ((place - 1) / (count - 1)) * (SIZE - 2 * EDGE)
  const y = (place: number) => EDGE + ((place - 1) / (count - 1)) * (SIZE - 2 * EDGE)
  const said = found.alike >= 0.6 ? t('两段的名次大致一样。') : found.alike >= 0.3 ? t('两段的名次只有一点像。') : t('训练期排得好，后面不见得好。')
  return (
    <section aria-label={t('两段的名次')} data-ranks={found.alike >= 0.6 ? 'held' : 'lost'} className="flex min-w-0 flex-wrap items-start gap-x-5 gap-y-2">
      <div className="w-[226px] shrink-0">
        <h3 className="mb-2 text-title text-fg">{t('两段的名次')}</h3>
        <svg width={LEFT + SIZE} height={SIZE + BELOW} role="img" aria-label={t('每组数在训练期和样本外的名次')} className={cx('block overflow-visible text-caption', numeric)}>
          <rect x={LEFT} y={0} width={SIZE} height={SIZE} rx={6} className="fill-surface stroke-line" />
          <line x1={x(1)} y1={y(1)} x2={x(count)} y2={y(count)} strokeDasharray="3 3" className="stroke-line-input/70" />
          {[1, count].map((place) => <text key={place} x={LEFT - 6} y={y(place) + 4} textAnchor="end" className="fill-fg-3">{place}</text>)}
          {[1, count].map((place) => <text key={place} x={x(place)} y={SIZE + 15} textAnchor="middle" className="fill-fg-3">{place}</text>)}
          <text x={LEFT + SIZE / 2} y={SIZE + 15} textAnchor="middle" className="fill-fg-3">{t('训练期第几')}</text>
          <text transform={`translate(${LEFT - 8} ${SIZE / 2}) rotate(-90)`} textAnchor="middle" className="fill-fg-3">{t('样本外第几')}</text>
          {[...rows].reverse().map((row) => (
            <circle
              key={row.train_rank} cx={x(row.train_rank)} cy={y(row.test_rank)} r={row === rows[0] || row === selected ? 5 : 3.5} onClick={() => onSelect(row)}
              className={cx('cursor-pointer', row === rows[0] ? 'fill-fg' : row === selected ? 'fill-accent' : 'fill-fg-3/50 hover:fill-fg-2')}
            >
              <title>{t('{setting}：训练期第 {first}，样本外第 {second}', { setting: settingText(result, row, params), first: row.train_rank, second: row.test_rank })}</title>
            </circle>
          ))}
        </svg>
      </div>
      <div className={cx('flex min-w-[12rem] flex-1 flex-col gap-1.5 text-table text-fg-2', numeric)}>
        <p className="font-medium text-fg">{said}</p>
        <p>{t('训练期前 {top} 名，到样本外的名次中间数是第 {place}（一共 {count} 组）。', { top: found.top, place: found.place, count: found.count })}</p>
        {ahead && <p>{ahead.ahead === 0 ? t('{of} 组里没有一组在样本外跑赢同样仓位。', { of: ahead.of }) : t('{of} 组里有 {ahead} 组在样本外跑赢了同样仓位。', ahead)}</p>}
      </div>
    </section>
  )
}
