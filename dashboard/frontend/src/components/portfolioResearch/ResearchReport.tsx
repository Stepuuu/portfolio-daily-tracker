import { useState } from 'react'
import { Link } from 'react-router-dom'
import { ExternalLink, Library, ListChecks } from 'lucide-react'
import { Badge, Button, Dialog, EmptyState, InlineAlert, Panel, Select, Tabs, cx, focusRing, numeric } from '@/components/ui'
import { stockHref } from '@/components/stock'
import { citedWeight, mentions, stamp, titleOf } from '@/features/portfolioResearch/model'
import { sourceLinks } from '@/features/reports/reader'
import { fmtPct } from '@/lib/format'
import { t } from '@/lib/i18n'
import type { Evidence, Holding, Kind, Point, Report, Role, Section } from '@/services/portfolioResearch'

const roleNames: Record<Role, string> = {
  summary: t('综合判断'), review: t('交叉复核'), industry: t('行业'), macro: t('宏观'), policy: t('政策'),
}
const kindNames: Record<Kind, string> = {
  fact: t('事实'), view: t('判断'), upside: t('机会'), risk: t('风险'), watch: t('跟踪'),
}
const order: Role[] = ['summary', 'review', 'industry', 'macro', 'policy']
const linkClass = cx('rounded-sm text-table text-accent hover:underline', focusRing)

function Sources({ items, onClose }: { items: Evidence[]; onClose: () => void }) {
  return (
    <Dialog open size="sheet" title={t('研判依据')} onClose={onClose} description={t('时间为北京时间，只有日期的资料沿用来源日期。')}>
      <ol className="divide-y divide-line [overflow-wrap:anywhere]">
        {items.map((item) => {
          const [source] = sourceLinks(item.url ? [item.url] : [])
          return (
            <li key={item.id} className="flex flex-col items-start gap-1.5 py-4 first:pt-0">
              <div className="flex flex-wrap items-baseline gap-x-2 text-caption text-fg-3">
                <span className={numeric}>{item.id}</span>
                <span>{item.source}</span>
                <span>{item.published_at ? stamp(item.published_at) : t('发布时间未知')}</span>
                {item.stale && <Badge tone="warn">{t('已过期')}</Badge>}
              </div>
              <h3 className="font-medium leading-6">{item.title}</h3>
              {item.text && item.title !== item.text && <p className="whitespace-pre-line text-table leading-6 text-fg-2">{item.text}</p>}
              {source && (
                <a className={cx(linkClass, 'inline-flex items-center gap-1 py-1')} target="_blank" rel="noopener noreferrer" href={source.href}>
                  {t('原文')} · {source.host} <ExternalLink size={13} aria-hidden />
                </a>
              )}
            </li>
          )
        })}
      </ol>
    </Dialog>
  )
}

function Findings({ points, holdings, sources, open }: {
  points: Point[]
  holdings: Holding[]
  sources: Map<string, Evidence>
  open: (items: Evidence[]) => void
}) {
  return (
    <ul className="divide-y divide-line [overflow-wrap:anywhere]">
      {points.map((point, index) => {
        const weight = citedWeight(point, holdings)
        const cited = point.evidence_ids.flatMap((id) => sources.get(id) ?? [])
        return (
          <li key={index} className="flex items-start gap-2.5 py-3 first:pt-0 last:pb-0">
            <span className={cx('mt-1 min-w-10 shrink-0 text-caption font-medium', point.kind === 'risk' ? 'text-warn' : 'text-fg-3')}>
              {kindNames[point.kind]}
            </span>
            <div className="min-w-0 flex-1">
              <p className="max-w-[72ch] whitespace-pre-line text-body leading-6">{point.text}</p>
              <div className="mt-1.5 flex flex-wrap items-center gap-x-3 gap-y-1 empty:hidden">
                {point.tickers.map((ticker) => <Link className={linkClass} key={ticker} to={stockHref(ticker)}>{holdings.find((item) => item.ticker === ticker)?.name || ticker}</Link>)}
                {weight !== null && <span className={cx('text-caption text-fg-3', numeric)}>
                  {t('所涉证券占比 {weight}', { weight: fmtPct(weight, { digits: 1 }) })}
                </span>}
                {cited.length > 0 && (
                  <button className={cx('inline-flex items-center gap-1 rounded-sm py-1 text-caption text-fg-2 hover:text-accent coarse:min-h-9', focusRing)}
                    type="button" onClick={() => open(cited)}>
                    <Library size={13} aria-hidden />{t('依据 {refs}', { refs: cited.map((item) => item.id).join(' · ') })}
                  </button>
                )}
              </div>
            </div>
          </li>
        )
      })}
    </ul>
  )
}

function title(section: Section, manual: boolean) {
  if (manual || section.status === 'fallback') {
    if (section.role === 'review') return t('核对要点')
    if (section.role === 'summary') return t('资料摘要')
  }
  return roleNames[section.role]
}

export function ResearchReport({ report, holdings }: { report: Report; holdings: Holding[] }) {
  const [ticker, setTicker] = useState('')
  const [tab, setTab] = useState('all')
  const [opened, setOpened] = useState<Evidence[] | null>(null)
  const sources = new Map(report.evidence.map((item) => [item.id, item]))
  const sections = order.flatMap((role) => report.sections.find((row) => row.role === role) ?? [])
  const filtered = sections.map((row) => ({ ...row,
    points: row.points.filter((point) => mentions(point, ticker) && (tab === 'all' || point.kind === tab)),
  }))
  const selected = filtered.filter((row) => row.points.length || (!ticker && tab === 'all'))
  const citedIds = new Set(filtered.flatMap((section) => section.points.flatMap((point) => point.evidence_ids)))
  const viewSources = report.evidence.filter((item) => citedIds.has(item.id) || mentions(item, ticker))
  const tabs = [
    { id: 'all', label: t('全部观点') },
    { id: 'risk', label: t('风险与反证') },
    { id: 'watch', label: t('后续跟踪') },
  ]
  return (
    <div className="flex min-w-0 flex-col gap-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className="text-table text-fg-3">{t('资料截至 {time}（北京时间）', { time: stamp(report.as_of) })}</span>
        <Button size="sm" icon={Library} disabled={!report.evidence.length} onClick={() => setOpened(report.evidence)}>
          {t('全部依据（{count}）', { count: report.evidence.length })}
        </Button>
      </div>
      {(report.status !== 'complete' || report.warnings.length > 0) && (
        <InlineAlert tone="warn" title={report.status === 'unavailable' ? t('本次没有可用资料') : t('资料与分析范围')}>
          {report.warnings.map((warning) => <p key={warning} className="[overflow-wrap:anywhere]">{warning}</p>)}
          {report.status === 'partial' && <p>{t('部分方向缺少资料或模型未完成，详见各节。')}</p>}
        </InlineAlert>
      )}
      <div className="flex min-w-0 flex-wrap items-center justify-between gap-2">
        <Tabs items={tabs} ariaLabel={t('按观点筛选')} value={tab} onChange={setTab} className="max-w-full max-sm:gap-4" />
        <Select className="max-w-full sm:w-60" aria-label={t('按标的筛选')} value={ticker} onChange={(event) => setTicker(event.target.value)}
          options={[{ value: '', label: t('全部研究标的') }, ...holdings.map((row) => ({
            value: row.ticker, label: titleOf(row) + ' · ' + row.ticker,
          }))]} />
      </div>
      {ticker && (
        <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-table">
          <span>{t('仅列出明确提及此标的的内容。')}</span>
          <Link className={linkClass} to={stockHref(ticker)}>{t('个股详情')}</Link>
          <Link className={linkClass} to={'/financials?ticker=' + encodeURIComponent(ticker)}>{t('财务报表')}</Link>
          <Button variant="ghost" size="sm" onClick={() => setTicker('')}>{t('清除筛选')}</Button>
        </div>
      )}
      <div className="grid min-w-0 items-start gap-4 lg:grid-cols-[minmax(0,1fr)_17rem]">
        <div className="flex min-w-0 flex-col gap-4">
          {!selected.length && <EmptyState title={t('没有符合条件的观点')} description={t('可查看原始资料或更换筛选条件。')} />}
          {selected.map((section) => (
            <Panel key={section.role} title={title(section, report.mode === 'manual')} description={section.reason}
              actions={section.status !== 'ok' && <Badge tone="warn">{section.status === 'fallback' ? t('本地整理') : t('缺少资料')}</Badge>}>
              <Findings points={section.points} holdings={holdings} sources={sources} open={setOpened} />
            </Panel>
          ))}
        </div>
        <div className="flex min-w-0 flex-col gap-4">
          <Panel title={t('研判时的持仓')} description={t('证券市值占比 · 点击筛选观点')}>
            <ul className="flex flex-col gap-1">
              {holdings.map((item) => (
                <li key={item.ticker}>
                  <button type="button" aria-pressed={item.ticker === ticker}
                    onClick={() => setTicker(item.ticker === ticker ? '' : item.ticker)}
                    className={cx('flex w-full items-baseline justify-between gap-2 rounded-md px-2 py-2 text-left text-table hover:bg-surface-2 aria-pressed:bg-accent/10 aria-pressed:text-accent', focusRing)}>
                    <span className="min-w-0 truncate" title={item.ticker}>{titleOf(item)}</span>
                    <span className={numeric}>{fmtPct(item.weight_pct, { digits: 1 })}</span>
                  </button>
                </li>
              ))}
            </ul>
          </Panel>
          {viewSources.length > 0 && (
            <Panel title={t('相关资料')} actions={<ListChecks size={16} aria-hidden className="text-fg-3" />}>
              <div className="flex flex-col items-start gap-3">
                {viewSources.slice(0, 5).map((item) => (
                  <button key={item.id} type="button" onClick={() => setOpened([item])}
                    className={cx('block max-w-full rounded-sm text-left text-table text-fg-2 hover:text-accent', focusRing)}>
                    <span className="block text-caption text-fg-3">{item.id} · {item.source}</span>
                    <span className="line-clamp-2 [overflow-wrap:anywhere]">{item.title || item.text}</span>
                  </button>
                ))}
                {viewSources.length > 5 && <Button size="sm" onClick={() => setOpened(viewSources)}>{t('查看 {count} 条资料', { count: viewSources.length })}</Button>}
              </div>
            </Panel>
          )}
        </div>
      </div>
      {opened && <Sources items={opened} onClose={() => setOpened(null)} />}
    </div>
  )
}
