"""Compressed answers for one part of the API: the bars and results of the backtester are long JSON tables that shrink to about a fifth."""
from starlette.middleware.gzip import GZipMiddleware

SMALLEST = 1024                        # bytes; a shorter answer is sent as it is
LEVEL = 5                              # nearly as small as 9, in a third of the time


class Compressed:
    """ASGI middleware: gzip for paths under ``prefix`` when the browser takes it; everything else passes untouched."""

    def __init__(self, app, prefix: str):
        self.app, self.prefix = app, prefix
        self.compressing = GZipMiddleware(app, minimum_size=SMALLEST, compresslevel=LEVEL)

    async def __call__(self, scope, receive, send):
        inside = scope["type"] == "http" and scope["path"].startswith(self.prefix)
        await (self.compressing if inside else self.app)(scope, receive, send)
