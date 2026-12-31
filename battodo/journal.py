"""Append-only JSONL event journal, one per source directory.

The commit-boundary fields are omitted. A command can append several
events -- a completion cascade, or a parent stamp beside the child that
names it -- and nothing marks them as one commit, so a partial write is
not detectable.

Once the journal holds an import of the lists, it gives the lists, and
btodo generates each list file from it (ADR 0009). Before that, the list
files give them, and the journal is a *partial* record: a hand edit
bypasses it. Every payload carries a full task snapshot, so a replay does
not need each change.
"""

from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from errno import ESTALE
from functools import cached_property
from io import FileIO
from json import dumps, loads
from os import fstat, fsync, strerror
from os.path import samestat
from pathlib import Path
from secrets import choice
from typing import Any, NamedTuple
from uuid import uuid4

from .append import append_to, write_all

SCHEMA_VERSION = 1
JOURNAL_DIRNAME = '.journal'
JOURNAL_FILENAME = 'log.jsonl'
ID_ALPHABET = '0123456789abcdefghijklmnopqrstuvwxyz'
ID_LENGTH = 6
# The event types btodo writes.
ADDED_EVENT = 'TaskAdded'
ANNOTATED_EVENT = 'TaskAnnotated'
COMPLETED_EVENT = 'TaskCompleted'
SCRATCHED_EVENT = 'TaskScratched'
UPDATED_EVENT = 'TaskUpdated'


def new_task_id() -> str:
    """A short base36 identifier for lazy `[ID:...]` injection."""
    return ''.join(choice(ID_ALPHABET) for _ in range(ID_LENGTH))


def _utc_now() -> str:
    return datetime.now(UTC).isoformat()


class Journal:
    """The event log for one source directory.

    Another writer may have appended since this object last read.
    """

    def __init__(self, source_dir: Path) -> None:
        self.source_dir = source_dir

    @cached_property
    def path(self) -> Path:
        """The log file inside the journal directory of the source.

        A `~` in the source directory expands to the home directory.
        """
        source = Path(self.source_dir).expanduser()
        return source / JOURNAL_DIRNAME / JOURNAL_FILENAME

    @cached_property
    def text(self) -> str:
        """The journal file. A journal that is not there is empty text.

        A byte that is not UTF-8 becomes a lone surrogate.
        """
        if not self.path.exists():
            return ''
        return self.path.read_text(encoding='utf-8', errors='surrogateescape')

    @cached_property
    def events(self) -> list[dict[str, Any]]:
        """Every event the text holds, in order. Skips an unreadable line."""
        return [event for _, event in self._records if event is not None]

    @cached_property
    def _records(self) -> list[tuple[int, dict[str, Any] | None]]:
        """The number and the event of each line that is not blank."""
        return [
            (number, decode_event(line))
            for number, line in enumerate(self.text.splitlines(), start=1)
                if line.strip()
        ]  # fmt: skip

    @property
    def unreadable(self) -> str:
        """The number of each line that holds no event, such as `2, 5`.

        Counted from 1. Empty when each line holds an event.
        """
        return ', '.join(
            str(number)
            for number, event in self._records
                if event is None
        )  # fmt: skip

    @property
    def streams(self) -> dict[str, list[dict[str, Any]]]:
        """The events of each stream, by stream id.

        The streams run in the order of their first event, and the
        events of each in journal order.
        """
        streams: dict[str, list[dict[str, Any]]] = {}
        for event in self.events:
            streams.setdefault(event['stream_id'], []).append(event)
        return streams

    @property
    def task_ids(self) -> set[str]:
        """The id of each task that has a stream, a closed one included."""
        return {stream_id.removeprefix('task/') for stream_id in self.streams}

    def append(
        self,
        event_type: str,
        stream_id: str,
        payload: dict[str, Any],
        *,
        actor: str,
        source_file: str,
        front_end: str | None = None,
        occurred_at: str | None = None,
    ) -> dict[str, Any]:
        """Append one event and return its record, as `extend` does."""
        (record,) = self.extend(
            [Event(event_type, stream_id, payload)],
            actor=actor,
            source_file=source_file,
            front_end=front_end,
            occurred_at=occurred_at,
        )
        return record

    def extend(
        self,
        events: Sequence['Event'],
        *,
        actor: str,
        source_file: str,
        front_end: str | None = None,
        occurred_at: str | None = None,
    ) -> list[dict[str, Any]]:
        """Append the events as `extended` does, and return their records."""
        with self.extended(
            events,
            actor=actor,
            source_file=source_file,
            front_end=front_end,
            occurred_at=occurred_at,
        ) as records:
            pass
        return records

    @contextmanager
    def extended(
        self,
        events: Sequence['Event'],
        *,
        actor: str,
        source_file: str,
        front_end: str | None = None,
        occurred_at: str | None = None,
    ) -> Iterator[list[dict[str, Any]]]:
        """Append the events in one write, then run the block.

        An error of the write or of the block takes the events out again.
        The records share one `recorded_at`. Holds an advisory exclusive
        `flock` from the read to the end of the block, so `seq` and
        `stream_seq` cannot race a second writer.

        Parameters
        ----------
        events : Sequence[Event]
            The events to append, in order.
        actor : str
            The writer that the metadata of each record names.
        source_file : str
            The list file that the metadata of each record names.
        front_end : str, optional
            The front end that the metadata of each record names. None
            leaves the key out.
        occurred_at : str, optional
            The change time, which applies to every event. None is the
            time of the write. A record takes a later time when this one
            is not later than the latest event.

        Yields
        ------
        list[dict[str, Any]]
            The record of each event, in the order of the events.

        Raises
        ------
        OSError
            The journal cannot be opened, read, written, or synced.
        """
        self.path.parent.mkdir(parents=True, exist_ok=True)
        recorded_at = _utc_now()
        records: list[dict[str, Any]] = []

        with append_to(self.path) as handle:
            try:
                self._forget()
                for event in events:
                    record = self.next_event(
                        event.type,
                        event.stream,
                        event.payload,
                        actor=actor,
                        source_file=event.source_file or source_file,
                        front_end=front_end,
                        occurred_at=occurred_at,
                        recorded_at=recorded_at,
                    )
                    self._take(record)
                    records.append(record)
                self._write_records(handle, records)
            finally:
                self._forget()
            yield records

    def _forget(self) -> None:
        """Drop the cached text and the events parsed from it."""
        self.__dict__.pop('text', None)
        self.__dict__.pop('_records', None)
        self.__dict__.pop('events', None)

    def next_event(
        self,
        event_type: str,
        stream_id: str,
        payload: dict[str, Any],
        *,
        actor: str,
        source_file: str,
        front_end: str | None = None,
        occurred_at: str | None,
        recorded_at: str,
    ) -> dict[str, Any]:
        """The next event of `stream_id`, in its envelope.

        An `occurred_at` of None is `recorded_at`. The event takes a
        later time when `occurred_at` is not later than the latest event.
        """
        metadata = {'actor': actor}
        if front_end is not None:
            metadata['front_end'] = front_end
        metadata['source_file'] = source_file
        return {
            'seq': self.next_seq,
            'event_id': str(uuid4()),
            'stream_id': stream_id,
            'stream_seq': self.next_stream_seq(stream_id),
            'type': event_type,
            'schema_version': SCHEMA_VERSION,
            'occurred_at': self._ordered_time(occurred_at or recorded_at),
            'recorded_at': recorded_at,
            'metadata': metadata,
            'payload': payload,
        }

    @property
    def next_seq(self) -> int:
        """The `seq` of the next event: one past the lines of the text.

        An unreadable line counts as one, and a blank line does not
        count.
        """
        return len(self._records) + 1

    def next_stream_seq(self, stream_id: str) -> int:
        """The `stream_seq` of the next event of `stream_id`."""
        return len(self.streams.get(stream_id, [])) + 1

    def _ordered_time(self, instant: str) -> str:
        """The later of `instant` and a microsecond after the latest event.

        A replay sorts the events by time, so a new event sorts last.
        """
        if self._latest is None:
            return instant
        if datetime.fromisoformat(instant) > self._latest:
            return instant
        return (self._latest + timedelta(microseconds=1)).isoformat()

    @property
    def _latest(self) -> datetime | None:
        """The latest time of an event, or None without an event."""
        return max(
            (
                datetime.fromisoformat(event['occurred_at'])
                for event in self.events
            ),
            default=None,
        )

    def _take(self, record: dict[str, Any]) -> None:
        """Add `record` to the lines read, so the next record counts it.

        Its number is not a line number, and nothing reads it.
        """
        self._records.append((self.next_seq, record))
        self.__dict__.pop('events', None)

    def _write_records(
        self, handle: FileIO, records: list[dict[str, Any]]
    ) -> None:
        """Write each record as one JSON line, and sync them to the disk.

        Another program can rename a new file over the journal after the
        open. The records are then in a file that has no name, so the write
        is an error that names the path.
        """
        lines = ''.join(f'{encode_event(record)}\n' for record in records)
        write_all(handle, self._lead + lines)
        fsync(handle.fileno())
        if not samestat(fstat(handle.fileno()), self.path.stat()):
            raise OSError(ESTALE, strerror(ESTALE), str(self.path))

    @property
    def _lead(self) -> str:
        """What precedes a new line: a line end if the text lacks its last."""
        return '\n' if self.text and not self.text.endswith('\n') else ''


def decode_event(line: str) -> dict[str, Any] | None:
    """The event that a line of the journal holds, or None without one.

    An event is an object with a stream and a time that has an offset.
    """
    try:
        # The strict encoding refuses a byte that is not UTF-8.
        event = loads(line.encode())
        # Only an object gives a value by its name.
        occurred_at = datetime.fromisoformat(event['occurred_at'])
    except (KeyError, TypeError, ValueError):
        return None
    if occurred_at.tzinfo and 'stream_id' in event:
        return event
    return None


def encode_event(event: dict[str, Any]) -> str:
    """The line of the journal that holds the event, without its line end."""
    return dumps(event)


class Event(NamedTuple):
    """One journal event a write records.

    `source_file` is the list file that its record names, or None for the
    one of the write.
    """

    type: str
    stream: str
    payload: dict[str, Any]
    source_file: str | None = None
