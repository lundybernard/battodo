#!/usr/bin/env python
"""Import each list of a source directory into its journal, one time.

Usage: scripts/import_lists.py <source> [--write --backup <dir>]

The run prints the change of each list and writes nothing without
`--write`. A task with no id gets one. A blank line between two tasks goes,
and so does the line `<!-- Add items here ... -->`. The script refuses a
list that the journal then cannot rebuild byte for byte.

The script holds the lock of the source until it ends. A btodo command that
writes waits for the lock, and it refuses only when the wait ends first. An
editor or a sync tool takes no lock: change no list with one until the script
ends, because the change can be lost with no message.

A run that stops during the write leaves each list file whole. Run again with
a new backup directory. If the stop cut a line of the journal, that run
refuses the journal: restore the backup, then run again.
"""

import re
import sys
from argparse import ArgumentParser, Namespace
from datetime import UTC, datetime
from difflib import unified_diff
from functools import cached_property
from hashlib import sha256
from itertools import count, pairwise
from pathlib import Path
from shutil import copytree
from typing import Any

from battodo.journal import ID_ALPHABET, ID_LENGTH, Journal
from battodo.list_text import ListText
from battodo.lists import TodoList, TodoSource
from battodo.lock import LockedError, SourceLock
from battodo.mutate.replacement import Replacement
from battodo.parser import Ancestry, TaskNode, TodoDocument
from battodo.projection import IMPORTED_EVENT, ListState, Projection

ACTOR = 'import'
# The whole line is one comment: no `-->` stands before the last one.
HINT_RE = re.compile(r'<!-- Add items here((?!-->).)*-->')
# `Revision` reads these three. The letters are those of `_kind`: a gap runs
# from the end of a task and its description to the next task.
GAP_RE = re.compile(r'T(?:[DBH]*D)?([BH]*)(?=T)')
NEW_ID_RE = re.compile(r' \[ID:[0-9a-z]{6}\]')
HINT_START = '<!-- Add items here'
# One line of a list file, after its number in the file.
NumberedLine = tuple[int, str]


def main() -> None:
    """Show the change of each list, and write it with `--write`."""
    args = _arguments()
    try:
        # A dry run takes the lock too: in the middle of another write, the
        # lists and the journal do not agree.
        with SourceLock(args.source):
            _run(args)
    except LockedError as error:
        sys.exit(str(error))


def _arguments() -> Namespace:
    """The arguments of the command line."""
    parser = ArgumentParser(description='Import each list into the journal.')
    parser.add_argument('source', type=Path, help='the source directory')
    parser.add_argument(
        '--write',
        action='store_true',
        help='write the lists and the journal; the default is a dry run',
    )
    parser.add_argument(
        '--backup',
        type=Path,
        metavar='DIR',
        help='a new directory for a copy of the source; --write needs it',
    )
    args = parser.parse_args()
    if not args.source.is_dir():
        parser.error(f'{args.source} is not a directory')
    if args.write and not args.backup:
        parser.error('--write needs --backup')
    if args.backup and args.backup.exists():
        parser.error(f'{args.backup} exists')
    if args.backup and args.source.resolve() in args.backup.resolve().parents:
        parser.error(f'{args.backup} is in the source directory')
    return args


def _run(args: Namespace) -> None:
    """Check the source, show each change, and write it with `--write`."""
    source = SourceImport(args.source)
    try:
        source.check()
        if args.write and source.imports:
            source.back_up(args.backup)
    except ValueError as error:
        sys.exit(f'refused, no list or journal is written: {error}')
    for one in source.imports:
        print(one.change)
    if not source.imports:
        print('nothing to import')
    elif not args.write:
        print('dry run: nothing is written')
    else:
        # Flushed, so that the lines show even if the process ends at once.
        print(
            f'writing {len(source.imports)} lists; '
            'if the run stops, run again with a new backup directory\n'
            'if that run refuses the journal, '
            f'restore the backup {args.backup} first',
            flush=True,
        )
        source.write()
        _check_written(args)
        print(
            f'imported {len(source.imports)} lists; '
            f'the backup is {args.backup}'
        )


def _check_written(args: Namespace) -> None:
    """Stop unless the journal gives each list, read from the disk again."""
    try:
        SourceImport(args.source).check_complete()
    except ValueError as error:
        sys.exit(
            f'the import is not complete: {error}\n'
            f'restore the backup {args.backup}, '
            'then run again with a new backup directory'
        )


class SourceImport:
    """The import of each list of a source that its journal does not hold."""

    def __init__(self, directory: Path) -> None:
        self._source = TodoSource(directory)

    def check(self) -> None:
        """Refuse a source that the journal cannot take over.

        Raises
        ------
        ValueError
            The journal has a line that holds no record, a file is not
            UTF-8 or holds a carriage return, two tasks have one id, an
            import fails its `check`, a list that the journal holds
            changed outside the journal or has no file, or a path of btodo
            in the source is a symbolic link.
        """
        self._source.refuse_links()
        if self._journal.unreadable:
            raise ValueError(
                '.journal/log.jsonl: lines that hold no record: '
                f'{self._journal.unreadable}'
            )
        self._check_files()
        self._check_ids()
        self._check_held()
        for one in self.imports:
            one.check(self._replayed[one.name])

    @property
    def _journal(self) -> Journal:
        """The journal of the source, as it was read."""
        return self._source.journal

    def _check_files(self) -> None:
        """Refuse a list file that differs from the text that was read.

        The text that was read has no carriage return. The source reads
        each file that can be a list by its name, so each one must be UTF-8.
        """
        for path in self._source.unlinked_paths:
            _file_text(path)
        for todo in self._source.file_lists:
            _check_lines(
                _numbered(todo),
                _file_text(todo.path),
                todo.path.name,
                'the file holds another line than',
            )

    def _check_ids(self) -> None:
        """Refuse an id that stands on two tasks."""
        places: dict[str, str] = {}
        for place, task_id in self._ids:
            if task_id in places:
                raise ValueError(
                    f'{place}: the id {task_id} is also at {places[task_id]}'
                )
            places[task_id] = place

    @property
    def _ids(self) -> list[tuple[str, str]]:
        """The place and the id of each task that has one."""
        return [
            (f'{todo.path.name}:{node.raw_index + 1}', node.task_id)
            for todo in self._source.file_lists
            for node in _nodes(todo.document)
                if node.task_id
        ]  # fmt: skip

    def _check_held(self) -> None:
        """Refuse a list whose file differs from the journal that holds it."""
        for name in self._lost:
            raise ValueError(
                f'the journal holds the list {name!r}, but it has no list file'
            )
        for todo in self._source.file_lists:
            if todo.name in self._held:
                _check_lines(
                    _numbered(todo),
                    self._replayed[todo.name],
                    todo.path.name,
                    'the journal gives another line than',
                )

    @property
    def _lost(self) -> list[str]:
        """The name of each list that the journal holds and no file does."""
        return sorted(self._held.keys() - self._names)

    @property
    def _names(self) -> set[str]:
        """The name of each list that has a file."""
        return {todo.name for todo in self._source.file_lists}

    @cached_property
    def imports(self) -> list['ListImport']:
        """The import of each list that the journal does not hold.

        Cached: each read replays the journal.
        """
        return [
            ListImport(todo, self._new_ids[todo.name])
            for todo in self._new_lists
        ]

    @property
    def _new_lists(self) -> list[TodoList]:
        """Each list that the journal does not hold."""
        return [
            todo
            for todo in self._source.file_lists
                if todo.name not in self._held
        ]  # fmt: skip

    @cached_property
    def _held(self) -> dict[str, ListState]:
        """Each list that the journal holds, by name.

        Cached: each read replays the journal.
        """
        return Projection(self._journal.events).lists

    @cached_property
    def _new_ids(self) -> dict[str, dict[int, str]]:
        """The id for each task without one, by its list and its line index.

        No two are the same, and none is in the lists or in the journal.
        Cached: one pass over all the lists answers for each list.
        """
        taken = self._taken
        new_ids: dict[str, dict[int, str]] = {}
        for todo in self._new_lists:
            new_ids[todo.name] = {}
            for tasks in todo.document.ancestries:
                if tasks[-1].task_id:
                    continue
                key = f'{todo.name}\n{Ancestry(tasks).path}'
                new_id = _stable_id(key, taken)
                taken.add(new_id)
                new_ids[todo.name][tasks[-1].raw_index] = new_id
        return new_ids

    @property
    def _taken(self) -> set[str]:
        """Each id that a list or the journal holds."""
        return self._journal.task_ids.union(
            task_id for _, task_id in self._ids
        )

    @cached_property
    def _replayed(self) -> dict[str, str]:
        """The text of each list that the journal gives after the import.

        Cached: each read replays the journal.
        """
        return {
            name: ListText(state).text
            for name, state in self._projection.lists.items()
        }

    @property
    def _projection(self) -> Projection:
        """The state that the journal gives after the import."""
        return Projection([*self._journal.events, *self._records])

    @property
    def _records(self) -> list[dict[str, Any]]:
        """The record of each import, later than each event of the journal."""
        return [
            self._journal.next_event(
                IMPORTED_EVENT,
                one.stream_id,
                one.payload,
                actor=ACTOR,
                source_file=one.file_name,
                occurred_at=None,
                recorded_at=datetime.now(UTC).isoformat(),
            )
            for one in self.imports
        ]

    def back_up(self, directory: Path) -> None:
        """Copy the source to `directory`, a new one.

        Raises
        ------
        ValueError
            A list changed since it was read.
        """
        # A copy through a link fails where the link has no target.
        copytree(self._source.path, directory, symlinks=True)
        self._check_files()

    def write(self) -> None:
        """Write each list, then append the record of each.

        After a stop between two writes, a later run finds a written list
        with no record, and imports it as it stands.
        """
        for one in self.imports:
            one.write()
        journal = Journal(self._source.path)
        for one in self.imports:
            journal.append(
                IMPORTED_EVENT,
                one.stream_id,
                one.payload,
                actor=ACTOR,
                source_file=one.file_name,
            )

    def check_complete(self) -> None:
        """Refuse a source that the journal does not hold in full.

        Raises
        ------
        ValueError
            The source fails `check`, or the journal does not hold a list.
        """
        self.check()
        if self.imports:
            raise ValueError(
                f'the journal does not hold {self.imports[0].file_name}'
            )


def _file_text(path: Path) -> str:
    """The text of the file, with each carriage return.

    A byte that is not UTF-8 raises a `ValueError` that names its line.
    """
    try:
        return path.read_bytes().decode()
    except UnicodeDecodeError as error:
        line = error.object.count(b'\n', 0, error.start) + 1
        raise ValueError(
            f'{path.name}:{line}: the line is not UTF-8'
        ) from error


def _check_lines(
    lines: list[NumberedLine], found: str, file_name: str, reason: str
) -> None:
    """Refuse the first of `lines` that `found` does not hold in its place."""
    # None stands for the end, so that a missing or a further line differs.
    end = (lines[-1][0] + 1, None)
    for (number, line), other in zip(
        [*lines, end], [*found.split('\n'), None]
    ):
        if line != other:
            raise ValueError(f'{file_name}:{number}: {reason}: {line!r}')


def _numbered(todo: TodoList) -> list[NumberedLine]:
    """Each line of the list as it was read, after its number."""
    return list(enumerate(todo.document.lines, start=1))


def _nodes(document: TodoDocument) -> list[TaskNode]:
    """Each task of the list at any depth, in file order."""
    return [tasks[-1] for tasks in document.ancestries]


def _stable_id(key: str, taken: set[str]) -> str:
    """An id that is not in `taken`: the same one in each run for one key."""
    return next(
        found
        for found in (_digest_id(f'{key}\n{number}') for number in count())
            if found not in taken
    )  # fmt: skip


def _digest_id(key: str) -> str:
    """The id that the digest of the key spells."""
    digest = sha256(key.encode()).digest()
    return ''.join(
        ID_ALPHABET[byte % len(ID_ALPHABET)] for byte in digest[:ID_LENGTH]
    )


class ListImport:
    """The import of one list: its new text, and its record in the journal.

    An edit of the old lines gives the text, and the record comes from the
    text. The replay proves that the record gives the new text. `Revision`
    proves that the new text keeps each old line, apart from the three
    changes that it allows. `change` gives a summary and each changed line.
    """

    def __init__(self, todo: TodoList, new_ids: dict[int, str]) -> None:
        self._todo = todo
        self._new_ids = new_ids

    @property
    def name(self) -> str:
        """The name of the list."""
        return self._todo.name

    def check(self, replayed: str) -> None:
        """Refuse a list that `replayed`, the text of the replay, changes.

        Raises
        ------
        ValueError
            The list has a second open section, the new text does not keep
            an old line, the replay gives another text, or a line stands
            after the last task.
        """
        for index in self._todo.document.open_headings[1:]:
            raise ValueError(
                f'{self.file_name}:{index + 1}: a second ## Open heading'
            )
        # The replay goes first, because it names the line to edit by hand.
        _check_lines(
            self._lines,
            replayed,
            self.file_name,
            'the journal cannot rebuild the line',
        )
        self._revision.check()
        self._check_tail()

    @property
    def _revision(self) -> 'Revision':
        """The lines of the file, and those of the new text."""
        return Revision(
            self.file_name, self._todo.document.lines, self._text.split('\n')
        )

    def _check_tail(self) -> None:
        """Refuse a line with text between the last task and the next section.

        An add puts a new task below such a line, and the journal puts
        it above.
        """
        for number, line in self._lines[self._last : self._document.open_end]:
            if line.strip():
                raise ValueError(
                    f'{self.file_name}:{number}: '
                    f'a line after the last task: {line!r}'
                )

    @property
    def file_name(self) -> str:
        """The name of the list file."""
        return self._todo.path.name

    @property
    def _lines(self) -> list[NumberedLine]:
        """Each line of the new text, after its number in the file."""
        return [(index + 1, self._line(index)) for index in self._kept]

    @property
    def _kept(self) -> list[int]:
        """The index of each line that stays."""
        return sorted(set(self._indices) - self._gone)

    @property
    def _indices(self) -> range:
        """The index of each line of the file."""
        return range(len(self._todo.document.lines))

    @property
    def _gone(self) -> set[int]:
        """The index of each line that goes: a hint, or a blank line."""
        return self._hints | self._blanks

    @property
    def _hints(self) -> set[int]:
        """The index of each line that says where to add a task."""
        return {
            index
            for index, line in enumerate(self._todo.document.lines)
                if HINT_RE.fullmatch(line)
        }  # fmt: skip

    @property
    def _blanks(self) -> set[int]:
        """The index of each blank line between two tasks.

        A blank line in a description is not between two tasks.
        """
        return {
            index
            for above, below in pairwise(_nodes(self._todo.document))
            for index in range(_end(above), below.raw_index)
                if not self._todo.document.lines[index].strip()
        }  # fmt: skip

    def _line(self, index: int) -> str:
        """The line at `index`, with the new id of its task, if any."""
        line = self._todo.document.lines[index]
        if index in self._new_ids:
            return f'{line} [ID:{self._new_ids[index]}]'
        return line

    @property
    def stream_id(self) -> str:
        """The stream of the list in the journal."""
        return f'list/{_stable_id(self.name, set())}'

    @property
    def payload(self) -> dict[str, Any]:
        """The full state of the list, read from its new text."""
        return {
            'snapshot': {
                'name': self.name,
                'header': self._document.lines[: self._first],
                'footer': self._document.lines[self._last :],
                'children': [task.snapshot for task in self._document.tasks],
            }
        }

    @property
    def _document(self) -> TodoDocument:
        """The new text, parsed."""
        return TodoDocument(self._text)

    @property
    def _text(self) -> str:
        """The new text of the list."""
        return '\n'.join(line for _, line in self._lines)

    @property
    def _first(self) -> int:
        """The index of the first task line, or where a first task goes."""
        return min(self._owned, default=self._document.open_end)

    @property
    def _last(self) -> int:
        """The index after the last line of the last task."""
        return max(self._owned, default=self._document.open_end - 1) + 1

    @property
    def _owned(self) -> set[int]:
        """The index of each line that a task owns."""
        return set().union(*(task.block for task in self._document.tasks))

    def write(self) -> None:
        """Write the new text to the file of the list, if it is a change."""
        if self._text != self._todo.text:
            Replacement(self._todo.path, self._text).write()

    @property
    def change(self) -> str:
        """The number of new ids and lost lines, then each changed line."""
        return '\n'.join([self._summary, *self._diff])

    @property
    def _summary(self) -> str:
        """The number of new ids and of lines that go."""
        return (
            f'{self.file_name}: {len(self._new_ids)} new ids, '
            f'{len(self._gone)} lines go'
        )

    @property
    def _diff(self) -> list[str]:
        """Each changed line, below the header of its place."""
        return list(
            unified_diff(
                self._todo.document.lines,
                self._document.lines,
                self.file_name,
                self.file_name,
                n=0,
                lineterm='',
            )
        )


class Revision:
    """The old lines of a list file, and the new ones.

    It decides by rules of its own what may change, and it uses none of the
    edit in `ListImport`. One mistake then cannot sit in both.
    """

    def __init__(self, file_name: str, old: list[str], new: list[str]) -> None:
        self._file_name = file_name
        self._old = old
        self._new = new

    def check(self) -> None:
        """Refuse new lines that do not keep each old line in its order.

        A task line may gain an id at its end. A hint may go, and so may a
        blank line between two tasks.

        Raises
        ------
        ValueError
            There is another difference.
        """
        rest = self._new
        for index, line in enumerate(self._old):
            if rest and _keeps(line, rest[0]):
                rest = rest[1:]
            elif index not in self._may_go:
                raise self._refusal(index, line)
        if rest:
            raise self._refusal(len(self._old), None)

    @property
    def _may_go(self) -> set[int]:
        """The index of each old line that the new text may lose."""
        return self._hint_lines | self._gap_lines

    @property
    def _hint_lines(self) -> set[int]:
        """The index of each hint."""
        return {index for index, kind in enumerate(self._kinds) if kind == 'H'}

    @property
    def _gap_lines(self) -> set[int]:
        """The index of each blank line or hint between two tasks."""
        return {
            index
            for gap in GAP_RE.finditer(self._kinds)
            for index in range(*gap.span(1))
        }  # fmt: skip

    @property
    def _kinds(self) -> str:
        """The letter of each old line, so that an index names its line."""
        return ''.join(_kind(line) for line in self._old)

    def _refusal(self, index: int, line: str | None) -> ValueError:
        """The refusal at the old line, or None at the end of the lines."""
        return ValueError(
            f'{self._file_name}:{index + 1}: '
            f'the new text has another line than: {line!r}'
        )


def _end(node: TaskNode) -> int:
    """The index after the task line and its description."""
    return max([node.raw_index, *node.note_indices]) + 1


def _keeps(old: str, new: str) -> bool:
    """Whether the new line is the old one, or a task that gains an id."""
    if old == new:
        return True
    gains = _kind(old) == 'T' and new.startswith(old)
    added = new.removeprefix(old)
    return gains and bool(NEW_ID_RE.fullmatch(added))


def _kind(line: str) -> str:
    """The letter for a line: task, blank, hint, or description.

    Other text is an X.
    """
    if line.lstrip().startswith(('- [ ]', '- [x]', '- [X]')):
        return 'T'
    if not line or line.isspace():
        return 'B'
    if line.startswith(HINT_START) and line.find('-->') == len(line) - 3:
        return 'H'
    return 'D' if line[0].isspace() else 'X'


if __name__ == '__main__':
    main()
