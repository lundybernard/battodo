"""What a write changes: list texts, log records and events."""

from json import dumps
from pathlib import Path
from typing import Any, NamedTuple, Protocol

from ..completed_log import (
    ATTRIBUTES_MARK,
    DONE_STATUS,
    SCRATCHED_STATUS,
    CompletedLog,
)
from ..journal import COMPLETED_EVENT, SCRATCHED_EVENT, Journal
from ..parser import SCHEMA_FIELDS
from .replacement import Replacement

# The status of each event the log records. It records no other event.
LOG_STATUSES = {
    COMPLETED_EVENT: DONE_STATUS,
    SCRATCHED_EVENT: SCRATCHED_STATUS,
}
# Whom every journal event names as its actor.
ACTOR = 'agent'


class Changeset:
    """What one write changes in a source: lists, the log, the journal.

    `lists` holds the text of each list the write changes, by its path,
    and `lists_read` the text of each one as the command read it. Each
    event names `path` as its source file. A write object reads its list
    texts first, so their refusals come first.
    """

    def __init__(
        self,
        lists: dict[Path, str],
        events: list['Event'],
        path: Path,
        source: Path,
        lists_read: dict[Path, str],
    ) -> None:
        self.lists = lists
        self.events = events
        self.path = path
        self.source = source
        self.lists_read = lists_read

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
            mutation.lists_read,
        )

    def refuse_changed(self) -> None:
        """Refuse a list whose file holds another text than the one read.

        A list that went away, or that no longer decodes, is refused too.

        Raises
        ------
        ValueError
            A list changed. The error names its file.
        """
        for path, text in self.lists_read.items():
            if _text_of(path) != text:
                raise ValueError(
                    f"'{path}' changed after btodo read it: read the list "
                    'again, then repeat the change'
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
        ValueError
            A list changed since the read, or a text cannot be encoded or
            decoded. The error of a list names its file.
        """
        # Read before the first write, so an error changes no file.
        entries = self._entries
        self.refuse_changed()
        for path, text in self._changed.items():
            Replacement(path, text).write()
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
        """The new text of each list that differs from the text read.

        The lists are in write order.
        """
        return {
            path: text
            for path, text in self._ordered
                if self.lists_read[path] != text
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

    @property
    def lists_read(self) -> dict[Path, str]:
        """The text of each list the write changes, as read, by its path."""


def _text_of(path: Path) -> str | None:
    """The text of the file at `path`, or None where it holds none."""
    try:
        return path.read_text()
    except (FileNotFoundError, UnicodeDecodeError):
        return None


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
