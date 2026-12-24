// The one sentence a finished experiment starts with, written from its test figures by fixed rules. It says which
// way the test went, never more than the figures carry. Pure TypeScript; node tests load it.

export interface TestFigures {
  /** 100 * (1 - model error / baseline error) on the test period; null when the baseline made no error. */
  improvement: number | null
  /** The same on the validation period. */
  validationImprovement: number | null
  /** Test predictions, over all stocks. */
  samples: number | null
  stocks: number
  /** Trading days each prediction looks ahead. */
  horizon: number | null
  target: string
  lookback: number | null
  synthetic: boolean
}

export interface Conclusion {
  text: string
  /** Why a better result still proves little; empty when nothing below applies. */
  thin: string[]
}

/** Under this many separate stretches of time, a small average difference is within ordinary luck. */
const ENOUGH_STRETCHES = 30
/** An advantage under this many percent is about nothing. */
const SMALL = 2

const percent = (value: number) => `${Math.abs(value).toFixed(1)}%` // exact-ok: a model's error, not money

/** What the model is measured against, in words. */
export function baselineName(target: string, lookback: number | null): string {
  if (target === 'forward_volatility') return `直接沿用最近${lookback ? ` ${lookback} 天` : ''}的波动`
  return target === 'forward_return' ? '直接猜平均值' : '简单基线'
}

/**
 * Predictions of neighbouring days share most of the days they look at, and stocks of one market move together:
 * what counts is how many separate stretches of `horizon` days the test period holds.
 */
export function separateStretches({ samples, stocks, horizon }: Pick<TestFigures, 'samples' | 'stocks' | 'horizon'>): number | null {
  if (!samples || !horizon) return null
  return Math.floor(samples / Math.max(1, stocks) / horizon) // exact-ok: a count of stretches
}

export function labConclusion(figures: TestFigures): Conclusion {
  const base = baselineName(figures.target, figures.lookback)
  const tail = figures.synthetic ? '这是合成的演示数据，只用来学习方法。' : ''
  const { improvement } = figures
  if (improvement === null || !Number.isFinite(improvement)) {
    return { text: `测试期没有可以比较的误差，不能判断模型有没有预测能力。${tail}`, thin: [] }
  }
  const rounded = percent(improvement)
  if (rounded === '0.0%') {
    return { text: `在没见过的数据上和${base}差不多，不能据此判断有预测能力。${tail}`, thin: [] }
  }
  if (improvement < 0) {
    return { text: `在没见过的数据上比${base}差 ${rounded}，不能据此判断有预测能力。${tail}`, thin: [] }
  }
  const stretches = separateStretches(figures)
  const thin = [
    stretches !== null && stretches < ENOUGH_STRETCHES ? `测试期只有约 ${stretches} 段互不重叠的预测期` : '',
    figures.validationImprovement !== null && figures.validationImprovement <= 0 ? '验证期并没有更好' : '',
    improvement < SMALL ? '差距很小' : '',
  ].filter(Boolean)
  const verdict = thin.length
    ? `但证据不足：${thin.join('，')}，还不能说明有预测能力。`
    : '这只是一段历史上的结果，换一段时间或换几只股票再看是否成立。'
  return { text: `在没见过的数据上比${base}好 ${rounded}，${verdict}${tail}`, thin }
}

/** What MAE is, with one of the figures on screen as the example. */
export function maeNote(target: string, example: number | null): string {
  const unit = target === 'forward_volatility' ? '年化波动率' : target === 'forward_return' ? '收益率' : '预测目标'
  // exact-ok: a model's error, not money
  const shown = example !== null && unit !== '预测目标' ? `例如 ${example.toFixed(4)} 就是平均差 ${(example * 100).toFixed(2)} 个百分点。` : ''
  return `MAE（平均绝对误差）是每次预测和实际${unit}之间差距的平均值，越小越准。${shown}`
}
