"""When results come out: the days the mainland exchanges book for a report, and the day a Hong Kong company names in the notice of its
board meeting.

``booked`` gives every version the source has of a day: the first booking, then each change with its place (``change1`` to
``change3``) as ``source_id``, in this order, so that a day that is changed back stands last again; and the day a report was
published. ``board_text`` fetches the text of a notice, ``board_day`` finds the day in it.
"""
from __future__ import annotations

import re
from datetime import date
from typing import List, Optional, Tuple

from core.facts.model import SOURCE_DAYS, ResultsDay
from core.facts.web import TEXT_GAP, Refused, get_json, get_table
from core.market.instruments import parse
from core.provider_errors import ERR_PARSE

TEXTS = 'https://np-cnotice-stock.eastmoney.com/api/content/ann'
PERIODS = 8                              # two years of reports, the newest first
VERSIONS = (('FIRST_APPOINT_DATE', ''), ('FIRST_CHANGE_DATE', 'change1'), ('SECOND_CHANGE_DATE', 'change2'),
            ('THIRD_CHANGE_DATE', 'change3'))
PUBLISHED = 'ACTUAL_PUBLISH_DATE'
PERIOD_ENDS = frozenset({'03-31', '06-30', '09-30', '12-31'})


def day_of(value) -> Optional[str]:
    """``2027-03-27 00:00:00`` as ``2027-03-27``, None for nothing; ``Refused`` for what is no day."""
    if value in (None, ''):
        return None
    try:
        return date.fromisoformat(value[:10]).isoformat()
    except (TypeError, ValueError):
        raise Refused(ERR_PARSE) from None


def period_of(value) -> str:
    """The end of a report's period; ``Refused`` when it is not the end of a quarter."""
    day = day_of(value)
    if day is None or day[5:] not in PERIOD_ENDS:
        raise Refused(ERR_PARSE)
    return day


def booked(key: str) -> List[ResultsDay]:
    """The booked and the published days of a mainland company's last reports, oldest period first. ``Refused`` without an answer."""
    code = parse(key).code
    rows = get_table('RPT_PUBLIC_BS_APPOIN', f'(SECURITY_CODE="{code}")', newest_by='REPORT_DATE', rows=PERIODS,
                     columns=('SECURITY_CODE', 'REPORT_DATE', *(column for column, _ in VERSIONS), PUBLISHED))
    found = []
    for row in rows:
        if row.get('SECURITY_CODE') != code:
            raise Refused(ERR_PARSE)
        period = period_of(row.get('REPORT_DATE'))
        versions = [(day_of(row.get(column)), 'booked', place) for column, place in VERSIONS]
        found.append((period, [ResultsDay(key, period, day, sure, SOURCE_DAYS, place)
                               for day, sure, place in (*versions, (day_of(row.get(PUBLISHED)), 'published', '')) if day]))
    return [day for _, days in sorted(found, key=lambda pair: pair[0]) for day in days]


# -- Hong Kong --------------------------------------------------------------------------------------------

DIGITS = {'零': 0, '〇': 0, '○': 0, 'Ｏ': 0, 'O': 0, '一': 1, '二': 2, '三': 3, '四': 4, '五': 5, '六': 6, '七': 7, '八': 8, '九': 9}
_ZERO = '零〇○ＯO'
_DAY = (rf'((?:20\d\d|二[{_ZERO}][{_ZERO}一二三四五六七八九]{{2}})年(?:\d{{1,2}}|[一二三四五六七八九十]{{1,2}})月'
        rf'(?:\d{{1,2}}|[一二三四五六七八九十廿卅]{{1,3}})日)')
# The place of the meeting may stand between the day and the verb.
MEETING = re.compile(rf'(?:[將将][於于]|謹?[定訂订][於于]){_DAY}[^。；]{{0,80}}?(?:舉行|召開|举行|召开)')
BOARD, SHAREHOLDERS = re.compile('董事[會会局]'), re.compile('^.{0,8}股[東东]')
SENTENCE_ENDS = '[。；]'


def board_text(source_id: str) -> Tuple[str, Optional[int]]:
    """``(text of the first page, how many pages)`` of an announcement; the text is empty while the source has only the file."""
    data = get_json(TEXTS, dict(art_code=source_id, client_source='web', page_index=1), gap=TEXT_GAP).get('data')
    if not isinstance(data, dict) or data.get('art_code', source_id) != source_id:
        raise Refused(ERR_PARSE)
    text = data.get('notice_content')
    if text is not None and not isinstance(text, str):
        raise Refused(ERR_PARSE)
    pages = data.get('page_size')
    return text or '', pages if type(pages) is int else None


def _number(text: str) -> int:
    """``18``, ``二六`` (digits one by one) or ``二十六`` (counted) as a number."""
    if text.isdecimal():
        return int(text)
    text = text.replace('廿', '二十').replace('卅', '三十')
    if '十' not in text:
        return int(''.join(str(DIGITS[sign]) for sign in text))
    tens, ones = text.split('十', 1)
    return (DIGITS[tens] if tens else 1) * 10 + (DIGITS[ones] if ones else 0)


def board_day(text: str) -> Optional[date]:
    """The day of the meeting a notice announces (「將於二零二六年八月十八日（星期二）舉行」), or None when it is not found."""
    text = re.sub(r'\s+', '', text)
    for found in MEETING.finditer(text):
        before = re.split(SENTENCE_ENDS, text[:found.start()])[-1]
        behind = re.split(SENTENCE_ENDS, text[found.end():])[0]
        if BOARD.search(before + behind) and not SHAREHOLDERS.search(behind):
            try:
                return date(*(_number(part) for part in re.split('[年月日]', found.group(1))[:3]))
            except (ValueError, KeyError):
                return None
    return None
