#!/usr/bin/env python3
"""Generate the large fictional portfolio offline, in a NEW directory only.

``create_demo.py`` makes a small, tidy portfolio: two holdings, a profit, no debt. This one is large and
untidy on purpose, so that pages are looked at with many rows and with old or odd records before a release:

* two accounts, one of them with a negative US dollar balance; long names; listings sold out along the way;
* a long ``history.csv``: a few rows dated on Saturdays (two of them without the Friday before), one mainland
  session missing, a few stored flows that do not match the change of the contributed capital, a few rows with
  a twelfth field;
* daily snapshots for the later part of it. The older ones have the older format (no currency balances, no
  estimate marks, a time without an offset), one listing is spelled with the wrong exchange in the oldest ones,
  and some recent ones rest on estimated prices or rates;
* a ledger of three months that starts long after the history, with events from several sources: trades,
  buy-backs after a sale, a 1:2 split, dividends, fund valuations, a corrected entry, one entry booked after its
  day's snapshot;
* a standing rule for four stocks of one account over these three months: sales in time, too early, late and
  not done (``core.my_rule.demo.seed_tour``);
* unread notifications, and scripted quotes for everything held or sold. One sold listing is suspended.

There are no plans, rules, watched tickers or notes. Everything is invented: names, codes (none can exist on
its exchange), prices, amounts. The same ``--today`` always gives the same portfolio, apart from the random
identifiers the ledger gives its previews. The existing demo and its tests do not use this script.

    python3 engine/scripts/create_large_demo.py --output /tmp/portfolio-large --today 2026-12-23
"""
import argparse
from collections import namedtuple
from contextlib import contextmanager
from datetime import date, datetime, time, timedelta
from decimal import ROUND_HALF_UP, Decimal
import json
import math
from pathlib import Path
import random

import ledger_bridge  # noqa: F401  (puts the dashboard package on sys.path)
from portfolio_accounting import SHANGHAI_ZONE, atomic_json_dump
from portfolio_snapshot import HISTORY_HEADER, calculate_snapshot, history_row

from core import desk_store
from core.demo_seed import _portfolio, _settle, seed_briefs, seed_evening
from core.demo_words import LANGUAGES, NOTE, words
from core.facts import demo as company_events
from core.ledger import Ledger, holdings_of, normalize, opening_events, replay
from core.market.calendar import CN, SessionClock, snapshot_session
from core.market.instruments import parse
from core.market.sources_fake import FILE_NAME
from core.my_rule import demo as my_rule_demo
from core.routines import briefs

MARKER, LARGE_FORMAT = "demo.json", 1
LONG, SWING = "长持账户", "波段账户"
NO_QUOTE, MISTAKE, FUND_NOTE = "停牌，没有报价", "演示数据：价格录错，冲销", "按基金净值更新"
SEED = "large-demo-1"

# Counted in mainland trading days back from ``today`` (1 is the last one before it).
ROWS = 340
SATURDAY_AFTER = (2, 8, 13, 19, 27, 38, 51)      # the n-th last Friday that is a trading day gets a Saturday row
WITHOUT_FRIDAY = (8, 27)                         # ... and these have no row on the Friday itself
MISSING_DAY = 30                                 # a mainland session without a row or a snapshot
TRADING_DAYS = ROWS - len(SATURDAY_AFTER) + len(WITHOUT_FRIDAY) + 1
SNAPSHOT_DAYS = 192                              # daily snapshots start here
OLD_FORMAT_BEFORE = 70                           # older snapshots have the older format
MISSPELLED_BEFORE = 120                          # older snapshots spell one listing with the wrong exchange
LEDGER_DAY = 65                                  # the ledger opens three months before ``today``
RULE_DAY = 62                                    # ... and the standing rule begins
WEEKLY_FUND_BEFORE = 25                          # until then the fund is valued every Friday
MISSPELLED = {"SHE:LX3002": "SHA:LX3002"}
SPLIT_DAY, SPLIT_TICKER, SPLIT_RATIO = 12, "SHE:LX3003", 2
TWELFTH_FIELD = (287, 154, 71)
# Stored flow minus the change of the contributed capital, on days with a purchase the flow was taken from.
WRONG_FLOWS = {268: "-350000", 204: "-900000", 131: "400000", 78: "-300000", 50: "-700000"}
NOT_TRADED = {57: "SHE:LX3002", 48: "HKG:HX0903", 39: "SHA:LX6102", 33: "HKG:HX0902", 14: "SHE:LX3001", 6: "HKG:HX0903"}
STALE_RATE = {44: "HKD", 21: "USD", 5: "USD"}

Stock = namedtuple("Stock", "name places start end volatility lot")
# Codes are letters and digits no exchange uses. Prices are the ones after the split.
STOCKS = {
    "SHA:LX6101": Stock("示例霁川精密装备制造", 2, 48.2, 36.2, .017, 100),
    "SHA:LX6102": Stock("示例澄屿新能源材料科技", 2, 23.5, 13.85, .021, 100),
    "SHA:LX6103": Stock("示例远泊港口物流集团", 2, 9.87, 11.24, .011, 100),
    "SHA:LX5101": Stock("示例红利低波动交易型开放式指数基金", 3, 1.284, 1.327, .008, 100),
    "SHE:LX3001": Stock("示例朔岚智能传感", 2, 86.0, 97.5, .024, 100),
    "SHE:LX3002": Stock("示例青砚生物医药研究开发", 2, 31.2, 21.7, .020, 100),
    "SHE:LX3003": Stock("示例云台半导体设备与材料股份", 2, 60.4, 48.6, .025, 100),
    "HKG:HX0901": Stock("示例南汀互动娱乐-W", 1, 312.0, 248.6, .020, 100),
    "HKG:HX0902": Stock("示例屿光生命科学控股", 2, 6.42, 4.06, .026, 500),
    "HKG:HX0903": Stock("示例长汀国际金融租赁", 3, 0.862, 0.795, .015, 2000),
    "NASDAQ:SAMPLHAL": Stock("Sample Halcyon Grid Systems Class A", 2, 142.0, 117.8, .023, 1),
    "NYSE:SAMPLPAC": Stock("Sample Pacific Ridge Energy Partners", 2, 71.2, 83.4, .016, 1),
    "NYSE:SAMPLE.B": Stock("Sample Meridian Holdings Class B", 2, 212.0, 229.6, .012, 1),
    # sold out along the way
    "NASDAQ:SAMPLORB": Stock("Sample Orbital Foundry Holdings", 2, 38.4, 27.9, .030, 1),
    "SHA:LX6104": Stock("示例岚桥家居用品", 2, 27.3, 22.1, .017, 100),
    "SHA:LX6105": Stock("示例鹭洲航空设备", 2, 41.6, 50.2, .020, 100),
    "SHA:LX6106": Stock("示例砺石建材", 2, 14.8, 9.35, .018, 100),
    "SHE:LX3004": Stock("示例沐野食品饮料", 2, 64.1, 52.8, .014, 100),
    "SHE:LX3005": Stock("示例栖梧软件服务", 2, 33.9, 44.7, .026, 100),
    "HKG:HX0904": Stock("示例汀洲汽车-S", 2, 58.2, 41.35, .025, 100),
    "HKG:HX0905": Stock("示例望潮消费品控股", 2, 17.6, 19.9, .016, 200),
    "NASDAQ:SAMPLVEC": Stock("Sample Vector Robotics", 2, 54.5, 88.2, .032, 1),
    "NASDAQ:SAMPLNIM": Stock("Sample Nimbus Biosciences", 2, 24.8, 11.6, .035, 1),
    "NYSE:SAMPLTER": Stock("Sample Terrace Retail Group", 2, 46.3, 35.2, .019, 1),
}
SUSPENDED = "SHA:LX6106"                         # no usable quote
FX = {"USD": (7.162, 7.046), "HKD": (0.9184, 0.9052)}

# What both accounts held at the start: cash by currency, fund, contributed capital, {ticker: native amount}.
START = {
    LONG: ({"CNY": "640000", "HKD": "100000"}, "1500000", "5000000",
           {"SHA:LX6101": 480000, "SHA:LX6103": 300000, "SHA:LX5101": 510000, "HKG:HX0901": 620000,
            "SHA:LX6104": 330000, "SHE:LX3004": 320000, "SHA:LX6105": 250000}),
    SWING: ({"CNY": "200000", "USD": "10000"}, "0", "1000000",
            {"SHE:LX3001": 260000, "NASDAQ:SAMPLVEC": 40000, "NASDAQ:SAMPLNIM": 25000}),
}

# Before the ledger: (days back, account, kind, ...). ``buy`` takes a native amount, ``sell`` the share of the
# holding, ``rebuy`` the share of what was last sold, ``fx`` an amount and the currency bought. Oldest first.
BEFORE = [
    (290, LONG, "buy", "SHA:LX6102", 300000), (281, LONG, "deposit", 1500000), (279, LONG, "buy", "SHA:LX6106", 280000),
    (276, LONG, "fx", 900000, "HKD"), (274, LONG, "buy", "HKG:HX0902", 500000), (268, LONG, "buy", "SHE:LX3002", 350000),
    (262, LONG, "buy", "SHA:LX6101", 200000), (255, SWING, "buy", "SHE:LX3005", 150000),
    (240, LONG, "sell", "SHA:LX6105", 1), (236, SWING, "deposit", 800000), (235, SWING, "fx", 500000, "USD"),
    (233, SWING, "buy", "NASDAQ:SAMPLHAL", 55000), (228, SWING, "buy", "NASDAQ:SAMPLORB", 30000),
    (215, SWING, "sell", "NASDAQ:SAMPLNIM", 1), (205, LONG, "deposit", 2000000), (204, LONG, "buy", "SHE:LX3003", 900000),
    (202, LONG, "fund_buy", 400000), (199, LONG, "buy", "HKG:HX0904", 450000), (188, LONG, "buy", "SHA:LX6103", 150000),
    (185, SWING, "fx", 250000, "HKD"), (183, SWING, "buy", "HKG:HX0905", 260000), (176, LONG, "sell", "SHA:LX6104", .5),
    (171, SWING, "deposit", 1200000), (170, SWING, "fx", 900000, "USD"), (168, SWING, "buy", "NYSE:SAMPLPAC", 60000),
    (166, SWING, "buy", "NYSE:SAMPLTER", 35000), (160, LONG, "sell", "SHA:LX6104", 1), (155, LONG, "fx", 600000, "HKD"),
    (152, LONG, "buy", "HKG:HX0901", 400000), (148, SWING, "sell", "NASDAQ:SAMPLVEC", 1),
    (141, SWING, "buy", "NYSE:SAMPLE.B", 105000), (133, LONG, "deposit", 1200000), (131, LONG, "buy", "SHA:LX6102", 700000),
    (129, LONG, "fx", 500000, "HKD"), (128, LONG, "buy", "HKG:HX0903", 500000), (122, LONG, "sell", "SHA:LX6106", 1),
    (118, SWING, "withdrawal", 300000), (112, SWING, "sell", "SHE:LX3005", 1), (107, SWING, "buy", "NASDAQ:SAMPLHAL", 110000),
    (101, LONG, "sell", "SHE:LX3004", .5), (95, LONG, "rebuy", "SHE:LX3004", .6), (92, SWING, "sell", "HKG:HX0905", 1),
    (88, SWING, "deposit", 300000), (87, SWING, "fx", 220000, "HKD"), (86, SWING, "buy", "HKG:HX0901", 380000),
    (83, SWING, "buy", "NASDAQ:SAMPLORB", 60000), (78, LONG, "buy", "SHE:LX3002", 300000),
    (74, SWING, "sell", "NYSE:SAMPLTER", 1), (69, LONG, "sell", "HKG:HX0904", 1), (66, SWING, "sell", "NYSE:SAMPLPAC", .4),
]

CARD, MANUAL, FILE = "feishu-card", "manual", "csv-fills"
# In the ledger: (days back, source, account, kind, ..., note). ``late`` is booked after that day's snapshot.
AFTER = [
    (60, MANUAL, SWING, "rebuy", "NYSE:SAMPLPAC", 1, "买回"), (55, CARD, LONG, "buy", "SHE:LX3003", 350000, "加仓"),
    (52, MANUAL, LONG, "deposit", 700000, "追加资金"), (50, CARD, LONG, "buy", "SHA:LX6101", 700000, "加仓"),
    (45, FILE, SWING, "buy", "SHE:LX3001", 250000, "加仓"), (41, MANUAL, SWING, "buy", "NYSE:SAMPLE.B", 50000, "加仓"),
    (36, CARD, LONG, "sell", "SHA:LX5101", .25, "减仓"), (31, CARD, LONG, "buy", "HKG:HX0902", 380000, "回落后加仓"),
    (28, MANUAL, SWING, "buy", "NASDAQ:SAMPLHAL", 70000, "加仓"),
    (24, MANUAL, SWING, "sell", "NASDAQ:SAMPLHAL", .3, "降低杠杆"), (24, CARD, LONG, "sell", "SHA:LX5101", .1, "腾出现金"),
    (23, CARD, LONG, "dividend", "SHA:LX6103", "0.12", "每股分红"), (23, CARD, LONG, "late", "SHE:LX3002", 80000, "收盘后补记的买入"),
    (22, CARD, LONG, "sell", "SHE:LX3004", .5, "分批卖出"), (22, MANUAL, LONG, "fund_value", "1.0006", "按基金净值更新"),
    (21, CARD, SWING, "rebuy", "NASDAQ:SAMPLHAL", 1, "回落后买回"), (21, MANUAL, SWING, "fee", "USD", "412.65", "融资利息"),
    (20, CARD, LONG, "sell", "SHE:LX3004", 1, "全部卖出"), (20, FILE, SWING, "sell", "SHE:LX3001", .2, "冲高减仓"),
    (19, FILE, SWING, "rebuy", "SHE:LX3001", 1, "买回"), (19, MANUAL, LONG, "fee", "CNY", "36", "账户服务费"),
    (18, MANUAL, LONG, "deposit", 200000, "追加资金"), (18, CARD, LONG, "buy", "HKG:HX0901", 160000, "回落后加仓"),
    (17, CARD, LONG, "fund_buy", 150000, "申购"), (17, MANUAL, LONG, "fund_value", "0.9994", "按基金净值更新"),
    (16, CARD, SWING, "sell", "HKG:HX0901", .5, "减仓"), (16, FILE, SWING, "sell", "NASDAQ:SAMPLORB", .5, "止损一半"),
    (15, CARD, SWING, "rebuy", "HKG:HX0901", .6, "买回一部分"), (15, MANUAL, SWING, "dividend", "NYSE:SAMPLPAC", "0.61", "每股分红"),
    (14, CARD, LONG, "sell", "SHA:LX6101", .2, "减仓"), (14, MANUAL, LONG, "interest", "CNY", "148.73", "逆回购利息"),
    (13, CARD, LONG, "rebuy", "SHA:LX6101", .5, "买回一半"), (13, MANUAL, LONG, "mistake", "SHA:LX6102", 60000, "价格录错"),
    (12, MANUAL, LONG, "split", SPLIT_TICKER, SPLIT_RATIO, "每 10 股转增 10 股"), (12, MANUAL, LONG, "correction", "更正价格"),
    (12, MANUAL, LONG, "fund_value", "1.0011", "按基金净值更新"), (11, FILE, SWING, "sell", "NASDAQ:SAMPLORB", 1, "全部卖出"),
    (11, CARD, LONG, "dividend", "HKG:HX0902", "0.05", "每股分红"), (10, CARD, LONG, "buy", SPLIT_TICKER, 100000, "加仓"),
    (10, CARD, SWING, "buy", "NYSE:SAMPLE.B", 18000, "加仓"), (9, MANUAL, SWING, "withdrawal", 50000, "转出"),
    (9, FILE, LONG, "sell", "SHE:LX3002", .15, "减仓"), (8, MANUAL, LONG, "transfer", 100000, "调拨到另一账户"),
    (8, MANUAL, SWING, "fx", 100000, "USD", "换汇还融资"), (7, MANUAL, LONG, "fund_value", "1.0004", "按基金净值更新"),
    (7, CARD, LONG, "fund_sell", 80000, "赎回"), (7, CARD, SWING, "sell", "SHE:LX3001", .3, "冲高减仓"),
    (6, CARD, SWING, "rebuy", "SHE:LX3001", 1, "买回"), (6, FILE, LONG, "rebuy", "SHE:LX3002", .5, "买回一半"),
    (5, CARD, LONG, "sell", "HKG:HX0903", .25, "减仓"), (5, MANUAL, LONG, "dividend", "SHA:LX5101", "0.018", "每份分红"),
    (4, CARD, LONG, "rebuy", "HKG:HX0903", 1, "买回"), (4, FILE, SWING, "sell", "NYSE:SAMPLPAC", .2, "减仓"),
    (4, FILE, LONG, "sell", "SHA:LX6103", .1, "减仓"), (3, CARD, LONG, "sell", "SHA:LX6102", .15, "减仓"),
    (3, MANUAL, LONG, "interest", "CNY", "163.08", "逆回购利息"), (3, CARD, LONG, "rebuy", "SHA:LX6103", 1, "买回"),
    (2, CARD, SWING, "buy", "NYSE:SAMPLPAC", 10000, "加仓"), (2, MANUAL, SWING, "fee", "USD", "386.20", "融资利息"),
    (2, MANUAL, LONG, "fund_value", "1.0007", "按基金净值更新"), (1, CARD, LONG, "buy", "SHA:LX6103", 60000, "加仓"),
    (1, FILE, LONG, "sell", SPLIT_TICKER, .1, "减仓"), (1, MANUAL, LONG, "fee", "CNY", "36", "账户服务费"),
]


def _round(value, places):
    return Decimal(repr(value)).quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP)


def _text(value):
    text = format(value, "f")
    return text.rstrip("0").rstrip(".") if "." in text else text


def _at(day, hour, minute=0, second=0):
    return datetime.combine(day, time(hour, minute, second), tzinfo=SHANGHAI_ZONE)


def _bridge(seed, count, start, end, volatility, shared=None):
    """``count`` levels from ``start`` to ``end`` (both exact): a seeded walk, bent to arrive."""
    rng = random.Random(f"{SEED}:{seed}")
    walk = [0.0]
    for step in range(1, count):
        walk.append(walk[-1] + rng.gauss(0, volatility) + (shared[step] if shared else 0.0))
    slope = (math.log(end / start) - walk[-1]) / (count - 1)
    return [start * math.exp(level + slope * step) for step, level in enumerate(walk)]


class TooEarly(ValueError):
    """There are not enough trading days before the day the demo is made for."""


class Market:
    """The invented calendar days, prices and rates of one demo."""

    def __init__(self, today):
        self.clock = SessionClock()
        days, day = [], today
        try:
            while len(days) < TRADING_DAYS:
                day = self.clock.previous_trading_day(CN, day)
                days.append(day)
        except OverflowError:
            raise TooEarly(today) from None
        self.today, self.back = today, days                 # back[0] is the last trading day before today
        fridays = [day for day in days if day.weekday() == 4]
        chosen = {index: fridays[index] for index in SATURDAY_AFTER}
        self.saturday = {friday: friday + timedelta(days=1) for friday in chosen.values()}
        self.no_row = {chosen[index] for index in WITHOUT_FRIDAY} | {self.day(MISSING_DAY)}
        self.sessions = {market: self._sessions(market) for market in ("CN", "HK", "US")}
        shared = {}
        for market, sessions in self.sessions.items():
            rng = random.Random(f"{SEED}:market:{market}")
            shared[market] = [rng.gauss(0, .0095) for _ in sessions]
        self.paths = {}
        for ticker, stock in STOCKS.items():
            market = parse(ticker).market
            sessions = self.sessions[market]
            levels = _bridge(ticker, len(sessions), stock.start, stock.end, stock.volatility, shared[market])
            self.paths[ticker] = {session: _round(level, stock.places) for session, level in zip(sessions, levels)}
        split = self.paths[SPLIT_TICKER]
        for session in split:
            if session < self.day(SPLIT_DAY):
                split[session] *= SPLIT_RATIO
        for wrong, right in ((old, new) for new, old in MISSPELLED.items()):
            self.paths[wrong] = self.paths[right]
        ordered = list(reversed(days))
        self.rates = {currency: dict(zip(ordered, (_round(level, 4) for level in _bridge(currency, len(ordered), *ends, .0012))))
                      for currency, ends in FX.items()}

    def day(self, back):
        return self.back[back - 1]

    def session(self, ticker, day):
        """The session whose close a snapshot of ``day`` books."""
        return snapshot_session(self.clock, parse(ticker).market, day.isoformat())

    def close(self, ticker, day):
        return self.paths[ticker][self.session(ticker, day)]

    def rate(self, currency, day):
        if currency == "CNY":
            return Decimal(1)
        return self.rates[currency][day - timedelta(days=max(day.weekday() - 4, 0))]

    def _sessions(self, market):
        """The market's sessions up to the quotes': the one ``today`` shows in the afternoon. That is one more than the
        last snapshot books, more after a holiday only the mainland had, and none on a weekend."""
        day = snapshot_session(self.clock, market, self.back[-1].isoformat())
        last = self.clock.session_of(market, _at(self.today, 16, 45))
        days = [day]
        while day < last:
            day += timedelta(days=1)
            if self.clock.is_trading_day(market, day):
                days.append(day)
        return days


class Memory:
    """The years before the ledger: the same accounting (``core.ledger.replay``), not written anywhere."""

    def __init__(self):
        self.events = []

    def add(self, event, moment=None):
        self.events.append({**normalize({**event, "external_id": f"before:{len(self.events)}"}), "_sequence": len(self.events) + 1})
        return self.events[-1]["id"]

    def accounts(self):
        return replay(self.events)["accounts"]


class Booked:
    """The confirmed ledger: every event is previewed and confirmed on its own, at its own time."""

    def __init__(self, directory):
        self.ledger = Ledger(directory / "ledger.sqlite3")
        self.count = 0

    def add(self, event, moment):
        self.count += 1
        event = {"external_id": f"demo-large:{self.count:03d}", **event}
        with desk_store.pinned_now(moment):
            proposal = self.ledger.propose([event])
            self.ledger.confirm(proposal["id"])
        return proposal["events"][0]["id"]

    def accounts(self):
        return self.ledger.state()["accounts"]


def _fee(currency, value):
    if currency == "USD":
        return Decimal("1.99")
    if currency == "HKD":
        return _round(float(value) * .0011, 2)
    return max(Decimal(5), _round(float(value) * .00025, 2))


class Desk:
    """Turns the schedule above into ledger events, on whichever book is open."""

    def __init__(self, market):
        self.market, self.book, self.sold, self.mistake = market, None, {}, None
        self.rng = random.Random(f"{SEED}:fills")

    def _fill(self, ticker, day, session):
        """A price within the day's likely range, in the listing's own tick."""
        stock, close = STOCKS[ticker], self.market.paths[ticker][session]
        return max(_round(float(close) * (1 + self.rng.uniform(-.007, .007)), stock.places), Decimal(1).scaleb(-stock.places))

    def trade(self, back, account, side, ticker, size, moment, ledger=False, **more):
        day = self.market.day(back)
        session = self.market.session(ticker, day)
        stock, currency = STOCKS[ticker], parse(ticker).currency
        price = self._fill(ticker, day, session)
        held = self.book.accounts()[account]["positions"].get(ticker, {})
        if side == "buy":
            quantity = max(int(Decimal(size) / price / stock.lot), 1) * stock.lot
        elif side == "rebuy":
            quantity = max(int(self.sold[account, ticker] * Decimal(str(size)) / stock.lot), 1) * stock.lot
        else:
            whole = Decimal(held["quantity"])
            quantity = whole if size == 1 else max(int(whole * Decimal(str(size)) / stock.lot), 1) * stock.lot
            self.sold[account, ticker] = Decimal(quantity)
        quantity = Decimal(quantity)
        # Before the ledger only the day a snapshot first shows a trade is known; the ledger dates it on its exchange.
        event = {"kind": "sell" if side == "sell" else "buy", "date": (session if ledger else day).isoformat(), "account": account,
                 "ticker": ticker, "name": stock.name, "currency": currency, "quantity": _text(quantity), "price": _text(price),
                 "fee": _text(_fee(currency, quantity * price)), **more}
        if event["kind"] == "buy" and account == SWING and currency == "USD":
            event["allow_margin"] = True
        return self.book.add(event, moment)

    def cash(self, back, account, kind, size, moment, currency="CNY", **more):
        event = {"kind": kind, "date": self.market.day(back).isoformat(), "account": account, "currency": currency,
                 "amount": _text(Decimal(str(size))), **more}
        return self.book.add(event, moment)

    def exchange(self, back, account, size, target, moment, **more):
        day = self.market.day(back)
        received = _round(float(size) / (float(self.market.rate(target, day)) * 1.0006), 2)
        return self.cash(back, account, "fx", size, moment, to_currency=target, received_amount=_text(received), **more)

    def fund(self, back, account, factor, moment, **more):
        value = Decimal(self.book.accounts()[account]["fund_cny"]) * Decimal(str(factor))
        return self.cash(back, account, "fund_value", value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP), moment, **more)

    # -- one line of each schedule ------------------------------------------------

    def before(self, back, account, kind, *rest):
        if kind in ("buy", "sell", "rebuy"):
            self.trade(back, account, kind, rest[0], rest[1], None)
        elif kind == "fx":
            self.exchange(back, account, rest[0], rest[1], None)
        else:
            self.cash(back, account, kind, rest[0], None)

    def after(self, back, source, account, kind, *rest):
        day, (*rest, note) = self.market.day(back), rest
        more = {"source": source, "note": NOTE + note}
        moment = _at(day, 9, 5) if kind in ("buy", "sell", "rebuy") and parse(rest[0]).market == "US" else _at(day, 15, 40)
        if kind in ("buy", "sell", "rebuy", "late"):
            when = _at(day, 20, 30) if kind == "late" else moment
            self.trade(back, account, "buy" if kind == "late" else kind, rest[0], rest[1], when, ledger=True, **more)
        elif kind == "mistake":
            # One digit of the price was typed wrong; the next day the entry is reversed and booked again. The slip is
            # small: it must be findable in that day's snapshot, not decide the portfolio's best and worst day.
            ticker, stock = rest[0], STOCKS[rest[0]]
            price = self._fill(ticker, day, day)
            quantity = _text(Decimal(max(int(Decimal(rest[1]) / price / stock.lot), 1) * stock.lot))
            event = {"kind": "buy", "date": day.isoformat(), "account": account, "ticker": ticker, "name": stock.name,
                     "currency": "CNY", "quantity": quantity, "fee": "15", **more}
            wrong = self.book.add({**event, "price": _text(price + 1)}, moment)
            self.mistake = (wrong, {**event, "price": _text(price)})
        elif kind == "correction":
            wrong, event = self.mistake
            self.book.add({"kind": "reverse", "date": day.isoformat(), "target_id": wrong, "source": source, "note": MISTAKE}, moment)
            self.book.add({**event, "note": NOTE + note}, moment)
        elif kind == "dividend":
            ticker, currency = rest[0], parse(rest[0]).currency
            held = Decimal(self.book.accounts()[account]["positions"][ticker]["quantity"])
            amount = (held * Decimal(rest[1])).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
            self.cash(back, account, kind, amount, _at(day, 18), currency=currency, ticker=ticker, **more)
        elif kind in ("fee", "interest"):
            self.cash(back, account, kind, rest[1], _at(day, 16, 5), currency=rest[0], **more)
        elif kind == "split":
            self.book.add({"kind": "split", "date": day.isoformat(), "account": account, "ticker": rest[0],
                           "ratio": str(rest[1]), **more}, _at(day, 9, 20))
        elif kind == "fund_value":
            self.fund(back, account, rest[0], _at(day, 16, 10), **more)
        elif kind == "transfer":
            self.cash(back, account, kind, rest[0], moment, to_account=SWING, **more)
        elif kind == "fx":
            self.exchange(back, account, rest[0], rest[1], moment, **more)
        else:
            self.cash(back, account, kind, rest[0], moment, **more)


class Days:
    """Values each day with the engine's own snapshot function and writes its files and history row."""

    def __init__(self, directory, market):
        self.directory, self.market = directory, market
        self.history, self.lines = [], []

    def close(self, back, day, holdings, ledger):
        """The row, and from ``SNAPSHOT_DAYS`` on the snapshot, of ``day`` (a trading day or the Saturday after it)."""
        market = self.market
        if back > MISSPELLED_BEFORE:
            for group in holdings["groups"].values():
                for position in group["positions"]:
                    position["ticker"] = MISSPELLED.get(position["ticker"], position["ticker"])
        tickers = {position["ticker"] for group in holdings["groups"].values() for position in group["positions"]}
        prices = {ticker: float(market.close(ticker, day)) for ticker in tickers}
        currencies = {ticker: parse(ticker).currency for ticker in tickers}
        rates = {"CNY": 1.0, **{currency: float(market.rate(currency, day)) for currency in FX}}
        prices_estimated, rates_estimated = {}, {}
        if NOT_TRADED.get(back) in tickers:
            ticker = NOT_TRADED[back]
            session = market.session(ticker, day)
            earlier = market.clock.previous_trading_day(parse(ticker).market, session)
            prices[ticker] = float(market.paths[ticker][earlier])
            prices_estimated[ticker] = f"{session} 没有新的成交价（可能停牌或数据源未更新），按 {earlier} 的收盘价记入"
        if back in STALE_RATE:
            rates_estimated[STALE_RATE[back]] = "汇率时间早于最近一个交易时段，按最后取得的汇率换算"
        snapshot = calculate_snapshot(holdings, prices, currencies, rates, None, [], self.history,
                                      price_estimates=prices_estimated, rate_estimates=rates_estimated,
                                      holdings_source="ledger" if ledger else None)
        summary = snapshot["summary"]
        self.history.append((day.isoformat(), summary["total_value"], summary["total_cost"]))
        if back in WRONG_FLOWS and day == market.day(back):
            wrong = float(WRONG_FLOWS[back])
            previous = summary["prev_total_value"]
            summary["capital_change"] = round(summary["capital_change"] + wrong, 2)
            summary["market_daily_change"] = round(summary["market_daily_change"] - wrong, 2)
            summary["market_daily_change_pct"] = round(summary["market_daily_change"] / previous * 100, 2)
        line = history_row(snapshot, day.isoformat())
        self.lines.append(line.rstrip("\n") + ",1\n" if back in TWELFTH_FIELD else line)
        if back > SNAPSHOT_DAYS:
            return
        snapshot["demo"] = True
        saturday = day.weekday() == 5
        made = _at(day, 9, 20, 11) if saturday else _at(day, 16, 40, 10 + back % 50)
        snapshot["generated_at"] = made.isoformat()
        if back > OLD_FORMAT_BEFORE:
            snapshot["generated_at"] = made.replace(tzinfo=None).isoformat()
            for key in ("estimated", "estimated_reasons"):
                del summary[key]
            for group in snapshot["groups"].values():
                del group["cash_balances"], group["cash_values_cny"]
        if not ledger:
            del snapshot["ledger_revision"]
        atomic_json_dump(snapshot, self.directory / "snapshots" / f"{day}.json")

    def write_history(self):
        (self.directory / "history.csv").write_text(HISTORY_HEADER + "".join(self.lines), encoding="utf-8")


def _start(desk):
    """The balances both accounts had on the first day, bought at that day's close."""
    market = desk.market
    first = market.back[-1]
    for name, (cash, fund, contributed, amounts) in START.items():
        positions = []
        for ticker, value in amounts.items():
            stock = STOCKS[ticker]
            price = market.close(ticker, first)
            quantity = int(value / float(price) / stock.lot) * stock.lot
            cost = _round(float(price) * (1 + desk.rng.uniform(-.09, .06)), stock.places + 1)
            positions.append({"ticker": ticker, "name": stock.name, "quantity": str(quantity), "cost_price": _text(cost)})
        desk.book.add({"kind": "opening", "date": first.isoformat(), "account": name, "cash_balances": cash,
                       "positions": positions, "contributed_cny": contributed, "fund_cny": fund})


def _holdings(accounts, day):
    return holdings_of({"accounts": accounts, "revision": None, "date": day.isoformat()}, day.isoformat())


def _write_holdings(directory, holdings):
    legacy = {key: value for key, value in holdings.items() if key != "ledger_revision"}
    atomic_json_dump(legacy, directory / "holdings" / f"{holdings['date']}.json")


# Hong Kong's price steps since August 2025: (prices up to, step). The dated rule is ``backtesting.broker.market_rules.tick_size``; its
# packages need not be there where the demo is made.
HK_STEPS = tuple((Decimal(top), Decimal(step)) for top, step in (
    ("0.25", "0.001"), ("0.5", "0.005"), ("20", "0.01"), ("50", "0.02"), ("100", "0.05"), ("200", "0.1"), ("500", "0.2"), ("1000", "0.5")))


def _on_step(ticker, price):
    """A price that is made up lies where the exchange takes one: Hong Kong's steps depend on the price."""
    if not ticker.startswith("HKG:"):
        return price
    step = next(step for top, step in HK_STEPS if price <= top)
    return ((price / step).quantize(Decimal(1), rounding=ROUND_HALF_UP) * step).normalize()


def _quotes(directory, market):
    """One quote per listing: the latest session, against the close of the one before."""
    quotes = {}
    for ticker, stock in STOCKS.items():
        path = market.paths[ticker]
        sessions = list(path)
        price, previous = path[sessions[-1]], path[sessions[-2]]
        rng = random.Random(f"{SEED}:quote:{ticker}")
        spread = lambda: 1 + abs(rng.gauss(0, .005))      # noqa: E731
        opened = _on_step(ticker, _round(float(previous) * (1 + rng.gauss(0, .004)), stock.places))
        quotes[ticker] = {"name": stock.name, "price": _text(price), "prev_close": _text(previous), "open": _text(opened),
                          "high": _text(_round(float(max(price, opened)) * spread(), stock.places)),
                          "low": _text(_round(float(min(price, opened)) / spread(), stock.places)),
                          "volume": str(round(rng.uniform(4, 60)) * 100000), "age_seconds": 3}
    quotes[SUSPENDED] = {"name": STOCKS[SUSPENDED].name, "unavailable": NO_QUOTE, "prev_close": quotes[SUSPENDED]["prev_close"]}
    rates = {currency: {"rate": _text(market.rate(currency, market.back[0])), "age_seconds": 5} for currency in FX}
    text = json.dumps({"quotes": quotes, "fx": rates}, ensure_ascii=False, indent=2)
    (directory / FILE_NAME).write_text(text + "\n", encoding="utf-8")


def _notifications(market, told):
    """Two unread notices a day for 24 days, as the brief routines publish them. On the evening of ``told`` the rule and the company news
    take the place of the second one."""
    for back in range(24, 0, -1):
        day = market.day(back)
        for kind, moment in (("premarket", _at(day, 8, 45)), ("postmarket", _at(day, 15, 45))):
            with desk_store.pinned_now(moment):
                briefs.announce(kind, day.isoformat())
        if day == told:
            seed_evening(day, {ticker: STOCKS[ticker].name for ticker in my_rule_demo.TOUR_KEPT})


@contextmanager
def _speaking(language):
    """The accounts, names and notes of this module in ``language`` while the demo is made."""
    names = ("LONG", "SWING", "STOCKS", "START", "BEFORE", "AFTER", "NOTE", "MISTAKE", "NO_QUOTE", "FUND_NOTE")
    here = globals()
    kept = {name: here[name] for name in names}
    here.update({name: words(language)(value) for name, value in kept.items()})
    try:
        yield
    finally:
        here.update(kept)


def create_large_demo(destination, today=None, language="zh"):
    """``_create`` with its names and notes in ``language`` (``core/demo_words.py``)."""
    with _speaking(language):
        return _create(destination, today, language)


def _create(destination, today, language):
    """Write the portfolio into the new directory ``destination``, made for ``today`` (a date; today in Shanghai by
    default). Returns ``{"rows", "snapshots", "events"}``."""
    destination = Path(destination)
    today = today or datetime.now(SHANGHAI_ZONE).date()
    market = Market(today)                                  # every date is worked out before anything is written
    destination.mkdir(parents=True, exist_ok=False)
    (destination / "holdings").mkdir()
    (destination / "snapshots").mkdir()
    atomic_json_dump({"groups": {LONG: {}, SWING: {}}}, destination / "config.json")
    desk, days = Desk(market), Days(destination, market)
    desk.book = Memory()
    _start(desk)
    before, after = {}, {}
    for entry in BEFORE:
        before.setdefault(entry[0], []).append(entry)
    for entry in AFTER:
        after.setdefault(entry[0], []).append(entry)

    for back in range(TRADING_DAYS, 0, -1):
        day = market.day(back)
        ledger = back <= LEDGER_DAY
        if back == LEDGER_DAY:
            desk.book = Booked(destination)
            for event in opening_events(destination, day.isoformat()):
                desk.book.add(event, _at(day, 9, 30))
        if not ledger:
            for entry in before.get(back, ()):
                desk.before(*entry)
        else:
            entries = after.get(back, ())
            for entry in entries:
                if entry[3] != "late":
                    desk.after(*entry)
        if day.weekday() == 4 and WEEKLY_FUND_BEFORE < back < TRADING_DAYS:
            growth = 1 + random.Random(f"{SEED}:fund:{back}").gauss(.0004, .0011)
            desk.fund(back, LONG, round(growth, 6), _at(day, 16, 10), **({"source": MANUAL, "note": NOTE + FUND_NOTE} if ledger else {}))
        for closing in (day, market.saturday.get(day)):
            if closing is None or closing in market.no_row:
                continue
            if ledger:
                holdings = ledger_bridge.ledger_holdings(destination, closing.isoformat(), exact=True)
            else:
                holdings = _holdings(desk.book.accounts(), closing)
                if back <= SNAPSHOT_DAYS:
                    _write_holdings(destination, holdings)
            days.close(back, closing, holdings, ledger)
            if closing == day and ledger:
                for entry in entries:
                    if entry[3] == "late":
                        desk.after(*entry)
    days.write_history()
    _quotes(destination, market)
    with _portfolio(destination):
        told = company_events.seed({1: market.day(1)}, words(language))
        listings = [ticker for ticker in STOCKS if ticker not in my_rule_demo.TOUR_UNDER]
        my_rule_demo.seed_tour(desk.book.ledger, {back: market.day(back) for back in range(RULE_DAY, 0, -1)},
                               lambda ticker, day: _text(market.close(ticker, day)), LONG, [SWING], listings, language)
        _notifications(market, told)
        seed_briefs(destination, market.day(1))
    _settle(destination)
    atomic_json_dump({"demo": True, "format": LARGE_FORMAT, "large": True, "ledger": True, "history": True,
                      "made_for": today.isoformat(), **({} if language == "zh" else {"language": language})}, destination / MARKER)
    return {"rows": len(days.lines), "snapshots": len(list((destination / "snapshots").glob("*.json"))),
            "events": len(desk.book.ledger.history())}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--output", type=Path, required=True, help="a directory that does not exist yet")
    parser.add_argument("--today", type=date.fromisoformat, default=None, metavar="YYYY-MM-DD",
                        help="make the demo for this day (default: today in Shanghai); everything in it is dated before it")
    parser.add_argument("--language", choices=LANGUAGES, default="zh",
                        help="of the invented account and stock names and notes (default: zh); the interface has its own setting")
    args = parser.parse_args(argv)
    try:
        made = create_large_demo(args.output, args.today, args.language)
    except FileExistsError:
        parser.error(f"{args.output} already exists: give a new directory")
    except TooEarly:
        parser.error(f"cannot make the demo for {args.today}: it needs {TRADING_DAYS} earlier trading days")
    print(f"Created {made['rows']} fictional daily rows, {made['snapshots']} snapshots and {made['events']} ledger events in {args.output}")


if __name__ == "__main__":
    main()
