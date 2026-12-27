"""Indicator lines over stored bars, for the data page: "sma:20,boll:20:2,rsi:14".

A line is worked out on every stored bar, not only on the days shown, so its first value on the page is the one a strategy would have
seen there, and every value is in the prices (or shares) of its own day, as in ``Series.indicators`` of a run."""
from __future__ import annotations

import math
from typing import Any, Dict, List, Sequence, Tuple

import numpy as np
import pandas as pd

from backtesting.strategies.indicators import INDICATORS, Arg, Indicator, args_of, as_of, line
from core.texts import msg

MOST = 5
#: What can be asked for, and the indicators of strategies/indicators.py it draws.
NAMES: Dict[str, Tuple[str, ...]] = {
    "sma": ("sma",), "ema": ("ema",), "boll": ("boll_upper", "boll_mid", "boll_lower"), "highest": ("highest",), "lowest": ("lowest",),
    "macd": ("macd_dif", "macd_dea", "macd_hist"), "rsi": ("rsi",), "kdj": ("kdj_k", "kdj_d"), "atr": ("atr",), "volume_sma": ("volume_sma",)}

Asked = Tuple[Indicator, Dict[str, float]]


class LineError(ValueError):
    """What was asked for cannot be drawn. The message is a sentence for people."""


def parse(text: str) -> List[Asked]:
    """The indicators and their numbers; numbers that are left out are the usual ones. The same line twice is drawn once."""
    wanted = [part.strip().lower() for part in (text or "").split(",") if part.strip()]
    if len(wanted) > MOST:
        raise LineError(msg("一次最多画 {most} 种指标，这里有 {count} 种", most=MOST, count=len(wanted)))
    out: Dict[str, Asked] = {}
    for part in wanted:
        name, *numbers = part.split(":")
        if name not in NAMES:
            raise LineError(msg("不认识指标 {name}；可以画的有 {known}", name=name[:30], known=", ".join(NAMES)))
        for id_ in NAMES[name]:
            item = INDICATORS[id_]
            args = _numbers(name, item.args, numbers)
            out.setdefault(item.key(args), (item, args))
    return list(out.values())


def _numbers(name: str, known: Sequence[Arg], given: Sequence[str]) -> Dict[str, float]:
    if len(given) > len(known):
        raise LineError(msg("{name} 最多有 {count} 个数字：{labels}", name=name, count=len(known), labels=msg("、").join([arg.label for arg in known])))
    out = {}
    for arg, text in zip(known, given):
        try:
            value = float(text)
        except ValueError:
            value = math.nan
        if not math.isfinite(value) or arg.whole and value != int(value):
            raise LineError(msg("{name} 的{label}要写数字，例如 {example}", name=name, label=arg.label, example=f"{arg.default:g}"))
        if not arg.min <= value <= arg.max:
            raise LineError(msg("{name} 的{label}要在 {low} 到 {high} 之间", name=name, label=arg.label, low=f"{arg.min:g}", high=f"{arg.max:g}"))
        out[arg.key] = int(value) if arg.whole else value
    return {arg.key: out.get(arg.key, arg.default) for arg in known}


def growth_table(raw: pd.DataFrame, factor: np.ndarray, share_factor: np.ndarray) -> pd.DataFrame:
    """The bars without the steps of dividends and splits: prices x F, volume / S."""
    out = raw[["open", "high", "low", "close"]].mul(factor, axis=0)
    out["volume"] = raw["volume"].to_numpy(dtype=float) / share_factor
    out["amount"] = raw["amount"].to_numpy(dtype=float) if "amount" in raw else np.nan
    return out


def drawn(asked: Sequence[Asked], raw: pd.DataFrame, factor: pd.Series, share_factor: pd.Series, days: pd.DatetimeIndex) -> List[Dict[str, Any]]:
    """Rows of ``Series.indicators``: the lines on ``days``, worked out on all of ``raw`` (traded bars; F and S on its days). A day of
    ``days`` that ``raw`` does not have is empty."""
    if not asked:
        return []
    growth, shares = factor.to_numpy(dtype=float), share_factor.to_numpy(dtype=float)
    table = growth_table(raw, growth, shares)
    at = raw.index.get_indexer(days)
    out = []
    for item, args in asked:
        seen = as_of(item.make(table, **args_of(item, args)).to_numpy(dtype=float), item.scale, growth, shares)
        row = line(item, args, np.where(at >= 0, seen[at], np.nan))
        out.append({**row, "values": _rounded(row["values"], item.scale == "price")})
    return out


def _rounded(values: Sequence[Any], price: bool) -> List[Any]:
    """Prices with 4 places, everything else with 6 digits."""
    if price:
        return [None if value is None else round(value, 4) for value in values]
    return [None if value is None else float(f"{value:.6g}") for value in values]
