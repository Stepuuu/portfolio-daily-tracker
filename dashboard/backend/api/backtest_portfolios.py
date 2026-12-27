"""Several stocks in one account, under /api/backtest/portfolios: 几只股票放在一个账户里测 (backtesting/portfolio). The shapes are in
frontend/src/features/backtest/portfolio/contract.ts, one example of each in frontend/tests/fixtures/backtestPortfolio.json."""
import asyncio
from typing import Optional

from fastapi import APIRouter, Request

from backend.api.backtest_shared import PlainBodies, _json_body, _user_error, run_service
from backend.language import Answer
from backtesting.portfolio import service as portfolio_service
from backtesting.portfolio.spec import parse, parse_now
from backtesting.service import UserError

router = APIRouter(prefix="/portfolios", route_class=PlainBodies)
_SERVICE: Optional[portfolio_service.PortfolioService] = None


def portfolios() -> portfolio_service.PortfolioService:
    """The several-stock runs of the one run service (a test may have put another in its place)."""
    global _SERVICE
    if _SERVICE is None or _SERVICE.runs is not run_service():
        _SERVICE = portfolio_service.PortfolioService(run_service())
    return _SERVICE


@router.post("/preflight", summary="运行前先看: 本金、买不起的一手、没有存的行情 (PortfolioPreflight; 只读本地, 不下载)")
async def preflight_portfolio(request: Request):
    try:
        spec = parse(await _json_body(request))
        return await asyncio.to_thread(lambda: portfolios().preflight(portfolios().plan(spec)))
    except UserError as exc:
        return _user_error(exc)


@router.post("/runs", summary="启动一次几只股票的回测 (PortfolioBody), 返回 id", status_code=202)
async def start_portfolio(request: Request):
    try:
        spec = parse(await _json_body(request))
        task = portfolios().start(await asyncio.to_thread(portfolios().plan, spec))
    except UserError as exc:
        return _user_error(exc)
    return Answer(status_code=202, content={"id": task.id, "status": task.status, "poll": f"/api/backtest/portfolios/runs/{task.id}"})


@router.get("/runs", summary="最近 50 次 (PortfolioList), 新的在前")
async def list_portfolios():
    return {"runs": await asyncio.to_thread(portfolios().listed)}


@router.get("/runs/{run_id}", summary="算到哪一步了, 完成后带结果 (PortfolioSnapshot)")
async def get_portfolio(run_id: str):
    found = await asyncio.to_thread(portfolios().opened, run_id)
    return found if found is not None else _user_error(portfolio_service.not_found())


@router.delete("/runs/{run_id}", summary="删掉一次结果")
async def delete_portfolio(run_id: str):
    try:
        await asyncio.to_thread(portfolios().forget, run_id)
    except UserError as exc:
        return _user_error(exc)
    return {"id": run_id, "deleted": True}


@router.post("/runs/{run_id}/cancel", summary="停下进行中的一次")
async def cancel_portfolio(run_id: str):
    try:
        return await asyncio.to_thread(portfolios().cancel, run_id)
    except UserError as exc:
        return _user_error(exc)


@router.post("/runs/{run_id}/now", summary="现在该拿什么 (NowBody -> NowAnswer). 持股只用来算这一次, 不存, 也不写进日志")
async def portfolio_now(run_id: str, request: Request):
    try:
        held, money = parse_now(await _json_body(request))
        return await asyncio.to_thread(portfolios().now, run_id, held, money)
    except UserError as exc:
        return _user_error(exc)
