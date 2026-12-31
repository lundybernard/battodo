"""The screens that hold a pane of lines: a widget module."""

from collections.abc import Callable, Mapping
from typing import ClassVar, cast

from textual.binding import BindingType

from .fresh_screen import bound
from .labels import HEADINGS
from .line_pane import HomePane, ListPane
from .outcome import Outcome
from .page_message import Request
from .page_screen import BACK, HELP, PageScreen
from .pane_screen import PaneScreen
from .screens import LineList
from .session import Session
from .task_pane import TaskPane

# What a pane gives for a key or a line.
_Reply = Request | ListPane | TaskPane | str


class LineScreen(PageScreen):
    """A page of lines. Its pane says what a key does."""

    BINDINGS: ClassVar[list[BindingType]] = [
        bound('tick', "act('tick')"),
        bound('add', "act('add')"),
        bound('done', "act('done')"),
        bound('scratch', "act('scratch')"),
    ]

    # The page shows more than one task.
    stays = True
    _forms = HomePane.forms
    _pane: HomePane | ListPane

    def __init__(self, session: Session, pane: HomePane | ListPane) -> None:
        super().__init__(session)
        self._pane = pane

    def on_screen_resume(self) -> None:
        """Take the last line away: it is about a key from before."""
        self._message_row.clear()

    def show(self) -> None:
        """Show the page of the last read."""
        self._pane.show()

    def accept(self) -> None:
        """Take the line and the hint of the last key away."""
        super().accept()
        self._pane.drop_hint()

    def refuse_keys(self) -> None:
        """Say that the keys for a form that is closed did nothing."""
        self._pane.tell(HEADINGS['keys_dropped'])

    def follow(self, outcome: Outcome) -> None:
        """Show the page of a new read, with the cursor on a new task."""
        self._pane.follow(outcome)
        super().follow(outcome)

    def action_act(self, row: str) -> None:
        """Do what the key of `row` stands for on the page."""
        # The screen binds an action of its own to each other row.
        reply = cast(Callable[[], _Reply], self._pane.actions[row])
        self._give(reply())

    def on_line_list_opened(self, event: LineList.Opened) -> None:
        """Do what the pane gives for a line that a key or a click opens.

        A second key press can arrive before the new screen does, and it
        opens nothing.
        """
        if self.is_active:
            # A click on a line is no key, so the hint of the last key is
            # still there.
            self._pane.drop_hint()
            self._give(self._pane.opened(event.line))

    def _give(self, reply: _Reply) -> None:
        """Post, open or say what the pane gives for a key or a line."""
        if reply == '':
            return
        if isinstance(reply, Request):
            self.post_message(reply.asked(self, reply.change))
        elif reply == HEADINGS['no_line']:
            # The next key keeps this line.
            self._message_row.say(HEADINGS['no_line'])
        elif isinstance(reply, str):
            self._remark(reply)
        elif isinstance(reply, ListPane):
            self.app.push_screen(ListScreen(self._session, reply))
        else:
            self.app.push_screen(PaneScreen(self._session, reply))


class HomeScreen(LineScreen):
    """The ranked view across the lists, one section per list."""

    BINDINGS: ClassVar[list[BindingType]] = [
        bound('every_list', "act('every_list')"),
        HELP,
        bound('how_to_quit', "act('how_to_quit')"),
    ]

    kind = 'home'
    # No page is above this one.
    _commands: ClassVar[Mapping[str, str]] = {
        **LineScreen._commands,
        'save_and_leave': "act('how_to_quit')",
    }

    def __init__(self, session: Session) -> None:
        super().__init__(session, HomePane(session))


class ListScreen(LineScreen):
    """One list in full, parked or not."""

    BINDINGS: ClassVar[list[BindingType]] = [BACK, HELP]

    kind = 'list'
