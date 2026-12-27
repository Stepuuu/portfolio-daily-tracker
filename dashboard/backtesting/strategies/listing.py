"""Every strategy that can be tested, as the pages list it (LibraryItem of the pages contract): the preset methods, the examples that come with
the application, one's own files (library.py). Reads only; no file of a person is executed.

    items(last_runs)                     all of them; ``last_runs``: history.last_runs()
    params_of(preset=, strategy=)        the Params of one
    to_class, to_people                  the parameters of an example as its class holds them (0.95) and as they are shown (95 %)
    log_text(strategy, text)             a line of an example's log in words
"""
from __future__ import annotations

from typing import Any, Dict, List, Mapping, Optional

from backtesting.strategies import library
from core.texts import msg, recognised

_TYPES = {"int": "integer", "float": "number", "date": "date"}


def _param(key: str, label: str, unit: Optional[str], default: Any, low: Any, high: Any, step: Any, kind: str) -> Dict[str, Any]:
    return {"key": key, "label": label, "type": _TYPES[kind], "unit": None if kind == "date" else unit, "default": default, "min": low, "max": high,
            "step": step, "choices": None}


_DAYS = msg("日")
_ALL_IN = _param("position_pct", msg("每次用多少可用资金"), "%", 95, 5, 100, 5, "float")
#: The classes of strategies/examples: their files are part of the fingerprint of saved runs, so what people read stands here.
EXAMPLES: Dict[str, Dict[str, Any]] = {
    "sma_cross": {
        "name": msg("SMA金叉策略"), "summary": msg("短均线上穿长均线时买入，下穿时卖出。"),
        "params": [_param("fast_period", msg("短均线天数"), _DAYS, 10, 2, 250, 1, "int"), _param("slow_period", msg("长均线天数"), _DAYS, 30, 3, 500, 1, "int"),
                   _ALL_IN]},
    "rsi_mean_reversion": {
        "name": msg("RSI均值回归策略"), "summary": msg("价格在长期均线上方而 RSI 跌到低位时买入；RSI 到高位或亏到止损线时卖出。"),
        "params": [_param("rsi_period", msg("RSI 天数"), _DAYS, 14, 2, 120, 1, "int"), _param("rsi_oversold", msg("RSI 低于多少时买入"), msg("点"), 30, 1, 60, 1, "int"),
                   _param("rsi_overbought", msg("RSI 高于多少时卖出"), msg("点"), 70, 40, 99, 1, "int"),
                   _param("ma_filter_period", msg("长期均线天数"), _DAYS, 60, 2, 500, 1, "int"),
                   _param("stop_loss_pct", msg("亏损多少止损"), "%", 5, 1, 50, 0.5, "float"), _ALL_IN]},
    "dual_ma": {
        "name": msg("双均线ATR止损策略"), "summary": msg("短均线上穿长均线时买入，下穿时卖出；止损线跟着价格往上走，距离是波动幅度（ATR）的几倍。"),
        "params": [_param("short_period", msg("短均线天数"), _DAYS, 20, 2, 250, 1, "int"), _param("long_period", msg("长均线天数"), _DAYS, 60, 3, 500, 1, "int"),
                   _param("atr_period", msg("ATR 天数"), _DAYS, 14, 2, 120, 1, "int"),
                   _param("atr_multiplier", msg("止损线离价格几倍 ATR"), msg("倍"), 2.0, 0.5, 10, 0.5, "float"), {**_ALL_IN, "default": 90}]},
}
#: Another id of the same class.
SAME = {"rsi": "rsi_mean_reversion"}
#: What the classes write into their logs (first), and how it is shown. Their files stay as they are, see EXAMPLES.
LOGS = (
    ("初始化: fast={fast}, slow={slow}", msg("开始：短均线 {fast} 日，长均线 {slow} 日")),
    ("金叉买入 fast={fast} slow={slow}", msg("短均线 {fast} 上穿长均线 {slow}，买入")),
    ("死叉卖出 fast={fast} slow={slow}", msg("短均线 {fast} 下穿长均线 {slow}，卖出")),
    ("触发止损 entry={entry} close={close}", msg("收盘价 {close} 低于止损线（买入时 {entry}），卖出")),
    ("RSI超买平仓 RSI={rsi}", msg("RSI 到了 {rsi}，卖出")),
    ("RSI超卖买入 RSI={rsi} close={close}", msg("RSI 跌到 {rsi}，收盘价 {close}，买入")),
    ("ATR止损 stop={stop} close={close}", msg("收盘价 {close} 碰到止损线 {stop}，卖出")),
    ("均线死叉平仓 short={fast} long={slow}", msg("短均线 {fast} 下穿长均线 {slow}，卖出")),
    ("均线金叉买入 short={fast} long={slow} stop={stop}", msg("短均线 {fast} 在长均线 {slow} 上面，买入，止损线 {stop}")),
)


def _parts(strategy_id: Optional[str]) -> Dict[str, Dict[str, Any]]:
    """The parameters of an example that its class holds as a part of 1 and that people read in percent."""
    about = EXAMPLES.get(SAME.get(strategy_id, strategy_id))
    return {param["key"]: param for param in about["params"] if param["unit"] == "%"} if about is not None else {}


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def to_class(strategy_id: Optional[str], values: Mapping[str, Any]) -> Dict[str, Any]:
    """The parameters as the class takes them: 95 (%) is 0.95. A part of 1, as earlier versions sent and saved it, stays; the two cannot be
    mixed up, 1 % is the least of one and 50 % or 100 % the most of the other."""
    out, percents = dict(values), _parts(strategy_id)
    for key, param in percents.items():
        if _is_number(value := out.get(key)):
            if param["min"] <= value <= param["max"] and value > 1:
                out[key] = value / 100
            elif value == 1 and param["max"] < 100:              # a stop at 1 %, not at everything
                out[key] = 0.01
            elif not 0 < value <= param["max"] / 100:
                raise ValueError(msg("「{label}」应在 {low} 到 {high} 之间, 收到 {value}", label=param["label"], low=f"{param['min']}%", high=f"{param['max']}%",
                                     value=f"{value:g}"))
    return out


def to_people(strategy_id: Optional[str], values: Mapping[str, Any]) -> Dict[str, Any]:
    """The parameters of a class as the form has them: 0.95 is 95 (%)."""
    out = dict(values)
    for key in _parts(strategy_id):
        if _is_number(value := out.get(key)) and value <= 1:
            shown = round(float(value) * 100, 6)
            out[key] = int(shown) if shown.is_integer() else shown
    return out


def log_text(strategy_id: Optional[str], text: str) -> str:
    """A line that an example wrote into its log, as a sentence that can be translated; any other text as it is."""
    if SAME.get(strategy_id, strategy_id) not in EXAMPLES:
        return text
    for written, shown in LOGS:
        found = recognised(text, [written])
        if found is not text:
            return shown.format(**found.values)
    return text


def _presets() -> Mapping[str, Mapping[str, Any]]:
    from backtesting.service import load_presets          # the presets are optional
    return getattr(load_presets(), "PRESETS", {})


def _item(strategy_id: str, kind: str, about: Mapping[str, Any], params: List[Dict[str, Any]], last_run) -> Dict[str, Any]:
    return {"id": strategy_id, "kind": kind, "builtin": True, "name": about["name"], "summary": about["summary"], "params": params, "problem": None,
            "sha256": None, "updated_at": None, "versions": 0, "last_run": last_run}


def _preset_params(about: Mapping[str, Any]) -> List[Dict[str, Any]]:
    return [_param(**{name: param[name] for name in ("key", "label", "unit", "default", "step", "kind")}, low=param["min"], high=param["max"])
            for param in about["params"]]


def items(last_runs: Mapping[str, Mapping[str, Any]]) -> List[Dict[str, Any]]:
    """Presets, examples, own files. ``last_run`` of each: its newest saved run or None."""
    def newest(*names: str) -> Optional[Dict[str, Any]]:
        found = [last_runs[name] for name in names if name in last_runs]
        return dict(max(found, key=lambda run: run["created_at"] or "")) if found else None
    listed = [_item(key, "preset", about, _preset_params(about), newest(key)) for key, about in _presets().items()]
    listed += [_item(key, "code", about, [dict(param) for param in about["params"]], newest(key, *(other for other, own in SAME.items() if own == key)))
               for key, about in EXAMPLES.items()]
    return listed + [{**item, "last_run": newest(item["id"])} for item in library.open_library().items()]


def params_of(preset: Optional[str] = None, strategy: Optional[str] = None) -> Optional[List[Dict[str, Any]]]:
    """The Params of a preset, an example or an own file; None when there is no such one."""
    if preset is not None:
        about = _presets().get(preset)
        return None if about is None else _preset_params(about)
    about = EXAMPLES.get(SAME.get(strategy, strategy))
    if about is not None:
        return [dict(param) for param in about["params"]]
    return next((item["params"] for item in library.open_library().items() if item["id"] == strategy), None)
