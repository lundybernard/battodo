"""The screen that holds the pane of a page: a widget module."""

from collections.abc import Mapping
from typing import ClassVar

from textual.app import ComposeResult
from textual.binding import BindingType
from textual.content import Content
from textual.events import Key
from textual.screen import Screen
from textual.widget import Widget
from textual.widgets import Static

from .command_line import CommandLine
from .command_prompt import CommandPrompt
from .fresh_screen import MessageRow, bound
from .help_page import CommandList
from .help_pane import HelpPane
from .history_pane import HistoryPane
from .key_table import BOTTOM_ROWS, said
from .labels import HEADINGS
from .page_message import CommandedPage, HelpAsked
from .page_screen import Banner, KeyFooter
from .session import Session
from .task_page import Block

_Pane = HistoryPane | HelpPane
# The rows of the key table that a pane can take, in the order of the help.
_ROWS = ('read_again', 'banner_down', 'banner_up', 'back', 'help')
# The action of each command that does the same on every page. The action of a
# command names its target: the program runs it on no pane.
_COMMANDS = {
    # A page has no change to save or to drop.
    'save_and_leave': 'screen.leave',
    'quit_all': 'app.quit',
    'quit_and_drop': 'app.quit',
}


class PaneScreen(Screen[None]):
    """One page: a pane between the title and the rows at the bottom.

    The keys of a pane are bindings of the screen: a key can come before a
    widget of the pane has the focus, and Textual then asks no pane.
    """

    BINDINGS: ClassVar[list[BindingType]] = [
        bound('command', 'command'),
        *(bound(row, f"act('{row}')") for row in _ROWS),
    ]

    def __init__(self, session: Session, pane: _Pane) -> None:
        super().__init__()
        self._session = session
        self._pane = pane
        self._message_row = MessageRow()
        self._command_line = CommandLine()
        self._prompt = CommandPrompt(
            self._command_line,
            self._message_row.say,
            lambda: self._commands,
            lambda: 'page_commands',
        )

    @property
    def _commands(self) -> Mapping[str, str]:
        """The action of each command that does something on the page."""
        return {**_COMMANDS, **self._pane.commands}

    def compose(self) -> ComposeResult:
        """The widgets of the screen, from the top down."""
        yield Static(self._title_line, id='title')
        yield self._pane
        yield KeyFooter()
        yield self._message_row
        yield self._command_line

    @property
    def _title_line(self) -> Content:
        """The name of the program, and the path of the source."""
        return self.app.format_title(self.app.title, self.app.sub_title)

    @property
    def bottom_row(self) -> tuple[str, ...]:
        """The actions that the bottom row can show, from left to right."""
        return BOTTOM_ROWS[self.kind]

    @property
    def kind(self) -> str:
        """The name of the page: a row of `BOTTOM_ROWS`."""
        return self._pane.kind

    @property
    def command_help(self) -> Block:
        """The commands that do something on the page, for its help."""
        return CommandList(self._commands).block

    def on_screen_resume(self) -> None:
        """Show the page: another screen can have read the source again."""
        self.show()

    def show(self) -> None:
        """Show the page of the last read."""
        self._pane.show()

    def on_screen_suspend(self) -> None:
        """Close the command line: another screen takes the next key."""
        self.close_command()

    def close_command(self) -> None:
        """Close the command line, and run nothing."""
        self._prompt.close()

    def get_focusable_widget_at(self, x: int, y: int) -> Widget | None:
        """The widget that a click gives the focus, or None in a command.

        Textual moves the focus before the open command line gets the click.
        """
        if self.is_commanding:
            return None
        return super().get_focusable_widget_at(x, y)

    @property
    def is_commanding(self) -> bool:
        """Whether the command line is open, so that it takes each key."""
        return self._prompt.is_open

    def check_action(
        self, action: str, parameters: tuple[object, ...]
    ) -> bool:
        """Whether the key of a row does something on the page."""
        return action != 'act' or parameters[0] in self._pane.actions

    async def action_act(self, row: str) -> None:
        """Do what the key of `row` stands for on the page."""
        action = self._pane.actions[row]
        # Without this, `screen.` is the highest screen, maybe another page.
        await self.app.run_action(action, self._pane, {'screen': self})

    def action_command(self) -> None:
        """Open the command line, with no text."""
        self._prompt.open()

    def take_over(self, page: CommandedPage) -> None:
        """Go on with the command of a page that a write closed."""
        page.close_command()
        self._prompt.take_over(page.typed)

    @property
    def typed(self) -> str:
        """The text of the command, also after the line closed."""
        return self._prompt.typed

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

    def accept(self) -> None:
        """Take the line of the last key away: the page took a key."""
        self._message_row.clear()

    def refuse_paste(self) -> None:
        """Say that a paste changes nothing, and close the command line."""
        self._answer('command_paste' if self.is_commanding else 'page_paste')
        self.close_command()

    def _answer(self, row: str) -> None:
        """Say a row of `HEADINGS`, until the page takes another key."""
        self._message_row.say(said(HEADINGS[row]))

    def action_read_again(self) -> None:
        """Read the source again, and show the page of the new read."""
        self._session.read_again()
        self.show()
        self._answer('read_again')

    def action_scroll_banner(self, lines: int) -> None:
        """Scroll a banner that is longer than its part of the screen.

        A key can arrive before the screen has its banner.
        """
        for banner in self.query(Banner):
            banner.scroll_relative(y=lines)

    def action_leave(self) -> None:
        """Go back, unless the page below shows already."""
        if self.is_active:
            self.app.pop_screen()

    def action_help(self) -> None:
        """Ask the program for the keys of the page."""
        self.post_message(HelpAsked(self))

    def action_say_help(self) -> None:
        """Say that the page is the help already."""
        self._answer('help_shows')
