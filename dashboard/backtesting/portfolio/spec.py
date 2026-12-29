"""What a run with several stocks is asked for: the body of POST /portfolios/runs (``PortfolioBody`` of the pages contract), checked.

    parse(body) -> PortfolioSpec          UserError (422, Chinese, with the field) for anything it cannot be
    parse_now(body) -> (held, money)      the body of POST /portfolios/runs/{id}/now. It is kept nowhere, so no sentence repeats what is in it

What can only be said when the stocks are known (one that stands in the list twice) is said by plan.py."""
from __future__ import annotations

import math
from decimal import Decimal
from typing import Annotated, Any, Dict, List, Literal, Optional, Tuple, Union

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from backtesting.run_spec import UserError, error_text, parse_day
from core.texts import msg

LEAST, MOST = 2, 50
#: Sessions a method may look back.
LONGEST = 750
_LABELS = {
    "stocks": msg("股票"), "ticker": msg("股票代码"), "weight": msg("比例"), "method": msg("怎么分"), "kind": msg("怎么分"), "count": msg("拿几只"),
    "lookback": msg("天数"), "skip_falling": msg("不要在跌的"), "days": msg("均线天数"), "schedule": msg("调仓"), "every": msg("调仓"), "band": msg("偏离范围"),
    "period": msg("区间"), "start_date": msg("开始日期"), "end_date": msg("结束日期"), "capital": msg("本金"), "costs": msg("买卖的代价"),
    "cost_model": msg("买卖的代价"), "cost_times": msg("买卖的代价"), "exchange_cost": msg("换汇"), "by_market": msg("佣金和股息税"),
    "commission_buy": msg("买入佣金率"), "commission_sell": msg("卖出佣金率"), "min_commission": msg("最低佣金"), "dividend_tax": msg("股息税"),
    "leave_small": msg("小变动不动"), "benchmark": msg("对比指数"),
}


class _Part(BaseModel):
    model_config = ConfigDict(extra="forbid")


class StockAsked(_Part):
    ticker: str = Field(..., min_length=1, max_length=60, description="任意可识别写法: SHA:600519 / 600519 / 0700.HK / AAPL ...")
    weight: Optional[float] = Field(None, ge=0, le=1, allow_inf_nan=False, description="占多少, 0.2 是两成; 全部为 null: 各买一样多")


class Fixed(_Part):
    kind: Literal["fixed"]


class Top(_Part):
    kind: Literal["top"]
    count: int = Field(3, ge=1, le=MOST)
    lookback: int = Field(60, ge=2, le=LONGEST)
    skip_falling: bool = True


class Above(_Part):
    kind: Literal["above"]
    days: int = Field(200, ge=2, le=LONGEST)


class Score(_Part):
    kind: Literal["score"]
    count: int = Field(3, ge=1, le=MOST)
    lookback: int = Field(60, ge=2, le=LONGEST)
    trend: int = Field(120, ge=0, le=LONGEST)
    momentum: float = Field(1, ge=0, le=100, allow_inf_nan=False)
    volatility: float = Field(0.5, ge=0, le=100, allow_inf_nan=False)
    drawdown: float = Field(0.25, ge=0, le=100, allow_inf_nan=False)
    cap: float = Field(0.4, gt=0, le=1, allow_inf_nan=False)
    exposure: float = Field(1, gt=0, le=1, allow_inf_nan=False)
    skip_falling: bool = True


class Code(_Part):
    kind: Literal["code"]
    source: str = Field(min_length=1, max_length=50_000)
    name: str = Field("", max_length=80)
    lookback: int = Field(120, ge=2, le=LONGEST)
    params: Dict[str, Union[int, float]] = Field(default_factory=dict, max_length=32)

    @field_validator("params", mode="before")
    @classmethod
    def _params(cls, value):
        if not isinstance(value, dict) or any(
            not isinstance(k, str) or not k.isidentifier() or k in {"closes", "held", "turnover"} or len(k) > 64
            or type(v) not in (int, float) or abs(v) > 1e12 or not math.isfinite(v) for k, v in value.items()
        ):
            raise ValueError(msg("参数名须为有效变量名，参数值须为有限数字。"))
        return value


class ScheduleAsked(_Part):
    every: Literal["day", "week", "month", "quarter", "once"] = "month"
    band: Optional[float] = Field(None, ge=0, le=0.5, allow_inf_nan=False)


class MarketCosts(_Part):
    commission_buy: Optional[float] = Field(None, ge=0, lt=0.01, allow_inf_nan=False)
    commission_sell: Optional[float] = Field(None, ge=0, lt=0.01, allow_inf_nan=False)
    min_commission: Optional[float] = Field(None, ge=0, le=1000, allow_inf_nan=False)
    dividend_tax: Any = None

    @field_validator("dividend_tax")
    @classmethod
    def _tax(cls, value: Any) -> Any:
        from backtesting.run_spec import _word_or_rate
        return _word_or_rate(value, ("rule", "none"), 0.9, msg("只能是 rule、none 或 0 到 0.9 之间的税率"))


class CostsAsked(_Part):
    cost_model: Optional[Literal["fixed", "size", "none"]] = None
    cost_times: Optional[float] = Field(None, ge=0, le=10, allow_inf_nan=False)
    exchange_cost: float = Field(0.002, ge=0, le=0.05, allow_inf_nan=False)
    by_market: Dict[Literal["CN", "HK", "US"], MarketCosts] = Field(default_factory=dict)


class PortfolioSpec(_Part):
    stocks: List[StockAsked] = Field(..., max_length=500)
    method: Annotated[Union[Fixed, Top, Above, Score, Code], Field(discriminator="kind")]
    schedule: ScheduleAsked = Field(default_factory=ScheduleAsked)
    period: Literal["1y", "3y", "5y", "10y", "custom"] = "5y"
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    capital: Optional[float] = Field(None, gt=0, le=1e12, allow_inf_nan=False)
    costs: CostsAsked = Field(default_factory=CostsAsked)
    leave_small: float = Field(0.1, ge=0, le=0.5, allow_inf_nan=False)
    benchmark: str = Field("auto", max_length=60)

    @field_validator("start_date", "end_date")
    @classmethod
    def _date(cls, value: Optional[str]) -> Optional[str]:
        return None if value in (None, "") else parse_day(value).isoformat()


def _look(spec: PortfolioSpec) -> None:
    """What the fields say together."""
    count, method, schedule = len(spec.stocks), spec.method, spec.schedule
    if count == 1:
        raise UserError(msg("只有一只股票，请用“一只股票”。"), field="stocks")
    if not count:
        raise UserError(msg("先选股票，至少两只。"), field="stocks")
    if count > MOST:
        raise UserError(msg("最多 {most} 只，现在有 {count} 只。", most=MOST, count=count), field="stocks")
    if method.kind == "code":
        from backtesting.portfolio.own_code import validate
        validate(method.source)
    if method.kind == "score":
        if not (method.momentum or method.volatility or method.drawdown):
            raise UserError(msg("至少选一个有权重的因子。"), field="method")
        if method.trend == 1:
            raise UserError(msg("均线至少需要两个交易日，填 0 可关闭。"), field="method")
    typed = [stock.weight for stock in spec.stocks if stock.weight is not None]
    if typed and method.kind != "fixed":
        raise UserError(msg("只有“固定比例”才填每只占多少。"), field="stocks")
    if typed and len(typed) < count:
        raise UserError(msg("还有 {count} 只没有填占多少。", count=count - len(typed)), field="stocks")
    whole = sum((Decimal(repr(weight)) for weight in typed), Decimal(0)) * 100
    if whole > 100:
        raise UserError(msg("加起来是 {sum}%，不能超过 100%。", sum=f"{whole.normalize():f}"), field="stocks")
    if typed and not whole:
        raise UserError(msg("比例都是 0，什么也不会买。"), field="stocks")
    if method.kind in ("top", "score") and method.count > count:
        raise UserError(msg("名单里只有 {count} 只", count=count) + msg("。"), field="method")
    if schedule.every == "day" and not schedule.band and method.kind not in ("code", "score"):
        raise UserError(msg("每天都调仓只会多付费用。请选每周、每月，或者设一个偏离范围。"), field="schedule")
    if schedule.band and method.kind != "fixed":
        raise UserError(msg("偏离范围只能和“各买一样多”或者“固定比例”一起用。"), field="schedule")
    if schedule.band and schedule.every != "day":
        raise UserError(msg("设了偏离范围就是每天收盘后看，不能再选每周、每月。"), field="schedule")


def _refusal(exc: ValidationError) -> UserError:
    """``run_spec.validation_error`` for fields that lie in one another: the sentence names the innermost, ``field`` the outermost."""
    errors = []
    for item in exc.errors():
        names = [str(part) for part in item.get("loc", ()) if isinstance(part, str)] or [""]
        shown = {**item, "loc": (names[-1],)}
        if item.get("type") in ("union_tag_invalid", "union_tag_not_found"):
            shown = {**item, "loc": ("method",), "type": "literal_error", "ctx": {"expected": "'fixed' or 'top' or 'above' or 'score' or 'code'"}}
        errors.append({"field": names[0], "message": error_text(shown, _LABELS)})
    return UserError(msg("；").join(item["message"] for item in errors) or msg("请求格式不正确"), 422, errors)


def parse(body: Any) -> PortfolioSpec:
    if not isinstance(body, dict):
        raise UserError(msg("请求体必须是 JSON 对象"))
    try:
        spec = PortfolioSpec.model_validate(body)
    except ValidationError as exc:
        raise _refusal(exc) from None
    _look(spec)
    return spec


def _amount(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) and 0 <= value <= 1e12


def parse_now(body: Any) -> Tuple[Dict[str, int], Decimal]:
    """({ticker as it was sent: whole shares}, the money on top)."""
    if not isinstance(body, dict) or set(body) - {"held", "money"} or not isinstance(body.get("held", {}), dict):
        raise UserError(msg("请求体只能有 held（每只股票的股数）和 money（另外投入）"))
    held, money = body.get("held", {}), body.get("money")
    if len(held) > 2000 or not all(_amount(shares) and float(shares).is_integer() for shares in held.values()):
        raise UserError(msg("持股要写成整数的股数。"), field="held")
    if money is not None and not _amount(money):
        raise UserError(msg("另外投入要是 0 或者更大的数。"), field="money")
    return {ticker: int(shares) for ticker, shares in held.items()}, Decimal(repr(money or 0))
