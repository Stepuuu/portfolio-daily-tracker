<div align="center">

# 投资组合日报追踪器 Portfolio Daily Tracker

### 你的买卖，是帮了忙，还是添了乱？

A 股、港股、美股记在一本账里，放在你自己的电脑上，自己复盘。<br>
一个人用，不登录券商，不下单。界面有中文和英文。

[![Checks](https://github.com/Stepuuu/portfolio-daily-tracker/actions/workflows/checks.yml/badge.svg)](https://github.com/Stepuuu/portfolio-daily-tracker/actions/workflows/checks.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

[English](README.md) · 中文 · [完整使用指南](docs/FULL_GUIDE_CN.md) · [更新记录](CHANGELOG.md) · [后续计划](docs/ROADMAP.md)

</div>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/hero-dark.webp">
  <img src="docs/images/hero.webp" alt="前面是今日页，后面是和指数对比的收益走势，右边是手机上的同一个应用，全部是虚构数据">
</picture>

*图里的账户、股票、价格和指数走势都是虚构的。*

几个账户、三个市场、三种货币，今年到底赚没赚？把成交记进来，或者导入券商的文件，它按公开行情把所有账户折成人民币，再陪你回头看看自己的每一个决定。

有三件事它比较较真：

- **拿你和「一直不动」比。** 每只股票上，你的买卖多赚了多少、少赚了多少，和股数一直不动相比。
- **没核实的就说没核实。** 每个价格都标着来源和时间。用了未经核实的价格，数字会标「估算」；算不出来的写「不可用」，不会写成 0。
- **你不确认，就不入账。** 先看现金、股数和成本的前后变化，再决定。每一笔以后都能冲销。

## 两条命令，先逛一圈

需要 Linux 或 macOS、Python 3.10+、Node.js 22.12+ 和 Bash 4.3+（macOS 自带的版本较旧，请先运行 `brew install bash`）。Windows 请用 WSL。先取代码：

```bash
git clone https://github.com/Stepuuu/portfolio-daily-tracker.git
cd portfolio-daily-tracker
python3 -m venv .venv && source .venv/bin/activate
```

然后：

```bash
make setup     # 大约一分钟，看网速
make tour      # 大约十秒后可以打开
```

打开 http://localhost:3000，先点这三处：**收益与回撤**、**交易复盘**，再点开持仓里的任意一只股票。

你看到的就是本页多数图片里的那位虚构投资者，数据做到昨天为止，所以数字每天会有些不同。不用注册，不用 API Key。演示是只读的，不会碰你自己的数据；记账、导入和提醒要换成自己的数据才能用。看完按 `Ctrl C` 停止。

还不想装？先看 26 秒：

![六个场景的演示：今日、和指数对比的收益、带自己买卖点的 K 线、交易复盘、几种规则的对比、手机](docs/images/tour-cn.gif)

## 它能回答的问题

### 我自己的买卖，是帮忙还是添乱？

**交易复盘**把实际结果和「股数一直不动」放在一起。图里的买卖让股票部分少亏了 21.42 万（含估算），下面每一条是一只股票的影响。不好比的不硬比：没法可靠比较的股票不算进去，并写明原因。

![交易复盘：买卖的影响合计，以及每只股票的影响](docs/images/trades.png)

### 今年赚了没有？跑赢指数了吗？

**收益与回撤**：图里这个组合今年亏了 15.12 万，仍领先同期指数 7.72 个百分点。收益率已经去掉转入转出的影响。页面上还有最深跌过多少、每个月怎么样、盈亏来自哪几只持仓。收益按程序每天保存的收盘数据计算，所以从你开始用的那天算起。

![收益与回撤：收益率和指数的走势、回撤、每只持仓的盈亏来源](docs/images/performance.png)

### 这只股票，我买在哪、卖在哪？

每只股票有自己的一页。K 线上标着你的买入（▲）、卖出（▼）和持仓成本，下面是持仓、计划、提醒、回测和笔记。新写的笔记不会盖掉旧的，当时怎么想的还在那里。

![个股页：带自己买卖点和成本线的 K 线](docs/images/stock.png)

### 今天要看什么？

A 股交易日 08:45 有盘前简报：每只持仓离止损和目标还有多远，哪些计划到期该复查。15:45 有盘后简报，拿当天的成交对照计划。图里这位就被点了两次名：计划 58–61 元买，实际买在 62 元；计划 1200 股，买完有 1300 股。

<img src="docs/images/brief-check.png" width="520" alt="盘后简报的一部分：一笔买入高于计划的入场区间，买完的股数也超过计划">

### 要是当时按一条规则来呢？

把三种简单规则（均线趋势、超跌反弹、突破）用在最多六只股票上，和一直拿着比。图里 18 格只有 7 格跑赢，页面自己也写着：方法比得越多，越容易碰巧有一种看着好。A 股的 T+1、每手股数、涨跌停、分红和税费都算在内。每一次回测还写明查过什么、没查过什么。它讲的是一段过去，不能当预测。

<img src="docs/images/compare.png" width="560" alt="三种规则用在六只虚构股票上：各自的收益，和比每天同样仓位多赚的百分点；18 格里 7 格的收益比一直持有高">

<details>
<summary><b>每个页面里有什么</b></summary>

| 页面 | 内容 |
|---|---|
| 今日 | 总资产、今日盈亏、各币种现金、融资负债、占比、主要涨跌、需要处理的事 |
| 收益与回撤 | 对比沪深300、恒生指数或标普500；每月收益率；按持仓、账户或市场看盈亏来源 |
| 行情 | 指数卡片、自选（最多 200 只），`Ctrl K` 按代码或名称搜索 |
| [财务报表](docs/FULL_GUIDE_CN.md#财务报表) | 从持仓选公司，看利润表、资产负债表和现金流量表，按相同报告期对比两家公司 |
| 提醒 | 止损、目标价、涨跌幅、仓位上限，后端运行时检查（[截图](docs/images/alerts.png)） |
| 账本 | 记一笔、流水、持仓与成本、导入 |
| 计划与复盘 | 今日简报、交易计划、带复查日的笔记 |
| 回测 | 一条规则在一只股票上细看，结果做八项检查（[截图](docs/images/backtest-result.png)）；[几只股票一起测](docs/FULL_GUIDE_CN.md#几只股票放在一个账户里)，自定义多因子排名、仓位上限或 Python 组合策略；自己拼规则或写 Python；看存着的 K 线和分红；几种规则一起比；搜索参数，再用搜索时没见过的数据检验 |
| 交易复盘 | 自己的买卖，和股数一直不动相比 |
| [持仓研判](docs/FULL_GUIDE_CN.md#持仓研判) | 按账户和持仓整理公开资料，或让多个 Agent 从行业、宏观、政策三个角度核对证据和反例 |
| [逐笔实验](docs/FULL_GUIDE_CN.md#逐笔实验) | 用合成数据或自备 CSV 训练序列模型，对照线性基线，看扣除价差和费用后的模拟结果 |
| 工作台 | 在日线数据上做可以重复的实验，手动或交给 Agent，见 [docs/RESEARCH_CN.md](docs/RESEARCH_CN.md) |
| 公司研报 | 只有装了提供研报的[扩展](docs/EXTENSIONS.md#optional-pages)才会出现 |
| 设置 | 账户与费率、对话模型、行情、提醒与例行任务、备份与导出、浅色或深色 |

外观跟随系统的浅色或深色，[手机上也排得下](docs/images/today-mobile.png)。

</details>

## 成交怎么记进来

**记一笔。** 按 `N`，先看现金、股数和成本会怎么变，点「确认入账」才写进账本。费用按你设的费率估算（港股、美股要先填一次费率），也可以改成成交单上的数字。买卖偏离了自己的计划，它会提醒一句，但不拦你，因为账本要记的是实际发生的事。

<img src="docs/images/entry-review.png" width="420" alt="核对入账：现金、数量和成本的前后变化，以及交易计划的提示">

**导入券商文件。** 交割单、资金对账单、持仓都可以，格式支持 CSV、TXT、XLS、XLSX。看不准的行留给你处理；同一个文件导两次不会重复入账；文件里有余额时，会和账本对账。同花顺、东方财富、通达信的格式有预设，但它们是按公开的列名写的，没有用真实的券商文件验证过，请核对每一列，认错了可以自己改。其他券商可以用本系统的 CSV 模板。见 [docs/IMPORT.md](docs/IMPORT.md)。

<details>
<summary>看一份虚构交割单的导入预览</summary>

![导入预览：每一行的状态，以及和文件里余额的对账结果](docs/images/import-preview.png)

</details>

## 先说清楚：它不做什么

- **不登录券商，不下单。** 它不会问你要券商密码。
- **不给投资建议。** 它只报告数字和你自己定的规则，不告诉你买什么。
- **不保证行情实时。** 行情来自公开接口（东方财富、腾讯、雅虎），可能延迟或中断。取行情时会把你持有和关注的代码发给它们，不会发股数和金额。[过时的价格不会显示成实时](docs/LIMITATIONS_CN.md#价格标签的含义)。
- **不给多人用。** 它没有登录功能，能连上端口的人就能看、能改你的账。请只放在自己的电脑上；要用手机或另一台电脑打开，请先读 [SECURITY.md](SECURITY.md)。
- **不是什么都支持。** 现金只能是人民币、港币或美元，合计按人民币算。北交所和 B 股不支持；港股通的成交不能用「记一笔」，要从券商文件导入。其他的写在[已知限制](docs/LIMITATIONS_CN.md)里。

## 换成你自己的数据

```bash
source .venv/bin/activate   # 每次新开终端都要先运行
make start                  # 本机运行，先完成 make setup
```

或者用 Docker，不需要安装 Python 和 Node：

```bash
docker compose up -d
```

打开 http://localhost:3000，设置向导会帮你建立账户和期初余额：从零开始、导入券商文件，或者迁移 3.2 版的持仓。每一步都能跳过，以后再做，不需要手动编辑任何文件。

之后让后端开着，一个交易日是这样的（北京时间）。当天开晚了会补做当天的，没开的那天不会补。

| 时间 | 发生什么 |
|---|---|
| 08:45 | 盘前简报准备好了 |
| 盘中 | 今日页跟着行情走，提醒出现在铃铛里 |
| 成交之后 | 按 `N` 记一笔，或者收盘后、周末导入券商文件 |
| 15:40 | 保存当天的收盘数据和日报；持有港股时在 16:10 或稍后。美股按前一晚纽约的收盘价算 |
| 15:45 | 盘后简报把已经记下的当天成交和计划对照 |

- **用 Docker 时，收盘数据不会自动保存**，而收益要靠它计算。需要在宿主机上运行一条命令（宿主机要有 Python），见[完整使用指南](docs/FULL_GUIDE_CN.md#收盘后自动快照)。
- 后端启动慢时，多等一会儿：`BACKEND_START_TIMEOUT=120 make start`。
- 后端在 127.0.0.1:8000，网页在 127.0.0.1:3000。端口、行情源、代理等设置见 [docs/CONFIGURATION_CN.md](docs/CONFIGURATION_CN.md)。
- `make demo` 是一个更小的演示，同样只读，可以看到交易计划、提醒和一个等待确认的提案。`make lab` 只启动研究页面。

## 助手：只提方案，你来拍板

记账、看财报、整理资料和回测都可以不用模型。想用的话，可以接 DeepSeek、OpenAI、Anthropic 或任何 OpenAI 兼容接口，包括本机的。

- **它能读**你的估值、成交、计划、提醒、笔记、历史价格、新闻、已保存的财报和最近的持仓研判。
- **它只能提方案。** 记账、提醒、计划和教训都是预览，由你确认或放弃。
- 新闻和笔记会作为「不可信数据」交给模型。回答里有、但它的数据里没有的数字，会附上脚注。
- 你的问题、组合数字和你添加的图片，会发送给你选择的模型服务商。

## 数据与备份

数据就是你电脑上的一些文件。在 设置 › 备份与导出 里先点「下载账本备份」，再点「下载桌面数据备份」，中间不要记账。它们包含下表的前两个文件，其他的要保留请自己复制。[怎样恢复](docs/FULL_GUIDE_CN.md#备份与恢复) · [从 4.0 升级](CHANGELOG.md#upgrading-from-40) · [从 3.2 升级](docs/FULL_GUIDE_CN.md#从-v32-升级)

| 位置 | 内容 |
|---|---|
| `engine/portfolio/ledger.sqlite3` | 全部已确认的流水，以及研究笔记 |
| `engine/portfolio/desk.sqlite3` | 提醒、计划、自选、简报、导入记录、费率、持仓研判和定时设置 |
| `engine/portfolio/microstructure.sqlite3` | 逐笔数据和训练模型 |
| `engine/portfolio/snapshots/`、`history.csv` | 每天的收盘数据 |
| `engine/reports/` | 每天的日报 |
| `dashboard/data/` | 助手的记忆和对话、回测和研究数据 |
| `dashboard/config.json`、`.env` | 模型设置和 API Key |

用 Docker 时，`dashboard/data/` 和模型设置保存在名为 `dashboard-data` 的卷里。

## 文档

| | |
|---|---|
| [完整使用指南](docs/FULL_GUIDE_CN.md) | 每个页面怎么用 |
| [配置](docs/CONFIGURATION_CN.md) · [已知限制](docs/LIMITATIONS_CN.md) | 可以设置什么，哪些不支持或需要手动 |
| [账本](docs/LEDGER.md) · [导入](docs/IMPORT.md) · [记账口径](docs/ACCOUNTING.md) | 怎样入账，数字怎样计算（英文） |
| [提醒与例行任务](docs/ALERTS_AND_ROUTINES.md) · [安全](docs/SECURITY.md) | 哪些会自动运行，哪些受到保护（英文） |
| [研究工作台](docs/RESEARCH_CN.md) · [飞书工作台](docs/FEISHU_WORKBENCH.md) | 做实验；在飞书私聊里用卡片 |
| [架构](docs/ARCHITECTURE.md) · [扩展](docs/EXTENSIONS.md) | 代码怎样组织，怎样加自己的部分（英文） |

## 开发

```bash
make setup-dev                              # pytest 和浏览器驱动
make test                                   # Python 测试，不联网
(cd dashboard/frontend && npm run build)    # 类型检查和构建
```

CI 运行的全部检查列在 [CONTRIBUTING.md](CONTRIBUTING.md)。欢迎提交 Issue 和 PR，中英文都可以，请只使用虚构数据；安全问题的报告方式见 [SECURITY.md](SECURITY.md#reporting-a-vulnerability)。

## 许可证与引用

[MIT](LICENSE)

<details>
<summary>BibTeX</summary>

```bibtex
@misc{portfolio-daily-tracker,
  author = {Stepuuu}, title = {Portfolio Daily Tracker}, year = {2026}, publisher = {GitHub},
  howpublished = {\url{https://github.com/Stepuuu/portfolio-daily-tracker}},
}
```

</details>
