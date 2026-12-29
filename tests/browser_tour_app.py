"""Production routes on the large demo's portfolio, with everything allowed: the demo itself is read-only.

Only where the prices come from is invented, as in the demo: 按规则对账 and 我的规则 take the demo's own daily bars instead of the store of
downloaded ones, which has none of invented codes. No external service and no routine is started.
"""
from contextlib import asynccontextmanager

from backend.main import app
from core.rule_check import service


@asynccontextmanager
async def fixture_lifespan(app):
    yield


app.router.lifespan_context = fixture_lifespan
service._market = lambda ticker, *_: service._demo_market(ticker)
service._code_for_the_rules = lambda ticker: service.FUND if service.DEMO_FUND.fullmatch(ticker) else ticker
