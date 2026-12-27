"""The `HelpPage`: the keys of the page that the user came from.

This module imports no Textual. The key table gives each key and its text.
"""

from collections.abc import Callable, Iterable

from .task_page import Block

# The heading of the help, by the `kind` of the page that it is for.
_HEADINGS = {
    'home': 'Keys of the home screen',
    'list': 'Keys of a list',
    'task': 'Keys of a task',
    'history': 'Keys of the history of a task',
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
        raise NotImplementedError
