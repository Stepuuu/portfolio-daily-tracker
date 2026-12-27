"""What an own strategy imports: ``from backtesting.write import *``. Nothing else of the application is meant for it.

    a function   position(bars, ...) -> the share to hold, one value per day              strategies/columns.py
    a class      class X(Strategy): init(self) / next(self)                                strategies/authoring.py

    Strategy, Param (参数)                                 the class and its parameters
    sma ema rsi highest lowest change_pct volatility       of a column, sma(bars.close, 20)
    macd boll                                              of a column, several columns back
    atr kdj                                                of the whole bars, atr(bars, 14)
    cross_above cross_below                                of two columns, or of two lines of a class
    hold(enter, leave)                                     held from the one condition until the other

The formulas are in strategies/indicators.py."""
from backtesting.strategies.authoring import Param, Strategy, cross_above, cross_below, 参数
from backtesting.strategies.columns import atr, boll, change_pct, ema, highest, hold, kdj, lowest, macd, rsi, sma, volatility

__all__ = ["Strategy", "Param", "参数", "sma", "ema", "rsi", "macd", "boll", "atr", "kdj", "highest", "lowest", "change_pct",
           "volatility", "cross_above", "cross_below", "hold"]
