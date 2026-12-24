"""
AKShare 行情数据 Provider
免费开源的 A 股数据源
"""
from typing import List, Optional
from datetime import datetime
import asyncio
from concurrent.futures import ThreadPoolExecutor

from core.data.base import MarketDataProvider
from core.models import Stock, Quote, Market
from core.models.market import provider_count, provider_number, provider_price


SHANGHAI_INDICES = ('000001', '000300', '000016', '000905', '000852')

# akshare 1.20 改了指数行情函数的名字，参数和列没有变
INDEX_FUNCTIONS = ('index_zh_spot_em', 'stock_zh_index_spot_em')


class AKShareProvider(MarketDataProvider):
    """
    AKShare 行情 Provider

    使用说明：
    pip install akshare
    """

    def __init__(self):
        self._executor = ThreadPoolExecutor(max_workers=4)
        self._ak = None

    def _ensure_akshare(self):
        """确保 akshare 已导入"""
        if self._ak is None:
            try:
                import akshare as ak
                self._ak = ak
                # 禁用 SSL 验证警告（临时解决网络问题）
                import urllib3
                urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
            except ImportError:
                raise ImportError(
                    "请先安装 akshare: pip install akshare"
                )

    @property
    def name(self) -> str:
        return "AKShare"

    @property
    def supported_markets(self) -> List[Market]:
        return [Market.A_SHARE, Market.HK_STOCK, Market.US_STOCK]

    def _index_quotes(self, series: str):
        """一个系列的全部指数行情"""
        fetch = next((getattr(self._ak, name) for name in INDEX_FUNCTIONS if hasattr(self._ak, name)), None)
        if fetch is None:
            raise RuntimeError('当前安装的 akshare 没有指数行情接口，请升级 akshare')
        return fetch(symbol=series)

    def _get_a_share_quote_sync(self, symbol: str) -> Optional[Quote]:
        """同步获取 A 股行情"""
        self._ensure_akshare()

        try:
            # 常见上证指数、深证指数（399 开头）
            if symbol in SHANGHAI_INDICES or symbol.startswith('399'):
                try:
                    df = self._index_quotes('深证系列指数' if symbol.startswith('399') else '上证系列指数')
                    # 不同版本给出的代码带或不带 sh / sz 前缀
                    row = df[df["代码"].isin([symbol, f"{'sz' if symbol.startswith('399') else 'sh'}{symbol}"])]
                except Exception as e:
                    print(f"获取指数 {symbol} 失败，返回 None 让其他数据源处理: {e}")
                    return None  # 指数获取失败时直接返回 None，不要当成同代码的股票

            else:
                df = self._ak.stock_zh_a_spot_em()
                row = df[df["代码"] == symbol]

            if row.empty:
                return None

            row = row.iloc[0]
            stock = Stock(
                symbol=symbol,
                name=row["名称"],
                market=Market.A_SHARE
            )

            return Quote(
                stock=stock,
                # "-" or NaN (no trade yet, suspended) is missing: None, never 0
                price=provider_price(row["最新价"]),
                open=provider_price(row["今开"]),
                high=provider_price(row["最高"]),
                low=provider_price(row["最低"]),
                prev_close=provider_price(row["昨收"]),
                volume=provider_count(row["成交量"]),
                amount=provider_number(row["成交额"]),
                timestamp=datetime.now()
            )
        except Exception as e:
            print(f"获取 {symbol} 行情失败: {e}")
            import traceback
            traceback.print_exc()
            return None

    def _search_stock_sync(self, keyword: str) -> List[Stock]:
        """同步搜索股票"""
        self._ensure_akshare()
        try:
            df = self._ak.stock_zh_a_spot_em()
            # 按代码或名称搜索
            matches = df[
                df["代码"].str.contains(keyword, na=False) |
                df["名称"].str.contains(keyword, na=False)
            ].head(20)

            return [
                Stock(
                    symbol=row["代码"],
                    name=row["名称"],
                    market=Market.A_SHARE
                )
                for _, row in matches.iterrows()
            ]
        except Exception as e:
            print(f"搜索股票失败: {e}")
            return []

    async def get_quote(self, symbol: str, market: Market) -> Optional[Quote]:
        """获取单个股票实时行情"""
        if market == Market.A_SHARE:
            loop = asyncio.get_running_loop()
            return await loop.run_in_executor(
                self._executor,
                self._get_a_share_quote_sync,
                symbol
            )
        else:
            # TODO: 支持港股、美股
            raise NotImplementedError(f"暂不支持 {market.value} 市场")

    async def get_quotes(self, symbols: List[str], market: Market) -> List[Quote]:
        """批量获取实时行情"""
        tasks = [self.get_quote(s, market) for s in symbols]
        results = await asyncio.gather(*tasks, return_exceptions=True)
        return [r for r in results if isinstance(r, Quote)]

    async def search_stock(self, keyword: str) -> List[Stock]:
        """搜索股票"""
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(
            self._executor,
            self._search_stock_sync,
            keyword
        )

    async def get_stock_info(self, symbol: str, market: Market) -> Optional[Stock]:
        """获取股票基本信息"""
        quote = await self.get_quote(symbol, market)
        return quote.stock if quote else None
