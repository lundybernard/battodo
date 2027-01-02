"""The screen that holds the pane of a page: a widget module."""

from collections.abc import Mapping
from typing import ClassVar

from textual.app import ComposeResult
from textual.binding import BindingType
from textual.content import Content
from textual.events import Event, Key
from textual.screen import Screen
from textual.widget import Widget
from textual.widgets import Static

from .closing import Closing
from .command_line import CommandLine
from .command_prompt import CommandPrompt
from .fresh_screen import MessageRow, PaintTime, bound
from .help_page import CommandList
from .help_pane import HelpPane
from .history_pane import HistoryPane
from .key_table import BOTTOM_ROWS, names, said
from .labels import HEADINGS
from .line_list import LineList
from .line_pane import HomePane, ListPane
from .outcome import Outcome
from .page_message import HelpAsked, LastTickAsked, Request
from .page_screen import Banner, KeyFooter
from .session import Session
from .task_page import Block
from .task_pane import TaskPane

_Pane = HomePane | ListPane | HistoryPane | HelpPane | TaskPane
# The rows of the key table that a pane can take, in the order of the help.
_ROWS = (
    'read_again',
    'banner_down',
    'banner_up',
    'update',
    'tick',
    'edit',
    'edit_subtask',
    'note',
    'note_subtask',
    'add',
    'done',
    'scratch',
    'manage_subtask',
    'history',
    'history_subtask',
    'every_list',
    'back',
    'help',
    'how_to_quit',
)
# The action of each command, unless the pane gives another one. The action of a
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

    # What a form that closes leaves for the message row.
    _next_line = ''

    def __init__(self, session: Session, pane: _Pane) -> None:
        super().__init__()
        self._session = session
        self.pane = pane
        self._painted = PaintTime()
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
        return {**_COMMANDS, **self.pane.commands}

    def compose(self) -> ComposeResult:
        """The widgets of the screen, from the top down."""
        # A screen can close before its widgets are complete, and a `Header`
        # of Textual then ends the program with a traceback.
        yield Static(self._title_line, id='title')
        yield self.pane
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
        return self.pane.kind

    @property
    def command_help(self) -> Block:
        """The commands that do something on the page, for its help."""
        return CommandList(self._commands).block

    def on_mount(self) -> None:
        """Take the time of the first paint, and of no later one."""
        self.call_after_refresh(self._painted.start)

    def on_resize(self) -> None:
        """Keep the cursor of a task page on the screen.

        The list of a page of lines does it by itself.
        """
        if isinstance(self.pane, TaskPane):
            self.pane.keep_cursor()

    def on_screen_resume(self) -> None:
        """Show the page: another screen can have read the source again.

        On a page of lines, a line in the message row can outlast the key that
        opens another page, so it goes here.
        """
        if self._line_pane:
            self._message_row.clear()
        self.show()
        if self._next_line:
            self._message_row.say(self._next_line)
            self._next_line = ''

    def say_next(self, line: str) -> None:
        """Show `line` in the message row when the page shows again."""
        self._next_line = line

    def show(self) -> None:
        """Show the page of the last read."""
        self.pane.show()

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
        return action != 'act' or parameters[0] in self.pane.actions

    async def action_act(self, row: str) -> None:
        """Do what the key of `row` stands for on the page."""
        action = self.pane.actions[row]
        if isinstance(action, str):
            # Without the last argument, `screen.` is the highest screen, maybe
            # another page.
            await self.app.run_action(action, self.pane, {'screen': self})
        else:
            self._give(action())

    def _give(self, reply: Request | _Pane | str) -> None:
        """Post, open or say what the pane gives for a key or a line.

        A second key press can arrive below a new screen. It then opens
        nothing and says nothing.
        """
        if isinstance(reply, Request):
            self.post_message(reply.asked(self, reply.change))
        elif reply == '' or not self.is_active:
            return
        elif isinstance(reply, str):
            self._message_row.say(reply)
        else:
            self.app.push_screen(PaneScreen(self._session, reply))

    def on_line_list_opened(self, event: LineList.Opened) -> None:
        """Do what the pane gives for a line that a key or a click opens.

        A second key press can arrive before the new screen does, and it
        opens nothing.
        """
        if self._line_pane and self.is_active:
            # A click on a line is no key, so the hint of the last key is
            # still there.
            self._drop_hint()
            if event.updates:
                reply = self._line_pane.updated(event.line)
            else:
                reply = self._line_pane.opened(event.line)
            self._give(reply)

    @property
    def _line_pane(self) -> HomePane | ListPane | None:
        """The pane, if it is a page of lines."""
        if isinstance(self.pane, HomePane | ListPane):
            return self.pane
        return None

    def action_command(self) -> None:
        """Open the command line, with no text."""
        self._prompt.open()

    def take_over(self, page: 'PaneScreen') -> None:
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

    def takes(self, key: Key, *, after: float) -> bool:
        """Whether the page takes `key`, by the forms of its pane.

        The user can press a key for a form before the page shows its task.
        The tick of a subtask has a guard of its own. A key for a form counts
        only after the time `after`.
        """
        opens = key.key in names(*self._forms)
        return not opens or (self.is_fresh(key) and key.time > after)

    @property
    def _forms(self) -> tuple[str, ...]:
        """The actions of the page that open a form."""
        return self._asking.forms if self._asking else ()

    @property
    def _asking(self) -> HomePane | ListPane | TaskPane | None:
        """The pane, if a key of it can ask for a write."""
        return self.pane if self.pane.asks else None

    @property
    def tick_opens_form(self) -> bool:
        """Whether the key of a tick is one of the keys for a form.

        The tick of a task page has a guard of its own.
        """
        return 'tick' in self._forms

    def is_fresh(self, event: Event) -> bool:
        """Whether the user saw the page before the event."""
        return self._painted.is_before(event.time, 0.0)

    def accept(self) -> None:
        """Take each line of the last key away: the page took a key."""
        self._message_row.restart_count()
        if not self._keeps_line:
            self._message_row.clear()
        self._drop_hint()

    @property
    def _keeps_line(self) -> bool:
        """Whether the message row shows the one line that a key keeps."""
        if self._line_pane is None:
            return False
        return self._message_row.line == HEADINGS[self._line_pane.kept_row]

    def _drop_hint(self) -> None:
        """Take the hint away from the top of the page, if there is one."""
        if self._asking:
            self._asking.drop_hint()

    def refuse(self, line: str) -> None:
        """Say why a key came too soon, in place of the last hint."""
        self._drop_hint()
        self._message_row.say(self._message_row.counted(line))

    @property
    def asks(self) -> bool:
        """Whether a key of the page can ask for a write."""
        return self.pane.asks

    @property
    def stays(self) -> bool:
        """Whether the screen stays after its write is done."""
        return self.pane.stays

    def refuse_keys(self) -> None:
        """Say that the keys for a form that is closed did nothing."""
        if self._asking:
            self._asking.tell(HEADINGS['keys_dropped'])

    def follow(self, outcome: Outcome) -> None:
        """Go to what a write changed.

        The tick of a last subtask asks the user first.
        """
        if self._asking:
            self._asking.follow(outcome)
        if isinstance(outcome.asks, Closing):
            self.post_message(LastTickAsked(self, outcome.asks))

    def refuse_paste(self) -> None:
        """Say that a paste changes nothing, and close the command line."""
        self._answer('command_paste' if self.is_commanding else 'page_paste')
        self.close_command()

    def _answer(self, row: str) -> None:
        """Say a row of `HEADINGS`, until the page takes another key."""
        self._message_row.say(said(HEADINGS[row]))

    def action_read_again(self) -> None:
        """Read the source again, and show the page of the new read.

        The read runs here and in no worker: it does not wait for a lock.
        """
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
