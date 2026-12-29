"""Eastmoney financial statements, using the reporting currency and cumulative fiscal periods.

Mainland tables have one row per period. Overseas tables have one row per account
and may mix single quarters and cumulative periods. Item identifiers are local to
each statement and market. Rows from different currencies are never combined.
"""
from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Any
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

from core.facts import web
from core.market import polite
from core.market.instruments import CN, HK, US, Instrument
from core.provider_errors import ERR_PARSE

OVERSEAS = 'https://datacenter.eastmoney.com/securities/api/data/v1/get'
NAMES = {'年报': 'fy', '中报': 'h1', '半年报': 'h1', '一季报': 'q1', '三季报': 'q3'}
TYPES = {'001': 'fy', '002': 'h1', '003': 'q1', '004': 'q3'}
US_PERIODS = {'FY': 'fy', 'Q1': 'q1', 'Q6': 'h1', 'Q9': 'q3'}
CURRENCIES = {'人民币': 'CNY', '美元': 'USD', '港元': 'HKD', '港币': 'HKD', '欧元': 'EUR',
              '日元': 'JPY', '英镑': 'GBP', '新加坡元': 'SGD'}
REPORTS = {
    CN: ('RPT_F10_FINANCE_GINCOME', 'RPT_F10_FINANCE_GBALANCE', 'RPT_F10_FINANCE_GCASHFLOW'),
    HK: ('RPT_HKF10_FN_INCOME_PC', 'RPT_HKF10_FN_BALANCE_PC', 'RPT_HKF10_FN_CASHFLOW_PC'),
    US: ('RPT_USF10_FN_INCOME', 'RPT_USF10_FN_BALANCE', 'RPT_USSK_FN_CASHFLOW'),
}
MAINLAND = (
    {'TOTAL_OPERATE_INCOME': 'revenue', 'OPERATE_INCOME': 'operating_revenue', 'OPERATE_PROFIT': 'operating_profit',
     'PARENT_NETPROFIT': 'net_profit', 'OPERATE_COST': 'operating_cost'},
    {'TOTAL_ASSETS': 'assets', 'TOTAL_LIABILITIES': 'liabilities', 'TOTAL_EQUITY': 'equity',
     'MONETARYFUNDS': 'cash', 'ACCOUNTS_RECE': 'receivables', 'INVENTORY': 'inventory'},
    {'NETCASH_OPERATE': 'operating_cash', 'NETCASH_INVEST': 'investing_cash',
     'NETCASH_FINANCE': 'financing_cash', 'CONSTRUCT_LONG_ASSET': 'capex'},
)
ITEMS = {
    HK: (
        {'004001001': 'revenue', '004010999': 'operating_profit', '004025002': 'net_profit', '004007999': 'gross_profit'},
        {'004009999': 'assets', '004025999': 'liabilities', '004036999': 'equity', '004002010': 'cash',
         '004002003': 'receivables', '004002001': 'inventory'},
        {'003999': 'operating_cash', '005999': 'investing_cash', '007999': 'financing_cash', '005005': 'capex'},
    ),
    US: (
        {'004001999': 'revenue', '004009999': 'operating_profit', '004015999': 'net_profit', '004005999': 'gross_profit'},
        {'004005999': 'assets', '004011999': 'liabilities', '004017999': 'equity', '004001001': 'cash',
         '004001004': 'receivables', '004001008': 'inventory'},
        {'003999': 'operating_cash', '005999': 'investing_cash', '007999': 'financing_cash', '005002': 'capex'},
    ),
}


def source_code(stock: Instrument) -> str:
    suffix = {'SHA': 'SH', 'SHE': 'SZ', 'HKG': 'HK', 'NYSE': 'N', 'NASDAQ': 'O'}[stock.exchange]
    return stock.quote_key.split(':')[1] + '.' + suffix


def link(stock: Instrument) -> str:
    if stock.market == CN:
        return 'https://emweb.securities.eastmoney.com/PC_HSF10/FinanceAnalysis/Index?type=web&code=' + stock.exchange[:2] + stock.code
    if stock.market == HK:
        return 'https://emweb.securities.eastmoney.com/PC_HKF10/FinancialAnalysis/index?type=web&code=' + stock.quote_key.split(':')[1]
    return 'https://emweb.eastmoney.com/PC_USF10/pages/index.html?code=' + stock.code + '&type=web#/cwfx'


def _table(stock: Instrument, report: str, items: dict | None = None, *, summary=False) -> list[dict]:
    url = web.TABLES if stock.market == CN else OVERSEAS
    host = urlsplit(url).netloc
    where = f'(SECUCODE="{source_code(stock)}")'
    if items:
        where += '(STD_ITEM_CODE in (' + ','.join(f'"{item}"' for item in items) + '))'
    params = dict(reportName=report, filter=where, columns='ALL', pageNumber=1, pageSize=260 if items else 24,
                  source={CN: 'WEB', HK: 'F10', US: 'SECURITIES'}[stock.market], client='WEB' if stock.market == CN else 'PC')
    if summary:
        params['columns'] = 'SECUCODE,SECURITY_CODE,SECURITY_NAME_ABBR,START_DATE,REPORT_DATE,FISCAL_YEAR,CURRENCY,ACCOUNT_STANDARD,REPORT_TYPE'
    else:
        params.update(sortColumns='REPORT_DATE', sortTypes='-1')
    # A refused request ends the refresh, including the other statements on the same host.
    with web.asking(web.Budget(careful=[host])):
        reply = web.get_json(url, params)
    if reply.get('code') == web.NO_ROWS:
        return []
    result = reply.get('result')
    rows = result.get('data') if isinstance(result, dict) else None
    if summary and rows and isinstance(rows, list) and isinstance(rows[0], dict):
        rows = rows[0].get('REPORT_LIST')
    if not isinstance(rows, list) or any(not isinstance(row, dict) or row.get('SECUCODE') != source_code(stock) for row in rows):
        raise web.Refused(ERR_PARSE)
    return rows


def day(raw: Any) -> str | None:
    if not isinstance(raw, str):
        return None
    try:
        return date.fromisoformat(raw[:10]).isoformat()
    except ValueError:
        return None


def amount(value: Any) -> Decimal | None:
    if type(value) not in (int, float, Decimal, str):
        return None
    try:
        number = Decimal(str(value))
    except ArithmeticError:
        return None
    if not number.is_finite() or number.adjusted() > 24 or number.as_tuple().exponent < -24:
        return None
    return number


def _currency(raw: Any) -> str | None:
    if not isinstance(raw, str):
        return None
    raw = CURRENCIES.get(raw, raw)
    return raw if len(raw) == 3 and raw.isascii() and raw.isalpha() and raw.isupper() else None


def _period(market, row, end, descriptors):
    if market == CN:
        value = NAMES.get(row.get('REPORT_TYPE'))
        unit = _currency(row.get('CURRENCY'))
        if value and unit:
            return value, int(end[:4]), unit
    elif market == HK:
        meta = descriptors.get(end)
        if not meta or NAMES.get(meta.get('REPORT_TYPE')) != TYPES.get(row.get('DATE_TYPE_CODE')):
            return None
        unit = _currency(meta.get('CURRENCY'))
        label = NAMES.get(meta.get('REPORT_TYPE'))
        if label and unit:
            # March-year-end businesses publish the following year's interim in September.
            month = str(meta.get('FISCAL_YEAR')).split('-')[0]
            if month.isdigit() and 1 <= int(month) <= 12:
                return label, int(end[:4]) + int(int(end[5:7]) > int(month)), unit
    else:
        year, _, period = str(row.get('REPORT')).partition('/')
        unit = _currency(row.get('CURRENCY_ABBR') or row.get('CURRENCY'))
        if year.isdigit() and len(year) == 4 and period in US_PERIODS and unit:
            return US_PERIODS[period], int(year), unit
    return None


def _put(values: dict, metric: str, raw: Any) -> None:
    value = amount(raw)
    if value is None:
        return
    if metric == 'capex':
        value = abs(value)
    if metric in values and values[metric] != value:
        raise web.Refused(ERR_PARSE)
    values[metric] = value


def fetch(stock: Instrument) -> list[dict]:
    """Return normalized rows, each for a single issuer, period and currency."""
    url = web.TABLES if stock.market == CN else OVERSEAS
    pause = polite.pause_of('statements:' + urlsplit(url).netloc)
    if pause.active:
        raise web.Refused('pause')
    try:
        result = _statements(stock)
    except web.Refused:
        pause.dropped()
        raise
    pause.reset()
    return result


def _statements(stock: Instrument) -> list[dict]:
    descriptors = {}
    if stock.market == HK:
        meta = _table(stock, 'RPT_CUSTOM_HKSK_APPFN_CASHFLOW_SUMMARY', summary=True)
        descriptors = {day(row.get('REPORT_DATE')): row for row in meta}
    today = datetime.now(ZoneInfo('Asia/Shanghai')).date().isoformat()
    periods = {}
    for index, report in enumerate(REPORTS[stock.market]):
        items = ITEMS[stock.market][index] if stock.market != CN else None
        for row in _table(stock, report, items):
            end = day(row.get('REPORT_DATE'))
            if not end or end > today:
                continue
            info = _period(stock.market, row, end, descriptors)
            if not info:
                continue
            label, fiscal_year, currency = info
            # Overseas indicator tables can replace historic NOTICE_DATE with a later
            # revision date. Only continental filings supply an announcement date here.
            published = day(row.get('NOTICE_DATE')) if stock.market == CN else None
            if published and not end <= published <= today:
                continue
            period = periods.setdefault(end, dict(end=end, period=label, fiscal_year=fiscal_year, published=published,
                                                  currency=currency, values={}))
            if (period['period'], period['fiscal_year'], period['currency']) != info:
                raise web.Refused(ERR_PARSE)
            if published:
                period['published'] = max(published, period['published'] or '')
            values = period['values']
            if items:
                field = items.get(row.get('STD_ITEM_CODE'))
                if field:
                    _put(values, field, row.get('AMOUNT'))
            else:
                for name, field in MAINLAND[index].items():
                    _put(values, field, row.get(name))
    out = []
    for period in periods.values():
        values = period['values']
        if 'operating_revenue' in values and 'operating_cost' in values:
            values['gross_profit'] = values['operating_revenue'] - values['operating_cost']
        if 'operating_cash' in values and 'capex' in values:
            values['free_cash'] = values['operating_cash'] - values['capex']
        if values:
            out.append({**period, 'values': {k: format(v, 'f') for k, v in values.items()}})
    return sorted(out, key=lambda period: period['end'], reverse=True)[:20]
