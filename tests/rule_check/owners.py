"""Random markets and random owners, for the comparisons of both ways. Everything follows from the dice, so that a failure comes again.

The markets are those of the engine's own tests: bonus shares, splits, dividends, halts, days at the price limit, six kinds of listings."""
import random
from dataclasses import replace
from decimal import Decimal

from backtesting.broker.simulated import BrokerConfig
from backtesting.contracts import MarketData
from backtesting.engine import BacktestEngine
from backtesting.strategies.rules import RuleStrategy
from backtesting.strategies.templates import listed
from core.rule_check.follow import NoPurchase, RuleOnStock
from core.rule_check.model import Buy, Paper, Sale
from core.rule_check.money import TINY, ZERO, FeeBook
from tests.backtesting.random_records import KINDS, random_market
from tests.backtesting.random_rules import random_spec
from tests.rule_check.conftest import CLOSE, PROFILE, compare, rule, sma

WORDS = {"us": "us", "hk": "hk"}
STEP = Decimal("1e-8")
LONG_AGO = "2000-01-04"              # before any of the bars, which begin in 2005, 2012 or 2024

READY = {item["id"]: item["rule"] for item in listed() if item["rule"]}
WITH_LEVELS = {
    "stop and target": rule(compare(CLOSE, ">", sma(20)), stop_pct=8, target_pct=15),
    "all of them": {**rule(compare(CLOSE, ">", sma(10)), compare(CLOSE, "<", sma(30)), trailing_pct=7, stop_pct=5, max_hold_days=20), "cooldown_days": 2},
    "holding limit": {**rule(compare(CLOSE, ">", sma(10)), max_hold_days=10), "cooldown_days": 3}}
EXITS_ONLY = {
    "stop and target only": rule(stop_pct=8, target_pct=15), "trailing only": rule(trailing_pct=12), "average only": rule(None, compare(CLOSE, "<=", sma(20))),
    "limit only": rule(max_hold_days=10)}


def market_word(kind):
    return WORDS.get(kind, "a_share")


def a_market(dice, kind, count=200, rights=False, off_ticks=False):
    """Bars whose volume is never too small for an order. ``listed``: nothing is missing before the first one. ``off_ticks``: opens
    and closes between two ticks, as some sources and the demo have them."""
    found, _ = random_market(dice, kind, count)
    actions = found.actions if rights else [_paid_out(action, found.raw["close"]) for action in found.actions]
    raw = found.raw.assign(volume=found.raw["volume"] * 1e4)
    for name in ("open", "close") if off_ticks else ():
        raw[name] = [round(low + dice.random() * (high - low), 4) for low, high in zip(raw["low"], raw["high"])]
    # A new share has no price limit on its first five days. With a halt among them the engine counts bars and the referee sessions: such
    # a stock would be withheld, and here it is an old one instead.
    new = all(session in raw.index for session in found.sessions[:6])
    return MarketData.build(found.ticker, raw, actions, sessions=found.sessions, facts=found.facts, listed=raw.index[0] if new else LONG_AGO)


def _paid_out(action, closes):
    """A dividend instead of a rights issue, with the same effect on the price (nearly, beside a split of one for one)."""
    if not action.rights_ratio:
        return action
    before = float(closes[closes.index < action.ex_date].iloc[-1])
    cash = before * (1 - action.price_factor(before) * (1 + action.share_ratio) / (1 - (action.spun_part or 0)))
    return replace(action, rights_ratio=0.0, rights_price=0.0, cash=action.spun + max(round(cash, 4), 0.0))


def a_rule(dice, market):
    """One of the ready-made ones, one with levels, or any other the language can say."""
    if dice.random() < 0.4:
        return random_spec(dice, market)
    named = {**READY, **WITH_LEVELS, **EXITS_ONLY}
    return named[dice.choice([name for name in named if name != "hold"])]


class Owner:
    """Books trades within the day's prices, never more than there is, in up to two accounts of one stock."""

    def __init__(self, dice, stock, account="A"):
        self.dice, self.stock, self.account, self.buys, self.sales = dice, stock, account, [], []
        self.book = FeeBook(PROFILE, stock.market.ticker, stock.market.facts, stock.market_word)
        self.held = ZERO                     # in shares of the last bar

    def price(self, at):
        low, high = (Decimal(str(self.stock.market.raw[name].iloc[at])) for name in ("low", "high"))
        return min(max(Decimal(str(round(self.dice.uniform(float(low), float(high)), 2))), low), high)

    def buy(self, at, shares, price=None):
        price, day = self.price(at) if price is None else price, self.stock.days[at]
        self.buys.append(Buy(f"{self.account}-buy-{len(self.buys)}", self.account, day, shares, price, self.book.fee("buy", shares, price, day)))
        self.held += shares * self.stock.shares_now(at)

    def sell(self, at, units, price=None):
        price, day, shares = self.price(at) if price is None else price, self.stock.days[at], (units / self.stock.shares_now(at)).quantize(STEP)
        if shares > TINY:
            self.sales.append(Sale(f"{self.account}-sale-{len(self.sales)}", self.account, day, shares, price, self.book.fee("sell", shares, price, day)))
            rest = self.held - shares * self.stock.shares_now(at)
            self.held = rest if rest > TINY else ZERO

    def begin(self, at, shares):
        self.buys.append(Buy(f"beginning:{self.account}", self.account, self.stock.days[at], shares, None, None))
        self.held += shares * self.stock.shares_now(at)

    # -- habits ----------------------------------------------------------------------------------------------------------

    def trades_at_random(self, first, begins=False):
        dice, last, at, calm = self.dice, self.stock.last, first, self.dice.choice([3, 8, 20])
        if begins:
            self.begin(at, Decimal(dice.choice([200, 1000])))
        while (at := at + dice.randint(1, calm)) <= last:
            if self.held > 0 and dice.random() < 0.5:
                self.sell(at, self.held if dice.random() < 0.4 else self.held * dice.choice([1, 2, 5]) / 10)
            else:
                self.buy(at, Decimal(dice.choice([100, 200, 500, 1000])))

    def sells_and_buys_back(self, first):
        """On the same day, or some days later."""
        dice, last, at = self.dice, self.stock.last, first
        self.buy(at, Decimal(1000))
        while (at := at + dice.randint(0, 12)) <= last:
            units = self.held * dice.choice([1, 2, 5, 10]) / 10
            if units <= TINY:
                break
            self.sell(at, units)
            if dice.random() < 0.8:
                at = min(at + dice.choice([0, 0, 1, 4]), last)
                self.buy(at, (units / self.stock.shares_now(at)).quantize(STEP))

    def holds(self, first):
        self.buy(first, Decimal(self.dice.choice([100, 1000])))

    def obeys(self, first):
        """Everything the rule asks for, round after round, on its day and at its price; sometimes in two purchases on two days."""
        stock, dice, bar, rested = self.stock, self.dice, first, 0
        cooldown = stock.rule.get("cooldown_days") or 0
        while True:
            signal = next((at for at in range(bar, stock.last) if stock.entry[at] and at >= rested
                           and not isinstance(stock.follow(at + 1, stock.opens[at + 1], at_open=True), NoPurchase)), None)
            if signal is None:
                return
            asked = []
            for at, price in [(signal + 1, stock.pays(signal + 1))] + [(signal + 2, None)] * dice.randint(0, 1):
                if at > stock.last or any(one is not None and one.day is not None and one.day <= stock.days[at] for one, _ in asked):
                    continue
                shares = Decimal(dice.choice([100, 500, 1300]))
                self.buy(at, shares, price)
                asked.append((stock.follow(at, self.buys[-1].price), shares * stock.shares_now(at)))
            done, orders = [one for one in asked if one[0] is not None and one[0].day is not None], {}
            for one, units in done:
                orders[one.day, one.price] = orders.get((one.day, one.price), ZERO) + units
            for (day, price), units in sorted(orders.items()):
                self.sell(stock.place[day], units, price)
            if len(done) < len(asked):
                return
            bar = stock.place[max(day for day, _ in orders)]
            rested = bar + cooldown
            if not stock.judges_entry:
                return


HABITS = ("holds", "sells_and_buys_back", "trades_at_random", "begins")


def an_owner(dice, stock, habit, account="A", first=None):
    owner = Owner(dice, stock, account)
    first = dice.randint(0, stock.last - 60) if first is None else first
    if habit == "begins":
        owner.trades_at_random(first, begins=True)
    else:
        getattr(owner, habit)(first)
    return owner


def paper_of(stock, *owners):
    """What they booked, with every split on its day."""
    splits = tuple((action.ex_date, 1 + Decimal(repr(action.share_ratio))) for action in stock.market.actions if action.share_ratio)
    return Paper(stock.market.ticker, stock.market.ticker, "示例股份", "CNY", stock.market_word, tuple(buy for owner in owners for buy in owner.buys),
                 tuple(sale for owner in owners for sale in owner.sales), splits)


def engine_fills(market, spec):
    """The orders of a run of the engine that were carried out, without slippage and rights. Unsold shares at the end are no sale."""
    engine = BacktestEngine(1e6, BrokerConfig(slippage_pct=0.0, rights="skip"), use_cache=False, loader=object(), first_decision="before_start")
    engine.add_data(market.ticker, str(market.raw.index[1].date()), str(market.sessions[-1].date()), adjust="real", market=market, warmup=1)
    engine.add_strategy(RuleStrategy, spec={**spec, "position_pct": 50})
    return [fill for fill in engine.run().record()["fills"] if fill["phase"] != "end"]


def a_case(seed, habits=HABITS, kinds=tuple(KINDS), count=200):
    """(stock, paper, owner) of one throw of the dice."""
    dice = random.Random(seed)
    kind = dice.choice(kinds)
    market = a_market(dice, kind, count, off_ticks=dice.random() < 0.2)
    stock = RuleOnStock(market, a_rule(dice, market), market_word(kind))
    owner = an_owner(dice, stock, dice.choice(habits))
    return stock, paper_of(stock, owner), owner


def profiles(*accounts):
    return {account: PROFILE for account in accounts or ("A",)}


def cases(seed, markets, rules, owners, habits=HABITS, count=150):
    """Many owners on few markets, because the bars take longest: (stock, paper) for each."""
    dice = random.Random(seed)
    for _ in range(markets):
        kind = dice.choice(tuple(KINDS))
        market = a_market(dice, kind, count, off_ticks=dice.random() < 0.2)
        for _ in range(rules):
            stock = RuleOnStock(market, a_rule(dice, market), market_word(kind))
            for number in range(owners):
                yield stock, paper_of(stock, an_owner(dice, stock, habits[number % len(habits)]))
