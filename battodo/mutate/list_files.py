"""The list files that btodo generates from the journal (ADR 0009)."""

import sys

from ..lists import TodoList, TodoSource
from ..replay import SourceReplay
from .replacement import Replacement


class ListFiles:
    """The list files of a source, beside the lists that its journal gives."""

    def __init__(self, source: TodoSource) -> None:
        self._source = source

    def refuse_edits(self) -> None:
        """Refuse a file that btodo can read, and that has another text.

        Every list counts, because `generate` writes every list. A file
        that is missing or unreadable holds no edit to lose. A symbolic
        link to such a file is refused too, because `generate` would
        follow it, and its target can stand outside the source.

        Raises
        ------
        ValueError
            The error names the first such file, and the first different
            line of an edit.
        """
        edits = SourceReplay(self._source).edits
        if edits:
            raise ValueError(
                f'{edits[0]}: undo the edit, or remove the file, then look '
                'at the task: repeat the command only if the journal lacks '
                'the change'
            )
        # No file has an edit here, so btodo can read no outdated file.
        links = self._outdated_links
        if links:
            raise ValueError(
                f'{links[0]!r} is a symbolic link to no file that btodo can '
                'read, and btodo does not write through it: correct or '
                'remove the link'
            )

    @property
    def _outdated_links(self) -> list[str]:
        """The file name of each outdated file that is a symbolic link."""
        return [
            todo.path.name
            for todo in self._outdated
                if todo.path.is_symlink()
        ]  # fmt: skip

    @property
    def _outdated(self) -> list[TodoList]:
        """Each list whose file does not hold its text, by file path.

        The other files stay as they are, so file sync sees no change.
        """
        names = SourceReplay(self._source).outdated
        return [todo for todo in self._source.lists if todo.name in names]

    def generate(self) -> None:
        """Write each list file that differs from the journal.

        A file that btodo cannot write is a warning on stderr and no error,
        because the journal holds the change.
        """
        for todo in self._outdated:
            try:
                Replacement(todo.path, todo.text).write()
            except (OSError, ValueError) as error:
                sys.stderr.write(
                    f'warning: {error}; the journal holds the change: '
                    'do not repeat the command\n'
                )
