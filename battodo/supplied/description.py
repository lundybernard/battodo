"""A supplied description, read line by line."""

from ..parser import CHECKBOX_RE
from ..refusal import RefusalError


class SuppliedDescription:
    """A description a caller supplies to a write, read before any write.

    Each line of the text is one description line. An empty text holds
    no line, so an update that supplies one clears the description.
    """

    def __init__(self, text: str) -> None:
        self._raw_text = text

    @property
    def lines(self) -> list[str]:
        """The description lines, each stripped of its indent.

        Raises
        ------
        RefusalError
            A line is blank, reads as a task line, a heading or a
            comment, or holds a carriage return. The parser reads such
            a line back as something other than a description line.
        """
        if not self._raw_text:
            return []
        return [
            DescriptionLine(line).text for line in self._raw_text.split('\n')
        ]


class DescriptionLine:
    """One line of a supplied description.

    `_raw_text` holds the line as the caller gave it.
    """

    def __init__(self, text: str) -> None:
        self._raw_text = text

    @property
    def text(self) -> str:
        """The line, stripped of its indent.

        Raises
        ------
        RefusalError
            The line has a refusal. The message names the line as the
            caller gave it.
        """
        if self._refusal is not None:
            raise RefusalError(
                f'description line {self._raw_text!r} {self._refusal}',
                field='description',
            )
        return self._stripped

    @property
    def _refusal(self) -> str | None:
        """Why the parser reads the line back as no description line.

        A blank line, a task line, a heading or a comment, checked in
        that order, then a carriage return. None for a description line.
        The carriage-return check reads the line as given, because the
        strip removes a trailing one.
        """
        if not self._stripped:
            return 'is blank'
        if CHECKBOX_RE.match(self._stripped):
            return 'reads as a task line'
        if self._stripped.startswith('## '):
            return 'reads as a heading'
        if self._stripped.startswith('<!--'):
            return 'reads as a comment'
        if '\r' in self._raw_text:
            return 'holds a carriage return'
        return None

    @property
    def _stripped(self) -> str:
        """The line without its indent and its trailing white space."""
        return self._raw_text.strip()
