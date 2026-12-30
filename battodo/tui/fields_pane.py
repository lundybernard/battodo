"""The pane of a form with its rows: a widget module, as `forms.py` is."""

from collections.abc import Callable
from typing import Any

from textual.app import ComposeResult
from textual.containers import Vertical
from textual.content import Content
from textual.widgets import Static

from .form_box import FormScroll
from .form_help import FormHelp
from .form_page import FormPage
from .form_rows import FormRows
from .page_screen import Banner, BlockText

_REDUCED = (
    'The list keeps no blank line, no indent and no tab of a description.'
)


class FieldsPane(Vertical):
    """The banner and the rows of the form of `page`, and the help over them.

    It takes no key itself: each row gives its keys to the form, and the form
    calls a method of the pane at once. A binding or a message would come
    after the keys that wait for the row.

    A method that gives a text says what the form shows on its last row, or ''
    for nothing new.
    """

    def __init__(
        self, page: FormPage[Any], rows: FormRows, help: FormHelp
    ) -> None:
        super().__init__()
        self._rows, self._help = rows, help
        self._banner = Banner()
        self._target = BlockText(page.target, id='target')
        self._replaced = Static(Content(page.replaced), id='replaced')
        self._replaced.display = False
        self._writer = BlockText(page.writer, id='writer')
        self._reduced = Static(Content(_REDUCED), id='reduced')
        self._reduced.display = False

    def compose(self) -> ComposeResult:
        """The parts from the top down. A form that is too high scrolls."""
        yield self._banner
        with FormScroll():
            yield self._target
            yield from self._rows
            yield self._replaced
            yield self._writer
        # A save leaves out what this line names, so it never scrolls away.
        yield self._reduced
        yield self._help

    def show_banner(self, text: str) -> None:
        """Show what a write says, or take no room without a text."""
        self._banner.show(text)

    def scroll_banner(self, lines: int) -> None:
        """Scroll a banner that is longer than its part of the pane."""
        self._banner.scroll_relative(y=lines)

    def show(self, page: FormPage[Any]) -> None:
        """Show the target and the texts of the next send."""
        self._target.show(page.target)
        self._rows.show(page.fields)

    def note_changes(self) -> None:
        """Say how a field, or its list, differs from what the user typed."""
        self._replaced.display = self._rows.is_replaced
        self._reduced.display = self._rows.is_reduced

    def next_field(self) -> str:
        """Go to the next line, or from a field to the next field."""
        return self._left_by(lambda: self.screen.focus_next(self._rows.stops))

    def _left_by(self, move: Callable[[], object]) -> str:
        """Do `move`, and name the changed field that loses the focus by it."""
        left = self._rows.edited
        move()
        if left and not left.is_edited and left.is_changed:
            return left.not_saved
        return ''

    def previous_field(self) -> str:
        """Go to the line before, or from a field to the field before."""
        return self._left_by(
            lambda: self.screen.focus_previous(self._rows.stops)
        )

    def rest(self) -> str:
        """Go from a field to its line, and keep the text."""
        return self._left_by(self._rows.rest)

    def first_line(self) -> None:
        """Go to the first line."""
        self._rows[0].rest()

    def last_line(self) -> None:
        """Go to the last line."""
        self._rows[-1].rest()

    def refuse(self, name: str | None) -> None:
        """Mark the field with this name, and leave the focus in no field."""
        self._rows.mark(name)
        self._rows.rest()
        if self.screen.focused is None:
            # The terminal would give the focus back to the field.
            self.first_line()

    def undo(self) -> str:
        """Take the last edit of a line back."""
        return self._step(self._rows.undo)

    def _step(self, change: Callable[[], object]) -> str:
        """Do `change`, and give the line that the rows keep of it.

        A key that the user typed in a field can come after the terminal lost
        the focus. No widget has the focus then, and the key does nothing.
        """
        if self.screen.focused is None:
            return ''
        change()
        return self._rows.step_line

    def redo(self) -> str:
        """Repeat the edit that the last undo took back."""
        return self._step(self._rows.redo)

    def open_help(self) -> str:
        """Show the help over the rows.

        The help lists the keys of the line with the focus, so without a focus
        the first line gets it.
        """
        if self.screen.focused is None:
            self.first_line()
        self._help.open()
        return self._help.line
