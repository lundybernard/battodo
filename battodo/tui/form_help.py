"""The help of a form: a widget module, as `forms.py` is."""

from collections.abc import Mapping
from functools import partial

from textual.app import ComposeResult
from textual.events import Key, Paste

from .form_event import key_name
from .form_rows import FormRows
from .help_page import CommandList, FormHelpPage
from .key_table import FORM_HELP_COMMANDS, names, said
from .keys import FormKeys
from .labels import HEADINGS
from .page_screen import BlockText, TextScroll, key_text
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
    keys of the form, `rows` its rows, and `commands` the action of each of its
    commands.
    """

    # Whether the help opened in the pause after a question.
    pauses = False

    def __init__(
        self, keys: FormKeys, rows: FormRows, commands: Mapping[str, str]
    ) -> None:
        super().__init__()
        self._keys = keys
        self._rows = rows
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

    def open(self) -> None:
        """Show the keys and the commands of the form as it is now."""
        self.pauses = self._keys.is_too_soon
        for widget, block in zip(
            self._blocks, self._shown_blocks, strict=True
        ):
            widget.show(block)
        self.scroll_home(animate=False)
        self.display = True
        self.screen.refresh_bindings()

    @property
    def _shown_blocks(self) -> tuple[Block, ...]:
        """The keys of the line, those of a field, and the commands.

        The commands that act while the help shows stand last.
        """
        return (
            *self._page.blocks,
            CommandList(self._form_commands).block,
            CommandList(self.commands, 'help_commands').block,
        )

    @property
    def _page(self) -> FormHelpPage:
        """The help of the line with the focus, and of the fields."""
        return FormHelpPage(
            self._line_bindings,
            self._rows.field_bindings,
            partial(key_text, self.app),
        )

    @property
    def _line_bindings(self) -> list[str | None]:
        """The id of each binding that is active on the line."""
        return [
            each.binding.id for each in self.screen.active_bindings.values()
        ]

    @property
    def line(self) -> str:
        """What the message row says while the help shows."""
        if self._rows.is_changed:
            return said(HEADINGS['form_covered'])
        return said(HEADINGS['form_covered_unchanged'])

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
