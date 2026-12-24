"""The attributes that a caller supplies for an event."""

import re

from .text import LineText

# An attribute key: a letter, then letters, digits or underscores.
ATTRIBUTE_KEY = re.compile(r'[a-z][a-z0-9_]*')
# The one place `--attrs` splits: a comma, spaces or tabs, then the next
# `key=`. A line break does not split, so the value refuses it.
ATTRIBUTE_SEPARATOR = re.compile(rf',[ \t]*(?={ATTRIBUTE_KEY.pattern}=)')
# The key the text of `--note` enters the attributes under.
NOTE_KEY = 'note'


class SuppliedAttributes:
    """The attributes a caller supplies to a write, read before any write.

    `text` holds `key=value` segments. The text of `note` enters as the
    key `note` and never runs through the split.
    """

    def __init__(self, text: str | None, note: str | None) -> None:
        self._raw_text = text
        self._raw_note = note

    @property
    def checked(self) -> dict[str, str]:
        """Each key against its value, in the order given.

        Raises
        ------
        ValueError
            A key is outside the grammar, a value is empty or holds a
            line break, or a key is given twice.
        """
        checked: dict[str, str] = {}
        for pair in self._pairs:
            key, value = AttributePair(*pair).checked
            if key in checked:
                raise ValueError(f'attribute {key!r} is given twice')
            checked[key] = value
        return checked

    @property
    def _pairs(self) -> list[tuple[str, str]]:
        """Each segment split at its first `=`, then the note.

        Raises
        ------
        ValueError
            A segment holds no `=`.
        """
        if self._raw_note is None:
            return self._segment_pairs
        return [*self._segment_pairs, (NOTE_KEY, self._raw_note)]

    @property
    def _segment_pairs(self) -> list[tuple[str, str]]:
        """Each segment split at its first `=`, in the order given."""
        return [AttributeSegment(segment).pair for segment in self._segments]

    @property
    def _segments(self) -> list[str]:
        """The `key=value` segments of `text`, or none without it."""
        if self._raw_text is None:
            return []
        return ATTRIBUTE_SEPARATOR.split(self._raw_text)


class AttributePair:
    """One key against its value, as the caller gave them."""

    def __init__(self, key: str, value: str) -> None:
        self._raw_key = key
        self._raw_value = value

    @property
    def checked(self) -> tuple[str, str]:
        """The key against its value.

        Raises
        ------
        ValueError
            The key is outside the grammar, or the value is empty or
            holds a line break, checked in that order.
        """
        if not ATTRIBUTE_KEY.fullmatch(self._raw_key):
            raise ValueError(
                'attribute key must be a lowercase identifier, '
                f'not {self._raw_key!r}'
            )
        if not self._raw_value:
            raise ValueError(f'attribute {self._raw_key!r} must hold a value')
        text = LineText(f'attribute {self._raw_key!r}', self._raw_value)
        return self._raw_key, text.checked


class AttributeSegment:
    """One `key=value` segment of the attributes a caller supplies."""

    def __init__(self, text: str) -> None:
        self._raw_text = text

    @property
    def pair(self) -> tuple[str, str]:
        """The key against its value: the segment split at its first `=`.

        Raises
        ------
        ValueError
            The segment holds no `=`.
        """
        key, sign, value = self._raw_text.partition('=')
        if not sign:
            raise ValueError(
                f'attribute must read key=value, not {self._raw_text!r}'
            )
        return key, value
