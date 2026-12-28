"""The screen of one task: a widget module, as `screens.py` is."""

from collections.abc import Callable
from typing import Any, ClassVar

from textual.binding import BindingType
from textual.events import Key
from textual.message import Message

from .addition import Addition
from .annotation import Annotation
from .edit import Edit
from .history_screen import HistoryScreen
from .key_table import names, said
from .models import TaskKey
from .outcome import Outcome
from .page_screen import (
    BACK,
    HELP,
    WAIT_TO_ADD,
    PageScreen,
    bound,
    wait_hint,
)
from .session import Session
from .task_page import OutlineLine, TaskPage
from .task_text import TaskPane, TaskText

# What the page says of a key that came too soon to tick: soon after a text,
# and at any other time.
_WAIT = wait_hint('{tick}', '2 seconds')
_SECOND = 'Press {tick} a second time, after 1 second without a key.'
# What the page says of a key that came too soon to open its form, by the
# action of the key.
_WAIT_HINTS = {
    'add': WAIT_TO_ADD,
    'edit': wait_hint('{edit}', '2 seconds'),
    'edit_subtask': wait_hint('{edit_subtask}', '2 seconds'),
    'note': wait_hint('{note}'),
    'note_subtask': wait_hint('{note_subtask}'),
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
    'history_subtask': (
        'this task has no subtask: press {history} to open the history of the '
        'task itself'
    ),
}
# The history opens at once: its key writes nothing and opens no form.
_STEPS = {
    'edit_subtask': 'wait two seconds and press {edit_subtask}',
    'note_subtask': 'wait a moment and press {note_subtask}',
    'history_subtask': 'press {history_subtask}',
}
_MOVED = (
    'the list changed, and the cursor stands on another subtask: look at it, '
    'then {step} again.'
)
_TALL = (
    'the screen has no room for the whole line of this subtask, so the '
    '{tick} key does not tick it: make the window larger.'
)
_NO_HISTORY = 'This {holder} has no id, so the journal holds no history of it.'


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
        bound('history_subtask', 'history_subtask', show=False),
        BACK,
        HELP,
    ]

    kind = 'task'
    _pane: 'TaskPane'

    def __init__(self, session: Session, key: TaskKey) -> None:
        super().__init__(session)
        self._pane = TaskPane()
        self._key = key
        # What the page says of the last key, if it can need more than one row.
        self._hints: tuple[str, ...] = ()

    def show(self) -> None:
        """Show the page of the task, with its hint above the notices."""
        notices = (*self._hints, *self._session.notices)
        self._pane.show(self._page, notices)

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
            self._refuse_no_subtask()
        elif not self._text.is_cursor_seen:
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

    def accept(self) -> None:
        """Take the hint away, if there is one: the page took a key."""
        super().accept()
        self._take_hint_away()

    def _take_hint_away(self) -> None:
        """Show neither a hint in the banner nor a line of a key."""
        self._message_row.clear()
        if self._hints:
            self._hints = ()
            self.show()

    def refuse_tick(self, *, after_text: bool) -> None:
        """Say how the key ticks, after a press that did not.

        A longer pause before the first press may not help, so the line asks
        for a second one, but soon after a text it asks for the pause first.
        """
        if self._text.subtask:
            hint = said(_WAIT if after_text else _SECOND)
            self._refuse(hint)
        else:
            self._refuse_no_subtask()

    def _refuse_no_subtask(self) -> None:
        """Say that an open task has no subtask to tick.

        A key can arrive before the text has its lines, so this reads the page
        and not the text.
        """
        if self._page.edit and not self._page.outline:
            self._answer('no_subtask')

    def _refuse(self, hint: str) -> None:
        """Show the line of a refused key in place of the last hint."""
        self._take_hint_away()
        self._message_row.say(self._counted(hint))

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
            for row, text in _WAIT_HINTS.items():
                if key.key in names(row):
                    self._refuse(said(text))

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
                self._message_row.say(said(_NO_SUBTASK[row]))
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
            self.app.push_screen(
                HistoryScreen(self._session, task_id, is_subtask=is_subtask)
            )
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
