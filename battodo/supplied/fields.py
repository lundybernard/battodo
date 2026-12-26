"""The fields that a caller supplies for a task."""

from datetime import date

from ..parser import SCHEMA_FIELDS, parse_date
from ..refusal import RefusalError
from ..repeat import next_due
from .text import LineText, PlainText

# The fields a top-level task owns, each against its keyword. SCHEMA.md
# gives a subtask no `P` of its own, because only a top-level task is ranked.
ROOT_ONLY_FIELDS = {'P': 'priority'}
# The most digits that a supplied `P` or `LOE` holds.
_MAX_DIGITS = 9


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
        RefusalError
            A `P`, `LOE`, `DUE`, `REPEAT` or `TAGS` is refused, checked
            in that order. `RepeatError` covers a `REPEAT`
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
        RefusalError
            The value is not a whole number, or it has too many digits.
        """
        if self._raw_priority is None:
            return None
        # `isdecimal`, not `isdigit`: `int` cannot read a superscript digit.
        if not self._raw_priority.isdecimal():
            raise RefusalError(
                f'P must be a whole number, not {self._raw_priority!r}',
                field='priority',
            )
        return _short_number('P', self._raw_priority, 'priority')

    @property
    def _raw_priority(self) -> str | None:
        """The `P` value as given, or None without one."""
        return self._raw_fields.get('P')

    @property
    def _loe(self) -> str | None:
        """The `LOE` value, or None without one.

        Raises
        ------
        RefusalError
            The value is not a whole number of 1 or more, or it has too
            many digits.
        """
        if self._raw_loe is None:
            return None
        # `isdecimal`, not `isdigit`: `int` cannot read a superscript digit.
        if not (
            self._raw_loe.isdecimal()
            and int(_short_number('LOE', self._raw_loe, 'loe')) >= 1
        ):
            raise RefusalError(
                'LOE must be a whole number of 1 or more, '
                f'not {self._raw_loe!r}',
                field='loe',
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
        RefusalError
            The value does not read as a date.
        """
        if self._raw_due is None:
            return None
        if self._parsed_due is None:
            raise RefusalError(
                f'DUE must be an ISO date, not {self._raw_due!r}', field='due'
            )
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
        RefusalError
            The value does not read as a recurrence, its next date passes
            the year 9999, or it is refused as a `LineText`, checked in
            that order. `RepeatError` covers the first two.
        """
        if self._raw_repeat is None:
            return None
        # Validated by scheduling it and throwing the answer away: the
        # repeat parser is the only definition of a valid spec, and a
        # refused one must fail before a task carries it.
        next_due(self._raw_repeat, self._today)
        # The repeat parser strips the value, so it reads a line break at
        # either end.
        return LineText('REPEAT', self._raw_repeat, 'repeat').checked

    @property
    def _raw_repeat(self) -> str | None:
        """The `REPEAT` value as given, or None without one."""
        return self._raw_fields.get('REPEAT')

    @property
    def _tags(self) -> str | None:
        """The `TAGS` value, or None without one.

        Raises
        ------
        RefusalError
            The value is refused as a `PlainText`, or holds a `]`,
            checked in that order. The parser ends a field at a `]`.
        """
        if self._plain_tags is not None and ']' in self._plain_tags:
            raise RefusalError(
                f"TAGS must hold no ']', not {self._plain_tags!r}",
                field='tags',
            )
        return self._plain_tags

    @property
    def _plain_tags(self) -> str | None:
        """The `TAGS` value as a plain text, or None without one."""
        if self._raw_tags is None:
            return None
        return PlainText('TAGS', self._raw_tags, 'tags').checked

    @property
    def _raw_tags(self) -> str | None:
        """The `TAGS` value as given, or None without one."""
        return self._raw_fields.get('TAGS')

    def refuse_root_fields(self) -> None:
        """Refuse a field that only the top-level task carries.

        Raises
        ------
        RefusalError
            The fields name one. Nothing reads such a field on a child,
            so writing it would read as a change that never happened.
        """
        for name, keyword in ROOT_ONLY_FIELDS.items():
            if name in self._raw_fields:
                raise RefusalError(
                    f'{name} belongs to the top-level task, not to a subtask',
                    field=keyword,
                )


def _short_number(name: str, digits: str, field: str) -> str:
    """The whole number `digits`, refused past `_MAX_DIGITS`.

    Python refuses to convert a number of more than 4300 digits.
    """
    if len(digits) > _MAX_DIGITS:
        raise RefusalError(
            f'{name} must hold at most {_MAX_DIGITS} digits, not {len(digits)}',
            field=field,
        )
    return digits
