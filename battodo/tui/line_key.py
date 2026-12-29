"""What a key does on a line of a form. This module imports no Textual."""

from typing import NamedTuple

from .keys import Role

# The action of each row of the key table whose keys do something on a line:
# `FormScreen` has a method for each action.
_MOVES = {
    'down': 'next_field',
    'up': 'previous_field',
    'next_field': 'next_field',
    'previous_field': 'previous_field',
    'first': 'first_line',
    'last': 'last_line',
    'leave': 'leave',
    'leave_unchanged': 'leave_unchanged',
    'undo': 'undo',
    'redo': 'redo',
    'command': 'command',
    'help': 'help',
}
# The same, for a line with a choice alone.
_CHOICE_MOVES = {
    'next_choice': 'next_choice',
    'previous_choice': 'previous_choice',
}
# The action of a key that waits for the text of a paste.
_WAITING = {Role.SEND: ('send',), Role.START: ('edit_line',)}


class LineKey(NamedTuple):
    """A key or a paste on a line of a form.

    Parameters
    ----------
    name : str
        The name that Textual gives the key, or the one that stands for a
        paste.
    role : Role
        What the form does with the key.
    is_text : bool
        Whether a field would put the key or the paste in its text.
    is_paste : bool
        Whether it is a paste.
    has_choice : bool
        Whether the line has a choice in place of a field to edit.
    """

    name: str
    role: Role
    is_text: bool
    is_paste: bool
    has_choice: bool

    @property
    def actions(self) -> tuple[str, ...]:
        """The actions that the key starts, in their order."""
        raise NotImplementedError

    @property
    def is_idle(self) -> bool:
        """Whether a line should take the key, and it does nothing."""
        raise NotImplementedError

    @property
    def is_used(self) -> bool:
        """Whether the key does something, or waits to do so."""
        raise NotImplementedError

    @property
    def refusal(self) -> str:
        """The row of `HEADINGS` for a key or a paste that edits no field."""
        raise NotImplementedError
