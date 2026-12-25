"""The text that the terminal UI shows. This module imports no Textual."""

import re

# In order: the control characters, the tab and the line feed included; the
# direction marks and the line separators; the surrogates.
_UNSAFE = re.compile(
    r'[\x00-\x1f\x7f-\x9f'
    r'\u061c\u200e\u200f\u2028-\u202e\u2066-\u2069'
    r'\ud800-\udfff]'
)
# The same characters, but for the tab and the line feed.
_UNSAFE_IN_LINES = re.compile(rf'(?![\t\n]){_UNSAFE.pattern}')
_REPLACEMENT = '\N{REPLACEMENT CHARACTER}'


def one_line(text: str) -> str:
    """Replace each character that can end the line or steer a terminal.

    Parameters
    ----------
    text : str
        Text from outside the program, such as a path or an error message.

    Returns
    -------
    str
        The text on one line, with U+FFFD for each replaced character.
    """
    return _UNSAFE.sub(_REPLACEMENT, text)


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
    return _UNSAFE_IN_LINES.sub(_REPLACEMENT, text)
