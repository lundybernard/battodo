"""A key and a paste for the unit tests, which run without Textual.

Not named `*_test.py`, so the discovery pattern imports it without
collecting it.
"""

from dataclasses import dataclass


@dataclass(eq=False, frozen=True)
class TypedKey:
    """A key press. A key without a character types nothing.

    Two equal keys are two keys, as those of Textual are.
    """

    key: str
    character: str | None = None
    time: float = 8.0

    @property
    def is_printable(self) -> bool:
        """Whether a field puts the character in its text."""
        return self.character is not None and self.character.isprintable()


@dataclass(eq=False, frozen=True)
class Pasted:
    """A marked paste."""

    text: str
    time: float = 8.0
