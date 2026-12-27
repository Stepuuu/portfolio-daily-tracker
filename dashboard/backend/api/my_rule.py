"""我的规则: the one rule that watches what he holds, after every close. Mounted at ``/api/my-rule``.

``GET ''``
    What the rule asks for as it stands at the last close, what differs from it and was not asked about yet, what cannot be watched.
``GET /preview?rule=&out_accounts=&out_tickers=``
    What choosing this rule would mean: from when, the price from which each holding counts, warnings. ``rule=mine``: the rule stays, only
    what it leaves out changes. ``token`` names everything that was shown.
``POST ''`` ``{rule, left_out: {accounts, tickers}, token}``
    The choice; 201 with the state. 409 when the rule, its text, what is left out or the first sessions changed since the preview.
``POST /stop`` ``{token}``
    停用, with the token of a preview or the id of the version he saw.
``POST /answers`` ``{subject, code | null}``
    Why he did it. ``null`` takes the answers before it back.
``GET /purchase?proposal=<id of a ledger proposal>``
    What the rule says to the purchases of a booking he is about to confirm.
``GET /why?account=``
    His answers beside the rows of ``GET /api/rule-check?rule=mine``.

The shapes are those of ``dashboard/frontend/tests/fixtures/myRule.json``, the work is in ``core/my_rule``. A GET writes nothing and downloads
nothing; prices that are missing are named in ``update``. 404 and 422 come with a text to show, 503 for records that cannot be read just now.
No answer advises a trade, and nothing here sends an order."""
from typing import Callable, List, Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from backend.api.desk_errors import desk_call
from core import trade_review
from core.my_rule import proposal as _kind  # noqa: F401  (registers what the assistant may propose)

router = APIRouter()


class LeftOut(BaseModel):
    accounts: List[str] = Field(default_factory=list, max_length=50)
    tickers: List[str] = Field(default_factory=list, max_length=500)


class ChoiceRequest(BaseModel):
    rule: str = Field(max_length=200)
    left_out: LeftOut = Field(default_factory=LeftOut)
    token: str = Field(max_length=80)


class StopRequest(BaseModel):
    token: str = Field(max_length=80)


class AnswerRequest(BaseModel):
    subject: str = Field(max_length=80)
    code: Optional[str] = Field(default=None, max_length=20)


# Plain ``def``: the work reads files and takes some seconds the first time, in a worker thread. The calculation is loaded with the first
# question, not with the application.

def _answer(question: Callable):
    """``question(service, clock)`` with the errors of the calculation as answers."""
    from core.market.runtime import get_market_runtime
    from core.my_rule import service
    from core.rule_check import service as check
    try:
        return desk_call(lambda: question(service, get_market_runtime().clock))
    except (check.RuleUnknown, service.Unknown) as exc:
        raise HTTPException(404, exc.reason) from None
    except service.Conflict as exc:
        raise HTTPException(409, exc.reason) from None
    except (check.RuleUnusable, service.Refused) as exc:
        raise HTTPException(422, exc.reason) from None
    except trade_review.ReviewUnavailable as exc:
        raise HTTPException(503, exc.reason) from None


def _left_out(service, accounts, tickers):
    return service.LeftOut(tuple(dict.fromkeys(accounts)), tuple(dict.fromkeys(ticker.strip().upper() for ticker in tickers if ticker.strip())))


@router.get('')
def my_rule():
    return _answer(lambda service, clock: service.state(clock))


@router.get('/preview')
def preview(rule: str, out_accounts: Optional[str] = None, out_tickers: Optional[str] = None):
    accounts, tickers = ([part.strip() for part in (text or '').split(',') if part.strip()] for text in (out_accounts, out_tickers))
    return _answer(lambda service, clock: service.preview(rule, _left_out(service, accounts, tickers), clock))


@router.post('', status_code=201)
def choose(request: ChoiceRequest):
    return _answer(lambda service, clock: service.choose(
        request.rule, _left_out(service, request.left_out.accounts, request.left_out.tickers), request.token, clock))


@router.post('/stop')
def stop(request: StopRequest):
    return _answer(lambda service, clock: service.stop(request.token, clock))


@router.post('/answers')
def answer(request: AnswerRequest):
    return _answer(lambda service, clock: service.answer(request.subject, request.code, clock))


@router.get('/purchase')
def purchase(proposal: str):
    return _answer(lambda service, clock: service.purchase(proposal, clock))


@router.get('/why')
def why(account: Optional[str] = None):
    return _answer(lambda service, clock: service.why(account or None, clock))
