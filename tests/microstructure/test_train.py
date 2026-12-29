"""Independent checks on data separation, fitting, transaction timing and portable weights."""
import csv
import json
from dataclasses import replace
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace

import numpy as np
import pytest

from core.microstructure import events, train


@pytest.fixture(scope='module')
def tape():
    return events.parse_csv(events.example_csv(800))


def test_windows_and_the_previous_observation_fit_in_each_partition(tape):
    samples = events.samples(tape, 24, 10, .5, windows=False)
    split, groups = train._split(samples, 24)
    for role, start, end in [('train', 0, 480), ('validation', 480, 640), ('test', 640, 800)]:
        selected = groups[role]
        assert samples.indices[selected[0]] == start + 23 + int(role == 'test')
        assert samples.end_indices[selected[-1]] == end - 1
        assert sum(split[role]['labels']) == len(selected)


@pytest.mark.parametrize('model', ['sequence', 'linear'])
def test_future_tape_never_changes_normalization_parameters_or_selected_weights(tape, model):
    report, artifact = train.fit(tape, model=model, epochs=3)
    changed = replace(tape, features=tape.features.copy(), tokens=tape.tokens.copy(), _mid_ticks=tape._mid_ticks.copy())
    changed.features[640:] = 15
    changed.tokens[640:] = 1
    changed._mid_ticks[640:] += np.arange(160) * 8000
    other, repeated = train.fit(changed, model=model, epochs=3)
    assert artifact == repeated and other[model]['test'] != report[model]['test']
    assert report[model]['best_epoch'] == min(report[model]['history'], key=lambda row: row['validation_loss'])['epoch']
    assert sum(map(sum, report[model]['test']['confusion'])) == report['split']['test']['count']
    assert train.predict(tape, json.loads(json.dumps(artifact, allow_nan=False))) == report['latest']
    assert artifact['synthetic'] and report['synthetic']
    with pytest.raises(train.TrainingError):
        train.predict(replace(tape, ticker='OTHER'), artifact)
    with pytest.raises(train.TrainingError):
        train.predict(events.parse_csv(events.example_csv(640)), artifact)
    with pytest.raises(train.TrainingError):
        train.predict(tape, {**artifact, 'cutoff': str(tape.timestamps[-1]) + '000'})
    assert train.predict(events.parse_csv(events.example_csv(641)), artifact)['time'] == tape.timestamps[640]
    artifact['weights']['out'][0][1] = float('nan')
    with pytest.raises(train.TrainingError):
        train.predict(tape, artifact)


def test_both_sides_pay_costs_and_only_non_overlapping_predictions_trade():
    # Signals at 0, 1, 3. Hold 1..3, ignore 1, then enter 4 and exit 6.
    tape = SimpleNamespace(ask=[1, 100, 100, 100, 90, 102, 101], bid=[1, 98, 98, 80, 89, 101, 99],
                           sessions=[0] * 7, timestamps=list('abcdefg'))
    sample = SimpleNamespace(tape=tape, indices=[0, 1, 3], end_indices=[3, 4, 6])
    result = train._simulate(sample, [0, 1, 2], np.asarray([[0, .25, .75]] * 3), 10, 20, .7)
    factor = .999 * .998 / (1.001 * 1.002)
    assert result['trades'] == 2 and result['win_rate'] == .5
    assert result['gross_return_pct'] == pytest.approx(-12.)
    assert result['return_pct'] == pytest.approx(100 * (.8 * 1.1 * factor**2 - 1))
    assert result['max_drawdown_pct'] == pytest.approx(100 * (1 - .8 * factor))
    assert [point['time'] for point in result['curve']] == ['d', 'g']


def test_resource_limits_and_cancellation(tape):
    with pytest.raises(InterruptedError):
        train.fit(tape, cancelled=lambda: True)
    with pytest.raises(train.TrainingError):
        train.fit(tape, window=0)
    with pytest.raises(train.TrainingError):
        train.fit(tape, horizon=140)
    with pytest.raises(train.TrainingError):
        train.fit(tape, slippage_bps=-1)


def test_external_probabilities_match_every_anchor_once(tmp_path):
    script = Path(__file__).resolve().parents[2] / 'scripts' / 'micro_train.py'
    data = tmp_path / 'events.csv'
    data.write_text(events.example_csv(800), encoding='utf-8')

    def invoke(*args):
        return subprocess.run([sys.executable, str(script), *args], capture_output=True, text=True)

    anchors = invoke('anchors', data)
    assert anchors.returncode == 0, anchors.stderr
    times = list(csv.DictReader(anchors.stdout.splitlines()))
    forecasts = tmp_path / 'probabilities.csv'
    rows = ['event_index,down,flat,up', *[row['event_index'] + ',0.25,0.5,0.25' for row in reversed(times)]]
    forecasts.write_text('\n'.join(rows), encoding='utf-8')
    scored = invoke('evaluate', data, '--predictions', forecasts)
    assert scored.returncode == 0, scored.stderr
    result = json.loads(scored.stdout)
    assert result['test']['accuracy'] == pytest.approx(result['split']['test']['labels'][1] / len(times))
    assert result['simulation']['trades'] == 0
    forecasts.write_text('\n'.join(rows[:-1]), encoding='utf-8')
    assert invoke('evaluate', data, '--predictions', forecasts).returncode != 0
