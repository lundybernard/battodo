"""The pane of one task: a widget module, as `app.py` is."""

from collections.abc import Callable, Mapping
from functools import partial
from typing import ClassVar, Literal, TypeVar

from textual.app import ComposeResult
from textual.containers import Vertical
from textual.message import Message

from .addition import Addition
from .annotation import Annotation
from .closing import Closing
from .edit import Edit
from .fresh_screen import wait_hint
from .history_pane import HistoryPane
from .key_table import TABLE, said
from .managing import Managing
from .models import TaskKey, with_notices
from .outcome import Outcome
from .page_message import (
    AddAsked,
    AskingPage,
    EditAsked,
    ManageAsked,
    NoteAsked,
    ReopenAsked,
    Request,
    Ticked,
)
from .page_screen import Banner
from .session import Session
from .task_page import OutlineLine, TaskPage
from .task_text import TaskText

# What a key gives to the screen: a request to post, a pane to open, or a line
# for the message row, '' for none.
_Reply = Request | HistoryPane | str
# A change that a key of the page can ask for.
C = TypeVar('C', Addition, Annotation, Closing, Edit, Managing)
# What the page says of a key that came too soon to tick: soon after a text,
# and at any other time.
_WAIT = wait_hint('{tick}', '2 seconds')
_SECOND = 'Press {tick} a second time, after 1 second without a key.'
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
    'history_subtask': (
        'this task has no subtask: press {history} to open the history of the '
        'task itself'
    ),
    'manage_subtask': (
        'this task has no subtask: press {done} to manage the task itself'
    ),
}
_MOVED = (
    'the list changed, and the cursor stands on another subtask: look at it, '
    'then press {{{row}}} again.'
)
_TALL = (
    'the screen has no room for the whole line of this subtask, so the '
    '{tick} key does not tick it: make the window larger.'
)
_NO_HISTORY = 'This {holder} has no id, so the journal holds no history of it.'


class TaskPane(Vertical):
    """One open task: its fields, its description, its subtasks, its notes."""

    # The page: a row of `BOTTOM_ROWS`, and a heading in `help_page.py`.
    kind = 'task'
    # Whether a key of the page can ask for a write.
    asks: ClassVar[Literal[True]] = True
    # Whether the page stays after its write is done.
    stays = False
    # The actions that open a form for a task that the page shows.
    forms: ClassVar[tuple[str, ...]] = (
        'add',
        'edit',
        'edit_subtask',
        'note',
        'note_subtask',
        'update',
        'done',
        'scratch',
        'manage_subtask',
    )
    # The commands that are not the same on every page.
    commands: ClassVar[Mapping[str, str]] = {
        'show_help': 'screen.help',
        'read_source': 'screen.read_again',
    }
    # What the page says of the last key, if it can need more than one row.
    _hints: tuple[str, ...] = ()

    def __init__(self, session: Session, key: TaskKey) -> None:
        super().__init__()
        self._session = session
        self._key = key
        self._banner = Banner()
        self._text = TaskText()
        # What the key of each row does: an action of the screen, or a method
        # that gives the screen its reply.
        self.actions: Mapping[str, str | Callable[[], _Reply]] = {
            'read_again': 'screen.read_again',
            'banner_down': 'screen.scroll_banner(1)',
            'banner_up': 'screen.scroll_banner(-1)',
            'update': self._update,
            'tick': self._tick,
            'edit': self._edit,
            'edit_subtask': self._edit_subtask,
            'note': self._note,
            'note_subtask': self._note_subtask,
            'add': self._add,
            'done': partial(self._manage, 'done'),
            'scratch': partial(self._manage, 'scratched'),
            'manage_subtask': partial(
                self._manage_subtask, 'manage_subtask', 'done'
            ),
            'history': self._history,
            'history_subtask': self._history_subtask,
            'back': 'screen.leave',
            'help': 'screen.help',
        }

    def compose(self) -> ComposeResult:
        """The widgets of the pane."""
        yield self._banner
        yield self._text

    def show(self) -> None:
        """Show the page of the task, with its hint above the notices."""
        self._fill(self._page)

    @property
    def _page(self) -> TaskPage:
        """The page of the task in the last read."""
        notes = self._session.notes(self._key.task_id)
        return TaskPage(self._session.view, self._found_key, notes)

    @property
    def _found_key(self) -> TaskKey:
        """The key in the list that holds the task in the last read."""
        return self._key.found_in(self._session.view)

    def _fill(self, page: TaskPage) -> None:
        """Fill the widgets with `page`, below the notices of a write."""
        self._banner.show(with_notices(self._notices, page.banner))
        self._text.show(page)

    @property
    def _notices(self) -> tuple[str, ...]:
        """The hint, then what the session says of a write."""
        return (*self._hints, *self._session.notices)

    def keep_cursor(self) -> None:
        """Keep the cursor on the screen: a line can wrap at another width.

        A banner gives only the text another size: `TaskText` follows that.
        """
        self._text.reveal_cursor()

    @property
    def is_gone(self) -> bool:
        """Whether the last read succeeded without the open task."""
        return self._page.is_gone

    def _update(self) -> _Reply:
        """Ask for the form of the subtask, or of the task without one."""
        if not self._has_subtask:
            return self._manage('open')
        # A key can arrive before the text has its lines.
        if self._text.subtask is None:
            return ''
        return self._manage_subtask('update', 'open')

    def _tick(self) -> _Reply:
        """Ask for the form that closes the subtask, or the task.

        The task has the form where it has no subtask. With `at_once` in the
        row of the key, the program ticks the subtask instead. For a ticked
        one, it asks to open the subtask again. A line that the user cannot
        see, or did not choose, takes neither.
        """
        subtask = self._text.subtask
        if not self._has_subtask:
            return self._manage('done')
        if self.opens_form and subtask and self._text.is_chosen(subtask):
            return self._manage_subtask('tick', 'done')
        if subtask is None or not self._text.is_cursor_seen:
            self._text.reveal_cursor()
            # The last hint is gone from the screen then, and gives its room.
            self.call_after_refresh(self._explain_tall_line)
            return ''
        if not self._text.is_chosen(subtask):
            return self._ask_again('tick')
        if subtask.reopening:
            return Request(ReopenAsked, subtask.reopening)
        return self._request(Ticked, subtask.closing, subtask.refusal)

    @property
    def _has_subtask(self) -> bool:
        """Whether the task has a subtask, open or ticked.

        A key can arrive before the text has its lines, so this reads the page
        and not the text.
        """
        return bool(self._page.outline)

    @property
    def opens_form(self) -> bool:
        """Whether the key of a tick opens a form, and so writes nothing."""
        subtask = self._text.subtask
        if subtask is None:
            return not self._has_subtask
        return subtask.is_open and not TABLE['tick'].at_once

    def _explain_tall_line(self) -> None:
        """Say why no key ticks a line that the screen has no room for.

        Another page can stand above this one by this time, or this one is
        closed.
        """
        if self._is_highest and self._text.is_cursor_tall:
            self.tell(said(_TALL))

    @property
    def _is_highest(self) -> bool:
        """Whether the screen of the pane is the highest one."""
        # A pane that has left its screen has no `screen` to ask.
        return self.is_attached and self.screen.is_active

    def _ask_again(self, row: str) -> str:
        """Say that a read moved the cursor; ask for the key of `row` again."""
        self._text.choose_cursor()
        self.tell(said(_MOVED.format(row=row)))
        self._text.reveal_cursor()
        return ''

    def _request(
        self,
        asked: Callable[[AskingPage, C], Message],
        change: C,
        refusal: str,
    ) -> _Reply:
        """Ask for a change, or say in the banner why there is none."""
        if refusal:
            self.tell(refusal)
            return ''
        return Request(asked, change)

    def tell(self, hint: str) -> None:
        """Show a hint in the banner, until the page takes another key."""
        self._hints = (hint,)
        self.show()

    def drop_hint(self) -> None:
        """Take the hint away from the top of the page, if there is one."""
        if self._hints:
            self._hints = ()
            self.show()

    def tick_refusal(self, *, after_text: bool) -> str:
        """How the key ticks, after a press that did not, or '' for no line.

        A longer pause before the first press may not help, so the line asks
        for a second one, but soon after a text it asks for the pause first.
        """
        if self._text.subtask and not self.opens_form:
            return said(_WAIT if after_text else _SECOND)
        return ''

    def _add(self) -> _Reply:
        """Ask for the form of a new subtask, or say why not."""
        return self._of_task(AddAsked, self._page.addition)

    def _of_task(
        self, asked: Callable[[AskingPage, C], Message], change: C | None
    ) -> _Reply:
        """Ask for a change of the task, if it is open and has an id."""
        return self._request(asked, change, change.refusal) if change else ''

    def _edit(self) -> _Reply:
        """Ask for the form of the task, or say why not."""
        return self._of_task(EditAsked, self._page.edit)

    def _edit_subtask(self) -> _Reply:
        """Ask for the form of the subtask under the cursor, or say why not."""
        subtask = self._chosen_subtask('edit_subtask')
        if isinstance(subtask, str):
            return subtask
        return self._request(EditAsked, subtask.edit, subtask.edit_refusal)

    def _chosen_subtask(self, row: str) -> OutlineLine | str:
        """The subtask under the cursor, or a reply if the user chose none.

        The reply says why, but for a task that is not open. `row` is the
        action of the key.
        """
        subtask = self._text.subtask
        if subtask is None:
            return said(_NO_SUBTASK[row]) if self._page.edit else ''
        if not self._text.is_chosen(subtask):
            return self._ask_again(row)
        return subtask

    def _note(self) -> _Reply:
        """Ask for the form of a new note, or say why not."""
        return self._of_task(NoteAsked, self._page.annotation)

    def _note_subtask(self) -> _Reply:
        """Ask for the form of a note on the subtask, or say why not."""
        subtask = self._chosen_subtask('note_subtask')
        if isinstance(subtask, str):
            return subtask
        return self._request(
            NoteAsked, subtask.annotation, subtask.note_refusal
        )

    def _manage(self, outcome: str) -> _Reply:
        """Ask for the form that manages the task, or say why not.

        The form shows `outcome` first.
        """
        managing = self._page.managing(outcome, self._session.today)
        return self._of_task(ManageAsked, managing)

    def _manage_subtask(self, row: str, outcome: str) -> _Reply:
        """Ask for the form that manages the subtask, or say why not.

        `row` is the action of the key. The form shows `outcome` first.
        """
        subtask = self._chosen_subtask(row)
        if isinstance(subtask, str):
            return subtask
        managing = subtask.managing(outcome, self._session.today)
        return self._request(ManageAsked, managing, subtask.manage_refusal)

    def _history(self) -> _Reply:
        """The history of the task, or why there is none."""
        return self._history_of(self._key.task_id, is_subtask=False)

    def _history_of(self, task_id: str | None, *, is_subtask: bool) -> _Reply:
        """The history of a task or a subtask, if it has an id."""
        if task_id:
            return HistoryPane(self._session, task_id, is_subtask=is_subtask)
        holder = 'subtask' if is_subtask else 'task'
        return _NO_HISTORY.format(holder=holder)

    def _history_subtask(self) -> _Reply:
        """The history of the subtask under the cursor, or why not."""
        subtask = self._chosen_subtask('history_subtask')
        if isinstance(subtask, str):
            return subtask
        return self._history_of(subtask.task_id, is_subtask=True)

    def follow(self, outcome: Outcome) -> None:
        """Put the cursor on a new subtask."""
        if outcome.task_id:
            self.show()
            self._text.choose(outcome.task_id)
