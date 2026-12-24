"""No test looks a security's name up on the network (``core.market.names``), and none passes on what it learned about a
provider: after a dropped connection the loader leaves Eastmoney alone for a while (``EASTMONEY_PAUSE``)."""
import os
import sys

import pytest

os.environ.setdefault('TRACKER_NAME_LOOKUP', '0')


@pytest.fixture(autouse=True)
def _no_paused_provider():
    yield
    loader = sys.modules.get('backtesting.data.loader')
    if loader is not None:
        loader.EASTMONEY_PAUSE.reset()
