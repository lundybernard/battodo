"""The Textual app of the terminal UI: a widget module."""

from collections.abc import Callable
from functools import partial
from math import inf
from time import monotonic
from typing import Any, ClassVar, TypeVar
from weakref import WeakSet

from textual.app import App
from textual.binding import Binding, BindingType
from textual.events import Key, Paste
from textual.screen import Screen
from textual.worker import Worker, WorkerState

from .closing import Closing
from .form_event import is_quit
from .form_page import AdditionPage, AnnotationPage, EditPage, FormPage
from .forms import FormScreen
from .fresh_screen import bound
from .help_page import HelpPage
from .help_pane import HelpPane
from .key_table import TABLE, names
from .keys import QUIET, REPEAT, FormKeys, Press, TickKeys
from .labels import DAY_WIDTH, LABEL_WIDTH
from .line_pane import HomePane
from .managing_page import ManagingPage
from .outcome import Change, Outcome
from .page_message import (
    AddAsked,
    AskingPage,
    EditAsked,
    HelpAsked,
    LastTickAsked,
    ManageAsked,
    NoteAsked,
    ReopenAsked,
    Ticked,
)
from .page_screen import key_text
from .pane_screen import PaneScreen
from .question_page import QuestionPage
from .question_screen import QuestionScreen
from .reopen_page import ReopenPage
from .reopening import Reopening
from .session import Session
from .task_pane import TaskPane
from .text import in_place_lines, one_line

# A change that a key can start without a form.
C = TypeVar('C', Closing, Reopening)


class TodoApp(App[None]):
    """The program: the source of a session, and the home screen first."""

    TITLE = 'battodo'
    CSS_PATH = 'tui.tcss'
    ENABLE_COMMAND_PALETTE = False
    BINDINGS: ClassVar[list[BindingType]] = [
        bound('quit', 'quit'),
        # The `ctrl+q` of Textual has priority: it overtakes the keys that
        # wait, and one of them can confirm a question.
        Binding(','.join(TABLE['quit'].fixed), 'quit'),
    ]
    # The screen that asked for the last write.
    _asker: AskingPage
    # Whether the user quit while a write ran.
    _quits = False
    # Whether each key after the one that saved a form is an Enter that comes
    # too soon after the key before it.
    _sent = False
    # The Enter that ended the last command, until the next key, unless the
    # command saves a form first.
    _command_enter: Key | None = None
    # When the last form closed by its write. No key from before acts on a page,
    # unless it quits.
    _closed_at = -inf
    # Whether the last key is a repeat of the one before it.
    _repeats = False
    # No key from before this time opens a form of a task or ticks, on any page.
    _quiet_until = -inf
    # The text of the last copy or cut, as the field gave it.
    _copied = ''

    def __init__(self, session: Session) -> None:
        super().__init__()
        self._session = session
        self._last_key: Key | None = None
        # The last letter that did nothing on a page.
        self._stray_key: Key | None = None
        self._tick_keys = TickKeys()
        # One guard for all pages: only one command line is open at a time.
        self._command_keys = FormKeys()
        # The keys that no key press sent. Not every one of them reaches
        # `_note`, so the set keeps none alive.
        self._clicks: WeakSet[Key] = WeakSet()
        self.sub_title = one_line(str(session.source_dir))
        # The whole table: a part of it would change the order of the help.
        self.set_keymap(
            {row: ','.join(act.keys) for row, act in TABLE.items() if act.keys}
        )

    def get_theme_variable_defaults(self) -> dict[str, str]:
        """The widths that `tui.tcss` shares with the texts of the pages."""
        return {'label-width': str(LABEL_WIDTH), 'day-width': str(DAY_WIDTH)}

    def get_default_screen(self) -> PaneScreen:
        """The screen at the bottom of the stack."""
        return PaneScreen(self._session, HomePane(self._session))

    def simulate_key(self, key: str) -> None:
        """Send a key for a click, and keep it as a click.

        A click on the footer sends the key that it shows. With an open command
        line, each click only closes the line.

        A form can open below the pointer, and its rows can show again there.
        So a click counts only after the time to see them.
        """
        event = Key(key, None)
        top = self._top
        if isinstance(top, FormScreen) and not top.takes_click(event, QUIET):
            top.refuse_click()
            return
        self._clicks.add(event)
        self.post_message(event)

    def copy_to_clipboard(self, text: str) -> None:
        """Copy `text` as a field shows it: each copy and each cut comes here."""
        self._copied = text
        super().copy_to_clipboard(in_place_lines(text))

    @property
    def clipboard(self) -> str:
        """The text that a paste inside the program puts in a field."""
        return self._copied

    async def on_key(self, event: Key) -> None:
        """Keep a key from a screen that does not take it.

        Every key passes here, but for the keys that a form takes. Textual
        then gives it to the highest screen, which can be younger than the
        key.
        """
        hurried = self._note(event)
        self._keep_stray(event)
        if self._top is None or self._sent:
            event.prevent_default()
        elif event.time <= self._closed_at and not is_quit(event):
            event.prevent_default()
            self._drop(event)
        elif self._command_page and event in self._clicks:
            # The keys before the click are in the command line by this time.
            event.prevent_default()
            self._command_page.close_command()
        elif self._command_page and not is_quit(event):
            event.prevent_default()
            await self._type_command(event, self._command_page)
        elif isinstance(self._top, QuestionScreen) and not self._top.takes(
            event, hurried=hurried
        ):
            event.prevent_default()
            self._top.refuse(event)
        elif (
            isinstance(self._top, FormScreen) and not self._top.is_fresh(event)
        ) or (
            isinstance(self._top, PaneScreen)
            and not self._top.takes(event, after=self._quiet_until)
        ):
            event.prevent_default()
        elif isinstance(self._top, PaneScreen) and self._task_pane:
            self._guard_tick(event, self._top, self._task_pane)
        elif isinstance(self._top, QuestionScreen | PaneScreen):
            self._top.accept()

    def _keep_stray(self, key: Key) -> None:
        """Keep a letter that does nothing on a page.

        It can come to the page after a form opened on it. A letter of a
        command does something.
        """
        if not key.is_printable or self._command_page:
            return
        if isinstance(self._top, FormScreen):
            self._top.note_stray(key.time)
        elif (
            isinstance(self._top, PaneScreen)
            and key.key not in self._top.active_bindings
        ):
            self._stray_key = key

    @property
    def _command_page(self) -> PaneScreen | None:
        """The highest screen, if it is a page with an open command line."""
        if isinstance(self._top, PaneScreen) and self._top.is_commanding:
            return self._top
        return None

    def _note(self, key: Key) -> bool:
        """Keep `key` as the last one, and say whether it came too soon.

        A form gives its keys here too: they do not pass `on_key`.
        """
        # An Enter in a form, such as one after its save, opens no page. A
        # command is a text, with the Enter that ends it. The key of a tick
        # manages the task of a line, so no tick follows it at once.
        ticks = key.key in names('tick')
        manages = (
            ticks
            and isinstance(self._top, PaneScreen)
            and self._top.tick_opens_form
        )
        is_text = (
            manages
            or isinstance(self._top, FormScreen)
            or self._command_page is not None
        )
        if is_text:
            self._tick_keys.note_text(key.time)
        else:
            self._tick_keys.note(
                key.key, key.time, self._top, typed=key not in self._clicks
            )
        self._note_command(key)
        if self._command_page is None:
            self._command_keys.start_command(key.time)
        hurried = self._hurries(key)
        last = self._last_key
        self._repeats = hurried and last is not None and last.key == key.key
        self._last_key = key
        self._sent = self._sent and hurried and key.key == 'enter'
        return hurried

    def _note_command(self, key: Key) -> None:
        """Keep an Enter that ends a command as a letter that did nothing.

        A text for another window can start with a `:` and hold an Enter. So a
        save soon after one asks again, also in the next form. An Enter that
        saved a form did something.
        """
        if not (
            isinstance(self._top, FormScreen | PaneScreen)
            and self._top.is_commanding
        ):
            self._stray_key = self._command_enter or self._stray_key
            self._command_enter = None
        elif key.key in names('end_line'):
            self._command_enter = key

    def _hurries(self, key: Key) -> bool:
        """Whether `key` follows the last one too soon to start a change."""
        last = self._last_key
        return last is not None and key.time - last.time < (
            REPEAT if last.key == key.key else QUIET
        )

    async def _type_command(self, key: Key, page: PaneScreen) -> None:
        """Give a key to the command line, and run the command that it ends.

        The next key waits for the action, so after `:x` it acts on the page
        below.
        """
        runs = self._command_keys.note_command(
            key.key, key.time, types=key.is_printable
        )
        action = page.take_command(key, runs=runs)
        if action:
            await self.run_action(action, page)

    @property
    def _task_pane(self) -> TaskPane | None:
        """The pane of the highest screen, if it shows a task."""
        if isinstance(self._top, PaneScreen) and isinstance(
            self._top.pane, TaskPane
        ):
            return self._top.pane
        return None

    def _guard_tick(
        self, key: Key, screen: PaneScreen, task: TaskPane
    ) -> None:
        """Keep a key from the page of a task, if it can be no tick.

        A key that opens a form writes nothing, so it needs no guard.
        """
        press = self._tick_keys.press
        # The user can press the key before the page shows its lines.
        shown = screen.is_fresh(key) and key.time > self._quiet_until
        early = key.key in names('tick') and not shown
        passes = press is Press.PASS or task.opens_form
        if passes and not early:
            screen.accept()
            return
        key.prevent_default()
        line = task.tick_refusal(after_text=self._tick_keys.follows_text)
        if line and press is not Press.DROP:
            screen.refuse(line)

    def on_paste(self, event: Paste) -> None:
        """Keep a paste as a text, so no key ticks right after it."""
        self._tick_keys.note_text(event.time)
        if isinstance(self._top, PaneScreen):
            self._top.refuse_paste()

    @property
    def _top(self) -> Screen[Any] | None:
        """The highest screen. A program that ends has none.

        Textual fails on a key without a screen.
        """
        return self.screen if self.screen_stack else None

    def on_help_asked(self, event: HelpAsked) -> None:
        """Show the keys and the commands of a page.

        A second key press can arrive below the help, and it opens nothing.
        """
        if event.screen.is_active:
            active = event.screen.active_bindings.values()
            rows = [each.binding.id for each in active]
            page = HelpPage(event.screen.kind, rows, partial(key_text, self))
            pane = HelpPane(self._session, page, event.screen.command_help)
            self.push_screen(PaneScreen(self._session, pane))

    def on_add_asked(self, event: AddAsked) -> None:
        """Show the form of a new task, or the reason for none."""
        new_page = partial(
            AdditionPage, event.addition, write=self._session.add
        )
        self._open_form(event.screen, event.addition, new_page)

    def on_edit_asked(self, event: EditAsked) -> None:
        """Show the form of a stored task, or the reason for none."""
        new_page = partial(EditPage, event.edit, write=self._session.edit)
        self._open_form(event.screen, event.edit, new_page)

    def on_note_asked(self, event: NoteAsked) -> None:
        """Show the form of a new note, or the reason for none."""
        new_page = partial(
            AnnotationPage, event.annotation, write=self._session.annotate
        )
        self._open_form(event.screen, event.annotation, new_page)

    def on_manage_asked(self, event: ManageAsked) -> None:
        """Show the form that closes a task, or the reason for none."""
        new_page = partial(
            ManagingPage, event.managing, write=self._session.manage
        )
        self._open_form(event.screen, event.managing, new_page)

    def _open_form(
        self,
        screen: AskingPage,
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
            form = FormScreen(
                page, self._session, screen, self._note, self._drop
            )
            if self._stray:
                form.note_stray(self._stray.time)
            self.push_screen(form)
        else:
            screen.show()

    def _drop(self, key: Key) -> None:
        """Keep a key that a form got and did not take: it counts as a text.

        The form can be gone by this time, and `_note` then took the key for
        one of the page below. That page then says what became of the key, but
        not for a repeat of the key before it: the user can hold that key. The
        pause starts for a repeat too, because the second press can be for the
        page.
        """
        self._tick_keys.note_text(key.time)
        if key.is_printable:
            self._stray_key = key
        self._refuse_keys(says=not self._repeats)

    def _refuse_keys(self, *, says: bool = True) -> None:
        """Have the page on top say that the last keys did nothing.

        The user can type on until the line shows, so a tick, and a key for a
        form of a task, do nothing until the end of a pause from there, on any
        page. Without `says`, only the pause starts.
        """
        top = self._top
        if isinstance(top, PaneScreen) and top.asks:
            self._quiet_until = monotonic() + QUIET
            if says:
                top.refuse_keys()

    @property
    def _stray(self) -> Key | None:
        """The last letter that did nothing on the page below a new form.

        A letter after the key that opens the form counts too, also one that
        moves the cursor of the page. A repeat of the key does not. The form
        can also open behind the keys of an open command, and each of them
        counts.
        """
        last = self._last_key
        opens = names('tick', 'done', 'scratch', 'manage_subtask')
        follows = self._command_page or (
            last and last.is_printable and last.key not in opens
        )
        return last if follows else self._stray_key

    def on_last_tick_asked(self, event: LastTickAsked) -> None:
        """Show the question before a last tick, or the reason for none."""
        self._ask(
            event.screen, event.closing, QuestionPage, self._session.close
        )

    def _ask(
        self,
        screen: AskingPage,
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
        screen: AskingPage,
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
        self, screen: AskingPage, change: C, write: Callable[[C], Outcome]
    ) -> None:
        """Write a change, in a thread of its own, or name the one that runs."""
        if self._session.begin(change):
            self._start(screen, partial(write, change))
        else:
            screen.show()

    def on_ticked(self, event: Ticked) -> None:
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

    def on_reopen_asked(self, event: ReopenAsked) -> None:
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
        self._command_enter = None
        self._start(event.screen, event.work)

    def _start(self, screen: AskingPage, work: Callable[[], Outcome]) -> None:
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

        The user can stand on another screen by this time, and stays there.
        """
        self._session.end(outcome)
        quits, self._quits = self._quits, False
        if quits and not outcome.messages:
            self.exit()
            return
        self._asker.follow(outcome)
        stays = outcome.stays or self._asker.stays
        if outcome.written and not stays and self._asker.is_active:
            page = self._command_page
            # The screen below shows itself.
            self.pop_screen()
            self._leave_gone_task()
            if page and isinstance(self._top, PaneScreen):
                self._top.take_over(page)
            if self._has_lost_keys:
                self._refuse_keys()
            if isinstance(self._asker, FormScreen):
                self._closed_at = monotonic()
        elif isinstance(self.screen, PaneScreen | FormScreen):
            self.screen.show()

    @property
    def _has_lost_keys(self) -> bool:
        """Whether the form of the last write lost a key during the write."""
        form = self._asker
        return isinstance(form, FormScreen) and form.loses_keys

    def _leave_gone_task(self) -> None:
        """Leave the page of a task that its list does not hold any more."""
        if self._task_pane and self._task_pane.is_gone:
            self.pop_screen()
