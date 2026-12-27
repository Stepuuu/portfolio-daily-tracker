"""Waiting for work in another thread by the work, not by the clock: on a busy machine the same run takes ten times as long."""
import time

#: Seconds in which nothing at all moves: then it hangs.
STILL = 120.0


def _where(task):
    return task.status, task.stage, task.stage_detail, task.progress, repr(task.checks), task.subject


def ended(task, *events):
    """Wait until ``events`` of a task (its end by default) are set; False when nothing about it has moved for STILL seconds."""
    events = events or (task.done_event,)
    was, since = _where(task), time.monotonic()
    while not all(event.is_set() for event in events):
        next(event for event in events if not event.is_set()).wait(0.05)
        now = _where(task)
        if now != was:
            was, since = now, time.monotonic()
        elif time.monotonic() - since > STILL:
            return False
    return True
