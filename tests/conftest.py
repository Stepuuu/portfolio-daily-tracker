"""No test looks a security's name up on the network (``core.market.names``) or asks for bars there, and none passes on what it
learned: after a dropped connection the loader leaves Eastmoney alone for a while (``EASTMONEY_PAUSE``), and it keeps the dividends of
a stock for the charts (``EVENTS_MEMORY``)."""
import os
import sys

import httpx
import pytest
import requests

os.environ.setdefault('TRACKER_NAME_LOOKUP', '0')


@pytest.fixture(autouse=True)
def _no_paused_provider():
    yield
    loader = sys.modules.get('backtesting.data.loader')
    if 'core.market.polite' in sys.modules:
        sys.modules['core.market.polite'].forget()
    if loader is not None:
        loader.EASTMONEY_PAUSE.reset()
        loader.EVENTS_MEMORY.clear()


@pytest.fixture(autouse=True)
def _no_bars_from_the_network(monkeypatch):
    """The clients of the bars' sources refuse unless a test hands in a transport or a stand-in (``tests/fake_market.py``)."""
    from core.facts import web
    from core.market import polite, tencent_bars

    def offline(function):
        def call(*args, transport=None, **kwargs):
            if transport is None:
                raise httpx.ConnectError('no test asks the network')
            return function(*args, transport=transport, **kwargs)
        return call

    def refused(*args, **kwargs):
        raise requests.exceptions.ConnectionError('no test asks the network')
    monkeypatch.setattr(requests.sessions.Session, 'request', refused)       # akshare's way
    monkeypatch.setattr(polite, 'fetch', offline(polite.fetch))
    monkeypatch.setattr(tencent_bars, 'open_client', offline(tencent_bars.open_client))
    monkeypatch.setattr(web, 'open_client', offline(web.open_client))         # announcements and results days
