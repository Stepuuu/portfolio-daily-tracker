"""Feature registry for the daily-desk features.

Each feature package adds its router and, if it has one, its background task
here, so that ``backend/main.py`` does not have to change again.

Imports happen inside the functions: a feature that fails to import must not
take the whole API down at module import time.

Separately installed modules (``TRACKER_EXTENSIONS``) add routers and tasks of
the same shapes through ``backend/extensions.py``, without editing this file.
"""
from contextlib import AsyncExitStack, asynccontextmanager
import os
from typing import Callable, List, Tuple

from fastapi import APIRouter, FastAPI

RouterEntry = Tuple[APIRouter, str, List[str]]


def routers() -> List[RouterEntry]:
    """Routers to mount, as ``(router, prefix, tags)``."""
    entries: List[RouterEntry] = []

    # -- application status -------------------------------------------------
    from backend.api import app_status
    entries.append((app_status.router, "/api/app", ["应用状态"]))

    # -- market data and the Today page ------------------------------------
    from backend.api import today
    entries.append((today.router, "/api", ["今日"]))

    # -- performance and the review of the owner's own trades ----------------
    from backend.api import my_rule, performance, rule_check, trades
    from core.my_rule import store as _rule_store  # noqa: F401  Register the schema before the startup migration.
    entries.append((performance.router, "/api/tracker", ["收益与回撤"]))
    entries.append((trades.router, "/api/trades", ["交易复盘"]))
    entries.append((rule_check.router, "/api/rule-check", ["按规则对账"]))
    entries.append((my_rule.router, "/api/my-rule", ["我的规则"]))
    from backend.api import facts, financials, microstructure, portfolio_research
    entries.append((microstructure.router, "/api/microstructure", ["逐笔实验"]))
    entries.append((financials.router, "/api/financials", ["财务报表"]))
    entries.append((portfolio_research.router, "/api/portfolio-research", ["持仓研判"]))
    entries.append((facts.router, "/api/facts", ["买卖当时"]))

    # -- notifications and confirmations -----------------------------------
    from backend.api import notifications, proposals
    entries.append((notifications.router, "/api/notifications", ["通知"]))
    entries.append((proposals.router, "/api/proposals", ["待确认方案"]))

    # -- accounts -----------------------------------------------------------
    from backend.api import accounts
    entries.append((accounts.router, "/api/accounts", ["账户费率"]))

    # -- watchlist ----------------------------------------------------------
    from backend.api import instruments, watchlist
    entries.append((watchlist.router, "/api/watchlist", ["自选"]))
    entries.append((instruments.router, "/api/instruments", ["代码搜索"]))

    # -- alerts -------------------------------------------------------------
    from backend.api import alerts
    entries.append((alerts.router, "/api/alerts", ["提醒"]))

    # -- trade plans --------------------------------------------------------
    from backend.api import plans
    entries.append((plans.router, "/api/plans", ["交易计划"]))

    # -- pre-market and post-market routines --------------------------------
    from backend.api import routines
    entries.append((routines.router, "/api/routines", ["例行任务"]))
    from backend.api import briefs
    entries.append((briefs.router, "/api/briefs", ["盘前盘后简报"]))

    # -- imports ------------------------------------------------------------
    from backend.api import imports
    entries.append((imports.router, "/api/imports", ["导入"]))

    # -- first-run setup wizard ----------------------------------------------
    from backend.api import setup
    entries.append((setup.router, "/api/setup", ["设置向导"]))

    # -- desk store backup (设置 › 备份与导出) --------------------------------
    from backend.api import desk
    entries.append((desk.router, "/api/desk", ["备份"]))

    return entries


def research_tasks() -> List[Callable]:
    """What the backtester needs beside the requests, also when it is all there is (``TRACKER_LAB_ONLY=1``): a write that was cut off
    is undone, the check of itself, and the end of what it leaves running."""
    from backend.api import backtest_selfcheck
    return [backtest_selfcheck.background]


def background_tasks() -> List[Callable]:
    """Factories ``f(app)`` returning an async context manager.

    Each one runs for the lifetime of the application. When ``TRACKER_LAB_ONLY=1``
    only ``research_tasks`` are started.
    """
    factories: List[Callable] = []

    # -- desk store -----------------------------------------------------------
    factories.append(desk_store_upgrade)

    # -- alerts -------------------------------------------------------------
    from core.alerts import monitor as alert_monitor
    factories.append(alert_monitor.background)

    # -- pre-market and post-market routines --------------------------------
    from core.routines.scheduler import background as routines_background
    factories.append(routines_background)
    from backend.api import microstructure, portfolio_research
    factories.extend((microstructure.background, portfolio_research.background))

    # -- backtester ---------------------------------------------------------
    factories.extend(research_tasks())

    # -- extensions (TRACKER_EXTENSIONS; docs/EXTENSIONS.md), after every built-in task ----
    from backend import extensions
    if extensions.loaded():
        factories.append(extensions.background)

    return factories


@asynccontextmanager
async def desk_store_upgrade(app: FastAPI):
    """Upgrade the schemas of an existing ``desk.sqlite3`` once, at start-up.

    Requests that only read never migrate the store, so this is where an
    upgraded release brings an existing file up to date. Skipped in demo mode,
    which must not change any data, and when the file does not exist yet (the
    first write creates it).
    """
    if os.environ.get("TRACKER_DEMO_MODE") != "1":
        from core import desk_store
        desk_store.migrate_registered()
    yield


@asynccontextmanager
async def background(app: FastAPI, tasks: Callable[[], List[Callable]] = background_tasks):
    """Run every registered background task until the application stops; ``tasks``: which ones."""
    async with AsyncExitStack() as stack:
        for factory in tasks():
            await stack.enter_async_context(factory(app))
        yield
