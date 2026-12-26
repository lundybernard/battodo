"""Digest the completed log for a period: today, the week, the month.

`completed.md` is append-only and holds no todo lists, so the list
parser never reaches it. Its records are `DATE | CATEGORY | STATUS |
TITLE` lines, one per completion, and only DONE records reach a digest:
a SCRATCHED record reports an abandonment, not work done.

A record with attributes ends with one `[attrs:{...}]` block, which
holds them as a JSON object of text values. The block starts at the
first `[attrs:` from which the rest of the line reads as such an object
and a `]`. JSON escapes every quote in a value, so no `|`, `=` or comma
in a title or a value moves the block. A line without a block reads as
before; only a title that ends with a block of its own reads otherwise.

A title keeps the `Parent > Child` ancestry the log stores, and loses
its `[FIELD:]` markup. Categories sort in the view's order, so a
category leads in both.

`Digest` decides what one digest holds, and lays nothing out. Each form
of a digest reads it through its attributes.
"""

import re
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from functools import cached_property
from json import loads
from pathlib import Path

from batconf import Configuration

from .completed_log import ATTRIBUTES_MARK, COMPLETED_LOG, DONE_STATUS
from .lists import TodoSource, category_order
from .parser import FIELD_RE, parse_date
from .refusal import RefusalError
from .text_file import read_utf8

# The field separator a completion is written with. The log's name and
# its statuses come from `completed_log`, which a write reads too.
SEPARATOR = ' | '
# date, category, status, title: the fields one record carries. A
# separator inside a title belongs to the title.
RECORD_FIELDS = 4
# Where an attribute block can start.
ATTRIBUTES_MARK_RE = re.compile(re.escape(ATTRIBUTES_MARK))
# How many days a week covers, today included.
WEEK_DAYS = 7
PERIOD_STARTS: dict[str, Callable[[date], date]] = {
    'today': lambda today: today,
    'week': lambda today: today - timedelta(days=WEEK_DAYS - 1),
    'month': lambda today: today.replace(day=1),
}
PERIODS = tuple(PERIOD_STARTS)
DEFAULT_PERIOD = 'week'


class Digest:
    """What one digest holds: one period of one log, by category."""

    def __init__(self, directory: Path, now: datetime, *, period: str) -> None:
        self._directory = directory
        self._now = now
        self.period = period

    @classmethod
    def from_config(
        cls,
        conf: Configuration,
        now: datetime,
        *,
        period: str,
    ) -> 'Digest':
        """Build the digest of `period` from a resolved configuration."""
        source = TodoSource.from_config(conf)
        return cls(source.path, now, period=period)

    @cached_property
    def start(self) -> date:
        """The first day the digest covers.

        Raises
        ------
        RefusalError
            The period has no definition.
        """
        if self.period not in PERIOD_STARTS:
            raise RefusalError(
                f'unknown period {self.period!r}; '
                f'choose one of {", ".join(PERIODS)}',
                field='period',
            )
        return PERIOD_STARTS[self.period](self._today)

    @property
    def _today(self) -> date:
        return self._now.date()

    @property
    def end(self) -> date:
        return self._today

    @cached_property
    def records(self) -> list['Record']:
        """The period's DONE records, oldest first.

        Sorted here rather than trusted from the file: the log is
        appended to as tasks complete, and a hand-edited one is in no
        order at all.
        """
        return sorted(self._logged, key=lambda record: record.day)

    @cached_property
    def _logged(self) -> list['Record']:
        """The period's DONE records, in the order of the log.

        A line feed alone ends a line: a title may hold any other line
        break, as the list it came from does.
        """
        return [
            record
            for line in self._text.split('\n')
                if (record := read_record(line)) is not None
                if self.start <= record.day <= self.end
        ]  # fmt: skip

    @cached_property
    def _text(self) -> str:
        return read_utf8(self._path)

    @cached_property
    def _path(self) -> Path:
        """The log this reads.

        Raises
        ------
        CompletedError
            The log is not there.
        """
        if not self._log.is_file():
            raise CompletedError(
                f'completed log not found: {self._log}', field='source_dir'
            )
        return self._log

    @cached_property
    def _log(self) -> Path:
        """Where the log sits, whether or not it is there."""
        return self._directory.expanduser() / COMPLETED_LOG

    @cached_property
    def groups(self) -> list['Group']:
        """The records by category, in the order a view shows them."""
        return [
            Group(
                name,
                [
                    record
                    for record in self.records
                        if record.category == name
                ],
            )
            for name in self._categories
        ]  # fmt: skip

    @cached_property
    def _categories(self) -> list[str]:
        """The categories of the records, in the view's order."""
        return sorted(
            {record.category for record in self.records},
            key=category_order,
        )


@dataclass(frozen=True)
class Record:
    """One DONE line of the log: when, which list, what, its attributes."""

    day: date
    category: str
    title: str
    attrs: dict[str, str] = field(default_factory=dict)


def read_record(line: str) -> Record | None:
    """One log line as a record, or None where it is not one.

    Comments, blank lines and SCRATCHED records all read as None, as
    does any line the four fields cannot be read from. The log is
    hand-edited, so a line btodo cannot parse is skipped rather than
    raised on.
    """
    parts = line.split(SEPARATOR, RECORD_FIELDS - 1)
    if len(parts) != RECORD_FIELDS:
        return None
    stamp, category, status, rest = (part.strip() for part in parts)
    day = parse_date(stamp)
    if day is None or status != DONE_STATUS:
        return None
    title, attrs = split_attributes(rest)
    return Record(day, category, clean_title(title), attrs)


class CompletedError(RefusalError):
    """The source directory holds no completed log.

    Raised rather than reporting an empty period: pointed at the wrong
    directory, a digest would read as "nothing done". The message
    always carries the resolved path.
    """


class Group:
    """One category's records within a digest."""

    def __init__(self, name: str, records: list[Record]) -> None:
        self.name = name
        self.records = records


def split_attributes(text: str) -> tuple[str, dict[str, str]]:
    """The text before its attribute block, and the attributes in it.

    The block starts at the first mark from which the rest of the text
    reads as attributes. A text without one keeps all of it.
    """
    for found in ATTRIBUTES_MARK_RE.finditer(text):
        attrs = read_attributes(text[found.end() :])
        if attrs is not None:
            return text[: found.start()], attrs
    return text, {}


def clean_title(title: str) -> str:
    """The title as a digest shows it: no fields, no double spaces."""
    text = FIELD_RE.sub('', title)
    return ' '.join(text.split())


def read_attributes(block: str) -> dict[str, str] | None:
    """A JSON object of text values, then `]`, or None where it is not."""
    if not block.endswith(']'):
        return None
    try:
        found = loads(block[:-1])
    except ValueError:
        return None
    if not isinstance(found, dict):
        return None
    if not all(isinstance(value, str) for value in found.values()):
        return None
    return found
