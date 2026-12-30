"""The screen of one task: a widget module, as `screens.py` is."""

from typing import ClassVar

from textual.binding import BindingType

from .fresh_screen import bound, wait_hint
from .history_pane import HistoryPane
from .key_table import TABLE, said
from .models import TaskKey
from .outcome import Outcome
from .page_message import (
    AddAsked,
    EditAsked,
    ManageAsked,
    NoteAsked,
    ReopenAsked,
    Ticked,
)
from .page_screen import BACK, HELP, PageScreen
from .pane_screen import PaneScreen
from .session import Session
from .task_page import OutlineLine, TaskPage
from .task_text import TaskPane, TaskText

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


class TaskScreen(PageScreen):
    """One open task: its fields, its description, its subtasks, its notes."""

    BINDINGS: ClassVar[list[BindingType]] = [
        bound('read_again', 'read_again'),
        bound('tick', 'tick'),
        bound('edit', 'edit'),
        bound('edit_subtask', 'edit_subtask'),
        bound('note', 'note'),
        bound('note_subtask', 'note_subtask'),
        bound('add', 'add'),
        bound('done', "manage('done')"),
        bound('scratch', "manage('scratched')"),
        bound('manage_subtask', 'manage_subtask'),
        bound('history', 'history'),
        bound('history_subtask', 'history_subtask'),
        BACK,
        HELP,
    ]

    kind = 'task'
    _forms = (
        'add',
        'edit',
        'edit_subtask',
        'note',
        'note_subtask',
        'done',
        'scratch',
        'manage_subtask',
    )
    _pane: 'TaskPane'

    def __init__(self, session: Session, key: TaskKey) -> None:
        super().__init__(session)
        self._pane = TaskPane()
        self._key = key

    def show(self) -> None:
        """Show the page of the task, with its hint above the notices."""
        self._pane.show(self._page, self._notices)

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

    @property
    def is_gone(self) -> bool:
        """Whether the last read succeeded without the open task."""
        return self._page.is_gone

    def action_tick(self) -> None:
        """Ask the program for the form that closes the subtask, or the task.

        The task has the form where it has no subtask. With `at_once` in the
        row of the key, the program ticks the subtask instead. For a ticked
        one, it asks to open the subtask again. A line that the user cannot
        see, or did not choose, takes neither.
        """
        subtask = self._text.subtask
        if not self._has_subtask:
            self.action_manage('done')
        elif self.opens_form and subtask and self._text.is_chosen(subtask):
            self.action_manage_subtask()
        elif subtask is None or not self._text.is_cursor_seen:
            self._text.reveal_cursor()
            # The last hint is gone from the screen then, and gives its room.
            self.call_after_refresh(self._explain_tall_line)
        elif not self._text.is_chosen(subtask):
            self._ask_again('tick')
        elif subtask.reopening:
            self.post_message(ReopenAsked(self, subtask.reopening))
        elif subtask.refusal:
            self._tell(subtask.refusal)
        else:
            self.post_message(Ticked(self, subtask.closing))

    @property
    def _text(self) -> 'TaskText':
        """The text with the cursor."""
        return self._pane.text

    def _explain_tall_line(self) -> None:
        """Say why no key ticks a line that the screen has no room for.

        Another page can stand above this one by this time.
        """
        if self.is_active and self._text.is_cursor_tall:
            self._tell(said(_TALL))

    def _ask_again(self, row: str) -> None:
        """Say that a read moved the cursor; ask for the key of `row` again."""
        self._text.choose_cursor()
        self._tell(said(_MOVED.format(row=row)))
        self._text.reveal_cursor()

    def accept(self) -> None:
        """Take each line of the last key away: the page took a key."""
        super().accept()
        self._message_row.clear()

    def refuse_tick(self, *, after_text: bool) -> None:
        """Say how the key ticks, after a press that did not.

        A longer pause before the first press may not help, so the line asks
        for a second one, but soon after a text it asks for the pause first.
        """
        if self._text.subtask and not self.opens_form:
            hint = said(_WAIT if after_text else _SECOND)
            self._refuse(hint)

    @property
    def opens_form(self) -> bool:
        """Whether the key of a tick opens a form, and so writes nothing."""
        subtask = self._text.subtask
        if subtask is None:
            return not self._has_subtask
        return subtask.is_open and not TABLE['tick'].at_once

    @property
    def _has_subtask(self) -> bool:
        """Whether the task has a subtask, open or ticked.

        A key can arrive before the text has its lines, so this reads the page
        and not the text.
        """
        return bool(self._page.outline)

    def _refuse(self, hint: str) -> None:
        """Show the line of a refused key in place of the last hint."""
        self._drop_hints()
        self._message_row.say(self._counted(hint))

    def action_add(self) -> None:
        """Ask the program for the form of a new subtask, or say why not."""
        self._ask(self._page.addition, AddAsked)

    def action_edit(self) -> None:
        """Ask the program for the form of the task, or say why not."""
        self._ask(self._page.edit, EditAsked)

    def action_edit_subtask(self) -> None:
        """Ask for the form of the subtask under the cursor, or say why not."""
        subtask = self._chosen_subtask('edit_subtask')
        if subtask:
            self._post(EditAsked(self, subtask.edit), subtask.edit_refusal)

    def _chosen_subtask(self, row: str) -> OutlineLine | None:
        """The subtask under the cursor, or None if the user did not choose it.

        The page says why it gives None, but for a task that is not open.
        `row` is the action of the key.
        """
        subtask = self._text.subtask
        if subtask is None:
            if self._page.edit:
                self._message_row.say(said(_NO_SUBTASK[row]))
            return None
        if not self._text.is_chosen(subtask):
            self._ask_again(row)
            return None
        return subtask

    def action_note(self) -> None:
        """Ask the program for the form of a new note, or say why not."""
        self._ask(self._page.annotation, NoteAsked)

    def action_note_subtask(self) -> None:
        """Ask for the form of a note on the subtask, or say why not."""
        subtask = self._chosen_subtask('note_subtask')
        if subtask:
            self._post(
                NoteAsked(self, subtask.annotation), subtask.note_refusal
            )

    def action_manage(self, outcome: str) -> None:
        """Ask the program for the form that closes the task, or say why not.

        The form shows `outcome` first.
        """
        managing = self._page.managing(outcome, self._session.today)
        self._ask(managing, ManageAsked)

    def action_manage_subtask(self) -> None:
        """Ask for the form that closes the subtask, or say why not."""
        subtask = self._chosen_subtask('manage_subtask')
        if subtask:
            managing = subtask.managing('done', self._session.today)
            self._post(ManageAsked(self, managing), subtask.manage_refusal)

    def action_history(self) -> None:
        """Open the history of the task, or say why there is none."""
        self._open_history(self._key.task_id, is_subtask=False)

    def _open_history(self, task_id: str | None, *, is_subtask: bool) -> None:
        """Open the history of a task or a subtask, if it has an id.

        A second key press can arrive below the new screen, and it opens
        nothing.
        """
        if not self.is_active:
            return
        if task_id:
            pane = HistoryPane(self._session, task_id, is_subtask=is_subtask)
            self.app.push_screen(PaneScreen(self._session, pane))
        else:
            holder = 'subtask' if is_subtask else 'task'
            self._message_row.say(_NO_HISTORY.format(holder=holder))

    def action_history_subtask(self) -> None:
        """Open the history of the subtask under the cursor, or say why not."""
        subtask = self._chosen_subtask('history_subtask')
        if subtask:
            self._open_history(subtask.task_id, is_subtask=True)

    def follow(self, outcome: Outcome) -> None:
        """Put the cursor on a new subtask."""
        if outcome.task_id:
            self.show()
            self._text.choose(outcome.task_id)
        super().follow(outcome)
