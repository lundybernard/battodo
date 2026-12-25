"""The title and the parked mark, in the lines of a list outside its tasks."""

from itertools import takewhile
from re import MULTILINE, compile, escape

from .parser import FENCE_RE, OPEN_HEADING

_TITLE_START = '# '
# A comment that starts with this marker parks a list, on a line outside its
# tasks. The journal holds the parked state after the import (ADR 0042).
PARKED_MARKER = 'battodo:parked'
_MARKED_RE = compile(rf'<!--\s*{PARKED_MARKER}')
# The parked mark, as btodo writes it and takes it out.
PARKED_COMMENT = f'<!-- {PARKED_MARKER} -->'
_MARK = escape(PARKED_COMMENT)
# A line that is only the mark goes with the empty line above it, or else
# with the empty line below it. An empty last line stays, because it can be
# the line break that ends the file.
_MARK_RE = compile(
    rf'\n\n{_MARK}$|\n{_MARK}(?:\n(?=\n))?$| ?{_MARK}', MULTILINE
)
# The open heading or a code fence. No line below it is the title.
_TITLE_END_RE = compile(rf'\s*({OPEN_HEADING}\s*$|{FENCE_RE.pattern})')


class ListHeader:
    """The lines before or after the tasks of a list.

    Each result is a new list of lines. The lines given stay as they are.
    """

    def __init__(self, lines: list[str]) -> None:
        self._lines = lines

    @property
    def title(self) -> str | None:
        """The text of the title line, or None without such a line."""
        if not self._title_line:
            return None
        return _MARK_RE.sub('', self._title_line[len(_TITLE_START) :]).strip()

    @property
    def _title_line(self) -> str:
        """The title line, or '' without one."""
        if self._title_index is None:
            return ''
        return self._lines[self._title_index]

    @property
    def _title_index(self) -> int | None:
        """The index of the first title line, or None."""
        indices = (
            index
            for index, line in enumerate(self._title_area)
                if line.startswith(_TITLE_START)
        )  # fmt: skip
        return next(indices, None)

    @property
    def _title_area(self) -> list[str]:
        """The lines that can hold the title, from the first one."""
        area = takewhile(
            lambda line: not _TITLE_END_RE.match(line), self._lines
        )
        return list(area)

    def titled(self, title: str) -> list[str]:
        """The lines with `title` in the title line, or in a new first line."""
        if self._title_index is None:
            return [f'{_TITLE_START}{title}', '', *self._lines]
        lines = [*self._lines]
        lines[self._title_index] = f'{_TITLE_START}{title}{self._title_mark}'
        return lines

    @property
    def _title_mark(self) -> str:
        """The mark that keeps a list parked by its title line, or ''."""
        if _MARKED_RE.search(self._title_line):
            return f' {PARKED_COMMENT}'
        return ''

    @property
    def parked(self) -> list[str]:
        """The lines with the parked mark, which goes below the title."""
        # The merged journals of two hosts can park a list twice.
        if any(PARKED_COMMENT in line for line in self._lines):
            return [*self._lines]
        if self._title_index is None:
            return [PARKED_COMMENT, '', *self._lines]
        return [
            *self._lines[: self._title_index + 1],
            '',
            PARKED_COMMENT,
            *self._lines[self._title_index + 1 :],
        ]

    @property
    def unparked(self) -> list[str]:
        """The lines without a parked mark."""
        # The first part is the empty text before the first line break.
        return _MARK_RE.sub('', self._text).split('\n')[1:]

    @property
    def _text(self) -> str:
        """The lines as one text, with a line break before each line."""
        return ''.join(f'\n{line}' for line in self._lines)

    @property
    def marked_lines(self) -> list[str]:
        """Each line that holds a parked mark, in any form of the comment."""
        return [line for line in self._lines if _MARKED_RE.search(line)]
