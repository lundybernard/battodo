"""The attributes that a caller supplies for an event."""

import re

from ..refusal import RefusalError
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
    key `note` and never runs through the split. `note_field` is the keyword
    that gave the note.
    """

    def __init__(
        self, text: str | None, note: str | None, note_field: str = 'note'
    ) -> None:
        self._raw_text = text
        self._raw_note = note
        self._note_field = note_field

    @property
    def checked(self) -> dict[str, str]:
        """Each key against its value, in the order given.

        Raises
        ------
        RefusalError
            A key is outside the grammar, a value is empty or is refused
            as a `LineText`, or a key is given twice.
        """
        checked: dict[str, str] = {}
        for pair in self._pairs:
            key, value = pair.checked
            if key in checked:
                raise RefusalError(
                    f'attribute {key!r} is given twice', field=pair.field
                )
            checked[key] = value
        return checked

    @property
    def _pairs(self) -> list['AttributePair']:
        """Each segment split at its first `=`, then the note.

        Raises
        ------
        RefusalError
            A segment holds no `=`.
        """
        if self._raw_note is None:
            return self._segment_pairs
        return [
            *self._segment_pairs,
            AttributePair(NOTE_KEY, self._raw_note, self._note_field),
        ]

    @property
    def _segment_pairs(self) -> list['AttributePair']:
        """Each segment split at its first `=`, in the order given."""
        return [
            AttributePair(*AttributeSegment(segment).pair, 'attrs')
            for segment in self._segments
        ]

    @property
    def _segments(self) -> list[str]:
        """The `key=value` segments of `text`, or none without it."""
        if self._raw_text is None:
            return []
        return ATTRIBUTE_SEPARATOR.split(self._raw_text)


class AttributePair:
    """One key against its value, as the caller gave them."""

    def __init__(self, key: str, value: str, field: str) -> None:
        self._raw_key = key
        self._raw_value = value
        self.field = field

    @property
    def checked(self) -> tuple[str, str]:
        """The key against its value.

        Raises
        ------
        RefusalError
            The key is outside the grammar, or the value is empty or
            is refused as a `LineText`, checked in that order.
        """
        if not ATTRIBUTE_KEY.fullmatch(self._raw_key):
            raise RefusalError(
                'attribute key must be a lowercase identifier, '
                f'not {self._raw_key!r}',
                field=self.field,
            )
        if not self._raw_value:
            raise RefusalError(
                f'attribute {self._raw_key!r} must hold a value',
                field=self.field,
            )
        text = LineText(
            f'attribute {self._raw_key!r}', self._raw_value, self.field
        )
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
        RefusalError
            The segment holds no `=`.
        """
        key, sign, value = self._raw_text.partition('=')
        if not sign:
            raise RefusalError(
                f'attribute must read key=value, not {self._raw_text!r}',
                field='attrs',
            )
        return key, value
