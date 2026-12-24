import { useMemo, useState } from 'react'
import { Badge, DataTable, LongValue, Panel, cx, focusRing, numeric, useMediaQuery, type Column, type PanelFold } from '@/components/ui'
import { UNAVAILABLE, toneOf } from '@/lib/format'
import { t } from '@/lib/i18n'
import { tx } from '@/lib/i18nRich'
import { pnlTextClass } from '@/lib/pnlColor'
import { wanColumn } from '@/lib/trackerFormat'
import { dailyRecords, estimatedMonths, flowText, ratioText, returnOf, wholeMonth } from '@/features/performance/series'
import { monthText } from '@/features/performance/view'
import type { PerformancePayload, PerformancePoint } from '@/services/performance'

const signed = (text: string) => <span className={text === UNAVAILABLE ? 'text-fg-3' : pnlTextClass(toneOf(text))}>{text}</span>

/** Money in or out, a gap before the day, and the weekend a Friday's record was saved on. */
const note = (point: PerformancePoint): string =>
  [
    flowText(point.flow),
    point.sessions > 1 && t('含 {count} 个交易日', { count: point.sessions }),
    point.source_date !== point.date && t('记录保存于 {day}', { day: point.source_date.slice(5) }),
  ].filter(Boolean).join(' · ')

/** Every day of the period, by month; only the newest month is open at first. A day opens its holdings above. */
export function Records({ data, date, onDay, fold }: {
  data: PerformancePayload; date: string; onDay: (date: string) => void; fold?: PanelFold
}) {
  const phone = useMediaQuery('(max-width: 639px)')
  const rows = useMemo(() => dailyRecords(data), [data])
  // What the reader has opened or closed; everything else follows the rule. So the newest month can be closed too.
  const [chosen, setChosen] = useState<Record<string, boolean>>({})
  const newest = rows[0]?.date.slice(0, 7)
  const every = rows.length > 1 && rows.every((point) => point.estimated === true)
  const marked = useMemo(() => estimatedMonths(rows), [rows])
  const open = (month: string) => chosen[month] ?? month === newest

  // One unit per column: the full amounts, or on a phone 万 for all of them.
  const { value: assets, contributed, pnl } = useMemo(() => {
    const months = data.months.map((month) => month.pnl)
    return {
      value: wanColumn(rows.map((row) => row.value), !phone),
      contributed: wanColumn(rows.map((row) => row.contributed), !phone),
      pnl: wanColumn([...rows.map((row) => row.pnl), ...months], !phone),
    }
  }, [rows, data.months, phone])
  const columns: Column<PerformancePoint>[] = [
    {
      key: 'date', header: t('日期'),
      render: (point) => (
        <span className="flex items-center gap-2">
          <button
            type="button"
            aria-current={point.source_date === date || undefined}
            className={cx(
              'rounded-sm hover:text-accent hover:underline', numeric, focusRing,
              point.source_date === date ? 'font-medium text-accent' : 'text-fg',
            )}
            onClick={() => onDay(point.source_date)}
          >
            {phone ? point.date.slice(5) : point.date}
          </button>
          {!phone && !every && !marked.has(point.date.slice(0, 7)) && point.estimated && <Badge tone="warn">{t('估算')}</Badge>}
        </span>
      ),
    },
    { key: 'value', header: t('净资产'), numeric: true, hideUnder: 350, render: (point) => <LongValue value={assets(point.value)} plain /> },
    { key: 'contributed', header: t('累计净投入'), numeric: true, hideUnder: 760, render: (point) => <span className="text-fg-2">{contributed(point.contributed).text}</span> },
    { key: 'pnl', header: t('当日盈亏'), numeric: true, render: (point) => signed(pnl(point.pnl, { signed: true }).text) },
    { key: 'return', header: phone ? t('收益率') : t('当日收益率'), numeric: true, render: (point) => signed(ratioText(point.return)) },
    { key: 'index', header: t('区间累计'), numeric: true, hideUnder: 620, render: (point) => signed(ratioText(returnOf(point.index))) },
    { key: 'drawdown', header: t('回撤'), numeric: true, hideUnder: 700, render: (point) => <span className="text-fg-2">{ratioText(point.drawdown, false)}</span> },
    ...(rows.some(note) ? [{
      key: 'note', header: t('备注'), hideUnder: 900, render: (point: PerformancePoint) => <span className="text-fg-3">{note(point)}</span>,
    }] : []),
  ]
  const result = (month: string) => {
    if (!wholeMonth(month, data)) return undefined
    return data.months.find((item) => item.year === parseInt(month, 10) && item.month === parseInt(month.slice(5), 10))
  }
  if (!rows.length) return null
  return (
    <Panel
      title={t('每日记录')} description={[t('点一天，看那天的持仓'), every && t('每一天都含估算')].filter(Boolean).join(' · ')}
      padding="none" fold={fold}
    >
      <DataTable
        caption={t('每日记录')}
        density="compact"
        columns={columns}
        rows={rows}
        rowKey={(point) => point.source_date}
        onRowClick={(point) => onDay(point.source_date)}
        groupBy={{
          key: (point) => point.date.slice(0, 7),
          header: (month, list) => (phone ? month : (
            <>
              {monthText(month)}
              <span className="ml-2 font-normal text-fg-3">
                {tx('{count} 天', { count: list.length })}{!every && marked.has(month) && ` · ${t('每天都含估算')}`}
              </span>
            </>
          )),
          summary: (month) => {
            const found = result(month)
            return found ? { pnl: signed(pnl(found.pnl, { signed: true }).text), return: signed(ratioText(found.return)) } : {}
          },
          collapsed: (month) => !open(month),
          onToggle: (month) => setChosen({ ...chosen, [month]: !open(month) }),
        }}
      />
    </Panel>
  )
}
