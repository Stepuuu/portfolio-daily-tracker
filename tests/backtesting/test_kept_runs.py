"""What becomes of a run: which are kept and which takes whose place, the capital when nobody typed one, the request in a failed run,
what a ticker may be written as and what the instrument is called."""
import json

import pandas as pd
import pytest

from backtesting import history, preflight, simulation
from backtesting.data import find as finder
from backtesting.data.find import find
from backtesting.data.symbols import SymbolError
from backtesting.service import UserError, parse_spec
from backtesting.strategies import library
from core.texts import english
from tests.backtesting.test_run_checks import GOOD
from tests.backtesting.test_run_records import client, listed  # noqa: F401  (fixtures)
from tests.backtesting.test_run_sums import finished, loader, service  # noqa: F401  (fixtures)

PRESET = {"ticker": "600519", "preset": "ma_trend", "period": "3y"}


def rows(client):  # noqa: F811
    return [row["run_id"] for row in listed(client)["runs"]]


def own_file(text=GOOD, name="我的双均线"):
    return library.open_library().create(name, {"kind": "code", "code": text})


# ------------------------------------------------------------------ #
#  Which runs are kept
# ------------------------------------------------------------------ #

def test_a_run_of_a_saved_file_is_kept_and_one_of_an_unsaved_text_only_when_asked(service, client):  # noqa: F811
    made = own_file()
    saved = finished(service, {"ticker": "600519", "strategy": made["id"], "period": "3y"})
    assert saved.saved is True and rows(client) == [saved.id]
    draft = finished(service, {"ticker": "600519", "code": GOOD.replace("30", "40"), "period": "3y"})
    assert draft.saved is False and rows(client) == [saved.id]
    assert client.post(f"/api/backtest/runs/{draft.id}/save").json()["saved"] is True and rows(client) == [draft.id, saved.id]
    assert finished(service, {"ticker": "600519", "code": GOOD.replace("30", "50"), "period": "3y", "save": True}).saved is True
    assert finished(service, {**PRESET, "save": False}).saved is False and len(rows(client)) == 3


def test_one_record_for_one_run_the_newer_takes_the_place_of_the_older(service, client):  # noqa: F811
    first = finished(service, PRESET)
    second = finished(service, PRESET)
    assert rows(client) == [second.id]
    said = client.get(f"/api/backtest/runs/{first.id}")
    assert said.status_code == 404 and said.json()["replaced_by"] == second.id, "its address leads to the later one (test_replaced_records)"
    # Anything else is another run.
    others = [finished(service, {**PRESET, **more}) for more in (
        {"params": {"period": 60}}, {"period": "5y"}, {"ticker": "00700"}, {"slippage_pct": 0.001}, {"capital": 200_000}, {"dividend_tax": "none"},
        {"benchmark": "none"}, {"adjust": "qfq"})]
    assert rows(client) == [task.id for task in reversed([second, *others])]
    made = own_file()
    own = [finished(service, {"ticker": "600519", "strategy": made["id"], "period": "3y"}) for _ in range(2)]
    assert own[0].id not in rows(client) and rows(client)[0] == own[1].id
    library.open_library().save(made["id"], {"kind": "code", "code": GOOD.replace("30", "40")}, made["sha256"])
    changed = finished(service, {"ticker": "600519", "strategy": made["id"], "period": "3y"})
    assert rows(client)[:2] == [changed.id, own[1].id], "another text is another record"


def test_a_star_or_a_note_keeps_the_older(service, client):  # noqa: F811
    starred, noted, plain = finished(service, PRESET), None, None
    history.open_history().toggle_star(starred.id)
    noted = finished(service, {**PRESET, "notes": "留着"})
    plain = finished(service, PRESET)
    last = finished(service, PRESET)
    assert rows(client) == [last.id, noted.id, starred.id] and plain.saved is False


def test_a_run_made_again_never_takes_the_place_of_the_record_it_repeats(service, client):  # noqa: F811
    body = {**PRESET, "period": "custom", "start_date": "2023-11-17", "end_date": "2026-11-16"}
    first = finished(service, body)
    again = client.post(f"/api/backtest/history/{first.id}/rerun", json={"save": True})
    assert again.status_code in (200, 202), again.text
    task = service.registry.get(again.json()["run_id"])
    assert task.done_event.wait(60) and task.checks_done.wait(60) and rows(client) == [task.id, first.id]


def test_two_records_of_the_same_run_never_delete_each_other(service, client):  # noqa: F811
    first = finished(service, PRESET)
    second = finished(service, PRESET)
    store = history.open_history()
    assert store.drop_older(second.id) == [] and rows(client) == [second.id] and store.drop_older(first.id) == [] == store.drop_older("nobody")


# ------------------------------------------------------------------ #
#  The capital
# ------------------------------------------------------------------ #

DEAR = {**PRESET, "lot_size": 5000, "benchmark": "none"}                # one lot costs a few hundred thousand


def setting(result, key):
    return next(item for item in result["settings"] if item["key"] == key)


def test_without_a_capital_the_run_begins_with_one_that_pays_a_lot(service):  # noqa: F811
    usual = finished(service, PRESET).result
    assert usual["facts"]["capital"] == 100_000 and setting(usual, "capital") == {**setting(usual, "capital"), "text": "¥100,000", "default": True}

    look = service.preflight(service.plan(parse_spec(DEAR)))
    result = finished(service, DEAR).result
    capital = result["facts"]["capital"]
    prices = [value for value in result["series"]["high"][result["series"]["window"]:] if value is not None]
    assert capital > 100_000 and capital >= 5000 * max(prices) * 1.01 and capital >= 3 * 5000 * result["series"]["close"][-1]
    assert str(capital).rstrip("0.") in ("1", "2", "5")
    said = setting(result, "capital")
    assert said["text"] == f"¥{capital:,.0f}，买得起一手的整数本金" and said["default"] is True and said["value"] == capital
    assert english(said["text"]) == f"¥{capital:,.0f}, a round capital that pays for one lot"
    # The look before the run (now that the bars are stored) says the same.
    look = service.preflight(service.plan(parse_spec(DEAR)))
    assert setting(look, "capital") == said and look["lot"]["suggested_capital"] == capital and look["ready"] is True
    assert not any(note["id"] == "lot" for note in look["notes"])


def test_a_typed_capital_is_never_changed(service):  # noqa: F811
    first = finished(service, DEAR).result
    enough, prices = first["facts"]["capital"], [value for value in first["series"]["close"] if value is not None]
    typed = service.plan(parse_spec({**DEAR, "capital": 60_000}))
    look = service.preflight(typed)
    assert typed.capital == 60_000 and setting(look, "capital")["text"] == "¥60,000" and setting(look, "capital")["default"] is False
    assert [note["status"] for note in look["notes"] if note["id"] == "lot"] == ["bad"] and look["lot"]["suggested_capital"] == enough
    same = service.plan(parse_spec({**DEAR, "capital": enough}))
    assert setting(service.preflight(same), "capital")["default"] is True, "it is what the service would have taken"
    window = first["series"]["window"]
    between = 5000 * (max(prices[window:]) + first["series"]["close"][-1]) / 2
    some = service.preflight(service.plan(parse_spec({**DEAR, "capital": between})))
    note = next(note for note in some["notes"] if note["id"] == "lot")
    assert note["status"] == "warn" and "有些日子" in note["text"] and note["fix"]["set"] == {"capital": enough}
    usual = service.plan(parse_spec({**DEAR, "capital": 100_000}))
    assert setting(service.preflight(usual), "capital")["default"] is False, "the usual amount is a choice where the service takes more"


def test_a_run_made_again_keeps_the_capital_and_what_is_said_of_it(service, loader):  # noqa: F811
    first = finished(service, DEAR)
    saved = history.open_history().get_run(first.id)
    plan = service.plan_rerun(saved)
    market = service.load_market(plan)
    capital = plan.capital
    market.raw[["open", "high", "low", "close"]] *= 100
    preflight.fit_capital(plan, market)
    assert plan.capital == capital == first.result["facts"]["capital"] and "capital" not in plan.chosen
    assert saved["result"]["manifest"]["spec"]["capital_auto"] is True


@pytest.mark.parametrize("last, dearest, capital", [
    (30_000, 40_000, 100_000), (33_000, 99_500, 200_000), (140_000, 190_000, 500_000), (10_000, 210_000, 500_000), (400_000, 400_000, 2_000_000), (1.0, 1.0, 5.0)])
def test_the_suggested_capital(last, dearest, capital):
    assert preflight.suggested_capital(last, dearest) == capital


# ------------------------------------------------------------------ #
#  The request
# ------------------------------------------------------------------ #

def test_a_failed_run_still_says_what_was_asked(service, client):  # noqa: F811
    body = {**DEAR, "capital": 100, "params": {"period": 30}}
    task = service.start(service.plan(parse_spec(body)))
    assert task.done_event.wait(60)
    said = client.get(f"/api/backtest/runs/{task.id}").json()
    assert said["status"] == "failed" and said["request"] == body and said["result"] is None and said["stage_text"] is None
    again = parse_spec({**said["request"], **said["error"]["fix"]["set"]})
    assert finished(service, again.model_dump(exclude_unset=True)).status == "completed"


def test_the_stages_say_nothing_twice(service):  # noqa: F811
    from backtesting.run_task import RunTask
    task, said = RunTask("x"), []
    said.append(task.snapshot()["stage_text"])
    for stage, detail in (("prepare_data", "cache"), ("prepare_data", "download"), ("prepare_data", "demo"), ("simulate", 0.4), ("stats", None)):
        task.report(stage, detail)
        said.append(task.snapshot()["stage_text"])
    assert said == ["正在排队", "正在读行情", "正在下载行情，第一次要 5 到 20 秒", "正在生成演示行情", "正在逐日模拟交易", "正在算结果"]
    assert all(english(text) != text and english(text).isascii() for text in said)


# ------------------------------------------------------------------ #
#  Tickers and names
# ------------------------------------------------------------------ #

@pytest.fixture
def lists(service, monkeypatch):  # noqa: F811
    """The list of the mainland exchanges with a few names; nothing else stored."""
    from core.market import search

    class Index:
        def find(self, text, limit=200):
            names = {"600519": "贵州茅台", "000001": "平安银行", "601318": "中国平安", "510300": "沪深300ETF", "832000": "平安某北交所"}
            return [{"code": code, "name": name, "list": "a_share"} for code, name in names.items() if text in name.casefold()]
    monkeypatch.setattr(search, "get_symbol_index", lambda: Index())


@pytest.mark.parametrize("text, ticker", [("700", "HKG:00700"), ("5", "HKG:00005"), ("9988", "HKG:09988"), ("茅台", "SHA:600519"), (" 腾讯 ", "HKG:00700"),
                                          ("美团", "HKG:03690"), ("平安银行", "SHE:000001"), ("沪深300ETF", "SHA:510300"), ("英伟达", "US:NVDA"), ("sha:600519", "SHA:600519")])
def test_what_a_person_types(lists, text, ticker):
    assert find(text).ticker == ticker


def test_a_name_that_fits_several_or_nobody(lists):
    with pytest.raises(SymbolError, match="“平安”对得上好几只：平安银行 000001、中国平安 601318。写全名或代码。"):
        find("平安")
    with pytest.raises(SymbolError) as several:
        find("阿里巴巴")
    assert "09988" in str(several.value) and "BABA" in str(several.value)
    with pytest.raises(SymbolError, match="没有找到“某某股份”。写全代码，例如 00700、600519、AAPL。") as nobody:
        find("某某股份")
    assert english(nobody.value.args[0]) == "“某某股份” was not found. Write the whole code, for example 00700, 600519 or AAPL."
    for text in ("7x", "1234567", "XYZ:1", "", None, "x" * 100):
        with pytest.raises(SymbolError):
            find(text)


def test_names_are_understood_wherever_a_ticker_is_read(lists, service, client):  # noqa: F811
    assert service.plan(parse_spec({**PRESET, "ticker": "茅台"})).symbol.ticker == "SHA:600519" and service.defaults("700")["ticker"] == "HKG:00700"
    assert client.get("/api/backtest/defaults", params={"ticker": "腾讯"}).json()["ticker"] == "HKG:00700"
    assert client.post("/api/backtest/runs/preflight", json={**PRESET, "ticker": "700"}).json()["ticker"] == "HKG:00700"
    task = service.start(service.plan(parse_spec(PRESET)))
    assert task.done_event.wait(60) and task.checks_done.wait(60)
    listed = lambda text: client.get("/api/backtest/history", params={"ticker": text}).json()["total"]                    # noqa: E731
    assert (listed("茅台"), listed("600519"), listed("腾讯"), listed("7x")) == (1, 1, 0, 0)
    refused = client.post("/api/backtest/runs", json={**PRESET, "ticker": "7x"})
    assert refused.status_code == 422 and "没有认出 7x。写全代码，例如 00700、600519、AAPL。" in json.dumps(refused.json(), ensure_ascii=False)
    from backtesting.data.updates import update_tickers
    assert update_tickers(["茅台", "700", "600519"]) == ["SHA:600519", "HKG:00700"]
    with pytest.raises(UserError, match="沪深300 是指数，不能买卖"):
        service.plan(parse_spec({**PRESET, "ticker": "IDX:000300"}))


def test_a_source_of_names_that_fails_does_not_stop_the_others(service, monkeypatch):  # noqa: F811
    def broken(wanted):
        raise OSError("locked")
        yield
    monkeypatch.setattr(finder, "_listed", broken)
    assert find("茅台").ticker == "SHA:600519"


def test_the_name_that_came_with_the_prices_is_the_name(service, client, monkeypatch):  # noqa: F811
    from backtesting import run_plan
    monkeypatch.setattr(run_plan, "_ledger_names", lambda: {"HKG:00700": "TENCENT"})
    body = {**PRESET, "ticker": "700"}
    real = type(service).load_market

    def loaded(self, plan, **more):
        simulation.open_store().save_facts("HKG:00700", {"name": "腾讯控股"})                    # the first download learns it
        return real(self, plan, **more)
    monkeypatch.setattr(type(service), "load_market", loaded)
    task = finished(service, body)
    assert task.result["facts"]["name"] == "腾讯控股" and listed(client)["runs"][0]["title"].startswith("腾讯控股 · ")
    assert service.preflight(service.plan(parse_spec(body)))["name"] == "腾讯控股"
    assert find("腾讯控股").ticker == "HKG:00700"


def test_the_first_day_of_an_open_period_is_the_same_record_on_another_day(service):  # noqa: F811
    from backtesting.service import record_key
    body = {**PRESET, "period": "custom", "start_date": "2024-01-02"}
    key = record_key(service.plan(parse_spec(body)))
    service.today = lambda: pd.Timestamp("2026-11-13").date()
    assert record_key(service.plan(parse_spec(body))) == key != record_key(service.plan(parse_spec({**body, "end_date": "2026-11-13"})))
