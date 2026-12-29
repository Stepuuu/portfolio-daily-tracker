"""Portfolio weights in a short-lived strategy process. Accounting stays in the parent."""
from __future__ import annotations

import inspect
import math
from numbers import Real
from typing import Any, Callable, Dict, Mapping, Optional, Sequence, Set, Tuple

import pandas as pd

from backtesting import sandbox
from backtesting.contracts import StrategyError
from backtesting.portfolio.calendar import account_days
from backtesting.portfolio.contracts import Holding
from backtesting.run_plan import Planner
from backtesting.run_spec import UserError
from backtesting.strategies import static_check
from core.texts import msg

Weights = Optional[Dict[str, float]]


def validate(source: str) -> None:
    Planner._code_allowed()
    report = static_check.check(source, strategy="weights")
    if report.form != "portfolio" and not any(p["kind"] in {"syntax", "import"} for p in report.problems):
        raise UserError(msg("请定义 weights(closes) 函数。"), field="method")
    for problem in report.problems:
        if problem["level"] == "error":
            raise UserError(problem["message"], problem=problem, field="method")


def _columns(stocks: Sequence[Holding], last: str) -> dict:
    """Union of available sessions. Pre-listing prices are unknown; a closed market has no turnover."""
    days = [d for d in account_days(stocks) if d <= last]
    index = pd.DatetimeIndex(days)
    closes, turnover = {}, {}
    for stock in stocks:
        market = stock.market
        raw = market.raw
        signal = (raw["close"] * market.factors).reindex(index, method="ffill")
        closes[stock.ticker] = [float(x) if pd.notna(x) else None for x in signal]
        traded = raw["amount"].where(raw["amount"] > 0, raw["close"] * raw["volume"])
        turnover[stock.ticker] = traded.reindex(index).fillna(0).astype(float).tolist()
    return {"days": days, "closes": closes, "turnover": turnover}


def _checked(value: Any, tickers: Set[str]) -> Weights:
    if value is None:
        return None
    if not isinstance(value, dict):
        raise StrategyError(msg("weights 应返回按证券代码列出的比例，或返回 None。"))
    if any(ticker not in tickers for ticker in value):
        raise StrategyError(msg("返回的比例包含名单外的证券代码。请使用 closes.columns 中的代码。"))
    if any(not isinstance(v, Real) or isinstance(v, bool) or not 0 <= v <= 1.000001 for v in value.values()):
        raise StrategyError(msg("每个比例都应是 0 到 1 的有限数字，请检查空值和负数。"))
    whole = math.fsum(value.values())
    if whole > 1.000001:
        raise StrategyError(msg("组合比例合计超过 100%。"))
    return {key: float(v) / max(whole, 1.0) for key, v in value.items()}


def run_in_child(module, payload: dict) -> dict:
    """Called only after the worker's guards and limits are in force."""
    days = payload["days"]
    index = pd.DatetimeIndex(days)
    closes = pd.DataFrame(payload["closes"], index=index, dtype=float)
    turnover = pd.DataFrame(payload["turnover"], index=index, dtype=float)
    tickers = set(closes.columns)
    ends = {day: i + 1 for i, day in enumerate(days)}
    held = dict.fromkeys(closes.columns, 0.0)
    answers, previous = {}, {}

    def through(frame, end):
        # Rebuild both axes too; pandas deep copies may still share the underlying DatetimeIndex data.
        return pd.DataFrame(frame.values[:end].copy(), columns=frame.columns.copy(deep=True),
                            index=frame.index[:end].copy(deep=True))

    def call(fn, signature, day, last):
        end = ends[day]
        args = dict(payload["params"])
        if "held" in signature.parameters:
            args["held"] = dict(last)
        if "turnover" in signature.parameters:
            args["turnover"] = through(turnover, end)
        series = through(closes, end)
        try:
            signature.bind(series, **args)
        except TypeError:
            raise StrategyError(msg("请核对 weights 的参数名及默认值。")) from None
        value = fn(series, **args)
        if isinstance(value, pd.DataFrame):
            if value.empty:
                raise StrategyError(msg("返回的表没有权重行，请返回 None 表示不调仓。"))
            value = value.iloc[-1]
        if isinstance(value, pd.Series):
            if not value.index.is_unique:
                raise StrategyError(msg("同一证券只能有一个目标比例。"))
            value = value.to_dict()
        return _checked(value, tickers)

    fn = module.fresh(0, portfolio=True)
    signature = inspect.signature(fn)
    for day in payload["decide"]:
        previous[day] = held
        weights = call(fn, signature, day, held)
        answers[day] = weights
        if weights is not None:
            held = {ticker: weights.get(ticker, 0.0) for ticker in closes.columns}
    logs, dropped = [row["text"] for row in module.logs], module.dropped
    # Re-run a spread of days backwards, with exactly the previous target supplied on that day.
    repeated = module.fresh(0, portfolio=True)
    signature = inspect.signature(repeated)
    dates = list(answers)
    sample = sorted({i * (len(dates) - 1) // 4 for i in range(5)}, reverse=True)
    for at in sample:
        day = dates[at]
        if call(repeated, signature, day, previous[day]) != answers[day]:
            raise StrategyError(msg("{day} 的权重重算不一致。请只用传入的行情和上次目标比例。", day=day))
    return {"weights": answers, "checked": len(sample), "logs": logs, "dropped": dropped}


def decisions(method: Mapping[str, Any], stocks: Sequence[Holding], days: Sequence[str], scheduled: Set[str],
              stop: Callable[[], bool] = lambda: False, *, timeout=60) -> Tuple[Dict[str, Weights], dict]:
    """Check the gate again just before dispatch. Only dated weights may cross back into the account."""
    validate(method["source"])
    dates = sorted(set(scheduled) | {days[-1]})
    payload = {"source": method["source"], "params": method.get("params", {}), "decide": dates, **_columns(stocks, days[-1])}
    try:
        answer = sandbox.run_job("portfolio", payload, timeout=timeout, should_stop=stop)
        returned = answer["weights"]
        if not answer["complete"] or not isinstance(returned, dict) or set(returned) != set(dates) or answer["checked"] != min(5, len(dates)):
            raise UserError(msg("没有收到完整的调仓结果，请重新运行。"), field="method")
        tickers = {stock.ticker for stock in stocks}
        result = {day: _checked(returned[day], tickers) for day in dates}
        return result, {key: answer[key] for key in ("logs", "dropped", "checked")}
    except sandbox.Stopped as exc:
        from backtesting.engine import RunCancelled
        raise RunCancelled(str(exc)) from exc
    except (StrategyError, sandbox.SandboxError) as exc:
        raise UserError(str(exc), field="method") from None
