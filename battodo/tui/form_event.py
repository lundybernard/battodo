"""A key or a paste of a form: a widget module, as `forms.py` is."""

from collections.abc import Iterable

from textual.events import Key, Paste

from .key_table import names

# A paste stands in the row of the keys under this name.
_PASTE = 'paste'
# Textual moves the focus by these keys on every screen.
_TABS = ('tab', 'shift+tab')


def key_name(event: Key | Paste) -> str:
    """The name of a key, or the one that stands for a paste."""
    return event.key if isinstance(event, Key) else _PASTE


def is_quit(event: Key | Paste) -> bool:
    """Whether `event` is a key that quits: a field types a letter."""
    return (
        isinstance(event, Key)
        and event.key in names('quit')
        and not event.is_printable
    )


def is_text(event: Key | Paste) -> bool:
    """Whether a field puts `event` in its text."""
    return isinstance(event, Paste) or event.is_printable


def is_free_tab(name: str, rows: Iterable[str]) -> bool:
    """Whether only Textual would move the focus by the key `name`.

    The key then starts no action of `rows`, which the form binds.
    """
    return name in _TABS and name not in names(*rows)
