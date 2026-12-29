"""The Textual app of the terminal UI: a widget module, as `screens.py` is."""

from collections.abc import Callable
from functools import partial
from typing import Any, ClassVar, TypeVar
from weakref import WeakSet

from textual.app import App
from textual.binding import Binding, BindingType
from textual.events import Key, Paste
from textual.screen import Screen
from textual.worker import Worker, WorkerState

from .closing import Closing
from .form_page import (
    AdditionPage,
    AnnotationPage,
    EditPage,
    FormPage,
    ManagingPage,
)
from .forms import FormScreen
from .help_page import HelpPage
from .help_screen import HelpScreen
from .key_table import TABLE, names
from .keys import QUIET, REPEAT, Press, TickKeys
from .labels import DAY_WIDTH, LABEL_WIDTH
from .outcome import Change, Outcome
from .page_screen import PageScreen, bound
from .question_page import QuestionPage
from .question_screen import QuestionScreen
from .reopen_page import ReopenPage
from .reopening import Reopening
from .screens import SHOWN_QUIT, HomeScreen, LineScreen
from .session import Session
from .task_screen import TaskScreen
from .text import one_line

# A change that a key can start without a form.
C = TypeVar('C', Closing, Reopening)
# The entries of the footer that name a second action too: what stands between
# the two keys, and the row of the second one.
_PAIRS = {
    'edit': ('/', 'edit_subtask'),
}


class TodoApp(App[None]):
    """The program: the source of a session, and the home screen first."""

    TITLE = 'battodo'
    CSS_PATH = 'tui.tcss'
    ENABLE_COMMAND_PALETTE = False
    BINDINGS: ClassVar[list[BindingType]] = [
        # The home screen shows the key: on another page, a user goes back.
        bound('quit', 'quit', show=False),
        # The `ctrl+q` of Textual has priority: it overtakes the keys that
        # wait, and one of them can confirm a question.
        Binding(','.join(TABLE['quit'].fixed), 'quit', show=False),
    ]
    # The screen that asked for the last write.
    _asker: PageScreen | FormScreen
    # Whether the user quit while a write ran.
    _quits = False
    # Whether each key after the one that saved a form is an Enter that comes
    # too soon after the key before it.
    _sent = False

    def __init__(self, session: Session) -> None:
        super().__init__()
        self._session = session
        self._last_key: Key | None = None
        # The last letter that did nothing on a page.
        self._stray_key: Key | None = None
        self._tick_keys = TickKeys()
        # The keys that no key press sent. Not every one of them reaches
        # `_note`, so the set keeps none alive.
        self._clicks: WeakSet[Key] = WeakSet()
        self.sub_title = one_line(str(session.source_dir))
        # The whole table, and the key that the home screen shows for `quit`: a
        # part of them would change the order of the footer.
        self.set_keymap(
            {row: ','.join(act.keys) for row, act in TABLE.items() if act.keys}
            | {SHOWN_QUIT: TABLE['quit'].names[0]}
        )

    def get_theme_variable_defaults(self) -> dict[str, str]:
        """The widths that `tui.tcss` shares with the texts of the pages."""
        return {'label-width': str(LABEL_WIDTH), 'day-width': str(DAY_WIDTH)}

    def get_key_display(self, binding: Binding) -> str:
        """The key as the footer shows it, or the keys of a pair."""
        shown = super().get_key_display(binding)
        if binding.id not in _PAIRS:
            return shown
        gap, row = _PAIRS[binding.id]
        return f'{shown}{gap}{self._key_text(TABLE[row].names[0])}'

    def _key_text(self, key: str) -> str:
        """One key as the footer shows it."""
        return super().get_key_display(Binding(key, ''))

    def get_default_screen(self) -> HomeScreen:
        """The screen at the bottom of the stack."""
        return HomeScreen(self._session)

    def simulate_key(self, key: str) -> None:
        """Send a key for a click on the footer, and keep it as a click.

        A form can open below the pointer, so a click saves only after the
        time to see the form.
        """
        event = Key(key, None)
        if (
            key in names('save')
            and isinstance(self._top, FormScreen)
            and not self._top.is_fresh(event, after=QUIET)
        ):
            self._top.refuse_click()
            return
        self._clicks.add(event)
        self.post_message(event)

    def on_key(self, event: Key) -> None:
        """Keep a key from a screen that does not take it.

        Every key passes here, but for the keys that a form takes. Textual
        then gives it to the highest screen, which can be younger than the
        key.
        """
        self._keep_stray(event)
        hurried = self._note(event)
        if self._top is None or self._sent:
            event.prevent_default()
        elif isinstance(self._top, QuestionScreen) and not self._top.takes(
            event, hurried=hurried
        ):
            event.prevent_default()
            self._top.refuse(event)
        elif (
            isinstance(self._top, FormScreen) and not self._top.is_fresh(event)
        ) or (
            isinstance(self._top, PageScreen) and not self._top.takes(event)
        ):
            event.prevent_default()
        elif isinstance(self._top, TaskScreen):
            self._guard_tick(event, self._top)
        elif isinstance(self._top, QuestionScreen | LineScreen | HelpScreen):
            self._top.accept()

    def _keep_stray(self, key: Key) -> None:
        """Keep a letter that does nothing on a page.

        It can come to the page after a form opened on it.
        """
        if not key.is_printable:
            return
        if isinstance(self._top, FormScreen):
            self._top.note_stray(key.time)
        elif (
            isinstance(self._top, PageScreen)
            and key.key not in self._top.active_bindings
        ):
            self._stray_key = key

    def _note(self, key: Key) -> bool:
        """Keep `key` as the last one, and say whether it came too soon.

        A form gives its keys here too: they do not pass `on_key`.
        """
        # An Enter in a form, such as one after its save, opens no page. The key
        # of a tick manages the task of a line, so no tick follows it at once.
        ticks = key.key in names('tick')
        manages = ticks and isinstance(self._top, LineScreen)
        if manages or isinstance(self._top, FormScreen):
            self._tick_keys.note_text(key.time)
        else:
            self._tick_keys.note(
                key.key, key.time, self._top, typed=key not in self._clicks
            )
        hurried = self._hurries(key)
        self._last_key = key
        self._sent = self._sent and hurried and key.key == 'enter'
        return hurried

    def _hurries(self, key: Key) -> bool:
        """Whether `key` follows the last one too soon to start a change."""
        last = self._last_key
        return last is not None and key.time - last.time < (
            REPEAT if last.key == key.key else QUIET
        )

    def _guard_tick(self, key: Key, screen: TaskScreen) -> None:
        """Keep a key from the page of a task, if it can be no tick.

        Without a subtask, the key of a tick opens a form. That writes nothing,
        so it needs no guard.
        """
        press = self._tick_keys.press
        # The user can press the key before the page shows its lines.
        early = key.key in names('tick') and not screen.is_fresh(key)
        passes = press is Press.PASS or not screen.has_subtask
        if passes and not early:
            screen.accept()
            return
        key.prevent_default()
        if press is not Press.DROP:
            screen.refuse_tick(after_text=self._tick_keys.follows_text)

    def on_paste(self, event: Paste) -> None:
        """Keep a paste as a text, so no key ticks right after it."""
        self._tick_keys.note_text(event.time)
        if isinstance(self._top, PageScreen):
            self._top.refuse_paste()

    @property
    def _top(self) -> Screen[Any] | None:
        """The highest screen. A program that ends has none.

        Textual fails on a key without a screen.
        """
        return self.screen if self.screen_stack else None

    def on_page_screen_help_asked(self, event: PageScreen.HelpAsked) -> None:
        """Show the keys of a page.

        A second key press can arrive below the help, and it opens nothing.
        """
        if event.screen.is_active:
            active = event.screen.active_bindings.values()
            ids = [each.binding.id for each in active]
            rows = ['quit' if each == SHOWN_QUIT else each for each in ids]
            page = HelpPage(event.screen.kind, rows, self._key_text)
            self.push_screen(HelpScreen(self._session, page))

    def on_page_screen_add_asked(self, event: PageScreen.AddAsked) -> None:
        """Show the form of a new task, or the reason for none."""
        new_page = partial(
            AdditionPage, event.addition, write=self._session.add
        )
        self._open_form(event.screen, event.addition, new_page)

    def on_page_screen_edit_asked(self, event: PageScreen.EditAsked) -> None:
        """Show the form of a stored task, or the reason for none."""
        new_page = partial(EditPage, event.edit, write=self._session.edit)
        self._open_form(event.screen, event.edit, new_page)

    def on_page_screen_note_asked(self, event: PageScreen.NoteAsked) -> None:
        """Show the form of a new note, or the reason for none."""
        new_page = partial(
            AnnotationPage, event.annotation, write=self._session.annotate
        )
        self._open_form(event.screen, event.annotation, new_page)

    def on_page_screen_manage_asked(
        self, event: PageScreen.ManageAsked
    ) -> None:
        """Show the form that closes a task, or the reason for none."""
        new_page = partial(
            ManagingPage, event.managing, write=self._session.manage
        )
        self._open_form(event.screen, event.managing, new_page)

    def _open_form(
        self,
        screen: PageScreen,
        change: Change,
        new_page: Callable[[str], FormPage[Any]],
    ) -> None:
        """Show the form of a change on `screen`, or the reason for none.

        `new_page` takes the name of the writer. A second key press can arrive
        below the first form, and it opens nothing.
        """
        if not screen.is_active:
            return
        if self._session.accepts_form(change):
            page = new_page(self._session.actor)
            form = FormScreen(page, self._session, screen, self._note)
            if self._stray:
                form.note_stray(self._stray.time)
            self.push_screen(form)
        else:
            screen.show()

    @property
    def _stray(self) -> Key | None:
        """The last letter that did nothing on the page below a new form.

        A letter after the key that opens the form counts too, also one that
        moves the cursor of the page. A repeat of the key does not.
        """
        last = self._last_key
        opens = names('tick', 'done', 'scratch', 'manage_subtask')
        follows = last and last.is_printable and last.key not in opens
        return last if follows else self._stray_key

    def on_page_screen_asked(self, event: PageScreen.Asked) -> None:
        """Show the question before a last tick, or the reason for none."""
        self._ask(
            event.screen, event.closing, QuestionPage, self._session.close
        )

    def _ask(
        self,
        screen: PageScreen,
        change: C,
        new_page: Callable[[C, str], QuestionPage | ReopenPage],
        write: Callable[[C], Outcome],
    ) -> None:
        """Show the question before a change, or the reason for none.

        `new_page` takes the change and the name of the writer. A yes starts
        `write`. A second key press can arrive below the first question, and
        it asks nothing.
        """
        if not screen.is_active:
            return
        if self._session.accepts(change):
            page = new_page(change, self._session.actor)
            answer = partial(self._answer, screen, change, write)
            self.push_screen(QuestionScreen(page), answer)
        else:
            screen.show()

    def _answer(
        self,
        screen: PageScreen,
        change: C,
        write: Callable[[C], Outcome],
        confirmed: bool | None,
    ) -> None:
        """Write a change that the user confirmed.

        No question opens while a write runs, so no second write starts.
        """
        if confirmed:
            self._write(screen, change, write)

    def _write(
        self, screen: PageScreen, change: C, write: Callable[[C], Outcome]
    ) -> None:
        """Write a change, in a thread of its own."""
        self._session.begin(change)
        self._start(screen, partial(write, change))

    def on_page_screen_ticked(self, event: PageScreen.Ticked) -> None:
        """Write a tick, or show the reason for none.

        The library refuses the tick of a last subtask, so no tick closes the
        task of the screen without a question.
        """
        if not event.screen.is_active:
            return
        if self._session.accepts(event.closing):
            self._write(event.screen, event.closing, self._session.close)
        else:
            event.screen.show()

    def on_page_screen_reopen_asked(
        self, event: PageScreen.ReopenAsked
    ) -> None:
        """Show the question before a reopen, or the reason for none."""
        self._ask(
            event.screen, event.reopening, ReopenPage, self._session.reopen
        )

    def on_form_screen_sent(self, event: FormScreen.Sent) -> None:
        """Write the change of a form, in a thread of its own.

        No form opens while a write runs, and a form sends nothing until the
        end of its own write.
        """
        self._sent = True
        self._start(event.screen, event.work)

    def _start(
        self, screen: PageScreen | FormScreen, work: Callable[[], Outcome]
    ) -> None:
        """Start the write that `screen` asked for."""
        self._asker = screen
        screen.show()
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
        """Leave the screen of a write that is done, or show it again.

        The user can stand on another screen by this time, and stays there. A
        page of lines stays too, because it shows more than one task.
        """
        self._session.end(outcome)
        quits, self._quits = self._quits, False
        if quits and not outcome.messages:
            self.exit()
            return
        self._asker.follow(outcome)
        stays = outcome.stays or isinstance(self._asker, LineScreen)
        if outcome.written and not stays and self._asker.is_active:
            # The screen below shows itself.
            self.pop_screen()
            self._leave_gone_task()
        elif isinstance(self.screen, PageScreen | FormScreen):
            self.screen.show()

    def _leave_gone_task(self) -> None:
        """Leave the page of a task that its list does not hold any more."""
        if isinstance(self.screen, TaskScreen) and self.screen.is_gone:
            self.pop_screen()
