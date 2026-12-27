"""我的规则: a rule the assistant drafted, as a proposal of ``core.proposals`` (kind ``my_rule``). Payload: ``{name?, rule}``, the rule as the
editor has it. What he confirms is the sentence the program makes of it; the rule counts from the first session after his click, and the
accounts and stocks he left out before stay left out."""
from __future__ import annotations

from typing import TYPE_CHECKING, Any, Dict, Mapping

from core import proposals
from core.texts import msg

if TYPE_CHECKING:
    from core.my_rule.service import Choice

KIND = 'my_rule'
MOST_NAME = 60
MOST_TEXT = 500                          # of a summary (core.proposals)


# The kind is registered when the application starts; the calculation is loaded with the first proposal.

def validate(payload: Mapping[str, Any]) -> Dict[str, Any]:
    from backtesting.strategies.spec import compact_spec
    from core.rule_check import words as check_words
    rule = payload.get('rule')
    name = payload.get('name') or isinstance(rule, Mapping) and rule.get('name') or msg('助手起草的规则')
    if not isinstance(name, str) or not name.strip():
        raise proposals.ProposalError(msg('给这条规则起个名字'))
    if len(name.strip()) > MOST_NAME:
        raise proposals.ProposalError(msg('名字最多 {count} 个字', count=MOST_NAME))
    spec = _checked(rule)
    if check_words.never_sells(spec):
        raise proposals.ProposalError(check_words.NEVER_SELLS)
    return {'name': name.strip(), 'rule': compact_spec(spec)}


def _checked(rule: Any) -> Dict[str, Any]:
    from backtesting.strategies.spec import check_spec
    spec, problems = check_spec(rule)
    if spec is None:
        raise proposals.ProposalError(problems[0]['message'])
    return spec


def describe(payload: Mapping[str, Any]) -> str:
    """The rule in one sentence of the program's, from when it counts, and what to know before a change."""
    from core.my_rule import service, words
    from core.rule_check import words as check_words
    choice = _choice(payload)
    sentence = check_words.sentence(choice.rule.spec)
    if choice.old is None:
        told = words.proposal(sentence, len({one.paper.key for one in choice.desk.holdings if choice.left_out.takes(one.account, one.ticker)}), True)
    else:
        told = words.proposal(sentence, 0, False)
    first = service.first_evening(choice)
    for text in [*([first['text']] if first is not None else []),
                 *(item['text'] for item in service.warnings(choice) if item['code'] in ('asks', 'restart', 'before', 'few'))]:
        if len(told + text) <= MOST_TEXT:
            told = told + text
    return told


def apply(payload: Mapping[str, Any], proposal: Mapping[str, Any]) -> Dict[str, Any]:
    """The start is that of the click, not of the draft."""
    from core.my_rule import service, words
    choice = _choice(payload)
    if choice.same:
        raise proposals.ProposalError(words.SAME)
    try:
        return {'version_id': service.add(choice, 'assistant')}
    except service.Conflict as exc:
        raise proposals.ProposalError(exc.reason) from None


def _choice(payload: Mapping[str, Any]) -> 'Choice':
    from core import trade_review
    from core.market.runtime import get_market_runtime
    from core.my_rule import service
    try:
        return service.drafted(payload['name'], _checked(payload['rule']), get_market_runtime().clock)
    except trade_review.ReviewUnavailable as exc:
        raise proposals.ProposalError(exc.reason) from None


proposals.register_kind(KIND, validate, apply, describe, version='1')
