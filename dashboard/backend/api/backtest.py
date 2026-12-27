"""
回测 API 路由 v2 - 完整的量化回测框架 API
功能:
  - 快速回测: POST /runs 启动, GET /runs/{id} 轮询 (阶段 准备数据 → 模拟交易 → 统计),
    POST /runs/{id}/cancel, GET /runs/{id}/export, POST /runs/{id}/reflect (AI 解读, 不默认生成),
    GET /defaults?ticker= (市场、货币、每手、费率假设), GET /presets (预设方法);
    GET /runs/{id}?figures=true 只取数字和净值, 不带成交和 K 线 (几种方法一起比时用)
  - 数据管理: 下载/浏览/导入/删除 SQLite 中的行情数据
  - 策略库: 查看内置策略列表、源码、参数定义；支持自定义策略上传
  - 回测执行 (旧接口 /run, /run-sync, /status, /result): 与 /runs 走同一个服务, 只增加字段
  - 回测历史: 独立记忆库，查询/对比/收藏/删除, POST /history/{id}/rerun 复现
  - 反思分析: 只基于结果事实, 异步, 不阻塞回测

用户能改正的错误一律返回 4xx 和中文 detail (新接口另带 errors: [{field, message}]).
请求与返回的完整说明见 backtesting/service.py. 页面要读的几处:

  期末估值 (数据结束时仍持有的仓位按最后收盘价估值, 不是真实卖出):
    RunResult.fills[] 和 round_trips[]       end_mark (bool), blocked, blocked_quantity, blocked_zh
    RunResult.facts.end_mark                  null 或 {date, pnl, positions: [{symbol, date, quantity,
                                              price, pnl, blocked, blocked_quantity, blocked_zh}]}
    旧接口 trade_records[]                    reason ("end_mark" 等), reason_zh, end_mark, blocked,
                                              blocked_quantity, blocked_zh; end_mark.positions[] 同上
    blocked: null (能卖) / "suspended" (最后一天停牌或没有行情) / "limit_down" (一字跌停) /
    "t_plus_one" (A 股当天买入, T+1 不能卖), 同时成立时按这个顺序取第一个; blocked_quantity 是
    这个原因涉及的股数 (不受限时为 0); blocked_zh 是中文原因. blocked 不为 null 的期末估值实际
    卖不出, 不能显示成一笔普通卖出.
  行情的来历 (RunResult.manifest.coverage[], 每个标的一条, 原样来自 Coverage.to_dict()):
    unverified            来自更早一次下载、本次下载没有的复权 K 线的日期 (无法核对复权锚点)
    splice_seams          两次下载在这些日期拼接 (新旧两段交界后的第一天)
    dropped_provisional   去掉的临时 K 线 (收盘前取得或存入, 没能重新下载) 的日期
    last_session          请求区间内最后一个已收盘的交易日 (没有交易日历的市场为 null)
    ends_early            true: 数据止于 last_session 之前 (数据源可能还没发布这一天), complete 为 false
    另有 features_sha256 (交给策略的整张表, 含引擎算出的指标列) 等, 见 service.py.
  提醒 (RunResult.caveats[] 与旧接口 caveats[], {code, level, text}), 其中引擎给出的:
    unverified_splice     warning  数据由两次下载拼接, 拼接处可能有假的涨跌 (对应 unverified/splice_seams)
    provisional_dropped   warning  临时 K 线被去掉, 这些交易日没有行情 (对应 dropped_provisional)
    data_ends_early       warning  行情止于最后一个已收盘的交易日之前 (对应 ends_early / last_session)
  POST /data/import-csv 的返回: {symbol, rows_imported, filename, adjust, sorted_by_date,
    provisional_dates: [YYYY-MM-DD, ...] (导入时还没收盘确定的日期, 没有导入, 也不算覆盖),
    provisional_note (只在 provisional_dates 不为空时出现: 中文说明, 收盘后再导入这一天)}
  旧版本 (v3.2.1 及更早) 保存的记录没有 RunResult: GET /runs/{id} 与 /runs/{id}/export 照样可用,
    result 是只读翻译 (backtesting.history.legacy_result, 读取时不迁移数据库): result.legacy =
    {saved_by, note_zh, unavailable: [{key, label_zh}], saved_metrics (当时保存的其余指标原值,
    当时算不出时记为 0)}, caveats 里有 legacy_result (warning); 没有的部分为 null 或空
    (benchmark.same_stock / index 为 null, round_trips 与 unfilled 为空, equity 是抽样的净值点,
    metrics 只有 final_value / total_return / annualized_return / max_drawdown, 其余为 null 并在
    metrics.undefined 写明原因, manifest 为 {legacy: true, spec: null, ...}); 不能重跑 (rerun 返回 422).
  POST /data/download: 请求可加 all_adjustments=true (连同缓存里这个代码的其他复权方式一起更新;
    指数只有不复权, 发什么 adjust 都存为不复权). 返回另有 adjustments[]: 每种复权方式一条
    {adjust, label, ok, rows_saved, rows, first, last, last_session, up_to_date, error}, 见 download_data.
"""
import re
import logging
import asyncio
import os
from pathlib import Path
from typing import Optional, Dict, Any, List, Literal
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import Response
from pydantic import BaseModel, Field
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(__file__))))

from backtesting import service as service_module
from backtesting.data.find import find
from backtesting.data.symbols import SymbolError
from backtesting.page_result import page_view
from backtesting.run_plan import display_names
from backtesting.saved_texts import strategy_text, told
from backtesting.service import BacktestService, UserError
from backend.api import backtest_data, backtest_portfolios, backtest_selfcheck, backtest_strategies, backtest_sweeps
from backend.api.backtest_shared import PlainBodies, _json_body, _user_error
from backend.language import Answer
from core.texts import current, msg

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/backtest", tags=["backtest"], route_class=PlainBodies)

# 自定义策略目录 (part of the source tree: importing this module never writes there, not
# even to create it; only an upload, with the switch on, writes a strategy file)
CUSTOM_STRATEGY_DIR = Path(__file__).parent.parent.parent / "backtesting" / "strategies" / "custom"
# 用户策略文件名: 字母开头, 不含路径分隔符和点 (排除 __init__.py 与目录穿越)
_CUSTOM_STRATEGY_FILENAME = re.compile(r"[A-Za-z][A-Za-z0-9_]*(?:\.py)?")
_CUSTOM_STRATEGIES_DISABLED = "自定义策略会执行 Python，仅可信本地环境可设置 TRACKER_ALLOW_CUSTOM_STRATEGIES=1 启用"


def _custom_strategies_enabled() -> bool:
    return os.environ.get("TRACKER_ALLOW_CUSTOM_STRATEGIES") == "1"


# ================================================================== #
#  请求/响应模型
# ================================================================== #

class BacktestRequest(BaseModel):
    symbol: str = Field(..., description="股票代码 (如 600519)")
    start_date: str = Field(..., description="开始日期 YYYY-MM-DD")
    end_date: str = Field(..., description="结束日期 YYYY-MM-DD")
    strategy: str = Field(..., description="策略标识 (如 sma_cross / rsi / dual_ma / custom:filename)")
    initial_cash: float = Field(1_000_000, description="初始资金")
    params: Dict[str, Any] = Field(default_factory=dict, description="策略参数覆盖")
    # 经纪商参数
    # 只是券商佣金; 印花税、过户费、港股交易费/征费、美股 SEC 费按市场与成交日期另计.
    # null 或不传: 按市场默认 (A股/港股 0.025% 最低 5, 美股 0).
    # fee_basis 说明这三个数的含义 (旧客户端不传, 见 service.translate_legacy_fees):
    #   "commission_only"            只是佣金, 原样使用 (现在的页面总是这样发送)
    #   "legacy_inclusive" 或不传    v3.2 的含义: commission_sell 含印花税 (旧页面默认 0.0013 =
    #                                佣金 0.0003 + 当时的印花税 0.001). 卖出按 commission_sell 原样收取,
    #                                不再另收印花税; v3.2 没有计算的过户费、港股交易费与征费、美股 SEC 费
    #                                按成交日的费率另计; 买入不变. 结果带 legacy_fees_translated 提醒.
    commission_buy: Optional[float] = Field(None, description="买入佣金率 (仅佣金)")
    commission_sell: Optional[float] = Field(
        None, description="卖出佣金率: fee_basis=commission_only 时仅佣金; 不传 fee_basis 时按 v3.2 含印花税")
    min_commission: Optional[float] = Field(None, description="每笔最低佣金 (仅佣金, 交易货币)")
    fee_basis: Optional[Literal["commission_only", "legacy_inclusive"]] = Field(
        None, description="commission_only: 三个佣金字段只是佣金; legacy_inclusive 或不传: 旧客户端的卖出佣金率含印花税")
    slippage_pct: float = Field(0.0002, description="滑点比例 (0.0002 = 0.02%)")
    cost_model: Optional[Literal["fixed", "size", "none"]] = Field(None, description="买卖的代价: 不传为 fixed (按 slippage_pct); size: 点差和冲击, 按单子大小估; none: 不计")
    cost_times: Optional[float] = Field(None, ge=0, le=10, allow_inf_nan=False, description="size 的倍数, 默认 1")
    lot_size: Optional[int] = Field(
        None, gt=0,
        description="最小交易单位 (股, 正整数). null 与不传完全相同: 按市场取值 (A股/港股 100, 美股 1); "
                    "0 或负数返回 422",
    )
    # 功能开关
    with_reflection: bool = Field(False, description="回测完成后在后台生成解读 (不阻塞回测; 结果见 "
                                                     "GET /result/{run_id} 或历史记录的 reflection)")
    adjust: str = Field("qfq", description="复权方式: qfq/hfq/空 (none)")
    allow_unadjusted: bool = Field(False, description="不复权数据有疑似除权跳空时仍然运行 (结果带提醒)")
    benchmark: str = Field("none", description="对比指数: none (默认) / auto (按市场) / IDX:代码")
    warmup: int = Field(60, ge=0, description="预热期 bar 数 (>= 0)")
    tags: List[str] = Field(default_factory=list, description="回测标签")
    notes: str = Field("", description="备注")


class CompareRequest(BaseModel):
    run_ids: List[str]


# ================================================================== #
#  工具函数
# ================================================================== #

def _get_strategy_registry() -> Dict:
    """The strategies that come with the application. A person's own files are read by the library and run in a process of their own
    (run_plan.Planner.method); none is executed here."""
    from backtesting.strategies.examples import (
        SmaCrossStrategy, RsiMeanReversionStrategy, DualMaStrategy,
    )
    return {
        "sma_cross": {"cls": SmaCrossStrategy, "builtin": True},
        "rsi": {"cls": RsiMeanReversionStrategy, "builtin": True},
        "rsi_mean_reversion": {"cls": RsiMeanReversionStrategy, "builtin": True},
        "dual_ma": {"cls": DualMaStrategy, "builtin": True},
    }


def _get_strategy_class(name: str):
    registry = _get_strategy_registry()
    entry = registry.get(name)
    if entry is None:
        # Ids are matched case-insensitively when that is unambiguous.
        matches = [value for key, value in registry.items() if key.lower() == name.lower()]
        entry = matches[0] if len(matches) == 1 else None
    if entry is None:
        raise ValueError(msg("未知策略: {name}. 可用策略: {known}", name=name, known=list(registry.keys())))
    return entry["cls"]


def _get_history_store(reading: bool = False):
    # Demo mode: an empty store; reading the history creates no database there. ``reading``: a read
    # before the first saved run gets an absent store (empty answers) instead of creating the database.
    from backtesting.history import open_history
    if not reading:
        return open_history()
    from backtesting.storage import for_reading
    with for_reading():
        return open_history()


def _demo() -> bool:
    from backtesting.storage import demo_mode
    return demo_mode()


# One service for every run route. The lambdas look the helpers up at call time,
# so a replaced registry, history store or presets module takes effect at once.
SERVICE = BacktestService(
    strategy_resolver=lambda name: _get_strategy_class(name),
    presets_loader=lambda: service_module.load_presets(),
    history_factory=lambda: _get_history_store(),
    history_reader=lambda: _get_history_store(reading=True),
)


def _gone(run_id: str) -> Answer:
    """404 for the address of a run that is not there, with what became of it: ``replaced_by``, the later run of the same settings whose record took
    its place, or null."""
    logger.info("[Backtest] no run %s", str(run_id)[:80])
    fate = SERVICE.fate(run_id)
    said = service_module.not_found().message if fate is None else msg("这次回测的记录已经删除了。") if fate["replaced_by"] is None else \
        msg("用同样的设置后来又回测过一次，记录换成了新的那次。")
    return Answer(status_code=404, content={"detail": said, "errors": [], "replaced_by": fate["replaced_by"] if fate is not None else None})


# ================================================================== #
#  快速回测: 启动 / 轮询 / 取消 / 导出 / 解读 / 默认值 / 预设
# ================================================================== #

@router.post("/runs", summary="启动一次回测 (RunSpec), 返回 run_id", status_code=202)
async def start_run(request: Request):
    try:
        spec = service_module.parse_spec(await _json_body(request))
        plan = await asyncio.to_thread(SERVICE.plan, spec)
        task = SERVICE.start(plan)
    except UserError as exc:
        return _user_error(exc)
    return Answer(status_code=202, content={
        "run_id": task.id, "status": task.status, "poll": f"/api/backtest/runs/{task.id}"})


@router.post("/runs/preflight", summary="运行前先看: 一手买不买得起, 有没有行情, 设定的文字 (只读本地, 不下载)")
async def preflight_run(request: Request):
    try:
        spec = service_module.parse_spec(await _json_body(request))
        return await asyncio.to_thread(lambda: SERVICE.preflight(SERVICE.plan(spec)))
    except UserError as exc:
        return _user_error(exc)


def _run_figures(result: Dict[str, Any]) -> Dict[str, Any]:
    """A RunResult's figures without its tables: what comparing several runs needs (about a tenth of its size).
    Every value is the RunResult's own; equity keeps the date and the net value."""
    manifest = result.get("manifest") or {}
    return {
        **{key: result.get(key) for key in ("run_id", "created_at", "facts", "headline_zh", "caveats", "metrics", "core", "settings", "price_mode", "era")},
        "trust": {"verdict": (result.get("trust") or {}).get("verdict")},
        "equity": [{"date": row.get("date"), "net_value": row.get("net_value")} for row in result.get("equity") or []],
        "manifest": {key: manifest.get(key) for key in ("engine_version", "coverage", "data_sha256", "data_hash_version", "demo")},
    }


@router.get("/runs/{run_id}", summary="回测状态、阶段, 完成后带 RunResult")
async def get_run(run_id: str, include_result: bool = True, figures: bool = False, view: Optional[str] = None):
    """include_result=false leaves the RunResult out (result: null): for polling the
    stage or the AI reading without downloading the whole result again. figures=true
    sends its figures only (_run_figures): for comparing several runs. view=page leaves out the
    tables that ``series`` repeats (RunResult3 of the pages contract)."""
    task = await asyncio.to_thread(SERVICE.find, run_id)
    if task is None:
        return _gone(run_id)
    if view == "page":
        await asyncio.to_thread(SERVICE.look_at_data, task)
    snapshot = task.snapshot(with_result=include_result)
    if figures and snapshot["result"]:
        snapshot["result"] = _run_figures(snapshot["result"])
    elif view == "page" and snapshot["result"]:
        snapshot["result"] = page_view(snapshot["result"])
    return snapshot


@router.get("/runs/{run_id}/trust", summary="检查做到哪一步了, 结论和随之变化的部分 (不含结果)")
async def get_trust(run_id: str):
    task = await asyncio.to_thread(SERVICE.find, run_id)
    if task is None:
        return _gone(run_id)
    if task.status != "completed" or not task.result:
        return _user_error(UserError(msg("回测还没有完成，完成后才有检查的结果"), 409))
    return task.trust_answer()


@router.post("/runs/{run_id}/checks", summary="补做没有做完的检查", status_code=202)
async def make_up_checks(run_id: str):
    """A finished run whose checks were cut short (``checks.state`` is "stopped"): they are made from their beginning on. Answer: the snapshot
    without its result; GET /runs/{id}/trust tells how far they are. 409 with a sentence when the bars or the program are others now."""
    try:
        task = await asyncio.to_thread(SERVICE.make_up_checks, run_id)
    except UserError as exc:
        return _gone(run_id) if exc.status == 404 else _user_error(exc)
    return Answer(status_code=202, content=task.snapshot(with_result=False))


@router.post("/runs/{run_id}/save", summary="保存一次没有保存的回测")
async def save_run(run_id: str):
    try:
        task = await asyncio.to_thread(SERVICE.save, run_id)
    except UserError as exc:
        return _gone(run_id) if exc.status == 404 else _user_error(exc)
    return {"run_id": task.id, "saved": True}


@router.post("/runs/{run_id}/cancel", summary="取消进行中的回测")
async def cancel_run(run_id: str):
    task = SERVICE.registry.get(run_id)
    if task is None:
        return _gone(run_id)
    if task.finished and task.checking:       # the result stays; what is not checked yet is unknown
        SERVICE.registry.cancel(run_id)
        await asyncio.to_thread(task.checks_done.wait, 3.0)
        return {**task.snapshot(with_result=False), "cancel_requested": True}
    if task.finished:
        said = {"completed": msg("回测已经完成，不能再取消"), "failed": msg("回测已经失败，不能再取消"),
                "cancelled": msg("回测已经取消，不能再取消")}[task.status]
        return _user_error(UserError(said, 409))
    SERVICE.registry.cancel(run_id)
    return {**task.snapshot(with_result=False), "cancel_requested": True}


@router.post("/runs/{run_id}/reflect", summary="生成 AI 解读 (异步, 只基于结果事实)", status_code=202)
async def reflect_run(run_id: str):
    try:
        task = await asyncio.to_thread(SERVICE.reflect, run_id)
    except UserError as exc:
        return _gone(run_id) if exc.status == 404 else _user_error(exc)
    return Answer(status_code=202, content={"run_id": run_id, "reflection": dict(task.reflection)})


@router.get("/runs/{run_id}/export", summary="导出成交、净值和运行清单 (csv / json)")
async def export_run(run_id: str, format: str = "csv", part: Optional[str] = None, lang: Optional[str] = None):
    """``part``: one of export.PARTS, everything without it. ``lang``: "zh" or "en" for the words of the CSV; a link cannot send a header."""
    from backtesting.export import PARTS, to_csv, to_json
    fmt = (format or "").lower()
    if fmt not in ("csv", "json"):
        return _user_error(UserError(msg("format 只能是 csv 或 json")))
    if part is not None and part not in PARTS:
        return _user_error(UserError(msg("part 只能是 {parts}", parts=" / ".join(PARTS))))
    task = await asyncio.to_thread(SERVICE.find, run_id)
    if task is None:
        return _gone(run_id)
    if task.status != "completed" or not task.result:
        return _user_error(UserError(msg("回测还没有完成，完成后才能导出"), 409))
    name = f"backtest-{run_id}{'-' + part if part else ''}"
    if fmt == "json":
        return Response(content=to_json(task.result, part), media_type="application/json",
                        headers={"Content-Disposition": f'attachment; filename="{name}.json"'})
    return Response(content=to_csv(task.result, part, lang if lang in ("zh", "en") else None), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="{name}.csv"'})


@router.get("/defaults", summary="标的的市场、货币、每手股数和费率假设")
async def get_defaults(ticker: Optional[str] = None):
    if ticker is None or not ticker.strip():
        return _user_error(UserError(msg("请给出股票代码，例如 600519、00700、AAPL")))
    try:
        return await asyncio.to_thread(SERVICE.defaults, ticker)
    except UserError as exc:
        return _user_error(exc)


@router.get("/presets", summary="预设方法列表 (presets 模块不存在时为空)")
async def list_presets():
    module = service_module.load_presets()
    if module is None:
        return {"available": False, "presets": [], "detail": service_module.PRESETS_MISSING}
    try:
        return {"available": True, "presets": list(module.describe())}
    except Exception as exc:
        logger.warning("[Backtest] presets.describe failed (%s)", type(exc).__name__)
        return Answer(status_code=503, content={
            "available": False, "presets": [], "detail": msg("预设方法列表暂时不可用")})


# ================================================================== #
#  回测执行 (旧接口, 与 /runs 走同一个服务)
# ================================================================== #

def _plan_legacy(req: "BacktestRequest"):
    return SERVICE.plan_legacy(req)


@router.post("/run", summary="提交异步回测任务")
async def run_backtest(req: BacktestRequest):
    try:
        plan = await asyncio.to_thread(_plan_legacy, req)
        task = SERVICE.start(plan, kind="legacy", reflect_after=req.with_reflection)
    except UserError as exc:
        return _user_error(exc)
    return {"run_id": task.id, "status": "submitted"}


@router.post("/run-sync", summary="同步回测 (等待完成)")
async def run_backtest_sync(req: BacktestRequest):
    try:
        plan = await asyncio.to_thread(_plan_legacy, req)
        task = await asyncio.to_thread(SERVICE.run_inline, plan, "legacy", req.with_reflection)
    except UserError as exc:
        return _user_error(exc)
    legacy = task.legacy_copy()
    if task.status == "completed" and legacy is not None:
        return legacy
    error = task.error or {"status": 409, "message": "回测已取消"}
    raise HTTPException(status_code=error["status"], detail=error["message"])


@router.get("/status/{run_id}", summary="查询回测状态")
async def get_status(run_id: str):
    task = SERVICE.registry.get(run_id)
    if task is not None:
        return task.legacy_status()
    raise HTTPException(status_code=404, detail=f"未找到 run_id: {run_id}")


@router.get("/result/{run_id}", summary="获取内存中的回测结果")
async def get_result(run_id: str):
    task = SERVICE.registry.get(run_id)
    legacy = task.legacy_copy() if task is not None else None
    if legacy is not None:
        return legacy
    raise HTTPException(status_code=404, detail=f"未找到 run_id: {run_id}")


# ================================================================== #
#  回测历史记录
# ================================================================== #

MOST_ROWS = 10 ** 9                      # a number SQLite can still hold


def _between(number: int, least: int, most: int) -> int:
    return max(min(number, most), least)


def _ticker_of(text: Optional[str]) -> Optional[str]:
    """The ticker of what was typed (茅台, 700); the text itself when nothing is known by it, so that nothing is listed."""
    try:
        return find(text).ticker if text else text
    except SymbolError:
        return text


@router.get("/history", summary="查询回测历史列表")
async def list_history(q: Optional[str] = None, ticker: Optional[str] = None, strategy: Optional[str] = None, symbol: Optional[str] = None,
                       starred: Optional[str] = None, sort: Optional[str] = None, era: Optional[str] = None, limit: int = 50, offset: int = 0):
    def listed():
        history = _get_history_store(reading=True)
        asked = {"q": q, "ticker": _ticker_of(ticker), "strategy": strategy, "symbol": symbol, "starred": str(starred or "").lower() in ("1", "true"), "era": era}
        runs = history.list_runs(**asked, sort=sort, limit=_between(limit, 1, 500), offset=_between(offset, 0, MOST_ROWS))
        if current.get() == "en":
            runs = [{**run, "headline_zh": told(run["headline_zh"]),
                     "strategy_name": strategy_text(run["strategy_name"], run["preset"])} for run in runs]
        facets = history.facets()
        names = display_names([*(run["ticker"] for run in runs), *(item["ticker"] for item in facets["tickers"])])
        for item in facets["tickers"]:
            item["name"] = names[item["ticker"]]
        for item in facets["strategies"]:
            item["name"] = strategy_text(item["name"], item["id"])
        since = SERVICE.changed_since(history, [run["run_id"] for run in runs if run["era"] == "current"])
        runs = [{**run, "name": names.get(run["ticker"]), "method": strategy_text(run["strategy_name"], run["preset"]), "data_changed": since.get(run["run_id"])}
                for run in runs]
        return {"runs": runs, "total": history.count_runs(**asked), "facets": facets,
                "stats": {key: value for key, value in history.get_stats().items() if key != "db_path"}}
    return await asyncio.to_thread(listed)


# 固定路径必须注册在 /history/{run_id} 之前，否则会被参数路径遮蔽
@router.get("/history/best", summary="最优参数排行")
async def best_runs(strategy: Optional[str] = None, symbol: Optional[str] = None, metric: str = "sharpe_ratio", top_n: int = 10):
    history = _get_history_store(reading=True)
    return {"best": history.get_best_runs(strategy, symbol, metric, _between(top_n, 1, 500))}


@router.get("/history/lessons", summary="所有回测教训")
async def all_lessons(limit: int = 100):
    history = _get_history_store(reading=True)
    return {"lessons": history.get_all_lessons(_between(limit, 1, 1000))}


@router.get("/history/overlay", summary="几次回测放在一起: 净值、差别和提醒 (没有保存的也可以)")
async def overlay_runs(ids: str = ""):
    from backtesting.overlay import overlay
    wanted = list(dict.fromkeys(part.strip() for part in ids.split(",") if part.strip()))
    if not 2 <= len(wanted) <= 5:
        return _user_error(UserError(msg("请选 2 到 5 次回测")))
    return await asyncio.to_thread(lambda: overlay(list(dict.fromkeys(_as_it_is_now(run_id) for run_id in wanted)), SERVICE.find))


def _as_it_is_now(run_id: str) -> str:
    """The id of a run, or that of the record that took its place."""
    return run_id if SERVICE.find(run_id) is not None else (SERVICE.fate(run_id) or {}).get("replaced_by") or run_id


@router.get("/history/{run_id}", summary="获取历史回测详情")
async def get_history_detail(run_id: str):
    history = _get_history_store(reading=True)
    run = history.get_run(run_id)
    return run if run else _gone(run_id)


@router.delete("/history/{run_id}", summary="删除回测记录")
async def delete_history(run_id: str):
    history = _get_history_store()
    ok = history.delete_run(run_id)
    if not ok:
        raise HTTPException(status_code=404, detail=msg("未找到回测记录"))
    task = SERVICE.registry.get(run_id)
    if task is not None:                         # a page that has it open can keep it again
        task.update(saved=False, starred=None)
    return {"deleted": run_id}


@router.post("/history/{run_id}/rerun", summary="按保存的运行清单重跑 (同数据得同指标, 数据变了带 data_changed 提醒)",
             status_code=202)
async def rerun_history(run_id: str, request: Request):
    try:
        body = await _json_body(request, required=False)
        if not isinstance(body, dict) or set(body) - {"save", "prices"} or not isinstance(body.get("save", False), bool) \
                or body.get("prices", "same") not in ("same", "real"):
            raise UserError(msg('请求体只能有 save（true 或 false）和 prices（"same" 或 "real"）'))
        saved = await asyncio.to_thread(lambda: _get_history_store().get_run(run_id))
        if not saved:
            return _gone(run_id)
        plan = await asyncio.to_thread(SERVICE.plan_rerun, saved, save=bool(body.get("save", False)), prices=body.get("prices", "same"))
        task = SERVICE.start(plan, kind="rerun")
    except UserError as exc:
        return _user_error(exc)
    return Answer(status_code=202, content={
        "run_id": task.id, "rerun_of": run_id, "status": task.status, "poll": f"/api/backtest/runs/{task.id}"})


@router.post("/history/{run_id}/star", summary="收藏/取消收藏")
async def toggle_star(run_id: str):
    history = _get_history_store()
    if not history.has_run(run_id):
        raise HTTPException(status_code=404, detail=msg("未找到回测记录"))
    starred = history.toggle_star(run_id)
    return {"run_id": run_id, "starred": starred}


@router.put("/history/{run_id}/notes", summary="更新回测备注")
async def update_notes(run_id: str, body: dict):
    history, notes = _get_history_store(), body.get("notes", "")
    if not isinstance(notes, str):
        raise HTTPException(status_code=422, detail=msg("备注要写成文字"))
    if not history.has_run(run_id):
        raise HTTPException(status_code=404, detail=msg("未找到回测记录"))
    history.update_notes(run_id, notes)
    return {"run_id": run_id, "updated": True}


@router.post("/history/compare", summary="对比多次回测")
async def compare_runs(req: CompareRequest):
    history = _get_history_store()
    return {"comparison": history.compare_runs(req.run_ids)}


# ================================================================== #
#  快速测试
# ================================================================== #

@router.post("/quick-test", summary="合成数据快速测试")
def quick_test():
    import numpy as np
    import pandas as pd
    from backtesting.engine import BacktestEngine
    from backtesting.strategies.examples import SmaCrossStrategy

    np.random.seed(42)
    n = 500
    dates = pd.date_range("2022-01-01", periods=n, freq="B")
    price = 100 * np.exp(np.cumsum(np.random.randn(n) * 0.01))
    df = pd.DataFrame({
        "open": price * (1 + np.random.randn(n) * 0.003),
        "high": price * (1 + abs(np.random.randn(n)) * 0.01),
        "low": price * (1 - abs(np.random.randn(n)) * 0.01),
        "close": price,
        "volume": np.random.randint(1000000, 5000000, n).astype(float),
        "amount": price * np.random.randint(1000000, 5000000, n).astype(float),
    }, index=dates)
    df["high"] = df[["open", "high", "close"]].max(axis=1)
    df["low"] = df[["open", "low", "close"]].min(axis=1)
    df.index.name = "date"

    engine = BacktestEngine(initial_cash=500_000)
    engine.add_data("TEST", df=df, start_date="", end_date="")
    engine.add_strategy(SmaCrossStrategy, fast_period=10, slow_period=30)
    result = engine.run()
    return {"status": "ok", "summary": result.summary(), "stats": result.to_dict()}


# The routes around the runs have files of their own. None of their paths can be taken for one with an {id} above.
for _part in (backtest_data, backtest_strategies, backtest_sweeps, backtest_portfolios, backtest_selfcheck):
    router.include_router(_part.router)
