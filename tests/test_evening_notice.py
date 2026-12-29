"""One evening, one notification (core/routines/evening_notice.py): the text of every combination of the brief, the standing rule and the
company news, and what is left in the inbox whatever comes first, late, twice or not at all."""
import itertools
import re
from dataclasses import replace
from datetime import date

import pytest

from core import desk_store, notify
from core.facts import tell
from core.market.calendar import SHANGHAI
from core.my_rule import evening
from core.routines import briefs, evening_notice
from core.routines.evening_notice import BRIEF, MONTH, NEWS, RULE, Part, Words, joined, publish
from core.texts import english
from tests.facts.test_brief import ELECTRONICS, HOLDING, SOFTWARE, held, look, notice
from tests.facts.test_brief import at as moment_of
from tests.test_my_rule_evening import BANK, LATE, POWER, at, bars, notes, world  # noqa: F401 (the fixture)

DAY = '2026-03-06'                         # a Friday
CHINESE = re.compile('[　-〿一-鿿＀-￯]')
OWN = {BRIEF: Words('info', *(lambda told: (told[0], (told[1],)))(briefs.ready('postmarket', DAY)), f'/review?date={DAY}'),
       RULE: Words('warning', evening_notice.asks_to_sell(['Alpha']), ('Alpha: fell.', 'Beta: known.'), '/review'),
       NEWS: Words('info', 'Gamma: results', ('Published at 19:32.',), '/review?date=2026-03-09')}
NAMES = {BRIEF: (), RULE: ('Alpha', 'Beta'), NEWS: ('Gamma',)}
LINE = {RULE: '你的规则要求卖：Alpha、Beta。', NEWS: '财报日与公司大事：Gamma。'}


# -- the text --------------------------------------------------------------------------------------------

def part(kind, state, speaks):
    """``state``: absent, unread or read; the run that speaks has its words as well."""
    if kind == speaks:
        return Part(now=OWN[kind], names=NAMES[kind] if state != 'absent' else (), read=state == 'read')
    return None if state == 'absent' else Part(names=NAMES[kind], level=OWN[kind].level, href=OWN[kind].href, read=state == 'read')


@pytest.mark.parametrize('speaks, brief, rule, news', itertools.product((BRIEF, RULE, NEWS), *[('absent', 'unread', 'read')] * 3))
def test_every_combination(speaks, brief, rule, news):
    states = {BRIEF: brief, RULE: rule, NEWS: news}
    told = joined(speaks, **{kind: part(kind, state, speaks) for kind, state in states.items()})
    if speaks == BRIEF:
        waits = 'unread' in (rule, news)
        assert told == (None if waits else OWN[BRIEF]), 'the brief is said only while nothing else is waiting, and then alone'
        return
    # What is new gives the title and stands first; one line at most follows.
    assert told.title == OWN[speaks].title and told.lines[:len(OWN[speaks].lines)] == OWN[speaks].lines
    beside = told.lines[len(OWN[speaks].lines):]
    # A sale the rule asks for stands until it is done; news he has read is over.
    said = {NEWS: rule != 'absent', RULE: news == 'unread'}[speaks]
    other = RULE if speaks == NEWS else NEWS
    assert beside == ((LINE[other],) if said else ())
    assert '简报' not in told.title + told.body
    assert told.level == ('warning' if speaks == RULE or rule == 'unread' else 'info'), 'what he has read rings no more'
    assert told.href == (OWN[NEWS].href if speaks == NEWS or news == 'unread' else '/review'), 'the announcements stand on the page of the next brief'


def test_the_words_of_a_typical_evening_in_both_languages():
    rule = Part(names=('示例银行', '示例电子', '示例能源'), level='warning')
    news = Words('info', '示例控股：盈利警告', ('17:48 公布。',), '/review?date=2026-03-09')
    told = joined(NEWS, brief=Part(), rule=rule, news=Part(now=news))
    assert (told.title, told.body) == ('示例控股：盈利警告', '17:48 公布。\n你的规则要求卖：示例银行、示例电子 等 3 只。')
    assert english(told.body).split('\n')[1] == 'Your rule asks for a sale: 示例银行, 示例电子 and others (3 stocks).'
    late = joined(RULE, rule=Part(now=OWN[RULE]), news=Part(names=('示例控股', '示例软件')))
    assert late.lines[-1] == '财报日与公司大事：示例控股、示例软件。' and english(late.lines[-1]) == 'Results days and company events: 示例控股, 示例软件.'
    assert not CHINESE.search(''.join(english(line) for line in joined(NEWS, rule=part(RULE, 'unread', NEWS), news=Part(now=OWN[NEWS])).lines))


def test_a_rule_with_nothing_new_stands_below_unread_news_and_loses_nothing():
    known = Words('info', evening_notice.asks_to_sell(['Alpha', 'Beta']), ('Known: Alpha, Beta.', 'Alpha: bought again.'), '/review')
    news = Part(names=NAMES[NEWS], href=OWN[NEWS].href, said=OWN[NEWS])
    told = joined(RULE, rule=Part(now=known), news=news)
    assert told == Words('info', 'Gamma: results', ('Published at 19:32.', LINE[RULE], 'Alpha: bought again.'), OWN[NEWS].href)
    assert joined(RULE, rule=Part(now=known), news=replace(news, read=True)) == known, 'news he has read is over'
    assert joined(RULE, rule=Part(now=OWN[RULE]), news=news).title == OWN[RULE].title, 'what is new gives the title'


def test_nothing_is_said_of_a_part_that_names_nobody():
    """He has booked every sale since, or the rule was stopped."""
    told = joined(NEWS, rule=Part(names=(), level='warning'), news=Part(now=OWN[NEWS]))
    assert told == OWN[NEWS] and told.level == 'info'


COUNTS = Words('info', 'Looking back on March', ('2 by the rule, 5 not.',), '/trades?view=rule&rule=mine')
IN_A_LINE = 'Looking back on March：2 by the rule, 5 not.'


def test_the_month_is_one_more_line_until_he_has_read_it():
    month, news = Part(said=COUNTS), part(NEWS, 'unread', RULE)
    assert joined(RULE, rule=Part(), month=month) == COUNTS
    assert joined(RULE, rule=Part(), news=news, month=month) == COUNTS._replace(lines=(*COUNTS.lines, LINE[NEWS]))
    assert joined(RULE, rule=Part(now=OWN[RULE]), month=month) == OWN[RULE]._replace(lines=(*OWN[RULE].lines, IN_A_LINE))
    assert joined(NEWS, news=Part(now=OWN[NEWS]), month=month) == OWN[NEWS]._replace(lines=(*OWN[NEWS].lines, IN_A_LINE))
    assert joined(NEWS, news=Part(now=OWN[NEWS]), month=replace(month, read=True)) == OWN[NEWS] and joined(BRIEF, brief=Part(now=OWN[BRIEF]), month=month) is None
    assert english(joined(NEWS, news=Part(now=OWN[NEWS]), month=month).lines[-1]) == 'Looking back on March: 2 by the rule, 5 not.'


# -- the inbox -------------------------------------------------------------------------------------------

@pytest.fixture
def inbox(tmp_path, monkeypatch):
    monkeypatch.setenv('PORTFOLIO_DIR', str(tmp_path))
    pushed = []
    monkeypatch.setattr(notify, '_deliverers', [])
    notify.register_deliverer(pushed.append)
    yield pushed
    assert notify.flush(5)


def speak(kind, day=DAY, **more):
    return publish(kind, day, OWN[kind], NAMES[kind], **more)


def about(item):
    text = item['title'] + item['body']
    return {kind for kind, sign in ((BRIEF, '简报'), (RULE, 'Alpha'), (NEWS, 'Gamma')) if sign in text}


@pytest.mark.parametrize('order', [order for count in (1, 2, 3) for order in itertools.permutations((BRIEF, RULE, NEWS), count)])
@pytest.mark.parametrize('opens', itertools.product((False, True), repeat=2))
def test_in_whatever_order_they_come_one_waits_and_nothing_is_lost(inbox, order, opens):
    """``opens``: he opens what is waiting before the next run."""
    seen = set()
    for kind, reads in zip(order, (*opens, False)):
        speak(kind)
        waiting = [item for item in notes() if item['read_at'] is None]
        assert len(waiting) <= 1
        told = seen | {kind for item in waiting for kind in about(item)}
        spoken = {*order[:order.index(kind) + 1]}
        assert spoken - told <= ({BRIEF} if spoken != {BRIEF} else set()), 'only the brief is left out, beside something else'
        assert speak(kind) is None and [item for item in notes() if item['read_at'] is None] == waiting, 'a run made again says nothing twice'
        if reads and waiting:
            notify.mark_read(waiting[0]['seq'])
            seen |= about(waiting[0])
    [last] = [item for item in notes() if item['read_at'] is None] or [notes()[-1]]
    assert BRIEF not in about(last) or about(last) == {BRIEF}
    # A channel has passed on each thing once.
    assert notify.flush(5) and [about(item) for item in inbox] == [{kind} for kind in order if kind in {kind for item in inbox for kind in about(item)}]
    assert not any(LINE[RULE] in item['body'] or LINE[NEWS] in item['body'] for item in inbox)


def test_the_replaced_one_is_named_and_what_is_kept_is_for_the_program_alone(inbox):
    first, second = speak(BRIEF), speak(RULE, data={'kind': 'my_rule'})
    [brief, rule] = notes()
    assert (brief['seq'], rule['seq']) == (first, second) and brief['read_at'] is not None
    assert rule['data'] == {'kind': 'my_rule', 'trading_date': DAY, 'href': '/review', 'replaces': [first]}
    [found] = notify.find([evening_notice.key(RULE, DAY)])
    assert found['kept'] == {RULE: {'names': ['Alpha', 'Beta'], 'level': 'warning', 'href': '/review'}}
    assert notify.flush(5) and '_kept' not in str(inbox)


def test_the_month_stays_with_what_comes_later_and_after_what_the_rule_asked_for_is_over(inbox):
    publish(RULE, DAY, OWN[RULE], NAMES[RULE], month=COUNTS)
    speak(NEWS)
    [entry] = [item for item in notes() if item['read_at'] is None]
    assert entry['title'] == OWN[NEWS].title and entry['body'].split('\n') == [*OWN[NEWS].lines, LINE[RULE], IN_A_LINE]
    evening_notice.retire(DAY)
    [entry] = [item for item in notes() if item['read_at'] is None]
    assert entry['body'].split('\n') == [*OWN[NEWS].lines, IN_A_LINE], 'the rule has said it anew elsewhere'
    publish(RULE, '2026-03-09', None, month=COUNTS)
    evening_notice.retire('2026-03-09')
    assert [item['title'] for item in notes() if item['read_at'] is None] == [OWN[NEWS].title, COUNTS.title], 'nothing in it is over'
    assert notify.flush(5) and [(item['title'], item['body'].count(IN_A_LINE)) for item in inbox] == [(OWN[RULE].title, 1), (OWN[NEWS].title, 0), (COUNTS.title, 0)], \
        'a channel gets each of it once'
    assert MONTH in notify.find([evening_notice.key(RULE, '2026-03-09')])[0]['kept']


def test_both_happen_or_none(inbox, monkeypatch):
    speak(RULE)
    monkeypatch.setattr(notify, 'mark_read', lambda seq: 1 / 0)
    with pytest.raises(ZeroDivisionError):
        speak(NEWS)
    [item] = notes()
    assert item['read_at'] is None and about(item) == {RULE}


def test_another_day_is_another_entry(inbox):
    speak(RULE, '2026-03-05')
    speak(NEWS, '2026-03-05')
    speak(BRIEF)
    speak(RULE)
    assert [(item['data']['trading_date'], about(item)) for item in notes(unread=True)] == [('2026-03-05', {RULE, NEWS}), (DAY, {RULE})]


def test_of_an_earlier_evening_only_the_news_stays(inbox):
    brief, asks = speak(BRIEF, '2026-03-03'), speak(RULE, '2026-03-04')
    seq = speak(RULE, older='2026-03-04')
    assert [item['seq'] for item in notes(unread=True)] == [brief, seq] and notes()[-1]['data']['replaces'] == [asks], 'what the rule did not say stays'
    # Whichever of the two spoke last: he would hear of the news from nobody else, and what the rule asks for is told anew.
    for day, order in (('2026-03-10', (RULE, NEWS)), ('2026-03-11', (NEWS, RULE)), ('2026-03-12', (NEWS,))):
        numbers = [speak(kind, day) for kind in order]
        evening_notice.retire(day)
        [left] = [item for item in notes(unread=True) if item['data']['trading_date'] == day]
        assert (left['seq'], left['level'], left['title'], left['body']) == (numbers[-1], 'info', OWN[NEWS].title, OWN[NEWS].body)
        assert left['data']['href'] == OWN[NEWS].href and notify.find(seqs=[numbers[-1]])[0]['kept'].keys() == {NEWS}
        evening_notice.retire(day)
        assert left in notes(unread=True), 'once is enough'
    read = speak(RULE, '2026-03-13')
    notify.mark_read(read)
    before = notes()
    evening_notice.retire('2026-03-13')
    assert notes() == before and notify.flush(5) and len(inbox) == 9, 'no channel hears of it'


# -- the three runs as they are --------------------------------------------------------------------------

def night(day, hour='21:43', *papers, monkeypatch, desk):
    """The look at the announcements of ``day`` has read ``papers``; its notice."""
    moment = f'{day} {hour}'
    if papers:
        look(f'{day} 21:40', *papers)
    desk.clock.set(moment)
    monkeypatch.setattr(tell, '_held', lambda day: held(ELECTRONICS, HOLDING, SOFTWARE))
    with desk_store.pinned_now(moment_of(moment)):
        return tell.tell(desk.clock.session(), day)


def warning(day=DAY, ticker=HOLDING):
    return notice(ticker, f'{day} 17:48', '盈利警告', 'F', 1)


def said(unread=True):
    return [(item['level'], item['title'], item['body']) for item in notes(unread=unread)]


@pytest.fixture
def desk(world):  # noqa: F811
    return world({BANK: bars('2026-03-02', '2026-03-31'), POWER: LATE}, {BANK: DAY})


def test_a_brief_a_request_and_a_warning_are_one_entry(desk, monkeypatch):
    at(desk, '2026-03-05 17:30')
    briefs.announce('postmarket', DAY)
    assert said() == [('info', '盘后简报', f'{DAY} 的盘后简报已生成，点击查看。')]
    at(desk, f'{DAY} 17:30')
    asks = '9999：3 月 6 日收盘价小于 9.5，已经过了 4 个交易日。'
    assert said() == [('warning', '你的规则要求卖：9999', asks)], 'the brief goes without a word'
    night(DAY, '21:43', warning(), monkeypatch=monkeypatch, desk=desk)
    assert said() == [('warning', '示例控股：盈利警告', '17:48 公布。点开可看标题和原文。\n你的规则要求卖：9999。')]
    assert notes()[-1]['data']['href'] == '/review?date=2026-03-09' and len(notes()) == 3, 'the page of the next brief shows the block and the announcements'
    assert not re.search(r'\d+ 股|元|¥|账户|卖出去|马上|赶紧|今天', ''.join(map(str, said())))
    # The next evening the rule takes back what it said, but not the news he has not read.
    at(desk, '2026-03-09 17:30')
    assert said() == [('info', '示例控股：盈利警告', '17:48 公布。点开可看标题和原文。'), ('info', '你的规则要求卖：9999', '之前就要求卖的，还没有卖。')]
    assert english(said()[0][2]) == 'Published at 17:48. Open it for the titles and links.', 'in both languages still'


def test_a_rule_that_is_stopped_leaves_no_sentence_in_unread_news(desk, monkeypatch):
    at(desk, '2026-03-05 17:30', f'{DAY} 17:30')
    night(DAY, '21:43', warning(), monkeypatch=monkeypatch, desk=desk)
    evening.withdraw()
    assert said() == [('info', '示例控股：盈利警告', '17:48 公布。点开可看标题和原文。')]


def test_after_he_has_read_it_only_what_is_new_and_what_is_still_asked_for(desk, monkeypatch):
    at(desk, '2026-03-05 17:30', f'{DAY} 17:30')
    notify.mark_read(notes()[-1]['seq'])
    night(DAY, '21:43', warning(), monkeypatch=monkeypatch, desk=desk)
    assert said() == [('info', '示例控股：盈利警告', '17:48 公布。点开可看标题和原文。\n你的规则要求卖：9999。')]


@pytest.mark.parametrize('since', ['sold', 'stopped', 'off'])
def test_what_the_rule_no_longer_asks_for_is_not_said(desk, monkeypatch, since):
    at(desk, '2026-03-05 17:30', f'{DAY} 17:30')
    if since == 'off':
        monkeypatch.setenv(evening.DISABLE_ENV, '0')
    else:
        desk.opened.clear()
        if since == 'stopped':
            evening.withdraw()
    night(DAY, '21:43', warning(), monkeypatch=monkeypatch, desk=desk)
    assert said() == [('info', '示例控股：盈利警告', '17:48 公布。点开可看标题和原文。')]


def test_when_the_records_cannot_be_read_the_evening_is_taken_at_its_word(desk, monkeypatch):
    at(desk, '2026-03-05 17:30', f'{DAY} 17:30')
    desk.broken = 'ledger'
    night(DAY, '21:43', warning(), monkeypatch=monkeypatch, desk=desk)
    assert said()[0][2].endswith('\n你的规则要求卖：9999。')


def test_a_late_close_and_then_the_news(desk, monkeypatch):
    desk.opened[POWER] = DAY
    at(desk, '2026-03-05 17:30', f'{DAY} 17:30', f'{DAY} 18:40')
    assert said() == [('warning', '你的规则要求卖：9997', '9997：3 月 6 日收盘价小于 9.5，已经过了 4 个交易日。\n还有 1 只之前就要求卖：9999。')]
    night(DAY, '21:43', warning(), monkeypatch=monkeypatch, desk=desk)
    assert said()[0][2].split('\n')[1:] == ['你的规则要求卖：9997、9999。']


def test_a_backend_that_starts_late_in_the_evening(desk, monkeypatch):
    """All three are due at once, and the news is there first."""
    at(desk, '2026-03-05 17:30')
    night(DAY, '22:01', warning(), monkeypatch=monkeypatch, desk=desk)
    at(desk, f'{DAY} 22:02')
    briefs.announce('postmarket', DAY)
    [told] = notes(unread=True)
    assert (told['title'], told['body'].split('\n')[1:]) == ('你的规则要求卖：9999', ['财报日与公司大事：示例控股。'])
    assert told['level'] == 'warning' and told['data']['href'] == '/review?date=2026-03-09'
    assert '盘后简报' not in str(notes()), 'the brief that is ready last adds nothing'


def test_a_rule_that_only_repeats_itself_leaves_unread_news_at_the_top(desk, inbox, monkeypatch):
    """The rule could not be worked out until the news was there, and he knew the day before all it asks for."""
    at(desk, '2026-03-05 17:30', f'{DAY} 17:30')
    night('2026-03-09', '21:43', warning('2026-03-09'), monkeypatch=monkeypatch, desk=desk)
    at(desk, '2026-03-09 22:00')
    [told] = notes(unread=True)
    asks = '你的规则要求卖：9999'
    assert (told['title'], told['body']) == ('示例控股：盈利警告', f'17:48 公布。点开可看标题和原文。\n{asks}。')
    assert (told['level'], told['data']['trading_date'], told['data']['href']) == ('info', '2026-03-09', '/review?date=2026-03-10')
    assert english(told['body']).endswith('\nYour rule asks for a sale: 9999.')
    # A channel, which has passed the news on before, gets the words of the rule.
    assert notify.flush(5) and [(item['title'], item['body']) for item in inbox][-2:] == [
        ('示例控股：盈利警告', '17:48 公布。点开可看标题和原文。'), (asks, '之前就要求卖的，还没有卖。')]
    assert evening.still_asked(desk.clock.session(), '2026-03-09') == ('9999',)


def test_a_run_with_nothing_to_say_or_that_fails_changes_nothing(desk, monkeypatch):
    at(desk, '2026-03-05 17:30', f'{DAY} 17:30')
    before = notes()
    night(DAY, '21:43', notice(HOLDING, f'{DAY} 17:48', '翌日披露报表'), monkeypatch=monkeypatch, desk=desk)
    assert notes() == before
    monkeypatch.setattr(tell, '_words', lambda *rest: 1 / 0)
    with pytest.raises(ZeroDivisionError):                      # core.routines.facts logs it: tests/facts/test_routine.py
        night(DAY, '21:43', warning(ticker=ELECTRONICS), monkeypatch=monkeypatch, desk=desk)
    assert notes() == before


def test_on_a_saturday_there_is_only_the_news(desk, monkeypatch):
    at(desk, '2026-03-05 17:30', f'{DAY} 17:30')
    night('2026-03-07', '21:43', warning('2026-03-07'), monkeypatch=monkeypatch, desk=desk)
    assert [item[1:] for item in said()] == [('你的规则要求卖：9999', '9999：3 月 6 日收盘价小于 9.5，已经过了 4 个交易日。'), ('示例控股：盈利警告', '17:48 公布。点开可看标题和原文。')]
    assert date.fromisoformat(notes()[-1]['data']['trading_date']).weekday() == 5


def test_a_run_that_ends_after_midnight_belongs_to_its_evening(desk, monkeypatch):
    at(desk, '2026-03-05 17:30', f'{DAY} 17:30')
    look(f'{DAY} 21:40', warning())
    desk.clock.set('2026-03-07 00:06')
    monkeypatch.setattr(tell, '_held', lambda day: held(HOLDING))
    monkeypatch.setattr(desk, 'state', lambda clock, day=None, state=desk.state: state(_at(clock, day), day), raising=False)
    with desk_store.pinned_now(moment_of('2026-03-07 00:06')):
        tell.tell(desk.clock.session(), DAY)
    [told] = notes(unread=True)
    assert told['data']['trading_date'] == DAY and told['body'] == '3 月 6 日 17:48 公布。点开可看标题和原文。\n你的规则要求卖：9999。'


def _at(clock, day):
    """The stand-in for the desk wants to be asked on the day itself."""
    from datetime import datetime

    from core.market.calendar import SessionClock
    return SessionClock(lambda: datetime.fromisoformat(f'{day}T21:43:00').replace(tzinfo=SHANGHAI))


@pytest.mark.parametrize('off, unread', [
    ('brief', ['示例控股：盈利警告']), ('rule', ['示例控股：盈利警告']), ('news', ['你的规则要求卖：9999'])])
def test_switching_one_off_removes_only_its_part(desk, monkeypatch, off, unread):
    at(desk, '2026-03-05 17:30')
    monkeypatch.setenv({'brief': 'TRACKER_POSTMARKET', 'rule': evening.DISABLE_ENV, 'news': 'TRACKER_FACTS'}[off], '0')
    if off != 'brief':
        briefs.announce('postmarket', DAY)
    at(desk, f'{DAY} 17:30')
    night(DAY, '21:43', warning(), monkeypatch=monkeypatch, desk=desk)
    assert [item[1] for item in said()] == unread
    assert ('你的规则' in said()[0][2]) == (off == 'brief')
