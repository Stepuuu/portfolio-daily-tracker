"""CPU reference models for ordered market events. No account access or model deserialization.

The linear model uses the current event and window means. The temporal model
learns token embeddings and a three-event convolution, pooling its last and
average activations. Both are selected solely by validation cross-entropy.
"""
from __future__ import annotations

import math
from typing import Callable, Optional

import numpy as np

from . import events

FORMAT = 'event-classifier-v1'
MAX_WORK = 60_000_000
BATCH = 256
EMBED, HIDDEN, KERNEL = 6, 12, 3


class TrainingError(ValueError):
    def __init__(self, zh, en):
        self.zh, self.en = zh, en
        super().__init__(zh)


def _check_options(model, window, horizon, threshold_bps, epochs, fee_bps, slippage_bps, seed, confidence):
    integers = [(window, 4, 128), (horizon, 2, 1000), (epochs, 1, 30), (seed, 0, 2**31 - 1)]
    numbers = [(threshold_bps, 0, 1000), (fee_bps, 0, 100), (slippage_bps, 0, 100), (confidence, .34, .99)]
    if (model not in ('linear', 'sequence')
            or any(type(v) is not int or not lo <= v <= hi for v, lo, hi in integers)
            or any(type(v) not in (int, float) or not lo <= v <= hi for v, lo, hi in numbers)):
        raise TrainingError('训练参数超出范围。', 'Invalid training parameters.')


def _split(sample, window):
    """Split by event count, purging both overlapping histories and labels."""
    n = len(sample.tape.tokens)
    boundaries = (0, 3 * n // 5, 4 * n // 5, n)
    first = sample.indices - window + 1
    split, groups = {}, {}
    for role, lo, hi in zip(('train', 'validation', 'test'), boundaries, boundaries[1:]):
        # The first event of a window also needs its preceding quote and timestamp
        # unless the parser already reset those differences at a session break.
        if lo and sample.tape.sessions[lo - 1] == sample.tape.sessions[lo]:
            lo += 1
        indices = np.flatnonzero((first >= lo) & (sample.end_indices < hi))
        if len(indices) < 30:
            raise TrainingError('每段至少需要 30 个完整样本。请增加数据或缩短窗口和预测跨度。',
                                'Each split needs at least 30 complete samples. Add data or shorten the window or horizon.')
        groups[role] = indices
        split[role] = {'count': len(indices), 'from': str(sample.tape.timestamps[first[indices[0]]]),
                       'to': str(sample.tape.timestamps[sample.end_indices[indices[-1]]]),
                       'labels': np.bincount(sample.y[indices], minlength=3).tolist()}
    if np.count_nonzero(split['train']['labels']) < 2:
        raise TrainingError('训练段只有一种方向，请调整涨跌阈值或增加数据。',
                            'Only one class in training. Change the threshold or add more data.')
    return split, groups


def _initial(kind, width, rng):
    if kind == 'linear':
        return {'out': np.zeros((2 * width, 3), np.float32), 'bias': np.zeros(3, np.float32)}
    return {
        'embedding': rng.normal(0, .2, (events.VOCAB_SIZE, EMBED)).astype(np.float32),
        'filters': rng.normal(0, 1 / math.sqrt(KERNEL * (width + EMBED)),
                              (KERNEL, width + EMBED, HIDDEN)).astype(np.float32),
        'offset': np.zeros(HIDDEN, np.float32),
        'out': rng.normal(0, .15, (2 * HIDDEN, 3)).astype(np.float32),
        'bias': np.zeros(3, np.float32),
    }


def _forward(weights, features, tokens):
    """The convolution at t sees only t-2, t-1 and t; no padding across sessions."""
    inputs = None
    hidden = features
    if 'embedding' in weights:
        inputs = np.concatenate((features, weights['embedding'][tokens]), axis=2)
        length = tokens.shape[1] - KERNEL + 1
        activations = np.zeros((len(tokens), length, HIDDEN), np.float32)
        for k, kernel in enumerate(weights['filters']):
            activations += inputs[:, k:k + length] @ kernel
        hidden = np.tanh(activations + weights['offset'])
    pooled = np.concatenate((hidden[:, -1], hidden.mean(axis=1)), axis=1)
    logits = pooled @ weights['out'] + weights['bias']
    exp = np.exp(logits - logits.max(axis=1, keepdims=True))
    return exp / exp.sum(axis=1, keepdims=True), (inputs, hidden, pooled)


def _gradients(weights, tokens, y, probabilities, cache):
    inputs, hidden, pooled = cache
    delta = probabilities.copy()
    delta[np.arange(len(y)), y] -= 1
    delta /= len(y)
    grads = {'out': pooled.T @ delta, 'bias': delta.sum(axis=0)}
    if inputs is not None:
        length = hidden.shape[1]
        gradient = delta @ weights['out'].T
        dh = np.broadcast_to(gradient[:, None, HIDDEN:] / length, hidden.shape).copy()
        dh[:, -1] += gradient[:, :HIDDEN]
        dh *= 1 - hidden**2
        grads['offset'] = dh.sum(axis=(0, 1))
        grads['filters'] = np.empty_like(weights['filters'])
        embeddings = np.zeros((*tokens.shape, EMBED), np.float32)
        for k, kernel in enumerate(weights['filters']):
            grads['filters'][k] = np.einsum('bti,btj->ij', inputs[:, k:k + length], dh)
            embeddings[:, k:k + length] += dh @ kernel[-EMBED:].T
        grads['embedding'] = np.zeros_like(weights['embedding'])
        np.add.at(grads['embedding'], tokens.ravel(), embeddings.reshape(-1, EMBED))
    return grads


def _loss(labels, probabilities):
    return float(-np.log(np.maximum(probabilities[np.arange(len(labels)), labels], 1e-12)).mean())


def _metrics(y, probabilities):
    predictions = probabilities.argmax(axis=1)
    matrix = np.bincount(y.astype(int) * 3 + predictions, minlength=9).reshape(3, 3)
    denom = matrix.sum(axis=0) + matrix.sum(axis=1)
    f1 = np.divide(2 * matrix.diagonal(), denom, where=denom > 0, out=np.zeros(3))
    return {'accuracy': float((predictions == y).mean()), 'macro_f1': float(f1.mean()),
            'confusion': matrix.tolist(), 'log_loss': _loss(y, probabilities)}


def _train(kind, sample, scaled, groups, params, tick, check):
    """Adam updates. Only materialize a batch of windows at a time."""
    rng = np.random.default_rng(params['seed'])
    weights = _initial(kind, scaled.shape[1], rng)
    first = {key: np.zeros_like(value) for key, value in weights.items()}
    second = {key: np.zeros_like(value) for key, value in weights.items()}
    rate = .018 if kind == 'linear' else .006
    offsets = np.arange(1 - params['window'], 1)
    y = sample.y

    def batches(rows):
        for pos in range(0, len(rows), BATCH):
            check()
            batch = rows[pos:pos + BATCH]
            ids = sample.indices[batch, None] + offsets
            yield scaled[ids], sample.tape.tokens[ids], y[batch]

    def evaluate(rows):
        return np.concatenate([_forward(weights, x, tokens)[0] for x, tokens, _ in batches(rows)])

    best_loss, best_epoch, best, step, history = math.inf, 0, None, 0, []
    for epoch in range(1, params['epochs'] + 1):
        train_loss = 0.
        for x, tokens, labels in batches(rng.permutation(groups['train'])):
            step += 1
            probabilities, cache = _forward(weights, x, tokens)
            train_loss += _loss(labels, probabilities) * len(labels)
            grads = _gradients(weights, tokens, labels, probabilities, cache)
            for key, gradient in grads.items():
                first[key] = .9 * first[key] + .1 * gradient
                second[key] = .999 * second[key] + .001 * gradient**2
                weights[key] -= rate * (first[key] / (1 - .9**step)) / (np.sqrt(second[key] / (1 - .999**step)) + 1e-8)
        validation_loss = _loss(y[groups['validation']], evaluate(groups['validation']))
        history.append({'epoch': epoch, 'train_loss': train_loss / len(groups['train']), 'validation_loss': validation_loss})
        if validation_loss < best_loss:
            best_loss, best_epoch = validation_loss, epoch
            best = {key: value.copy() for key, value in weights.items()}
        tick(epoch)
    if best is None:
        raise TrainingError('训练数值异常，请检查数据。', 'Training diverged. Check the input.')
    weights = best
    test = evaluate(groups['test'])
    return weights, {'history': history, 'best_epoch': best_epoch,
                     'validation': _metrics(y[groups['validation']], evaluate(groups['validation'])),
                     'test': _metrics(y[groups['test']], test)}, test


def _simulate(sample, indices, probabilities, fee_bps, slippage_bps, confidence):
    """Long-only test. Enter next ask, exit at horizon bid, without overlapping trades.

    Gross uses the bid/ask spread but no additional costs. Net includes adverse
    slippage and commission on both legs. Drawdown is measured on closed trades.
    """
    tape = sample.tape
    fee, slip = fee_bps / 10000, slippage_bps / 10000
    costs = (1 - slip) * (1 - fee) / ((1 + slip) * (1 + fee))
    equity, gross, peak, drawdown = 1., 1., 1., 0.
    wins = last_exit = 0
    curve = []
    for index, probs in zip(indices, probabilities):
        anchor, end = int(sample.indices[index]), int(sample.end_indices[index])
        if anchor < last_exit or probs[2] < confidence or probs.argmax() != 2:
            continue
        entry = anchor + 1
        if entry >= end or tape.sessions[anchor] != tape.sessions[end]:
            continue
        ask, bid = float(tape.ask[entry]), float(tape.bid[end])
        if not 0 < ask < math.inf or not 0 < bid < math.inf:
            continue
        multiple = bid / ask
        gross *= multiple
        equity *= multiple * costs
        if not math.isfinite(gross) or not math.isfinite(equity) or max(gross, equity) > 1e300:
            raise TrainingError('模拟收益超出数值范围，请检查价格。', 'Simulated equity overflow. Check prices.')
        wins += int(multiple * costs > 1)
        peak = max(peak, equity)
        drawdown = max(drawdown, 1 - equity / peak)
        last_exit = end
        curve.append({'time': str(tape.timestamps[end]), 'return_pct': (equity - 1) * 100})
    trades = len(curve)
    if trades > 300:
        curve = [curve[i] for i in np.linspace(0, trades - 1, 300, dtype=int)]
    return {'trades': trades, 'win_rate': wins / trades if trades else None,
            'return_pct': (equity - 1) * 100, 'gross_return_pct': (gross - 1) * 100,
            'max_drawdown_pct': drawdown * 100, 'curve': curve}


def _scaled(features, mean, std):
    return np.clip((features - mean) / std, -8, 8).astype(np.float32)


def _predict_window(tape, params, mean, std, weights):
    window = params['window']
    n = len(tape.tokens)
    if n < window or tape.sessions[-window] != tape.sessions[-1]:
        raise TrainingError('当前连续交易时段未攒够一个窗口。', 'The last session has too few events for a prediction.')
    x = _scaled(tape.features[-window:], mean, std)
    probabilities, _ = _forward(weights, x[None], tape.tokens[None, -window:])
    return {'ticker': tape.ticker, 'time': str(tape.timestamps[-1]), 'model': params['model'],
            'direction': int(probabilities[0].argmax()), 'probabilities': probabilities[0].tolist(),
            'horizon': params['horizon'], 'threshold_bps': params['threshold_bps']}


def predict(tape, artifact: dict) -> dict:
    """Apply only the stored numeric weights of the fixed model schema. No pickles or dynamic import."""
    try:
        if artifact['format'] != FORMAT or artifact['features'] != list(events.FEATURE_NAMES):
            raise ValueError
        params = artifact['params']
        _check_options(**params)
        if artifact['model'] != params['model']:
            raise ValueError
        width = len(events.FEATURE_NAMES)
        shapes = _initial(params['model'], width, np.random.default_rng(0))

        def read(value, shape, dtype):
            result = np.asarray(value, dtype=dtype)
            bound = 1e6 if dtype == np.float32 else 1e20
            if result.shape != shape or not np.isfinite(result).all() or (np.abs(result) > bound).any():
                raise ValueError
            return result

        mean = read(artifact['mean'], (width,), np.float64)
        std = read(artifact['std'], (width,), np.float64)
        if (std < 1e-12).any() or set(artifact['weights']) != set(shapes):
            raise ValueError
        weights = {k: read(artifact['weights'][k], v.shape, np.float32) for k, v in shapes.items()}
        ticker = artifact['ticker']
        cutoff = events._stamp(artifact['cutoff'], 0)
    except (KeyError, TypeError, ValueError, OverflowError):
        raise TrainingError('模型格式不匹配或权重无效。', 'Unsupported model format or invalid weights.') from None
    if tape.ticker != ticker:
        raise TrainingError('预测数据与模型的证券代码不一致。', 'The trading symbol must match the model.')
    # An unrelated CSV's sequence ids cannot break time ties with the training file.
    if events._stamp(str(tape.timestamps[-1]), 0) <= cutoff:
        raise TrainingError('请选择末笔事件晚于模型验证截止时间的数据。', 'The last event must be later than the validation cutoff.')
    return _predict_window(tape, params, mean, std, weights)


def fit(tape, *, model='sequence', window=24, horizon=10, threshold_bps=.5, epochs=8, fee_bps=1.,
        slippage_bps=1., seed=42, confidence=.5, progress: Optional[Callable] = None,
        cancelled: Optional[Callable] = None) -> tuple[dict, dict]:
    """Return a serializable evaluation report and the selected model's numeric artifact."""
    params = dict(model=model, window=window, horizon=horizon, threshold_bps=threshold_bps,
                  epochs=epochs, fee_bps=fee_bps, slippage_bps=slippage_bps, seed=seed, confidence=confidence)
    _check_options(**params)
    if len(tape.tokens) > 100000 or len(tape.tokens) * window * epochs > MAX_WORK:
        raise TrainingError('训练量过大，请缩短窗口、减少轮数或减少事件。', 'Reduce window length, epochs or the event count.')

    def check():
        if cancelled and cancelled():
            raise InterruptedError('Cancelled')

    check()
    sample = events.samples(tape, window, horizon, threshold_bps, windows=False)
    split, groups = _split(sample, window)
    # Neither validation nor test may influence the scaler. Features from a future
    # event are never used in a window, even within the same session.
    train = tape.features[:3 * len(tape.tokens) // 5]
    mean = train.mean(axis=0, dtype=np.float64)
    std = train.std(axis=0, dtype=np.float64)
    std[std < 1e-12] = 1.
    scaled = _scaled(tape.features, mean, std)
    if not np.isfinite(scaled).all():
        raise TrainingError('输入特征含无效数字。', 'The features contain non-finite values.')
    kinds = ['linear', 'sequence'] if model == 'sequence' else ['linear']
    test = groups['test']
    test_y = sample.y[test]
    prior = (np.asarray(split['train']['labels']) + 1) / (len(groups['train']) + 3)
    report = {'model': model, 'synthetic': tape.ticker == 'DEMO', 'params': params, 'samples': len(sample.y),
              'purged': len(sample.y) - sum(len(rows) for rows in groups.values()), 'split': split,
              'majority': _metrics(test_y, np.broadcast_to(prior, (len(test), 3))), 'sequence': None}
    for number, kind in enumerate(kinds):
        def tick(epoch, number=number):
            if progress:
                progress(number * epochs + epoch, len(kinds) * epochs)

        weights, report[kind], probabilities = _train(kind, sample, scaled, groups, params, tick, check)
        check()
    report['simulation'] = _simulate(sample, test, probabilities, fee_bps, slippage_bps, confidence)
    later = events._stamp(str(tape.timestamps[-1]), 0) > events._stamp(split['validation']['to'], 0)
    report['latest'] = (_predict_window(tape, params, mean, std, weights)
                        if later and tape.sessions[-window] == tape.sessions[-1] else None)
    artifact = {'format': FORMAT, 'synthetic': report['synthetic'], 'model': model, 'ticker': tape.ticker, 'features': list(events.FEATURE_NAMES),
                'params': params, 'cutoff': split['validation']['to'], 'mean': mean.tolist(), 'std': std.tolist(),
                'weights': {name: value.tolist() for name, value in weights.items()}}
    return report, artifact
