"""The command line of a screen: a widget module, as `screens.py` is."""

from collections.abc import Mapping
from typing import ClassVar

from textual.binding import BindingType
from textual.content import Content
from textual.events import Key
from textual.style import Style
from textual.widget import Widget
from textual.widgets import Static

from .command_prompt import CLICK, CommandPrompt
from .fresh_screen import FreshScreen, bound
from .help_page import CommandList
from .page_message import CommandedPage
from .task_page import Block


class CommandScreen(FreshScreen[None]):
    """A screen where `:` opens a command line."""

    BINDINGS: ClassVar[list[BindingType]] = [bound('command', 'command')]
    # The action of each row of `COMMANDS`. Only an action of these ever runs.
    _commands: ClassVar[Mapping[str, str]]
    # The row of `HEADINGS` that names the commands of the screen.
    _commands_hint: ClassVar[str] = 'page_commands'
    # Whether the screen stays after its write is done.
    stays = False
    # The last line of `_remark`. The message row can show another one.
    _remarked = ''

    def __init__(self) -> None:
        super().__init__()
        self._command_line = CommandLine()
        # A subclass can change both while the line is open.
        self._prompt = CommandPrompt(
            self._command_line,
            self._remark,
            lambda: self._active_commands,
            lambda: self._active_hint,
        )

    @property
    def command_help(self) -> Block:
        """The commands that do something on the screen, for its help."""
        return CommandList(self._commands).block

    def action_command(self) -> None:
        """Open the command line, with no text."""
        self._prompt.open()

    @property
    def _active_hint(self) -> str:
        """The row of `HEADINGS` that names the active commands."""
        return self._commands_hint

    def take_over(self, page: CommandedPage) -> None:
        """Go on with the command of a page that a write closed."""
        page.close_command()
        self._prompt.take_over(page.typed)

    @property
    def typed(self) -> str:
        """The text of the command, also after the line closed."""
        return self._prompt.typed

    def on_screen_suspend(self) -> None:
        """Close the command line: another screen takes the next key."""
        self.close_command()

    def close_command(self) -> None:
        """Close the command line, and run nothing."""
        self._prompt.close()

    @property
    def is_commanding(self) -> bool:
        """Whether the command line is open, so that it takes each key."""
        return self._prompt.is_open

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
        character = key.character if key.is_printable else None
        return self._prompt.take(key.key, character, runs=runs)

    def _ask_command(self, line: str) -> None:
        """Open the last command again, and ask for one more Enter by `line`."""
        self._prompt.ask(line)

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

    It never has the focus: the program gives each key to its `CommandPrompt`,
    so no key takes another way and passes an earlier one. While it shows, it
    takes each click, so none of them acts on the screen.
    """

    _typed = ''
    # What shows behind the cursor.
    _hint = ''

    def __init__(self) -> None:
        super().__init__(id='command')
        self.display = False

    def show(self, typed: str, hint: str) -> None:
        """Show the line with a text, and a hint behind its cursor."""
        self._typed = typed
        self._hint = hint
        self.refresh()
        self.display = True
        self.capture_mouse()

    def hide(self) -> None:
        """Hide the line, so that the message row shows again."""
        self.display = False
        self.release_mouse()

    def on_mouse_release(self) -> None:
        """Take the mouse again, if the line is still open.

        Textual gives the mouse back when it removes the page of a write, and
        the line of the page below can be open by then.
        """
        if self.display:
            self.capture_mouse()

    def on_click(self) -> None:
        """Send a key that closes the line, behind the keys that wait."""
        self.app.simulate_key(CLICK)

    def render(self) -> Content:
        """The text and the cursor, and a hint behind them."""
        return Content.assemble(
            ':', self._end, (' ', Style(reverse=True)), (self._hint, 'dim')
        )

    @property
    def _end(self) -> str:
        """The end of the text, as much as the row has room for."""
        end = self._typed[-self._room :]
        # A character can take two cells.
        while Content(end).cell_length > self._room:
            end = end[1:]
        return end

    @property
    def _room(self) -> int:
        """The cells for the text: the `:` and the cursor take one each."""
        return max(self.content_size.width - 2, 1)
