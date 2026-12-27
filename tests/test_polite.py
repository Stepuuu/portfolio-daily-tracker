"""core.market.polite: a few requests at a time for one host, limits of time and size, pauses, several sources at once. No network."""
import threading
import time

import httpx
import pytest

from core.market import polite

real_fetch = polite.fetch                      # the conftest puts a refusing one in its place for everybody without a transport


def get(answer, **options):
    return real_fetch('https://a.example/x', transport=httpx.MockTransport(answer), **options)


def test_a_get_is_the_status_and_the_body_and_says_that_a_program_asks():
    seen = []

    def answer(request):
        seen.append((dict(request.url.params), request.headers['user-agent'], request.headers.get('referer')))
        return httpx.Response(404, content=b'gone')
    assert get(answer, params={'a': 1}) == (404, b'gone')
    assert seen == [({'a': '1'}, f'python-httpx/{httpx.__version__}', None)]


def test_an_answer_that_is_too_long_is_not_read_to_its_end():
    with pytest.raises(ValueError, match='too long'):
        get(lambda request: httpx.Response(200, content=b'x' * 2000), max_bytes=1000)


def test_an_answer_that_trickles_in_is_given_up_in_time():
    def trickle():
        for _ in range(100):
            time.sleep(0.05)
            yield b'x'
    began = time.monotonic()
    with pytest.raises(httpx.ReadTimeout):
        get(lambda request: httpx.Response(200, content=trickle()), timeout=0.2)
    assert time.monotonic() - began < 2


def test_three_requests_at_a_time_reach_one_host_and_another_host_does_not_wait():
    lock, now, most, release = threading.Lock(), [0], [0], threading.Event()

    def work():
        with polite.turn('one.example'):
            with lock:
                now[0] += 1
                most[0] = max(most[0], now[0])
            release.wait(5)
            with lock:
                now[0] -= 1
    threads = [threading.Thread(target=work, daemon=True) for _ in range(6)]
    for thread in threads:
        thread.start()
    until = time.monotonic() + 5
    while now[0] < polite.AT_ONCE and time.monotonic() < until:
        time.sleep(0.01)
    with pytest.raises(httpx.PoolTimeout):                       # all places are taken: a limited wait, then an error
        with polite.turn('one.example', patience=0.05):
            pass
    with polite.turn('two.example', patience=0.05):
        pass
    release.set()
    for thread in threads:
        thread.join(5)
    assert most[0] == polite.AT_ONCE == 3 and now[0] == 0


def test_a_place_is_given_back_after_an_error():
    for _ in range(polite.AT_ONCE + 2):
        with pytest.raises(RuntimeError):
            with polite.turn('three.example', patience=0.05):
                raise RuntimeError


def test_a_pause_is_one_per_name_and_doubles():
    now = [0.0]
    pause = polite.Pause(clock=lambda: now[0])
    pause.dropped(), pause.dropped()
    now[0] = 29
    assert pause.active
    now[0] = 30
    assert not pause.active
    pause.dropped()
    now[0] = 89
    assert pause.active
    pause.reset()
    assert not pause.active
    assert polite.pause_of('a') is polite.pause_of('a') and polite.pause_of('a') is not polite.pause_of('b')


def test_sources_asked_together_share_one_limit_and_a_silent_one_costs_only_itself():
    release = threading.Event()

    def broken():
        raise ValueError('nonsense')
    asked = polite.Together({'good': lambda: 1, 'broken': broken, 'silent': lambda: release.wait(20)}, limit=0.2)
    began = time.monotonic()
    try:
        assert asked.of('good') == 1 and asked.of('good') == 1 and 'good' in asked and 'other' not in asked
        with pytest.raises(ValueError, match='nonsense'):
            asked.of('broken')
        for _ in range(2):
            with pytest.raises(TimeoutError):
                asked.of('silent')
        assert time.monotonic() - began < 2
    finally:
        release.set()
