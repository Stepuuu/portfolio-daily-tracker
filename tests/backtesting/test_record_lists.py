"""What the list of saved runs offers beside its rows: the older ones alone, the stocks and methods there are, and the names of the stocks."""
import sqlite3

from backtesting.history import BacktestHistoryStore
from backtesting.run_plan import display_names
from backtesting.simulation import open_store
from tests.backtesting.test_run_records import client, file_of, listed, runs, write_v420  # noqa: F401  (fixtures)
from tests.backtesting.test_run_sums import finished, loader, service  # noqa: F401  (fixtures)


def add_older(tmp_path):
    """The two runs of 4.2.0 beside the others; their ids."""
    write_v420(tmp_path / "old.db")
    BacktestHistoryStore(str(tmp_path / "old.db"))                       # brought up to date as the file of the person is
    with sqlite3.connect(tmp_path / "old.db") as old, sqlite3.connect(file_of(tmp_path)) as conn:
        names = [row[1] for row in old.execute("PRAGMA table_info(backtest_runs)")]
        rows = old.execute(f"SELECT {', '.join(names)} FROM backtest_runs").fetchall()
        conn.executemany(f"INSERT INTO backtest_runs ({', '.join(names)}) VALUES ({', '.join('?' * len(names))})", rows)
    return {row[names.index("run_id")] for row in rows}


def test_the_older_runs_alone(client, runs, tmp_path):  # noqa: F811
    older = add_older(tmp_path)
    said = listed(client, era="legacy")
    assert {row["run_id"] for row in said["runs"]} == older and said["total"] == 2 and {row["era"] for row in said["runs"]} == {"legacy"}
    assert listed(client, era="legacy", limit=1)["total"] == 2 and listed(client, era="legacy", ticker="HKG:00700")["total"] == 1
    assert {row["run_id"] for row in listed(client, era="current")["runs"]} == {task.id for task in runs}
    assert listed(client)["total"] == 6 == listed(client, era="anything")["total"]


def test_the_lists_count_every_record_whatever_the_filter(client, runs, tmp_path):  # noqa: F811
    add_older(tmp_path)
    client.post(f"/api/backtest/history/{runs[0].id}/star")
    every, one = listed(client)["facets"], listed(client, ticker="US:AAPL", limit=1)["facets"]
    assert every == one and every["starred"] == 1 and every["legacy"] == 2
    assert [(item["ticker"], item["runs"]) for item in every["tickers"]] == [("SHA:600519", 3), ("HKG:00700", 2), ("US:AAPL", 1)]
    assert {item["id"]: item["runs"] for item in every["strategies"]} == {"ma_trend": 3, "sma_cross": 2, "buy_and_hold": 1}
    for item in every["strategies"]:                     # what a list offers finds as many as it says
        assert item["name"] and listed(client, strategy=item["id"])["total"] == item["runs"]
    for item in every["tickers"]:
        assert listed(client, ticker=item["ticker"])["total"] == item["runs"]


def test_a_name_learned_later_stands_beside_the_records_too(client, runs, monkeypatch):  # noqa: F811
    assert [row["method"] for row in listed(client)["runs"]][-1] == "均线趋势", "without its numbers: they are in params_text"
    open_store().save_facts("SHA:600519", {"name": "贵州茅台"})
    assert display_names(["SHA:600519", "no such code"]) == {"SHA:600519": "贵州茅台", "no such code": None}
    said = listed(client)
    assert {row["name"] for row in said["runs"] if row["ticker"] == "SHA:600519"} == {"贵州茅台"}
    assert next(item["name"] for item in said["facets"]["tickers"] if item["ticker"] == "SHA:600519") == "贵州茅台"
    beside = client.get("/api/backtest/history/overlay", params={"ids": f"{runs[0].id},{runs[1].id}"}).json()
    assert {run["name"] for run in beside["runs"]} == {"贵州茅台"}


def test_nothing_saved_yet_is_no_error_and_makes_no_file(client, tmp_path):  # noqa: F811
    said = listed(client)
    assert said["facets"] == {"tickers": [], "strategies": [], "starred": 0, "legacy": 0} and not (tmp_path / "bt" / "backtest_history.db").exists()


def test_the_same_period_on_two_exchanges_is_the_same_period(client, service):  # noqa: F811
    here, there, short = (finished(service, {"ticker": ticker, "preset": "buy_and_hold", "period": period})
                          for ticker, period in (("600519", "5y"), ("00700", "5y"), ("600519", "3y")))
    said = client.get("/api/backtest/history/overlay", params={"ids": f"{here.id},{there.id}"}).json()
    assert not any("日期" in text for text in said["warnings"]), "the holidays of two exchanges are no other period"
    said = client.get("/api/backtest/history/overlay", params={"ids": f"{here.id},{short.id}"}).json()
    assert any("日期" in text for text in said["warnings"])
    for run, task in zip(said["runs"], (here, short)):
        core = task.result["core"]
        assert run["excess"] == round(core["strategy"]["total_return"] - core["hold"]["total_return"], 6) == 0


def test_many_tries_are_a_word_of_their_own(client, runs):  # noqa: F811
    """Ruling 64: the list told them apart from a doubt about the data in no way."""
    store, task = BacktestHistoryStore(), runs[0]
    result = store.get_run(task.id)["result"]
    checks = [{**check, "remark": "many_tries"} if check["id"] == "tries" else check for check in result["trust"]["checks"]]
    store.update_result(task.id, {**result, "trust": {**result["trust"], "checks": checks}})
    assert {row["run_id"]: row["many_tries"] for row in listed(client)["runs"]} == {run.id: run.id == task.id for run in runs}
