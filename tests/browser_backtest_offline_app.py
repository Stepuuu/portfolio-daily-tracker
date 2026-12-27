"""The whole application without a network: every name outside this machine is unknown at once.

What the backtest pages show then is made by the service itself, from the prices that were brought in through the page. One question is answered
here: which dividends the invented stocks paid. 600000 none; 600010 one new share for each old one, halfway; nobody knows it for US:SMOK, and then the
service refuses to run, because a return without the dividends is wrong."""
import os
import socket
from contextlib import asynccontextmanager

# A proxy on this machine would resolve the names itself.
for _name in ("http_proxy", "https_proxy", "all_proxy"):
    os.environ.pop(_name, None)
    os.environ.pop(_name.upper(), None)

_resolve = socket.getaddrinfo


def _only_here(host, *rest, **more):
    if (host.decode() if isinstance(host, bytes) else host) not in (None, "", "localhost", "127.0.0.1", "::1"):
        raise socket.gaierror(socket.EAI_NONAME, "no network in this smoke")
    return _resolve(host, *rest, **more)


socket.getaddrinfo = _only_here

from backend.main import app   # noqa: E402
from backtesting.contracts import ActionsUnavailable, CorporateAction   # noqa: E402
from backtesting.data.actions import Actions   # noqa: E402
from backtesting.data.loader import DataLoader   # noqa: E402
from backtesting.data.symbols import resolve   # noqa: E402


def _events(self, symbol, start_date, end_date):
    ticker = resolve(symbol).ticker
    if ticker == "US:SMOK":
        raise ActionsUnavailable("没有取到 US:SMOK 的分红和拆合股。")
    day = os.environ.get("SMOKE_BONUS_DAY")
    if ticker != "SHA:600010" or not day or not start_date < day <= end_date:
        return Actions(answered=("smoke",))
    return Actions([CorporateAction(day, share_ratio=1.0, kinds=("bonus",), sources=("sina", "eastmoney"), checked=True)], answered=("sina", "eastmoney"))


DataLoader.get_actions = _events


@asynccontextmanager
async def _nothing_beside(_):
    yield


app.router.lifespan_context = _nothing_beside
