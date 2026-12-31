"""A key or a paste of a form, and its row. This module imports no Textual."""

from collections.abc import Iterable
from typing import Any, Protocol, runtime_checkable

from .key_table import names

# A paste stands in the row of the keys under this name.
_PASTE = 'paste'
# Textual moves the focus by these keys on every screen.
_TABS = ('tab', 'shift+tab')


@runtime_checkable
class KeyEvent(Protocol):
    """A key press, as Textual gives it. A paste has no `key`."""

    @property
    def key(self) -> str:
        """The name of the key."""

    @property
    def character(self) -> str | None:
        """What the key types, or None."""

    @property
    def is_printable(self) -> bool:
        """Whether a field puts the character in its text."""

    @property
    def time(self) -> float:
        """The time of the key press, in seconds."""


@runtime_checkable
class PasteEvent(Protocol):
    """A marked paste, as Textual gives it. A key has no `text`."""

    @property
    def text(self) -> str:
        """The pasted text."""

    @property
    def time(self) -> float:
        """The time of the paste, in seconds."""


class KeyRow(Protocol):
    """A row of a form: a line, and its field."""

    @property
    def is_edited(self) -> bool:
        """Whether the focus is in the field."""

    @property
    def has_lines(self) -> bool:
        """Whether an Enter starts a line in the field."""

    @property
    def selection(self) -> object:
        """The place of the cursor, and of the other end of the selection."""

    @property
    def takes_letters(self) -> bool:
        """Whether a key opened the field, and only letters came since."""

    def refuse_letters(self) -> None:
        """Take no letter that came to another line."""

    def put(self, text: str) -> None:
        """Put `text` at the cursor, in place of what is selected."""

    def takes(self, event: Any) -> bool:
        """Give a key or a paste of this row to the form."""


def key_name(event: KeyEvent | PasteEvent) -> str:
    """The name of a key, or the one that stands for a paste."""
    return event.key if isinstance(event, KeyEvent) else _PASTE


def is_quit(event: KeyEvent | PasteEvent) -> bool:
    """Whether `event` is a key that quits: a field types a letter."""
    return (
        isinstance(event, KeyEvent)
        and event.key in names('quit')
        and not event.is_printable
    )


def is_text(event: KeyEvent | PasteEvent) -> bool:
    """Whether a field puts `event` in its text."""
    return isinstance(event, PasteEvent) or event.is_printable


def is_free_tab(name: str, rows: Iterable[str]) -> bool:
    """Whether only Textual would move the focus by the key `name`.

    The key then starts no action of `rows`, which the form binds.
    """
    return name in _TABS and name not in names(*rows)
