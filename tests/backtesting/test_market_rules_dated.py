"""Every dated rule of broker/market_rules.py, on the last day of the old rule and the first day of the new one, and what
InstrumentFacts change. The sources stand at the tables of market_rules.py and in broker/instrument_lists.json."""
import hashlib
import json
from datetime import date, timedelta

import pytest

from backtesting import contracts
from backtesting.broker import market_rules as rules
from backtesting.contracts import InstrumentFacts as Facts

ST = Facts(limit_class="st")
NEW_STOCK = {"trading_day_no": 1}


# ------------------------------------------------------------------ #
#  Daily price limits
# ------------------------------------------------------------------ #

@pytest.mark.parametrize("symbol,facts,last_old,old,first_new,new", [
    ("600000", None, "1996-12-13", None, "1996-12-16", (11.0, 9.0)),
    ("SHA:510300", None, "1996-12-13", None, "1996-12-16", (11.0, 9.0)),
    ("159915", None, "1996-12-13", None, "1996-12-16", (11.0, 9.0)),
    ("600000", ST, "2026-07-03", (10.5, 9.5), "2026-07-06", (11.0, 9.0)),
    ("000001.SZ", ST, "2026-07-03", (10.5, 9.5), "2026-07-06", (11.0, 9.0)),
    ("300750", None, "2020-08-21", (11.0, 9.0), "2020-08-24", (12.0, 8.0)),
    ("159915", None, "2020-08-21", (11.0, 9.0), "2020-08-24", (12.0, 8.0)),       # a fund of ChiNext shares
    ("159949", None, "2020-08-21", (11.0, 9.0), "2020-08-24", (12.0, 8.0)),
])
def test_a_limit_changes_on_its_day(symbol, facts, last_old, old, first_new, new):
    assert rules.price_limits(symbol, last_old, 10.0, facts=facts) == old
    assert rules.price_limits(symbol, first_new, 10.0, facts=facts) == new


@pytest.mark.parametrize("symbol,facts,limits", [
    ("600000", None, (11.0, 9.0)), ("SHE:002594", None, (11.0, 9.0)), ("SHA:DEMO", None, (11.0, 9.0)),
    ("688981", None, (12.0, 8.0)), ("SHA:689009", None, (12.0, 8.0)),
    ("301001", None, (12.0, 8.0)), ("SHE:302132", None, (12.0, 8.0)), ("302132", None, (12.0, 8.0)),
    ("830799", None, (13.0, 7.0)), ("920118", None, (13.0, 7.0)),
    ("510300", None, (11.0, 9.0)), ("SHA:588000", None, (12.0, 8.0)), ("SHA:588300", None, (12.0, 8.0)),
    ("SHA:588600", None, (11.0, 9.0)),                                           # a mixed segment, no such fund in the list
    ("SHA:589000", None, (12.0, 8.0)), ("LOF:160223", None, (12.0, 8.0)), ("ETF:159915", None, (12.0, 8.0)),
    ("510300", Facts(limit_class="fund20"), (12.0, 8.0)), ("SHA:588000", Facts(limit_class="fund"), (11.0, 9.0)),
    ("300750", ST, (12.0, 8.0)), ("688981", ST, (12.0, 8.0)), ("920118", ST, (13.0, 7.0)),   # ST counts on the main board
    ("600000", Facts(limit_class="none"), None), ("510300", Facts(limit_class="none"), None),
    ("AAPL", None, None), ("00700", None, None), ("HKG:DEMO", None, None), ("NASDAQ:DEMO", None, None),
    ("AAPL", Facts(limit_class="main"), None), ("IDX:000300", None, None),
])
def test_the_limits_of_each_class_in_2024(symbol, facts, limits):
    assert rules.price_limits(symbol, "2024-06-03", 10.0, facts=facts) == limits


def test_the_first_days_of_the_boards():
    assert rules.price_limits("688001", "2019-07-29", 30.0) == (36.0, 24.0)
    assert rules.price_limits("300001", "2009-11-02", 30.0) == (33.0, 27.0)
    assert rules.price_limits("920118", "2021-11-15", 10.0) == (13.0, 7.0)
    for board, day in (("star", date(2019, 7, 22)), ("chinext", date(2009, 10, 30)), ("bse", date(2021, 11, 15)),
                       ("st", date(1998, 4, 22))):
        assert rules.LIMIT_TABLE[board][0][0] == day


@pytest.mark.parametrize("symbol,reference,limits", [
    ("600000", 9.95, (10.95, 8.96)),              # 10.945 and 8.955: half up
    ("600000", 1.35, (1.49, 1.22)),               # 1.485 and 1.215, which a float holds as 1.4849999 and 1.2150000001
    ("510300", 2.345, (2.580, 2.111)),            # funds: 0.001
    ("600000", 0.04, (0.05, 0.03)),               # 10% is less than one tick: one tick
    ("600000", 0.01, (0.02, 0.01)),               # and never below one tick
    ("510300", 0.001, (0.002, 0.001)),
])
def test_limits_are_rounded_half_up_to_the_tick_and_at_least_one_tick_away(symbol, reference, limits):
    assert rules.price_limits(symbol, "2024-06-03", reference) == limits


@pytest.mark.parametrize("reference", [None, 0, float("nan"), -1.0])
def test_without_a_reference_there_is_no_limit(reference):
    assert rules.price_limits("600000", "2024-06-03", reference) is None


@pytest.mark.parametrize("symbol,last_old,old,first_new,new", [
    # first day of a listing; the reference is the issue price
    ("603000", "2013-12-12", None, "2013-12-13", (14.4, 6.4)),
    ("300400", "2014-06-12", None, "2014-06-13", (14.4, 6.4)),
    ("002726", "2014-06-12", None, "2014-06-13", (14.4, 6.4)),
    ("603000", "2023-04-07", (14.4, 6.4), "2023-04-10", None),
    ("001286", "2023-04-07", (14.4, 6.4), "2023-04-10", None),
    ("300999", "2020-08-21", (14.4, 6.4), "2020-08-24", None),
])
def test_the_first_day_of_a_listing_changes_on_its_day(symbol, last_old, old, first_new, new):
    assert rules.price_limits(symbol, last_old, 10.0, **NEW_STOCK) == old
    assert rules.price_limits(symbol, first_new, 10.0, **NEW_STOCK) == new


@pytest.mark.parametrize("symbol,day,issue,high,low", [
    # what was really paid on first days: the highest price is the limit to the cent
    ("603288", "2014-02-11", 51.25, 73.80, 61.50), ("603308", "2014-01-22", 8.28, 11.92, 9.94),
    ("300386", "2014-06-26", 33.13, 47.71, 39.76), ("002727", "2014-07-02", 12.20, 17.57, 14.64),
])
def test_first_days_of_real_listings(symbol, day, issue, high, low):
    up, down = rules.price_limits(symbol, day, issue, **NEW_STOCK)
    assert up == high and down < low


def test_shenzhen_had_no_such_limit_in_january_2014():
    # 300359 was issued at 30.31 and paid 44.31 on 2014-01-21, 46% more.
    assert rules.price_limits("300359", "2014-01-21", 30.31, **NEW_STOCK) is None


def test_star_and_beijing_shares_start_without_a_limit():
    assert rules.price_limits("688001", "2019-07-22", 10.0, **NEW_STOCK) is None
    assert rules.price_limits("688001", "2019-07-26", 10.0, trading_day_no=5) is None
    assert rules.price_limits("688001", "2019-07-29", 10.0, trading_day_no=6) == (12.0, 8.0)
    assert rules.price_limits("920118", "2021-11-15", 10.0, **NEW_STOCK) is None
    assert rules.price_limits("920118", "2021-11-16", 10.0, trading_day_no=2) == (13.0, 7.0)


@pytest.mark.parametrize("symbol,listed,days", [
    ("603000", "2023-04-10", ["2023-04-10", "2023-04-11", "2023-04-12", "2023-04-13", "2023-04-14"]),
    ("300999", "2020-08-24", ["2020-08-24", "2020-08-25", "2020-08-26", "2020-08-27", "2020-08-28"]),
])
def test_the_five_free_days_belong_to_the_day_of_listing(symbol, listed, days):
    for number, day in enumerate(days, start=1):
        assert rules.price_limits(symbol, day, 10.0, trading_day_no=number) is None
        assert rules.price_limits(symbol, day, 10.0, facts=Facts(listed=listed)) is None
        assert rules.price_limits(symbol, day, 10.0, facts=Facts(listed=listed), trading_day_no=number) is None
        if number < 5:                    # one that was listed a session before the reform has its limit on all these days
            assert rules.price_limits(symbol, day, 10.0, trading_day_no=number + 1) is not None
    after = "2023-04-17" if symbol == "603000" else "2020-08-31"
    assert rules.price_limits(symbol, after, 10.0, trading_day_no=6) is not None
    assert rules.price_limits(symbol, after, 10.0, facts=Facts(listed=listed)) is not None


@pytest.mark.parametrize("symbol,listed,own,ordinary", [
    ("600000", "2012-06-04", 1, (11.0, 9.0)), ("000001.SZ", "2012-06-04", 1, (11.0, 9.0)), ("300001", "2012-06-04", 1, (11.0, 9.0)),
    ("603000", "2015-06-01", 1, (11.0, 9.0)), ("002726", "2015-06-01", 1, (11.0, 9.0)), ("300400", "2015-06-01", 1, (11.0, 9.0)),
    ("603000", "2023-05-08", 5, (11.0, 9.0)), ("001286", "2023-05-08", 5, (11.0, 9.0)), ("300999", "2021-03-01", 5, (12.0, 8.0)),
    ("688001", "2019-07-22", 5, (12.0, 8.0)), ("920118", "2021-11-15", 1, (13.0, 7.0)),
])
def test_how_many_days_after_a_listing_have_a_rule_of_their_own(symbol, listed, own, ordinary):
    first = date.fromisoformat(listed)                                   # a Monday
    for number, ahead in enumerate((0, 1, 2, 3, 4, 7, 8), start=1):
        limits = rules.price_limits(symbol, first + timedelta(days=ahead), 10.0, facts=Facts(listed=listed), trading_day_no=number)
        assert (limits == ordinary) is (number > own), number


def test_the_listing_day_of_the_facts_wins_over_counting_back():
    # Day 5 of a share listed before the reform whose first week had a suspension: counted back it would seem listed after it.
    assert rules.price_limits("603000", "2023-04-14", 10.0, trading_day_no=5) is None
    assert rules.price_limits("603000", "2023-04-14", 10.0, trading_day_no=5, facts=Facts(listed="2023-04-06")) == (11.0, 9.0)


@pytest.mark.parametrize("symbol,day", [("600000", "1996-12-16"), ("000001.SZ", "1996-12-16"), ("300001", "2009-10-30")])
def test_before_december_2013_a_first_day_had_no_limit(symbol, day):
    assert rules.price_limits(symbol, day, 10.0, trading_day_no=1) is None
    assert rules.price_limits(symbol, day, 10.0, trading_day_no=2) == (11.0, 9.0)


def test_funds_and_an_unknown_listing_have_ordinary_days():
    assert rules.price_limits("510300", "2024-06-03", 1.0, **NEW_STOCK) == (1.1, 0.9)
    assert rules.price_limits("600000", "2024-06-03", 10.0) == (11.0, 9.0)
    assert rules.price_limits("600000", "2024-06-03", 10.0, facts=Facts(listed="1999-11-10")) == (11.0, 9.0)


@pytest.mark.parametrize("number", [0, -1, 1.5, True])
def test_a_trading_day_number_counts_from_one(number):
    with pytest.raises(ValueError):
        rules.price_limits("600000", "2024-06-03", 10.0, trading_day_no=number)


def test_the_one_price_pattern_ends_with_the_five_percent():
    assert rules.st_pattern_applies("600000", "2026-07-03") is True
    assert rules.st_pattern_applies("600000", "2026-07-06") is False
    assert rules.st_pattern_applies("600000", "1998-04-22") is True
    assert rules.st_pattern_applies("600000", "1998-04-21") is False       # no ST shares yet
    for symbol in ("300750", "159915", "510300", "688981", "920118", "AAPL", "00700"):
        assert rules.st_pattern_applies(symbol, "2020-08-21") is False
    assert rules.st_pattern_applies("600000", "2024-06-03", facts=ST) is False


def test_the_tables_name_only_classes_of_the_contract():
    assert set(rules.LIMIT_TABLE) | {rules.NO_LIMIT} == set(contracts.LIMIT_CLASSES)
    assert set(rules.NEW_LISTINGS) == {"main", "main_szse", "chinext", "star", "bse"}
    for table in (*rules.LIMIT_TABLE.values(), *rules.NEW_LISTINGS.values(), rules.HK_SPREADS, rules.HK_FUND_SPREADS,
                  rules.US_BELOW_A_DOLLAR):
        days = [row[0] for row in table]
        assert days == sorted(set(days))


# ------------------------------------------------------------------ #
#  Ticks
# ------------------------------------------------------------------ #

@pytest.mark.parametrize("symbol,tick", [("600000", 0.01), ("920118", 0.01), ("SHA:DEMO", 0.01), ("510300", 0.001),
                                         ("LOF:161725", 0.001), ("SHA:508000", 0.001)])
def test_mainland_ticks_do_not_depend_on_day_or_price(symbol, tick):
    for day in ("2005-01-04", "2026-12-24", None):
        for price in (0.5, 25.0, 1500.0, None):
            assert rules.tick_size(symbol, day, price) == tick


# (from, [(a price inside the band, its upper end, the tick)])
SHARES = [
    ("2005-07-01", [(0.2, 0.25, .001), (0.4, 0.5, .005), (1.5, 2, .01), (4, 5, .025), (20, 30, .05), (40, 50, .1), (80, 100, .25),
                    (150, 200, .5), (600, 1000, 1), (5000, None, 2.5)]),
    ("2005-07-04", [(0.2, 0.25, .001), (0.4, 0.5, .005), (1.5, 2, .01), (4, 5, .025), (60, 100, .05), (150, 200, .1), (300, 500, .2),
                    (600, 1000, .5), (1500, 2000, 1), (3000, 5000, 2), (6000, None, 5)]),
    ("2006-07-24", [(0.2, 0.25, .001), (0.4, 0.5, .005), (4, 10, .01), (15, 20, .02), (60, 100, .05), (150, 200, .1), (300, 500, .2),
                    (600, 1000, .5), (1500, 2000, 1), (3000, 5000, 2), (6000, None, 5)]),
    ("2025-08-04", [(0.2, 0.25, .001), (0.4, 0.5, .005), (4, 10, .01), (15, 20, .01), (30, 50, .02), (60, 100, .05), (150, 200, .1),
                    (300, 500, .2), (600, 1000, .5), (1500, 2000, 1), (3000, 5000, 2), (6000, None, 5)]),
    ("2026-08-03", [(0.2, 0.25, .001), (0.4, 0.5, .005), (4, 10, .005), (15, 20, .01), (30, 50, .02), (60, 100, .05),
                    (150, 200, .1), (300, 500, .2), (600, 1000, .5), (1500, 2000, 1), (3000, 5000, 2), (6000, None, 5)]),
]
FUNDS = [(0.5, 1, .001), (3, 5, .002), (8, 10, .005), (15, 20, .01), (60, 100, .02), (150, 200, .05), (300, 500, .1),
         (600, 1000, .2), (1500, 2000, .5), (6000, None, 1)]


@pytest.mark.parametrize("day,bands", [
    *SHARES, *((last_old, SHARES[at][1]) for at, last_old in enumerate(("2005-06-30", "2006-07-21", "2025-08-01", "2026-07-31")))])
@pytest.mark.parametrize("symbol", ["HKG:00700", "HKG:DEMO", "HKG:00823"])
def test_hong_kong_shares_and_trusts_on_both_sides_of_each_change(symbol, day, bands):
    check_bands(symbol, day, bands)


def check_bands(symbol, day, bands):
    """Inside each band, at its upper end, which belongs to it, and just above that end."""
    for at, (inside, top, tick) in enumerate(bands):
        assert rules.tick_size(symbol, day, inside) == tick
        if top:
            assert rules.tick_size(symbol, day, top) == tick
            assert rules.tick_size(symbol, day, round(top + 0.001, 3)) == bands[at + 1][2]


@pytest.mark.parametrize("symbol", ["HKG:02800", "HKG:07226", "HKG:03033"])
def test_hong_kong_funds_have_their_own_spreads_since_june_2020(symbol):
    check_bands(symbol, "2020-05-29", SHARES[2][1])
    for day in ("2020-06-01", "2025-08-04", "2026-08-03"):          # the cuts for shares leave them alone
        check_bands(symbol, day, FUNDS)


@pytest.mark.parametrize("symbol", ["HKG:02819", "HKG:03053", "HKG:09077", "HKG:83199"])
def test_hong_kong_funds_of_bonds_have_one_tick(symbol):
    for day in ("2005-06-30", "2020-05-29", "2020-06-01", "2026-12-24", None):
        for price in (12.15, 99.35, 1194.65, 9136.10):
            assert rules.tick_size(symbol, day, price) == 0.05
    assert rules.hk_class(symbol) == "hk_etf"                      # free of stamp duty like every fund


def test_us_ticks():
    assert rules.tick_size("AAPL", "2026-01-05", 200.0) == 0.01 == rules.tick_size("AAPL", "2026-01-05", 1.0)
    assert rules.tick_size("NASDAQ:DEMO", "2006-01-30", 0.5) == 0.01
    assert rules.tick_size("NASDAQ:DEMO", "2006-01-31", 0.5) == 0.0001


@pytest.mark.parametrize("price", [None, 0, float("nan")])
def test_a_tick_that_depends_on_the_price_needs_one(price):
    with pytest.raises(ValueError):
        rules.tick_size("HKG:00700", "2024-01-02", price)


# ------------------------------------------------------------------ #
#  Same-day resale
# ------------------------------------------------------------------ #

@pytest.mark.parametrize("symbol,last_old,first_new", [
    ("SHA:513100", "2015-01-16", "2015-01-19"), ("SHA:510900", "2015-01-16", "2015-01-19"),
    ("SHE:159920", "2015-01-16", "2015-01-19"), ("LOF:162411", "2015-01-16", "2015-01-19"),
    ("SHE:159980", "2020-01-17", "2020-01-20"), ("SHE:159985", "2020-01-17", "2020-01-20"),
])
def test_same_day_resale_begins_on_its_day(symbol, last_old, first_new):
    assert rules.can_resell_same_day(symbol, day=last_old) is False
    assert rules.can_resell_same_day(symbol, day=first_new) is True
    assert rules.can_resell_same_day(symbol) is True
    assert rules.can_resell_same_day(symbol, Facts(same_day_resale=True), day=last_old) is False


@pytest.mark.parametrize("symbol,allowed", [
    ("SHA:511010", True), ("SHA:511880", True), ("SHA:518880", True), ("SHE:159934", True), ("SHA:551000", True),
    ("SHA:520500", True), ("SHA:526000", True), ("ETF:513100", True),
    ("SHA:510300", False), ("SHE:159915", False), ("SHA:588000", False), ("SHA:517080", False), ("SHA:520000", False),
    ("SHA:501018", False), ("LOF:161725", False), ("SHA:600000", False), ("SHE:300750", False), ("BJ:920118", False),
    ("SHA:DEMO", False), ("HKG:00700", True), ("HKG:DEMO", True), ("AAPL", True), ("NASDAQ:DEMO", True),
])
def test_what_can_be_sold_on_the_day_of_its_purchase(symbol, allowed):
    assert rules.can_resell_same_day(symbol) is allowed
    assert rules.can_resell_same_day(symbol, day="2010-01-04") is (allowed and symbol not in (
        "SHA:520500", "SHA:526000", "ETF:513100"))


def test_a_stated_fact_wins_over_the_lists():
    assert rules.can_resell_same_day("SHA:501018", Facts(same_day_resale=True)) is True
    assert rules.can_resell_same_day("SHA:518880", Facts(same_day_resale=False)) is False
    assert rules.can_resell_same_day("SHA:518880", Facts()) is True
    assert rules.can_resell_same_day("AAPL", Facts(same_day_resale=False)) is True          # no such rule outside the mainland


# ------------------------------------------------------------------ #
#  Lots
# ------------------------------------------------------------------ #

def test_the_lot_of_a_hong_kong_stock_comes_from_the_facts():
    listed = rules.lot_rule("HKG:00005", facts=Facts(lot=400, lot_source="exchange", lot_as_of="2026-12-24"))
    assert (listed.minimum, listed.step, listed.assumed) == (400, 400, False) and "400" in listed.note and "2026-12-24" in listed.note
    guessed = rules.lot_rule("HKG:00005", facts=Facts(lot=500, lot_source="assumed"))
    assert (guessed.step, guessed.assumed, guessed.note) == (500, True, rules.HK_LOT_NOTE)
    for facts in (None, Facts(), Facts(lot_source="exchange")):
        rule = rules.lot_rule("HKG:DEMO", facts=facts)
        assert (rule.step, rule.assumed, rule.note) == (100, True, rules.HK_LOT_NOTE)


def test_other_lots_follow_from_the_code_and_an_override_wins():
    stated = Facts(lot=200, lot_source="exchange")
    assert rules.lot_rule("688981", facts=stated) == rules.LotRule(200, 1)
    assert rules.lot_rule("SHE:302132", facts=stated) == rules.LotRule(100, 100)
    assert rules.lot_rule("AAPL", facts=stated) == rules.LotRule(1, 1)
    assert rules.lot_rule("SHA:DEMO") == rules.LotRule(100, 100) and rules.lot_rule("NASDAQ:DEMO") == rules.LotRule(1, 1)
    assert rules.lot_rule("HKG:00005", override=50, facts=stated) == rules.LotRule(50, 50)


# ------------------------------------------------------------------ #
#  The demo's tickers and the lists
# ------------------------------------------------------------------ #

@pytest.mark.parametrize("ticker,market", [("SHA:DEMO", "a_share"), ("SHE:DEMOZ", "a_share"), ("HKG:DEMO", "hk"), ("NASDAQ:DEMO", "us"),
                                           ("NYSE:DEMOX", "us"), ("US:DEMO", "us")])
def test_demo_tickers_need_no_resolve(ticker, market, monkeypatch):
    def refuse(*args, **kwargs):
        raise AssertionError("resolve was asked")
    monkeypatch.setattr(rules._symbols, "resolve", refuse)
    info = rules.listing(ticker)
    assert (info.market, info.kind) == (market, "stock")
    assert rules.price_limits(ticker, "2024-06-03", 10.0) == ((11.0, 9.0) if market == "a_share" else None)
    assert rules.tick_size(ticker, "2024-06-03", 10.0) == 0.01


def test_every_list_names_its_source_and_day_and_no_code_has_two_classes():
    data = json.loads(rules.LISTS_FILE.read_text(encoding="utf-8"))
    assert data["version"]
    spans = {}
    bonds = [code for row in data["lists"] if row["class"] == "hk_part_b" for code in row["codes"]]
    assert len(bonds) == 48 and all(rules.hk_class(f"HKG:{code}") == "hk_etf" for code in bonds)     # a part of that class
    for row in data["lists"]:
        assert "https://" in row["source"], row["class"]
        assert date.fromisoformat(row["as_of"])
        for code in row["codes"]:
            first, _, last = code.partition("-")
            last = last or first
            assert len(first) == len(last) == (5 if row["exchange"] == "HKEX" else 6) and first <= last
            if row["class"] != "hk_part_b":
                spans.setdefault(row["exchange"], []).append((first, last))
    for found in spans.values():
        found.sort()
        assert all(one[1] < two[0] for one, two in zip(found, found[1:]))


def test_the_lists_are_the_exchanges_own():
    """The codes were copied by a script from the exchanges' files. Whoever renews them writes the new digest here; a slip of
    the keyboard in one of the 419 codes fails."""
    data = json.loads(rules.LISTS_FILE.read_text(encoding="utf-8"))
    rows = [[row["class"], row["exchange"], row["codes"]] for row in data["lists"]]
    assert hashlib.sha256(json.dumps(rows).encode()).hexdigest()[:16] == "48059796056968e9"


def test_hong_kong_funds_and_trusts_are_told_by_their_codes():
    assert [rules.hk_class(f"HKG:{code}") for code in ("02800", "03033", "07226", "82800", "09834", "83188")] == ["hk_etf"] * 6
    assert [rules.hk_class(f"HKG:{code}") for code in ("00823", "02778", "87001")] == ["hk_reit"] * 3
    assert [rules.hk_class(symbol) for symbol in ("HKG:00700", "HKG:02850", "HKG:DEMO", "AAPL", "SHA:510300")] == [None] * 5
