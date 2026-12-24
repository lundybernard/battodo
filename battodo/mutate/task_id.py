"""The id that names the stream of a task."""

from functools import cached_property
from typing import Any

from ..journal import UPDATED_EVENT
from ..lists import TodoSource
from ..parser import TaskNode, TodoDocument
from .changeset import Event
from .task_event import TaskEvent


class TaskId:
    """The id of a task: the one its line carries, or a new one.

    An `[ID:]` with nothing in it names no stream, so it counts as none.
    `source` draws the new id.
    """

    def __init__(self, source: TodoSource, node: TaskNode) -> None:
        self._source = source
        self._node = node

    @cached_property
    def value(self) -> str:
        """The id.

        Cached: a new id is drawn at random, so every read names one.
        """
        return self._node.task_id or self._source.draw_task_id()

    @property
    def new(self) -> bool:
        """Whether the task takes a new id: its line carries none."""
        return not self._node.task_id

    def stamp(self, doc: TodoDocument) -> None:
        """Set a new id on the task line. An id the line carries stays.

        Parameters
        ----------
        doc : TodoDocument
            A list that holds the task on the line where the node reads it.
        """
        if self.new:
            doc.set_field(self._node.raw_index, 'ID', self.value)

    def assignment(self, list_name: str) -> Event:
        """The `TaskUpdated` that records a new id, on its own stream.

        Parameters
        ----------
        list_name : str
            The stem of the list that the event names.

        Returns
        -------
        Event
            The `TaskUpdated`, with `delta`.
        """
        return TaskEvent(
            UPDATED_EVENT,
            self.value,
            self._node,
            list_name,
            delta=self.delta,
        ).event

    @property
    def delta(self) -> dict[str, list[Any]]:
        """The change a new id makes to the fields of the task.

        A new id stands against null, also where the line holds an empty
        `[ID:]`. An id that the line carries is no change.
        """
        if not self.new:
            return {}
        return {'ID': [None, self.value]}
