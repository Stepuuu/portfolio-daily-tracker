"""Dividends, splits and rights issues of one instrument, put together from what several sources say about each ex-date.

``CorporateAction``, ``growth_factors`` and ``adjust_frame`` are in ``backtesting.contracts``. Here is how the actions are made:

    a_stock     what is paid: Tencent's text on the bar, or Eastmoney's table of dividends; what the exchange did to the price: Sina's
                factor file; rights issues: Eastmoney's table. An ex-day only the factor file has: Eastmoney's table of capital
                changes tells a share reform (the holders got shares) from a reorganisation (creditors got them, the holder nothing)
    fund        Sina's file (exact cash and units), checked by Eastmoney's fund page, which also has the right day of a split
    hk          Sina's file and Eastmoney's table; Tencent's texts and Yahoo's list where both are silent (funds, REITs); rights
                and shares in kind are checked by the step they left in Yahoo's prices
    us          dividends as paid: Eastmoney, Tencent or Yahoo; true splits: Sina's file; a "split" of Yahoo that is none is a
                spin-off: the value that left the price, booked like cash

Three rules hold in every market. An event that one source alone has, while two others answered and would have it, is not booked, whatever
the price did that day (in the US the third is Sina's file, which has the days of the dividends and not the amounts). A cash dividend that one source has, while another one knows the dividends before and after it and
not this one, is booked only when the price fell by about its size. The same amount in two sources within TWIN_SESSIONS sessions is
one dividend, on the day the price fell. A list may lack what is younger than SETTLED days: then it says nothing about that day.

All amounts are per share held before the ex-date. A function gets the traded closes and one argument per source; None means that
the source did not answer. It returns ``Actions``: a list with what the check of the events needs to know beside it. Nobody's
adjusted prices are used as prices anywhere; Tencent's 前复权 of a fund serves to find an event only (``events_in_qfq``).
"""
from __future__ import annotations

import math
import re
import zlib
from dataclasses import dataclass, field, replace
from datetime import date, timedelta
from fractions import Fraction
from typing import Any, Dict, Iterable, List, Mapping, NamedTuple, Optional, Sequence, Tuple

import pandas as pd

from backtesting.contracts import CorporateAction, adjust_frame, growth_factors, merge_actions          # noqa: F401 (part of this module)
from backtesting.data import notices as notice_table, rates, sources, spin_offs as spin_off_table
from backtesting.data.sources import EASTMONEY, SINA, YAHOO, CapitalChange, FundPage, HkDividend, Rights, UsDividend, YahooChart
from core.texts import Msg, msg, packed, unpacked

TENCENT, COMPANY = "tencent", "company"
#: How the sources are called on the page.
SOURCE_LABELS = {TENCENT: msg("腾讯财经"), SINA: msg("新浪财经"), EASTMONEY: msg("东方财富"), YAHOO: msg("雅虎财经"),
                 COMPANY: msg("公司公告")}
SECOND_SOURCES = {"CN": SINA, "HK": YAHOO, "US": TENCENT}        # whose bars the traded prices are compared with: see second_source_of

HALF_TICK = 0.0051                       # yuan: the exchange's reference price is rounded to a cent
OWN_SHARES = 0.15                        # of the cash: how much less than is paid the exchange may take off the price (seen: 0.108)
HK_AGREE = 0.006                         # two Hong Kong figures are the same (relative): dollars were converted on different days
PEG = (7.70, 7.86)                       # Hong Kong dollars for one US dollar: the band is 7.75 to 7.85 since 2005, amounts are rounded
PEG_SEEN = (7.6, 8.0)                    # two amounts that far apart are one amount in two currencies, each rounded
RATE_AGREES = 0.05                       # other currencies: an amount converted at the average of the month is the same one
IN_KIND_SEEN = 0.002                     # of the price: a smaller step of Yahoo's prices may be rounding
US_AGREE = 6e-4                          # dollars
SAME_EVENT_DAYS = 120                    # a halt: the text sits on another day than the factor
TWIN_SESSIONS = 5                        # two sources date one dividend differently by so much at most
KNOWS_AROUND = 400                       # days: a source with a dividend that near on both sides would have this one too
SPIN_OFF_SEEN = 0.05                     # of the price: a spin-off that large leaves a step nobody can miss,
SPIN_OFF_STEP = 0.35                     # ... of at least this part of its value, or the source has taken it out of its prices already
SPLIT_SEEN = 0.2                         # (a logarithm) a split that far from the day's open is not in the price
SPLIT_STEP = 0.08                        # (a logarithm) a split that large shows on the day it counts from
SAME_VALUE = 0.2                         # two statements of what the shares of a spin-off are worth: they take different prices
LARGE_STEP = 0.25                        # of the price: a dividend worked out from the reference price alone is not believed above it
REORGANISED_STEP = 0.10                  # of the price: a reference price that fell further than this without a word about what the holder got is not to be guessed
SEEN_PAYMENT = 0.04                      # ... from which on a night without any fall denies it, if it is also this many ordinary nights:
SEEN_NIGHTS = 6
CALM_NIGHTS = 30                         # ... or this many ordinary nights, for a fund that hardly moves
SETTLED = 10                             # days after an ex-date by which a source that answers has it in its list
SLIPS = 2                                # so many adjusted bars on no line of their neighbours are wrong prices, and no events a day apart
SURE_BARS = 3                            # so many adjusted bars after an event, on one line, are no slip of a single price
QFQ_TICK = 0.001                         # yuan: the prices of a fund, traded and adjusted
LARGE_PAYMENT = 0.10                     # of the price: a payment that large, listed by one source only, is not left out with a remark
REFORMED = "2007-06-01"                  # the share reform was over: new shares without a list of dividends went to creditors since then
CAPITAL_NEAR = 7                         # days between an ex-date and its row in the table of capital changes
CAPITAL_RIGHTS = 25                      # ... of a rights issue, whose shares are counted when they are listed
CAPITAL_LATE = 60                        # days after which a change of the capital is in the table
INCOME_NEAR = 10                         # days: published income that begins or ends that far from a span covers it
WITHHELD = (0.69, 0.91)                  # what is left of a dividend after the tax a foreign country keeps (10 to 30 %)
#: Raise it with every change after which the same answers of the sources give other events, or the same events mean something else: what a
#: store holds is read anew then (``read_by``). 2: what the holder got and the exchange's reference price are two things, a reorganisation pays
#: nothing, spin-offs come from the companies' notices. 3: a spin-off lowers the price by its part of both companies, not by its value.
#: 4: what the holders of a reorganised company got comes from its notice or is not guessed; Hong Kong amounts are read in every currency and
#: Sina's counts where two differ; distributions in kind of Hong Kong; repayments of capital and splits no list has; the income of a money
#: fund by the day; an ex-day after the last bar waits for its day. 5: what two sources deny a third is not counted, and a page of Eastmoney that
#: contradicts the two others is no answer; the reference price of a company's notice counts before Sina's.
RULES = 5


#: What a note is about. ``no_amount`` makes the check of the events ``bad``; ``info``, ``known`` and ``table`` are only shown; the others make
#: it ``warn``. left_out: something was paid by the word of one source and is not in the result. unpaid: the reference price was lowered and
#: the holder got nothing. known: an event a company's notice explains. blind, table: spin-offs cannot be seen, or those of a table only; a
#: table is no doubt about a stock.
NOTE_KINDS = ("no_amount", "left_out", "unchecked", "unpaid", "spin_off", "blind", "table", "known", "info")


@dataclass(frozen=True)
class Note:
    """One thing about the events the user should know."""
    kind: str                            # of NOTE_KINDS. no_amount: something happened and nobody says what a holder got
    text: str
    day: Optional[str] = None
    amount: Optional[float] = None       # of a payment that was not counted: per share, in ``currency``
    currency: Optional[str] = None
    income: str = ""                     # of a money market fund: "2024-01-02 0.5512 2024-01-03 0.5430 ...", yuan for 10,000 units

    def to_dict(self) -> Dict[str, Any]:
        more = {name: getattr(self, name) for name in ("amount", "currency", "income") if getattr(self, name)}
        return {"kind": self.kind, "day": self.day, "text": packed(self.text), **more}

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "Note":
        return cls(str(data["kind"]), unpacked(data["text"]), data.get("day"), data.get("amount"), data.get("currency"), data.get("income") or "")


def money_fund(income: Optional[pd.Series] = None) -> Note:
    """What to know of a money market fund whose income is not in its price. ``income``: yuan for 10,000 units by day, None when nobody told it.
    The sum is worked out for the days that are asked for: ``for_days``."""
    days = () if income is None else (f"{day:%Y-%m-%d} {value:g}" for day, value in income.items())
    return Note("blind", msg("这是货币基金：收益每天按份额发给持有人，不在价格里，所以这里算出的收益接近 0%，不是它真实的收益。"), income=" ".join(days))


def money_fund_text(notes: Iterable[Note], first: str, last: str) -> Optional[str]:
    """The sentence of a money market fund with the income of exactly [first, last]: bought on the first day, sold on the last one. Without the
    sum when the published days do not cover the span. None: no such fund."""
    note = next((note for note in notes if note.income), None)
    if note is None:
        return next((note.text for note in notes if note.kind == "blind" and str(note.text) == str(money_fund().text)), None)
    words = note.income.split(" ")
    days = dict(zip(words[::2], map(float, words[1::2])))
    inside = [value for day, value in days.items() if first <= day < last]
    if not inside or _apart(min(days), first) > INCOME_NEAR and min(days) > first or _apart(max(days), last) > INCOME_NEAR and max(days) < last:
        return note.text
    return msg("{said}按公布的每万份收益，{first} 到 {last} 合计约 {income}%。", said=note.text, first=first, last=last, income=f"{sum(inside) / 100:.2f}")


def for_days(notes: Iterable[Note], first: str, last: str) -> List[Note]:
    """The notes as they read for the days [first, last] of a run: the sentence of a money market fund has the income of these days."""
    notes = list(notes)
    said = money_fund_text(notes, first, last)
    return [replace(note, text=said) if note.income and said else note for note in notes]


def second_source_of(market: str) -> Optional[str]:
    """Whose bars the traded prices of ``market`` are compared with. None: nobody's."""
    return SECOND_SOURCES[market] if market != "HK" or sources.YAHOO_ASKED else None


def read_by(market: str, code: str) -> str:
    """By what the events of an instrument are read today, kept beside them in the store: RULES, and what the tables made of notices say about
    it, so that a row added there reaches the stored events too."""
    given = [sorted(rows.items()) for rows in (spin_off_table.of(code, market), notice_table.reorganisations(code) if market == "CN" else {},
                                               notice_table.others(market, code)) if rows]
    return str(RULES) if not given else f"{RULES}.{zlib.crc32(repr(given).encode()):08x}"


class Actions(List[CorporateAction]):
    """The corporate actions of a span, oldest first, and how they were found. An empty one says: asked, and there are none."""

    def __init__(self, items: Iterable[CorporateAction] = (), *, answered: Sequence[str] = (), silent: Sequence[str] = (),
                 notes: Sequence[Note] = (), fetched_at: Optional[str] = None, unsettled: Sequence[str] = ()):
        super().__init__(items)
        self.unsettled = tuple(unsettled)            # mainland: ex-days that only the table of capital changes can explain
        self.answered, self.silent = tuple(answered), tuple(silent)      # sources that answered, and that were asked in vain
        self.notes, self.fetched_at = list(notes), fetched_at

    def within(self, first: str, last: str) -> "Actions":
        """Those with an ex-date after ``first`` (the first bar: nothing before it is held) up to ``last``."""
        return Actions([item for item in self if first < item.ex_date <= last], answered=self.answered, silent=self.silent,
                       notes=[note for note in self.notes if note.day is None or first < note.day <= last], fetched_at=self.fetched_at)


def in_doubt(items: Iterable[CorporateAction], notes: Iterable[Any], silent: Sequence[str] = ()) -> bool:
    """Whether asking the sources again can change what is known: one was silent or could not be used, something was not counted, or an event
    stands on one source. ``notes``: Note, or its ``to_dict``. What a notice says, or what no source ever tells, is no reason to ask."""
    kinds = {note["kind"] if isinstance(note, Mapping) else note.kind for note in notes}
    return bool(silent) or not kinds.isdisjoint(("no_amount", "left_out", "unchecked")) or any(not item.checked for item in items)


def with_the_tables(market: str, code: str, raw: pd.DataFrame, items: Iterable[CorporateAction], notes: Iterable[Note] = ()) -> Actions:
    """Stored events that were read by older rules and cannot be read anew, because nobody answers, with the days that our own tables of notices
    know: these need no source. Such a day is corrected, or refused by its note; every other event stays. ``raw``: the traded bars."""
    items, notes = sorted(items, key=lambda item: item.ex_date), list(notes)
    told = notice_table.reorganisations(code) if market == "CN" else notice_table.others(market, code)
    given, bars = spin_off_table.of(code, market), raw[raw["volume"] > 0]
    rows = [day for day in sorted({*told, *given}) if len(bars) and _Closes(bars).days[0] < day <= _Closes(bars).days[-1]]
    for day in rows:
        old = next((item for item in items if item.ex_date == day), None)
        if market == "CN":
            closes = _Closes(bars)
            words = {item.ex_date: Text(cash=item.cash) for item in items if item.cash and (TENCENT in item.sources or item.sources[:1] == (EASTMONEY,))}
            factors = {item.ex_date: item.reference_factor for item in items if item.reference_factor}
            left = {*words, *factors}
            when, found = next(iter(_announced(closes, {day: told[day]}, words, factors).items()))
            gone = (left - {*words, *factors}) | {when}
            action, note = _by_the_notice(when, closes.base(when), True, *found)
            new, said = [action] if action.cash or action.share_ratio or action.reference_factor is not None else [], [note] if note else []
        else:
            cash, ratio, pay = (round(old.cash - old.spun, 6) if old.spun or "spin_off" not in old.kinds else 0.0, old.share_ratio, old.pay_date) if old else (0.0, 0.0, None)
            here = lambda table: {day: table[day]} if day in table else {}                       # noqa: E731
            if market == "US":
                known = us(bars, None, {day: ratio}, {day: sources.UsDividend(cash, 0.0, pay)} if cash else {}, {day: Text(cash=cash, shares=ratio)}, here(given), here(told))
            else:
                known = hk(bars, None, {day: (cash, ratio)}, {day: HkDividend(cash, ratio, (), pay, "")}, None, here(given), here(told))
            gone, new, said = {day}, [replace(item, sources=tuple(dict.fromkeys((*(old.sources if old else ()), COMPANY)))) for item in known], \
                [note for note in known.notes if note.day]
        items = sorted([item for item in items if item.ex_date not in gone] + new, key=lambda item: item.ex_date)
        notes = [note for note in notes if note.day not in gone] + said
    return Actions(items, notes=notes)


def adjusted(raw: pd.DataFrame, actions: Iterable[CorporateAction], mode: str) -> pd.DataFrame:
    """``adjust_frame`` for bars that may hold halted days (volume 0, one price): the factors come from the traded days, and a
    halted day keeps the factor of the day before, so that its price stays flat."""
    idle = (raw["volume"] == 0) & raw[["open", "high", "low"]].eq(raw["close"], axis=0).all(axis=1)
    if not idle.any() or idle.all():
        return adjust_frame(raw, actions, mode)
    traded = raw[~idle]
    out = adjust_frame(traded, actions, mode)
    factor = (out["close"] / traded["close"]).reindex(raw.index).ffill().bfill()
    attrs = out.attrs
    out = out.reindex(raw.index)
    for name in ("open", "high", "low", "close"):
        out.loc[idle, name] = raw.loc[idle, name] * factor[idle]
    kept = [name for name in raw.columns if name not in ("open", "high", "low", "close", "pct_change", "vwap")]
    out.loc[idle, kept] = raw.loc[idle, kept]
    if "pct_change" in out:
        out["pct_change"] = (out["close"] / out["close"].shift(1) - 1) * 100
    out.attrs.update(attrs)
    return out


# ------------------------------------------------------------------ #
#  Small tools
# ------------------------------------------------------------------ #

class _Closes:
    """The traded closes: what the price was before a day, and the reference an earlier event of the same gap left."""

    def __init__(self, raw: pd.DataFrame):
        self.days = [day.strftime("%Y-%m-%d") for day in raw.index]
        self.close = raw["close"].to_numpy(dtype=float)
        self.open = raw["open"].to_numpy(dtype=float)
        self.middle = ((raw["high"] + raw["low"]) / 2).to_numpy(dtype=float)
        self.index = pd.Index(self.days)
        self._left: Dict[int, float] = {}

    def position(self, day: str) -> int:
        """The first bar on or after ``day``."""
        return int(self.index.searchsorted(day))

    def before(self, day: str) -> Optional[float]:
        at = self.position(day)
        return float(self.close[at - 1]) if at > 0 else None

    def base(self, day: str) -> Optional[float]:
        """What an event of ``day`` is applied to: the close before, or what the last event since that close left of it."""
        at = self.position(day)
        return self._left.get(at, self.before(day))

    def book(self, action: CorporateAction) -> None:
        """The next event of the same gap starts from the exchange's reference price, as the factors of the sources do."""
        at, base = self.position(action.ex_date), self.base(action.ex_date)
        if base is not None:
            self._left[at] = base * action.limit_factor(base)

    def near(self, one: str, other: str) -> bool:
        """At most TWIN_SESSIONS sessions lie between the two days. Before the first bar nobody knows the sessions: there the days are counted."""
        if min(one, other) < self.days[0] and _apart(one, other) > 2 * TWIN_SESSIONS:
            return False
        return abs(self.position(one) - self.position(other)) <= TWIN_SESSIONS

    def night(self, day: str) -> float:
        """By how much an ordinary night around ``day`` moves the price."""
        at = self.position(day)
        others = [place for place in range(max(1, at - 60), min(len(self.days), at + 61)) if place != at]
        moved = pd.Series([abs(self.open[place] / self.close[place - 1] - 1) for place in others], dtype=float).median()
        return (self.base(day) or 0.0) * float(moved) if others else 0.0

    def stepped(self, day: str, amount: float) -> bool:
        """The first trade from ``day`` on was lower by about ``amount``, and an ordinary night does not move the price that far."""
        at, base = self.position(day), self.base(day)
        if base is None or at >= len(self.days) or amount <= 0:
            return False
        night, fall = self.night(day), base - self.open[at]
        return amount >= 2 * night and 0.5 * amount <= fall <= 1.5 * amount + 2 * night

    def denies(self, day: str, amount: float, calm: bool = False) -> bool:
        """So much would have been seen in the price, and it did not fall by a quarter of it: nobody was paid that. Eastmoney's page of 512890 listed
        two payments of 17 % and 9 % for some minutes on 2026-12-27. ``calm``: also a smaller one, when an ordinary night hardly moves the price."""
        at, base = self.position(day), self.base(day)
        if base is None or at >= len(self.days) or base - self.open[at] >= 0.25 * amount:
            return False
        night = self.night(day)
        return amount >= max(SEEN_PAYMENT * base, SEEN_NIGHTS * night) or calm and amount >= CALM_NIGHTS * night > 0

    def unsplit(self, day: str, ratio: float) -> bool:
        """The first trade from ``day`` on was where it had been before, and not where so many new shares (``ratio`` for each old one) put it."""
        at, base = self.position(day), self.base(day)
        if base is None or at >= len(self.days) or ratio <= -1:
            return False
        moved = math.log(self.open[at] / base)
        return abs(math.log1p(ratio)) >= SPLIT_STEP and abs(moved) < abs(moved + math.log1p(ratio)) / 4

    def day_of(self, days: Sequence[str], amount: float) -> Optional[str]:
        """On which of the days the price fell by about ``amount``; None when that cannot be seen."""
        seen = [day for day in days if self.stepped(day, amount)]
        return min(seen, key=lambda day: abs(self.base(day) - self.open[self.position(day)] - amount)) if seen else None

    def falls(self, day: str, amount: float) -> bool:
        """The first trade from ``day`` on was at least ``amount`` below what it was before."""
        at, base = self.position(day), self.base(day)
        return base is not None and at < len(self.days) and self.open[at] <= base - amount

    def fits(self, day: str, reference: float, limit: float = 0.21) -> bool:
        """The bar of ``day`` could have been traded from this reference price."""
        at = self.position(day)
        return at < len(self.days) and all(abs(price / reference - 1) <= limit for price in (self.open[at], self.close[at]))


def _listed_until(closes: _Closes, today: Optional[str]) -> str:
    """The last day of which every source that answered ``today`` knows the events. Without it: as if asked on the day of the last bar."""
    return (date.fromisoformat(today or closes.days[-1]) - timedelta(days=SETTLED)).isoformat()


def _would_have(days: Iterable[str], day: str, settled: str) -> bool:
    """A source that answered with these events has one of ``day`` too, if there was one: it knows a later one, or had the time to list it."""
    return day <= settled or any(other > day for other in days)


def _apart(one: str, other: str) -> int:
    return abs((date.fromisoformat(one) - date.fromisoformat(other)).days)


def exact_ratio(value: float, within: float = 1e-8, most: int = 200) -> float:
    """``value`` as the simple fraction it was rounded from (0.333333 is 1/3): shares are counted with it."""
    simple = Fraction(value).limit_denominator(most)
    return float(simple) if abs(float(simple) - value) <= within * max(1.0, abs(value)) else round(value, 10)


def _knows_around(days: Iterable[str], day: str) -> bool:
    """A source with these dividends has some shortly before and shortly after ``day``: it would have one of this day too."""
    near = [other for other in days if _apart(other, day) <= KNOWS_AROUND]
    return any(other < day for other in near) and any(other > day for other in near)


def _denies(source: str, days: Optional[Iterable[str]], day: str, settled: str) -> bool:
    """A source with these events would have one of ``day`` too, and has none. A list may begin later than the stock, so it must know an older one.
    Tencent writes its events on the bars it was asked for, which may begin the day before: with it one shortly after will do."""
    if not days or not _would_have(days, day, settled):
        return False
    return any(other < day or source == TENCENT and _apart(other, day) <= KNOWS_AROUND for other in days)


def _not_counted(day: str, figures: Mapping[str, Optional[float]], lacking: Iterable[str], currency: str, base: Optional[float] = None) -> Note:
    """A payment one source lists and another one, which would have it, does not. One that is a large part of the price
    (``base``) decides the result, so it is no remark: nobody can say whether the holder got it."""
    amount = next(value for value in figures.values() if value)
    told = dict(day=day, source=_labels(name for name, value in figures.items() if value), money=money_of(currency), others=_labels(lacking), cash=f"{amount:.4g}")
    if base is not None and amount > LARGE_PAYMENT * base:
        return Note("no_amount", msg("{day}：只有{source}有一笔分红（每股 {cash} {money}，是股价的 {share}），{others}没有这一次，当天的价格也没有相应下跌。"
                                     "这么大的一笔有没有发，分不清，所以没有采用。", share=f"{amount / base:.0%}", **told), day, amount, currency)
    return Note("left_out", msg("{day}：只有{source}有一笔分红（每股 {cash} {money}），{others}没有这一次，当天的价格也没有相应下跌，没有计入。", **told), day, amount, currency)


def _denied(closes: _Closes, action: CorporateAction, source: str, others: Iterable[str], currency: str) -> Note:
    """An event of one source that two others would have and do not have. Only a large payment by which the price did fall is no plain case: then
    nobody can say what the holder got."""
    told, base = dict(day=action.ex_date, source=SOURCE_LABELS[source], others=_labels(others)), closes.base(action.ex_date)
    if not action.share_ratio and base and action.cash > LARGE_PAYMENT * base and closes.stepped(action.ex_date, action.cash):
        return Note("no_amount", msg("{day}：只有{source}有一笔分红（每股 {cash} {money}，是股价的 {share}），{others}都没有这一次，当天的价格却跌了差不多这么多。"
                                     "这么大的一笔有没有发，分不清，所以没有采用。", cash=f"{action.cash:.4g}", money=money_of(currency),
                                     share=f"{action.cash / base:.0%}", **told), action.ex_date, action.cash, currency)
    if action.share_ratio:
        return Note("left_out", msg("{day}：只有{source}有这一次（{what}），{others}都没有，没有计入。", what=describe(action, currency), **told), action.ex_date)
    return Note("left_out", msg("{day}：只有{source}有一笔分红（每股 {cash} {money}），{others}都没有这一次，没有计入。", cash=f"{action.cash:.4g}",
                                money=money_of(currency), **told), action.ex_date, action.cash, currency)


def _same_dividend(day: str, other: str) -> Note:
    return Note("info", msg("{day}：同一笔分红有来源写成 {other}，只计一次。", day=day, other=other), day)


def _kinds(cash: float = 0.0, shares: float = 0.0, rights: float = 0.0) -> Tuple[str, ...]:
    return tuple(kind for kind, there in (("cash", cash > 0), ("bonus", 0 < shares < 1), ("split", shares >= 1 or shares < 0),
                                          ("rights", rights > 0)) if there)


def _figures(found: Mapping[str, Any]) -> str:
    """新浪财经 0.25，东方财富 0.3, or with words for an amount: 腾讯财经 0.18 美元"""
    return msg("，").join(msg("{source} {figure}", source=SOURCE_LABELS[name], figure=f"{value:.6g}" if isinstance(value, (int, float)) else value)
                        for name, value in found.items() if value is not None)


def _labels(names: Iterable[str]) -> str:
    return msg("、").join(SOURCE_LABELS.get(name, name) for name in names)


def money_of(currency: str) -> str:
    """The unit of an amount in words."""
    return {"CNY": msg("元"), "HKD": msg("港元"), "USD": msg("美元"), "GBP": msg("英镑"), "EUR": msg("欧元"), "CAD": msg("加拿大元"), "AUD": msg("澳元"),
            "SGD": msg("新加坡元"), "JPY": msg("日元")}.get(currency, currency)


def describe(action: CorporateAction, currency: str = "CNY") -> str:
    """The event in words: 每股分红 28 元；每 10 股多得 4 股."""
    money = money_of(currency)
    if "unpaid" in action.kinds and not (action.cash or action.share_ratio or action.rights_ratio):
        if (action.reference_factor or 0) > 1:
            return msg("价格参考上调，持有人的股数没有变")
        return msg("价格参考下调，持有人没有收到股份或现金（公司重整，按公司公告）") if COMPANY in action.sources else \
            msg("价格参考下调，没有查到持有人收到了什么，按没有收到计算（多见于破产重整）")
    figure = lambda value: f"{value:.6g}"        # noqa: E731
    parts = []
    beside = round(action.cash - action.spun, 6) if action.spun else 0.0             # a dividend on the day of a spin-off
    if beside > 0:
        parts.append(msg("每股分红 {cash} {money}", cash=figure(beside), money=money))
    if action.cash and "spin_off" in action.kinds:
        parts.append(msg("分拆：每股约值 {cash} {money}", cash=figure(action.spun or action.cash), money=money))
    elif action.cash and "in_kind" in action.kinds:
        parts.append(msg("派发实物：每股约值 {cash} {money}", cash=figure(action.cash), money=money))
    elif action.cash:
        parts.append(msg("每股分红 {cash} {money}", cash=figure(action.cash), money=money))
    if action.share_ratio:
        whole = 1 + action.share_ratio
        if action.share_ratio < 0:
            parts.append(msg("合并：{count} 股变 1 股", count=figure(1 / whole)))
        elif "split" in action.kinds:
            parts.append(msg("拆分：1 股变 {count} 股", count=figure(whole)))
        else:
            parts.append(msg("每 10 股多得 {count} 股", count=figure(action.share_ratio * 10)))
    if action.rights_ratio:
        parts.append(msg("配股：每 10 股可买 {count} 股，每股 {price} {money}（新股晚几天才上市，这里从除权日起就能卖）", count=figure(action.rights_ratio * 10),
                         price=figure(action.rights_price), money=money))
    return msg("；").join(parts) if parts else msg("除权，没有金额")


# ------------------------------------------------------------------ #
#  Tencent's texts
# ------------------------------------------------------------------ #

@dataclass(frozen=True)
class Text:
    """What Tencent's row says about one ex-date, per share held before it."""
    cash: float = 0.0                    # in the currency of the quote
    shares: float = 0.0
    rights: Tuple[float, float] = (0.0, 0.0)     # ratio, price (Hong Kong); the mainland's are in another table
    dollars: float = 0.0                 # Hong Kong: stated in US dollars only
    foreign: Tuple[Tuple[str, float], ...] = ()      # Hong Kong: stated in other currencies only, (currency, amount)
    bare: float = 0.0                    # Hong Kong: an amount without a currency
    in_kind: bool = False
    empty: bool = False                  # mainland: a date without a text is a rights issue
    special: float = 0.0                 # mainland: of the shares, those of a 特别转增, which often go to others than the holders
    unread: str = ""                     # what is left of the text after everything known was taken out
    record: Optional[str] = None
    pay: Optional[str] = None
    text: str = ""


def _add(values: Iterable[str], over: int = 1) -> float:
    return float(sum((Fraction(value) for value in values), Fraction(0)) / over)


def _events(rows: Iterable[Any]) -> Iterable[Mapping[str, str]]:
    for row in rows:
        event = row.event
        if event and re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(event.get("cqr") or "")):
            yield event


def _maybe(day: Any) -> Optional[str]:
    return day if isinstance(day, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", day) else None


_A_CASH, _A_SHARES = re.compile(r"10派([\d.]+)元"), re.compile(r"10[送转]([\d.]+)股")


def a_texts(rows: Iterable[Any]) -> Dict[str, Text]:
    """{ex-date: text} of mainland bars. The ex-date is the event's own: after a halt the text sits on the first bar traded. A
    special dividend is a second amount in the same text, so all of them are added up."""
    out = {}
    for event in _events(rows):
        text = str(event.get("FHcontent") or "")
        rest = re.sub(r"增加特别派息|增加特别转增|[,，;；\s]", "", _A_SHARES.sub("", _A_CASH.sub("", text)))
        out[event["cqr"]] = Text(cash=_add(_A_CASH.findall(text), 10), shares=_add(_A_SHARES.findall(text), 10), empty=not text,
                                 special=_add(_A_SHARES.findall("".join(text.split("特别转增")[1:])), 10),
                                 unread=rest, record=_maybe(event.get("djr")), text=text)
    return out


_HK_MONEY = re.compile(r"([\d.]+)\s*(港元|美元)|(港币|美元)\s*([\d.]+)\s*元")       # 末期息0.23港元，中期股息港币0.26元，末期息美元0.1元
_ANY = "|".join(name for name in sources.CURRENCIES if name != "美元")
_HK_FOREIGN = re.compile(rf"([\d.]+)\s*({_ANY})|({_ANY})\s*([\d.]+)\s*元")         # 末期息0.1724英镑，中期息人民币0.10元
_CHANGE = re.compile(r"每([\d.]+)股(?:拆分|合并|合)[成为]([\d.]+)股")


def _change(text: str) -> float:
    match = _CHANGE.search(text)
    return float(Fraction(match[2]) / Fraction(match[1]) - 1) if match else 0.0


def hk_texts(rows: Iterable[Any]) -> Dict[str, Text]:
    """{ex-date: text} of Hong Kong bars. ``HGcontent`` alone is a buy-back of the company: no event."""
    out = {}
    for event in _events(rows):
        paid, change, offer = (str(event.get(name) or "") for name in ("FHcontent", "hgcgContent", "ggContent"))
        if not (paid or change or offer):
            continue
        in_kind = "分派" in paid or "优先" in paid
        cash = dollars = bare = shares = 0.0
        foreign: Tuple[Tuple[str, float], ...] = ()
        if not in_kind:
            money = [(match[1] or match[4], match[2] or match[3]) for match in _HK_MONEY.finditer(paid)]
            cash = _add(value for value, unit in money if unit != "美元")
            dollars = _add(value for value, unit in money if unit == "美元")
            if not cash and not dollars:
                foreign = tuple((sources.CURRENCIES[match[2] or match[3]], float(match[1] or match[4])) for match in _HK_FOREIGN.finditer(paid))
            plain = re.search(r"息(?:每股)?([\d.]+)元(?!人民币)", paid)
            bare = float(plain[1]) if plain and not cash and not dollars and not foreign else 0.0
            shares = float(sum((Fraction(new) / Fraction(old) for old, new in sources.HK_SHARES.findall(paid)), Fraction(0)))      # 送 and 转增 of one day
        rights = re.search(r"供股\s*([\d.]+)股供([\d.]+)股[,，]每股([\d.]+)元", offer)
        out[event["cqr"]] = Text(
            cash=cash, dollars=dollars, foreign=foreign, bare=bare, shares=_change(change) or shares, in_kind=in_kind, pay=_maybe(event.get("paixiri")),
            rights=(float(Fraction(rights[2]) / Fraction(rights[1])), float(rights[3])) if rights else (0.0, 0.0),
            text=" ".join(filter(None, (paid, change, offer))))
    return out


def us_texts(rows: Iterable[Any]) -> Dict[str, Text]:
    out = {}
    for event in _events(rows):
        paid, change = str(event.get("FHcontent") or ""), str(event.get("hgcgContent") or "")
        out[event["cqr"]] = Text(cash=_add(re.findall(r"([\d.]+)美元", paid)), shares=_change(change), text=" ".join(filter(None, (paid, change))))
    return out


# ------------------------------------------------------------------ #
#  Mainland stocks
# ------------------------------------------------------------------ #

def a_stock(raw: pd.DataFrame, texts: Optional[Mapping[str, Text]], factors: Optional[Mapping[str, float]],
            rights: Optional[Mapping[str, Rights]] = None,
            table: Optional[Mapping[str, Tuple[float, float]]] = None, capital: Optional[Sequence[CapitalChange]] = None,
            exchange: str = "SHE", told: Optional[Mapping[str, notice_table.Reorganisation]] = None, leapt: Sequence[str] = (),
            today: Optional[str] = None) -> Actions:
    """``factors``: Sina's reference price / previous close by ex-date. ``table``: Eastmoney's dividends, a third opinion: it lacks
    special dividends, so it can settle a doubt but never raises one, and it stands in for a text that is missing. ``texts`` None: the
    bars came from somebody else, then the table says what was paid. ``capital``: Eastmoney's changes of the share capital; None:
    not asked. The answer names the days that need it (``Actions.unsettled``). ``exchange``: SHA or SHE. ``told``: what companies announced
    of their reorganisation (data/notices.py); it is right where the sources say something else or nothing. ``leapt``: days without an event that
    opened outside their limits; new shares made just before one of them are a reorganisation no source lists. An ex-day after the last bar is
    left for the day it is traded."""
    closes, out, notes, unsettled = _Closes(raw), [], [], []
    last, every, silent, settled, listed = closes.days[-1], factors, factors is None, _listed_until(closes, today), table
    here = lambda rows: None if rows is None else {day: row for day, row in rows.items() if day <= last}        # noqa: E731
    texts, factors, table, rights = here(texts), here(factors) or {}, here(table), here(rights)
    paid, who = _said(closes, texts, factors, rights, table)
    announced = _announced(closes, told or {}, paid, factors)
    _in_one_price(closes, paid, factors, rights)
    factors, moved = _dated_alike(closes, paid, who, factors)
    notes += moved
    for day in sorted(set(paid) | set(factors) | set(announced)):
        text, factor, base = paid.get(day), factors.get(day), closes.base(day)
        if base is None:
            continue
        if text is None and any(_same_gap(closes, day, other) and other not in factors for other in paid if other != day):
            continue                             # the same event a few days apart, taken at the day of the text
        if day in announced:
            action, note = _by_the_notice(day, base, silent, *announced[day])
            notes += [note] if note else []
        elif text is None:
            action, note, known = _nobody_said(closes, day, base, factor, capital)
            unsettled += [] if known else [day]
            lacking = [name for name, days in ((TENCENT, texts), (EASTMONEY, listed)) if days and (_knows_around(days, day) or closes.denies(day, action.cash))] \
                if action.kinds == ("cash",) else []
            if lacking and not closes.stepped(day, action.cash):         # worked out from Sina's factor alone
                notes.append(_not_counted(day, {SINA: action.cash}, lacking, "CNY", base))
                continue
            notes += [note] if note else []
        else:
            if factor is None:
                factor = next((factors[other] for other in factors if other not in paid and _same_gap(closes, day, other)), None)
            offer = _offer(day, text, rights, texts is None)
            action = CorporateAction(
                day, cash=text.cash, share_ratio=text.shares, rights_ratio=offer.ratio if offer else 0.0,
                rights_price=offer.price if offer else 0.0, record_date=text.record)
            if factor is None and not silent and action.cash and not (action.share_ratio or action.rights_ratio) \
                    and (who[day] == EASTMONEY or day not in (table or {})):           # one source has it, and Sina's file has no such day
                # A file or table without any event says nothing (688036, 688111: Sina's is empty), and a step below a cent does not show in Sina's.
                if who[day] == TENCENT and every and listed and action.cash > HALF_TICK and _would_have(every, day, settled) and _would_have(listed, day, settled):
                    notes.append(_denied(closes, action, TENCENT, (SINA, EASTMONEY), "CNY"))
                    continue
                if (_knows_around(every, day) or closes.denies(day, action.cash)) and not closes.stepped(day, action.cash):
                    notes.append(_not_counted(day, {who[day]: action.cash}, (SINA,), "CNY", base))
                    continue
            official = _official(closes, day, base, action, capital, exchange)
            action, note = _settled(closes, day, base, action, factor, (table or {}).get(day), who[day], silent, text, official)
            notes += [note] if note else []
            if text.unread:
                notes.append(Note("unchecked", msg("{day}：没有完全读懂除权说明“{text}”。", day=day, text=text.text), day))
            if text.empty and offer is None and texts is not None:
                notes.append(Note("no_amount", msg("{day}：有除权但没有说明，也没有查到配股。", day=day), day))
        if action.cash or action.share_ratio or action.rights_ratio or action.reference_factor is not None:
            closes.book(action)
            out.append(replace(action, kinds=action.kinds or _kinds(action.cash, action.share_ratio, action.rights_ratio)))
    taken = {closes.position(day) for day in (*paid, *factors, *announced)}
    notes += filter(None, (_leapt(closes, day, capital or ()) for day in leapt if closes.position(day) not in taken))
    return Actions(out, notes=notes, unsettled=unsettled)


# -- what a company announced of its reorganisation ------------------ #

def _announced(closes: _Closes, told: Mapping[str, notice_table.Reorganisation], paid: Dict[str, Text],
               factors: Dict[str, float]) -> Dict[str, Tuple[notice_table.Reorganisation, Optional[Text], Optional[float]]]:
    """{day: (the row, the words and the factor of the sources for the same event)}. Both are taken out of ``paid`` and ``factors``: the row says
    what happened. They belong to it when no trade lies between the days, or when a factor a few sessions beside it gives the announced price."""
    out = {}
    for day, row in told.items():
        base = closes.before(day)
        if base is None or day > closes.days[-1]:
            continue
        same = lambda other: closes.position(other) == closes.position(day)                             # noqa: E731
        beside = lambda other: closes.near(other, day) and row.reference is not None and closes.base(other) is not None \
            and abs(factors[other] * closes.base(other) - row.reference) <= 2 * HALF_TICK               # noqa: E731
        priced = next((other for other in sorted(factors) if same(other) or beside(other)), None)
        words = next((other for other in sorted(paid) if same(other) or other == priced), None)
        factor, text = factors.pop(priced, None) if priced else None, paid.pop(words, None) if words else None
        out[priced or day] = (row, text, factor)
    return out


def _by_the_notice(day: str, base: float, silent: bool, row: notice_table.Reorganisation, text: Optional[Text],
                   factor: Optional[float]) -> Tuple[CorporateAction, Optional[Note]]:
    """The event of a day of which the company said what an ordinary holder got: new shares, or nothing. ``silent``: Sina did not answer, so
    nobody says whether the exchange lowered its reference price; a file that was read and lacks the day says that it did not. The reference
    price of the notice counts before Sina's: 000564 opened at 1.71 on 2021-12-31, locked 5 % below 1.80, and Sina's file says 1.336."""
    stated = row.reference / base if row.reference else None
    sources = (COMPANY,) + ((SINA,) if factor is not None and (stated is None or abs(stated - factor) * base <= 2 * HALF_TICK) else ())
    factor = stated if stated is not None else factor if factor is not None else None if silent else 1.0
    cash = round((text.cash if text and text.cash < base else 0.0) + row.cash, 10)
    if row.shares == 0 and not cash and factor is not None and factor >= 1:
        factor = None                            # nothing for the holder, and the price was not lowered either: no event
    if row.shares is None:
        return CorporateAction(day, cash=cash, reference_factor=factor, kinds=("cash",) if cash else ("unpaid",), sources=sources), Note("no_amount", msg(
            "{day}：公司重整，公告说大股东以外的持有人分到了新股，但没有写每股分到多少。查不到确切的数，所以没有采用。", day=day), day)
    action = CorporateAction(day, cash=cash, share_ratio=row.shares, reference_factor=factor, sources=sources, checked=True,
                             kinds=(("cash",) if cash else ()) + (("bonus",) if row.shares else ()) or ("unpaid",))
    if row.shares:
        return action, Note("known", msg("{day}：公司重整时新增了股份，普通持有人每 10 股分到 {count} 股（取自公司公告），已计入。控股股东等公告里另作安排的人不在内。", day=day,
                                         count=f"{row.shares * 10:.6g}"), day)
    if factor is None:
        return action, None
    return action, Note("known", msg("{day}：公司重整，除权价下调 {share}。公司公告说新股全部给了债权人和投资人，所以按持有人没有收到股份或现金计算。", day=day,
                                     share=f"{1 - factor:.1%}"), day)


def _of_a_reorganisation(day: str, fall: float, row: CapitalChange, unpaid: CorporateAction, leapt: bool = False) -> Tuple[CorporateAction, Note]:
    """New shares, no list of dividends that has them and no notice that was read: most went to creditors, and some plans give the small holders
    a part. How far the price fell tells nothing (600179: 6 %, and 3.6 new shares for 10): what the holder may have got is refused when it can be
    more than REORGANISED_STEP of the shares, else it is booked as nothing, and said."""
    grown = f"{row.growth:.0%}" if row.growth else msg("一部分")
    what = msg("开盘价超出了当天的涨跌停，停牌前后股本增加了 {growth}", growth=grown) if leapt else \
        msg("除权价下调 {share}，股本同时增加了 {growth}", share=f"{fall:.1%}", growth=grown)
    if max(fall, 1.0 if row.growth is None else row.growth) > REORGANISED_STEP:
        return unpaid, Note("no_amount", msg(
            "{day}：{what}，却没有分红送股的记录：多半是破产重整。新股一般给债权人和投资人，有的方案也分一部分给小股东。整理过的 {count} 次重整公告（查到 {read}）里"
            "没有这一次，分不清持有人有没有收到，所以没有采用。", day=day, what=what, count=notice_table.count(), read=notice_table.read_on()), day)
    return unpaid, Note("unpaid", msg(
        "{day}：{what}，却没有分红送股的记录：多半是破产重整。有的方案会分一部分新股给小股东；这一次没有查到，按没有收到计算，没有核对。", day=day, what=what), day)


def _leapt(closes: _Closes, day: str, capital: Sequence[CapitalChange]) -> Optional[Note]:
    """A day that opened outside its limits, and new shares made since the last trade: an ex-day no source lists. None when none were made."""
    at, base = closes.position(day), closes.base(day)
    if base is None or at >= len(closes.days):
        return None
    since = max(CAPITAL_NEAR, _apart(closes.days[at - 1], day) + 1)
    made = [row for row in capital if re.search(r"转增|送股", row.reason) and (row.growth or 0) > 0 and _apart(row.day, day) <= since]
    fall = max(0.0, 1 - closes.open[at] / base)
    return _of_a_reorganisation(day, fall, made[-1], CorporateAction(day), leapt=True)[1] if made else None


def _said(closes: _Closes, texts: Optional[Mapping[str, Text]], factors: Mapping[str, float], rights: Optional[Mapping[str, Rights]],
          table: Optional[Mapping[str, Tuple[float, float]]]) -> Tuple[Dict[str, Text], Dict[str, str]]:
    """({ex-date: what was paid}, {ex-date: who says so}). A day Tencent has no words for and Eastmoney's table has is taken from there
    when Sina has the day too, unless it is a dividend Tencent dates otherwise."""
    listed = {day: Text(cash=cash, shares=shares) for day, (cash, shares) in (table or {}).items()}
    if texts is None:
        paid = dict(listed)
        paid.update({day: replace(paid.get(day, Text()), empty=True) for day in rights or {}})
        return paid, dict.fromkeys(paid, EASTMONEY)
    paid, who = dict(texts), dict.fromkeys(texts, TENCENT)
    for day, text in listed.items():
        if day in factors and day not in paid and not any(
                closes.near(day, other) and (known.cash, known.shares) == (text.cash, text.shares) for other, known in texts.items()):
            paid[day], who[day] = text, EASTMONEY
    return paid, who


def _offer(day: str, text: Text, rights: Optional[Mapping[str, Rights]], any_day: bool) -> Optional[Rights]:
    if text.rights[0]:
        return Rights(*text.rights, None)
    return (rights or {}).get(day) if text.empty or any_day else None


def _in_one_price(closes: _Closes, paid: Dict[str, Text], factors: Mapping[str, float], rights: Optional[Mapping[str, Rights]]) -> None:
    """Rights and a dividend that the sources put on two days of one gap although the exchange lowered the price once for both (1994):
    one event, on the day of that price."""
    for day in sorted(set(paid) & set(factors)):
        for other in [other for other in paid if other not in factors and _same_gap(closes, day, other)]:
            offer, first, second, base = (rights or {}).get(other), paid[day], paid[other], closes.base(day)
            if offer is None or not second.empty or base is None or first.cash >= base:
                continue
            both = CorporateAction(day, cash=first.cash + second.cash, share_ratio=first.shares + second.shares, rights_ratio=offer.ratio, rights_price=offer.price)
            alone = CorporateAction(day, cash=first.cash, share_ratio=first.shares)
            if _explained(both, base, factors[day]) and not _explained(alone, base, factors[day]):
                paid[day] = replace(first, cash=both.cash, shares=both.share_ratio, rights=(offer.ratio, offer.price))
                del paid[other]


def _dated_alike(closes: _Closes, paid: Dict[str, Text], who: Dict[str, str], factors: Mapping[str, float]) -> Tuple[Dict[str, float], List[Note]]:
    """The factors, with one that belongs to words a few sessions beside it moved to the day of the words, or the words to its day:
    the day on which the price fell. Without this one dividend would be two events."""
    out, notes = dict(factors), []
    for day in sorted(set(factors) - set(paid)):
        for other in sorted(set(paid) - set(factors), key=lambda other: _apart(other, day)):
            text, base = paid[other], closes.base(other)
            if closes.near(day, other) and not _same_gap(closes, day, other) and base is not None and not text.empty and text.cash < base \
                    and _explained(CorporateAction(other, cash=text.cash, share_ratio=text.shares), base, factors[day]):
                chosen = closes.day_of((other, day), base * (1 - factors[day])) or other
                out[chosen] = out.pop(day)
                paid[chosen] = paid.pop(other)
                who[chosen] = who.pop(other)
                notes.append(_same_dividend(chosen, day if chosen == other else other))
                break
    return out, notes


def _same_gap(closes: _Closes, one: str, other: str) -> bool:
    """No trade lies between the two days, and they are not far apart: two sources that date one event differently."""
    return closes.position(one) == closes.position(other) and _apart(one, other) <= SAME_EVENT_DAYS


# -- ex-days without words ------------------------------------------- #

_REFORM = re.compile(r"股权分置|股改")
_PER_TEN = re.compile(r"10股?(?:获得?([\d.]+)股|((?:[送转]增?[\d.]+股?)+))")


def _new_shares(capital: Iterable[CapitalChange], day: str) -> Optional[CapitalChange]:
    """The row of the table that made or moved shares for the holders of ``day``."""
    rows = [row for row in capital if re.search(r"转增|送股|缩股", row.reason) or _REFORM.search(row.detail)]
    distance = lambda row: min(_apart(row.day, day), _apart(row.listed or row.day, day))        # noqa: E731
    return min((row for row in rows if distance(row) <= CAPITAL_NEAR), key=distance, default=None)


def _stated_ratios(detail: str) -> List[float]:
    """The new shares per share a row can mean: 10送1.7转增0.8 is their sum, or one of them when the other went to somebody else."""
    found = _PER_TEN.search(detail)
    if found is None:
        return []
    parts = [found[1]] if found[1] else re.findall(r"[送转]增?([\d.]+)", found[2])
    values = [Fraction(part.rstrip(".")) / 10 for part in parts]
    return [float(value) for value in dict.fromkeys([sum(values), *values]) if value > 0]


def _nobody_said(closes: _Closes, day: str, base: float, factor: float,
                 capital: Optional[Sequence[CapitalChange]]) -> Tuple[CorporateAction, Optional[Note], bool]:
    """(the event, a note, whether it is settled) of an ex-day only Sina's file has.

    The exchange's reference price is kept for the limits of the day. What the holder got is told by the capital: shares when a row of the share
    reform, or of the time before it was over, states an amount that gives this price, or shares and cash when the price was lowered by more than the new shares; fewer shares when they were merged; cash when no shares
    were made. New shares since then that no list of dividends has are a reorganisation (``_of_a_reorganisation``). A step nobody explains is refused above
    REORGANISED_STEP, and a loss below it."""
    step, unpaid = abs(1 - factor) if factor < 1 else 1 - 1 / factor, CorporateAction(day, reference_factor=factor, kinds=("unpaid",), sources=(SINA,))
    row = _new_shares(capital or (), day)
    share = f"{step:.1%}"
    if row is not None:
        reform = bool(_REFORM.search(row.detail)) or day < REFORMED
        ratio = next((value for value in _stated_ratios(row.detail) if abs(factor * (1 + value) - 1) < 5e-3), None) if reform else None
        if ratio is None and row.growth is not None and row.growth < 0 and abs(factor * (1 + row.growth) - 1) < 5e-3:
            ratio = row.growth                   # fewer shares, each worth more
        if ratio is not None:
            rest = 1 - factor * (1 + ratio)              # a dividend beside the shares
            action = CorporateAction(day, cash=base * rest if rest > 5e-4 else 0.0, share_ratio=ratio, reference_factor=factor,
                                     sources=(EASTMONEY, SINA), checked=True)
            return action, Note("info", msg("{day}：{what}，来自{source}的股本变动记录（{detail}），和{other}的除权价一致。", day=day, what=describe(
                replace(action, kinds=_kinds(action.cash, ratio))), source=SOURCE_LABELS[EASTMONEY], detail=row.detail, other=SOURCE_LABELS[SINA]), day), True
        if _REFORM.search(row.detail) and factor < 1:
            action = CorporateAction(day, cash=base * (1 - factor), reference_factor=factor, kinds=("in_kind",), sources=(SINA,))
            return action, Note("unchecked", msg("{day}：股权分置改革（{detail}），持有人得到的不只是股份，按除权价折成现金 {cash} 元。", day=day,
                                                 detail=row.detail, cash=f"{action.cash:.4g}"), day), True
        kept = factor * (1 + row.growth) if reform and (row.growth or 0) > 0 else 1.0        # of the value of all shares
        if 1 - LARGE_STEP < kept < 0.9995:                                                   # lowered by more than the new shares alone
            action = CorporateAction(day, cash=base * (1 - kept), share_ratio=exact_ratio(row.growth, 1e-6), reference_factor=factor, sources=(SINA, EASTMONEY))
            return action, Note("unchecked", msg("{day}：没有分红送股的记录，按{source}的除权价和股本的变化推算：{what}。", day=day, source=SOURCE_LABELS[SINA],
                                                 what=describe(action)), day), True
        if factor < 1 and (row.growth is None or row.growth > 0):
            return *_of_a_reorganisation(day, step, row, replace(unpaid, sources=(SINA, EASTMONEY))), True
    elif capital and factor < 1 and step <= LARGE_STEP and (
            max(change.day for change in capital) >= day or _apart(closes.days[-1], day) > CAPITAL_LATE):
        action = CorporateAction(day, cash=base * (1 - factor), reference_factor=factor, kinds=("cash",), sources=(SINA,))
        return action, Note("unchecked", msg("{day}：只有{source}有这次除权。股本那几天没有变化，所以不是重整或送股，按除权价折成每股分红 {cash} 元。",
                                             day=day, source=SOURCE_LABELS[SINA], cash=f"{action.cash:.4g}"), day), True
    if step > REORGANISED_STEP:
        return unpaid, Note("no_amount", msg(
            "{day}：只有{source}有这次除权，价格变动 {share}，没有来源说明原因。可能是破产重整（持有人多半什么也没有收到），也可能是送股或股权分置改革"
            "（持有人得到新股）；两种算法差得很多，没有采用。", day=day, source=SOURCE_LABELS[SINA], share=share), day), capital is not None
    return unpaid, Note("unpaid", msg(
        "{day}：只有{source}有这次除权，价格变动 {share}，没有来源说明原因。按持有人没有收到股份或现金计算（多见于破产重整）；如果其实是分红或送股，这里会少算收益。",
        day=day, source=SOURCE_LABELS[SINA], share=share), day), capital is not None


# -- ex-days with words ---------------------------------------------- #

def _explained(action: CorporateAction, base: float, factor: float) -> bool:
    """The exchange's reference price is what the amounts make of the close, or a little above: own shares are not paid."""
    gap = factor * base - action.price_factor(base) * base
    return -HALF_TICK <= gap <= max(HALF_TICK, OWN_SHARES * action.cash)


def _official(closes: _Closes, day: str, base: float, action: CorporateAction, capital: Optional[Sequence[CapitalChange]],
              exchange: str) -> Optional[float]:
    """The exchange's reference price / the close before, from how much the capital really grew: it spreads the event over all shares,
    also those that got nothing (the company's own ones). For rights Shenzhen counts the shares that were taken, Shanghai those that
    were offered (8 of 8 and 3 of 3 rights issues from 2012 to 2022). None when the table does not show it."""
    if not capital or not action.share_ratio > 0 and not action.rights_ratio or action.share_ratio and action.rights_ratio:
        return None
    if action.share_ratio:
        row = _new_shares(capital, day)
        part = row.growth / action.share_ratio if row is not None and row.growth else 0.0
        if not 0.2 < part <= 1.0005:
            return None
        reference = (base - action.cash * part) / (1 + row.growth)
    elif exchange == "SHA":
        return None
    else:
        rows = [row for row in capital if "配售A股" in row.reason and row.growth and -CAPITAL_NEAR <= (
            date.fromisoformat(row.day) - date.fromisoformat(day)).days <= CAPITAL_RIGHTS]
        if len(rows) != 1 or not 0.5 < rows[0].growth / action.rights_ratio <= 1.0005:
            return None
        reference = (base - action.cash + rows[0].growth * action.rights_price) / (1 + rows[0].growth)
    return reference / base if closes.fits(day, reference) else None


def _settled(closes: _Closes, day: str, base: float, action: CorporateAction, factor: Optional[float], listed: Optional[Tuple[float, float]],
             source: str, silent: bool, text: Text, official: Optional[float]) -> Tuple[CorporateAction, Optional[Note]]:
    """The action with the exchange's reference price and whether the sources agree on what was paid; when they do not, the third one decides.
    ``official``: _official's."""
    if action.cash >= base:
        return replace(action, cash=0.0, sources=(source,)), Note("no_amount", msg(
            "{day}：{source}写的分红 {cash} 元比股价还高，没有采用。", day=day, source=SOURCE_LABELS[source], cash=f"{action.cash:.4g}"), day)
    if factor is None:
        if text.special and not closes.fits(day, action.price_factor(base) * base):
            return _without_the_special(closes, base, action, None, text, source, silent)
        why = msg("{source}没有回答", source=SOURCE_LABELS[SINA]) if silent else msg("{source}没有这一次", source=SOURCE_LABELS[SINA])
        # Two sources state the same amounts; only the exchange's own rounding of its reference price stays unknown.
        same = silent and source != EASTMONEY and listed is not None and not action.rights_ratio \
            and abs(listed[0] - action.cash) < 1e-6 and abs(listed[1] - action.share_ratio) < 1e-6
        return replace(action, reference_factor=official, sources=(source, EASTMONEY) if same else (source,), checked=same), \
            Note("info" if same else "unchecked", msg("{day}：除权价按公布的金额算（{why}），公司持有自己股票时会差一点。", day=day, why=why), day)
    both = replace(action, reference_factor=official or factor, sources=(source, SINA))
    if text.special and not closes.fits(day, factor * base):       # the file has the full step, and the day was traded without it
        return _without_the_special(closes, base, action, None, text, source, silent)
    if _explained(action, base, factor) or official is not None and abs(official - factor) * base <= 2 * HALF_TICK:
        return replace(both, checked=True), None
    if text.special:
        return _without_the_special(closes, base, action, factor, text, source, silent)
    if listed is not None and source != EASTMONEY:
        other = replace(action, cash=listed[0], share_ratio=listed[1])
        if other.cash < base and _explained(other, base, factor):
            return replace(other, reference_factor=factor, sources=(EASTMONEY, SINA), checked=True), None
    mine = action.price_factor(base)
    if source == EASTMONEY and action.cash and not (action.share_ratio or action.rights_ratio) and action.cash / base < 1 - factor <= LARGE_STEP:
        action = replace(both, cash=base * (1 - factor))         # the table lacks special dividends, and nobody else has words for the day
        return action, Note("unchecked", msg("{day}：{source}的记录里只有每股 {listed} 元，除权价少了 {cash} 元，按后者计入（多半还有一笔特别分红）。", day=day,
                                             source=SOURCE_LABELS[EASTMONEY], listed=f"{listed[0] if listed else 0:.4g}", cash=f"{action.cash:.4g}"), day)
    figures = msg("公布的金额给出除权价 {mine}，{source}给出 {theirs}", mine=f"{mine * base:.4g}", source=SOURCE_LABELS[SINA],
                  theirs=f"{factor * base:.4g}")
    if closes.fits(day, mine * base) and not closes.fits(day, factor * base):
        return replace(action, sources=(source,)), Note("unchecked", msg("{day}：{figures}；后者和当天的价格对不上，用前者。", day=day, figures=figures), day)
    return both, Note("unchecked", msg("{day}：{figures}，两处不一致。持有人收到的按公布的金额算。", day=day, figures=figures), day)


def _without_the_special(closes: _Closes, base: float, action: CorporateAction, factor: Optional[float], text: Text, source: str,
                         silent: bool) -> Tuple[CorporateAction, Note]:
    """A 特别转增 the exchange's reference price does not show for every holder: most of the new shares went to creditors. Whether the small holders
    got a part no source says, and the price does not tell (see ``_of_a_reorganisation``)."""
    day, rest = action.ex_date, replace(action, share_ratio=max(round(action.share_ratio - text.special, 10), 0.0), sources=(source, SINA) if factor else (source,))
    kinds = _kinds(rest.cash, rest.share_ratio, rest.rights_ratio) or ("unpaid",)
    seen = msg("{source}没有回答，而当天的价格", source=SOURCE_LABELS[SINA]) if silent else msg("当天的价格") if factor is None else \
        msg("{source}的除权价 {price}", source=SOURCE_LABELS[SINA], price=f"{factor * base:.4g}")
    kept = rest.price_factor(base)
    fall = 1 - factor / kept if factor is not None else 0.0 if closes.fits(day, kept * base, 0.11) else 1.0
    rest = replace(rest, reference_factor=factor, kinds=kinds, checked=False)
    mine = f"{action.price_factor(base) * base:.4g}"
    if max(fall, text.special) > REORGANISED_STEP:
        return rest, Note("no_amount", msg(
            "{day}：除权说明是“{text}”，但{seen}和每个持有人都得到新股（{mine}）对不上：多半是破产重整。新股一般给债权人和投资人，有的方案也分一部分给小股东。"
            "整理过的 {count} 次重整公告（查到 {read}）里没有这一次，分不清持有人有没有收到，所以没有采用。", day=day, text=text.text, seen=seen, mine=mine,
            count=notice_table.count(), read=notice_table.read_on()), day)
    return rest, Note("unpaid", msg(
        "{day}：除权说明是“{text}”，但{seen}和每个持有人都得到新股（{mine}）对不上：多半是破产重整，新股给了债权人和投资人。有的方案会分一部分给小股东；"
        "这一次没有查到，按没有收到计算，没有核对。", day=day, text=text.text, seen=seen, mine=mine), day)


# ------------------------------------------------------------------ #
#  Mainland funds
# ------------------------------------------------------------------ #

def fund(raw: pd.DataFrame, listed: Optional[Mapping[str, Tuple[float, float]]], page: Optional[FundPage],
         derived: Optional[Mapping[str, Tuple[float, float]]] = None, today: Optional[str] = None) -> Actions:
    """``listed``: Sina's (cash, new units per unit) by ex-date; ``page``: Eastmoney's; ``derived``: events_in_qfq, asked for only when
    the two disagree or one is silent; ``today``: when they answered. ``reference_factor`` stays None: what an exchange shows on the day of a
    split after a halt can be up to 2 % beside the holder's return.

    A page that lacks an event the two others have, or has one that both deny, is no answer at all, and ``silent`` names Eastmoney: for some
    minutes on 2026-12-27 the pages of 510300 and 512890 had events nobody saw, under the right title. Without ``derived``, a page and a list of
    which each has an event the other lacks: then the list counts. One of the two alone gives way to ``derived`` when that shows more."""
    closes, out, notes = _Closes(raw), [], []
    settled = _listed_until(closes, today)
    paid = {day: (cash, pay_record, pay) for day, (cash, pay_record, pay) in (page.dividends if page else {}).items()}
    changes = {}                                 # a split counts from the first session after the day of conversion
    for converted, ratio in (page.splits if page else {}).items():
        at = closes.position(converted)
        at += at < len(closes.days) and closes.days[at] == converted
        if 0 < at < len(closes.days):
            changes[closes.days[at]] = (ratio, converted)
    found: Dict[str, Tuple[float, float]] = {}
    for day, (cash, ratio) in (listed or {}).items():
        if not cash and not ratio:                           # a row without a figure tells nothing
            continue
        if ratio and day not in changes:
            day = next((start for start, (other, converted) in changes.items()
                        if converted <= day <= start and abs(other - ratio) < 1e-3 * (1 + ratio)), day)
        old = found.get(day, (0.0, 0.0))
        found[day] = (old[0] + cash, (1 + old[1]) * (1 + ratio) - 1)
    if listed is None:
        found = {day: (paid.get(day, (0.0,))[0], changes.get(day, (0.0,))[0]) for day in set(paid) | set(changes)}
    for day in sorted(set(paid) - set(found)):               # the same dividend, dated a day or two apart
        twin = next((other for other in sorted(found, key=lambda other: _apart(other, day)) if other not in paid and closes.near(day, other)
                     and not found[other][1] and abs(found[other][0] - paid[day][0]) < 1e-6), None)
        if twin is not None:
            chosen = closes.day_of((day, twin), paid[day][0]) or twin
            found[chosen], paid[chosen] = found.pop(twin), paid.pop(day)
            notes.append(_same_dividend(chosen, day if chosen == twin else twin))

    # Tencent's adjusted prices lack some bars. An event found after such a gap can be of any day in it: the listed one, or the first.
    if getattr(derived, "since", None):
        listed_days, gaps = sorted({*found, *paid, *changes}), derived.since
        dated = {start: next((day for day in listed_days if gaps[start] <= day <= start), gaps[start]) if start in gaps else start for start in derived}
        derived = {day: derived[start] for start, day in dated.items()}
    # One of them alone, and early by a day: Sina writes the day of conversion (510500, 2022-08-26), the page the eve of a dividend (511880).
    for day in [day for day in sorted(found) if derived and None in (listed, page) and day not in derived]:
        cash, ratio = found[day]
        start = next((other for other, (paid_, new) in derived.items() if other > day and closes.near(day, other) and other not in found
                      and abs(new - ratio) < 2e-3 * (1 + new) and abs(paid_ - cash) <= 2 * QFQ_TICK + 1e-9), None)
        if start is not None and (ratio or (closes.day_of((day, start), cash) or start) == start):
            for known in (found, paid, changes):
                if day in known:
                    known[start] = known.pop(day)

    # The same without anybody who has the right day, also when that is after the last bar: the price says that the split does not count yet.
    for day in [day for day, (_, ratio) in sorted(found.items()) if ratio and day not in changes and day not in (derived or {}) and closes.unsplit(day, ratio)]:
        at, (cash, ratio) = closes.position(day) + 1, found[day]
        if at < len(closes.days) and not closes.unsplit(closes.days[at], ratio) and closes.days[at] not in found:
            found[closes.days[at]] = (0.0, ratio)
        elif at < len(closes.days):
            continue
        else:
            notes.append(Note("info", msg("{day}：{source}写着这一天拆分（{what}），但当天的价格没有变，要到下一个交易日才算，这里没有计入。", day=day,
                                          source=SOURCE_LABELS[SINA if listed is not None else EASTMONEY],
                                          what=describe(CorporateAction(day, share_ratio=ratio, kinds=("split",))))))
        del found[day]
        if cash:                                             # a dividend of the same day is paid all the same
            found[day] = (cash, 0.0)

    theirs = {SINA: None if listed is None else set(found), EASTMONEY: None if page is None else {*paid, *changes}, TENCENT: derived}
    apart = lambda day, days: closes.days[0] < day <= min(settled, closes.days[-1]) and not any(closes.near(day, other) for other in days)     # noqa: E731

    def shown(day: str, cash: float, ratio: float) -> Optional[bool]:
        """Whether Tencent's adjusted prices have this event. None: they have another amount there, or cannot show one so small: both prices are
        rounded to QFQ_TICK, and what was paid before a later split is divided by it."""
        near, base = [other for other in derived if closes.near(day, other)], closes.base(day)
        if base is None or cash >= base:
            return None
        if near:
            mine = CorporateAction(day, cash=cash, share_ratio=ratio).price_factor(base)
            seen = [CorporateAction(day, cash=max(derived[other][0], 0.0), share_ratio=derived[other][1]) for other in near]
            return any(other.cash < base and abs(other.price_factor(base) - mine) * base <= 0.0016 for other in seen) or None
        slope = math.prod(1 / (1 + new) for other, (_, new) in derived.items() if other > day)
        return False if ratio or cash * slope > QFQ_TICK * (1 + slope) else None

    def has(name: str, day: str, cash: float, ratio: float) -> Optional[bool]:
        """Whether the source has the event. None: it did not answer, cannot show it, or may not have listed it yet."""
        if theirs[name] is None:
            return None
        there = shown(day, cash, ratio) if name == TENCENT else day in theirs[name]
        return None if there is False and not _would_have(theirs[name], day, settled) else there
    if None not in theirs.values():
        every = {**{day: (paid.get(day, (0.0,))[0], changes.get(day, (0.0,))[0]) for day in theirs[EASTMONEY]}, **found}
        wrong = next((day for day in sorted(every) if closes.days[0] < day <= closes.days[-1] and (
            has(SINA, day, *every[day]), has(TENCENT, day, *every[day]), has(EASTMONEY, day, *every[day])) in ((True, True, False), (False, False, True))), None)
        if wrong is not None:
            rest = fund(raw, listed, None, derived, today)
            rest.notes.append(Note("info", msg("{source}的分红页这次和{others}都对不上（例如 {day}），没有用它，过一会儿再问。", source=SOURCE_LABELS[EASTMONEY],
                                               others=_labels((SINA, TENCENT)), day=wrong)))
            rest.silent = (EASTMONEY,)
            return rest
    if derived is None and None not in (listed, page):
        wrong = next((day for day in sorted(theirs[EASTMONEY]) if apart(day, found)), None)
        if wrong is not None and any(apart(day, theirs[EASTMONEY]) for day in found):
            rest = fund(raw, listed, None, None, today)
            rest.notes.append(Note("info", msg("{source}的分红页这次和{other}对不上（例如 {day}），先按{other}的算，过一会儿再问。", source=SOURCE_LABELS[EASTMONEY],
                                               other=SOURCE_LABELS[SINA], day=wrong)))
            rest.silent = (EASTMONEY,)
            return rest
    if derived is not None and (listed is None) != (page is None):           # one against Tencent alone: its prices are those of the bars
        name = EASTMONEY if listed is None else SINA
        if listed is None and any(closes.days[0] < day <= settled and has(TENCENT, day, paid.get(day, (0.0,))[0], changes.get(day, (0.0,))[0]) is False
                                  for day in theirs[name]) or any(apart(day, theirs[name]) for day in derived):
            rest = _from_derived(closes, derived, name)
            rest.silent = (name,)
            return rest

    def doubted(day: str, cash: float, ratio: float, source: str) -> bool:
        """Only ``source`` has this event, and it is not counted: two others would have it and do not; or one of them, and the price did not fall."""
        others = {name: has(name, day, cash, ratio) for name in theirs if name != source}
        if any(others.values()):
            return False
        lacking = [name for name, there in others.items() if there is False]
        if len(lacking) == 2:
            notes.append(_denied(closes, CorporateAction(day, cash=cash, share_ratio=ratio, kinds=_kinds(cash) + (("split",) if ratio else ())), source, lacking, "CNY"))
            return True
        other = EASTMONEY if source == SINA else SINA
        known = None if theirs[other] is None else paid if other == EASTMONEY else [when for when, (amount, _) in found.items() if amount]
        denied = known is not None and (_knows_around(known, day) or closes.denies(day, cash, calm=True)) or TENCENT in lacking
        if ratio or not cash or not denied or closes.stepped(day, cash) or day in (derived or {}):
            return False
        notes.append(_not_counted(day, {source: cash}, lacking or (other,), "CNY", closes.base(day)))
        return True
    for day in sorted(found):
        (cash, ratio), base, at = found[day], closes.base(day), closes.position(day)
        if base is None or not (listed is not None and (day in paid or day in changes)) and doubted(day, cash, ratio, SINA if listed is not None else EASTMONEY):
            continue
        if cash >= base:
            continue
        bar = closes.days[at] if at < len(closes.days) else day
        cash_ok = not cash or listed is not None and day in paid and abs(paid[day][0] - cash) < 1e-6
        ratio_ok = not ratio or listed is not None and day in changes and abs(changes[day][0] - ratio) < 1e-3 * (1 + ratio)
        action = CorporateAction(day, cash=cash, share_ratio=exact_ratio(ratio) if ratio else 0.0, kinds=_kinds(cash, 0.0) + (("split",) if ratio else ()),
                                 record_date=paid[day][1] if day in paid else None, pay_date=paid[day][2] if day in paid else None)
        sources = ((SINA,) if listed is not None else ()) + ((EASTMONEY,) if day in paid or day in changes else ())
        ok = cash_ok and ratio_ok
        if not ok and derived and bar in derived:
            seen = CorporateAction(bar, cash=max(derived[bar][0], 0.0), share_ratio=derived[bar][1])
            ok = seen.cash < base and abs(seen.price_factor(base) - action.price_factor(base)) * base <= 0.0016
            sources += (TENCENT,) if ok else ()
        if not ok:
            notes.append(Note("unchecked", msg("{day}：只有{source}有这次分红或拆分（{what}），没有第二处来源核对。", day=day,
                                               source=_labels(sources), what=describe(action)), day))
        out.append(replace(action, sources=sources, checked=ok))
        closes.book(action)
    if listed is not None and page is not None:
        for day in sorted(theirs[EASTMONEY] - set(found)):
            cash, ratio = paid[day][0] if day in paid else 0.0, changes[day][0] if day in changes else 0.0
            if closes.days[0] < day <= closes.days[-1] and not doubted(day, cash, ratio, EASTMONEY):
                action = CorporateAction(day, cash=cash, share_ratio=ratio, kinds=("cash",) if day in paid else ("split",), sources=(EASTMONEY,),
                                         pay_date=paid[day][2] if day in paid else None)
                seen = (derived or {}).get(day)
                out.append(replace(action, checked=seen is not None, sources=(EASTMONEY,) + ((TENCENT,) if seen else ())))
                if seen is None:
                    notes.append(Note("unchecked", msg("{day}：只有{source}有这次分红或拆分（{what}），没有第二处来源核对。", day=day,
                                                       source=SOURCE_LABELS[EASTMONEY], what=describe(action)), day))
    # The newest days: a list that answers may not have them yet, and Tencent's adjusted prices do (515080, 2026-12-21).
    for day in sorted(derived or ()):
        if day <= max(settled, closes.days[0]) or any(closes.near(day, other) for other in {*found, *paid, *changes}):
            continue
        for action in _from_derived(closes, {day: derived[day]}):
            if len(closes.days) - closes.position(day) >= SURE_BARS or closes.stepped(day, action.cash):
                out.append(action)
                notes.append(Note("unchecked", msg("{day}：只有{source}有这次分红或拆分（{what}），没有第二处来源核对。", day=day,
                                                   source=SOURCE_LABELS[TENCENT], what=describe(action)), day))
            else:
                notes.append(Note("unchecked", msg("{day}：{source}的前复权价格在这一天变了（像是{what}），别的来源还没有，先没有计入，过几天会再核对。", day=day,
                                                   source=SOURCE_LABELS[TENCENT], what=describe(action)), day))
    return Actions(sorted(out, key=lambda item: item.ex_date), notes=notes)


def from_qfq(raw: pd.DataFrame, qfq: pd.DataFrame) -> Actions:
    """A fund's events when neither Sina nor Eastmoney answers: good for returns, less so for telling cash from units."""
    return _from_derived(_Closes(raw), events_in_qfq(raw, qfq))


def _from_derived(closes: _Closes, found: Mapping[str, Tuple[float, float]], against: Optional[str] = None) -> Actions:
    """``against``: the source that answered and did not fit; None: neither of the two did."""
    out = []
    for day in sorted(found):
        cash, ratio = max(round(found[day][0], 4), 0.0), exact_ratio(found[day][1], within=5e-4, most=20)
        ratio = 0.0 if abs(ratio) < 1e-4 else ratio
        base = closes.base(day)
        if (cash or ratio) and base is not None and cash < base:
            out.append(CorporateAction(day, cash=cash, share_ratio=ratio, kinds=_kinds(cash) + (("split",) if ratio else ()), sources=(TENCENT,)))
    said = msg("分红和拆分是从价格里推算的（{silent}都没有给出能用的回答），没有核对过。", silent=_labels((SINA, EASTMONEY))) if against is None else \
        msg("分红和拆分是从{source}的前复权价格里推算的：{against}列出的和它对不上，{silent}没有回答，没有核对过。", source=SOURCE_LABELS[TENCENT],
            against=SOURCE_LABELS[against], silent=SOURCE_LABELS[EASTMONEY if against == SINA else SINA])
    return Actions(out, notes=[Note("unchecked", said)] if out else [])


class Derived(Dict[str, Tuple[float, float]]):
    """What ``events_in_qfq`` found. ``since``: for an event after days without an adjusted bar, or with a wrong one, the first of these days: it can be
    of any of them."""

    def __init__(self, events: Mapping[str, Tuple[float, float]] = (), since: Mapping[str, str] = ()):
        super().__init__(events)
        self.since = dict(since)


def events_in_qfq(raw: pd.DataFrame, qfq: pd.DataFrame, tick: float = 0.001) -> Dict[str, Tuple[float, float]]:
    """{first bar after an event: (cash per old unit, new units per old unit)}, read out of Tencent's 前复权.

    Between two events its qfq is a line, ``A * raw + B``, both rounded to the tick; A changes at a split and B at a dividend.
    The stretches are walked from the newest to the oldest: first with the slope of the later one (cash only), then with a
    free slope; the longer stretch wins. A bar or two that fit neither side are a slip in the prices and no two events. On 125
    real events the cash was within 0.0006 yuan and the ratio within 0.06 %. A split and a dividend on one day are told apart
    badly; the reference price they give together is right."""
    shared = raw.index.intersection(qfq.index)
    days = [day.strftime("%Y-%m-%d") for day in shared]
    names = ["open", "close", "high", "low"]
    xs, ys = raw.loc[shared, names].to_numpy(dtype=float), qfq.loc[shared, names].to_numpy(dtype=float)
    width = lambda slope: tick * (0.501 + 0.501 * max(slope, 1e-9)) + 1e-9          # noqa: E731 (both sides are rounded)

    def fits(at: int, slope: float, level: float) -> bool:
        return float(abs(ys[at] - slope * xs[at] - level).max()) <= width(slope)

    def line(low: int, high: int) -> Optional[Tuple[float, float]]:
        x, y = xs[low:high + 1].ravel(), ys[low:high + 1].ravel()
        spread = float(((x - x.mean()) ** 2).sum())
        if spread == 0:
            return None
        slope = float(((x - x.mean()) * (y - y.mean())).sum()) / spread
        return slope, float(y.mean()) - slope * float(x.mean())

    def same_slope(high: int, slope: float) -> Tuple[int, Optional[float]]:
        """The oldest day this slope explains, and its level: the band every rounded price leaves."""
        lowest, highest, at = -math.inf, math.inf, high
        while at >= 0:
            rest = ys[at] - slope * xs[at]
            low, top = max(lowest, float(rest.max()) - width(slope)), min(highest, float(rest.min()) + width(slope))
            if low > top:
                break
            lowest, highest, at = low, top, at - 1
        if at == high:
            return high + 1, None
        mean = float((ys[at + 1:high + 1] - slope * xs[at + 1:high + 1]).mean())
        return at + 1, min(max(mean, lowest), highest)

    def free_slope(high: int) -> Optional[Tuple[int, float, float]]:
        best: Optional[Tuple[int, float, float]] = None
        for length in (1, 2, 3, 5, 8):
            low = max(0, high - length + 1)
            found = line(low, high)
            if found is None or found[0] <= 1e-6 or not all(fits(at, *found) for at in range(low, high + 1)):
                continue
            while low > 0:
                if not fits(low - 1, *found):
                    wider = line(low - 1, high)
                    if wider is None or wider[0] <= 1e-6 or not all(fits(at, *wider) for at in range(low - 1, high + 1)):
                        break
                    found = wider
                low -= 1
            if best is None or low < best[0]:
                best = (low, *(line(low, high) or found))
        return best

    stretches: List[Tuple[int, int, float, float]] = []                    # (first day, last day, slope, level), the newest first
    high, slope, level = len(days) - 1, 1.0, None
    while high >= 0:
        low, found = same_slope(high, slope)
        mine = slope
        if low > 0 and level is not None or found is None:
            free = free_slope(high)
            if free and (found is None or free[0] < low - 1):
                low, mine, found = free
            elif found is None:                   # one day no line explains: only the product of both parts is known
                low, mine, found = high, float(ys[high].sum() / xs[high].sum()), 0.0
        stretches.append((low, high, mine, found))
        slope, level, high = mine if high - low >= SLIPS else slope, found, low - 1          # (a wrong bar tells nothing of the ones before it)
    at = 1
    while at < len(stretches) - 1:
        (_, last, *line_), (low, high, *_), (first, before, *_) = stretches[at - 1:at + 2]
        if high - low >= SLIPS or before - first < high - low:
            at += 1
        elif all(fits(day, *line_) for day in range(before, max(first, before - 20) - 1, -1)):
            stretches[at - 1:at + 2] = [(first, last, *line_)]
            at = max(at - 1, 1)
        else:                                              # beside an event: that is one event, and of either day
            del stretches[at]
    out = Derived()
    bars = raw.index.strftime("%Y-%m-%d")
    for (low, _, slope, level), (_, before, mine, found) in zip(stretches, stretches[1:]):
        out[days[low]] = ((level - found) / mine, slope / mine - 1)
        first = bars[bars.searchsorted(days[before]) + 1]
        if first < days[low]:
            out.since[days[low]] = first
    return out


# ------------------------------------------------------------------ #
#  Hong Kong
# ------------------------------------------------------------------ #

def _later(splits: Mapping[str, Tuple[int, int]], day: str, own: bool = False) -> float:
    """What one share of ``day`` has become at Yahoo since: the product of all later "splits"."""
    return float(math.prod((Fraction(new, old) for when, (new, old) in splits.items() if when > day or own and when == day), start=Fraction(1)))


class _Steps:
    """Tencent's traded close / Yahoo's close, day by day. Yahoo lowers its Hong Kong closes for splits, and without a word for
    rights issues and shares in kind, so the quotient steps by exactly reference / previous close on such a day."""

    def __init__(self, raw: pd.DataFrame, yahoo: Optional[YahooChart]):
        self.quotient = None
        if yahoo is not None and len(yahoo.bars):
            theirs = yahoo.bars["close"][yahoo.bars["volume"] > 0]
            self.quotient = (raw["close"] / theirs).dropna()

    def level(self, day: str, before: bool) -> Optional[float]:
        if self.quotient is None:
            return None
        at = self.quotient.index.searchsorted(pd.Timestamp(day))
        near = self.quotient.iloc[max(0, at - 5):at] if before else self.quotient.iloc[at:at + 5]
        return float(near.median()) if len(near) else None

    def factor(self, day: str) -> Optional[float]:
        """By how much the quotient stepped on the day; None when it cannot be told or did not."""
        before, after = self.level(day, True), self.level(day, False)
        return after / before if before and after and abs(after / before - 1) > IN_KIND_SEEN else None

    def confirms(self, action: CorporateAction, base: float) -> bool:
        before, after = self.level(action.ex_date, True), self.level(action.ex_date, False)
        mine = action.price_factor(base)
        return bool(before and after) and abs(mine - 1) > HK_AGREE and abs(after / before / mine - 1) < HK_AGREE


class _Paid(NamedTuple):
    """The cash of one Hong Kong day, and who states it."""
    cash: float                          # HKD per share, 0 when nobody tells it
    backers: Tuple[str, ...]             # whose amount it is, in whatever currency
    figures: Dict[str, Any]              # what each source writes, for a note
    foreign: Tuple[Tuple[str, float], ...] = ()      # the amount it was converted from, when nobody states Hong Kong dollars


def _in_hkd(foreign: Iterable[Tuple[str, float]], day: str) -> Optional[Tuple[float, float]]:
    """Between which amounts in Hong Kong dollars these lie; None without any, or with a currency that has no rate."""
    low = high = 0.0
    for currency, amount in foreign:
        rate = rates.hkd(currency, day)
        if rate is None:
            return None
        ends = PEG if currency == "USD" else (1.0, 1.0) if currency == "HKD" else (rate * (1 - RATE_AGREES), rate * (1 + RATE_AGREES))
        low, high = low + amount * ends[0], high + amount * ends[1]
    return (low, high) if high else None


def _amounts(foreign: Iterable[Tuple[str, float]]) -> str:
    return msg(" + ").join(msg("{amount} {money}", amount=f"{amount:.6g}", money=msg("元人民币") if currency == "CNY" else money_of(currency))
                           for currency, amount in foreign)


def _hk_cash(day: str, stated: Mapping[str, float], foreign: Mapping[str, Tuple[Tuple[str, float], ...]]) -> _Paid:
    """The dividend of a day from the amounts in Hong Kong dollars (``stated``) and in other currencies. An amount that is the dollar's rate times
    another one is the same in the other currency: the larger is right. So is the larger one when the smaller is the foreign amount itself.
    Then the amount most sources have counts, and Sina's when no two have the same: its file is in Hong Kong dollars throughout."""
    ranges = {name: _in_hkd(amounts, day) for name, amounts in foreign.items() if amounts}
    values = {name: value for name, value in stated.items() if value}
    top = max(values.values(), default=0.0)
    for name, value in list(values.items()):
        same = next((ranges[other] for other, amounts in foreign.items() if amounts and ranges[other] and abs(value / sum(amount for _, amount in amounts) - 1) < HK_AGREE
                     and not ranges[other][0] <= value <= ranges[other][1]), None)
        if PEG_SEEN[0] <= top / value <= PEG_SEEN[1]:
            same = (value * PEG[0], value * PEG[1])
        if same:
            ranges[name] = same
            del values[name]
    figures = {**{name: value or None for name, value in stated.items()}, **{name: _amounts(amounts) for name, amounts in foreign.items() if amounts}}
    if not values:
        name, found = next(((name, found) for name, found in ranges.items() if found), (None, None))
        return _Paid(round(sum(found) / 2, 6), (name,), figures, foreign.get(name) or ()) if found else _Paid(0.0, (), figures)
    behind = {name: tuple(other for other in (EASTMONEY, SINA, TENCENT) if other in values and abs(values[other] / value - 1) < HK_AGREE
                          or ranges.get(other) and ranges[other][0] <= value <= ranges[other][1]) for name, value in values.items()}
    most = max(map(len, behind.values()))
    order = (SINA, EASTMONEY, TENCENT) if most == 1 else (EASTMONEY, SINA, TENCENT)
    best = next(name for name in order if name in values and len(behind[name]) == most)
    return _Paid(values[best], behind[best], figures)


def _stated_shares(closes: _Closes, day: str, stated: Sequence[float]) -> float:
    """The new shares per share when Sina's factor is not there: the number most sources have, then the one the price of the day fits best."""
    base, at = closes.base(day), closes.position(day)
    backers = lambda new: sum(abs(other - new) < 1e-3 * (1 + new) for other in stated)            # noqa: E731
    apart = lambda new: abs(math.log(base / (1 + new) / closes.open[at]))            # noqa: E731
    return min(stated, key=lambda new: (-backers(new), apart(new)), default=0.0)


def hk(raw: pd.DataFrame, texts: Optional[Mapping[str, Text]], listed: Optional[Mapping[str, Tuple[float, float]]],
       table: Optional[Mapping[str, HkDividend]], yahoo: Optional[YahooChart] = None,
       given: Optional[Mapping[str, spin_off_table.SpinOff]] = None, told: Optional[Mapping[str, notice_table.Event]] = None,
       today: Optional[str] = None) -> Actions:
    """``listed``: Sina's (HKD, new shares per share), with the value of shares in kind in the cash and a rights issue as minus
    ratio x price; {} when Sina has no file (funds, REITs). ``table``: Eastmoney's. ``yahoo`` checks and stands in for them. ``given``: the shares
    of other companies the company handed out (data/spin_offs.py); ``told``: what else its notices tell (data/notices.py). A source that lists
    a day knows the event of that day, also when its amount cannot be read."""
    closes, steps, out, notes = _Closes(raw), _Steps(raw, yahoo), [], []
    texts, listed_, table_, given, told = dict(texts or {}), dict(listed or {}), dict(table or {}), dict(given or {}), dict(told or {})
    theirs, splits = (yahoo.dividends, yahoo.splits) if yahoo is not None else ({}, {})
    last, settled = closes.days[-1], _listed_until(closes, today)
    dated: Dict[str, Dict[str, Optional[float]]] = {
        EASTMONEY: {day: row.cash or None for day, row in table_.items()}, SINA: {day: row[0] for day, row in listed_.items() if row[0] > 0},
        TENCENT: {day: text.cash or None for day, text in texts.items() if text.cash or text.dollars or text.foreign or text.bare or text.in_kind},
        YAHOO: dict(theirs)}
    for day in sorted(set(texts) | set(listed_) | set(table_) | set(given)):
        base = closes.base(day)
        if base is None or day > last:
            continue
        text, sina, east, child = texts.get(day), listed_.get(day), table_.get(day), given.get(day)
        offered, price = text.rights if text else (0.0, 0.0)
        in_kind = bool(text and text.in_kind) or bool(east and any("分派" in row for row in east.unread))
        # Shares: Sina's factor is rounded to four or five decimals; a text states the ratio exactly.
        stated = [value for value in (text.shares if text else 0.0, east.shares if east else 0.0,
                                      _later(splits, day, own=True) / _later(splits, day) - 1 if day in splits else 0.0) if value]
        shares = (sina[1] - offered) if sina else _stated_shares(closes, day, stated)
        shares = 0.0 if abs(shares) < 1e-3 else next((value for value in stated if abs(value - shares) < 1e-4 * (1 + abs(shares))), exact_ratio(shares, 1e-4, 100))
        # Cash.
        from_sina = round(sina[0] + offered * price, 6) if sina else 0.0
        from_sina = 0.0 if offered and abs(from_sina) < 2e-3 * price or from_sina < 0 else from_sina
        whole = east is not None and not east.unread
        amounts = {EASTMONEY: east.cash if whole and not east.foreign else 0.0, SINA: from_sina, TENCENT: text.cash if text else 0.0}
        if child is not None:                    # some write the value of the shares down as a dividend
            amounts = {name: 0.0 if value and abs(value / child.value - 1) <= SAME_VALUE else value for name, value in amounts.items()}
        never = told[day].not_paid if day in told else 0.0
        if never and all(not value or abs(value / never - 1) < HK_AGREE for value in amounts.values()):
            notes.append(Note("known", msg("{day}：{source}有一笔每股 {cash} 港元的分红，公司公告说条件没有达成，没有发，所以没有计入。", day=day,
                                           source=_labels(name for name, value in amounts.items() if value), cash=f"{never:.4g}"), day))
            continue
        foreign = {EASTMONEY: (("HKD", east.cash),) * bool(east.cash) + east.foreign if whole and east.foreign else (),
                   TENCENT: ((("USD", text.dollars),) * bool(text.dollars) + text.foreign) if text and not text.cash else ()}
        paid = _hk_cash(day, amounts, foreign)
        cash, figures, from_yahoo = paid.cash, dict(paid.figures), 0.0
        if theirs.get(day):
            variants = [theirs[day], theirs[day] * _later(splits, day), theirs[day] * (steps.level(day, True) or 1.0)]
            from_yahoo = min(variants, key=lambda value: abs(value - (cash or value)))
        if text and text.bare and not cash:
            near = next((other for other in theirs if _apart(other, day) <= 6), None)
            if near is not None:
                cash = from_yahoo = round(theirs[near] * (steps.level(near, True) or 1.0), 6)
        if in_kind and child is None and not (cash or shares or offered) and (steps.factor(day) or 1) < 1:
            cash = from_yahoo = round(base * (1 - steps.factor(day)), 4)          # by which Yahoo lowered its older prices
        figures[YAHOO] = from_yahoo or None
        agree = paid.backers + ((YAHOO,) if from_yahoo and cash and abs(from_yahoo / cash - 1) < HK_AGREE else ())
        spun = 0.0
        if child is not None and _in_the_price(closes, day, child, cash, shares):
            spun = child.value
        elif child is not None:
            notes.append(_not_in_the_price(day, child, "HKD"))
        if not (cash or shares or offered or spun):
            if child is None:
                seen = steps.level(day, True) is not None and steps.level(day, False) is not None
                notes.append(_nothing_known(day, text, east, in_kind, listed is None, seen))
            continue
        if cash + spun >= base:
            notes.append(Note("no_amount", msg("{day}：查到的分红（{figures}）比股价还高，没有采用。", day=day, figures=_figures(figures)), day))
            continue
        if len(agree) == 1 and not (shares or offered or in_kind or spun):
            without = {name: days for name, days in dated.items() if name not in agree and not any(
                other == day or amount and closes.near(day, other) and abs(amount / cash - 1) < HK_AGREE for other, amount in days.items())}
            deny = [name for name, days in without.items() if _denies(name, days, day, settled)]
            if len(deny) >= 2:
                notes.append(_denied(closes, CorporateAction(day, cash=cash), agree[0], deny, "HKD"))
                continue
            lacking = [name for name, days in without.items() if _knows_around(days, day) or days and closes.denies(day, cash)]
            if lacking and not closes.stepped(day, cash):
                notes.append(_not_counted(day, {name: cash if name in agree else None for name in figures}, lacking, "HKD", base))
                continue
        part = (child.part or _part(closes, day, spun, shares)) if spun else None
        kinds = tuple(kind for kind, there in (("cash", cash and not (in_kind and child is None)), ("bonus", 0 < shares < 1), ("split", shares >= 1 or shares < 0),
                                               ("rights", offered), ("in_kind", cash and in_kind and child is None), ("spin_off", spun)) if there)
        action = CorporateAction(day, cash=round(cash + spun, 6), share_ratio=shares, rights_ratio=offered, rights_price=price, kinds=kinds, spun=spun, spun_part=part,
                                 pay_date=(east.pay if east else None) or (text.pay if text else None))
        in_kind = in_kind and child is None
        stepped = steps.confirms(replace(action, cash=cash if in_kind else 0.0, spun=0.0, spun_part=None), base) if offered or in_kind or shares else False
        backers = {TENCENT: text.shares if text else 0.0, EASTMONEY: east.shares if east else 0.0, SINA: sina[1] - offered if sina else 0.0,
                   YAHOO: _later(splits, day, own=True) / _later(splits, day) - 1 if day in splits else 0.0}
        behind = tuple(name for name, value in backers.items() if shares and abs(value - shares) < 2e-4 * (1 + abs(shares)))
        cash_ok = not cash or len(agree) >= 2 or in_kind and stepped and agree != (YAHOO,)
        shares_ok = not shares or len(behind) >= 2 or stepped
        rights_ok = not offered or stepped or sina is not None and abs(sina[1] - shares - offered) < 1e-3
        names = tuple(dict.fromkeys(agree + behind + ((TENCENT,) if offered else ()) + ((SINA,) if offered and rights_ok and sina else ())
                                    + ((YAHOO,) if stepped else ()) + ((COMPANY,) if spun else ())))
        action = replace(action, sources=names, checked=bool(cash_ok and shares_ok and rights_ok))
        if spun:
            notes.append(_handed_out(day, child, spun, part, "HKD"))
        if paid.foreign and not cash_ok:
            notes.append(Note("unchecked", msg("{day}：每股 {amount}，没有来源给出港元金额，按当时的汇率折成 {cash} 港元计入，没有核对。", day=day,
                                               amount=_amounts(paid.foreign), cash=f"{cash:.4g}"), day))
        elif not action.checked:
            notes.append(Note("unchecked", msg("{day}：{what}，只有一处来源或各处不一致（{figures}）。", day=day, what=describe(
                replace(action, cash=cash, kinds=tuple(kind for kind in kinds if kind != "spin_off")), "HKD"),
                                               figures=_figures({**figures, **({TENCENT: cash} if not any(figures.values()) else {})})), day))
        out.append(action)
        closes.book(action)
    out, twice = _once(out, HK_AGREE, closes)
    known = [action.ex_date for action in out] + [note.day for note in notes if note.day]
    for day, amount in theirs.items():
        if closes.days[0] < day <= last and not any(_apart(day, other) <= 6 for other in known):
            notes.append(Note("left_out", msg("{day}：只有{source}有一笔分红（每股 {cash} 港元），没有计入。", day=day, source=SOURCE_LABELS[YAHOO],
                                              cash=f"{amount:.4g}"), day, amount, "HKD"))
    return Actions(out, notes=notes + twice)


def _handed_out(day: str, given: spin_off_table.SpinOff, value: float, part: float, currency: str) -> Note:
    """What was booked for the shares of another company, and where the figure is from."""
    figures = dict(day=day, child=msg("、").join(given.children), value=f"{value:.4g}", money=money_of(currency), share=f"{part:.1%}")
    return Note("spin_off", msg("{day}：公司分拆了 {child}，每股约值 {value} {money}（{share}），取自公司公告。按收到同样价值的现金计算，分拆出的股票之后的涨跌不在内。",
                                **figures) if given.stated else
                msg("{day}：公司分拆了 {child}，每股约值 {value} {money}（{share}）：比例取自公司公告，价格是它第一天的成交价。按收到同样价值的现金计算，"
                    "分拆出的股票之后的涨跌不在内。", **figures), day)


def _not_in_the_price(day: str, given: spin_off_table.SpinOff, currency: str) -> Note:
    return Note("unchecked", msg("{day}：公司公告说分拆了 {child}，每股约值 {value} {money}，但当天的价格没有相应的落差，没有计入。"
                                 "行情来源可能已经把它扣掉了。", day=day, child=msg("、").join(given.children), value=f"{given.value:.4g}", money=money_of(currency)), day)


def _nothing_known(day: str, text: Optional[Text], east: Optional[HkDividend], in_kind: bool, silent: bool, seen: bool) -> Note:
    """``silent``: Sina, which has the value of shares in kind, did not answer this time. ``seen``: Yahoo has the days around this
    one, and its prices do not step: the value is within the noise."""
    said = (text.text if text else "") or (east.text if east else "")
    if in_kind and ("认购" in said or "优先" in said):
        return Note("info", msg("{day}：股东可以优先认购另一家公司的股票（{text}）。这项权利没有计入。", day=day, text=said), day)
    if in_kind and seen:
        return Note("info", msg("{day}：派发了实物（{text}），价值不到股价的 {share}，没有计入。", day=day, text=said, share=f"{IN_KIND_SEEN:.1%}"), day)
    if in_kind and silent:
        return Note("no_amount", msg("{day}：派发了实物（{text}），给出价值的{source}这次没有回答，请稍后再试。", day=day, text=said,
                                     source=SOURCE_LABELS[SINA]), day)
    if in_kind:
        return Note("left_out", msg("{day}：派发了实物（{text}），没有来源给出价值，没有计入。", day=day, text=said), day, currency="HKD")
    return Note("no_amount", msg("{day}：有一笔分红（{text}），没有来源给出港元金额。", day=day, text=said), day)


def _once(actions: List[CorporateAction], agree: float, closes: _Closes) -> Tuple[List[CorporateAction], List[Note]]:
    """One dividend that two sources date a few days apart is one, on the day the price fell; when that cannot be seen, on the better
    supported day."""
    out: List[CorporateAction] = []
    notes = []
    for action in actions:
        twin = next((other for other in out if closes.near(other.ex_date, action.ex_date) and other.cash and action.cash
                     and not (other.share_ratio or action.share_ratio or other.rights_ratio or action.rights_ratio)
                     and abs(other.cash / action.cash - 1) < agree and not set(other.sources) & set(action.sources)
                     and not (other.checked and action.checked)), None)
        if twin is None:
            out.append(action)
            continue
        kept, gone = (action, twin) if len(action.sources) > len(twin.sources) else (twin, action)
        if closes.day_of((twin.ex_date, action.ex_date), action.cash) == gone.ex_date:
            kept, gone = gone, kept
        out[out.index(twin)] = replace(kept, sources=kept.sources + gone.sources, checked=True)
        notes.append(_same_dividend(kept.ex_date, gone.ex_date))
    return out, notes


# ------------------------------------------------------------------ #
#  United States
# ------------------------------------------------------------------ #

def us(raw: pd.DataFrame, yahoo: Optional[YahooChart], splits: Optional[Mapping[str, float]],
       table: Optional[Mapping[str, UsDividend]], texts: Optional[Mapping[str, Text]],
       notices: Optional[Mapping[str, spin_off_table.SpinOff]] = None,
       told: Optional[Mapping[str, notice_table.Event]] = None, today: Optional[str] = None) -> Actions:
    """``splits``: Sina's {ex-date: new shares per share}, 0 for a dividend ({} when it does not know the code), which also tells whether there was a
    dividend on a day that only one of the others has; ``table``: Eastmoney's;
    ``notices``: the spin-offs the company announced (data/spin_offs.py), None when nobody looked. ``told``: repayments
    of capital and splits its notices tell and no list has right (data/notices.py); what a source writes for the same day is replaced by them."""
    closes, out, notes = _Closes(raw), [], []
    listed, table_, texts_ = dict(splits or {}), dict(table or {}), dict(texts or {})
    theirs, ratios = (yahoo.dividends, yahoo.splits) if yahoo is not None else ({}, {})
    spin_offs = {day for day in ratios if _spin_off(day, ratios[day], listed, texts_)}
    true_splits = {day: ratio for day, ratio in ratios.items() if day not in spin_offs}
    dated = {EASTMONEY: None if table is None else set(table_), TENCENT: None if texts is None else {day for day, text in texts_.items() if text.cash}}
    if yahoo is not None:
        dated[YAHOO] = set(theirs)
    last = closes.days[-1]
    events = set(theirs) | set(table_) | {day for day, text in texts_.items() if text.cash} \
        | set(ratios) | {day for day, ratio in listed.items() if abs(ratio) > 1e-9} | {day for day, text in texts_.items() if text.shares} \
        | set(notices or ()) | set(told or ())
    pending: List[Tuple[str, Dict[str, float]]] = []       # dividends one source has on this day
    unsure = set()                                         # days whose amount is not certain
    for day in sorted(events):
        base = closes.base(day)
        if base is None or day > last:
            continue
        # The dividend, as it was paid on that day.
        figures: Dict[str, float] = {}
        special, given, event = table_[day].special if day in table_ else 0.0, (notices or {}).get(day), (told or {}).get(day)
        in_shares = day in spin_offs or given is not None and not given.cash         # Eastmoney's "special" is the value of the shares
        if day in table_ and (table_[day].cash or special and not in_shares):
            figures[EASTMONEY] = round(table_[day].cash + (special if not in_shares else 0.0), 6)
        if day in texts_ and texts_[day].cash:
            figures[TENCENT] = texts_[day].cash
        if day in theirs:
            # For GE and MMM divided by every later ratio, spin-offs too; for T by the true splits only.
            variants = [theirs[day] * _later(some, day, own) for some in (ratios, true_splits) for own in (False, True)]
            figures[YAHOO] = min(variants, key=lambda value: abs(value - next(iter(figures.values()), variants[0])))
        if given is not None and not given.cash:         # some write the value of the shares down as a dividend
            figures = {name: value for name, value in figures.items() if abs(value / given.value - 1) > SAME_VALUE}
        cash, backers = _two_agree(figures)
        if event is not None and event.cash:
            figures, cash, backers = {COMPANY: event.cash}, event.cash, (COMPANY,)
        unseen = 0.0
        if given is not None and given.cash and not backers:
            cash, backers = given.cash, (COMPANY,)
        elif figures and not backers:
            if yahoo is None and given is None and special > 0.03 * base and closes.falls(day, 0.5 * special):
                unseen, figures = special, {name: value for name, value in figures.items() if name != EASTMONEY}
            if len(figures) > 1:                 # everybody has it and nobody agrees: some amount is nearer to the truth than none
                cash, backers = _differing(figures, closes, day), tuple(figures)
                unsure.add(day)
                notes.append(Note("unchecked", msg("{day}：每股分红的金额各处写得不一样（{figures}），按 {cash} 美元计入，没有把握。", day=day,
                                                   figures=_figures(figures), cash=f"{cash:.4g}"), day))
            elif figures:
                pending.append((day, figures))
        # Shares.
        ratio, share_backers = _split(day, ratios, spin_offs, listed, texts_)
        if event is not None and event.shares:
            ratio, share_backers = event.shares, (COMPANY,) + (share_backers if abs(ratio - event.shares) < 1e-3 else ())
        split_ok = not ratio or len(share_backers) >= 2 or COMPANY in share_backers
        spun, part = 0.0, None
        if ratio and _restated(closes, day, ratio, cash + (given.value if given is not None else 0.0)):
            notes.append(Note("no_amount", msg("{day}：1 股变 {count} 股，但价格没有跟着变。来源已经把这一天以前的价格折算过，那些不是当时的成交价。"
                                               "请从这一天以后开始回测。", day=day, count=f"{1 + ratio:.6g}"), day))
            continue
        if given is not None and not _in_the_price(closes, day, given, cash, ratio):
            notes.append(_not_in_the_price(day, given, "USD"))
        elif given is not None:
            spun, part = given.value, given.part or _part(closes, day, given.value, ratio)
            notes.append(_handed_out(day, given, spun, part, "USD"))
            share_backers += (COMPANY,)
        elif day in spin_offs or unseen:
            new, old = ratios.get(day, (1, 1))
            spun = base * (1 - old / new) if day in spin_offs else unseen
            part = None if day in spin_offs else _part(closes, day, unseen, ratio)
            notes.append(Note("spin_off", msg("{day}：公司分拆了一块业务，当天股价因此少了约 {value} 美元（{share}）。按收到同样价值的现金计算，"
                                              "分拆出的股票之后的涨跌不在内。", day=day, value=f"{spun:.4g}", share=f"{spun / base:.1%}"), day))
            share_backers = ((YAHOO,) if day in spin_offs else ()) + ((EASTMONEY,) if special and abs(special / spun - 1) < 0.05 else ())
        elif not split_ok:
            notes.append(Note("unchecked", msg("{day}：1 股变 {count} 股，只有{source}有这次拆合股。", day=day, count=f"{1 + ratio:.6g}",
                                               source=_labels(share_backers)), day))
        if cash + spun >= base:
            notes.append(Note("no_amount", msg("{day}：查到的分红（{figures}）比股价还高，没有采用。", day=day, figures=_figures(figures)), day))
            continue
        if cash or ratio or spun:
            action = CorporateAction(day, cash=round(cash + spun, 6), share_ratio=ratio, pay_date=table_[day].pay if day in table_ else None,
                                     kinds=_kinds(cash) + (("split",) if ratio else ()) + (("spin_off",) if spun else ()),
                                     spun=spun if part else 0.0, spun_part=part,
                                     sources=tuple(dict.fromkeys(backers + share_backers)),
                                     checked=(not spun or given is not None) and day not in unsure and split_ok)
            out.append(action)
            closes.book(action)
            if event is not None:
                notes.append(Note("known", msg("{day}：{what}，取自公司公告。", day=day, what=describe(action, "USD")), day))
    booked = {action.ex_date: action.cash for action in out if action.cash and "spin_off" not in action.kinds}
    added, more = _one_source([(day, figures) for day, figures in pending if not any(
        other != day and closes.near(day, other) and _same_dollars(cash, next(iter(figures.values()))) for other, cash in booked.items())], dated, closes,
        [day for day, ratio in listed.items() if abs(ratio) <= 1e-9], _listed_until(closes, today))
    notes += more
    unpriced = [day for day, ratio in listed.items() if abs(ratio) <= 1e-9 and closes.days[0] < day <= last]
    if unpriced and not table_ and not theirs and not any(text.cash for text in texts_.values()):         # the only one that answered gives no amounts
        notes += [Note("no_amount", msg("{day}：{source}列出了分红，但这次没有来源给出金额，没有计入。", day=day, source=SOURCE_LABELS[SINA]), day)
                  for day in sorted(unpriced)]               # one for each day: a run over a part of the time must see its own
    if notices is not None:
        notes.append(Note("table", msg("公司分拆按公司公告整理的表计算（{count} 家公司，整理于 {day}），表里没有的分拆会被当成下跌。",
                                       count=spin_off_table.companies(), day=spin_off_table.read_on())))
    elif yahoo is None:
        notes.append(Note("blind", msg("{source}这次没有回答，看不到公司分拆；如果这段时间有分拆，会被当成下跌。", source=SOURCE_LABELS[YAHOO])
                          if sources.YAHOO_ASKED else msg("现在没有能看到公司分拆的来源；如果这段时间有分拆，会被当成下跌。")))
    return Actions(merge_actions(out + added), notes=notes)


def _part(closes: _Closes, day: str, value: float, ratio: float) -> float:
    """What shares worth ``value`` for each old share were of the value of both companies on their first day apart, the parent taken at
    the middle of its day."""
    return round(value / (value + float(closes.middle[closes.position(day)]) * (1 + ratio)), 6)


def _restated(closes: _Closes, day: str, ratio: float, cash: float) -> bool:
    """A split was announced and the price went on as before: the source has put the older prices on the new scale (DuPont, 2019-06-03, in
    the bars of two sources). Booked, it would be a loss or a gain nobody had."""
    base, at = closes.base(day), closes.position(day)
    if at >= len(closes.days) or cash >= base:
        return False
    booked = abs(math.log(closes.open[at] * (1 + ratio) / (base - cash)))
    return booked > SPLIT_SEEN and abs(math.log(closes.open[at] / base)) < booked / 4


def _in_the_price(closes: _Closes, day: str, given: spin_off_table.SpinOff, cash: float, ratio: float) -> bool:
    """Whether the prices can have lost the shares given away. Some sources have taken old spin-offs out of all prices before; the day then
    has no step, and booking it would count it twice. A small one cannot be told from the day's own move and is taken as announced."""
    base, at = closes.base(day), closes.position(day)
    if base is None or at >= len(closes.days) or given.value + cash >= base:
        return False
    return given.value < SPIN_OFF_SEEN * base or base - cash - closes.open[at] * (1 + ratio) >= SPIN_OFF_STEP * given.value


def _spin_off(day: str, ratio: Tuple[int, int], listed: Mapping[str, float], texts: Mapping[str, Text]) -> bool:
    """A "split" at Yahoo that gave nobody more shares. True splits are at Sina or in Tencent's text, and Yahoo writes them in small
    numbers (4:1, 3:2); a spin-off looks like 1253:1000 or 104:100."""
    new, old = ratio
    grown = new / old - 1
    if any(abs(value - grown) < 1e-3 * (1 + abs(grown)) for value in (listed.get(day, 0.0), texts[day].shares if day in texts else 0.0) if value):
        return False
    return new > old and (max(new, old) >= 100 or bool(listed) and new / old < 1.5)


def _split(day: str, ratios: Mapping[str, Tuple[int, int]], spin_offs: set, listed: Mapping[str, float],
           texts: Mapping[str, Text]) -> Tuple[float, Tuple[str, ...]]:
    """(new shares per share held, who says so); (0, ()) on a day without a split."""
    stated = {}
    if day in ratios and day not in spin_offs:
        stated[YAHOO] = float(Fraction(*ratios[day]) - 1)
    if day in texts and texts[day].shares:
        stated[TENCENT] = texts[day].shares
    if abs(listed.get(day, 0.0)) > 1e-9:
        stated[SINA] = listed[day]
    if not stated or day in spin_offs:
        return 0.0, ()
    ratio = next(iter(stated.values()))
    behind = tuple(name for name, value in stated.items() if abs(value - ratio) < 1e-3 * (1 + abs(ratio)))
    return (exact_ratio(ratio, 1e-4, 100) if set(behind) == {SINA} else ratio), behind


def _same_dollars(one: float, other: float) -> bool:
    return abs(one - other) <= max(US_AGREE, 1e-3 * other)


def _two_agree(figures: Mapping[str, float]) -> Tuple[float, Tuple[str, ...]]:
    """(the dividend, who says so) when two sources agree; Eastmoney's figure first, it is as paid."""
    names = list(figures)
    for at, name in enumerate(names):
        same = [other for other in names if _same_dollars(figures[other], figures[name])]
        if len(same) >= 2:
            return figures[name], tuple(same)
    return 0.0, ()


def _differing(figures: Mapping[str, float], closes: _Closes, day: str) -> float:
    """The amount to book when no two sources agree: the middle one of three. Of two, the one the price fell by when that can be told;
    the higher one when the other is what a foreign tax leaves of it (amounts are before tax); else the lower one, which both of them have."""
    values = sorted(figures.values())
    if len(values) > 2:
        return values[len(values) // 2]
    fits = [value for value in values if closes.stepped(day, value)]
    if len(fits) == 1:
        return fits[0]
    if fits and values[1] - values[0] >= 2 * closes.night(day):
        fall = closes.base(day) - closes.open[closes.position(day)]
        return min(values, key=lambda value: abs(value - fall))
    return values[1] if WITHHELD[0] <= values[0] / values[1] <= WITHHELD[1] else values[0]


def _one_source(pending: List[Tuple[str, Dict[str, float]]], dated: Mapping[str, Optional[set]], closes: _Closes, sina: Sequence[str],
                settled: str) -> Tuple[List[CorporateAction], List[Note]]:
    """Dividends one source has and no other on the same day. The same amount a few sessions apart is one dividend. One that another
    source would have too is left out (Yahoo lists a dividend GE never paid) unless the price fell by it. ``dated``: the days with a
    dividend by source, None for one that did not answer. ``sina``: the days on which Sina's file has a dividend, without its amount: with it there are
    two who know of the day; without it, and without another source that would have it, there was none."""
    out, notes, used = [], [], set()
    for at, (day, figures) in enumerate(pending):
        if at in used:
            continue
        name, amount = next(iter(figures.items()))
        twin = next((other for other in range(at + 1, len(pending)) if other not in used and closes.near(pending[other][0], day)
                     and not set(pending[other][1]) & set(figures) and _same_dollars(next(iter(pending[other][1].values())), amount)), None)
        if twin is not None:
            used.add(twin)
            # When the price does not tell: the later day. Nobody can have paid before the ex-date; a source that is early is the common mistake.
            later = pending[twin][0]
            chosen = closes.day_of((day, later), amount) or later
            out.append(CorporateAction(chosen, cash=amount, kinds=("cash",), sources=tuple(figures) + tuple(pending[twin][1]), checked=False))
            notes.append(Note("unchecked", msg("{day}：{first}把这笔分红记在 {other}，按股价下跌的那天或较晚的一天计入。", day=chosen,
                                               first=_labels(figures if chosen == later else pending[twin][1]), other=day if chosen == later else later), chosen))
            continue
        others = {source: days for source, days in dated.items() if source != name}
        lacking = [source for source, days in others.items() if days and (_knows_around(days, day) or closes.denies(day, amount))]
        base, backed = closes.base(day), day in sina
        deny = [source for source, days in (*others.items(), (SINA, sina)) if _denies(source, days, day, settled)]
        if not backed and len(deny) >= 2:
            notes.append(_denied(closes, CorporateAction(day, cash=amount), name, deny, "USD"))
        elif lacking and not backed and not closes.stepped(day, amount):
            notes.append(_not_counted(day, figures, lacking, "USD", base))
        elif base is not None and amount < base:
            quiet = [source for source, days in others.items() if days is None]
            why = msg("{source}这次没有回答", source=_labels(quiet)) if quiet else msg("{source}也有这一天，但不写金额", source=SOURCE_LABELS[SINA]) if backed \
                else msg("股价当天跌了差不多同样多") if lacking else \
                msg("其他来源没有这只股票的分红记录") if not any(others.values()) else \
                msg("其他来源没有这么早的记录") if any(days and day < min(days) for days in others.values()) else msg("其他来源还没有这一次")
            out.append(CorporateAction(day, cash=amount, kinds=("cash",), sources=(name, SINA) if backed else (name,), checked=False))
            notes.append(Note("unchecked", msg("{day}：每股 {cash} 美元的分红只有{source}有（{why}），已计入，没有核对。", day=day,
                                               cash=f"{amount:.4g}", source=SOURCE_LABELS[name], why=why), day))
    return out, notes


def unsplit(chart: YahooChart) -> pd.DataFrame:
    """Yahoo's US bars as they were traded: every later "split" undone, spin-offs included, prices back on the cent, volume in
    the shares of the day. Days without a price stay out."""
    bars = chart.bars.dropna(subset=["open", "high", "low", "close"])
    factor = pd.Series([_later(chart.splits, day.strftime("%Y-%m-%d")) for day in bars.index], index=bars.index, dtype=float)
    out = pd.DataFrame(index=bars.index)
    for name in ("open", "high", "low", "close"):
        price = bars[name] * factor
        cents = price.round(2)
        # Yahoo's numbers have 32 bits: a price that was on the cent is within 0.002 of it. Below a dollar there are finer ticks.
        out[name] = cents.where((price - cents).abs() <= (3e-6 * price).clip(lower=2e-5), price.round(4))
    out["high"], out["low"] = out[["open", "high", "low", "close"]].max(axis=1), out[["open", "high", "low", "close"]].min(axis=1)
    out["volume"] = (bars["volume"].fillna(0) / factor).round()
    return out
