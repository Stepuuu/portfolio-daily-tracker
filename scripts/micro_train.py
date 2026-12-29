#!/usr/bin/env python3
"""Standalone event modeling and scoring. Reads only the CSV and JSON paths you specify.

    python scripts/micro_train.py example --output events.csv
    python scripts/micro_train.py fit events.csv --output model.json --report report.json
    python scripts/micro_train.py predict events.csv --model-file model.json
    python scripts/micro_train.py anchors events.csv --output anchors.csv
    python scripts/micro_train.py evaluate events.csv --predictions predictions.csv --output metrics.json

Use the exact same events, window, horizon and threshold throughout. An external
model must produce out-of-sample probabilities using only observations through
each anchor. The evaluator can verify alignment and scores, not how you trained it.
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import os
from pathlib import Path
import sys
import tempfile

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'dashboard'))
from core.microstructure import events, train  # noqa: E402


def _output(path, text):
    if path is None:
        print(text.rstrip())
        return
    with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=path.parent, delete=False) as stream:
        temp = Path(stream.name)
        try:
            stream.write(text)
            stream.flush()
            os.replace(temp, path)
        finally:
            temp.unlink(missing_ok=True)


def _json(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False, indent=2) + '\n'


def _test_set(tape, args):
    train._check_options('linear', args.window, args.horizon, args.threshold_bps, 1,
                         args.fee_bps, args.slippage_bps, 0, args.confidence)
    data = events.samples(tape, args.window, args.horizon, args.threshold_bps, windows=False)
    split, groups = train._split(data, args.window)
    return data, split, groups['test']


def _anchors(samples, test):
    output = io.StringIO()
    writer = csv.writer(output, lineterminator='\n')
    writer.writerow(('event_index', 'timestamp'))
    writer.writerows((int(samples.indices[i]), samples.timestamps[i]) for i in test)
    return output.getvalue()


def _evaluate(samples, split, test, args):
    if args.predictions.stat().st_size > events.MAX_BYTES:
        raise ValueError('Prediction file too large.')
    rows = {}
    with args.predictions.open(encoding='utf-8-sig', newline='') as stream:
        reader = csv.reader(stream)
        if next(reader, []) != ['event_index', 'down', 'flat', 'up']:
            raise ValueError('Expected columns event_index,down,flat,up.')
        for row in reader:
            if len(row) != 4 or not row[0].isdigit() or len(rows) >= len(test):
                raise ValueError('Unexpected prediction row.')
            index = int(row[0])
            if index in rows:
                raise ValueError('Duplicate event_index.')
            rows[index] = [float(x) for x in row[1:]]
    anchors = samples.indices[test]
    if set(rows) != set(anchors):
        raise ValueError('Supply one row per test anchor, with no additional indices.')
    probs = np.asarray([rows[key] for key in anchors])
    totals = probs.sum(axis=1)
    if not (np.isfinite(probs).all() and (probs >= 0).all() and (probs <= 1).all()
            and np.allclose(totals, 1., atol=1e-5, rtol=0)):
        raise ValueError('Probabilities must be finite, between 0 and 1, and sum to 1.')
    probs /= totals[:, None]
    return {'model': 'external', 'ticker': samples.tape.ticker, 'split': split,
            'params': {k: getattr(args, k) for k in ('window', 'horizon', 'threshold_bps', 'confidence', 'fee_bps', 'slippage_bps')},
            'test': train._metrics(samples.y[test], probs),
            'simulation': train._simulate(samples, test, probs, args.fee_bps, args.slippage_bps, args.confidence)}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    subcommands = parser.add_subparsers(dest='command', required=True)
    for name in ('example', 'fit', 'predict', 'anchors', 'evaluate'):
        command = subcommands.add_parser(name)
        command.add_argument('--output', type=Path, required=name == 'fit')
        if name == 'example':
            continue
        command.add_argument('events', type=Path)
        command.add_argument('--mapping', type=Path, help='JSON mapping of canonical field to CSV column')
        if name == 'predict':
            command.add_argument('--model-file', type=Path, required=True)
            continue
        command.add_argument('--window', type=int, default=24)
        command.add_argument('--horizon', type=int, default=10)
        command.add_argument('--threshold-bps', type=float, default=.5)
        command.add_argument('--fee-bps', type=float, default=1.)
        command.add_argument('--slippage-bps', type=float, default=1.)
        command.add_argument('--confidence', type=float, default=.5)
        if name == 'evaluate':
            command.add_argument('--predictions', type=Path, required=True)
        if name == 'fit':
            command.add_argument('--model', choices=('sequence', 'linear'), default='sequence')
            command.add_argument('--epochs', type=int, default=8)
            command.add_argument('--seed', type=int, default=42)
            command.add_argument('--report', type=Path)

    args = parser.parse_args()
    if args.command == 'example':
        _output(args.output, events.example_csv())
        return
    outputs = [p.resolve() for p in (args.output, getattr(args, 'report', None)) if p]
    sources = [p.resolve() for k, p in vars(args).items() if isinstance(p, Path) and k not in ('output', 'report')]
    if set(outputs).intersection(sources) or len(set(outputs)) != len(outputs):
        parser.error('Use distinct input and output files.')
    try:
        if args.events.stat().st_size > events.MAX_BYTES:
            raise ValueError('Event CSV exceeds the size limit.')
        mapping = json.loads(args.mapping.read_text(encoding='utf-8')) if args.mapping else None
        tape = events.parse_csv(args.events.read_bytes(), mapping)
        if args.command == 'predict':
            if args.model_file.stat().st_size > 2 * 1024 * 1024:
                raise ValueError('Model JSON exceeds the size limit.')
            model = json.loads(args.model_file.read_text(encoding='utf-8'))
            _output(args.output, _json(train.predict(tape, model)))
        elif args.command == 'fit':
            params = {k: v for k, v in vars(args).items() if k not in ('events', 'mapping', 'command', 'output', 'report')}
            report, artifact = train.fit(tape, **params)
            _output(args.output, _json(artifact))
            _output(args.report, _json(report))
        else:
            samples, split, test = _test_set(tape, args)
            _output(args.output, _anchors(samples, test) if args.command == 'anchors'
                    else _json(_evaluate(samples, split, test, args)))
    except (OSError, ValueError, csv.Error, RecursionError) as exc:
        parser.error(str(exc))


if __name__ == '__main__':
    main()
