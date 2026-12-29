"""The command line of a screen: a widget module, as `screens.py` is."""

from collections.abc import Mapping
from typing import ClassVar

from textual.binding import BindingType
from textual.content import Content
from textual.events import Key
from textual.style import Style
from textual.widget import Widget
from textual.widgets import Static

from .fresh_screen import FreshScreen, bound
from .help_page import CommandList
from .key_table import COMMANDS, command_row, names, said
from .labels import HEADINGS
from .outcome import quoted
from .task_page import Block
from .text import one_line

# The key that a click on an open command line sends.
_CLICK = 'click'


class CommandScreen(FreshScreen[None]):
    """A screen where `:` opens a command line."""

    BINDINGS: ClassVar[list[BindingType]] = [bound('command', 'command')]
    # The action of each row of `COMMANDS`. Only an action of these ever runs.
    _commands: ClassVar[Mapping[str, str]]
    # The row of `HEADINGS` that names the commands of the screen.
    _commands_hint: ClassVar[str] = 'page_commands'
    # Whether the text comes from another page.
    _is_moved = False
    # Whether the screen stays after its write is done.
    stays = False
    # The last line of `_remark`. The message row can show another one.
    _remarked = ''

    def __init__(self) -> None:
        super().__init__()
        self._command_line = CommandLine()

    @property
    def command_help(self) -> Block:
        """The commands that do something on the screen, for its help."""
        return CommandList(self._commands).block

    def action_command(self) -> None:
        """Open the command line, with no text."""
        self._is_moved = False
        self._open_command('')

    def _open_command(self, typed: str) -> None:
        """Open the command line with a text, or an empty one."""
        self._command_line.open(typed, self._active_hint)

    @property
    def _active_hint(self) -> str:
        """The row of `HEADINGS` that names the active commands."""
        return self._commands_hint

    def take_over(self, page: 'CommandScreen') -> None:
        """Go on with the command of a page that a write closed.

        The user typed it for the other page, so its first Enter only asks for
        another one.
        """
        page.close_command()
        self._is_moved = True
        self._open_command(page.typed)

    @property
    def typed(self) -> str:
        """The text of the command, also after the line closed."""
        return self._command_line.typed

    def on_screen_suspend(self) -> None:
        """Close the command line: another screen takes the next key."""
        self.close_command()

    def close_command(self) -> None:
        """Close the command line, and run nothing."""
        self._command_line.close()

    @property
    def is_commanding(self) -> bool:
        """Whether the command line is open, so that it takes each key."""
        return self._command_line.is_open

    def get_focusable_widget_at(self, x: int, y: int) -> Widget | None:
        """The widget that a click gives the focus, or None in a command.

        Textual moves the focus before the open command line gets the click.
        """
        if self.is_commanding:
            return None
        return super().get_focusable_widget_at(x, y)

    def take_command(self, key: Key, *, runs: bool) -> str:
        """Give a key to the command line.

        Parameters
        ----------
        key : Key
            The key.
        runs : bool
            Whether the key can run a command that has a guard.

        Returns
        -------
        str
            The action to run, or an empty text for none.
        """
        if key.key not in names('end_line'):
            self._command_line.take(key)
            return ''
        guarded = _is_guarded(self.typed) and not runs
        if self.typed and (self._is_moved or guarded):
            self._is_moved = False
            self._command_line.ask_again()
            return ''
        self.close_command()
        return self._action_of(self.typed)

    def _ask_command(self, line: str) -> None:
        """Open the last command again, and ask for one more Enter by `line`."""
        self._open_command(self.typed)
        self._command_line.ask_again(line)

    def _action_of(self, typed: str) -> str:
        """The action of a command, or an empty text after a line of why."""
        row = command_row(typed)
        if row in self._active_commands:
            return self._active_commands[row]
        if typed:
            name = one_line(quoted(f':{typed}'))
            text = HEADINGS['command_not_here' if row else 'unknown_command']
            self._remark(text.format(typed=name, command=said('{command}')))
        return ''

    @property
    def _active_commands(self) -> Mapping[str, str]:
        """The commands that act on what the screen shows now."""
        return self._commands

    def _remark(self, line: str) -> None:
        """Show a line, until the screen takes another key."""
        self._remarked = line
        self._message_row.say(line)


class CommandLine(Static):
    """The command that the user types, over the message row.

    It never has the focus: the program gives it each key, so no key takes
    another way and passes an earlier one. While it is open, it takes each
    click, so none of them acts on the screen.
    """

    # The text behind the `:`. It stays after a close, until the next `open`.
    typed = ''
    # What asks for one more Enter behind the text, or '' for no question.
    _question = ''
    # The row of `HEADINGS` that shows behind an empty command.
    _commands_hint = ''

    def __init__(self) -> None:
        super().__init__(id='command')
        self.display = False

    @property
    def is_open(self) -> bool:
        """Whether the line shows."""
        return self.display

    def open(self, typed: str, hint: str) -> None:
        """Show the line with a text, or an empty one and the row `hint`."""
        self._commands_hint = hint
        self._type(typed)
        self.display = True
        self.capture_mouse()

    def close(self) -> None:
        """Hide the line, so that the message row shows again."""
        self.display = False
        self.release_mouse()

    def on_mouse_release(self) -> None:
        """Take the mouse again, if the line is still open.

        Textual gives the mouse back when it removes the page of a write, and
        the line of the page below can be open by then.
        """
        if self.is_open:
            self.capture_mouse()

    def on_click(self) -> None:
        """Send a key that closes the line, behind the keys that wait."""
        self.app.simulate_key(_CLICK)

    def ask_again(self, line: str = '') -> None:
        """Say that one more Enter runs the command.

        Without a `line`, a question that shows already stays.
        """
        again = said(HEADINGS['command_again'])
        self._question = line or self._question or again
        self.refresh()

    def take(self, key: Key) -> None:
        """Type a character, delete the last one, or close the line."""
        deletes = key.key == 'backspace'
        closes = key.key in (*names('end_edit'), _CLICK)
        if closes or (deletes and not self.typed):
            self.close()
        elif deletes:
            self._type(self.typed[:-1])
        elif key.is_printable:
            self._type(f'{self.typed}{key.character}')

    def _type(self, typed: str) -> None:
        """Take another text."""
        self.typed = typed
        self._question = ''
        self.refresh()

    def render(self) -> Content:
        """The text and the cursor, and a hint behind them."""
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
        """The commands that the user can type, or how to run the typed one."""
        if self.typed:
            return f' {self._question}' if self._question else ''
        return said(f' {HEADINGS[self._commands_hint]}')


def _is_guarded(typed: str) -> bool:
    """Whether a text is a command that has a guard."""
    row = command_row(typed)
    return bool(row) and COMMANDS[row].is_guarded
