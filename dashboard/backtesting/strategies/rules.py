"""
声明式规则策略 (RuleStrategy)

一个小的、可 JSON 序列化的 spec 决定全部行为, 所以一次回测的策略可以原样存进
运行记录里重放. 不写 Python 也能用: 预设 (backtesting/presets.py) 只是替用户把
几个数字填进 spec.

spec 的格式、校验、指标和信号都在 strategies/spec.py; 这里只有执行它的策略类.

时点约定 (与引擎一致):
  * 信号在某根 bar 收盘后判断, 委托在下一根 bar 开盘成交; 买单只活 1 根 bar,
    没成交 (一字涨停, 停牌...) 就作废, 之后每根 bar 重新判断规则, 不追单.
  * "一直持有" 和指定买入日期是一张指定日期的买单: 在那一天 (或之后第一个买得进的
    交易日) 开盘成交, 一直等到买进为止; 数量按成交前一个收盘价计算.
  * 止损/止盈/回落跟着买单一起发出, 从成交价算起: 能当天卖出的市场 (港股, 美股) 从成交
    那一刻起生效, T+1 的市场从下一个交易日起. 回落线只用已收盘 bar 的最高价上移, 不会下移.
  * 规则离场和到期离场发一张下一根 bar 开盘的卖单; 已有卖单在途时不重复发.
  * 指标和信号在第一根 bar 之前一次算好, 第 t 根的值只依赖 t 及更早的 bar. 真实价格模式下
    每一天都按当天看到的价格比较 (见 data/feed.py).

每笔离场的原因记在成交的 `reason` 上, 并随 round_trips 的 `exit_reason` 输出:
signal 信号 / stop 止损 / target 止盈 / trailing 回落 / max_hold 到期 / end_mark 期末估值.
"""
from datetime import date, timedelta
from typing import Any, Dict, List, Optional

import numpy as np

from backtesting.contracts import as_day
from backtesting.strategies.base import Order, Strategy, Trade
# Everything about a spec lives in spec.py; the names stay importable from here.
from backtesting.strategies.spec import (  # noqa: F401
    SPEC_VERSION, EXIT_REASON_LABELS, INDICATORS, OPERATORS, RULE_NAMES, MAX_PERIOD, _TOP_KEYS, _is_number, _num,
    _int, _operand, _rule, _optional_pct, _DATE_TEXT, ENTRY_DATE_RANGE, parse_entry_date, _entry_date,
    normalize_spec, indicator_series, rule_conditions, rule_indicators, rule_signal, uses_indicators, single_entry, holds_to_end,
)


class RuleStrategy(Strategy):
    """Runs a declarative spec (see the module docstring). Pass it as `spec=...`."""

    name = "规则策略"
    parameters: Dict[str, Any] = {"spec": None}
    remembers_prices = False             # every level is an order of the broker, which moves it on an ex-date

    @staticmethod
    def needs_warmup(kwargs: Dict[str, Any]) -> bool:
        """Whether a run with these kwargs needs warm-up bars (service.auto_warmup)."""
        spec = kwargs.get("spec")
        return not isinstance(spec, dict) or uses_indicators(normalize_spec(spec))

    def on_init(self):
        spec = self.parameters.get("spec")
        if spec is None:
            raise ValueError("RuleStrategy 需要参数 spec")
        self.spec = normalize_spec(spec)
        self.parameters["spec"] = self.spec          # the run records the resolved spec
        self.single_entry = single_entry(self.spec)  # at most one round trip (caveats.build_caveats)
        if self.spec.get("name"):
            self.name = str(self.spec["name"])
        self._entered_once = False
        self._entry_index: Optional[int] = None      # the bar of the first purchase of the position
        self._exit_index: Optional[int] = None       # the bar on which the last position was sold out
        self._sell_again = False                     # a triggered stop gave up selling: the position has no protection left
        if self._feed is not None:
            self._prepare()

    def _prepare(self):
        """Rule signals and the lines they read, once, from the whole table. All of them are
        causal, so the decision on bar t never depends on a later bar."""
        table, spec = self._feed.whole_table(), self.spec
        self._entry_signal = signal_of(table, spec["entry"])
        self._exit_signal = np.zeros(len(table), dtype=bool)
        for rule in spec["exits"]:
            self._exit_signal |= signal_of(table, rule)
        # Declared, so that a run with a base day waits until the rules can be judged.
        for row in lines_of(table, spec):
            values, price_like = np.array(row["values"], dtype=float), row["scale"] == "price"
            self._feed.add_indicator(row["key"], values * table["factor"].to_numpy() if price_like else values, price_like=price_like,
                                     label=row["label"], pane=row["pane"], group=row["group"])

    def condition_rows(self) -> List[Dict[str, Any]]:
        """On how many days of the run each condition was true (contracts.ConditionRow)."""
        if self._feed is None:
            return []
        table = self._feed.whole_table()
        return rule_conditions(table, self.spec, factor=table["factor"].to_numpy(), share_factor=table["share_factor"].to_numpy(),
                               first=self._feed.warmup)

    # -- callbacks -------------------------------------------------------

    def on_trade(self, trade: Trade):
        if trade.direction == "buy":
            if self._entry_index is None:
                self._entry_index = self.data.current_index
            self._entered_once = True
            return
        position = self.get_position(trade.symbol)
        if position is None or position.quantity <= 0:
            self._entry_index, self._exit_index, self._sell_again = None, self.data.current_index, False

    def on_order(self, order: Order):
        if order.status == "expired" and order.is_sell and order.exit_reason in ("stop", "trailing"):
            self._sell_again = True

    # -- the bar loop ----------------------------------------------------

    def on_bar(self):
        position = self.get_position()
        if position and position.quantity > 0:
            if self._entry_index is not None:
                self._manage()
        else:
            # A reverse split can take the last share without a sale: nothing of that position may reach the next one.
            self._entry_index, self._sell_again = None, False
            self._enter()

    def _enter(self):
        if self.has_pending_order(direction="buy") or self.cash <= 0:
            return
        spec, index = self.spec, self.data.current_index
        order = {"weight": spec["position_pct"] / 100.0, "stop_pct": spec["stop_pct"], "target_pct": spec["target_pct"],
                 "trailing_pct": spec["trailing_pct"]}
        if spec["entry"].get("rule") == "always":       # "always" / entry_date: one entry only, an order for a day
            if not self._entered_once:
                tomorrow = (date.fromisoformat(as_day(self.data.current_bar.date)) + timedelta(days=1)).isoformat()
                self.buy(**order, not_before=max(spec["entry_date"] or tomorrow, tomorrow))
            return
        if spec["entry_date"] and as_day(self.data.current_bar.date) < spec["entry_date"]:
            return
        rested = self._exit_index is None or index - self._exit_index >= (spec.get("cooldown_days") or 0)
        if rested and self._entry_signal[index]:
            self.buy(**order)

    def _manage(self):
        if any(order.order_type in ("market", "limit") for order in self.get_pending_orders(direction="sell")):
            return                                       # never resubmit while a sell is pending
        index, most = self.data.current_index, self.spec["max_hold_days"]
        if self._exit_signal[index] or self._sell_again:
            self.close_position()
        elif most and index - self._entry_index >= most:
            self.close_position(reason="max_hold")


# ---------------------------------------------------------------------- #
#  spec.py on the table of a feed: DataFeed.whole_table()
# ---------------------------------------------------------------------- #

def signal_of(table, node) -> np.ndarray:
    """On which bars the rule is true, every bar judged in the prices of its own day."""
    factor, shares = table["factor"].to_numpy(), table["share_factor"].to_numpy()
    return np.asarray(rule_signal(table, node, factor=factor, share_factor=shares), dtype=bool)


def lines_of(table, spec) -> List[Dict[str, Any]]:
    """The indicator lines the rules read, each in the prices of its own day (contracts.IndicatorRow)."""
    factor, shares = table["factor"].to_numpy(), table["share_factor"].to_numpy()
    return rule_indicators(table, spec, factor=factor, share_factor=shares)
