"""The `HelpPage`: the keys of the page that the user came from.

This module imports no Textual. The key table gives each key and its text.
"""

from collections.abc import Callable, Iterable, Mapping

from .key_table import TABLE
from .task_page import Block, Entry

# The heading of the help, by the `kind` of the page that it is for.
_HEADINGS = {
    'home': 'Help: home screen',
    'list': 'Help: list',
    'task': 'Help: task',
    'history': 'Help: task history',
}


class HelpPage:
    """The keys of one page, one line per action.

    Parameters
    ----------
    kind : str
        The kind of the page: a name in `_HEADINGS`.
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
        return Block(_HEADINGS[self._kind], self._entries)

    @property
    def _entries(self) -> tuple[Entry, ...]:
        """A line for each action, its text in a column of its own."""
        return tuple(
            Entry(f'{keys:{self._width}}  ', TABLE[row].help_text)
            for row, keys in self._keys.items()
        )

    @property
    def _width(self) -> int:
        """The width of the longest keys."""
        return max(len(keys) for keys in self._keys.values())

    @property
    def _keys(self) -> dict[str, str]:
        """The keys of each action, side by side as the footer has a pair."""
        return {
            row: '/'.join(self._key_text(name) for name in TABLE[row].names)
            for row in self._bindings
                if row in TABLE
        }  # fmt: skip


class CommandList:
    """The commands that do something on one screen, one line per action.

    Parameters
    ----------
    commands : Mapping[str, str]
        The action that the screen runs for each of its commands. A command is
        the name of a row of `COMMANDS`.
    """

    def __init__(self, commands: Mapping[str, str]) -> None:
        self._commands = commands

    @property
    def block(self) -> Block:
        """The heading, then the names of each command and what it does."""
        return Block('', ())
