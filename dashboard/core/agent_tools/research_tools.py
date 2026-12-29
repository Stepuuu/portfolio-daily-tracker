"""Read the same dated financial statements and completed research as the desk.

Never start a download, a model run or a trade from these tools. Only public
figures and the cited text are needed, not the account or the size of positions.
"""
from __future__ import annotations

import asyncio

from core import agent_tools
from core.market.instruments import InstrumentError, parse
from core.tools import Tool, ToolParameter, ToolParameterType
from ._envelope import CITE_NOTE, UNTRUSTED_NOTE, error, fence_all, fit, guarded, now_iso

STATEMENTS = 'financial_statements'
INSIGHTS = 'portfolio_research'
TICKER = '含交易所的代码，如 SHA:600000、HKG:00700、NASDAQ:AAPL'


def _listing(value):
    if not isinstance(value, str):
        return None
    try:
        instrument = parse(value)
    except InstrumentError:
        return None
    return instrument.quote_key if instrument.kind == 'equity' and not instrument.symbol_problem else None


def _statements(ticker):
    from core import financials
    ticker = _listing(ticker)
    if not ticker:
        return error(STATEMENTS, TICKER)
    try:
        report = financials.read(ticker)
    except InstrumentError:
        return error(STATEMENTS, TICKER)
    if report['kind'] == 'fund':
        return error(STATEMENTS, '基金不适用上市公司三张报表。')
    if not report['periods']:
        return error(STATEMENTS, '未取得财报。请在财务报表页更新该标的。')
    periods = sorted(report['periods'], key=lambda period: period['end'], reverse=True)
    data = fence_all({key: report.get(key) for key in ('ticker', 'currency', 'source', 'url', 'stale', 'status', 'reason')})
    result = {'source': STATEMENTS, 'data_date': periods[0]['end'], 'fetched_at': report.get('fetched_at'),
              'filing': data, 'periods': fence_all(periods), 'cite': CITE_NOTE,
              'notes': [UNTRUSTED_NOTE, '按报告币种比较相同期间。end 是期末，published 是披露日。缺失项不可视为零。',
                        '当前缓存可能包含后来修订的数字，不能据此认定历史交易时已经知道。']}
    return fit(result, 'periods', 24000)


def _insights(ticker=None):
    from core.portfolio_research.jobs import latest_completed
    if ticker is not None:
        ticker = _listing(ticker)
        if not ticker:
            return error(INSIGHTS, TICKER)
    job = latest_completed(ticker)
    if not job:
        return error(INSIGHTS, '还没有对应的研判记录。请先在持仓研判页运行。')
    result = job['result']
    evidence = {item['id']: item for item in result['evidence']}
    points = []
    for section in result['sections']:
        for point in section['points']:
            related = point.get('tickers') or []
            if ticker and related and ticker not in map(_listing, related):
                continue
            citations = [evidence[key] for key in point.get('evidence_ids', []) if key in evidence]
            points.append({'role': section['role'], 'status': section['status'], 'text': point['text'],
                           'tickers': related, 'sources': [
                               {key: item.get(key) for key in ('source', 'title', 'published_at', 'stale', 'url')}
                               for item in citations[:3]]})
    # Keep the synthesis and the counterarguments when context is limited.
    points.sort(key=lambda point: {'summary': 0, 'review': 1}.get(point['role'], 2))
    return fit({'source': INSIGHTS, 'data_date': result['as_of'], 'fetched_at': job.get('finished_at') or now_iso(),
                'status': result['status'], 'mode': result['mode'], 'points': fence_all(points, limit=500),
                'warnings': fence_all(result.get('warnings', [])[:8]), 'cite': CITE_NOTE,
                'notes': [UNTRUSTED_NOTE, '这是历史研究观点。区分证据、推断和反证，说明过期信息与缺失来源。']},
               'points', 24000)


@agent_tools.register
def research_tools(runtime):
    @guarded(STATEMENTS)
    async def read_financial_statements(ticker):
        return await asyncio.to_thread(_statements, ticker)

    @guarded(INSIGHTS)
    async def read_portfolio_insights(ticker=None):
        return await asyncio.to_thread(_insights, ticker)

    return [
        Tool(name='read_financial_statements', description='读取一只股票已缓存的多期利润表、资产负债表和现金流量表。只读，标注报告期和币种。',
             parameters=[ToolParameter('ticker', ToolParameterType.STRING, TICKER)], function=read_financial_statements),
        Tool(name='read_portfolio_insights', description='查最近一次持仓研判中的行业、宏观、政策、反证及其来源。可按证券筛选。不会启动新任务。',
             parameters=[ToolParameter('ticker', ToolParameterType.STRING, TICKER, required=False)], function=read_portfolio_insights),
    ]
