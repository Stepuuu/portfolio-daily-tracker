"""backtesting.data.sources: what each address answers, read into figures; nonsense is an error, never "no events" (offline)."""
import json
from datetime import datetime, timezone

import httpx
import pytest

from backtesting.data import sources
from tests.fake_market import FakeMarket, fund_page, yahoo_answer

NOW = datetime(2026, 12, 26, 4, 0, tzinfo=timezone.utc)


@pytest.fixture
def answers(monkeypatch):
    """``answers.body`` is what the address says next; ``asked`` the requests."""
    class Answers:
        status, body, asked = 200, "", []

        def read(self, source, url, params=None):
            self.asked.append((source, url, dict(params or {})))
            body = self.body.pop(0) if isinstance(self.body, list) else self.body
            if isinstance(body, Exception):
                raise body
            return self.status, body if isinstance(body, bytes) else body.encode()
    state = Answers()
    state.asked = []
    monkeypatch.setattr(sources, "read", state.read)
    monkeypatch.setattr(sources, "YAHOO_ASKED", True)
    return state


def file_of(*rows):
    return "var x=" + json.dumps({"total": len(rows), "data": list(rows)}) + "\n/* a comment with { in it */"


# -- Sina -------------------------------------------------------------------------------------------

def test_a_stocks_factor_file_is_the_reference_price_over_the_close_before(answers):
    answers.body = file_of({"d": "2024-06-19", "f": "1.10"}, {"d": "2023-06-30", "f": "1.05"}, {"d": "1900-01-01", "f": "1.0"})
    assert sources.sina_stock("sh600519") == {"2023-06-30": pytest.approx(1 / 1.05), "2024-06-19": pytest.approx(1.05 / 1.10)}
    source, url, _ = answers.asked[0]
    assert source == "sina" and url.endswith("/realstock/company/sh600519/hfq.js")


def test_a_funds_file_has_units_and_cash_and_a_stocks_file_is_not_one(answers):
    answers.body = file_of({"d": "2025-01-10", "f": "1", "s": "1.2", "u": "0.05"}, {"d": "2022-08-29", "f": "1", "s": "1.2", "u": "0"},
                           {"d": "1900-01-01", "f": "1", "s": "1", "u": "0"})
    assert sources.sina_fund("sh510500") == {"2022-08-29": (0.0, pytest.approx(0.2)), "2025-01-10": (0.05, 0.0)}
    answers.body = file_of({"d": "1900-01-01", "f": "1"})
    with pytest.raises(ValueError):
        sources.sina_fund("sh510500")
    answers.body = file_of({"d": "2025-01-10", "f": "1", "s": "1", "u": "-0.05"}, {"d": "1900-01-01", "f": "1", "s": "1", "u": "0"})
    with pytest.raises(ValueError, match="goes down"):
        sources.sina_fund("sh510500")


def test_hong_kong_cash_is_undone_by_the_factor_so_far(answers):
    answers.body = file_of({"d": "2022-01-20", "f": "5", "c": "18"}, {"d": "2014-05-15", "f": "5", "c": "1"}, {"d": "1900-01-01", "f": "1", "c": "0"})
    found = sources.sina_hk("00700")
    assert found["2014-05-15"] == (1.0, 4.0) and found["2022-01-20"] == (pytest.approx(3.4), 0.0), "17 for what are five shares now"


def test_a_404_is_an_instrument_the_source_does_not_know_and_everything_else_is_no_answer(answers):
    answers.status, answers.body = 404, "gone"
    assert sources.sina_stock("sh600519") is None and sources.sina_hk("02800") is None and sources.sina_us("AAPL") is None
    answers.status = 456                                            # Sina's own "too many requests"
    with pytest.raises(sources.Refused):
        sources.sina_stock("sh600519")


@pytest.mark.parametrize("body", ["", "<html>forbidden</html>", "var x={}", 'var x={"data": []}', 'var x={"data": [{"d": "2024-01-02", "f": "0"}]}',
                                  'var x={"data": [{"d": "2024-01-02", "f": "nan"}]}', 'var x={"data": [{"d": "soon", "f": "1"}]}'])
def test_a_factor_file_that_is_none_is_never_an_empty_list_of_events(answers, body):
    answers.body = body
    for ask in (sources.sina_stock, sources.sina_fund, sources.sina_hk, sources.sina_us):
        with pytest.raises((ValueError, KeyError)):
            ask("x")


def test_a_us_code_sina_does_not_know_has_a_file_without_events(answers):
    answers.body = file_of({"d": "1900-01-01", "f": "1"})
    assert sources.sina_us("NOTHING") is None


def test_sinas_bars_are_traded_prices_and_null_is_nothing(answers):
    answers.body = json.dumps([{"day": "2026-12-25", "open": "1.1", "high": "1.3", "low": "1.0", "close": "1.2", "volume": "500"}])
    frame = sources.sina_bars("sh600519")
    assert frame.iloc[0].tolist() == [1.1, 1.3, 1.0, 1.2, 500.0] and answers.asked[0][2]["datalen"] == sources.SINA_BARS_MOST == 1970
    answers.body = "null"
    assert sources.sina_bars("sh600519").empty
    answers.body = '{"error": 1}'
    with pytest.raises(ValueError):
        sources.sina_bars("sh600519")


# -- Eastmoney --------------------------------------------------------------------------------------

def table(*rows, pages=1):
    return json.dumps({"result": {"pages": pages, "data": list(rows)}, "code": 0})


EMPTY = json.dumps({"result": None, "code": 9201, "message": "返回数据为空"})


def test_figures_per_ten_shares_are_exact_per_share(answers):
    answers.body = table({"EX_DIVIDEND_DATE": "2024-06-19 00:00:00", "PRETAX_BONUS_RMB": 2.56, "BONUS_IT_RATIO": 3},
                         {"EX_DIVIDEND_DATE": "2024-06-19 00:00:00", "PRETAX_BONUS_RMB": 0.44, "BONUS_IT_RATIO": None},
                         {"EX_DIVIDEND_DATE": None, "PRETAX_BONUS_RMB": 9})
    assert sources.em_a_dividends("600519") == {"2024-06-19": (0.3, 0.3)}
    answers.body = table({"EX_DIVIDEND_DATE": "2022-01-27 00:00:00", "PLACING_RATIO": 1.5, "ISSUE_PRICE": 14.43, "EQUITY_RECORD_DATE": "2022-01-18 00:00:00"})
    assert sources.em_rights("600030") == {"2022-01-27": (0.15, 14.43, "2022-01-18")}


def test_an_empty_table_is_no_event_and_any_other_refusal_is_an_error(answers):
    answers.body = EMPTY
    assert sources.em_rights("600519") == {} and sources.em_a_dividends("600519") == {} and sources.em_hk("00700") == {} and sources.em_us("AAPL", "O") == {}
    for body in (json.dumps({"result": None, "code": 9501, "message": "报表不存在"}), "[]", "null", json.dumps({"result": {"data": None}})):
        answers.body = body
        with pytest.raises(ValueError):
            sources.em_rights("600519")


def test_a_table_is_read_to_its_last_page(answers):
    rows = [{"EX_DIVIDEND_DATE": f"202{n}-06-19", "PRETAX_BONUS_RMB": 1} for n in range(3)]
    answers.body = [table(row, pages=3) for row in rows]
    assert len(sources.em_a_dividends("600519")) == 3 and [asked[2]["pageNumber"] for asked in answers.asked] == [1, 2, 3]


@pytest.mark.parametrize("text, cash, shares", [
    ("末期息每股派美元0.10元(相当于港币0.78元(计算值))", 0.78, 0), ("每股派港币0.5元", 0.5, 0), ("每10股派送1股", 0, 0.1), ("派港元1.2元", 1.2, 0),
    ("实物分派某公司股份(相当于每股派18.13港元)", 18.13, 0), ("股息另行公布", 0, 0)])
def test_a_hong_kong_dividend_is_read_from_its_sentence(answers, text, cash, shares):
    answers.body = table({"EX_DIVIDEND_DATE": "2024-05-09", "PLAN_EXPLAIN": text, "DIVIDEND_DATE": "2024-06-21"})
    found = sources.em_hk("00005")["2024-05-09"]
    assert (found.cash, found.shares) == (cash, shares) and found.pay == "2024-06-21"
    assert bool(found.unread) == (not cash and not shares), "an unread sentence is kept, not taken for zero"


def test_a_final_and_a_special_dividend_of_one_day_are_added_up(answers):
    answers.body = table({"EX_DIVIDEND_DATE": "2024-05-09", "PLAN_EXPLAIN": "派港币0.1元", "DIVIDEND_DATE": "2024-06-21"},
                         {"EX_DIVIDEND_DATE": "2024-05-09", "PLAN_EXPLAIN": "派港币0.2元", "DIVIDEND_DATE": "2024-06-28"})
    assert sources.em_hk("00005")["2024-05-09"][:4] == (0.3, 0.0, (), "2024-06-28")


def test_a_us_payment_that_is_not_plain_cash_is_kept_apart(answers):
    answers.body = table({"EX_DIVIDEND_DATE": "2024-01-02", "PLAN_EXPLAIN": "每股派0.5美元", "ASSIGN_TYPE": "Cash", "BONUS_PAY_DATE": "2024-01-12"},
                         {"EX_DIVIDEND_DATE": "2024-01-02", "PLAN_EXPLAIN": "每股派15美元", "ASSIGN_TYPE": "Special cash"},
                         {"EX_DIVIDEND_DATE": "2025-01-02", "PLAN_EXPLAIN": "另行公布"})
    assert sources.em_us("COST", "O") == {"2024-01-02": (0.5, 15.0, "2024-01-12")}


def test_a_funds_page_has_dividends_and_splits_or_is_refused(answers):
    answers.body = fund_page("510500", dividends=[("2025-01-09", "2025-01-10", 0.072, "2025-01-16")], splits=[("2022-08-26", 1.1454)])
    page = sources.em_fund("510500")
    assert page.dividends == {"2025-01-10": (0.072, "2025-01-09", "2025-01-16")} and page.splits == {"2022-08-26": pytest.approx(0.1454)}
    for body in ("<html><title>东方财富网</title></html>", fund_page("510300"), ""):
        answers.body = body
        with pytest.raises(ValueError, match="has changed"):
            sources.em_fund("510500")


# -- Yahoo ------------------------------------------------------------------------------------------

BARS = [("2024-06-07", 1200.0, 1216.0, 1180.0, 1208.0, 4e7), ("2024-06-10", 120.0, 123.0, 117.0, None, 3e8)]


def test_a_chart_has_bars_dividends_and_splits_by_exchange_day(answers):
    answers.body = json.dumps(yahoo_answer("NVDA", BARS, dividends={"2024-06-11": 0.01}, splits={"2024-06-10": (10, 1)}, listed="1999-01-22"))
    chart = sources.yahoo_chart("NVDA", "2024-06-01", NOW)
    assert [str(day.date()) for day in chart.bars.index] == ["2024-06-07", "2024-06-10"] and chart.bars["close"].isna().tolist() == [False, True]
    assert (chart.dividends, chart.splits, chart.listed) == ({"2024-06-11": 0.01}, {"2024-06-10": (10, 1)}, "1999-01-22")
    params = answers.asked[0][2]
    assert params["period2"] > NOW.timestamp(), "always up to now: a later split would be in the prices and not in the list"


def test_a_spin_off_keeps_its_odd_ratio(answers):
    answers.body = json.dumps(yahoo_answer("GE", BARS, splits={"2024-04-02": (1253, 1000), "2021-08-02": (1, 8)}))
    assert sources.yahoo_chart("GE", "2021-01-01", NOW).splits == {"2024-04-02": (1253, 1000), "2021-08-02": (1, 8)}


@pytest.mark.parametrize("body", ["{}", '{"chart": {"result": null}}', '{"chart": {"result": []}}',
                                  json.dumps(yahoo_answer("OTHER", BARS))])
def test_a_chart_that_is_none_or_anothers_is_an_error(answers, body):
    answers.body = body
    with pytest.raises(ValueError):
        sources.yahoo_chart("NVDA", "2024-06-01", NOW)


def test_a_refusal_of_yahoo_is_taken_at_its_word(answers):
    for status in (401, 403, 429):
        answers.status, answers.body = status, "Too Many Requests"
        answers.asked.clear()
        with pytest.raises(sources.Refused, match=str(status)):
            sources.yahoo_chart("NVDA", "2024-06-01", NOW)
        assert len(answers.asked) == 1, "one address, once, and no other library"


def test_yahoo_is_not_asked(answers, monkeypatch):
    monkeypatch.setattr(sources, "YAHOO_ASKED", False)
    with pytest.raises(sources.Refused, match="not asked"):
        sources.yahoo_chart("NVDA", "2024-06-01", NOW)
    assert not answers.asked


# -- CSI and Tencent's quote -----------------------------------------------------------------------------------

def test_csi_is_asked_twice_when_it_is_slow_and_answers_for_the_index_asked_for(answers):
    good = json.dumps({"code": "200", "data": [{"indexCode": "H00300", "tradeDate": "20240103", "close": 4400.5}, {"indexCode": "H00300", "tradeDate": "20240102", "close": 4500}]})
    answers.body = [httpx.ReadTimeout("slow"), good]
    closes = sources.csi_closes("H00300", "2024-01-01", "2024-01-31")
    assert closes.tolist() == [4500.0, 4400.5] and len(answers.asked) == 2
    answers.body = [httpx.ReadTimeout("slow"), httpx.ReadTimeout("slow")]
    with pytest.raises(httpx.ReadTimeout):
        sources.csi_closes("H00300", "2024-01-01", "2024-01-31")
    for body in (good.replace("H00300", "000300"), good.replace("4500", "0"), json.dumps({"code": "500", "data": None}), "null"):
        answers.body = body
        with pytest.raises(ValueError):
            sources.csi_closes("H00300", "2024-01-01", "2024-01-31")


def quote(code="00005", lot="400", market="100", at="2026/12/24 11:59:59", fields=78):
    row = [""] * fields
    row[:3], row[30] = [market, "\u6c47\u4e30\u63a7\u80a1", code], at
    if fields > 60:
        row[60] = lot
    return (f'v_hk{code}="' + "~".join(row) + '";').encode("gb18030")


def test_the_board_lot_is_in_tencents_quote(answers):
    answers.body = quote()
    assert sources.hk_lot("00005") == (400, "\u6c47\u4e30\u63a7\u80a1", "2026-12-24")
    assert answers.asked[0][:2] == (sources.TENCENT, "https://qt.gtimg.cn/q=hk00005")
    answers.body = b'v_pv_none_match="1";'
    assert sources.hk_lot("00005") is None
    for body in (quote(lot=""), quote(lot="0"), quote(lot="100.5"), quote(at=""), quote(market="51"), quote(fields=60),
                 quote("00006").replace(b"v_hk00006", b"v_hk00005")):
        answers.body = body
        with pytest.raises(ValueError):
            sources.hk_lot("00005")
    answers.status = 403
    with pytest.raises(sources.Refused):
        sources.hk_lot("00005")


def test_the_proxies_are_those_of_each_source(monkeypatch):
    seen = {}
    monkeypatch.setattr(sources.polite, "fetch", lambda url, **options: seen.update({url: (options["proxy"], options["use_env_proxy"])}) or (200, b""))
    monkeypatch.delenv("TRACKER_YAHOO_PROXY", raising=False), monkeypatch.delenv("TRACKER_EASTMONEY_PROXY", raising=False)
    for source in ("sina", "eastmoney", "yahoo"):
        sources.read(source, source)
    assert seen == {"sina": (None, False), "eastmoney": (None, False), "yahoo": (None, True)}
    monkeypatch.setenv("TRACKER_YAHOO_PROXY", "http://p.example:1"), monkeypatch.setenv("TRACKER_EASTMONEY_PROXY", "1")
    for source in ("eastmoney", "yahoo"):
        sources.read(source, source)
    assert seen["eastmoney"] == (None, True) and seen["yahoo"] == ("http://p.example:1", True)


def test_the_stand_in_answers_in_the_form_of_the_real_addresses(monkeypatch):
    """tests/fake_market.py is read by the same functions as the real answers."""
    market = FakeMarket(monkeypatch)
    market.sina["sh600000"], market.sina["hk00005"] = {"2024-01-03": 1.05}, {"2024-01-03": {"f": 1.0, "c": 0.5}}
    assert list(sources.sina_stock("sh600000")) == ["2024-01-03"] and sources.sina_hk("00005") == {"2024-01-03": (0.5, 0.0)}
    assert sources.sina_hk("02800") is None and sources.em_a_dividends("600000") == {} and sources.em_fund("510300").dividends == {}
    market.silent.add("sina")
    with pytest.raises(httpx.ConnectError):
        sources.sina_stock("sh600000")
