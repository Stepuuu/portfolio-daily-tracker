"""Company statements. Reading is local; an explicit refresh asks the public sources."""
from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field

from backend.api.desk_errors import desk_call
from backtesting.storage import demo_mode
from core import financials
from core.market.instruments import InstrumentError
from core.texts import msg

router = APIRouter()


class Request(BaseModel):
    model_config = ConfigDict(extra='forbid')
    ticker: str = Field(min_length=1, max_length=40)


def _answer(operation, ticker):
    try:
        return desk_call(lambda: operation(ticker))
    except InstrumentError:
        raise HTTPException(422, msg('请使用交易所和证券代码查询公司财报。')) from None
    except OSError:
        raise HTTPException(503, msg('财报缓存暂时不可用。')) from None


@router.get('')
def statements(ticker: str = Query(..., min_length=1, max_length=40)):
    return _answer(financials.read, ticker)


@router.post('/refresh')
def refresh(request: Request):
    if demo_mode():
        raise HTTPException(403, msg('演示模式仅可阅读已有财报。'))
    return _answer(financials.refresh, request.ticker)
