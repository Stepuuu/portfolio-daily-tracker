import { useState } from "react";
import { BookOpen, Download } from "lucide-react";
import type { LabRun } from "@/services/lab";
import { UNAVAILABLE, axisNumber } from "@/lib/format";
import { ChartFrame, InlineAlert, ScrollBox, StatStrip, TimeSeries } from "@/components/ui";
import {
  baselineName,
  labConclusion,
  maeNote,
} from "@/features/lab/conclusion";
import { experimentText } from "@/features/lab/names";
import { ownText, shownQuestion } from "@/features/lab/texts";
import { Panel, buttonClass } from "./LabUi";
import { language, t } from '@/lib/i18n';

export const record = (value: unknown): Record<string, unknown> =>
  value && typeof value === "object" && !Array.isArray(value)
    ? (value as Record<string, unknown>)
    : {};
export const finite = (value: unknown): number | null =>
  typeof value === "number" && Number.isFinite(value) ? value : null;
const number = (value: unknown, digits = 4) =>
  finite(value) === null ? UNAVAILABLE : (value as number).toFixed(digits);
const strings = (value: unknown): string[] =>
  Array.isArray(value)
    ? value
        .map((x) =>
          typeof x === "string"
            ? x
            : String(record(x).message || record(x).description || ""),
        )
        .filter(Boolean)
    : [];
export function metric(
  run: LabRun,
  phase = "test",
  key = "model_mae",
): unknown {
  return record(record(run.result?.metrics)[phase])[key];
}

const MARKETS: Record<string, string> = { CN: t('A 股'), HK: t('港股'), US: t('美股') };
const methodNotes: Array<[string, string]> = [
  [
    "Research only:",
    t('模拟采用可分割的多头仓位，未模拟整手、涨跌停排队、融资和券商成交。'),
  ],
  [
    "Close-based labels",
    t('收盘价标签用于预测；仓位在下一开盘价调整，标签收益不同于实际执行收益。'),
  ],
  [
    "Overlapping forward labels",
    t('相邻预测标签可能重叠，误差只作描述，不能直接当作统计显著性。'),
  ],
  [
    "The final test interval",
    t('测试集只有在不用于选择新方案时，才保持独立评价的意义。'),
  ],
  ["Final positions", t('期末按收盘价估值，未假设强制卖出及其退出费用。')],
  [
    "Historical adjustments",
    t('复权修订和当前股票池可能带来偏差；本次输入版本已保留。'),
  ],
  [
    "Aggregate is an equal-weight",
    t('多股票曲线为共同测试日期的等权比较，未完整模拟跨股票调仓成本。'),
  ],
];
function warningLabel(warning: string): string {
  const note = methodNotes.find(([prefix]) => warning.startsWith(prefix));
  if (note) return note[1];
  const mixed = /^Mixed markets: ([A-Z, ]+)\./.exec(warning);
  if (mixed) {
    const names = mixed[1].split(", ").map((code) => MARKETS[code] ?? code);
    return t('数据里混有 {list}：交易日、费用和币种不同，合并曲线只用它们都有交易的日子。', { list: names.join(t('、')) });
  }
  return ownText(warning)
    .replace("missing OHLCV ratio", t('行情字段缺失比例'))
    .replace("zero-volume ratio", t('零成交量比例'))
    .replace("large calendar gap:", t('最大数据日期间隔：'))
    .replace(/ days$/, t(' 天'));
}
const dataWarning = (warning: string) =>
  !methodNotes.some(([prefix]) => warning.startsWith(prefix)) &&
  // zh-ok: the warnings as they are stored
  /^Mixed markets|synthetic|missing|zero-volume|calendar gap|合成|缺失|数据异常/i.test(
    warning,
  );

/** Words that also stand inside a sentence, on their own. */
const sentence = (text: string) => text.charAt(0).toUpperCase() + text.slice(1);

/** A model's error for a Stat: four places, or null for 不可用. */
const shown = (value: unknown) =>
  finite(value) === null ? null : number(value);

/** What the experiment predicted, for results made before the target was recorded too. */
export function resultTarget(run: LabRun): string {
  const config = record(record(run.result?.manifest).config);
  if (typeof config.target === "string") return config.target;
  const template = String(run.result?.template || run.request.template_id);
  if (template === "volatility") return "forward_volatility";
  return ["momentum", "mean_reversion"].includes(template)
    ? "forward_return"
    : template;
}

/** The two net-value lines of the test period; null when there are not two days to join. */
export function netValues(equity: unknown) {
  const rows = (Array.isArray(equity) ? equity.map(record) : []).filter(
    (row) => typeof row.date === "string",
  );
  if (rows.length < 2) return null;
  const line = (key: "strategy" | "benchmark") => ({
    values: rows.map((row) => finite(row[key])),
    text: rows.map((row) =>
      finite(row[key]) === null ? null : number(row[key]),
    ),
  });
  return {
    dates: rows.map((row) => String(row.date).slice(0, 10)),
    strategy: line("strategy"),
    benchmark: line("benchmark"),
  };
}

function comparisonProtocol(run: LabRun): string {
  const manifest = record(run.result?.manifest),
    config = record(manifest.config);
  const target = resultTarget(run);
  return JSON.stringify([
    manifest.input_hash ||
      record(run.result?.dataset).id ||
      run.request.dataset_id,
    target,
    config.horizon ?? run.request.params.horizon,
    config.train_fraction ?? run.request.params.train_ratio,
    config.validation_fraction ?? run.request.params.validation_ratio,
  ]);
}

export function ResultComparison({ runs }: { runs: LabRun[] }) {
  if (runs.length < 2) return null;
  const first = runs[0];
  const comparable = runs.every(
    (r) => comparisonProtocol(r) === comparisonProtocol(first),
  );
  return (
    <Panel
      title={t('实验比较')}
      detail={
        comparable
          ? t('相同数据版本、预测目标和时间划分。使用验证集比较方案，最终测试仅用于评价。')
          : t('这些实验的数据、预测目标、预测期或时间划分不同，结果不宜直接排名。')
      }
    >
      <ScrollBox label={t('实验比较，可左右滚动')}>
        <table className="w-full whitespace-nowrap text-left text-table">
          <thead className="text-caption text-fg-3">
            <tr>
              <th className="pb-3 pr-5">{t('研究')}</th>
              <th className="pb-3 pr-5">{t('验证 MAE')}</th>
              <th className="pb-3 pr-5">{t('测试 MAE')}</th>
              <th className="pb-3">{t('测试相对基线改善')}</th>
            </tr>
          </thead>
          <tbody>
            {runs.map((run) => (
              <tr key={run.id} className="border-t border-line">
                <td
                  className="max-w-64 truncate py-3 pr-5"
                  title={shownQuestion(run.request.objective)}
                >
                  {shownQuestion(run.request.objective)}
                </td>
                <td className="pr-5 tabular-nums">
                  {number(metric(run, "validation"))}
                </td>
                <td className="pr-5 tabular-nums">{number(metric(run))}</td>
                <td className="tabular-nums">
                  {number(metric(run, "test", "improvement_pct"), 2)}%
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </ScrollBox>
    </Panel>
  );
}

export default function LabResult({ run }: { run: LabRun }) {
  const [showMethod, setShowMethod] = useState(false);
  const result = run.result || {};
  const metrics = record(result.metrics);
  const test = record(metrics.test),
    validation = record(metrics.validation);
  const manifest = record(result.manifest);
  const config = record(manifest.config);
  const target = resultTarget(run);
  const conclusion = labConclusion({
    improvement: finite(test.improvement_pct),
    validationImprovement: finite(validation.improvement_pct),
    samples: finite(test.samples),
    stocks: Array.isArray(manifest.symbols) ? manifest.symbols.length : 1,
    horizon: finite(config.horizon ?? run.request.params.horizon),
    lookback: finite(config.lookback ?? run.request.params.lookback),
    target,
    synthetic: record(result.dataset).synthetic === true,
  });
  const curve = netValues(result.equity);
  const warnings = strings(result.warnings);
  const dataWarnings = warnings.filter(dataWarning);
  const assumptions = warnings.filter((warning) => !dataWarning(warning));
  const lessons = strings(result.lessons);
  const review = record(result.agent_review);
  const reviewText = ["summary", "assessment", "conclusion", "analysis"]
    .map((k) => review[k])
    .find((v) => typeof v === "string");
  const evidence = Array.isArray(review.evidence)
    ? review.evidence.map(record)
    : [];
  const limitations = strings(review.limitations);
  const experiments = Array.isArray(result.experiments)
    ? result.experiments.map(record)
    : [];
  return (
    <div className="space-y-4">
      <Panel
        title={t('最终评估')}
        detail={t('参数选定并冻结后才查看测试集。一次好结果，需要跨时间和市场继续验证。')}
        action={
          <a
            href={`/api/lab/runs/${encodeURIComponent(run.id)}/export`}
            download
            className={buttonClass}
          >
            <Download size={14} />
            {t('导出完整研究')}
          </a>
        }
      >
        <div className="flex min-w-0 flex-col gap-4">
          <p data-lab-conclusion="" className="text-title text-fg">
            {conclusion.text}
          </p>
          <StatStrip
            ariaLabel={t('误差')}
            items={[
              {
                label: t('测试误差 MAE'),
                value: shown(test.model_mae),
                note: t('没见过的数据'),
              },
              {
                label: t('基线测试误差'),
                value: shown(test.baseline_mae),
                note: sentence(baselineName(target, finite(config.lookback))),
              },
              {
                label: t('相对基线改善'),
                value:
                  finite(test.improvement_pct) === null
                    ? null
                    : `${number(test.improvement_pct, 2)}%`,
                note: t('负值表示不及基线'),
              },
              {
                label: t('验证误差 MAE'),
                value: shown(validation.model_mae),
                note: t('用来选方案'),
              },
            ]}
          />
          {dataWarnings.length > 0 && (
            <InlineAlert tone="warn">
              {dataWarnings.map((w, i) => (
                <p key={i}>{warningLabel(w)}</p>
              ))}
            </InlineAlert>
          )}
          <p className="text-table text-fg-3">
            {t('{note}验证样本 {validation} 个，测试样本 {test} 个。', {
              note: maeNote(target, finite(test.model_mae)),
              validation: finite(validation.samples) ?? UNAVAILABLE,
              test: finite(test.samples) ?? UNAVAILABLE,
            })}
          </p>
        </div>
      </Panel>
      {curve && (
        <ChartFrame
          title={t('测试期净值与基准')}
          legend={[
            {
              id: "strategy",
              label: t('策略（含成本）'),
              value: curve.strategy.text.at(-1) ?? undefined,
              tone: "own",
            },
            {
              id: "benchmark",
              label: t('基准（一直持有）'),
              value: curve.benchmark.text.at(-1) ?? undefined,
              tone: "benchmark",
            },
          ]}
          caption={t('粗略模拟：不含整手、T+1、涨跌停和印花税。两条线都从 1 开始。')}
          readoutFigures={2}
        >
          <TimeSeries
            label={t('测试期策略与基准净值曲线')}
            dates={curve.dates}
            lines={[
              {
                id: "strategy",
                label: t('策略（含成本）'),
                tone: "own",
                values: curve.strategy.values,
                display: curve.strategy.text,
              },
              {
                id: "benchmark",
                label: t('基准（一直持有）'),
                tone: "benchmark",
                values: curve.benchmark.values,
                display: curve.benchmark.text,
              },
            ]}
            baseline={{ value: 1, label: t('起点') }}
            formatAxis={axisNumber}
          />
        </ChartFrame>
      )}
      <Panel
        title={t('理解这次研究')}
        action={<BookOpen size={18} className="text-fg-3" aria-hidden />}
      >
        <div className="space-y-3 text-body leading-7 text-fg-2">
          {typeof reviewText === "string" && (
            <p className="whitespace-pre-wrap break-words">{reviewText}</p>
          )}
          {evidence.map((entry, i) => (
            <div key={i} className="border-l-2 border-accent/30 pl-3">
              <p className="break-words">{String(entry.observation || "")}</p>
              <p className="break-all tabular-nums text-caption text-fg-3">
                {t('证据实验：{id}', { id: String(entry.experiment_id || "") })}
              </p>
            </div>
          ))}
          {limitations.map((text, i) => (
            <p key={`limit-${i}`} className="text-caption text-warn">
              {text}
            </p>
          ))}
          {lessons.map((lesson, i) => (
            <p key={i}>{ownText(lesson)}</p>
          ))}
          {!lessons.length && !reviewText && (
            <p>
              {t('MAE 衡量预测与真实值之间的平均绝对差距。请把模型与简单基线放在同一数据和时间区间内比较，并关注测试集上改善是否仍然成立。')}
            </p>
          )}
          <p className="text-caption text-fg-3">
            {t('预测准确度与交易收益是两个问题。换手、费用、持仓约束和行情质量都会改变实际效果。')}
          </p>
        </div>
      </Panel>
      {assumptions.length > 0 && (
        <details className="rounded-lg border border-line bg-surface p-4 sm:p-5">
          <summary className="cursor-pointer text-body font-medium text-fg">
            {t('方法假设与限制 · {count} 项', { count: assumptions.length })}
            <span className="mt-2 block text-caption font-normal leading-6 text-fg-3">
              {t('查看成交假设、标签依赖和样本偏差，理解模拟结果的适用范围。')}
            </span>
          </summary>
          <div className="mt-4 space-y-4 border-t border-line pt-4">
            {assumptions.map((warning, index) => (
              <div key={index}>
                <p className="text-caption leading-6 text-fg-2">
                  {warningLabel(warning)}
                </p>
                {/* In English the note and the original say the same. */}
                {language() === "zh" && warningLabel(warning) !== warning && (
                  <p className="mt-1 text-caption leading-5 text-fg-3">
                    {warning}
                  </p>
                )}
              </div>
            ))}
          </div>
        </details>
      )}
      {experiments.length > 0 && (
        <Panel
          title={t('候选实验')}
          detail={t('自动研究通过验证集反馈改进方案，测试结果不会反馈到本轮调参。')}
        >
          <ScrollBox label={t('候选实验，可左右滚动')}>
            <table className="w-full whitespace-nowrap text-left text-table">
              <thead className="text-caption text-fg-3">
                <tr>
                  <th className="pb-3 pr-4">{t('实验')}</th>
                  <th className="pb-3 pr-4">{t('设定')}</th>
                  <th className="pb-3 pr-4">{t('验证 MAE')}</th>
                  <th className="pb-3">{t('状态')}</th>
                </tr>
              </thead>
              <tbody>
                {experiments.map((e, i) => {
                  const spec = record(e.spec),
                    val = record(record(record(e.result).metrics).validation);
                  return (
                    <tr
                      key={String(e.id || i)}
                      className="border-t border-line"
                    >
                      <td className="py-3 pr-4">
                        {i + 1}
                        {e.id === result.selected_experiment && (
                          <span className="ml-2 text-caption text-accent">
                            {t('已选定')}
                          </span>
                        )}
                      </td>
                      <td className="pr-4">
                        {experimentText(spec)}
                      </td>
                      <td className="tabular-nums pr-4">
                        {number(val.model_mae)}
                      </td>
                      <td
                        title={String(e.error || "")}
                        className="text-caption text-fg-3"
                      >
                        {e.status === "completed"
                          ? t('完成')
                          : String(e.error || t('失败'))}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </ScrollBox>
        </Panel>
      )}
      <Panel
        title={t('数据与方法')}
        detail={t('保留本次输入和方法记录，便于复查与复现。')}
      >
        <dl className="grid gap-3 text-caption sm:grid-cols-2">
          <div>
            <dt className="text-fg-3">{t('数据来源')}</dt>
            <dd className="mt-1 break-words text-fg-2">
              {String(
                manifest.data_source || record(result.dataset).source || UNAVAILABLE,
              )}
            </dd>
          </div>
          <div>
            <dt className="text-fg-3">{t('算法版本')}</dt>
            <dd className="mt-1 break-words tabular-nums">
              {String(manifest.algorithm_version || UNAVAILABLE)}
            </dd>
          </div>
          <div className="sm:col-span-2">
            <dt className="text-fg-3">{t('数据指纹')}</dt>
            <dd className="mt-1 break-all tabular-nums text-fg-3">
              {String(
                manifest.input_hash || record(result.dataset).hash || UNAVAILABLE,
              )}
            </dd>
          </div>
        </dl>
        <button
          className={`${buttonClass} mt-4`}
          aria-expanded={showMethod}
          onClick={() => setShowMethod(!showMethod)}
        >
          {showMethod ? t('收起方法配置') : t('查看方法配置')}
        </button>
        {showMethod && (
          <ScrollBox label={t('方法配置，可滚动')} className="mt-3 max-h-80 rounded-lg bg-bg p-3">
            <pre className="w-fit text-caption leading-6 text-fg-3">
              {JSON.stringify(manifest.config || run.request.params, null, 2)}
            </pre>
          </ScrollBox>
        )}
      </Panel>
    </div>
  );
}
