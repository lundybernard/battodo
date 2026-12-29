"""The text of one task: a widget module, as `screens.py` is."""

from collections.abc import Iterable, Sequence
from math import inf
from typing import ClassVar

from textual.app import ComposeResult
from textual.binding import BindingType
from textual.containers import Vertical
from textual.content import Content
from textual.events import Click
from textual.geometry import Region
from textual.widgets import Static

from .fresh_screen import bound
from .labels import HEADINGS, LABELS
from .models import with_notices
from .page_screen import (
    TONES,
    Banner,
    KeyFooter,
    TextScroll,
    marked_line,
    titled_lines,
)
from .task_page import Entry, OutlineLine, TaskPage, cursor_position


class TaskPane(Vertical):
    """A page of one task: its banner, and its text."""

    def __init__(self) -> None:
        super().__init__()
        self._banner = Banner()
        self.text = TaskText()

    def compose(self) -> ComposeResult:
        """The widgets of the pane."""
        yield self._banner
        yield self.text

    def show(self, page: TaskPage, notices: Iterable[str]) -> None:
        """Fill the widgets with `page`, below the notices of a write."""
        self._banner.show(with_notices(notices, page.banner))
        self.text.show(page)


class TaskText(TextScroll):
    """The text of a task, with a cursor on one line of its outline.

    A key that moves the cursor scrolls the text where no line is left to
    move to, and in a task without a subtask. If the user has scrolled away
    from the cursor, a key toward it scrolls back, one line at a time.
    """

    # The footer has no room for these at 80 columns.
    BINDINGS: ClassVar[list[BindingType]] = [
        bound('down', 'scroll_down', show=False),
        bound('up', 'scroll_up', show=False),
        bound('first', 'scroll_home', show=False),
        bound('last', 'scroll_end', show=False),
    ]
    # The outline of the last read, and where the cursor stands in it.
    _outline: Sequence[OutlineLine] = ()
    _position = 0
    # The first line with the cursor, or the last one that the user chose.
    _chosen: OutlineLine | None = None
    # Where the jump to the cursor took the text: at another place, the user
    # has scrolled since. None from a move of the cursor to its jump, because
    # the next key can arrive before the jump.
    _revealed_y: float | None = None

    def __init__(self) -> None:
        super().__init__(id='task')
        self._above = Static()
        self._rows: list[SubtaskRow] = []
        self._notes = Static()

    def compose(self) -> ComposeResult:
        """The widgets around the outline."""
        yield self._above
        yield self._notes

    def show(self, page: TaskPage) -> None:
        """Fill the widgets with `page`.

        The cursor stays on the screen. If the user has scrolled away from
        it, only another outline or another size of the terminal brings it
        back. A key can come before the widgets are there, or close the page:
        an open page shows itself again when it has them.
        """
        if not self._notes.is_attached:
            return
        if self._is_away:
            # No place counts as that of the last jump: the user can scroll back
            # to it.
            self._revealed_y = inf
        if self._shows_cursor and not self.app.animator.is_being_animated(
            self, 'scroll_y'
        ):
            self.reveal_cursor()
        self._above.update(_above_outline(page))
        notes = titled_lines(HEADINGS['notes'], page.notes)
        self._notes.update(Content('\n') + notes)
        self._notes.display = bool(page.notes)
        before, self._outline = self._outline, page.outline
        # A move of the task to another list changes each line, and no row.
        if _rows(before) != _rows(self._outline):
            self._show_outline(before)

    @property
    def _is_away(self) -> bool:
        """Whether the user has scrolled the cursor off the screen."""
        return not self._shows_cursor and self._revealed_y not in (
            None,
            self.scroll_target_y,
        )

    @property
    def _shows_cursor(self) -> bool:
        """Whether the whole line under the cursor stands on the screen."""
        return (
            bool(self._rows)
            and self.region.contains_region(self._cursor_region)
            and self._cursor_region.bottom <= self._keys_region.y
        )

    @property
    def _cursor_region(self) -> Region:
        """Where the line under the cursor stands on the screen."""
        return self._rows[self._position].region

    @property
    def _keys_region(self) -> Region:
        """Where the line of the keys stands. It can cover the text."""
        return self.screen.query_one(KeyFooter).region

    def reveal_cursor(self) -> None:
        """Jump to the cursor, once each line has its new place."""
        self.call_after_refresh(self._reveal)

    def _reveal(self) -> None:
        """Jump to the cursor, if the task has a line for it."""
        if self._rows:
            # `scroll_to_widget` measures from where the text stands, and not
            # from where a scroll that still runs takes it.
            self.app.animator.force_stop_animation(self, 'scroll_y')
            self.scroll_to_widget(
                self._rows[self._position], duration=0, immediate=True
            )
            self._revealed_y = self.scroll_target_y

    def on_resize(self) -> None:
        """Keep the cursor on the screen: a scroll can run before a layout."""
        if self.scroll_target_y == self._revealed_y:
            self.reveal_cursor()

    def watch_virtual_size(self) -> None:
        """Keep the cursor on the screen after a change of the text height.

        Textual sends no resize.
        """
        self.on_resize()

    def _show_outline(self, before: Sequence[OutlineLine]) -> None:
        """Show a row for each line, and keep the cursor on that of `before`."""
        self._fill_rows(self._outline)
        self._point(cursor_position(self._outline, before, self._position))
        self._chosen = self._chosen or self.subtask

    @property
    def subtask(self) -> OutlineLine | None:
        """The line under the cursor, or None in a task without a subtask."""
        return self._outline[self._position] if self._outline else None

    @property
    def is_cursor_seen(self) -> bool:
        """Whether the screen shows the cursor where it stands."""
        return self._revealed_y is not None and self._shows_cursor

    @property
    def is_cursor_tall(self) -> bool:
        """Whether the line under the cursor is taller than the text."""
        lines = self.query('.cursor')
        return any(line.size.height > self.size.height for line in lines)

    def is_chosen(self, line: OutlineLine) -> bool:
        """Whether the user, and no read, put the cursor on `line`."""
        return (
            self._chosen is not None and line.task_id == self._chosen.task_id
        )

    def choose_cursor(self) -> None:
        """Take the line under the cursor as the choice of the user."""
        self._chosen = self.subtask

    def _fill_rows(self, lines: Sequence[OutlineLine]) -> None:
        """Fill a row for each of `lines`, and keep no other row.

        A row that stays keeps its text selection.
        """
        for row in self._rows[len(lines) :]:
            row.remove()
            row.description.remove()
        new_rows = [SubtaskRow() for _ in lines[len(self._rows) :]]
        parts = [
            part
            for row in new_rows
            for part in (row, row.description)
        ]  # fmt: skip
        self.mount_all(parts, before=self._notes)
        self._rows = [*self._rows[: len(lines)], *new_rows]
        for row, line in zip(self._rows, lines):
            row.show(line)

    def _point(self, position: int) -> None:
        """Put the cursor on the line at `position`, and scroll to it."""
        self._position, self._revealed_y = position, None
        for place, row in enumerate(self._rows):
            row.set_class(place == position, 'cursor')
        self.reveal_cursor()

    def on_click(self, event: Click) -> None:
        """Put the cursor on a line that the user clicks."""
        if event.widget in self._rows:
            self._choose(self._rows.index(event.widget))

    def choose(self, task_id: str) -> None:
        """Put the cursor on the line of a subtask, if a line shows it."""
        for position, line in enumerate(self._outline):
            if line.task_id == task_id:
                self._choose(position)

    def _choose(self, position: int) -> None:
        """Put the cursor where the user wants it."""
        self._point(position)
        self.choose_cursor()

    def action_scroll_down(self) -> None:
        """Go to the next line, or scroll down."""
        if self._is_below or not self._move(self._position + 1):
            super().action_scroll_down()

    @property
    def _is_below(self) -> bool:
        """Whether the line under the cursor ends below the screen."""
        return (
            self._revealed_y is not None
            and self._line.bottom > self._screen_end
        )

    def _move(self, position: int) -> bool:
        """Put the cursor on another line, and say whether there is one."""
        moves = position != self._position and 0 <= position < len(self._rows)
        if moves:
            self._choose(position)
        return moves

    @property
    def _line(self) -> Region:
        """Where the line under the cursor stands in the text."""
        return self._rows[self._position].virtual_region

    @property
    def _screen_end(self) -> float:
        """Where the part of the text on the screen ends."""
        return self.scroll_target_y + self.size.height

    def action_scroll_up(self) -> None:
        """Go to the line before, or scroll up."""
        if self._is_above or not self._move(self._position - 1):
            super().action_scroll_up()

    @property
    def _is_above(self) -> bool:
        """Whether the line under the cursor starts above the screen."""
        return (
            self._revealed_y is not None
            and self._line.y < self.scroll_target_y
        )

    def action_scroll_home(self) -> None:
        """Go to the first line, or scroll to the head of the task."""
        if not self._move(0):
            super().action_scroll_home()

    def action_scroll_end(self) -> None:
        """Go to the last line, or scroll to the end of the task."""
        if not self._move(len(self._rows) - 1):
            super().action_scroll_end()


class SubtaskRow(Static):
    """The line of a subtask, and the widget that stands below it.

    `description` is a widget of its own, so the cursor colours the line
    alone.
    """

    def __init__(self) -> None:
        super().__init__()
        self.description = Static()

    def show(self, line: OutlineLine) -> None:
        """Show `line`, and its description behind the indent of its text."""
        self.update(marked_line(line.entry))
        self.description.update(Content(line.description))
        self.description.display = bool(line.description)
        self.description.styles.padding = (0, 0, 0, len(line.entry.mark))


def _rows(
    lines: Sequence[OutlineLine],
) -> list[tuple[str | None, Entry, str]]:
    """What the rows of an outline show, and the subtask of each."""
    return [(line.task_id, line.entry, line.description) for line in lines]


def _above_outline(page: TaskPage) -> Content:
    """The heading, each block, and the title of the outline."""
    parts = [Content.styled(page.heading, TONES['heading'])]
    for block in page.blocks:
        parts.append(titled_lines(block.title, block.entries))
    if page.outline:
        parts.append(titled_lines(LABELS['subtasks'], ()))
    return Content('\n\n').join(parts)
