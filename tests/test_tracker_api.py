import json

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from backend.api import portfolio_tracker as tracker


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(tracker, "PORTFOLIO_DIR", str(tmp_path))
    (tmp_path / "snapshots").mkdir()
    (tmp_path / "holdings").mkdir()
    (tmp_path / "config.json").write_text('{"private_token": "sentinel"}')
    app = FastAPI()
    app.include_router(tracker.router, prefix="/api/tracker")
    return TestClient(app)


@pytest.mark.parametrize("route", ["snapshot", "holdings", "group/Account"])
@pytest.mark.parametrize("day", ["../config", "../../config", "/tmp/config", "2026-02-30", "2026-9-9"])
def test_invalid_dates_cannot_read_arbitrary_json(client, route, day):
    response = client.get(f"/api/tracker/{route}", params={"date": day})
    assert response.status_code == 422
    assert "sentinel" not in response.text


def test_dates_ignore_templates_and_latest_ignores_example(client, tmp_path):
    (tmp_path / "snapshots/example.json").write_text('{}')
    (tmp_path / "snapshots/2026-09-09.json").write_text('{"date":"2026-09-09","groups":{}}')
    assert client.get('/api/tracker/dates').json()["dates"] == ["2026-09-09"]
    assert client.get('/api/tracker/snapshot').json()["date"] == "2026-09-09"


def test_synthetic_snapshot_reports_actual_positions_date(client, tmp_path):
    (tmp_path / "snapshots/2026-09-07.json").write_text(json.dumps({"date": "2026-09-07", "groups": {}}))
    (tmp_path / "history.csv").write_text(
        'date,total_value,total_cost,total_profit,return_pct,daily_change,daily_change_pct,max_drawdown_pct\n'
        '2026-09-09,110,100,10,10,10,10,0\n'
        '2026-09-07,100,100,0,0,0,0,0\n'
    )
    response = client.get('/api/tracker/snapshot', params={"date": "2026-09-09"})
    assert response.status_code == 200
    data = response.json()
    assert data["synthetic"] is True
    assert data["positions_as_of"] == "2026-09-07"
    assert data["summary"]["prev_date"] == "2026-09-07"
    assert client.get('/api/tracker/snapshot').json()["date"] == "2026-09-09"


# -- a day's flow is the change of the contributed capital ---------------------

OLD = 'date,total_value,total_cost,total_profit,return_pct,daily_change,daily_change_pct,max_drawdown_pct'
NEW = OLD + ',capital_change,market_daily_change,market_daily_change_pct'
FLOW = ('capital_change', 'market_daily_change', 'market_daily_change_pct')


def history(client, tmp_path, *lines, header=NEW):
    (tmp_path / 'history.csv').write_text('\n'.join((header, *lines)) + '\n')
    response = client.get('/api/tracker/history')
    assert response.status_code == 200
    return {row['date']: row for row in response.json()['history']}


def flow(row):
    return tuple(row[key] for key in FLOW)


def test_a_wrong_stored_flow_is_replaced_and_marked(client, tmp_path):
    # 500 came in on the 9th and was booked as a gain; on the 10th 200 were booked as coming in and did not.
    lines = ('2026-09-08,1000,1000,0,0,,,0,,,', '2026-09-09,1600,1500,100,6.67,600,60,0,0,600,60',
             '2026-09-10,1520,1500,20,1.33,-80,-5,-5,200,-280,-17.5', '2026-09-11,1672,1500.4,171.6,11.44,152,10,-5,0,152,10')
    rows = history(client, tmp_path, *lines)
    assert flow(rows['2026-09-09']) == (500, 100, 10) and rows['2026-09-09']['flow_recomputed'] is True      # 100 of 1000
    assert flow(rows['2026-09-10']) == (0, -80, -5) and rows['2026-09-10']['flow_recomputed'] is True        # -80 of 1600
    assert flow(rows['2026-09-11']) == (0, 152, 10) and 'flow_recomputed' not in rows['2026-09-11']          # 40 cents are rounding
    assert flow(rows['2026-09-08']) == (None, None, None) and 'flow_recomputed' not in rows['2026-09-08']
    assert (tmp_path / 'history.csv').read_text().splitlines()[1:] == list(lines), 'the file stays as it is'


def test_a_wrong_flow_of_a_snapshot_is_replaced_too(client, tmp_path):
    (tmp_path / 'snapshots/2026-09-09.json').write_text(json.dumps({'date': '2026-09-09', 'groups': {}, 'summary': {
        'capital_change': 0, 'market_daily_change': 600, 'market_daily_change_pct': 60, 'estimated': True, 'estimated_reasons': ['示例']}}))
    lines = ('2026-09-08,1000,1000,0,0,,,0,,,', '2026-09-09,1600,1500,100,6.67,600,60,0,500,100,10')
    row = history(client, tmp_path, *lines)['2026-09-09']
    assert flow(row) == (500, 100, 10) and row['flow_recomputed'] is True and row['estimated_reasons'] == ['示例']
    # Without history.csv the snapshots are the history, by the same rule.
    for day, value, cost, change in (('2026-09-08', 1000, 1000, None), ('2026-09-09', 1600, 1500, 0)):
        (tmp_path / f'snapshots/{day}.json').write_text(json.dumps({'date': day, 'groups': {}, 'summary': {
            'total_value': value, 'total_cost': cost, 'daily_change': None if change is None else 600, 'capital_change': change}}))
    (tmp_path / 'history.csv').unlink()
    first, second = client.get('/api/tracker/history').json()['history']
    assert flow(first) == (None, None, None) and flow(second) == (500, 100, 10) and second['flow_recomputed'] is True


def test_the_old_eight_columns_get_their_flow_and_a_missing_change_stays_missing(client, tmp_path):
    # An empty daily change was a 500 before: None - 0.
    rows = history(client, tmp_path, '2026-09-08,1000,1000,0,0,,,0', '2026-09-09,1600,1500,100,6.67,600,60,0',
                   '2026-09-10,1700,1500,200,13.3,,,0', header=OLD)
    assert flow(rows['2026-09-09']) == (500, 100, 10) and 'flow_recomputed' not in rows['2026-09-09']       # none was stored
    assert flow(rows['2026-09-10']) == (0, None, None) and rows['2026-09-10']['daily_change'] is None
    assert flow(rows['2026-09-08']) == (None, None, None)                                                   # nothing before it


def test_a_line_without_a_usable_amount_costs_that_line_only(client, tmp_path):
    rows = history(client, tmp_path, '2026-09-08,1000,1000,0,0,,,0,,,', '2026-09-09,nan,1000,0,0,0,0,0,0,0,0',
                   '2026-09-10,x,1000,0,0,0,0,0,0,0,0', '2026-09-11,1100,1000,100,inf,100,10,0,0,100,10')
    assert list(rows) == ['2026-09-08', '2026-09-11'] and rows['2026-09-11']['return_pct'] is None
    assert flow(rows['2026-09-11']) == (0, 100, 10)


def test_a_synthetic_snapshot_has_no_zero_for_what_it_did_not_compute(client, tmp_path):
    (tmp_path / 'history.csv').write_text('\n'.join((OLD, '2026-08-31,1000,1000,0,0,,,0', '2026-09-08,1600,1500,100,6.67,,,0')) + '\n')
    summary = client.get('/api/tracker/snapshot', params={'date': '2026-09-08'}).json()['summary']
    assert [summary[key] for key in ('sharpe_ratio', 'volatility_annual', 'win_rate', 'avg_win_pct', 'avg_loss_pct', 'profit_loss_ratio')] == [None] * 6
    assert flow(summary) == (500, None, None)                      # the day's own change is not in the file
    assert (summary['month_start_value'], summary['month_market_change'], summary['month_return_pct']) == (1000, 100, 10)
    first = client.get('/api/tracker/snapshot', params={'date': '2026-08-31'}).json()['summary']
    assert flow(first) == (None, None, None) and first['prev_date'] is None


# -- the reasons a snapshot stores -----------------------------------------------

ENGLISH = {'X-Tracker-Language': 'en'}


@pytest.fixture
def whole(client, tmp_path, monkeypatch):
    """The whole application on the same directory: it is what puts an answer into the language asked for."""
    monkeypatch.setenv('PORTFOLIO_DIR', str(tmp_path))
    monkeypatch.setenv('TRACKER_QUOTE_SOURCE', 'fake')
    from backend.main import app
    return TestClient(app, base_url='http://localhost')


def test_an_english_page_gets_the_engines_stored_reasons_in_english(whole, tmp_path):
    price, rate, own = '行情时间 09-09 15:01（北京时间）', '汇率时间早于最近一个交易时段，按最后取得的汇率换算', '示例：自己写的原因'
    both = f'{price}；汇率 HKD/CNY：{rate}'
    positions = [{'ticker': 'SHA:DEMO1', 'estimated': True, 'estimated_reason': both}, {'ticker': 'SHA:DEMO2', 'estimated': True, 'estimated_reason': own},
                 {'ticker': 'SHA:DEMO3', 'estimated': False}]
    stored = {'date': '2026-09-09', 'groups': {'示例账户': {'positions': positions}},
              'summary': {'estimated_reasons': [f'SHA:DEMO1：{both}', f'SHA:DEMO2：{own}', f'汇率 HKD/CNY：{rate}']}}
    path = tmp_path / 'snapshots/2026-09-09.json'
    path.write_text(json.dumps(stored, ensure_ascii=False), encoding='utf-8')
    before = path.read_bytes()

    chinese = whole.get('/api/tracker/snapshot').json()
    assert [row.get('estimated_reason') for row in chinese['groups']['示例账户']['positions']] == [both, own, None]
    assert chinese['summary'] == stored['summary']

    english = whole.get('/api/tracker/snapshot', headers=ENGLISH).json()
    first, second, third = english['groups']['示例账户']['positions']
    assert first['estimated_reason_original'] == both and 'HKD/CNY' in first['estimated_reason'] and '15:01' in first['estimated_reason']
    assert first['estimated_reason'].isascii()
    assert second['estimated_reason'] == own                       # what somebody wrote is not touched
    assert 'estimated_reason' not in third
    reasons = english['summary']['estimated_reasons']
    assert english['summary']['estimated_reasons_original'] == stored['summary']['estimated_reasons']
    assert reasons[0].startswith('SHA:DEMO1: ') and reasons[0].isascii() and reasons[2].isascii()
    assert own in reasons[1]
    assert path.read_bytes() == before


def test_a_day_without_a_record_is_said_in_both_languages(whole):
    assert whole.get('/api/tracker/snapshot').json()['detail'] == '没有快照数据'
    assert whole.get('/api/tracker/snapshot', headers=ENGLISH).json()['detail'].isascii()
