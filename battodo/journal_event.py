"""Read the values of one event of the journal by name."""

from datetime import date, datetime
from typing import Any

from .author import known_actor, known_front_end
from .journal import (
    ADDED_EVENT,
    COMPLETED_EVENT,
    JOURNAL_DIRNAME,
    JOURNAL_FILENAME,
    SCRATCHED_EVENT,
)
from .parser import ANCESTRY_SEPARATOR
from .refusal import RefusalError


class JournalEvent:
    """One event of the journal, each value that a reader needs by name.

    `raw` is the record as the journal holds it. A record can lack a
    payload key, because its event type or its age leaves the key out.
    """

    def __init__(self, raw: dict[str, Any]) -> None:
        self.raw = raw

    @property
    def own(self) -> bool:
        """Whether the event is the task's own.

        An old journal marks the close of a child with `checklist_item`.
        """
        return not self._payload.get('checklist_item')

    @property
    def _payload(self) -> dict[str, Any]:
        """The part of the record that its event type shapes."""
        return self.raw['payload']

    @property
    def seq(self) -> int:
        """The place of the event in the journal."""
        return self.raw['seq']

    @property
    def kind(self) -> str:
        """The event type."""
        return self.raw['type']

    @property
    def day(self) -> date | None:
        """The day the entry is for, or None where the record holds none.

        Raises
        ------
        RefusalError
            The record holds a value that is no date. The error names its
            key, the record by its `seq`, and the journal.
        """
        if self._raw_day is None:
            return None
        try:
            return date.fromisoformat(self._raw_day)
        except (TypeError, ValueError):
            raise RefusalError(
                f'{self._day_key} of the journal record '
                f'{self.raw.get("seq")!r:.40} in '
                f'{JOURNAL_DIRNAME}/{JOURNAL_FILENAME} must be an ISO date'
            ) from None

    @property
    def _raw_day(self) -> str | None:
        """The day as the record spells it. Absent reads as none."""
        return self._payload.get(self._day_key)

    @property
    def _day_key(self) -> str:
        """The key that holds the day of the record."""
        # Old records of a close hold `completed_on`. Remove its read after
        # the migration of the old records.
        if self._payload.get('date') is None:
            return 'completed_on'
        return 'date'

    @property
    def occurred_at(self) -> datetime:
        """The instant of the event."""
        return datetime.fromisoformat(self.raw['occurred_at'])

    @property
    def actor(self) -> str | None:
        """Who wrote the record, or None where it names nobody."""
        return known_actor(self._metadata.get('actor'))

    @property
    def front_end(self) -> str | None:
        """What the writer used, or None where the record names nothing."""
        return known_front_end(self._metadata.get('front_end'))

    @property
    def _metadata(self) -> dict[str, Any]:
        """What the record says of its write. A damaged part reads as empty."""
        if isinstance(self.raw.get('metadata'), dict):
            return self.raw['metadata']
        return {}

    @property
    def attrs(self) -> dict[str, str]:
        """The attributes, in recorded order. Absent reads as none."""
        return self._payload.get('attrs', {})

    @property
    def reopen(self) -> bool:
        """Whether the event reopens the task: done turns false."""
        return self.delta.get('done') == [True, False]

    @property
    def delta(self) -> dict[str, Any]:
        """The old and the new value of each change. Absent reads as none."""
        return self._payload.get('delta', {})

    @property
    def title(self) -> str:
        """The title the event leaves the task with.

        The snapshot title, with the title delta applied.
        """
        if self._title_delta:
            return self._title_delta[1]
        return self._snapshot_title

    @property
    def _title_delta(self) -> list[str] | None:
        """The old and the new title, or None without a rename."""
        return self.delta.get('title')

    @property
    def _snapshot_title(self) -> str:
        """The title as the snapshot records it."""
        return self.snapshot['title']

    @property
    def snapshot(self) -> dict[str, Any]:
        """The task as the event records it."""
        return self._payload['snapshot']

    @property
    def first_description(self) -> str | None:
        """The description an add gives the task, or None.

        The delta of an add does not name it. A damaged snapshot reads as
        one without a description.
        """
        if self.kind != ADDED_EVENT:
            return None
        if not isinstance(self._payload.get('snapshot'), dict):
            return None
        return self.snapshot.get('description')

    @property
    def transition(self) -> bool:
        """Whether the event closes or reopens the task."""
        return self.closes or self.reopen

    @property
    def closes(self) -> bool:
        """Whether the event closes the task.

        A scratch closes it, and so does a completion that does not
        reschedule it.
        """
        if self.kind == SCRATCHED_EVENT:
            return True
        return self.kind == COMPLETED_EVENT and 'DUE' not in self.delta

    @property
    def nested(self) -> bool:
        """Whether the event places the task under another.

        Its ancestry is a path longer than its snapshot title. An event
        without an ancestry, such as the add of a subtask, reads as not
        nested.
        """
        if self._ancestry is None:
            return False
        return self._ancestry != self._snapshot_title

    @property
    def _ancestry(self) -> str | None:
        """The path of titles to the task. Absent reads as none."""
        return self._payload.get('ancestry')

    @property
    def parent_id(self) -> str | None:
        """The id of the parent the record names, or None."""
        return self._payload.get('parent')

    @property
    def parent_path(self) -> str:
        """The path of titles to the parent. Only a nested event has one."""
        return self._payload['ancestry'].removesuffix(
            f'{ANCESTRY_SEPARATOR}{self._snapshot_title}'
        )
