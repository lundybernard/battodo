"""The values a caller supplies to a write, read before any write.

Each class reads one supplied input and refuses a value that does not
read: the fields, title, description and list an update names, a title,
a description, the fields of a task, and the attributes of an event. A
write object reads them before it writes anything, so a refusal leaves
the source as it was.
"""

import re
from datetime import date

from ..parser import CHECKBOX_RE, FIELD_START_RE, SCHEMA_FIELDS, parse_date
from ..repeat import next_due

# The fields a top-level task owns. SCHEMA.md gives a subtask no `P` of
# its own, because only a top-level task is ranked.
ROOT_ONLY_FIELDS = ('P',)
# The clear token: the value an update names to clear what an option
# writes (ADR 0028). A word of the CLI, not a credential.
CLEAR_TOKEN = 'None'  # noqa: S105
# The fields the clear token clears. Any other field reads it as a value.
CLEARABLE_FIELDS = ('DUE', 'REPEAT', 'TAGS')
# An attribute key: a letter, then letters, digits or underscores.
ATTRIBUTE_KEY = re.compile(r'[a-z][a-z0-9_]*')
# The one place `--attrs` splits: a comma, spaces or tabs, then the next
# `key=`. A line break does not split, so the value refuses it.
ATTRIBUTE_SEPARATOR = re.compile(rf',[ \t]*(?={ATTRIBUTE_KEY.pattern}=)')
# The key the text of `--note` enters the attributes under.
NOTE_KEY = 'note'


class SuppliedEdit:
    """The fields, the title, the description and the list an update names.

    Each value is read before any write. The clear token is decoded here
    alone.
    """

    def __init__(
        self,
        fields: dict[str, str],
        title: str | None,
        description: str | None,
        today: date,
        list_name: str | None,
    ) -> None:
        self._raw_fields = fields
        self._raw_title = title
        self._raw_description = description
        self._today = today
        self.list_name = list_name

    @property
    def changed(self) -> dict[str, str | None]:
        """The named fields, read, a cleared one None.

        A cleared field is not read.

        Raises
        ------
        ValueError
            A supplied value is refused.
        """
        return {**self._supplied.checked, **dict.fromkeys(self._cleared)}

    @property
    def _cleared(self) -> list[str]:
        """The named fields that the clear token clears, in order."""
        return [
            name
            for name, value in self._raw_fields.items()
                if value == CLEAR_TOKEN and name in CLEARABLE_FIELDS
        ]  # fmt: skip

    @property
    def _supplied(self) -> 'SuppliedFields':
        """The named fields to read against the day of the update."""
        return SuppliedFields(self._uncleared, self._today)

    @property
    def _uncleared(self) -> dict[str, str]:
        """The named fields without the cleared ones, which are not read."""
        return {
            name: value
            for name, value in self._raw_fields.items()
                if name not in self._cleared
        }  # fmt: skip

    @property
    def checked_title(self) -> str | None:
        """The named title, read, or None where none is named.

        Raises
        ------
        ValueError
            The title is refused.
        """
        if self._raw_title is None:
            return None
        return SuppliedTitle(self._raw_title).checked

    @property
    def checked_description(self) -> list[str] | None:
        """The lines of the named description, or None where none is named.

        An empty description, or the clear token, holds no line, so it
        clears the description.

        Raises
        ------
        ValueError
            A description line is refused.
        """
        if self._description_text is None:
            return None
        return SuppliedDescription(self._description_text).lines

    @property
    def _description_text(self) -> str | None:
        """The named description, the clear token read as an empty one."""
        if self._raw_description == CLEAR_TOKEN:
            return ''
        return self._raw_description

    def refuse_nested(self, title: str | None) -> None:
        """Refuse a list, or a field the top-level task owns, on a subtask.

        Parameters
        ----------
        title : str | None
            The title of the subtask, as the refusal of a list names it.

        Raises
        ------
        ValueError
            A list or such a field is named, checked in that order.
        """
        if self.list_name is not None:
            raise ValueError(
                f'{title!r} is a subtask: --list moves a top-level task, '
                'and its subtasks with it'
            )
        self._supplied.refuse_root_fields()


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


class SuppliedDescription:
    """A description a caller supplies to a write, read before any write.

    Each line of the text is one description line. An empty text holds
    no line, so an update that supplies one clears the description.
    """

    def __init__(self, text: str) -> None:
        self._raw_text = text

    @property
    def lines(self) -> list[str]:
        """The description lines, each stripped of its indent.

        Raises
        ------
        ValueError
            A line is blank, reads as a task line, a heading or a
            comment, or holds a carriage return. The parser reads such
            a line back as something other than a description line.
        """
        if not self._raw_text:
            return []
        return [
            DescriptionLine(line).text for line in self._raw_text.split('\n')
        ]


class DescriptionLine:
    """One line of a supplied description.

    `_raw_text` holds the line as the caller gave it.
    """

    def __init__(self, text: str) -> None:
        self._raw_text = text

    @property
    def text(self) -> str:
        """The line, stripped of its indent.

        Raises
        ------
        ValueError
            The line has a refusal. The message names the line as the
            caller gave it.
        """
        if self._refusal is not None:
            raise ValueError(
                f'description line {self._raw_text!r} {self._refusal}'
            )
        return self._stripped

    @property
    def _refusal(self) -> str | None:
        """Why the parser reads the line back as no description line.

        A blank line, a task line, a heading or a comment, checked in
        that order, then a carriage return. None for a description line.
        The carriage-return check reads the line as given, because the
        strip removes a trailing one.
        """
        if not self._stripped:
            return 'is blank'
        if CHECKBOX_RE.match(self._stripped):
            return 'reads as a task line'
        if self._stripped.startswith('## '):
            return 'reads as a heading'
        if self._stripped.startswith('<!--'):
            return 'reads as a comment'
        if '\r' in self._raw_text:
            return 'holds a carriage return'
        return None

    @property
    def _stripped(self) -> str:
        """The line without its indent and its trailing white space."""
        return self._raw_text.strip()


class SuppliedFields:
    """The fields a caller supplies to a write, read before any write.

    A `TAGS` string is free-form, so it is refused only where its task
    line does not read it back whole.
    """

    def __init__(self, fields: dict[str, str], today: date) -> None:
        self._raw_fields = fields
        self._today = today

    @property
    def ordered(self) -> dict[str, str]:
        """The fields as read, in SCHEMA.md order."""
        checked = self.checked
        return {
            name: checked[name]
            for name in SCHEMA_FIELDS
                if name in checked
        }  # fmt: skip

    @property
    def checked(self) -> dict[str, str]:
        """The fields, each value read, a due date in ISO form.

        Raises
        ------
        ValueError
            A `P`, `LOE`, `DUE`, `REPEAT` or `TAGS` is refused, checked
            in that order. `RepeatError`, a ValueError, covers a `REPEAT`
            that gives no next date.
        """
        return {**self._raw_fields, **self._given}

    @property
    def _given(self) -> dict[str, str]:
        """Each checked field that is given, as read."""
        return {
            name: value
            for name, value in self._read.items()
                if value is not None
        }  # fmt: skip

    @property
    def _read(self) -> dict[str, str | None]:
        """Each checked field as read, None where none is given."""
        return {
            'P': self._priority,
            'LOE': self._loe,
            'DUE': self._due,
            'REPEAT': self._repeat,
            'TAGS': self._tags,
        }

    @property
    def _priority(self) -> str | None:
        """The `P` value, or None without one.

        Raises
        ------
        ValueError
            The value is not a whole number.
        """
        # `isdecimal`, not `isdigit`: `int` cannot read a superscript digit.
        if (
            self._raw_priority is not None
            and not self._raw_priority.isdecimal()
        ):
            raise ValueError(
                f'P must be a whole number, not {self._raw_priority!r}'
            )
        return self._raw_priority

    @property
    def _raw_priority(self) -> str | None:
        """The `P` value as given, or None without one."""
        return self._raw_fields.get('P')

    @property
    def _loe(self) -> str | None:
        """The `LOE` value, or None without one.

        Raises
        ------
        ValueError
            The value is not a whole number of 1 or more.
        """
        # `isdecimal`, not `isdigit`: `int` cannot read a superscript digit.
        if self._raw_loe is not None and not (
            self._raw_loe.isdecimal() and int(self._raw_loe) >= 1
        ):
            raise ValueError(
                'LOE must be a whole number of 1 or more, '
                f'not {self._raw_loe!r}'
            )
        return self._raw_loe

    @property
    def _raw_loe(self) -> str | None:
        """The `LOE` value as given, or None without one."""
        return self._raw_fields.get('LOE')

    @property
    def _due(self) -> str | None:
        """The `DUE` date in ISO form, or None without one.

        Raises
        ------
        ValueError
            The value does not read as a date.
        """
        if self._raw_due is None:
            return None
        if self._parsed_due is None:
            raise ValueError(f'DUE must be an ISO date, not {self._raw_due!r}')
        # Normalised, not passed through: `date.fromisoformat` accepts
        # more spellings on newer interpreters, and a line's meaning
        # must not depend on which one wrote it.
        return self._parsed_due.isoformat()

    @property
    def _raw_due(self) -> str | None:
        """The `DUE` value as given, or None without one."""
        return self._raw_fields.get('DUE')

    @property
    def _parsed_due(self) -> date | None:
        """The `DUE` value as the parser reads it, or None if it does not."""
        return parse_date(self._raw_due)

    @property
    def _repeat(self) -> str | None:
        """The `REPEAT` value, or None without one.

        Raises
        ------
        ValueError
            The value does not read as a recurrence, its next date passes
            the year 9999, or it is refused as a `LineText`, checked in
            that order. `RepeatError`, a ValueError, covers the first two.
        """
        if self._raw_repeat is None:
            return None
        # Validated by scheduling it and throwing the answer away: the
        # repeat parser is the only definition of a valid spec, and a
        # refused one must fail before a task carries it.
        next_due(self._raw_repeat, self._today)
        # The repeat parser strips the value, so it reads a line break at
        # either end.
        return LineText('REPEAT', self._raw_repeat).checked

    @property
    def _raw_repeat(self) -> str | None:
        """The `REPEAT` value as given, or None without one."""
        return self._raw_fields.get('REPEAT')

    @property
    def _tags(self) -> str | None:
        """The `TAGS` value, or None without one.

        Raises
        ------
        ValueError
            The value is refused as a `PlainText`, or holds a `]`,
            checked in that order. The parser ends a field at a `]`.
        """
        if self._plain_tags is not None and ']' in self._plain_tags:
            raise ValueError(
                f"TAGS must hold no ']', not {self._plain_tags!r}"
            )
        return self._plain_tags

    @property
    def _plain_tags(self) -> str | None:
        """The `TAGS` value as a plain text, or None without one."""
        if self._raw_tags is None:
            return None
        return PlainText('TAGS', self._raw_tags).checked

    @property
    def _raw_tags(self) -> str | None:
        """The `TAGS` value as given, or None without one."""
        return self._raw_fields.get('TAGS')

    def refuse_root_fields(self) -> None:
        """Refuse a field that only the top-level task carries.

        Raises
        ------
        ValueError
            The fields name one. Nothing reads such a field on a child,
            so writing it would read as a change that never happened.
        """
        for name in ROOT_ONLY_FIELDS:
            if name in self._raw_fields:
                raise ValueError(
                    f'{name} belongs to the top-level task, not to a subtask'
                )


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
