"""The pane of the history of one task: a widget module, as `app.py` is."""

from collections.abc import Iterable, Iterator, Mapping
from typing import ClassVar, Literal

from textual.app import ComposeResult
from textual.containers import Vertical
from textual.content import Content
from textual.widgets import Static

from .history_page import EventBlock, HistoryPage
from .labels import DAY_WIDTH
from .models import with_notices
from .page_screen import (
    TONES,
    Banner,
    IndentedText,
    Line,
    TextScroll,
    marked_line,
)
from .session import Session


class HistoryPane(Vertical):
    """Each event of one task, open or closed. No key here writes."""

    # The page: a row of `BOTTOM_ROWS`, and a heading in `help_page.py`.
    kind = 'history'
    # Whether a key of the page can ask for a write.
    asks: ClassVar[Literal[False]] = False
    # Whether the page stays after its write is done.
    stays = False
    # What the key of each row does: a method of the pane, or of the screen.
    actions: ClassVar[Mapping[str, str]] = {
        'read_again': 'screen.read_again',
        'banner_down': 'screen.scroll_banner(1)',
        'banner_up': 'screen.scroll_banner(-1)',
        'back': 'screen.leave',
        'help': 'screen.help',
    }
    # The commands that are not the same on every page.
    commands: ClassVar[Mapping[str, str]] = {
        'show_help': 'screen.help',
        'read_source': 'screen.read_again',
    }

    def __init__(
        self, session: Session, task_id: str, *, is_subtask: bool
    ) -> None:
        super().__init__()
        self._session = session
        self._task_id = task_id
        self._is_subtask = is_subtask
        self._banner = Banner()
        self._heading = Static(id='heading')
        self._events = EventScroll()

    def compose(self) -> ComposeResult:
        """The widgets of the pane."""
        yield self._banner
        yield self._heading
        yield self._events

    def show(self) -> None:
        """Show the history of a new read of the journal."""
        self._fill(self._page)

    @property
    def _page(self) -> HistoryPage:
        """The page of the history in a new read."""
        return HistoryPage(
            self._session.history(self._task_id), is_subtask=self._is_subtask
        )

    def _fill(self, page: HistoryPage) -> None:
        """Fill the widgets with `page`, below the notices of a write."""
        self._banner.show(with_notices(self._session.notices, page.banner))
        self._heading.update(Content(page.heading))
        self._events.show(page.blocks, page.note)


class EventScroll(TextScroll):
    """The events of a history, or the note in place of them.

    The details stand below the headline, also where a long one wraps.
    """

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
