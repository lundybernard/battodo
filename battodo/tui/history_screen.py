"""The screen of the history of one task: a widget module, as `screens.py` is."""

from collections.abc import Iterable, Iterator
from typing import ClassVar, NamedTuple

from textual.app import ComposeResult
from textual.binding import BindingType
from textual.containers import Vertical
from textual.content import Content
from textual.geometry import Offset, Size
from textual.selection import Selection
from textual.widget import Widget
from textual.widgets import Static

from .history_page import INDENT, EventBlock, HistoryPage
from .labels import DAY_WIDTH
from .models import with_notices
from .page_screen import (
    BACK,
    HELP,
    TONES,
    Banner,
    PageScreen,
    TextScroll,
    bound,
    marked_line,
)
from .session import Session


class HistoryScreen(PageScreen):
    """Each event of one task, open or closed. No key here writes."""

    BINDINGS: ClassVar[list[BindingType]] = [BACK, HELP]

    kind = 'history'
    _pane: 'HistoryPane'

    def __init__(self, session: Session, task_id: str) -> None:
        super().__init__(session)
        self._pane = HistoryPane()
        self._task_id = task_id

    def show(self) -> None:
        """Show the history of a new read of the journal."""
        page = HistoryPage(self._session.history(self._task_id))
        self._pane.show(page, self._session.notices)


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

        The same texts keep their widgets, and so the place of the user.
        """
        if self._shown == (blocks, note):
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
        yield IndentedText([day + headline + writer])
        if block.details:
            lines = [marked_line(entry) for entry in block.details]
            yield IndentedText(lines, classes='details')


class IndentedText(Widget):
    """Lines that go on behind an indent where the screen is too narrow.

    So no part of a stored text starts where a line of the page starts.
    """

    def __init__(
        self, lines: Iterable[Content], classes: str | None = None
    ) -> None:
        super().__init__(classes=classes)
        # `wrap` puts spaces for a tab, so a place on the screen counts them.
        self._lines = tuple(line.expand_tabs() for line in lines)

    def get_content_height(
        self, container: Size, viewport: Size, width: int
    ) -> int:
        """The count of the lines on a screen of this width."""
        return self._text(width).get_height({}, max(width, 1))

    def render(self) -> Content:
        """The lines at the width of the widget."""
        return self._text(self.content_size.width)

    def _text(self, width: int) -> Content:
        """Each line on as many lines as it needs at this width."""
        return Content('\n').join(row.shown for row in self._rows(width))

    def _rows(self, width: int) -> Iterator['_Row']:
        """The parts of each line at this width."""
        # A character can take two cells.
        room = max(width - len(INDENT), 2)
        for y, line in enumerate(self._lines):
            end = 0
            for part in line.wrap(room):
                # The wrap leaves out the spaces before a part.
                text = part.plain.rstrip()
                start = line.plain.index(text, end)
                end = start + len(text)
                yield _Row(part, Offset(start, y))

    def get_selection(self, selection: Selection) -> tuple[str, str]:
        """The selected part of the lines, as they are before the wrap."""
        start, end = (
            None if place is None else self._unwrapped(place)
            for place in selection
        )
        return Selection(start, end).extract(self._unwrapped_text), '\n'

    def _unwrapped(self, place: Offset) -> Offset:
        """Where a place on the screen stands in the lines.

        A selection stays when the screen gets wider, so its place can stand
        below the last row. It is then the end of the lines.
        """
        if place.y < len(self._shown_rows):
            return self._shown_rows[place.y].unwrapped(place.x)
        return Offset(len(self._lines[-1]), len(self._lines) - 1)

    @property
    def _shown_rows(self) -> list['_Row']:
        """The rows at the width of the widget."""
        return list(self._rows(self.content_size.width))

    @property
    def _unwrapped_text(self) -> str:
        """The lines as they are before the wrap."""
        return '\n'.join(line.plain for line in self._lines)


class _Row(NamedTuple):
    """A part of a line, and where it starts in the lines."""

    part: Content
    start: Offset

    @property
    def shown(self) -> Content:
        """The part, behind the indent where it does not start its line."""
        return self.part.pad_left(self._indent)

    @property
    def _indent(self) -> int:
        """The size of the indent: the first part of a line has none."""
        return len(INDENT) if self.start.x else 0

    def unwrapped(self, x: int) -> Offset:
        """Where the character `x` of the row stands in the lines.

        A selection stays when the screen gets narrower, so `x` can stand
        behind the row. It is then the end of the row.
        """
        place = min(max(x - self._indent, 0), len(self.part))
        return self.start + (place, 0)
