"""The help: the keys of the page that the user came from, and its commands.

This module imports no Textual. The key table gives each key, each command and
their texts.
"""

from collections.abc import Callable, Iterable, Mapping, Sequence

from .key_table import COMMANDS, TABLE, Command
from .task_page import Block, Entry

# The heading of the keys, by the `kind` of the page that they are for. The help
# of a form has a second one, for the keys of a field. The last two rows are the
# headings of the commands of a screen, and of those that act in the help of a
# form.
_HEADINGS = {
    'home': 'Help: home screen',
    'list': 'Help: list',
    'task': 'Help: task',
    'history': 'Help: task history',
    'form': 'Help: a form',
    'field': 'In a field',
    'commands': 'Commands',
    'help_commands': 'Commands in this help',
}
# The rows that lead a help that has them: how to edit, to save and to go back.
_FIRST = (
    'edit_line',
    'edit_line_key',
    'next_choice',
    'previous_choice',
    'save',
    'leave',
)
# These rows follow the others with a key that can change. The key of the first
# is also one of `back`, so Textual gives it the place of `back`.
_LAST = ('how_to_quit',)


class HelpPage:
    """The keys of one page, one line per action.

    Parameters
    ----------
    kind : str
        The kind of the page, such as `home`: a name in `_HEADINGS`.
    bindings : Iterable[str | None]
        The id of each active binding of the page, in its order. The id is the
        name of a row of the key table. Other bindings have no line.
    key_text : Callable[[str], str]
        What the footer shows for the name of a key.
    """

    def __init__(
        self,
        kind: str,
        bindings: Iterable[str | None],
        key_text: Callable[[str], str],
    ) -> None:
        self._kind = kind
        self._bindings = tuple(bindings)
        self._key_text = key_text

    @property
    def block(self) -> Block:
        """The heading, then the keys of each action and what it does."""
        return Block(_HEADINGS[self._kind], _Columns(self._lines).entries)

    @property
    def _lines(self) -> list[tuple[str, str]]:
        """The keys of each action, and what it does."""
        return [
            (keys, TABLE[row].help_text) for row, keys in self._keys.items()
        ]

    @property
    def _keys(self) -> dict[str, str]:
        """The keys of each action, side by side as the footer has a pair.

        The rows of `_FIRST` lead, and an action without a key that can change
        stands last.
        """
        return {
            row: '/'.join(self._key_text(name) for name in TABLE[row].names)
            for row in (*self._leading, *self._changeable, *self._fixed)
        }

    @property
    def _leading(self) -> list[str]:
        """The rows of `_FIRST` that the page binds."""
        return [row for row in _FIRST if row in self._bindings]

    @property
    def _changeable(self) -> list[str]:
        """The rows with a key that can change, in the order of the page.

        The rows of `_LAST` follow the others.
        """
        rows = [
            row
            for row in self._bindings
                if row in TABLE and TABLE[row].keys
        ]  # fmt: skip
        return sorted(rows, key=lambda row: row in _LAST)

    @property
    def _fixed(self) -> list[str]:
        """The rows without such a key, in the order of `TABLE`.

        The order of the page is that of Textual here: `pagedown` stands before
        the first row, and in a text `pageup` stands before it.
        """
        return [
            row
            for row in TABLE
                if row in self._bindings and not TABLE[row].keys
        ]  # fmt: skip


class FormHelpPage:
    """The keys of a form: those of the line, then those of a field.

    Parameters
    ----------
    line : Iterable[str | None]
        The id of each binding that is active on the line, as for `HelpPage`.
    field : Iterable[str | None]
        The id of each binding of the fields of the form.
    key_text : Callable[[str], str]
        What the footer shows for the name of a key.
    """

    def __init__(
        self,
        line: Iterable[str | None],
        field: Iterable[str | None],
        key_text: Callable[[str], str],
    ) -> None:
        self._line = tuple(line)
        self._field = tuple(field)
        self._key_text = key_text

    @property
    def blocks(self) -> tuple[Block, ...]:
        """The block of each part."""
        return (
            HelpPage('form', self._line, self._key_text).block,
            HelpPage('field', self._field_alone, self._key_text).block,
        )

    @property
    def _field_alone(self) -> list[str | None]:
        """What a field binds and the line does not: a line needs no copy."""
        return [row for row in self._field if row not in self._line]


class CommandList:
    """The commands that do something on one screen, one line per action.

    Parameters
    ----------
    commands : Mapping[str, str]
        The action that the screen runs for each of its commands. A command is
        the name of a row of `COMMANDS`.
    kind : str
        The name of the heading in `_HEADINGS`.
    """

    def __init__(
        self, commands: Mapping[str, str], kind: str = 'commands'
    ) -> None:
        self._commands = commands
        self._kind = kind

    @property
    def block(self) -> Block:
        """The heading, then the names of each command and what it does."""
        return Block(_HEADINGS[self._kind], _Columns(self._lines).entries)

    @property
    def _lines(self) -> list[tuple[str, str]]:
        """The names of the commands of an action, and the first text."""
        return [
            (_typed(commands), commands[0].does)
            for commands in self._by_action.values()
        ]

    @property
    def _by_action(self) -> dict[str, list[Command]]:
        """The commands of each action, in the order of `COMMANDS`."""
        found: dict[str, list[Command]] = {}
        for row, command in COMMANDS.items():
            if row in self._commands:
                found.setdefault(self._commands[row], []).append(command)
        return found


class _Columns:
    """Lines of some names and what they do, each text in one column."""

    def __init__(self, lines: Sequence[tuple[str, str]]) -> None:
        self._lines = lines

    @property
    def entries(self) -> tuple[Entry, ...]:
        """An entry for each line."""
        return tuple(
            Entry(f'{names:{self._width}}  ', does)
            for names, does in self._lines
        )

    @property
    def _width(self) -> int:
        """The width of the longest names."""
        return max(len(names) for names, _ in self._lines)


def _typed(commands: list[Command]) -> str:
    """Each name of the commands, as the user types it."""
    return '/'.join(
        f':{name}'
        for each in commands
        for name in each.names
    )  # fmt: skip
