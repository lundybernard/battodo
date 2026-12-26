"""A supplied description, read line by line."""

from ..parser import CHECKBOX_RE
from ..refusal import RefusalError
from .text import control_kind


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
            comment, or holds a control character.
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
        """Why the line is refused, or None for a description line.

        The parser reads a blank line, a task line, a heading, a comment
        or a line with a carriage return back as something else. The
        checks run in that order, then the one for another control
        character. The last two read the line as given, because the
        strip removes a character at an end.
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
        if self._control_kind is not None:
            return f'holds a {self._control_kind}'
        return None

    @property
    def _control_kind(self) -> str | None:
        """The first control character of the line, its indent included."""
        return control_kind(self._raw_text)

    @property
    def _stripped(self) -> str:
        """The line without its indent and its trailing white space."""
        return self._raw_text.strip()
