"""The list files that btodo generates from the journal (ADR 0009)."""

from ..lists import TodoList, TodoSource
from ..refusal import RefusalError
from ..replay import SourceReplay
from .replacement import Replacement


class ListFiles:
    """The list files of a source, beside the lists that its journal gives."""

    def __init__(self, source: TodoSource) -> None:
        self._source = source

    def refuse_edits(self) -> None:
        """Refuse a file that btodo can read, and that has another text.

        Every list counts, because `generate` writes every list. A file
        that is missing or unreadable holds no edit to lose.

        Raises
        ------
        RefusalError
            The error names the first such file, and its first different
            line.
        """
        edits = SourceReplay(self._source).edits
        if edits:
            raise RefusalError(
                f'{edits[0]}: undo the edit, or remove the file, then look '
                'at the task: repeat the change only if the journal lacks '
                'the change'
            )

    def generate(self) -> tuple[str, ...]:
        """Write each list file that differs from the journal.

        A file that btodo cannot write is a warning and no error, because
        the journal holds the change.

        Returns
        -------
        tuple[str, ...]
            A warning of one line for each file that failed.
        """
        warnings = []
        for todo in self._outdated:
            try:
                Replacement(todo.path, todo.text).write()
            except (OSError, ValueError) as error:
                warnings.append(
                    f'warning: {error}; the journal holds the change: '
                    'do not repeat the change'
                )
        return tuple(warnings)

    @property
    def _outdated(self) -> list[TodoList]:
        """Each list whose file does not hold its text, by file path.

        The other files stay as they are, so file sync sees no change.
        """
        names = SourceReplay(self._source).outdated
        return [todo for todo in self._source.lists if todo.name in names]
