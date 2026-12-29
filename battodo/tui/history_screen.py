"""The screen of the history of one task: a widget module, as `screens.py` is."""

from collections.abc import Iterable, Iterator
from typing import ClassVar

from textual.app import ComposeResult
from textual.binding import BindingType
from textual.containers import Vertical
from textual.content import Content
from textual.widgets import Static

from .fresh_screen import bound
from .history_page import EventBlock, HistoryPage
from .labels import DAY_WIDTH
from .models import with_notices
from .page_screen import (
    BACK,
    HELP,
    TONES,
    Banner,
    IndentedText,
    Line,
    PageScreen,
    TextScroll,
    marked_line,
)
from .session import Session


class HistoryScreen(PageScreen):
    """Each event of one task, open or closed. No key here writes."""

    BINDINGS: ClassVar[list[BindingType]] = [BACK, HELP]

    kind = 'history'
    _pane: 'HistoryPane'

    def __init__(
        self, session: Session, task_id: str, *, is_subtask: bool
    ) -> None:
        super().__init__(session)
        self._pane = HistoryPane()
        self._task_id = task_id
        self._is_subtask = is_subtask

    def on_key(self) -> None:
        """Take each key: no key of the page has a guard."""
        self.accept()

    def show(self) -> None:
        """Show the history of a new read of the journal."""
        self._pane.show(self._page, self._session.notices)

    @property
    def _page(self) -> HistoryPage:
        """The page of the history in a new read."""
        return HistoryPage(
            self._session.history(self._task_id), is_subtask=self._is_subtask
        )


class HistoryPane(Vertical):
    """A page of events: its banner, its heading, and its blocks."""

    def __init__(self) -> None:
        super().__init__()
        self._banner = Banner()
        self._heading = Static(id='heading')
        self._events = EventScroll()

    def compose(self) -> ComposeResult:
        """The widgets of the pane."""
        yield self._banner
        yield self._heading
        yield self._events

    def show(self, page: HistoryPage, notices: Iterable[str]) -> None:
        """Fill the widgets with `page`, below the notices of a write."""
        self._banner.show(with_notices(notices, page.banner))
        self._heading.update(Content(page.heading))
        self._events.show(page.blocks, page.note)


class EventScroll(TextScroll):
    """The events of a history, or the note in place of them.

    The details stand below the headline, also where a long one wraps.
    """

    # The footers of the home screen, a list and a task leave it out too.
    BINDINGS: ClassVar[list[BindingType]] = [
        bound('down', 'scroll_down', show=False)
    ]
    # What the widgets show.
    _shown: tuple[tuple[EventBlock, ...], str] = ((), '')

    def __init__(self) -> None:
        super().__init__(id='events')

    def show(self, blocks: tuple[EventBlock, ...], note: str) -> None:
        """Fill new widgets, where the last read showed something else.

        The same texts keep their widgets, and so the place of the user. A
        history that opens while the program ends takes no content.
        """
        if not self.is_attached or self._shown == (blocks, note):
            return
        self._shown = (blocks, note)
        self.remove_children()
        if note:
            self.mount(Static(Content(note)))
        else:
            self.mount_all(_widgets(blocks))


def _widgets(blocks: Iterable[EventBlock]) -> Iterator['IndentedText']:
    """The headline of each event, then its details if it has any."""
    for block in blocks:
        day = Content.styled(f'{block.day:<{DAY_WIDTH}}', TONES['event day'])
        headline = Content.styled(block.headline, TONES['event headline'])
        writer = Content.styled(block.writer, TONES['event writer'])
        yield IndentedText([Line(day + headline + writer)])
        if block.details:
            lines = [Line(marked_line(entry)) for entry in block.details]
            yield IndentedText(lines, classes='details')
