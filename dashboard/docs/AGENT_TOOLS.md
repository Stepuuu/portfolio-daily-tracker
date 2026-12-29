# 助手的工具

助手在对话中可以调用工具读取数据，或者提出方案。它不能直接入账、修改设置或发送消息。
使用方法见[完整使用指南](../../docs/FULL_GUIDE_CN.md#助手)，账本的规则见 [LEDGER.md](../../docs/LEDGER.md)。

## 现有工具

| 用途 | 工具 |
|---|---|
| 行情 | `get_quotes`、`get_price_history`、`get_indicators`、`get_watchlist`，以及较早的 `get_stock_quote`、`get_market_indices`、`compare_stocks` |
| 组合 | `get_portfolio`（账本启用后与今日页相同）、`get_trades`、`get_tracker_snapshot`、`check_trades_by_rule`（按规则对账）、`read_my_rule`（我的规则现在要求什么，以及回看里照做和没照做的结果） |
| 研究 | `read_financial_statements`（按证券查已缓存的财务报表）、`read_portfolio_insights`（读取最近一次相关研判与引用）。仅查询，获取新数据及调用模型需在对应页面发起。 |
| 提醒、计划、简报、笔记 | `list_alert_rules`、`list_trade_plans`、`get_routine_report`、`get_journal` |
| 新闻 | `get_stock_news`、`get_announcements`、`get_market_news` |
| 提出方案（你确认后才生效） | `propose_ledger_events`、`propose_alert_rule`、`propose_trade_plan`、`propose_watchlist_add`、`propose_lesson`、`propose_my_rule`（起草“我的规则”） |
| 默认关闭 | `get_market_breadth`、`get_sector_board`（`TRACKER_AGENT_BREADTH=1`），`get_market_flash`（`TRACKER_AGENT_CLS_FLASH=1`） |

一轮对话最多 5 次模型回答（包括最后的回答）和 20 次工具调用。带图片的一轮不调用工具。

## 代码在哪里

| 文件 | 内容 |
|---|---|
| `dashboard/core/tools.py` | `Tool`、`ToolParameter`、`ToolExecutor`，以及较早的工具 |
| `dashboard/core/agent_tools/` | 其余工具，每个文件一个主题；`grounding.py` 核对回答里的数字 |
| `dashboard/agents/trader/agent.py` | 对话循环和上面的次数限制 |
| `dashboard/backend/services/agent_service.py` | 把工具交给助手 |
| `dashboard/providers/llm/` | 各模型接口的调用格式 |

## 添加一个工具

在 `dashboard/core/agent_tools/` 里新建一个文件即可，不需要在别处登记：

```python
from core import agent_tools
from core.tools import Tool


@agent_tools.register
def example_tools(runtime):
    async def get_example() -> dict:
        return {"value": "1.23"}

    return [Tool(name="get_example", description="读取一个示例数字", parameters=[], function=get_example)]
```

- 工具函数是 `async` 的，返回可以写成 JSON 的值。金额和数量用十进制字符串，不用浮点数。
- 取不到的数字返回 `null` 和原因，不返回 0。
- 要修改数据的工具只能调用 `core.proposals.propose(...)` 提出方案，由人在页面上确认。
- 来自新闻、行情源或用户笔记的文字要放进 `untrusted_text`，做法见同目录的其他工具。
- 不想放进本仓库的工具，可以写成[扩展](../../docs/EXTENSIONS.md)。

重启后端后生效。
