"""The path of a key through a form. This module imports no Textual."""

from collections.abc import Callable
from functools import partial
from typing import Any, Final, Protocol

from .command_prompt import CommandPrompt
from .form_event import (
    KeyEvent,
    KeyRow,
    PasteEvent,
    is_free_tab,
    is_quit,
    is_text,
    key_name,
)
from .form_mode import FormMode
from .form_page import FormPage
from .held_key import KeyWait
from .key_table import names, said, shown_key
from .keys import FormKeys, Role
from .labels import HEADINGS
from .leave_question import LeaveQuestion
from .line_break import LineBreak
from .lost_keys import LostKeys
from .session import Session

# The action of each row of the key table that the screen of a form binds.
SCREEN_ACTIONS = {
    'next_field': 'next_field',
    'previous_field': 'previous_field',
    'form_banner_down': 'scroll_banner(1)',
    'form_banner_up': 'scroll_banner(-1)',
}
# It names the key that the user pressed.
_QUIT_AGAIN = 'a change is not saved: press {key} again to quit without it'


class KeyPath:
    """What a key or a paste does in a form, from its first check on.

    Parameters
    ----------
    view : _View
        The screen of the form.
    keys : FormKeys
        The keys of the form: they say what each key means.
    rows : _Rows
        The rows of the form.
    line : _Line
        The last row of the screen, for one line of the program.
    help : _Help
        The help of the form, which takes each key while it is open.
    prompt : CommandPrompt
        The command line, which takes each key while it is open.
    session : Session
        What writes the change: no key acts during a write.
    key_wait : KeyWait
        The key that waits for the text of a paste.
    lost : LostKeys
        The marks of the keys that the form did not take.
    question : LeaveQuestion
        The question before a typed text goes.
    note : Callable[[Any], object]
        Keeps each key for the program.
    drop : Callable[[Any], object]
        Makes the program count, as a text, a key that the form did not take.
    """

    def __init__(
        self,
        *,
        view: '_View',
        keys: FormKeys,
        rows: '_Rows',
        line: '_Line',
        help: '_Help',
        prompt: CommandPrompt,
        session: Session,
        key_wait: KeyWait,
        lost: LostKeys,
        question: LeaveQuestion,
        note: Callable[[Any], object],
        drop: Callable[[Any], object],
    ) -> None:
        self._view: Final = view
        self._keys: Final = keys
        self._rows: Final = rows
        self._line: Final = line
        self._help: Final = help
        self._prompt: Final = prompt
        self._session: Final = session
        self._key_wait: Final = key_wait
        self._lost: Final = lost
        self._question: Final = question
        self._note: Final = note
        self._drop: Final = drop
        self._line_break: Final = LineBreak()
        self._mode: Final = FormMode(
            view=view,
            keys=keys,
            rows=rows,
            line=line,
            key_wait=key_wait,
            line_break=self._line_break,
            keep_stray=self.keep_stray,
        )

    def take(self, row: KeyRow, event: KeyEvent | PasteEvent) -> bool:
        """Do what a key or a paste stands for.

        Parameters
        ----------
        row : KeyRow
            The row that got the event.
        event : KeyEvent | PasteEvent
            The key or the paste.

        Returns
        -------
        bool
            Whether the row, or the program, goes on with a key.
        """
        if isinstance(event, KeyEvent):
            self._note(event)
        if not (self._view.is_active and self._view.is_fresh(event)):
            self.lose(event)
            self._lost.note_unseen(event.time)
            if is_quit(event) and not self._view.is_active:
                # The key before it closed the form.
                self._view.quit()
            return False
        name = key_name(event)
        if self._prompt.is_open:
            if not is_quit(event) and name not in names('save'):
                self._type_command(event)
                return False
            self._drop_command()
        if self._help.is_open:
            self._take_in_help(row, event)
            return False
        copied = is_quit(event) and self._view.copies(name, row)
        quits = is_quit(event) and not copied
        leaves = name in names('leave') and not self._mode.is_edit
        if not (quits or leaves):
            self._question.take_back()
        role = self._keys.role(
            name,
            event.time,
            edits=self._mode.is_edit,
            lines=row.has_lines,
            once=quits and self._question.asks('quit'),
        )
        self._settle(row, role)
        if self._key_wait.is_cut:
            self.note_stray(event.time)
        if self._session.writes:
            self.lose(event)
            # A repeat of the key that saves is no other key.
            counts = role is not Role.DROP and not copied
            self._lost.note_written(event.time, counts=counts)
            return quits
        # The key that waited can also close the form, or end the program.
        if not (self._view.is_active and self._view.is_fresh(event)):
            if quits:
                self._view.quit()
            return False
        if role is Role.DROP:
            # An empty row says nothing of the key, and neither does the line
            # of an undo.
            silent = name in names('save') and self._line.line in (
                '',
                self._rows.step_line,
            )
            if self._question.is_open or leaves or silent:
                self._view.refuse_key(name)
            return False
        if role in (Role.AGAIN, Role.BREAK) and name in names('save'):
            self._view.drop_question()
        if not quits and self._keys.follows_missed(event.time):
            self.keep_stray(event)
            lost = 'key_in_write' if self._lost.is_in_write else 'key_too_soon'
            self._line.say(said(HEADINGS[lost]))
            return False
        if role is Role.AGAIN:
            self._line_break.meet(row, name, role, is_text=is_text(event))
            self._line.say(said(HEADINGS['save_after_text']))
            return False
        if quits:
            self._line_break.drop()
            self._quit_or_ask(name)
            return False
        if self._rows.is_left(row) and role is Role.START:
            # The key would edit another line than the one it came to.
            return False
        # The key that waited can start or end an edit, so the last step reads
        # the mode again.
        goes_on = self._mode.take(row, event, role)
        return goes_on and not (copied or is_free_tab(name, SCREEN_ACTIONS))

    def lose(self, event: KeyEvent | PasteEvent) -> None:
        """Keep an event that the form did not take, also for the page below.

        Parameters
        ----------
        event : KeyEvent | PasteEvent
            The key or the paste.
        """
        self.keep_stray(event)
        if isinstance(event, KeyEvent):
            self._drop(event)

    def keep_stray(self, event: KeyEvent | PasteEvent) -> None:
        """Keep an event that did nothing, if it is a text.

        Parameters
        ----------
        event : KeyEvent | PasteEvent
            The key or the paste.
        """
        if is_text(event):
            self.note_stray(event.time)

    def note_stray(self, time: float) -> None:
        """Keep the time of a letter that did nothing, also on the page below.

        A save soon after it asks for the key again. Only a form that can
        close a task needs this: a typed text can open that form.

        Parameters
        ----------
        time : float
            The time of the letter, in seconds.
        """
        if self._view.page.closes:
            self._keys.note_stray(time)

    def _type_command(self, event: KeyEvent | PasteEvent) -> None:
        """Give a key to the command line, and run the command that it ends.

        The action runs in this call, so the next key comes after it. A paste
        closes the line, and runs nothing.
        """
        name = key_name(event)
        runs = self._keys.note_command(name, event.time, types=is_text(event))
        if isinstance(event, PasteEvent):
            self._prompt.close()
            self.keep_stray(event)
            self._line.say(said(HEADINGS['command_paste']))
            return
        last_text = self._prompt.typed
        # A command that the help does not take says so at its first Enter.
        action = self._prompt.take(
            name,
            event.character if event.is_printable else None,
            runs=runs or not self._prompt.has_action,
        )
        ends = name in names('end_line')
        # The key can close the line, and the letters then did nothing.
        if ends or last_text or self._prompt.typed:
            self.note_stray(event.time)
        if ends and not self._prompt.is_open:
            self._keys.end_command(name)
        if action:
            self._key_wait.run_command(partial(self._view.run, action))
        if ends and self._prompt.is_open:
            # The command asks for one more Enter.
            self._view.drop_question()

    def _drop_command(self) -> None:
        """Close the command line for a key that saves or quits.

        The keys of the command did nothing then, so a save soon after them
        asks again.
        """
        self._prompt.close()
        self.note_stray(self._keys.last_time)

    def _take_in_help(self, row: KeyRow, event: KeyEvent | PasteEvent) -> None:
        """Give a key or a paste to the help: none goes on to a row.

        A key that quits does what it does on a line, and copies first too.
        """
        name = key_name(event)
        self.keep_stray(event)
        closes = self._help.take(event)
        self._line.say('' if closes else self._help.line)
        if name in names('command'):
            self._keys.start_command(event.time)
            self._view.run('command')
        if is_quit(event) and not self._view.copies(name, row):
            self._quit_or_ask(name)
        # The question of a quit shows with the changed rows.
        if closes or self._question.is_open:
            self._view.show_rows()

    def _quit_or_ask(self, name: str) -> None:
        """Quit by the key `name`, or ask for it again after a change."""
        again = _QUIT_AGAIN.format(key=shown_key(name))
        hint = self._view.page.leave.quit or again
        if self._question.gives_up('quit', hint):
            self._view.quit()

    def _settle(self, row: KeyRow, role: Role) -> None:
        """Do what the key before asked for, or end it as a line break.

        A key that does nothing leaves the timer to run.
        """
        if self._key_wait.settle(role):
            self._view.drop_question()
            self._line_break.wait(row)

    @property
    def takes_all(self) -> bool:
        """Whether the command line or the help takes each key and paste."""
        return self._prompt.is_open or self._help.is_open

    def takes_command(self, key: KeyEvent) -> bool:
        """Whether a key that came to the form alone belongs to a command.

        Parameters
        ----------
        key : KeyEvent
            The key, which no line and no field got.
        """
        opens = key.key in names('command') and not self._mode.is_edit
        return self._prompt.is_open or opens or self._key_wait.is_command


class _View(Protocol):
    """The screen of a form.

    It gets back the events and the rows that it gives to `KeyPath`.
    """

    @property
    def is_active(self) -> bool:
        """Whether the screen is the one that shows."""

    @property
    def page(self) -> FormPage[Any]:
        """The page of the form, as the last write left it."""

    def is_fresh(self, event: Any) -> bool:
        """Whether the user saw the screen before the event."""

    def copies(self, name: str, row: Any) -> bool:
        """Copy the selected text, if the key `name` does so."""

    def drop_question(self) -> None:
        """Take the question of a save back."""

    def quit(self) -> None:
        """End the program."""

    def refuse_key(self, name: str) -> None:
        """Say that the key `name` came too soon."""

    def run(self, action: str) -> None:
        """Do an action of a table at once."""

    def show_rows(self) -> None:
        """Take the help away from the rows."""


class _Rows(Protocol):
    """The rows of a form, which `FormMode` reads too."""

    @property
    def edited(self) -> KeyRow | None:
        """The row with the focus in its field, or None."""

    @property
    def has_choice(self) -> bool:
        """Whether the focus is on a line with a choice."""

    @property
    def step_line(self) -> str:
        """What the form says of the last undo or redo."""

    def is_left(self, row: Any) -> bool:
        """Whether the last click took the focus from `row`."""


class _Line(Protocol):
    """A row for one line of the program."""

    @property
    def line(self) -> str:
        """What the row shows, or an empty text."""

    def say(self, line: str) -> None:
        """Show `line` in place of the last one."""


class _Help(Protocol):
    """The help of a form."""

    @property
    def is_open(self) -> bool:
        """Whether the help shows."""

    @property
    def line(self) -> str:
        """What the last row says while the help shows."""

    def take(self, event: KeyEvent | PasteEvent) -> bool:
        """Take a key or a paste, and say whether it closes the help."""
