"""The day that a caller supplies for a change or a note."""

from datetime import date

from ..parser import parse_date
from ..refusal import RefusalError


class SuppliedDay:
    """A day that a caller supplies, read before any write.

    `name` is what a refusal calls the day.
    """

    def __init__(self, name: str, text: str | None) -> None:
        self._name = name
        self._raw_text = text

    @property
    def checked(self) -> date | None:
        """The day as read, or None where none is supplied.

        Raises
        ------
        RefusalError
            The text is not an ISO date.
        """
        if self._raw_text is None:
            return None
        if self._parsed is None:
            raise RefusalError(
                f'{self._name} must be an ISO date, not {self._raw_text!r}',
                field='date',
            )
        return self._parsed

    @property
    def _parsed(self) -> date | None:
        """The text as the parser reads it, or None if it does not."""
        return parse_date(self._raw_text)
