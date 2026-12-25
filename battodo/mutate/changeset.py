"""What a write changes: list texts, log records and events."""

from functools import cached_property
from json import dumps
from pathlib import Path
from typing import Any, Protocol

from ..author import Author
from ..completed_log import (
    ATTRIBUTES_MARK,
    DONE_STATUS,
    SCRATCHED_STATUS,
    CompletedLog,
)
from ..journal import COMPLETED_EVENT, SCRATCHED_EVENT, Event, Journal
from ..lists import TodoSource
from ..parser import SCHEMA_FIELDS
from ..projection import IMPORTED_EVENT
from ..refusal import RefusalError
from .list_files import ListFiles
from .replacement import Replacement

# The status of each event the log records. It records no other event.
LOG_STATUSES = {
    COMPLETED_EVENT: DONE_STATUS,
    SCRATCHED_EVENT: SCRATCHED_STATUS,
}


class Changeset:
    """What one write changes in a source: lists, the log, the journal.

    `lists` holds the text of each list the write changes, by its path,
    and `lists_read` the text of each one as the command read it. The
    source file of an event is `path`, unless the event names one. A write
    object reads its list texts first, so their refusals come first.
    """

    def __init__(
        self,
        lists: dict[Path, str],
        events: list[Event],
        path: Path,
        source: Path,
        lists_read: dict[Path, str],
    ) -> None:
        self._lists = lists
        self._events = events
        self._path = path
        self._source = source
        self._lists_read = lists_read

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

        Without an import, a list that went away, or that no longer decodes,
        is refused too. After an import, `ListFiles.refuse_edits` decides.
        A link that took the place of a file since the read is refused first.

        Raises
        ------
        RefusalError
            A list changed, or a path of btodo is a link. The error names
            the file.
        """
        TodoSource(self._source).refuse_links()
        if self._imported:
            self._list_files.refuse_edits()
            return
        for path, text in self._lists_read.items():
            if _text_of(path) != text:
                raise RefusalError(
                    f"'{path}' changed after btodo read it: read the list "
                    'again, then repeat the change'
                )

    def write(self, author: Author) -> tuple[str, ...]:
        """Write the events, then the log records, then each list.

        A list that holds its text already is not written, so file sync
        sees no change. A failed write takes the events and the records
        out again, so the journal records no change that the lists do not
        hold. After an import, the journal gives the lists: a list file
        that fails is a warning, and the events and the records stay.

        Parameters
        ----------
        author : Author
            Whom each event names.

        Returns
        -------
        tuple[str, ...]
            The warnings of the list files that failed after an import.

        Raises
        ------
        OSError
            A file cannot be read, written or synced. The error of a write
            names its file.
        RefusalError
            A list changed since the read, or a text cannot be encoded or
            decoded. The error of a list names its file.
        """
        # Read before the first write, so an error changes no file.
        entries = self._entries
        self.refuse_changed()
        self._refuse_unencodable()
        with (
            Journal(self._source).extended(
                self._events,
                actor=author.actor,
                source_file=self._path.name,
                front_end=author.front_end,
            ),
            CompletedLog(self._source).appended(entries),
        ):
            if not self._imported:
                self._write_lists()
        # Outside the block: an interrupt here must not take back an event
        # that a list file shows.
        if self._imported:
            return self._list_files.generate()
        return ()

    @cached_property
    def _imported(self) -> bool:
        """Whether the journal gives the lists of the source after the write.

        The first list of a source brings the first import. Cached: a write
        reads the journal file once for the answer.
        """
        return TodoSource(self._source).imported or any(
            event.type == IMPORTED_EVENT for event in self._events
        )

    @property
    def _list_files(self) -> ListFiles:
        """The list files, beside the journal as it is at this read."""
        return ListFiles(TodoSource(self._source))

    def _refuse_unencodable(self) -> None:
        """Refuse a new text that a list file cannot hold.

        The journal can hold it, and no list file could follow.
        """
        for path, text in self._changed.items():
            Replacement(path, text).refuse_unencodable()

    def _write_lists(self) -> None:
        """Write each list that changes from its edited text."""
        for path, text in self._changed.items():
            Replacement(path, text).write()

    @property
    def _entries(self) -> list[str]:
        """The completed-log record of each close among the events."""
        return [
            LogEntry(event).text
            for event in self._events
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
                if self._lists_read[path] != text
        }  # fmt: skip

    @property
    def _ordered(self) -> list[tuple[Path, str]]:
        """Each list and its text, in write order: the one at `path` first.

        A task that moves joins the list at `path`. Without an import, a
        failure of the second write then leaves the task in both lists,
        never in none.
        """
        return sorted(
            self._lists.items(),
            key=lambda listed: listed[0] != self._path,
        )


class Mutation(Protocol):
    """A write object, as `Changeset` reads it."""

    @property
    def lists(self) -> dict[Path, str]:
        """The text of each list the write changes, by its path."""

    @property
    def events(self) -> list[Event]:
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
        return path.read_text(encoding='utf-8')
    except (FileNotFoundError, UnicodeDecodeError):
        return None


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
