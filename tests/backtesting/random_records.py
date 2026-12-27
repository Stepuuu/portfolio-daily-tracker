"""Random runs with everything in them: events, halts, limits, stops, partial fills, withdrawn orders, all price modes and markets.

    market, rules, record = random_case(17)

The record is worked out by the desk of records.py, so it is correct. The suite takes some hundred of them;
``python -m tools.backtest_proof referee`` takes as many as one likes."""
import random
from dataclasses import replace
from datetime import date
from fractions import Fraction

from backtesting.contracts import CorporateAction, InstrumentFacts
from tests.backtesting.records import CN2024, Rules, buy, cents, exact, hold, make_market, make_record, sell

_HK_TICKS = (("0.25", "0.001"), ("0.5", "0.005"), ("10", "0.01"), ("20", "0.02"), ("100", "0.05"), ("200", "0.1"), ("500", "0.2"), ("9999", "0.5"))


def hk_tick(day, price):
    """The spread table of Hong Kong in 2024."""
    return next(tick for high, tick in _HK_TICKS if price <= Fraction(high))


def us_tick(day, price):
    return "0.0001" if price < 1 else "0.01"


KINDS = {
    "main": ("SHA:600000", Rules(limit=0.10, guess_st=True), None), "chinext": ("SHE:300100", Rules(limit=0.20), None),
    "star": ("SHA:688100", Rules(limit=0.20, least=200, step=1), None), "fund": ("SHA:510300", Rules(limit=0.10, tick="0.001", tax="none"), None),
    "us": ("US:TEST", Rules(least=1, step=1, same_day=True, tax="flat", tick=us_tick), None),
    "hk": ("HKG:00005", Rules(least=400, step=400, same_day=True, tax="flat", tick=hk_tick), InstrumentFacts(lot=400, lot_source="exchange"))}


def _sessions(dice, count, first="2024-01-02"):
    out, day = [], date.fromisoformat(first)
    while len(out) < count:
        if day.weekday() < 5 and dice.random() > 0.03:
            out.append(day.isoformat())
        day = date.fromordinal(day.toordinal() + 1)
    return out


def random_market(dice, kind, count=None):
    """(MarketData, Rules): ``count`` sessions, some of them halts and ex-dates."""
    ticker, rules, facts = KINDS[kind]
    early = kind == "main" and dice.random() < 0.3         # the winter in which the dividend tax changed
    days = _sessions(dice, count or dice.randint(12, 45), dice.choice(["2012-11-26", "2005-05-23"]) if early else "2024-01-02")
    # The exchange was closed from 2013-01-01 to 03: which tax a dividend of that winter had goes by the last session before its ex-date.
    days = [day for day in days if not (early and "2013-01-01" <= day <= "2013-01-03")]
    price = dice.choice([4.0, 9.5, 18.0, 33.0] + [1.8] * (kind == "main")) * dice.uniform(0.9, 1.1) * (2 if kind in ("star", "chinext") else 1)
    limit, bars, halts, actions, first = rules.limit, {}, [], [], price
    tick = lambda value: float(rules.on("", exact(value)))                                         # noqa: E731
    on_tick = lambda value: float(round(round(value / tick(value)) * exact(tick(value)), 4))       # noqa: E731
    if ticker.startswith("US:") and dice.random() < 0.1:
        price = first = 1.1                                # some trade in hundredths of a cent now and then
    for at, day in enumerate(days):
        event = None
        if at and dice.random() < min(0.10, 5 / len(days)):
            splits = [0, 0, 0.5, 0.3, 1, 0.12345] + [-0.5] * (kind in ("us", "hk"))
            event = CorporateAction(day, cash=round(dice.choice([0, 0.1, 0.35, 1.0]) * price / 20, 4), share_ratio=dice.choice(splits),
                                    rights_ratio=dice.choice([0, 0, 0, 0.3]), rights_price=round(price * 0.6, 2),
                                    pay_date=dice.choice([None, days[min(at + 3, len(days) - 1)]]))
            if kind == "us" and dice.random() < 0.4:
                worth = round(price * dice.uniform(0.01, 0.7), 4)
                event = replace(event, cash=round(event.cash + worth, 4), spun=worth, spun_part=round(dice.uniform(0.01, 0.8), 6))
            actions.append(event)
            price *= event.price_factor(price)
        if at and dice.random() < 0.06 and at < len(days) - 1:
            halts.append(day)
            continue
        high, low = 1e9, 0.01
        if limit:                                          # a tick inside the limits where the rounding of the reference may differ
            if rules.tick == "0.001":
                high, low = (round(price * (1 + sign * limit) - sign * 0.0011, 3) for sign in (1, -1))
            else:
                near = cents(cents(exact(price)) * exact(1 + limit)), cents(cents(exact(price)) * exact(1 - limit))
                high, low = (round(float(value) - sign * (0.01 if event else 0.0), 2) for value, sign in zip(near, (1, -1)))
        clip = lambda value: round(min(max(on_tick(value), low), high), 4)                         # noqa: E731
        move = dice.choice([0.02, 0.05, 0.12])
        opened = clip(price * (1 + dice.gauss(0, move / 2) + max(first / price - 2, 0) * 0.03))             # it never becomes a penny stock
        close = clip(opened * (1 + dice.gauss(0, move)))
        top, bottom = (clip(end * (1 + sign * abs(dice.gauss(0, move / 3)))) for end, sign in ((max(opened, close), 1), (min(opened, close), -1)))
        if limit and at and dice.random() < 0.07:
            opened = top = bottom = close = high if dice.random() < 0.5 else low
        elif rules.guess_st and at and dice.random() < 0.07:                                          # the limit of an ST stock, or a cent beside it
            opened = top = bottom = close = clip(float(cents(cents(exact(price)) * Fraction(dice.choice(["1.05", "0.95"])))) + dice.choice([0, 0, 0, 0.01, -0.01]))
        bars[day] = [opened, top, bottom, close, dice.choice([5e6, 1e5, 23456, 9000, 3000])]
        price = close
    return make_market(ticker, bars, actions, halts=halts, facts=facts, tick=(lambda day, value: rules.on(day, exact(value))) if callable(rules.tick)
                       else rules.tick), rules


def random_case(seed, kind=None, mode=None):
    """(MarketData, Rules, RunRecord)."""
    dice = random.Random(seed)
    market, rules = random_market(dice, kind or dice.choice(["main", "main", "chinext", "star", "us", "hk", "fund"]))
    sent = [0]

    def name():
        sent[0] += 1
        return f"o{sent[0]}"

    def decide(desk, day):
        last = float(desk.mark)
        if dice.random() < 0.25:
            quantity = int(dice.choice([1, 3, 10, 40, 300])) * rules.least + dice.choice([0, 0, 0, 7])
            more = {what: dice.choice([3, 5, 10]) for what in ("stop_pct", "target_pct", "trailing_pct") if dice.random() < 0.4}
            later = [other for other in desk.dates if other > day]
            if dice.random() < 0.3:
                desk.send(buy(name(), day, quantity, "limit", round(last * dice.uniform(0.9, 1.03), 3), **more))
            elif dice.random() < 0.15 and later:
                desk.send(buy(name(), day, quantity, not_before=dice.choice(later), **more))
            elif dice.random() < 0.2 and later:
                desk.send(hold(name(), day, dice.choice([30.0, 100.0, 100.0]), dice.choice(later[:6])))
            else:
                desk.send(buy(name(), day, quantity, **more))
        if desk.held and dice.random() < 0.2:
            part, style = dice.choice([None, None, desk.held, desk.held // 2 // rules.step * rules.step or None]), dice.random()
            if style < 0.5:
                desk.send(sell(name(), day, part))
            elif style < 0.75:
                desk.send(sell(name(), day, part, "limit", round(last * dice.uniform(0.98, 1.08), 3)))
            else:
                desk.send(sell(name(), day, part, "stop", round(last * dice.uniform(0.9, 1.0), 3)))
        for work in list(desk.working):
            if work["row"]["type"] in ("limit", "stop") and work["row"]["decided_on"] < day and dice.random() < 0.05:
                desk.take_back(work, day) if dice.random() < 0.5 else desk.move(work, day, round(last * 0.95, 3))

    rules = replace(rules, fees=dice.choice([(), CN2024]))
    record = make_record(
        market, capital=dice.choice([20000, 100000, 1000000]), rules=rules, decide=decide, base=dice.random() < 0.7,
        mode=dice.choice(["real"] * 4 + ["qfq", "hfq", ""]) if mode is None else mode, slippage_pct=dice.choice([0.0, 0.0005, 0.002]),
        cash_rate=dice.choice([0.0, 0.03]), dividend_tax=dice.choice(["none", "rule"]),
        dividend_tax_rate=dice.choice([0.0, 0.1]), rights=dice.choice(["subscribe", "lapse"]), reinvest_dividends=dice.random() < 0.3,
        commission_buy=dice.choice([0.0, 0.00025]), commission_sell=0.00025, min_commission=dice.choice([0.0, 5.0]))
    return market, rules, record
