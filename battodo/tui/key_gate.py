"""When a key of a form acts. This module imports no Textual."""

from collections.abc import Awaitable, Callable
from typing import Any, Final, Protocol
from weakref import WeakSet

from .command_prompt import CommandPrompt
from .form_event import KeyEvent, KeyRow, PasteEvent, is_quit, key_name
from .held_key import KeyWait
from .kept_keys import KeptKeys
from .key_path import KeyPath
from .key_table import names, said
from .keys import FormKeys
from .labels import HEADINGS
from .leave_question import LeaveQuestion
from .lost_keys import LostKeys
from .session import Session


class KeyGate:
    """Each key and each paste of a form: it acts now, after a write, or never.

    Parameters
    ----------
    view : _View
        The screen of the form.
    path : KeyPath
        What a key does, when it acts.
    keys : FormKeys
        The keys of the form: they say how long a key waits.
    rows : _Rows
        The rows of the form.
    line : _Line
        The last row of the screen, for one line of the program.
    prompt : CommandPrompt
        The command line, which a kept key can open.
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
    """

    def __init__(
        self,
        *,
        view: '_View',
        path: KeyPath,
        keys: FormKeys,
        rows: '_Rows',
        line: '_Line',
        prompt: CommandPrompt,
        session: Session,
        key_wait: KeyWait,
        lost: LostKeys,
        question: LeaveQuestion,
        note: Callable[[Any], object],
    ) -> None:
        self._view: Final = view
        self._path: Final = path
        self._keys: Final = keys
        self._rows: Final = rows
        self._line: Final = line
        self._prompt: Final = prompt
        self._session: Final = session
        self._key_wait: Final = key_wait
        self._lost: Final = lost
        self._question: Final = question
        self._note: Final = note
        # The keys and the pastes that come during a `:w`.
        self._kept: Final[KeptKeys[KeyEvent | PasteEvent]] = KeptKeys(
            key_name, apart=keys.wait
        )
        # The keys and the pastes that came through a row. A key can come to
        # the form alone, also while a line or a field has the focus: the key
        # before it can give the focus.
        self._received: Final[WeakSet[KeyEvent | PasteEvent]] = WeakSet()

    def receive(self, row: KeyRow, event: KeyEvent | PasteEvent) -> bool:
        """Do what a key or a paste in `row` stands for.

        A key can still wait for the row after the form is gone.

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
        self._received.add(event)
        self._end_wait(event)
        if self._keeps(event):
            return False
        return self._path.take(row, event)

    def _end_wait(self, event: KeyEvent | PasteEvent) -> None:
        """Do what waits before a key that comes after the wait.

        `KeyPath` does so for a paste and for a key that quits: the key still
        quits if the form closes.
        """
        is_typed = isinstance(event, KeyEvent) and not is_quit(event)
        if is_typed and self._keys.ends_wait(event.time):
            self._key_wait.act()

    def _keeps(self, event: KeyEvent | PasteEvent) -> bool:
        """Keep an event of a `:w`, to do it after the write.

        A key that quits goes to the program if no key waits before it: the
        program then ends after the write, and no later key acts.
        """
        if not self._kept.is_open:
            return False
        if is_quit(event) and not self._kept.waits:
            self._drop_kept()
            return False
        self._kept.add(event)
        if isinstance(event, PasteEvent):
            self._kept.cut()
        if self._kept.is_cut:
            self._drop_kept()
        else:
            self._line.say(HEADINGS['keys_wait'])
        return True

    def _drop_kept(self) -> None:
        """Lose each key that still waits, and keep no more of them."""
        lost = self._kept.end()
        for event in lost:
            if isinstance(event, KeyEvent):
                self._note(event)
            self._path.lose(event)
        if lost:
            self._say_lost()

    def _say_lost(self) -> None:
        """Say that the last keys did nothing, and wait for a pause.

        The user can type on until the line shows, so the pause starts there.
        """
        self._lost.start_pause()
        self._line.say(said(HEADINGS['key_in_write']))

    def take_alone(self, event: KeyEvent) -> bool:
        """Give the focus back to a line: without it, a letter could quit.

        The key only does that, and takes the question back. After a focus
        report of the terminal, Textual gives the focus back itself, and the
        first key counts. A key that quits does the same as in a field, and
        the command line and the help take their keys. A key right after a
        command can stop it. A key of a write waits for its end. Every other
        key that comes to the form alone does nothing.

        Parameters
        ----------
        event : KeyEvent
            The key that came to the screen.

        Returns
        -------
        bool
            Whether a row got the key, now or before.
        """
        if event in self._received:
            return True
        if self._takes_alone(event):
            self._rows[0].takes(event)
            return True
        self._path.keep_stray(event)
        if self._view.focused is None and self._view.is_fresh(event):
            self._question.take_back()
            self._view.run('next_field')
        return False

    def _takes_alone(self, key: KeyEvent) -> bool:
        """Whether the form takes a key that no line and no field got."""
        return (
            self._kept.is_open
            or self._path.takes_all
            or is_quit(key)
            or self._path.takes_command(key)
        )

    def take_paste(self, event: PasteEvent) -> None:
        """Give an open command line, or the help, a paste that no line got.

        Parameters
        ----------
        event : PasteEvent
            The paste. A paste of a line comes here too.
        """
        takes = self._path.takes_all or self._kept.is_open
        if takes and event not in self._received:
            self._rows[0].takes(event)

    def note_focus(self, place: object) -> None:
        """Lose the keys that wait, if the focus left the place of the start.

        Parameters
        ----------
        place : object
            What has the focus.
        """
        self._kept.note_place(place)
        if self._kept.is_cut:
            self._drop_kept()

    def start(self, *, stays: bool) -> None:
        """Keep the keys of a write, or let none act if the form closes.

        Parameters
        ----------
        stays : bool
            Whether the form stays open after the write.
        """
        self._lost.start_write(stays=stays)
        if stays:
            self._kept.start(self._view.focused)
        else:
            self._kept.cut()

    def cut(self) -> None:
        """Let no key that waits act: the user did not see what comes."""
        self._kept.cut()

    @property
    def waits(self) -> bool:
        """Whether a key waits that will act."""
        return self._kept.waits

    def refuse_click(self) -> None:
        """Say that a click on the bottom row came too soon.

        The line hides a question, so the question goes too. The keys that wait
        for a write are lost: the click came behind them.
        """
        self._kept.cut()
        if self._kept.is_cut:
            self._drop_kept()
        self._question.take_back()
        if self._line.line == said(HEADINGS['save_after_text']):
            # The next save asks this again.
            self._path.note_stray(self._keys.last_time)
        self._line.say(said(HEADINGS['early_click']))

    def follow(self, *, acts: bool) -> None:
        """Do the keys that came during the write, or none of them.

        Parameters
        ----------
        acts : bool
            Whether the form shows what the user left there: the keys act only
            on such a form.
        """
        if self._kept.is_open and acts:
            self._view.call_next(self._replay)
        else:
            self._drop_kept()
        if self._lost.is_in_write and self._lost.is_any:
            # The line of the write took the place of this one.
            self._say_lost()

    async def _replay(self) -> None:
        """Do the keys that wait, each one as the form does a new key."""
        self._kept.note_place(self._view.focused)
        await self._kept.replay(self._act_kept)
        if self._kept.is_cut:
            self._drop_kept()

    async def _act_kept(self, event: KeyEvent | PasteEvent) -> bool:
        """Do a kept key, and say whether it acted.

        It waits for the end of another write that a key before it started. It
        never acts on a form that is closed, or that the user did not see.
        """
        self._end_wait(event)
        if self._session.writes:
            self._line.say(HEADINGS['keys_wait'])
            return False
        is_shown = self._view.is_active and self._view.is_fresh(event)
        if self._kept.is_cut or not is_shown:
            self._kept.cut()
            return False
        row = self._rows.focused or self._rows[0]
        if self._path.take(row, event):
            await self._go_on(row, event)
        ends = key_name(event) in names('end_line')
        if self._question.is_open or (ends and self._prompt.is_open):
            # The user did not see the question before the next key.
            self._prompt.close()
            self._question.take_back()
            self._kept.cut()
            self._say_lost()
        return True

    async def _go_on(self, row: KeyRow, event: KeyEvent | PasteEvent) -> None:
        """Do what the row or the program does with a key.

        Each key acts here at once, so no letter overtakes a key with a
        binding.
        """
        if isinstance(event, KeyEvent) and event.is_printable:
            row.put(event.character or '')
        else:
            await self._view.run_key(key_name(event))


class _View(Protocol):
    """The screen of a form."""

    @property
    def is_active(self) -> bool:
        """Whether the screen is the one that shows."""

    @property
    def focused(self) -> object:
        """What has the focus, or None."""

    def is_fresh(self, event: Any) -> bool:
        """Whether the user saw the screen before the event."""

    def run(self, action: str) -> None:
        """Do an action of a table at once."""

    async def run_key(self, name: str) -> None:
        """Do at once what a binding gives the key `name`, if one does."""

    def call_next(self, callback: Callable[[], Awaitable[None]]) -> object:
        """Do `callback` behind the event that the screen does now."""


class _Rows(Protocol):
    """The rows of a form."""

    @property
    def focused(self) -> KeyRow | None:
        """The row with the focus, or None."""

    def __getitem__(self, position: int) -> KeyRow:
        """The row at `position`."""


class _Line(Protocol):
    """A row for one line of the program."""

    @property
    def line(self) -> str:
        """What the row shows, or an empty text."""

    def say(self, line: str) -> None:
        """Show `line` in place of the last one."""
