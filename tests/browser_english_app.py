"""Production routes for the English walk of the other pages: the settings fixture (an assistant without a model and with a
memory of its own, the research lab), the backtest fixture (made-up bars, no network) and the brief fixture (both briefs, made at start on the script's clock), with a
comment in Chinese from a fictional model, as the application asks for one."""
from contextlib import asynccontextmanager
import types

import browser_backtest_app  # noqa: F401  its bars and its reading
import browser_brief_app
import browser_settings_app
from backend.main import app
from core.routines import brief_commentary


class Model:
    display_name = "Fictional model"
    config = types.SimpleNamespace(model="fictional-1")

    async def chat(self, messages, **options):
        return types.SimpleNamespace(content="虚构的点评：组合今天变化不大。")


@asynccontextmanager
async def fixture_lifespan(app):
    brief_commentary.use_llm(Model)
    async with browser_settings_app.fixture_lifespan(app), browser_brief_app.fixture_lifespan(app):
        yield


app.router.lifespan_context = fixture_lifespan
