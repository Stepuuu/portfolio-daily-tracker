"""The program checks itself: after an update of the backtester, once, in a process of its own beside the application.

    python -m backtesting.selfcheck [--keep]     run it now and print what came out; --keep: store it for GET /api/backtest/selfcheck
    stored()                                     SelfCheck of the pages contract: the last answer for this version. Nothing is run
    needed()                                     nothing is stored for the program as it is now
    await keep_up_to_date()                      what the application does in the background: runs it when it is needed

Three things are done, all on made-up prices, without a request:

    ledgers     accounts worked out by hand (golden_ledgers.json: dividends, splits, rights, halts, taxes, interest) are run and compared day by day
    referee     random written rules on random prices: a second program (analyzer/referee.py) works each account out again
    look_ahead  three strategies that look at tomorrow's prices must be found, an honest one must not be accused

The answer names the version and carries a fingerprint of the code, so that a changed program is checked again even when its version is the same."""
from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import logging
import os
import random
import sys
import tempfile
from dataclasses import replace
from datetime import datetime
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, Mapping, Optional, Tuple

from backtesting import storage
from backtesting.engine import ENGINE_VERSION
from core.texts import msg, texts_of, with_texts

logger = logging.getLogger(__name__)

LEDGERS = Path(__file__).with_name("golden_ledgers.json")
FILE = "selfcheck.json"
COMPARISONS = 40
SEEDS = (3, 11)                        # price series of the look-ahead part
CUTS = 6                               # days on each at which the future is exchanged
WAIT = 60.0                            # seconds after the start of the application: it answers its first pages before
LONGEST = 900.0
NEAR = 1.1e-6                          # the examples are written with six digits
TITLES = {"ledgers": msg("手算的例子"), "referee": msg("两套程序对账"), "look_ahead": msg("能不能抓到偷看明天的策略")}

_running = False


# ------------------------------------------------------------------ #
#  What is stored
# ------------------------------------------------------------------ #

def _path() -> Path:
    return storage.backtest_dir() / FILE


@lru_cache(maxsize=1)
def fingerprint() -> str:
    """Of every program and data file of this package that a result depends on, as they were when the application began."""
    here, found = Path(__file__).parent, hashlib.sha256()
    for path in sorted([*here.rglob("*.py"), *here.rglob("*.json")]):
        if "custom" not in path.relative_to(here).parts:                       # own strategies may lie there
            found.update(path.relative_to(here).as_posix().encode() + b"\0" + path.read_bytes() + b"\0")
    return found.hexdigest()


def _kept() -> Dict[str, Any]:
    if storage.demo_mode():
        return {}
    try:
        kept = json.loads(_path().read_text("utf-8"))
        return kept if isinstance(kept, dict) and isinstance(kept.get("answer"), dict) else {}
    except (OSError, ValueError):
        return {}


def needed() -> bool:
    return not storage.demo_mode() and _kept().get("code_sha256") != fingerprint()


def stored() -> Dict[str, Any]:
    """{engine_version, ran_at, status, items}. ``ran_at`` None: not run on this version yet; its items say whether it is running."""
    kept = _kept()
    if kept.get("code_sha256") == fingerprint():
        return with_texts(kept["answer"], kept.get("texts"))
    status, text = ("running", msg("正在核对，要一两分钟。")) if _running else ("unknown", msg("演示里不核对。") if storage.demo_mode() else msg("这个版本还没有核对过。"))
    return {"engine_version": ENGINE_VERSION, "ran_at": None, "status": status,
            "items": [{"id": name, "title": title, "status": status, "text": text} for name, title in TITLES.items()]}


def keep(answer: Mapping[str, Any]) -> None:
    path = _path()
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, name = tempfile.mkstemp(dir=path.parent, prefix=FILE, suffix=".tmp")
    with os.fdopen(handle, "w", encoding="utf-8") as out:
        json.dump({"code_sha256": fingerprint(), "answer": answer, "texts": texts_of(answer)}, out, ensure_ascii=False)
    os.replace(name, path)


# ------------------------------------------------------------------ #
#  Doing it
# ------------------------------------------------------------------ #

def run() -> Dict[str, Any]:
    """The answer, worked out now: about half a minute."""
    items = []
    for name, check in (("ledgers", _ledgers), ("referee", _referee), ("look_ahead", _look_ahead)):
        try:
            status, text = check()
        except Exception:                      # a crash is a finding: logged, and said in words
            logger.exception("[Backtest] the self-check %s failed", name)
            status, text = "bad", msg("核对到一半程序出错了。这个版本的回测结果先不要相信，详情见服务端日志。")
        items.append({"id": name, "title": TITLES[name], "status": status, "text": text})
    return {"engine_version": ENGINE_VERSION, "ran_at": datetime.now().astimezone().isoformat(timespec="seconds"),
            "status": "bad" if any(item["status"] == "bad" for item in items) else "ok", "items": items}


def _play(market, make, *, capital: float, config, start: str = "", warmup: int = 0, mode: str = "real", first_decision: str = "first_bar", **parameters):
    from backtesting.engine import BacktestEngine
    engine = BacktestEngine(capital, config, use_cache=False, loader=object(), first_decision=first_decision)
    engine.add_data(market.ticker, start, "", adjust=mode, market=market, warmup=warmup)
    engine.add_strategy(make, **parameters)
    return engine.run().record()


# -- accounts worked out by hand -------------------------------------- #

def _rates(fees: Mapping[str, float]):
    """Mainland fees at one rate each, for every day."""
    from backtesting.broker.fees import FeeSchedule
    parts = {name: {"sides": sides, "applies_to": ["stock"], "rows": [{"from": "1990-01-01", "rate": str(fees[name])}]}
             for name, sides in (("transfer_fee", ["buy", "sell"]), ("stamp_duty", ["sell"]))}
    return FeeSchedule({"version": "example", "markets": {"a_share": {"components": parts}}})


def example(case: Mapping[str, Any], fees: Mapping[str, float]) -> Tuple[Any, Dict[str, Any]]:
    """(market, record) of the engine on one of the examples."""
    import pandas as pd
    from backtesting.broker.simulated import BrokerConfig
    from backtesting.contracts import CorporateAction, InstrumentFacts, MarketData
    from backtesting.strategies.base import Strategy
    given = case["input"]
    bars = pd.DataFrame(list(given["bars"].values()), columns=["open", "high", "low", "close", "volume"], index=pd.DatetimeIndex(list(given["bars"])), dtype=float)
    market = MarketData.build(given["symbol"], bars, [CorporateAction(**action) for action in given["actions"]], sessions=given["sessions"],
                              tick=given["tick"], facts=InstrumentFacts(lot=given["lot"], lot_source="rule"))

    class Given(Strategy):
        name, parameters = "Given", {}

        def on_bar(self):
            for order in given["orders"]:
                if order["decided_on"] == str(self.data.current_bar.date)[:10]:
                    what = {"quantity": order["quantity"], "price": order["level"] or 0.0, "order_type": order["type"]}
                    self.buy(**what, stop_pct=order["stop_pct"]) if order["side"] == "buy" else self.sell(**what)
    config = BrokerConfig(commission_buy=0.0, commission_sell=0.0, min_commission=0.0, fee_schedule=_rates(fees),
                          **{name: given[name] for name in ("slippage_pct", "cash_rate", "dividend_tax", "rights", "reinvest_dividends")})
    return market, _play(market, Given, capital=given["capital"], config=config)


def difference(case: Mapping[str, Any], record: Mapping[str, Any]) -> Optional[str]:
    """The first day on which the account of a run is not the one of the example, or None."""
    expected, symbol = case["expected"], case["input"]["symbol"]
    if [row["date"] for row in expected["equity"]] != record["dates"]:
        return record["dates"][0] if record["dates"] else ""
    for row, wanted in zip(record["equity"], expected["equity"]):
        if row["shares"].get(symbol, 0) != wanted["shares"] or any(abs(row[name] - wanted[name]) > NEAR for name in ("cash", "receivable", "total")):
            return row["date"]
    made = [(fill["date"], fill["side"], fill["quantity"], round(fill["price"], 6)) for fill in record["fills"] if fill["phase"] != "end"]
    wanted = [(fill["date"], fill["side"], fill["quantity"], round(fill["price"], 6)) for fill in expected["fills"]]
    return None if made == wanted else next((one[0] for one, other in zip(made + wanted, wanted + made) if one != other), "")


def _ledgers() -> Tuple[str, str]:
    data = json.loads(LEDGERS.read_text("utf-8"))
    wrong = []
    for case in data["ledgers"]:
        _, record = example(case, data["fees"][case["input"]["fees"]])
        day = difference(case, record)
        if day is not None:
            wrong.append(msg("{example}（{day}）", example=case["id"], day=day))
    if wrong:
        return "bad", msg("{count} 个手算的例子里有 {wrong} 个算得不一样：{names}。这个版本的回测结果先不要相信。", count=len(data["ledgers"]), wrong=len(wrong),
                          names=msg("、").join(wrong[:3]))
    return "ok", msg("{count} 个手算的账户（分红、送转、配股、停牌、股息税、利息）逐日比较，股数和金额完全一样。", count=len(data["ledgers"]))


# -- a second program --------------------------------------------------- #

def _walk(dice: random.Random, ticker: str, days: int, *, limit: Optional[float], halts: float, events: int):
    """Prices of a stock that never was, on the ticks of its exchange and inside the daily limit, with a few halts and events."""
    import pandas as pd
    from backtesting.broker.market_rules import tick_size
    from backtesting.contracts import CorporateAction, MarketData
    tick = lambda day, near: tick_size(ticker, day, near)                        # noqa: E731
    sessions = [str(day.date()) for day in pd.bdate_range("2021-01-04", periods=days)]
    changes = {sessions[at] for at in dice.sample(range(days // 5, days - 5), events)}
    price, bars, actions = dice.uniform(15, 60), {}, []
    for at, day in enumerate(sessions):
        if day in changes:
            actions.append(CorporateAction(day, cash=round(price * dice.choice([0, 0.005, 0.02]), 3) or 0.1, share_ratio=dice.choice([0, 0, 0.3, 1.0]),
                                           rights_ratio=dice.choice([0, 0, 0, 0.2]), rights_price=round(price * 0.7, 2),
                                           pay_date=dice.choice([None, sessions[min(at + 4, days - 1)]])))
            if not limit and dice.random() < 0.3:             # a spin-off, on a day that moves the price by itself
                worth, part = round(price * dice.uniform(0.02, 0.6), 3), dice.uniform(0.02, 0.6)
                paid = actions.pop()
                actions.append(replace(paid, cash=round(paid.cash + worth, 3), spun=worth, spun_part=round(part, 6)))
            price *= actions[-1].price_factor(price)
        if at and dice.random() < halts:
            continue
        low, high = (price * (1 - limit * 0.95), price * (1 + limit * 0.95)) if limit else (0.01, 1e9)
        inside = lambda value: _on_tick(min(max(value, low), high), tick(day, value))                        # noqa: E731
        opened = inside(price * (1 + dice.gauss(0.0004, 0.008)))
        close = inside(opened * (1 + dice.gauss(0, 0.018)))
        top, bottom = (inside(end * (1 + sign * abs(dice.gauss(0, 0.006)))) for end, sign in ((max(opened, close), 1), (min(opened, close), -1)))
        bars[day] = [opened, max(top, opened, close), min(bottom, opened, close), close, float(dice.choice([30, 400, 9000, 80000]) * 1000)]
        price = close
    frame = pd.DataFrame(list(bars.values()), columns=["open", "high", "low", "close", "volume"], index=pd.DatetimeIndex(list(bars)), dtype=float)
    return MarketData.build(ticker, frame, actions, sessions=sessions, tick=tick)


def _on_tick(price: float, tick: float) -> float:
    return round(round(price / tick) * tick, 4)


def _rule(dice: random.Random) -> Dict[str, Any]:
    if dice.random() < 0.15:                             # always holding: what every method is compared with
        return {"version": 2, "entry": {"rule": "always"}, "exits": [], "position_pct": 100}
    close, some = {"indicator": "close"}, lambda values, share: dice.choice(values) if dice.random() < share else None       # noqa: E731
    days = dice.randint(3, 40)
    line = lambda name: {"indicator": name, "period": days}                                                                 # noqa: E731
    pairs = [(close, ">", "<", line("sma")), (close, "cross_above", "cross_below", line("ema")), (close, ">", "<", {"indicator": "boll_mid", "args": {"period": days, "width": 2}}),
             (close, ">", "<", line("highest_close")), ({"indicator": "rsi", "period": 14}, "<", ">", dice.randint(35, 60)),
             ({"indicator": "macd_dif", "args": {"fast": 6, "slow": 15, "signal": 5}}, "cross_above", "cross_below", {"indicator": "macd_dea", "args": {"fast": 6, "slow": 15, "signal": 5}})]
    left, enters, leaves, right = dice.choice(pairs)
    more = {"rule": "compare", "left": {"indicator": "volume"}, "op": ">", "right": {"indicator": "volume_sma", "period": 10, "times": dice.choice([0.5, 1.2])}}
    entry = {"rule": "compare", "left": left, "op": enters, "right": right}
    return {"version": 2, "entry": {"all": [entry, more]} if dice.random() < 0.3 else entry, "exits": [{"rule": "compare", "left": left, "op": leaves, "right": right}],
            "position_pct": dice.choice([100, 100, 60]), "stop_pct": some([4, 8], 0.4), "target_pct": some([8, 15], 0.3), "trailing_pct": some([5, 9], 0.3),
            "max_hold_days": some([3, 12], 0.3), "cooldown_days": some([2, 5], 0.3)}


def comparison(seed: int, model: Optional[str] = None):
    """(market, record, report of the referee) of one random run. ``model``: how it pays for its orders; every second run by their size."""
    from backtesting.analyzer import referee
    from backtesting.broker.simulated import BrokerConfig
    from backtesting.strategies.rules import RuleStrategy
    dice = random.Random(f"selfcheck:{seed}")
    ticker, limit = dice.choice([("SHA:600000", 0.10), ("SHA:600000", 0.10), ("SHE:300100", 0.20), ("HKG:00005", None), ("US:TEST", None)])
    market = _walk(dice, ticker, dice.randint(150, 320), limit=limit, halts=0.02, events=dice.randint(0, 4))
    spec, mode = _rule(dice), dice.choice(["real", "real", "real", "qfq"])
    config = BrokerConfig(slippage_pct=dice.choice([0.0, 0.0005]), cash_rate=dice.choice([0.0, "market"]) if mode == "real" else 0.0,
                          dividend_tax=dice.choice(["rule", "none"]), reinvest_dividends=dice.random() < 0.2, rights=dice.choice(["subscribe", "skip"]))
    capital, config.cost_model = dice.choice([50_000.0, 1_000_000.0]), model or ("size" if seed % 2 else "fixed")
    if config.cost_model == "size":
        capital, config.cost_times = capital * dice.choice([1, 1, 10]), dice.choice([1.0, 1.0, 0.5, 2.0])
    record = _play(market, RuleStrategy, capital=capital, config=config, start=str(market.raw.index[40].date()), warmup=40,
                   mode=mode, first_decision="before_start", spec=spec)
    return market, record, referee.check(record, market)


def _referee() -> Tuple[str, str]:
    fills, wrong = 0, []
    for seed in range(COMPARISONS):
        _, record, report = comparison(seed)
        fills += sum(fill["phase"] != "end" for fill in record["fills"])
        if not report.ok:
            wrong.append(seed)
            logger.error("[Backtest] self-check: run %s differs: %s", seed, report.problems[:2])
    if wrong:
        return "bad", msg("{count} 组随机行情里有 {wrong} 组，两套程序算出的账户不一样。这个版本的回测结果先不要相信，详情见服务端日志。", count=COMPARISONS, wrong=len(wrong))
    return "ok", msg("{count} 组随机行情，{fills} 笔成交，由另一套独立写的程序逐笔重算，两套程序的账户每天都一致。", count=COMPARISONS, fills=f"{fills:,}")


# -- strategies that look at tomorrow ------------------------------------ #

def _peeking(market, kind: str):
    """A strategy that was given all the prices, as code could get at them if nothing kept it from that."""
    from backtesting.strategies.base import Strategy
    closes, lows = (market.raw["close"] * market.factors).tolist(), market.raw["low"].tolist()
    place = {str(day.date()): at for at, day in enumerate(market.raw.index)}
    average = sum(closes) / len(closes)

    class Given(Strategy):
        name, parameters = kind, {}

        def on_init(self):
            self.since = 0

        def on_bar(self):
            at = place[str(self.data.current_bar.date)[:10]]
            held, next_close = self.get_position(), closes[at + 1] if at + 1 < len(closes) else float("nan")
            self.since = self.since + 1 if held and held.quantity > 0 else 0
            if self.since:
                if self.since >= 3 if kind != "average" else closes[at] > average:
                    self.close_position()
            elif self.has_pending_order():
                return
            elif kind == "tomorrow" and next_close > closes[at] or kind == "average" and closes[at] < average \
                    or kind == "honest" and closes[at] > sum(closes[max(at - 9, 0):at + 1]) / min(at + 1, 10):
                self.buy(quantity=100)
            elif kind == "low":
                self.buy(quantity=100, price=round(lows[min(at + 1, len(lows) - 1)], 2), order_type="limit")
    return Given


def seen_peeking(kind: str, seed: int) -> bool:
    """Whether exchanging the future changes what the strategy ordered before."""
    from backtesting.analyzer import lookahead
    from backtesting.broker.simulated import BrokerConfig
    market = _walk(random.Random(f"peek:{seed}"), "US:TEST", 160, limit=None, halts=0.0, events=1)
    play = lambda data: _play(data, _peeking(data, kind), capital=100_000.0, config=BrokerConfig(slippage_pct=0.0))         # noqa: E731
    record = play(market)
    return any(lookahead.compare_orders(record, play(other), day) for day in lookahead.choose_cuts(record, market.sessions, seed, CUTS)
               for other in (lookahead.replace_future(market, day, seed), lookahead.remove_future(market, day)))


def _look_ahead() -> Tuple[str, str]:
    missed = [kind for kind in ("tomorrow", "low", "average") if not all(seen_peeking(kind, seed) for seed in SEEDS)]
    accused = any(seen_peeking("honest", seed) for seed in SEEDS)
    if missed:
        return "bad", msg("3 个偷看明天价格的策略里有 {count} 个没有被认出来。结果里“没有偷看未来”这一项先不要相信。", count=len(missed))
    if accused:
        return "bad", msg("一个老实的策略被错当成偷看明天。结果里“没有偷看未来”这一项先不要相信。")
    return "ok", msg("3 个故意偷看明天价格的策略都被认出来了，老实的策略没有被冤枉。")


# ------------------------------------------------------------------ #
#  In the background
# ------------------------------------------------------------------ #

async def keep_up_to_date(wait: float = WAIT) -> None:
    """Run it in another process when nothing is stored for the program as it is now. Never raises; cancelling it stops the process."""
    global _running
    try:
        await asyncio.sleep(wait)
        if not await asyncio.to_thread(needed):
            return
        dashboard = str(Path(__file__).resolve().parents[1])
        environment = {**os.environ, "PYTHONPATH": os.pathsep.join([dashboard, os.environ.get("PYTHONPATH", "")]).rstrip(os.pathsep),
                       **{name: "1" for name in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS")}}
        child = await asyncio.create_subprocess_exec(sys.executable, "-m", "backtesting.selfcheck", "--keep", cwd=dashboard, env=environment,
                                                     stdin=asyncio.subprocess.DEVNULL, stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.PIPE)
        _running = True
        try:
            _, said = await asyncio.wait_for(child.communicate(), LONGEST)
            logger.log(logging.ERROR if child.returncode else logging.INFO, "[Backtest] self-check of version %s ended with %s %s", ENGINE_VERSION,
                       child.returncode, said.decode("utf-8", "replace")[-2000:] if child.returncode else "")
        finally:
            _running = False
            if child.returncode is None:
                child.kill()
                await child.wait()
    except asyncio.CancelledError:
        raise
    except Exception:
        logger.exception("[Backtest] the self-check could not be run")


def main() -> int:
    given = argparse.ArgumentParser(description="Check the backtester with examples, a second program and strategies that cheat.")
    given.add_argument("--keep", action="store_true", help="store the answer where the application shows it")
    asked = given.parse_args()
    if hasattr(os, "nice"):
        os.nice(10)
    answer = run()
    if asked.keep:
        keep(answer)
    print(json.dumps(answer, ensure_ascii=False, indent=1))
    return 1 if answer["status"] == "bad" else 0


if __name__ == "__main__":
    sys.exit(main())
