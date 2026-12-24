"""What a write changes: list texts, log records and events."""

from collections.abc import Sequence
from json import dumps
from pathlib import Path
from typing import Any, NamedTuple, Protocol

from ..journal import COMPLETED_EVENT, SCRATCHED_EVENT, Journal
from ..parser import SCHEMA_FIELDS

COMPLETED_LOG = 'completed.md'
# Opens the attribute block that ends a completed-log record.
ATTRIBUTES_MARK = '[attrs:'
DONE_STATUS = 'DONE'
SCRATCHED_STATUS = 'SCRATCHED'
# The status of each event the log records. It records no other event.
LOG_STATUSES = {
    COMPLETED_EVENT: DONE_STATUS,
    SCRATCHED_EVENT: SCRATCHED_STATUS,
}
# Whom every journal event names as its actor.
ACTOR = 'agent'


class Changeset:
    """What one write changes in a source: lists, the log, the journal.

    `lists` holds the text of each list the write changes, by its path.
    Each event names `path` as its source file. A write object reads its
    list texts first, so their refusals come first.
    """

    def __init__(
        self,
        lists: dict[Path, str],
        events: list['Event'],
        path: Path,
        source: Path,
    ) -> None:
        self.lists = lists
        self.events = events
        self.path = path
        self.source = source

    @classmethod
    def from_mutation(cls, mutation: 'Mutation') -> 'Changeset':
        """The changes of `mutation`, each read before the first write.

        The list texts are read first, then the events, so a refusal
        stops every read after it.
        """
        return cls(
            mutation.lists,
            mutation.events,
            mutation.path,
            mutation.source,
        )

    def write(self) -> None:
        """Write each list, then the log records, then the events.

        A list that holds its text already is not written, so file sync
        sees no change. A failed write stops every write after it, so the
        journal records no change that the lists do not hold.

        Raises
        ------
        OSError
            A file cannot be read or written. The error of a list write
            names its file.
        UnicodeError
            A text cannot be encoded or decoded. The error names no file.
        """
        # Read before the first write, so an error in one changes no file.
        entries = self._entries
        changed = self._changed
        for path, text in changed.items():
            try:
                path.write_text(text)
            except OSError as error:
                # An error after the file opens, as on a full disk, names
                # no file.
                error.filename = str(path)
                raise
        CompletedLog(self.source).append(entries)
        journal = Journal(self.source)
        for event in self.events:
            journal.append(
                event.type,
                event.stream,
                event.payload,
                actor=ACTOR,
                source_file=self.path.name,
            )

    @property
    def _entries(self) -> list[str]:
        """The completed-log record of each close among the events."""
        return [
            LogEntry(event).text
            for event in self.events
                if event.type in LOG_STATUSES
        ]  # fmt: skip

    @property
    def _changed(self) -> dict[Path, str]:
        """The text of each list whose file does not hold it, in write order."""
        return {
            path: text
            for path, text in self._ordered
                if path.read_text() != text
        }  # fmt: skip

    @property
    def _ordered(self) -> list[tuple[Path, str]]:
        """Each list and its text, in write order: the one at `path` first.

        A task that moves joins the list at `path`. A failure of the second
        write then leaves the task in both lists, never in none.
        """
        return sorted(
            self.lists.items(),
            key=lambda listed: listed[0] != self.path,
        )


class Mutation(Protocol):
    """A write object, as `Changeset` reads it."""

    @property
    def lists(self) -> dict[Path, str]:
        """The text of each list the write changes, by its path."""

    @property
    def events(self) -> list['Event']:
        """The journal events."""

    @property
    def path(self) -> Path:
        """The list each event names as its source file."""

    @property
    def source(self) -> Path:
        """The source directory."""


class CompletedLog:
    """The completed log of a source, which is append-only (SCHEMA.md)."""

    def __init__(self, source: Path) -> None:
        self.source = source

    @property
    def path(self) -> Path:
        """The log file in the source directory."""
        return self.source / COMPLETED_LOG

    @property
    def lead(self) -> str:
        """What precedes a new record: a newline if the log ends mid-line."""
        existing = self.path.read_text() if self.path.exists() else ''
        return '\n' if existing and not existing.endswith('\n') else ''

    def append(self, entries: Sequence[str]) -> None:
        """Append `entries`, one per line.

        No entry leaves the log as it was, absent or not.
        """
        if not entries:
            return
        lead = self.lead
        with self.path.open('a', encoding='utf-8') as handle:
            handle.write(lead + '\n'.join(entries) + '\n')


class Event(NamedTuple):
    """One journal event a write records."""

    type: str
    stream: str
    payload: dict[str, Any]


class LogEntry:
    """One `completed.md` record, read from the event of a close.

    The log therefore renders what the journal records.
    """

    def __init__(self, event: Event) -> None:
        self._event = event

    @property
    def text(self) -> str:
        """The record: the path, the SCHEMA.md fields, the attributes."""
        return ' '.join(
            part
            for part in (self._columns, self._fields, self._attributes)
                if part
        )  # fmt: skip

    @property
    def _columns(self) -> str:
        """The part every record has: day, list, status and path."""
        return (
            f'{self._day} | {self._category} | {self._status} | {self._title}'
        )

    @property
    def _fields(self) -> str:
        """The SCHEMA.md fields of the task, in SCHEMA.md order."""
        return ' '.join(
            f'[{name}:{self._task_fields[name]}]'
            for name in SCHEMA_FIELDS
                if name in self._task_fields
        )  # fmt: skip

    @property
    def _attributes(self) -> str:
        """The attributes of the write as one block, or none without them.

        The block holds a JSON object in ASCII, so a value can hold no
        line break and no character a reader could take for the end.
        """
        attrs = self._event.payload.get('attrs')
        return f'{ATTRIBUTES_MARK}{dumps(attrs)}]' if attrs else ''

    @property
    def _day(self) -> str:
        """The day the record is logged under, in ISO form."""
        return self._event.payload['completed_on']

    @property
    def _category(self) -> str:
        """The list that holds the task, by its name."""
        return self._snapshot['list']

    @property
    def _status(self) -> str:
        """DONE or SCRATCHED."""
        return LOG_STATUSES[self._event.type]

    @property
    def _title(self) -> str:
        """The `Parent > Child` path of the task."""
        return self._event.payload['ancestry']

    @property
    def _task_fields(self) -> dict[str, str]:
        """Every field of the task, in the order of its line."""
        return self._snapshot['fields']

    @property
    def _snapshot(self) -> dict[str, Any]:
        """The task as it was."""
        return self._event.payload['snapshot']
