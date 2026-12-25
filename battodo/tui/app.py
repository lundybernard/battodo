"""The Textual app of the terminal UI: a widget module, as `screens.py` is."""

from functools import partial
from typing import Any, ClassVar

from textual.app import App
from textual.binding import Binding, BindingType
from textual.events import Key
from textual.screen import Screen
from textual.worker import Worker, WorkerState

from .addition import Addition
from .form_page import FormPage
from .forms import FormScreen, QuestionScreen
from .outcome import Outcome
from .screens import HomeScreen, LineScreen, PageScreen, TaskScreen
from .session import Session
from .task_page import QuestionPage
from .text import one_line

# A key that the user holds comes again within this time, in seconds. The
# first repeat is the late one: a common delay is 0.66 seconds.
_REPEAT = 1.0
# A `y` confirms after this time without another key, in seconds.
_QUIET = 0.5


class TodoApp(App[None]):
    """The program: the source of a session, and the home screen first."""

    TITLE = 'battodo'
    ENABLE_COMMAND_PALETTE = False
    BINDINGS: ClassVar[list[BindingType]] = [
        ('q,ctrl+c', 'quit', 'Quit'),
        # The `ctrl+q` of Textual has priority: it overtakes the keys that
        # wait, and a `y` can be one of them.
        Binding('ctrl+q', 'quit', show=False),
    ]
    # The screen that asked for the last write.
    _task_screen: TaskScreen
    # Whether the user quit while a write ran.
    _quits = False

    def __init__(self, session: Session) -> None:
        super().__init__()
        self._session = session
        self._last_key: Key | None = None
        self.sub_title = one_line(str(session.source_dir))

    def get_default_screen(self) -> HomeScreen:
        """The screen at the bottom of the stack."""
        return HomeScreen(self._session)

    def on_key(self, event: Key) -> None:
        """Keep a key from a question that does not take it.

        Every key passes here, and Textual then gives it to the highest
        screen. That screen can be younger than the key.
        """
        hurried = self._hurries(event)
        self._last_key = event
        if self._top is None:
            event.prevent_default()
        elif isinstance(self._top, QuestionScreen) and not (
            self._top.takes(event, hurried=hurried)
        ):
            event.prevent_default()
            self._top.refuse(event)
        elif isinstance(self._top, FormScreen) and not self._top.is_fresh(
            event
        ):
            event.prevent_default()

    def _hurries(self, key: Key) -> bool:
        """Whether `key` follows the last one too soon to confirm."""
        last = self._last_key
        return last is not None and key.time - last.time < (
            _REPEAT if last.key == key.key else _QUIET
        )

    @property
    def _top(self) -> Screen[Any] | None:
        """The highest screen. A program that ends has none.

        Textual fails on a key without a screen.
        """
        return self.screen if self.screen_stack else None

    def on_line_screen_asked(self, event: LineScreen.Asked) -> None:
        """Show the form of a new task, or the reason for none.

        A second key press can arrive below the first form, and it opens
        nothing.
        """
        if not event.screen.is_active:
            return
        if self._session.accepts_addition(Addition(event.list_name)):
            page = FormPage(event.list_name, self._session.actor)
            self.push_screen(FormScreen(page))
        else:
            event.screen.show()

    def on_task_screen_asked(self, event: TaskScreen.Asked) -> None:
        """Show the question before a close, or the reason for none.

        A second key press can arrive below the first question, and it asks
        nothing.
        """
        if not event.screen.is_active:
            return
        if self._session.accepts(event.closing):
            page = QuestionPage(event.closing, self._session.actor)
            self.push_screen(QuestionScreen(page), partial(self._write, event))
        else:
            event.screen.show()

    def _write(self, asked: TaskScreen.Asked, confirmed: bool | None) -> None:
        """Write a close that the user confirmed, in a thread of its own.

        No question opens while a write runs, so no second write starts.
        """
        if confirmed:
            self._session.begin(asked.closing)
            self._task_screen = asked.screen
            asked.screen.show()
            work = partial(self._session.close, asked.closing)
            self.run_worker(work, thread=True)

    async def action_quit(self) -> None:
        """End the program, or have the end of a write do so.

        A write that has a message for the user keeps the program open.
        """
        if self._session.writes:
            self._quits = True
        else:
            self.exit()

    async def on_worker_state_changed(
        self, event: Worker.StateChanged
    ) -> None:
        """Show the source after the write: a write is the only worker."""
        if event.state is WorkerState.SUCCESS:
            self._show_after(await event.worker.wait())

    def _show_after(self, outcome: Outcome) -> None:
        """Leave a closed task, or show it as it stands.

        The user can stand on another screen by this time, and stays there.
        """
        self._session.end(outcome)
        quits, self._quits = self._quits, False
        if quits and not outcome.messages:
            self.exit()
            return
        self._task_screen.follow(outcome.list_name)
        if outcome.written and self._task_screen.is_active:
            # The screen below shows itself.
            self.pop_screen()
        elif isinstance(self.screen, PageScreen):
            self.screen.show()
