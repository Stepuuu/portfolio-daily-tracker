"""One instrument, one row per event, with the top of book as known just after that event.

All time stamps are local wall-clock times on the exchange. Never sort events,
guess the aggressor, forward fill a missing quote, or fit bins to future rows.
The book is an input, not reconstructed from a potentially partial order feed.
"""
from __future__ import annotations

import csv
from dataclasses import dataclass
from datetime import date, datetime, timedelta
import io
import random
import re
from typing import Optional

import numpy as np

MAX_ROWS = 100_000
MAX_BYTES = 16 * 1024 * 1024
MAX_WINDOW = 128
MAX_HORIZON = 1000
BREAK_NS = 30 * 60 * 1_000_000_000
REQUIRED = ('ticker', 'timestamp', 'event', 'side', 'price', 'size', 'bid', 'ask')
OPTIONAL = ('sequence', 'bid_size', 'ask_size')
COLUMNS = REQUIRED + OPTIONAL
ALIASES = {
    'ticker': ('symbol', '证券代码', '股票代码', '代码'),
    'timestamp': ('time', 'datetime', '时间戳', '事件时间', '时间'),
    'event': ('type', 'event_type', '事件类型', '事件'),
    'side': ('direction', '买卖方向', '方向'),
    'price': ('px', '价格', '事件价格'),
    'size': ('volume', 'qty', 'quantity', '数量', '事件数量'),
    'bid': ('bid1', 'bid_price', 'bid_price1', '买一价'),
    'ask': ('ask1', 'ask_price', 'ask_price1', '卖一价'),
    'sequence': ('seq', '序号', '逐笔序号'),
    'bid_size': ('bid_qty', 'bid_volume', '买一量'),
    'ask_size': ('ask_qty', 'ask_volume', '卖一量'),
}
EVENTS = ('add', 'trade', 'cancel')
SIDES = ('buy', 'sell')
_EVENT = {**{v: v for v in EVENTS}, 'order': 'add', 'new': 'add', '委托': 'add', '申报': 'add',
          '新增': 'add', '成交': 'trade', '撤单': 'cancel', '撤销': 'cancel'}
_SIDE = {'buy': 'buy', 'b': 'buy', '买': 'buy', '买入': 'buy',
         'sell': 'sell', 's': 'sell', '卖': 'sell', '卖出': 'sell'}
_SYMBOL = re.compile(r'[A-Za-z0-9][A-Za-z0-9_.:\-]{0,31}')
_TIME = re.compile(r'([0-9]{4}-[0-9]{2}-[0-9]{2})[ T]([0-9]{2}):([0-9]{2}):([0-9]{2})(?:\.([0-9]{1,9}))?')
_PRICE = re.compile(r'[0-9]{1,7}(?:\.[0-9]{1,8})?')
_INT = re.compile(r'[0-9]{1,18}')
_SCALE = 100_000_000

# A stable mixed-radix vocabulary: event, side, side-adjusted distance
# from mid, quantity and inter-arrival time. Ranges are [boundary, next).
DISTANCE_BPS = (-2.0, 0.0, 2.0)
SIZE_BINS = (100, 500, 2000)
WAIT_NS = (1_000_000, 10_000_000, 100_000_000)
VOCAB_SIZE = len(EVENTS) * len(SIDES) * 4 ** 3
FEATURE_NAMES = (
    'add', 'trade', 'cancel', 'side', 'log_size', 'distance_bps', 'spread_bps',
    'mid_change_bps', 'log_wait_ms', 'imbalance', 'log_depth', 'has_depth',
    'signed_trade', 'signed_order',
)


class EventError(ValueError):
    """Safe to display: field names are canonical, never echo a submitted value."""

    def __init__(self, zh: str, en: str, row: int = 0):
        self.zh = f'第 {row} 行：{zh}' if row else zh
        self.en = f'Row {row}: {en}' if row else en
        super().__init__(self.zh)


@dataclass(frozen=True)
class Tape:
    ticker: str
    timestamps: np.ndarray
    sessions: np.ndarray
    tokens: np.ndarray
    features: np.ndarray
    bid: np.ndarray
    ask: np.ndarray
    mid: np.ndarray
    quality: dict
    _mid_ticks: np.ndarray


@dataclass(frozen=True)
class Samples:
    tape: Tape
    window: int
    horizon: int
    x: Optional[np.ndarray]
    tokens: Optional[np.ndarray]
    y: np.ndarray
    returns: np.ndarray
    indices: np.ndarray
    end_indices: np.ndarray
    timestamps: np.ndarray
    sessions: np.ndarray


def _decode(data):
    if isinstance(data, str):
        try:
            data = data.encode('utf-8')
        except UnicodeError:
            raise EventError('文本编码无效。', 'Invalid text encoding.') from None
    if not isinstance(data, bytes) or not data or len(data) > MAX_BYTES:
        raise EventError('请选择不超过 16 MiB 的非空 CSV。', 'Supply a non-empty CSV up to 16 MiB.')
    for encoding in ('utf-8-sig', 'gb18030'):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise EventError('请使用 UTF-8 或 GB18030 编码。', 'Use UTF-8 or GB18030 encoding.')


def _columns(header, mapping):
    names = [name.strip().lower() for name in header]
    if not names or len(names) > 64 or any(not name or len(name) > 100 for name in names) or len(set(names)) != len(names):
        raise EventError('请检查表头，最多 64 列，列名不能为空或重复。', 'Use up to 64 distinct, nonempty column names.')
    if not isinstance(mapping, dict) or any(key not in COLUMNS or not isinstance(v, str) for key, v in mapping.items()):
        raise EventError('字段映射应从标准字段指向 CSV 表头。', 'Map canonical fields to CSV column names.')
    indexes = {}
    for field in COLUMNS:
        # An omitted key requests auto-detection. An explicit blank opts out.
        if field in OPTIONAL and mapping.get(field) == '':
            continue
        choices = (mapping[field].strip().lower(),) if field in mapping else (field, *ALIASES[field])
        matches = [n for n, name in enumerate(names) if name in choices]
        if not matches and field not in mapping and field in OPTIONAL:
            continue
        if len(matches) != 1 or matches[0] in indexes.values():
            raise EventError(f'请指定唯一的 {field} 列。', f'Specify a unique {field} column.')
        indexes[field] = matches[0]
    if ('bid_size' in indexes) != ('ask_size' in indexes):
        raise EventError('买一量和卖一量应同时提供。', 'Supply both bid_size and ask_size or neither.')
    return indexes


def _stamp(value, line):
    match = _TIME.fullmatch(value)
    if match:
        day, hour, minute, second, fraction = match.groups()
        try:
            date.fromisoformat(day)
            if int(hour) < 24 and int(minute) < 60 and int(second) < 60:
                ns = ((int(hour) * 60 + int(minute)) * 60 + int(second)) * 10**9 + int((fraction or '').ljust(9, '0'))
                return day, ns
        except ValueError:
            pass
    raise EventError('时间须为交易所当地日期与时间，格式 YYYY-MM-DD HH:MM:SS，可含 1–9 位小数。',
                     'Use exchange local YYYY-MM-DD HH:MM:SS with optional 1–9 fractional digits.', line)


def _price(value, key, line):
    if _PRICE.fullmatch(value):
        whole, _, fraction = value.partition('.')
        ticks = int(whole) * _SCALE + int(fraction.ljust(8, '0'))
        if ticks > 0:
            return ticks
    raise EventError(f'{key} 须是正数，最多 7 位整数和 8 位小数。', f'Invalid {key}. Use a positive price with up to 7 whole and 8 fractional digits.', line)


def _int(value, key, line):
    if _INT.fullmatch(value) and (key == 'sequence' or int(value) > 0):
        return int(value)
    raise EventError(f'{key} 须为整数，数量必须大于零。', f'Invalid integer for {key}. Sizes must be positive.', line)


def parse_csv(data: bytes | str, mapping: Optional[dict] = None) -> Tape:
    """Read a standard or mapped tape. Never infer trading direction from a later price."""
    return _parse(data, mapping)


def canonical_csv(data: bytes | str, mapping: Optional[dict] = None) -> str:
    """Validate, normalize and retain only fields used by the experiment."""
    out = io.StringIO()
    _parse(data, mapping, csv.writer(out, lineterminator='\n'))
    text = out.getvalue()
    if len(text.encode('utf-8')) > MAX_BYTES:
        raise EventError('标准化后的文件超过 16 MiB。', 'Normalized file exceeds 16 MiB.')
    return text


def _parse(data, mapping, writer=None):
    reader = csv.reader(io.StringIO(_decode(data), newline=''), strict=True)
    try:
        return _read(reader, {} if mapping is None else mapping, writer)
    except csv.Error:
        raise EventError('CSV 格式错误，请检查引号及字段长度。', 'Malformed CSV or oversized field.', reader.line_num) from None


def _read(reader, mapping, writer):
    header = next(reader, [])
    indexes = _columns(header, mapping)
    if writer is not None:
        writer.writerow(indexes)
    has_depth = 'bid_size' in indexes
    ticker = ''
    previous_day, previous_time, previous_seq = None, 0, None
    segment = ties = gaps = pauses = 0
    times, sessions, rows = [], [], []
    for values in reader:
        line = reader.line_num
        if len(rows) >= MAX_ROWS:
            raise EventError('单次最多导入 100000 条事件。', 'Import up to 100,000 events at once.')
        if len(values) != len(header):
            raise EventError('列数与表头不一致。', 'Column count differs from the header.', line)
        fields = {name: values[i].strip() for name, i in indexes.items()}
        code = fields['ticker']
        if not _SYMBOL.fullmatch(code) or (ticker and ticker != code.upper()):
            raise EventError('每份文件只能包含一个有效证券代码。', 'Supply one valid instrument per file.', line)
        ticker = code.upper()
        stamp = fields['timestamp']
        day, ns = _stamp(stamp, line)
        sequence = _int(fields['sequence'], 'sequence', line) if 'sequence' in fields else None
        split = day != previous_day
        if previous_day:
            if day < previous_day or (not split and ns < previous_time):
                raise EventError('时间倒序，请按交易所事件顺序排列。', 'Out-of-order timestamp.', line)
            if not split:
                if ns == previous_time:
                    if sequence is None:
                        raise EventError('同一时间有多条事件，请提供 sequence 列。', 'Tied timestamps require sequence.', line)
                    ties += 1
                if sequence is not None:
                    if sequence <= previous_seq:
                        raise EventError('日内 sequence 须严格递增。', 'Sequence must increase within a day.', line)
                    if sequence > previous_seq + 1:
                        gaps += 1
                        split = True
                if ns - previous_time >= BREAK_NS:
                    pauses += 1
                    split = True
        if split:
            segment += 1
        event, side = _EVENT.get(fields['event'].lower()), _SIDE.get(fields['side'].lower())
        if not event or not side:
            raise EventError('事件应为 add、trade 或 cancel，方向应为 buy 或 sell。', 'Use add/trade/cancel and buy/sell.', line)
        price, bid, ask = (_price(fields[k], k, line) for k in ('price', 'bid', 'ask'))
        if ask <= bid:
            raise EventError('卖一价必须高于买一价。', 'Ask must be above bid.', line)
        size = _int(fields['size'], 'size', line)
        depth = [_int(fields[k], k, line) for k in ('bid_size', 'ask_size')] if has_depth else [0, 0]
        rows.append((EVENTS.index(event), SIDES.index(side), price, size, bid, ask, 0 if split else ns - previous_time, *depth))
        if writer is not None:
            fields.update(ticker=ticker, event=event, side=side)
            writer.writerow([fields[key] for key in indexes])
        times.append(stamp)
        sessions.append(segment - 1)
        previous_day, previous_time, previous_seq = day, ns, sequence
    if not rows:
        raise EventError('文件只有表头。', 'The file contains only a header.')
    return _encode(ticker, times, np.array(sessions, dtype=np.int64), np.asarray(rows, dtype=np.int64), ties, gaps, pauses, has_depth)


def _encode(ticker, times, sessions, rows, ties, gaps, pauses, has_depth):
    event, side, price, size, bid, ask, wait, bid_qty, ask_qty = rows.T
    mid_ticks = bid + ask   # twice the mid; keep integer arithmetic up to the final division
    mid = mid_ticks / (2 * _SCALE)
    direction = 1 - 2 * side
    distance = direction * (2 * price - mid_ticks) / mid_ticks * 1e4
    price_bin = np.searchsorted(DISTANCE_BPS, distance, side='right')
    size_bin = np.searchsorted(SIZE_BINS, size, side='right')
    time_bin = np.searchsorted(WAIT_NS, wait, side='right')
    tokens = ((((event * 2 + side) * 4 + price_bin) * 4 + size_bin) * 4 + time_bin)
    prior = np.r_[mid_ticks[:1], mid_ticks[:-1]]
    change = np.where(np.r_[True, np.diff(sessions) != 0], 0., (mid_ticks - prior) / prior * 1e4)
    depth = bid_qty + ask_qty
    log_volume = np.log1p(size)
    features = np.column_stack((
        event == 0, event == 1, event == 2, direction, log_volume,
        np.clip(distance, -1000, 1000), (ask - bid) / mid_ticks * 2e4, np.clip(change, -1000, 1000),
        np.log1p(wait / 1e6), (bid_qty - ask_qty) / np.maximum(depth, 1), np.log1p(depth),
        np.full(len(rows), has_depth), direction * log_volume * (event == 1),
        direction * log_volume * ((event == 0).astype(int) - (event == 2)),
    )).astype(np.float32)
    preview = []
    for i in range(min(8, len(rows))):
        kind, sign = EVENTS[event[i]], SIDES[side[i]]
        preview.append(dict(timestamp=times[i], event=kind, side=sign, price=float(price[i] / _SCALE),
                            size=int(size[i]), bid=float(bid[i] / _SCALE), ask=float(ask[i] / _SCALE),
                            token=f'{kind}.{sign}.p{price_bin[i]}.q{size_bin[i]}.t{time_bin[i]}', token_id=int(tokens[i])))
    warnings = []
    if not has_depth:
        warnings.append('未提供买一量、卖一量，盘口深度特征已标为缺失。')
    if gaps:
        warnings.append('序号存在缺口，样本不会跨越这些缺口。')
    if pauses:
        warnings.append('至少 30 分钟无事件，已分段处理。')
    quality = dict(ticker=ticker, rows=len(rows), sessions=int(sessions[-1]) + 1, start=times[0], end=times[-1],
                   types={name: int((event == i).sum()) for i, name in enumerate(EVENTS)},
                   buys=int((side == 0).sum()), sells=int((side == 1).sum()), depth=has_depth,
                   tied_timestamps=ties, sequence_gaps=gaps, preview=preview, warnings=warnings,
                   features=list(FEATURE_NAMES), vocab_size=VOCAB_SIZE)
    return Tape(ticker, np.asarray(times), sessions, tokens, features, bid / _SCALE, ask / _SCALE, mid, quality, mid_ticks)


def summary(tape: Tape) -> dict:
    return tape.quality


def samples(tape: Tape, window: int = 24, horizon: int = 10, threshold_bps: float = 0.5, *, windows: bool = True) -> Samples:
    """Each sample ends at anchor i; its label uses the mid at i+horizon, in the same uninterrupted segment."""
    if (type(window) is not int or not 1 <= window <= MAX_WINDOW or type(horizon) is not int or not 1 <= horizon <= MAX_HORIZON
            or type(threshold_bps) not in (int, float) or not 0 <= threshold_bps <= 10_000):
        raise EventError('请检查窗口、预测步长和阈值。', 'Invalid window, horizon or threshold.')
    anchors = np.arange(window - 1, len(tape.mid) - horizon)
    starts = anchors - window + 1
    valid = tape.sessions[starts] == tape.sessions[anchors + horizon]
    indices = anchors[valid]
    if not indices.size:
        raise EventError(f'每个连续时段至少需要 {window + horizon} 条事件。', f'Need {window + horizon} consecutive events in a segment.')
    ends = indices + horizon
    delta = tape._mid_ticks[ends] - tape._mid_ticks[indices]
    returns = delta / tape._mid_ticks[indices]
    # Do the multiplication before division so an exact boundary remains in the neutral class.
    bps = (delta.astype(float) * 10_000) / tape._mid_ticks[indices]
    y = np.where(bps > threshold_bps, 2, np.where(bps < -threshold_bps, 0, 1))
    x = tokens = None
    if windows:
        selected = indices - window + 1
        pick = slice(0, len(selected)) if selected[-1] == len(selected) - 1 else selected
        x = np.lib.stride_tricks.sliding_window_view(tape.features, window, axis=0)[pick].swapaxes(1, 2)
        tokens = np.lib.stride_tricks.sliding_window_view(tape.tokens, window)[pick]
    return Samples(tape, window, horizon, x, tokens, y, returns, indices, ends, tape.timestamps[indices], tape.sessions[indices])


def demo_csv(seed: int = 42) -> str:
    """Ten invented sessions. Uses no portfolio, downloaded prices or random global state."""
    rng = random.Random(seed)
    out = io.StringIO()
    writer = csv.writer(out, lineterminator='\n')
    writer.writerow(COLUMNS)
    cents = 10000
    for day in range(10):
        stamp = datetime(2025, 1, 6, 9, 30) + timedelta(days=day + 2 * (day // 5))
        pressure = 0
        for seq in range(1, 481):
            stamp += timedelta(microseconds=rng.randint(20, 180000))
            event = rng.choices(EVENTS, (46, 35, 19))[0]
            side = rng.choice(SIDES)
            impulse = (1 if side == 'buy' else -1) * (-1 if event == 'cancel' else 1)
            price = cents + (1 if side == 'buy' else -1) * (1 if event == 'trade' else -1)
            pressure = .72 * pressure + impulse
            if rng.random() < .37:
                cents += 1 if pressure + rng.gauss(0, 2) > 0 else -1
            writer.writerow(('DEMO', stamp.isoformat(sep=' ', timespec='microseconds'), event, side, f'{price / 100:.2f}',
                             rng.choice((50, 100, 200, 500, 1000, 2000)), f'{(cents - 1) / 100:.2f}',
                             f'{(cents + 1) / 100:.2f}', seq, rng.randint(1, 100) * 100, rng.randint(1, 100) * 100))
    return out.getvalue()


def example_csv(rows: Optional[int] = None) -> str:
    text = demo_csv()
    return text if rows is None else '\n'.join(text.splitlines()[:rows + 1]) + '\n'
