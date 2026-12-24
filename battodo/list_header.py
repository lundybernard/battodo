"""The title and the parked mark, in the lines of a list outside its tasks."""

_TITLE_START = '# '
# A list that carries this marker anywhere is parked. Mutations reach it,
# and a view never shows it (ADR 0006).
PARKED_MARKER = 'battodo:parked'
# The parked mark, as btodo writes it and takes it out.
PARKED_COMMENT = f'<!-- {PARKED_MARKER} -->'


class ListHeader:
    """The lines before or after the tasks of a list.

    Each result is a new list of lines. The lines given stay as they are.
    """

    def __init__(self, lines: list[str]) -> None:
        self._lines = lines

    @property
    def title(self) -> str | None:
        """The text of the title line, or None without such a line."""
        raise NotImplementedError

    def titled(self, title: str) -> list[str]:
        """The lines with `title` in the title line, or in a new first line."""
        raise NotImplementedError

    @property
    def parked(self) -> list[str]:
        """The lines with the parked mark, which goes below the title."""
        raise NotImplementedError

    @property
    def unparked(self) -> list[str]:
        """The lines without a parked mark."""
        raise NotImplementedError
