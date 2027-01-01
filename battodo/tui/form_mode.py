"""What a key does in each mode of a form. This module imports no Textual."""

from collections.abc import Callable
from typing import Any, Final, Protocol

from .form_event import KeyEvent, KeyRow, PasteEvent, is_text, key_name
from .form_page import FormPage
from .held_key import KeyWait
from .key_table import names, said
from .keys import FormKeys, Role
from .labels import HEADINGS
from .line_break import LineBreak
from .line_key import LineKey


class FormMode:
    """What a key or a paste does on a line and in a field of a form.

    The focus on a line is navigation mode, and the focus in its field is edit
    mode.

    Parameters
    ----------
    view : _View
        The screen of the form.
    keys : FormKeys
        The keys of the form: they note a key that starts a command.
    rows : _Rows
        The rows of the form.
    line : _Line
        The last row of the screen, for one line of the program.
    key_wait : KeyWait
        The key that waits for the text of a paste.
    line_break : LineBreak
        The place of a key that can be a line break of a paste.
    keep_stray : Callable[[KeyEvent | PasteEvent], None]
        Keeps an event that did nothing, if it is a text.
    """

    def __init__(
        self,
        *,
        view: '_View',
        keys: FormKeys,
        rows: '_Rows',
        line: '_Line',
        key_wait: KeyWait,
        line_break: LineBreak,
        keep_stray: Callable[[KeyEvent | PasteEvent], None],
    ) -> None:
        self._view: Final = view
        self._keys: Final = keys
        self._rows: Final = rows
        self._line: Final = line
        self._key_wait: Final = key_wait
        self._line_break: Final = line_break
        self._keep_stray: Final = keep_stray

    def take(
        self, row: KeyRow, event: KeyEvent | PasteEvent, role: Role
    ) -> bool:
        """Do what a key or a paste does in the mode of the form.

        Parameters
        ----------
        row : KeyRow
            The row that got the event.
        event : KeyEvent | PasteEvent
            The key or the paste.
        role : Role
            What the key stands for.

        Returns
        -------
        bool
            Whether the row, or the program, goes on with a key.
        """
        if not self.is_edit:
            return self._navigate(event, role)
        if row.is_edited:
            return self._edit(row, event, role)
        # This event came to `row` before the edit of another row began.
        self._type_behind(event, role)
        return False

    def _navigate(self, event: KeyEvent | PasteEvent, role: Role) -> bool:
        """Do what a key or a paste does on a line: it types no text.

        The answer says whether the program goes on with a key, such as one
        that scrolls the form.
        """
        key = self._line_key(event, role)
        # One of the actions opens the command line.
        self._keys.start_command(event.time)
        self._line_break.drop()
        self._line.say(self._line_hint(key))
        # The key of the help can be a letter of a text too.
        if key.is_idle or 'help' in key.actions:
            self._keep_stray(event)
        for action in key.actions:
            self._view.run(action)
        return not (key.is_used or key.is_text)

    def _line_key(self, event: KeyEvent | PasteEvent, role: Role) -> LineKey:
        """A key or a paste on the line that has the focus."""
        return LineKey(
            key_name(event),
            role,
            is_text=is_text(event),
            is_paste=isinstance(event, PasteEvent),
            has_choice=self._rows.has_choice,
        )

    def _line_hint(self, key: LineKey) -> str:
        """What the form says of a key or a paste that does nothing.

        A key that stops a command can do something too.
        """
        if self._key_wait.is_cut:
            return said(HEADINGS['command_cut'])
        if key.role is Role.BREAK and key.name in names('save'):
            return self._view.page.save_again(said('{save}'))
        if key.is_idle:
            refusal = said(HEADINGS[key.refusal])
            if key.role is Role.START or key.is_paste:
                return refusal
            return self._shown_line or refusal
        return ''

    @property
    def _shown_line(self) -> str:
        """The line of an undo, a redo or a cut command, while it shows.

        A letter that does nothing leaves it on the last row, so that the user
        can read it.
        """
        if self._line.line in (
            self._rows.step_line,
            said(HEADINGS['command_cut']),
        ):
            return self._line.line
        return ''

    def _edit(
        self, row: KeyRow, event: KeyEvent | PasteEvent, role: Role
    ) -> bool:
        """Do what a key or a paste does in the field of `row`.

        The answer says whether the field, or the program, goes on with a key.
        """
        name = key_name(event)
        self._line_break.is_possible = name not in names('save')
        self._line_break.meet(row, name, role, is_text=is_text(event))
        self._line.say(self._edit_hint(name, role))
        # The bindings would run after the keys that wait for the row.
        if name in names('end_edit'):
            self._view.run('end_edit')
            return False
        if role is Role.SEND:
            self._view.run('send')
            return False
        if role is Role.END:
            self._view.run('end_after_wait')
            return False
        if isinstance(event, PasteEvent):
            row.put(event.text)
        if role is Role.LINE:
            row.put('\n')
        return role not in (Role.BREAK, Role.LINE)

    def _edit_hint(self, name: str, role: Role) -> str:
        """What the form says of a key that it takes as a part of a paste."""
        if role is not Role.BREAK:
            return ''
        if name in names('save'):
            return self._view.page.save_again(said('{save}'))
        return said(HEADINGS['end_again'])

    def _type_behind(self, event: KeyEvent | PasteEvent, role: Role) -> None:
        """Type a letter in the field that a key before it opened.

        The letter came to another line. No field that a click opened takes it.
        A paste, or a key that is no letter, does nothing here, so the field
        takes no letter behind it.
        """
        row = self._rows.edited
        if not (row and row.takes_letters):
            return
        if not (isinstance(event, KeyEvent) and event.is_printable):
            row.refuse_letters()
        elif self._edit(row, event, role):
            row.put(event.character or '')

    @property
    def is_edit(self) -> bool:
        """Whether the focus is in a field, and not on the line of one."""
        return self._rows.edited is not None


class _View(Protocol):
    """The screen of a form."""

    @property
    def page(self) -> FormPage[Any]:
        """The page of the form, as the last write left it."""

    def run(self, action: str) -> None:
        """Do an action of a table at once."""


class _Rows(Protocol):
    """The rows of a form."""

    @property
    def edited(self) -> KeyRow | None:
        """The row with the focus in its field, or None."""

    @property
    def has_choice(self) -> bool:
        """Whether the focus is on a line with a choice."""

    @property
    def step_line(self) -> str:
        """What the form says of the last undo or redo."""


class _Line(Protocol):
    """A row for one line of the program."""

    @property
    def line(self) -> str:
        """What the row shows, or an empty text."""

    def say(self, line: str) -> None:
        """Show `line` in place of the last one."""
