"""The page and the file of a run without known dividends call the price what it is: 价格（不含分红）, in every table and column (DECISIONS 65)."""
import pytest

from backtesting.export import to_csv
from backtesting.page_result import page_view
from tests.backtesting.test_dividends_unknown import WITH, WITHOUT, known, loader, named  # noqa: F401  (fixtures)
from tests.backtesting.test_service import frames, run, svc  # noqa: F401  (fixtures)


@pytest.mark.parametrize("lots", [1.4, 40], ids=["compared with the price", "compared with holding"])
def test_the_row_of_the_price_and_the_file_say_whether_dividends_are_in_it(svc, known, frames, lots):  # noqa: F811
    right, wrong = (WITH, WITHOUT) if known else (WITHOUT, WITH)
    capital = round(float(frames["SHA:600519"].loc["2023-11-17":, "open"].iloc[0]) * 100 * lots, 2)
    task = run(svc, capital=capital, preset="ma_trend", params={"period": 20}, benchmark="none")
    assert task.status == "completed", task.error
    shown = page_view(task.result)
    assert shown["core"]["hold"]["usable"] is (lots > 2)
    assert shown["core"]["stock"]["label"] == right
    named(shown["core"], right, wrong)
    for language, words in (("zh", (right, wrong)), ("en", tuple({WITH: "Price with dividends", WITHOUT: "Price without dividends"}[name] for name in (right, wrong)))):
        text = to_csv(task.result, language=language)
        assert words[0] in text and words[1] not in text, language
