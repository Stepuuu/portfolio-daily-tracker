"""我的规则: 回看, is it the rule or the discipline? Pure: the cases of ``core.my_rule.cases`` against the amounts of one answer of
按规则对账, whose rows they are made of. Nothing is added up a second way: a cell is the sum of the printed amounts of its rows, and what is not
done as the rule asked comes to the ``departed_cny`` of that answer.

    table(cases, printed)          the two rows of the table: 照做 {better, worse, even, open}, 没照做 {more, less, even, open}
    say(done, since)               at most two sentences. Without ten cases with a result on five days there is only one, and it judges nothing
    printed(answer)                {(id of a row or a purchase, number of its part): the amount in CNY as it stands there}"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

from core.market.today import money
from core.my_rule import words
from core.my_rule.cases import ZERO, Case, clear, enough

#: What a settled case is called, by the sign of its money: in the row 照做, and in the row 没照做.
FOLLOWED, DEPARTED = ('worse', 'even', 'better'), ('less', 'even', 'more')
OPEN = 'open'

Printed = Mapping[Tuple[str, Optional[int]], Optional[str]]


@dataclass(frozen=True)
class Done:
    """One case with its place in the table."""
    case: Case
    cny: Optional[Decimal]               # None: it has none yet, or there is no rate for the currency
    state: str


def printed(answer: Mapping[str, Any]) -> Dict[Tuple[str, Optional[int]], Optional[str]]:
    out: Dict[Tuple[str, Optional[int]], Optional[str]] = {}
    for row in answer['rows']:
        out[row['id'], None] = (row['held_on'] or {}).get('difference_cny') if row['status'] == 'on_time' else row['difference_cny']
    for row in answer['bought']:
        out[row['id'], None] = row['result_cny']
        for number, part in enumerate(row['parts']):
            out[row['id'], number] = (part['held_on'] or {}).get('difference_cny')
    return out


def placed(cases: Sequence[Case], amounts: Printed) -> List[Done]:
    """Each case with its amount and its cell, the newest first."""
    found = []
    for case in cases:
        values = [amounts[row] for row in case.rows]
        cny = None if None in values else sum(map(Decimal, values), ZERO)
        if case.open:
            state = OPEN
        else:                                    # by the currency of the stock: a case has a sign also without a rate
            state = (FOLLOWED if case.followed else DEPARTED)[(case.money > 0) - (case.money < 0) + 1]
        found.append(Done(case, None if case.followed and case.open else cny, state))

    def order(done: Done):
        # A purchase and the sale of part zero can refer to the same row on the same day.
        return done.case.day, tuple((name, -1 if part is None else part) for name, part in done.case.rows)

    return sorted(found, key=order, reverse=True)


def table(done: Sequence[Done], departed_cny: Optional[str]) -> Dict[str, dict]:
    """``departed_cny``: that of the answer, which the cells of 没照做 come to."""
    def row(followed: bool, names: Sequence[str]) -> dict:
        own = [one for one in done if one.case.followed == followed]
        worse, even, better = names
        return {'count': len(own), better: _cell(own, better), worse: _cell(own, worse), 'even': sum(one.state == even for one in own),
                OPEN: _cell(own, OPEN) if not followed else {'count': sum(one.state == OPEN for one in own), 'cny': None}}
    return {'followed': row(True, FOLLOWED), 'departed': {**row(False, DEPARTED), 'cny': departed_cny}}


def _cell(done: Sequence[Done], state: str) -> dict:
    amounts = [one.cny for one in done if one.state == state]
    return {'count': len(amounts), 'cny': None if None in amounts else money(sum(amounts, ZERO))}


def say(done: Sequence[Done], since: str, asked: bool) -> List[dict]:
    """``since``: the first day in words; ``asked``: the rule has asked for a sale, whatever became of it. Money that is still open is in none of the
    sentences."""
    followed, departed = ([one for one in done if one.case.followed == kind] for kind in (True, False))
    settled, unkept = ([one for one in row if one.state != OPEN] for row in (followed, departed))
    waiting = len(done) - len(settled) - len(unkept)
    if not done:
        return [] if asked else [_said('none', words.never_asked(since))]
    good, bad = _enough(settled), _enough(unkept)
    if not good and not bad:
        return [_said('few', words.too_few(len(settled), len(unkept), waiting))]
    if any(one.cny is None for one in (*settled, *unkept)):
        return [_said('no_rate', words.NO_RATE)]
    return [_about_discipline(unkept, len(departed), bad), _about_the_rule(settled, good)]


def _about_discipline(settled: Sequence[Done], whole: int, known: bool) -> dict:
    if not whole:
        return _said('all_kept', words.ALL_KEPT)
    if not known:
        return _said('departed_few', words.departed_few(len(settled)))
    more = sum((one.cny for one in settled), ZERO)
    if not _clear(settled):
        return _said('departed_mixed', words.departed_mixed(len(settled), more))
    return _said('departed_less', words.departed_less(len(settled), more)) if more < 0 else _said('departed_more', words.departed_more(len(settled), more))


def _about_the_rule(settled: Sequence[Done], known: bool) -> dict:
    if not known:
        return _said('followed_few', words.followed_few(len(settled)))
    more = sum((one.cny for one in settled), ZERO)
    if not _clear(settled):
        return _said('followed_mixed', words.followed_mixed(len(settled)))
    return _said('followed_less', words.followed_less(len(settled), more)) if more < 0 else _said('followed_more', words.followed_more(len(settled), more))


def _said(code: str, text: str) -> dict:
    return {'code': code, 'text': text}


def _enough(done: Sequence[Done]) -> bool:
    return enough(one.case for one in done)


def _clear(done: Sequence[Done]) -> bool:
    return clear(in_cny((one.case.day, one.cny) for one in done))


def in_cny(dated: Any) -> List[Case]:
    """(day, amount) as settled cases, for ``clear``."""
    return [Case(True, (number,), day, amount, False, 'CNY', None) for number, (day, amount) in enumerate(dated)]
