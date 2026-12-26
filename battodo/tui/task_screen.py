"""The screen of one task: a widget module, as `screens.py` is."""

from collections.abc import Iterable
from dataclasses import replace
from typing import ClassVar

from textual.app import ComposeResult
from textual.binding import Binding, BindingType
from textual.containers import Vertical
from textual.content import Content
from textual.message import Message
from textual.widgets import Static

from .closing import Closing
from .models import TaskKey, with_notices
from .outcome import Outcome
from .page_screen import (
    BACK,
    BOLD,
    Banner,
    PageScreen,
    TextScroll,
    titled_lines,
)
from .session import Session
from .task_page import TaskPage


class TaskScreen(PageScreen):
    """One open task: its fields, its description, its subtasks, its notes."""

    BINDINGS: ClassVar[list[BindingType]] = [
        Binding('d', 'close(False)', 'Done'),
        Binding('x', 'close(True)', 'Scratch'),
        BACK,
    ]

    class Asked(Message):
        """The user asks to close the task that `screen` shows."""

        def __init__(self, screen: 'TaskScreen', closing: Closing) -> None:
            super().__init__()
            self.screen = screen
            self.closing = closing

    _pane: 'TaskPane'

    def __init__(self, session: Session, key: TaskKey) -> None:
        super().__init__(session)
        self._pane = TaskPane()
        self._key = key

    def show(self) -> None:
        """Show the page of the task in the pane."""
        self._pane.show(self._page, self._session.notices)

    @property
    def _page(self) -> TaskPage:
        """The page of the task in the last read."""
        notes = self._session.notes(self._key.task_id)
        return TaskPage(self._session.view, self._key, notes)

    def action_close(self, scratch: bool) -> None:
        """Ask the program for a close, if the task is open."""
        closing = self._page.closing(scratch=scratch)
        if closing:
            self.post_message(self.Asked(self, closing))

    def follow(self, outcome: Outcome) -> None:
        """Show the task in the list that a write found it in."""
        self._key = replace(self._key, list_name=outcome.list_name)


class TaskPane(Vertical):
    """A page of one task: its banner, and its text."""

    def __init__(self) -> None:
        super().__init__()
        self._banner = Banner()
        self._text = Static(id='task')

    def compose(self) -> ComposeResult:
        """The widgets of the pane."""
        yield self._banner
        with TextScroll(id='scroll'):
            yield self._text

    def show(self, page: TaskPage, notices: Iterable[str]) -> None:
        """Fill the widgets with `page`, below the notices of a write."""
        self._banner.show(with_notices(notices, page.banner))
        parts = [Content.styled(page.heading, BOLD)]
        for block in page.blocks:
            parts.append(titled_lines(block.title, block.entries))
        self._text.update(Content('\n\n').join(parts))
