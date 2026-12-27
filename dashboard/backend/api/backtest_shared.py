"""What the files of the backtest routes share: reading a body, refusing it, and the one run service."""
import json
import logging
import math
import re
import sqlite3
from typing import Any, Optional

from fastapi import Request
from fastapi.routing import APIRoute

from backend.language import Answer
from backtesting.service import BacktestService, UserError
from backtesting.storage import why_not_written
from core.texts import msg

logger = logging.getLogger(__name__)


def run_routes():
    """backend.api.backtest, which includes the other files and is therefore imported when it is used."""
    from backend.api import backtest
    return backtest


def run_service() -> BacktestService:
    return run_routes().SERVICE


def demo() -> bool:
    from backtesting.storage import demo_mode
    return demo_mode()


def _user_error(exc: UserError) -> Answer:
    return Answer(status_code=exc.status, content={"detail": exc.message, "errors": exc.errors})


#: No figure of a request has more digits; a longer one is an error in the middle of the work.
LONGEST_NUMBER = 40
#: Lists and objects of a request that lie in one another. The rules of a strategy need about ten; a few hundred end the reading itself in an error.
DEEPEST = 60


#: What is read as JSON: application/json and application/<something>+json.
_JSON = re.compile(r"\s*application/([\w.-]+\+)?json\s*(;|$)", re.I)


def _too_deep() -> UserError:
    return UserError(msg("请求体嵌套太深"))


def _odd(value: Any, depth: int = 0) -> Optional[str]:
    """Why a value of a body cannot be worked with; None: it can. Python reads numbers that JSON does not know (NaN, Infinity), whole ones that
    fit no figure, and half a character, as a cut emoji leaves it. None of them could even be sent back."""
    if depth > DEEPEST:
        return msg("请求体嵌套太深")
    if isinstance(value, str):
        try:
            value.encode("utf-8")
        except UnicodeEncodeError:
            return msg("里面有读不出来的字符，请重新输入那一行")
    elif isinstance(value, float) and not math.isfinite(value) or isinstance(value, int) and abs(value) >= 10 ** LONGEST_NUMBER:
        return msg("这个数字不能用，请填一个普通的数字")
    elif isinstance(value, dict):
        return next((why for pair in value.items() for part in pair if (why := _odd(part, depth + 1))), None)
    elif isinstance(value, list):
        return next((why for part in value if (why := _odd(part, depth + 1))), None)
    return None


class PlainBodies(APIRoute):
    """For every route of the backtester: a JSON body with something in it that nobody can work with is refused before anything reads it (a
    body that is no JSON at all is left to the route, which has its own words for it), and a database that cannot be used is named."""

    def get_route_handler(self):
        answer = super().get_route_handler()

        async def checked(request: Request):
            if request.method not in ("GET", "HEAD", "OPTIONS") and _JSON.match(request.headers.get("content-type") or "application/json"):
                try:
                    body = json.loads(await request.body() or b"null")
                    fields = body.items() if isinstance(body, dict) else [("body", body)]
                    errors = [{"field": name if _odd(name) is None else "body", "message": why} for name, value in fields if (why := _odd(name) or _odd(value))]
                except RecursionError:
                    return _user_error(_too_deep())
                except ValueError:
                    errors = []
                if errors:
                    return _user_error(UserError(errors[0]["message"], 422, errors))
            try:
                return await answer(request)
            except sqlite3.Error as exc:                     # the databases themselves: said in words, not as "500"
                why = why_not_written(exc)
                if why is None:
                    raise
                logger.error("[Backtest] %s %s: the stored data could not be used", request.method, request.url.path, exc_info=True)
                return _user_error(UserError(msg("现在用不了存下来的数据：{why}。", why=why), 507))
        return checked


async def _json_body(request: Request, required: bool = True):
    raw = await request.body()
    if not raw.strip():
        if required:
            raise UserError(msg("请求体不能为空，需要 JSON 对象"))
        return {}
    try:
        return json.loads(raw)
    except (ValueError, UnicodeDecodeError):
        raise UserError(msg("请求体不是有效的 JSON")) from None
    except RecursionError:
        raise _too_deep() from None
