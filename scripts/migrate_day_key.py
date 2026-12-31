#!/usr/bin/env python
"""Rename the payload key `completed_on` to `date` in a journal, one time.

Usage: scripts/migrate_day_key.py <source>

The run prints how many records change and writes nothing. A record changes
where its `completed_on` is a plain ISO date and its payload has no `date`.
The run names each other line with the old key, and each line that holds no
record. Those lines stay as they are.

The script holds the lock of the source until it ends.
"""

import sys
from argparse import ArgumentParser, Namespace
from datetime import date
from functools import cached_property
from pathlib import Path
from typing import Any

from battodo.journal import (
    JOURNAL_DIRNAME,
    JOURNAL_FILENAME,
    decode_event,
    encode_event,
)
from battodo.lists import TodoSource
from battodo.lock import LockedError, SourceLock
from battodo.refusal import UninitializedError

OLD_KEY = 'completed_on'
NEW_KEY = 'date'
# The length of a value in a message.
SHOWN = 40


def main() -> None:
    """Show how many records change."""
    args = _arguments()
    try:
        # The dry run locks too, so that it never counts half of a write.
        with SourceLock(args.source):
            _run(args)
    except LockedError as error:
        sys.exit(str(error))


def _arguments() -> Namespace:
    """The arguments of the command line."""
    parser = ArgumentParser(
        description=f'Rename `{OLD_KEY}` to `{NEW_KEY}` in the journal.'
    )
    parser.add_argument('source', type=Path, help='the source directory')
    args = parser.parse_args()
    if not args.source.is_dir():
        parser.error(f'{args.source} is not a directory')
    return args


def _run(args: Namespace) -> None:
    """Check the journal, and show what changes."""
    migration = DayKeyMigration(args.source)
    try:
        migration.check()
    except (OSError, ValueError) as error:
        sys.exit(f'refused, nothing is written: {error}')
    print(migration.summary)
    if migration.count:
        print('dry run: nothing is written')


class DayKeyMigration:
    """The rename of the old key in the journal of a source."""

    def __init__(self, directory: Path) -> None:
        self._source = TodoSource(directory)

    def check(self) -> None:
        """Refuse a source whose journal the migration cannot change.

        Raises
        ------
        ValueError
            A path of btodo in the source is a symbolic link, there is no
            journal, or a line fails its `check`.
        OSError
            The journal cannot be read.
        """
        self._source.refuse_links()
        if not self._source.initialized:
            raise UninitializedError(self._source.path.resolve())
        for line in self._lines:
            line.check()

    @cached_property
    def _lines(self) -> list['JournalLine']:
        """Each line of the journal. Cached: the write changes the file."""
        lines = _lines_of(self._path)
        return [
            JournalLine(number, text)
            for number, text in enumerate(lines, start=1)
        ]

    @property
    def _path(self) -> Path:
        """The journal file."""
        return self._source.journal.path

    @property
    def summary(self) -> str:
        """The report of each line that has one, then the two numbers."""
        return '\n'.join([*self._reports, *self._totals])

    @property
    def _totals(self) -> list[str]:
        """The number of reported lines, if any, and of changed records."""
        if not self._reports:
            return [self._change]
        return [f'{len(self._reports)} lines stay as they are', self._change]

    @property
    def _change(self) -> str:
        """The number of records that change, in words."""
        if not self.count:
            return 'nothing to migrate'
        return f'{self.count} records change: `{OLD_KEY}` becomes `{NEW_KEY}`'

    @property
    def _reports(self) -> list[str]:
        """The report of each line that has one."""
        return [line.report for line in self._lines if line.report]

    @property
    def count(self) -> int:
        """The number of records that change."""
        return sum(line.changes for line in self._lines)


def _lines_of(path: Path) -> list[str]:
    """Each line of the file with its line end, as `Journal` counts them.

    A byte that is not UTF-8 becomes a lone surrogate.
    """
    text = path.read_bytes().decode(errors='surrogateescape')
    return text.splitlines(keepends=True)


class JournalLine:
    """One line of the journal, and what the migration makes of it."""

    def __init__(self, number: int, text: str) -> None:
        self._number = number
        self._raw_text = text

    def check(self) -> None:
        """Refuse a line that changes and has another form than btodo's.

        Raises
        ------
        ValueError
            The record, written again, gives other bytes than the line.
        """
        if self.changes and self._written(self._payload) != self._raw_text:
            raise ValueError(
                f'{self._place}: '
                'the line is not in the form that btodo writes\n'
                'report the line, and do not edit it by hand'
            )

    @property
    def changes(self) -> bool:
        """Whether the migration changes the line."""
        return OLD_KEY in self._payload and self._problem is None

    @property
    def _payload(self) -> dict[str, Any]:
        """The payload of the record. Empty where the line holds none."""
        payload = (self._event or {}).get('payload')
        return payload if isinstance(payload, dict) else {}

    @cached_property
    def _event(self) -> dict[str, Any] | None:
        """The record, or None. Cached: each read parses the line."""
        return decode_event(self._raw_text)

    @property
    def _problem(self) -> str | None:
        """Why the script cannot change the line, or None."""
        if self._event is None and self._raw_text.strip():
            return 'the line holds no record'
        if OLD_KEY not in self._payload:
            return None
        if NEW_KEY in self._payload:
            return f'the payload holds `{NEW_KEY}` too'
        if not _is_plain_date(self._payload[OLD_KEY]):
            return f'`{OLD_KEY}` is no plain date: {self._old_day}'
        return None

    @property
    def _old_day(self) -> str:
        """The value of the old key, for a message."""
        return _shown(self._payload[OLD_KEY])

    def _written(self, payload: dict[str, Any]) -> str:
        """The line as btodo writes it, with `payload` in its record."""
        record = {**(self._event or {}), 'payload': payload}
        return encode_event(record) + self._end

    @property
    def _end(self) -> str:
        """The line end. Empty where the last line has none."""
        return '\n' if self._raw_text.endswith('\n') else ''

    @property
    def _place(self) -> str:
        """The journal file and the number of the line."""
        return f'{JOURNAL_DIRNAME}/{JOURNAL_FILENAME}:{self._number}'

    @property
    def text(self) -> str:
        """The line after the migration."""
        if not self.changes:
            return self._raw_text
        return self._written(
            {
                NEW_KEY if key == OLD_KEY else key: value
                for key, value in self._payload.items()
            }
        )

    @property
    def report(self) -> str | None:
        """Why the line stays as it is, or None where nothing is wrong."""
        if self._problem is None:
            return None
        return f'{self._place}: stays as it is: {self._problem}'


def _is_plain_date(value: Any) -> bool:
    """Whether the value is a text such as `2026-12-22`."""
    try:
        return date.fromisoformat(value).isoformat() == value
    except (TypeError, ValueError):
        return False


def _shown(value: Any) -> str:
    """The value as Python spells it. A long text is cut."""
    text = repr(value)
    return text if len(text) <= SHOWN else f'{text[:SHOWN]}...'


class Revision:
    """The lines of the journal before the migration, and after it."""

    def __init__(self, old: list[str], new: list[str]) -> None:
        self._old = old
        self._new = new

    def check(self) -> None:
        """Refuse a difference other than the new name of the key."""
        raise NotImplementedError


if __name__ == '__main__':
    main()
