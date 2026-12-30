"""The pane of a form with its rows: a widget module, as `forms.py` is."""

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
