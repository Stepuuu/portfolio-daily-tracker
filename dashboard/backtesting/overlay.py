"""Two to five runs over each other (``Overlay`` of the pages contract): their net values, their figures, and what is not the same in all of them."""
from __future__ import annotations

import logging
from datetime import date
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from backtesting.analyzer.measures import compared
from backtesting.run_plan import display_names
from backtesting.run_settings import method_line
from core.texts import msg

logger = logging.getLogger(__name__)


def overlay(ids: Sequence[str], find: Callable[[str], Any]) -> Dict[str, Any]:
    """``find``: run id -> the task of a finished run, saved or not (BacktestService.find)."""
    found, missing = [], []
    for run_id in ids:
        task = find(run_id)
        result = task.result if task is not None and task.status == "completed" else None
        if result and result.get("core"):
            found.append(result)
        else:
            missing.append(run_id)
    runs = [_run(result) for result in found]
    return {"runs": runs, "differences": _differences(found), "warnings": _warnings(found), "missing": missing}


def _run(result: Dict[str, Any]) -> Dict[str, Any]:
    facts, series = result["facts"], result["series"]
    base, capital = max(series["window"] - 1, 0), series["capital"]
    net = [None if value is None or not capital else round(value / capital, 6) for value in series["equity"][base:]]
    title = method_line(facts["strategy"]["name"] or facts["ticker"], result["settings"])
    own, hold = result["core"]["strategy"].get("total_return"), (compared(result["core"]) or {}).get("total_return")
    return {
        "run_id": result["run_id"], "title": title, "ticker": facts["ticker"], "name": _name(facts), "currency": result["currency"], "era": result["era"],
        "settings": result["settings"], "core": {**result["core"]["strategy"], "label": title}, "trust": (result.get("trust") or {}).get("verdict"),
        "dates": series["dates"][base:], "net": net, "source_sha256": result.get("source_sha256"), "source": result.get("source"),
        "data_sha256": (result.get("manifest") or {}).get("data_sha256"), "excess": None if own is None or hold is None else round(own - hold, 6)}


def _name(facts: Dict[str, Any]) -> Optional[str]:
    """The name of the run, or the one that is known by now."""
    return facts.get("name") or display_names([facts["ticker"]]).get(facts["ticker"])


def _differences(results: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """The settings that are not the same everywhere, the stock and the method first. A setting that a run does not have is null."""
    rows: Dict[Tuple[str, str], Dict[str, Any]] = {}

    def note(key: str, label: str, at: int, text: Optional[str], group: str = "") -> None:
        rows.setdefault((group, key), {"key": key, "label": label, "values": [None] * len(results)})["values"][at] = text

    for at, result in enumerate(results):
        facts = result["facts"]
        note("ticker", msg("股票"), at, _name(facts) or facts["ticker"])
        note("method", msg("方法"), at, facts["strategy"]["name"])
        if result.get("source_sha256"):
            note("source", msg("策略内容"), at, result["source_sha256"][:8])
        for setting in result["settings"]:
            note(setting["key"], setting["label"], at, setting["text"], setting["group"])
    return [row for row in rows.values() if len({str(value) for value in row["values"]}) > 1]


#: Days that runs of "the same" period may begin or end apart: the holidays of two exchanges, a run made a week later.
NEAR = 10


def _apart(days: Sequence[Optional[str]]) -> bool:
    """True when the days lie more than NEAR days from each other, or one of them is not known."""
    if None in days or not days:
        return len(set(days)) > 1
    found = sorted(date.fromisoformat(str(day)[:10]) for day in days)
    return (found[-1] - found[0]).days > NEAR


def _warnings(results: List[Dict[str, Any]]) -> List[str]:
    out = []
    if any(_apart([result["facts"].get(end) for result in results]) for end in ("first_date", "last_date")):
        out.append(msg("几次回测的日期不一样，收益不能直接比较。"))
    if len({result["currency"] for result in results}) > 1:
        out.append(msg("几次回测的货币不一样，没有换算汇率。"))
    by_ticker: Dict[str, set] = {}
    for result in results:
        manifest = result.get("manifest") or {}
        traded = next(iter(manifest.get("coverage") or []), {})
        if traded.get("sha256"):
            same = " ".join(str(part) for part in (result["facts"]["ticker"], manifest.get("data_hash_version"), traded.get("first"), traded.get("last")))
            by_ticker.setdefault(same, set()).add(traded["sha256"])
    if any(len(hashes) > 1 for hashes in by_ticker.values()):
        out.append(msg("同一只股票用的行情不一样：两次之间行情更新过。"))
    if any(result["era"] == "legacy" for result in results) and any(result["era"] == "current" for result in results):
        out.append(msg("其中有旧版本的结果，当时的价格口径不同，不能和新的比较。"))
    elif any(result["era"] == "legacy" for result in results):
        out.append(msg("这些都是旧版本的结果，收益不可靠。"))
    return out
