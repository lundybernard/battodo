"""The dialogs that write. Each stays open while battodo refuses its input.

A dialog returns the text that battodo wrote, or None when it is
cancelled.
"""

from collections.abc import Callable
from typing import ClassVar

from textual import on
from textual.app import ComposeResult
from textual.containers import Horizontal, VerticalScroll
from textual.content import Content
from textual.screen import ModalScreen
from textual.widgets import Button, Input, Label, Select, Static

from .session import Refusal, Session, TodoItem


class Form(ModalScreen[str]):
    """The frame of a dialog: its layout, its refusals and its way out."""

    BINDINGS: ClassVar = [('escape', 'cancel', 'Cancel')]
    DEFAULT_CSS = """
    Form { align: center middle; }
    #dialog {
        width: 70; height: auto; max-height: 100%;
        border: round $primary; padding: 0 1;
    }
    #dialog Horizontal { height: auto; }
    #dialog Horizontal Label { width: 13; }
    #dialog Horizontal Input, #dialog Horizontal Select { width: 1fr; }
    #refusal { color: $text-error; height: auto; min-height: 1; }
    #dialog Button { margin-right: 2; }
    """

    @on(Button.Pressed, '#cancel')
    def action_cancel(self) -> None:
        """Close the dialog and write nothing."""
        self.dismiss(None)

    def _submit(self, write: Callable[[], str]) -> None:
        """Write and close the dialog, or show why battodo refuses."""
        # A second key press can arrive while the dialog closes.
        if not self.is_current:
            return
        try:
            written = write()
        except Refusal as refusal:
            self.query_one('#refusal', Static).update(Content(str(refusal)))
            return
        self.dismiss(written)


class AddForm(Form):
    """The dialog that adds a task to one of `lists`."""

    AUTO_FOCUS = '#title'
    # The label and the hint of each input, by its `Session.add` keyword.
    FIELDS: ClassVar = {
        'title': ('Title', ''),
        'due': ('Due', 'YYYY-MM-DD'),
        'repeat': ('Repeat', '7d, 2w, weekly:mon or monthly:1'),
        'priority': ('Priority', '0 to 5; empty counts as 1'),
        'loe': ('Effort', 'a whole number of 1 or more'),
        'tags': ('Tags', 'one,two'),
        'description': ('Description', ''),
    }

    def __init__(
        self,
        session: Session,
        lists: list[str],
        list_name: str,
    ) -> None:
        super().__init__()
        self._session = session
        self._lists = lists
        self._list_name = list_name

    def compose(self) -> ComposeResult:
        with VerticalScroll(id='dialog', can_focus=False) as dialog:
            dialog.border_title = 'Add a task'
            with Horizontal():
                yield Label('List')
                yield Select(
                    [(Content(name), name) for name in self._lists],
                    value=self._list_name,
                    allow_blank=False,
                    compact=True,
                )
            for name, (label, hint) in self.FIELDS.items():
                with Horizontal():
                    yield Label(label)
                    yield Input(id=name, placeholder=hint, compact=True)
            yield Static(id='refusal')
            with Horizontal():
                yield Button('Add', id='save', variant='primary')
                yield Button('Cancel', id='cancel')

    @on(Button.Pressed, '#save')
    @on(Input.Submitted)
    def _save(self) -> None:
        """Add the task that the inputs describe."""
        self._submit(lambda: self._session.add(self._chosen, **self._inputs))

    @property
    def _chosen(self) -> str:
        """The name of the chosen list."""
        return str(self.query_one(Select).value)

    @property
    def _inputs(self) -> dict[str, str]:
        """The text of each input, by its `Session.add` keyword."""
        return {
            name: self.query_one(f'#{name}', Input).value
            for name in self.FIELDS
        }


class CloseForm(Form):
    """The dialog that completes or scratches one task."""

    AUTO_FOCUS = '#done'

    def __init__(self, session: Session, item: TodoItem) -> None:
        super().__init__()
        self._session = session
        self._item = item

    def compose(self) -> ComposeResult:
        with VerticalScroll(id='dialog', can_focus=False) as dialog:
            dialog.border_title = 'Close this task'
            yield Static(Content(self._item.title), id='task-title')
            with Horizontal():
                yield Label('Note')
                yield Input(id='note', placeholder='optional', compact=True)
            yield Static(id='refusal')
            with Horizontal():
                yield Button('Done', id='done', variant='primary')
                yield Button('Scratch', id='scratch', variant='warning')
                yield Button('Cancel', id='cancel')

    @on(Input.Submitted)
    def _leave_note(self) -> None:
        """Move from the note to the most common answer."""
        self.query_one('#done').focus()

    @on(Button.Pressed, '#done')
    def _complete(self) -> None:
        self._close(scratch=False)

    @on(Button.Pressed, '#scratch')
    def _scratch(self) -> None:
        self._close(scratch=True)

    def _close(self, *, scratch: bool) -> None:
        """Close the task with the note."""
        note = self.query_one('#note', Input).value
        self._submit(
            lambda: self._session.complete(
                self._item, scratch=scratch, note=note
            )
        )
