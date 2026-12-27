"""From the source's answer to what he reads: two real runs of the routine, the real notice, the real pre-market brief. No network."""
import asyncio
from datetime import date

import httpx
import pytest

from core import desk_store, notify
from core.facts import brief as company_events
from core.facts import web
from core.market.calendar import SessionClock
from core.routines import briefs, facts, scheduler
from tests.facts.scripted import NOTICES, Source, World
from tests.facts.test_brief import at, desk, lines  # noqa: F401 (the fixture)
from tests.fakes import build_ledger, opening, position

HELD = [('SHA:600036', '示例银行'), ('SHE:000002', '示例地产'), ('HKG:00291', '示例啤酒'), ('SHA:510300', '示例沪深300')]


@pytest.fixture
def world(desk, monkeypatch):  # noqa: F811
    monkeypatch.delenv('TRACKER_QUOTE_SOURCE', raising=False)
    build_ledger(desk, [opening('Main', cash={'CNY': '1000', 'HKD': '1000'}, date='2026-11-02', positions=[
        position(ticker, '100', '10', name) for ticker, name in HELD])])
    made = World()
    for code in ('600036', '000002'):
        made.announce(code, '示例:关于日常事项的公告', '2026-06-01 18:00')
    source = Source(monkeypatch, made.answer)
    monkeypatch.setattr(web.Budget, 'wait', lambda budget, seconds: source.waits.wait(max(0, seconds)))       # waiting takes no time
    return made


def run(kind, moment, monkeypatch):
    monkeypatch.setattr(scheduler, 'wall_clock', lambda: at(moment))
    with desk_store.pinned_now(at(moment)):
        return asyncio.run(getattr(facts, kind)(moment[:10]))


def section(moment):
    held = [('Main', ticker, name) for ticker, name in HELD]
    return company_events.section(held, SessionClock(lambda: at(moment)), moment[:10])


def test_an_evening_a_morning_and_the_brief(world, monkeypatch):
    world.announce('600036', '示例银行:2026年度业绩预告', '2027-01-27 19:32')
    world.announce('000002', '示例地产:关于召开临时股东会的通知', '2027-01-27 18:00')
    world.meeting('00291', '2027-01-27 17:10', date(2027, 2, 5))
    assert run('evening', '2027-01-27 21:40', monkeypatch).status == 'ok'
    [told] = notify.list_notifications()
    assert (told['title'], told['body']) == ('示例银行：业绩预告', '19:32 公布。点开可看标题和原文。')

    world.announce('000002', '示例地产:关于收到监管函的公告', '2027-01-27 22:15')
    assert run('morning', '2027-01-28 08:15', monkeypatch).status == 'ok' and len(notify.list_notifications()) == 1
    said = '\n'.join(lines(section('2027-01-28 08:45')))
    assert '示例银行　1 件\n01-27 19:32　业绩预告　示例银行:2026年度业绩预告　[原文]' in said
    assert '示例地产　1 件\n01-27 22:15　监管、问询　示例地产:关于收到监管函的公告　[原文]' in said
    assert '快公布业绩　1 只\n示例啤酒　2 月 5 日（公司已公告董事会日期）' in said and '不可用' not in said and '没有取' not in said
    briefs.save(briefs.assemble(briefs.PREMARKET, '2027-01-28', at('2027-01-28 08:45'), [section('2027-01-28 08:45')]))
    assert run('evening', '2027-01-28 21:40', monkeypatch).status == 'ok' and len(notify.list_notifications()) == 1, 'it stood in the brief'


def test_a_morning_on_which_the_source_is_down(world, monkeypatch):
    assert run('evening', '2027-01-27 21:40', monkeypatch).status == 'ok'
    world.down[NOTICES] = httpx.ConnectError('no route')
    assert run('morning', '2027-01-28 08:15', monkeypatch).status == 'failed'
    part = section('2027-01-28 08:45')
    assert part['status']['code'] == 'unavailable'
    assert lines(part)[0] == '示例银行、示例地产、示例啤酒　1 月 27 日 21:40 以后没有取到公告：数据源连接失败'
