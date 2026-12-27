"""Small routes that other parts asked for: a search that is kept after another try, the CSV of a run in the language of the page, a look at a file."""
import csv
import io

import pytest

from backend.api import backtest_sweeps
from backtesting.export import PARTS
from backtesting.run_spec import UserError
from tests.backtesting.test_kept_runs import PRESET, client, finished, loader, service  # noqa: F401  (fixtures)


@pytest.mark.parametrize("answer, status", [({"sweep_id": "s1", "save_note": None}, 200), (None, 404), (UserError("磁盘满了", 507), 507)])
def test_a_search_is_kept_after_another_try(client, monkeypatch, answer, status):  # noqa: F811
    class Searches:
        def save(self, sweep_id):
            assert sweep_id == "s1"
            if isinstance(answer, UserError):
                raise answer
            return answer
    monkeypatch.setattr(backtest_sweeps, "searches", Searches)
    found = client.post("/api/backtest/sweeps/s1/save")
    assert found.status_code == status and (status != 200 or found.json() == answer) and (status == 200 or found.json()["detail"])


def test_the_csv_of_a_run_has_the_language_of_the_address(service, client):  # noqa: F811
    task = finished(service, PRESET)
    said = {lang: client.get(f"/api/backtest/runs/{task.id}/export", params={"lang": lang} if lang else {}).text for lang in (None, "zh", "en", "fr")}
    assert said[None] == said["zh"] == said["fr"] != said["en"] and "收益" in said["zh"]
    for part in PARTS:
        answer = client.get(f"/api/backtest/runs/{task.id}/export?part={part}&lang=en")
        assert answer.status_code == 200 and list(csv.reader(io.StringIO(answer.text.lstrip("\ufeff")))), part
    assert client.get(f"/api/backtest/runs/{task.id}/export?part=nothing").status_code == 422


def test_a_file_is_looked_at_and_not_stored(client):  # noqa: F811
    from backtesting.data.store import DataStore
    rows = "date,open,high,low,close,volume\n2024-01-02,10,11,9,10,1000\n2024-01-03,10,11,9,10,1000\n"
    found = client.post("/api/backtest/data/look-csv", files={"file": ("a.csv", rows.encode(), "text/csv")})
    assert found.status_code == 200 and (found.json()["rows"], found.json()["first"], found.json()["problem"]) == (2, "2024-01-02", None)
    wrong = client.post("/api/backtest/data/look-csv", files={"file": ("a.csv", b"date,open\n1,2\n", "text/csv")})
    assert wrong.status_code == 200 and wrong.json()["problem"]
    assert "SHA:600000" not in str(DataStore().stored_symbols(["SHA:600000"]))
    assert client.post("/api/backtest/data/look-csv", files={"file": ("a.csv", b"x" * (20 * 1024 * 1024 + 1), "text/csv")}).status_code == 413
