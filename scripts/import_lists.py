#!/usr/bin/env python
"""Import each list of a source directory into its journal, one time.

Usage: scripts/import_lists.py <source>

The run prints the change of each list and writes nothing. A task with no
id gets one. A blank line between two tasks goes, and so does the line
`<!-- Add items here ... -->`. The script refuses a list that the journal
then cannot rebuild byte for byte.
"""

from battodo.lists import TodoList


def main() -> None:
    """Show the change of each list that the journal does not hold."""
    raise NotImplementedError


class ListImport:
    """The import of one list: its new text, and its record in the journal."""

    def __init__(self, todo: TodoList, new_ids: dict[int, str]) -> None:
        self._todo = todo
        self._new_ids = new_ids

    def check(self, replayed: str) -> None:
        """Refuse a list that the import cannot take over."""
        raise NotImplementedError


class Revision:
    """The old lines of a list file, and the new ones."""

    def __init__(self, file_name: str, old: list[str], new: list[str]) -> None:
        self._file_name = file_name
        self._old = old
        self._new = new

    def check(self) -> None:
        """Refuse new lines that do not keep each old line."""
        raise NotImplementedError


if __name__ == '__main__':
    main()
