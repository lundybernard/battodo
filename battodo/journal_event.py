"""Read the values of one event of the journal by name."""

from datetime import date, datetime
from typing import Any

from .journal import COMPLETED_EVENT, SCRATCHED_EVENT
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
    def completed_on(self) -> date | None:
        """The day a close is for, or None where the record holds none.

        Raises
        ------
        RefusalError
            The record holds a value that is no date. The error names the
            record by its `seq`.
        """
        if self._raw_completed_on is None:
            return None
        try:
            return date.fromisoformat(self._raw_completed_on)
        except (TypeError, ValueError):
            raise RefusalError(
                'completed_on of the journal record '
                f'{self.raw.get("seq")!r} must be an ISO date',
                field='completed_on',
            ) from None

    @property
    def _raw_completed_on(self) -> str | None:
        """The day as the record spells it. Absent reads as none."""
        return self._payload.get('completed_on')

    @property
    def occurred_at(self) -> datetime:
        """The instant of the event."""
        return datetime.fromisoformat(self.raw['occurred_at'])

    @property
    def attrs(self) -> dict[str, str]:
        """The attributes, in recorded order. Absent reads as none."""
        return self._payload.get('attrs', {})

    @property
    def reopen(self) -> bool:
        """Whether the event reopens the task: done turns false."""
        return self._delta.get('done') == [True, False]

    @property
    def _delta(self) -> dict[str, Any]:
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
        return self._delta.get('title')

    @property
    def _snapshot_title(self) -> str:
        """The title as the snapshot records it."""
        return self.snapshot['title']

    @property
    def snapshot(self) -> dict[str, Any]:
        """The task as the event records it."""
        return self._payload['snapshot']

    @property
    def closes(self) -> bool:
        """Whether the event closes the task.

        A scratch closes it, and so does a completion that does not
        reschedule it.
        """
        if self.kind == SCRATCHED_EVENT:
            return True
        return self.kind == COMPLETED_EVENT and 'DUE' not in self._delta

    @property
    def list_name(self) -> str:
        """The list the snapshot names."""
        return self.snapshot['list']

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
