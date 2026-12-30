"""The screen of one task: a widget module, as `screens.py` is."""

from collections.abc import Callable
from typing import ClassVar, cast

from textual.binding import BindingType

from .fresh_screen import bound
from .models import TaskKey
from .outcome import Outcome
from .page_message import Request
from .page_screen import BACK, HELP, PageScreen
from .pane_screen import PaneScreen
from .session import Session
from .task_pane import Reply, TaskPane

# The rows of the key table whose replies come from the pane, in the order of
# the help.
_ROWS = (
    'tick',
    'edit',
    'edit_subtask',
    'note',
    'note_subtask',
    'add',
    'done',
    'scratch',
    'manage_subtask',
    'history',
    'history_subtask',
)


class TaskScreen(PageScreen):
    """The screen that holds the pane of one task."""

    BINDINGS: ClassVar[list[BindingType]] = [
        bound('read_again', 'read_again'),
        *(bound(row, f"act('{row}')") for row in _ROWS),
        BACK,
        HELP,
    ]

    kind = 'task'
    _forms = TaskPane.forms
    _pane: TaskPane

    def __init__(self, session: Session, key: TaskKey) -> None:
        super().__init__(session)
        self._pane = TaskPane(session, key)

    def show(self) -> None:
        """Show the page of the task."""
        self._pane.show()

    def on_resize(self) -> None:
        """Keep the cursor of the pane on the screen."""
        self._pane.keep_cursor()

    @property
    def is_gone(self) -> bool:
        """Whether the last read succeeded without the open task."""
        return self._pane.is_gone

    def action_act(self, row: str) -> None:
        """Do what the key of `row` stands for on the page."""
        action = cast(Callable[[], Reply], self._pane.actions[row])
        self._give(action())

    def _give(self, reply: Reply) -> None:
        """Post, open or say what the pane gives for a key.

        A second key press can arrive below a new screen, and it opens
        nothing.
        """
        if isinstance(reply, Request):
            self.post_message(reply.asked(self, reply.change))
        elif reply == '' or not self.is_active:
            return
        elif isinstance(reply, str):
            self._message_row.say(reply)
        else:
            self.app.push_screen(PaneScreen(self._session, reply))

    def accept(self) -> None:
        """Take each line of the last key away: the page took a key."""
        super().accept()
        self._message_row.clear()

    def _tell(self, hint: str) -> None:
        """Show a hint in the banner, until the user presses another key."""
        self._pane.tell(hint)

    def _drop_hints(self) -> None:
        """Take the hint away from the top of the page, if there is one."""
        self._pane.drop_hint()

    def refuse_tick(self, *, after_text: bool) -> None:
        """Say how the key ticks, in place of the last hint."""
        line = self._pane.tick_refusal(after_text=after_text)
        if line:
            self._drop_hints()
            self._message_row.say(self._counted(line))

    @property
    def opens_form(self) -> bool:
        """Whether the key of a tick opens a form, and so writes nothing."""
        return self._pane.opens_form

    def follow(self, outcome: Outcome) -> None:
        """Put the cursor on a new subtask."""
        self._pane.follow(outcome)
        super().follow(outcome)
