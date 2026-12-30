"""The rows of a form: a widget module, as `forms.py` is."""

from collections.abc import Callable, Iterable, Iterator

from textual.events import Key, Paste

from .form_box import FIELDS
from .form_field import FormRow, LineLabel
from .form_page import Field
from .form_steps import Step, Steps
from .key_table import said
from .labels import HEADINGS


class FormRows:
    """The rows of one form, from the top down.

    Each row gives its keys and its pastes to `receive`.
    """

    # What the form says of the last undo or redo.
    step_line = ''
    # The row that had the focus before the last click.
    _clicked_from: FormRow | None = None

    def __init__(
        self,
        fields: Iterable[Field],
        receive: Callable[[FormRow, Key | Paste], bool],
    ) -> None:
        self._rows = [FormRow(field, receive) for field in fields]
        self._steps = Steps()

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
    def focused(self) -> FormRow | None:
        """The row with the focus, on its line or in its field, or None."""
        return next((row for row in self if row.has_focus_within), None)

    def note_click(self) -> None:
        """Keep the row that has the focus before a click moves it."""
        self._clicked_from = self.focused

    def is_left(self, row: FormRow) -> bool:
        """Whether the last click took the focus from `row`.

        A key that came to `row` before that click can still wait there.
        """
        if row is self._clicked_from and row.has_focus_within:
            self._clicked_from = None
        return row is self._clicked_from

    @property
    def stops(self) -> str | type[LineLabel]:
        """The widgets that a move stops at: a move changes no mode."""
        return LineLabel if self.edited is None else FIELDS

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

    @property
    def field_bindings(self) -> list[str | None]:
        """The id of each binding that a field of the form adds."""
        return [each for row in self for each in row.field_bindings]

    @property
    def has_choice(self) -> bool:
        """Whether the focus is on a line with a choice."""
        return bool(self._choice_rows)

    @property
    def _choice_rows(self) -> list[FormRow]:
        """The row of a choice whose line has the focus, or no row."""
        return [
            row
            for row in self
                if row.has_choices and row.has_focus_within
        ]  # fmt: skip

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

    def choose(self, count: int) -> None:
        """Move the choice of the line that has the focus by `count` places.

        No move of the focus ends this change, so it is a step of its own.
        """
        for row in self._choice_rows:
            self._steps.move(row.field.name, self.texts)
            row.choose(count)
            self._steps.move(None, self.texts)

    def mark(self, name: str | None) -> None:
        """Mark the field with this name alone, and go to its line."""
        for row in self:
            row.mark(refused=row.field.name == name)

    def rewrites(self, fields: Iterable[Field]) -> bool:
        """Whether one of `fields` replaces a text that the user left."""
        return any(
            field.rewrites(row.text) for row, field in zip(self, fields)
        )

    def renews_unchanged(self, fields: Iterable[Field]) -> bool:
        """Whether one of `fields` has a new text for an unchanged row."""
        return any(
            not row.is_changed and field.stored != row.field.stored
            for row, field in zip(self, fields)
        )

    def show(self, fields: Iterable[Field]) -> None:
        """Show the texts of the next send."""
        for row, field in zip(self, fields):
            row.show(field)

    def show_written(self) -> None:
        """Show each text as its list keeps it."""
        for row in self:
            row.show_written()

    def forget(self) -> None:
        """Drop each edit: an undo could bring a replaced text back."""
        self._steps = Steps()
        for row in self:
            row.forget()

    def note_focus(self) -> None:
        """Keep the edit that a move of the focus ends as one step."""
        self._steps.move(self._edited_name, self.texts)
        for row in self:
            row.note_focus()

    @property
    def _edited_name(self) -> str | None:
        """The name of the field that has the focus, or None on a line."""
        return self.edited.field.name if self.edited else None

    def undo(self) -> None:
        """Take the last edit back, if there is one."""
        step = self._steps.undo()
        if step:
            self._restore(step, step.before, 'undone')
        else:
            self.step_line = HEADINGS['no_undo']

    def redo(self) -> None:
        """Repeat the last undone edit, if there is one."""
        step = self._steps.redo()
        if step:
            self._restore(step, step.after, 'redone')
        else:
            self.step_line = HEADINGS['no_redo']

    def _restore(self, step: Step, text: str, done: str) -> None:
        """Put `text` in the field of `step`, and go to its line.

        The row `done` of `HEADINGS` then names the field.
        """
        row = {row.field.name: row for row in self}[step.name]
        row.restore(text)
        self.step_line = HEADINGS[done].format(
            label=row.field.label, undo=said('{undo}'), redo=said('{redo}')
        )
