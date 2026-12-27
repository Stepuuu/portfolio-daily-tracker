"""CSV export: what a spreadsheet shows is what the page shows; a text cell is never a formula, numbers stay numbers."""
import csv
import io
import re

import pytest

from backtesting.export import PARTS, to_csv, to_json
from core.texts import msg
from tests.backtesting.test_run_sums import finished, loader, service   # noqa: F401  (fixtures: runs of the service on invented stocks)

DANGEROUS = ("=", "+", "-", "@", "\t", "\r")


def tables(text):
    """{title: rows} of the whole file."""
    out, title = {}, None
    for row in csv.reader(io.StringIO(text.lstrip("\ufeff"))):
        if len(row) == 1 and row[0].startswith("[") and row[0].endswith("]"):
            title = row[0][1:-1]
            out[title] = []
        elif row:
            out[title].append(row)
    return out


def rows_of(table):
    """The rows under their headings; every row has as many cells as there are headings."""
    head, *rows = table
    assert {len(row) for row in rows} <= {len(head)}
    return [dict(zip(head, row)) for row in rows]


@pytest.fixture(scope="module")
def runs():
    return {}


@pytest.fixture
def run(service, runs):                                                # noqa: F811
    def get(**body):
        name = str(sorted(body.items()))
        if name not in runs:
            runs[name] = finished(service, body).result
        return runs[name]
    return get


def test_the_trades_are_those_of_the_page_with_every_fee_and_both_share_counts(run):
    """A split of 4 new shares for one between purchase and sale: 100 bought, 500 sold. The older table wrote 500 at the price of the purchase."""
    result = run(ticker="00700", preset="ma_trend", period="10y")
    rows = rows_of(tables(to_csv(result))["每笔交易"])
    assert len(rows) == len(result["trades"]) > 5
    for row, trade in zip(rows, result["trades"]):
        assert (row["买入日"], row["卖出日"]) == (trade["buy_date"], trade["sell_date"] or "") and (row["还拿着"] == "是") == trade["open"]
        assert float(row["买入股数"]) == trade["buy_quantity"] and float(row["卖出股数"]) == trade["sell_quantity"]
        assert float(row["买入价"]) == trade["buy_price"] and float(row["卖出价"] or 0) == (trade["sell_price"] or 0)
        assert int(row["交易日数"]) == trade["days"], "trading days, as on the page"
        assert float(row["收益 %"]) == pytest.approx(trade["return"] * 100, abs=1e-3) and float(row["盈亏"]) == trade["pnl"]
        assert float(row["分红"] or 0) == (trade["dividends"] or 0) and float(row["股息税"] or 0) == (trade["dividend_tax"] or 0)
        single = [float(row[name]) for name in ("佣金", "印花税", "交易费", "证监会征费", "会财局征费") if row.get(name)]
        assert len(single) > 1 and sum(single) == pytest.approx(trade["fees"], abs=0.011) == pytest.approx(float(row["费用合计"]), abs=0.011)
    changed = [row for row in rows if row["买入股数"] != row["卖出股数"]]
    assert changed and all(float(row["卖出股数"]) == 5 * float(row["买入股数"]) for row in changed)


def test_the_days_are_as_many_as_the_page_counts_and_the_cash_of_the_last_one_is_cash(run):
    result = run(ticker="600519", preset="ma_trend", period="10y")
    rows, series = rows_of(tables(to_csv(result))["每天"]), result["series"]
    assert [row["日期"] for row in rows] == series["dates"][series["window"]:] and len(rows) == result["facts"]["period"]["bars"]
    for row, at in ((rows[0], series["window"]), (rows[-1], len(series["dates"]) - 1)):
        assert float(row["净值"]) == series["equity"][at] and float(row[result["core"]["hold"]["label"]]) == series["hold"][at]
        assert float(row["净值"]) - float(row["其中现金"]) == pytest.approx(series["position"][at] * series["equity"][at], abs=0.02 + 1e-5 * series["equity"][at])


def test_every_setting_has_the_value_that_was_used_and_who_chose_it(run):
    result = run(ticker="600519", preset="ma_trend", period="10y")
    rows = rows_of(tables(to_csv(result))["设定"])
    assert len(rows) == len(result["settings"])
    said = {row["设定"]: row for row in rows}
    assert said["买入佣金"]["用的是"] == "0.025%" and float(said["买入佣金"]["数值"]) == 0.00025 and said["买入佣金"]["谁定的"] == "默认"
    # What was paid says more than the rate that was set, where the run knows it.
    result["costs"]["slippage_text"] = "每边 0.05%，这次实际平均 0.17%"
    assert {row["设定"]: row for row in rows_of(tables(to_csv(result))["设定"])}["滑点"]["用的是"] == "每边 0.05%，这次实际平均 0.17%"
    assert said["每手股数"]["数值"] == "100" and said["时间" if "时间" in said else "区间"]["谁定的"] == "自己选的"
    for_programs = dict(tables("[x]\n" + to_csv(result, "manifest").lstrip("\ufeff"))["x"])
    assert (for_programs["commission_buy"], for_programs["lot_size"], for_programs["min_commission"]) == ("0.00025", "100", "5.0"), "a fee nobody typed is no empty cell"


def test_the_events_are_told_and_the_technical_part_is_the_last(run):
    result = run(ticker="600519", preset="buy_and_hold", period="10y")
    whole = tables(to_csv(result))
    events = rows_of(whole["分红和拆股"])
    assert [row["除权日"] for row in events] == [event["date"] for event in result["events"]] and any(float(row["账上多了钱"] or 0) > 0 for row in events)
    assert list(whole)[0] == "结果" and list(whole)[-1] == "核对用"
    compared = {row[0]: row for row in whole["结果"]}
    assert float(compared["一直持有"][1]) == pytest.approx(result["core"]["hold"]["total_return"] * 100, abs=1e-3)


def test_no_word_of_the_program_stands_in_a_chinese_file_and_english_titles_begin_alike(run):
    result = run(ticker="600519", preset="ma_trend", period="10y")
    whole = tables(to_csv(result))
    reasons = {(row["买卖"], row["说明"]) for row in rows_of(whole["成交"])}
    assert ("买入", "条件买入") in reasons and ("卖出", "条件卖出") in reasons
    # Dividends put back into the stock are purchases too, with a reason of their own.
    again = dict(result, fills=[dict(result["fills"][0], reason="reinvest", reason_zh=None)])
    assert rows_of(tables(to_csv(again))["成交"])[0]["说明"] == "分红再买入"
    for title, rows in whole.items():
        if title != "核对用":
            # The names of the settings' values (qfq, real, ...) are for whoever repeats the run.
            cells = {cell for row in rows for cell in row if title != "设定"}
            assert not [cell for cell in cells if re.fullmatch(r"[a-z_]+", cell)], title
    for title in tables(to_csv(result, language="en")):
        assert title[0].isupper(), title


def test_the_headings_are_in_the_language_of_the_page(run):
    result = run(ticker="600519", preset="ma_trend", period="10y")
    shown = tables(to_csv(result, language="en"))
    assert list(shown)[:3] == ["Result", "Trades", "Orders filled"] or "Trades" in shown
    assert shown["Trades"][0][:7] == ["No.", "Bought on", "Bought at", "Shares bought", "Sold on", "Sold at", "Shares sold"]
    assert to_csv(result, language="zh") == to_csv(result) != to_csv(result, language="en")
    assert to_csv(result, "fills", "en") == to_csv(result, "fills"), "a table for a program is the same on every page"


def test_a_record_of_an_earlier_version_can_be_exported_too():
    from backtesting.history.translate import as_schema3
    saved = {"id": "old", "created_at": "2023-01-02T10:00:00", "initial_cash": 1000.0, "metrics": {}, "result": {
        "run_id": "old", "facts": {"currency": "CNY", "capital": 1000.0, "strategy": {"name": "旧"}}, "manifest": {"spec": {"ticker": "SHA:600000"}},
        "equity": [{"date": "2022-01-04", "total_value": 1000.0, "cash": 0.0, "market_value": 1000.0}, {"date": "2022-01-05", "total_value": 1100.0, "cash": 1100.0, "market_value": 0.0}],
        "prices": [], "round_trips": [], "fills": [], "unfilled": [], "benchmark": {}, "metrics": {}}}
    rows = rows_of(tables(to_csv(as_schema3(saved)))["每天"])
    assert [float(row["净值"]) for row in rows] == [1000.0, 1100.0] and [float(row["其中现金"]) for row in rows] == [0.0, 1100.0]


# ------------------------------------------------------------------ #
#  Hostile text
# ------------------------------------------------------------------ #

def result_with_hostile_text():
    return {
        "run_id": "r1", "created_at": "2024-03-01T10:00:00", "headline_zh": "-6.4% 的说明",
        "facts": {"name": "=1+1", "first_date": "2024-01-02", "last_date": "2024-01-31"},
        "manifest": {
            "spec": {"ticker": "@SUM(1)", "market": "CN", "currency": "CNY", "capital": 100000.0,
                     "strategy": {"kind": "strategy", "id": "custom:x", "name": "+SUM(1,2)",
                                  "params": {"note": "=cmd"}},
                     "period": {"preset": "custom", "start": "2024-01-02", "end": "2024-01-31"}},
            "coverage": [{"ticker": "-HYPERLINK(1)", "adjust": "qfq", "source": "\t=x", "rows": 20}],
            "data_sha256": "ab" * 32,
        },
        "settings": [{"group": "strategy", "key": "x", "label": "@label", "text": "-3 天", "value": -3, "default": False}],
        "fills": [{"date": "2024-01-03", "symbol": "=HYPERLINK(\"http://x\")", "direction": "sell",
                   "quantity": 100, "price": 10.5, "commission": 5.0, "pnl": -12.5, "reason": "\r=y",
                   "fees": {"stamp_duty": 0.5}}],
        "trades": [{"no": 1, "buy_date": "2024-01-02", "buy_price": 10.6, "buy_quantity": 100, "sell_date": "2024-01-03", "sell_price": 10.5, "sell_quantity": 100,
                    "open": False, "days": 1, "cost": 1060.0, "pnl": -12.5, "return": -0.0118, "fees": 0.5, "exit_reason_zh": "-止损"}],
        "unfilled": [{"signal_date": "2024-01-04", "symbol": "+x", "direction": "buy", "reason_zh": "=资金"}],
        "events": [{"date": "2024-01-03", "kind": "cash", "text": "+分红", "child": None, "received": 10.0}],
        "equity": [{"date": "2024-01-02", "total_value": 99987.5, "net_value": 0.999875, "drawdown": -0.000125}],
        "benchmark": {"same_stock": {"curve": [{"date": "2024-01-02", "value": 1.0}]}, "index": None},
        "caveats": [{"code": "x", "text": "=提示"}],
    }


def cells(text):
    return [cell for row in csv.reader(io.StringIO(text.lstrip("\ufeff"))) for cell in row]


def is_number(cell):
    try:
        float(cell)
        return True
    except ValueError:
        return False


def test_text_cells_that_start_like_a_formula_are_quoted_with_an_apostrophe():
    result = result_with_hostile_text()
    texts = [to_csv(result)] + [to_csv(result, part) for part in PARTS]
    for text in texts:
        for cell in cells(text):
            assert not cell.startswith(DANGEROUS) or is_number(cell), repr(cell)
    everything = {cell for text in texts for cell in cells(text)}
    # A CR is written as LF so the writer quotes the cell (a bare CR would split the row).
    for expected in ("'=1+1", "'+SUM(1,2)", "'@SUM(1)", "'\t=x", "'\n=y", "'@label", "'-3 天", "'+分红", "'=提示",
                     "'=HYPERLINK(\"http://x\")", "'-止损", "'+x", "'=资金", "'-6.4% 的说明"):
        assert expected in everything, expected


def test_a_text_that_can_be_translated_is_made_harmless_too():
    result = {**result_with_hostile_text(), "caveats": [{"code": "x", "text": msg("{text}（{child}）", text="=1", child="x")}]}
    assert "'=1 (x)" in cells(to_csv(result, language="en")) and "'=1（x）" in cells(to_csv(result, language="zh"))


def test_numbers_stay_numeric():
    result = result_with_hostile_text()
    assert "-12.5" in cells(to_csv(result)) and {"-0.000125", "99987.5"} <= set(cells(to_csv(result, "equity")))


def test_json_is_the_result_itself():
    result = result_with_hostile_text()
    assert '"=1+1"' in to_json(result) and '"\\r=y"' in to_json(result, "fills")
