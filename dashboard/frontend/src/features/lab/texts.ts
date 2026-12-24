// Texts the app wrote into the lab's records and into the question field, in the language of the page. They are kept in
// Chinese, whatever the language: with a result, with a run, in the draft of this browser. What a person, a model or an
// installed method wrote is not in these lists and is shown as it is. Pure TypeScript (node tests).
import { t, zh } from '../../lib/i18n.ts'

/**
 * The fixed texts of the calculation (dashboard/backtesting/research/__init__.py: its methods and what it says about a
 * result) and of the worker (core/lab_service.py). tests/lab.test.mjs compares them with those files.
 */
const OWN = new Set([
  zh('动量延续'),
  zh('用过去的趋势、波动和成交量预测未来区间收益，检验趋势是否延续。'),
  zh('短期反转'),
  zh('用短期涨跌和相对均线的偏离预测未来收益，检验是否存在反转。'),
  zh('波动预测'),
  zh('预测未来区间的年化实现波动，与近期波动延续基线比较。'),
  zh('验证集误差优于基线；仍需检查不同时间窗口。'),
  zh('验证集未优于简单基线；保留这一失败结果，先检查标签、特征和样本覆盖。'),
  zh('预测误差与策略表现分别评价；预测更准不保证扣费后的策略更好。'),
  zh('这是合成演示数据，仅用于学习方法和检查流程。'),
  zh('多次研究同一历史区间会反复使用测试集；再次运行不代表获得全新的独立样本外证据。'),
])

export function ownText(text: string): string {
  if (OWN.has(text)) return t(text)
  const agree = /^(\d+) 只股票里有 (\d+) 只的验证误差优于基线，各只表现不一致。$/.exec(text) // zh-ok: a stored text
  return agree ? t('{count} 只股票里有 {better} 只的验证误差优于基线，各只表现不一致。', { count: agree[1], better: agree[2] }) : text
}

/** By method. */
const QUESTIONS: Record<string, string> = {
  momentum: zh('近期价格动量能否改善未来收益预测？'),
  mean_reversion: zh('近期价格偏离均值后，是否更容易出现收益回归？'),
  volatility: zh('历史波动特征能否改善未来波动率预测？'),
}
const ANY_METHOD = zh('这个研究模板能否优于简单基线？')
/** Filled in by the form: these ones, and the first one of an earlier version. */
const FILLED_IN = [...Object.values(QUESTIONS), ANY_METHOD, zh('过去一段时间的价格动量，能否预测未来五个交易日的收益？')]
/** What the backend writes for a run that came without a question (core/lab_models.py). */
const WITHOUT_QUESTION = zh('研究股票特征是否具有样本外预测能力')

/** A question as the page shows it: one the app filled in is in the page's language, any other is what was typed. */
export const shownQuestion = (question: string): string =>
  (FILLED_IN.includes(question) || question === WITHOUT_QUESTION ? t(question) : question)

/** The question as the draft keeps it: the Chinese of one the app filled in. */
export const keptQuestion = (question: string): string => FILLED_IN.find((text) => t(text) === question) ?? question

/** The question the form fills in for a method. */
export const questionOf = (templateId: string): string => t(QUESTIONS[templateId] ?? ANY_METHOD)

/** The question after another method was chosen: one the app filled in follows the method, a typed one stays. */
export const questionFor = (question: string, templateId: string): string =>
  (FILLED_IN.includes(keptQuestion(question)) ? questionOf(templateId) : question)
