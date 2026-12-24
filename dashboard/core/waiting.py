"""Waiting for an event with a time limit, in a loop that is stopped by cancelling it."""
import asyncio


async def set_within(event: asyncio.Event, seconds: float) -> bool:
    """Wait until ``event`` is set, ``seconds`` at most; whether it is set.

    Not ``asyncio.wait_for(event.wait(), seconds)``: in Python 3.10 and 3.11 that returns normally when the task is
    cancelled at the moment the event is set. The cancellation is lost, the loop goes on, and whoever stops it waits
    for ever.
    """
    waiter = asyncio.ensure_future(event.wait())
    try:
        await asyncio.wait({waiter}, timeout=seconds)
    finally:
        waiter.cancel()
    return event.is_set()
