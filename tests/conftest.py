"""No test looks a security's name up on the network (``core.market.names``)."""
import os

os.environ.setdefault('TRACKER_NAME_LOOKUP', '0')
