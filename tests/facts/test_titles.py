"""core.facts.titles on public titles. ``data/titles.json`` holds the titles that were judged by hand, with the judgement, and every
different title of four companies in three years and of the filings of four US listings, with the label that was settled for it."""
import collections
import json
from pathlib import Path

import pytest

from core.facts.model import LABELS, REPORT_TYPES, URGENT
from core.facts.titles import FORMS, ITEMS, classify, form_of

DATA = json.loads((Path(__file__).parent / 'data' / 'titles.json').read_text('utf8'))
MARKETS = {'SHA': 'CN', 'SHE': 'CN', 'HKG': 'HK'}


def said(title, codes, market, form=None):
    found = classify(title, tuple(codes.split()) if isinstance(codes, str) else codes, market, form)
    return None if found is None else f'{found[0]}{found[1]}'


def judged(market):
    """How the rules do on the titles somebody judged: of those that should be shown, and of those that say nothing."""
    score = collections.Counter()
    for place, title, codes, wanted in DATA['judged']:
        if place != market:
            continue
        kind, level = classify(title, tuple(codes.split()), market)
        if wanted == 'QX':
            score['nobody can tell'] += 1
        elif wanted[0] == 'N':
            score['nothing, shown' if level else 'nothing'] += 1
        else:
            score['right' if level and kind == wanted[0] else 'another kind' if level else 'missed'] += 1
    return score


def test_the_judged_titles_keep_their_score():
    mainland, hong_kong = judged('CN'), judged('HK')
    assert mainland['right'] == 156 and mainland['right'] + mainland['another kind'] + mainland['missed'] == 159, mainland
    assert hong_kong['right'] == 84 and hong_kong['right'] + hong_kong['another kind'] + hong_kong['missed'] == 90, hong_kong


@pytest.mark.parametrize('key', list(DATA['listings']))
def test_every_title_of_a_company_has_its_settled_label(key):
    rows = DATA['listings'][key]
    wrong = [(title, codes, wanted, said(title, codes, MARKETS[key[:3]])) for _, title, codes, wanted in rows
             if said(title, codes, MARKETS[key[:3]]) != wanted]
    assert wrong == [] and sum(row[0] for row in rows) > 250


def test_the_reports_of_the_companies_whose_titles_begin_with_their_name_are_reports():
    """The words alone found none of the twelve of 兴业银行."""
    for key in ('SHA:601166', 'SHA:688235'):
        reports = [said(title, codes, 'CN') for _, title, codes, _ in DATA['listings'][key]
                   if set(codes.split()) & set(REPORT_TYPES) and 'H股公告' not in title and '港股公告' not in title]
        assert len(reports) >= 12 and set(reports) == {'R1'}, key


@pytest.mark.parametrize('name, stored, important', [('NVDA', 99, 39), ('BABA', 57, 5), ('TSM', 15, 1), ('NIO', 41, 5)])
def test_the_filings_of_a_us_listing(name, stored, important):
    count = collections.Counter()
    for number, title, names, wanted in DATA['filings'][name]:
        names = names.split('|')
        assert said(title, '', 'US', form_of(names, title)) == wanted, (title, names)
        count[wanted is not None] += number
        count['important'] += number if wanted and wanted[1] == '1' else 0
    assert (count[True], count['important']) == (stored, important)


@pytest.mark.parametrize('title, codes, wanted', [
    ('兴业银行2025年年度报告', '001001001001001', 'R1'),
    ('兴业银行:兴业银行2025年年度报告', '001001001001001', 'R1'),
    ('港股公告:2025年度报告', '001001001001001', 'R2'),
    ('招商银行:H股公告:2025年度报告', '001001001001001', 'R2'),
    ('示例:关于2025年年度报告的更正公告', '001001001001001', 'Q2'),
    ('示例:关于会计师事务所对公司2025年年度报告的说明', '001001001001001', 'N0'),
    ('示例:2025年年度报告摘要', '001001001001002', 'N0'),
    ('示例:关于经营业绩预测调整的公告', '001002004001', 'F1'),
    ('示例:会计师关于业绩预告的意见', '001002004001', 'N0'),
    ('示例:关于2022年度第四期中期票据宽限期内本息偿付安排的公告', '', 'W1'),
    ('示例:关于2022年度第四期中期票据宽限期内本息偿付安排的法律意见书', '', 'N0'),
    ('示例:关于公司债券展期的公告', '', 'W1'),
    ('示例:关于召开2022年度第四期中期票据持有人会议的公告', '', 'W2'),
    ('示例:关于第一大股东向公司提供借款的公告', '', 'W2'),
    ('示例:2026年度业绩预告', '', 'F1'),
    ('示例:关于收到问询函的公告', '', 'G1'),
    ('示例:关于延期回复问询函的公告', '', 'G2'),
    ('示例:关于持股5%以上股东减持股份计划的公告', '', 'H1'),
    ('示例:关于持股5%以上股东减持股份触及1%刻度的公告', '', 'H2'),
    ('示例:关于回购公司股份方案的公告', '', 'B1'),
    ('示例:关于回购公司股份的进展公告', '', 'B2'),
    ('示例:关于董事长辞职的公告', '', 'X1'),
    ('示例:关于副总经理辞职的公告', '', 'X2'),
    ('示例:关于召开2026年第一次临时股东大会的通知', '', 'N0')])
def test_mainland_titles(title, codes, wanted):
    assert said(title, codes, 'CN') == wanted


@pytest.mark.parametrize('title, codes, wanted', [
    ('关于境内优先股停牌的提示性公告', '011001007018', 'S2'),
    ('有关修订可换股债券之条款之关连交易及继续暂停买卖', '011001007018', 'S1'),
    ('优先票据继续暂停买卖', '011001007018', 'S2'),
    ('暂停买卖', '011001007018', 'S1'),
    ('委任接收法律程序文件之代理人', '011001002001', 'N0'),
    ('盈利警告', '011001003009', 'F1'),
    ('截至二零二六年六月三十日止六个月之中期业绩公告', '011001003007', 'R1'),
    ('翌日披露报表', '011005001', 'B3'),
    ('截至2026年11月30日止股份发行人的证券变动月报表', '011006', 'N0'),
    ('董事会会议召开日期', '011001003002', 'N0'),
    ('海外监管公告 - 关于回购公司股份方案的公告', '011001009001', 'B1'),
    ('海外监管公告', '011001009001', 'Q3')])
def test_hong_kong_titles(title, codes, wanted):
    assert said(title, codes, 'HK') == wanted


@pytest.mark.parametrize('names, title, form, wanted', [
    (['8-K', '8-K 2.02', '8-K 9.01'], 'Current report, items 2.02 and 9.01', '8-K 2.02', 'R1'),
    (['8-K', '8-K 7.01', '8-K 5.02'], 'Current report, items 5.02 and 7.01', '8-K 5.02', 'X1'),      # the important one names it
    (['8-K', '8-K 5.07'], 'Current report, item 5.07', '8-K', 'N0'),
    (['8-K'], 'Current report, item 8.01', '8-K 8.01', 'Q2'),
    (['10-Q'], 'Quarterly report [Sections 13 or 15(d)]', '10-Q', 'R1'),
    (['20-F'], 'Annual report', '20-F', 'R1'),
    (['6-K'], 'June Quarter 2026 Results', '6-K', 'R1'),
    (['6-K'], 'Report of foreign issuer [Rules 13a-16 and 15d-16]', '6-K', 'Q2'),
    (['424B2'], 'Prospectus [Rule 424(b)(2)]', '424B2', None), (['FWP'], 'Free writing', 'FWP', None),
    (['4'], 'Statement of changes', '4', None), (['3/A'], 'Initial statement', '3/A', None), (['144'], 'Report', '144', None),
    # An amended one: the source says so in the title and leaves the form as it is (six 13D and a 20-F in the kept answers).
    (['SCHEDULE 13D'], '[Amend] General Statement of Acquisition of Beneficial Ownership', 'SCHEDULE 13D/A', 'H2'),
    (['SC 13D'], '[Amend] General statement of acquisition of beneficial ownership', 'SC 13D/A', 'H2'),
    (['20-F'], '[Amend] Annual and transition report of foreign private issuers', '20-F/A', 'E1'),
    (['10-K'], '[Amend] Annual report', '10-K/A', 'E1'), (['S-4'], '[Amend] Registration of securities', 'S-4/A', 'M2'),
    (['8-K', '8-K 5.02'], '[Amend] Current report, item 5.02', '8-K/A 5.02', 'X1'), (['4'], '[Amend] Statement of changes', '4/A', None),
    (['SCHEDULE 13G/A'], '[Amend] Statement of Beneficial Ownership', 'SCHEDULE 13G/A', 'N0')])
def test_us_filings(names, title, form, wanted):
    assert form_of(names, title) == form and said(title, '', 'US', form) == wanted
    assert said(title, '', 'US', form.replace('/A', '') if '[Amend]' in title else form) == wanted, 'as the first rules stored the form'


def test_every_kind_has_a_label_and_the_type_may_be_missing():
    kinds = {row[-1][0] for row in DATA['judged']} | {kind for kind, _ in (*ITEMS.values(), *FORMS.values())}
    assert kinds | set(URGENT) <= set(LABELS)
    assert classify('', (), 'CN') == ('N', 0) == classify('', (), 'HK') == classify('', (), 'US') == classify('', (), 'US', '')
