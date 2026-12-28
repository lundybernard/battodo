"""The screen of one task: a widget module, as `screens.py` is."""

from collections.abc import Callable, Iterable, Sequence
from math import inf
from typing import Any, ClassVar

from textual.app import ComposeResult
from textual.binding import BindingType
from textual.containers import Vertical
from textual.content import Content
from textual.events import Click, Key
from textual.geometry import Region
from textual.message import Message
from textual.widgets import Static

from .addition import Addition
from .annotation import Annotation
from .edit import Edit
from .history_screen import HistoryScreen
from .key_table import names, said
from .models import TaskKey, with_notices
from .outcome import Outcome
from .page_screen import (
    BACK,
    HELP,
    TONES,
    WAIT_TO_ADD,
    Banner,
    PageScreen,
    TextScroll,
    bound,
    marked_line,
    titled_lines,
)
from .session import Session
from .task_page import Entry, OutlineLine, TaskPage, cursor_position

_WAIT = 'Wait a moment, then press {tick} again.'
# What the page says of a key that came too soon to open its form, by the
# action of the key.
_WAIT_HINTS = {
    'add': WAIT_TO_ADD,
    'edit': 'Wait two seconds, then press {edit} again.',
    'edit_subtask': 'Wait two seconds, then press {edit_subtask} again.',
    'note': 'Wait a moment, then press {note} again.',
    'note_subtask': 'Wait a moment, then press {note_subtask} again.',
}
# What the page says of a key for the subtask under the cursor, by the action
# of the key: in a task without a subtask, and after a read moved the cursor.
_NO_SUBTASK = {
    'edit_subtask': (
        'this task has no subtask to change: press {edit} to change the task '
        'itself'
    ),
    'note_subtask': (
        'this task has no subtask: press {note} to add a note to the task '
        'itself'
    ),
}
_STEPS = {
    'edit_subtask': 'wait two seconds and press {edit_subtask}',
    'note_subtask': 'wait a moment and press {note_subtask}',
}
_MOVED = (
    'the list changed, and the cursor stands on another subtask: look at it, '
    'then {step} again.'
)
_TALL = (
    'the screen has no room for the whole line of this subtask, so the '
    '{tick} key does not tick it: make the window larger.'
)
_NO_HISTORY = 'This task has no id, so the journal holds no history of it.'


class TaskScreen(PageScreen):
    """One open task: its fields, its description, its subtasks, its notes."""

    BINDINGS: ClassVar[list[BindingType]] = [
        # A footer of 80 columns has no room for a key with `show=False`.
        bound('read_again', 'read_again', show=False),
        bound('tick', 'tick'),
        bound('edit', 'edit'),
        bound('edit_subtask', 'edit_subtask', show=False),
        bound('note', 'note', show=False),
        bound('note_subtask', 'note_subtask', show=False),
        bound('add', 'add'),
        bound('done', 'close(False)'),
        bound('scratch', 'close(True)'),
        bound('history', 'history'),
        BACK,
        HELP,
    ]

    kind = 'task'
    _pane: 'TaskPane'

    def __init__(self, session: Session, key: TaskKey) -> None:
        super().__init__(session)
        self._pane = TaskPane()
        self._key = key
        # What the page says of the last key, if anything.
        self._hints: tuple[str, ...] = ()

    def show(self) -> None:
        """Show the page of the task, with its hint above the notices."""
        self._pane.show(self._page, (*self._hints, *self._session.notices))

    @property
    def _page(self) -> TaskPage:
        """The page of the task in the last read."""
        notes = self._session.notes(self._key.task_id)
        return TaskPage(self._session.view, self._found_key, notes)

    @property
    def _found_key(self) -> TaskKey:
        """The key in the list that holds the task in the last read."""
        return self._key.found_in(self._session.view)

    def on_resize(self) -> None:
        """Keep the cursor on the screen: a line can wrap at another width.

        A banner gives only the text another size: `TaskText` follows that.
        """
        self._text.reveal_cursor()

    def action_close(self, scratch: bool) -> None:
        """Ask the program for a close, if the task is open."""
        closing = self._page.closing(scratch=scratch)
        if closing:
            self.post_message(self.Asked(self, closing))

    def action_tick(self) -> None:
        """Ask the program to tick the subtask under the cursor.

        For a ticked one, it asks to open the subtask again. A line that the
        user cannot see, or did not choose, takes neither.
        """
        subtask = self._text.subtask
        if subtask is None:
            return
        if not self._text.is_cursor_seen:
            self._text.reveal_cursor()
            # The last hint is gone from the screen then, and gives its room.
            self.call_after_refresh(self._explain_tall_line)
        elif not self._text.is_chosen(subtask):
            self._ask_again(said('press {tick}'))
        elif subtask.reopening:
            self.post_message(self.ReopenAsked(self, subtask.reopening))
        elif subtask.refusal:
            self._tell(subtask.refusal)
        else:
            self.post_message(self.Ticked(self, subtask.closing))

    @property
    def _text(self) -> 'TaskText':
        """The text with the cursor."""
        return self._pane.text

    def _explain_tall_line(self) -> None:
        """Say why no key ticks a line that the screen has no room for."""
        if self._text.is_cursor_tall:
            self._tell(said(_TALL))

    def _ask_again(self, step: str) -> None:
        """Say that a read moved the cursor, and that `step` then counts."""
        self._text.choose_cursor()
        self._tell(_MOVED.format(step=step))
        self._text.reveal_cursor()

    def _tell(self, hint: str) -> None:
        """Show a hint in the banner, until the user presses another key."""
        self._hints = (hint,)
        self.show()

    def drop_hint(self) -> None:
        """Take the hint away, if there is one."""
        if self._hints:
            self._hints = ()
            self.show()

    def refuse_tick(self) -> None:
        """Say that a key came too soon to tick."""
        if self._text.subtask:
            self._tell(said(_WAIT))

    def takes(self, key: Key, *, hurried: bool) -> bool:
        """Whether the screen takes `key`. A tick has a guard of its own.

        A key that opens a form can be a letter of a text if it soon follows
        another key, and the user can press one before the page shows its task.
        """
        return key.key not in names(*_WAIT_HINTS) or (
            self.is_fresh(key) and not hurried
        )

    def refuse(self, key: Key) -> None:
        """Say how a key that the screen did not take can open its form."""
        if self._page.addition:
            for row, hint in _WAIT_HINTS.items():
                if key.key in names(row):
                    self._tell(said(hint))

    def action_add(self) -> None:
        """Ask the program for the form of a new subtask, or say why not."""
        self._ask(self._page.addition, self.AddAsked)

    def action_edit(self) -> None:
        """Ask the program for the form of the task, or say why not."""
        self._ask(self._page.edit, self.EditAsked)

    def action_edit_subtask(self) -> None:
        """Ask for the form of the subtask under the cursor, or say why not."""
        subtask = self._chosen_subtask('edit_subtask')
        if subtask:
            self._post(
                self.EditAsked(self, subtask.edit), subtask.edit_refusal
            )

    def _chosen_subtask(self, row: str) -> OutlineLine | None:
        """The subtask under the cursor, or None if the user did not choose it.

        The page says why it gives None, but for a task that is not open.
        `row` is the action of the key.
        """
        subtask = self._text.subtask
        if subtask is None:
            if self._page.edit:
                self._tell(said(_NO_SUBTASK[row]))
            return None
        if not self._text.is_chosen(subtask):
            self._ask_again(said(_STEPS[row]))
            return None
        return subtask

    def _post(self, asked: Message, refusal: str) -> None:
        """Ask the program for a form, or say why there is none."""
        if refusal:
            self._tell(refusal)
        else:
            self.post_message(asked)

    def action_note(self) -> None:
        """Ask the program for the form of a new note, or say why not."""
        self._ask(self._page.annotation, self.NoteAsked)

    def action_note_subtask(self) -> None:
        """Ask for the form of a note on the subtask, or say why not."""
        subtask = self._chosen_subtask('note_subtask')
        if subtask:
            self._post(
                self.NoteAsked(self, subtask.annotation), subtask.note_refusal
            )

    def _ask(
        self,
        change: Addition | Annotation | Edit | None,
        asked: Callable[['TaskScreen', Any], Message],
    ) -> None:
        """Ask for the form of `change`, if the task is open and has an id."""
        if change:
            self._post(asked(self, change), change.refusal)

    def action_history(self) -> None:
        """Open the history of the task, or say why there is none.

        A second key press can arrive below the new screen, and it opens
        nothing.
        """
        if not self.is_active:
            return
        if self._key.task_id:
            self.app.push_screen(
                HistoryScreen(self._session, self._key.task_id)
            )
        else:
            self._tell(_NO_HISTORY)

    def follow(self, outcome: Outcome) -> None:
        """Put the cursor on a new subtask."""
        if outcome.task_id:
            self.show()
            self._text.choose(outcome.task_id)
        super().follow(outcome)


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
        self._rows: list[Static] = []
        self._notes = Static()

    def compose(self) -> ComposeResult:
        """The widgets around the outline."""
        yield self._above
        yield self._notes

    def show(self, page: TaskPage) -> None:
        """Fill the widgets with `page`.

        The cursor stays on the screen. If the user has scrolled away from
        it, only another outline or another size of the terminal brings it
        back.
        """
        if self._is_away:
            # No place counts as that of the last jump: the user can scroll back
            # to it.
            self._revealed_y = inf
        if self._shows_cursor and not self.app.animator.is_being_animated(
            self, 'scroll_y'
        ):
            self.reveal_cursor()
        self._above.update(_above_outline(page))
        self._notes.update(Content('\n') + titled_lines('Notes', page.notes))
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
        return bool(self._rows) and self.region.contains_region(
            self._rows[self._position].region
        )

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
        new_rows = [Static() for _ in lines[len(self._rows) :]]
        self.mount_all(new_rows, before=self._notes)
        self._rows = [*self._rows[: len(lines)], *new_rows]
        for row, line in zip(self._rows, lines):
            row.update(marked_line(line.entry))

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


def _rows(lines: Sequence[OutlineLine]) -> list[tuple[str | None, Entry]]:
    """What the rows of an outline show, and the subtask of each."""
    return [(line.task_id, line.entry) for line in lines]


def _above_outline(page: TaskPage) -> Content:
    """The heading, each block, and the title of the outline."""
    parts = [Content.styled(page.heading, TONES['heading'])]
    for block in page.blocks:
        parts.append(titled_lines(block.title, block.entries))
    if page.outline:
        parts.append(titled_lines('Subtasks', ()))
    return Content('\n\n').join(parts)
