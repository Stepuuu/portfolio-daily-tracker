"""The inputs seen at a training decision, and how an event can be missing."""
import csv
import io
import json

import numpy as np
import pytest

from core.microstructure import events

HEADER = 'ticker,timestamp,event,side,price,size,bid,ask,sequence\n'


def row(clock, seq, price=100, side='buy', event='add', day='2025-01-06'):
    return f'SAMPLE,{day} {clock},{event},{side},{price},100,{round(price - 0.01, 8)},{round(price + 0.01, 8)},{seq}\n'


def test_only_public_mapped_fields_survive_normalisation():
    raw = ('订单人,资产,时间戳,事件类型,方向,价格,数量,买一价,卖一价,逐笔序号,买一量,卖一量\n'
           'private-test,abc,2025-01-02 09:30:00.125000001,申报,买入,5.25,23,5.25,5.26,2,300,100\n'
           'private-test,ABC,2025-01-02 09:30:00.125000002,撤单,买入,5.25,20,5.25,5.26,3,280,100\n'
           'private-test,ABC,2025-01-02 09:30:00.125000002,成交,卖出,5.25,20,5.25,5.26,4,260,100\n')
    normalized = events.canonical_csv(raw.encode('gb18030'), {'ticker': '资产'})
    assert 'private' not in normalized and '订单人' not in normalized
    assert events.canonical_csv(normalized) == normalized
    tape = events.parse_csv(normalized.encode('utf-8-sig'))
    detail = events.summary(tape)
    json.dumps(detail, allow_nan=False)
    assert detail['ticker'] == 'ABC' and detail['depth'] and detail['tied_timestamps'] == 1
    assert detail['types'] == {'add': 1, 'trade': 1, 'cancel': 1}
    assert detail['preview'][1]['token'].startswith('cancel.buy.')
    assert len(set(tape.tokens)) == 3
    assert tape.features[0, events.FEATURE_NAMES.index('imbalance')] == .5
    assert tape.features[1, events.FEATURE_NAMES.index('signed_order')] < 0
    assert tape.features[2, events.FEATURE_NAMES.index('signed_trade')] < 0


def test_windows_end_at_decision_and_labels_at_future_mid():
    clocks = ('09:30:00', '09:30:01', '09:30:02', '09:30:03', '09:30:04', '09:30:05')
    tape = events.parse_csv(HEADER + ''.join(row(clock, i, v) for i, (clock, v) in enumerate(zip(clocks, (98, 100, 101, 99, 105, 98)))))
    data = events.samples(tape, window=2, horizon=2, threshold_bps=100)
    assert data.indices.tolist() == [1, 2, 3]
    assert data.end_indices.tolist() == [3, 4, 5]
    assert data.y.tolist() == [1, 2, 0]
    np.testing.assert_allclose(data.returns, [-.01, 4 / 101, -1 / 99])
    np.testing.assert_array_equal(data.x[1], tape.features[1:3])
    np.testing.assert_array_equal(data.tokens[1], tape.tokens[1:3])
    positive = events.parse_csv(HEADER + row('09:00:00', 1) + row('09:00:01', 2, 100.005))
    assert events.samples(positive, 1, 1, .5).y.tolist() == [1]


def test_continuous_segments_and_prefix_are_causal():
    text = HEADER + ''.join(row('11:29:59', seq, 100 + seq / 10) for seq in [1, 2, 3, 6, 7, 8])
    more = ''.join(row('13:00:00', seq, 120 + seq / 10) for seq in [9, 10, 11])
    more += ''.join(row('09:30:00', seq, 98, day='2025-01-07') for seq in [1, 2, 3])
    prefix, whole = events.parse_csv(text), events.parse_csv(text + more)
    np.testing.assert_array_equal(whole.features[:6], prefix.features)
    np.testing.assert_array_equal(whole.tokens[:6], prefix.tokens)
    assert whole.quality['sequence_gaps'] == 1
    assert whole.quality['sessions'] == 4
    assert not whole.quality['depth']
    for name in ['mid_change_bps', 'log_wait_ms']:
        assert not np.any(whole.features[::3, events.FEATURE_NAMES.index(name)])
    data = events.samples(whole, 2, 1, windows=False)
    assert data.indices.tolist() == [1, 4, 7, 10]
    assert data.x is data.tokens is None
    with pytest.raises(events.EventError):
        events.samples(whole, 2, 2)


@pytest.mark.parametrize('old,bad', [
    ('09:30:00', '25:00:00'), ('2025-01-06', '2025-02-29'), (',buy,', ',unknown,'),
    (',add,', ',amend,'), (',100,100,', ',NaN,100,'), (',100,100,', ',100,-1,'),
    ('99.99', '100.01'), ('100.01', 'Infinity'), ('99.99', '100.02'),
    ('SAMPLE', '=formula'), ('ask,sequence', 'ask,bid_size'), ('price,size', 'price,Price'),
])
def test_invalid_tape_never_returns_a_partial_record(old, bad):
    text = HEADER + row('09:30:00', 1)
    with pytest.raises(events.EventError):
        events.parse_csv(text.replace(old, bad))


def test_strict_event_order_and_file_limits(monkeypatch):
    first = HEADER + row('09:30:00', 1)
    for other in [row('09:30:00', 1), row('09:29:59', 2), row('09:31:00', 0),
                  row('09:30:01', 2).replace('SAMPLE', 'OTHER')]:
        with pytest.raises(events.EventError):
            events.parse_csv(first + other)
    with pytest.raises(events.EventError, match='sequence'):
        events.parse_csv((first + row('09:30:00', 2)).replace(',sequence', '').replace(',1\n', '\n').replace(',2\n', '\n'))
    with pytest.raises(events.EventError):
        events.parse_csv(first, {'size': 'price'})
    monkeypatch.setattr(events, 'MAX_ROWS', 1)
    with pytest.raises(events.EventError):
        events.parse_csv(first + row('09:30:00', 2))


def test_demo_can_train_and_has_stable_tokens_and_a_short_template():
    csv_text = events.demo_csv()
    assert events.example_csv() == csv_text
    assert len(list(csv.reader(io.StringIO(events.example_csv(rows=5))))) == 6
    tape = events.parse_csv(csv_text)
    assert tape.quality['rows'] == 4800 and tape.quality['sessions'] == 10
    assert tape.tokens.min() >= 0 and tape.tokens.max() < events.VOCAB_SIZE
    data = events.samples(tape)
    assert data.x.shape == (4470, 24, len(events.FEATURE_NAMES))
    assert set(data.y) == {0, 1, 2}
    assert np.isfinite(data.x).all()
    np.testing.assert_array_equal(data.sessions, tape.sessions[data.end_indices])
    np.testing.assert_array_equal(data.sessions, tape.sessions[data.indices - 23])


def test_explicitly_ignored_optional_fields_do_not_auto_match():
    minimal = 'ticker,timestamp,event,side,price,size,bid,ask\nDEMO,2025-01-06 09:30:00,trade,buy,5.02,100,5,5.02\n'
    mapped = {name: name for name in events.REQUIRED}
    mapped.update(sequence='', bid_size='', ask_size='')
    assert events.parse_csv(minimal, mapped).quality['rows'] == 1
    extra = minimal.replace('ask\n', 'ask,seq,bid_qty,ask_qty\n').replace('5.02\n', '5.02,bad,5,6\n')
    assert events.canonical_csv(extra, mapped) == minimal
    with pytest.raises(events.EventError):
        events.parse_csv(extra)
    with pytest.raises(events.EventError):
        events.parse_csv(extra, {**mapped, 'ask_size': 'ask_qty'})
    with pytest.raises(events.EventError):
        events.parse_csv(extra, {**mapped, 'price': ''})
