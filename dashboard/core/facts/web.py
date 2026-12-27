"""Asking the public source of announcements and results: under an honest name, slowly, and not again where nobody answers.

``get_json`` is a GET that gives a JSON object. It introduces itself as ``NAME``, a general name that says nothing about who asks
or where; the connection is direct. What is asked for is a stock code with a period or days, never an account, a number of shares or
a name. One request at a time goes to one host, with a pause before the next.

A request that fails (no connection, no answer in time, another status than 200, no JSON) is made once more after ``AGAIN_AFTER``
seconds. If that fails too, the host is left alone for the rest of the run: every further request to it is refused at once,
without being sent. A run knows this from its ``Budget``; ``asking(budget)`` makes it the one in force. A host that was left alone
in the run before gets a single request first (``careful``).

``get_table`` reads one of the source's tables. Both raise ``Refused``, whose ``kind`` is a text of ``core.provider_errors``.
"""
from __future__ import annotations

import json
import logging
import threading
import time
from contextlib import contextmanager
from contextvars import ContextVar
from decimal import Decimal
from typing import Dict, Iterable, Iterator, List, Mapping, Optional, Sequence
from urllib.parse import urlsplit

import httpx

from core.facts.model import TEXTS_A_RUN
from core.market import polite
from core.market.http import open_client
from core.provider_errors import ERR_PARSE, log_failure

logger = logging.getLogger(__name__)

NAME = 'reports-reader/1.0'
GAP, TEXT_GAP = 1.2, 3.0                 # seconds between two requests to one host; between two texts
AGAIN_AFTER = 5.0
PATIENCE = 20.0                          # seconds for one whole answer
MAX_BYTES = 8 * 1024 * 1024
TABLES = 'https://datacenter-web.eastmoney.com/api/data/v1/get'
NO_ROWS = 9201                           # the tables' code for "nothing there"


class Refused(Exception):
    """No usable answer. ``kind`` is one of the fixed texts of ``core.provider_errors``, never what the source said."""

    def __init__(self, kind: str):
        super().__init__(kind)
        self.kind = kind


class Stopped(Exception):
    """The program is being stopped while a run waits for its turn."""


class Budget:
    """What one run may still ask for: ``texts`` texts of announcements, and nothing of a host that failed twice."""

    def __init__(self, texts: int = TEXTS_A_RUN, *, careful: Iterable[str] = (), stop: Optional[threading.Event] = None):
        self.texts = texts
        self.requests = 0
        self.careful = set(careful)      # hosts that get one try, not two, until they answer
        self.silent: Dict[str, str] = {}      # host -> the kind of its last failure
        self._stop = stop or threading.Event()

    def take_text(self) -> bool:
        """Whether one more text may be read; it counts from now on, also when the source refuses it."""
        self.texts -= 1
        return self.texts >= 0

    def wait(self, seconds: float) -> None:
        if seconds > 0:
            self._stop.wait(seconds)
        if self._stop.is_set():
            raise Stopped


class _Host:
    """One request at a time, and when the last one ended."""

    def __init__(self):
        self.lock = threading.Lock()
        self.ended: Optional[float] = None


_hosts: Dict[str, _Host] = {}
_hosts_lock = threading.Lock()
_in_force: ContextVar[Optional[Budget]] = ContextVar('facts_budget', default=None)


def _now() -> float:
    return time.monotonic()


@contextmanager
def asking(budget: Budget) -> Iterator[Budget]:
    """Every request of this thread inside the block counts for ``budget``."""
    token = _in_force.set(budget)
    try:
        yield budget
    finally:
        _in_force.reset(token)


def get_json(url: str, params: Mapping[str, object], *, gap: float = GAP) -> dict:
    """The JSON object at ``url``; numbers with a point come as ``Decimal``. ``Refused`` when there is none to be had."""
    budget, host = _in_force.get() or Budget(), urlsplit(url).netloc
    if host in budget.silent:
        raise Refused(budget.silent[host])
    more = [False] if host in budget.careful else [True, False]
    for once_more in more:
        try:
            answer = _ask(url, params, host, gap, budget)
        except Stopped:
            raise
        except Exception as exc:         # noqa: BLE001 (whatever a library raises, the caller gets one of the fixed texts)
            kind = log_failure(logger, f'facts: {host}', exc)
            if once_more:
                budget.wait(AGAIN_AFTER)
        else:
            budget.careful.discard(host)
            return answer
    budget.silent[host] = kind
    raise Refused(kind)


def _ask(url: str, params: Mapping[str, object], host: str, gap: float, budget: Budget) -> dict:
    with _hosts_lock:
        place = _hosts.setdefault(host, _Host())
    with place.lock:
        budget.wait(0 if place.ended is None else place.ended + gap - _now())
        budget.requests += 1
        try:
            with polite.turn(host, PATIENCE):
                return _object(_body(url, params))
        finally:
            place.ended = _now()


def _body(url: str, params: Mapping[str, object]) -> bytes:
    until, body = time.monotonic() + PATIENCE, bytearray()
    with open_client(timeout=httpx.Timeout(PATIENCE, connect=8.0), headers={'User-Agent': NAME, 'Accept': 'application/json'},
                     use_env_proxy=False) as client:
        with client.stream('GET', url, params=dict(params)) as answer:
            if answer.status_code != 200:                    # a way to another page is no answer either
                raise RuntimeError(f'status {answer.status_code}')
            for part in answer.iter_bytes():
                body += part
                if len(body) > MAX_BYTES:
                    raise ValueError('the answer is too long')
                if time.monotonic() > until:
                    raise httpx.ReadTimeout('the answer did not end in time')
    return bytes(body)


def _object(body: bytes) -> dict:
    def refuse(name: str):
        raise ValueError(f'{name} is no number')
    try:
        answer = json.loads(body, parse_float=Decimal, parse_constant=refuse)
    except RecursionError:
        raise ValueError('the answer is nested too deeply') from None
    if not isinstance(answer, dict):
        raise ValueError('the answer is no object')
    return answer


def get_table(report: str, where: str, *, columns: Sequence[str], newest_by: str, rows: int) -> List[dict]:
    """The newest ``rows`` rows of one of the source's tables; none when it says that there is nothing."""
    answer = get_json(TABLES, dict(reportName=report, columns=','.join(columns), filter=where, pageNumber=1, pageSize=rows,
                                   sortTypes=-1, sortColumns=newest_by, source='WEB', client='WEB'))
    if answer.get('result') is None and answer.get('code') == NO_ROWS:
        return []
    found = answer['result'].get('data') if isinstance(answer.get('result'), dict) else None
    if not isinstance(found, list) or not all(isinstance(row, dict) for row in found):
        logger.warning('facts: the table %s has another form than expected', report)
        raise Refused(ERR_PARSE)
    return found
