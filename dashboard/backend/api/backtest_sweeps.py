"""Searches under /api/backtest/sweeps: 一个方法的多组参数 (训练期挑选, 样本外检验), 或一种设置在很多股票上 (grid 留空). 最近 50 次留在回测历史的数据库里."""
import asyncio
from typing import Optional

from fastapi import APIRouter, Request

from backend.api.backtest_shared import PlainBodies, _json_body, _user_error, run_service
from backend.language import Answer
from backtesting import sweep as sweep_module
from backtesting.history import sweeps as kept_sweeps
from backtesting.service import UserError
from core.texts import msg

router = APIRouter(route_class=PlainBodies)
_SWEEPS: Optional[sweep_module.SweepService] = None


def searches() -> sweep_module.SweepService:
    """The searches of the one run service (a test may have put another in its place)."""
    global _SWEEPS
    if _SWEEPS is None or _SWEEPS.service is not run_service():
        _SWEEPS = sweep_module.SweepService(run_service())
    return _SWEEPS


def stop_searches() -> None:
    """The application ends."""
    if _SWEEPS is not None:
        _SWEEPS.stop()


def _sweep_not_found() -> UserError:
    return UserError(msg("没有找到这次找参数的结果。只留最近 {count} 次，再早的请重新找一次。", count=kept_sweeps.KEPT), 404)


@router.post("/sweeps", summary="启动一次搜索 (SweepBody3), 返回 sweep_id", status_code=202)
async def start_sweep(request: Request):
    try:
        spec = sweep_module.parse_sweep(await _json_body(request))
        plan = await asyncio.to_thread(sweep_module.plan_sweep, run_service(), spec)
        task = searches().start(plan)
    except UserError as exc:
        return _user_error(exc)
    return Answer(status_code=202, content={
        "sweep_id": task.id, "status": task.status, "runs": plan.runs, "poll": f"/api/backtest/sweeps/{task.id}"})


@router.get("/sweeps", summary="最近的搜索 (SweepList): 正在做的和留下来的, 新的在前")
async def list_sweeps():
    return await asyncio.to_thread(searches().listed)


@router.get("/sweeps/{sweep_id}", summary="参数搜索的进度, 完成后带结果; 重启以后也能打开, 会说那以后有什么变了")
async def get_sweep(sweep_id: str):
    found = await asyncio.to_thread(searches().opened, sweep_id)
    return found if found is not None else _user_error(_sweep_not_found())


@router.delete("/sweeps/{sweep_id}", summary="删掉一次搜索的结果")
async def delete_sweep(sweep_id: str):
    try:
        found = await asyncio.to_thread(searches().forget, sweep_id)
    except UserError as exc:
        return _user_error(exc)
    return {"sweep_id": sweep_id, "deleted": True} if found else _user_error(_sweep_not_found())


@router.post("/sweeps/{sweep_id}/cancel", summary="取消进行中的参数搜索")
async def cancel_sweep(sweep_id: str):
    task = searches().registry.cancel(sweep_id)
    if task is None:
        return _user_error(_sweep_not_found())
    return {**task.snapshot(with_result=False), "cancel_requested": True}


@router.post("/sweeps/{sweep_id}/save", summary="再存一次没存下来的搜索")
async def save_sweep(sweep_id: str):
    """The snapshot of a search that could not be written (``save_note``), after another try."""
    try:
        found = await asyncio.to_thread(searches().save, sweep_id)
    except UserError as exc:
        return _user_error(exc)
    return found if found is not None else _user_error(_sweep_not_found())
