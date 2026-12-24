"""A background loop ends when it is stopped, also at the moment something wakes it.

In Python 3.10 and 3.11 ``asyncio.wait_for`` loses a cancellation that arrives together with the result. A backend
stopped then went on for ever, and Ctrl+C did not end it.
"""
import asyncio

import pytest

from core.close_reports import Watcher
from core.lab_service import LabService
from core.routines.scheduler import Scheduler
from core.waiting import set_within


async def quiet(*_):
    return []


def watcher(tmp_path):
    loop = Watcher({}, interval=60)
    loop.poll = quiet
    return loop, loop.start, loop.stop, lambda: loop._wake.set()


def scheduler(tmp_path):
    loop = Scheduler([], interval=60)
    loop.tick = quiet
    return loop, loop.start, loop.stop, lambda: loop._wake.set()


def research(tmp_path):
    loop = LabService(tmp_path / 'lab')

    def start():
        loop.worker_task = asyncio.create_task(loop._worker())
    return loop, start, loop.stop, loop._wake.set


@pytest.mark.parametrize('make', [watcher, scheduler, research])
def test_stopped_while_something_wakes_it(tmp_path, make):
    async def lifetime(steps):
        loop, start, stop, wake = make(tmp_path)
        start()
        await asyncio.sleep(0.05)       # it waits now
        wake()
        for _ in range(steps):          # each step of the event loop between the call and the stop
            await asyncio.sleep(0)
        stopping = asyncio.ensure_future(stop())
        done, _ = await asyncio.wait({stopping}, timeout=5)
        if not done:                    # let the test end: the second cancellation arrives alone
            stopping.cancel()
            for task in asyncio.all_tasks() - {asyncio.current_task()}:
                task.cancel()
        return bool(done)
    assert [asyncio.run(lifetime(steps)) for steps in range(6)] == [True] * 6


def test_the_wait_tells_whether_the_event_was_set_and_leaves_nothing_behind():
    async def waits():
        event = asyncio.Event()
        assert await set_within(event, 0.01) is False
        asyncio.get_running_loop().call_later(0.01, event.set)
        assert await set_within(event, 60) is True
        assert await set_within(event, 60) is True      # set already
        await asyncio.sleep(0)
        assert asyncio.all_tasks() == {asyncio.current_task()}
    asyncio.run(waits())
