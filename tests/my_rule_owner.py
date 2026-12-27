"""An invented owner under a standing rule, evening by evening, for the tests of ``core.my_rule``. Accounts, stocks, prices and trades are
made up; the calculation, the storage and the answers are the program's own.

    owner = Owner(tmp_path, monkeypatch, STOCKS)
    owner.chooses(RULE, at='2026-03-01 20:14:05')
    owner.lives_until('2026-03-13')              # one run of the evening on every weekday
    owner.state(), owner.why()

Bars reach to the last close that is final at the moment of the clock, and trades are known from their own day on."""
from datetime import date, timedelta
from decimal import Decimal
from types import SimpleNamespace

import pandas as pd

from backtesting.contracts import MarketData
from backtesting.data.repository import last_settled_session
from backtesting.strategies.spec import normalize_spec
from core import desk_store
from core.market.runtime import set_market_runtime
from core.my_rule import evening, look, service, starts, store
from core.rule_check import service as check
from core.rule_check.model import Buy
from core.rule_check.papers import Booked
from tests.fakes import FakeClock, ScriptedSource, fake_runtime, fx_rate
from tests.rule_check import conftest as trades

LONG, STUDY = '长期账户', '研究账户'
CLOSE = {'indicator': 'close'}
WORDS = {'SHA': ('a_share', 'CNY'), 'SHE': ('a_share', 'CNY'), 'HKG': ('hk', 'HKD'), 'NASDAQ': ('us', 'USD')}


def bought(name, ticker, account, day, quantity, price):
    return trades.bought(name, day, quantity, price, str(trades.usual_fee("buy", quantity, price, day)), ticker, account)


def sold(name, ticker, account, day, quantity, price):
    return trades.sold(name, day, quantity, price, str(trades.usual_fee("sell", quantity, price, day)), ticker, account)


def above(price):
    return {'rule': 'compare', 'left': CLOSE, 'op': '>', 'right': price}


def below(price):
    return {'rule': 'compare', 'left': CLOSE, 'op': '<', 'right': price}


def rule(entry=None, *exits, **levels):
    return {'version': 2, 'name': '跌破就走', 'entry': entry or {'rule': 'always'}, 'exits': list(exits), **levels}


V1 = rule(above(10.1), below(9.5))
V2 = {**V1, 'stop_pct': 8}

PRE = [(f'2026-02-{day}', 9.9, 10.0, 9.8, 9.9) for day in (23, 24, 25, 26, 27)]
A = [('2026-03-02', 10, 10.2, 9.9, 10), ('2026-03-03', 10.1, 10.3, 10, 10.2), ('2026-03-04', 10.2, 10.4, 10.1, 10.3), ('2026-03-05', 10.2, 10.2, 9.7, 9.8),
     ('2026-03-06', 9.8, 9.9, 9.3, 9.4), ('2026-03-09', 9.35, 9.6, 9.2, 9.5), ('2026-03-10', 9.5, 9.6, 9.0, 9.1), ('2026-03-11', 9.1, 9.2, 8.8, 8.9),
     ('2026-03-12', 8.9, 9.1, 8.8, 9.0), ('2026-03-13', 9.0, 9.2, 8.9, 9.1)]
UP = [('2026-03-16', 9.3, 9.9, 9.2, 9.8), ('2026-03-17', 9.9, 10.4, 9.8, 10.3), ('2026-03-18', 10.35, 10.6, 10.2, 10.5), ('2026-03-19', 10.5, 10.7, 10.4, 10.6),
      ('2026-03-20', 10.6, 10.9, 10.5, 10.8), ('2026-03-23', 10.8, 11, 10.7, 10.9), ('2026-03-24', 10.9, 11.2, 10.8, 11.1), ('2026-03-25', 11.1, 11.4, 11, 11.3)]
FALL = [('2026-03-16', 9.0, 9.1, 8.6, 8.7), ('2026-03-17', 8.7, 8.7, 8.2, 8.3), ('2026-03-18', 8.3, 8.4, 7.8, 7.9), ('2026-03-19', 7.9, 8.0, 7.3, 7.4),
        ('2026-03-20', 7.4, 7.5, 6.9, 7.0), ('2026-03-23', 7.0, 7.1, 6.4, 6.5)]
BACK_DOWN = [('2026-03-26', 11.0, 11.1, 9.3, 9.4), ('2026-03-27', 9.4, 9.5, 9.0, 9.1)]
TAIL = ('2026-03-26', '2026-03-27', '2026-03-30', '2026-03-31', '2026-04-01', '2026-04-02', '2026-04-03', '2026-04-07', '2026-04-08')


def flat(days, closes):
    return [(day, close, round(close + .1, 2), round(close - .1, 2), close) for day, close in zip(days, closes)]


FLAT = flat([day for day, *_ in UP], [9.1] * 8)
LOW = PRE + A + FLAT + flat(TAIL, (9.0, 8.9, 8.8, 8.8, 8.7, 8.7, 8.6, 8.6, 8.6))
HIGH = PRE + A + UP + flat(TAIL, (11.2, 11.1, 11.0, 10.9, 11.0, 11.0, 10.9, 10.8, 10.8))
BANK, ELECTRON, FOOD, POWER, MEDICINE = 'SHA:609999', 'SHE:309999', 'SHA:609998', 'SHA:609997', 'SHA:609996'


def stock(ticker, name, rows, *trades, **more):
    return SimpleNamespace(ticker=ticker, name=name, rows=list(rows), trades=list(trades), more=more)


def example():
    """The owner of the example answers: five stocks, two accounts."""
    return [
        stock(BANK, '示例银行', LOW, bought('a1', BANK, LONG, '2026-02-27', 1000, 9.90), sold('s1', BANK, LONG, '2026-03-10', 400, 9.10)),
        stock(ELECTRON, '示例电子', HIGH, bought('b1', ELECTRON, STUDY, '2026-03-04', 1000, 10.20), bought('b2', ELECTRON, STUDY, '2026-03-24', 1000, 11.00),
              sold('s2', ELECTRON, STUDY, '2026-03-12', 1000, 9.00)),
        stock(FOOD, '示例食品', HIGH, bought('c1', FOOD, STUDY, '2026-03-04', 1000, 10.20), sold('s3', FOOD, STUDY, '2026-03-10', 1000, 9.10)),
        stock(POWER, '示例能源', LOW, bought('d1', POWER, STUDY, '2026-03-13', 500, 9.10)),
        stock(MEDICINE, '示例医药', LOW, bought('e1', MEDICINE, LONG, '2026-02-27', 800, 9.90), sold('s4', MEDICINE, LONG, '2026-03-04', 800, 10.20))]


class Owner:
    def __init__(self, tmp_path, monkeypatch, stocks, at='2026-03-01 20:00'):
        portfolio = tmp_path / 'portfolio'
        portfolio.mkdir()
        for name, folder in (('PORTFOLIO_DIR', portfolio), ('TRACKER_BACKTEST_DIR', tmp_path / 'backtest'), ('TRACKER_STRATEGY_DIR', tmp_path / 'strategies')):
            monkeypatch.setenv(name, str(folder))
        for name in ('TRACKER_DEMO_MODE', 'TRACKER_QUOTE_SOURCE'):
            monkeypatch.delenv(name, raising=False)
        monkeypatch.chdir(tmp_path)
        self.tmp, self.portfolio, self.stocks, self.monkeypatch = tmp_path, portfolio, stocks, monkeypatch
        self.now = FakeClock(at)
        self.source = ScriptedSource(rates={'HKD': fx_rate('HKD', '0.92', at=self.now.now()), 'USD': fx_rate('USD', '7', at=self.now.now())})
        self.runtime = fake_runtime(self.now, self.source)
        set_market_runtime(self.runtime)
        self.clock, self.spoke, self.behind, self.asked_for = self.runtime.clock, None, {}, []
        self._records = {}
        monkeypatch.setattr(service.trade_review, 'load_records', self.records)
        monkeypatch.setattr(check, 'papers', lambda records: records.papers)
        monkeypatch.setattr(check, '_with_funds', lambda today: frozenset())
        monkeypatch.setattr(check, '_prices_stamp', self.stamp)
        monkeypatch.setattr(check, '_market', self.market)
        monkeypatch.setattr(evening, 'looked', lambda: self.spoke)
        check.forget()

    def close(self):
        check.forget()
        set_market_runtime(None)

    # -- what is on record

    def stock(self, ticker):
        return next(one for one in self.stocks if one.ticker == ticker)

    def books(self, ticker, *trades):
        self.stock(ticker).trades.extend(trades)
        self._records.clear()

    def corrects(self, ticker, *trades):
        self.stock(ticker).trades[:] = trades
        self._records.clear()

    def records(self, today, directory=None):
        if today not in self._records:
            papers = [paper for paper in (self.paper(one, today) for one in self.stocks) if paper.buys or paper.sales]
            lines = [SimpleNamespace(key=paper.key, account=account, now=self.held(paper, account)) for paper in papers
                     for account in dict.fromkeys(trade.account for trade in (*paper.buys, *paper.sales))]
            self._records[today] = SimpleNamespace(today=today, lines=tuple(lines), accounts=(LONG, STUDY), papers=papers)
        return self._records[today]

    @staticmethod
    def paper(one, today):
        word, currency = WORDS[one.ticker.partition(':')[0]]
        known = [trade for trade in one.trades if trade.day <= today]
        splits = tuple((day, Decimal(str(ratio))) for day, ratio in one.more.get('splits', ()) if day <= today)
        buys = tuple(trade for trade in known if isinstance(trade, Buy))
        accounts = {trade.account for trade in known}
        return Booked(one.ticker, one.ticker, one.name, currency, word, buys, tuple(trade for trade in known if not isinstance(trade, Buy)), splits,
                      one.more.get('problem'), splits_of={account: splits for account in accounts})

    @staticmethod
    def held(paper, account):
        return check.held_before(paper, account, '9999-12-31')

    # -- the prices

    def stamp(self, clock):
        return tuple(str(last_settled_session(market, clock.local_date(market), clock.now())) for market in starts.MARKETS.values()), str(self.behind)

    def last(self, ticker):
        market = starts.MARKETS[WORDS[ticker.partition(':')[0]][0]]
        return last_settled_session(market, self.clock.local_date(market), self.clock.now()).strftime('%Y-%m-%d')

    def market(self, ticker, first, today, needs, clock):
        """As the store gives them: up to the last final close. ``behind``: {ticker: the last day that was fetched so far}."""
        self.asked_for.append(ticker)
        one, last = self.stock(ticker), self.last(ticker)
        fetched = min(last, self.behind.get(ticker, last))
        rows = [row for row in one.rows if row[0] <= fetched]
        if not rows:
            return None
        sessions = [day for day in one.more.get('sessions', [row[0] for row in one.rows]) if day <= (last if fetched == last else rows[-1][0])]
        table = pd.DataFrame([row[1:5] for row in rows], index=pd.DatetimeIndex([row[0] for row in rows]), columns=["open", "high", "low", "close"], dtype=float)
        found = MarketData.build(ticker, table.assign(volume=1e6), list(one.more.get("actions", ())), sessions=pd.DatetimeIndex(sessions))
        found.coverage = SimpleNamespace(ends_early=fetched < last, last_session=last, fetched_at=f'{fetched}T18:00:00+08:00', actions={'checked': True})
        return found

    # -- what he does

    def at(self, moment):
        self.now.set(moment)
        return self

    def chooses(self, spec, at=None, *, name='跌破就走', source='custom:s_1a2b3c4d', out=()):
        """As it is stored once he has confirmed it, without the dialog."""
        if at:
            self.at(at)
        accounts, tickers = [one for one in out if ':' not in one], [one for one in out if ':' in one]
        return store.add_version(confirmed_at=self.clock.now(), starts=starts.starts_at(self.clock.now(), self.clock), origin='own' if spec else 'stop',
                                 name=name if spec else None, rule=normalize_spec(spec) if spec else None, source=source if spec else None,
                                 accounts_out=accounts, tickers_out=tickers)

    def answers(self, subject, code, at=None):
        if at:
            self.at(at)
        return service.answer(subject, code, self.clock)['answers']

    # -- the evenings

    def run(self, day, at='17:30:41'):
        """What the evening run does, without its notification. Gives the state it saw."""
        self.at(f'{day} {at}')
        state = service.state(self.clock, day)
        rows = look.to_tell(state, store.told(), day)
        with desk_store.transaction() as db:
            store.put_told(db, rows)
        self.spoke = (day, self.clock.now().isoformat())
        return state

    def lives_until(self, day):
        """A run on every weekday after the last one."""
        first = date.fromisoformat(self.spoke[0] if self.spoke else self.clock.local_date().isoformat())
        state, one = None, first + timedelta(days=1)
        while one <= date.fromisoformat(day):
            if one.weekday() < 5:
                state = self.run(one.isoformat())
            one += timedelta(days=1)
        return state

    def state(self):
        return service.state(self.clock)

    def why(self, account=None):
        return service.why(account, self.clock)
