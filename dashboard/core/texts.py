"""The language of what the backend says to the interface.

The Chinese text stays in the code and is the key, as in the web interface (dashboard/frontend/src/lib/i18n.ts):
``msg('没有 {ticker} 的日线', ticker=ticker)`` is the Chinese text, an ordinary ``str`` for everything that compares,
stores or prints it, and it remembers the template and the values. Only when an answer to an English page is written
(``backend/language.py``, for a request with ``X-Tracker-Language: en``) are these texts exchanged for the English of
``core/texts_en.py``. Everything else in the answer is a plain ``str`` and stays as it is: names, notes, and what was
stored earlier. Without the header, and in the database, the notifications and Feishu, the text is Chinese.

Write whole sentences and pass the values by name. An f-string, a slice or ``str.replace`` around a ``msg`` gives plain
Chinese; ``+``, ``join`` and ``format`` keep what is needed to translate it.
"""
from __future__ import annotations

import re
from contextvars import ContextVar
from functools import lru_cache
from typing import Any, Callable, Iterable, Mapping

LANGUAGES = ('zh', 'en')
#: The language of the answer being made; ``backend/language.py`` sets it for one request.
current: ContextVar[str] = ContextVar('tracker_language', default='zh')

#: Fields the interface also reads as a code or stores in the ledger: an English answer has the Chinese text beside them.
ORIGINALS = frozenset({'reason', 'estimated_reason', 'estimated_detail', 'withheld_reason', 'basis', 'detail',
                       'messages', 'category_label'})     # the rows of an import

#: ``{name}``, or ``{name:one|many}``: a word chosen by whether the value is 1.
_SLOT = re.compile(r'\{(\w+)(?::([^{}|]*)\|([^{}|]*))?\}')


def _fill(template: str, values: Mapping[str, str]) -> str:
    def put(match: re.Match) -> str:
        name, one, many = match.groups()
        if name not in values:
            return match.group(0)
        if one is None:
            return values[name]
        return one if values[name] == '1' else many
    return _SLOT.sub(put, template)


def _value(value: Any) -> str:
    if isinstance(value, Msg):
        return value
    return str(value) if isinstance(value, BaseException) else format(value)


class Msg(str):
    """A Chinese text that can still be translated. ``key`` is its template, or None when it is the texts of ``parts``."""

    __slots__ = ('key', 'values', 'parts')

    def __new__(cls, text: str, key: str | None = None, values: Mapping[str, str] | None = None,
                parts: tuple[str, ...] = ()) -> 'Msg':
        self = super().__new__(cls, text)
        self.key, self.values, self.parts = key, dict(values or {}), parts
        return self

    def __str__(self) -> 'Msg':
        # str(exc) gives back what the exception was made with.
        return self

    def __reduce__(self):
        return Msg, (self.plain(), self.key, self.values, self.parts)

    def plain(self) -> str:
        return str.__str__(self)

    def format(self, *args: Any, **values: Any) -> str:
        if args or self.key is None or self.values:
            return self.plain().format(*args, **values)
        return msg(self.key, **values)

    def __add__(self, other: Any) -> 'Msg':
        return _parts(self, other) if isinstance(other, str) else NotImplemented

    def __radd__(self, other: Any) -> 'Msg':
        return _parts(other, self) if isinstance(other, str) else NotImplemented

    def join(self, texts: Iterable[str]) -> 'Msg':
        out: list[str] = []
        for text in texts:
            out += [self, text] if out else [text]
        return _parts(*out)


def _parts(*texts: str) -> Msg:
    return Msg(''.join(texts), parts=tuple(texts))


def msg(template: str, /, **values: Any) -> Msg:
    """The Chinese ``template`` with ``values`` in its ``{name}`` slots."""
    shown = {name: _value(value) for name, value in values.items()}
    return Msg(_fill(template, shown), template, shown)


def templates_of(*functions: Callable) -> tuple[str, ...]:
    """The templates these functions pass to ``msg``."""
    from core.texts_en import ENGLISH
    return tuple(dict.fromkeys(text for function in functions for text in function.__code__.co_consts
                               if isinstance(text, str) and text in ENGLISH))


def swapped(text: str, old: str, new: str) -> str:
    """``text`` with ``new`` for ``old``, still translatable: only what was filled in changes, never a template."""
    if not isinstance(text, Msg):
        return text.replace(old, new) if old else text
    if text.key is None:
        return _parts(*(swapped(part, old, new) for part in text.parts)) if text.parts else text
    return msg(text.key, **{name: swapped(value, old, new) for name, value in text.values.items()})


def without(text: str, template: str) -> str:
    """``text`` with only what stands in the ``{text}`` slot wherever it was made with ``template``, still translatable."""
    if not isinstance(text, Msg):
        return text
    if text.key is None:
        return _parts(*(without(part, template) for part in text.parts)) if text.parts else text
    if text.key == template:
        return without(text.values['text'], template)
    return msg(text.key, **{name: without(value, template) for name, value in text.values.items()})


def recognised(text: str, templates: Iterable[str]) -> str:
    """The ``msg`` that a text stored as plain Chinese was made with, when it is one of ``templates``; else the text."""
    literal = lambda template: len(_SLOT.sub('', template))     # noqa: E731
    templates = sorted(templates, key=literal, reverse=True)
    for template in templates:
        match = re.fullmatch(_pattern(template), text, re.DOTALL)
        if match:
            return msg(template, **{name: recognised(value, templates) for name, value in match.groupdict().items()})
    listed = text.split('、')
    if len(listed) > 1 and all(item in templates for item in listed):
        return msg('、').join(map(msg, listed))
    return text


@lru_cache(maxsize=256)
def _pattern(template: str) -> str:
    out, at, seen = '', 0, set()
    for slot in _SLOT.finditer(template):
        name = slot[1]
        out += re.escape(template[at:slot.start()]) + (f'(?P={name})' if name in seen else f'(?P<{name}>.*?)')
        at = slot.end()
        seen.add(name)
    return out + re.escape(template[at:])


def packed(text: str) -> Any:
    """``text`` as JSON that ``unpacked`` makes a ``msg`` of again, for the few texts shown long after they were made."""
    if not isinstance(text, Msg):
        return text
    if text.key is None:
        return {'parts': [packed(part) for part in text.parts]}
    return {'key': text.key, 'values': {name: packed(value) for name, value in text.values.items()}}


def unpacked(stored: Any) -> str:
    if isinstance(stored, str):
        return stored
    if 'parts' in stored:
        return _parts(*map(unpacked, stored['parts']))
    return msg(stored['key'], **{name: unpacked(value) for name, value in stored['values'].items()})


def texts_of(content: Any) -> Any:
    """The ``packed`` texts of ``content`` by their place in it, or None: what to keep beside content stored as JSON (which
    holds the Chinese words only), so that ``with_texts`` can make them translatable again."""
    if isinstance(content, Msg):
        return packed(content)
    if isinstance(content, Mapping):
        items: Iterable = content.items()
    elif isinstance(content, (list, tuple)):
        items = enumerate(content)
    else:
        return None
    found = {str(name): texts for name, texts in ((name, texts_of(item)) for name, item in items) if texts is not None}
    return found or None


def with_texts(content: Any, texts: Any) -> Any:
    """Stored ``content`` with the texts that ``texts_of`` kept in their places. A text that was not kept, or whose record
    is damaged or says something else than what is stored, stays as it is stored, in Chinese."""
    if not isinstance(texts, Mapping):
        return content
    if isinstance(content, str):
        try:
            text = unpacked(texts)
        except (KeyError, TypeError, ValueError, AttributeError, RecursionError):
            return content
        return text if text == content else content
    if isinstance(content, Mapping):
        return {name: with_texts(item, texts.get(name)) for name, item in content.items()}
    if isinstance(content, list):
        return [with_texts(item, texts.get(str(index))) for index, item in enumerate(content)]
    return content


def kept(text: str, shown: str) -> str:
    """``text`` itself when ``shown`` (cut, stripped) says the same, so that a ``msg`` stays one; else ``shown``."""
    return text if shown == text else shown


# ---------------------------------------------------------------------------------------------
# Into the language of a request


def english(text: str) -> str:
    """The English of a ``msg``; any other text, and one without English, as it is."""
    if not isinstance(text, Msg):
        return text
    if text.key is None:
        return _sentence(english(part) for part in text.parts)
    from core.texts_en import ENGLISH
    template = ENGLISH.get(text.key)
    if template is None:
        return text.plain()
    return _fill(template, {name: english(value) for name, value in text.values.items()})


def _sentence(texts: Iterable[str]) -> str:
    """Texts one after the other. Chinese needs no space after a full stop; English does."""
    out = ''
    for text in texts:
        if out and text and out[-1] in '.,;:!?)' and (text[0].isalnum() or text[0] in '“('):
            out += ' '
        out += text
    return out


def spoken(content: Any) -> Any:
    """``content`` of an answer in the language of the request; the same object when that is Chinese."""
    return _translated(content) if current.get() == 'en' else content


def _translated(value: Any) -> Any:
    if isinstance(value, Msg):
        return english(value)
    if isinstance(value, Mapping):
        out = {}
        for key, item in value.items():
            out[key] = _translated(item)
            if key in ORIGINALS:
                if isinstance(item, Msg):
                    out[f'{key}_original'] = item.plain()
                elif isinstance(item, list) and any(isinstance(text, Msg) for text in item):
                    out[f'{key}_original'] = [text.plain() if isinstance(text, Msg) else text for text in item]
        return out
    if isinstance(value, (list, tuple)):
        return [_translated(item) for item in value]
    return value
