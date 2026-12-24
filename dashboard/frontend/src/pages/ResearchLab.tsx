import { useEffect, useRef, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useSearchParams } from "react-router-dom";
import {
  ArrowRight,
  Check,
  Database,
  History,
  Loader2,
  Play,
  RefreshCw,
  Settings2,
  Square,
} from "lucide-react";
import {
  defaultParams,
  isActiveRun,
  isBuiltinTemplate,
  templateParams,
  type JsonValue,
  labService,
  type LabDataset,
  type LabRequest,
  type LabRun,
} from "@/services/lab";
import { getApiErrorMessage } from "@/services/api";
import { templateName } from "@/features/lab/names";
import {
  keptQuestion,
  ownText,
  questionFor,
  questionOf,
  shownQuestion,
} from "@/features/lab/texts";
import { Page, PageHeader, ScrollBox, cx } from "@/components/ui";
import LabConnections from "@/components/lab/LabConnections";
import LabParameters from "@/components/lab/LabParameters";
import DataImport from "@/components/lab/LabDataImport";
import Schedules from "@/components/lab/LabSchedules";
import LabResult, {
  ResultComparison,
  record,
} from "@/components/lab/LabResult";
import {
  buttonClass,
  dateTime,
  Failure,
  Field,
  Input,
  Loading,
  Panel,
  primaryClass,
  Select,
  Status,
  Textarea,
} from "@/components/lab/LabUi";
import { language, t, tc } from '@/lib/i18n';
import { tx } from '@/lib/i18nRich';

const STORAGE = "portfolio-research-draft-v1";
const newDraft = (): LabRequest => ({
  mode: "manual",
  objective: questionOf("momentum"),
  dataset_id: "",
  template_id: "momentum",
  params: { ...defaultParams },
  max_experiments: 3,
  timeout_seconds: 600,
});
function loadDraft(): LabRequest {
  try {
    const value = JSON.parse(localStorage.getItem(STORAGE) || "null");
    if (
      value &&
      ["manual", "agent"].includes(value.mode) &&
      typeof value.objective === "string"
    ) {
      const { client_request_id: _request, ...saved } = value;
      return {
        ...newDraft(),
        ...saved,
        objective: shownQuestion(value.objective),
        params: isBuiltinTemplate(saved.template_id)
          ? { ...defaultParams, ...saved.params }
          : saved.params || {},
      };
    }
  } catch {
    /* A blocked or corrupt browser store must not prevent research. */
  }
  return newDraft();
}
function datasetParams(
  dataset: LabDataset,
  params: LabRequest["params"],
): LabRequest["params"] {
  const markets = dataset.symbols.map((symbol) =>
    /^(?:(?:SHA|SHE|SH|SZ):?)?\d{6}(?:\.(?:SH|SZ))?$/.test(symbol)
      ? "a_share"
      : /^HKG:|^\d{4,5}(?:\.HK)?$/.test(symbol)
        ? "hk"
        : "us",
  );
  return {
    ...params,
    ...(Object.prototype.hasOwnProperty.call(params, "market")
      ? {
          market: markets.every((m) => m === markets[0])
            ? (markets[0] as LabRequest["params"]["market"])
            : params.market,
        }
      : {}),
    ...(Object.prototype.hasOwnProperty.call(params, "adjustment")
      ? { adjustment: dataset.adjustment || params.adjustment }
      : {}),
  };
}
const stages: Record<string, string> = {
  queued: t('等待执行'),
  started: t('开始研究'),
  planning: t('规划研究'),
  planned: t('方案已生成'),
  experiment: t('执行实验'),
  evaluated: t('检查验证结果'),
  reviewing: t('分析验证反馈'),
  frozen: t('冻结方案'),
  reporting: t('解释测试结果'),
  reported: t('整理报告'),
  completed: t('研究完成'),
  failed: t('研究失败'),
  cancelled: t('已取消'),
};

type View = "work" | "history" | "learn" | "connections";
const VIEWS: { id: View; label: string }[] = [
  { id: "work", label: t('研究实验') },
  { id: "history", label: t('实验记录') },
  { id: "learn", label: t('方法与学习') },
  { id: "connections", label: t('接入与安排') },
];

/** How far a run is: its experiments, its model calls, and whether the choice is made. */
function progressText({ request, progress }: LabRun): string {
  if (!progress) return "";
  const { experiments_completed: count, model_calls: calls, max_model_calls: most } = progress;
  return [
    t('已完成 {count} 个实验', { count }),
    request.mode === "manual"
      ? t('无需模型调用')
      : most
        ? t('模型调用 {calls} / {most}', { calls, most })
        : t('模型调用 {calls}', { calls }),
    progress.frozen ? t('方案已冻结') : "",
  ]
    .filter(Boolean)
    .join(" · ");
}

export default function ResearchLab() {
  const client = useQueryClient();
  const [search, setSearch] = useSearchParams();
  const selectedId = search.get("run") || "";
  const [draft, setDraft] = useState<LabRequest>(loadDraft);
  const [view, setView] = useState<View>("work");
  const [showData, setShowData] = useState(false),
    [advanced, setAdvanced] = useState(false);
  const [error, setError] = useState(""),
    [notice, setNotice] = useState(""),
    [storageWarning, setStorageWarning] = useState(false),
    [busy, setBusy] = useState(false);
  const [compared, setCompared] = useState<LabRun[]>([]);
  const submissionKey = useRef<{ payload: string; key: string } | null>(null);
  const templates = useQuery({
    queryKey: ["lab-templates"],
    queryFn: labService.templates,
  });
  const datasets = useQuery({
    queryKey: ["lab-datasets"],
    queryFn: labService.datasets,
  });
  const connections = useQuery({
    queryKey: ["lab-connections"],
    queryFn: labService.connections,
  });
  const runs = useQuery({
    queryKey: ["lab-runs"],
    queryFn: labService.runs,
    refetchInterval: 5000,
  });
  const selected = useQuery({
    queryKey: ["lab-run", selectedId],
    queryFn: () => labService.run(selectedId),
    enabled: !!selectedId,
    refetchInterval: (q) =>
      isActiveRun(q.state.data) || q.state.status === "error" ? 2500 : false,
  });
  const data = datasets.data?.find((d) => d.id === draft.dataset_id);
  const template = templates.data?.find((m) => m.id === draft.template_id);
  const builtin = isBuiltinTemplate(draft.template_id);
  const run = selected.data;
  const plan = record(run?.progress?.plan || run?.result?.plan);
  const hypotheses = Array.isArray(plan.hypotheses)
    ? plan.hypotheses.filter((v): v is string => typeof v === "string")
    : [];
  useEffect(() => {
    const timer = window.setTimeout(() => {
      try {
        localStorage.setItem(
          STORAGE,
          JSON.stringify({ ...draft, objective: keptQuestion(draft.objective) }),
        );
        setStorageWarning(false);
      } catch {
        setStorageWarning(true);
      }
    }, 350);
    return () => window.clearTimeout(timer);
  }, [draft]);
  useEffect(() => {
    if (!draft.dataset_id && datasets.data?.length)
      setDraft((d) => ({
        ...d,
        dataset_id: datasets.data![0].id,
        params: datasetParams(datasets.data![0], d.params),
      }));
  }, [datasets.data, draft.dataset_id]);
  useEffect(() => {
    if (run?.status === "completed" || run?.status === "failed")
      void client.invalidateQueries({ queryKey: ["lab-runs"] });
  }, [run?.status, client]);
  function selectRun(id: string) {
    setSearch({ run: id });
    setView("work");
  }
  function param(
    key: keyof LabRequest["params"],
    value: JsonValue | undefined,
  ) {
    setDraft((d) => ({ ...d, params: { ...d.params, [key]: value } }));
  }
  async function submit() {
    setError("");
    setNotice("");
    setBusy(true);
    const payload = JSON.stringify(draft);
    if (submissionKey.current?.payload !== payload)
      submissionKey.current = {
        payload,
        key: `lab-${Date.now()}-${Math.random().toString(16).slice(2)}`,
      };
    try {
      const created = await labService.submit({
        ...draft,
        connection_id: draft.mode === "agent" ? draft.connection_id : undefined,
        client_request_id: submissionKey.current.key,
      });
      selectRun(created.id);
      submissionKey.current = null;
      await client.invalidateQueries({ queryKey: ["lab-runs"] });
      setNotice(t('研究已提交。可以离开页面，之后从实验记录继续查看。'));
    } catch (e) {
      setError(getApiErrorMessage(e));
    } finally {
      setBusy(false);
    }
  }
  async function action(kind: "cancel" | "retry") {
    if (!run) return;
    setBusy(true);
    setError("");
    try {
      const result = await labService[kind](run.id);
      if (kind === "retry") selectRun(result.id);
      await Promise.all([
        selected.refetch(),
        client.invalidateQueries({ queryKey: ["lab-runs"] }),
      ]);
    } catch (e) {
      setError(getApiErrorMessage(e));
    } finally {
      setBusy(false);
    }
  }
  const missingDataset = !!draft.dataset_id && datasets.isSuccess && !data;
  const canRun =
    !!data &&
    !!template &&
    draft.objective.trim().length >= 4 &&
    (draft.mode === "manual" ||
      !!connections.data?.find((c) => c.id === draft.connection_id));
  return (
    <Page>
      <PageHeader
        title={t('股票研究工作台')}
        titleShown={false}
        description={t('把一个问题变成可检查的实验：自己设定，或让模型规划、验证和复盘。')}
        tabs={VIEWS}
        tab={view}
        onTabChange={(id) => setView(id as View)}
        tabsLabel={t('研究工作台视图')}
      />
      {error && <Failure message={error} />}
      {notice && (
        <p
          role="status"
          className="rounded-md bg-fg/[.05] px-3 py-2 text-body text-fg"
        >
          {notice}
        </p>
      )}
      {storageWarning && (
        <Failure message={t('浏览器无法保存草稿。当前编辑仍然可用，请在离开页面前提交实验。')} />
      )}
      {view === "work" && (
        <div className="grid items-start gap-5 xl:grid-cols-[360px_minmax(0,1fr)]">
          <div className="space-y-4">
            <Panel
              title={t('研究配置')}
              detail={t('草稿保存在当前浏览器，切换页面后可以继续。')}
            >
              <form
                className="space-y-5"
                onSubmit={(e) => {
                  e.preventDefault();
                  void submit();
                }}
              >
                <div
                  className="grid grid-cols-2 gap-2"
                  role="group"
                  aria-label={t('研究模式')}
                >
                  {(["manual", "agent"] as const).map((mode) => (
                    <button
                      type="button"
                      key={mode}
                      aria-pressed={draft.mode === mode}
                      onClick={() => setDraft((d) => ({ ...d, mode }))}
                      className={`rounded-lg border p-3 text-left ${draft.mode === mode ? "border-accent/50 bg-accent/10" : "border-line bg-bg"}`}
                    >
                      <span className="block text-body font-medium">
                        {mode === "manual" ? t('手动实验') : t('模型自动研究')}
                      </span>
                      <span className="mt-1 block text-caption leading-5 text-fg-3">
                        {mode === "manual"
                          ? t('自己设定，运行并解释')
                          : t('自主规划，有限迭代')}
                      </span>
                    </button>
                  ))}
                </div>
                <Field label={t('想研究的问题')}>
                  <Textarea
                    rows={3}
                    required
                    minLength={4}
                    maxLength={2000}
                    value={draft.objective}
                    onChange={(e) =>
                      setDraft((d) => ({ ...d, objective: e.target.value }))
                    }
                  />
                </Field>
                <Field label={t('研究数据')}>
                  <Select
                    required
                    value={draft.dataset_id}
                    onChange={(e) => {
                      const ds = datasets.data?.find(
                        (x) => x.id === e.target.value,
                      );
                      setDraft((d) => ({
                        ...d,
                        dataset_id: e.target.value,
                        params: ds ? datasetParams(ds, d.params) : d.params,
                      }));
                    }}
                  >
                    <option value="">{t('选择一个数据集')}</option>
                    {datasets.data?.map((ds) => (
                      <option key={ds.id} value={ds.id}>
                        {ds.name}
                        {ds.synthetic ? ` · ${t('演示')}` : ""}
                      </option>
                    ))}
                  </Select>
                </Field>
                {datasets.isError && (
                  <Failure
                    message={getApiErrorMessage(datasets.error)}
                    retry={() => void datasets.refetch()}
                  />
                )}
                {missingDataset && (
                  <Failure message={t('草稿中的数据集已不可用，请重新选择。')} />
                )}
                {data && (
                  <div className="rounded-lg border border-line bg-bg p-3 text-caption leading-6 text-fg-3">
                    <p className="break-words">{data.symbols.join(" · ")}</p>
                    <p>
                      {data.start} → {data.end}
                    </p>
                    <p>
                      {tx('{rows} 行 · {source}', {
                        rows: data.rows.toLocaleString(),
                        source: data.synthetic ? (
                          <span className="text-warn">{t('合成演示，仅供学习')}</span>
                        ) : (
                          data.source
                        ),
                      })}
                    </p>
                  </div>
                )}
                {builtin && (
                  <Field
                    label={t('研究市场')}
                    help={t('按标的代码推测，请核对；多市场数据建议分别研究。')}
                  >
                    <Select
                      value={draft.params.market}
                      onChange={(e) => param("market", e.target.value)}
                    >
                      <option value="a_share">{t('A 股')}</option>
                      <option value="hk">{t('港股')}</option>
                      <option value="us">{t('美股')}</option>
                    </Select>
                  </Field>
                )}
                <button
                  type="button"
                  className={`${buttonClass} w-full`}
                  onClick={() => setShowData(!showData)}
                >
                  <Database size={15} />
                  {showData ? t('收起数据导入') : t('添加股票行情 / CSV')}
                </button>
                <Field label={t('研究模板')}>
                  <Select
                    value={draft.template_id}
                    onChange={(e) => {
                      const method = templates.data?.find(
                        (m) => m.id === e.target.value,
                      );
                      setDraft((d) => ({
                        ...d,
                        template_id: e.target.value,
                        objective: questionFor(d.objective, e.target.value),
                        params: method ? templateParams(method, d.params) : {},
                      }));
                    }}
                  >
                    {templates.data?.map((method) => (
                      <option key={method.id} value={method.id}>
                        {ownText(method.name)}
                      </option>
                    ))}
                  </Select>
                </Field>
                {templates.isError && (
                  <Failure
                    message={getApiErrorMessage(templates.error)}
                    retry={() => void templates.refetch()}
                  />
                )}
                {template && (
                  <p className="text-caption leading-6 text-fg-3">
                    {ownText(template.description)}
                  </p>
                )}
                {builtin && (
                  <div className="grid grid-cols-2 gap-3">
                    <Field label={t('历史回看（交易日）')}>
                      <Input
                        type="number"
                        min={5}
                        max={120}
                        required
                        value={draft.params.lookback}
                        onChange={(e) =>
                          param("lookback", Number(e.target.value))
                        }
                      />
                    </Field>
                    <Field label={t('预测期（交易日）')}>
                      <Input
                        type="number"
                        min={1}
                        max={30}
                        required
                        value={draft.params.horizon}
                        onChange={(e) =>
                          param("horizon", Number(e.target.value))
                        }
                      />
                    </Field>
                  </div>
                )}
                {!builtin && template && (
                  <LabParameters
                    key={template.id}
                    schema={template.parameters || {}}
                    values={draft.params}
                    onChange={param}
                  />
                )}
                {draft.mode === "agent" && (
                  <div className="space-y-3 rounded-lg border border-line p-3">
                    <Field label={t('模型连接')}>
                      <Select
                        required
                        value={draft.connection_id || ""}
                        onChange={(e) =>
                          setDraft((d) => ({
                            ...d,
                            connection_id: e.target.value,
                          }))
                        }
                      >
                        <option value="">{t('选择模型连接')}</option>
                        {connections.data?.map((c) => (
                          <option key={c.id} value={c.id}>
                            {c.name}
                          </option>
                        ))}
                      </Select>
                    </Field>
                    <button
                      type="button"
                      className="text-caption text-accent underline underline-offset-4"
                      onClick={() => setView("connections")}
                    >
                      {t('配置 API / 官方客户端接入')}
                    </button>
                    <div className="grid grid-cols-2 gap-3">
                      <Field label={t('最多实验次数')}>
                        <Input
                          type="number"
                          required
                          min={1}
                          max={6}
                          value={draft.max_experiments}
                          onChange={(e) =>
                            setDraft((d) => ({
                              ...d,
                              max_experiments: Number(e.target.value),
                            }))
                          }
                        />
                      </Field>
                      <Field label={t('总时限（秒）')}>
                        <Input
                          type="number"
                          required
                          min={30}
                          max={1800}
                          value={draft.timeout_seconds}
                          onChange={(e) =>
                            setDraft((d) => ({
                              ...d,
                              timeout_seconds: Number(e.target.value),
                            }))
                          }
                        />
                      </Field>
                    </div>
                    <p className="text-caption leading-6 text-fg-3">
                      {t('启动后自主规划与迭代。候选方案只依据验证集调整，冻结后再查看测试集；随时可以取消。')}
                    </p>
                  </div>
                )}
                {builtin && (
                  <button
                    type="button"
                    className="flex items-center gap-2 text-caption text-fg-3 coarse:min-h-10"
                    aria-expanded={advanced}
                    onClick={() => setAdvanced(!advanced)}
                  >
                    <Settings2 size={14} />
                    {t('费用、时间划分与复现参数')}
                  </button>
                )}
                {builtin && advanced && (
                  <div className="grid grid-cols-2 gap-3">
                    {[
                      {
                        key: "fee_bps",
                        label: t('手续费（基点）'),
                        min: 0,
                        max: 200,
                        step: 1,
                      },
                      {
                        key: "slippage_bps",
                        label: t('滑点（基点）'),
                        min: 0,
                        max: 200,
                        step: 1,
                      },
                      {
                        key: "train_ratio",
                        label: t('训练集比例'),
                        min: 0.4,
                        max: 0.8,
                        step: 0.05,
                      },
                      {
                        key: "validation_ratio",
                        label: t('验证集比例'),
                        min: 0.1,
                        max: 0.3,
                        step: 0.05,
                      },
                      {
                        key: "seed",
                        label: t('随机种子'),
                        min: 0,
                        max: 2147483647,
                        step: 1,
                      },
                    ].map((p) => (
                      <Field key={p.key} label={p.label}>
                        <Input
                          type="number"
                          required
                          min={p.min}
                          max={p.max}
                          step={p.step}
                          value={String(draft.params[p.key] ?? "")}
                          onChange={(e) =>
                            param(
                              p.key as keyof typeof draft.params,
                              Number(e.target.value),
                            )
                          }
                        />
                      </Field>
                    ))}
                    <Field label={t('数据复权声明')}>
                      <Select
                        value={draft.params.adjustment}
                        onChange={(e) => param("adjustment", e.target.value)}
                      >
                        <option value="qfq">{tc('narrow', '前复权')}</option>
                        <option value="hfq">{tc('narrow', '后复权')}</option>
                        <option value="none">{tc('narrow', '不复权')}</option>
                      </Select>
                    </Field>
                    <p className="col-span-2 text-caption leading-6 text-fg-3">
                      {t('1 个基点 = 0.01%。测试集至少保留 10%；时间划分后还会隔离跨区间标签。')}
                    </p>
                  </div>
                )}
                <button
                  className={cx(primaryClass, "h-10 w-full")}
                  disabled={busy || !canRun}
                >
                  {busy ? (
                    <Loader2 size={16} className="animate-spin" />
                  ) : (
                    <Play size={16} />
                  )}
                  {draft.mode === "agent" ? t('启动自动研究') : t('运行手动实验')}
                </button>
                <p className="text-center text-caption text-fg-3">
                  {t('仅运行研究实验，结果用于学习与复盘。')}
                </p>
              </form>
            </Panel>
            {showData && (
              <DataImport
                onImported={(ds) => {
                  setDraft((d) => ({
                    ...d,
                    dataset_id: ds.id,
                    params: datasetParams(ds, d.params),
                  }));
                  setShowData(false);
                  setNotice(t('已选择数据集：{name}', { name: ds.name }));
                }}
              />
            )}
          </div>
          <div className="min-w-0 space-y-4">
            {!selectedId && (
              <Panel
                title={t('从一个可验证的问题开始')}
                detail={t('选择数据和研究模板，几分钟内完成第一轮实验。')}
              >
                <div className="space-y-6 py-4">
                  {[
                    [
                      "01",
                      t('定义问题'),
                      t('明确预测什么、预测多远，再选取覆盖足够时间的行情。'),
                    ],
                    [
                      "02",
                      t('验证假设'),
                      t('按时间切分数据，与简单基线比较；计入费用与滑点。'),
                    ],
                    [
                      "03",
                      t('记录证据'),
                      t('保存输入版本、实验配置和结果，理解改善在哪里发生。'),
                    ],
                  ].map(([n, title, text]) => (
                    <div key={n} className="flex gap-4">
                      <span className="tabular-nums text-page text-fg-3">
                        {n}
                      </span>
                      <div>
                        <h3 className="text-body font-medium">{title}</h3>
                        <p className="mt-2 text-body leading-7 text-fg-3">
                          {text}
                        </p>
                      </div>
                    </div>
                  ))}
                </div>
              </Panel>
            )}
            {!selectedId && !!runs.data?.length && (
              <Panel
                title={t('最近的实验')}
                action={
                  <button
                    className={buttonClass}
                    onClick={() => setView("history")}
                  >
                    <History size={15} />
                    {t('全部记录')}
                  </button>
                }
              >
                <ul className="divide-y divide-line">
                  {runs.data.slice(0, 5).map((r) => (
                    <li
                      key={r.id}
                      className="flex items-center justify-between gap-3 py-2"
                    >
                      <button
                        className="min-w-0 flex-1 rounded-sm text-left hover:text-accent"
                        onClick={() => selectRun(r.id)}
                      >
                        <span className="block break-words text-body">
                          {shownQuestion(r.request.objective)}
                        </span>
                        <span className="block text-caption text-fg-3">
                          {dateTime(r.created_at)} ·{" "}
                          {templateName(r.request.template_id, templates.data)}
                        </span>
                      </button>
                      <Status value={r.status} />
                    </li>
                  ))}
                </ul>
              </Panel>
            )}
            {selectedId && selected.isPending && (
              <Loading text={t('正在读取研究进度…')} />
            )}
            {selected.isError && (
              <Failure
                message={t('研究进度暂时无法连接，系统会继续尝试恢复。{error}', { error: getApiErrorMessage(selected.error) })}
                retry={() => void selected.refetch()}
              />
            )}
            {run && (
              <Panel
                title={shownQuestion(run.request.objective)}
                detail={`${run.request.mode === "agent" ? t('模型自动研究') : t('手动实验')} · ${dateTime(run.created_at)}`}
                action={<Status value={run.status} />}
              >
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div className="text-body text-fg-2">
                    {stages[run.stage] || run.stage}
                    {run.progress && (
                      <p className="mt-2 text-caption text-fg-3">
                        {progressText(run)}
                      </p>
                    )}
                  </div>
                  <div className="flex flex-wrap gap-2">
                    {isActiveRun(run) && (
                      <button
                        className={buttonClass}
                        disabled={busy}
                        onClick={() => void action("cancel")}
                      >
                        <Square size={13} />
                        {t('取消研究')}
                      </button>
                    )}
                    {["failed", "cancelled"].includes(run.status) && (
                      <button
                        className={buttonClass}
                        disabled={busy}
                        onClick={() => void action("retry")}
                      >
                        <RefreshCw size={14} />
                        {t('重新运行')}
                      </button>
                    )}
                    <button
                      className={buttonClass}
                      onClick={() => {
                        const { client_request_id: _key, ...rest } =
                          run.request;
                        setDraft({
                          ...rest,
                          objective: shownQuestion(rest.objective),
                        });
                        setNotice(
                          t('已载入这次研究的配置，可以调整后创建新实验。'),
                        );
                      }}
                    >
                      {t('载入配置')}
                    </button>
                  </div>
                </div>
                {run.error && (
                  <div className="mt-4">
                    <Failure message={run.error} />
                  </div>
                )}
                <ScrollBox label={t('研究进度，可上下滚动')} className="mt-5 max-h-72 border-t border-line pt-4">
                  <ol aria-label={t('研究进度事件')} aria-live="polite" className="space-y-3">
                    {run.events?.map((event) => (
                      <li
                        key={event.seq}
                        className="flex gap-3 text-caption leading-6"
                      >
                        <span className="mt-2 h-1.5 w-1.5 shrink-0 rounded-full bg-fg-3" />
                        <span className="shrink-0 tabular-nums text-fg-3">
                          {dateTime(event.created_at)}
                        </span>
                        <span className="min-w-0 break-words text-fg-2">
                          {event.message}
                        </span>
                      </li>
                    ))}
                  </ol>
                </ScrollBox>
              </Panel>
            )}
            {hypotheses.length > 0 && (
              <Panel
                title={t('模型的研究假设')}
                detail={t('根据当前问题形成假设，再使用实验结果检验。')}
              >
                <div className="space-y-3">
                  {hypotheses.map((text, index) => (
                    <p key={index} className="text-body leading-7 text-fg-2">
                      <span className="mr-3 tabular-nums text-accent">
                        {index + 1}.
                      </span>
                      {text}
                    </p>
                  ))}
                </div>
              </Panel>
            )}
            {run?.result && <LabResult run={run} />}
          </div>
        </div>
      )}
      {view === "history" && (
        <div className="space-y-4">
          <Panel
            title={t('实验记录')}
            detail={t('记录持续保存在服务端。选择结果进行比较，或载入一次研究继续探索。')}
            action={
              <button
                className={buttonClass}
                onClick={() => void runs.refetch()}
              >
                <RefreshCw size={14} />
                {t('刷新')}
              </button>
            }
          >
            {runs.isPending && <Loading />}
            {runs.isError && (
              <Failure
                message={getApiErrorMessage(runs.error)}
                retry={() => void runs.refetch()}
              />
            )}
            {runs.isSuccess && !runs.data.length && (
              <p className="py-8 text-body text-fg-3">
                {t('还没有实验。运行第一项研究后，结果会保存在这里。')}
              </p>
            )}
            <div className="space-y-3">
              {runs.data?.map((r) => (
                <article
                  key={r.id}
                  className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-line p-4"
                >
                  <button
                    className={`min-w-0 flex-1 text-left${language() === "en" ? " basis-full sm:basis-0" : ""}`}
                    onClick={() => selectRun(r.id)}
                  >
                    <h3 className="break-words text-body font-medium">
                      {shownQuestion(r.request.objective)}
                    </h3>
                    <p className="mt-2 text-caption text-fg-3">
                      {dateTime(r.created_at)} ·{" "}
                      {r.request.mode === "agent" ? t('模型自动研究') : t('手动实验')} ·{" "}
                      {templateName(r.request.template_id, templates.data)}
                    </p>
                  </button>
                  <Status value={r.status} />
                  {r.status === "completed" && (
                    <button
                      className={buttonClass}
                      disabled={
                        busy ||
                        (!compared.some((x) => x.id === r.id) &&
                          compared.length >= 4)
                      }
                      onClick={() => {
                        if (compared.some((x) => x.id === r.id))
                          setCompared((prev) =>
                            prev.filter((x) => x.id !== r.id),
                          );
                        else {
                          setBusy(true);
                          void labService
                            .run(r.id)
                            .then((detail) =>
                              setCompared((prev) => [...prev, detail]),
                            )
                            .catch((e) => setError(getApiErrorMessage(e)))
                            .finally(() => setBusy(false));
                        }
                      }}
                    >
                      {compared.some((x) => x.id === r.id) && (
                        <Check size={14} />
                      )}
                      {t('比较')}
                    </button>
                  )}
                </article>
              ))}
            </div>
          </Panel>
          <ResultComparison runs={compared} />
        </div>
      )}
      {view === "learn" && (
        <div className="grid gap-4 lg:grid-cols-2">
          <Panel
            title={t('研究不是寻找最好看的收益曲线')}
            detail={t('把本轮学习目标拆成几个能检查的问题。')}
          >
            <div className="space-y-5 text-body leading-7 text-fg-2">
              <p>
                {tx('{training}用来拟合模型；{validation}比较参数与方案；{test}在冻结方案后提供最终评价。', {
                  training: <strong className="font-medium text-fg">{tc('part', '训练集')}</strong>,
                  validation: <strong className="font-medium text-fg">{tc('part', '验证集')}</strong>,
                  test: <strong className="font-medium text-fg">{tc('part', '测试集')}</strong>,
                })}
              </p>
              <p>
                {t('标签使用未来收益或未来波动率，所以时间边界附近的样本必须隔离，避免把未来的信息混进模型。')}
              </p>
              <p>
                {t('模型应首先超过简单基线，再讨论交易效果。误差较低不必然带来高收益；交易频率和成本会改变结果。')}
              </p>
              <p>
                {t('自动研究在明确的实验次数与时限内运行。保存失败结果同样有价值：它们告诉你哪些假设不成立。')}
              </p>
            </div>
          </Panel>
          <div className="space-y-4">
            {templates.data?.map((method) => (
              <Panel
                key={method.id}
                title={ownText(method.name)}
                detail={ownText(method.description)}
              >
                <p className="text-body leading-7 text-fg-2">
                  {method.lesson ||
                    (method.target === "forward_volatility"
                      ? t('研究未来波动的大小；这类目标不直接预测价格涨跌方向。')
                      : t('研究未来收益方向与幅度，重点检查样本外预测是否优于基线。'))}
                </p>
                <button
                  className={`${buttonClass} mt-4`}
                  onClick={() => {
                    setDraft((d) => ({
                      ...d,
                      template_id: method.id,
                      objective: questionFor(d.objective, method.id),
                      params: templateParams(method, d.params),
                    }));
                    setView("work");
                  }}
                >
                  {t('用这个模板开始')}
                  <ArrowRight size={14} />
                </button>
              </Panel>
            ))}
          </div>
        </div>
      )}
      {view === "connections" && (
        <div className="space-y-5">
          <LabConnections />
          <Schedules draft={draft} canRefresh={Boolean(data?.selection)} />
        </div>
      )}
    </Page>
  );
}
