"""What a run is asked for: the body of POST /runs, checked, and the errors a person can put right.

    parse_spec(body) -> RunSpec          UserError (422, Chinese, with the field) for anything it cannot be
    @planning                            planning code: a request it stumbles over is the request's fault, never a 500"""
from __future__ import annotations

import functools
import logging
import math
import re
from datetime import date
from typing import Any, Dict, List, Literal, Optional, Tuple

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from backtesting.data.repository import normalize_adjust
from core.texts import msg

logger = logging.getLogger(__name__)

EARLIEST_DATE = date(1990, 1, 1)


PERIOD_YEARS = {"1y": 1, "3y": 3, "5y": 5, "10y": 10}


MAX_WARMUP = 3000


class UserError(Exception):
    """An error the user can fix: HTTP `status` with a Chinese `message`.

    ``problem``: the place in a strategy it is about (contracts.Problem). ``code`` and ``fix`` are those of a failed run in the pages
    contract: what kind of error, and {label, set} that puts it right. ``field``: the one field of the request it is about."""

    def __init__(self, message: str, status: int = 422, errors: Optional[List[Dict[str, str]]] = None, *,
                 problem: Optional[Dict[str, Any]] = None, code: str = "settings", fix: Optional[Dict[str, Any]] = None, field: Optional[str] = None):
        super().__init__(message)
        self.message = message
        self.status = status
        self.errors = errors or ([{"field": field, "message": message}] if field else [])
        self.problem, self.code, self.fix = problem, code, fix


FIELD_LABELS = {
    "ticker": msg("股票代码"), "preset": msg("方法"), "strategy": msg("策略"), "params": msg("参数"), "period": msg("区间"),
    "start_date": msg("开始日期"), "end_date": msg("结束日期"), "capital": msg("本金"), "commission_rate": msg("佣金率"),
    "commission_buy": msg("买入佣金率"), "commission_sell": msg("卖出佣金率"), "min_commission": msg("最低佣金"),
    "slippage_pct": msg("滑点"), "cost_model": msg("买卖的代价"), "cost_times": msg("买卖的代价"), "lot_size": msg("每手股数"),
    "adjust": msg("复权方式"), "allow_unadjusted": msg("允许不复权"),
    "benchmark": msg("对比指数"), "warmup": msg("提前读的天数"), "tags": msg("标签"), "notes": msg("备注"), "save": msg("存进记录"),
    "symbol": msg("股票代码"), "initial_cash": msg("本金"), "with_reflection": msg("生成解读"),
    "code": msg("代码"), "rule": msg("规则"), "file_id": msg("策略文件"), "dividend_tax": msg("股息税"), "reinvest_dividends": msg("分红再买入"),
    "rights": msg("配股"), "cash_rate": msg("现金利息"), "fill": msg("成交"), "replaces": msg("代替的回测"), "sweep_id": msg("找参数"),
}


class RunSpec(BaseModel):
    """The body of POST /api/backtest/runs (RunBody3 of the pages contract).

    Exactly one of ``preset`` (with ``params`` for the preset), ``strategy`` (an id of the library, with its ``params``), ``code`` (Python
    that is not saved) and ``rule`` (a rule that is not saved). Every other field has a default; null means "use the default"."""
    model_config = ConfigDict(extra="forbid")

    ticker: str = Field(..., description="标的, 任意可识别写法: SHA:600519 / 600519 / 0700.HK / AAPL ...")
    preset: Optional[str] = Field(None, description="预设方法 id (GET /presets)")
    strategy: Optional[str] = Field(None, description="策略 id (GET /strategies/library), 与 preset 二选一")
    code: Optional[str] = Field(None, max_length=400_000, description="没有保存的 Python 策略")
    rule: Optional[Dict[str, Any]] = Field(None, description="没有保存的规则")
    file_id: Optional[str] = Field(None, max_length=200, description="code / rule 属于哪个策略文件")
    params: Dict[str, Any] = Field(default_factory=dict, description="方法或策略的参数")
    period: Literal["1y", "3y", "5y", "10y", "custom"] = "3y"
    start_date: Optional[str] = Field(None, description="custom 时必填 YYYY-MM-DD")
    end_date: Optional[str] = Field(None, description="custom 时可选, 默认今天 (到最新一根 K 线)")
    capital: Optional[float] = Field(None, gt=0, le=1e12, allow_inf_nan=False,
                                     description="本金, 默认 100,000 (该市场货币); 一手比这贵时取买得起一手的整数")
    commission_rate: Optional[float] = Field(None, ge=0, lt=0.01, allow_inf_nan=False,
                                             description="佣金率 (买卖相同); null 为市场默认")
    commission_buy: Optional[float] = Field(None, ge=0, lt=0.01, allow_inf_nan=False)
    commission_sell: Optional[float] = Field(None, ge=0, lt=0.01, allow_inf_nan=False)
    min_commission: Optional[float] = Field(None, ge=0, le=1000, allow_inf_nan=False)
    slippage_pct: Optional[float] = Field(None, ge=0, lt=0.05, allow_inf_nan=False,
                                          description="每边滑点, 默认 0.0005 (0.05%); 只用于 cost_model fixed")
    cost_model: Optional[Literal["fixed", "size", "none"]] = Field(None, description="买卖的代价: fixed (默认, 按 slippage_pct) / "
                                                                                     "size (点差和冲击, 按单子大小估) / none (不计)")
    cost_times: Optional[float] = Field(None, ge=0, le=10, allow_inf_nan=False, description="size 的倍数, 默认 1")
    lot_size: Optional[int] = Field(None, ge=1, le=1_000_000, description="每手股数, null 为按市场规则")
    adjust: Optional[str] = Field(None, description="real (真实价格, 默认) / qfq / hfq / none (不复权, 需要 allow_unadjusted 才能在疑似除权时运行); "
                                                    "自己记住价格的策略默认 qfq")
    allow_unadjusted: bool = False
    benchmark: str = Field("auto", description="auto (按市场的指数) / none / IDX:代码")
    warmup: Optional[int] = Field(None, ge=0, le=MAX_WARMUP, description="预热 K 线数, null 为自动")
    tags: List[str] = Field(default_factory=list, max_length=20)
    notes: str = Field("", max_length=2000)
    save: Optional[bool] = Field(None, description="保存到历史; null: 预设方法和没改过的策略文件保存, 没有保存的代码和规则不保存")
    dividend_tax: Any = Field(None, description="rule (默认: A 股按持有时间) / none / 0 到 1 之间的税率 (港股、美股)")
    reinvest_dividends: Optional[bool] = Field(None, description="分红到账后买回同一只股票, 默认 false")
    rights: Optional[Literal["subscribe", "skip"]] = Field(None, description="配股: 现金够就参加 (默认) / 不参加")
    cash_rate: Any = Field(None, description="闲置现金的年利率, 默认 0; market: 按当时的市场利率")
    fill: Optional[Literal["next_open"]] = Field(None, description="成交: 下一个交易日开盘")
    replaces: Optional[str] = Field(None, max_length=100, description="页面上被这次回测代替的那一次: 它没做完的检查停下")
    sweep_id: Optional[str] = Field(None, max_length=100, description="从哪次搜索的一行打开: 检查里会说这组参数在样本外怎样")

    @field_validator("adjust")
    @classmethod
    def _adjust(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        return "real" if str(value).strip().lower() == "real" else normalize_adjust(value)

    @field_validator("dividend_tax")
    @classmethod
    def _dividend_tax(cls, value: Any) -> Any:
        return _word_or_rate(value, ("rule", "none"), 0.9, msg("只能是 rule、none 或 0 到 0.9 之间的税率"))

    @field_validator("cash_rate")
    @classmethod
    def _cash_rate(cls, value: Any) -> Any:
        return _word_or_rate(value, ("market",), 0.5, msg("只能是 market 或 0 到 0.5 之间的年利率"))

    @field_validator("start_date", "end_date")
    @classmethod
    def _date(cls, value: Optional[str]) -> Optional[str]:
        if value is None or value == "":
            return None
        return parse_day(value).isoformat()


def _word_or_rate(value: Any, words: Tuple[str, ...], most: float, wrong: str) -> Any:
    """``value`` when it is one of the words, or a rate from 0 up to ``most``; ValueError with ``wrong`` for anything else."""
    if value is None or isinstance(value, str) and value in words:
        return value
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or not 0 <= value <= most:
        raise ValueError(wrong)
    return float(value)


def parse_day(value) -> date:
    text = str(value).strip()
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):
        raise ValueError(msg("日期应写成 YYYY-MM-DD, 收到 {value}", value=f"{value!r}"))
    try:
        day = date.fromisoformat(text)
    except ValueError:
        raise ValueError(msg("不存在的日期 {value}", value=f"{value!r}")) from None
    if day < EARLIEST_DATE:
        raise ValueError(msg("日期不能早于 {earliest_date}", earliest_date=EARLIEST_DATE.isoformat()))
    return day


def _error_text(error: Dict[str, Any], labels: Dict[str, str] = FIELD_LABELS) -> Tuple[str, str]:
    loc = [str(part) for part in error.get("loc", ())]
    name = loc[0] if loc else ""
    label = labels.get(name, name or msg("请求"))
    if len(loc) > 1:
        label += "." + ".".join(loc[1:])
    kind, ctx = error.get("type", ""), error.get("ctx") or {}
    if kind == "missing":
        text = msg("{label}不能为空", label=label)
    elif kind == "extra_forbidden":
        text = msg("不认识的字段 {name}", name=name)
    elif kind == "greater_than":
        text = msg("{label}必须大于 {gt}", label=label, gt=ctx.get('gt'))
    elif kind == "greater_than_equal":
        text = msg("{label}不能小于 {ge}", label=label, ge=ctx.get('ge'))
    elif kind == "less_than":
        text = msg("{label}必须小于 {lt}", label=label, lt=ctx.get('lt'))
    elif kind == "less_than_equal":
        text = msg("{label}不能大于 {le}", label=label, le=ctx.get('le'))
    elif kind in ("int_parsing", "int_type", "int_from_float"):
        text = msg("{label}必须是整数", label=label)
    elif kind in ("float_parsing", "float_type", "finite_number"):
        text = msg("{label}必须是有限的数字", label=label)
    elif kind in ("bool_parsing", "bool_type"):
        text = msg("{label}必须是 true 或 false", label=label)
    elif kind == "string_type":
        text = msg("{label}必须是文本", label=label)
    elif kind in ("dict_type", "model_type"):
        text = msg("{label}必须是对象", label=label)
    elif kind == "list_type":
        text = msg("{label}必须是列表", label=label)
    elif kind == "too_long":
        text = msg("{label}太长", label=label)
    elif kind == "literal_error":
        text = msg("{label}只能是 {expected}", label=label,
                   expected=msg(" 或 ").join(str(ctx.get("expected", "")).split(" or ")))
    elif kind == "value_error":
        # The exception itself: what pydantic makes of it is a plain text, without its English.
        text = label + ": " + (str(ctx["error"]) if "error" in ctx else error.get("msg", ""))
    else:
        text = msg("{label}格式不正确", label=label)
    return name, text


def error_text(error: Dict[str, Any], labels: Dict[str, str]) -> str:
    """One error of pydantic as a sentence, with the names of ``labels`` for the fields."""
    return _error_text(error, labels)[1]


def validation_error(exc: ValidationError) -> UserError:
    errors = [dict(zip(("field", "message"), _error_text(item))) for item in exc.errors()]
    return UserError(msg("；").join(item["message"] for item in errors) or msg("请求格式不正确"), 422, errors)


def parse_spec(body: Any) -> RunSpec:
    if not isinstance(body, dict):
        raise UserError(msg("请求体必须是 JSON 对象"))
    try:
        return RunSpec.model_validate(body)
    except ValidationError as exc:
        raise validation_error(exc) from None


_CJK = re.compile(r"[\u4e00-\u9fff]")


def planning(method):
    """Planning only checks the request. A ValueError, TypeError, LookupError or
    ArithmeticError that a check did not phrase as a UserError is still the request's
    fault: it becomes a 422 with a Chinese message (logged by class), never a 500."""
    @functools.wraps(method)
    def wrapper(*args, **kwargs):
        try:
            return method(*args, **kwargs)
        except UserError:
            raise
        except (ValueError, TypeError, LookupError, ArithmeticError) as exc:
            logger.warning("[Backtest] request refused while planning (%s)", type(exc).__name__, exc_info=True)
            text = str(exc)
            message = text if _CJK.search(text) and len(text) <= 300 else msg("请求参数不正确，请检查后重试")
            raise UserError(message, 422) from None
    return wrapper
