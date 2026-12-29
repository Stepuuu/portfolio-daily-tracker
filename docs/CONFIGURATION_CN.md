# 配置

[English](CONFIGURATION.md) · 中文

没有必填项。设置向导（`/setup`）负责保存对话模型和各账户的费率。其余都是环境变量，全部列在这里，修改后重启后端。

## 在哪里设置

| 运行方式 | 变量写在哪里 |
|---|---|
| `make start`、`make backend`、`make tour`、`make demo`、`make lab` | 命令行，如 `TRACKER_CLOSE_SNAPSHOT=0 make start`；或仓库根目录下名为 `.env` 的文件 |
| Docker Compose | `docker-compose.yml` 里 `backend` 服务的 `environment`。默认只从 `.env` 传入 `TRACKER_ALLOWED_HOSTS`、`OPENAI_API_KEY` 和 `ANTHROPIC_API_KEY` |
| `make snapshot`、`engine/scripts/` 里的脚本、`scripts/research.py` | 只能写在命令行 |
| 飞书伴随服务 | 启动它的命令行，以及它自己的 `config.json`（[FEISHU_WORKBENCH.md](FEISHU_WORKBENCH.md)） |

**会读取 `.env` 的**：后端（启动时），以及 Docker Compose（用于 `docker-compose.yml` 里引用的值）。
命令行里已经设置的变量优先于文件。

**不会读取的**：

- `start.sh`。它自己用的变量（`BACKEND_HOST`、`BACKEND_PORT`、`FRONTEND_HOST`、`FRONTEND_PORT`、`PYTHON`、
  `BACKEND_START_TIMEOUT`）必须写在命令行。
- 你自己运行的引擎脚本。`PORTFOLIO_DIR` 只写在 `.env` 里时，`make snapshot` 用的仍是 `engine/portfolio`。
  由后端启动的收盘快照会得到后端的变量。
- `make setup`、`make test` 和演示数据的生成。它们也总是用 `python3`，不看 `PYTHON`。

`.env.example` 只是模板，不复制也可以。

## 数据与模式

| 变量 | 默认值 | 作用 |
|---|---|---|
| `PORTFOLIO_DIR` | `engine/portfolio`（Docker 中为 `/app/portfolio`） | 账本、桌面数据、快照和旧版持仓文件 |
| `TRACKER_REPORTS_DIR` | `engine/reports` | 每日 Markdown 日报（`portfolio-YYYYMMDD.md`）。请写绝对路径；放在 `PORTFOLIO_DIR` 里就会随数据一起备份 |
| `TRACKER_CONFIG_FILE` | `dashboard/` 下的 `config.json`（Docker 中为 `dashboard-data` 卷里的 `/app/data/config.json`） | 设置向导保存的模型设置和密钥 |
| `TRACKER_BACKTEST_DIR` | `dashboard/data` | 回测用的：存着的行情、记录，和你的策略的各个版本 |
| `TRACKER_LAB_DIR` | `dashboard/data/lab` | 研究工作台的数据 |
| `TRACKER_DEMO_MODE` | 关 | `1`：虚构数据、只读。`make tour` 和 `make demo` 会设置 |
| `TRACKER_LAB_ONLY` | 关 | `1`：只有研究和设置。`make lab` 会设置 |
| `QR_PORTFOLIO_DIR` | 无 | 旧名称，没有设置 `PORTFOLIO_DIR` 时由后端和飞书伴随服务使用；引擎脚本不看它 |

## 访问与启动

| 变量 | 默认值 | 作用 |
|---|---|---|
| `TRACKER_ALLOWED_HOSTS` | `localhost`、`127.0.0.1`、`[::1]`、`backend` | API 额外接受的主机名，也决定哪些地址的页面可以保存改动，用逗号分隔。用 `localhost` 以外的地址打开时需要设置。请先读 [SECURITY.md](../SECURITY.md) |
| `BACKEND_HOST`、`BACKEND_PORT` | `127.0.0.1`、`8000` | 后端地址。Compose 只用端口 |
| `FRONTEND_HOST`、`FRONTEND_PORT` | `127.0.0.1`、`3000` | 网页地址。Compose 只用端口 |
| `PYTHON` | `python3` | `start.sh` 和引擎的 shell 脚本使用的解释器 |
| `BACKEND_START_TIMEOUT` | `start.sh` 为 `30`，Compose 没有 | 后端启动最多可用的秒数，1 到 3600。`start.sh` 超过它就放弃；Compose 在这段时间内不计失败的健康检查，并且会从 `.env` 读取它 |

## 行情

默认先问东方财富，再问腾讯，最后问雅虎；前一个取不到的价格才问下一个。

| 变量 | 默认值 | 作用 |
|---|---|---|
| `TRACKER_QUOTE_SOURCE` | 三个都用 | `eastmoney`、`tencent` 或 `yahoo`：只用这一个。腾讯没有汇率，选 `tencent` 时汇率仍先问雅虎、再问东方财富。`fake`：读取 `PORTFOLIO_DIR/fake_quotes.json` 里的模拟行情 |
| `TRACKER_EASTMONEY_PROXY` | 关 | `1`：通过环境里的代理访问东方财富，而不是直连 |
| `TRACKER_TENCENT_PROXY` | 关 | `1`：通过环境里的代理访问腾讯 |
| `TRACKER_YAHOO_PROXY` | 使用 `HTTPS_PROXY` | 网页上的雅虎行情使用的代理地址 |
| `TRACKER_SYMBOL_INDEX` | 开 | `0`：不下载 A 股和 ETF 的名称列表。仍可按代码搜索 |
| `TRACKER_NAME_LOOKUP` | 开 | `0`：飞书卡片遇到本地列表里没有的证券时，不向腾讯查询名称 |

收盘快照访问雅虎时用的是数据目录里 `config.json` 的 `proxy`，不是 `TRACKER_YAHOO_PROXY`。

## 提醒与例行任务

| 变量 | 默认值 | 作用 |
|---|---|---|
| `TRACKER_ALERTS_ENABLED` | 开 | `0`：不检查提醒 |
| `TRACKER_ALERT_INTERVAL_SECONDS` | `5` | 两次检查之间的秒数，1 到 300 |
| `TRACKER_CLOSE_SNAPSHOT` | 开 | `0`：不自动生成收盘快照。时间固定为 15:40 |
| `TRACKER_PREMARKET`、`TRACKER_PREMARKET_TIME` | 开、`08:45` | 盘前简报和它的时间（北京时间） |
| `TRACKER_POSTMARKET`、`TRACKER_POSTMARKET_TIME` | 开、`15:45` | 盘后简报和它的时间（北京时间） |
| `TRACKER_MY_RULE` | 开 | `0`：“我的规则”晚上不再自己看，规则要求卖时不发通知；页面上照常能看到。时间固定为北京时间 17:30 |
| `TRACKER_FACTS` | 开 | `0`：不读取也不显示公司公告和业绩日。时间固定为北京时间 08:15 和 21:40 |
| `TRACKER_BRIEF_COMMENTARY` | 关 | `1`：简报附上对话模型的点评 |

## 助手

| 变量 | 默认值 | 作用 |
|---|---|---|
| `OPENAI_API_KEY`、`ANTHROPIC_API_KEY` | 无 | 官方地址的密钥。在这里设置的优先于设置向导保存的 |
| `TRACKER_AGENT_BREADTH` | 关 | `1`：开启市场宽度和板块工具 |
| `TRACKER_AGENT_CLS_FLASH` | 关 | `1`：开启财联社电报工具 |
| `CLAUDE_SKILLS_DIR` | 无 | 存放额外技能文件的目录，会加入助手的说明 |

## 研究与扩展

| 变量 | 默认值 | 作用 |
|---|---|---|
| `TRACKER_NEWS_SIGNALS_DB` | 无 | 可选的本地新闻 SQLite 文件绝对路径，持仓研判只读其中的公开新闻，见[架构](ARCHITECTURE.md#portfolio-research) |
| `TRACKER_ALLOW_CUSTOM_STRATEGIES` | 关 | `1`：允许在回测里编写和运行 Python 策略。每个策略在单独的进程里运行，太久会被停下；这是防误操作，不是安全隔离，只运行你信得过的代码。条件规则和多因子排名不需要这个开关 |
| `TRACKER_STRATEGY_DIR` | `dashboard/backtesting/strategies/custom` | 自己的策略放在哪个目录，一个策略一个文件。`docker-compose.yml` 已设为 `/app/data/strategies`：默认的位置在镜像里，重新构建后就没有了 |
| `TRACKER_LAB_PLUGINS` | 无 | 要加载的研究插件（[RESEARCH_EXTENSIONS.md](RESEARCH_EXTENSIONS.md)） |
| `TRACKER_LAB_URL` | `http://127.0.0.1:8000` | `scripts/research.py` 连接的后端 |
| `TRACKER_URL` | `http://127.0.0.1:8000` | 研究工作台的 MCP 桥接连接的后端 |
| `TRACKER_ACCESS_TOKEN` | 无 | MCP 桥接发送的 Bearer 令牌，供后端前面的网关使用。后端自己不检查它 |
| `TRACKER_EXTENSIONS` | 无 | 添加页面、工具或通知渠道的 Python 模块，用逗号分隔。它们以后端的全部权限运行（[EXTENSIONS.md](EXTENSIONS.md)） |

[持仓研判](FULL_GUIDE_CN.md#持仓研判)使用 **设置 › 模型** 的对话模型。用 **整理资料** 可先核对来源和日期，再选 **多 Agent 研判**，查看是否有交叉复核与引用。定时安排在持仓研判页面保存，默认关闭。

## 飞书与引擎脚本

| 变量 | 默认值 | 作用 |
|---|---|---|
| `FEISHU_APP_ID`、`FEISHU_APP_SECRET` | 无 | 飞书伴随服务使用的机器人；从 OpenClaw 配置读取时不需要 |
| `QR_WORKBENCH_CONFIG` | 启动目录下的 `data/feishu-workbench/config.json` | 伴随服务的配置文件 |
| `QR_WORKBENCH_BRIDGE_URL`、`QR_WORKBENCH_BRIDGE_TOKEN_FILE`、`QR_WORKBENCH_ACCOUNT_ID` | 见[说明](FEISHU_WORKBENCH.md) | 为 OpenClaw 进程设置，不是后端 |
| `CONDA_ENV`、`CONDA_EXE` | 无、`conda` | 让引擎脚本在这个 conda 环境里运行 |
| `OPENCLAW_HOME`、`NVM_SH` | 用户主目录、`~/.nvm/nvm.sh` | 每日流水线推送日报时，在哪里找 OpenClaw 和 Node |

接收日报的飞书会话不是环境变量，而是数据目录里 `config.json` 的 `feishu_chat_id`。
