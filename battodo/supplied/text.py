"""A supplied title, and the checks of a text on one line."""

import re
from unicodedata import category

from ..list_header import PARKED_MARKER
from ..parser import FIELD_START_RE
from ..refusal import RefusalError


class SuppliedTitle:
    """A title a caller supplies to a write, read before any write."""

    def __init__(self, text: str) -> None:
        self._raw_text = text

    @property
    def checked(self) -> str:
        """The title, without its outer spaces.

        Raises
        ------
        RefusalError
            The title as given is refused as a `PlainText`, or holds only
            white space, checked in that order.
        """
        if not self._stripped:
            raise RefusalError(
                f'title must hold text, not {self._raw_text!r}', field='title'
            )
        return self._stripped

    @property
    def _stripped(self) -> str:
        """The title, on one line with no field, without its outer spaces."""
        return PlainText('title', self._raw_text, 'title').checked.strip()


class SuppliedListTitle:
    """A title a caller supplies for a list, read before any write."""

    def __init__(self, text: str) -> None:
        self._raw_text = text

    @property
    def checked(self) -> str:
        """The title, without its outer spaces.

        Raises
        ------
        RefusalError
            The title is refused as a `SuppliedTitle`, or holds the parked
            marker, which a comment in the title line uses to park the list.
        """
        if PARKED_MARKER in self._title:
            raise RefusalError(
                f'title must hold no parked marker {PARKED_MARKER!r}, '
                f'not {self._title!r}',
                field='title',
            )
        return self._title

    @property
    def _title(self) -> str:
        """The title, checked as the title of a task is."""
        return SuppliedTitle(self._raw_text).checked


class PlainText:
    """A supplied text on one line that must hold no field.

    `name` names the text in a refusal. `field` is the keyword of the text.
    """

    def __init__(self, name: str, text: str, field: str) -> None:
        self._name = name
        self._raw_text = text
        self._field = field

    @property
    def checked(self) -> str:
        """The text as given.

        Raises
        ------
        RefusalError
            The text is refused as a `LineText`, or holds the start of a
            known field, checked in that order. The parser reads a field
            wherever one starts on a task line.
        """
        if self._marker is not None:
            raise RefusalError(
                f'{self._name} must hold no field marker '
                f'{self._marker.group()!r}, not {self._raw_text!r}',
                field=self._field,
            )
        return self._line

    @property
    def _marker(self) -> re.Match[str] | None:
        """The first start of a field in the text, or None without one."""
        return FIELD_START_RE.search(self._line)

    @property
    def _line(self) -> str:
        """The text, on one line."""
        return LineText(self._name, self._raw_text, self._field).checked


class LineText:
    """A supplied text that must hold no control character.

    `name` names the text in a refusal. `field` is the keyword of the text.
    """

    def __init__(self, name: str, text: str, field: str) -> None:
        self._name = name
        self._raw_text = text
        self._field = field

    @property
    def checked(self) -> str:
        """The text as given, on one line.

        Raises
        ------
        RefusalError
            The text holds a line feed or a carriage return, or another
            control character, checked in that order. A line break ends
            a task line when the list is read again.
        """
        if self._refused_kind is not None:
            raise RefusalError(
                f'{self._name} must hold no {self._refused_kind}, '
                f'not {self._raw_text!r}',
                field=self._field,
            )
        return self._raw_text

    @property
    def _refused_kind(self) -> str | None:
        """What the text must not hold, or None for a text without it."""
        if '\n' in self._raw_text or '\r' in self._raw_text:
            return 'line break'
        return control_kind(self._raw_text)


def control_kind(text: str) -> str | None:
    """What a refusal calls the first control character of a text.

    Parameters
    ----------
    text : str
        A supplied text.

    Returns
    -------
    str or None
        `tab`, or `control character` with the code point. None for a text
        without one.
    """
    for character in text:
        if character == '\t':
            return 'tab'
        if category(character) == 'Cc':
            return f'control character U+{ord(character):04X}'
    return None
