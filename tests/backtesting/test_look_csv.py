"""A look at a CSV file before it is imported (csv_import.look): it reads the names and encodings of the import itself, and says what is wrong."""
import datetime

import pytest

from backtesting.data import csv_import

TODAY = datetime.date(2024, 6, 1)
BARS = "2024-01-02,10,11,9,10.5,1000\n2024-01-03,10.5,11,10,10.8,1200\n2024-01-04,10.8,11.2,10.6,11,900\n2024-01-05,11,11.5,10.9,11.2,1100\n"
FROM_A_PROGRAM = "时间,开盘,最高,最低,收盘,涨幅,振幅,总手,金额\n2024/1/3,10.5,11,10,10.8,2.86%,9.52%,12,\n2024/1/2,10,11,9,10.5,--,--,10,\n"


@pytest.mark.parametrize("head", ["date,open,high,low,close,volume", "日期,开盘价,最高价,最低价,收盘价,成交量", "交易日期,开盘,最高,最低,收盘,成交量(股)"])
@pytest.mark.parametrize("encoding", ["utf-8", "utf-8-sig", "gb18030", "utf-16"])
def test_names_and_encodings_the_import_takes_are_seen(head, encoding):
    seen = csv_import.look(f"{head}\n{BARS}".encode(encoding), TODAY)
    assert (seen["problem"], seen["rows"], seen["first"], seen["last"], seen["lots"]) == (None, 4, "2024-01-02", "2024-01-05", False)
    assert list(seen["columns"].values()) == head.split(",")
    assert seen["sample"] == [["2024-01-05", 11.0, 11.5, 10.9, 11.2, 1100], ["2024-01-04", 10.8, 11.2, 10.6, 11.0, 900], ["2024-01-03", 10.5, 11.0, 10.0, 10.8, 1200]]


def test_a_file_of_a_trading_program_shows_shares_not_lots_and_what_is_left_out():
    seen = csv_import.look(FROM_A_PROGRAM.encode("gbk"), TODAY)
    assert seen["problem"] is None and seen["lots"] is True and seen["sorted"] is True
    assert seen["columns"]["volume"] == "总手" and [row[5] for row in seen["sample"]] == [1200, 1000]
    assert seen["ignored"] == ["涨幅", "振幅", "金额"]


def test_what_is_wrong_is_an_answer_with_its_line():
    seen = csv_import.look(("日期,开盘,最高,最低,收盘,成交量\n" + BARS.replace("10.8,11.2,10.6", "10.8,abc,10.6")).encode("gbk"), TODAY)
    assert "第 4 行" in seen["problem"] and seen["errors"][0]["line"] == 4 and seen["rows"] == 0
    assert seen["columns"]["open"] == "开盘", "the names were read all the same"
    assert "缺少必要列" in csv_import.look("日期,开盘\n2024-01-02,10\n".encode(), TODAY)["problem"]
    assert csv_import.look(b"", TODAY)["problem"] and csv_import.look(b"PK\x03\x04", TODAY)["problem"]


def with_turnover(volume_name: str, volume: int, turnover: int) -> bytes:
    rows = [f"2024-01-0{day},10,10.6,9.9,10.{day},{volume + day},{(volume + day) * turnover * 10}" for day in range(2, 6)]
    return ("\n".join([f"日期,开盘,最高,最低,收盘,{volume_name},成交额", *rows]) + "\n").encode("gbk")


@pytest.mark.parametrize("name, turnover, lots, shares", [("成交量", 1, False, 1005), ("成交量", 100, True, 100500), ("成交量(手)", 100, True, 100500), ("成交量(手)", 1, False, 1005)])
def test_the_turnover_says_whether_the_volumes_are_lots_when_nobody_does(name, turnover, lots, shares):
    """Most programs count lots in a column that is only called 成交量: the file is read, not sent back to be changed by hand."""
    content = with_turnover(name, 1000, turnover)
    seen, read = csv_import.look(content, TODAY), csv_import.read_bars(content, TODAY)
    assert (seen["problem"], seen["lots"], seen["sample"][0][5]) == (None, lots, shares)
    assert read.lots is lots and read.frame["volume"].iloc[-1] == shares, "the import stores what the look showed"


def test_what_a_person_says_against_the_turnover_is_refused():
    with pytest.raises(csv_import.CsvRefused, match="按“手”写的"):
        csv_import.read_bars(with_turnover("成交量", 1000, 100), TODAY, in_lots=False)
    with pytest.raises(csv_import.CsvRefused, match="已经是股数"):
        csv_import.read_bars(with_turnover("成交量", 1000, 1), TODAY, in_lots=True)
    assert csv_import.read_bars(with_turnover("成交量", 1000, 100), TODAY, in_lots=True).frame["volume"].iloc[-1] == 100500


def test_prices_with_their_currency_and_the_lines_a_program_adds():
    """pg-13: a file of 通达信 has a title and a last line, others write the unit behind the name of a price."""
    head = "日期,开盘价(元),最高价(元),最低价（元）,收盘价(元),成交量(股)"
    seen = csv_import.look(f"{head}\n{BARS}".encode("gbk"), TODAY)
    assert (seen["problem"], seen["rows"], seen["columns"]["close"]) == (None, 4, "收盘价(元)")
    tabs = "\n".join(["000651 格力电器 日线 不复权", "      日期\t    开盘\t    最高\t    最低\t    收盘\t    成交量\t    成交额",
                      *(line.replace(",", "\t").replace("-", "/") + "\t" for line in BARS.splitlines()), "#数据来源:通达信"])
    seen = csv_import.look(tabs.encode("gbk"), TODAY)
    assert (seen["problem"], seen["rows"], seen["first"], seen["last"]) == (None, 4, "2024-01-02", "2024-01-05"), seen
    assert seen["ignored"][0] == "000651 格力电器 日线 不复权", "it is shown that it was not used"


@pytest.mark.parametrize("name", ["收盘价(前复权)", "收盘价(后复权)", "收盘价(万元)"])
def test_a_word_in_brackets_that_is_no_currency_is_not_left_out(name):
    assert "缺少必要列" in csv_import.look(f"日期,开盘,最高,最低,{name},成交量\n{BARS}".encode(), TODAY)["problem"]


def test_a_last_day_that_was_cut_off_is_still_a_mistake():
    assert "第 6 行" in csv_import.look(f"日期,开盘,最高,最低,收盘,成交量\n{BARS}2024-01-08\n".encode(), TODAY)["problem"]
