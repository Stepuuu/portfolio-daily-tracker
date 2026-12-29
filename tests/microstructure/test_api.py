"""No quotes, credentials or ledger: synthetic order events from upload to a reusable classifier."""
from concurrent.futures import ThreadPoolExecutor
import json
import threading
import time

from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest

from backend.api import microstructure as api
from core.microstructure import events, store, train


@pytest.fixture
def desk(tmp_path, monkeypatch):
    monkeypatch.setenv('PORTFOLIO_DIR', str(tmp_path))
    monkeypatch.delenv('TRACKER_LAB_ONLY', raising=False)
    monkeypatch.delenv('TRACKER_DEMO_MODE', raising=False)
    app = FastAPI(lifespan=api.background)
    app.include_router(api.router)
    return app


def test_read_and_refusal_create_no_store(desk, tmp_path, monkeypatch):
    with TestClient(desk) as client:
        assert client.get('/datasets').json() == client.get('/runs').json() == []
        assert client.get('/runs/no').status_code == 404
        assert client.get('/template').text.startswith('ticker,')
        assert client.post('/datasets', content='hello').status_code == 415
        assert client.post('/datasets', content='hello', headers={'Content-Type': 'text/csv'}).status_code == 422
        assert client.post('/runs', json={'dataset_id': 'one', 'epochs': True}).status_code == 422
        assert client.post('/runs', json={'dataset_id': 'one', 'file': 'unused'}).status_code == 422
        with api._uploads, api._uploads:
            assert client.post('/datasets', content='busy', headers={'Content-Type': 'text/csv'}).status_code == 429
        monkeypatch.setattr(events, 'MAX_BYTES', 16)
        assert client.post('/datasets', content=b'x'*17, headers={'Content-Type': 'text/csv'}).status_code == 413
    assert not list(tmp_path.iterdir())


def test_column_mapping_stored_without_unrelated_columns(desk, tmp_path):
    client = TestClient(desk)
    csv = events.example_csv(rows=10).replace('ticker,', 'symbol,').replace('DEMO,', 'XYZ,')
    csv = '\n'.join(row + (',unused' if index == 0 else ',private-extra') for index, row in enumerate(csv.splitlines()))
    answer = client.post('/datasets', content=csv, params={'mapping': json.dumps({'ticker': 'symbol'})}, headers={'Content-Type': 'text/csv'})
    assert answer.status_code == 200, answer.text
    data = answer.json()
    assert data['rows'] == 10 and not data['synthetic']
    db = tmp_path / 'microstructure.sqlite3'
    assert 'private-extra' not in answer.text and b'private-extra' not in db.read_bytes()
    assert db.stat().st_mode & 0o077 == 0
    assert client.post('/runs', json={'dataset_id': data['id']}).status_code == 422
    assert client.delete('/datasets/' + data['id']).status_code == 200


def test_training_export_prediction_reopen_and_delete(desk):
    with TestClient(desk) as client:
        data = client.post('/datasets/example', json={'seed': 42}).json()
        assert data['synthetic'] and data['rows'] == 4800
        template = client.get('/template').content
        duplicate = client.post('/datasets', content=template, headers={'Content-Type': 'text/csv'}).json()
        assert duplicate['id'] == data['id'] and duplicate['synthetic']
        request = {'dataset_id': data['id'], 'epochs': 2, 'client_request_id': 'one'}
        run = client.post('/runs', json=request).json()
        assert run['id'] == client.post('/runs', json=request).json()['id']
        assert client.post('/runs', json={**request, 'epochs': 3}).status_code == 409
        assert client.delete('/datasets/' + data['id']).status_code == 409
        path = '/runs/' + run['id']
        deadline = time.monotonic() + 60
        while time.monotonic() < deadline:
            answer = client.get(path).json()
            if answer['status'] not in ('running', 'queued'):
                break
            time.sleep(.05)
        assert answer['status'] == 'completed', answer
        assert answer['epoch'] == answer['total'] == 4
        assert answer['report']['samples'] > 500 and answer['report']['sequence']['test']
        assert 'report' not in client.get('/runs').json()[0]
        model = client.get(path + '/export').json()
        assert model['format'] == train.FORMAT and 'weights' in model and model['synthetic']
    with TestClient(desk) as reopened:
        assert reopened.post(path + '/predict', json={'dataset_id': data['id']}).json() == answer['report']['latest']
        assert reopened.delete(path).status_code == 200
        assert reopened.get(path + '/export').status_code == 404
        assert reopened.delete('/datasets/' + data['id']).status_code == 200


def test_claim_cancel_and_interrupted_job(desk):
    client = TestClient(desk)
    data = client.post('/datasets/example').json()
    request = {'dataset_id': data['id'], 'client_request_id': 'click'}
    with ThreadPoolExecutor(4) as pool:
        rows = list(pool.map(lambda _: client.post('/runs', json=request).json(), range(8)))
    assert len({r['id'] for r in rows}) == 1
    first = store._claim()
    assert first == rows[0]['id']
    path = '/runs/' + first
    assert client.delete(path).status_code == client.get(path + '/export').status_code == 409
    assert client.post(path + '/cancel').json()['status'] == 'cancelled'
    store._finish(first, 'completed', report={}, artifact={})
    assert store.get(first)['status'] == 'cancelled'
    next_id = client.post('/runs', json={'dataset_id': data['id']}).json()['id']
    assert store._claim() == next_id
    with store._db(True) as db:
        db.execute("UPDATE runs SET lease=0 WHERE status='running'")
    assert store._claim() is None and store.get(next_id)['status'] == 'failed'


@pytest.mark.parametrize('mode', ['TRACKER_DEMO_MODE', 'TRACKER_LAB_ONLY'])
def test_disabled_modes_do_not_expose_full_mode_data(desk, monkeypatch, mode):
    client = TestClient(desk)
    data = client.post('/datasets/example').json()
    row = client.post('/runs', json={'dataset_id': data['id']}).json()
    monkeypatch.setenv(mode, '1')
    assert client.get('/datasets').json() == client.get('/runs').json() == []
    assert client.get('/runs/' + row['id']).status_code == 404
    assert client.post('/datasets/example').status_code == 403
    assert client.delete('/runs/' + row['id']).status_code == 403


def test_worker_releases_queue_after_running_job_is_cancelled(desk, monkeypatch):
    started = threading.Event()
    fit = train.fit

    def hold_first(tape, **params):
        if params['seed'] != 22:
            return fit(tape, **params)
        started.set()
        deadline = time.monotonic() + 10
        while not params['cancelled']() and time.monotonic() < deadline:
            time.sleep(.01)
        raise InterruptedError

    monkeypatch.setattr(train, 'fit', hold_first)
    with TestClient(desk) as client:
        data = client.post('/datasets/example').json()
        settings = {'dataset_id': data['id'], 'model': 'linear', 'epochs': 1}
        first = client.post('/runs', json={**settings, 'seed': 22}).json()
        assert started.wait(10)
        second = client.post('/runs', json=settings).json()
        assert client.post('/runs/' + first['id'] + '/cancel').json()['status'] == 'cancelled'
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline:
            if store.get(second['id'])['status'] == 'completed':
                break
            time.sleep(.05)
        assert store.get(first['id'])['status'] == 'cancelled'
        assert store.get(second['id'])['status'] == 'completed'
