// 成本: what trading took out of the result, and what is left when buying and selling is worse than assumed. Fees are known to the cent, what
// else a trade costs is a guess: so the run is made again without it and with more and less of it. 点差 and 冲击 follow the size of the order and
// stand beside the price; the slippage of older runs is a fixed rate inside it.
import { AlertTriangle } from 'lucide-react'
import { cx, numeric } from '@/components/ui'
import { spaced } from '@/features/backtest/bars3'
import { timesWord } from '@/features/backtest/form3'
import { comparedWith, costModelOf, received } from '@/features/backtest/result3'
import { fmtMoney, fmtPct } from '@/lib/format'
import type { RunResult3 } from '@/features/backtest/contract'
import { t, tc } from '@/lib/i18n'
import { EMPTY_WORDS, SIZE_SAYS } from '@/features/backtest/words3'
import { ReturnBars } from './Bars'
import { Alone, Pair, Part } from './parts'

const percent = (value: number) => fmtPct(value, { ratio: true, digits: 1 }) // exact-ok: a share read at a glance
const rate = (value: number) => fmtPct(value, { ratio: true, digits: 2, exact: true })

export function Costs({ result, checking }: { result: RunResult3; checking: boolean }) {
  const { costs, currency, core, settings, era } = result
  const money = (value: number) => fmtMoney(value, currency, { digits: 2, exact: true })
  const paid = costs.parts ?? []
  const most = Math.max(...paid.map(({ amount }) => amount), 0)
  const beside = received(result)
  const got = [{ name: tc('cost', '分红'), value: beside.dividends }, { name: t('分出的股票（按现金记账）'), value: beside.shares }, { name: t('闲钱的利息'), value: costs.interest }].filter(({ value }) => value > 0)
  const slippage = settings.find(({ key }) => key === 'slippage_pct')?.value
  const { model, times: own } = costModelOf(result)
  const size = model === 'size'
  const per = typeof slippage === 'number' && !size ? slippage : null
  const runs = costs.by_slippage
  // A method that only holds has nothing to be level with.
  const other = comparedWith(core)
  const hold = other && other.total_return !== null && other.total_return !== core.strategy.total_return ? { label: other.label, value: other.total_return } : null
  const said = hold && costs.break_even_text
  if (era === 'legacy') return <Alone>{t('旧记录里没有这一项。')}</Alone>
  if (core.strategy.closed_trades === 0 && costs.total === 0) return <Alone>{t('没有买卖，就没有成本。')}</Alone>
  const spent = (
    <Part
      title={t('钱花在哪里')} says={size ? SIZE_SAYS : undefined}
      note={costs.share_of_gross === null ? t('不算成本也没有赚钱，没有占比可说') : t('占不算成本时盈利的 {share}', { share: percent(costs.share_of_gross) })}
    >
      <table className={cx('w-full text-table', numeric)}>
        <caption className="sr-only">{t('钱花在哪里')}</caption>
        <tbody>
          {paid.map(({ key, label, amount }) => (
            <tr key={key} className="h-7 border-t border-line">
              <th scope="row" className="w-px whitespace-nowrap pr-4 text-left font-normal text-fg-2">{label}</th>
              <td aria-hidden className="align-middle"><span className="block h-1.5 rounded-sm bg-line-input/60" style={{ width: `${most ? (amount / most) * 100 : 0}%` }} /></td>
              <td className="w-px whitespace-nowrap pl-4 text-right text-fg">{money(amount)}</td>
            </tr>
          ))}
          <tr className="h-7 border-t border-line-input/60 font-medium text-fg"><th scope="row" colSpan={2} className="text-left font-medium">{t('一共')}</th><td className="text-right">{money(costs.total)}</td></tr>
        </tbody>
      </table>
      {got.length > 0 && (
        <p className={cx('text-table text-fg-2', numeric)}>{t('另外收到{list}，已经算在收益里。', { list: got.map(({ name, value }) => `${name} ${money(value)}`).join(t('、')) })}</p>
      )}
      {model === 'fixed' ? <p className="text-caption text-fg-3">{t('滑点是估计：成交价会比开盘价差多少。它已经算在每笔的成交价里。')}{costs.slippage_text && spaced(t('{text}。', { text: costs.slippage_text }))}</p>
        : <p className="text-caption text-fg-3">{size ? t('点差和冲击是估计，另外记在费用旁边，成交价就是当天真的有过的价格。') : t('这次没有算点差和冲击，真实的结果会差一些。')}</p>}
      {costs.notes?.map((note) => <p key={note} data-note="" className="flex gap-1.5 text-caption text-fg-2"><AlertTriangle size={12} aria-hidden className="mt-0.5 shrink-0 text-warn" />{note}</p>)}
    </Part>
  )
  // Without such a cost there is nothing to have more or less of.
  if (model === 'none' && !runs) return spent
  return (
    <Pair>
      {spent}
      <Part
        title={t('成交得更差会怎样')} note={hold ? t('竖线是{label}', { label: hold.label }) : undefined}
        says={size ? t('点差和冲击不计、一半和两倍，把同一次回测各重跑一遍。真实的代价事先不知道，这里看结果有多怕它。') : t('用别的滑点把同一次回测重跑一遍。真实的滑点事先不知道，这里看结果有多怕它。')}
      >
        {runs ? (
          <>
            <ReturnBars
              label={size ? t('代价不同时的收益') : t('不同滑点的收益')} hold={hold}
              bars={runs.map(({ times, total_return }) => ({
                // By size they are so many times the estimate, and this run is one of them; the fixed rate is counted from that of this run.
                key: String(times), value: total_return, own: times === (size ? own : 1),
                label: size ? timesWord(times) : times === 0 ? t('没有滑点') : times === 1 ? t('这次的滑点') : t('{times} 倍滑点', { times }), sub: per === null || times === 0 ? undefined : t('每边 {rate}', { rate: rate(per * times) }),
              }))}
            />
            {said && <p className="text-table text-fg-2">{said}</p>}
          </>
        ) : <p role={checking ? 'status' : undefined} className="text-table text-fg-3">{checking ? EMPTY_WORDS.slippageRunning : size ? t('没有按别的代价重跑过。') : t('没有用别的滑点重跑过。')}</p>}
      </Part>
    </Pair>
  )
}
