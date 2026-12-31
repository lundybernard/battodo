#!/usr/bin/env python
"""Rename the payload key `completed_on` to `date` in a journal, one time.

Usage: scripts/migrate_day_key.py <source> [--write --backup <dir>]

The run prints how many records change and writes nothing without `--write`.
A record changes where its `completed_on` is a plain ISO date and its payload
has no `date`. The run names each other line with the old key, and each line
that holds no record. Those lines stay as they are.

The script holds the lock of the source until it ends. A sync tool takes no
lock: let none change the journal until the script ends, because the change
can be lost with no message.
"""

import sys
from argparse import ArgumentParser, Namespace
from datetime import date
from functools import cached_property
from pathlib import Path
from shutil import copy2, copytree
from typing import Any

from battodo.journal import (
    JOURNAL_DIRNAME,
    JOURNAL_FILENAME,
    decode_event,
    encode_event,
)
from battodo.journal_event import JournalEvent
from battodo.lists import TodoSource
from battodo.lock import LockedError, SourceLock
from battodo.mutate.replacement import Replacement
from battodo.refusal import UninitializedError

OLD_KEY = 'completed_on'
NEW_KEY = 'date'
# The length of a value in a message.
SHOWN = 40
FAILED_FILENAME = f'{JOURNAL_FILENAME}.failed'


def main() -> None:
    """Show how many records change, and change them with `--write`."""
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
    parser.add_argument(
        '--write',
        action='store_true',
        help='write the journal; the default is a dry run',
    )
    parser.add_argument(
        '--backup',
        type=Path,
        metavar='DIR',
        help='a new directory for a copy of the journal; --write needs it',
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
    """Check the journal, show what changes, and write it with `--write`."""
    migration = DayKeyMigration(args.source)
    try:
        migration.check()
        print(migration.summary)
        if not migration.count:
            return
        if not args.write:
            print('dry run: nothing is written')
            return
        migration.back_up(args.backup)
        migration.write()
    except (OSError, ValueError) as error:
        sys.exit(f'refused, nothing is written: {error}')
    _check_written(migration, args.backup)
    print(f'changed {migration.count} records; the backup is {args.backup}')


def _check_written(migration: 'DayKeyMigration', backup: Path) -> None:
    """Put the backup back unless the new journal passes the check."""
    try:
        migration.check_written()
    # After an error of any type, no check has passed the new journal.
    except Exception as error:  # noqa: BLE001
        failed = f'the check after the write failed: {_reason(error)}'
        try:
            kept = migration.keep(backup / FAILED_FILENAME)
            migration.restore(backup)
        except OSError as failure:
            sys.exit(
                f'{failed}\n'
                f'the backup is not back in place: {failure}\n'
                f'keep a copy of {migration.path}, '
                f'then copy {backup / JOURNAL_FILENAME} over it'
            )
        if kept:
            failed += (
                f'\nthe journal that failed is {backup / FAILED_FILENAME}'
            )
        sys.exit(f'{failed}\nthe backup {backup} is back in place')


def _reason(error: Exception) -> str:
    """The text of the error, with its type where the type is unexpected."""
    if isinstance(error, (OSError, ValueError)):
        return str(error)
    return repr(error)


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
            journal, a line fails its `check`, or the new lines fail the
            check of `Revision`.
        OSError
            The journal cannot be read.
        """
        self._source.refuse_links()
        if not self._source.initialized:
            raise UninitializedError(self._source.path.resolve())
        for line in self._lines:
            line.check()
        Revision(self._old, self._new).check()

    @cached_property
    def _lines(self) -> list['JournalLine']:
        """Each line of the journal. Cached: each line parses its text."""
        return [
            JournalLine(number, text)
            for number, text in enumerate(self._old, start=1)
        ]

    @cached_property
    def _old(self) -> list[str]:
        """The text of each line. Cached: the write changes the file."""
        return _lines_of(self.path)

    @property
    def path(self) -> Path:
        """The journal file."""
        return self._source.journal.path

    @property
    def _new(self) -> list[str]:
        """The text of each line after the migration."""
        return [line.text for line in self._lines]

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

    def back_up(self, directory: Path) -> None:
        """Copy the directory of the journal to `directory`, a new one.

        Raises
        ------
        ValueError
            The journal changed since it was read.
        OSError
            The copy fails.
        """
        copytree(self.path.parent, directory, symlinks=True)
        if _lines_of(directory / JOURNAL_FILENAME) != self._old:
            raise ValueError('the journal changed during the run')

    def write(self) -> None:
        """Replace the journal in one step.

        Raises
        ------
        OSError
            The journal cannot be replaced, and stays as it was.
        """
        self._replace(self._new)

    def _replace(self, lines: list[str]) -> None:
        """Put a journal of these lines in the place of the journal."""
        text = ''.join(lines)
        Replacement(self.path, text, errors='surrogateescape').write()

    def check_written(self) -> None:
        """Refuse a journal on the disk that is not the new one.

        Raises
        ------
        ValueError
            The journal is still the old one, or it fails the check of
            `Revision`.
        OSError
            The journal cannot be read.
        """
        written = _lines_of(self.path)
        if written == self._old:
            raise ValueError('the journal is as it was before the write')
        Revision(self._old, written).check()

    def keep(self, path: Path) -> bool:
        """Copy the journal to `path`, before `restore` replaces it.

        Another program can write a record that no other file holds.

        Returns
        -------
        bool
            Whether there was a journal to copy.

        Raises
        ------
        OSError
            `path` exists, or the copy fails.
        """
        try:
            self.path.lstat()
        except FileNotFoundError:
            return False
        # The backup can hold a link of this name, and a copy follows it.
        path.open('x').close()
        copy2(self.path, path)
        return True

    def restore(self, directory: Path) -> None:
        """Put the journal of the backup back.

        Raises
        ------
        OSError
            The backup cannot be read, or the journal cannot be replaced.
        """
        self._replace(_lines_of(directory / JOURNAL_FILENAME))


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
        return _payload(self._event or {})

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
        return _place(self._number)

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


def _place(number: int) -> str:
    """The journal file and the number of a line."""
    return f'{JOURNAL_DIRNAME}/{JOURNAL_FILENAME}:{number}'


def _payload(event: dict[str, Any]) -> dict[str, Any]:
    """The payload of the record. Empty where it is no object."""
    payload = event.get('payload')
    return payload if isinstance(payload, dict) else {}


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
    """The lines of the journal before the migration, and after it.

    It compares by rules of its own, and it uses none of the edit in
    `JournalLine`. One mistake then cannot sit in both.
    """

    def __init__(self, old: list[str], new: list[str]) -> None:
        self._old = old
        self._new = new

    def check(self) -> None:
        """Refuse a difference other than the new name of the key.

        Raises
        ------
        ValueError
            There is another number of lines, or a record has another value
            or gives a reader another day.
        """
        if len(self._old) != len(self._new):
            raise ValueError(
                f'{len(self._old)} lines, and {len(self._new)} after the write'
            )
        for number, (old, new) in enumerate(
            zip(self._old, self._new), start=1
        ):
            if old != new and not _keeps(old, new):
                raise ValueError(
                    f'{_place(number)}: '
                    'the record has another value or another day'
                )


def _keeps(old: str, new: str) -> bool:
    """Whether the new line holds each value and the day of the old one."""
    before, after = decode_event(old), decode_event(new)
    if before is None or after is None:
        return False
    # The migration changes no line without the old key.
    if OLD_KEY not in _payload(before) or _values(before) != _values(after):
        return False
    try:
        return JournalEvent(before).day == JournalEvent(after).day
    except (TypeError, ValueError):
        # A reader fails on such a day.
        return False


def _values(event: dict[str, Any]) -> str:
    """Each value of the record as text, with one name for the two keys."""
    payload = [
        (None if key in (OLD_KEY, NEW_KEY) else key, value)
        for key, value in _payload(event).items()
    ]
    return encode_event({**event, 'payload': payload})


if __name__ == '__main__':
    main()
