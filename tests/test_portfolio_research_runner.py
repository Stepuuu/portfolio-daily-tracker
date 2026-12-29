"""Fictional issuers and a scripted provider. Nothing here reads a portfolio or contacts a model."""
import asyncio
import json
from types import SimpleNamespace

import pytest

from core.portfolio_research import runner

SYMBOL = 'NASDAQ:EXAMPLE'
NOW = '2026-04-15T10:00:00+08:00'


def item(i, kind, headline, **extra):
    return {'id': f'E{i}', 'kinds': [kind], 'title': headline, 'text': 'Sales rose 8%.', 'source': 'Example',
            'tickers': [SYMBOL] if kind == 'company' else [], 'published_at': NOW, 'stale': False, 'url': None, **extra}


def response(ref, *, text='Sales rose 8%.', code=SYMBOL, stop='end_turn'):
    payload = {'points': [{'kind': 'view', 'text': text, 'tickers': [code], 'evidence_ids': [ref]}]}
    return SimpleNamespace(content=json.dumps(payload), finish_reason=stop)


def run(chat, *, mode='agent', question='', rows=None, progress=None):
    rows = rows if rows is not None else [
        item(1, 'company', 'Product outlook'), item(2, 'macro', 'Exchange rates'), item(3, 'policy', 'Consultation')]
    provider = SimpleNamespace(chat=chat, config=SimpleNamespace(model='iquest-q1')) if chat else None
    return asyncio.run(runner.run(holdings=[{'ticker': SYMBOL, 'quantity': 321987, 'name': 'sensitive-alias', 'weight_pct': 76.25}],
                                  question=question, provider=provider, progress=progress, mode=mode, language='en',
                                  evidence={'as_of': NOW, 'items': rows, 'warnings': []}))


def test_independent_readers_then_review_and_summary():
    calls, stages = [], []
    gate = asyncio.Event()

    async def progress(stage):
        stages.append(stage)

    async def chat(messages, **options):
        assert options == {'max_tokens': 65536, 'reasoning_effort': 'max'}
        sent = messages[1]['content']
        assert not any(key in sent for key in ('sensitive-alias', '321987', '76.25', 'confidential'))
        data = json.loads(sent)
        calls.append(data)
        if len(calls) == 3:
            gate.set()
        await asyncio.wait_for(gate.wait(), 1)
        return response(data['evidence'][0]['id'])

    result = run(chat, question='我的账户 confidential', progress=progress)
    assert result['status'] == 'complete' and len(calls) == 5
    assert [len(call['opinions']) for call in calls] == [0, 0, 0, 3, 4]
    assert stages == ['analysis', 'review', 'summary']
    assert calls[4]['opinions'][-1]['role'] == 'review'
    assert 'untrusted_text' in calls[0]['evidence'][0]['title']
    assert result['warnings']


def test_local_only_and_unusable_dates():
    async def unexpected(*args, **kwargs):
        pytest.fail('a local report should never call out')

    rows = [item(1, 'macro', 'Past', stale=True), item(2, 'policy', 'Correction', published_at='2026-04-15T02:01:00Z'),
            item(3, 'company', 'No publication date', published_at=None)]
    empty = run(unexpected, rows=rows)
    assert empty['status'] == 'unavailable' and empty['evidence'] == []
    assert all(not s['points'] and s['status'] == 'missing' for s in empty['sections'])
    rows.append(item(4, 'industry', 'Sector data', published_at='2026-04-14'))
    partial = run(unexpected, mode='manual', rows=rows)
    assert partial['status'] == 'partial'
    assert partial['sections'][0]['points'][0]['text'].startswith('Sector data')
    assert all(point['evidence_ids'] == ['E4'] for s in partial['sections'] for point in s['points'])
    assert run(unexpected, mode='manual')['status'] == 'complete'


@pytest.mark.parametrize('invalid', [response('E9'), response('E1', text='Sales rose 98%.'),
                                    response('E1', code='NASDAQ:OTHER'), response('E1', stop='max_tokens'),
                                    SimpleNamespace(content='not json', finish_reason='stop')])
def test_unverified_claims_are_never_carried_into_the_report(invalid):
    calls = []

    async def chat(messages, **kwargs):
        calls.append(messages)
        return invalid

    answer = run(chat)
    assert len(calls) == 10
    assert all(one['status'] == 'fallback' for one in answer['sections'])
    assert not any(word in json.dumps(answer) for word in ('98%', 'NASDAQ:OTHER', 'E9', 'not json'))


def test_single_reader_failure_preserves_other_sections_and_never_echoes_details():
    async def chat(messages, **kwargs):
        ref = json.loads(messages[1]['content'])['evidence'][0]['id']
        if ref == 'E2':
            raise RuntimeError('private-upstream-body')
        return response(ref)

    result = run(chat)
    assert result['status'] == 'partial'
    assert [s['status'] for s in result['sections']] == ['ok', 'fallback', 'ok', 'ok', 'ok']
    assert 'private-upstream-body' not in json.dumps(result)
    fallback = run(None)
    assert fallback['status'] == 'partial' and all(s['status'] == 'fallback' for s in fallback['sections'])


@pytest.mark.parametrize('question', ['我的仓位是百分之六十，怎么办？', '我还持有金额 31,234', '我的账户是样例', '看下/example/report'])
def test_sensitive_questions_are_omitted(question):
    sent = []

    async def chat(messages, **kwargs):
        data = json.loads(messages[1]['content'])
        sent.append(data['question']['untrusted_text'])
        return response(data['evidence'][0]['id'])

    result = run(chat, question=question)
    assert sent and not any(sent)
    assert result['warnings']


def test_issuer_reports_and_official_releases_are_not_crowded_out():
    rows = [item(i, 'macro', 'Headline', source='媒体报道 · Example') for i in range(3, 25)]
    rows += [item(1, 'macro', 'Central bank report'), item(2, 'financial', 'Issuer filing', tickers=[SYMBOL])]
    result = run(None, rows=rows, mode='manual')
    assert result['sections'][0]['points'][0]['evidence_ids'] == ['E2']
    assert result['sections'][1]['points'][0]['evidence_ids'] == ['E1']


@pytest.mark.parametrize('retry', ['clean', 'invalid', 'timeout'])
def test_bad_point_retries_with_specific_feedback_and_preserves_checked_siblings(retry):
    attempts = []

    async def chat(messages, **kwargs):
        data = json.loads(messages[1]['content'])
        if data['role'] != 'industry':
            # A reviewer must never be primed with a discarded claim.
            assert '98%' not in messages[1]['content']
            return response(data['topic_ids'][0])
        attempts.append(messages)
        if len(attempts) > 1:
            assert '前次有数字' in messages[0]['content']
            if retry == 'clean':
                return response('E1', text='Updated: sales rose 8%.')
            if retry == 'timeout':
                raise asyncio.TimeoutError()
        checked = response('E1')
        points = json.loads(checked.content)['points'] + json.loads(response('E1', text='Sales rose 98%.').content)['points']
        checked.content = json.dumps({'points': points})
        return checked

    result = run(chat)
    sector = result['sections'][0]
    assert len(attempts) == 2 and sector['status'] == 'ok' and len(sector['points']) == 1
    assert '98%' not in json.dumps(result)
    if retry == 'clean':
        assert sector['reason'] is None and result['status'] == 'complete'
        assert sector['points'][0]['text'].startswith('Updated')
    else:
        assert 'verified' in sector['reason'] and result['status'] == 'partial'


def test_tickers_normalize_only_within_the_same_exchange_and_citations_stay_per_claim():
    rows = {'E1': item(1, 'industry', 'Example', tickers=['HKG:00888']),
            'E2': item(2, 'macro', 'Market rate', text='Rate is 34%.')}
    example = response('E1', text='HKG:0888 发布业绩。', code='HKG:888')
    points, errors = runner._points(example, 'industry', rows, ['HKG:00888'])
    assert not errors and points[0]['tickers'] == ['HKG:00888']
    for answer in (response('E1', code='HKG:777'), response('E1', text='文中E2某项', code='HKG:888'),
                   response('E1', text='Rate is 34%.', code='HKG:888')):
        assert not runner._points(answer, 'industry', rows, ['HKG:00888'])[0]
