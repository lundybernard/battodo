"""The journal event that a write records on the stream of a task."""

from datetime import date
from typing import Any

from ..journal import Event
from ..parser import TaskNode


class TaskEvent:
    """One journal event of one task, its stream and payload derived.

    `node` is the task whose state the event records, and `list_name` the
    stem of the list that the event names. `delta` holds each value
    against the one it replaced, and `path` the `Parent > Child` path of
    the task. `day` is the day that the event is for. `details` holds the
    keys that one type of event adds. A part that is None, or attributes
    that are empty, take no key.
    """

    def __init__(
        self,
        event_type: str,
        task_id: str,
        node: TaskNode,
        list_name: str,
        *,
        delta: dict[str, list[Any]] | None = None,
        path: str | None = None,
        attrs: dict[str, str] | None = None,
        day: date | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        self._event_type = event_type
        self._task_id = task_id
        self._node = node
        self._list_name = list_name
        self._delta = delta
        self._path = path
        self._attrs = attrs
        self._day = day
        self._details = details

    @property
    def event(self) -> Event:
        """The event, as the journal takes it."""
        return Event(self._event_type, self._stream, self._payload)

    @property
    def _stream(self) -> str:
        """The stream of the task, named by its id."""
        return f'task/{self._task_id}'

    @property
    def _payload(self) -> dict[str, Any]:
        """Each part the event has, in the order the journal keeps."""
        return {
            **self._change,
            'snapshot': self._snapshot,
            **self._place,
            **self._attributes,
            **self._date,
            **self._extras,
        }

    @property
    def _change(self) -> dict[str, Any]:
        """The delta, under its key."""
        return {} if self._delta is None else {'delta': self._delta}

    @property
    def _snapshot(self) -> dict[str, Any]:
        """The state of the task, with the list the event names."""
        return self._node.listed_snapshot(self._list_name)

    @property
    def _place(self) -> dict[str, str]:
        """The path of the task, under its key.

        The path of a top-level task with no title is empty, and it still
        takes the key.
        """
        return {} if self._path is None else {'ancestry': self._path}

    @property
    def _attributes(self) -> dict[str, dict[str, str]]:
        """The attributes of the write, under their key."""
        return {'attrs': self._attrs} if self._attrs else {}

    @property
    def _date(self) -> dict[str, str]:
        """The day that the event is for, under its key."""
        return {} if self._day is None else {'date': self._day.isoformat()}

    @property
    def _extras(self) -> dict[str, Any]:
        """The keys that this type of event adds."""
        return self._details or {}
