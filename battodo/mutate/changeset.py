"""What a write changes: list texts, log records and events."""

from collections.abc import Sequence
from datetime import date
from json import dumps
from pathlib import Path
from typing import Any, NamedTuple, Protocol

from ..journal import COMPLETED_EVENT, SCRATCHED_EVENT, Journal
from ..parser import SCHEMA_FIELDS, Ancestry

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
        entries: list[str],
        events: list['Event'],
        path: Path,
        source: Path,
    ) -> None:
        self.lists = lists
        self.entries = entries
        self.events = events
        self.path = path
        self.source = source

    @classmethod
    def from_mutation(cls, mutation: 'Mutation') -> 'Changeset':
        """The changes of `mutation`, each read before the first write.

        The list texts are read first, then the log records, then the
        events, so a refusal stops every read after it.
        """
        return cls(
            mutation.lists,
            mutation.entries,
            mutation.events,
            mutation.path,
            mutation.source,
        )

    def write(self) -> None:
        """Write each list, then the log records, then the events.

        A list that holds its text already is not written, so file sync
        sees no change.
        """
        for path, text in self.lists.items():
            if path.read_text() != text:
                path.write_text(text)
        CompletedLog(self.source).append(self.entries)
        journal = Journal(self.source)
        for event in self.events:
            journal.append(
                event.type,
                event.stream,
                event.payload,
                actor=ACTOR,
                source_file=self.path.name,
            )


class Mutation(Protocol):
    """A write object, as `Changeset` reads it."""

    @property
    def lists(self) -> dict[Path, str]:
        """The text of each list the write changes, by its path."""

    @property
    def entries(self) -> list[str]:
        """The completed-log records."""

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


class TaskCompletion:
    """One task a completion finishes, as its `TaskCompleted` records it.

    `recurrence_fields` holds the fields that a task the completion
    reschedules gains, and is empty for every other task. `day` is the
    day the completion is for, and `list_name` the stem of the list that
    holds the task. `attrs` holds the attributes of the named task, and None
    for every other task. `scratched` marks the close of a task that is
    not completed.
    """

    def __init__(
        self,
        ancestry: Ancestry,
        recurrence_fields: dict[str, str],
        day: date,
        list_name: str,
        attrs: dict[str, str] | None = None,
        scratched: bool = False,
    ) -> None:
        self.ancestry = ancestry
        self.recurrence_fields = recurrence_fields
        self._day = day
        self.list_name = list_name
        self._attrs = attrs
        self.scratched = scratched

    @property
    def payload(self) -> dict[str, Any]:
        """The delta, the task as it was, its path, its day.

        The named task also carries its attributes.
        """
        node = self.ancestry.node
        payload: dict[str, Any] = {
            'delta': self.delta,
            'snapshot': node.listed_snapshot(self.list_name),
            'ancestry': self.ancestry.path,
        }
        if self._attrs:
            payload['attrs'] = self._attrs
        payload['completed_on'] = self._day.isoformat()
        return payload

    @property
    def delta(self) -> dict[str, list[Any]]:
        """The done or the removal, and each field the task gains.

        A gained field stands against the value it replaces.
        """
        node = self.ancestry.node
        change = 'removed' if self.scratched else 'done'
        delta: dict[str, list[Any]] = {change: [False, True]}
        for name, value in self.recurrence_fields.items():
            delta[name] = [node.fields.get(name), value]
        return delta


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
