"""Property tests for the text that the terminal UI shows."""

from collections.abc import Iterable
from unicodedata import category
from unittest import TestCase
from unittest.mock import Mock

from hypothesis import given
from hypothesis import strategies as st

from battodo.tui.app import TodoApp

# Each range of characters that a screen never shows, beside the controls, the
# line separators, and the surrogates.
HIDDEN = (
    '\xad\xad', '\u034f\u034f', '\u061c\u061c', '\u115f\u1160',
    '\u17b4\u17b5', '\u180b\u180f', '\u200b\u200b', '\u200d\u200f',
    '\u202a\u202e', '\u2060\u206f', '\u3164\u3164', '\ufe00\ufe0d',
    '\ufeff\ufeff', '\uffa0\uffa0', '\ufff0\ufffb', '\U00013430\U0001343f',
    '\U0001bca0\U0001bca3', '\U0001d173\U0001d17a', '\U000e0000\U000e0fff',
)  # fmt: skip
LETTERS = ('\u0600\u1fff',)
SYMBOLS = ('\u2190\u2bff', '\ufe0f\ufe0f', '\U0001f000\U0001faff')
SELECTED = (
    '\xa9\xa9', '\xae\xae', '\u203c\u203c', '\u2049\u2049',
    '\u2122\u2122', '\u2139\u2139', '\u2190\u2bff', '\u3030\u3030',
    '\u303d\u303d', '\u3297\u3297', '\u3299\u3299', '\U0001f000\U0001f3fa',
    '\U0001f400\U0001faff',
)  # fmt: skip
KEYS = ('##', '**', '09')
TONES = ('\U0001f3fb\U0001f3ff',)
TONED = (
    '\u261d\u261d', '\u26f9\u26f9', '\u270a\u270d',
    '\U0001f385\U0001f3fa', '\U0001f400\U0001faff',
)  # fmt: skip
# The vowels and the finals of Hangul.
JAMO = ('\u1161\u11ff', '\ud7b0\ud7fb')
# A joiner, a non-joiner, two selectors, a skin tone, a vowel of Hangul and
# four marks, with the characters that they can follow, and one that shows
# nothing.
JOINING = (
    '\u200c\u200d\ufe0e\ufe0f🏽\u1161\u0301\u064e\u20e3\U0001e944\u061cیक👩❤1a'
)
# Random text seldom holds a character of one of these kinds, or markup.
CHARACTERS = st.one_of(
    st.characters(),
    st.characters(categories=['Cc', 'Zl', 'Zp']),
    st.characters(categories=['Cs']),
    st.sampled_from(HIDDEN).flatmap(
        lambda ends: st.characters(
            min_codepoint=ord(ends[0]), max_codepoint=ord(ends[1])
        )
    ),
    st.sampled_from(JOINING + '[]/\\='),
)
# Random text seldom joins two characters, or holds five marks in a row.
JOINED = st.text(st.sampled_from(JOINING), min_size=1)
PATHS = st.one_of(st.text(CHARACTERS, min_size=1), JOINED)


class TodoAppTests(TestCase):
    """Property tests for battodo.tui.app.TodoApp."""

    @given(PATHS)
    def test_header(t, path: str) -> None:
        session = Mock(spec=['source_dir'], source_dir=path)
        app = TodoApp(session)

        ret = app.format_title(app.title, app.sub_title)

        t.assertEqual(ret.plain, f'battodo — {replaced(path)}')


def replaced(text: str) -> str:
    """The text that a screen shows for `text`."""
    joined = ''.join(
        character
        for place, character in enumerate(text)
            if not joins(text, place)
    )  # fmt: skip
    return ''.join(
        '\ufffd' if steers(joined, place) else character
        for place, character in enumerate(joined)
    )


def joins(text: str, place: int) -> bool:
    """Whether a joiner stands at `place`, between two that it can join."""
    return text[place] == '\u200d' and all(
        within(beside, SYMBOLS) or is_letter(beside)
        for beside in neighbours(text, place)
    )


def steers(text: str, place: int) -> bool:
    """Whether a screen replaces the character at `place` of `text`."""
    before, after = neighbours(text, place)
    if text[place] == '\u200c':
        return not (is_letter(before) and is_letter(after))
    if text[place] in '\ufe0e\ufe0f':
        keycap = within(before, KEYS) and after == '\u20e3'
        return not (keycap or within(before, SELECTED))
    if within(text[place], TONES):
        return not within(before, TONED)
    # A non-joiner between two marks does not start a new row of them.
    row = [
        character == '\u200c' or is_mark(character)
        for character in text[max(place - 4, 0) : place]
    ]
    crowded = is_mark(text[place]) and row == [True] * 4
    return crowded or hidden(text[place])


def neighbours(text: str, place: int) -> tuple[str, str]:
    """The character on each side of `place`, empty at an end of `text`."""
    return text[max(place - 1, 0) : place], text[place + 1 : place + 2]


def hidden(character: str) -> bool:
    """Whether a screen shows `character` in no text."""
    kinds = ('Cc', 'Cs', 'Zl', 'Zp')
    return category(character) in kinds or within(character, HIDDEN)


def is_letter(character: str) -> bool:
    """Whether a joiner can stand beside `character` in a word."""
    return within(character, LETTERS) and not within(character, HIDDEN)


def is_mark(character: str) -> bool:
    """Whether `character` combines with the one before it."""
    return category(character) in ('Mn', 'Me') or within(character, JAMO)


def within(character: str, ranges: Iterable[str]) -> bool:
    """Whether one of `ranges` holds `character`. None holds an empty one."""
    return any(ends[0] <= character <= ends[1] for ends in ranges)
