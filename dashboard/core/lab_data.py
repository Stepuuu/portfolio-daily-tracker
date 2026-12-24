"""Explicit, immutable research datasets. No portfolio or account access."""
from __future__ import annotations

import contextlib
import io
import re
import sqlite3
from pathlib import Path
import numpy as np
import pandas as pd

from core.texts import msg

MAX_BYTES = 8 * 1024 * 1024
MAX_ROWS = 25000
MAX_SYMBOLS = 10
SYMBOL = re.compile(r"^[A-Za-z0-9][A-Za-z0-9.:_-]{0,31}$")
COLUMNS = ["open", "high", "low", "close", "volume"]


def validate_records(records):
    if not records or len(records) > MAX_ROWS:
        raise ValueError(msg("数据需要包含 1–{most} 行", most=MAX_ROWS))
    df = pd.DataFrame(records)
    required = {"date", "symbol", *COLUMNS}
    if not required.issubset(df.columns):
        raise ValueError(msg("需要 date,symbol,open,high,low,close,volume 列"))
    if set(df.columns) != required:
        raise ValueError(msg("请仅导入标准行情列，避免附带无关个人信息"))
    if df["symbol"].nunique() > MAX_SYMBOLS:
        raise ValueError(msg("每份数据最多包含 {most} 只股票", most=MAX_SYMBOLS))
    if not df["symbol"].map(lambda x: isinstance(x, str) and bool(SYMBOL.fullmatch(x))).all():
        raise ValueError(msg("股票代码格式无效"))
    if not df["date"].map(lambda x: isinstance(x, str) and bool(re.fullmatch(r"\d{4}-\d{2}-\d{2}", x))).all():
        raise ValueError(msg("日期需要使用 YYYY-MM-DD 格式"))
    dates = pd.to_datetime(df["date"], errors="coerce")
    if dates.isna().any():
        raise ValueError(msg("存在无效日期"))
    if df.duplicated(["symbol", "date"]).any():
        raise ValueError(msg("同一股票存在重复日期"))
    for _, group in df.groupby("symbol", sort=False):
        if not group["date"].is_monotonic_increasing:
            raise ValueError(msg("每只股票的日期必须递增；请先检查原始数据"))
    for col in COLUMNS:
        if df[col].map(lambda v: isinstance(v, bool)).any():
            raise ValueError(msg("行情不能包含布尔值"))
        df[col] = pd.to_numeric(df[col], errors="coerce")
    values = df[COLUMNS].to_numpy(dtype=float)
    if not np.isfinite(values).all() or np.abs(values).max() > 1e15:
        raise ValueError(msg("行情存在缺失值、非有限数或超出范围的数值"))
    if (df[COLUMNS[:4]] <= 0).any().any() or (df.volume < 0).any():
        raise ValueError(msg("价格必须为正，成交量不能为负"))
    if (df.high < df[["open", "close", "low"]].max(axis=1)).any() or (df.low > df[["open", "close", "high"]].min(axis=1)).any():
        raise ValueError(msg("最高价/最低价与开收盘价格不一致"))
    return df.sort_values(["symbol", "date"])[["date", "symbol", *COLUMNS]].to_dict("records")


def import_csv(content: bytes):
    if len(content) > MAX_BYTES:
        raise ValueError(msg("CSV 最大为 8 MB"))
    try:
        df = pd.read_csv(io.BytesIO(content), dtype={"date": str, "symbol": str}, encoding="utf-8-sig")
    except Exception as exc:
        raise ValueError(msg("无法读取 UTF-8 CSV，请使用标准行情模板")) from exc
    return validate_records(df.to_dict("records"))


def metadata(records, name, source, synthetic=False):
    dates = [row["date"] for row in records]
    return {"name": name, "source": source, "synthetic": synthetic,
            "symbols": sorted({r["symbol"] for r in records}), "rows": len(records),
            "start": min(dates), "end": max(dates), "frequency": "daily"}


def frames_from_records(records):
    df = pd.DataFrame(records)
    return {str(symbol): group.assign(date=pd.to_datetime(group.date)).set_index("date")[COLUMNS]
            for symbol, group in df.groupby("symbol", sort=True)}


def demo_records():
    rng = np.random.default_rng(20260912)
    dates = pd.bdate_range("2021-01-04", periods=900)
    records = []
    for symbol, phase in (("DEMO-A", 0), ("DEMO-B", 1)):
        volatility = .008 + .007 * (1 + np.sin(np.arange(len(dates)) / 35 + phase)) / 2
        close = 100 * np.exp(np.cumsum(rng.normal(.0002, volatility)))
        opening = close * np.exp(rng.normal(0, .003, len(dates)))
        for i, day in enumerate(dates):
            records.append({"date": day.strftime("%Y-%m-%d"), "symbol": symbol,
                            "open": float(opening[i]), "close": float(close[i]),
                            "high": float(max(opening[i], close[i]) * 1.006),
                            "low": float(min(opening[i], close[i]) * .994),
                            "volume": float(rng.integers(10000, 1000000))})
    return records


def _listing(symbol):
    """How the bar cache files a code as it was typed: ``(ticker, keys to look under, adjustable)``.

    The cache writes one key per listing (``SHA:600519``) and still reads the spellings older versions wrote
    (``600519``). A name the backtest cannot place is looked up as it stands.
    """
    from backtesting.data.symbols import SymbolError, resolve
    try:
        found = resolve(symbol)
    except SymbolError:
        return symbol, (symbol,), True
    return found.ticker, found.store_keys, found.adjustable


def _stored_key(db, keys, adjustment, start, end):
    """The key with most of the range, the current spelling on a tie. Series are never mixed: two stored at
    different times may be adjusted to different days."""
    marks = ",".join("?" * len(keys))
    held = dict(db.execute(f"SELECT symbol, COUNT(*) FROM daily_bars WHERE symbol IN ({marks}) AND adjust=?"
                           " AND date>=? AND date<=? GROUP BY symbol", (*keys, adjustment, start, end)))
    return max(keys, key=lambda key: held.get(key, 0)) if held else None


def cached_records(symbols, start, end, adjustment, database):
    """Open the existing bar cache read-only; never migrate or mutate it.

    Codes are read in any spelling the backtest takes; the records carry the listing's own ticker.
    """
    path = Path(database)
    if not path.is_file():
        raise ValueError(msg("本地尚无行情缓存，请导入 CSV 或下载所选股票行情"))
    records, typed = [], {}
    with contextlib.closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        for symbol in symbols:
            ticker, keys, adjustable = _listing(symbol)
            if ticker in typed:
                raise ValueError(msg("{first} 和 {second} 是同一只股票，请只填一个", first=typed[ticker], second=symbol))
            typed[ticker] = symbol
            # An index has no dividends or splits: it is stored once, unadjusted.
            adjust = adjustment if adjustable else ""
            key = _stored_key(db, keys, adjust, start, end)
            rows = db.execute("""SELECT date,open,high,low,close,volume FROM daily_bars
                WHERE symbol=? AND adjust=? AND date>=? AND date<=? ORDER BY date LIMIT ?""",
                (key, adjust, start, end, MAX_ROWS + 1)).fetchall() if key else []
            if not rows:
                raise ValueError(msg("所选区间缺少 {symbol} 的本地数据", symbol=symbol))
            records.extend({"symbol": ticker, **dict(zip(["date", *COLUMNS], row))} for row in rows)
    return validate_records(records)
