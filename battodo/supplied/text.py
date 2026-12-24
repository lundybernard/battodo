"""A supplied title, and the checks of a text on one line."""

import re

from ..list_header import PARKED_MARKER
from ..parser import FIELD_START_RE


class SuppliedTitle:
    """A title a caller supplies to a write, read before any write."""

    def __init__(self, text: str) -> None:
        self._raw_text = text

    @property
    def checked(self) -> str:
        """The title, without its outer spaces.

        Raises
        ------
        ValueError
            The title as given is refused as a `PlainText`.
        """
        return PlainText('title', self._raw_text).checked.strip()


class SuppliedListTitle:
    """A title a caller supplies for a list, read before any write."""

    def __init__(self, text: str) -> None:
        self._raw_text = text

    @property
    def checked(self) -> str:
        """The title, without its outer spaces.

        Raises
        ------
        ValueError
            The title is refused as a `SuppliedTitle`, or holds the parked
            marker, which parks the list wherever it stands.
        """
        if PARKED_MARKER in self._title:
            raise ValueError(
                f'title must hold no parked marker {PARKED_MARKER!r}, '
                f'not {self._title!r}'
            )
        return self._title

    @property
    def _title(self) -> str:
        """The title, checked as the title of a task is."""
        return SuppliedTitle(self._raw_text).checked


class PlainText:
    """A supplied text on one line that must hold no field.

    `name` names the text in a refusal.
    """

    def __init__(self, name: str, text: str) -> None:
        self._name = name
        self._raw_text = text

    @property
    def checked(self) -> str:
        """The text as given.

        Raises
        ------
        ValueError
            The text is refused as a `LineText`, or holds the start of a
            known field, checked in that order. The parser reads a field
            wherever one starts on a task line.
        """
        if self._marker is not None:
            raise ValueError(
                f'{self._name} must hold no field marker '
                f'{self._marker.group()!r}, not {self._raw_text!r}'
            )
        return self._line

    @property
    def _marker(self) -> re.Match[str] | None:
        """The first start of a field in the text, or None without one."""
        return FIELD_START_RE.search(self._line)

    @property
    def _line(self) -> str:
        """The text, on one line."""
        return LineText(self._name, self._raw_text).checked


class LineText:
    """A supplied text that must hold no line break.

    `name` names the text in a refusal.
    """

    def __init__(self, name: str, text: str) -> None:
        self._name = name
        self._raw_text = text

    @property
    def checked(self) -> str:
        """The text as given, on one line.

        Raises
        ------
        ValueError
            The text holds a line feed or a carriage return. Either ends
            a task line when the list is read again.
        """
        if '\n' in self._raw_text or '\r' in self._raw_text:
            raise ValueError(
                f'{self._name} must hold no line break, not {self._raw_text!r}'
            )
        return self._raw_text
