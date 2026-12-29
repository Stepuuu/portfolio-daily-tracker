"""Synthetic desk, no network or account mutations by a run."""
import asyncio
import json
from datetime import datetime, timedelta
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.api import portfolio_research as api
from core.portfolio_research import jobs
from tests.fakes import build_ledger, opening, position, trade, book

DAY = '2026-01-05'
STOCK, OTHER = 'SHA:609999', 'HKG:09998'


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setenv('PORTFOLIO_DIR', str(tmp_path))
    monkeypatch.delenv('TRACKER_DEMO_MODE', raising=False)
    monkeypatch.delenv('TRACKER_LAB_ONLY', raising=False)
    monkeypatch.setattr(api, '_provider', lambda: None)
    app = FastAPI()
    app.include_router(api.router)
    return TestClient(app)


@pytest.fixture
def desk(client, tmp_path):
    ledger = build_ledger(tmp_path, [
        opening('Example', date=DAY, positions=[position(STOCK, '100', '5'), position(OTHER, '25', '6')]),
        opening('Spare', date=DAY, positions=[position('HKG:9998', '25', '6')])])
    folder = tmp_path / 'snapshots'
    folder.mkdir()

    def row(ticker, n, value):
        return {'ticker': ticker, 'quantity': n, 'market_value_cny': value}

    def group(*lines):
        return {'positions': lines, 'total_value': 1000, 'cost_basis': 500}

    data = {'groups': {'Example': group(row(STOCK, 100, 500), row(OTHER, 25, 250)),
                       'Spare': group(row('HKG:9998', 25, 250))}}
    (folder / f'{DAY}.json').write_text(json.dumps(data))
    return ledger


def test_empty_is_read_only(client, tmp_path, monkeypatch):
    assert client.get('/runs').json() == []
    assert client.get('/portfolio').json()['holdings'] == []
    assert client.get('/schedule').json()['enabled'] is False
    assert client.get('/runs/absent').status_code == 404
    assert client.post('/runs', json={}).status_code == 422
    monkeypatch.setenv('TRACKER_DEMO_MODE', '1')
    assert client.get('/portfolio').json()['read_only']
    assert client.put('/schedule', json={'enabled': True}).status_code == 403
    assert client.post('/runs', json={}).status_code == 403
    assert not list(tmp_path.iterdir())


def test_selection_shares_listing_identity_and_preserves_weights(client, desk):
    data = client.get('/portfolio').json()
    assert data['accounts'] == ['Example', 'Spare']
    assert all('quantity' not in row and 'value' not in row for row in data['holdings'])
    assert sorted(row['weight_pct'] for row in data['holdings']) == [25, 25, 50]
    run = client.post('/runs', json={'tickers': [OTHER, 'HKG:9998']}).json()
    assert run['tickers'] == [OTHER] and run['holdings'][0]['weight_pct'] == 50
    another = client.post('/runs', json={'account': 'Spare'}).json()
    assert another['holdings'][0]['weight_pct'] == 100
    assert client.post('/runs', json={'account': 'Spare', 'tickers': [STOCK]}).status_code == 422
    assert client.post('/runs', json={'account': 'stranger'}).status_code == 422
    assert client.post('/runs', json={'mode': 'agent'}).status_code == 422
    assert client.post('/runs', json={'question': 'password:example'}).status_code == 422
    assert client.post('/runs', json={'extra': 'x'}).status_code == 422


def test_idempotent_queue_cancel_and_recovery(client, desk, monkeypatch):
    start = datetime.fromisoformat('2026-01-07T09:00:00+08:00')
    monkeypatch.setattr(jobs, 'now', lambda: start)
    spec = api.Scope().model_dump()
    with ThreadPoolExecutor(3) as pool:
        runs = list(pool.map(lambda _: jobs.submit(spec, 'example'), range(3)))
    assert len({r['id'] for r in runs}) == 1
    assert client.post('/runs', json={'question': 'Changed', 'client_request_id': 'example'}).status_code == 409
    running = jobs._claim()
    assert running['id'] == runs[0]['id']
    assert jobs._claim() is None
    assert client.post('/runs/' + running['id'] + '/cancel').json()['status'] == 'cancelled'
    jobs._finish(running['id'], {'status': 'complete'})
    assert jobs.get(running['id'])['result'] is None
    assert jobs.latest_completed() is None
    other = jobs.submit(spec)
    assert jobs._claim()['id'] == other['id']
    start += timedelta(minutes=10)
    assert jobs._claim() is None
    assert jobs.get(other['id'])['status'] == 'failed'


def test_schedule_tracks_only_current_positions_and_deduplicates(client, desk, monkeypatch):
    start = datetime.fromisoformat('2026-01-05T17:59:00+08:00')
    monkeypatch.setattr(jobs, 'now', lambda: start)
    config = {'enabled': True, 'weekdays': [1, 2], 'time': '18:00', 'account': 'Example'}
    assert client.put('/schedule', json={**config, 'time': '24:30'}).status_code == 422
    assert client.put('/schedule', json={**config, 'weekdays': [0]}).status_code == 422
    assert client.put('/schedule', json=config).json()['next_run_at'] == '2026-01-05T18:00:00+08:00'
    jobs.schedule_due()
    assert not jobs.history()
    book(desk, [trade('sell', STOCK, '100', '6', date=DAY)])
    start += timedelta(minutes=2)
    with ThreadPoolExecutor(3) as pool:
        list(pool.map(lambda _: jobs.schedule_due(), range(3)))
    [job] = client.get('/runs').json()
    assert job['trigger'] == 'schedule' and job['tickers'] == [OTHER]
    assert jobs.schedule()['next_run_at'] == '2026-01-06T18:00:00+08:00'
    assert client.put('/schedule', json={'enabled': False}).json()['next_run_at'] is None


def test_runner_gets_only_codes_and_sanitised_question(client, desk, monkeypatch):
    from core.portfolio_research import runner

    async def fresh(tickers, language):
        return {'items': []}

    async def run(**kwargs):
        assert kwargs['holdings'] == [{'ticker': STOCK}]
        assert 'Example' not in kwargs['question'] and 'Spare' not in kwargs['question']
        assert kwargs['provider'] is not None
        await kwargs['progress']('review')
        return {'status': 'partial', 'evidence': []}

    monkeypatch.setattr(api, '_provider', lambda: object())
    monkeypatch.setattr(jobs, '_fresh_evidence', fresh)
    monkeypatch.setattr(runner, 'run', run)
    response = client.post('/runs', json={'question': 'Example and Spare', 'account': 'Example', 'tickers': [STOCK], 'mode': 'agent'})
    assert response.status_code == 202
    asyncio.run(jobs.execute(jobs._claim(), object()))
    result = client.get('/runs/' + response.json()['id']).json()
    assert result['status'] == 'completed'
    assert jobs.latest_completed(STOCK) == result and jobs.latest_completed(OTHER) is None
    assert 'result' not in client.get('/runs').json()[0]
    assert desk.state()['revision'] == 1


def test_background_loop_persists_evidence_and_continues_after_cancel(client, desk, monkeypatch):
    from core import financials
    from core.portfolio_research import evidence
    from threading import Event
    import time

    called = Event()
    release = Event()

    def refresh(tickers):
        called.set()
        assert release.wait(5)
        return []

    def collect(tickers):
        return {'items': [{'id': 'E1', 'kinds': ['industry'], 'source': 'Example', 'title': 'Sample',
                           'published_at': jobs.now().isoformat(), 'stale': False, 'tickers': tickers}],
                'warnings': []}

    monkeypatch.setattr(financials, 'read', lambda ticker: {'status': 'fund'})
    monkeypatch.setattr(evidence, 'refresh', refresh)
    monkeypatch.setattr(evidence, 'collect', collect)
    app = FastAPI(lifespan=api.background)
    app.include_router(api.router)
    with TestClient(app) as browser:
        first = browser.post('/runs', json={}).json()['id']
        assert called.wait(5)
        assert browser.post(f'/runs/{first}/cancel').json()['status'] == 'cancelled'
        second = browser.post('/runs', json={}).json()['id']
        release.set()
        deadline = time.monotonic() + 8
        while time.monotonic() < deadline:
            run = browser.get(f'/runs/{second}').json()
            if run['status'] == 'completed':
                break
            time.sleep(.05)
        assert run['status'] == 'completed' and run['result']['evidence'][0]['id'] == 'E1'
        assert browser.get(f'/runs/{first}').json()['status'] == 'cancelled'
    assert jobs.latest_completed()['id'] == second
