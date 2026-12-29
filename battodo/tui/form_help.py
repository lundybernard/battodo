"""The help of a form: a widget module, as `forms.py` is."""

from collections.abc import Iterable, Mapping

from textual.app import ComposeResult
from textual.events import Key, Paste

from .form_event import key_name
from .help_page import CommandList
from .key_table import FORM_HELP_COMMANDS, names
from .keys import FormKeys
from .page_screen import BlockText, TextScroll
from .task_page import Block

# The rows of the key table whose keys close the help.
_CLOSES = ('leave', 'leave_unchanged', 'help')
# The method that scrolls the help by the keys of each row.
_SCROLLS = {
    'down': 'scroll_down',
    'up': 'scroll_up',
    'first': 'scroll_home',
    'last': 'scroll_end',
    'page_down': 'scroll_page_down',
    'page_up': 'scroll_page_up',
}


class FormHelp(TextScroll, can_focus=False):
    """The help of a form, over all its rows.

    It never has the focus: the form gives it each key, so the line below it
    keeps the focus, and no key passes the help. `keys` holds the times of the
    keys of the form, and `commands` the action of each command of the form.
    """

    def __init__(self, keys: FormKeys, commands: Mapping[str, str]) -> None:
        super().__init__()
        self._keys = keys
        self._form_commands = commands
        self._blocks = [
            BlockText(Block('', ()), id=part)
            for part in (
                'line-keys',
                'field-keys',
                'commands',
                'help-commands',
            )
        ]
        self.display = False

    def compose(self) -> ComposeResult:
        """The widget of each block."""
        yield from self._blocks

    @property
    def is_open(self) -> bool:
        """Whether the help shows, so that it takes each key."""
        return self.display

    def open(self, blocks: Iterable[Block]) -> None:
        """Show the blocks of the form, then the commands of the help itself."""
        shown = (*blocks, self._own_block)
        for widget, block in zip(self._blocks, shown, strict=True):
            widget.show(block)
        self.scroll_home(animate=False)
        self.display = True
        self.screen.refresh_bindings()

    @property
    def _own_block(self) -> Block:
        """The commands that act while the help shows."""
        return CommandList(self.commands, 'help_commands').block

    def close(self) -> None:
        """Show the rows of the form again, if the help covers them."""
        if self.is_open:
            self.display = False
            self.screen.refresh_bindings()

    @property
    def commands(self) -> dict[str, str]:
        """The action of each command that acts while the help shows."""
        return {
            row: action
            for row, action in self._form_commands.items()
                if row in FORM_HELP_COMMANDS
        }  # fmt: skip

    def take(self, event: Key | Paste) -> bool:
        """Take a key or a paste, and say whether it closes the help.

        A key without a rule does nothing: the user does not see what it would
        change.
        """
        name = key_name(event)
        for row, scroll in _SCROLLS.items():
            if name in names(row):
                getattr(self, scroll)()
        closes = name in names(*_CLOSES)
        return self._keys.note_help(name, event.time, closes=closes)
