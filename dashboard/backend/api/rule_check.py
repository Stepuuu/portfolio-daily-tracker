"""One saved rule laid over the owner's own trades, for the view 按规则对账 of 交易复盘. Mounted at ``/api/rule-check``. Read-only.

``GET /rules``
    One's own rules and the ready-made ones, each with its sentence; ``reason`` is why a rule cannot be used, ``default`` the one to begin with.
``GET ?rule=&range=3m|6m|ytd|1y|all&account=&skip=SHA:600519,HKG:00700``
    What he has against what he would have by the rule: the sums, every sale and purchase that differs, what was not judged and why.
    ``skip`` names the stocks he leaves out.

The shapes are in ``dashboard/frontend/src/features/trades/ruleTypes.ts``, an answer of each in ``dashboard/frontend/tests/fixtures/ruleCheck.json``
and ``ruleCheckRules.json``, the work in ``core/rule_check``. Figures are decimal strings; ``null`` is unknown, never zero, with a reason.

Prices that are missing are named in ``quotes`` and fetched by ``POST /api/backtest/data/update``, not from here; a stock without them is no
error. 404 for a rule or an account nobody has, 422 for a rule that cannot be laid over trades, 503 (with a text to show) for records that exist
and cannot be read just now."""
from typing import Literal, Optional

from fastapi import APIRouter, HTTPException

from backend.api.desk_errors import desk_call
from core import trade_review

router = APIRouter()


# The calculation and the library of strategies are loaded with the first question, not with the application.

@router.get('/rules')
def rules():
    from core.rule_check import service
    return service.rules()


@router.get('')
def rule_check(rule: str, range: Literal['3m', '6m', 'ytd', '1y', 'all'] = 'all', account: Optional[str] = None, skip: Optional[str] = None):
    # A plain ``def``: it reads files and works for some seconds the first time, in a worker thread.
    from core.rule_check import service
    left_out = [ticker.strip().upper() for ticker in (skip or '').split(',') if ticker.strip()]
    try:
        return desk_call(lambda: service.check(rule, range, account or None, left_out))
    except (service.RuleUnknown, trade_review.UnknownAccount) as exc:
        raise HTTPException(404, exc.reason) from None
    except service.RuleUnusable as exc:
        raise HTTPException(422, exc.reason) from None
    except trade_review.ReviewUnavailable as exc:
        raise HTTPException(503, exc.reason) from None
