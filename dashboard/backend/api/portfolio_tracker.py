"""
投资组合跟踪器 API — 读取 portfolio/ 目录的快照和持仓数据
"""
import asyncio, json, math, os, glob
from pathlib import Path
from typing import Optional, List
from datetime import datetime
import re
from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel

from core.market.names import name_groups
from core.portfolio_days import worded
from core.texts import current, msg

router = APIRouter()

PORTFOLIO_DIR = os.environ.get(
    "PORTFOLIO_DIR",
    str(Path(__file__).resolve().parent.parent.parent.parent / "engine" / "portfolio"),
)


def _valid_date(value: str) -> bool:
    if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        return False
    try:
        datetime.strptime(value, "%Y-%m-%d")
        return True
    except ValueError:
        return False


def _validate_date(value):
    if value is not None and not _valid_date(value):
        raise HTTPException(status_code=422, detail=msg("日期必须为有效的 YYYY-MM-DD"))


def _dated_files(directory):
    return sorted(path for path in glob.glob(os.path.join(directory, "*.json"))
                  if _valid_date(Path(path).stem))


def _unavailable_return(row: dict) -> dict:
    """The engine leaves a percentage empty when its base is not positive, and a change empty without an earlier day.

    return_pct needs positive contributed capital; the daily changes need a
    positive previous total value. The first snapshot has nothing to compare
    with, so its daily, capital and market changes are unavailable too.
    """
    for key in ("return_pct", "daily_change_pct", "market_daily_change_pct",
                "daily_change", "capital_change", "market_daily_change"):
        if row.get(key) == "":
            row[key] = None
    return row


def _change_pct(change, base):
    """A change as a percentage of its starting value; None unless that value is positive."""
    return round(change / base * 100, 2) if base > 0 else None


FLOW_TOLERANCE = 1      # CNY: a stored flow further from the change of the contributed capital is wrong


def _amount(value):
    """A finite number, or None (the engine's empty field, a damaged one)."""
    return value if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) else None


def _history_rows(csv_path: str) -> List[dict]:
    """The rows of history.csv, oldest first; the last one of a repeated date wins. The first eight columns are
    required, so old 8-column and new 11-column rows both count; a row without a day or an amount is left out."""
    rows = {}
    with open(csv_path, "r") as f:
        header = f.readline().strip().split(",")
        for line in f:
            vals = line.strip().split(",")
            if len(vals) < 8:
                continue
            row = {}
            for h, v in zip(header, vals):
                try:
                    row[h] = v if h == "date" else float(v)
                except ValueError:
                    row[h] = v
                if isinstance(row[h], float) and not math.isfinite(row[h]):
                    row[h] = ""      # nan or inf: as good as empty, and not valid JSON
            if (_valid_date(str(row.get("date", ""))) and _amount(row.get("total_value")) is not None
                    and _amount(row.get("total_cost")) is not None):
                rows[row["date"]] = _unavailable_return(row)
    return [rows[day] for day in sorted(rows)]


def _with_flow(row: dict, previous: Optional[dict]) -> dict:
    """The day's flow and flow-adjusted change, checked against the row before.

    A day's flow is the change of the contributed capital. A stored ``capital_change`` more than ``FLOW_TOLERANCE``
    away from it (some days carry one) is replaced, together with the market change that was computed from it, and the
    row says so with ``flow_recomputed``; a row without one (the old eight columns) gets it without that mark. Nothing
    is written to the file. Without a row before, or without the day's own change, the market change is unavailable.
    """
    stored = _amount(row.get("capital_change"))
    if previous is None:
        for key in ("capital_change", "market_daily_change", "market_daily_change_pct"):
            row.setdefault(key, None)
        return row
    flow = row["total_cost"] - previous["total_cost"]
    if stored is not None and abs(stored - flow) <= FLOW_TOLERANCE and _amount(row.get("market_daily_change")) is not None:
        return row
    row["capital_change"] = round(flow, 2)
    if _amount(row.get("daily_change")) is None:
        row["market_daily_change"] = row["market_daily_change_pct"] = None
    else:
        change = row["total_value"] - previous["total_value"] - flow
        row["market_daily_change"] = round(change, 2)
        row["market_daily_change_pct"] = _change_pct(change, previous["total_value"])
    if stored is not None and abs(stored - flow) > FLOW_TOLERANCE:
        row["flow_recomputed"] = True
    return row


def _read_json(path: str):
    """Read and parse a JSON file."""
    if not os.path.exists(path):
        return None
    with open(path, "r") as f:
        return json.load(f)


@router.get("/dates")
async def list_dates():
    """列出所有有数据的日期（快照文件 + history.csv 的并集）"""
    dates_set = set()

    # From snapshot files
    snap_dir = os.path.join(PORTFOLIO_DIR, "snapshots")
    for f in glob.glob(os.path.join(snap_dir, "*.json")):
        dates_set.add(Path(f).stem)

    # From history.csv
    csv_path = os.path.join(PORTFOLIO_DIR, "history.csv")
    if os.path.exists(csv_path):
        with open(csv_path, "r") as f:
            header = f.readline().strip().split(",")
            date_idx = header.index("date") if "date" in header else 0
            for line in f:
                parts = line.strip().split(",")
                if parts and len(parts) > date_idx:
                    dates_set.add(parts[date_idx])

    dates = sorted((day for day in dates_set if _valid_date(day)), reverse=True)
    return {"dates": dates, "count": len(dates)}


def _build_synthetic_snapshot(target_date: str) -> Optional[dict]:
    """Build a synthetic snapshot from CSV history + closest real snapshot when JSON is missing."""
    csv_path = os.path.join(PORTFOLIO_DIR, "history.csv")
    if not os.path.exists(csv_path):
        return None

    rows = _history_rows(csv_path)
    target_idx = next((i for i, row in enumerate(rows) if row["date"] == target_date), None)
    if target_idx is None:
        return None
    target_row = _with_flow(rows[target_idx], rows[target_idx - 1] if target_idx > 0 else None)

    # The month's figures: from the last row before the month, or the first row of all when tracking began in it.
    first_month_idx = next(i for i, row in enumerate(rows) if row["date"][:7] == target_date[:7])
    month_start = rows[max(first_month_idx - 1, 0)]
    month_start_value = month_start["total_value"]
    month_change = target_row["total_value"] - month_start_value
    month_market_change = month_change - (target_row["total_cost"] - month_start["total_cost"])
    month_return_pct = _change_pct(month_market_change, month_start_value)

    prev_date = rows[target_idx - 1]["date"] if target_idx > 0 else None
    prev_value = rows[target_idx - 1]["total_value"] if target_idx > 0 else None

    summary = {
        "total_value": target_row["total_value"],
        "total_cost": target_row["total_cost"],
        "total_profit": target_row.get("total_profit"),
        "total_return_pct": target_row.get("return_pct"),
        "prev_date": prev_date,
        "prev_total_value": prev_value,
        "daily_change": target_row.get("daily_change"),
        "daily_change_pct": target_row.get("daily_change_pct"),
        "capital_change": target_row["capital_change"],
        "market_daily_change": target_row["market_daily_change"],
        "market_daily_change_pct": target_row["market_daily_change_pct"],
        "max_drawdown_pct": target_row.get("max_drawdown_pct"),
        "month_start_value": month_start_value,
        "month_change": month_change,
        "month_market_change": month_market_change,
        "month_return_pct": month_return_pct,
        # Not computed here: unavailable, never 0. /api/tracker/performance has them.
        "sharpe_ratio": None,
        "volatility_annual": None,
        "win_rate": None,
        "avg_win_pct": None,
        "avg_loss_pct": None,
        "profit_loss_ratio": None,
        "trading_days": target_idx + 1,
    }

    # Try loading the closest snapshot's group data (for positions display)
    snap_dir = os.path.join(PORTFOLIO_DIR, "snapshots")
    snap_files = _dated_files(snap_dir)
    groups = {}
    fx_rates = {}
    closest = None
    for sf in reversed(snap_files):
        sd = os.path.basename(sf).replace(".json", "")
        if sd <= target_date:
            closest = sf
            break
    if closest:
        cs = _read_json(closest)
        if cs:
            groups = cs.get("groups", {})
            fx_rates = cs.get("fx_rates", {})

    return {
        "date": target_date,
        "generated_at": f"{target_date}T00:00:00 (synthetic)",
        "fx_rates": fx_rates,
        "groups": groups,
        "summary": summary,
        "synthetic": True,
        "positions_as_of": Path(closest).stem if closest else None,
        "data_quality": {"status": "estimated", "reason": "Summary from history; positions from an earlier snapshot"},
    }


def _with_words(snapshot: dict) -> dict:
    """The snapshot as it is; for an English page the reasons the engine stored in Chinese can be translated again, and
    the summary's have the Chinese beside them (a row's get it from ``core.texts.ORIGINALS``)."""
    if current.get() != "en":
        return snapshot
    for group in (snapshot.get("groups") or {}).values():
        for position in group.get("positions") or []:
            if isinstance(position.get("estimated_reason"), str):
                position["estimated_reason"] = worded(position["estimated_reason"])
    summary = snapshot.get("summary") or {}
    if isinstance(summary.get("estimated_reasons"), list):
        stored = [str(reason) for reason in summary["estimated_reasons"]]
        summary.update(estimated_reasons=[worded(reason) for reason in stored], estimated_reasons_original=stored)
    return snapshot


@router.get("/snapshot")
async def get_snapshot(date: Optional[str] = Query(None, description="日期 YYYY-MM-DD，默认最新")):
    """获取指定日期的快照"""
    snap_dir = os.path.join(PORTFOLIO_DIR, "snapshots")

    _validate_date(date)
    if date:
        path = os.path.join(snap_dir, f"{date}.json")
    else:
        available = await list_dates()
        if not available["dates"]:
            raise HTTPException(status_code=404, detail=msg("没有快照数据"))
        date = available["dates"][0]
        path = os.path.join(snap_dir, f"{date}.json")

    data = _read_json(path)
    if not data and date:
        # Snapshot file missing — build synthetic from CSV + closest snapshot
        data = _build_synthetic_snapshot(date)
    if not data:
        raise HTTPException(status_code=404, detail=msg("快照不存在: {date}", date=date))
    await asyncio.to_thread(name_groups, data.get("groups"))
    return _with_words(data)


@router.get("/holdings")
async def get_holdings(date: Optional[str] = Query(None, description="日期 YYYY-MM-DD，默认最新")):
    """获取指定日期的持仓"""
    holdings_dir = os.path.join(PORTFOLIO_DIR, "holdings")

    _validate_date(date)
    if date:
        path = os.path.join(holdings_dir, f"{date}.json")
    else:
        files = _dated_files(holdings_dir)
        if not files:
            raise HTTPException(status_code=404, detail="没有持仓数据")
        path = files[-1]

    data = _read_json(path)
    if not data:
        raise HTTPException(status_code=404, detail=f"持仓不存在: {date}")
    return data


@router.get("/history")
def get_history(limit: int = Query(365, ge=1, le=1000)):
    """获取历史时序数据（从 history.csv 读取）"""
    csv_path = os.path.join(PORTFOLIO_DIR, "history.csv")
    if not os.path.exists(csv_path):
        # Fall back to reading all snapshots
        history = []
        for f in _dated_files(os.path.join(PORTFOLIO_DIR, "snapshots")):
            data = _read_json(f)
            s = data.get("summary") if data else None
            if not s or _amount(s.get("total_value")) is None or _amount(s.get("total_cost")) is None:
                continue
            row = {
                "date": data["date"],
                "total_value": s["total_value"],
                "total_cost": s["total_cost"],
                "total_profit": s.get("total_profit"),
                "return_pct": s.get("total_return_pct"),
                "daily_change": s.get("daily_change"),
                "daily_change_pct": s.get("daily_change_pct"),
                "max_drawdown_pct": s.get("max_drawdown_pct"),
                "capital_change": s.get("capital_change"),
                "market_daily_change": s.get("market_daily_change"),
                "market_daily_change_pct": s.get("market_daily_change_pct"),
                **_estimate_marks(s),
            }
            history.append(_with_flow(row, history[-1] if history else None))
        history = history[-limit:]
        return {"history": history, "count": len(history)}

    history = _history_rows(csv_path)
    by_day = {row["date"]: row for row in history}

    # The snapshots' own figures where there are any, and whether they rest on an estimate
    for f in _dated_files(os.path.join(PORTFOLIO_DIR, "snapshots")):
        s = _read_json(f)
        row = by_day.get(s.get("date", "")) if s and "summary" in s else None
        if row is None:
            continue
        sm = s["summary"]
        if "market_daily_change" in sm:
            row["market_daily_change"] = sm["market_daily_change"]
            row["market_daily_change_pct"] = sm.get("market_daily_change_pct")
            row["capital_change"] = sm.get("capital_change")
        row.update(_estimate_marks(sm))

    # Both can carry a wrong flow: the change of the contributed capital decides.
    for i, row in enumerate(history):
        _with_flow(row, history[i - 1] if i > 0 else None)

    return {"history": history[-limit:], "count": len(history)}


def _estimate_marks(summary: dict) -> dict:
    """``estimated`` and ``estimated_reasons`` of a snapshot that rests on an estimated input, else nothing.

    The engine records them (``portfolio_snapshot.calculate_snapshot``); a history row gets them only from
    its day's snapshot file, so a row without one carries no mark.
    """
    if summary.get("estimated") is not True:
        return {}
    reasons = summary.get("estimated_reasons")
    return {"estimated": True, "estimated_reasons": [str(r) for r in reasons] if isinstance(reasons, list) else []}


@router.get("/config")
async def get_config():
    """获取配置信息（组别定义等）"""
    config = _read_json(os.path.join(PORTFOLIO_DIR, "config.json"))
    if not config:
        raise HTTPException(status_code=404, detail="配置文件不存在")
    # 不返回敏感信息
    safe_config = {
        "groups": config.get("groups", {}),
        "currency_map": config.get("currency_map", {}),
    }
    return safe_config


@router.get("/summary")
async def get_summary():
    """获取最新的投资组合摘要（用于 Dashboard 展示）"""
    snap_dir = os.path.join(PORTFOLIO_DIR, "snapshots")
    files = _dated_files(snap_dir)
    if not files:
        return {
            "date": None,
            "total_value": 0,
            "total_cost": 0,
            "total_profit": 0,
            "total_return_pct": 0,
            "daily_change": 0,
            "daily_change_pct": 0,
            "groups": {},
        }

    latest = _read_json(files[-1])
    if not latest:
        raise HTTPException(status_code=500, detail="无法读取最新快照")

    s = latest.get("summary", {})
    groups_summary = {}
    for gname, gdata in latest.get("groups", {}).items():
        groups_summary[gname] = {
            "total_value": gdata.get("total_value", 0),
            "cost_basis": gdata.get("cost_basis", 0),
            "profit": gdata.get("profit", 0),
            "return_pct": gdata.get("return_pct", 0),
            "positions_count": len(gdata.get("positions", [])),
        }

    return {
        "date": latest.get("date"),
        "total_value": s.get("total_value", 0),
        "total_cost": s.get("total_cost", 0),
        "total_profit": s.get("total_profit", 0),
        "total_return_pct": s.get("total_return_pct", 0),
        "daily_change": s.get("daily_change", 0),
        "daily_change_pct": s.get("daily_change_pct", 0),
        "market_daily_change": s.get("market_daily_change", s.get("daily_change", 0)),
        "market_daily_change_pct": s.get("market_daily_change_pct", s.get("daily_change_pct", 0)),
        "capital_change": s.get("capital_change", 0),
        "max_drawdown_pct": s.get("max_drawdown_pct", 0),
        "month_change": s.get("month_change", 0),
        "month_market_change": s.get("month_market_change", s.get("month_change", 0)),
        "month_return_pct": s.get("month_return_pct", 0),
        "groups": groups_summary,
    }


@router.get("/group/{group_name}")
async def get_group_detail(group_name: str, date: Optional[str] = Query(None)):
    """获取特定组别的详细数据"""
    snap_dir = os.path.join(PORTFOLIO_DIR, "snapshots")

    _validate_date(date)
    if date:
        path = os.path.join(snap_dir, f"{date}.json")
    else:
        files = _dated_files(snap_dir)
        if not files:
            raise HTTPException(status_code=404, detail="没有快照数据")
        path = files[-1]

    data = _read_json(path)
    if not data:
        raise HTTPException(status_code=404, detail="快照不存在")

    groups = data.get("groups", {})
    if group_name not in groups:
        raise HTTPException(status_code=404, detail=f"组别不存在: {group_name}")

    await asyncio.to_thread(name_groups, {group_name: groups[group_name]})
    return {
        "date": data["date"],
        "group_name": group_name,
        "fx_rates": data.get("fx_rates", {}),
        **groups[group_name]
    }
