"""The line break of a paste in a form. This module imports no Textual."""

from typing import Protocol

from .keys import Role


class LineBreak:
    """A line break of a paste, while the text after it can follow.

    A terminal without marked pastes gives each character of a paste as a key.
    A field of one line takes no line break, so a space stands for it there.
    """

    # Whether the last key can be a line break: a key of `save` is none.
    is_possible = False
    # The row and its cursor, where a line break waits for the text after it.
    _place: 'tuple[_Row, object] | None' = None

    def wait(self, row: '_Row') -> None:
        """Let the last key wait as a line break, if it can be one.

        Parameters
        ----------
        row : _Row
            The row that got the key.
        """
        self._place = (row, row.selection) if self.is_possible else None

    def drop(self) -> None:
        """Forget the line break: no text follows it."""
        self._place = None

    def meet(
        self, row: '_Row', name: str, role: Role, *, is_text: bool
    ) -> None:
        """Put a space for the last line break, if the next key is more text.

        A click can move the cursor away from the line break, and no space
        follows then. Every key but a tab drops the line break: the text after
        a tab of a paste still comes to the same row. In a field with several
        lines, a line break never waits.

        Parameters
        ----------
        row : _Row
            The row that got the key.
        name : str
            The name of the key, or the one that stands for a paste.
        role : Role
            What the form does with the key.
        is_text : bool
            Whether a field puts the key or the paste in its text.
        """
        here = (row, row.selection)
        if is_text and self._place == here and not row.has_lines:
            row.put(' ')
        if name != 'tab':
            is_break = role is Role.BREAK and self.is_possible
            self._place = here if is_break else None


class _Row(Protocol):
    """A row of a form, with the field of a text."""

    @property
    def selection(self) -> object:
        """The place of the cursor, and of the other end of what is selected."""

    @property
    def has_lines(self) -> bool:
        """Whether an Enter starts a line in the field."""

    def put(self, text: str) -> None:
        """Put `text` at the cursor, in place of what is selected."""
