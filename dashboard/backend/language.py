"""The language of an answer: the page names it in ``X-Tracker-Language``, and the texts made with ``core.texts.msg`` are
exchanged for that language when the answer is written. Without the header everything is Chinese."""
from __future__ import annotations

from typing import Any

from starlette.responses import JSONResponse

from core.texts import LANGUAGES, current, spoken

HEADER = 'X-Tracker-Language'


class Answer(JSONResponse):
    """A JSON answer in the language of the request."""

    def render(self, content: Any) -> bytes:
        return super().render(spoken(content))


class LanguageOfRequest:
    """ASGI middleware: remembers the language a request asks for while it is answered."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        asked = 'zh'
        if scope['type'] == 'http':
            name = HEADER.lower().encode()
            asked = next((value.decode('latin-1') for key, value in scope['headers'] if key == name), 'zh')
        token = current.set(asked if asked in LANGUAGES else 'zh')
        try:
            await self.app(scope, receive, send)
        finally:
            current.reset(token)
