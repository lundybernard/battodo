"""The rows of a form: a widget module, as `forms.py` is."""

from collections.abc import Callable, Iterable, Iterator

from textual.events import Key, Paste

from .form_field import FormRow
from .form_page import Field


class FormRows:
    """The rows of one form, from the top down.

    Each row gives its keys and its pastes to `receive`.
    """

    def __init__(
        self,
        fields: Iterable[Field],
        receive: Callable[[FormRow, Key | Paste], bool],
    ) -> None:
        self._rows = [FormRow(field, receive) for field in fields]

    def __iter__(self) -> Iterator[FormRow]:
        """Each row, from the top down."""
        return iter(self._rows)

    def __getitem__(self, position: int) -> FormRow:
        """The row at `position`."""
        return self._rows[position]

    @property
    def edited(self) -> FormRow | None:
        """The row with the focus in its field, or None."""
        return next((row for row in self if row.is_edited), None)

    @property
    def is_changed(self) -> bool:
        """Whether the user would lose a text with the form."""
        return any(row.is_changed for row in self)

    @property
    def is_replaced(self) -> bool:
        """Whether a field shows another character than the user typed."""
        return any(row.is_replaced for row in self)

    @property
    def is_reduced(self) -> bool:
        """Whether a save changes the lines or the spaces of a text."""
        return any(row.is_reduced for row in self)

    @property
    def texts(self) -> dict[str, str]:
        """The text of each field, as the user typed it, by its name."""
        return {row.field.name: row.text for row in self}

    def edit(self) -> None:
        """Go into the field of the line that has the focus."""
        for row in self:
            if row.has_focus_within:
                row.edit()

    def rest(self) -> None:
        """Put the focus on the line of the field that has it."""
        for row in self:
            if row.is_edited:
                row.rest()

    def mark(self, name: str | None) -> None:
        """Mark the field with this name alone, and go to its line."""
        for row in self:
            row.mark(refused=row.field.name == name)

    def show(self, fields: Iterable[Field]) -> None:
        """Show the texts of the next send."""
        for row, field in zip(self, fields):
            row.show(field)
