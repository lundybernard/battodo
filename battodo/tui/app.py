"""The Textual app of the terminal UI: a widget module, as `screens.py` is."""

from functools import partial
from typing import ClassVar

from textual.app import App
from textual.binding import BindingType
from textual.worker import Worker, WorkerState

from .closing import Outcome
from .forms import QuestionScreen
from .screens import HomeScreen, PageScreen, TaskScreen
from .session import Session
from .task_page import QuestionPage
from .text import one_line


class TodoApp(App[None]):
    """The program: the source of a session, and the home screen first."""

    TITLE = 'battodo'
    ENABLE_COMMAND_PALETTE = False
    BINDINGS: ClassVar[list[BindingType]] = [('q,ctrl+c', 'quit', 'Quit')]
    # The screen that asked for the last write.
    _task_screen: TaskScreen

    def __init__(self, session: Session) -> None:
        super().__init__()
        self._session = session
        self.sub_title = one_line(str(session.source_dir))

    def get_default_screen(self) -> HomeScreen:
        """The screen at the bottom of the stack."""
        return HomeScreen(self._session)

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
        self._task_screen.follow(outcome.list_name)
        if outcome.closed and self._task_screen.is_active:
            # The screen below shows itself.
            self.pop_screen()
        elif isinstance(self.screen, PageScreen):
            self.screen.show()
