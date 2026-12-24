"""The list files that btodo generates from the journal (ADR 0009)."""

from ..lists import TodoList, TodoSource
from ..replay import SourceReplay
from .replacement import Replacement

__all__ = ['ListFiles', 'Replacement', 'SourceReplay']


class ListFiles:
    """The list files of a source, beside the lists that its journal gives."""

    def __init__(self, source: TodoSource) -> None:
        self._source = source

    def refuse_edits(self) -> None:
        """Refuse a file that btodo can read, and that has another text."""
        raise NotImplementedError

    def generate(self) -> None:
        """Write each list file that differs from the journal."""
        raise NotImplementedError

    @property
    def _outdated(self) -> list[TodoList]:
        """Each list whose file does not hold its text."""
        raise NotImplementedError
