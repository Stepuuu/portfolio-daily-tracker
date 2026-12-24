"""Daily batch workflow; draft edits never touch the portfolio or run reports.

With an active transaction ledger the same list is booked into the ledger (``ledger_book``): the menu offers
the items the ledger can book, a confirmation is the person confirming the ledger proposal, and a preview the
ledger moved past is made again instead of being confirmed.
"""
import copy
import hashlib
import json
import re
from functools import lru_cache
from datetime import datetime
from zoneinfo import ZoneInfo

from .daily_cards import LEDGER_OPERATIONS
from .drafts import Drafts
from .portfolio import PortfolioError, StalePreview, _day, _ticker, _MARKETS, _ACTIONS, product_text
from .store import Rejected


ACTIONS = ('daily.resume', 'daily.unchanged', 'daily.batch', 'daily.add', 'daily.item.choose',
           'daily.item.save', 'daily.item.edit', 'daily.item.remove', 'daily.discard',
           'daily.date', 'daily.date.save', 'daily.batch.preview', 'daily.batch.confirm',
           'daily.commit.retry')


def today():
    return datetime.now(ZoneInfo('Asia/Shanghai')).date().isoformat()


def item_label(item):
    labels = {'buy': '买入', 'sell': '卖出', 'set_cash': '现金余额', 'set_fund': '基金估值',
              'deposit': '资金转入', 'withdraw': '资金转出', 'set_cost_basis': '本金核对',
              'set_capital': '本金更新'}
    detail = (f"{product_text(item.get('ticker', ''), item.get('name'))} · {item.get('quantity', '')} 股 × {item.get('price', '')}"
              if item['operation'] in {'buy', 'sell'} else item.get('amount', ''))
    if item.get('principal_cny'):
        detail += f"（折合本金 {item['principal_cny']} CNY）"
    label = f"{item['account']} · {labels.get(item['operation'], item['operation'])} · {detail} {item['currency']}"
    # Only list items of a ledger portfolio carry these.
    if item.get('settlement_cny'):
        label += f"（港股通：人民币成交 {item['settlement_cny']}，手续费 {item.get('fee', '')} CNY）"
    elif item['operation'] in {'buy', 'sell'} and item.get('fee') == '':
        label += '（手续费按费率估算）'
    if item.get('allow_margin') == 'yes':
        label += '（允许融资）'
    return label


def _position_name(position):
    name = position.get('name')
    if isinstance(name, str):
        name = name.strip()
        if name and name.upper() != position['ticker'].upper():
            return name
    return ''


@lru_cache(maxsize=256)
def _snapshot_names(path, modified_ns):
    # The modification time invalidates a cached entry if the snapshot is rebuilt.
    data = json.loads(path.read_text(encoding='utf-8'))
    names = {}
    for group in data['groups'].values():
        for row in group.get('positions', []):
            if isinstance(row.get('ticker'), str) and (name := _position_name(row)):
                names[row['ticker']] = name
    return names


def _missing_names(tickers, portfolio_dir, day):
    """``{ticker: name}`` for products the ledger holds without a name: from an earlier snapshot, the name lists
    or a quote (``core.market.names``). A product nobody can name is left out."""
    missing = set(tickers)
    names = {}
    if missing:
        directory = portfolio_dir / 'snapshots'
        for path in sorted(directory.glob('????-??-??.json'), reverse=True):
            if path.stem > day:
                continue
            try:
                known = _snapshot_names(path, path.stat().st_mtime_ns)
            except (OSError, ValueError, KeyError, AttributeError, TypeError):
                continue
            for ticker in missing.intersection(known):
                names[ticker] = known[ticker]
                missing.remove(ticker)
            if not missing:
                break
    if missing:
        from core.market.names import look_up
        names.update(look_up(missing))
    return names


def _position_options(rows, portfolio_dir, day):
    names = _missing_names({row['ticker'] for row in rows if not _position_name(row)}, portfolio_dir, day)
    options = []
    for row in rows:
        ticker = row['ticker']
        name = _position_name(row) or names.get(ticker)
        product = f'{name} · {ticker}' if name else ticker
        options.append({'label': f"{product} · {row['quantity']} 股", 'value': ticker, 'quantity': str(row['quantity'])})
    return options


class DailyWorkflow:
    def __init__(self, workbench):
        self.w = workbench
        self.drafts = Drafts(workbench.store)

    def defaults(self):
        """The card config's ``daily_defaults``: ``start`` (``changes`` makes 有变动 the first card's main button),
        ``account`` and ``operation`` (preselected when the first item of a list is added). Anything else is ignored."""
        value = (getattr(self.w, 'config', None) or {}).get('daily_defaults')
        return value if isinstance(value, dict) else {}

    def model(self, draft):
        overview = self.w.portfolio.overview()
        model = {**draft, 'accounts': overview.get('accounts', []),
                 'entries': [{'label': item_label(i), 'value': i['id']} for i in draft['items']],
                 '_draft_revision': draft['revision']}
        if overview.get('ledger'):
            model['ledger'] = True
        return model

    def render_draft(self, command, draft):
        return self.w.render(command, 'daily_pending' if draft['locked_by'] else 'daily_batch', self.model(draft))

    def verify_revision(self, draft, previous):
        if draft['locked_by']:
            raise Rejected('上次更新尚未处理完，请打开变动清单查看。')
        if draft['revision'] != previous.get('_draft_revision'):
            raise Rejected('清单已在其他卡片中更新，请重新打开变动清单。')

    def positions(self, draft, account, editing=''):
        items = draft['items']
        if editing:
            index = next((i for i, item in enumerate(items) if item['id'] == editing), None)
            if index is None:
                raise Rejected('该记录已被移除，请重新打开清单。')
            items = items[:index]
        data = self.w.portfolio.holdings_after(draft['date'], items)
        rows = data['groups'][account].get('positions', [])
        return _position_options(rows, self.w.portfolio.portfolio_dir, draft['date'])

    def name_to_book(self, draft, selection, ticker):
        """The name a buy records with the trade: '' when the ledger already holds the product under one.

        It is part of the list item, so previewing or booking the item again always says the same."""
        from core.market.names import lasting
        from core.market.search import identity_key
        editing = selection.get('editing', '')
        old = next((item for item in draft['items'] if editing and item['id'] == editing), {})
        if old.get('ticker') == ticker:
            return old.get('name', '')
        # What the ledger holds, not the list: an earlier item of the list may still be removed.
        booked = self.w.portfolio.holdings_after(draft['date'], [])['groups'][selection['account']]
        for row in booked.get('positions', []):
            if identity_key(row['ticker']) == identity_key(ticker) and _position_name(row):
                return ''
        found = _missing_names({ticker}, self.w.portfolio.portfolio_dir, draft['date'])
        return lasting(found.get(ticker), ticker)

    def item_form(self, draft, selection, item=None):
        model = {**self.model(draft), **selection, '_selection': selection,
                 'fee': '0', 'currency': 'CNY', 'quantity_mode': 'partial'}
        if model.get('ledger'):
            # An empty fee books the fee profile's estimate, as in 记一笔.
            model.update(fee='', allow_margin='no', hk_cash_in_cny=self.w.config.get('hk_cash_in_cny') is True)
        if item:
            model.update(item)
            model['product'] = item.get('ticker', '')
        if selection['operation'] in {'buy', 'sell'}:
            model['positions'] = self.positions(draft, selection['account'], selection.get('editing', ''))
            if item and item.get('ticker') not in {p['value'] for p in model['positions']}:
                model['product'], model['new_ticker'] = '__new__', item['ticker']
            elif not item:
                model['product'] = model['positions'][0]['value'] if model['positions'] else '__new__'
        return model

    def save(self, command, actor, draft, previous, items, day=None):
        self.verify_revision(draft, previous)
        day = _day(day or draft['date'])
        self.w.portfolio.check_batch(day, items)
        # An edited, cleared or re-dated list no longer stands behind its earlier ledger proposal.
        self.w.portfolio.withdraw_previews(actor + '/' + draft['date'])
        saved = self.drafts.save(actor, draft['revision'], command['id'], day, items, from_day=draft['date'])
        return self.render_draft(command, saved)

    def finish_update(self, command, actor, commit):
        if commit['status'] == 'rejected':
            raise Rejected('该次更新未入账，请回到清单重新核对。')
        try:
            receipt = self.w.portfolio.confirm(commit['preview'], commit['id'])
        except PortfolioError as exc:
            if not self.w.portfolio.operation_started(commit['id']):
                self.drafts.release_unwritten(actor, commit['id'])
                if isinstance(exc, StalePreview) and commit['preview'].get('action') == 'batch':
                    return self.refresh_preview(command, actor, commit['preview']['date'], str(exc))
            raise
        if receipt.get('mode') == 'ledger':
            return self.finish_ledger(command, actor, commit, receipt)
        self.w.store.enqueue_report(command['session'], receipt, commit['id'])
        self.drafts.complete(actor, commit['id'])
        # Keep the detailed figures on the preview; the receipt is a short status.
        return self.w.render(command, 'daily_receipt', {
            'summary': receipt['date'] + ' · 组合记录已保存',
            'notice': '日报正在更新，可从“日报”查看进度。', 'reference': receipt['reference']})

    def finish_ledger(self, command, actor, commit, receipt):
        """The receipt of a ledger booking states what was booked; the day's report follows unless it is too old."""
        from .ledger_book import receipt_notice, report_window_open
        report = report_window_open(receipt['date'])
        if report:
            self.w.store.enqueue_report(command['session'], receipt, commit['id'])
        self.drafts.complete(actor, commit['id'])
        return self.w.render(command, 'daily_receipt', {
            'summary': receipt['summary'], 'changes': receipt.get('changes', []), 'reference': receipt['reference'],
            'notice': receipt_notice(receipt, report, self.w.report_waits_until(receipt['date']) if report else None)})

    def refresh_preview(self, command, actor, day, reason):
        """The ledger moved past a preview: show a fresh one of the same list to confirm again."""
        draft = self.drafts.get(actor, day)
        if draft['locked_by'] or not draft['items']:
            return self.render_draft(command, draft)
        preview = self.w.portfolio.preview_batch(draft['date'], draft['items'], owner=actor + '/' + draft['date'])
        return self.w.render(command, 'daily_batch_preview', {
            **preview, '_preview': preview, '_draft_revision': draft['revision'],
            'notice': reason + '已按最新账本重新生成预览，请核对后再确认。'})

    def execute(self, command):
        action, payload = command['action'], command['payload']
        previous, fields = payload.get('model', {}), payload.get('fields', {})
        actor = self.w.store.session(command['session'])['actor']
        now_day = today()
        if action == 'daily.resume':
            day = fields.get('draft_day')
            if payload.get('view') != 'daily_start' or day not in self.drafts.pending(actor, now_day):
                raise Rejected('这份草稿已处理，请重新打开每日更新。')
            return self.render_draft(command, self.drafts.get(actor, day))
        day = now_day if action == 'daily.open' else previous.get('date', now_day)
        draft = self.drafts.get(actor, _day(day))
        if payload.get('refresh_expired_preview'):
            return self.refresh_preview(command, actor, day, '原确认预览已过期。')
        if action in {'daily.open', 'daily.batch'}:
            if action == 'daily.batch' or draft['locked_by']:
                return self.render_draft(command, draft)
            return self.w.render(command, 'daily_start', {**self.model(draft), 'today': now_day, 'pending_days': self.drafts.pending(actor, now_day),
                                                          'changes_first': self.defaults().get('start') == 'changes'})
        if action in {'daily.item.save', 'daily.item.remove', 'daily.discard', 'daily.date.save'}:
            edited = self.drafts.edited(actor, command['id'])
            if edited:
                return self.render_draft(command, edited)
        if action == 'daily.unchanged':
            commit = self.drafts.commit(actor, command['id'])
            if not commit:
                self.verify_revision(draft, previous)
                if draft['items']:
                    raise Rejected('清单里还有未保存的变动，请先处理或清空清单。')
                if fields or previous.get('today') != now_day or draft['date'] != now_day:
                    raise Rejected('日期已改变，请重新打开每日更新。')
                preview = self.w.portfolio.preview({'operation': 'no_change', 'date': today()})
                commit = self.drafts.begin(actor, draft['revision'], command['id'], preview)
            return self.finish_update(command, actor, commit)
        if action == 'daily.batch.confirm':
            commit = self.drafts.commit(actor, command['id'])
            if not commit:
                if payload.get('view') != 'daily_batch_preview' or not previous.get('_preview'):
                    raise Rejected('请先核对变动清单。')
                self.verify_revision(draft, previous)
                commit = self.drafts.begin(actor, draft['revision'], command['id'], previous['_preview'])
            return self.finish_update(command, actor, commit)
        if action == 'daily.commit.retry':
            key = previous.get('locked_by')
            commit = self.drafts.commit(actor, key) if key else None
            if not commit or (draft['locked_by'] != key and commit['status'] != 'complete'):
                raise Rejected('请重新打开变动清单查看最新状态。')
            return self.finish_update(command, actor, commit)
        self.verify_revision(draft, previous)
        if action == 'daily.add':
            if len(draft['items']) >= 30:
                raise Rejected('清单最多容纳 30 项变动，请先保存当前清单。')
            model = self.model(draft)
            if not model['accounts']:
                raise Rejected('请先在 QR 中完成组合初始化。')
            defaults, accounts = self.defaults(), [a['value'] for a in model['accounts']]
            if draft['items']:
                model['account'] = draft['items'][-1]['account']
            else:
                model['account'] = defaults['account'] if defaults.get('account') in accounts else accounts[0]
            choices = set(LEDGER_OPERATIONS) if model.get('ledger') else _ACTIONS - {'no_change'}
            operation = defaults.get('operation')
            model['operation'] = operation if operation in choices - {'correction', 'set_cost_basis'} else 'sell'
            return self.w.render(command, 'daily_item_choose', model)
        if action == 'daily.item.choose':
            if set(fields) != {'account', 'operation'}:
                raise Rejected('请选择账户和变动类型。')
            model = self.model(draft)
            choices = set(LEDGER_OPERATIONS) if model.get('ledger') else _ACTIONS - {'no_change'}
            if model.get('ledger') and fields['operation'] in {'correction', 'set_cost_basis'}:
                from .ledger_book import CORRECTION
                return self.w.render(command, 'daily_item_choose', {**model, **fields, 'operation': 'sell',
                                                                    'notice': CORRECTION})
            if fields['account'] not in {a['value'] for a in model['accounts']} or fields['operation'] not in choices:
                raise Rejected('请选择有效的账户和变动类型。')
            return self.w.render(command, 'daily_item_form', self.item_form(draft, dict(fields)))
        if action in {'daily.item.edit', 'daily.item.remove'}:
            item = next((i for i in draft['items'] if i['id'] == fields.get('item_id')), None)
            if not item or set(fields) != {'item_id'}:
                raise Rejected('请选择清单中的一项记录。')
            if action == 'daily.item.remove':
                return self.save(command, actor, draft, previous, [i for i in draft['items'] if i['id'] != item['id']])
            if item['operation'] not in LEDGER_OPERATIONS and self.w.portfolio.ledger_mode():
                from .ledger_book import CORRECTION
                return self.w.render(command, 'daily_batch', {**self.model(draft), 'notice': CORRECTION + '请删除这一项。'})
            selection = {'account': item['account'], 'operation': item['operation'], 'editing': item['id']}
            return self.w.render(command, 'daily_item_form', self.item_form(draft, selection, item))
        if action == 'daily.item.save':
            selection = previous.get('_selection', {})
            if payload.get('view') != 'daily_item_form' or not selection:
                raise Rejected('请先选择变动类型。')
            try:
                if previous.get('ledger') and selection['operation'] == 'buy' and fields.get('product') == '__new__':
                    code = fields.get('new_ticker', '').strip().upper()
                    if re.fullmatch(r'(?:SHA:)?159[0-9]{3}', code):
                        corrected = 'SHE:' + code[-6:]
                        fields = {**fields, 'new_ticker': corrected}
                        if code.startswith('SHA:'):
                            raise Rejected(f'{code[-6:]} 为深市 ETF，已改为 {corrected}。请核对后再点“加入清单”。')
                item = self.parse_item(draft, selection, fields, command['id'])
                items = copy.deepcopy(draft['items'])
                editing = selection.get('editing')
                if editing:
                    index = next((i for i, old in enumerate(items) if old['id'] == editing), None)
                    if index is None:
                        raise Rejected('该记录已被移除。')
                    items[index] = item
                else:
                    items.append(item)
                return self.save(command, actor, draft, previous, items)
            except (PortfolioError, Rejected) as exc:
                return self.w.render(command, 'daily_item_form', {**previous, **fields, 'notice': str(exc)})
        if action == 'daily.discard':
            return self.save(command, actor, draft, previous, [])
        if action == 'daily.date':
            return self.w.render(command, 'daily_date', self.model(draft))
        if action == 'daily.date.save':
            if set(fields) != {'date'}:
                raise Rejected('请选择记账日期。')
            return self.save(command, actor, draft, previous, draft['items'], fields['date'])
        if action == 'daily.batch.preview':
            preview = self.w.portfolio.preview_batch(draft['date'], draft['items'], owner=actor + '/' + draft['date'])
            return self.w.render(command, 'daily_batch_preview', {
                **preview, '_preview': preview, '_draft_revision': draft['revision']})
        raise Rejected('未知的每日更新操作。')

    def parse_ledger_item(self, draft, selection, fields, key):
        """A list item of a ledger portfolio: an empty fee stays empty (estimated when previewed), a Hong Kong
        trade may carry its CNY amount (港股通), a buy may allow margin, a cash balance a 差额说明."""
        from .ledger_book import CORRECTION, ledger_ticker
        operation = selection['operation']
        if operation not in LEDGER_OPERATIONS or operation == 'correction':
            raise Rejected(CORRECTION)
        allowed = {'buy': {'product', 'new_ticker', 'quantity', 'price', 'fee', 'settlement_cny', 'allow_margin'},
                   'sell': {'product', 'quantity', 'quantity_mode', 'price', 'fee', 'settlement_cny'},
                   'deposit': {'amount', 'currency', 'principal_cny'}, 'withdraw': {'amount', 'currency', 'principal_cny'},
                   'set_cash': {'amount', 'currency', 'reconciliation_note'}, 'set_fund': {'amount'},
                   'set_capital': {'amount', 'capital_mode'}}[operation]
        if set(fields) - allowed:
            raise Rejected('表单包含不支持的字段，请重新选择变动类型。')
        result = {k: selection[k] for k in ('account', 'operation')}
        result['id'] = selection.get('editing') or hashlib.sha256(key.encode()).hexdigest()[:24]
        if operation in {'buy', 'sell'}:
            positions = self.positions(draft, selection['account'], selection.get('editing', ''))
            chosen = fields.get('product')
            if chosen == '__new__' and operation == 'buy':
                ticker = ledger_ticker(fields.get('new_ticker'))
            else:
                if chosen not in {p['value'] for p in positions}:
                    raise Rejected('请从该账户的产品列表中选择。')
                if fields.get('new_ticker', '').strip():
                    raise Rejected('已有产品无需填写新代码；买入新产品请先选择“新产品”。')
                ticker = chosen   # the spelling the ledger holds it under
            mode = fields.get('quantity_mode', 'partial')
            if mode not in {'partial', 'all'}:
                raise Rejected('无效的卖出数量选项。')
            quantity = fields.get('quantity', '').strip()
            if mode == 'all':
                if quantity:
                    raise Rejected('全部卖出无需填写数量；指定数量请改选“填写数量”。')
                quantity = next(p['quantity'] for p in positions if p['value'] == ticker)
            result.update(ticker=ticker, quantity=quantity, price=fields.get('price', '').strip(),
                          fee=fields.get('fee', '').strip(), currency=_MARKETS[ticker.split(':')[0]])
            settlement = fields.get('settlement_cny', '').strip()
            if settlement:
                if not ticker.startswith('HKG:'):
                    raise Rejected('人民币成交金额只用于港股通；其他市场请留空。')
                result.update(settlement_cny=settlement, fee_currency='CNY')
            if fields.get('allow_margin', 'no') not in {'no', 'yes'}:
                raise Rejected('请重新选择现金不足时的处理方式。')
            if fields.get('allow_margin') == 'yes':
                result['allow_margin'] = 'yes'
            if operation == 'buy' and (name := self.name_to_book(draft, selection, ticker)):
                result['name'] = name
        else:
            result.update(amount=fields.get('amount', '').strip(),
                          currency=fields.get('currency') if operation in {'deposit', 'withdraw', 'set_cash'} else 'CNY')
            if operation in {'deposit', 'withdraw'} and fields.get('principal_cny', '').strip():
                result['principal_cny'] = fields['principal_cny'].strip()
            if operation == 'set_cash' and fields.get('reconciliation_note', '').strip():
                result['reconciliation_note'] = fields['reconciliation_note'].strip()[:200]
            if operation == 'set_capital' and fields.get('capital_mode') not in (None, '', 'sync_cash'):
                raise Rejected(CORRECTION)
        return result

    def parse_item(self, draft, selection, fields, key):
        if self.w.portfolio.ledger_mode():
            return self.parse_ledger_item(draft, selection, fields, key)
        operation = selection['operation']
        allowed = ({'product', 'new_ticker', 'quantity', 'quantity_mode', 'price', 'fee'}
                   if operation in {'buy', 'sell'} else {'amount', 'currency'})
        if operation in {'deposit', 'withdraw'}:
            allowed |= {'principal_cny'}
        if set(fields) - allowed:
            raise Rejected('表单包含不支持的字段，请重新选择变动类型。')
        result = {k: selection[k] for k in ('account', 'operation')}
        result['id'] = selection.get('editing') or hashlib.sha256(key.encode()).hexdigest()[:24]
        if operation in {'buy', 'sell'}:
            positions = self.positions(draft, selection['account'], selection.get('editing', ''))
            chosen = fields.get('product')
            if chosen == '__new__' and operation == 'buy':
                ticker = _ticker(fields.get('new_ticker'))
            else:
                if chosen not in {p['value'] for p in positions}:
                    raise Rejected('请从该账户的产品列表中选择。')
                if fields.get('new_ticker', '').strip():
                    raise Rejected('已有产品无需填写新代码；买入新产品请先选择“新产品”。')
                ticker = _ticker(chosen)
            mode = fields.get('quantity_mode', 'partial')
            if mode not in {'partial', 'all'} or (mode == 'all' and operation != 'sell'):
                raise Rejected('无效的卖出数量选项。')
            quantity = fields.get('quantity', '').strip()
            if mode == 'all':
                if quantity:
                    raise Rejected('全部卖出无需填写数量；指定数量请改选“填写数量”。')
                quantity = next(p['quantity'] for p in positions if p['value'] == ticker)
            result.update(ticker=ticker, quantity=quantity, price=fields.get('price', ''),
                          fee=fields.get('fee', '').strip() or '0', currency=_MARKETS[ticker.split(':')[0]])
        else:
            result.update(amount=fields.get('amount', ''), currency='CNY' if operation in {'set_fund', 'set_cost_basis'} else fields.get('currency'))
            if operation in {'deposit', 'withdraw'} and fields.get('principal_cny', '').strip():
                result['principal_cny'] = fields['principal_cny'].strip()
        return result
