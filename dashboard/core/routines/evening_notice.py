"""One evening, one notification.

Three runs can have something to tell him on one day: the brief after the close (15:45), the standing rule (17:30, and again after a close that
came late) and the look at the company announcements (21:40, every calendar day). Each hands its words to ``publish``, which keeps them to
**one unread entry a day**:

* Nothing unread of that day: the run says what it has to say, as it would alone.
* An unread one of that day: the run's own comes in its place, and the old one is marked as read in the same transaction. What is new stands
  first and gives the title; what the replaced one said follows in one short line.
* He has read the earlier one: only what is new, and the sales the rule still asks for in one short line.
* The rule speaks after the news, late, and only repeats what he was told on an earlier evening: the unread news keeps its place, title and all.
* In the first look of a month the rule may have the month before to count: one more line, which stays until he has read it.
* A run that has nothing to say does not come here, and changes nothing.

``joined`` makes the text, from the three parts alone. The brief is the last of them: it is said only while there is nothing else to say. A
line about the rule names stocks, never more; what it asks for stands on the page.

The entries of a day are known by their keys, so a day is that of the run (``trading_date``), also when the run ends after midnight. A channel
that passes notifications on (``core.notify.register_deliverer``) gets what is new alone: the rest it has passed on before.

What an entry speaks of is kept beside it (``notify.publish(kept=…)``): the names, for the short line of a later run, and the news in its own
words. So what the rule said on an earlier evening can go when it is told anew, or stopped, and the unread news stays (``retire``)."""
from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Any, Collection, Dict, List, Mapping, NamedTuple, Optional, Sequence, Tuple

from core import desk_store, notify
from core.texts import msg, packed, unpacked

BRIEF, RULE, NEWS = 'brief', 'rule', 'news'
MONTH = 'month'                                                              # said by the rule's run, and kept apart from what it asks for
KIND = {BRIEF: 'routine.postmarket', RULE: 'my_rule', NEWS: 'facts'}         # of the notification, by the run that speaks
MOST = 2                                                                     # names in one line; of more, the first ones and the number


class Words(NamedTuple):
    """What one run says by itself."""
    level: str
    title: str
    lines: Tuple[str, ...]
    href: str

    @property
    def body(self) -> str:
        return msg('\n').join(self.lines)


@dataclass(frozen=True)
class Part:
    """One of the three on one evening."""
    now: Optional[Words] = None              # the run that speaks: its words
    names: Tuple[str, ...] = ()              # an earlier run: the stocks its entry named and that still count
    level: str = 'info'                      # of what was said of them
    href: str = '/review'
    read: bool = False                       # he has opened the entry in which it stands
    said: Optional[Words] = None             # the news, and the month, in their own words


def joined(speaks: str, brief: Optional[Part] = None, rule: Optional[Part] = None, news: Optional[Part] = None,
           month: Optional[Part] = None) -> Optional[Words]:
    """The notification of the run that ``speaks``, with the other parts of the evening; None when it adds nothing to what waits for him."""
    own = {BRIEF: brief, RULE: rule, NEWS: news}[speaks].now
    rule, news = (None if part is None or not part.names else part for part in (rule, news))
    month = None if month is None or month.read else month.said
    if speaks == BRIEF:
        return None if month is not None or any(part is not None and not part.read for part in (rule, news)) else own
    if own is None:                                                          # the rule asks for nothing, and there is only the month to tell of
        return month if news is None or news.read else month._replace(lines=(*month.lines, _names_the_news(news)))
    counted = () if month is None else (msg('{title}：{what}', title=month.title, what=month.body),)
    beside = []
    if speaks == NEWS and rule is not None:                                  # a sale that is asked for stands until it is done
        beside.append((rule, msg('{title}。', title=asks_to_sell(rule.names))))
    if speaks == RULE and news is not None and not news.read:                # news is news once
        beside.append((news, _names_the_news(news)))
    level = max([own.level, *(part.level for part, _ in beside if not part.read)], key=notify.LEVELS.index)
    if speaks == RULE and own.level == 'info' and beside and news.said is not None:                # its first line only lists what he knows
        return Words(level, news.said.title, (*news.said.lines, msg('{title}。', title=own.title), *own.lines[1:], *counted), news.href)
    return Words(level, own.title, (*own.lines, *(line for _, line in beside), *counted), news.href if speaks == RULE and beside else own.href)


def _names_the_news(news: Part) -> str:
    return msg('财报日与公司大事：{names}。', names=some(news.names))


def asks_to_sell(names: Sequence[str]) -> str:
    return msg('你的规则要求卖：{names}', names=some(names))


def some(names: Sequence[str]) -> str:
    if len(names) > MOST:
        return msg('{names} 等 {count} 只', names=msg('、').join(names[:MOST]), count=len(names))
    return msg('、').join(names)


# -- the entries of a day --------------------------------------------------------------------------------

def key(speaks: str, day: str, late: bool = False) -> str:
    """One for each run and day, so that a run made again says nothing twice. ``late``: the rule's second word of an evening."""
    return {BRIEF: f'brief:postmarket:{day}', RULE: f'my_rule:{day}:late' if late else f'my_rule:{day}', NEWS: f'facts:{day}'}[speaks]


def publish(speaks: str, day: str, words: Optional[Words], names: Sequence[str] = (), *, late: bool = False, still: Optional[Collection[str]] = None,
            older: Optional[str] = None, data: Optional[Mapping[str, Any]] = None, month: Optional[Words] = None) -> Optional[int]:
    """The notification of a run of ``day`` (YYYY-MM-DD), in the place of the unread ones of that day; its number, or None when there is
    nothing to add or the run has spoken already.

    ``names``: the stocks the words are about. ``still``: those the rule asks for at this moment, None when nobody has looked. ``older``: an
    earlier evening, whose words of the rule nobody needs any more once this entry is there (``retire``). ``month``: of the rule, the month
    before in one line; ``words`` None when it has nothing else to say."""
    with desk_store.transaction():
        earlier = _entries(day)
        parts = _parts(earlier, still)
        parts[speaks] = replace(parts.get(speaks) or Part(), now=words, said=words if speaks == NEWS else None)
        if month is not None:
            parts[MONTH] = Part(said=month)
        said = joined(speaks, **parts)
        if said is None:
            return None
        waiting = [item['seq'] for item in earlier if item['read_at'] is None]
        alone, beside = _of_the_rule(older)
        gone = [*alone, *waiting]
        kept = {**({} if words is None else {speaks: _kept(names, words.level, words.href, parts[speaks].said)}),
                **{kind: _kept(part.names, part.level if not part.read else 'info', part.href, part.said)
                   for kind, part in parts.items() if kind not in (speaks, BRIEF) and (part.names or kind == MONTH) and not (kind != RULE and part.read)}}
        alone_ = words if month is None else joined(speaks, **{speaks: Part(now=words)}, month=Part(said=month))
        seq = notify.publish(KIND[speaks], said.level, said.title, said.body,
                             data={**(data or {}), 'trading_date': day, 'href': said.href, **({'replaces': gone} if gone else {})},
                             dedupe_key=key(speaks, day, late), kept=kept, new=None if said == alone_ else (alone_.level, alone_.title, alone_.body))
        if seq is not None:
            for number in gone:
                notify.mark_read(number)
            _leave_the_rest(beside)
        return seq


def _entries(day: str) -> List[dict]:
    return notify.find([key(speaks, day) for speaks in KIND] + [key(RULE, day, late=True)])


def _kept(names: Sequence[str], level: str, href: str, said: Optional[Words]) -> Dict[str, Any]:
    words = {} if said is None else {'title': packed(said.title), 'lines': [packed(line) for line in said.lines]}
    return {'names': [*names], 'level': level, 'href': href, **words}


def _words(said: Mapping[str, Any]) -> Optional[Words]:
    return Words(said['level'], unpacked(said['title']), tuple(unpacked(line) for line in said['lines']), said['href']) if 'title' in said else None


def _parts(earlier: Sequence[Mapping[str, Any]], still: Optional[Collection[str]]) -> Dict[str, Part]:
    """What the entries of the day spoke of: the newest word on each, unread as long as one entry with it is."""
    found: Dict[str, Part] = {}
    for item in earlier:
        for kind, said in item['kept'].items():
            before = found.get(kind)
            found[kind] = Part(names=tuple(name for name in said['names'] if kind != RULE or still is None or name in still), level=said['level'],
                               href=said['href'], read=item['read_at'] is not None and (before is None or before.read),
                               said=_words(said))
    return found


def _of_the_rule(day: Optional[str]) -> Tuple[List[int], List[dict]]:
    """The unread entries of ``day`` that speak of what the rule asks for: the numbers of those that speak of nothing else, and those with company
    news or the count of a month."""
    found = [item for item in _entries(day) if item['read_at'] is None and RULE in item['kept']] if day else []
    return [item['seq'] for item in found if not _rest(item)], [item for item in found if _rest(item)]


def _rest(item: Mapping[str, Any]) -> Dict[str, Any]:
    return {kind: item['kept'][kind] for kind in (NEWS, MONTH) if kind in item['kept']}


def _leave_the_rest(items: Sequence[Mapping[str, Any]]) -> None:
    """Of these entries only the company news and the month stay, unread and in their own words: he would hear of them from nobody else."""
    for item in items:
        rest = _rest(item)
        news, month = (_words(rest[kind]) if kind in rest else None for kind in (NEWS, MONTH))
        left = month if news is None else joined(NEWS, news=Part(now=news), month=None if month is None else Part(said=month))
        if left is not None:
            notify.reword(item['seq'], left.level, left.title, left.body, kept=rest)


def retire(day: Optional[str]) -> None:
    """What the rule said on the evening of ``day`` is over: he is told anew, has sold, or has stopped the rule."""
    alone, beside = _of_the_rule(day)
    for number in alone:
        notify.mark_read(number)
    _leave_the_rest(beside)
