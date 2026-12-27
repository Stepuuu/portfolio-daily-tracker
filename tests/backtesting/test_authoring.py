"""strategies/authoring.py, the class form: what a name is in init and in next, prices across an ex-date, orders and the mistakes in them, what the rest
of the program learns from a class (parameters, look-back, lines)."""
import math

import numpy as np
import pytest

from backtesting.contracts import CorporateAction, FutureDataError, StrategyError
from backtesting.strategies import authoring
from backtesting.write import Param, Strategy, cross_above, cross_below, sma, 参数
from tests.backtesting.strategy_runs import fills, market, orders, prices, run

BARS = prices(200)
DAYS = [day.strftime("%Y-%m-%d") for day in BARS.index]


def seen_by(ask, init=None, bars=BARS, actions=(), start=100, **params):
    """What ``ask(strategy)`` gives on every day a strategy runs."""
    out = []

    class Asked(Strategy):
        days = Param(5, 1, 60, "天数")

        def init(self):
            if init is not None:
                init(self)

        def next(self):
            out.append((self.today, ask(self)))
    run(Asked, market(bars, actions), start=DAYS[start], **params)
    return dict(out)


def mistake(body, init=None, **more):
    """The problem a strategy ends with."""
    with pytest.raises(StrategyError) as caught:
        seen_by(body, init, **more)
    return caught.value.problem


# -- numbers ------------------------------------------------------------------ #

def test_a_name_is_todays_number_and_a_call_an_earlier_one():
    def init(self):
        self.ma = self.I.sma(self.days)
    seen = seen_by(lambda self: (self.data.close, self.data.close(3), self.ma, self.ma(2), self.data.volume), init)
    average = BARS["close"].rolling(5).mean()
    for day, (close, before, ma, ma_before, volume) in seen.items():
        at = DAYS.index(day)
        assert (close, before, volume) == (BARS["close"].iloc[at], BARS["close"].iloc[at - 3], BARS["volume"].iloc[at])
        assert ma == pytest.approx(average.iloc[at], rel=1e-12) and ma_before == pytest.approx(average.iloc[at - 2], rel=1e-12)
    assert list(seen)[0] == DAYS[99], "the first decision is made on the bar before the window"


def test_earlier_values_are_in_todays_prices():
    """10 for 10 before the fourth bar: yesterday's 100 is 50, the average of four closes counts in halves."""
    bars = prices(130, base=100)
    bars.iloc[110:, :4] = (bars.iloc[110:, :4] / 2).round(2)
    bars.iloc[110:, 4] *= 2
    seen = seen_by(lambda self: (self.data.close(1), self.ma, self.data.volume(1), self.data.history(3)["close"].iloc[0]),
                   lambda self: setattr(self, "ma", self.I.sma(4)), bars, [CorporateAction(DAYS[110], share_ratio=1.0)])
    close, volume = bars["close"], bars["volume"]
    assert seen[DAYS[110]] == pytest.approx((close.iloc[109] / 2, (close.iloc[107:110].sum() / 2 + close.iloc[110]) / 4, volume.iloc[109] * 2, close.iloc[108] / 2))
    assert seen[DAYS[109]] == pytest.approx((close.iloc[108], close.iloc[106:110].mean(), volume.iloc[108], close.iloc[107]))


def test_lines_are_calculated_with_in_init():
    def init(self):
        self.fast, self.slow = self.I.sma(3), self.I.sma(10)
        self.gap = self.fast - self.slow
        self.upper = self.slow * 1.02
        self.signal = self.I.ema(5, self.gap)
        self.old = self.fast.ago(4)
    seen = seen_by(lambda self: (self.gap, self.gap(1), self.upper, self.signal, self.old), init)
    close = BARS["close"]
    fast, slow = close.rolling(3).mean(), close.rolling(10).mean()
    signal = (fast - slow).ewm(span=5, adjust=False).mean()
    for day, values in seen.items():
        at = DAYS.index(day)
        wanted = [(fast - slow).iloc[at], (fast - slow).iloc[at - 1], slow.iloc[at] * 1.02, signal.iloc[at], fast.iloc[at - 4]]
        assert [float(value) for value in values] == pytest.approx(wanted, abs=1e-9)


def test_an_indicator_first_used_in_next_is_the_same_one():
    seen = seen_by(lambda self: (self.I.rsi(14), self.rsi(14), self.sma(20), self.I.macd()[0]))
    from backtesting.strategies import indicators
    rsi, average, dif = indicators.rsi(BARS["close"], 14), BARS["close"].rolling(20).mean(), indicators.macd(BARS["close"])[0]
    for day, values in seen.items():
        at = DAYS.index(day)
        assert [float(value) for value in values] == pytest.approx([rsi.iloc[at], rsi.iloc[at], average.iloc[at], dif.iloc[at]])


def test_an_indicator_of_another_column_and_a_formula_of_ones_own():
    def init(self):
        self.a = self.I.sma(5, self.data.volume)
        self.b = self.I.sma(5, "high")
        self.c = self.I(lambda bars, n: sma(bars.high, n) - sma(bars.low, n), 5, label="宽度")
        self.d = self.I(lambda bars: bars.close / sma(bars.close, 5))
    bars = prices(130)
    bars.iloc[110:, :4] = (bars.iloc[110:, :4] / 2).round(2)
    bars.iloc[110:, 4] *= 2
    seen = seen_by(lambda self: tuple(float(getattr(self, name)) for name in "abcd"), init, bars, [CorporateAction(DAYS[110], share_ratio=1.0)])
    late, ratio = bars.iloc[110:], np.r_[bars["close"].iloc[:110] / 2, bars["close"].iloc[110:]]
    a, b, c, d = seen[DAYS[115]]
    assert a == pytest.approx(late["volume"].iloc[1:6].mean()) and b == pytest.approx(late["high"].iloc[1:6].mean())
    assert c == pytest.approx((late["high"] - late["low"]).iloc[1:6].mean()) and d == pytest.approx(ratio[115] / ratio[111:116].mean())
    a, b, c, d = seen[DAYS[111]]
    halves = lambda name: (bars[name].iloc[107:110].sum() / 2 + bars[name].iloc[110:112].sum()) / 5                      # noqa: E731
    assert b == pytest.approx(halves("high")) and c == pytest.approx(halves("high") - halves("low")), "prices of different days in those of today"


def test_two_numbers_that_differ_by_rounding_are_equal():
    number = authoring.Number(0.1 + 0.2)
    assert number == 0.3 and not number > 0.3 and number >= 0.3 and number <= 0.3 and not number != 0.3
    assert 0.3 >= number and not 0.3 < number and number > 0.29 and 0.29 < number
    missing = authoring.Number(math.nan)
    assert not missing > 1 and not missing < 1 and not missing >= 1 and not missing == missing and missing != 1
    assert float(number * 2 + 1) == pytest.approx(1.6) and 2 / number == pytest.approx(20 / 3) and -number == -0.3 and abs(-number) == 0.3


def test_crosses():
    seen = seen_by(lambda self: (cross_above(self.data.close, self.ma), cross_below(self.data.close, self.ma), cross_above(self.data.close, 100)),
                   lambda self: setattr(self, "ma", self.I.sma(5)))
    close, ma = BARS["close"], BARS["close"].rolling(5).mean()
    for day, (up, down, level) in seen.items():
        at = DAYS.index(day)
        assert up == (close.iloc[at] > ma.iloc[at] and close.iloc[at - 1] <= ma.iloc[at - 1])
        assert down == (close.iloc[at] < ma.iloc[at] and close.iloc[at - 1] >= ma.iloc[at - 1])
        assert level == (close.iloc[at] > 100 >= close.iloc[at - 1])
    assert any(up for up, _, _ in seen.values()) and any(down for _, down, _ in seen.values())


# -- what cannot be meant --------------------------------------------------------- #

@pytest.mark.parametrize("ask, kind, words, hint", [
    (lambda self: self.data.close(-1), "future", "self.data.close(-1) 是以后的数据", "前一天"),
    (lambda self: self.data.close[1], "runtime", "不能用方括号", "self.data.close(1)"),
    (lambda self: self.data.clsoe, "name", "self.data 里没有 clsoe", "self.data.close"),
    (lambda self: self.data.sma, "name", "self.data 里没有 sma", "self.I.sma(…)"),
    (lambda self: self.data._df, "future", "", ""),
    (lambda self: self.I.ma(20), "name", "没有 ma 这个指标", "self.I.sma"),
    (lambda self: self.I.sma("20"), "runtime", "要是整数", "self.I.sma(20)"),
    (lambda self: self.I.sma(5000), "runtime", "要在 1 到 1000 之间", ""),
    (lambda self: self.I.sma(5, 6), "runtime", "最多写 1 个数字", ""),
    (lambda self: self.I.sma(days=5, wide=2), "runtime", "没有 wide 这一项", "period"),
    (lambda self: self.closs(), "name", "self 里没有 closs", "self.close"),
    (lambda self: self.volume, "name", "self 里没有 volume", "self.data.volume"),
    (lambda self: self.rsi14, "name", "self 里没有 rsi14", "self.I.rsi"),
    (lambda self: self.close > 3, "", "", ""),
    (lambda self: self.data.close > self.close, "name", "self.close 是卖出", "self.data.close"),
    (lambda self: self.data.close > None, "runtime", "None", "is not None"),
    (lambda self: self.data.close + "元", "runtime", "不能和文字", "引号"),
    (lambda self: (self.data.close + 1)(2), "runtime", "没有前几天的值", "init"),
    (lambda self: self.position(), "runtime", "不用加括号", "self.position.quantity"),
    (lambda self: self.position.qty, "name", "self.position 里没有 qty", "self.position.quantity"),
    (lambda self: self.p.day, "name", "没有参数 day", "self.p.days"),
    (lambda self: setattr(self, "days", 9), "name", "参数 days 在运行中不能改", "self.my_days"),
    (lambda self: setattr(self, "cash", 9), "name", "self.cash 是系统的名字", "self.my_cash"),
    (lambda self: setattr(self.data, "close", 9), "runtime", "行情不能改", "self.my_close"),
    (lambda self: cross_above(self.data.close + 1, 5), "runtime", "要知道前一天的值", "init"),
    (lambda self: self.data.history(0), "runtime", "大于 0 的整数", "self.data.history(60)"),
])
def test_names_and_values_that_make_no_sense(ask, kind, words, hint):
    if not kind:
        with pytest.raises(TypeError):                                      # a method and a number: Python says it, mistakes.py explains it
            seen_by(ask)
        return
    problem = mistake(ask)
    assert problem["kind"] == kind and words in problem["message"] and hint in (problem["hint"] or "")


def test_the_future_is_an_error_of_its_own_kind():
    with pytest.raises(FutureDataError):
        seen_by(lambda self: self.I.sma(5)(-2))


@pytest.mark.parametrize("init, words", [
    (lambda self: self.data.close > 5, "init 里还没有行情，不能判断"),
    (lambda self: float(self.data.close), "init 里还没有行情，读不到"),
    (lambda self: self.buy(), "self.buy 不能写在 init 里"),
    (lambda self: self.data.history(5), "init 里还没有行情"),
])
def test_init_prepares_only(init, words):
    assert words in mistake(lambda self: None, init)["message"]


# -- orders ------------------------------------------------------------------------ #

def traded(next_, capital=100_000, bars=BARS, **more):
    """(record, strategy) of a strategy with this ``next``."""
    cls = type("Traded", (Strategy,), {"next": next_})
    return run(cls, market(bars), start=DAYS[100], capital=capital, **more)


def test_buy_and_close_fill_at_the_next_open_once():
    def next_(self):
        if self.today >= DAYS[110]:
            self.close()
        elif self.today >= DAYS[104]:
            self.buy()                                                     # says so every day; it means once
    record, _ = traded(next_)
    first, last = BARS["open"].iloc[105], BARS["open"].iloc[111]
    assert [(date, side, price) for date, side, _, price, _ in fills(record)] == [(DAYS[105], "buy", first), (DAYS[111], "sell", last)]
    assert "已经持有，这次没有再买" in record["logs"][0]["text"] and len(record["logs"]) == 1


def test_sizes():
    def bought(**how):
        def next_(self):
            if not self.bought:
                self.buy(**how)
        return fills(traded(next_)[0])[0][2]
    price = BARS["close"].iloc[99]
    assert bought(weight=0.5) == math.floor(50_000 / price) and bought(amount=20_000) == math.floor(20_000 / price) and bought(quantity=7) == 7


def test_adding_and_selling_a_part():
    def next_(self):
        if self.today == DAYS[100]:
            self.buy(0.3)
        elif self.today == DAYS[103]:
            self.buy(0.2, add=True)
        elif self.today == DAYS[106]:
            self.sell(0.5)
        elif self.today == DAYS[109]:
            self.sell(quantity=10 ** 9)
    record, _ = traded(next_)
    sides = [(side, quantity) for _, side, quantity, _, _ in fills(record)]
    first, second, half, rest = [quantity for _, quantity in sides]
    assert [side for side, _ in sides] == ["buy", "buy", "sell", "sell"] and half == (first + second) // 2 and rest == first + second - half


@pytest.mark.parametrize("ticker, bought, part, sold", [("SHA:600000", 1000, 1 / 3, 300), ("SHA:688001", 1001, 0.5, 500), ("SHA:688001", 300, 0.5, None),
                                                       ("SHA:600000", 100, 0.5, None), ("US:TEST", 10, 1 / 3, 3)])
def test_a_part_is_sold_in_whole_lots(ticker, bought, part, sold):
    """A third of 1,000 mainland shares was 333, which the exchange refuses, and the page counted an order that was not filled."""
    def next_(self):
        if not self.bought:
            self.buy(quantity=bought)
        elif self.today == DAYS[105]:
            self.sell(part)
    record, _ = run(type("Part", (Strategy,), {"next": next_}), market(BARS, ticker=ticker), start=DAYS[100], capital=10_000_000, rules="auto")
    assert [quantity for _, side, quantity, _, _ in fills(record) if side == "sell"] == ([sold] if sold else [])
    assert any("不足一手" in row["text"] for row in record["logs"]) is (sold is None) and not record["unfilled"]


def test_protection_goes_with_the_purchase():
    def next_(self):
        if not self.bought:
            self.buy(stop_pct=1, target_pct=50)
    record, _ = traded(next_)
    (_, _, _, price, _), (_, _, _, sold, reason) = fills(record)
    assert reason == "stop" and sold <= round(price * 0.99, 6)


@pytest.mark.parametrize("order, words, hint", [
    (lambda self: self.buy(95), "超过了全部资金", "0.95"),
    (lambda self: self.buy(200), "超过了全部资金", "quantity=200"),
    (lambda self: self.buy(0), "要大于 0", "self.close()"),
    (lambda self: self.buy("600519"), "这里是文字 '600519'", "self.buy(1.0)"),
    (lambda self: self.buy(math.nan), "是空值（NaN）", ""),
    (lambda self: self.buy(None, quantity=2.5), "大于 0 的整数", ""),
    (lambda self: self.buy(0.5, quantity=5), "只能写一个", ""),
    (lambda self: self.buy(stop_loss=8), "没有 stop_loss 这一项", "stop_pct"),
    (lambda self: self.buy(stop_pct=-8), "stop_pct 要大于 0", "8%"),
    (lambda self: self.buy(stop_pct=100), "stop_pct 要小于 100", ""),
    (lambda self: self.buy(limit="10"), "要是一个数字", "不要加引号"),
    (lambda self: self.buy(limit=0), "限价要大于 0", ""),
    (lambda self: self.buy(not_before="下周"), "not_before 要写日期", ""),
    (lambda self: self.buy(symbol="SH:600000"), "这次回测没有 'SH:600000' 的行情", "US:TEST"),
    (lambda self: self.buy(order_type="stop"), "没有 'stop' 这种委托", "stop_pct=8"),
    (lambda self: self.sell(1.5), "卖出比例要在 0 到 1 之间", ""),
    (lambda self: self.close("因为跌了"), "卖出原因只有", "self.log"),
    (lambda self: self.close(5), "self.close 是卖出", "self.data.close(5)"),
    (lambda self: self.set_stop(math.nan), "是空值（NaN）", ""),
])
def test_an_order_that_cannot_be_meant_is_an_error(order, words, hint):
    problem = mistake(order)
    assert problem["kind"] in ("order", "name") and words in problem["message"] and hint in (problem["hint"] or "")


def test_a_stop_of_a_tenth_of_a_percent_is_mentioned_and_0_is_none():
    def next_(self):
        if not self.bought:
            self.buy(stop_pct=0.08, target_pct=0)
    record, _ = traded(next_)
    assert "stop_pct=0.08 是 0.08%，不是 8%" in record["logs"][0]["text"]
    assert {order["type"] for order in record["orders"]} == {"market", "stop"}


# -- the holding ------------------------------------------------------------------------ #

def test_what_a_strategy_knows_of_its_holding():
    rows = {}

    def next_(self):
        held = self.position
        rows[self.today] = (bool(held), held.quantity, held.days, held.weight, held.profit_pct, self.bars_since_exit, self.bought)
        if self.today == DAYS[100]:
            self.buy(0.5)
        elif held.days >= 4:
            held.close("到期")
    record, _ = traded(next_)
    assert rows[DAYS[100]][:3] == (False, 0, 0) and rows[DAYS[100]][5:] == (math.inf, False)
    assert rows[DAYS[101]][:3] == (True, fills(record)[0][2], 0) and rows[DAYS[105]][2] == 4
    assert rows[DAYS[101]][3] == pytest.approx(0.5, abs=0.03)
    assert rows[DAYS[103]][4] == pytest.approx((BARS["close"].iloc[103] / BARS["open"].iloc[101] - 1) * 100)
    assert rows[DAYS[106]][:2] == (False, 0) and rows[DAYS[106]][5:] == (0, True) and rows[DAYS[109]][5] == 3
    assert fills(record)[1][4] == "max_hold"


def test_a_stop_that_gave_up_selling_is_sent_again():
    """After weeks at the limit the exit of a purchase is gone; without this nothing would protect the position any more."""
    from types import SimpleNamespace
    sent = []

    class Held(Strategy):
        def next(self):
            if not self.bought:
                self.buy()
            if self.today == DAYS[105]:
                self.on_order(SimpleNamespace(status="expired", direction="sell", exit_reason="stop"))
    record, _ = run(Held, market(BARS), start=DAYS[100])
    sent = [order for order in orders(record) if order[1] == "sell"]
    assert [order[0] for order in sent] == [DAYS[106]]


# -- what the program learns from a class -------------------------------------------------- #

def test_parameters_are_described_checked_and_used():
    class Two(Strategy):
        名称 = "双均线"
        fast = Param(10, 2, 60, "快线")
        width = 参数(2.0, 最小=0.5, 最大=4, 步长=0.5, 说明="宽度")
        kind = Param("a", choices={"a": "甲", "b": "乙"})
        since = Param("2024-03-01", label="从哪天起")
        quick = Param(True, label="快")

        def next(self):
            self.log(self.fast, self.p.width, self.kind)
    assert Two.name == "双均线" and Two.parameters == {"fast": 10, "width": 2.0, "kind": "a", "since": "2024-03-01", "quick": True}
    rows = {key: param.describe(key) for key, param in Two._params.items()}
    assert rows["fast"] == {"key": "fast", "label": "快线", "type": "integer", "unit": None, "default": 10, "min": 2, "max": 60, "step": 1, "choices": None}
    assert [rows[key]["type"] for key in rows] == ["integer", "number", "choice", "date", "boolean"] and rows["width"]["step"] == 0.5
    assert rows["kind"]["choices"] == [{"value": "a", "label": "甲"}, {"value": "b", "label": "乙"}]
    values = authoring.resolve_params(Two._params, {"fast": 20.0, "kind": "b", "width": None}, "双均线")
    assert values["fast"] == 20 and isinstance(values["fast"], int) and values["kind"] == "b" and values["width"] == 2.0
    record, _ = run(Two, market(BARS), start=DAYS[190], **values)
    assert record["logs"][0]["text"] == "20 2.0 b"


@pytest.mark.parametrize("given, words", [
    ({"fats": 5}, "没有参数 fats；是不是 fast？"), ({"fast": 1}, "应在 2 到 60 之间"), ({"fast": 2.5}, "应为整数"), ({"fast": "5"}, "应为数字"),
    ({"fast": True}, "应为数字"),
])
def test_a_wrong_parameter_is_refused_with_a_sentence(given, words):
    with pytest.raises(ValueError, match=words):
        authoring.resolve_params({"fast": Param(10, 2, 60, "快线")}, given, "双均线")


@pytest.mark.parametrize("make, words", [
    (lambda: Param("20", 5, 60), "默认值要是一个数字"), (lambda: Param(100, 5, 60), "不在 5 到 60 之间"), (lambda: Param(10, 60, 5), "比最大 5 还大"),
    (lambda: Param(10, "快线"), "第 2、3 个数是最小和最大"), (lambda: Param(10, 2, 60, 5), "第 4 个是名字"), (lambda: Param(10, 最多=5), "没有 最多 这一项"),
    (lambda: Param("c", choices=["a", "b"]), "不在 choices 里"),
])
def test_a_param_written_wrongly(make, words):
    with pytest.raises(StrategyError, match=words) as caught:
        make()
    assert caught.value.problem["kind"] == "load"


def test_the_look_back_is_measured():
    def init(self):
        self.ma = self.I.sma(20)
        self.old = self.I.highest(30).ago(10)
    _, strategy = traded(lambda self: self.data.history(5))
    assert strategy._desk.lookback == 4
    cls = type("Looks", (Strategy,), {"init": init, "next": lambda self: self.ma(3)})
    assert run(cls, market(BARS), start=DAYS[100])[1]._desk.lookback == 31, "the highest of 30 days; what no decision read, .ago(10), does not count"


def test_lines_are_drawn_under_their_names():
    def init(self):
        self.ma, self.r = self.I.sma(5), self.I.rsi(14)
        self.v = self.I.volume_sma(10)

    def next_(self):
        self.plot("差", self.data.close - self.ma)
    record, _ = run(type("Drawn", (Strategy,), {"init": init, "next": next_}), market(BARS), start=DAYS[100])
    assert [(row["key"], row["label"], row["pane"], row["scale"]) for row in record["indicators"]] == [
        ("sma_5", "SMA 5", "price", "price"), ("rsi_14", "RSI 14", "own", "none"), ("volume_sma_10", "均量 10", "own", "none")]
    assert record["plots"][0]["name"] == "差" and record["plots"][0]["values"][0] == [DAYS[99], pytest.approx(BARS["close"].iloc[99] - BARS["close"].iloc[95:100].mean())]


def test_a_name_of_the_system_cannot_be_defined_again():
    for name in ("close", "position", "data", "log"):
        with pytest.raises(StrategyError, match=f"{name} 是系统的名字"):
            type("Wrong", (Strategy,), {name: lambda self: None, "next": lambda self: None})


def test_the_older_way_of_writing_works_on_the_new_class():
    class Older(Strategy):
        parameters = {"days": 5}

        def on_init(self):
            self.ma = self.I.sma(self.parameters["days"])

        def on_bar(self):
            if self.data.close(0) > self.ma and not self.position:
                self.buy(pct_cash=0.5)
            elif self.data.close() < self.ma:
                self.close_position()
    record, _ = run(Older, market(BARS), start=DAYS[100], days=10)
    assert record["parameters"] == {"days": 10} and len(fills(record)) > 5


@pytest.mark.parametrize("leave", [lambda self: self.close(), lambda self: self.sell(), lambda self: self.sell(1.0), lambda self: self.position.close()],
                         ids=["close", "sell", "sell all", "position"])
def test_everything_is_sold_although_a_sale_waits_for_a_limit(leave):
    class Leaves(Strategy):
        def next(self):
            at = DAYS.index(self.today)
            if at == 100:
                self.buy(quantity=1000)
            elif at == 101:
                self.sell(0.5, limit=self.data.close * 2)
                self.sell(limit=self.data.close * 2)
            elif at == 102:
                leave(self)
    record, _ = run(Leaves, market(BARS), start=DAYS[100])
    assert [(fill["date"], fill["side"], fill["quantity"]) for fill in record["fills"]] == [(DAYS[101], "buy", 1000), (DAYS[103], "sell", 1000)]
