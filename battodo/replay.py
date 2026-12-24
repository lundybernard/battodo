"""Compare the list files of a source with the lists that its journal gives."""

from functools import cached_property
from itertools import zip_longest
from pathlib import Path

from .list_text import ListText
from .lists import TodoList, TodoSource
from .projection import ListState


class SourceReplay:
    """The lists of a journal beside the list files of its source."""

    def __init__(self, source: TodoSource) -> None:
        self._source = source

    @property
    def warnings(self) -> list[str]:
        """One line for each list or list file that btodo does not read.

        Where the journal holds no import, btodo reads the files.
        """
        if not self._source.imported:
            return []
        return [*self._skipped, *self._differences, *self._unknown]

    @property
    def _skipped(self) -> list[str]:
        """The warning on each list whose name no list file can have."""
        return [
            f'warning: the journal holds a list named {name!r}, and no list '
            'file can have that name; btodo skips the list'
            for name in self._source.skipped_names
        ]

    @property
    def _differences(self) -> list[str]:
        """The warning on each list whose file has another text."""
        return [
            f'warning: {replay.difference}; btodo reads the journal'
            for replay in self._replays
                if replay.difference
        ]  # fmt: skip

    @property
    def _replays(self) -> list['ListReplay']:
        """Each list of the journal beside its file, by name."""
        return [
            ListReplay(state, self._files.get(name))
            for name, state in sorted(self._source.states.items())
        ]

    @property
    def _unknown(self) -> list[str]:
        """The warning on each list file that the journal does not know.

        A file that btodo cannot read counts, because it can be a list.
        """
        return [
            f'warning: {name}.md is not in the journal; btodo does not read it'
            for name, todo in self._files.items()
                if name not in self._source.states
                and (todo is None or todo.document.open_headings)
        ]  # fmt: skip

    @cached_property
    def _files(self) -> dict[str, TodoList | None]:
        """Each file that can be a list by its name, by that name.

        None for a file that btodo cannot read. Cached: one read of each
        file answers every property.
        """
        return {path.stem: _read(path) for path in self._source.paths}

    @property
    def edits(self) -> list[str]:
        """Where each file that btodo can read differs, by list name."""
        return [replay.edit for replay in self._replays if replay.edit]

    @property
    def outdated(self) -> list[str]:
        """The name of each list whose file does not hold its text."""
        return [replay.name for replay in self._replays if replay.difference]


class ListReplay:
    """One list of the journal beside its file.

    `todo` is None where btodo cannot read a file for the list.
    """

    def __init__(self, state: ListState, todo: TodoList | None) -> None:
        self._state = state
        self._todo = todo

    @property
    def name(self) -> str:
        """The name of the list."""
        return self._state.name

    @property
    def difference(self) -> str | None:
        """How the file differs from the journal, or None."""
        if self._todo is None:
            return (
                f'{self._file}: no file that btodo can read, '
                'but the journal has the list'
            )
        return self.edit

    @property
    def edit(self) -> str | None:
        """Where a file that btodo can read first differs, or None.

        The text names the file. It quotes the line of the file, then the
        line of the journal.
        """
        if self._todo is None:
            return None
        pairs = zip_longest(self._todo.text.split('\n'), self._journal_lines)
        for number, (found, expected) in enumerate(pairs, start=1):
            if found != expected:
                return (
                    f'{self._file}:{number}: {_quoted(found)}, '
                    f'but the journal has {_quoted(expected)}'
                )
        return None

    @property
    def _file(self) -> str:
        """The quoted name of the file. The journal gives any name."""
        return repr(f'{self.name}.md')

    @property
    def _journal_lines(self) -> list[str]:
        """The lines that the journal gives."""
        return ListText(self._state).text.split('\n')


def _quoted(line: str | None) -> str:
    """The line as a message shows it. None is a line that is not there."""
    return 'no line' if line is None else repr(line)


def _read(path: Path) -> TodoList | None:
    """The list file, or None where btodo cannot read it."""
    try:
        return TodoList(path, path.read_text(encoding='utf-8'))
    except (OSError, UnicodeDecodeError):
        return None
