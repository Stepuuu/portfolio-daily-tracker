// The words more than one backtest page uses: the places, the state of a check, the verdict of a run, and what a page says while it has
// nothing to show. What the checks found is written by the service (`trust.title`, `checks[].text`) and shown as it is.
// Not one of these words promises more than was looked at: 没有发现问题 is as far as they go.
import { t } from '../../lib/i18n.ts'
import type { CheckId, Status, Trust } from './contract.ts'

export type PlaceId = 'run' | 'write' | 'data' | 'search' | 'runs'

/** The five places of 回测, in the order of the work. */
export const PLACES: { id: PlaceId; label: string; href: string }[] = [
  { id: 'run', label: t('测策略'), href: '/backtest' },
  { id: 'write', label: t('写策略'), href: '/backtest/write' },
  { id: 'data', label: t('看数据'), href: '/backtest/data' },
  { id: 'search', label: t('找参数'), href: '/backtest/search' },
  { id: 'runs', label: t('记录'), href: '/backtest/runs' },
]

export const STATUS_WORD: Record<Status, string> = {
  ok: t('没有发现问题'), warn: t('有疑问'), bad: t('不能用'), unknown: t('没有结论'), skipped: t('没有检查'), running: t('正在检查'),
}

/** What the costs that know the size of an order are, beside their setting and on the tab 成本. */
export const SIZE_SAYS = t('点差是买价和卖价之间的差，冲击是单子把价格推开的部分：股票越小、单子越大，付得越多。这是往高里估的；一笔超过 300 万时可能反而估低了。')

/** For a list of runs, where there is no room for the sentence; null: a record from before the checks. */
export const verdictWord = (verdict: Trust['verdict'] | null): string => (verdict === null ? t('没有检查过') : STATUS_WORD[verdict])

/** Checks a run must pass before its figures mean anything, in the order of the panel. */
export const CHECK_ORDER: CheckId[] = ['data', 'books', 'rules', 'lookahead', 'repeat', 'sample', 'out_of_sample', 'tries']

export type EmptyId = 'run' | 'write' | 'data' | 'dataClean' | 'noSecondSource' | 'runs' | 'runsFiltered' | 'compare' | 'log' | 'fewTrades' | 'slippageRunning'

/** One sentence each: what is missing, and what to do about it. */
export const EMPTY_WORDS: Record<EmptyId, string> = {
  run: t('输入代码或名称，选一个方法，点运行。'),
  write: t('还没有自己的策略。从模板复制一个开始。'),
  data: t('还没有存过行情。运行一次回测，或在这里下载。'),
  dataClean: t('没有发现问题。'),
  noSecondSource: t('没有第二来源，没法核对。'),
  runs: t('还没有保存过回测。'),
  runsFiltered: t('没有符合条件的记录。'),
  compare: t('在记录里勾选 2 到 5 次回测。'),
  log: t('策略没有写日志。用 print("…") 可以写一行。'),
  fewTrades: t('交易少于 10 笔，不做随机对照。'),
  slippageRunning: t('正在按不同的代价重跑。'),
}
