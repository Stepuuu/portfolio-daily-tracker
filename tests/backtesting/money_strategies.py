"""Strategies that count in money, each correct: stops and targets in money, fixed amounts, averaging down, martingale, grids, a number of shares worked
out from a risk. Most keep a price, so they run on adjusted prices, whose level comes from later splits. None compares a price with a fixed number: the
test with another level of the prices must accuse none (DECISIONS 42; test_own_code.py)."""
import textwrap


def written(first, days, more=""):
    """A strategy of the class form from the bodies of init and next."""
    body = lambda text: textwrap.indent(textwrap.dedent(text).strip("\n"), " " * 8)                                                        # noqa: E731
    return f"from backtesting.write import *\n{more}class Money(Strategy):\n    def init(self):\n{body(first)}\n    def next(self):\n{body(days)}\n"


MONEY = {}
MONEY["stop at 3000 lost"] = written("""
    self.ma = self.I.sma(20)
    self.entry = None
""", """
    if self.position:
        lost = (self.entry - self.data.close) * self.position.quantity
        if lost > 3000 or self.data.close < self.ma * 0.97:
            self.close()
    elif self.data.close > self.ma:
        self.buy()
        self.entry = self.data.close
""")
MONEY["take 10000 and begin again"] = written("""
    self.start = None
    self.entry = 0
""", """
    if self.start is None:
        self.start = self.equity
    if self.position and self.equity - self.start > 10000:
        self.close()
        self.start = self.equity
    elif not self.position and self.data.pct_change < -1:
        self.buy()
        self.entry = self.data.close
    elif self.position and self.data.close < self.entry * 0.9:
        self.close()
        self.start = self.equity
""")
MONEY["8000 won or 4000 lost"] = written("""
    self.entry = None
    self.ma = self.I.ema(20)
""", """
    if self.position:
        won = (self.data.close - self.entry) * self.position.quantity
        if won > 8000 or won < -4000:
            self.close()
    elif self.data.close > self.ma:
        self.buy()
        self.entry = self.data.close
""")
MONEY["average down with 20000 each"] = written("self.last_price = None", """
    p = self.data.close
    if not self.position:
        self.buy(amount=20000)
        self.last_price = p
    elif p < self.last_price * 0.95 and self.cash > 20000:
        self.buy(amount=20000)
        self.last_price = p
    elif self.position.profit_pct > 10:
        self.close()
""")
MONEY["martingale of money"] = written("""
    self.n = 0
    self.last = None
""", """
    p = self.data.close
    if self.last is None:
        self.buy(amount=10000)
        self.last, self.n = p, 1
    elif p < self.last * 0.95 and self.n < 4:
        self.buy(amount=10000 * 2 ** (self.n - 1))
        self.n += 1
        self.last = p
    elif self.position and self.position.profit_pct > 5:
        self.close()
        self.last, self.n = None, 0
""")
MONEY["5000 a month, all out at 20 %"] = written("""
    self.month = ""
    self.paid = []
""", """
    if self.today[:7] != self.month:
        self.month = self.today[:7]
        self.buy(amount=5000)
        self.paid.append(self.data.close)
    if self.position and self.position.profit_pct > 20:
        self.close()
        self.paid = []
""")
MONEY["5000 a month until the cash is out"] = written("""
    self.month = ""
    self.last = 0
""", """
    month = self.today[:7]
    if month != self.month and self.cash > 5000:
        self.buy(amount=5000)
        self.month = month
        self.last = self.data.close
    if self.position and self.data.close > self.position.avg_cost * 1.5:
        self.close()
""")
MONEY["breakout of remembered closes, half the account"] = written("self.q = deque(maxlen=20)", """
    if len(self.q) == 20:
        if self.data.close > max(self.q) and not self.position:
            self.buy(0.5)
        elif self.data.close < min(self.q):
            self.close()
    self.q.append(self.data.close)
""", "from collections import deque\n")
MONEY["stop two ranges below, never lowered"] = written("""
    self.a = self.I.atr(14)
    self.top = self.I.highest(20)
    self.stop = 0
""", """
    if not self.position and self.data.close > self.top:
        self.buy()
        self.stop = self.data.close - 2 * self.a
    elif self.position:
        self.stop = max(self.stop, self.data.close - 2 * self.a)
        if self.data.close < self.stop:
            self.close()
""")
MONEY["seven per cent from the peak"] = written("self.peak = 0", """
    if self.data.close == self.data.high and not self.position:
        self.buy()
        self.peak = self.data.close
    elif self.position:
        self.peak = max(self.peak, self.data.high)
        if self.data.close <= self.peak * 0.93:
            self.close()
""")
MONEY["twice the usual turnover in money"] = written("""
    self.ma = self.I.sma(20)
    self.entry = 0
""", """
    usual = self.data.history(20)["amount"].mean()
    if self.data.amount > 1.5 * usual and self.data.close > self.ma and not self.position:
        self.buy()
        self.entry = self.data.close
    elif self.position and self.data.close < self.entry * 0.95:
        self.close()
""")
MONEY["out when the account falls"] = written("""
    self.top = 0
    self.kept = []
""", """
    self.kept.append(self.equity)
    self.top = max(self.top, self.data.close)
    if not self.position and self.data.close < self.top * 0.9:
        self.buy()
    if self.position and len(self.kept) > 20 and self.kept[-1] < self.kept[-20]:
        self.close()
""")
MONEY["smaller after 3000 lost in three trades"] = written("""
    self.won = []
    self.entry = 0
    self.ma = self.I.sma(10)
""", """
    if self.position and self.data.close < self.ma:
        self.won.append((self.data.close - self.entry) * self.position.quantity)
        self.close()
    elif not self.position and self.data.close > self.ma:
        self.buy(1.0 if sum(self.won[-3:]) > -3000 else 0.3)
        self.entry = self.data.close
""")
MONEY["grid of four per cent, 15000 each"] = written("self.base = None", """
    p = self.data.close
    if self.base is None:
        self.buy(amount=45000)
        self.base = p
    elif p < self.base * 0.96:
        self.buy(amount=15000)
        self.base = p
    elif p > self.base * 1.04:
        self.sell(part=0.33)
        self.base = p
""")
MONEY["20000 are kept back"] = written("self.peak = 0", """
    self.peak = max(self.peak, self.data.close)
    if self.data.close < self.peak * 0.85 and self.cash > 20000 and not self.position:
        self.buy(amount=self.cash - 20000)
    elif self.position and self.position.profit_pct > 15:
        self.close()
        self.peak = self.data.close
""")
MONEY["two per cent of the account a trade"] = written("""
    self.ma = self.I.sma(50)
    self.before = 0
""", """
    if self.position:
        if self.equity < self.before * 0.98 or self.data.close < self.ma * 0.95:
            self.close()
    elif self.data.close > self.ma:
        self.before = self.equity
        self.buy()
""")
MONEY["2500 lost in a day, five days off"] = written("""
    self.yesterday = None
    self.wait = 0
    self.low = self.I.lowest(5)
""", """
    if self.yesterday is not None and self.equity - self.yesterday < -2500:
        self.close()
        self.wait = 5
    elif self.wait:
        self.wait -= 1
    elif not self.position and self.data.close > self.low * 1.02:
        self.buy()
    self.yesterday = self.equity
""")
MONEY["pyramid of 10000"] = written("""
    self.ma = self.I.sma(30)
    self.last = None
""", """
    p = self.data.close
    if not self.position:
        if p > self.ma:
            self.buy(amount=10000)
            self.last = p
    elif p > self.last * 1.05 and self.cash > 10000:
        self.buy(amount=10000)
        self.last = p
    elif p < self.last * 0.92:
        self.close()
""")
MONEY["double after a win"] = written("""
    self.size = 10000
    self.entry = None
    self.rsi = self.I.rsi(6)
""", """
    if self.position and (self.position.days >= 10 or self.position.profit_pct > 6):
        self.size = min(self.size * 2, 80000) if self.data.close > self.entry else 10000
        self.close()
    elif not self.position and self.rsi < 40:
        self.entry = self.data.close
        self.buy(amount=self.size)
""")
MONEY["double the share after a loss"] = written("""
    self.part = 0.1
    self.entry = None
    self.ma = self.I.sma(10)
""", """
    if self.position and self.data.close < self.ma:
        self.part = 0.1 if self.data.close > self.entry else min(self.part * 2, 0.8)
        self.close()
    elif not self.position and self.data.close > self.ma:
        self.entry = self.data.close
        self.buy(self.part)
""")
MONEY["1000 at risk, shares by the range"] = written("""
    self.a = self.I.atr(20)
    self.top = self.I.highest(20)
    self.stop = 0
""", """
    if not self.position and self.data.close > self.top:
        self.stop = self.data.close - 2 * self.a
        self.buy(quantity=max(int(1000 / (2 * self.a)), 1))
    elif self.position and self.data.close < self.stop:
        self.close()
""")
MONEY["2000 at risk with a stop of 8 %"] = written("""
    self.ma = self.I.sma(20)
    self.last = 0
""", """
    if not self.position and self.data.close > self.ma:
        self.buy(amount=2000 / 0.08, stop_pct=8)
        self.last = self.data.close
    elif self.position and self.data.close < self.ma * 0.96:
        self.close()
""")
MONEY["savings plan, a third sold at a new high"] = written("""
    self.week = None
    self.top = 0
""", """
    if self.data.last_of_week and self.cash > 2000:
        self.buy(amount=2000)
    if self.data.close > self.top * 1.1 and self.position.quantity > 3:
        self.sell(part=0.33)
        self.top = self.data.close
    self.top = max(self.top, self.data.close) if self.top else self.data.close
""")
MONEY["always 50000 in the stock"] = written("self.last = 0", """
    if self.data.last_of_month:
        away = 50000 - self.position.value
        if away > 3000:
            self.buy(amount=away)
        elif away < -3000:
            self.sell(part=-away / self.position.value)
        self.last = self.data.close
""")
MONEY["half and half again"] = written("self.first = None", """
    if self.first is None:
        self.first = self.data.close
        self.buy(0.5)
    elif self.position.weight > 0.55:
        self.sell(part=0.1)
    elif self.position.weight < 0.45:
        self.buy(0.05)
""")
MONEY["profit given back"] = written("""
    self.best = 0
    self.ma = self.I.sma(20)
    self.entry = 0
""", """
    if self.position:
        self.best = max(self.best, self.data.close / self.entry - 1)
        if self.best > 0.05 and self.data.close / self.entry - 1 < self.best * 0.6 or self.data.close < self.entry * 0.93:
            self.close()
    elif self.data.close > self.ma:
        self.entry, self.best = self.data.close, 0
        self.buy()
""")
MONEY["out after 20 days without 500 won"] = written("""
    self.entry = 0
    self.shares = 0
""", """
    if not self.position:
        if self.data.close > self.data.close(3):
            self.buy(amount=30000)
            self.entry = self.data.close
    elif self.position.days >= 20 and (self.data.close - self.entry) * self.position.quantity < 500:
        self.close()
    elif self.data.close < self.entry * 0.9:
        self.close()
""")
MONEY["10000 lost in a year, no more this year"] = written("""
    self.year = ""
    self.begin = 0
    self.ma = self.I.sma(20)
    self.entry = 0
""", """
    if self.today[:4] != self.year:
        self.year, self.begin = self.today[:4], self.equity
    over = self.equity < self.begin - 10000
    if self.position and (over or self.data.close < self.ma or self.data.close < self.entry * 0.9):
        self.close()
    elif not self.position and not over and self.data.close > self.ma:
        self.entry = self.data.close
        self.buy()
""")
MONEY["stop at the entry once 5 % are won"] = written("""
    self.entry = 0
    self.moved = False
    self.top = self.I.highest(10)
""", """
    if not self.position:
        if self.data.close > self.top:
            self.buy(stop_pct=7)
            self.entry, self.moved = self.data.close, False
    elif not self.moved and self.data.close > self.entry * 1.05:
        self.set_stop(self.entry)
        self.moved = True
""")
MONEY["half out at ten per cent"] = written("""
    self.peak = 0
    self.half = False
    self.ma = self.I.sma(20)
""", """
    if not self.position:
        if self.data.close > self.ma:
            self.buy()
            self.peak, self.half = self.data.close, False
        return
    self.peak = max(self.peak, self.data.close)
    if not self.half and self.position.profit_pct > 10:
        self.sell(0.5)
        self.half = True
    elif self.data.close < self.peak * 0.9:
        self.close()
""")
MONEY["three losses, twenty days off"] = written("""
    self.lost, self.wait, self.entry = 0, 0, 0
    self.ma = self.I.sma(5)
""", """
    if self.wait:
        self.wait -= 1
    elif self.position and self.data.close < self.ma:
        self.lost = self.lost + 1 if self.data.close < self.entry else 0
        if self.lost == 3:
            self.lost, self.wait = 0, 20
        self.close()
    elif not self.position and self.data.close > self.ma:
        self.entry = self.data.close
        self.buy()
""")
MONEY["more money the deeper it falls"] = written("""
    self.peak = 0
    self.step = 0
""", """
    self.peak = max(self.peak, self.data.close)
    deep = int((1 - self.data.close / self.peak) * 100 // 4)
    if deep > self.step and self.cash > 5000 * deep:
        self.buy(amount=5000 * deep)
        self.step = deep
    elif self.position and self.position.profit_pct > 12:
        self.close()
        self.peak, self.step = self.data.close, 0
""")
MONEY["orders of 10000 two and four per cent below"] = written("self.base = None", """
    if not self.position:
        self.base = self.data.close
        self.buy(amount=10000, limit=self.base * 0.98)
    elif self.data.close < self.base * 0.95 and self.cash > 10000:
        self.buy(amount=10000, limit=self.data.close * 0.96)
        self.base = self.data.close
    elif self.position.profit_pct > 8:
        self.close()
""")
MONEY["only what lies above 50000"] = written("self.last = 0", """
    if self.data.first_of_month and self.cash > 52000:
        self.buy(amount=(self.cash - 50000) / 2)
        self.last = self.data.close
    elif self.position and self.data.close < self.last * 0.88:
        self.close()
""")
MONEY["the average paid, by hand"] = written("""
    self.paid, self.shares, self.last = 0.0, 0, 0
""", """
    p = self.data.close
    if self.position.quantity > self.shares:
        self.paid += (self.position.quantity - self.shares) * self.last
        self.shares = self.position.quantity
    if self.shares and p > self.paid / self.shares * 1.06:
        self.close()
        self.paid, self.shares = 0.0, 0
    elif not self.shares or p < self.last * 0.94 and self.cash > 15000:
        self.buy(amount=15000)
        self.last = p
""")
MONEY["half of 20000 won is kept"] = written("""
    self.most = 0
    self.begin = None
    self.last = 0
""", """
    if not self.position:
        if self.data.close > self.data.close(10):
            self.begin, self.most = self.equity, 0
            self.last = self.data.close
            self.buy()
        return
    won = self.equity - self.begin
    self.most = max(self.most, won)
    if self.most > 20000 and won < self.most / 2 or won < -8000:
        self.close()
""")
MONEY["the share by the volatility"] = written("""
    self.v = self.I.volatility(20)
    self.last = 0
""", """
    want = min(1.0, 15 / self.v) if self.v > 0 else 0
    if not self.position and want > 0.1:
        self.buy(want)
        self.last = self.data.close
    elif self.position and (want < 0.25 or self.data.close < self.last * 0.85):
        self.close()
""")
MONEY["only when a day moves 1500"] = written("""
    self.entry = 0
""", """
    moved = self.cash * self.data.pct_change / 100
    if not self.position and moved > 1500:
        self.entry = self.data.close
        self.buy()
    elif self.position and self.position.value * self.data.pct_change / 100 < -2000:
        self.close()
""")
