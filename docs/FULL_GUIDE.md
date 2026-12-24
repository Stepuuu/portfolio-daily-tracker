# Portfolio Daily Tracker: full guide

English · [中文](FULL_GUIDE_CN.md)

The interface is in English and Chinese. It follows the language of your browser; the button **EN** or **中文** in the header changes it (on a phone or in a narrow window: 更多 (More), or 设置 › 关于与帮助 (settings › about and help)). This guide gives the Chinese label of a page or button with its English meaning in parentheses, because [some pages](LIMITATIONS.md#english-interface) are in Chinese only so far. The English interface may word a label a little differently. On the pages, red means up and green means down, in both languages.

This guide goes through the six sections of the web app: 今日 (Today), 行情 (market), 账本 (ledger), 计划与复盘 (plans and review), 研究 (research) and 设置 (settings). It explains how to do each step and what the messages on the pages mean. For an overview of the features see the [README](../README.md), for environment variables see [Configuration](CONFIGURATION.md), for what the app cannot do or does imperfectly see [Known limitations](LIMITATIONS.md), and for how the code is organized see [Architecture](ARCHITECTURE.md). All example data is fictional.

GitHub: https://github.com/Stepuuu/portfolio-daily-tracker

## Contents

- [Before you start](#before-you-start)
- [Install and start](#install-and-start)
- [Setup wizard](#setup-wizard)
- [Today](#today)
- [Market: search, watchlist and a page for every stock](#market-search-watchlist-and-a-page-for-every-stock)
- [Price alerts](#price-alerts)
- [Ledger: entries, holdings and cost](#ledger-entries-holdings-and-cost)
- [Import a broker file](#import-a-broker-file)
- [Trade plans](#trade-plans)
- [Daily brief](#daily-brief)
- [Automatic snapshot after the close](#automatic-snapshot-after-the-close)
- [Returns and drawdown](#returns-and-drawdown)
- [Trade review](#trade-review)
- [Notes](#notes)
- [Backtest](#backtest)
- [Assistant](#assistant)
- [Settings](#settings)
- [Backup and restore](#backup-and-restore)
- [Upgrading from v3.2](#upgrading-from-v32)
- [What the messages on a page mean](#what-the-messages-on-a-page-mean)
- [Questions and answers](#questions-and-answers)

## Before you start

- Holdings and cash come **only from the 账本 (ledger)**. You change it with 记一笔 (record an entry), by importing a broker file, or by confirming a proposal from the 助手 (assistant), and you always see a preview of the changes before you confirm. You no longer edit the holdings JSON or `config.json` by hand.
- The app does not connect to a broker, places no orders and gives no investment advice. An alert is only a notification, not a stop-loss order at your broker.
- Quotes come from public endpoints: Eastmoney first, then Tencent, then Yahoo, each asked only for the prices the one before could not supply. They can be late or stop. Every price shows its source and time; for the price of a trade, rely on your broker's trade confirmation. By default Eastmoney and Tencent are reached directly, not through the proxy set in the environment. (On servers in mainland China the Eastmoney endpoint may be unreachable, while a direct connection to Tencent usually works.) If you need the proxy, set `TRACKER_EASTMONEY_PROXY=1` or `TRACKER_TENCENT_PROXY=1`. `TRACKER_QUOTE_SOURCE=tencent` uses only Tencent quotes; exchange rates still come from Yahoo and Eastmoney.
- Price alerts and the daily routines work only while the backend is running. If you stop the backend, you get no alerts.

## Install and start

You need Python 3.10+ and Node.js 22.12+, plus Bash 4.3+ for the local start script. Or use Docker (with Compose) instead.

### Run on your own machine

```bash
git clone https://github.com/Stepuuu/portfolio-daily-tracker.git
cd portfolio-daily-tracker
python3 -m venv .venv
source .venv/bin/activate
make setup
make start
```

`make setup` installs the tested versions of the Python dependencies from `dashboard/requirements.lock`, runs `npm ci` in `dashboard/frontend`, copies the two configuration templates to `dashboard/config.json` and `engine/portfolio/config.json` if those files do not exist yet, and creates the data directories.

`make start` starts the backend (`127.0.0.1:8000`) and the web app (`127.0.0.1:3000`). To start only the backend use `make backend`; to stop use `make stop`. Open http://localhost:3000.

### Docker

```bash
docker compose up -d
```

The web app is at http://localhost:3000. The backend's port 8000 is bound to this machine only. The data directory `engine/portfolio` is mounted at `/app/portfolio` in the container, and the model settings are kept in a volume named `dashboard-data`. `make docker` is the same as `docker compose up --build` (it runs in the foreground).

Two things are different under Docker. The backend image contains only `dashboard/`, so the [automatic snapshot after the close](#automatic-snapshot-after-the-close) shows 不可用 (unavailable). And environment variables have to go into the `environment` list of the `backend` service in `docker-compose.yml` (by default only `TRACKER_ALLOWED_HOSTS` and the two API keys are passed in); see [Configuration](CONFIGURATION.md#where-to-set-a-variable).

### Demo mode and research mode

Both demos, `make tour` and `make demo`, are read-only. `make tour-en` and `make demo-en` are the same with English names and notes, in directories of their own (`.demo/tour-en-<date>`, `.demo/portfolio-en`). The top of the page shows 演示模式 · 数据为虚构，只读 (demo mode · fictional data, read-only), and every button that writes something is disabled and says why.

- `make tour`: the portfolio in the pictures of the README. It has two accounts, three markets and more than a year of history, and is good for looking at 收益与回撤 (returns and drawdown), 交易复盘 (trade review) and the page of each stock. The data is generated anew each day, in `.demo/tour-<date>`; you can simply delete the old ones.
- `make demo`: a smaller portfolio that also has trade plans, alerts and a ledger proposal waiting for confirmation. It is generated in `.demo/portfolio` on the first run. A demo directory left by an older version is generated again, but only if everything in it was written by the demo generator. If it holds any other record, account, desk data (alerts, plans, watchlist and the like) or file, nothing is changed and the command stops with a message (exit code 2). A demo directory made by an unreleased development version is refused in the same way; delete `.demo/portfolio` and run the command again.
- `make lab`: starts only 研究 (research) and 设置 (settings), and needs no account.

### Open the app at another address

The backend accepts only the host names `localhost`, `127.0.0.1`, `[::1]` and the Compose service name `backend`. To open the app at an address on your local network or at the domain of a reverse proxy, put that name in `TRACKER_ALLOWED_HOSTS` (separate several names with commas) and restart the backend. Note: this is not login protection; see [Security](SECURITY.md).

## Setup wizard

The address is `/setup` (http://localhost:3000/setup). On a fresh install the 今日 (Today) page takes you there once by itself. Later you can open it under 设置 › 关于与帮助 › **重新运行设置向导** (settings › about and help › run the setup wizard again); nothing you have saved is lost. Every step shows its real state: 已完成 (done), 待处理 (to do) or 可选 (optional). Every step can be skipped, with **跳过这一步** (skip this step) or **下一步** (next) at the bottom.

1. **欢迎** (welcome): choose how to create the opening balance:
   - **从零开始** (start from scratch): create an account and enter its cash, holdings and contributed capital (explained in step 2);
   - **导入券商文件** (import a broker file): build the ledger from the holdings statement your broker exports. A 交割单 (the broker's statement of settled trades) can be imported once the account has its opening balance. This opens the import page; see [Import a broker file](#import-a-broker-file);
   - **迁移旧版持仓** (migrate the old holdings): turn the holdings file of v3.2 into an opening balance, check it, then book it (record it in the ledger);
   - **先看演示** (see the demo first): look at every page with fictional data; nothing is saved. The page then shows how to start the demo: stop the backend and run `make demo`.
2. **账户与期初** (account and opening balance): enter the account name, the cash in each currency, the **累计净投入** (contributed capital: all the money of your own that you have put into this account, less what you took out; in CNY, required), the total value of the account's mutual funds (funds not traded on an exchange), and the quantity and cost of each holding. If all amounts are in CNY, the page suggests a value for the contributed capital, labeled 按现金＋持仓成本＋基金估值估算，只是参考：请改成实际累计转入的本金 (estimated from cash + holdings at cost + fund value, for reference only: change it to the total you have really paid in). It is filled in only when you press **填入建议值** (use the suggested value). Note: once booked, this figure is no longer marked as estimated, and the total profit on the Today page is computed from it, so do your best to enter the amount you really paid in. Press **预览入账** (preview the entry), check the preview, then press **确认入账** (confirm).
3. **费率** (fees): the commission rate and the minimum commission of each account. The preset for A-shares (stocks listed in mainland China) is 万 2.5 (2.5 per 10,000, or 0.025%) with a minimum of 5 CNY; you can tick **免五** (no 5 CNY minimum). For Hong Kong and US stocks, fees are estimated only after you fill in a complete fee profile yourself.
4. **行情与提醒** (quotes and alerts): checks whether quotes can be fetched, whether the alert monitor and the daily routines are running, and the notification channels.
5. **AI 助手** (AI assistant, optional): choose DeepSeek, OpenAI, Anthropic or 兼容接口 (an OpenAI-compatible endpoint), enter the model and the **API 密钥** (API key), press **保存** (save), then press **测试连接** (test the connection), which tests only the saved settings. The key is write-only: neither the pages nor the app's API ever return it.
   - A saved key belongs only to the address (scheme, host, port) and the provider it was saved for. If you change to another address or provider and save, the old key is erased, and a remote address needs its key to be entered again.
   - If `OPENAI_API_KEY` / `ANTHROPIC_API_KEY` is set in the server's environment, you can save the matching official address without entering a key (choose that provider, or enter its official address under 兼容接口). An address on this machine, such as Ollama, needs no key either. The page asks for a key only where the app's API would refuse to save without one.
   - The page shows the saved **API 地址** (API address) as it is, including the path but not the query parameters. So never put a key in the address; enter it in the field **API 密钥**.
6. **完成** (done).

### Migrating the old holdings

The wizard looks for two kinds of v3.2 files. It only reads them and never changes them:

- `holdings/<date>.json` in the data directory (the engine's daily holdings): it takes the newest file dated on or before the date of the opening balance.
- `data/portfolio.json` in the backend's working directory (the data of the old 持仓 (holdings) page): it becomes one account, named 主账户 (main account) by default. The file has no contributed capital, so you have to enter it.

Numbers in the files are read as the exact decimals written there. Values that cannot be read (a quantity, a cost, a code, cash that contradicts itself) are listed one by one for you to fill in, or you can leave that row out. For a file without a date, the page says which date you have to enter. If the old file records no contributed capital for an account, you have to enter it before you can preview; it is never booked as 0. The result is an ordinary ledger proposal that you check and confirm. If the file is changed while you are checking, the proposal becomes void and has to be generated again.

After you have migrated one account, the other old files and accounts that are not in the ledger yet are still listed under **迁移旧版持仓**; only sources that still have something to migrate are listed. A file that has been migrated in full does not appear again. Once `data/portfolio.json` has been migrated, migrating it again under another account name is refused too, so the same assets are never booked twice. The exception is when that migration has been reversed (冲销, an entry that cancels an earlier one): then it can be migrated once more.

## Today

![The Today page: fictional accounts valued at scripted quotes, with total assets over time, day profit, the largest movers, unrealized profit and weights](images/today.png)

<img src="images/today-mobile.png" alt="The Today page and the bottom bar on a phone" width="280">

The address is `/`. The line at the top shows the state of the markets (for example A股 未开盘, the A-share market is not open yet, or 美股 已收盘, the US market is closed), the source of the quotes and the state of **今日快照** (today's snapshot, the record saved after the close).

- **总资产** (total assets): the market value of the holdings of all accounts, plus the cash in every currency and the mutual funds, converted to CNY at current exchange rates.
- **今日盈亏** (day profit): price moves on the shares you hold, and the fees of the day's trades. Shares bought today count from the price you paid; shares sold today count up to the price you got. It leaves out dividends, fees recorded separately, exchange rate moves and changes in the value of funds.
- **持仓盈亏** (unrealized profit): the profit or loss of open positions against their weighted average cost.
- **总盈亏** (total profit): total assets minus **累计净投入** (contributed capital).
- **融资负债** (margin debt) and **杠杆** (leverage): when an account's balance in a currency is negative, it is listed on its own and not merged into cash. Leverage = (holdings + funds) ÷ net assets.
- **总资产走势** (total assets over time): the total assets saved after each day's close. The dashed line is contributed capital, and the hollow dot is now. The line of figures below shows this month, this year and the current drawdown (how far the value is below its highest point so far), up to the last record.
- **今日主要涨跌** (today's largest movers): the holdings with the largest gains and losses in money. **需要处理** (needs attention): alerts that fired, plans and notes that are due, proposals waiting for confirmation, and quotes that are missing or stale.
- **持仓表** (holdings table, titled 持仓 on the page): 现价 (current price), 涨跌幅 (change in %), 今日盈亏 (day profit), 数量 (quantity), 成本 (cost), 市值 (market value), 持仓盈亏 (unrealized profit), 收益率 (return in %) and 占比 (weight in the whole portfolio, cash and funds included). The quote source and state that the rows share are written once, under the table's heading; only rows that differ show their own. Click a row to open its [stock page](#stock-page). Cash and funds are folded into the row of the account; click them there to see the details. The tags 计划 (plan) and 提醒 n (n alerts) in a row can be clicked too.
- **今日贡献** (today's contributions): the profit or loss of each holding today; together they add up to the day profit. **仓位** (position weights): the share of each holding in total assets.
- **今日提醒** (today's alerts), **今日事项** (due today: plans and notes whose review date has come) and **待确认账本方案** (ledger proposals waiting for confirmation; they are listed under 需要处理, with the link **核对方案**, review the proposal).
- **刷新** (refresh) skips the quote cache and fetches the prices again at once.
- Prices, fees, quantities and amounts recorded in the ledger entries are shown exactly as recorded. Calculated figures are rounded only for display: amounts to 2 decimals, average cost to 3 (4 for ETFs, funds and anything below 1), percentages to 2. A number that is not 0 is never shown as 0. Click a figure with a dotted underline (or select it with the keyboard) to see its full value; calculations always use the full value. When total assets are only estimated, the weight in every row is marked estimated too.
- For 30 minutes after the New York close (until 16:30 New York time, or 13:30 on an early-close day), the exchange's official closing price of a US stock is not published yet. The price then shows as 收盘价 (close) but is marked 估算 (estimated), and hovering over it shows 收盘价尚未最终确定 (the closing price is not final yet). Only a price read again after the 30 minutes counts as a verified close.
- A holding that trades rarely, and whose source does not renew the time of its quote after the close that day, shows 已过期 (stale) and counts as estimated all evening, until the next quote that carries a time. The midday break, when the mainland and Hong Kong markets pause, works the same way: a quote from more than 20 minutes before the break shows as stale during the break.

For the meaning of the status labels see [What the messages on a page mean](#what-the-messages-on-a-page-mean).

## Market: search, watchlist and a page for every stock

### Search by code or name

On any page press `Ctrl K` / `⌘K` or `/`, or click the search box in the header. You can type a code (`600519`, `00700`, `AAPL`) or a name in Chinese (`茅台`, Moutai).
Results are listed in this order: your holdings, your watchlist, choices the app remembers, the name list.

- The exchange of a 6-digit code is worked out from its prefix: `000001` is Ping An Bank, `SHE:000001`. Indices use only the `IDX:` prefix (for example `IDX:000001`, the Shanghai Composite).
- A number of 5 digits or fewer is a Hong Kong stock, and letters are a US stock. When the same symbol exists on both NASDAQ and NYSE, you are asked to choose once, and the choice is remembered.
- Codes of the Beijing exchange (北交所), B shares (shares listed in Shanghai and Shenzhen but traded in US or Hong Kong dollars), subscription codes (used to apply for new shares) and reverse repo codes (逆回购, short-term lending of cash against bonds on the exchange) are listed but cannot be chosen, and the reason is given.
- The name list (A-shares, meaning mainland Chinese shares, and ETFs) is downloaded in the background. While it is missing you can still search by code, and the page says 名称索引暂不可用 (the name index is unavailable for now).

### Watchlist

The address is `/market`. After you press **添加自选** (add to the watchlist), the table shows 现价 (price), 涨跌幅 (change in %), 涨跌额 (change in money), 备注 (your note) and 提醒 (the number of alerts). You can change the order with 上移 (move up) and 下移 (move down) and write a note. The list holds at most 200 securities.
At the top of the page are cards for the main indices; click one to see its daily bars. Below them is **我的持仓** (my holdings), ordered by today's change. The watchlist can be shown in **我的顺序** (my order), by **涨幅** (largest gain) or by **跌幅** (largest loss).

### Stock page

Click a security on any page, such as 今日 (Today), 行情 (market), 流水 (entries), 提醒 (alerts) or 交易复盘 (trade review), or choose it in the search, and its own page opens: `/stock?ticker=EXCHANGE:CODE` (for example `/stock?ticker=HKG:00700`; different spellings of the same security open the same page).

![A stock's page, on fictional data: candles with your own buys and sells](images/stock.png)

From top to bottom:

- **行情** (quote): price, change, open, high, low, previous close and volume, with the buttons **记一笔** (record an entry), **设提醒** (set an alert), **建计划** (make a plan), **回测** (backtest), **问助手** (ask the assistant) and **加入自选** (add to the watchlist). On a phone they stay at the bottom of the screen.
- **日线** (daily bars): candles for 3月 / 6月 / 1年 / 3年 (3 months, 6 months, 1 year, 3 years), the 5, 20 and 60-day moving averages, your own **成交** (trades: buy ▲, sell ▼, hollow when inferred from snapshots), and the price levels of your **成本** (cost), **计划** (plans) and **提醒** (alerts). Each group can be switched off; the names and prices of the last three are written on the price axis on the right. Move from day to day with the mouse, by touch or with the left and right arrow keys; **查看表格** (view as a table) lists the numbers. Until the close the last candle is hollow and can still change. The source, the price adjustment (for dividends and splits) and the time the data was fetched are written below the chart.
- **我的买卖复盘** (review of my trades): whether your sales earned more or less than never having sold, see [Trade review](#trade-review).
- **分红、拆股与笔记** (dividends, splits and notes; your buys and sells are each listed in 我的买卖复盘 instead), the **持仓** (position) in each account, **交易计划** (trade plans), **提醒** (alerts) and the latest **回测** (backtests). With a research report extension installed there is also **公司研报** (company reports).

Daily bars are kept in memory, so opening the page again within the same trading session does not download them again; during the session the last bar is updated about once a minute. When no source answers, the page shows the daily bars it fetched last, with the time they were fetched.
When the data of the latest trading day is not there yet, the page says 日线截至 … (daily bars up to …). An index has this page too, without holdings and trades.
Prices, changes and closes on the stock page, in the watchlist, on the index cards and in alert rules keep every digit the source gave (for example, $0.8437 is not shown as $0.84).

## Price alerts

The address is `/alerts` (行情 › 提醒, market › alerts). An alert only notifies; it never places an order.

![The alerts page: each rule's condition, price and distance, and state, with the monitor status line](images/alerts.png)

### Create an alert

1. Press **新建提醒** (new alert), or **设提醒** (set an alert) on 今日 (Today) or on a stock's page.
2. Choose the security and the type:
   - **止损** (stop-loss): alerts when the price ≤ the price you set;
   - **目标价** (target price): alerts when the price ≥ the price you set;
   - **涨跌幅** (daily move): choose **跌幅达到** (down by) or **涨幅达到** (up by), then enter the percentage without a sign. `5` with 跌幅达到 means down 5% or more, `5` with 涨幅达到 means up 5% or more; one rule watches one direction only;
   - **仓位上限** (weight limit): alerts when this holding's share of the whole portfolio (in CNY, cash and funds included) reaches the value you set; it can be limited to one account.
3. Press **保存提醒** (save the alert). When the current price already meets the condition, the page says 保存后下一次检查就会提醒 (it will alert at the next check after you save). You cannot create an alert on a code that no source can quote, such as a stock code that falls in the range used by index codes (`SHA:000001`); the page gives the reason.

Rules that come from a trade plan are read-only on the alerts page (their source is shown as 计划 #n, plan #n). Change them in the plan.

The 现价 / 距离 (price / distance) column of the rules table says 距 … (how far the price has to move, in %) for price rules, 差 … 个百分点 (… percentage points to go) for percentage rules, or 已达到 (reached). "Reached" is decided by the same exact comparison the monitor uses, not by the rounded distance; a distance so small that rounding would turn it into 0 keeps two significant digits. When the condition is met but the monitor is skipping the rule at that moment (for example while checking is paused, or in demo mode), it says 已达到 · 未检查 (reached, not checked): no alert is sent then.
When 今日触发 (fired today) cannot be refreshed, the count shows 不可用 (unavailable) with the reason; an old count is never presented as the latest one.

### When rules are checked and how you are told

- The alert monitor runs inside the backend and checks only while a market is in **continuous trading**, every 5 seconds by default. It does not check at night, on weekends and holidays, in the midday break or in the call auctions (the short phases around the open and the close when orders are collected and matched at one price); the rule then shows 休市，不检查 (market closed, not checked).
- It uses only quotes it can trust. A price that is **已过期** (stale), **时间未知** (time unknown) or **不可用** (unavailable) is not used, and a price rule does not use the previous close when there has been no trade yet that day. The rule then shows **暂停检查** (checking paused) in amber, with the reason and since when. A weight limit rule also pauses when any price or exchange rate in the portfolio is only an estimate.
- After it has fired, a rule alerts again only when the price has moved back at least 0.5% beyond the threshold (0.5 percentage points for percentage rules) or on the next trading day. Each rule fires at most 3 times a day, and two alerts are at least one cooldown apart (300 seconds by default).
- Alerts appear under the bell in the header (notifications inside the app). There are at most 20 in 10 minutes, 5 of them kept for stop-losses; the rest are combined into one summary.
- When fetching quotes fails three times in a row, one notice is sent: 行情中断，提醒暂停 (quotes interrupted, alerts paused). When quotes are back, the notice 行情已恢复，提醒已恢复 (quotes are back, alerts resumed) follows.

### Monitor status

The 监控 (monitor) line at the top of the alerts page shows one of these:

**运行中** (running), **运行中 · 等待开盘** (running, waiting for the open), **运行中 · 没有启用的规则** (running, no rule is switched on), **运行中 · 部分规则无法检查** (running, some rules cannot be checked), **行情不稳定** (quotes are unreliable), **行情中断，已暂停** (quotes interrupted, paused), **检查出错** (the check failed), **待命 · 另一个后端进程在检查** (standing by, another backend process is checking: a second backend was started on the same data directory, and only one of them checks), **未运行** (not running), **已停止** (stopped), **没有响应** (not responding), **已关闭** (switched off, `TRACKER_ALERTS_ENABLED=0`), **演示模式不检查提醒** (alerts are not checked in demo mode; in demo mode every rule shows this too).

The detailed rules, the environment variables and how it runs under Docker are in [ALERTS_AND_ROUTINES.md](ALERTS_AND_ROUTINES.md).

## Ledger: entries, holdings and cost

### Record an entry

Press `N`, or **记一笔** (record an entry) in the header or at the bottom of the screen on a phone. When you open it from a holding's row on 今日 (Today), from a stock's page or from a plan, the security and the direction (buy or sell) are already filled in.

1. **类型** (type): 买入 (buy), 卖出 (sell), 分红 (dividend), 入金 (deposit) and 出金 (withdrawal) are shown directly. The other types are under **更多** (more): 换汇 (currency exchange), 转账 (transfer), 拆股/送转 (split or bonus shares), 基金申购 (fund purchase), 基金赎回 (fund redemption), 基金估值 (fund valuation), 费用 (fee) and 利息 (interest). For a new account use **期初余额** (opening balance), listed there as 新账户（期初余额） (new account, opening balance). A 冲销 (reversal) is not entered here: it is a button on the entry it undoes, see [Entries](#entries).
2. **账户** (account) and **日期** (date): the local date of the exchange where the trade took place. A US trade is recorded with the New York date.
3. **标的** (security): type a code or name and choose from the list, or type the full code with its exchange prefix, such as `SHA:600519`, `HKG:00700` or `NASDAQ:AAPL`. For a sale only the securities this account held on that date are listed, with 可卖 (available to sell) and the button **全部** (all). The same security can be spelled in different ways (such as `HKG:700` and `HKG:00700`, or a US share class with a dot or a dash). If the account already held the security on the trade date, a new trade is recorded under the spelling the account held that day (if it held both spellings: the one you typed when it is one of them, otherwise the one with the larger position). If it did not hold the security that day, the spelling you typed is used. The one exception is an earlier trade added later (dated before the account's other records of that security): when those records use only one spelling, that spelling is used. An old ledger that already had one security recorded under two spellings before the upgrade stays as it is, still shown as two rows and calculated separately.
4. **数量** (quantity) and **价格** (price): next to the price you see the current price and the previous close, and can press **按现价** (use the current price) to fill it in (成交价以成交回报为准: the price on your broker's trade confirmation is the one that counts). For A-shares (mainland Chinese shares) the form reminds you that they trade in lots of 100 shares. Note that 昨收 (previous close) has no time of its own: the time next to it belongs to the current quote.
5. **费用** (fee): estimated from the fee rates of the account, with the details shown, and marked **估算** (estimated; 按费率计算，不是成交单上的费用: calculated from the rates, not the fee on the trade confirmation). You can change it to the figure on your trade confirmation. If you leave it empty, the estimate is booked (written to the ledger) and the note says 费用为估算 (the fee is an estimate). This mark is only in the note of that entry: the cost and profit calculated from it are no longer marked as estimated. If your broker charged a different fee, press **更正** (correct) in 流水 (entries) and enter the real fee, or import the broker's file. For Hong Kong and US stocks nothing is estimated while no rates are set, and you have to enter the fee yourself.
6. A currency exchange or a deposit in a foreign currency shows a reference rate (参考汇率不是银行实际成交汇率: the reference rate is not the rate your bank really used). It is filled in only when you press **按参考汇率** (use the reference rate). It is best to enter the amount that really arrived at the bank.
7. Press **预览入账** (preview the entry), or Enter, to go to **核对入账** (check the entry). It shows cash, shares and cost before and after, a comparison with the trade plan (such as 高于计划入场区间, above the plan's entry range) and warnings (such as not enough cash). Only **确认入账** (confirm the entry) writes to the ledger; **返回修改** (go back and edit) returns to the form. A preview you open from **待确认** (waiting for confirmation) can also be thrown away with **放弃** (discard).
8. After confirming you can press **再记一笔** (record another); the account and date stay the same.

A manual preview that is not confirmed within 2 hours expires. When the ledger has changed since the preview, the page shows 预览已过期 (the preview has expired) and you have to preview again.
B shares (`SHA:900xxx`, `SHE:200xxx`, `SHE:201xxx`) trade in US or Hong Kong dollars, while the ledger keeps Shanghai and Shenzhen securities in CNY, so they cannot be recorded; a proposal for B shares made before the upgrade is also refused when you confirm it. Trades through Southbound Stock Connect (港股通, buying Hong Kong shares through a mainland broker, settled in CNY) cannot be recorded with **记一笔**; import the broker's file.
An opening balance must include 累计净投入 (contributed capital: the money you have paid into the account in total). Only when the booking API is called directly, without the page, is it booked as 0 if left out.

### Entries

The address is `/ledger`. It lists every confirmed record by date. Buys, sells and cash records have **更正** (correct): the form is filled in as in the original record, and after you change it the reversal and the new record are in one preview, so that both are confirmed together or neither is booked. A record corrected within the same day keeps its original place in that day, so sales later that day are still calculated with the right cost. You can also undo a single entry with **冲销** (reverse). The original record is always kept. You can filter by account, type, date and note, and the filters are kept in the page address. The foot of the table totals buys, sells, fees, and dividends and interest, per currency.
**导入** (import) at the top right of the page opens the import page.

### Holdings and cost

The address is `/ledger/positions`. It shows the holdings of each account, their weighted average cost (buy fees included) and the cash. These are bookkeeping figures, not live market value; for market value see the Today page.
The accounting rules are in [LEDGER.md](LEDGER.md) and [ACCOUNTING.md](ACCOUNTING.md).

## Import a broker file

The address is `/ledger/import` (账本 › 导入, ledger › import). The full description of the rules and fields is in [IMPORT.md](IMPORT.md).

![Import preview of a synthetic broker file: the number of rows per status, the status of each row and the reconciliation](images/import-preview.png)

### What it can read

- 交割单 (the broker's statement of settled trades), 资金对账单 (cash statement), 持仓 (holdings statement), and this app's own CSV template (press **下载模板**, download the template, on the upload page).
- CSV, TXT, XLS, XLSX, and web pages saved as `.xls`; UTF-8 or GBK; at most 5 MB and 20,000 rows.
- There are presets for the formats of Chinese trading apps such as 同花顺 (Tonghuashun), 东方财富 (Eastmoney) and 通达信 (Tongdaxin), but **the presets were written from published column names and have not been checked with real broker files**, and the page says 预设未经你的券商文件验证 (preset not verified with your broker's files). If a column is read wrongly, correct it in step 2; the corrected mapping is saved per account and header layout and used automatically next time.

### The four steps

1. **选择文件** (choose the file): choose the account to import into (or choose 新账户…, new account, and enter a name for it), then choose a file or drop it on the page. An account without an opening balance has to get one first, for example by importing a holdings statement; only then can you import a 交割单 into it.
2. **核对列** (check the columns): check what each column stands for (date, code, action, quantity, price, amount, fee columns and so on). When everything is settled, press **继续：预览与去重** (continue to the preview).
   - When there is a 列冲突 (column conflict), for example two trade price columns with different values, you must choose one of them.
   - When the file contains several cash account numbers (资金账号) or shareholder codes (股东代码, the investor's number at an exchange), choose which of them belong to this account; the other rows become **需处理** (needs review).
   - For numeric codes of 5 digits or fewer, choose whether to read them as Hong Kong stocks (港股) or as A-shares (A 股, mainland Chinese shares).
3. **预览与去重** (preview and remove duplicates): the status of every row and the totals, and the **对账** (reconciliation). What the statuses mean:

   | Status | Meaning |
   |---|---|
   | 新 (new) | Can be booked; ticked by default |
   | 可能重复 (possible duplicate) | The ledger already has a record with the same account, date, security, type and quantity (or the same currency and amount), for example one entered by hand; not ticked by default |
   | 已导入 (already imported) | This row is already booked and is not booked twice |
   | 与已入账记录不同 (differs from the booked entry); the page shortens it to 有变化 (changed) | An entry with the same number is already booked with different content; not booked, and the fields that differ are listed |
   | 需处理 (needs review) | Something needed for booking is missing or cannot be determined, and the reason is given; not booked until corrected |
   | 跳过 (skipped) | Canceled orders (撤单), rejected orders (废单), lottery numbers for new share subscriptions (申购配号), designating a broker for Shanghai shares (指定交易), moving shares to another broker (转托管), freezes (冻结) and the like |
   | 不支持 (unsupported) | The Beijing exchange (北交所) and B shares (mainland listings traded in US or Hong Kong dollars) |
   | 已合并 (merged) | The lending row of a reverse repo (逆回购, short-term lending of cash against bonds on the exchange), merged into its repayment row |

4. **确认** (confirm): press **生成入账预览** (create the booking preview), check it, then press **确认入账** (confirm the entry). More than 1,000 records are confirmed in batches (such as 第 1/3 批, batch 1 of 3); the next batch is prepared after the previous one is confirmed. The page says 全部已导入 (everything is imported) only when all remaining rows are already imported, skipped or merged; otherwise it says which rows are left.

### How some rows are booked

- **Southbound Stock Connect** (港股通, Hong Kong shares bought through a mainland broker): booked as a currency exchange for the CNY settlement amount (发生金额) plus the trade in HKD, so that the change in cash is exactly the settlement amount. A fee the file states in HKD is converted to CNY at the settlement rate (or the rate implied by the settlement amount); it is never taken as CNY.
- **Dividends**: when the file states the amount before tax, the tax and fees withheld and the amount received, and "before tax − withheld = received", the amount received is booked. When they do not add up, the row needs review: enter the amount you really received.
- **Amounts with `$`**: a `$` on a trade price or trade amount is read as the currency of the market the security is listed on (US dollars for US stocks, Hong Kong dollars for Hong Kong stocks). When nothing tells whether it is US or Hong Kong dollars, the row needs review.
- **Order within a day**: without trade times, the order is worked out from this account's own cash balances (balances of other cash accounts are not used). Without balances either, only this account's buys and sells are moved: a sale is placed before the buy that needs its money, so a row is never judged short of cash because of the order of the rows. Other rows (deposits, dividends, funds, rows of this app's template and so on) keep their order in the file. When a day has a split, bonus shares or another row that changes the number of shares, and the same security was also bought or sold that day, the whole day keeps the order of the file. Exports sorted with the newest first are recognized too.
- **Numbers in workbooks**: cells stored as numbers in XLS / XLSX are read at their exact value, whatever decimal comma style the text cells use.
- **Overlapping exports**: when two exports overlap and have no trade numbers (成交编号), trades already booked are first matched by their own price, so only the new trade is booked. Two trades that both have a trade number, and different ones, are two trades and are not marked as possible duplicates; leading zeros are ignored when numbers are compared (a workbook stores the text `000123` as the number 123).
- **Codes spelled differently**: the check for rows already imported and the reconciliation compare by security, whatever the spelling (for example `HKG:700` in the ledger and `00700` in the file).
- **What you do by hand**: payment for and booking of new shares won in a subscription lottery (新股中签), rights issues (配股), ETF creations and redemptions, purchases of funds outside the exchange (场外基金), margin trading and short selling (融资融券) and general cash adjustments are marked as needs review or skipped; add them with **记一笔** (record an entry) after the import. The Beijing exchange is not supported.
- **Known limitations**: when one Hong Kong stock is in the ledger under two spellings, or a buy is listed before the deposit that pays for it on the same day, the row is marked as needs review. What to do is in [Known limitations](LIMITATIONS.md#ledger-and-import).

### What to do with rows that need review

1. Press **处理** (review) in the row. The dialog 处理第 n 行 (review row n) says 为什么需要处理 (why it needs review) and which fields to change.
2. Correct them and press **保存修改** (save changes); if you do not want to import the row, press **设为跳过** (set to skip).
3. When the cause is the column mapping or the account, go back to **核对列** (check the columns) and fix it there.
4. When the dialog says 这一行无法在这里修改 (this row cannot be changed here), add it with **记一笔** (record an entry) after the import, or correct the file and import it again.

Rows you do not deal with are not booked; the reconciliation lists them as a possible cause of a difference.

### Reconciliation

- When the file has columns for the cash balance and the share balance, "the ledger as of the last day in the file + the rows of this import" is compared with the balances in the file. The result is **一致** (match), or the difference with its likely causes. When there is a difference, you must first tick 我已核对这些差异，仍要生成入账预览 (I have checked these differences and still want to create the booking preview). If rows that would change that cash or those shares still need review, are unsupported or are not ticked, it says **未核对** (not checked), with how many rows were left out, even when the numbers agree; it does not say they match.
- A holdings statement imported into a **new account** creates an opening balance. The opening date, the cash in each currency and the contributed capital (累计净投入, the money you have paid in overall) are not in a holdings statement, so you have to enter them and press **保存期初信息** (save the opening details). For the contributed capital the page suggests "cash + positions at cost + fund value" and says 按现金＋持仓成本＋基金估值估算，只是参考：请改成实际累计转入的本金 (estimated from cash + positions at cost + fund value, for reference only: replace it with the capital you have really paid in). Once booked it is no longer marked as estimated, and the total profit on the Today page is calculated from it. A broker's 参考/摊薄成本 (reference or diluted cost) includes realized profit and loss and can differ from the ledger's weighted average cost.
- A holdings statement imported into an **existing account** lists the quantity in the file next to the quantity in the ledger, with 一致 (match), 不一致 (different) or 未核对 (not checked). A row with a difference offers **记一笔** (record an entry) to add what is missing; correcting trades are never created automatically.

### Importing again, and expiry

When you import the same file again, every row shows 已导入 (already imported) and nothing is booked twice. The uploaded file itself is not stored; the import record is deleted after 30 days.
A booking preview is tied to its import: when the import is changed, deleted or expired, or the ledger has changed, the preview is void and you have to press **生成入账预览** (create the booking preview) again.
After an upgrade to a version that changed the import rules (the version of the rules is `INTERPRETATION_VERSION` in `dashboard/core/importers/__init__.py`, now 4), a booking preview made under the old rules and not yet confirmed is withdrawn when you confirm it; import the same file again.

## Trade plans

Address `/plans` (计划与复盘 › 计划, plans and review › plans). A plan is only for your records and reminders; it never places an order.

1. Press **新建计划** (new plan) and fill in the form: the security (标的), the account (账户; if you choose none, the plan applies to all accounts), why you buy (为什么买), what would show that you are wrong (什么情况说明我错了), the entry range (入场区间), the stop (止损), the target (目标), the planned weight (计划仓位, % of the portfolio) or the planned number of shares (计划股数), and the review date (复查日).
2. Press **保存草稿** (save draft) or **保存并启用** (save and activate). Activating a plan automatically creates its stop, target price and (when a planned weight is given) weight limit alerts; when the plan is closed or canceled, these alerts are disabled. There can be only one active plan for the same security in the same account.
3. The list of plans and a plan's details show the current price, the distance to the stop, the distance to the target, the current and the planned weight, and the maximum loss under the plan (for Hong Kong and US stocks converted to CNY at the current exchange rate, and marked 估算 (estimated) when the rate is not verified). While a US close is not final yet, the price in a plan is shown in amber with the reason, as on 今日 (Today).
   - You can move the stop of an active plan up to breakeven or into profit, as long as you do not change the entry range (the stop must still be below the target; the stop of a draft must still be below the entry price). The maximum loss is then recorded as 0, and the plan states the profit that the stop locks in, for example 止损价 … 不低于入场价上限 …：触及止损时不亏损，按计划股数 … 锁定盈利 … (the stop … is not below the top of the entry range …: no loss if the stop is hit; with the planned … shares it locks in a profit of …).
   - The days on which a plan is activated and ends are counted in local trading days of the security's market: for a US plan, the New York date decides whether a trade falls within the period of the plan.
4. The previews of 记一笔 (record an entry) and 导入 (import) show 对照交易计划 (check against the trade plan). It points out a buy without a plan, a price outside the entry range, a buy at or below the stop, more than the planned shares or weight, a sale below the stop, a sale before the target is reached, and so on. **It only warns and never blocks**: the ledger records what actually happened.
5. To close a plan (结束计划) you have to give the reason (结束原因); when you cancel one, the reason (取消原因) is optional. A plan's details show the trades and alert rules linked to it, and there you can press **回测这个计划** (backtest this plan).

## Daily brief

Address `/review` (计划与复盘 › 今日简报, plans and review › daily brief). Two briefs are made automatically on every A-share trading day (A-shares are stocks listed in mainland China):

- **盘前简报** (pre-market brief, 08:45): the overnight US, Hong Kong and A-share indices; how far each holding and watchlist item is from its stop and target; plans and notes whose review date has come; announcements and news about your A-share holdings since the previous close (original text from third-party websites, for reference only); alerts that fired recently; proposals waiting for confirmation.
- **盘后简报** (post-market brief, 15:45): the day's trades and how they compare with your plans; the day profit of each holding (every row says which day's close or intraday price it uses); alerts that fired that day; holdings beyond a stop or target; lessons (about your trading, proposed by the assistant) waiting for confirmation.

![The pre-market and post-market briefs of a fictional trading day](images/brief.png)

Every number is computed by the program from the ledger and from quotes that carry a status label, and shows its source and time. A number that cannot be obtained reads 不可用 (unavailable) with the reason; when the data source of a whole section is unavailable, the section reads 数据源不可用 (data source unavailable).

- Quantities, prices and fees of trades are written exactly as the ledger holds them, with every digit.
- When an alert rule and a trade plan give the same stop or target price for one holding, it is listed once and counted as one breach, and every plan and rule behind it is named.
- When some holdings under 越过止损或目标的持仓 (holdings beyond a stop or target) have only a price that is 已过期 (stale), or a US close that is not final yet, the count is marked 估算 (estimated), and the holdings that could not be checked are listed.
- 待确认 (pending) counts every preview that was made against the current version of the ledger and can still be confirmed (manual previews that have already expired are not counted). The 账本 (ledger) page lists at most 30 regular proposals and 10 manual previews, so when there are many, the numbers in the two places differ.
- Briefs go only to the notifications inside the app (the bell). They are not pushed to Feishu (a Chinese workplace chat app); only the daily close report is pushed to Feishu.

Use ‹ › to change the trading day, and press **生成** (generate) / **重新生成** (generate again) to make a brief by hand. When a brief fails, the parts already made are still saved, and the page shows when it will be tried again. With `TRACKER_BRIEF_COMMENTARY=1` a comment by the chat model is added. It is shown apart as 模型点评 (model commentary) and supplies no facts.

Times and switches: `TRACKER_PREMARKET_TIME` and `TRACKER_POSTMARKET_TIME` set the times; `TRACKER_PREMARKET=0` and `TRACKER_POSTMARKET=0` switch a brief off. Set them as environment variables or in `.env`; they take effect after you restart the backend.

## Automatic snapshot after the close

While the backend runs, it makes the close snapshot (the saved valuation of the day) by itself. You do not have to run a command every day, and you do not need a separate scheduler:

- **Time**: 15:40 Beijing time on A-share trading days (days on which the mainland China exchanges are open). It does not run on weekends or on days when the exchanges are closed (the holiday table is `dashboard/core/market/holidays.json`).
- **Only while the backend runs**: a backend started after 15:40 still makes the snapshot of **that same day**. Days on which the backend was not running are not made up later; use the manual command below.
- **What it does**: it runs `engine/scripts/portfolio_daily_update.py --action auto-pipeline --date <that day>`. This pipeline holds the write lock (the project's other programs wait until it is released) and makes the snapshot, the day's row in `history.csv` and the daily report in Markdown (saved in `engine/reports`; set `TRACKER_REPORTS_DIR` to use another directory, for example `reports` under the data directory, so that it is backed up together with the data). When `config.json` in the data directory sets `feishu_chat_id`, the daily report is pushed to Feishu; when it does not, the report is only saved.

  Dates are Beijing dates: without `--date`, every script uses today's date in Beijing. The time at which the snapshot was made is recorded with its time zone, and the time at the end of the report is written in Beijing time (for example 2026-11-20 15:40:12（北京时间）, where 北京时间 means Beijing time), whatever the time zone of the server.

  When the day's snapshot already exists it is not made again; only a missing history row or report is added.
- **When a price is missing**: if the price of any holding cannot be fetched, no snapshot is saved (the holding is not counted as 0) and the run is recorded as failed.
- **Only closing prices are booked**: the price of a market that is still trading, or whose close is not final yet, is not a closing price and is not booked into the snapshot. When you hold Hong Kong stocks, Hong Kong's close is not final at 15:40 (it is final only at 16:10, after the closing auction, the last round of matching that sets the closing price). That run **does not count as failed**: its status is 等待中 (waiting), with the reason 等待港股收盘价确定，16:10 后记入 (waiting for the Hong Kong close to be final, booked after 16:10). It sends no notification and uses up no retry, and the scheduler's first check after 16:10 (within about a minute) makes the snapshot. A manual run during the wait checks once immediately: if the close is final, the snapshot is made; if not, it goes on waiting (still the same record, no failure, no notification). With A-shares only, the snapshot is made at 15:40 as usual.

  A day's snapshot books only that day's closes (for A-shares and Hong Kong stocks the trading day itself, for US stocks the New York trading day of the night before). When it is made before that day's close (for example, a daily report made in the early hours, after you recorded a trade dated today on the Feishu card), it never books the previous day's close as that day's, whichever route it takes (the close snapshot, `--action auto-pipeline` or `pipeline`, or the report of the Feishu card). It waits, just as it does when a close is not final yet (with A-shares only, until 15:00 that day). A market that is closed that day still carries the close of its latest trading day. When an older version made the day's snapshot before the closes were final (judged by the time recorded in the snapshot), a pipeline that runs after they are final makes it again from the closing prices, together with the history row, the report and the push, instead of only filling in what is missing.

  For US holdings, 15:40 uses the New York close of the night before, which is already final, so there is no wait. Only a retry that runs after New York has opened in the evening waits until that day's New York close is final (16:30 New York time, 13:30 on an early-close day) before it is booked. Hong Kong half days (close at 12:00, final at 12:10) and Hong Kong holidays need no wait.

  Whether a price is a closing price is judged by the same table of rules as on 今日 (Today) (`dashboard/core/market/quotes.py`), and the codes requested from Yahoo are also the same as on the Today page (for example `HKG:00700` → `0700.HK`, `NYSE:BRK.B` → `BRK-B`). Holdings that Yahoo has no price for, or whose price cannot be booked, are then requested from Tencent in one request (the codes are again the same as on the Today page, for example `sh600519`, `hk00700`, `usBRK.B`; the connection is direct, or through the proxy of the environment with `TRACKER_TENCENT_PROXY=1`; `tencent_url` in `config.json` replaces the address). They are judged by the same table, and when one is booked the output says 价格取自腾讯行情 (price taken from Tencent). A holding that is only waiting for its close to be final is not requested from Tencent (every source has to wait). A holding that is waiting for the closing auction's trade to reach Yahoo is requested from Tencent, and if Tencent already has a close that can be verified, it is booked directly.

  For each holding the snapshot records in `price_source` (`yahoo` or `tencent`) where the price came from, and 数据来源 (data sources) at the end of the daily report lists the sources actually used that day (still Yahoo Finance when everything came from Yahoo; Yahoo Finance、腾讯 (Yahoo Finance and Tencent) when some of it came from Tencent).

  A Tencent price is booked only when it is a **closing row**: its quote time is on that trading day and not earlier than the closing trade (A-shares 15:00, Hong Kong 16:08, US 16:00), and for US stocks it must also be within one minute after the close (Tencent does not tell after-hours trades apart). A price with an earlier time (during the session, before the closing auction, a placeholder before the open) is never booked, however late the run is. The close of the previous trading day is carried forward only when Tencent marks the stock as suspended. While the run waits for Yahoo's closing auction trade, only a close that Tencent can verify ends the wait; an estimate does not.

  The pipeline limits the snapshot to 120 seconds. The Tencent request takes at most 6 seconds, and when the time left is not enough for the exchange rate request (30 seconds), Tencent is not asked any more; the run finishes, or waits for its retry, as usual.

  With `TRACKER_QUOTE_SOURCE=tencent` only Tencent is used, with `yahoo` only Yahoo, and with `eastmoney` also only Yahoo (the snapshot does not read Eastmoney's quotes). A price that the Today page would mark 已过期 (stale) is not taken for a closing price. For example, when at 16:10 the source still has a Hong Kong price from 15:55 (earlier than the closing auction's trade), the status is again 等待中 (waiting), with the reason 等待港股收盘价确定，最晚 16:28 记入 (waiting for the Hong Kong close to be final, booked by 16:28 at the latest). The price of the closing auction can reach the source at any moment (Yahoo is usually about 15 minutes late, so the 16:08 trade appears only around 16:23). The run therefore fetches again at every five-minute mark (16:15, 16:20, 16:25), and as soon as it gets a close that can be verified it books it, without marking it as estimated.

  If there is still no later trade time once the time of the closing trade plus the source's normal delay has passed (Hong Kong 16:28, A-shares 15:20), the last price traded that day is booked and marked 含估算 (contains estimates); see the estimate mark below. This happens with a rarely traded stock that had no trade in the closing auction, or with a source that does not update the time of the close. The run finishes normally; it does not count as failed and sends no notification. A last New York trade more than one minute before the close (for example a price stuck at 14:42) is not a closing price either; it is booked as the last price traded that day and marked 含估算. When no price can be fetched at all, this is still treated as a missing price and retried automatically.

  Amounts are computed with the ledger's own digits (quantities and cost prices are not cut off), as on the Today page.
- **The estimate mark**: in the cases below the snapshot is made as usual, but it is marked 含估算 (contains estimates) with the reason, by the same rules as 估算 (estimated) on the Today page:
  - a holding has no new trade price for the latest trading day of its market (it may be suspended, or the source has not updated): it is booked at the latest close;
  - a holding traded that day but has no new trade time after the closing auction: it is booked at the last price traded that day (the reason reads 收盘竞价后没有新的成交时间，按当日最后成交价记入: no new trade time after the closing auction, booked at the day's last traded price);
  - the year of the close is not in the holiday table, so the close cannot be verified;
  - an exchange rate has not been updated for more than 1 hour, or the source gave no time for it. The rate comes from the same source as on the Today page: Yahoo first, then Eastmoney's offshore rate (the rate of the yuan traded outside mainland China) when Yahoo's is stale or has no time. When `TRACKER_QUOTE_SOURCE` selects only one of these two, only that one is used; Tencent has no usable exchange rates, so with `tencent` the rate still comes from Yahoo first, then Eastmoney. Only when neither has a verified rate is the newest of them used and marked as estimated;
  - the holdings come from the old holdings files, which have not been [migrated to the ledger](#migrating-the-old-holdings) yet (the reason reads 持仓来自旧版持仓文件，尚未迁移到账本: the holdings come from the old holdings files and have not been migrated to the ledger). The Today page then shows 还没有已确认的持仓 (no confirmed holdings yet) without totals, while the snapshot is still made from the old files. After you migrate them in `/setup` and confirm the entry, later snapshots are made from the ledger and no longer carry this mark.

  The mark is stored in the snapshot file (`summary.estimated`, `summary.estimated_reasons`, and `estimated_reason` on a holding; `holdings_source` records whether the holdings come from the ledger, `ledger`, or from the old files, `legacy_files`). It is shown in the first line of the daily report; in the summary of the run (含估算：原因, contains estimates: the reason; this is what the 收盘快照 (close snapshot) line of the post-market brief shows); and on the page 收益与回撤 (returns and drawdown): the amber mark below the chart, the 估算 (estimated) label in 每日记录 (daily records), and the note at the top of that day's holdings. The chart, the drawdown and the monthly returns use the figures of these days as usual; check them before you use them in a review.

  A suspended stock and a source that has not updated cannot be told apart; both are booked at the latest close and marked 含估算. After the stock trades again, the exchange rate or the source recovers, or the holdings are migrated to the ledger, a day with the mark is **not made again automatically**: when the day's snapshot already exists, the automatic snapshot only adds a missing history row or report.
- **The first snapshot**: when there is no earlier snapshot or history row to compare with, the day's change, the deposits and withdrawals and the daily return are recorded as 不可用 (unavailable), not as 0; they are left empty in `history.csv`, and the page shows —.
- **Failure and retries**: a failed run is retried automatically once after 15 minutes and once more after another 30 minutes (until 09:00 the next day at the latest). If it still fails, one notification is sent. Once the problem is solved, you can press **立即运行** (run now) under 设置 › 自动化与通知 (settings › automation and notifications), or use `POST /api/routines/close_snapshot/run`.
- **Checking the status**: the 今日快照 (today's snapshot) tag at the top of the Today page (已完成 done / 生成中 being made / 16:10 后记入 booked after 16:10 / 待重试 waiting for a retry / 失败 failed / 已跳过 skipped / 不可用 unavailable / 不会自动生成 will not be made automatically), and `GET /api/routines/status` and `GET /api/routines/runs`. While the run waits for the price of the closing auction, the tag gives the time of the next check (for example 今日快照 16:15 后记入, today's snapshot, booked after 16:15); the latest time at which it is booked (16:28) is only in the tooltip (等待港股收盘价确定，最晚 16:28 记入, waiting for the Hong Kong close to be final, booked by 16:28 at the latest).
- **When it does not run**: in demo mode; in research mode, `TRACKER_LAB_ONLY=1`; with scripted quotes, `TRACKER_QUOTE_SOURCE=fake`; when switched off with `TRACKER_CLOSE_SNAPSHOT=0`. When there is neither a ledger nor a holdings file yet, it is recorded as 已跳过 (skipped).
- **When it is unavailable**: the data directory has no `config.json` (`make setup` copies one from `engine/portfolio/config.example.json`); no holdings were in force on that day; or the installation has no snapshot engine.
- **Docker**: the backend image contains only `dashboard/` and no snapshot engine, so the status shows 此安装不含快照引擎（engine/scripts），例如 Docker 后端镜像 (this installation has no snapshot engine (engine/scripts), for example the Docker backend image). Use the manual command below on the host (you can put it in cron, to run after 15:40); it uses the same `engine/portfolio` directory that the container mounts.
- **If you already have a cron job or a separate scheduler**: using both does not make the day's snapshot twice, and the report is made and pushed by whichever runs first. If you want to keep only your existing scheduled job, set `TRACKER_CLOSE_SNAPSHOT=0`.

If you do not keep the backend running, run the same process by hand:

```bash
cd engine && python3 scripts/portfolio_daily_update.py --action auto-pipeline
```

`engine/scripts/portfolio_scheduler.py` can still be run on its own (at 18:00 Beijing time it asks about changes in your holdings, at 19:00 it runs the pipeline, whatever the time zone of the server). This script, `portfolio-cron.sh` and `portfolio-daily.sh` use by default the Python interpreter that started them (`python3` for the shell scripts, or the one named in `PYTHON`). To run them in a conda environment, set `CONDA_ENV=<environment name>` (`CONDA_EXE` names the conda executable).

## Returns and drawdown

Address `/tracker` (今日 › 收益与回撤, Today › returns and drawdown; formerly called 组合走势, portfolio trend). It reads the records and holdings snapshots saved after each day's close; it is not a live valuation.

![Returns and drawdown (fictional data): the return compared with an index, the drawdown, and where the profit and loss came from](images/performance.png)

- Choose the period, the account and the index to compare with (沪深300 CSI 300, 恒生指数 Hang Seng Index, 标普500 S&P 500, or 不比较, no comparison). All choices are kept in the page address.
- One sentence at the top says whether you made or lost money in this period and which stocks it mainly came from. Below it are **收益金额** (profit or loss in money), **收益率（时间加权）** (time-weighted return), **超额** (excess return over the index), **当前回撤** (current drawdown) and **区间最大回撤** (maximum drawdown of the period). The time-weighted return leaves out the effect of deposits and withdrawals, so it differs from **总盈亏%** (total profit in %) on the Today page, which is relative to contributed capital (累计净投入, the money you paid in less what you took out).
- **走势** (chart): either the return, with the index and the drawdown, or net assets, with contributed capital. The chart marks days with money coming in or going out and days that contain estimates; click a day to see its holdings.
- **盈亏来源** (where the profit and loss came from): by holding, account or market. The rows add up to 收益金额 (profit or loss in money). Funds, 其他 (other: exchange rates on cash, dividends and fees, and what cannot be explained) and the part before the first holdings snapshot each have a row of their own. When the part that cannot be explained is large, the **其他** (other) row states its amount and the reason directly. The reasons for estimates are summed up in one or two lines; the full reason and the quote times for each stock are under **详情** (details).
- The page also has **账户对比** (accounts compared), **每月收益率** (monthly returns; click a month to see only that month), **风险与口径** (risk and method), **当日持仓** (holdings of the day) and **每日记录** (daily records).
- Days whose snapshot contains estimates are marked 估算 (estimated); see the estimate mark under [Automatic snapshot after the close](#automatic-snapshot-after-the-close). For a day without a snapshot there is only the summary of assets, without details of the holdings.
- Early snapshots have only the total cash, not the cash per currency. On those days the **融资负债** (margin debt) is not known, and the page does not claim that there was none.
- An account that is added, or that is no longer recorded, counts as money coming in or going out at its net assets at that time, not as profit or loss of that day.
- **今年** (this year) counts from the year that today is in: in January, until the first record of the new year has been saved, it is empty.

Each figure is defined in [ACCOUNTING.md](ACCOUNTING.md).

## Trade review

Address `/trades` (研究 › 交易复盘, research › trade review). It answers the question "did my buying and selling help?"

![Trade review (fictional data): your own trades compared with never touching the shares](images/trades.png)

- **All stocks**: the actual result is compared with not touching a single share from the starting point on. The difference is the effect of your trading, split into a part from sales and a part from purchases, and then listed by stock. A new purchase is compared with not buying and keeping the cash. Dividends due on the shares held at the starting point are listed separately; dividends received on shares bought later, and dividends missed on shares sold, count toward the effect of that trade.
- **One stock** (**我的买卖复盘** (review of my trades) on the stock's page): looks only at sales and compares them with never having sold. The part you bought back later is counted at the price you paid for it; the part you did not buy back is counted at the latest close. The two places answer different questions, so their numbers will not be the same; **口径** (method) explains this.
- Trades from before the ledger began are inferred from the changes in the number of shares in the daily snapshots and are marked **估算** (estimated): they use that day's price and have no fees.
- When there is no current price, when a price does not fit that day's high and low, or when a split seems to be missing from the records, no comparison is made and the reason is given. When there are too few trades, the page says 样本太少，只供回看 (too few trades to judge, only for looking back).

  Trade prices in the ledger must lie within the high and low of their day. Snapshot prices are used only to check the daily bars. If the snapshots of a few days (at most 3, or a tenth of the days checked if that is more, and never more than the days and trades that do match) used the price of the trading day before or after, one sentence says so and the comparison is not affected. If only one day out of 20 or more matches no neighboring trading day either, the comparison is still made and that day is named (except the first day, the last day and days with a trade). If several days in a row differ from the close by the same ratio, or if more days do not match, there is still no comparison. Snapshots of the same stock in several accounts are counted together.
- **已实现盈亏** (realized profit and loss) counts only the sales in the ledger. Each currency is kept apart, and they are not added together.

## Notes

Address `/notes`: research notes that record why you invested, what would make the reason invalid, and the next review date. A new entry does not overwrite earlier conclusions. When the review date comes, the note appears on 今日 (Today) and in 盘前简报 (the pre-market brief).

## Backtest

Address `/backtest` (研究 › 回测, research › backtest). It tests a simple rule on one stock with past prices, and says how reliable the result is.

![The result of a backtest (synthetic data): the conclusion, the comparison with holding all the time, net value and drawdown, and notes on how far to trust it](images/backtest-result.png)

1. **快速回测** (quick backtest): choose the security (标的; type a code or name, or open the list to pick a holding). You can also press **回测** (backtest) in a holding's row on 今日 (Today) or 持仓与成本 (holdings and cost), to backtest that holding; press **回测** on a stock's page; or press **回测这个计划** (backtest this plan) in a trade plan.
2. Choose a method:
   - **一直持有（对照）** (hold all the time, for comparison): buy on the first day that can be traded and hold to the end;
   - **均线趋势** (moving average trend): buy when the close rises above the N-day moving average, sell when it falls below;
   - **超跌反弹** (rebound after a sharp fall): buy when RSI(14), the relative strength index over 14 days, is below 30; sell when it is above 70, after holding for a full 20 days, or at a loss of 8%;
   - **突破** (breakout): buy when the close is a new N-day high, sell when it falls below the lowest close of M days;
   - **止损止盈（持仓）** (stop and target, for a holding): buy on a given date, then leave at a loss of 8%, at a gain of 20%, or after a fall of 10% from the high. Each of the three can be switched off.
3. Choose the period (近 1 年 last year, 近 3 年 last 3 years, 近 5 年 last 5 years, or 自定义 custom) and the capital (本金), then press 开始回测 (start the backtest).
4. The result: a conclusion written by the program; a comparison with holding the same stock all the time and with a market index (沪深300 CSI 300, 恒生指数 Hang Seng Index or 标普500 S&P 500); the return curve, the drawdown, every trade and the monthly returns; and caveats (such as in-sample, meaning that the rule was not tested on any other period or stock; prices not adjusted for dividends and splits; data spliced together from separate downloads; assumed fees). A comparison that cannot be computed is shown as 不可用 (unavailable), not as 0%. An AI reading is not made by default; press **生成 AI 解读** (generate an AI reading) when you want one.

   A position that has not been sold when the data ends does not count as a completed trade. It is listed apart under **期末仍持有** (still held at the end): buy date, valuation date, shares, average buy price, last close and unrealized profit, with the status 期末估值（未卖出） (valued at the end, not sold). **完整交易** (completed trades) lists only positions that were sold.
5. **历史** (history) keeps every run (with a manifest of the run: the settings, a hash of the data, and the versions of the engine and the fee table). You can press **重跑** (run again) to check it; it shows whether the data, the strategy, the settings or the engine have changed (for an uploaded strategy, the fingerprint used for this also covers the local modules it imports). The history lists 100 runs at a time; press **加载更多** (load more) for earlier ones. A backtest saved with unadjusted prices (不复权) is still unadjusted when you open it again. Records saved by v3.2.1 and earlier are marked 旧版本记录 (record from an older version): they show only what was saved then, the missing parts are shown as unavailable, and they can be exported but not run again.

   **数据** (data) manages the local cache of daily bars. For each security and each kind of price adjustment it shows the source, the download time, the date range and whether the data is complete. **更新到今天** (update to today) refreshes every kind of adjustment in the cache and states to which day each one now reaches. **策略文件** (strategy files) shows the built-in strategies (uploading Python strategies is off by default and needs `TRACKER_ALLOW_CUSTOM_STRATEGIES=1`).

How orders fill: at the opening price of the next bar (one bar is one trading day) after the signal, with 0.05% slippage (every price is assumed to be that much worse for you). A-shares follow T+1: shares bought today can be sold only from the next trading day on. The lot size is 100 shares (on 科创板, the STAR Market of the Shanghai exchange, at least 200 shares and then in steps of 1 share; for Hong Kong 100 shares are assumed, and the result says so). Nothing fills on a day when the price stays locked at the price limit (the furthest an A-share may rise or fall in one day). At most 10% of a bar's volume is used. Stops and targets trigger within a bar. A buy order that does not fill expires after 1 bar; a sell order is retried for at most 20 bars.

Taxes and fees are read by date from `dashboard/backtesting/broker/fee_schedules.json` (stamp duty, transfer fee, Hong Kong trading fee and levies, US SEC fee). The default commission is only an assumption, and you can change it. **Not modeled**: minute data, short selling, margin, options, placing orders, screening many stocks, a table of Hong Kong lot sizes, and the dividend tax that depends on how long you held the shares.

**几种方法一起比** (compare several methods; switch to it inside the quick backtest): compares holding all the time, moving average trend, rebound after a sharp fall and breakout, with their default parameters, over the same period and with the same capital and fees. For one stock it shows the curves and all the figures. For 2 to 6 stocks it is a table in which each cell is the difference from holding all the time; click a cell to open the full backtest. When the dates or sources of the data are not the same, the page only states the differences and does not rank. The results are not saved in the history. The link contains only the settings; after opening it again, press **开始比较** (start the comparison) to compute it once more. Picking the best of several methods is itself a choice made on the same stretch of history; it does not mean that the method will work later.

**参数搜索** (parameter search, the tab of that name on the backtest page): one preset method × several sets of parameters × up to 6 securities, with at most 60 sets of parameters and 240 backtests at a time. The history of each security is cut into two parts: the training period (by default the first 70%) is used to choose the parameters, and the out-of-sample part is used only for checking and takes no part in the choice. Each part starts with the full capital and no position, and every run is a complete backtest. Sets without a trade in the training period are placed last; when no set has a trade, no conclusion is drawn. The results are kept only in memory and must be run again after the backend restarts; to keep a set of parameters, press 完整回测 (full backtest) to run it once, which saves it in the history. 止损止盈（持仓） (stop and target, for a holding) buys only once and cannot be searched.

Where the daily bars come from: Shanghai and Shenzhen stocks, ETFs and A-share indices are requested from Eastmoney first, and from Tencent when Eastmoney refuses; Hong Kong stocks are requested from Eastmoney first, and from Yahoo when Eastmoney refuses (only forward-adjusted, meaning that past prices are restated for later dividends and splits). When Eastmoney drops the connection or does not answer within 8 seconds, requests that have a fallback source ask the fallback first for the next 30 seconds; each further dropped connection doubles this time, up to 10 minutes. As soon as Eastmoney recovers it is used again. Requests without a fallback (such as unadjusted Hong Kong prices) still ask it directly. The source named in a result is the one that actually supplied the data.

Methods that read no indicator, such as holding all the time, get no automatic warm-up (extra bars before the start, used only for indicators), and they do not carry the two caveats 参数是在同一段历史上看出来的 (the parameters were seen on the same stretch of history) and 完整交易太少 (too few completed trades).

When the daily bars in the cache stop before the latest trading day that has closed, they are downloaded again (at most once an hour for the same series; backtests in between rely on the latest check). If the source still does not have that day, the result ends at the last bar there is, and the caveats say up to which day the quotes reach (`data_ends_early`).

Demo mode can backtest only the codes in the demo holdings. It uses fictional prices made by the program, does not compare with an index, and does not save the result in the history.

The known limitations are listed [here](LIMITATIONS.md#backtest).

## Assistant

Click **助手** (assistant) in the header to open the chat panel (on a phone it is in the bottom bar). The assistant is optional: everything else works without a model.

- Setting it up: the AI 助手 (AI assistant) step of the setup wizard, or 设置 › 模型 (settings › models). It supports DeepSeek, OpenAI, Anthropic and OpenAI-compatible endpoints (such as Ollama or vLLM on your own machine).
- What it can read: the valuation on 今日 (Today) (with quote times and states), quotes, the watchlist, alert rules, trade plans, briefs, confirmed trades, research notes, daily bars, technical indicators, and news and announcements about single stocks. Market breadth (how many stocks rise and how many fall), sectors and the news flashes of 财联社 (CLS, a Chinese financial news service) are off by default (`TRACKER_AGENT_BREADTH=1` and `TRACKER_AGENT_CLS_FLASH=1` turn them on).
- It can only propose: ledger entries, alerts, plans, additions to the watchlist and lessons are all previews that wait for your confirmation (the amounts and quantities it gives are read as the exact decimal numbers written; a number with a floating-point error is refused). They appear under **待确认** (pending) in the header and in the chat; press **核对方案** (review the proposal) to look at one. Before it proposes an opening balance it must first get the contributed capital (累计净投入) of every account from you; otherwise no proposal is made.

  Lessons and changes to your trading profile that it draws from a conversation become proposals waiting for confirmation under 设置 › 交易偏好 (settings › trading preferences). A lesson you have discarded is not proposed again, and a sector you say you do not like (such as banks in 我不喜欢银行股，只喜欢科技股, "I don't like bank stocks, I only like tech stocks") is not recorded as one you prefer. Sectors are recognized by the form of the sentence, which can go wrong, so read the proposal through before you confirm it.
- Text returned by news and quote sources (including the reason why a price could not be fetched), and the names and notes you saved yourself, are all handed to the model as untrusted data. A number that is in the answer but not in the data of this turn (what was fetched for this answer) gets a footnote. The footnote checks only by the kind of unit: for a percentage in the answer it only looks at whether it appeared in some percentage field of this turn's data, not at whether it belongs to the figure in question (for example, a weight of 100% can keep "up 100%" from getting a footnote). Amounts and share counts are likewise checked only as amounts and as quantities. Rely on the numbers on the pages.

  A current price of 0 is also recognized by the form of the sentence: 现价 0.00 元 (current price 0.00 yuan) gets a footnote, while an invented 0 written like 现价为人民币0.00元 (the current price is RMB 0.00) or 当前价约为0.00元 (the current price is about 0.00 yuan) may not. When one data source of the older quote tools has no price (before the open, or for a suspended stock), the next source is asked; when none has one, the tool says it is unavailable and does not treat it as 0 or −100%. The previous close is kept from the first source that gave one.
- You can paste or drag in a screenshot for it to look at. The holdings it recognizes are only shown in the chat and are **not booked**. A cost price is taken only when the picture states it clearly; otherwise it is left empty. To book something, use 记一笔 (record an entry) or import a file.
- The questions you send, today's data, the results of its tools and your pictures are sent to the model provider you configured. Its answers are for reference only and are not investment advice.

## Settings

Address `/settings/<section>`. The sections of 设置 (settings) are:

| Section | What it holds |
|---|---|
| 账户与费率 (accounts and fees) | The fee rates of each account. 记一笔 (record an entry) uses them to prefill an estimated fee; the real fee is the one on your broker's trade confirmation |
| 模型 (models) | The model used by the chat assistant, and the model connections of the research lab. Research mode (`make lab`) does not start the chat assistant, so the chat model cannot be saved here in that mode, and the page says why |
| 数据与行情 (data and quotes) | The state of the quote sources, the cached daily bars (the prices of each trading day), and which years the trading calendar covers |
| 自动化与通知 (automation and notifications) | The alert monitor, the daily routines (their status, their next run, and the button **立即运行** (run now)) and the notification channels. The switches and times are read from environment variables when the backend starts; they are not saved on this page |
| 交易偏好 (trading preferences) | Your trading profile, emotional triggers and trading lessons, and the changes proposed by the assistant that wait for your confirmation. You can also clear the assistant's memory here (清空助手记忆). Deleting a lesson deletes only the one shown on the page: if another browser tab has already changed the list, the deletion is refused and the list is read again. Lessons have no page of their own; they are here |
| 备份与导出 (backup and export) | Download backups of the ledger and of the desk data, and export the entries |
| 关于与帮助 (about and help) | The version, the running mode, the language (跟随浏览器 the browser's language / 中文 / English; saved only in this browser), the appearance (跟随系统 follow the system / 浅色 light / 深色 dark; it follows the system by default and is saved only in this browser), 重新运行设置向导 (run the setup wizard again), the keyboard shortcuts and links to the documentation |

Keyboard shortcuts: `N` records an entry, `Ctrl K` / `⌘K` or `/` searches for a code or a name, `?` lists the shortcuts, `Esc` closes a dialog, a side panel or the assistant.

The web app reads the backend's running mode again every minute, and also when the backend comes back after an interruption. When the backend has been restarted in demo mode or in normal mode, the notice at the top and the buttons that write something change to match. You do not need to reload the page.

## Backup and restore

设置 › 备份与导出 (settings › backup and export) has two download buttons: **下载账本备份** (download the ledger backup) gives you `ledger-backup.sqlite3`, and **下载桌面数据备份** (download the desk data backup) gives you `desk-backup.sqlite3`. Both are consistent copies made while the backend is running. They correspond to two files in the data directory:

- **Ledger** (`ledger.sqlite3`): all confirmed entries (opening balances, buys and sells, dividends, deposits and withdrawals, currency exchanges, splits and reversals); the ledger proposals not confirmed yet, whether from 记一笔 (record an entry), from an import or from the assistant; and the research notes.
- **Desk data** (`desk.sqlite3`): the price alert rules and the record of alerts that fired; the trade plans and their links to trades; the watchlist; the assistant's proposals (including the lessons and profile changes you discarded); the pre-market and post-market briefs and the run history of the daily routines; the import records, the column mappings and the code aliases; the fee rates of each account; the notifications inside the app; and whether the setup wizard has been completed.

**Not in these two backups**: the assistant's memory (`dashboard/data/memory.json`), the model settings and API keys (`config.json`, `.env`), the experiments of the research lab, the backtest history and the cached daily bars, and the old holdings files and the close snapshots (the JSON and CSV files in the data directory). Back these up separately if you need them. **导出流水（JSON）** (export the entries) makes a JSON file that is convenient to read but cannot be used to restore.

The two backups are two separate downloads, and each holds what was there at the moment you downloaded it. If you record a trade between the two downloads, they will not match. While you make a backup, record nothing, and download both files one directly after the other.

To restore (the page puts it this way: stop the backend first, then replace the files of the same name in the data directory with the backups, then start it):

1. Close every open page of the app. Then stop the backend (`make stop`; with Docker, `docker compose stop backend`) and every scheduled job that writes to the data directory.
2. Find the data directory (`PORTFOLIO_DIR`, by default `engine/portfolio`; with Docker it is the same `engine/portfolio`, mounted into the container). Move the existing `ledger.sqlite3` and `desk.sqlite3`, and the files of the same names with `-wal` and `-shm` at the end, out of it to another place.
3. Optional: check each backup with SQLite's `PRAGMA integrity_check`. The result must be `ok`.
4. Rename `ledger-backup.sqlite3` to `ledger.sqlite3` and `desk-backup.sqlite3` to `desk.sqlite3`, and put them in the data directory.
5. Start the backend, open the web app again, and check the account balances, the number of entries, the alerts, the plans and the research notes.

You can also restore only one of the two files. But when the two files come from different times, the import records and the links between plans and trades may not match, so it is best to restore them as a pair.

Why you must close the pages first: if a page is open during the restore, new notifications may reuse numbers from before the restore, and opening an old notification then marks new alerts as read too. Also, a proposal that you confirmed after the backup was made shows 已确认 (confirmed) when you confirm it again after the restore, but it does not take effect again. Make such a change directly in the settings.

## Upgrading from v3.2

1. Back up first. In 3.2, press **备份** (backup) on the ledger page (3.2 has no desk data file yet). Or stop the backend and copy `ledger.sqlite3` and `desk.sqlite3` (if there is one) from the data directory (by default `engine/portfolio`) to a safe place. If you still use the old holdings files, back up the whole data directory. For how to restore, see [Backup and restore](#backup-and-restore).
2. After updating the code, run `make setup` (the Python and Node dependencies have changed).
3. The databases are upgraded automatically. `desk.sqlite3` is created on the first write; if it already exists, it is upgraded when the backend starts (except in demo mode). `ledger.sqlite3` gains one table on the first write. The backtest history `backtest_history.db` gains its new columns on the first write (opened read-only, a file from an older version is read as it is, so a read-only copy can be read too). An existing cache of daily bars, `backtesting.db`, gains its new tables when it is opened. Reading alone (opening a page, or the assistant reading data) creates no file and does not change the ledger or the desk data.
4. After starting, open `/setup`. If there is no ledger yet, choose **迁移旧版持仓** (migrate the old holdings) or **导入券商文件** (import a broker file) to create the opening balance. If there is already a ledger, check the fees, quotes, alerts and daily routines here.
5. Once the ledger is in use, the old 持仓 (holdings) page, `POST /api/settings/cash` and the holdings endpoints of `/api/portfolio` return 409 (an HTTP error code); a later version will remove them. Old links redirect: `/portfolio` → `/ledger`, `/memory` → `/settings/preferences`, `/help` → `/settings/about`, `/dashboard` → `/`.
6. The technical indicators RSI, ATR, ADX and MFI now follow their standard definitions, so old backtest results that used them will differ. A backtest saved by v3.2 has no run manifest (the record of the settings needed to run it again). When you open it, it is marked 旧版本记录 (record from an older version) and the missing parts show 不可用 (unavailable). You can export it but not run it again; the message is 这条记录是旧版本保存的，缺少复现所需的设置（运行清单），无法重跑 (this record was saved by an older version and lacks the settings needed to reproduce it, the run manifest, so it cannot be run again).
7. Alert rules that repeat each other (such as `HKG:700` and `HKG:00700` with the same threshold) are merged at the first write after the upgrade: the oldest one is kept, the others are disabled with the reason stated, and one notification is sent. A repeated rule disabled this way does not stop you from disabling or editing the one that was kept, and you can still change its own note. But you cannot enable it again while the kept one exists.
8. An import preview that was not confirmed before the upgrade (including one made by the CSV import of 3.2) is refused once when you confirm it, and withdrawn. Import the same file again. A proposal for B shares (shares listed in Shanghai or Shenzhen but traded in US or Hong Kong dollars) made before the upgrade is refused when you confirm it; just discard it.
9. If you used `portfolio_scheduler.py` or cron to make the daily snapshot, you can stop it. If you keep it, the snapshot of a day is still not made twice.

## What the messages on a page mean

| Message | Meaning | What to do |
|---|---|---|
| 不可用 (unavailable) | No usable price, exchange rate or data could be fetched. The figure and every total that contains it are not shown (they are never counted as 0) | Hover over it to see the reason. Press **刷新** (refresh) a little later, or check your network and proxy |
| 估算 (estimated) | The figure was calculated with a price or exchange rate that is not verified (such as a stale price, the previous close, a price without an exchange time, a stale exchange rate, a close in a year without a holiday table, or a US close that is not final yet) | You can use the figure as a guide, but it is not verified. It returns to normal by itself once quotes recover |
| 已过期 hh:mm (stale) | During trading hours the price has not been updated for more than 20 minutes, or the price received after the close is not the closing price | Usually the data source is late or interrupted; wait or refresh |
| 延迟 (delayed) | The price is 1–20 minutes behind the exchange's time (Yahoo's Hong Kong quotes, for example, are about 15 minutes late) | It is still used as a verified price |
| 收盘价 hh:mm (close) | The closing price of the last trading day | Nothing to do. In a year without a holiday table it is marked as estimated. For 30 minutes after the US close the hover text says 收盘价尚未最终确定 (the closing price is not final yet) and it is marked as estimated too; after that it becomes the verified close by itself |
| A dotted line under a figure | The figure was rounded for display | Click it to see the full value. Booking and calculations always use the full value |
| ≈ before a figure | The figure was converted at an exchange rate, or estimated | For reference; it is not a booked amount |
| 等待中 (waiting) | The close snapshot is waiting for the closing price to be final. Examples: 等待港股收盘价确定，16:10 后记入 (waiting for the Hong Kong close to be final, booked after 16:10) and ……最晚 16:28 记入 (… booked by 16:28 at the latest). The times are Beijing time | Nothing to do; the snapshot is made automatically when the time comes. This is not a failure. To check again at once, run it by hand with **立即运行** (run now) under 设置 › 自动化与通知 (settings › automation and notifications) |
| 含估算 (contains estimates) | The snapshot of this day used estimated prices or exchange rates, or the old holdings files | Check the day before you use it in a review; it is not made again automatically |
| 旧版本记录 (record from an older version) | A backtest result saved by v3.2.1 or earlier, with only the parts that were saved then | You can only view and export it, not run it again |
| 期末估值（未卖出） (valued at the end, not sold) | A position not yet sold when the backtest ended, valued at the last close | See 期末仍持有 (still held at the end) in the backtest result; it does not count as a completed trade |
| 未核对 (not checked) | In the reconciliation of an import, some rows that would affect this balance are not counted yet | First deal with the rows marked 需处理 (needs review) or tick the rows concerned, then look at the reconciliation |
| 午间价 (noon price) | The last price before the midday break | Nothing to do; it counts as verified, and is updated after the afternoon open |
| 昨收价 (previous close) | There has been no trade yet today (before the open, or the stock is suspended), so the previous close is used | Nothing to do. Price alerts are not checked in this case |
| 时间未知 (time unknown) | The data source gave a price but no usable exchange time | It is shown as estimated, and alerts do not use it |
| 交易日历未核实（按工作日推算） (trading calendar not verified, worked out from weekdays) | The exchange's holiday table for this year is not included yet, so trading days are judged from weekdays only | A holiday may be taken for a trading day; wait for a new version that includes the table |
| 暂停检查 (checking paused) | The alert monitor is not checking this rule for now (the price is stale or unavailable, there has been no trade yet, or the weight is only an estimate). The reason and the start time are written after it | It continues by itself once quotes recover |
| 休市，不检查 (market closed, not checked) | The rule's market is not in continuous trading (the regular session, without the midday break and the short call auctions around the open and the close) | Nothing to do |
| 预览已过期 (the preview has expired) | The ledger has changed since this preview, or a manual preview is more than 2 hours old | Press 返回修改 (back to edit) and preview again |
| 需处理 (needs review) | This row of the import lacks information needed to book it, or the information cannot be determined | Open the row and correct it as the message says, or choose 设为跳过 (set to skip) |
| 可能重复 (possible duplicate) | The ledger already has a similar entry | Tick it only after you have made sure that it is not the same one |
| 预设未经你的券商文件验证 (preset not verified with your broker's files) | The import format was written from published column names and has not been verified with a file from your broker | Check every column in the step 核对列 (check the columns) |
| 今日快照 不会自动生成 (today's snapshot will not be made automatically) | The background scheduler is not running (in demo mode, for example) | Start the backend in normal mode |
| 连接中断 (connection lost) / 数据未更新 (data not updated) | The web page has received no data from the backend for a while and is showing old data | Check whether the backend is running, and press **重试** (retry) |
| 演示模式 · 数据为虚构，只读 (demo mode, fictional data, read-only) | You are using the demo data | Start the app with your own data: `make start` |

## Questions and answers

**The web page shows 连接中断 (connection lost) or stays blank.** The backend is not running or failed to start. Look at the output in the terminal where you ran `make start`. `Backend dependencies are missing. Run make setup first.` means that the dependencies are not installed yet. If a port is already in use, choose another `BACKEND_PORT` / `FRONTEND_PORT`. `Backend did not become ready within 30 seconds (BACKEND_START_TIMEOUT).` means that the backend did not answer within 30 seconds, which is common on a slow or busy machine: give it more time with `BACKEND_START_TIMEOUT=120 make start` (1 to 3600 seconds). With Docker, when `docker compose up` reports the backend as `unhealthy`, write `BACKEND_START_TIMEOUT=120` in the `.env` file at the repository root; failed health checks are not counted during that time.

**The API returns `400 Invalid host header`, or you can view but not save (403).** You opened the app under a name or IP address other than `localhost`. Add it to `TRACKER_ALLOWED_HOSTS` and restart the backend, but read the [security notes](SECURITY.md) first.

**The 今日 (Today) page shows 还没有已确认的持仓 (no confirmed holdings yet).** The ledger has no opening balance yet. Open `/setup`, or import a holdings file under 账本 › 导入 (ledger › import), or use 期初余额 (opening balance) in 记一笔 (record an entry).

**All quotes are 不可用 (unavailable).** None could be fetched from Eastmoney, Tencent or Yahoo. Check your network. If you need a proxy, set `TRACKER_EASTMONEY_PROXY=1` and `TRACKER_TENCENT_PROXY=1` (these use the proxy set in the environment) or `TRACKER_YAHOO_PROXY`, and restart the backend. 设置 › 数据与行情 (settings › data and quotes) shows the state of each quote source.

**An alert did not fire.** First look at the 监控 (monitor) line on the 提醒 (alerts) page: is the backend running, and does the line say 待命 (standing by) or 已关闭 (switched off)? Then see whether the state of the rule is 暂停检查 (checking paused) or 休市，不检查 (market closed, not checked). Alerts are checked only during continuous trading and only with prices that can be trusted.

**今日快照 (today's snapshot) shows 不可用 (unavailable).** Read the hover text for the reason: the Docker image of the backend does not contain the snapshot engine (run the manual command on the host, see [Automatic snapshot after the close](#automatic-snapshot-after-the-close)); the data directory has no `config.json` (run `make setup`); or no holdings were in force on that day.

**今日快照 (today's snapshot) shows 失败 (failed).** Most often the price of one of the holdings could not be fetched (it is never counted as 0). Once quotes recover, press **立即运行** (run now) under 设置 › 自动化与通知 (settings › automation and notifications).

**记一笔 (record an entry) says that B shares are not supported.** The ledger records Shanghai and Shenzhen securities in CNY. B shares trade in US or Hong Kong dollars and are not supported for now.

**When you press 确认入账 (confirm), the message is 这份入账预览已作废 (this booking preview is void).** The import was edited, deleted or expired after the preview was created, or the ledger has changed. Go back to the import page and press **生成入账预览** (create the booking preview) again.

**The API returns 系统正忙，暂时无法处理。请稍后重试。 (the system is busy and cannot handle this now, please try again later).** Another write (such as the alert monitor or a daily routine) is holding the database lock. Try again a little later.

**The start-up log has a line `SQLite 3.51.1 can deadlock when threads open and close one database file; …` (or 3.51.0).** SQLite 3.51.0 and 3.51.1 (conda's Python 3.11 came with 3.51.1 in early 2026) have a deadlock that was fixed in 3.51.2: when several threads of one process open and close the same database file at the same time, they wait for each other and none of them returns. On these two versions the program automatically opens and closes databases one at a time (`dashboard/core/sqlite_guard.py`) and writes this line in the backend's start-up log. Other versions are not affected and do not show the line. Upgrading SQLite is recommended (for example `conda update sqlite`). To see your current version, run `python3 -c 'import sqlite3; print(sqlite3.sqlite_version)'`.

**An old API endpoint returns 账本已启用：现金请在交易账本中记录（入金、出金、换汇），这里的旧版现金设置已停用。 (the ledger is in use: record cash in the ledger, as a deposit, withdrawal or currency exchange; the old cash setting here is disabled).** Once the ledger is in use, the old cash and holdings endpoints are disabled. Use 记一笔 (record an entry).

**Buttons do not work in demo mode.** The demo data is read-only (the API returns `Demo mode is read-only`). Run `make start` to use your own data.

**An import says 文件超过 5 MB。请缩短导出的日期范围后再试。 (the file is larger than 5 MB; shorten the date range of the export and try again).** Export several shorter date ranges and import them one by one. Rows that repeat show 已导入 (already imported).

**pip fails to install, or cannot find a package.** pip may be pointing to an internal mirror. You can tell it to use PyPI: `python3 -m pip install -r dashboard/requirements.lock -i https://pypi.org/simple/`.

---

*Portfolio Daily Tracker — MIT License — https://github.com/Stepuuu/portfolio-daily-tracker*
