"""The question of a form before a typed text goes.

This module imports no Textual.
"""

from typing import Protocol


class LeaveQuestion:
    """Whether a typed text can go, after a second key for the same action.

    It is not the question of a save, which the page of the form holds.

    Parameters
    ----------
    rows : _Rows
        The rows of the form: they say whether a typed text would go.
    line : _Line
        The last row of the screen, which shows the question.
    """

    # What the last key asked for, or '' while no question shows.
    _action = ''

    def __init__(self, *, rows: '_Rows', line: '_Line') -> None:
        self._rows = rows
        self._line = line

    def gives_up(self, action: str, hint: str) -> bool:
        """Whether a typed text can go. If it cannot, show `hint`.

        It can go only while the hint of the same `action` stands.

        Parameters
        ----------
        action : str
            What the key asks for, such as a leave or a quit.
        hint : str
            The question.
        """
        if self.asks(action) or not self._rows.is_changed:
            return True
        self._action = action
        self._line.restart_count()
        self._line.say(hint)
        return False

    def asks(self, action: str) -> bool:
        """Whether the question of an action shows.

        Parameters
        ----------
        action : str
            What a key asks for.
        """
        return self._action == action

    @property
    def is_open(self) -> bool:
        """Whether the question of any action shows."""
        return bool(self._action)

    def take_back(self) -> None:
        """Take the question back: the last key was no answer to it."""
        if self.is_open:
            self._action = ''
            self._line.say('')


class _Rows(Protocol):
    """The rows of a form."""

    @property
    def is_changed(self) -> bool:
        """Whether the user would lose a text with the form."""


class _Line(Protocol):
    """A row for one line of the program."""

    def say(self, line: str) -> None:
        """Show `line` in place of the last one."""

    def restart_count(self) -> None:
        """Start the count of the refused keys again."""
