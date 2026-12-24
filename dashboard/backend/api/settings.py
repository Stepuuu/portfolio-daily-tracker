"""
配置和设置 API

``POST /cash`` is the v3.2 manual portfolio's cash figure. Once a ledger is
active it answers 409 with the reason (cash is booked in the ledger as 入金 /
出金); no page calls it any more and it is removed in the next release.

``GET /calendar`` says which years each market's holiday table covers (the
session clock's table, ``core/market/holidays.json``): outside those years a
trading day is decided by weekday alone.
"""
import logging

from fastapi import APIRouter, Depends, HTTPException
from typing import List, Dict, Any
from pydantic import BaseModel

from backend.language import Answer
from config import DEFAULT_API_GROUP, get_config
from core.texts import msg

router = APIRouter()
logger = logging.getLogger(__name__)

LEDGER_ACTIVE_CASH = "账本已启用：现金请在交易账本中记录（入金、出金、换汇），这里的旧版现金设置已停用。"
CALENDAR_MARKETS = {"CN": msg("A 股"), "HK": msg("港股"), "US": msg("美股")}
#: What the app itself writes into config.json (``Config._default_config``, ``core.llm_setup.PRESETS``), where it is plain
#: Chinese: an English page gets it in English. Any other name or description is the person's and stays as it is.
SHIPPED = {text: text for text in (
    msg("Anthropic 官方"), msg("OpenAI 官方"), msg("Claude 官方 API"), msg("GPT 官方 API"), msg("DeepSeek 官方 API（OpenAI 兼容）"),
    msg("任何 OpenAI 兼容接口（Ollama、vLLM、LiteLLM 或第三方聚合服务）"),
    msg("Claude 官方模型"), msg("OpenAI 官方模型"), msg("Anthropic，适合较难的问题"), msg("Anthropic，速度与能力均衡"),
    msg("OpenAI，快且便宜"), msg("DeepSeek，性价比高"),
)}


# 延迟导入避免循环依赖
def get_agent_service():
    from backend.main import agent_service
    if agent_service is None:
        from fastapi import HTTPException
        raise HTTPException(status_code=503, detail=msg("服务尚未初始化"))
    return agent_service


class ModelInfo(BaseModel):
    id: str
    name: str
    description: str
    supports_vision: bool = False


class APIGroupInfo(BaseModel):
    name: str
    description: str
    models: List[ModelInfo]


class ConfigResponse(BaseModel):
    current_api_group: str
    current_model: str
    api_groups: Dict[str, APIGroupInfo]
    available_models: List[ModelInfo]


@router.get("/config", response_model=ConfigResponse)
async def get_config_info():
    """获取配置信息"""
    config = get_config()
    
    # 获取所有 API 组
    api_groups_data = config.get_all_api_groups()
    api_groups = {}
    
    for key, group in api_groups_data.items():
        api_groups[key] = APIGroupInfo(
            name=group.get("name", ""),
            description=group.get("description", ""),
            models=[
                ModelInfo(
                    id=m["id"],
                    name=m["name"],
                    description=m.get("description", ""),
                    supports_vision=m.get("supports_vision", False)
                )
                for m in group.get("models", [])
            ]
        )
    
    # 获取当前配置
    current_api_group = config.get("current_api_group", DEFAULT_API_GROUP)
    current_model = config.get_current_model()
    available_models = [
        ModelInfo(
            id=m["id"],
            name=m["name"],
            description=m.get("description", ""),
            supports_vision=m.get("supports_vision", False)
        )
        for m in config.get_available_models()
    ]
    
    answer = ConfigResponse(
        current_api_group=current_api_group,
        current_model=current_model,
        api_groups=api_groups,
        available_models=available_models
    )
    # The model has checked it; answered as it is, so that a shipped text can still be put into English.
    return Answer(_shipped(answer.model_dump()))


def _shipped(value: Any) -> Any:
    """``value`` with the texts of ``SHIPPED`` in place of their stored copies (names and descriptions only)."""
    if isinstance(value, list):
        return [_shipped(item) for item in value]
    if isinstance(value, dict):
        return {key: SHIPPED.get(item, item) if key in ("name", "description") else _shipped(item)
                for key, item in value.items()}
    return value


class SwitchModelRequest(BaseModel):
    model_id: str


@router.post("/model")
async def switch_model(request: SwitchModelRequest, service = Depends(get_agent_service)):
    """切换模型"""
    config = get_config()
    success = config.switch_model(request.model_id)
    
    if success:
        # 热重载LLM配置
        await service.reload_llm()
        return {"success": True, "model": request.model_id, "reloaded": True}
    else:
        return {"success": False, "error": msg("模型不可用")}


class SwitchAPIGroupRequest(BaseModel):
    group_name: str


@router.post("/api-group")
async def switch_api_group(request: SwitchAPIGroupRequest, service = Depends(get_agent_service)):
    """切换 API 组"""
    config = get_config()
    success = config.switch_api_group(request.group_name)
    
    if success:
        # 热重载LLM配置
        await service.reload_llm()
        return {"success": True, "group": request.group_name, "reloaded": True}
    else:
        return {"success": False, "error": msg("API 组不存在")}


class UpdateCashRequest(BaseModel):
    cash: float


@router.post("/cash")
async def update_cash(request: UpdateCashRequest):
    """更新现金 (the legacy manual portfolio only; refused once the ledger is active)"""
    from core.ledger import active_ledger
    if active_ledger():
        raise HTTPException(409, LEDGER_ACTIVE_CASH)
    service = get_agent_service()
    service.portfolio_provider.set_cash(request.cash)
    return {"success": True, "cash": request.cash}


@router.get("/calendar")
def calendar_coverage():
    """Per market: its name and the years of the holiday table (ascending); today in Asia/Shanghai."""
    try:
        from core.market.runtime import get_market_runtime
        clock = get_market_runtime().clock
        return {"today": clock.local_date("CN").isoformat(),
                "markets": {market: {"label": label, "years": clock.table_years(market)}
                            for market, label in CALENDAR_MARKETS.items()}}
    except Exception as exc:
        logger.warning("the trading calendar is unavailable: %s", type(exc).__name__)
        raise HTTPException(503, msg("暂时读不到交易日历，请稍后重试。")) from None
