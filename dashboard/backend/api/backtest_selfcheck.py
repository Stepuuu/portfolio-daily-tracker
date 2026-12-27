"""GET /api/backtest/selfcheck, and what the backtester does beside the requests: undoing a write that was cut off when the
application ended the last time, its check of itself after an update, and stopping what runs when the application ends."""
import asyncio
import logging
import sys
from contextlib import asynccontextmanager, suppress

from fastapi import APIRouter

logger = logging.getLogger(__name__)
router = APIRouter()


@router.get("/selfcheck", summary="程序对自己的核对: 手算的例子、另一套程序、偷看明天的策略")
def get_selfcheck():
    """SelfCheck: the stored answer for this version; nothing is run (backtesting/selfcheck.py does that in the background)."""
    from backtesting import selfcheck
    return selfcheck.stored()


@asynccontextmanager
async def background(app):
    """For the life of the application, also when it is the research part alone."""
    from backtesting import storage
    await asyncio.to_thread(storage.undo_unfinished_writes)

    async def check():
        from backtesting import selfcheck
        await selfcheck.keep_up_to_date()
    checking = asyncio.create_task(check())
    try:
        yield
    finally:
        checking.cancel()
        with suppress(asyncio.CancelledError):
            await checking
        stop()


def stop() -> None:
    """Updates and searches that wait are not begun any more, the process kept ready for own code ends. What was never used is not loaded."""
    for module, name in (("backend.api.backtest_data", "stop_updates"), ("backend.api.backtest_sweeps", "stop_searches"), ("backtesting.sandbox", "shutdown")):
        ending = getattr(sys.modules.get(module), name, None)
        if ending is not None:
            try:
                ending()
            except Exception:
                logger.exception("[Backtest] %s.%s failed", module, name)
