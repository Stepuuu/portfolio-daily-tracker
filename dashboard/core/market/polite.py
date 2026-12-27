"""How public data addresses are asked for daily bars and what belongs to them: a few requests at a time for one host, with a
time limit and a size limit, and a pause for a host that does not answer.

The requests say what they are: the HTTP library's own identification, no browser's name and no page they would come from. A host
that refuses programs (``REFUSALS``) has answered: it is not asked in another way or at another address.

``turn(host)`` is the queue: at most ``AT_ONCE`` requests of this process are on their way to one host. ``fetch`` is a GET
through it. ``Pause`` says how long somebody is left alone after a dropped connection; ``pause_of(name)`` keeps one each.
"""
from __future__ import annotations

import threading
import time
from contextlib import contextmanager
from typing import Callable, Dict, Iterator, Mapping, Optional, Tuple
from urllib.parse import urlsplit

import httpx

from .http import open_client

AT_ONCE = 3                              # requests on their way to one host
PATIENCE = 8.0                           # seconds one request waits for its turn
MAX_BYTES = 8 * 1024 * 1024
HEADERS = {'Accept': '*/*'}              # httpx adds its own name, which is the truth
REFUSALS = frozenset({401, 403, 429, 451})

_lock = threading.Lock()
_gates: Dict[str, threading.BoundedSemaphore] = {}


@contextmanager
def turn(host: str, patience: float = PATIENCE) -> Iterator[None]:
    """Hold one of the host's places; ``httpx.PoolTimeout`` when none is free in time."""
    with _lock:
        gate = _gates.setdefault(host, threading.BoundedSemaphore(AT_ONCE))
    if not gate.acquire(timeout=max(patience, 0)):
        raise httpx.PoolTimeout(f'{host}: too many requests are still waiting for an answer')
    try:
        yield
    finally:
        gate.release()


def fetch(url: str, *, params: Optional[Mapping[str, object]] = None, timeout: float = 6.0,
          max_bytes: int = MAX_BYTES, proxy: Optional[str] = None, use_env_proxy: bool = False,
          transport: Optional[httpx.BaseTransport] = None) -> Tuple[int, bytes]:
    """``(status, body)`` of a GET. ``httpx.HTTPError`` when nobody answers within ``timeout`` seconds for the whole answer,
    ``ValueError`` when the answer is longer than ``max_bytes``."""
    until = time.monotonic() + timeout
    body = bytearray()
    with turn(urlsplit(url).netloc, min(PATIENCE, timeout)):
        with open_client(timeout=httpx.Timeout(timeout, connect=min(timeout, 4.0)), headers=HEADERS, transport=transport,
                         proxy=proxy, use_env_proxy=use_env_proxy) as client:
            with client.stream('GET', url, params=dict(params) if params else None, follow_redirects=True) as response:
                for part in response.iter_bytes():
                    body += part
                    if len(body) > max_bytes:
                        raise ValueError('the answer is too long')
                    if time.monotonic() > until:         # a host that sends a few bytes a second never times out by itself
                        raise httpx.ReadTimeout('the answer did not end in time')
                return response.status_code, bytes(body)


class Pause:
    """How long somebody is left alone after a dropped connection: ``first`` seconds, twice as long after each further drop,
    at most ``longest``."""

    def __init__(self, first: float = 30.0, longest: float = 600.0, clock: Callable[[], float] = time.monotonic):
        self.first, self.longest = first, longest
        self._clock = clock
        self._lock = threading.Lock()
        self.reset()

    def reset(self) -> None:
        """As if nothing had happened: after an answer, and in tests."""
        with self._lock:
            self._length, self._until = 0.0, None

    @property
    def active(self) -> bool:
        with self._lock:
            return self._until is not None and self._clock() < self._until

    def dropped(self) -> None:
        with self._lock:
            now = self._clock()
            if self._until is not None and now < self._until:
                return                    # requests that were on their way together count once
            self._length = min(self._length * 2, self.longest) if self._length else self.first
            self._until = now + self._length


_pauses: Dict[str, Pause] = {}


def pause_of(name: str) -> Pause:
    """The pause of one source, kept for the life of the process."""
    with _lock:
        return _pauses.setdefault(name, Pause())


def forget() -> None:
    """No source is paused any more (tests)."""
    with _lock:
        _pauses.clear()


class Together:
    """Several sources asked at the same time, each in a thread of its own; ``of(name)`` waits for one of the answers.

    ``limit`` seconds from the start are for all of them. A source that has not answered then counts as silent
    (``TimeoutError``); its thread ends by its own time limits and its answer is dropped. The threads are daemons: one that
    never ends does not keep the program alive."""

    def __init__(self, jobs: Mapping[str, Callable[[], object]], limit: float):
        self._until = time.monotonic() + limit
        self._done = {name: threading.Event() for name in jobs}
        self._answers: Dict[str, Tuple[bool, object]] = {}
        for name, job in jobs.items():
            threading.Thread(target=self._run, args=(name, job), name=f'ask-{name}', daemon=True).start()

    def _run(self, name: str, job: Callable[[], object]) -> None:
        try:
            self._answers[name] = (True, job())
        except Exception as exc:         # noqa: BLE001 (handed to whoever asks for the answer)
            self._answers[name] = (False, exc)
        finally:
            self._done[name].set()

    def __contains__(self, name: str) -> bool:
        return name in self._done

    def of(self, name: str):
        """The answer; what the job raised, or ``TimeoutError``."""
        if not self._done[name].wait(max(self._until - time.monotonic(), 0)):
            raise TimeoutError(f'{name} did not answer in time')
        good, answer = self._answers[name]
        if not good:
            raise answer
        return answer
