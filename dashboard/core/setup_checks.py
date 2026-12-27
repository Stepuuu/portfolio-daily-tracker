"""The first-run checklist (``GET /api/setup/status``) and the wizard's two flags.

Each item is ``{id, label, state, detail, action}``:

``state``
    ``done`` (nothing left to do), ``todo`` (needed for the daily desk),
    ``optional`` (the desk works without it) or ``unavailable`` (does not
    apply in this mode, or could not be checked now; ``detail`` says which).
``detail``
    one Chinese sentence about the real current state.
``action``
    ``None``, ``{label, href}`` (a page of the app) or ``{label, command}``:
    something configured outside the app, with the exact line to use
    (environment variables are read from the process environment or the
    repository's ``.env``, which ``config.settings`` loads at start-up).

Items, in order: ``opening`` (the ledger has an opening balance), ``legacy``
(a v3.2 holdings file not migrated), ``fees`` (every account's fee profile
saved once), ``quotes`` (one quote through the market runtime, bounded by
``QUOTE_PROBE_SECONDS``; scripted quotes and the demo say so instead),
``alerts`` (the alert monitor), ``routines`` (the background scheduler, the
close snapshot, the briefs and the two looks at the announcements with their
switches and times), ``notifications`` (push channels besides the bell) and ``llm`` (the chat model; optional).

Reading never creates or changes a file: the ledger is opened read-only, the
desk store only when it exists, the configuration file only when it exists.
The flags (``setup_complete``, ``dismissed``) live in ``desk.sqlite3``, table
``setup_state``, and are written only by ``mark()``.
"""
from __future__ import annotations

import logging
import os
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutureTimeout
from typing import Callable, Dict, List, Optional

from core import desk_store
from core.texts import msg

logger = logging.getLogger(__name__)

SCHEMA = 'setup_state'
MIGRATIONS = [[
    'CREATE TABLE setup_state (key TEXT PRIMARY KEY, value TEXT NOT NULL, updated_at TEXT NOT NULL)',
]]
desk_store.register_schema(SCHEMA, MIGRATIONS)

FLAGS = ('completed', 'dismissed')
QUOTE_PROBE_SECONDS = 4
PROBE_TICKER = 'SHA:600519'
_probe_pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix='setup-quote-probe')

DONE, TODO, OPTIONAL, UNAVAILABLE = 'done', 'todo', 'optional', 'unavailable'


def mode() -> str:
    if os.environ.get('TRACKER_LAB_ONLY') == '1':
        return 'lab'
    return 'demo' if os.environ.get('TRACKER_DEMO_MODE') == '1' else 'full'


# -- flags ------------------------------------------------------------------------

def flags() -> dict:
    """``{setup_complete, completed_at, dismissed, dismissed_at}``; never creates the store."""
    stored: Dict[str, str] = {}
    if desk_store.ready(SCHEMA, MIGRATIONS):
        with desk_store.connect() as db:
            stored = {row['key']: row['updated_at'] for row in db.execute('SELECT key, updated_at FROM setup_state')}
    return {'setup_complete': 'completed' in stored, 'completed_at': stored.get('completed'),
            'dismissed': 'dismissed' in stored, 'dismissed_at': stored.get('dismissed')}


def mark(flag: str) -> dict:
    """Set ``completed`` or ``dismissed`` (again: the time is updated). Returns ``flags()``."""
    if flag not in FLAGS:
        raise ValueError(flag)
    desk_store.ensure_schema(SCHEMA, MIGRATIONS)
    with desk_store.transaction() as db:
        db.execute('INSERT INTO setup_state(key, value, updated_at) VALUES (?, ?, ?) '
                   'ON CONFLICT(key) DO UPDATE SET updated_at = excluded.updated_at',
                   (flag, '1', desk_store.now()))
    return flags()


# -- items --------------------------------------------------------------------------

def item(id: str, label: str, state: str, detail: str, action: Optional[dict] = None) -> dict:
    return {'id': id, 'label': label, 'state': state, 'detail': detail, 'action': action}


def link(label: str, href: str) -> dict:
    return {'label': label, 'href': href}


def command(label: str, text: str) -> dict:
    return {'label': label, 'command': text}


class _Ledger:
    """The confirmed ledger, read once per status: ``state`` (None without one) or ``error``, the text shown
    when it cannot be read now (the ledger's own fixed reason for ``LedgerUnavailable``)."""

    def __init__(self):
        from core.ledger import LedgerUnavailable, confirmed_state
        self.state, self.error = None, None
        try:
            self.state = confirmed_state(timeout=2)
        except Exception as exc:
            logger.warning('setup status could not read the ledger: %s', type(exc).__name__)
            reason = exc.reason if isinstance(exc, LedgerUnavailable) else msg('请稍后重试')
            self.error = msg('暂时读不到账本：{reason}。', reason=reason)

    @property
    def accounts(self) -> List[str]:
        return list((self.state or {}).get('accounts', {}))


def opening_item(ledger: _Ledger) -> dict:
    label = msg('账户与期初余额')
    if ledger.error:
        return item('opening', label, UNAVAILABLE, ledger.error)
    if ledger.accounts:
        names = msg('、').join(ledger.accounts[:3]) + (msg(' 等 {count} 个', count=len(ledger.accounts)) if len(ledger.accounts) > 3 else '')
        return item('opening', label, DONE, msg('已有期初余额：{names}（账本版本 {revision}）。', names=names,
                                                revision=ledger.state["revision"]),
                    link(msg('查看账本'), '/ledger'))
    return item('opening', label, TODO, msg('还没有期初余额：新建账户、导入券商文件或迁移旧版持仓后，今日页才会显示持仓。'),
                link(msg('设置期初'), '/setup?step=account'))


def legacy_item(ledger: _Ledger) -> dict:
    from core import legacy_migration
    label = msg('旧版持仓文件')
    found = legacy_migration.find()
    if not found:
        return item('legacy', label, DONE, msg('没有发现旧版持仓文件，无需迁移。'))
    files = msg('、').join(f'{entry["file"]}' + (msg('（共 {count} 个日期）', count=entry["count"]) if entry['count'] > 1 else '')
                     for entry in found)
    try:
        if ledger.error:
            raise RuntimeError('ledger unavailable')
        moved = legacy_migration.migrated()
        left = legacy_migration.pending(set(ledger.accounts), moved)
    except Exception as exc:
        logger.warning('setup status could not read the ledger events: %s', type(exc).__name__)
        return item('legacy', label, UNAVAILABLE, msg('发现 {files}，暂时读不到账本，无法确认是否已迁移。', files=files))
    if not left:
        if moved:
            accounts = msg('、').join(sorted({entry['account'] for entry in moved}))
            return item('legacy', label, DONE, msg('已迁移到账本（{accounts}，期初日期 {date}）；原文件保持不变，不再读取。', accounts=accounts,
                                                   date=moved[0]["date"]),
                        link(msg('查看账本'), '/ledger'))
        return item('legacy', label, DONE, msg('发现 {files}，其中的账户都已在账本中，无需迁移；原文件保持不变，不再读取。', files=files))
    # Every source or account not migrated yet stays on offer, also after another one was opened or migrated.
    rest = msg('；').join(entry['file'] + (msg('（{list}）', list=msg('、').join(entry["accounts"])) if entry['accounts'] else '') for entry in left)
    if ledger.accounts:
        return item('legacy', label, OPTIONAL, msg('还没有迁移：{rest}。账本已经启用，旧文件不会再被读取；需要时可以把这些账户迁移到账本。', rest=rest),
                    link(msg('迁移旧版持仓'), '/setup?step=account&start=legacy'))
    return item('legacy', label, TODO, msg('发现 {files}，还没有迁移到账本。', files=files), link(msg('预览迁移'), '/setup?step=account&start=legacy'))


def fees_item(ledger: _Ledger) -> dict:
    from core import account_profiles
    label = msg('账户费率')
    if ledger.error:
        return item('fees', label, UNAVAILABLE, ledger.error)
    if not ledger.accounts:
        return item('fees', label, TODO, msg('建立账户后，核对它的费率：记一笔会按费率预填费用估算。'),
                    link(msg('设置费率'), '/setup?step=fees'))
    saved = {profile['account'] for profile in account_profiles.list()}
    missing = [name for name in ledger.accounts if name not in saved]
    if not missing:
        return item('fees', label, DONE, msg('{count} 个账户的费率都已核对保存。', count=len(ledger.accounts)), link(msg('修改费率'), '/setup?step=fees'))
    return item('fees', label, TODO, msg('还没有核对：{list}{extra}。未核对的账户按预设（佣金万2.5、最低 5 元）估算。',
                                         list=msg('、').join(missing[:3]), extra=msg(' 等') if len(missing) > 3 else ""),
                link(msg('核对费率'), '/setup?step=fees'))


def _quote_time(quote) -> str:
    from core.market.calendar import SHANGHAI
    moment = quote.quote_time or quote.fetched_at
    return moment.astimezone(SHANGHAI).strftime('%H:%M:%S') if moment.tzinfo else moment.strftime('%H:%M:%S')


def _source_order(names) -> str:
    """``依次使用东方财富、腾讯、雅虎，前一个取不到价格时问下一个`` or ``只用腾讯``."""
    from core.market.quotes import SOURCE_NAMES
    shown = [SOURCE_NAMES.get(name, name) for name in names]
    if len(shown) == 1:
        return msg('只用{shown}', shown=shown[0])
    return msg('依次使用{list}，前一个取不到价格时问下一个', list=msg('、').join(shown))


def quotes_item(ledger: _Ledger, probe: bool) -> dict:
    from core.market.quotes import SOURCE_NAMES
    from core.market.runtime import fake_requested, get_market_runtime
    label = msg('行情源')
    current = mode()
    if current == 'demo':
        return item('quotes', label, DONE, msg('演示模式使用虚构行情（fake_quotes.json），不连接真实行情源。'))
    if fake_requested():
        return item('quotes', label, DONE, msg('使用模拟行情（TRACKER_QUOTE_SOURCE=fake）：读取 fake_quotes.json，不连接真实行情源。'),
                    command(msg('改用真实行情：去掉这一行后重启后端'), 'TRACKER_QUOTE_SOURCE=fake'))
    if not probe:
        return item('quotes', label, UNAVAILABLE, msg('这次没有检查行情源。'))
    held = [ticker for account in (ledger.state or {}).get('accounts', {}).values() for ticker in account['positions']]
    ticker = held[0] if held else PROBE_TICKER
    runtime = get_market_runtime()
    # Without the quote service's lock (QuoteService.probe): the Today page and the alert monitor never
    # wait for this check, and it never waits for them.
    future = _probe_pool.submit(runtime.quotes.probe, ticker)
    try:
        quote = future.result(timeout=QUOTE_PROBE_SECONDS)
    except FutureTimeout:
        # Eastmoney and Tencent are reached directly unless told otherwise; Yahoo through HTTPS_PROXY.
        return item('quotes', label, TODO, msg('行情源在 {quote_probe_seconds} 秒内没有回应。检查网络或代理后刷新这一项。',
                                               quote_probe_seconds=QUOTE_PROBE_SECONDS),
                    command(msg('东方财富或腾讯只能经代理访问时，写入需要的那一行'), 'TRACKER_EASTMONEY_PROXY=1\nTRACKER_TENCENT_PROXY=1'))
    except Exception as exc:
        logger.warning('setup quote probe failed: %s', type(exc).__name__)
        return item('quotes', label, TODO, msg('行情源检查出错。请稍后刷新这一项。'))
    source = msg('、').join(SOURCE_NAMES.get(part, part) for part in str(quote.source).split('+'))
    order = _source_order(runtime.quotes.source_names)
    if quote.usable:
        return item('quotes', label, DONE, msg('{source}可用：{ticker} 的行情时间 {quote_time}（{order}）。', source=source,
                                               ticker=ticker, quote_time=_quote_time(quote), order=order))
    return item('quotes', label, TODO, msg('行情源暂时取不到 {ticker} 的价格：{reason}。今日页会把缺价的持仓标为不可用（{order}）。', ticker=ticker,
                                           reason=quote.reason or msg('没有返回价格'), order=order),
                command(msg('只用其中一个行情源时（eastmoney、tencent 或 yahoo，写一个）'), 'TRACKER_QUOTE_SOURCE=tencent'))


def alerts_item() -> dict:
    from core.alerts import monitor
    from core.market.runtime import get_market_runtime
    label = msg('价格提醒监控')
    current = mode()
    if current == 'demo':
        return item('alerts', label, UNAVAILABLE, msg('演示模式不运行提醒监控。'))
    if not monitor.enabled():
        return item('alerts', label, TODO, msg('已关闭（{env_enabled}=0）：提醒规则不会被检查。', env_enabled=monitor.ENV_ENABLED),
                    command(msg('打开监控：删掉这一行或改为 1，然后重启后端'), f'{monitor.ENV_ENABLED}=1'))
    status = monitor.status(get_market_runtime())
    if status.get('running'):
        return item('alerts', label, DONE, msg('运行中：只在交易时段检查已启用的规则；后端关闭时不会提醒。'), link(msg('查看提醒'), '/alerts'))
    return item('alerts', label, TODO, msg('没有运行：监控随后端启动，只在后端运行期间检查规则。'),
                command(msg('启动后端（make start）后自动运行'), 'make start'))


def routines_item() -> dict:
    from core.routines import briefs, scheduler
    from core.routines import close_snapshot, facts
    label = msg('每日例行任务')
    snapshot_on = os.environ.get(close_snapshot.DISABLE_ENV, '').strip().lower() not in {'0', 'off', 'false', 'no'}
    times = briefs.settings()
    parts = [msg('收盘快照 {due_time} {extra}', due_time=f'{close_snapshot.DUE_TIME:%H:%M}',
                 extra=msg('开') if snapshot_on else msg('关'))]
    for kind in briefs.KINDS:
        entry = times[kind]
        parts.append(msg('{titles} {time} {extra}', titles=briefs.TITLES[kind], time=entry["time"],
                         extra=msg('开') if entry["enabled"] else msg('关')))
    looks = facts.settings()
    parts += [msg('{titles} {time} {extra}', titles=facts.TITLES[kind], time=look['time'], extra=msg('开') if look['enabled'] else msg('关'))
              for kind, look in looks.items()]
    summary = msg(' · ').join(parts)
    problems = [times[kind]['problem'] for kind in briefs.KINDS if times[kind].get('problem')]
    # One variable per line, as they go into .env.
    lines = '\n'.join([f'{close_snapshot.DISABLE_ENV}={"1" if snapshot_on else "0"}']
                      + [line for kind in briefs.KINDS for line in (
                          f'{times[kind]["env"]["enabled"]}={"1" if times[kind]["enabled"] else "0"}',
                          f'{times[kind]["env"]["time"]}={times[kind]["time"]}')]
                      + [f'{facts.DISABLE_ENV}={"1" if looks[facts.EVENING]["enabled"] else "0"}'])       # one switch for both
    current = mode()
    if current == 'demo':
        return item('routines', label, UNAVAILABLE, msg('演示模式不运行例行任务。设置：{summary}。', summary=summary))
    running = scheduler.current()
    if running is None or not running.alive():
        return item('routines', label, TODO, msg('后台调度器没有运行：例行任务只在后端运行期间执行。设置：{summary}。', summary=summary),
                    command(msg('启动后端（make start）；时间和开关写在仓库根目录的 .env'), lines))
    detail = msg('调度器运行中。{summary}。', summary=summary) + (' ' + msg('；').join(problems) if problems else '')
    return item('routines', label, DONE, detail, command(msg('修改时间或开关：写在仓库根目录的 .env，然后重启后端'), lines))


def notifications_item() -> dict:
    from core import notify
    label = msg('通知渠道')
    channels = list(notify.delivery_stats())
    feishu = _feishu_report_configured()
    pushed = []
    if channels:
        pushed.append(msg('推送渠道 {list}', list=msg('、').join(channels)))
    if feishu:
        pushed.append(msg('收盘日报推送到飞书'))
    if pushed:
        return item('notifications', label, DONE, msg('站内通知（右上角铃铛）始终可用；另外已配置：{list}。', list=msg('；').join(pushed)))
    return item('notifications', label, OPTIONAL, msg('站内通知（右上角铃铛）始终可用；没有配置外部推送（可选，飞书推送见 docs/FEISHU_WORKBENCH.md）。'))


def _feishu_report_configured() -> bool:
    """Whether the portfolio's ``config.json`` names a Feishu chat for the daily report (its value is not read out)."""
    import json
    from core.ledger import portfolio_directory
    path = portfolio_directory() / 'config.json'
    try:
        data = json.loads(path.read_text(encoding='utf-8')) if path.is_file() else {}
    except (OSError, ValueError):
        return False
    return isinstance(data, dict) and bool(str(data.get('feishu_chat_id') or '').strip())


def llm_item() -> dict:
    from core import llm_setup
    label = msg('AI 助手（可选）')
    summary = llm_setup.summary()
    needs = msg('对话助手、简报的模型点评和截图识别需要它；记账、行情和提醒不需要。')
    if summary['configured']:
        return item('llm', label, DONE, msg('{text}。', text=summary["text"]), link(msg('修改模型'), '/setup?step=ai'))
    return item('llm', label, OPTIONAL, msg('{text}。{needs}', text=summary["text"], needs=needs), link(msg('设置模型'), '/setup?step=ai'))


def _safely(build: Callable[[], dict], id: str, label: str) -> dict:
    try:
        return build()
    except Exception as exc:
        logger.warning('setup status item %s failed: %s', id, type(exc).__name__)
        return item(id, label, UNAVAILABLE, msg('暂时无法检查这一项，请稍后刷新。'))


LAB_REASON = msg('研究模式（TRACKER_LAB_ONLY=1）只有研究工作台和设置，不使用账本。')
LABELS = {'opening': msg('账户与期初余额'), 'legacy': msg('旧版持仓文件'), 'fees': msg('账户费率'), 'quotes': msg('行情源'),
          'alerts': msg('价格提醒监控'), 'routines': msg('每日例行任务'), 'notifications': msg('通知渠道'), 'llm': msg('AI 助手（可选）')}


def items(probe_quotes: bool = True) -> List[dict]:
    if mode() == 'lab':
        out = [item(id, label, UNAVAILABLE, LAB_REASON) for id, label in LABELS.items() if id != 'llm']
        return out + [_safely(llm_item, 'llm', LABELS['llm'])]
    ledger = _Ledger()
    builders = [
        ('opening', lambda: opening_item(ledger)),
        ('legacy', lambda: legacy_item(ledger)),
        ('fees', lambda: fees_item(ledger)),
        ('quotes', lambda: quotes_item(ledger, probe_quotes)),
        ('alerts', alerts_item),
        ('routines', routines_item),
        ('notifications', notifications_item),
        ('llm', llm_item),
    ]
    return [_safely(build, id, LABELS[id]) for id, build in builders]


def status(probe_quotes: bool = True) -> dict:
    out = {'mode': mode(), 'items': items(probe_quotes)}
    try:
        out.update(flags())
    except Exception as exc:
        logger.warning('setup flags could not be read: %s', type(exc).__name__)
        out.update({'setup_complete': None, 'completed_at': None, 'dismissed': None, 'dismissed_at': None})
    opening = next(entry for entry in out['items'] if entry['id'] == 'opening')
    out['ledger_ready'] = None if opening['state'] == UNAVAILABLE and out['mode'] != 'lab' else opening['state'] == DONE
    return out
