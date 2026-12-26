"""The text that the terminal UI shows. This module imports no Textual."""

import re
from unicodedata import category

# In order: the control characters, the tab and the line feed included; the
# direction marks and the line separators; the surrogates; the characters
# that show nothing.
_HIDDEN = (
    r'\x00-\x1f\x7f-\x9f'
    r'\u061c\u200e\u200f\u2028-\u202e'
    r'\ud800-\udfff'
    r'\xad\u034f\u115f\u1160\u17b4\u17b5\u180b-\u180f\u200b\u200d'
    r'\u2060-\u206f\u3164\ufe00-\ufe0d\ufeff\uffa0\ufff0-\ufffb'
    r'\U00013430-\U0001343f\U0001bca0-\U0001bca3\U0001d173-\U0001d17a'
    r'\U000e0000-\U000e0fff'
)
# The letters that a joiner or a non-joiner can stand between: the scripts
# from Arabic to Greek Extended, those of India among them, but for the
# characters of `_HIDDEN`.
_LETTERS = r'\u0600-\u061b\u061d-\u115e\u1161-\u17b3\u17b6-\u180a\u1810-\u1fff'
# The symbols that a joiner combines into one emoji.
_SYMBOLS = r'\u2190-\u2bff\ufe0f\U0001f000-\U0001faff'
# The blocks that hold the characters with an emoji form, and the single ones
# outside them.
_SELECTED = (
    r'\xa9\xae\u203c\u2049\u2122\u2139\u2190-\u2bff'
    r'\u3030\u303d\u3297\u3299\U0001f000-\U0001f3fa\U0001f400-\U0001faff'
)
_TONES = r'\U0001f3fb-\U0001f3ff'
# The blocks that hold the emoji with a skin tone, and the single ones outside
# them.
_TONED = r'\u261d\u26f9\u270a-\u270d\U0001f385-\U0001f3fa\U0001f400-\U0001faff'
# Each run of marks without a width of their own. An ordinary word of Burmese
# holds five marks in a row, so the marks with a width do not count. No block
# from U+1F000 on holds a mark, but for the selectors of `_HIDDEN`.
_MARK_RUNS = ''.join(
    character if category(character) in ('Mn', 'Me') else ' '
    for code in range(0x1F000)
    for character in chr(code)
).split()
_MARK_RANGES = [f'{run[0]}-{run[-1]}' for run in _MARK_RUNS]
# The vowels and the finals of Hangul, which have no width either.
_JAMO = r'\u1161-\u11ff\ud7b0-\ud7fb'
_MARKS = _JAMO + ''.join(_MARK_RANGES)
# Each character that `_UNSAFE` can replace. A search tries each range above
# U+FFFF in turn, so one wide range stands there for those of the marks.
_SUSPECTS = (
    rf'{_HIDDEN}{_TONES}{_JAMO}\u200c\ufe0e\ufe0f\U00010000-\U0001efff'
) + ''.join(
    marks
    for marks in _MARK_RANGES
        if marks < '\U00010000'
)  # fmt: skip

# A joiner that a screen can leave out, because its neighbours stay readable
# side by side. Textual counts no width for the character after a joiner.
_JOINER = re.compile(
    rf'\u200d(?<=[{_LETTERS}{_SYMBOLS}]\u200d)(?=[{_LETTERS}{_SYMBOLS}])'
)
# In order: a hidden character; a non-joiner, a selector and a skin tone out of
# place; each mark after four in a row, where `_SUSPECTS` is the quick test.
_UNSAFE = re.compile(
    rf'[{_SUSPECTS}](?:'
    rf'(?<=[{_HIDDEN}])'
    rf'|(?<=\u200c)(?!(?<=[{_LETTERS}].)[{_LETTERS}])'
    rf'|(?<=[\ufe0e\ufe0f])(?<![{_SELECTED}].)(?!(?<=[#*0-9].)\u20e3)'
    rf'|(?<=[{_TONES}])(?<![{_TONED}].)'
    rf'|(?<=[{_SUSPECTS}]{{5}})(?<=[{_MARKS}\u200c]{{4}}[{_MARKS}]))'
)
# The same characters, but for the tab and the line feed.
_UNSAFE_IN_LINES = re.compile(rf'{_UNSAFE.pattern}(?<![\t\n])')
_REPLACEMENT = '\N{REPLACEMENT CHARACTER}'


def one_line(text: str) -> str:
    """Replace each character that a screen cannot show as it is.

    Such a character ends the line, steers a terminal, or shows nothing. The
    text stays readable: a joiner inside an emoji or a word goes without a
    replacement, and a non-joiner inside a word stays.

    Parameters
    ----------
    text : str
        Text from outside the program, such as a path or an error message.

    Returns
    -------
    str
        The text on one line, with U+FFFD for each replaced character.
    """
    return in_place(_JOINER.sub('', text))


def in_place(text: str) -> str:
    """Replace what `one_line` replaces, one character for each character.

    A position in the text is then the same position on the screen. A joiner
    gets a replacement too.
    """
    return _UNSAFE.sub(_REPLACEMENT, text)


def in_place_lines(text: str) -> str:
    """Do what `in_place` does, but keep the lines and the tabs."""
    return _UNSAFE_IN_LINES.sub(_REPLACEMENT, text)


def many_lines(text: str) -> str:
    """Replace what `one_line` replaces, but keep the lines and the tabs.

    Parameters
    ----------
    text : str
        Text that can hold several lines: a description or a note.

    Returns
    -------
    str
        The text, with its line feeds and its tabs.
    """
    return in_place_lines(_JOINER.sub('', text))


def shortened(text: str, limit: int) -> str:
    """The start and the end of a text that is longer than `limit`.

    A message ends with what the user does next, so its end stays. Filter
    the result, because a cut can part two characters that belong together.
    """
    if len(text) <= limit:
        return text
    half = limit // 2
    return f'{text[:half]}…{text[-half:]}'


def error_text(error: Exception) -> str:
    """The text of an error, or its type where it has no text."""
    return str(error) or type(error).__name__
