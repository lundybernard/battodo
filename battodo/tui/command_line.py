"""The command line of a page: a widget module, as `screens.py` is."""

from collections.abc import Mapping
from typing import ClassVar

from textual.binding import BindingType
from textual.content import Content
from textual.events import Key
from textual.style import Style
from textual.widgets import Static

from .fresh_screen import FreshScreen, bound
from .key_table import command_row, names, said
from .labels import HEADINGS
from .outcome import quoted
from .text import one_line


class CommandScreen(FreshScreen[None]):
    """A screen where `:` opens a command line."""

    BINDINGS: ClassVar[list[BindingType]] = [
        bound('command', 'command', show=False)
    ]
    # The action of each row of `COMMANDS`. A command and the key for the same
    # thing name the same action. Only an action of these ever runs.
    _commands: ClassVar[Mapping[str, str]]
    # The last line of `_remark`. The message row can show another one.
    _remarked = ''

    def __init__(self) -> None:
        super().__init__()
        self._command_line = CommandLine()

    def action_command(self) -> None:
        """Open the command line, with no text."""
        self._command_line.open()

    def on_screen_suspend(self) -> None:
        """Close the command line: another screen takes the next key."""
        self._command_line.close()

    @property
    def is_commanding(self) -> bool:
        """Whether the command line is open, so that it takes each key."""
        return self._command_line.is_open

    def take_command(self, key: Key) -> str:
        """Give a key to the command line.

        Returns
        -------
        str
            The action to run, or an empty text for none.
        """
        if key.key not in names('end_line'):
            self._command_line.take(key)
            return ''
        self._command_line.close()
        return self._action_of(self._command_line.typed)

    def _action_of(self, typed: str) -> str:
        """The action of a command, or an empty text after a line of why."""
        row = command_row(typed)
        if row:
            return self._commands.get(row, '')
        if typed:
            name = one_line(quoted(f':{typed}'))
            text = HEADINGS['unknown_command']
            self._remark(text.format(typed=name, command=said('{command}')))
        return ''

    def _remark(self, line: str) -> None:
        """Show a line, until the screen takes another key."""
        self._remarked = line
        self._message_row.say(line)


class CommandLine(Static):
    """The command that the user types, over the message row.

    It never has the focus: the program gives it each key, so no key takes
    another way and passes an earlier one.
    """

    # The text behind the `:`. It stays after a close, until the next `open`.
    typed = ''

    def __init__(self) -> None:
        super().__init__(id='command')
        self.close()

    @property
    def is_open(self) -> bool:
        """Whether the line shows."""
        return self.display

    def open(self) -> None:
        """Show the line, with no text."""
        self._type('')
        self.display = True

    def close(self) -> None:
        """Hide the line, so that the message row shows again."""
        self.display = False

    def take(self, key: Key) -> None:
        """Type a character, delete the last one, or close the line."""
        deletes = key.key == 'backspace'
        if key.key in names('end_edit') or (deletes and not self.typed):
            self.close()
        elif deletes:
            self._type(self.typed[:-1])
        elif key.is_printable:
            self._type(f'{self.typed}{key.character}')

    def _type(self, typed: str) -> None:
        """Take another text."""
        self.typed = typed
        self.refresh()

    def render(self) -> Content:
        """The text and the cursor, and a hint where the text is empty."""
        return Content.assemble(
            ':', self._end, (' ', Style(reverse=True)), (self._hint, 'dim')
        )

    @property
    def _end(self) -> str:
        """The end of the text, as much as the row has room for."""
        end = self.typed[-self._room :]
        # A character can take two cells.
        while Content(end).cell_length > self._room:
            end = end[1:]
        return end

    @property
    def _room(self) -> int:
        """The cells for the text: the `:` and the cursor take one each."""
        return max(self.content_size.width - 2, 1)

    @property
    def _hint(self) -> str:
        """The commands that the user can type, or nothing behind a text."""
        return '' if self.typed else said(f' {HEADINGS["page_commands"]}')
