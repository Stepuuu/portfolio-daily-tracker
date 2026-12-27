"""我的规则: what an evening says and what the report says later never contradict each other (loop design, section 4).

Take any evening, cut quotes, events and trades at its close, and work out what the rule asks for and he has not done. Then let time go on
and make the report. Every request of that evening stands in it with the same shares, the same day of decision, the same reason and, once
known, the same day and price; and what the report calls asked for, and he had not sold by then, was a request on that evening."""
import random
from collections import Counter
from dataclasses import replace
from decimal import Decimal

import pytest

from core.rule_check.course import before_purchase, taken_over
from core.rule_check.follow import RuleOnStock
from core.rule_check.judge import check_stock
from core.rule_check.model import Step, Stretch
from tests.rule_check.owners import profiles
from tests.rule_check.test_course import under_versions

D = Decimal


def asked_for(result, stock, evening):
    """{(purchase, day of the decision, reason): (his shares, as counted on that evening; day; price)} of all requests that were open at the
    close of ``evening``, out of the answer of that evening or of any later one."""
    def on(day):
        return stock.beyond.share_factors.iloc[stock.beyond.raw.index.get_loc(day)]
    out = {}
    lots = [(row.buy.id, row.asked, row.actual.shares, row.actual.day or (row.again.day if row.again else None)) for row in result.rows if row.counted]
    lots += [(row.buy.id, part.asked, part.side.shares, None if part.kind == "held" else part.day) for row in result.bought for part in row.parts]
    for purchase, asked, shares, end in lots:
        if asked is None or asked.decided > evening or end is not None and end <= evening:
            continue
        key, known = (purchase, asked.decided, asked.reason), asked.day is not None and asked.day <= evening
        there = out.get(key, (D(0),))[0]
        now = shares * D(repr(float(on(evening) / on(end or result.last_day))))
        out[key] = there + now, asked.day if known else None, asked.price if known else None
    return out


def same(one, other):
    return one is not None and other is not None and one[1:] == other[1:] and abs(one[0] - other[0]) < D("1e-3")


def still_true(result):
    """{(purchase, day of the decision, reason): {day: whether the reason still held at its close}} of the open requests."""
    return {(row.buy.id, row.asked.decided, row.asked.reason): {day: true for day, _, true in row.asked.closes}
            for row in result.rows if row.asked and row.asked.closes}


def the_allowed_pair(purchase, evening, then, report, place):
    """The rule sold, bought again within his three sessions, and he sells after that and still in them: the evening says that the rule is
    back, the report that he sold in time. Both are true, also of shares the rule had not asked him to buy."""
    def parts(result, kind):
        return [part for row in result.bought if row.buy.id == purchase for part in row.parts if part.kind == kind and part.asked]
    back = {row.asked.decided for row in then.rows if row.buy.id == purchase and row.again and row.again.by == "rule" and row.again.day <= evening}
    back |= {part.asked.decided for part in parts(then, "rule") if part.day <= evening}
    sales = [(row.asked, row.actual.day) for row in report.rows if row.buy.id == purchase and row.status == "on_time"]
    sales += [(part.asked, part.day) for part in parts(report, "sold") if part.asked.day and place[part.day] < place[part.asked.day] + 3]
    return any(asked.decided in back and day > evening for asked, day in sales)


def replay(stock, paper, stretch, dice, told=lambda stretch, evening: stretch, most=8):
    """(requests that agree, those of the allowed pair, the others) on the evenings around everything that happens, and some more.
    ``told``: the versions the evening knows."""
    days, first, market = stock.days, stretch.steps[0].first, stock.beyond

    def worked_out(evening, stretch):
        known = replace(paper, buys=tuple(buy for buy in paper.buys if buy.day <= evening), sales=tuple(sale for sale in paper.sales if sale.day <= evening),
                        splits=tuple(split for split in paper.splits if split[0] <= evening))
        now = market.cut(evening) if evening < market.raw.index[-1].strftime("%Y-%m-%d") else market
        result = check_stock(now, stretch, taken_over(known, ["A"], first, now), profiles())
        assert result.problem is None, (result.problem, evening)
        return result
    # The report knows every trade, also those after the end of the stretch.
    report = check_stock(market, stretch, taken_over(paper, ["A"], first, market), profiles())
    assert report.problem is None
    events = {step.first for step in stretch.steps} | {trade.day for trade in (*paper.buys, *paper.sales)}
    events |= {day for row in report.rows for day in (row.asked and row.asked.decided, row.asked and row.asked.day, row.again and row.again.day) if day}
    hot = sorted({days[at] for day in events if day in stock.place for at in (stock.place[day] - 1, stock.place[day], stock.place[day] + 1)
                  if 0 <= at < len(days) and days[at] >= first})
    some = set(dice.sample(hot, min(most, len(hot)))) | set(dice.sample([day for day in days if day >= first], 2))
    count, others = Counter(), []
    for evening in sorted(some):
        if any(buy.day <= evening for buy in paper.buys):
            then = worked_out(evening, told(stretch, evening))
            one, other = asked_for(then, stock, evening), asked_for(report, stock, evening)
            count["evenings"] += 1
            then_true, now_true = still_true(then), still_true(report)
            for key in then_true.keys() & now_true.keys():
                count["still open"] += 1
                if then_true[key] != {day: now_true[key].get(day) for day in then_true[key]}:
                    others.append((evening, key, then_true[key], now_true[key]))
            for key in one.keys() | other.keys():
                if same(one.get(key), other.get(key)):
                    count["same"] += 1
                elif the_allowed_pair(key[0], evening, then, report, stock.place):
                    count["pair"] += 1
                else:
                    others.append((evening, key, one.get(key), other.get(key)))
    return count, others


@pytest.mark.parametrize("seed", range(12))
def test_every_evening_says_what_the_report_says(seed):
    dice, count = random.Random(f"evenings {seed}"), Counter()
    for stock, paper, stretch in under_versions(f"replay {seed}", markets=3, courses=3, owners=8):
        found, others = replay(stock, paper, stretch, dice)
        assert not others, (stock.market.ticker, stretch, paper, others[:3])
        count += found
    assert count["evenings"] > 300 and count["same"] > 300 and count["pair"] < count["same"] / 20 and count["still open"] > 20


def test_an_evening_that_reads_the_past_with_the_rule_of_today_is_noticed():
    def latest(stretch, evening):
        return Stretch((Step(stretch.steps[0].first, [step.rule for step in stretch.steps if step.first <= evening][-1]),), stretch.until)
    dice, wrong = random.Random("mistake"), 0
    for stock, paper, stretch in under_versions("replay mistake", markets=2, courses=3, owners=8):
        wrong += len(replay(stock, paper, stretch, dice, latest)[1])
    assert wrong > 20


#: What the report may call a purchase to which the evening before said this. A purchase that brings back shares he sold is not judged there.
GOES_WITH = {None: ("asked", "back", "none"), "late": ("late", "back"), "exit_true": ("none", "back"), "no_signal": ("no_signal", "back"),
             "adding": ("adding", "back"), "cooldown": ("cooldown", "back"), "sold_since": ("sold_since", "back")}


def said_before(stock, paper, stretch, buy, eve):
    """What the rule says to ``buy`` when only the closes and the trades up to ``eve`` are known."""
    now, first = stock.beyond.cut(eve), stretch.steps[0].first
    known = replace(paper, buys=tuple(one for one in paper.buys if one.day <= eve), sales=tuple(sale for sale in paper.sales if sale.day <= eve),
                    splits=tuple(split for split in paper.splits if split[0] <= eve))
    result = check_stock(now, stretch, taken_over(known, ["A"], first, now), profiles()) if known.buys else None
    return before_purchase(result, RuleOnStock(now, stretch, paper.market), "A", buy.quantity, buy.day)


@pytest.mark.parametrize("seed", range(8))
def test_what_is_said_before_a_purchase_is_what_the_report_calls_it(seed):
    """But for what nobody could know the evening before. Silence becomes a departure only by a sale of the rule or a new version on the day
    itself; what it did not ask for may also be asked for by the close of that day."""
    dice, seen, aside = random.Random(f"before {seed}"), Counter(), 0
    for stock, paper, stretch in under_versions(f"before {seed}", markets=4, courses=3, owners=8):
        days, first = stock.days, stretch.steps[0].first
        report = check_stock(stock.beyond, stretch, taken_over(paper, ["A"], first, stock.beyond), profiles())
        sales = [asked for asked in [row.asked for row in report.rows] + [part.asked for row in report.bought for part in row.parts] if asked]
        sold = {asked.day for asked in sales} | {signal.sold for signal in report.not_bought}
        trades = Counter(trade.day for trade in (*paper.buys, *paper.sales))
        mine = [buy for buy in paper.buys if buy.price is not None and first < buy.day <= days[-1] and trades[buy.day] == 1]
        rows = {row.buy.id: row for row in report.bought}
        for buy in dice.sample(mine, min(3, len(mine))):
            at = stock.place[buy.day]
            told, row = said_before(stock, paper, stretch, buy, days[at - 1]), rows.get(buy.id)
            code, verdict = told and told.code, row.why if row else report.verdicts[buy.id]
            seen[code] += 1
            if code == "asks_sale":
                assert told.day in {asked.decided for asked in sales}
            elif verdict not in GOES_WITH[code]:
                aside += 1
                assert buy.day in sold or buy.day in [step.first for step in stretch.steps] or code and stock.entry[at], (stretch, paper, buy, told, verdict)
            elif code == verdict == "late":
                assert (told.day, told.sessions) == (row.rule.day, row.sessions)
            elif code == verdict and code in ("no_signal", "sold_since"):
                assert (told.day, told.sessions) == (row.last_signal, row.sessions)
    assert sum(seen.values()) > 120 and aside < sum(seen.values()) / 10 and len(seen) >= 5, (seen, aside)
