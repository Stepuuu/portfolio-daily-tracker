"""A run on adjusted prices says so where it stands beside others: in its settings and in the line of the list."""
import pytest

from backtesting.run_settings import params_text
from core.texts import english
from tests.backtesting.test_service import frames, loader, run, svc  # noqa: F401  (fixtures)


@pytest.mark.parametrize("adjust, told, short", [
    ("real", "真实价格，分红和拆股记进账户", None), ("qfq", "前复权：分红算作立刻再买入，成交价和股数不是当时的", "前复权"),
    ("hfq", "后复权：分红算作立刻再买入，成交价和股数不是当时的", "后复权"), ("none", "不复权：分红和拆股都没有计入", "不复权")])
def test_the_kind_of_the_prices_is_told(svc, adjust, told, short):                     # noqa: F811
    task = run(svc, preset="ma_trend", adjust=adjust, benchmark="none")
    assert task.result, task.error
    settings = task.result["settings"]
    assert next(item["text"] for item in settings if item["key"] == "adjust") == told
    line = params_text(settings)
    assert line.startswith("均线天数 20 日") and (line.endswith(" · " + short) if short else "复权" not in line)
    assert not any("一" <= letter <= "鿿" for letter in english(next(item["text"] for item in settings if item["key"] == "adjust")))
