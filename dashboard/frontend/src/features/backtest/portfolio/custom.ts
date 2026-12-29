// One template is a complete function; the file stays editable without a code runner.
import { t } from '../../../lib/i18n.ts'

export const ROTATE = `def weights(closes, top=3, lookback=60):
    if len(closes) <= lookback:
        return None
    gain = closes.iloc[-1] / closes.iloc[-1 - lookback] - 1
    return {ticker: 1 / top for ticker in gain.nlargest(top).index}
`

export const DEFENSIVE = `def weights(closes, days=60, exposure=0.8):
    if len(closes) < days:
        return None
    last = closes.iloc[-1]
    trend = closes.tail(days).mean()
    part = exposure / len(closes.columns)
    return {ticker: part for ticker in closes.columns
            if last[ticker] > trend[ticker]}
`

export const EQUAL_RISK = `def weights(closes, days=40):
    if len(closes) <= days:
        return None
    vol = closes.tail(days + 1).pct_change().std()
    inverse = 1 / vol[vol > 0]
    if len(inverse) == 0:
        return {}
    return inverse / inverse.sum()
`

export function readParams(text: string): { params: Record<string, number>; problem?: string } {
  const params: Record<string, number> = {}
  const pairs = text.split(/[,，\n]/).map((pair) => pair.trim()).filter(Boolean)
  if (pairs.length > 32) return { params, problem: t('最多设置 32 个参数。') }
  for (const entry of pairs) {
    const match = /^([_\p{ID_Start}][_\p{ID_Continue}]*)\s*=\s*([+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?)$/u.exec(entry)
    // exact-ok: validate a numeric parameter typed in the editor
    if (!match || match[1].length > 64 || Math.abs(Number(match[2])) > 1e12 || !Number.isFinite(Number(match[2]))) return { params, problem: t('参数请按 top=3, lookback=60 的格式填写。') }
    const name = match[1]
    if (['closes', 'turnover', 'held'].includes(name)) return { params, problem: t('{name} 由回测提供，不能手填。', { name }) }
    if (Object.hasOwn(params, name)) return { params, problem: t('参数 {name} 重复了。', { name }) }
    Object.defineProperty(params, name, { value: Number(match[2]), enumerable: true }) // exact-ok: strategy parameters are numbers
  }
  return { params }
}
