"""Strategies as people write them, each correct: with dates, dataclasses, windows of numpy, resampled pandas tables, a fit by hand, generators. The guards of
the process they run in must not be in their way, and the look-ahead test must accuse none (test_own_code.py)."""

ORDINARY = {}
ORDINARY["weekly bars and a monthly filter"] = '''
from backtesting.write import *
import pandas as pd
def position(bars):
    close = bars.close
    weekly = close.resample("W-FRI").last().rolling(10).mean()
    trend = weekly.shift(1).reindex(close.index, method="ffill")
    monthly = close.resample("ME").last().pct_change(6).shift(1).reindex(close.index, method="ffill")
    return (close > trend) & (monthly > 0)
'''
ORDINARY["dataclass, deque and enum in a class"] = '''
from __future__ import annotations
from collections import deque
from dataclasses import dataclass, field
from enum import Enum
from typing import Deque, Optional
from backtesting.write import *
class Mood(Enum):
    CALM = 1
    WILD = 2
@dataclass
class Memory:
    closes: Deque[float] = field(default_factory=lambda: deque(maxlen=30))
    mood: Mood = Mood.CALM
    entry: Optional[float] = None
class Mine(Strategy):
    def init(self):
        self.mem = Memory()
    def next(self):
        m = self.mem
        m.closes.append(self.data.close)
        if len(m.closes) < 30: return
        moves = [b / a - 1 for a, b in zip(list(m.closes), list(m.closes)[1:])]
        m.mood = Mood.WILD if max(map(abs, moves)) > 0.05 else Mood.CALM
        mean = sum(m.closes) / len(m.closes)
        if not self.position and m.mood is Mood.CALM and self.data.close > mean * 1.01:
            self.buy(weight=0.9); m.entry = self.data.close
        elif self.position and (m.mood is Mood.WILD or self.data.close < mean):
            self.close(); m.entry = None
'''
ORDINARY["seeded generator and Monte Carlo"] = '''
import numpy as np
from backtesting.write import *
def position(bars, draws=Param(200, 50, 1000, "draws")):
    rng = np.random.default_rng(42)
    r = np.log(bars.close).diff().fillna(0).to_numpy()
    out = np.zeros(len(r))
    noise = rng.standard_normal(draws)
    for t in range(60, len(r)):
        mu, sd = r[t-59:t+1].mean(), r[t-59:t+1].std()
        out[t] = ((mu * 20 + sd * np.sqrt(20) * noise) > 0).mean() > 0.55
    return out
'''
ORDINARY["fft and a linear fit"] = '''
import numpy as np
from numpy.lib.stride_tricks import sliding_window_view
from backtesting.write import *
def position(bars):
    x = np.log(bars.close.to_numpy())
    n = 64
    w = sliding_window_view(x, n)
    slow = np.abs(np.fft.rfft(w - w.mean(1, keepdims=True), axis=1))[:, 1]
    A = np.c_[np.arange(n), np.ones(n)]
    slope = np.linalg.lstsq(A, w.T, rcond=None)[0][0]
    good = (slope > 0) & (slow > 0.3)
    return np.r_[np.zeros(n - 1), good.astype(float)]
'''
ORDINARY["pandas everything"] = '''
import numpy as np, pandas as pd
from backtesting.write import *
def position(bars):
    df = pd.DataFrame({"o": bars.open, "h": bars.high, "l": bars.low, "c": bars.close, "v": bars.volume})
    df["r"] = df.c.pct_change()
    df["up"] = df.r.clip(lower=0).ewm(alpha=1/14, adjust=False).mean()
    df["dn"] = (-df.r.clip(upper=0)).ewm(alpha=1/14, adjust=False).mean()
    df["rs"] = 100 - 100 / (1 + df.up / df.dn.replace(0, np.nan))
    df["vz"] = (df.v - df.v.rolling(60).mean()) / df.v.rolling(60).std()
    df["dow"] = df.index.dayofweek
    df["gap"] = df.o / df.c.shift(1) - 1
    df["bin"] = pd.cut(df.rs, [0, 30, 70, 100], labels=["low", "mid", "high"])
    df["month"] = df.index.to_period("M").astype(str)
    df["nth"] = df.groupby("month").cumcount()
    buy = (df.bin == "low") & (df.vz > -1) | (df.nth == 0) & (df.gap > -0.02)
    sell = (df.bin == "high") | (df.dow == 4) & (df.rs > 60)
    return hold(buy, sell)
'''
ORDINARY["apply with a function over windows"] = '''
import numpy as np
from backtesting.write import *
def hurst(x):
    lags = range(2, 12)
    tau = [np.std(x[lag:] - x[:-lag]) + 1e-12 for lag in lags]
    return np.polyfit(np.log(list(lags)), np.log(tau), 1)[0]
def position(bars):
    h = np.log(bars.close).rolling(80).apply(hurst, raw=True)
    return (h > 0.45) & (bars.close > ema(bars.close, 50))
'''
ORDINARY["warnings, errstate and nan"] = '''
import numpy as np
import pandas as pd
from backtesting.write import *
np.seterr(all="ignore")
pd.options.mode.chained_assignment = None
pd.set_option("display.max_columns", 20)
def position(bars):
    with np.errstate(divide="ignore", invalid="ignore"):
        ratio = np.divide(bars.high - bars.close, bars.close - bars.low)
    ratio = pd.Series(ratio, index=bars.close.index).replace([np.inf, -np.inf], np.nan).ffill()
    print(ratio.describe())
    return ratio.rolling(5).median() < 1
'''
ORDINARY["dates with datetime"] = '''
from datetime import date, datetime, timedelta
from backtesting.write import *
class Mine(Strategy):
    def init(self):
        self.last = None
    def next(self):
        today = datetime.strptime(self.today, "%Y-%m-%d").date()
        if self.last is None or today - self.last >= timedelta(days=30):
            self.last = today
            if not self.position: self.buy(weight=0.5)
            else: self.close()
        if today.month == 5 and self.position: self.close()
'''
ORDINARY["a grid with a plot and a log"] = '''
from backtesting.write import *
class Mine(Strategy):
    step = Param(3.0, 1.0, 10.0, "step")
    def init(self):
        self.mid = self.I.sma(40)
    def next(self):
        c = self.data.close
        self.plot("mid", self.mid)
        level = int((self.mid / c - 1) * 100 / self.p.step)
        want = min(max(0.5 + 0.1 * level, 0), 1)
        self.log(f"{self.today} level {level} want {want:.1f} have {self.position.weight:.2f}")
        self.buy(weight=want) if want > 0.5 else self.close()
'''
ORDINARY["statistics, itertools, functools"] = '''
import functools, itertools, math, operator, statistics
from collections import Counter, OrderedDict, defaultdict, namedtuple
from backtesting.write import *
Vote = namedtuple("Vote", "name yes")
class Mine(Strategy):
    def init(self):
        self.fast = [self.I.sma(n) for n in (5, 10, 20)]
        self.slow = [self.I.ema(n) for n in (40, 60, 90)]
    @functools.lru_cache(maxsize=None)
    def weight(self, yes, count):
        return math.floor(100 * yes / count) / 100
    def next(self):
        votes = [Vote(f"{i}", float(a) > float(b)) for i, (a, b) in enumerate(itertools.product(self.fast, self.slow))]
        yes = functools.reduce(operator.add, (v.yes for v in votes), 0)
        h = self.data.history(20)["close"].tolist()
        calm = len(h) == 20 and statistics.pstdev(h) / statistics.fmean(h) < 0.06
        if yes >= 7 and calm and not self.position: self.buy(weight=self.weight(yes, len(votes)))
        elif yes <= 3 and self.position: self.close()
'''
ORDINARY["decimal and re"] = '''
import re
from decimal import Decimal, ROUND_HALF_UP
from backtesting.write import *
RULE = "buy above 20, sell below 10"
UP, DOWN = map(int, re.findall(r"\\d+", RULE))
class Mine(Strategy):
    def init(self):
        self.up = self.I.highest(UP)
        self.dn = self.I.lowest(DOWN)
    def next(self):
        c = self.data.close
        pct = (Decimal(str(c)) / Decimal(str(self.data.close(1))) - 1).quantize(Decimal("0.0001"), ROUND_HALF_UP) if self.data.close(1) else Decimal(0)
        if not self.position and c >= self.data.high(1) and pct > 0: self.buy()
        elif self.position and c <= self.data.low(1): self.close()
'''
ORDINARY["machine learning by hand, walk forward"] = '''
import numpy as np, pandas as pd
from backtesting.write import *
def position(bars):
    c = bars.close
    X = pd.concat([c.pct_change(k) for k in (1, 5, 20)] + [c / sma(c, 50) - 1], axis=1).to_numpy()
    r = c.pct_change().to_numpy(); y = np.append(r[1:], np.nan)   # the next day's move, used only for days before today
    out = np.zeros(len(c))
    for t in range(300, len(c)):
        if t % 20 == 0:
            a, b = X[t - 240:t - 1], y[t - 240:t - 1]             # the last known answer is that of the day before yesterday's close
            ok = np.isfinite(a).all(1) & np.isfinite(b)
            w = np.linalg.solve(a[ok].T @ a[ok] + 1e-3 * np.eye(4), a[ok].T @ b[ok])
        if t >= 300 and np.isfinite(X[t]).all(): out[t] = X[t] @ w > 0 if t >= 300 else 0
    return out
'''
ORDINARY["stops of its own, prices kept"] = '''
from backtesting.write import *
class Mine(Strategy):
    def init(self):
        self.ma = self.I.sma(30)
        self.entry = self.peak = 0.0
        self.held = 0
    def next(self):
        c = self.data.close
        if self.position:
            self.held += 1
            self.peak = max(self.peak, self.data.high)
            if c < self.entry * 0.93 or c < self.peak * 0.88 or self.held > 60:
                self.sell(part=0.5) if self.held < 5 else self.close()
        elif c > self.ma and self.data.close(1) <= self.data.close(2):
            self.buy(); self.entry = c; self.peak = c; self.held = 0
    def on_corporate_action(self, event, price_factor):
        self.entry *= price_factor; self.peak *= price_factor
'''
ORDINARY["old style, chinese names"] = '''
from backtesting.strategies.base import Strategy
class 双均线(Strategy):
    name = "双均线"
    parameters = {"fast": 10, "slow": 30}
    def on_init(self):
        self.closes = []
    def on_bar(self):
        self.closes.append(self.data.close())
        if len(self.closes) < self.parameters["slow"]: return
        fast = sum(self.closes[-self.parameters["fast"]:]) / self.parameters["fast"]
        slow = sum(self.closes[-self.parameters["slow"]:]) / self.parameters["slow"]
        symbol = self.symbols[0]
        pos = self.get_position(symbol)
        held = pos.quantity if pos else 0
        if fast > slow and not held: self.buy(symbol, 100)
        elif fast < slow and held: self.close_position(symbol)
'''
ORDINARY["lazy imports inside next"] = '''
from backtesting.write import *
class Mine(Strategy):
    def init(self):
        self.r = self.I.rsi(14)
    def next(self):
        import numpy as np
        import pandas as pd
        from numpy.polynomial import polynomial as P
        from pandas.tseries.offsets import BDay
        h = self.data.history(30)
        if len(h) < 30: return
        k = P.polyfit(np.arange(30), np.log(h["close"].to_numpy()), 2)
        nxt = pd.Timestamp(self.today) + BDay(1)
        if k[2] > 0 and self.r < 60 and nxt.month == pd.Timestamp(self.today).month: self.buy()
        elif self.r > 70: self.close()
'''
ORDINARY["time zones and calendars"] = '''
import pandas as pd
from pandas.tseries.holiday import USFederalHolidayCalendar
from backtesting.write import *
def position(bars):
    days = bars.close.index
    ny = days.tz_localize("America/New_York").tz_convert("Asia/Shanghai")
    off = USFederalHolidayCalendar().holidays(days[0], days[-1] + pd.Timedelta(days=400))
    ends = pd.Series(days, index=days).dt.day >= 25
    near = pd.Series([any(abs((d - o).days) <= 2 for o in off[off.searchsorted(d) - 1:off.searchsorted(d) + 1]) for d in days], index=days)
    return (ends | near) & (ny.hour > 0)
'''
ORDINARY["keltner, obv, vwap by hand"] = '''
import numpy as np, pandas as pd
from backtesting.write import *
def position(bars):
    tr = pd.concat([bars.high - bars.low, (bars.high - bars.close.shift()).abs(), (bars.low - bars.close.shift()).abs()], axis=1).max(axis=1)
    band = ema(bars.close, 20) + 1.5 * tr.ewm(span=20, adjust=False).mean()
    obv = (np.sign(bars.close.diff()).fillna(0) * bars.volume).cumsum()
    typical = (bars.high + bars.low + bars.close) / 3
    vwap = (typical * bars.volume).rolling(20).sum() / bars.volume.rolling(20).sum()
    enter = (bars.close > band) & (obv > obv.rolling(20).mean())
    leave = bars.close < vwap
    return hold(enter, leave)
'''
ORDINARY["merge_asof"] = '''
import numpy as np, pandas as pd
from backtesting.write import *
def position(bars):
    d = pd.DataFrame({"day": bars.close.index, "c": bars.close.to_numpy()})
    q = d.set_index("day").c.resample("QE").last().rename("q").reset_index()
    m = pd.merge_asof(d, q.assign(day=q.day + pd.Timedelta(days=1)), on="day")
    return pd.Series((m.c > m.q).to_numpy(), index=bars.close.index)
'''
ORDINARY["volume spikes and a cooldown"] = '''
from backtesting.write import *
class Mine(Strategy):
    big = Param(2.0, 1.2, 6.0, "big")
    rest = Param(5, 0, 60, "rest")
    def init(self):
        self.v = self.I(lambda bars, n: bars.volume / bars.volume.rolling(n).mean().shift(1), 20)
        self.wait = 0
    def next(self):
        self.wait = max(self.wait - 1, 0)
        if self.v > self.big and self.data.close > self.data.open and not self.position and not self.wait:
            self.buy(weight=0.8, stop_pct=5, target_pct=12)
        elif self.position and self.position.days >= 15:
            self.close(); self.wait = self.rest
    def on_trade(self, trade):
        self.log(f"{trade.direction} {trade.quantity} @ {trade.price:.2f}")
'''
ORDINARY["try and except everywhere"] = '''
import math
from backtesting.write import *
class Mine(Strategy):
    def init(self):
        self.k = self.I.kdj(9)
        self.m = self.I.macd_hist(12, 26, 9)
    def next(self):
        try:
            h = self.data.history(60)
            z = (self.data.close - h["close"].mean()) / h["close"].std(ddof=0)
        except Exception as e:
            self.log(repr(e)); return
        if math.isnan(z): return
        if self.m > 0 and z < 1 and not self.position: self.buy()
        elif self.m < 0 and self.position: self.close()
'''
ORDINARY["a generator and closures"] = '''
from backtesting.write import *
def machine():
    state, streak = "out", 0
    while True:
        up = yield state
        streak = streak + 1 if up else 0
        state = "in" if streak >= 3 else ("out" if streak == 0 else state)
class Mine(Strategy):
    def init(self):
        self.g = machine(); next(self.g)
    def next(self):
        state = self.g.send(self.data.close > self.data.close(1) if self.data.close(1) else False)
        if state == "in": self.buy()
        else: self.close()
'''
ORDINARY["sorting of the past"] = '''
import numpy as np
from backtesting.write import *
def position(bars):
    r = bars.close.pct_change().fillna(0).to_numpy()
    out = np.zeros(len(r), dtype=bool)
    for t in range(100, len(r)):
        past = np.sort(r[t-99:t+1])
        var = past[4]
        out[t] = r[t] > var and r[t-4:t+1].sum() > np.median(past)
    return out
'''
