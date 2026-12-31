"""A key and a paste for the unit tests, which run without Textual.

Not named `*_test.py`, so the discovery pattern imports it without
collecting it.
"""

from typing import NamedTuple


class TypedKey(NamedTuple):
    """A key press. A key without a character types nothing."""

    key: str
    character: str | None = None
    time: float = 8.0

    @property
    def is_printable(self) -> bool:
        """Whether a field puts the character in its text."""
        return self.character is not None and self.character.isprintable()


class Pasted(NamedTuple):
    """A marked paste."""

    text: str
    time: float = 8.0
